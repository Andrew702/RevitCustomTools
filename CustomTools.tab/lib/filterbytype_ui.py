# -*- coding: utf-8 -*-
"""Entry point for the "Advanced Filter" (FilterByType) button.

Opens the Advanced Filter window (advfilter_window.py) on the current
selection, or on the active view when nothing is selected, then applies what
the user chose: Select, Add to selection or Isolate.

Shift+Click = dry run: the window works as usual, but instead of changing the
selection or the view it reports what would have been selected.

Ctrl+Click = timing run (pyRevit debug mode): prints how long each step took,
then shows a message once Revit is idle again, so the time Revit itself spends
redrawing the new selection (highlight, Properties palette) can be told apart
from the tool's own time.
"""
from __future__ import print_function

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


def _report_when_idle(started, n):
    """Debug only: once Revit is idle again, show how long it was busy
    after the tool handed over the new selection."""
    uiapp = HOST_APP.uiapp
    holder = []

    def on_idle(sender, args):
        uiapp.Idling -= holder[0]
        TaskDialog.Show(
            u"Advanced Filter timing",
            u"Revit was busy for {:.2f} s after the tool set the selection "
            u"of {:,} elements.\n\nThat is Revit's own work (highlight, "
            u"Properties palette, ribbon), not the filter's. A window-select "
            u"of the same elements should take about as long."
            .format(time.time() - started, n))

    holder.append(EventHandler[IdlingEventArgs](on_idle))
    uiapp.Idling += holder[0]


def run():
    doc = revit.doc
    uidoc = revit.uidoc
    dry_run = bool(EXEC_PARAMS.config_mode)     # Shift+Click
    debug = bool(getattr(EXEC_PARAMS, "debug_mode", False))     # Ctrl+Click
    timer = core.Timer(debug)
    t0 = time.time()

    win = AdvFilterWindow(doc, uidoc, dry_run=dry_run,
                          presets_path=_presets_path(), timer=timer)
    t_open = time.time() - t0
    win.ShowDialog()
    if debug:
        output = script.get_output()
        output.print_md(u"### Advanced Filter timings")
        print(u"{:>8.3f} s  open the window (incl. first scope)".format(t_open))
        for line in timer.lines():
            print(line)
    if not win.action:
        return
    ids = win.result_ids

    if dry_run:
        print_report(win.ds, win.result_rows,
                     u"Dry run: would {} {:,} elements"
                     .format(ACTION_WORDS[win.action], len(ids)), win.rules)
        return

    t1 = time.time()
    if win.action == "select":
        uidoc.Selection.SetElementIds(List[DB.ElementId](ids))
    elif win.action == "add":
        current = list(uidoc.Selection.GetElementIds())
        seen = set(mcore.eid_int(i) for i in current)
        for eid in ids:
            if mcore.eid_int(eid) not in seen:
                current.append(eid)
        uidoc.Selection.SetElementIds(List[DB.ElementId](current))
    elif win.action == "isolate":
        view = doc.ActiveView
        if not view.CanUseTemporaryVisibilityModes():
            forms.alert(u"The active view can't isolate elements.",
                        exitscript=True)
        with revit.Transaction(u"Advanced Filter: isolate"):
            view.IsolateElementsTemporary(List[DB.ElementId](ids))
    if debug:
        print(u"{:>8.3f} s  {} {:,} elements (API call)".format(
            time.time() - t1, win.action, len(ids)))
        _report_when_idle(time.time(), len(ids))
