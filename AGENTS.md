# CustomTools.extension

pyRevit extension for **Revit 2025**, written by Andrew Hany. It mostly holds MEP alignment, selection and measuring tools, plus a dockable palette.

## Decisions go through Andrew
- Don't assume. Anything not settled by the request, the code or this file is asked, not filled in:
  dimensions, defaults, hazard class, which elements, scope.
- Confirm design decisions one step at a time, before building on them: behaviour, geometry and
  routing rules, NFPA interpretations, dialog options and their defaults, scope, new modules/files.
- Ask in rounds of at most 4 related questions, recommended option first with its reason.
  Wait for the answers before any step that depends on them.
- Every plan opens with an "Assumptions" list; each item is marked confirmed or open.
  No code is written while one is open.
- Not asked: what the code or this file already decides (Py2/3 rules, Revit API rules, existing
  patterns). Follow it and name it in the plan's Assumptions list.
- If an answer changes an earlier decision, say what it changes before continuing.

## Setup (outside source control)
The extension needs no third-party Python packages, but it does depend on the installs and settings below. None of them live in the repo.

**Required: running the tools in Revit**
1. Install **Revit 2025**. The code targets the 2025 API.
2. Install **pyRevit** as a master clone at `%APPDATA%\pyRevit-Master`. It provides IronPython 2.7 and the `pyrevit` library.
3. In pyRevit Settings, add `<repo>\Extension` to **Custom Extension Directories**, then Reload. The setting is stored in `%APPDATA%\pyRevit\pyRevit_config.ini` (`userextensions`). Restart Revit to bring up the palette.

**Required: agent harness**
4. Put **Python 3** on PATH as `python`. The edit hook runs `python tools/hooks/check_py.py` after every edit.
5. **Claude Code:** register the plugin once per clone, from the repo root. This writes the clone's absolute path to the gitignored `.claude/settings.local.json`. A directory marketplace needs an absolute path, so it can't go in the shared settings.
   ```
   claude plugin marketplace add "<absolute repo path>" --scope local
   claude plugin install customtools-kit@customtools-local --scope local
   ```
   **Antigravity:** loads `customtools-kit` through `.agents/plugins.json`. Nothing to run.

**Optional: live model bridge** (needed by the `revit-reader` / `revit-auditor` subagents)
6. Install **AEC Model Bridge** to `C:\ProgramData\AECModelBridge\`. It installs both the MCP server's Python and the Revit panel.
7. Create the workspace folders: `Documents\AEC Model Bridge`, which holds `plans\`, and `C:\RevitProjects` if you use it. `.mcp.json` hard-codes `C:\Users\user22.DOMAIN\...`, so edit those paths on any other machine or account.

**Optional: rebuilding the API reference skill**
8. Install the .NET SDK, then `dotnet tool install --global dll2llm`. Run `python tools/gen_api_skill.py`. It reads `RevitAPI.dll` / `RevitAPIUI.xml` from `C:\Program Files\Autodesk\Revit 2025` by default; pass `--revit <dir>` for another location.

**Optional: editor**
9. VS Code with the Python extension (Pylance) picks up `extraPaths` from `.vscode/settings.json`. For Revit API completions, it also expects type stubs at `E:/Revit_Extensions/_stubs`. Edit that path if your stubs live somewhere else.

## Runtime
- pyRevit master clone: `%APPDATA%\pyRevit-Master`. The library is in `pyrevitlib/`. The CLI is `bin/pyrevit.exe` and is not on PATH.
- Scripts run on **IronPython 2.7**. All code outside `tools/` must work in both Python 2 and Python 3:
  - no f-strings, `:=`, `nonlocal` or type hints;
  - use `"{}".format()`;
  - start every file with `# -*- coding: utf-8 -*-` and `from __future__ import print_function`.
- `tools/` is CPython 3 developer tooling (the edit hook and the API reference generator). It never runs inside Revit.
- An edit hook (`tools/hooks/check_py.py`) checks every `.py` and `bundle.yaml` file you edit. Fix whatever it reports.

## Layout
All Revit code lives in `Extension/CustomTools.extension/` (`EXT` below). pyRevit loads it because the repo's `Extension/` folder is linked as a custom extension directory in pyRevit Settings.
- `EXT/CustomTools.tab/<Panel>.panel/<Name>.pushbutton/` holds `script.py`, `bundle.yaml` (`title`, `tooltip`, `author`), `icon.png` and `icon.dark.png`.
  - Copy `Align.panel/Batch Align.pushbutton/` as the reference.
- `EXT/CustomTools.tab/lib/`: shared tool logic, importable by name from any button (`import mepalign_core as core`).
  - Pattern: keep `script.py` thin (docstring plus `run()`) and put the logic in `lib/<tool>_core.py` or `<tool>_ui.py`.
- `EXT/lib/`: extension-wide modules. Today that is the palette, `customtools_palette.py` + `.xaml`.
- `EXT/startup.py`: starts the palette. Don't edit it unless asked.
- `bridge_recipes/`: read-only aec-model-bridge recipes (IronPython, run inside Revit by the bridge, not by pyRevit) for the Revit MCP subagents. See its `README.md`.
- `oldmcp server/`: the retired pyRevit Routes MCP bridge (server, `ClaudeBridge.extension`, its `test-in-revit` skill and Antigravity stub), kept for reference only. Nothing loads it.

