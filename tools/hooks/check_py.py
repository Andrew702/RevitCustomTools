"""PostToolUse hook: validate edited pyRevit files.

Shared by both harnesses (wired up in customtools-kit/hooks/hooks.json and
customtools-kit/hooks.json):
- Claude Code  : stdin {"tool_input": {"file_path": ...}};
                 feedback = exit code 2 + stderr.
- Antigravity  : stdin {"toolCall": {"args": {"TargetFile": ...}},
                 "workspacePaths": [...]}; feedback = stdout JSON
                 {"decision": "deny", "reason": ...}.

Checks:
- *.py   : must compile, and (except under tools/) must stay IronPython 2.7
           compatible: no f-strings, walrus, type hints on defs, nonlocal.
- bundle.yaml : must have a title, no tabs.
"""
import io
import json
import os
import re
import sys
import tokenize

data = json.load(sys.stdin)
is_antigravity = "toolCall" in data
if is_antigravity:
    path = ((data.get("toolCall") or {}).get("args") or {}).get("TargetFile") or ""
    roots = data.get("workspacePaths") or []
    if path and not os.path.isabs(path) and roots:
        path = os.path.join(roots[0], path)
else:
    path = (data.get("tool_input") or {}).get("file_path") or ""
if not path or not os.path.isfile(path):
    sys.exit(0)

norm = path.replace("\\", "/")
problems = []

if norm.endswith(".py"):
    src = open(path, encoding="utf-8", errors="replace").read()
    try:
        compile(src, path, "exec")
    except SyntaxError as e:
        problems.append(f"SyntaxError line {e.lineno}: {e.msg}")

    is_revit_code = "/tools/" not in norm  # tools/ runs on CPython 3
    if is_revit_code and not problems:
        try:
            for tok in tokenize.generate_tokens(io.StringIO(src).readline):
                t = tok.string
                if tok.type == tokenize.STRING or tok.type == getattr(tokenize, "FSTRING_START", -1):
                    prefix = re.match(r"^[A-Za-z]*", t).group(0).lower()
                    if "f" in prefix:
                        problems.append(f"line {tok.start[0]}: f-string (not IronPython 2.7)")
                elif tok.type == tokenize.OP and t == ":=":
                    problems.append(f"line {tok.start[0]}: walrus ':=' (not IronPython 2.7)")
                elif tok.type == tokenize.NAME and t == "nonlocal":
                    problems.append(f"line {tok.start[0]}: 'nonlocal' (not IronPython 2.7)")
        except (tokenize.TokenError, IndentationError):
            pass
        lines = src.splitlines()
        for i, line in enumerate(lines, 1):
            if re.match(r"\s*def\s+\w+\(.*\)\s*->", line):
                problems.append(f"line {i}: return type hint (not IronPython 2.7)")
            # .IntegerValue is fine as an `except` fallback after trying .Value
            in_fallback = any(l.strip().startswith("except") for l in lines[max(0, i - 3):i - 1])
            if ".IntegerValue" in line and not in_fallback:
                problems.append(f"line {i}: ElementId.IntegerValue is deprecated in 2024+; use eid_int()/.Value")

elif os.path.basename(norm) == "bundle.yaml":
    src = open(path, encoding="utf-8", errors="replace").read()
    if "\t" in src:
        problems.append("bundle.yaml contains tab characters")
    if not re.search(r"^title\s*:", src, re.M):
        problems.append("bundle.yaml has no 'title:' key")

if problems:
    msg = f"{os.path.basename(path)} check failed:\n- " + "\n- ".join(problems)
    if is_antigravity:
        print(json.dumps({"decision": "deny", "reason": msg}))
        sys.exit(0)
    print(msg, file=sys.stderr)
    sys.exit(2)
