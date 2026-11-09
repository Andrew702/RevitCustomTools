@AGENTS.md

## Claude Code only
- Skills and the agent come from the `customtools-kit` plugin, so they are namespaced: `/customtools-kit:test-in-revit`, `customtools-kit:revit-api-reviewer`, etc.
- Permissions live in `.claude/settings.json`. `revit_exec_commit` and `git push` always ask first.