## Palette registration (important)
To show a new button in the palette, add a `(label, panel, button)` entry to `TOOLS` in `EXT/lib/customtools_palette.py`.
- Keep `HIDE_RIBBON_PANELS` empty. Revit refuses `PostCommand` for a button in a hidden panel ("cannot be invoked in this context"), so its palette tile would silently do nothing.
- Folder names are given without the `.panel` / `.pushbutton` suffix.
- Changes to the palette module need a **Revit restart**. pyRevit Reload is not enough.

## Revit API rules
- Internal units are **decimal feet**. Convert with `MM = 1.0 / 304.8` (see `mepalign_core.py`) or `DB.UnitUtils`.
- Get ElementId integers through `core.eid_int()`, which uses `.Value`. `.IntegerValue` is deprecated.
- Don't use the removed `DisplayUnitType` or `ParameterType`. Use `ForgeTypeId`, `UnitTypeId` and `SpecTypeId` instead.
- Every model change goes inside a `DB.Transaction` or `revit.Transaction`. Multi-step tools wrap their transactions in a `DB.TransactionGroup` (see `batchalign_ui.run`).
- Don't capture `doc`/`uidoc` at module import time. lib modules are cached between clicks, so set them inside `run()`.
- Shift+Click means a dry run: `EXEC_PARAMS.config_mode` reports what would change and changes nothing.
- Picking: use an `ISelectionFilter` and catch `OperationCanceledException`.
- Output goes to `script.get_output()`. Use `output.linkify(el.Id)` for clickable IDs.
- Always pass a category or class filter to `FilteredElementCollector`.

## Testing
Tools are click-tested in Revit by the user:
- `script.py` edits: picked up on the next click.
- Lib edits and new buttons: the user clicks pyRevit Reload. Ask them to save first.
- Palette changes: restart Revit. Reload doesn't pick them up.

### Live model (optional): `aec-model-bridge` MCP server
`.mcp.json` registers `aec-model-bridge`, enabled in `.claude/settings.json`. It is a separate install, not part of this extension. It runs from the installer's own Python (`C:\ProgramData\AECModelBridge\python`, started with `python.exe -m revit_mcp_server`), the same copy the Revit panel uses, so the panel and the MCP server always share one version. (The installed `Scripts\*.exe` launchers exit silently, so don't use them.)
- Read-only tools (`revit_get_*`, `revit_list_*`, `revit_get_selection`, ...) run immediately and need Revit open.
- Tools that change the model need an approved plan: call `plan_actions`, then stop and ask the user to approve it in the Revit panel or with `aec-model-bridge-approve`. You cannot approve it yourself. Only the user's go-ahead lets you call `execute_plan`. (If `revit_get_context` reports `server.dev_mode` true, write tools run directly.)
- The bridge is limited to `Documents\AEC Model Bridge` and `C:\RevitProjects`. Lengths are in feet.
- Plans go to the first allowed directory, not to `MCP_REVIT_WORKSPACE_DIR` alone, so `Documents\AEC Model Bridge` is listed first in `MCP_REVIT_ALLOWED_DIRECTORIES`. That puts them in `Documents\AEC Model Bridge\plans`, where the Revit panel reads them.
- Approve from the command line with `C:\ProgramData\AECModelBridge\python\python.exe -m revit_mcp_server.approve_cli approve <plan_id>`. Set `MCP_REVIT_WORKSPACE_DIR` and `MCP_REVIT_ALLOWED_DIRECTORIES` as in `.mcp.json`, or pass `--workspace`. The `aec-model-bridge-approve` on PATH (Python312) reads a different folder.
- If the panel ever reports "plan content does not match its stored hash", the installed `revit_mcp_server` is older than the one the MCP server runs. Update or reinstall AEC Model Bridge and restart Revit.
- It does not reload pyRevit. The click-test steps above still apply to this extension's code.
- The old pyRevit Routes bridge (`revit_exec`, `revit_ping`) is retired and lives in `oldmcp server/`.

## Workflow skills
- `mep-pyrevit-tools`: design, write, fix or speed up any tool that edits, sizes or annotates ducts, pipes, fittings or other MEP elements. It runs understand → probe the model → spec (user approves) → code → edge-case click test → verify. Use it together with `new-pyrevit-tool`.
- `new-pyrevit-tool`: scaffold a new button.
- `revit-api-check`: confirm an API member exists before using it.
- `revit-api-reference`: offline Revit 2025 API reference (all DB and UI types and members). It is generated. Rebuild it with `python tools/gen_api_skill.py`, which needs `dotnet tool install --global dll2llm` and Revit 2025 installed.
- `ship-tool`: review, then commit.
- The `revit-api-reviewer` agent reviews diffs for Revit-specific bugs.

## Agent configuration (shared by Claude Code and Antigravity)
This file is the shared project instructions: Antigravity reads it directly, and `CLAUDE.md` imports it.
Skills, agents and hooks live in **one plugin folder, `customtools-kit/`**, which both harnesses load in place:
- `skills/`, `agents/`: shared. Edit them here only.
- `.claude-plugin/plugin.json`, `hooks/hooks.json`: the Claude Code stubs.
- `.antigravity-plugin/plugin.json`, `hooks.json`: the Antigravity stubs.
- The hook stubs only point at `tools/hooks/check_py.py`. Change logic in that script, not in the stubs.
- Loaders: `.claude-plugin/marketplace.json` + `.claude/settings.json`, plus a one-time local registration (Claude, see `CLAUDE.md`); `.agents/plugins.json` (Antigravity).
- Exception: the Revit MCP subagents (`revit-reader`, `revit-auditor`) live in `.claude/agents/`. They are Claude-only (`model: sonnet` + MCP tool names). See `CLAUDE.md`.
