# -*- coding: utf-8 -*-
"""UI flow for the "Size Sprinkler Pipes" button: plan, confirm, apply,
report. The sizing logic is in sprinklersize_core.py."""
from __future__ import print_function

from pyrevit import revit, forms, script, EXEC_PARAMS

import sprinklersize_core as core
from mepalign_core import FailureCollector, eid_int


def _link(output, el):
    try:
        return output.linkify(el.Id)
    except Exception:
        return u"{}".format(eid_int(el.Id))


def _fmt(mm):
    return u"{:g}".format(mm)


def _report(output, plan, dry_run):
    output.print_md(u"## Size sprinkler pipes - NFPA 13 Ordinary Hazard{}"
                    .format(u" (dry run)" if dry_run else u""))
    output.print_md(
        u"{} network(s), {} sprinkler(s). **{}** pipe(s) {} change, {} "
        u"already correct, {} outside the schedule, {} with no sprinkler "
        u"downstream.".format(
            plan.networks, plan.sprinklers, len(plan.changes),
            u"would" if dry_run else u"to", plan.same, len(plan.over),
            len(plan.none)))

    by = {}
    for ch in plan.changes:
        by.setdefault((ch.old_mm, ch.new_mm), []).append(ch)
    if by:
        output.print_md(u"### Changes (old mm -> new mm)")
        for (old, new), items in sorted(by.items()):
            failed = [c for c in items if c.ok is False]
            output.print_md(u"- {} -> {}: {} pipe(s){}".format(
                _fmt(old), _fmt(new), len(items),
                u", {} FAILED".format(len(failed)) if failed else u""))
    failed = [c for c in plan.changes if c.ok is False]
    if failed:
        output.print_md(u"### Failed")
        for c in failed:
            output.print_md(u"- {} ({} -> {} mm): {}".format(
                _link(output, c.pipe), _fmt(c.old_mm), _fmt(c.new_mm),
                c.note))
    if plan.over:
        output.print_md(u"### More than 100 sprinklers - hydraulic "
                        u"calculation needed (left unchanged)")
        for p, n in plan.over[:60]:
            output.print_md(u"- {} ({} sprinklers, {} mm)".format(
                _link(output, p), n, _fmt(core.pipe_diameter_mm(p))))
        if len(plan.over) > 60:
            output.print_md(u"- ... and {} more".format(len(plan.over) - 60))
    if plan.nosize:
        output.print_md(u"### Size not in the pipe segment (left unchanged)")
        for p, want in plan.nosize[:40]:
            output.print_md(u"- {} wants {} mm".format(_link(output, p),
                                                       _fmt(want)))
    output.print_md(u"### Fittings and reducers")
    output.print_md(u"- {} fitting connector(s) matched to their pipe\n"
                    u"- {} reducer(s) slid {:g} mm off their fitting".format(
                        plan.fit_fixed, plan.red_moved, core.GAP_MM))
    for el, why in plan.fit_bad[:60]:
        output.print_md(u"- NOT resized: {} - {}".format(_link(output, el),
                                                         why))
    for el, why in plan.red_skipped[:60]:
        output.print_md(u"- reducer {} not moved: {}".format(
            _link(output, el), why))
    if plan.loop_nets:
        output.print_md(u"### Looped networks - check by hand")
        for p, n in plan.loop_nets:
            output.print_md(u"- network fed from {} has {} loop(s); sizes "
                            u"there may be too small".format(_link(output, p),
                                                             n))
    if plan.none:
        output.print_md(u"### No sprinkler downstream (left unchanged)")
        for p in plan.none[:40]:
            output.print_md(u"- {}".format(_link(output, p)))


def run():
    doc = revit.doc
    view = doc.ActiveView
    output = script.get_output()
    dry_run = bool(EXEC_PARAMS.config_mode)     # Shift+Click

    if view is None or view.IsTemplate or not hasattr(view, "GenLevel"):
        forms.alert("Open a plan view and run it again.", exitscript=True)

    only = set(eid_int(i) for i in revit.uidoc.Selection.GetElementIds())
    plan = core.make_plan(doc, view, only or None)
    if plan.networks == 0:
        forms.alert("No fire-protection pipes in this view.", exitscript=True)
    if only and not (plan.changes or plan.same or plan.over or plan.none
                     or plan.nosize):
        forms.alert("The selection has no fire-protection pipes.",
                    exitscript=True)

    if dry_run:
        _report(output, plan, True)
        return
    if not plan.changes:
        _report(output, plan, False)
        forms.alert("Nothing to change: every pipe already matches the "
                    "schedule (or is outside it). See the report.")
        return

    ok = forms.alert(
        "{} of {} pipes will change size.\n{} pipes feed more than 100 "
        "sprinklers and stay as they are.\n\nShift+Click first if you want "
        "the full report before changing anything.\n\nFittings are resized "
        "to match, and reducers are slid {:g} mm off their fitting.\n\n"
        "Apply the new sizes?".format(
            len(plan.changes), plan.same + len(plan.changes),
            len(plan.over), core.GAP_MM),
        yes=True, no=True)
    if not ok:
        script.exit()

    collector = FailureCollector()
    core.apply_plan(doc, plan, collector)
    _report(output, plan, False)
