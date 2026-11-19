# -*- coding: utf-8 -*-
"""UI flow for "Pipe & Size Sprinklers" (V1.1).

Modes:
  main   select heads + pick a main: branch lines across it (sprinklerpipe_core)
  riser  select heads + click the riser point: mains routed by the
         fire-sprinkler-design skill method (sprinklermain_core), then
         branch lines onto each main run
  size   pick the inlet pipe of a piped network: sizing only
Then the network downstream of the inlet is sized hydraulically or by the
pipe schedule (sprinklerhydro_core). One TransactionGroup = one undo;
Shift+Click does everything and rolls it back (dry run with full results).
"""
from __future__ import print_function

import json
import time

from pyrevit import revit, forms, script, DB, EXEC_PARAMS
from Autodesk.Revit.UI.Selection import ObjectType, ObjectSnapTypes, ISelectionFilter
from Autodesk.Revit.Exceptions import OperationCanceledException
from Autodesk.Revit.DB.Plumbing import Pipe, PipeType

import fpd_data
import sprinklerpipe_core as core
import sprinklermain_core as mains
import sprinklerhydro_core as hydro
import sprinklersize_core as sizing
from sprinklerpipe_dialog import (PipeDialog, Values, parse_costs,
                                  MODE_MAIN, MODE_RISER, MODE_SIZE)
import sprinklerlayout_space as spc
from sprinklerlayout_space import elem_name
from mepalign_core import eid_int, FailureCollector, start_transaction, physical_connectors

MM = core.MM
TITLE = u"Pipe & Size Sprinklers V1.1"
CONFIG_SECTION = "CustomTools_PipeSizeSprinklers"
CAT_SPRINKLER = int(DB.BuiltInCategory.OST_Sprinklers)


class _CatFilter(ISelectionFilter):
    def __init__(self, test):
        self.test = test

    def AllowElement(self, el):
        try:
            return self.test(el)
        except Exception:
            return False

    def AllowReference(self, ref, pt):
        return False


def _is_head(el):
    return el.Category is not None and eid_int(el.Category.Id) == CAT_SPRINKLER


def _is_pipe(el):
    return isinstance(el, Pipe)


def _load_values():
    try:
        raw = script.get_config(CONFIG_SECTION).get_option("last", "")
        if raw:
            return Values.from_dict(json.loads(raw))
    except Exception:
        pass
    return Values()


def _save_values(v):
    try:
        cfg = script.get_config(CONFIG_SECTION)
        cfg.last = json.dumps(v.to_dict())
        script.save_config()
    except Exception:
        pass


def _pipe_types(doc):
    out = [(elem_name(t), t.Id) for t in
           DB.FilteredElementCollector(doc).OfClass(PipeType)]
    out.sort(key=lambda t: t[0].lower())
    return out


def _levels(doc):
    lv = list(DB.FilteredElementCollector(doc).OfClass(DB.Level))
    lv.sort(key=lambda l: l.ProjectElevation)
    return [(u"{}   ({:+.3f} m)".format(elem_name(l), l.ProjectElevation * 0.3048), l.Id)
            for l in lv]


def _usual_fire_type(doc):
    """Type id used by most fire-protection pipes in the model, or None."""
    count = {}
    for p in DB.FilteredElementCollector(doc).OfClass(Pipe):
        try:
            if sizing.is_fire_protection(doc, p):
                k = eid_int(p.GetTypeId())
                count[k] = count.get(k, 0) + 1
        except Exception:
            continue
    if not count:
        return None
    best = max(count, key=lambda k: count[k])
    for name, tid in _pipe_types(doc):
        if eid_int(tid) == best:
            return tid
    return None


def _owned_by_other(doc, el):
    if not doc.IsWorkshared:
        return False
    try:
        return (DB.WorksharingUtils.GetCheckoutStatus(doc, el.Id)
                == DB.CheckoutStatus.OwnedByOtherUser)
    except Exception:
        return False


# --------------------------------------------------------------------------
# selection
# --------------------------------------------------------------------------
def _heads_from_selection(doc, uidoc):
    heads, pipes = [], []
    for eid in uidoc.Selection.GetElementIds():
        el = doc.GetElement(eid)
        if el is None:
            continue
        if _is_head(el):
            heads.append(el)
        elif _is_pipe(el):
            pipes.append(el)
    return heads, pipes


def _pick_heads(doc, uidoc):
    refs = uidoc.Selection.PickObjects(
        ObjectType.Element, _CatFilter(_is_head),
        u"{}: select the free heads, then Finish".format(TITLE))
    return [doc.GetElement(r.ElementId) for r in refs]


