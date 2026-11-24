# Robustness: transactions, failures, worksharing, IronPython, report

## Run skeleton (`lib/<tool>_ui.py`)
```python
# -*- coding: utf-8 -*-
from __future__ import print_function
import time
from pyrevit import revit, script, forms, EXEC_PARAMS
from Autodesk.Revit import DB
import mepalign_core as mc
import mytool_core as core

TOOL = "My Tool"

def run():
    doc = revit.doc                     # never at import time: lib modules are cached
    uidoc = revit.uidoc
    output = script.get_output()
    dry_run = bool(EXEC_PARAMS.config_mode)          # Shift+Click
    t0 = time.time()

    els = core.get_targets(uidoc)       # handles pre-selection, pick, Esc (returns [] on cancel)
    if not els:
        forms.alert("Nothing to do: select <what>.", title=TOOL)
        return

    plan = core.make_plan(doc, els)     # reads only, no transaction
    if dry_run:
        core.print_plan(output, plan)
        return

    guard = core.DamageGuard(doc, plan.touched_ids())   # baseline (see below)
    collector = mc.FailureCollector()
    tg = DB.TransactionGroup(doc, TOOL)
    tg.Start()
    try:
        result = core.apply_plan(doc, plan, collector)  # its own transactions, per-element isolation
    except Exception:
        tg.RollBack()
        raise
    if result.cancelled:
        tg.RollBack()
    else:
        tg.Assimilate()                 # one undo step
    core.report(output, result, collector, guard.check(doc), time.time() - t0)
```

## Transactions
- One `TransactionGroup` per click → one undo. Inside it, one `Transaction` per logical step or per batch (not per element when there are thousands: see `performance.md`).
- Every transaction gets the failure preprocessor (`mc.start_transaction(doc, name, collector)` sets it, plus `SetClearAfterRollback(True)`). Use that helper rather than writing a new one, so every tool handles failures the same way.
- Check what `Commit()` returns: `DB.TransactionStatus.RolledBack` means the preprocessor rolled the step back. Mark those elements failed with the collected error text.
- Use `SubTransaction` for a risky single operation (a fitting, a connect) so its failure undoes only itself.
- Never leave a transaction open: `try/except` around the body, `RollBack()` in the except, re-raise or record.
- No transactions at all in read-only tools.
- Two kinds of dry run; the spec says which:
  - **Plan-only** (the skeleton above): print the plan, no transactions. Cheap, but it can't show what Revit would refuse.
  - **Model-and-roll-back**: run everything inside the `TransactionGroup`, then `RollBack()` instead of `Assimilate()`. It shows real results (fittings Revit refused, sizing, reducers), which is worth it for tools whose plan can still fail in Revit (Pipe & Size Sprinklers does this). Every element created inside is invalid after the rollback: read ids, names and values into plain data **before** rolling back, or guard each read (see the trap table).

## Failure handling (the "failure popups" bug)
- `mc.FailureCollector` deletes warnings (keeps their text) and rolls back on errors. That prevents popups; the text goes into the report.
- Don't blindly delete warnings that mean damage. If the tool expects none, a collected warning is a finding: show it in the report under "Warnings during run" with the element ids from `msg.GetFailingElementIds()`.
- Typical MEP failures and their usual causes:
  | Message (paraphrased) | Usual cause | Fix in code |
  |---|---|---|
  | Can't create fitting / no fitting in routing preferences | Missing rule, impossible angle, size out of range | Probe routing prefs; check angle and size first; skip + report. |
  | Segment too short / fitting doesn't fit | Edge case G5 | Check the remaining length against the fitting length before the change. |
  | Elements are not connected / connectors not aligned | Connectors not coincident or not opposite | Compute positions; reconnect only coincident pairs. |
  | Element owned by another user | M1 | Check out first (below). |
  | Duplicate instances in the same place | Ran twice, or created on top of an existing element | Idempotency check before creating. |
- Exceptions from the API (`Autodesk.Revit.Exceptions.*`) are .NET exceptions; in IronPython `except Exception as ex` catches them. Record `type(ex).__name__` and the message.

## Damage self-check (Zero damage metric)
Have the tool check its own work instead of relying on the user to notice:
```python
class DamageGuard(object):
    """Baseline of warnings and open connectors around the elements a tool touches."""
    def __init__(self, doc, ids):
        self.ids = set(ids)
        self.warn = self._warn_keys(doc)
        self.open = self._open_ends(doc)

    def _warn_keys(self, doc):
        keys = set()
        for w in doc.GetWarnings():
            ids = sorted(mc.eid_int(i) for i in w.GetFailingElementIds())
            keys.add((w.GetDescriptionText(), tuple(ids)))
        return keys

    def _open_ends(self, doc):
        """(element id, rounded connector position) for unconnected end connectors."""
        out = set()
        for i in self.ids:
            el = doc.GetElement(DB.ElementId(i))   # Int64 constructor in 2025
            if el is None:
                continue
            for c in connectors(el):              # see mep-api.md
                if c.ConnectorType == DB.ConnectorType.End and not c.IsConnected:
                    p = c.Origin
                    out.add((i, round(p.X, 3), round(p.Y, 3), round(p.Z, 3)))
        return out

    def check(self, doc):
        new_warn = self._warn_keys(doc) - self.warn
        new_open = self._open_ends(doc) - self.open
        return new_warn, new_open
```
- `touched_ids` = elements the plan changes **plus** their direct neighbours, so a broken fitting next door is caught. Add ids of elements the run creates before calling `check`.
- `doc.GetWarnings()` is cheap enough once before and once after; don't call it per element.
- The report's first line states the result: "Self-check: OK" or "Self-check: 3 new warnings, 2 new open connectors" with linkified ids.
- If the spec's policy is strict, roll back the group when the check fails (call `check` before `Assimilate`).

