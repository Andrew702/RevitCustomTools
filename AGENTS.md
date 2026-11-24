# CustomTools.extension

pyRevit extension for **Revit 2025** by Andrew Hany: MEP alignment, selection, measuring and fire-sprinkler tools, plus a dockable palette. Setup and how the agent kit is wired: `project-setup` skill. Live model: `revit-bridge` skill.

## Decisions go through Andrew
- Don't assume. Anything not settled by the request, the code or this file is asked: dimensions, defaults, hazard class, which elements, scope.
- Confirm design decisions one step at a time before building on them: behaviour, geometry and routing rules, NFPA interpretations, dialog options and defaults, scope, new modules/files.
- Ask in rounds of at most 4 related questions, recommended option first with its reason. Wait for answers before any dependent step.
- Every plan opens with an "Assumptions" list, each item marked confirmed or open. No code while one is open.
- Not asked: what the code or this file already decides (Py2/3, Revit API rules, existing patterns). Follow it and name it in Assumptions.
- If an answer changes an earlier decision, say what it changes before continuing.

## Runtime
- Scripts run on **IronPython 2.7** (pyRevit master clone, `%APPDATA%\pyRevit-Master`, library in `pyrevitlib/`). Code outside `tools/` must work in Python 2 and 3: no f-strings, `:=`, `nonlocal` or type hints; use `"{}".format()`; every file starts with `# -*- coding: utf-8 -*-` and `from __future__ import print_function`.
- `tools/` is CPython 3 dev tooling; it never runs in Revit.
- The edit hook (`tools/hooks/check_py.py`) checks every edited `.py` and `bundle.yaml`. Fix what it reports.

## Layout (`EXT` = `Extension/CustomTools.extension/`)
- `EXT/CustomTools.tab/<Panel>.panel/<Name>.pushbutton/`: `script.py`, `bundle.yaml` (`title`, `tooltip`, `author`), `icon.png`, `icon.dark.png`. Reference: `Align.panel/Batch Align.pushbutton/`.
- `EXT/CustomTools.tab/lib/`: shared tool logic, imported by name (`import mepalign_core as core`). Keep `script.py` thin (docstring + `run()`); logic goes in `lib/<tool>_core.py` / `<tool>_ui.py`.
- `EXT/lib/`: extension-wide modules (palette: `customtools_palette.py` + `.xaml`).
- `EXT/startup.py`: starts the palette. Don't edit unless asked.
- `bridge_recipes/`: read-only aec-model-bridge recipes (see `revit-bridge` skill).
- `oldmcp server/`: retired pyRevit Routes bridge, reference only. Nothing loads it.

## Palette registration
- New palette button: add `(label, panel, button)` to `TOOLS` in `EXT/lib/customtools_palette.py`; folder names without `.panel` / `.pushbutton`.
- Keep `HIDE_RIBBON_PANELS` empty: Revit refuses `PostCommand` for buttons in hidden panels, so the tile silently does nothing.
- Palette module changes need a **Revit restart**; pyRevit Reload is not enough.

## Revit API rules
- Internal units are **decimal feet**. Convert with `MM = 1.0 / 304.8` (see `mepalign_core.py`) or `DB.UnitUtils`.
- ElementId integers via `core.eid_int()` (`.Value`); `.IntegerValue` is deprecated.
- No `DisplayUnitType` / `ParameterType`; use `ForgeTypeId`, `UnitTypeId`, `SpecTypeId`.
- Every model change inside a `DB.Transaction` / `revit.Transaction`; multi-step tools wrap them in a `DB.TransactionGroup` (see `batchalign_ui.run`).
- Don't capture `doc`/`uidoc` at import time (lib modules are cached between clicks); set them inside `run()`.
- Shift+Click = dry run: `EXEC_PARAMS.config_mode` reports what would change, changes nothing.
- Picking: `ISelectionFilter`, catch `OperationCanceledException`.
- Output via `script.get_output()`; `output.linkify(el.Id)` for clickable IDs.
- Always pass a category or class filter to `FilteredElementCollector`.

## Testing
Andrew click-tests in Revit:
- `script.py` edits: picked up on the next click.
- Lib edits and new buttons: Andrew clicks pyRevit Reload (ask Andrew to save first).
- Palette changes: restart Revit.
- Fire tools write run logs to `logs/<tool>/` (gitignored); read the newest one with the `tool-logs` skill instead of asking Andrew to paste it.
- Repo is local only (no GitHub remote): never create pull requests or push; stop at a local commit when Andrew asks for one.
