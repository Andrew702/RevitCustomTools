@AGENTS.md

## Claude Code only
- Plugin skills/agents are namespaced: `/customtools-kit:new-pyrevit-tool`, `customtools-kit:revit-api-reviewer`, etc.
- Permissions live in `.claude/settings.json`; `git push` always asks.
- Before any live Revit model / aec-model-bridge work, load `customtools-kit:revit-bridge`. The main session has no bridge tools; use the `revit-reader`, `revit-auditor` and `revit-writer` subagents.
