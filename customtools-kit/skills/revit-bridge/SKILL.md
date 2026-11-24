---
name: revit-bridge
description: Rules for any live Revit model work through aec-model-bridge (model reads, audits, probing before a tool spec, verifying a click test, bridge recipes, model changes). The bridge is not loaded in the main session; it runs only inside the revit-reader, revit-auditor and revit-writer subagents.
---

# Live Revit model through aec-model-bridge

The main session has **no bridge tools**. The bridge server starts inside each subagent (inline `mcpServers` in `.claude/agents/*.md`, copied from `.mcp.json`) and stops when it finishes. If you edit `.mcp.json`, mirror the change in those three agent files.

## The team
The main session is the leader (Opus, or Sonnet as backup; same rules). Sonnet subagents:
- `revit-reader` (read-only): counts, element lists, parameters, selection, levels, views, sheets, schedules, post-change verification.
- `revit-auditor` (read-only): warnings, clashes, joins, MEP connectivity, QAQC rule packs, audits, snapshot diffs.
- `revit-writer`: saves recipes, drafts plans (`plan_actions`), runs `execute_plan` only after Andrew approves, last-resort `revit_execute_python`.

Leader rules:
- Brief each agent with the exact scope (category, level, view, element IDs) and **one** question. Split multi-part needs into several agents and run independent ones in parallel.
- Keep for yourself: interpreting results, design decisions, deciding what a plan does, pyRevit code changes, anything ambiguous.
- If a subagent's "Obstacles Encountered" isn't "None", resolve that before acting on its data.
- After an approved `execute_plan`, send `revit-reader` to verify the result.

## Recipes (`bridge_recipes/`)
Read-only IronPython recipes run through `revit_recipe_run` with no approval: `mep_connectors`, `mep_chain`, `pipe_routing_prefs`, `rooms_at_point`, `elements_in_box`, `link_walls_in_box`, `link_rooms_list`, `family_connectors`. See `bridge_recipes/README.md`.
- When an agent reports a data gap, add or extend a recipe there (you write the `.py` + `manifest.json` entry), then send `revit-writer` to save it with `revit_recipe_save` and test-run it. Never do the read yourself.
- New recipe → also add it to the "which recipe" tables in `revit-reader.md` / `revit-auditor.md`.

## Model changes (approval flow)
1. Decide the change; brief `revit-writer` to `plan_actions` it. Keep plans short: one-sentence `review.summary`, minimal script, one small step per plan, verify separately with a `mode='read'` script. Large batches froze Revit.
2. STOP. Andrew approves in the Revit panel (Plans view) or on the command line (below). Neither you nor the agent can approve.
3. Only after Andrew's go-ahead, resume `revit-writer` (SendMessage) with the plan_id and "approved by Andrew". Then verify with `revit-reader`.
- If `revit_get_context` reports `server.dev_mode` true, write tools run without a plan; confirm with Andrew before any write.
- `revit_execute_python`: read mode is the last resort; return text through `__output__` (`print()` comes back UTF-16 garbled).

## Facts
- Lengths are decimal feet. The bridge can only touch `Documents\AEC Model Bridge` and `C:\RevitProjects`. Plans go to the first allowed dir, so `Documents\AEC Model Bridge` stays first in `MCP_REVIT_ALLOWED_DIRECTORIES` (the panel reads `...\plans`).
- CLI approve: `C:\ProgramData\AECModelBridge\python\python.exe -m revit_mcp_server.approve_cli approve <plan_id>` with `MCP_REVIT_WORKSPACE_DIR` and `MCP_REVIT_ALLOWED_DIRECTORIES` set as in `.mcp.json` (or `--workspace`). The `aec-model-bridge-approve` on PATH (Python312) reads a different folder.
- Panel says "plan content does not match its stored hash" → the installed `revit_mcp_server` is older than the one the MCP server runs. Update/reinstall AEC Model Bridge and restart Revit; meanwhile use the CLI approve.
- Each bridge connection binds to one Revit process. After a Revit restart, `execute_plan` fails with "session changed or closed"; a fresh subagent run reconnects.
- The bridge never reloads pyRevit; extension code still needs the click-test steps in AGENTS.md.
- Read-only typed tools need Revit open. Run from the installer's Python (`python.exe -m revit_mcp_server`); the `Scripts\*.exe` launchers exit silently.

## Install (once per machine)
1. Install **AEC Model Bridge** to `C:\ProgramData\AECModelBridge\` (MCP server Python + Revit panel).
2. Create `Documents\AEC Model Bridge` (holds `plans\`) and `C:\RevitProjects` if used.
3. `.mcp.json` and the three agent files hard-code `C:\Users\user22.DOMAIN\...`; edit those paths on another machine or account.
