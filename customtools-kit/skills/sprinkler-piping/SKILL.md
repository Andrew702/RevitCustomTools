---
name: sprinkler-piping
description: Rules for laying out, connecting and sizing fire sprinkler branch piping in Revit with pyRevit - F-shaped room layouts (one stem, one-sided branch lines, tees only, no crosses), arm-overs, tee spacing that leaves room for reducers, NFPA 13 pipe-schedule sizing (Light / Ordinary Hazard, steel), reducer placement after tees, and the Revit fitting traps that break them. Use whenever you design, change, debug or review code or a model that pipes sprinkler heads to a main, sizes sprinkler pipes, places tees/reducers on fire protection pipes, or when a sprinkler piping run fails (tee with two run sizes, reducer rolled back, heads skipped, "can no longer keep the connectivity"), even if the user only pastes a log or a screenshot.
---

# Sprinkler branch piping in Revit

Knowledge from building and fixing the CustomTools piping tools (reference implementation: `CustomTools.tab/lib/sprinklerroom_core.py`, `sprinklerpipe_core.py`, `sprinklersize_core.py`, `fpd_data.py`). It applies to any tool that pipes heads to a main or sizes the result. For general MEP API patterns (connectors, `BreakCurve`, transactions, failure handling) see the `mep-pyrevit-tools` skill; for reading run logs see `tool-logs`.

Design decisions (layout rules, NFPA readings, defaults) go through Andrew, per AGENTS.md. The rules below are the ones he has confirmed; a request that contradicts one is a decision to confirm, not to assume.

