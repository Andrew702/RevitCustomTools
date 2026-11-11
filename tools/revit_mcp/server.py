"""MCP server bridging Claude Code to a running Revit via pyRevit Routes.

Talks to bridge/ClaudeBridge.extension (endpoints under /claude/).
Config (env vars, all optional):
  REVIT_ROUTES_URL   default http://127.0.0.1:48884
  REVIT_BRIDGE_TOKEN default: read from %APPDATA%/pyRevit/claude_bridge_token
"""
import json
import os
import urllib.error
import urllib.parse
import urllib.request

try:  # mcp SDK 2.x
    from mcp.server.mcpserver import MCPServer as FastMCP
except ImportError:  # mcp SDK 1.x
    from mcp.server.fastmcp import FastMCP

BASE = os.environ.get("REVIT_ROUTES_URL", "http://127.0.0.1:48884").rstrip("/")
TOKEN_FILE = os.path.join(os.environ.get("APPDATA", ""), "pyRevit", "claude_bridge_token")
TIMEOUT = 120

mcp = FastMCP("revit")


def _token():
    tok = os.environ.get("REVIT_BRIDGE_TOKEN")
    if tok:
        return tok
    try:
        with open(TOKEN_FILE) as f:
            return f.read().strip()
    except OSError:
        return ""


def _call(method, path, payload=None):
    # pyRevit Routes does not pass HTTP headers through to handlers, so the
    # token must travel in the query string (GET) or JSON body (POST).
    url = BASE + "/claude" + path + "?" + urllib.parse.urlencode({"token": _token()})
    data = None
    headers = {"X-Claude-Token": _token()}
    if payload is not None:
        payload = dict(payload, token=_token())
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            body = r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        return f"HTTP {e.code}: {body}"
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
        return (
            f"Cannot reach Revit bridge at {url.split('?')[0]}: {e}. Is Revit open, the pyRevit "
            "Routes server enabled, and ClaudeBridge.extension loaded?"
        )
    try:
        return json.dumps(json.loads(body), indent=2, ensure_ascii=False)
    except ValueError:
        return body


@mcp.tool()
def revit_ping() -> str:
    """Check the bridge: Revit version, open document, active view, Python engine."""
    return _call("GET", "/ping")


@mcp.tool()
def revit_selection() -> str:
    """List the elements currently selected in Revit (id, class, category, type)."""
    return _call("GET", "/selection")


@mcp.tool()
def revit_get_elements(ids: list[int]) -> str:
    """Get parameters and location of elements by integer ElementId.
    Double values are given in internal units (decimal feet) plus display string."""
    return _call("POST", "/elements", {"ids": ids})


@mcp.tool()
def revit_exec(code: str) -> str:
    """Run IronPython code inside Revit. SAFE: everything runs in a TransactionGroup
    that is always ROLLED BACK, so the model is never changed.

    Available names: doc, uidoc, uiapp, DB, plus CustomTools libs (import mepalign_core).
    To modify elements in a test, open your own DB.Transaction inside the code.
    print() output is returned; assign a JSON-serialisable value to `result` to return it.
    Must be Python 2.7 compatible (no f-strings)."""
    return _call("POST", "/exec", {"code": code, "commit": False})


@mcp.tool()
def revit_exec_commit(code: str) -> str:
    """Like revit_exec but KEEPS the model changes (TransactionGroup is assimilated
    if no error). Only use after the user explicitly approves changing the model."""
    return _call("POST", "/exec", {"code": code, "commit": True})


@mcp.tool()
def pyrevit_reload() -> str:
    """DISABLED. Reloading pyRevit while the Routes bridge is in use crashes Revit
    (the old ExternalEvent handler is left stale). Returns guidance instead."""
    return (
        "pyrevit_reload is disabled: a pyRevit reload leaves the Routes bridge's "
        "ExternalEvent handler stale and the next bridge call crashes Revit. "
        "To pick up lib edits, use revit_exec with `import mod; reload(mod)`. "
        "Script.py edits are re-read on every click. For new buttons, palette or "
        "bridge changes, ask the user to restart Revit."
    )


if __name__ == "__main__":
    mcp.run()
