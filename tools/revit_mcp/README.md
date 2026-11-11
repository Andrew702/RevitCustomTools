# Revit MCP bridge

Lets an AI coding agent (Claude Code or Antigravity) read the model open in Revit and run Python inside Revit. You use it to test CustomTools code against a real model without clicking buttons by hand.

Built by Andrew Hany with Claude Code (commit `e1e81ac`, 2026-11-09). It needs no third-party Revit add-in, only pyRevit's built-in Routes server.

## How it works

```
Claude Code / Antigravity
        │  MCP over stdio
        ▼
tools/revit_mcp/server.py           CPython 3, outside Revit
        │  HTTP + token  →  http://127.0.0.1:48884/claude/...
        ▼
pyRevit Routes server               inside Revit
        │
        ▼
bridge/ClaudeBridge.extension/startup.py   IronPython, runs in Revit API context
        │
        ▼
open document (doc, uidoc, uiapp)
```

- **`server.py`** is a small MCP server. Each tool sends one HTTP request to the bridge and returns the JSON reply as text.
- **`startup.py`** is a pyRevit extension. It registers the `/claude/*` endpoints when Revit starts. pyRevit runs each handler on Revit's API thread, so the code can use the API safely.
- **Security:** the bridge only listens on localhost. At startup it writes a random token to `%APPDATA%\pyRevit\claude_bridge_token` (or reuses the one already there), and `server.py` reads that file. A request without the matching token gets `401 unauthorized`. The token is sent in the query string and in the JSON body. A header alone doesn't work, because pyRevit Routes doesn't pass HTTP headers through to handlers.

## Tools

| Tool | Endpoint | What it does |
|---|---|---|
| `revit_ping` | `GET /ping` | Returns the Revit version and build, the open document and its path, the active view and the Python version. Use it to check the connection. |
| `revit_selection` | `GET /selection` | Lists the selected elements: id, class, category, name and type. |
| `revit_get_elements` | `POST /elements` | Takes a list of integer ids. Returns every parameter and the location (point and rotation, or the curve's start and end) of each element. Doubles come back in internal units (decimal feet) plus the display string. |
| `revit_exec` | `POST /exec` | Runs IronPython code inside a `TransactionGroup` that is **always rolled back**, so the model never changes. |
| `revit_exec_commit` | `POST /exec` (`commit: true`) | Same as `revit_exec`, but keeps the changes if the code raises no error. The agent asks you before every use. |
| `pyrevit_reload` | none | **Disabled.** It returns guidance only. See "Never reload pyRevit" below. |

### Never reload pyRevit while using the bridge

pyRevit Routes creates its `ExternalEvent` handler once, inside the IronPython engine that is running at startup. A pyRevit Reload, whether from the ribbon or from the old `/reload` route, tears that engine down. The next bridge call then raises an unhandled .NET exception (`0xe0434352`) and **Revit crashes**. If Autodesk's crash reporter is broken, Windows shows *"The program can't start because CERDialog.exe is missing"*. The bridge has no `/reload` route for this reason.

- Lib edits: run `import mod; reload(mod)` inside `revit_exec`.
- `script.py` edits: re-read on every button click.
- New buttons, palette edits, bridge edits, or after any pyRevit Reload: **restart Revit**.

### `revit_exec` details

- Code can use `doc`, `uidoc`, `uiapp` and `DB`. It can also import the CustomTools libs from `lib/` and `CustomTools.tab/lib/` directly, for example `import mepalign_core as core`.
- To change elements in a test, open your own `DB.Transaction` inside the code. The surrounding group still rolls it back.
- The reply looks like this:
  ```json
  {"stdout": "...printed text...", "error": null, "result": ..., "committed": false}
  ```
  `error` holds the full traceback if the code raised. Assign any JSON-serialisable value to `result` to get it back as data. Anything else comes back as its `repr()`. Wrap .NET numbers in `int()`/`float()` first: `ElementId.Value` is an `Int64`, and IronPython's `json` can't serialise it, so a dict containing one would come back as a string.

## Setup

1. Install the MCP SDK for the Python that runs `server.py`:
   ```
   pip install -r tools/revit_mcp/requirements.txt
   ```
2. In Revit, open pyRevit **Settings → Routes** and turn on **Routes Server**. The default port is 48884.
3. Add `bridge/ClaudeBridge.extension` as a pyRevit extension, then restart Revit. Don't use pyRevit Reload for this step (see above).
4. The MCP config is already in the repo, in `customtools-kit/.mcp.json` (Claude Code) and `customtools-kit/mcp_config.json` (Antigravity). Both run `python tools/revit_mcp/server.py`.

Optional environment variables:

| Variable | Default | Purpose |
|---|---|---|
| `REVIT_ROUTES_URL` | `http://127.0.0.1:48884` | Where the Routes server listens. Change it if you changed the port. |
| `REVIT_BRIDGE_TOKEN` | read from the token file | Overrides the token. |

## Typical test loop

1. Edit a tool, for example `CustomTools.tab/lib/mepalign_core.py`.
2. Select some elements in Revit and test the logic with `revit_exec`. Reload the edited module inside the snippet:
   ```python
   import mepalign_core as core
   reload(core)
   for eid in uidoc.Selection.GetElementIds():
       el = doc.GetElement(eid)
       print(core.eid_int(el.Id), core.category_name(el), core.type_label(el))
   result = len(list(uidoc.Selection.GetElementIds()))
   ```
3. Read the output or traceback, fix the code, and repeat. The `test-in-revit` skill follows this loop.

## Limitations

- **No interactive UI.** `PickObject`, WPF forms and dialogs would wait for someone to click in Revit. Test the logic in `lib/*_core.py` functions and click the button yourself for the UI part. This is why each `script.py` is kept thin.
- **`script.get_output()` windows aren't captured.** Only `print()` and `result` come back.
- **Only CustomTools libs are importable by default.** To test another extension, add its lib folder to `sys.path` at the start of the snippet.
- **Palette, new-button and bridge changes need a Revit restart.**
- **Snippets run on IronPython 2.7.** Don't use f-strings or other Python 3-only syntax.
- **Each call times out after 120 s.**
- **The bridge works on the active document only.**

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `Cannot reach Revit bridge at ...` | Revit is closed, the Routes Server is off, ClaudeBridge isn't loaded, or the port is different. |
| `HTTP 401 ... unauthorized` | The token doesn't match, or the MCP server is still running an old `server.py` that sent the token only as a header. Reconnect the MCP server (`/mcp`), and check `REVIT_BRIDGE_TOKEN` and the token file. |
| Revit crashes with "CERDialog.exe is missing" | pyRevit was reloaded, and then the bridge was called. Restart Revit. To get proper crash reports back, repair Revit 2025 (Autodesk Access, or Apps & Features → Modify → Repair). |
| `ImportError` or stale code for a lib in `revit_exec` | The module isn't in `lib/` or `CustomTools.tab/lib/`, or you didn't `reload(mod)` after editing it. |
