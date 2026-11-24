---
name: tool-logs
description: Read and write the CustomTools run logs (logs/<tool>/<yyyymmdd-hhmmss>.log, written by EXT/lib/ct_log.py). Use when Andrew reports a click-test result, a bug or odd output from a tool, mentions or pastes a log, or when adding or changing a tool's logging. Read the newest log yourself instead of asking Andrew to paste it.
---

# Tool run logs

Each run of a logging tool writes one compact UTF-8 text file:

```
<repo>/logs/<tool-slug>/<yyyymmdd-hhmmss>.log      (gitignored, newest 30 per tool kept)
```

| Tool | Folder |
|---|---|
| Pipe & Size Sprinklers | `logs/pipe-size-sprinklers/` (dialog checkbox "Write a debug log file", on by default) |
| Distribute Sprinklers | `logs/distribute-sprinklers/` |
| Fire Pipe Sizer | `logs/fire-pipe-sizer/` |

The pyRevit report ends with a "Debug log: <file>" link (Fire Pipe Sizer only has its TaskDialog, so find its log in the folder).

## Reading a run
1. Newest log: `ls -t logs/<tool-slug> | head -3`, or Glob `logs/<tool-slug>/*.log` and take the latest name (names sort by time). If Andrew talks about "the last run" with no tool named, check `ls -t logs/*/ | head`.
2. **Read only the first ~10 lines first** (Read with `limit: 10`): the `#` header and the `## summary` block. Check the time and that it is the run Andrew means; if not, ask before reasoning on it.
3. Stop there when the summary answers the question and shows no failure. Open the rest only when the summary shows `FAILED`, `NOT`, `EXCEPTION`, skipped heads, open ends, a `(no summary…)` line, or Andrew asks about something in it.
4. In the body, search first, then read around the hits: `FAIL|REJECTED|rolled back|EXCEPTION|NOT |skipped|PROBLEM|CENTRE-FED`. Read the whole body (usually under 100 lines) only when the hits don't explain the result.
5. Element ids in a log are only valid for that run's model state. After an undo or re-run they can be gone; for what is really in the model, use the `revit-bridge` subagents.
6. Compare two runs (before / after a change) by reading both; quote the lines that changed in your answer.

## Format
```
# Pipe & Size Sprinklers V2.1 | 2026-11-24 10:32:05
## summary
  result: piped 10/10 heads on 4/4 branches in 'Sketch 1' (side, start end)
  sizing: 3 pipe(s) changed, 26 unchanged
  reducers: 2 placed after tees, 0 slid, 1 FAILED (17877738)
  run: 0 exception(s), 3.5 s
## log
  0.01 run: doc '…', view '…', dry run no; …
  0.01 run: options key=value …
== plan ==
  1.64 plan: …
         (continuation lines are indented)
  6.91 end
```
- `## summary`: written by `close()` under the header (the body is written live, so a crash still leaves it). Ends with `run: N exception(s), T s`. A crashed run shows `result: EXCEPTION in <where>`; a run stopped before its summary was set shows `result: (no summary: stopped early or cancelled)`.
- Leading number: seconds since the run started.
- `== name ==`: sections (room, heads, main, plan, build, branch k of n, sizing, layout, result, model).
- Points: `x,y[,z]` in metres (host coordinates); lengths in mm unless a unit says otherwise.
- Id lists: comma-separated, no IronPython `L`.
- Pipe & Size specifics:
  - `row k s 2269: 17854972@-794, 17854980@-1069 L-arm -2050`: head id @ its tee's position on the branch (mm from the stem); `arm`/`L-arm` = arm-over length along the stem.
  - `schedule: … to change: <id> <heads>h <old>-><new>`: sizing changes. Pipes already right are only counted.
  - `reducer after <tee>: … clear pipe N mm (shrunk to fit)`: reducer placed nearer the tee than the dialog distance.
- Revit messages are de-duplicated; a transaction line appears only when it didn't commit cleanly.

## Writing logs (when adding or changing a tool)
```python
import ct_log                                   # EXT/lib/ct_log.py, Py2/3
log = ct_log.RunLog(u"My Tool", u"My Tool V1.0", on=values.debug)   # after the dialog is OK'd
log(u"run: doc '{}', view '{}', dry run {}", doc.Title, view.Name, u"yes" if dry_run else u"no")
log.section(u"plan")
log(u"plan: {} heads, ids {}", n, ct_log.ids(id_list))
...
log.exc(u"build")                               # in an except block: writes the traceback
log.summary(u"result", u"piped {}/{} heads", piped, total)   # same key again replaces it
log.summary(u"reducers", u"{} placed, {} FAILED ({})", ok, len(bad), ct_log.ids(bad))
log.close(); ct_log.print_link(output, log)     # in a finally / at the end of the report
```
Rules:
- Every exit path that matters sets `summary("result", …)`: done, not done (with the reason), cancelled. Keep the summary to 3–6 lines; ids of failures go in it so the body rarely has to be opened.
- One line per decision, not per step. Merge what belongs together (a branch, its drops and its fittings) into one line.
- Never log the expected case element by element ("already", "ok", "moved 0 mm", "joined, gap 0"): count it, list only the exceptions.
- Always log: inputs and options, rejections with their reason, every failure / rollback with Revit's message, and exceptions with `log.exc`.
- Ids via `ct_log.ids()`, points via `ct_log.xy()` / `ct_log.xyz()` (feet in, metres out).
- Open the log after the dialog is OK'd (a cancelled dialog leaves no file); close it in `finally`.
- Logging must never break a tool: `RunLog` swallows its own errors. Keep it that way.
- Lib modules take `log=None` and default to a no-op (`_nolog`), so pure planning code still runs offline without Revit.
