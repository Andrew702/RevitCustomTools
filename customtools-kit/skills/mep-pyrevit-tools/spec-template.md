# Tool spec template

Fill this in chat in phase 3, then stop for approval. Keep it short: one line per item where possible. Delete sections that don't apply, but never the edge-case table or the acceptance checks.

```
## <Tool name>  (panel: <Panel>, button: <Name>)

### Goal
One sentence: what the tool changes or reports, for whom, in which situation.

### User workflow
1. <how they start it: pre-select / pick / whole view / dialog>
2. <what they pick or enter, in which view types>
3. <what they see at the end>
Shift+Click: dry run, changes nothing: <plan-only (prints the plan) | model-and-roll-back (shows what Revit accepts)>.
Run log: logs/<tool-slug>/ with summary lines <result, failures with ids, ...>.

### Scope
- In:  <categories / classes, e.g. Ducts (MEPCurve, round + rect), Duct Fittings>
- Out: <explicitly excluded, e.g. Fabrication parts, flex duct, elements in links>
- Units: reads lengths/flows in project display units (<metric|imperial|both>); internal math in feet.

### Probe findings (phase 2)            [or: Assumptions, if Revit was closed]
- <fact from the live model that shapes the design, with element IDs>

### Behaviour
| Element case | What the tool does |
|---|---|
| <e.g. straight duct, free ends> | <...> |
| <e.g. duct connected to fittings both ends> | <...> |

### Edge cases  (every row from edge-cases.md that is not obviously irrelevant)
| # | Case | Decision | Expected result |
|---|---|---|---|
| G1 | Vertical segment | handle / skip + report / N/A | <...> |

### Failure policy
- Per element: <skip + report | abort whole run>.
- A transaction error rolls back <that element's step | everything>.
- Elements owned by another user: skip + report.

### Acceptance checks  (pass/fail; the click-test list comes from these)
- [ ] Zero damage: no new warnings or open connectors on touched elements + neighbours.
- [ ] One undo restores the model; Esc mid-run leaves it unchanged.
- [ ] <N> elements in under <T> s on <model>.
- [ ] Report shows changed/unchanged/skipped/failed with reasons and linkified IDs.
- [ ] <tool-specific result, e.g. "every selected duct's bottom is at 2700 mm ± 0.5 mm">

### Open questions
- <anything still unknown; the user answers these when approving>
```

## Writing tips
- Express expected results as values someone can check with `revit-reader` (an elevation, a size, a count), not adjectives.
- A case you can't reproduce or don't understand goes under Open questions, not into Behaviour.
- If the probe showed something surprising (a routing preference without a tee, a type with no sizes in range), say what the tool will do about it.
