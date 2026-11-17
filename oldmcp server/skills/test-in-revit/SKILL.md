---
name: test-in-revit
description: Test a CustomTools tool or lib function against the live Revit model through the revit MCP bridge (reload, run rolled-back, read output, fix, repeat). Use after writing or changing tool code, or when debugging a tool error.
---

# Test in Revit

1. Run `revit_ping`. If it fails, tell the user what is needed and stop:
   - Revit is open with a project;
   - the pyRevit Settings → Routes Server is on;
   - `ClaudeBridge.extension` is loaded;
   - Revit has been restarted since the Routes Server was turned on.
2. **Check `io_safe` in the ping result before any pyRevit reload.**
   - `io_safe: true`: reloading is safe.
   - `false` or missing: Revit is running an old ClaudeBridge, and a reload would crash Revit on the next bridge call. Ask the user to restart Revit first.
   - To pick up lib edits, call `reload(module)` inside `revit_exec` (see step 4). This is the cheapest option.
   - `script.py` edits are re-read on every click.
   - New buttons: ask the user to save, then call `pyrevit_reload`. It waits until the bridge is back.
   - Palette edits or bridge edits need a Revit restart. Ask the user to restart.
3. Run `revit_selection` to see what the user has selected. If the test needs particular elements and nothing suitable is selected, ask the user to select some.
4. **Exercise the logic with `revit_exec`.** It always rolls back.
   - Import the lib module and call its non-UI functions directly. For example:
     ```python
     import mepalign_core as core
     reload(core)  # IronPython 2: pick up lib edits without reloading pyRevit
     ids = list(uidoc.Selection.GetElementIds())
     els = [doc.GetElement(i) for i in ids]
     t = DB.Transaction(doc, "test"); t.Start()
     # ... call core functions, print results ...
     t.Commit()   # committed inside the group, the group is still rolled back
     ```
   - UI calls can't be driven over the bridge: `PickObject`, `forms.*` dialogs and `script.get_output()` windows. Test the core functions and pass the elements in.
   - Print the before and after values (locations, parameters) to prove the behaviour.
5. If you get a traceback, fix the code and repeat from step 4.
6. Report what was tested, on which element IDs, and the results.
7. Tell the user to do one final manual click-test of the actual button, for the UI flow.

Never call `revit_exec_commit` unless the user explicitly asks you to change the model.
