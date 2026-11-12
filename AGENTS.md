# CustomTools.extension

pyRevit extension for **Revit 2025**, written by Andrew Hany. It mostly holds MEP alignment, selection and measuring tools, plus a dockable palette.

## Runtime
- pyRevit master clone: `%APPDATA%\pyRevit-Master`. The library is in `pyrevitlib/`. The CLI is `bin/pyrevit.exe` and is not on PATH.
- Scripts run on **IronPython 2.7**. All code outside `tools/` must work in both Python 2 and Python 3:
  - no f-strings, `:=`, `nonlocal` or type hints;
  - use `"{}".format()`;
  - start every file with `# -*- coding: utf-8 -*-` and `from __future__ import print_function`.
- `tools/` is CPython 3 developer tooling (the MCP server and hooks). It never runs inside Revit.
- An edit hook (`tools/hooks/check_py.py`) checks every `.py` and `bundle.yaml` file you edit. Fix whatever it reports.

## Layout
- `CustomTools.tab/<Panel>.panel/<Name>.pushbutton/` holds `script.py`, `bundle.yaml` (`title`, `tooltip`, `author`), `icon.png` and `icon.dark.png`.
  - Copy `Align.panel/Batch Align.pushbutton/` as the reference.
- `CustomTools.tab/lib/`: shared tool logic, importable by name from any button (`import mepalign_core as core`).
  - Pattern: keep `script.py` thin (docstring plus `run()`) and put the logic in `lib/<tool>_core.py` or `<tool>_ui.py`.
- `lib/`: extension-wide modules. Today that is the palette, `customtools_palette.py` + `.xaml`.
- `startup.py`: starts the palette. Don't edit it unless asked.
- `bridge/ClaudeBridge.extension/`: pyRevit Routes endpoints for the Revit MCP bridge. It is loaded as a separate extension.

## Palette registration (important)
To show a new button in the palette, add a `(label, panel, button)` entry to `TOOLS` in `lib/customtools_palette.py`.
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

## Testing with the live model (MCP server `revit`)
Requires Revit open, the pyRevit Routes Server turned on, and ClaudeBridge loaded. See [tools/revit_mcp/README.md](tools/revit_mcp/README.md) for how it works and how to set it up.
- `revit_ping` checks the connection. `revit_selection` and `revit_get_elements` read the model.
- `revit_exec` runs code in Revit inside a TransactionGroup that is **always rolled back**. Use it freely to try API calls and test lib functions on the current selection.
- `revit_exec_commit` keeps the changes. Only use it after the user explicitly asks.
- **pyRevit Reload is safe with the bridge** as long as `revit_ping` reports `io_safe: true`. If it reports `false`, Revit is running an old ClaudeBridge: restart Revit before reloading. See the README for why reloads used to crash Revit.
  - Lib edits: run `import mepalign_core as core; reload(core)` inside `revit_exec`. This is the cheapest option.
  - `script.py` edits: picked up on the next click.
  - New buttons: call `pyrevit_reload`, or ask the user to click Reload. Either way, ask the user to save first.
  - Palette changes or bridge changes: restart Revit. Reload doesn't pick them up.

## Workflow skills
- `new-pyrevit-tool`: scaffold a new button.
- `revit-api-check`: confirm an API member exists before using it.
- `revit-api-reference`: offline Revit 2025 API reference (all DB and UI types and members). It is generated. Rebuild it with `python tools/gen_api_skill.py`, which needs `dotnet tool install --global dll2llm` and Revit 2025 installed.
- `test-in-revit`: try a tool against the live model.
- `ship-tool`: review, then commit.
- The `revit-api-reviewer` agent reviews diffs for Revit-specific bugs.

## Agent configuration (shared by Claude Code and Antigravity)
This file is the shared project instructions: Antigravity reads it directly, and `CLAUDE.md` imports it.
Skills, agents, hooks and MCP config live in **one plugin folder, `customtools-kit/`**, which both harnesses load in place:
- `skills/`, `agents/`: shared. Edit them here only.
- `.claude-plugin/plugin.json`, `hooks/hooks.json`, `.mcp.json`: the Claude Code stubs.
- `.antigravity-plugin/plugin.json`, `hooks.json`, `mcp_config.json`: the Antigravity stubs.
- The stubs only point at `tools/hooks/check_py.py` and `tools/revit_mcp/server.py`. Change logic in those scripts, not in the stubs.
- Loaders: `.claude-plugin/marketplace.json` + `.claude/settings.json` (Claude), `.agents/plugins.json` (Antigravity).