def _main_problem(doc, main):
    c = main.Location.Curve
    if not isinstance(c, DB.Line):
        return u"The main must be a straight pipe."
    a, b = c.GetEndPoint(0), c.GetEndPoint(1)
    if abs(a.Z - b.Z) > 1.0 * MM:
        return (u"The main must be horizontal (its ends differ by {:.0f} mm in "
                u"height).".format(abs(a.Z - b.Z) / MM))
    if c.Length < 300 * MM:
        return u"The main is too short."
    if _owned_by_other(doc, main):
        return u"The main is owned by another user: ask them to release it."
    return None


def _pick_feed_end(uidoc, a, b):
    """Ask which end of the main the water comes from (both ends free or
    both connected). Returns 'a' or 'b', None on Esc."""
    try:
        p = uidoc.Selection.PickPoint(
            ObjectSnapTypes.Endpoints | ObjectSnapTypes.Nearest,
            u"{}: click near the end of the main where the water comes IN".format(TITLE))
    except OperationCanceledException:
        return None
    da = (p.X - a[0]) ** 2 + (p.Y - a[1]) ** 2
    db = (p.X - b[0]) ** 2 + (p.Y - b[1]) ** 2
    return u"a" if da <= db else u"b"


def _no_pipe_zones(doc, level):
    """Host XY outlines of linked rooms on the level that pipes must not
    cross (lifts, shafts). ([polygons], [names])"""
    links = spc.loaded_links(doc)
    if not links:
        return [], []
    polys, names = [], []
    for rr in spc.rooms_on_level(links, level.ProjectElevation):
        name = spc.room_name(rr.room) or u""
        low = name.lower()
        if not any(k in low for k in fpd_data.NO_PIPE_KEYWORDS):
            continue
        try:
            sp = spc.space_from_room(rr, links)
        except Exception:
            sp = None
        if sp is not None and len(sp.outer) >= 3:
            polys.append(sp.outer)
            names.append(name)
    return polys, names


# --------------------------------------------------------------------------
# report
# --------------------------------------------------------------------------
def _link(output, hid):
    try:
        from System import Int64
        return output.linkify(DB.ElementId(Int64(hid)))
    except Exception:
        return u"{}".format(hid)


def _el_link(output, el):
    try:
        return output.linkify(el.Id)
    except Exception:
        return u"(rolled back)"


def _ext_text(plan):
    parts = []
    if plan.ext_a > 0:
        parts.append(u"{:.0f} mm before its start".format(plan.ext_a / MM))
    if plan.ext_b > 0:
        parts.append(u"{:.0f} mm past its end".format(plan.ext_b / MM))
    if not parts:
        return u""
    return u"Main extended {} (open end, cap it later).".format(u" and ".join(parts))


def _rows_summary(plans):
    rows = [r for p in plans for r in p.ok_rows]
    heads = sum(p.piped_heads for p in plans)
    skipped = sum(len(p.all_skipped()) for p in plans)
    lines = [u"{} head(s) on {} branch line(s).".format(heads, len(rows))]
    if any(p.riser for p in plans):
        lines.append(u"Branches rise/drop from the main on risers.")
    arms = sum(1 for r in rows for h in r.heads if h.arm)
    snaps = sum(1 for r in rows for h in r.heads if h.move)
    if snaps:
        lines.append(u"{} head(s) moved onto their branch line.".format(snaps))
    if arms:
        lines.append(u"{} arm-over(s).".format(arms))
    if skipped:
        lines.append(u"{} head(s) NOT piped (see the report).".format(skipped))
    return lines


def _report_rows(output, plans, dry_run):
    table = []
    k = 0
    for p in plans:
        for r in p.rows:
            k += 1
            if r.problem:
                res = u"not piped: {}".format(r.problem)
            elif not r.heads:
                res = u"no heads left"
            elif r.done:
                res = u"would pipe (rolled back)" if dry_run else u"piped"
            else:
                res = u"FAILED: {}".format(r.error or u"not run")
            table.append([k, len(r.heads), u"centre" if r.centre else u"end",
                          sum(1 for h in r.heads if h.arm), res,
                          u"; ".join(r.warnings) or u"-"])
    if table:
        output.print_table(table, columns=[u"Branch", u"Heads", u"Feed", u"Arm-overs",
                                           u"Result", u"Notes"])
    for p in plans:
        ext = _ext_text(p)
        if ext:
            output.print_md(u"- {}".format(ext))
    skipped = [s for p in plans for s in p.all_skipped()]
    if skipped:
        output.print_md(u"### Heads not piped")
        for h, why in skipped:
            output.print_md(u"- {}: {}".format(_link(output, h.id), why))