## 1. Layout: the F
A room is piped as an **F**: one **stem** (the room's cross main) joined to the main by **one tee**, and **branch lines** that all leave the stem on **one side**. The last branch line turns off the stem's end on an **elbow** (the top of the F).

- **Tees only, never crosses, never a branch fed from its middle.** A branch line is collected from one end. Andrew removed the centre-stem / cross option on purpose: one-sided branches are what he builds. A plan with heads on both sides of the stem is rejected, not "fixed" with a cross.
- **At most 8 heads on a branch line** (NFPA 13 pipe schedule, heads on one side of a cross main). A layout that needs more is refused with the reason, not piped with a warning. Before refusing a whole layout, make sure the 9th head didn't come from merging a lone head in (see 2): leave it on its own branch instead.
- **Candidates** (frame: s along the main, t across it; the room is on one side):
  - *side*: stem across the main, between a side wall and the nearest head column; branch lines parallel to the main.
  - *along*: stem along the main, between the wall facing the main and the first head row; branch lines across the main; a feed pipe joins the stem's end on an elbow.
  - Try both ends of each; choose the most heads piped, then the least pipe. Report every rejected candidate with its reason: when nothing fits, that list is how the user fixes the room.
- **Preconditions worth refusing early:** the main must run outside the room or along its edge (heads on both sides of it = wrong main), and the head grid must be square to the main (within about 1 deg).
- **Rows**: heads within the row tolerance (about 300 mm) along the stem share a branch line. A head a little off its line is snapped onto it (moved) if allowed; further off it gets an **arm-over**.

## 2. Staying inside the room
- Every new pipe stays inside the room with a wall clearance (about 75 mm to the pipe centreline, more for big stems). Only the feed may cross the room's wall, and only through rooms that are allowed (the room the main runs in).
- A head whose straight branch or arm-over would leave the room gets an **L-shaped arm-over**: from a tee on the branch, along the stem direction to the head's line, then across to the head. Search the tee position from the head inwards.
- A **lone head** (alone on its own branch) joins the nearest branch line of 2+ heads when that fits: straight arm-over first, else an L. Only merge when the target still has fewer than 8 heads and its existing tees still meet the spacing for its new (bigger) size.
- Arm-overs longer than **610 mm** (unsupported, steel) need a hanger: report them.

## 3. Elevations
- Branch elevation = main's centreline: the stem tees straight into the main.
- Otherwise a **riser** joins them: the difference must be at least min straight + main/2 + stem diameter, or there is no room for the fittings. Refuse smaller differences with that number.
- Use `Level.ProjectElevation` for z, never `Level.Elevation` (linked levels can be ~240 m off here).

## 4. Tee spacing (the reducer has to fit)
Two clearances, and mixing them up is what caused the "tee with two run sizes" bug:

- **Fitting clearance** (always): min straight pipe + fitting body (about one pipe diameter). Between any two junctions on a pipe, and from the main's tee.
- **Reducer spacing** (only when sizing will place reducers): two tees on a pipe of diameter D (the schedule size at that point) need about **4.5·D + 25 mm + 50 mm** centre to centre: a tee body each side (~D each), the reducer (~2D), the tee growing to the larger size (~0.5D), the shortest clear spool (25 mm) and pipe left past the reducer (50 mm). For OH: ~190 mm on 25 mm pipe, 255 on 40, 300 on 50.
- **Where tees can move** (arm-over tees), first try reducer spacing **plus the dialog's reducer distance** (150 mm), then fall back to the bare minimum. A tee that can slide toward the stem should, rather than squeezing the reducer.
- **Exempt: the first tee from the stem junction** (t = 0). The pipe from the stem to the first head tee carries the whole branch, so it is the biggest size and never needs a reducer; requiring reducer spacing there just drops the nearest head column.
- **No reducers** ("don't size", or reducer distance 0): fitting clearance only. Spacing for reducers that will never exist pushes heads out for nothing.
- Heads on straight drops can't move: if they are too close, they are skipped and reported, never silently squeezed.

## 5. Sizing: NFPA 13 pipe schedule
- Walk the piping network as a tree from the root pipe (the one at the main's tee), stopping at the root's inlet so nothing upstream is counted. Count heads downstream of each pipe and size it from the table in `references/nfpa-schedule.md`, then snap to the nearest size the pipe type has.
- Size only the new pipes; **never resize the main**. Report that it now feeds N more heads.
- A loop (grid, looped main) makes the schedule invalid: refuse, the schedule needs a tree.
- Report the hazard used and the pipe-schedule limits (465 m² per system, or larger with 3.4 bar residual at the highest head; never new Extra Hazard).

## 6. Reducers after tees
When a tee's two run pipes differ in size:
- The tee keeps the **larger** size through its run; the smaller pipe gets a **reducer** a distance along it, joined to the tee by a short **spool** of the larger size. A tee with two run sizes (reducing run) is not acceptable.
- The distance is the dialog's (150 mm) when the pipe is long enough, else **shrunk to fit**, down to a bare minimum: at least 25 mm of clear spool and 50 mm of pipe past the reducer, with the tee's growth budgeted. Shorter than that Revit refuses the fitting.
- Signs it was too tight: Revit's "The family is connected in a network and can no longer keep the connectivity", "only N mm of pipe after it", or a tee left with two run sizes. The fix is upstream: plan the tees further apart (section 4), not a cleverer reducer.
- Reducers Revit drops straight onto another fitting are slid back the same way; if there is no room, keep them and report them (they must still appear in the "not placed" list).
- Collapse reducers a fitting can do without (e.g. an elbow joining two pipes resized to the same size).

## 7. Revit API traps (each one cost a failed click test)
- **Junctions**: break the run with `PlumbingUtils.BreakCurve`, then `doc.Create.NewTeeFitting(run1, run2, branch)`. Connectors go stale after every change: re-read them from the elements.
- **Stem end**: the last stem piece feeds only the last branch; resize it to the branch size before the end elbow, so the elbow joins equal sizes.
- **Tee families** may resize all ports with one: after setting the run port, check the other ports still match their pipes, else roll back that reducer.
- **Routing preferences** must have a Transition (reducer) family, or no reducer can be placed: check before piping and say how to add one. Tap pipe types make taps, not tees; a centre-fed branch at the main's elevation can't use taps.
- **Reducers off their axis**: some families sit offset; centre them via their offset parameters or report them.
- **Dry runs** (Shift+Click) roll back a `TransactionGroup`: every element created inside is invalid afterwards and reading even `.Id` throws. Read ids/names before the rollback, or guard every read (the report's `_el_link` pattern).
- One `TransactionGroup` per run (one undo), one `Transaction` per branch so a failed branch rolls back alone.

## 8. Debugging a run
1. Read the newest run log's summary (`tool-logs` skill): result, skipped heads, reducers FAILED with ids, exceptions.
2. For a layout question, find the candidate and row lines: each head is `id@t` (its tee's distance from the stem, mm). Two tees closer than the spacing in section 4 explain a reducer failure.
3. **Replay the room offline** before changing code or asking for a click test: `scripts/replay_room.py` (below) runs the real planner on the room from the log and prints every tee gap against the required spacing.
4. For what is really in the model now, use the `revit-bridge` subagents, not the log (ids in a log are only valid for that run).

### Offline replay
```bash
python -I customtools-kit/skills/sprinkler-piping/scripts/replay_room.py <room.json>
python -I customtools-kit/skills/sprinkler-piping/scripts/replay_room.py --grid 10 3
```
`<room.json>` holds the outline, heads, main and options; build it from the log's `room: outline mm`, `heads:` and `main:` lines (see `scripts/examples/sketch1_room.json`). The output lists each candidate, its rows and every tee gap marked OK / TIGHT against the reducer spacing. Re-run it after a planner change: it is the cheapest check there is.

## 9. Changing a piping tool: checklist
- Confirm new rules with Andrew first (one round of questions, recommended option first).
- Keep the planner pure (plain numbers in feet, room as callables) so the replay script keeps working.
- Replay the reference room and the grids (`--grid 4 3`, `10 3`, `10 10`) before and after.
- Edit hook on every `.py`; `customtools-kit:revit-api-reviewer` on the diff.
- Ask Andrew to save, pyRevit Reload, then click-test a normal run **and** a Shift+Click dry run (dry runs have their own failure modes, section 7).
