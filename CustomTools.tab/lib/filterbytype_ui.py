# -*- coding: utf-8 -*-
"""Entry point for the "Advanced Filter" (FilterByType) button.

Opens the Advanced Filter window (advfilter_window.py) on the current
selection, or on the active view when nothing is selected, then applies what
the user chose: Select, Add to selection or Isolate.

Shift+Click = dry run: the window works as usual, but instead of changing the
selection or the view it reports what would have been selected.

Ctrl+Click = timing run (pyRevit debug mode): prints how long each step took,
then, once Revit is idle again, shows (and appends to
%TEMP%\\advfilter_timing.log) the time between each step of closing: button
click, window Closing / Closed, ShowDialog returning, applying the result,
releasing memory, the end of the script, and Revit becoming idle. The last gap
is time spent outside the tool (pyRevit cleanup, Revit redraw).
"""
from __future__ import print_function

import io
import os
import tempfile
import time

from System import EventHandler
from System.Collections.Generic import List
from Autodesk.Revit.UI import TaskDialog
from Autodesk.Revit.UI.Events import IdlingEventArgs

from pyrevit import revit, DB, forms, script, EXEC_PARAMS, HOST_APP

import mepalign_core as mcore
import advfilter_core as core
from advfilter_core import get_type_name  # noqa: F401  (kept for old imports)
from advfilter_window import AdvFilterWindow, print_report

ACTION_WORDS = {"select": u"select", "add": u"add to the selection",
                "isolate": u"isolate"}


def _presets_path():
    try:
        return script.get_universal_data_file("advfilter_presets", "json")
    except Exception:
        return None


def _timing_lines(marks):
    marks = sorted(marks, key=lambda m: m[1])
    lines = []
    for (label_a, ta), (label_b, tb) in zip(marks, marks[1:]):
        lines.append(u"{:>7.3f} s  {} \u2192 {}".format(tb - ta, label_a, label_b))
    if len(marks) > 1:
        lines.append(u"{:>7.3f} s  total".format(marks[-1][1] - marks[0][1]))
    return lines


def _log(lines):
    try:
        path = os.path.join(tempfile.gettempdir(), "advfilter_timing.log")
        with io.open(path, "a", encoding="utf-8") as f:
            f.write(u"--- {}\n".format(time.strftime("%Y-%m-%d %H:%M:%S")))
            for line in lines:
                f.write(line + u"\n")
        return path
    except Exception:
        return None


def _report_when_idle(marks):
    """Debug only: once Revit is idle again, show the gaps between the
    closing steps, including the time after the script ended."""
    uiapp = HOST_APP.uiapp
    holder = []

    def on_idle(sender, args):
        uiapp.Idling -= holder[0]
        lines = _timing_lines(marks + [(u"Revit idle", time.time())])
        path = _log(lines)
        TaskDialog.Show(
            u"Advanced Filter timing",
            u"\n".join(lines) +
            u"\n\nA long \"script end \u2192 Revit idle\" means the time is "
            u"spent after the tool finished (pyRevit cleanup or Revit "
            u"redrawing the selection)." +
            (u"\n\nSaved to {}".format(path) if path else u""))

    holder.append(EventHandler[IdlingEventArgs](on_idle))
    uiapp.Idling += holder[0]


def _apply(doc, uidoc, action, ids):
    if action == "select":
        uidoc.Selection.SetElementIds(List[DB.ElementId](ids))
    elif action == "add":
        current = list(uidoc.Selection.GetElementIds())
        seen = set(mcore.eid_int(i) for i in current)
        for eid in ids:
            if mcore.eid_int(eid) not in seen:
                current.append(eid)
        uidoc.Selection.SetElementIds(List[DB.ElementId](current))
    elif action == "isolate":
        view = doc.ActiveView
        if not view.CanUseTemporaryVisibilityModes():
            forms.alert(u"The active view can't isolate elements.")
            return
        with revit.Transaction(u"Advanced Filter: isolate"):
            view.IsolateElementsTemporary(List[DB.ElementId](ids))


def run():
    doc = revit.doc
    uidoc = revit.uidoc
    dry_run = bool(EXEC_PARAMS.config_mode)     # Shift+Click
    debug = bool(getattr(EXEC_PARAMS, "debug_mode", False))     # Ctrl+Click
    timer = core.Timer(debug)
    marks = [(u"button pressed", time.time())]

    win = AdvFilterWindow(doc, uidoc, dry_run=dry_run,
                          presets_path=_presets_path(), timer=timer)
    marks.append((u"window ready", time.time()))
    try:
        win.ShowDialog()
        marks.append((u"ShowDialog returned", time.time()))
        if win.action:
            ids = win.result_ids
            if dry_run:
                print_report(win.ds, win.result_rows,
                             u"Dry run: would {} {:,} elements"
                             .format(ACTION_WORDS[win.action], len(ids)),
                             win.rules)
            else:
                _apply(doc, uidoc, win.action, ids)
            marks.append((u"{} {:,} elements done".format(win.action, len(ids)),
                          time.time()))
    finally:
        win.release()
        marks.append((u"memory released", time.time()))
        if debug:
            marks.extend(win.marks)
            output = script.get_output()
            output.print_md(u"### Advanced Filter timings")
            for line in timer.lines():
                print(line)
            marks.append((u"script end", time.time()))
            for line in _timing_lines(marks):
                print(line)
            _report_when_idle(marks)
