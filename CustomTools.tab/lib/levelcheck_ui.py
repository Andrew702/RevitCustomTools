# -*- coding: utf-8 -*-
"""Logic for the "Check Levels" button: find MEP elements whose level
association will break connections when a level moves, and re-associate the
ones the API allows (without moving them).

The analysis lives in levelcheck_core.py.
"""
from __future__ import print_function

from pyrevit import revit, DB, forms, script, EXEC_PARAMS
from Autodesk.Revit.UI.Selection import ObjectType
from Autodesk.Revit.Exceptions import OperationCanceledException
from System.Collections.Generic import List

import mepalign_core as core
import levelcheck_core as lc

TOOL = "Check Levels"
MAX_ROWS = 200        # rows per report table (the selection holds them all)
MAX_LINK = 300        # ids in one "select all" link

SCOPE_VIEW = "Everything in the active view"
SCOPE_PICK = "Pick elements"
MODE_REPORT = "Report only (select the flagged elements)"
MODE_FIX = "Fix mixed runs (re-associate, keep position)"


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def _ids(elements):
    return List[DB.ElementId]([e.Id for e in elements])


def _select(uidoc, elements):
    uidoc.Selection.SetElementIds(_ids(elements))


def _link_all(output, elements, label):
    els = elements[:MAX_LINK]
    if not els:
        return
    note = "" if len(elements) <= MAX_LINK else \
        " (first {} of {})".format(MAX_LINK, len(elements))
    output.print_md(u"{} {}{}".format(
        label, output.linkify([e.Id for e in els], title="select"), note))


def _get_scope(doc, uidoc):
    selected = [doc.GetElement(i) for i in uidoc.Selection.GetElementIds()]
    selected = [e for e in selected if lc.is_candidate(e)]
    if selected:
        return selected, "{} selected element(s) and everything connected"\
            .format(len(selected))

    choice = forms.CommandSwitchWindow.show(
        [SCOPE_VIEW, SCOPE_PICK],
        message="Nothing selected. What should Check Levels scan?")
    if choice is None:
        script.exit()
    if choice == SCOPE_PICK:
        try:
            refs = uidoc.Selection.PickObjects(
                ObjectType.Element, core.AlignableFilter(),
                "Select the elements to check, then click Finish")
        except OperationCanceledException:
            script.exit()
        picked = [doc.GetElement(r) for r in refs]
        picked = [e for e in picked if lc.is_candidate(e)]
        return picked, "{} picked element(s) and everything connected"\
            .format(len(picked))
    return lc.collect_view(doc, doc.ActiveView), \
        "active view '{}'".format(doc.ActiveView.Name)


def _analyse(doc, elements):
    total = [len(elements)]
    with forms.ProgressBar(title="Checking levels... {value} elements",
                           cancellable=True) as pb:
        def progress(done):
            if done > total[0]:
                total[0] = done
            if done % 50 == 0:
                if pb.cancelled:
                    raise KeyboardInterrupt()
                pb.update_progress(done, total[0])
        try:
            return lc.analyse(doc, elements, expand=True, progress=progress)
        except KeyboardInterrupt:
            script.exit()


def _row(output, doc, info, extra):
    return [output.linkify(info.el.Id),
            core.category_name(info.el),
            core.type_label(info.el),
            lc.level_name(doc, info.level_id)] + extra


def _table(output, title, rows, columns):
    if not rows:
        return
    shown = rows[:MAX_ROWS]
    t = title if len(rows) <= MAX_ROWS else \
        "{} (first {} of {})".format(title, MAX_ROWS, len(rows))
    output.print_table(shown, columns=columns, title=t)