def _bar_psi(psi):
    return u"{:.2f} bar ({:.1f} psi)".format(fpd_data.bar(psi), psi)


def _lpm_gpm(gpm):
    return u"{:.0f} L/min ({:.0f} gpm)".format(fpd_data.lpm(gpm), gpm)


def _report_sizing(output, nw, res, applied, dry_run, values):
    if res is None:
        return
    if res.method == u"schedule":
        output.print_md(u"## Sizing: NFPA 13 Ordinary Hazard pipe schedule (steel)")
        output.print_md(u"25 mm 2, 32 mm 3, 40 mm 5, 50 mm 10, 65 mm 20, 80 mm 40, "
                        u"90 mm 65, 100 mm 100 heads. No hydraulic calculation, "
                        u"velocity, material or cost.")
        if nw is not None:
            output.print_md(u"Network: {} head(s), {} pipe(s){}{}.".format(
                nw.heads, nw.pipes,
                u", {} pipe(s) with no head downstream (left as they are)".format(nw.none)
                if nw.none else u"",
                u"; feed taken as the largest pipe" if nw.root_auto else u""))
            if nw.loops:
                output.print_md(u"- **{} loop(s)**: a looped / gridded network can't be "
                                u"sized by the schedule; the result follows one spanning "
                                u"tree, check it by hand.".format(nw.loops))
    else:
        output.print_md(u"## Sizing: hydraulic (NFPA 13 density/area, least cost)")
    if nw is not None and res.method != u"schedule":
        net = nw.net
        output.print_md(
            u"Network: {} head(s), {} pipe(s), {} branch line(s), {} candidate design "
            u"area(s){}{}.".format(
                len(net.head_nodes()), len(nw.node_pipe), len(net.rows), res.areas,
                u", {} kept at their size".format(res.fixed) if res.fixed else u"",
                u", {} tap(s): main length past a tap is counted (conservative)".format(nw.taps)
                if nw.taps else u""))
        if nw.no_data:
            output.print_md(u"- {} head(s) without Distribute data: their hazard is "
                            u"**{}** and their coverage the max area per head "
                            u"(conservative).".format(nw.no_data, values.hazard))
        if nw.flex:
            output.print_md(u"- {} flexible drop(s): counted as straight pipe of their "
                            u"size and length; use the listed equivalent length for "
                            u"the final calculation.".format(len(nw.flex)))
        if nw.no_k:
            output.print_md(u"- {} head(s) without a K-Factor parameter: the hazard's "
                            u"default K is used.".format(nw.no_k))
    if not res.ok:
        output.print_md(u"**Not sized: {}**".format(res.reason))
        for t in res.trace:
            output.print_md(u"- {}".format(t))
        return
    g = res.governing
    if g:
        hose = res.hose_gpm
        total = g["q_root"] + hose
        storage_m3 = fpd_data.lpm(total) * res.duration / 1000.0
        output.print_md(u"### Governing design area")
        output.print_md(
            u"- {} heads, {} ({:.0f} m² at {:.1f} mm/min), anchor head {}".format(
                g["N"], fpd_data.HAZARDS[g["hazard"]]["label"],
                g["design_area"] / fpd_data.M2, g["density"] * 40.746,
                _link(output, g["anchor_id"]) if g.get("anchor_id") is not None else u"-"))
        output.print_md(u"- At the inlet: **{}** at **{}** (budget {})".format(
            _lpm_gpm(g["q_root"]), _bar_psi(g["p_root"]), _bar_psi(res.budget)))
        output.print_md(u"- With hose allowance {}: **{}**; water storage for {} min: "
                        u"**{:.1f} m³**".format(_lpm_gpm(hose), _lpm_gpm(total),
                                               res.duration, storage_m3))
        if res.max_flow and abs(res.max_flow["q_root"] - g["q_root"]) > 1.0:
            output.print_md(u"- Highest-flow area: {} at {} (tree calc)".format(
                _lpm_gpm(res.max_flow["q_root"]), _bar_psi(res.max_flow["p_root"])))
        output.print_md(u"_Optimizer: " + u"; ".join(res.trace) +
                        u" ({:.1f} s)._".format(res.secs))
        rows = []
        for hid, q, p, pmin in res.head_rows[:25]:
            rows.append([_link(output, hid), u"{:.0f}".format(fpd_data.lpm(q)),
                         u"{:.2f}".format(fpd_data.bar(p)), u"{:.2f}".format(fpd_data.bar(pmin))])
        if rows:
            output.print_md(u"### Flowing heads (governing area)")
            output.print_table(rows, columns=[u"Head", u"Q L/min", u"P bar", u"Min P bar"])
        rows = []
        for pid, dn, q, v in res.pipe_rows[:30]:
            rows.append([_link(output, pid), u"{:g}".format(dn),
                         u"{:.0f}".format(fpd_data.lpm(q)), u"{:.2f}".format(v / fpd_data.FPS_PER_MPS)])
        if rows:
            output.print_md(u"### Busiest pipes (governing area)")
            output.print_table(rows, columns=[u"Pipe", u"DN", u"Q L/min", u"v m/s"])
    # size changes
    by = {}
    for ch in res.changes:
        by.setdefault((ch.old_mm, ch.new_mm), []).append(ch)
    verb = u"would change" if dry_run or not applied else u"changed"
    output.print_md(u"### Sizes: {} pipe(s) {}, {} unchanged".format(
        len(res.changes), verb, res.same))
    for (old, new), items in sorted(by.items()):
        failed = [c for c in items if c.ok is False]
        output.print_md(u"- {:g} -> {:g} mm: {} pipe(s){}".format(
            old, new, len(items), u", {} FAILED".format(len(failed)) if failed else u""))
    for c in [c for c in res.changes if c.ok is False][:20]:
        output.print_md(u"- {}: {}".format(_el_link(output, c.pipe), c.note))
    for pipe, want in res.nosize[:20]:
        output.print_md(u"- {}: {:g} mm is not in its pipe type".format(_el_link(output, pipe), want))
    for pipe, n in res.over[:20]:
        output.print_md(u"- {}: feeds {} heads, beyond the schedule (hydraulic "
                        u"calculation needed)".format(_el_link(output, pipe), n))
    if applied is not None:
        if applied.fit_bad:
            output.print_md(u"### Fittings to check")
            for el, why in applied.fit_bad[:20]:
                output.print_md(u"- {}: {}".format(_el_link(output, el) if el else u"-", why))
        if applied.red_moved or applied.red_skipped:
            output.print_md(u"- {} reducer(s) slid off a fitting; {} not".format(
                applied.red_moved, len(applied.red_skipped)))