## Worksharing
```python
from System.Collections.Generic import List
if doc.IsWorkshared:
    want = List[DB.ElementId]([DB.ElementId(i) for i in ids])
    got = set(mc.eid_int(e) for e in DB.WorksharingUtils.CheckoutElements(doc, want))
    blocked = [i for i in ids if i not in got]    # skip + report with owner name
```
- `GetCheckoutStatus` uses cached data and is only good for reporting; `CheckoutElements` is the real test (per the API docs).
- Include neighbours that will move or regenerate (fittings) in the checkout list; a fitting owned by someone else rolls back your pipe edit.
- Get the owner for the report: `DB.WorksharingUtils.GetWorksharingTooltipInfo(doc, id).Owner`.

## Picking and selection
- `ISelectionFilter` that admits only the in-scope classes/categories (see `mc.AlignableFilter`). Reject `FabricationPart`, insulation, linked elements unless in scope.
- Pre-selection: filter it with the same rules, tell the user how many were ignored and why.
- `uidoc.Selection.PickObjects(...)` inside `try/except OperationCanceledException` (from `Autodesk.Revit.Exceptions`); Esc returns nothing, not an error.
- Linked picks: `ObjectType.LinkedElement`, then `link_inst.GetLinkDocument().GetElement(ref.LinkedElementId)` and `link_inst.GetTotalTransform()`.

## IronPython 2.7 / .NET traps
| Trap | Symptom | Do this |
|---|---|---|
| `str()` on Revit strings | `UnicodeEncodeError` on Arabic or accented names | Never `str()`; use `u"{}".format(x)`. Keep the coding header. |
| `el.Name` on `ElementType`/`FamilySymbol` | `AttributeError` in IronPython | `DB.Element.Name.GetValue(el)`, or `mc.type_label(el)`. |
| `.IntegerValue` | Deprecated | `mc.eid_int(eid)` (uses `.Value`). `DB.ElementId(int)` builds one. |
| `out` parameters | Wrong argument count | They come back as a tuple: `ok, value = UnitFormatUtils.TryParse(...)`. |
| APIs that want `ICollection<ElementId>` | `TypeError: expected ICollection` | `List[DB.ElementId](ids)` from `System.Collections.Generic`. |
| Ambiguous overloads | Wrong overload or `TypeError` | Pass exact .NET types (`DB.XYZ`, `float`), or `Method.Overloads[type1, type2](...)`. |
| Integer division | `3/2 == 1` in Py2 | Write `float(a) / b`, or `//` when you mean integer division. |
| Comparing ElementIds | `is` is always False | `==`, or compare `eid_int` values. Use ints as dict/set keys. |
| Iterating a collector while deleting | Invalid object errors | Materialise ids first (`list(...)`), then delete with one `doc.Delete(List[ElementId])`. |
| Element used after it was deleted or replaced | `InvalidObjectException` | Check `el.IsValidObject`; re-fetch by id. |
| Element created in a group that was rolled back (dry run, error) | Report code throws on even `el.Id`; the user gets a traceback instead of the dry-run report | Keep ids/text, not elements, in result objects; or wrap each read (`try: eid_int(el.Id) except: "(rolled back)"`). Test every report path with Shift+Click. |
| Bare `except:` | Hides the real bug, and catches `SystemExit` | `except Exception as ex:` and record it; never `pass` silently. |
| `print()` per element | Output window crawls; huge runs freeze | Collect rows, print one table at the end. |
| Python `sorted` / `max` on .NET objects | Unpredictable | Sort on plain keys (`eid_int`, floats). |

## Run log (for debugging after the click test)
The report is for the user; the run log is for the next fix. Use the shared `ct_log` (`Extension/CustomTools.extension/lib/ct_log.py`; details in the `tool-logs` skill):
```python
import ct_log
log = ct_log.RunLog(TOOL, TOOL + " V1.0", on=values.debug)   # after the dialog is OK'd
try:
    log(u"run: doc '{}', dry run {}", doc.Title, dry_run)
    ...                                   # pass `log` into lib functions (default: a no-op)
    log.summary(u"result", u"changed {}, skipped {}, FAILED {}", n_ok, n_skip, n_fail)
except Exception:
    log.exc(u"run")
    raise
finally:
    log.close()
    ct_log.print_link(output, log)
```
- One line per decision (a candidate rejected and why, a unit built, a fitting Revit refused with its message); count the expected case, list only the exceptions. A per-element "ok" line makes the log as useless as no log.
- Set `summary("result", ...)` on every exit that matters (done, refused with reason, cancelled); put failure ids in the summary so a reader rarely needs the body.
- Lib functions take `log=None` and default to a no-op, so the planner still runs offline.
- Logging never breaks the tool: `RunLog` swallows its own errors. But arguments are evaluated before the call: don't read invalid elements inside a log call either.

## The report (Clear report metric)
Print once, at the end, in this order:
1. Title line: tool, mode (dry run / applied), elapsed time, counts: `Changed 412 · Unchanged 37 · Skipped 9 · Failed 2`.
2. Self-check result (damage guard).
3. Failed: table of linkified id, category, reason (exception or failure text).
4. Skipped: grouped by reason ("owned by J. Smith: 6", "fabrication part: 3"), each group with one `output.linkify(ids, title="select")` link.
5. Warnings collected during the run.
6. Changed: a compact table, or just a select-all link when it exceeds ~200 rows.
Use `output.print_table`, `output.linkify`, and values formatted with the project's units.