# --------------------------------------------------------------------------
# Report
# --------------------------------------------------------------------------
def report(output, doc, infos, nets, scope_text):
    all_infos = [i for i in infos.values() if i is not None]
    mixed_nets = [n for n in nets if n.mixed]
    by_issue = {}
    for i in all_infos:
        for code in i.issues:
            by_issue.setdefault(code, []).append(i)

    output.print_md("## Level associations")
    output.print_md("Scanned **{}** element(s) in **{}** connected run(s) "
                    "- scope: {}.".format(len(all_infos), len(nets),
                                          scope_text))

    summary = [
        [lc.ISSUE_TEXT[lc.MIXED_NETWORK],
         len(by_issue.get(lc.MIXED_NETWORK, [])), "Fixable"],
        [lc.ISSUE_TEXT[lc.NO_LEVEL],
         len(by_issue.get(lc.NO_LEVEL, [])), "Fixable"],
        [lc.ISSUE_TEXT[lc.HOST_FACE],
         len(by_issue.get(lc.HOST_FACE, [])), "Manual"],
        [lc.ISSUE_TEXT[lc.HOST_REFPLANE],
         len(by_issue.get(lc.HOST_REFPLANE, [])), "Manual"],
        [lc.ISSUE_TEXT[lc.HOST_LOST],
         len(by_issue.get(lc.HOST_LOST, [])), "Manual"],
        [lc.ISSUE_TEXT[lc.LEVEL_MISMATCH],
         len(by_issue.get(lc.LEVEL_MISMATCH, [])), "Info"],
    ]
    output.print_table(summary, columns=["Issue", "Elements", "Action"],
                       title="Summary")
    output.print_md("Mixed runs (more than one level in one connected run): "
                    "**{}**".format(len(mixed_nets)))

    # Mixed runs
    rows = []
    for n in sorted(mixed_nets, key=lambda x: -len(x.members)):
        parts = []
        for k, cnt in sorted(n.level_counts.items(), key=lambda kv: -kv[1]):
            lid = None
            for m in n.members:
                if m.level_id is not None and core.eid_int(m.level_id) == k:
                    lid = m.level_id
                    break
            parts.append("{} ({})".format(lc.level_name(doc, lid), cnt))
        odd = [m.el for m in n.members if lc.MIXED_NETWORK in m.issues]
        rows.append([n.index, len(n.members), ", ".join(parts),
                     lc.level_name(doc, n.majority_id), n.joints,
                     output.linkify([e.Id for e in odd[:MAX_LINK]],
                                    title="{} off-level".format(len(odd)))])
    _table(output, "Connected runs that mix levels", rows,
           ["Run", "Elements", "Levels (count)", "Majority",
            "Level joints", "Select"])

    # Hosted (manual)
    rows = []
    for code in lc.MANUAL_ISSUES:
        for i in by_issue.get(code, []):
            host = output.linkify(i.host.Id) if i.host is not None else "-"
            rows.append(_row(output, doc, i,
                             [u"{} {}".format(i.host_text, host),
                              i.net, lc.ISSUE_TEXT[code]]))
    _table(output, "Hosted elements - re-host manually (Pick New Host)",
           rows, ["Id", "Category", "Type", "Level", "Host", "Run", "Issue"])

    # No level
    rows = [_row(output, doc, i,
                 [lc.level_name(doc, i.expected.Id if i.expected else None),
                  i.net])
            for i in by_issue.get(lc.NO_LEVEL, [])]
    _table(output, "Elements with no level", rows,
           ["Id", "Category", "Type", "Level", "Level below it", "Run"])

    # Level mismatch (info only)
    rows = [_row(output, doc, i,
                 [lc.level_name(doc, i.expected.Id if i.expected else None),
                  "{:.0f}".format(core.to_mm(i.z)) if i.z is not None else "-",
                  i.net])
            for i in by_issue.get(lc.LEVEL_MISMATCH, [])]
    _table(output, "Info: level doesn't match height (run is consistent, "
                   "so it moves as one - not changed)", rows,
           ["Id", "Category", "Type", "Level", "Level below it", "Z (mm)",
            "Run"])

    flagged = [i.el for i in all_infos
               if any(c != lc.LEVEL_MISMATCH for c in i.issues)]
    _link_all(output, flagged, "All flagged elements:")
    return flagged


