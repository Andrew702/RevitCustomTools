# -*- coding: utf-8 -*-
"""Run logs for CustomTools: one compact text file per tool run.

Files: <repo>/logs/<tool-slug>/<yyyymmdd-hhmmss>.log (gitignored); the
newest KEEP per tool are kept. Claude reads them with the `tool-logs` skill.

    log = ct_log.RunLog(u"Pipe & Size Sprinklers", u"Pipe & Size Sprinklers V2.1")
    log.section(u"plan")
    log(u"plan: {} heads, ids {}", n, ct_log.ids(id_list))
    ...
    log.close()
    ct_log.print_link(output, log)

Format: a '# title | date time' header, '== section ==' lines, then one
line per decision: '<seconds since start> <message>'. Logging never raises:
if the file can't be written the log turns itself off and the tool runs on.
Works in IronPython 2.7 and CPython 3.
"""
from __future__ import print_function

import io
import os
import re
import time
import traceback

KEEP = 30
REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), u"..", u"..", u".."))
LOG_ROOT = os.path.join(REPO, u"logs")


def slug(name):
    """'Pipe & Size Sprinklers' -> 'pipe-size-sprinklers'."""
    s = re.sub(u"[^a-z0-9]+", u"-", u"{}".format(name).lower()).strip(u"-")
    return s or u"tool"


def _text(v):
    try:
        return u"{}".format(v)
    except Exception:
        try:
            return repr(v).decode("utf-8", "replace")
        except Exception:
            return u"?"


def ids(seq):
    """'1,2,3' of ElementIds / ints / longs (no IronPython 'L')."""
    out = []
    for v in seq or []:
        if hasattr(v, "Value"):          # ElementId (Revit 2024+)
            v = v.Value
        elif hasattr(v, "Id") and hasattr(v.Id, "Value"):
            v = v.Id.Value
        try:
            out.append(u"{}".format(int(v)))
        except Exception:
            out.append(_text(v))
    return u",".join(out) if out else u"-"


def _xyz_parts(p):
    if p is None:
        return None
    if hasattr(p, "X"):
        return (p.X, p.Y, p.Z)
    return tuple(p)


def xy(p):
    """'36.915,14.433' (m) of a point in feet: (x, y[, z]) or an XYZ."""
    q = _xyz_parts(p)
    if q is None:
        return u"-"
    return u"{:.3f},{:.3f}".format(q[0] * 0.3048, q[1] * 0.3048)


def xyz(p):
    """'36.915,14.433,38.550' (m) of a point in feet: (x, y, z) or an XYZ."""
    q = _xyz_parts(p)
    if q is None:
        return u"-"
    return u"{:.3f},{:.3f},{:.3f}".format(q[0] * 0.3048, q[1] * 0.3048, q[2] * 0.3048)


def dedupe(msgs):
    """Messages without repeats, first order kept."""
    seen, out = set(), []
    for m in msgs or []:
        if m not in seen:
            seen.add(m)
            out.append(m)
    return out


def _prune(folder, keep):
    try:
        names = sorted(n for n in os.listdir(folder) if n.endswith(u".log"))
    except Exception:
        return
    for n in names[:max(0, len(names) - keep)]:
        try:
            os.remove(os.path.join(folder, n))
        except Exception:
            pass


class RunLog(object):
    """One run's log file. log(msg, *format args); .section(title);
    .exc(where) writes the current traceback; .close(). .path is None when
    the log is off or couldn't be opened."""

    def __init__(self, tool, title=None, on=True, keep=KEEP):
        self.on = bool(on)
        self.t0 = time.time()
        self.path = None
        self._f = None
        self._summary = []       # [(key, text)] in the order first set
        self._excs = []          # where each exception was logged
        if not self.on:
            return
        try:
            folder = os.path.join(LOG_ROOT, slug(tool))
            if not os.path.isdir(folder):
                os.makedirs(folder)
            _prune(folder, keep - 1)
            stamp = time.strftime("%Y%m%d-%H%M%S")
            path = os.path.join(folder, u"{}.log".format(stamp))
            k = 2
            while os.path.exists(path):
                path = os.path.join(folder, u"{}-{}.log".format(stamp, k))
                k += 1
            self._f = io.open(path, "w", encoding="utf-8")
            self.path = path
            self._write(u"# {} | {}".format(title or tool, time.strftime("%Y-%m-%d %H:%M:%S")))
        except Exception:
            self.on = False
            self._f = None
            self.path = None

    def _write(self, line):
        try:
            self._f.write(line + u"\n")
            self._f.flush()
        except Exception:
            self.on = False

    def __call__(self, msg, *args):
        if not self.on or self._f is None:
            return
        try:
            text = msg.format(*args) if args else msg
        except Exception as ex:
            text = u"{} {} (log format error: {})".format(_text(msg), _text(args), _text(ex))
        stamp = u"{:6.2f} ".format(time.time() - self.t0)
        for i, line in enumerate(_text(text).split(u"\n")):
            self._write((stamp if i == 0 else u"       ") + line)

    def section(self, title):
        if self.on and self._f is not None:
            self._write(u"== {} ==".format(title))

    def exc(self, where):
        self._excs.append(_text(where))
        self(u"EXCEPTION in {}:\n{}", where, traceback.format_exc().rstrip())

    def summary(self, key, value=None, *args):
        """Set one summary line ('key: value'; the same key again replaces
        it). summary(u"text") with no value adds a plain line. value may be a
        format string with args. close() writes the block under the header."""
        try:
            if value is None:
                k, text = None, _text(key)
            else:
                k = _text(key)
                v = value.format(*args) if args else _text(value)
                text = u"{}: {}".format(k, v)
        except Exception as ex:
            k, text = None, u"{} {} (summary format error: {})".format(
                _text(key), _text(value), _text(ex))
        for i, (kk, _) in enumerate(self._summary):
            if k is not None and kk == k:
                self._summary[i] = (k, text)
                return
        self._summary.append((k, text))

    def _summary_lines(self, secs):
        lines = [t for k, t in self._summary]
        if self._excs and not any(k == u"result" for k, t in self._summary):
            lines.insert(0, u"result: EXCEPTION in {}".format(self._excs[0]))
        elif not lines:
            lines.append(u"result: (no summary: stopped early or cancelled)")
        lines.append(u"run: {} exception(s), {:.1f} s".format(len(self._excs), secs))
        return lines

    def close(self):
        """Write the end line, then put the '## summary' block straight under
        the header (the body was written as the run went, so a crash before
        close still leaves the full log)."""
        if self._f is None:
            return
        secs = time.time() - self.t0
        try:
            self._write(u"{:6.2f} end".format(secs))
            self._f.close()
        except Exception:
            pass
        self._f = None
        if not self.path:
            return
        try:
            with io.open(self.path, "r", encoding="utf-8") as f:
                body = f.read().split(u"\n")
            head, rest = body[:1], body[1:]
            block = [u"## summary"] + [u"  " + l for l in self._summary_lines(secs)] + \
                [u"## log"]
            with io.open(self.path, "w", encoding="utf-8") as f:
                f.write(u"\n".join(head + block + rest))
        except Exception:
            pass


def print_link(output, log):
    """One line in the pyRevit output window pointing at the log file."""
    if log is None or not log.path:
        return
    url = u"file:///" + log.path.replace(u"\\", u"/")
    try:
        output.print_md(u"_Debug log: [{}]({})_".format(os.path.basename(log.path), url))
    except Exception:
        print(u"Debug log: {}".format(log.path))
