@AGENTS.md

## Claude Code only
- Skills and the agent come from the `customtools-kit` plugin, so they are namespaced: `/customtools-kit:new-pyrevit-tool`, `customtools-kit:revit-api-reviewer`, etc.
- Permissions live in `.claude/settings.json`. `git push` always asks first.
