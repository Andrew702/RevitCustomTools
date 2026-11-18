@AGENTS.md

## Claude Code only
- Skills and the agent come from the `customtools-kit` plugin, so they are namespaced: `/customtools-kit:new-pyrevit-tool`, `customtools-kit:revit-api-reviewer`, etc.
- Permissions live in `.claude/settings.json`. `git push` always asks first.
- Plugin setup, once per clone: see step 5 of "Setup" in `AGENTS.md`. The plugin is read in place from `./customtools-kit`.

## Revit MCP team (aec-model-bridge)
The main session is the team leader: Opus normally, or Sonnet as the backup (pick Sonnet in the model picker; the same rules apply). Two read-only Sonnet subagents in `.claude/agents/` do the cheap work:
- `revit-reader`: model queries such as counts, element lists, parameters, selection, levels, views, sheets and schedules, plus verification after a change.
- `revit-auditor`: warnings, clashes, joins, MEP connectivity, QAQC rule packs, audits and snapshot diffs.

Leader rules:
- Delegate simple read-heavy bridge work to these agents. Run independent ones in parallel. Don't call bulk read or audit tools yourself when a subagent can do it.
- Brief each one with the exact scope (category, level, view, element IDs) and a single question.
- Keep for yourself: interpreting results, design decisions, `plan_actions`, `execute_plan`, pyRevit code changes, and anything ambiguous.
- After an approved `execute_plan`, send `revit-reader` to verify the result.
- If a subagent's "Obstacles Encountered" section isn't "None", resolve that before you act on its data.
- One question per brief. Split a multi-part need into several agents and run them in parallel.
- Both agents can run the read-only **recipes** in `bridge_recipes/` through `revit_recipe_run`, with no approval needed. The recipes cover connectors (`mep_connectors`), connected chains (`mep_chain`), routing preferences (`pipe_routing_prefs`), and rooms, elements and walls in linked models (`rooms_at_point`, `elements_in_box`, `link_walls_in_box`). See `bridge_recipes/README.md`.
- When an agent reports a data gap, fill it by adding or extending a recipe there and re-saving it with `revit_recipe_save`. Don't run the read yourself. `revit_execute_python` in read mode is the leader's last resort; with it, return text through `__output__`, because `print()` output comes back UTF-16 garbled.
