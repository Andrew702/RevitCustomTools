---
name: ship-tool
description: Finalize CustomTools changes - Revit-specific review, bundle/icon/palette checks, then a git commit. Use when the user says the tool is done, or asks to commit/ship.
---

# Ship tool

1. Run `git status` and `git diff` to see what changed.
2. Hand the diff to the **revit-api-reviewer** agent (Claude Code: `customtools-kit:revit-api-reviewer`; if your harness has no subagents, apply the checklist in `customtools-kit/agents/revit-api-reviewer.md` yourself) and fix any real issues it finds. Ask the user about anything that is a judgement call.
3. Check each pushbutton that was added or changed:
   - `bundle.yaml` has `title`, `tooltip` and `author`;
   - `icon.png` and `icon.dark.png` exist;
   - `script.py` is thin;
   - new buttons are listed in `TOOLS` in `lib/customtools_palette.py`.
4. If the bridge is up, run a quick `test-in-revit` skill pass for any changed lib functions that haven't been tested since the last edit.
5. Commit with a message like `Add <Tool>: <what it does>` or `Fix <Tool>: <bug>`. Stage specific paths, never `git add -A` blindly. Don't push unless asked.
6. Report the commit hash and anything the user still has to do by hand, such as replacing icons or restarting Revit for palette changes.
