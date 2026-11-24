---
name: mep-pyrevit-tools
description: Engineer robust pyRevit tools for mechanical/MEP models (ducts, pipes, plumbing and drainage, fire protection piping, their fittings, accessories and annotation) in CustomTools. Covers understanding the request, probing the live model, a spec the user approves before coding, MEP API patterns, failure handling, IronPython/.NET traps, performance on large workshared models, and an edge-case test checklist. Use when designing, writing, fixing, or speeding up any tool that edits, sizes, or annotates MEP elements.
---

# Robust MEP pyRevit tools

This skill is about **coding tools that work under most conditions**, not about engineering design. The usual failures it exists to prevent:
- the tool does not do what the user meant, because the agent coded from a partial picture;
- it is slow on a real (large, workshared) model;
- it throws failure popups or leaves the model damaged (open connectors, deleted fittings, new warnings);
- IronPython/.NET quirks break it at runtime.

Follow the phases in order. Do not skip phase 3: **no code before the user approves the spec**, even for "small" tools. Fixes to an existing tool get a short spec too (what is wrong, the intended behaviour, the edge cases it touches).

Reference files in this folder (read the ones the phase points to):
- `spec-template.md`: the spec you write in phase 3.
- `edge-cases.md`: the MEP edge-case matrix. Every spec and every test pass uses it.
- `mep-api.md`: connectors, fittings, sizes, elevations, slopes, systems, units, annotation.
- `robustness.md`: transactions, failure handling, worksharing, IronPython/.NET traps, the report.
- `performance.md`: budgets for large models and the patterns that meet them.

## Phase 1: Understand the request
Restate the tool in one sentence, then list what is still unknown. Ask (one AskUserQuestion round, at most 4 questions) about whatever the request leaves open, typically:
- which elements are in scope (ducts, pipes, flex, fittings, accessories, equipment, terminals, fixtures) and which are explicitly out;
- how the user picks them (pre-selection, pick, whole view, whole system) and in which view types (plan, section, 3D);
- what "correct" looks like after the run, ideally as a before/after example from their model;
- what to do with an element the tool can't handle: skip and report, or abort everything.

## Phase 2: Probe the live model (when Revit is open)
Look at the user's real elements before designing; the API reference alone does not show their families, routing preferences or parameter values. Follow `CLAUDE.md`: delegate reads to subagents, run independent ones in parallel, one question per brief.
1. Ask the user to select representative elements (one of each case they care about), then send `revit-reader` to report the selection with category, class, family/type, system type, size parameters, reference level and elevation parameters.
2. In parallel, as needed:
   - `revit-reader` with recipe `mep_connectors` on those IDs: connector shapes, sizes, directions, what each is connected to.
   - `revit-reader` with recipe `mep_chain` on one element: what the network around it looks like (fitting types, taps, accessories).
   - `revit-reader` with recipe `pipe_routing_prefs` on each pipe/duct type: which elbow/tee/transition the API will create, and the size range.
   - `revit-reader` with `revit_get_context`/document info: display units (metric or imperial), worksharing on or off.
3. If a subagent reports a gap, add or extend a read recipe in `bridge_recipes/` (see its README). Don't do the read yourself.
4. Write down the findings that change the design (e.g. "duct types use mitered elbows only", "model is imperial", "taps are used, not tees"). They go into the spec.

If Revit is closed, say so, ask the user for these facts instead, and mark them as assumptions in the spec.

## Phase 3: Spec, then stop
Fill in `spec-template.md` in chat (concise; tables over prose). It must contain:
- the edge-case table from `edge-cases.md`, every row marked *handle* (with expected result), *skip + report*, or *N/A*;
- measurable acceptance checks (see "Quality bar" below);
- the failure policy and the dry-run behaviour.

Then **stop and ask the user to approve or correct it.** Code starts only after a clear yes. If the user changes scope later, update the spec first.

## Phase 4: Design
- API members: confirm every one you aren't sure of with the `revit-api-reference` skill. Pattern code is in `mep-api.md`.
- Structure (from `AGENTS.md`): thin `script.py`; logic in `lib/<tool>_core.py` (pure planning + model changes) and `lib/<tool>_ui.py` (picking, dialogs, report). Scaffold a new button with the `new-pyrevit-tool` skill.
- **Plan, then apply.** Read everything first into plain Python data (ids, points, sizes); decide every change in a plan; only then open transactions and apply. The dry run (Shift+Click) prints the plan and stops. This also keeps reads out of transactions, which is faster.
- Pick the algorithm against `performance.md` budgets before writing it. No O(n²) loops over elements above a few hundred.
- Reuse what exists in `lib/`: `mepalign_core` (`eid_int`, `FailureCollector`, `start_transaction`, connector helpers), `sprinklersize_core` (network walk, available sizes, fitting resize). Import, don't copy, unless the helper needs to change for everyone.

## Phase 5: Code
Write to the rules in `robustness.md` and `performance.md`. Non-negotiables:
- one `TransactionGroup` per click, assimilated on success, rolled back on error or cancel, so the user gets **one undo**;
- a failure preprocessor on every transaction: no modal popups; warnings collected for the report; errors roll back that step and are reported;
- per-element isolation: one bad element is skipped and reported, it never kills the run (unless the spec's failure policy says abort);
- worksharing: check out (or check ownership of) what you will change before changing it; skip and report what you can't get;
- a progress bar for anything that can exceed ~2 s, and Esc-to-cancel respected;
- the report described in `robustness.md`.
The edit hook checks syntax and Py2/Py3 compatibility; fix whatever it reports.

## Phase 6: Self-review
Before handing over:
- walk the approved edge-case table against the code and say, row by row, where each case is handled;
- run the `customtools-kit:revit-api-reviewer` agent on the diff;
- estimate the runtime for the largest case in the spec from the loop structure (how many API calls per element).

## Phase 7: Click-test and verify
1. If the bridge is up, have `revit-auditor` take a `snapshot_take` and record warnings for the test area before the user clicks.
2. Give the user a numbered click-test list built from the edge-case table (only *handle* and *skip* rows), largest-selection case included. Remind them: lib edits need pyRevit Reload (save first); palette edits need a Revit restart.
3. After the run, send `revit-auditor` to check the touched elements: `revit_warnings_delta`, open connectors / disconnected elements (`graph_audit_disconnected`, `revit_mep_check_elements`), and `snapshot_diff` against the baseline. Send `revit-reader` to confirm the intended values (sizes, elevations, tags) on a sample of elements.
4. Compare with the acceptance checks. Any miss goes back to phase 4 with the finding, not a guess.
5. When everything passes, ship with the `ship-tool` skill.

## Quality bar (what the acceptance checks measure)
Every spec states these as pass/fail checks; tune the numbers per tool:
| Metric | Default target |
|---|---|
| Zero damage | No new warnings, no new open connectors, no fittings deleted that the plan did not delete, on the touched elements and their direct neighbours. The tool checks this itself and reports it (see `robustness.md`). |
| One clean undo | One TransactionGroup per click. A cancel or error leaves the model exactly as before. |
| Speed at scale | 1,000 elements in under 15 s on a workshared model; collection and planning under 1 s per 1,000 elements. Read-only tools: 5,000 elements in under 10 s. |
| Clear report | Counts of changed / unchanged / skipped / failed, each skip and failure with a reason and a linkified ID, the self-check result, and the elapsed time. |
| Dry run | Shift+Click prints the full plan and changes nothing. |
