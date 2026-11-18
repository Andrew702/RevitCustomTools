@AGENTS.md

## Claude Code only
- Skills and the agent come from the `customtools-kit` plugin, so they are namespaced: `/customtools-kit:new-pyrevit-tool`, `customtools-kit:revit-api-reviewer`, etc.
- Permissions live in `.claude/settings.json`. `git push` always asks first.
- Plugin setup, once per clone. Run these from the repo root. They write the clone's absolute path to the gitignored `.claude/settings.local.json`, because a directory marketplace needs an absolute path and the shared settings must not hold a machine-specific one:
  `claude plugin marketplace add "<absolute repo path>" --scope local`, then `claude plugin install customtools-kit@customtools-local --scope local`. The plugin is read in place from `./customtools-kit`.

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
