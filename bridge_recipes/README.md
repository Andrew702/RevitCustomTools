# Bridge recipes (read-only)

These are saved aec-model-bridge recipes for the `revit-reader` and `revit-auditor` subagents. They cover reads that the typed bridge tools can't do: connectors, connected chains, routing preferences, and rooms, elements and walls in **linked** models.

A recipe is an IronPython 2.7 script with typed params. The bridge enforces `mode: read` (no Transaction, file, process or network access), so a read recipe runs through `revit_recipe_run` **without approval** and can't change the model. That's why the subagents may use recipes even though they can't run free-form Python.

| id | params | answers |
|---|---|---|
| `mep_connectors` | `ids` | connector position, direction, size, connected state, what it joins to |
| `mep_chain` | `id`, `max_hops`, `max_elements` | the connected pipes and fittings around an element (pattern to copy) |
| `pipe_routing_prefs` | `type_id` or `type_name` | elbow, tee and transition rules of a pipe or duct type |
| `rooms_at_point` | `x,y,z`, `level`, `boundary`, `room_id` | rooms in the host model and links containing a point: extents, height limits, outer loop, ordered boundary loops (8 points per line) |
| `elements_in_box` | `x0..z1`, `categories`, `include_links` | elements in the host model and links overlapping a box (obstruction checks) |
| `link_walls_in_box` | `x0..z1` | wall location lines in the host model and links overlapping a box |
| `family_connectors` | `param_filter` | in the open **family document**: every connector parameter (flow, flow configuration, direction, system classification) and the family parameter it is associated to; matching family parameters with formula and value |
| `link_rooms_list` | `level_z`, `tol_ft` | every room on a level (host and links): area (0 = not enclosed), phase, location, point-in-room test; each model's transform and phases |

All coordinates are host-model feet. Link transforms are applied.

## Files
- `<id>.py`: the code. It runs after the bridge prelude, which provides `doc`, `row`, `info`, `summary`, `error`, `eid`, `ename`, `cat_name`, `parse_categories`, `load_params` and `run_main`. Don't use `from __future__` (the loader refuses it). End with `__output__ = run_main(main)`.
- `manifest.json`: the title, description, mode and params of each recipe.

## Registering (after any edit)
The bridge keeps its own copy in the workspace (`Documents\AEC Model Bridge`). This folder is the source of truth. After editing, the leader has `revit-writer` re-save the recipe with `revit_recipe_save`, passing the `id`, `title`, `description`, `mode` and `params` from `manifest.json` and the `.py` file as `code`. Saving only writes files and needs no approval. Saving over an id bumps its version.

To check a recipe after saving, run `revit_recipe_run` with `dry_run: true` (validates the params), then run it for real on a known element.

## Adding a recipe
When a subagent reports under "Obstacles" that it couldn't get some data, add a read recipe here rather than doing the read in the leader. Then add it to `manifest.json`, to the table above, and to the "which recipe" tables in `.claude/agents/revit-reader.md` / `revit-auditor.md`.
