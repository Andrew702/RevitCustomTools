---
name: project-setup
description: Machine/clone setup for CustomTools (Revit 2025, pyRevit, plugin registration, edit hook, VS Code stubs, API-reference rebuild) and how the customtools-kit plugin is wired for Claude Code and Antigravity. Use when setting up, when one of those isn't working, or before changing skills, agents or hooks.
---

# CustomTools setup

None of this lives in the repo. The extension needs no third-party Python packages.

## Run the tools in Revit (required)
1. Install **Revit 2025** (code targets the 2025 API).
2. Install **pyRevit** as a master clone at `%APPDATA%\pyRevit-Master` (IronPython 2.7 + `pyrevit` lib; CLI `bin/pyrevit.exe`, not on PATH).
3. pyRevit Settings → **Custom Extension Directories** → add `<repo>\Extension`, then Reload. Stored in `%APPDATA%\pyRevit\pyRevit_config.ini` (`userextensions`). Restart Revit to bring up the palette.

## Agent harness (required)
4. **Python 3** on PATH as `python`. The edit hook runs `python tools/hooks/check_py.py` after every edit.
5. **Claude Code:** register the plugin once per clone, from the repo root. This writes the clone's absolute path to the gitignored `.claude/settings.local.json` (a directory marketplace needs an absolute path, so it can't go in shared settings).
   ```
   claude plugin marketplace add "<absolute repo path>" --scope local
   claude plugin install customtools-kit@customtools-local --scope local
   ```
   **Antigravity:** loads `customtools-kit` through `.agents/plugins.json`. Nothing to run.

## Live model bridge (optional)
See the `revit-bridge` skill, section "Install".

## Rebuild the API reference skill (optional)
6. Install the .NET SDK, then `dotnet tool install --global dll2llm`.
7. `python tools/gen_api_skill.py` reads `RevitAPI.dll` / `RevitAPIUI.xml` from `C:\Program Files\Autodesk\Revit 2025`; pass `--revit <dir>` otherwise. The `revit-api-reference` SKILL.md header is the `SKILL_HEAD` template in that script: edit it there, not only in SKILL.md.

## Editor (optional)
8. VS Code + Python extension (Pylance) reads `extraPaths` from `.vscode/settings.json`. Revit API completions expect stubs at `E:/Revit_Extensions/_stubs`; edit that path if yours differ.

## How the agent kit is wired (Claude Code + Antigravity)
`AGENTS.md` is the shared project instructions: Antigravity reads it directly, `CLAUDE.md` imports it.
Skills, agents and hooks live in **one plugin folder, `customtools-kit/`**, loaded in place by both harnesses:
- `skills/`, `agents/`: shared. Edit them here only.
- `.claude-plugin/plugin.json`, `hooks/hooks.json`: Claude Code stubs.
- `.antigravity-plugin/plugin.json`, `hooks.json`: Antigravity stubs.
- The hook stubs only point at `tools/hooks/check_py.py`. Change logic in that script, not the stubs.
- Loaders: `.claude-plugin/marketplace.json` + `.claude/settings.json` plus the one-time local registration (step 5) for Claude; `.agents/plugins.json` for Antigravity.
- Exception: the Revit bridge subagents (`revit-reader`, `revit-auditor`, `revit-writer`) live in `.claude/agents/`. They are Claude-only (`model: sonnet`, inline `mcpServers`, MCP tool names); plugin agents can't carry `mcpServers`.
- `ship-tool` has `disable-model-invocation: true`: only `/customtools-kit:ship-tool` starts it.