def _open_ends(doc, ids):
    out = []
    for eid in ids:
        el = doc.GetElement(eid)
        if el is None:
            continue
        for c in physical_connectors(el):
            if c.ConnectorType == DB.ConnectorType.End and not c.IsConnected:
                out.append(el)
                break
    return out


# --------------------------------------------------------------------------
# piping
# --------------------------------------------------------------------------
def _pipe_rows(ctx, plan, heads_by_id):
    """Extend the main if needed, then pipe every row of `plan`."""
    err = core.extend_main(ctx, plan.ext_a, plan.ext_b, FailureCollector, start_transaction)
    if err:
        for r in plan.ok_rows:
            r.error = u"could not extend the main: {}".format(err)
        return
    ctx.zb, ctx.riser = plan.zb, plan.riser
    rows = plan.ok_rows
    if len(rows) > 5:
        with forms.ProgressBar(title=u"Piping branch {value} of {max_value}",
                               cancellable=False) as pb:
            for i, r in enumerate(rows):
                core.apply_row(ctx, r, heads_by_id, FailureCollector, start_transaction)
                pb.update_progress(i + 1, len(rows))
    else:
        for r in rows:
            core.apply_row(ctx, r, heads_by_id, FailureCollector, start_transaction)


def _plan_on(ctx, infos, values, level, free_a=None, free_b=None):
    opts = core.Opts(values.row_tol_mm, values.min_straight_mm, values.snap)
    zb = level.ProjectElevation + values.elev_mm * MM
    return core.plan_rows(ctx.a, ctx.b, ctx.zm, infos, zb, opts,
                          main_dia=ctx.main_dia, drop_dia=ctx.dia,
                          main_tap=ctx.main_tap, cross_ok=ctx.main_cross,
                          free_a=ctx.free_a if free_a is None else free_a,
                          free_b=ctx.free_b if free_b is None else free_b,
                          max_ext=values.max_ext_mm * MM if values.extend else 0.0,
                          blocked=ctx.blocked)


def _infos(heads):
    out = []
    for h in heads:
        hi = core.read_head(h, elem_name(h))
        if hi is not None:
            out.append(hi)
    return out


