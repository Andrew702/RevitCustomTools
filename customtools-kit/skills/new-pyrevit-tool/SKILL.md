---
name: new-pyrevit-tool
description: Scaffold a new pyRevit pushbutton in CustomTools (bundle folder, script.py, bundle.yaml, icons, lib core module, palette entry). Use when the user wants a new Revit tool/button.
---

# New pyRevit tool

1. **Gather** (ask only for what is missing):
   - what the tool does;
   - target panel: an existing `*.panel` or a new one;
   - the button name;
   - whether it changes the model. If it does, it gets a Shift+Click dry run.
   - whether it needs selection/picking.
2. **Check the API first.** For every API member you aren't sure about in Revit 2025, follow the `revit-api-reference` skill.
3. **Create the files**, mirroring `Extension/CustomTools.extension/CustomTools.tab/Align.panel/Batch Align.pushbutton/`:
   - `Extension/CustomTools.extension/CustomTools.tab/<Panel>.panel/<Name>.pushbutton/bundle.yaml`:
     - `title:` (use `|-` with a line break for two-line titles);
     - `tooltip: >-` with numbered usage steps and a "Shift+Click: dry run" line if it applies;
     - `author: Andrew Hany`.
   - `script.py`: coding header, a docstring with usage, then `from <tool>_core import run` and `run()`. Nothing else.
   - `Extension/CustomTools.extension/CustomTools.tab/lib/<tool>_core.py`: the logic. Start it with a `run()` that:
     - sets `doc = revit.doc`, `uidoc = revit.uidoc` and `output = script.get_output()` inside the function, never at import time;
     - reads `dry_run = bool(EXEC_PARAMS.config_mode)`;
     - gets the selection or picks with an `ISelectionFilter`, catching `OperationCanceledException`;
     - opens a run log once the inputs are chosen (`log = ct_log.RunLog(u"<Name>", u"<Name> V1.0")` from `EXT/lib/ct_log.py`), sets `log.summary(u"result", ...)` before each exit that matters, and in `finally` calls `log.close()` and `ct_log.print_link(output, log)`; `log.exc(where)` in the except (see the `tool-logs` skill);
     - wraps model changes in a `DB.TransactionGroup` / `DB.Transaction`;
     - prints a report with `output.linkify`.
     Keep planning (pure, plain numbers, `log=None` default) apart from the model changes, so the plan can be tested without Revit. For MEP tools, design it with the `mep-pyrevit-tools` skill first.
   - Icons: copy `icon.png` / `icon.dark.png` from the closest existing button as placeholders, and tell the user to replace them.
4. **Palette:** add `("<Label>", "<Panel>", "<Name>")` to `TOOLS` in `Extension/CustomTools.extension/lib/customtools_palette.py`, under a fitting section; a new panel also gets a `SECTION_ICONS` entry. Keep `HIDE_RIBBON_PANELS` empty (AGENTS.md): Revit refuses `PostCommand` for buttons in hidden panels, so the tile would silently do nothing. Remind the user that palette changes need a Revit restart.
5. **Test:** ask the user to save, click pyRevit Reload, then click-test the new button (normal click and, if it changes the model, Shift+Click). Read the run log it wrote (`tool-logs` skill) rather than asking for a paste.
6. **Summarise:** list the files created and the remaining manual steps.