def report_fixes(output, doc, results, dry_run, remaining_mixed):
    ok = [r for r in results if r.status == lc.FixResult.OK]
    skipped = [r for r in results if r.status == lc.FixResult.SKIP]
    errors = [r for r in results if r.status == lc.FixResult.ERROR]

    verb = "Would re-associate" if dry_run else "Re-associated"
    output.print_md("## Fix{}".format(" (DRY RUN - nothing changed)"
                                      if dry_run else ""))
    output.print_md("{} **{}**, skipped **{}**, errors **{}**. "
                    "Mixed runs left afterwards: **{}**.".format(
                        verb, len(ok), len(skipped), len(errors),
                        remaining_mixed))

    rows = []
    for r in ok:
        rows.append([output.linkify(r.info.el.Id),
                     core.category_name(r.info.el),
                     lc.level_name(doc, r.old_level),
                     r.info.target.Name,
                     "{:.1f}".format(r.drift_mm),
                     r.detail or "-"])
    _table(output, verb, rows,
           ["Id", "Category", "From", "To", "Moved (mm)", "Warnings"])

    rows = [[output.linkify(r.info.el.Id), core.category_name(r.info.el),
             lc.level_name(doc, r.old_level), r.info.target.Name, r.detail]
            for r in skipped + errors]
    _table(output, "Not changed", rows,
           ["Id", "Category", "Level", "Target", "Reason"])


# --------------------------------------------------------------------------
# Main flow
# --------------------------------------------------------------------------
def run():
    # Set here, not at import: lib modules are cached between clicks.
    doc = revit.doc
    uidoc = revit.uidoc
    output = script.get_output()
    dry_run = bool(EXEC_PARAMS.config_mode)     # Shift+Click
    output.set_title(TOOL)

    elements, scope_text = _get_scope(doc, uidoc)
    if not elements:
        forms.alert("No MEP elements to check.", exitscript=True)

    infos, nets = _analyse(doc, elements)
    flagged = report(output, doc, infos, nets, scope_text)

    todo = lc.plan_fixes(doc, infos, nets)
    fixable = [i for i in todo if not i.manual]
    if not fixable:
        output.print_md("Nothing to re-associate automatically.")
        if flagged:
            _select(uidoc, flagged)
            output.print_md("The flagged elements are selected.")
        return

    msg = ("{} element(s) can be re-associated to their run's level "
           "without moving.".format(len(fixable)))
    if dry_run:
        msg += "\n\nSHIFT+CLICK: dry run - nothing will be kept."
    choice = forms.CommandSwitchWindow.show([MODE_FIX, MODE_REPORT],
                                            message=msg)
    if choice != MODE_FIX:
        if flagged:
            _select(uidoc, flagged)
            output.print_md("The flagged elements are selected.")
        return

    results = []
    remaining = 0
    tg = DB.TransactionGroup(doc, "{} - fix".format(TOOL))
    tg.Start()
    try:
        with forms.ProgressBar(title="Re-associating {value} of {max_value}",
                               cancellable=True) as pb:
            for n, info in enumerate(todo):
                if pb.cancelled:
                    break
                results.append(lc.fix_element(doc, info))
                pb.update_progress(n + 1, len(todo))
        # Re-check the same runs so the report shows what is left.
        _, nets_after = lc.analyse(
            doc, [i.el for i in infos.values()
                  if i is not None and i.el.IsValidObject], expand=False)
        remaining = len([x for x in nets_after if x.mixed])
    except Exception:
        if tg.HasStarted() and not tg.HasEnded():
            tg.RollBack()
        raise

    if dry_run:
        tg.RollBack()
    else:
        tg.Assimilate()

    report_fixes(output, doc, results, dry_run, remaining)

    left = {}
    for r in results:
        if r.status != lc.FixResult.OK:
            left[r.info.key] = r.info.el
    for i in infos.values():
        if i is not None and i.manual:
            left[i.key] = i.el
    left = list(left.values())
    if left and not dry_run:
        _select(uidoc, [e for e in left if e.IsValidObject])
        output.print_md("Elements that still need manual work are selected.")