# --------------------------------------------------------------------------
# sizing
# --------------------------------------------------------------------------
def _hydro_opts(values, new_ids):
    o = hydro.Options()
    o.method = values.method
    o.hazard = fpd_data.hazard_key(values.hazard) or u"oh1"
    o.budget_bar = values.budget_bar
    o.c = values.c
    o.material = values.material
    o.min_head_bar = values.min_head_bar
    o.min_branch_mm = values.min_branch_mm
    o.min_main_mm = values.min_main_mm
    o.ratio = values.ratio
    o.vmax_mps = values.vmax_mps
    o.ga_s = values.ga_s
    o.costs = parse_costs(values.costs) or dict(fpd_data.DEFAULT_PIPE_COST_PER_FT)
    # only the picked-main mode has existing pipes downstream of the inlet;
    # in riser mode every pipe (pieces split off by tees included) is new
    o.keep_existing = values.keep_existing and values.mode == MODE_MAIN
    o.new_ids = set(new_ids)
    return o


def _size(doc, inlet_pipe, inlet_xyz, values, new_ids, root_known=True):
    """(Network, SizeResult) or (None, SizeResult with the reason).
    Schedule: (ScheduleNet, SizeResult); inlet_pipe is only a seed of the
    network, and the feed when root_known."""
    hopts = _hydro_opts(values, new_ids)
    if values.method == u"schedule":
        keep = set(int(i) for i in new_ids) if hopts.keep_existing else None
        return hydro.size_schedule_oh(doc, [inlet_pipe],
                                      inlet_pipe if root_known else None, keep,
                                      inlet_xyz if root_known else None)
    hazards = fpd_data.HAZARDS
    res = hydro.SizeResult()
    res.method = values.method
    try:
        nw = hydro.read_network(doc, inlet_pipe, inlet_xyz, hopts, hazards)
    except Exception as ex:
        res.reason = u"the network could not be read: {}".format(ex)
        return None, res
    if nw.loops:
        res.reason = (u"the network has {} loop(s) (grid / looped mains): a tree "
                      u"is needed for this calculation".format(nw.loops))
        return nw, res
    with forms.ProgressBar(title=u"Hydraulic sizing (about {:g} s)...".format(
            values.ga_s + 2), indeterminate=True, cancellable=False):
        return nw, hydro.size_hydraulic(nw, hopts, hazards)


def _apply(doc, nw, res):
    """Apply the size changes (skipping pipes owned by other users)."""
    keep = []
    for ch in res.changes:
        if _owned_by_other(doc, ch.pipe):
            ch.ok, ch.note = False, u"owned by another user"
        else:
            keep.append(ch)
    res_changes = res.changes
    res.changes = keep
    applied = hydro.apply_sizes(doc, nw, res, FailureCollector())
    res.changes = res_changes
    return applied


# --------------------------------------------------------------------------
def run():
    doc = revit.doc
    uidoc = revit.uidoc
    view = doc.ActiveView
    output = script.get_output()
    dry_run = bool(EXEC_PARAMS.config_mode)
    if not isinstance(view, DB.ViewPlan):
        forms.alert(u"Open a floor plan (or ceiling plan) first.", title=TITLE)
        return

    values = _load_values()
    types = _pipe_types(doc)
    values.type_id = None
    for name, tid in types:
        if values.type_name and name == values.type_name:
            values.type_id = tid
    sel_heads, sel_pipes = _heads_from_selection(doc, uidoc)
    if values.type_id is None and sel_pipes:
        values.type_id = sel_pipes[0].GetTypeId()
    if values.type_id is None:
        values.type_id = _usual_fire_type(doc)
    if view.GenLevel is not None:
        values.level_id = view.GenLevel.Id
    dlg = PipeDialog(types, _levels(doc), values, dry_run)
    dlg.ShowDialog()
    if dlg.result is None:
        return
    values = dlg.result
    _save_values(values)

    if values.mode == MODE_SIZE:
        _run_size_only(doc, uidoc, output, values, dry_run)
    elif values.mode == MODE_RISER:
        _run_riser(doc, uidoc, output, values, dry_run, sel_heads)
    else:
        _run_main(doc, uidoc, output, values, dry_run, sel_heads, sel_pipes)


def _header(output, values, dry_run, what):
    output.print_md(u"# {}{}".format(TITLE, u" (dry run: everything rolled back)"
                                     if dry_run else u""))
    output.print_md(what)


def _finish_group(tg, dry_run, changed):
    if dry_run or not changed:
        tg.RollBack()
    else:
        tg.Assimilate()


