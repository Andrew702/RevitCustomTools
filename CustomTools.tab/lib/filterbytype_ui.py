# -*- coding: utf-8 -*-
"""Entry point for the "Advanced Filter" (FilterByType) button.

Opens the Advanced Filter window (advfilter_window.py) on the current
selection, or on the active view when nothing is selected, then applies what
the user chose: Select, Add to selection or Isolate.

Shift+Click = dry run: the window works as usual, but instead of changing the
selection or the view it reports what would have been selected.
"""
from __future__ import print_function

from System.Collections.Generic import List

from pyrevit import revit, DB, forms, script, EXEC_PARAMS

import mepalign_core as mcore
from advfilter_core import get_type_name  # noqa: F401  (kept for old imports)
from advfilter_window import AdvFilterWindow, print_report

ACTION_WORDS = {"select": u"select", "add": u"add to the selection",
                "isolate": u"isolate"}


def _presets_path():
    try:
        return script.get_universal_data_file("advfilter_presets", "json")
    except Exception:
        return None


def run():
    doc = revit.doc
    uidoc = revit.uidoc
    dry_run = bool(EXEC_PARAMS.config_mode)     # Shift+Click

    win = AdvFilterWindow(doc, uidoc, dry_run=dry_run,
                          presets_path=_presets_path())
    win.ShowDialog()
    if not win.action:
        return
    ids = win.result_ids

    if dry_run:
        print_report(win.ds, win.result_rows,
                     u"Dry run: would {} {:,} elements"
                     .format(ACTION_WORDS[win.action], len(ids)), win.rules)
        return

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
