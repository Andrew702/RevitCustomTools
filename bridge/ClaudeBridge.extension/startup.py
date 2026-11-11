# -*- coding: utf-8 -*-
"""ClaudeBridge: pyRevit Routes endpoints so Claude Code (via the MCP server
in tools/revit_mcp) can query the open model and run code in it.

Endpoints (http://127.0.0.1:<routes port>/claude/...):
  GET  /claude/ping        - Revit version, document, active view
  GET  /claude/selection   - selected elements (id, category, type)
  POST /claude/elements    - {"ids": [..]} -> parameters + location
  POST /claude/exec        - {"code": "...", "commit": false}
  POST /claude/reload      - post pyRevit's own Reload command

Security: every request must send header/field "token" matching the
token written to %APPDATA%/pyRevit/claude_bridge_token at startup.
/exec runs inside a TransactionGroup that is ROLLED BACK unless
commit is true.

Requires: pyRevit Settings > Routes > "Routes Server" enabled.
Written for Revit 2025 + pyRevit (IronPython). Python 2/3 compatible.
"""
from __future__ import print_function

import os
import sys
import uuid
import traceback

from pyrevit import routes, DB, UI, HOST_APP

try:
    from StringIO import StringIO  # IronPython 2.7
except ImportError:
    from io import StringIO

api = routes.API('claude')


# --------------------------------------------------------------------------
# Reload safety
# --------------------------------------------------------------------------
# Why pyRevit Reload used to crash Revit on the next bridge call:
# routes.activate_server() builds the Routes HTTP server inside whichever
# IronPython engine runs the (re)load. On first load that engine's stderr is
# a NullStream. After a ribbon Reload it is the Reload command's engine, whose
# stderr is that command's pyRevit ScriptIO. Every HTTP request writes a log
# line to stderr (BaseHTTPRequestHandler.log_message) on the server's
# background (MTA) thread; ScriptIO then tries to open its output window
# there, WPF throws "The calling thread must be STA", the error printing fails
# the same way, and the exception escapes the thread -> process terminated.
# Fix: point that engine's sys.stdout/stderr at os.devnull, as it effectively
# is before any reload. Done on the first Idling after load, and again at the
# top of every handler in case a request beats the Idling event.
_SAFE_IO_FLAG = '_claude_bridge_safe_io'
_idling_handler = None
_idling_tries = [0]


def _func_globals(method):
    fn = getattr(method, '__func__', None) or getattr(method, 'im_func', method)
    return getattr(fn, '__globals__', None) or getattr(fn, 'func_globals', {})


def _harden_routes_server():
    """Make the active Routes server's engine write to os.devnull.
    Idempotent. Returns True once the active server is safe."""
    srv = routes.get_active_server()
    if srv is None:
        return False
    if getattr(srv, _SAFE_IO_FLAG, False):
        return True
    srv_sys = _func_globals(srv.stop).get('sys')
    if srv_sys is None:
        srv_sys = _func_globals(
            srv.server.RequestHandlerClass.log_message).get('sys')
    if srv_sys is None:
        return False
    sink = open(os.devnull, 'w')
    srv_sys.stdout = sink
    srv_sys.stderr = sink
    setattr(srv, _SAFE_IO_FLAG, True)
    return True


def _safe_harden():
    try:
        return _harden_routes_server()
    except Exception:
        return False


def _on_idling(sender, args):
    _idling_tries[0] += 1
    if _safe_harden() or _idling_tries[0] > 50:
        try:
            HOST_APP.uiapp.Idling -= _idling_handler
        except Exception:
            pass


def _install_idling_hook():
    global _idling_handler
    try:
        from System import EventHandler
        from Autodesk.Revit.UI.Events import IdlingEventArgs
        _idling_handler = EventHandler[IdlingEventArgs](_on_idling)
        HOST_APP.uiapp.Idling += _idling_handler
    except Exception:
        pass


_install_idling_hook()

# Make the CustomTools libs importable inside /exec snippets.
_EXT_ROOT = os.path.normpath(os.path.join(
    os.path.dirname(__file__), '..', '..'))
for _p in (os.path.join(_EXT_ROOT, 'lib'),
           os.path.join(_EXT_ROOT, 'CustomTools.tab', 'lib')):
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.append(_p)

# --------------------------------------------------------------------------
# Token
# --------------------------------------------------------------------------
_TOKEN_FILE = os.path.join(os.environ.get('APPDATA', ''), 'pyRevit',
                           'claude_bridge_token')


def _load_or_create_token():
    try:
        if os.path.exists(_TOKEN_FILE):
            with open(_TOKEN_FILE) as f:
                tok = f.read().strip()
            if tok:
                return tok
        tok = uuid.uuid4().hex
        with open(_TOKEN_FILE, 'w') as f:
            f.write(tok)
        return tok
    except Exception:
        return None


TOKEN = _load_or_create_token()


def _authorized(request):
    # Every handler calls this first, before pyRevit writes (and logs) the
    # response, so it doubles as the per-request reload-safety guard.
    _safe_harden()
    if not TOKEN:
        return False
    data = request.data if isinstance(request.data, dict) else {}
    sent = data.get('token') or request.query_params.get('token')
    if not sent:
        for k, v in request.headers.items():
            if str(k).lower() == 'x-claude-token':
                sent = v
    return sent == TOKEN


def _deny():
    return routes.make_response(data={'error': 'unauthorized'}, status=401)


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def _eid_int(eid):
    try:
        return eid.Value
    except AttributeError:
        return eid.IntegerValue


