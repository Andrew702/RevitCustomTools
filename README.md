# CustomTools for Revit (pyRevit)

A pyRevit extension for **Revit 2025** that automates repetitive MEP and fire-fighting work: aligning components, tagging pipes, laying out and sizing sprinklers, and catching problems before they happen. It is built and maintained with its own **Claude Code agent kit**.

## Tools

| Panel | Tool | What it does |
|---|---|---|
| Align | **Batch Align** | Aligns the matching face of many elements (ducts, dampers, fittings) to one reference and locks them to it |
| Align | **Batch Align Orient** | Same, but first turns every component to face the same way as the anchor (any angle, mirrored ones flipped) |
| Align | **Check Refs** | Lists which families have left/right/front/back/centre references set, so alignment matches faces exactly |
| Annotate | **Pipe Smart Tag** | Tags pipes close to the pipe without overlaps, choosing the right tag for each piping system |
| Fire | **Distribute Sprinklers** | Lays out pendent or upright heads inside rooms of the linked architectural model at NFPA 13 standard-spray spacing for the selected hazard class |
| Fire | **Pipe and Size Sprinklers** | Pipes a room's free sprinkler heads to a main, then sizes the pipes by the NFPA 13 pipe schedule |
| Levels | **Check Levels** | Finds MEP elements that would disconnect if a level moves, before you move it |
| Measure | **Measure Polyline / Rectangle** | Quick area and perimeter checks by clicking corners, in plans, sections and elevations |
| Selection | **Advanced Filter** | Narrows a selection by family, type and conditions |
| Palette | **Open Palette** | A dockable panel with the align, filter, measure, find-text and selection-history tools |

## How it's built
- **Runtime:** IronPython 2.7 inside pyRevit. Shared logic lives in `lib/<tool>_core.py`, and each button's `script.py` stays thin.
- **Agent kit (`customtools-kit/`):** a Claude Code plugin with:
  - skills for creating a new pyRevit tool, Revit API reference, NFPA 13 sprinkler design and piping, reading tool logs, and shipping a tool
  - a `revit-api-reviewer` subagent
  - hooks that check every edited `.py` and `bundle.yaml`
- **Live-model access:** read-only recipes in `bridge_recipes/` let the agent inspect a live model (rooms, MEP connectors, routing preferences) through separate reader, auditor and writer subagents. The main session never edits the model directly.
- **Rules for the agent** (`AGENTS.md`): every design decision is confirmed with me first: geometry, NFPA interpretations, defaults and scope. Plans open with an explicit assumptions list.

## Install
1. Install [pyRevit](https://github.com/pyrevitlabs/pyRevit).
2. Add this repo's `Extension/` folder as a custom extension path (pyRevit → Settings → Custom Extension Directories), then reload.
3. A **CustomTools** tab appears in Revit 2025.
