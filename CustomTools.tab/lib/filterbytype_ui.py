# -*- coding: utf-8 -*-
"""Entry point for the "Advanced Filter" (FilterByType) button.

Opens the Advanced Filter window (advfilter_window.py) on the current
selection, or on the active view when nothing is selected, then applies what
the user chose: Select, Add to selection or Isolate.

Shift+Click = dry run: the window works as usual, but instead of changing the
selection or the view it reports what would have been selected.

Every run writes its steps to %TEMP%\\advfilter_timing.log as they happen
(only slow ones on a normal click), so after a hang or crash the last line
shows where it stopped.

Ctrl+Click = timing run (pyRevit debug mode): prints how long each step took,
then, once Revit is idle again, shows (and appends to
%TEMP%\\advfilter_timing.log) the time between each step of closing: button
click, window Closing / Closed, ShowDialog returning, applying the result,
releasing memory, the end of the script, and Revit becoming idle. The last gap
is time spent outside the tool (pyRevit cleanup, Revit redraw).
"""
from __future__ import print_function

import io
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
        path = core.log_path()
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


def _select_by_category(uidoc, timer, by_cat):
    """Ctrl+Click only: select one category at a time, logging each one
    BEFORE the call. If Revit crashes inside SetElementIds, the last log
    line names the category that did it."""
    for cat in sorted(by_cat, key=lambda c: len(by_cat[c])):
        ids = by_cat[cat]
        timer.write(u"  probe: selecting {} ({:,})...".format(cat, len(ids)))
        timer.restart()
        uidoc.Selection.SetElementIds(List[DB.ElementId](ids))
        timer.lap(u"  probe: {} ok".format(cat))
    uidoc.Selection.SetElementIds(List[DB.ElementId]())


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
    timer = core.Timer(debug, core.log_path())
    timer.start(u"Advanced Filter{}{}: {:,} selected, view type {}".format(
        u" (debug)" if debug else u"", u" (dry run)" if dry_run else u"",
        uidoc.Selection.GetElementIds().Count, doc.ActiveView.ViewType))
    marks = [(u"button pressed", time.time())]

    win = AdvFilterWindow(doc, uidoc, dry_run=dry_run,
                          presets_path=_presets_path(), timer=timer)
    marks.append((u"window ready", time.time()))
    timer.write(u"window ready")
    try:
        win.ShowDialog()
        marks.append((u"ShowDialog returned", time.time()))
        timer.write(u"window closed, action: {}".format(win.action))
        if win.action:
            ids = win.result_ids
            if not dry_run and win.action in ("select", "add"):
                ids, dropped = core.selectable_ids(doc, doc.ActiveView, ids)
                if dropped:
                    timer.write(u"left out {:,} elements: {}".format(
                        len(dropped), u", ".join(
                            u"{} ({})".format(mcore.eid_int(e), why)
                            for e, why in dropped[:10])))
            for cat, n, sample in win.result_cats:
                timer.write(u"  {:>6,}  {}   e.g. {}".format(
                    n, cat, u", ".join(str(x) for x in sample)))
            if debug and not dry_run and win.action in ("select", "add"):
                keep = set(mcore.eid_int(e) for e in ids)
                by_cat = {}
                for cat, cat_ids in win.result_by_cat.items():
                    kept = [e for e in cat_ids if mcore.eid_int(e) in keep]
                    if kept:
                        by_cat[cat] = kept
                _select_by_category(uidoc, timer, by_cat)
            # Written before the call: if Revit hangs inside it, the log
            # ends here.
            timer.write(u"applying {} to {:,} elements...".format(
                win.action, len(ids)))
            timer.restart()
            if dry_run:
                print_report(win.ds, win.result_rows,
                             u"Dry run: would {} {:,} elements"
                             .format(ACTION_WORDS[win.action], len(ids)),
                             win.rules)
            else:
                _apply(doc, uidoc, win.action, ids)
            marks.append((u"{} {:,} elements done".format(win.action, len(ids)),
                          time.time()))
            timer.lap(u"{} {:,} elements done".format(win.action, len(ids)))
    finally:
        win.release()
        marks.append((u"memory released", time.time()))
        timer.write(u"script end")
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