def _el_summary(doc, el):
    cat = el.Category.Name if el.Category else None
    type_name = None
    try:
        tid = el.GetTypeId()
        if tid and tid != DB.ElementId.InvalidElementId:
            t = doc.GetElement(tid)
            if t is not None:
                type_name = DB.Element.Name.__get__(t)
    except Exception:
        pass
    return {
        'id': _eid_int(el.Id),
        'class': el.GetType().Name,
        'category': cat,
        'name': getattr(el, 'Name', None),
        'type': type_name,
    }


def _param_value(p):
    try:
        st = p.StorageType
        if st == DB.StorageType.String:
            return p.AsString()
        if st == DB.StorageType.Integer:
            return p.AsInteger()
        if st == DB.StorageType.Double:
            return {'internal': p.AsDouble(), 'display': p.AsValueString()}
        if st == DB.StorageType.ElementId:
            return _eid_int(p.AsElementId())
    except Exception as ex:
        return 'ERR: {}'.format(ex)
    return None


def _xyz(pt):
    return [pt.X, pt.Y, pt.Z] if pt is not None else None


def _location(el):
    loc = el.Location
    if isinstance(loc, DB.LocationPoint):
        return {'point': _xyz(loc.Point), 'rotation': loc.Rotation}
    if isinstance(loc, DB.LocationCurve):
        c = loc.Curve
        return {'start': _xyz(c.GetEndPoint(0)), 'end': _xyz(c.GetEndPoint(1))}
    return None


# --------------------------------------------------------------------------
# Routes
# --------------------------------------------------------------------------
@api.route('/ping', methods=['GET'])
def ping(request, uidoc, doc):
    if not _authorized(request):
        return _deny()
    view = uidoc.ActiveView if uidoc else None
    try:
        from pyrevit.loader import sessioninfo
        session = sessioninfo.get_session_uuid()
    except Exception:
        session = None
    srv = routes.get_active_server()
    return {
        'revit': HOST_APP.version,
        'build': HOST_APP.build,
        'document': doc.Title if doc else None,
        'path': doc.PathName if doc else None,
        'active_view': view.Name if view else None,
        'python': sys.version,
        'session': str(session) if session else None,
        'io_safe': bool(getattr(srv, _SAFE_IO_FLAG, False)),
    }


@api.route('/selection', methods=['GET'])
def selection(request, uidoc, doc):
    if not _authorized(request):
        return _deny()
    if not uidoc:
        return {'error': 'no active document'}
    ids = list(uidoc.Selection.GetElementIds())
    return [_el_summary(doc, doc.GetElement(i)) for i in ids]


@api.route('/elements', methods=['POST'])
def elements(request, doc):
    if not _authorized(request):
        return _deny()
    data = request.data if isinstance(request.data, dict) else {}
    out = []
    for i in data.get('ids', []):
        el = doc.GetElement(DB.ElementId(int(i)))
        if el is None:
            out.append({'id': i, 'error': 'not found'})
            continue
        info = _el_summary(doc, el)
        info['location'] = _location(el)
        params = {}
        for p in el.Parameters:
            try:
                params[p.Definition.Name] = _param_value(p)
            except Exception:
                pass
        info['parameters'] = params
        out.append(info)
    return out


@api.route('/exec', methods=['POST'])
def exec_code(request, uiapp, uidoc, doc):
    if not _authorized(request):
        return _deny()
    data = request.data if isinstance(request.data, dict) else {}
    code = data.get('code', '')
    commit = bool(data.get('commit', False))

    buf = StringIO()
    old_out, old_err = sys.stdout, sys.stderr
    sys.stdout = sys.stderr = buf
    ns = {
        '__name__': '__claude_exec__',
        'doc': doc, 'uidoc': uidoc, 'uiapp': uiapp, 'DB': DB,
        'result': None,
    }
    error = None
    tg = None
    try:
        if doc is not None and not doc.IsReadOnly:
            tg = DB.TransactionGroup(doc, 'Claude exec')
            tg.Start()
        exec(compile(code, '<claude>', 'exec'), ns)
    except Exception:
        error = traceback.format_exc()
    finally:
        sys.stdout, sys.stderr = old_out, old_err
        if tg is not None and tg.HasStarted() and not tg.HasEnded():
            try:
                if commit and error is None:
                    tg.Assimilate()
                else:
                    tg.RollBack()
            except Exception:
                error = (error or '') + '\n[tg] ' + traceback.format_exc()

    res = ns.get('result')
    try:
        import json
        json.dumps(res)
    except Exception:
        res = repr(res)
    return {
        'stdout': buf.getvalue(),
        'error': error,
        'result': res,
        'committed': bool(commit and error is None and tg is not None),
    }


_RELOAD_CMD = 'CustomCtrl_%CustomCtrl_%pyRevit%pyRevit%Reload'


@api.route('/reload', methods=['POST'])
def reload_pyrevit(request, uiapp):
    # Posts pyRevit's own Reload button, so the reload runs after this
    # request has finished, on the same path as a user click. Calling
    # sessionmgr.reload_pyrevit() in here would rebuild the server from
    # inside one of its own requests.
    if not _authorized(request):
        return _deny()
    cmd = UI.RevitCommandId.LookupCommandId(_RELOAD_CMD)
    if cmd is None:
        return routes.make_response(
            data={'error': 'pyRevit Reload command not found',
                  'command_id': _RELOAD_CMD}, status=500)
    if not uiapp.CanPostCommand(cmd):
        return routes.make_response(
            data={'error': 'Revit refused the Reload command right now '
                           '(a command or dialog is active)'}, status=409)
    uiapp.PostCommand(cmd)
    return {'posted': True}