def _run_size_only(doc, uidoc, output, values, dry_run):
    if values.method == u"none":
        forms.alert(u"Size only with 'Don't size': nothing to do.", title=TITLE)
        return
    schedule = values.method == u"schedule"
    prompt = (u"{}: pick any pipe of the network".format(TITLE) if schedule else
              u"{}: pick the inlet pipe, near the end the water comes IN".format(TITLE))
    try:
        ref = uidoc.Selection.PickObject(ObjectType.Element, _CatFilter(_is_pipe), prompt)
    except OperationCanceledException:
        return
    pipe = doc.GetElement(ref.ElementId)
    c = pipe.Location.Curve
    gp = ref.GlobalPoint or c.Evaluate(0.5, True)
    a, b = c.GetEndPoint(0), c.GetEndPoint(1)
    inlet = a if a.DistanceTo(gp) <= b.DistanceTo(gp) else b
    t0 = time.time()
    nw, res = _size(doc, pipe, inlet, values, [], root_known=not schedule)
    _header(output, values, dry_run, u"Size only, network of pipe {}.".format(
        _el_link(output, pipe)))
    applied = None
    if res.ok and res.changes and not dry_run:
        if forms.alert(u"{} pipe(s) to resize ({} unchanged). Apply?".format(
                len(res.changes), res.same), title=TITLE, yes=True, no=True):
            tg = DB.TransactionGroup(doc, TITLE)
            tg.Start()
            try:
                applied = _apply(doc, nw, res)
                _finish_group(tg, False, True)
            except Exception:
                if tg.HasStarted() and not tg.HasEnded():
                    tg.RollBack()
                raise
    _report_sizing(output, nw, res, applied, dry_run, values)
    output.print_md(u"_{:.1f} s_".format(time.time() - t0))


def _run_main(doc, uidoc, output, values, dry_run, heads, pipes):
    try:
        if not heads:
            heads = _pick_heads(doc, uidoc)
        if len(pipes) == 1:
            main = pipes[0]
        else:
            ref = uidoc.Selection.PickObject(
                ObjectType.Element, _CatFilter(_is_pipe),
                u"{}: pick the main pipe".format(TITLE))
            main = doc.GetElement(ref.ElementId)
    except OperationCanceledException:
        return
    if not heads:
        return
    problem = _main_problem(doc, main)
    if problem:
        forms.alert(problem, title=TITLE)
        return
    level = doc.GetElement(values.level_id)
    ctx = core.Ctx(doc, main, values.type_id, level, values.drop_mm * MM)
    # where the water comes in: the end that leads on to more pipe (an
    # open end or an end cap is a dead end)
    dead_a = ctx.free_a or _capped(ctx.piece_a, ctx.a)
    dead_b = ctx.free_b or _capped(ctx.piece_b, ctx.b)
    feed_known = dead_a != dead_b
    if feed_known:
        feed = u"b" if dead_a else u"a"
    elif values.method in (u"none", u"schedule"):
        feed = u"a"          # schedule: the largest pipe is taken as the feed
    else:
        feed = _pick_feed_end(uidoc, ctx.a, ctx.b)
        if feed is None:
            return
    feed_xy = ctx.a if feed == u"a" else ctx.b
    infos = _infos(heads)
    heads_by_id = dict((eid_int(h.Id), h) for h in heads)
    plan = _plan_on(ctx, infos, values, level)
    if plan.error:
        forms.alert(plan.error, title=TITLE)
        return
    if not plan.ok_rows:
        _header(output, values, dry_run, u"Nothing to pipe.")
        _report_rows(output, [plan], dry_run)
        return
    if not dry_run:
        lines = _rows_summary([plan])
        ext = _ext_text(plan)
        if ext:
            lines.append(ext)
        if values.method != u"none":
            lines.append(u"Then size the network ({}).".format(values.method))
        if not forms.alert(u"\n".join(lines) + u"\n\nPipe them?", title=TITLE,
                           yes=True, no=True):
            return

    t0 = time.time()
    nw = res = applied = None
    tg = DB.TransactionGroup(doc, TITLE)
    tg.Start()
    try:
        _pipe_rows(ctx, plan, heads_by_id)
        done = any(r.done for r in plan.ok_rows)
        new_ids = [eid for r in plan.rows for eid in r.new_ids]
        if done and values.method != u"none":
            run = core.walk_run(doc, doc.GetElement(ctx.main_run[0]))
            ends = [(run.a, run.piece_a), (run.b, run.piece_b)]
            ends.sort(key=lambda e: (e[0][0] - feed_xy[0]) ** 2 + (e[0][1] - feed_xy[1]) ** 2)
            (ex, ey), inlet_pipe = ends[0]
            inlet = DB.XYZ(ex, ey, run.z)
            nw, res = _size(doc, inlet_pipe, inlet, values, [eid_int(i) for i in new_ids],
                            root_known=feed_known or values.method != u"schedule")
            if res.ok and res.changes:
                applied = _apply(doc, nw, res)
        _finish_group(tg, dry_run, done)
    except Exception:
        if tg.HasStarted() and not tg.HasEnded():
            tg.RollBack()
        raise
    _header(output, values, dry_run, u"Main {} ({}), branches at {:g} mm from {}.".format(
        _el_link(output, main), ctx.system_name or u"no system", values.elev_mm,
        elem_name(level)))
    _report_rows(output, [plan], dry_run)
    if not dry_run:
        _report_open(output, doc, new_ids)
    _report_sizing(output, nw, res, applied, dry_run, values)
    output.print_md(u"_{:.1f} s_".format(time.time() - t0))


def _capped(piece, end_xy):
    """True when the main's end at end_xy is closed by a cap fitting."""
    try:
        c = core.nearest_connector_xy(piece, end_xy)
        if c is None or not c.IsConnected:
            return False
        owners = [r.Owner for r in c.AllRefs
                  if r.Owner is not None and r.Owner.Id != piece.Id
                  and r.ConnectorType != DB.ConnectorType.Logical]
        return bool(owners) and all(
            getattr(getattr(o, "MEPModel", None), "PartType", None) == DB.PartType.Cap
            for o in owners)
    except Exception:
        return False


def _report_open(output, doc, new_ids):
    opened = _open_ends(doc, new_ids)
    if opened:
        output.print_md(u"### Open pipe ends on new pipes: {} (connect or cap)".format(len(opened)))
        for el in opened[:30]:
            output.print_md(u"- {}".format(_el_link(output, el)))
    elif new_ids:
        output.print_md(u"Self-check: no open end on the new pipes.")


def _run_riser(doc, uidoc, output, values, dry_run, heads):
    try:
        if not heads:
            heads = _pick_heads(doc, uidoc)
        if not heads:
            return
        p = uidoc.Selection.PickPoint(
            ObjectSnapTypes.Endpoints | ObjectSnapTypes.Intersections |
            ObjectSnapTypes.Centers | ObjectSnapTypes.Nearest,
            u"{}: click the riser / floor control assembly point".format(TITLE))
    except OperationCanceledException:
        return
    riser_xy = (p.X, p.Y)
    level = doc.GetElement(values.level_id)
    zm = level.ProjectElevation + values.main_elev_mm * MM
    infos = []
    skipped = []
    for hi in _infos(heads):
        if hi.connected:
            skipped.append((hi, u"already connected"))
        else:
            infos.append(hi)
    by_id = dict((hi.id, hi) for hi in infos)
    polys, zone_names = _no_pipe_zones(doc, level)
    clear = (values.min_straight_mm + values.main_mm / 2.0 + values.drop_mm + 50.0) * MM
    mplan = mains.plan_mains(infos, riser_xy, values.axis, values.row_tol_mm * MM,
                             clear, polys)
    if mplan.error:
        forms.alert(u"Could not route the mains: {}".format(mplan.error), title=TITLE)
        return
    for hid, why in mplan.unreached:
        if hid in by_id:
            skipped.append((by_id[hid], why))
    pipe_type = doc.GetElement(values.type_id)
    sys_id, sys_name = mains.fire_system_type(doc)
    if sys_id is None:
        forms.alert(u"No piping system type in the model.", title=TITLE)
        return
    if not dry_run:
        fed = sum(len(r["heads"]) for r in mplan.runs)
        lines = [u"Mains: {} straight run(s), {:.1f} m, {} junction(s), at {:g} mm "
                 u"from the level ({}).".format(len(mplan.runs), mplan.main_length * 0.3048,
                                               len(mplan.joints), values.main_elev_mm, sys_name),
                 u"{} head(s) to pipe on branch lines at {:g} mm.".format(fed, values.elev_mm)]
        if zone_names:
            lines.append(u"Kept out of: {}.".format(u", ".join(sorted(set(zone_names)))[:200]))
        if skipped:
            lines.append(u"{} head(s) can't be reached (see the report).".format(len(skipped)))
        if values.method != u"none":
            lines.append(u"Then size the network ({}).".format(values.method))
        if not forms.alert(u"\n".join(lines) + u"\n\nRoute and pipe them?", title=TITLE,
                           yes=True, no=True):
            return

    t0 = time.time()
    heads_by_id = dict((eid_int(h.Id), h) for h in heads)
    plans = []
    nw = res = applied = None
    new_ids = []
    main_error = None
    tg = DB.TransactionGroup(doc, TITLE)
    tg.Start()
    try:
        collector = FailureCollector()
        t = start_transaction(doc, u"Pipe & Size: mains", collector)
        try:
            run_ids = mains.build_mains(doc, mplan, values.type_id, sys_id, level, zm,
                                        values.main_mm * MM,
                                        core._has_rules(pipe_type, "Crosses"))
            if t.Commit() != DB.TransactionStatus.Committed:
                main_error = u"; ".join(collector.errors[:2]) or u"rolled back"
        except Exception as ex:
            if t.HasStarted() and not t.HasEnded():
                t.RollBack()
            main_error = u"{}".format(ex)
        if main_error is None:
            for ids in run_ids:
                new_ids.extend(ids)
            riser_pt = DB.XYZ(riser_xy[0], riser_xy[1], zm)
            for ri, r in enumerate(mplan.runs):
                if not r["heads"]:
                    continue
                first = doc.GetElement(run_ids[ri][0])
                ctx = core.Ctx(doc, first, values.type_id, level, values.drop_mm * MM)
                hs = [by_id[h] for h in r["heads"] if h in by_id]
                # only leaf ends may be extended; never the riser end
                fa = ctx.free_a and _dist2(ctx.a, riser_xy) > (5 * MM) ** 2
                fb = ctx.free_b and _dist2(ctx.b, riser_xy) > (5 * MM) ** 2
                plan = _plan_on(ctx, hs, values, level, fa, fb)
                if plan.error:
                    for h in hs:
                        skipped.append((h, plan.error))
                    continue
                plans.append(plan)
                _pipe_rows(ctx, plan, heads_by_id)
            new_ids.extend(eid for p_ in plans for r in p_.rows for eid in r.new_ids)
            done = any(r.done for p_ in plans for r in p_.ok_rows)
            if done and values.method != u"none":
                # the root run may have been split by branch tees since:
                # walk it again and take the piece at the riser end
                root_ri = _root_run(mplan)
                run = core.walk_run(doc, doc.GetElement(run_ids[root_ri][0]))
                ends = [(run.a, run.piece_a), (run.b, run.piece_b)]
                ends.sort(key=lambda e: _dist2(e[0], riser_xy))
                inlet_pipe = ends[0][1]
                all_main = set(eid_int(i) for ids in run_ids for i in ids)
                all_main.update(eid_int(p.Id) for p in run.pieces)
                new_int = set(eid_int(i) for i in new_ids) | all_main
                nw, res = _size(doc, inlet_pipe, riser_pt, values, list(new_int))
                if res.ok and res.changes:
                    applied = _apply(doc, nw, res)
            _finish_group(tg, dry_run, True)
        else:
            tg.RollBack()
    except Exception:
        if tg.HasStarted() and not tg.HasEnded():
            tg.RollBack()
        raise
    _header(output, values, dry_run,
            u"Mains routed from the riser point at {:g} mm, branches at {:g} mm from "
            u"{} ({}).".format(values.main_elev_mm, values.elev_mm, elem_name(level), sys_name))
    if main_error:
        output.print_md(u"**The mains could not be modelled: {}. Nothing was changed.**"
                        .format(main_error))
        return
    output.print_md(u"Mains: {} run(s), {:.1f} m. The run at the riser point is left "
                    u"open: connect it to the riser / floor control assembly.".format(
                        len(mplan.runs), mplan.main_length * 0.3048))
    if polys:
        output.print_md(u"Kept out of: {}.".format(u", ".join(sorted(set(zone_names)))))
    _report_rows(output, plans, dry_run)
    if skipped:
        output.print_md(u"### Heads not reached")
        for h, why in skipped:
            output.print_md(u"- {}: {}".format(_link(output, h.id), why))
    if not dry_run:
        _report_open(output, doc, new_ids)
    _report_sizing(output, nw, res, applied, dry_run, values)
    output.print_md(u"_{:.1f} s_".format(time.time() - t0))


def _dist2(a, b):
    return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2


def _root_run(mplan):
    """Index of the main run that starts or ends at the riser point."""
    best, bd = 0, None
    for ri, r in enumerate(mplan.runs):
        for end in (r["a"], r["b"]):
            d = _dist2(end, mplan.root_xy)
            if bd is None or d < bd:
                best, bd = ri, d
    return best
