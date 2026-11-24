# -*- coding: utf-8 -*-
"""UI flow for "Pipe & Size Sprinklers" (V2.1).

Modes:
  room   click inside ONE room (as in Distribute Sprinklers), pick the main:
         every free head of the room is piped on an F (one stem, branch
         lines off it, sprinklerroom_core), all new pipes inside the room,
         joined to the main by ONE tee; then sized by the pipe schedule
  size   pick the inlet pipe of a piped network: pipe-schedule sizing only
One TransactionGroup = one undo; Shift+Click does everything and rolls it
back (dry run with full results).
"""
from __future__ import print_function

import json
import time

from pyrevit import revit, forms, script, DB, EXEC_PARAMS
from Autodesk.Revit.UI.Selection import ObjectType, ObjectSnapTypes, ISelectionFilter
from Autodesk.Revit.Exceptions import OperationCanceledException
from Autodesk.Revit.DB.Plumbing import Pipe, PipeType

import ct_log
import fpd_data
import sprinklerpipe_core as core
import sprinklerroom_core as rc
import sprinklersize_core as sizing
from sprinklerpipe_dialog import PipeDialog, Values, MODE_SIZE, TITLE
import sprinklerlayout_space as spc
from sprinklerlayout_space import elem_name
from mepalign_core import eid_int, FailureCollector, start_transaction, physical_connectors

MM = core.MM
CONFIG_SECTION = "CustomTools_PipeSizeSprinklers"
CAT_SPRINKLER = int(DB.BuiltInCategory.OST_Sprinklers)


LOG_TOOL = u"Pipe & Size Sprinklers"     # logs/pipe-size-sprinklers/


def _p3(p):
    return ct_log.xyz(p)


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


# --------------------------------------------------------------------------
# the room
# --------------------------------------------------------------------------
def _room_key(rr):
    return (rr.link.id, spc._eid(rr.room.Id))   # same key as space_from_room


def _pick_space(doc, uidoc, level, links, rooms, failures, log):
    """The room outline: a filled region selected before the click, else
    the linked room (or the walls around it) at a clicked point. None on
    Esc or failure (reason in failures)."""
    z = level.ProjectElevation
    sel = [doc.GetElement(i) for i in uidoc.Selection.GetElementIds()]
    regions = [r for r in sel if isinstance(r, DB.FilledRegion)]
    log(u"room: {} link(s), {} linked room(s) on the level, {} selected, {} filled region(s){}",
        len(links), len(rooms), len(sel), len(regions),
        u": outline from {}".format(eid_int(regions[0].Id)) if regions else u"")
    if regions:
        from sprinklerlayout_ui import _spaces_from_regions
        spaces = _spaces_from_regions(regions[:1], z, links, failures)
        return spaces[0] if spaces else None
    if not links:
        failures.append((u"room", u"no loaded Revit link: load the architectural model, "
                                  u"or select a filled region outlining the room first"))
        return None
    try:
        p = uidoc.Selection.PickPoint(getattr(ObjectSnapTypes, "None"),
                                      u"{}: click inside the room to pipe".format(TITLE))
    except OperationCanceledException:
        log(u"room: click cancelled")
        return None
    log(u"room: clicked {}", _p3(p))
    rr = spc.room_at(rooms, p.X, p.Y)
    sp, why = None, None
    if rr is not None:
        log(u"room: linked room '{}' number {} in link '{}' (key {})",
            spc.room_name(rr.room), rr.room.Number, rr.link.name, _room_key(rr))
        try:
            sp = spc.space_from_room(rr, links)
            if sp is None:
                why = u"room {} has no boundary".format(rr.room.Number)
        except Exception as ex:
            log.exc(u"space_from_room")
            why = u"room boundary: {}".format(ex)
    else:
        log(u"room: no linked room at the click: tracing the walls")
    if sp is None and why is None:
        try:
            sp, why = spc.space_from_walls(links, p.X, p.Y, z)
        except Exception as ex:
            log.exc(u"space_from_walls")
            sp, why = None, u"tracing walls: {}".format(ex)
    if sp is None:
        log(u"room: FAILED: {}", why)
        failures.append((u"click at ({:.2f}, {:.2f}) m".format(p.X * 0.3048, p.Y * 0.3048),
                         why))
    return sp


def _log_space(log, sp):
    x0, y0, x1, y1 = sp.bbox
    log(u"room: '{}' from {} ({}), key {}, {:.2f} m2, bbox {}..{} m, angle {:.2f}, notes {}",
        sp.label, sp.source, type(sp).__name__, sp.key, sp.area * 0.09290304,
        ct_log.xy((x0, y0)), ct_log.xy((x1, y1)), sp.angle * 57.29578,
        u"; ".join(sp.notes) or u"-")
    outer = getattr(sp, "outer", None)
    if outer:
        log(u"room: outline mm: {}",
            u" ".join(u"{:.0f},{:.0f}".format(x / MM, y / MM) for x, y in outer))
        for k, h in enumerate(getattr(sp, "holes", []) or []):
            log(u"room: hole {} mm: {}", k + 1,
                u" ".join(u"{:.0f},{:.0f}".format(x / MM, y / MM) for x, y in h))


def _room_heads(doc, space, level, log):
    """([(element, HeadInfo)] free heads inside the room, [connected heads])
    between this level and the next."""
    from sprinklerlayout_core import next_level_z
    z = level.ProjectElevation
    z_top = next_level_z(doc, z)
    free, connected = [], []
    els = (DB.FilteredElementCollector(doc)
           .OfCategory(DB.BuiltInCategory.OST_Sprinklers)
           .WhereElementIsNotElementType())
    seen = band = 0
    for el in els:
        seen += 1
        try:
            hi = core.read_head(el)
        except Exception:
            log.exc(u"read_head {}".format(eid_int(el.Id)))
            hi = None
        if hi is None:
            log(u"heads: {} has no connector: ignored", eid_int(el.Id))
            continue
        if not (z - 1.0 <= hi.z < z_top):
            continue
        band += 1
        if not space.contains(hi.x, hi.y):
            continue
        log(u"heads: {} {} dz {:+.2f} {:.0f}mm {}", hi.id, ct_log.xyz((hi.x, hi.y, hi.z)),
            hi.dir_z, hi.radius * 2 / MM, u"CONNECTED (skipped)" if hi.connected else u"free")
        if hi.connected:
            connected.append(el)
        else:
            free.append((el, hi))
    log(u"heads: {} in the model, {} between {:.3f} and {:.3f} m; in the room {} free, "
        u"{} connected", seen, band, (z - 1.0) * 0.3048, z_top * 0.3048,
        len(free), len(connected))
    return free, connected


def _room_model(space, rooms, main_ctx, head_xy, log):
    """rc.Room: the space, and which linked rooms the feed may cross (the
    room(s) the main runs through and the one holding the heads)."""
    cache = {}

    def at(x, y):
        k = (round(x, 1), round(y, 1))
        if k not in cache:
            rr = spc.room_at(rooms, x, y)
            cache[k] = _room_key(rr) if rr is not None else None
        return cache[k]

    allowed = set()
    if space.key is not None:
        allowed.add(space.key)
    a, b = main_ctx.a, main_ctx.b
    n = max(1, int(main_ctx.L / 3.0))            # every ~1 m along the main
    for i in range(n + 1):
        k = at(a[0] + (b[0] - a[0]) * i / float(n), a[1] + (b[1] - a[1]) * i / float(n))
        if k is not None:
            allowed.add(k)
    for x, y in head_xy[:3]:
        k = at(x, y)
        if k is not None:
            allowed.add(k)

    log(u"room: the feed may cross room keys {}", sorted(allowed))
    refused = set()

    def outside_ok(x, y):
        k = at(x, y)
        ok = k is None or k in allowed
        if not ok and k not in refused:
            refused.add(k)
            log(u"room: feed path at {} m is in another room {}: refused",
                ct_log.xy((x, y)), k)
        return ok

    return rc.Room(space.contains, space.clearance, outside_ok, space.label)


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


def _header(output, dry_run, what):
    output.print_md(u"# {}{}".format(TITLE, u" (dry run: everything rolled back)"
                                     if dry_run else u""))
    output.print_md(what)


def _summary(cand, space, heads_total, hz_note, values):
    rows = cand.plan.ok_rows
    arms = sum(1 for r in rows for h in r.heads if h.arm)
    moved = sum(1 for r in rows for h in r.heads if abs(h.move) > MM)
    skipped = len(cand.plan.all_skipped())
    lines = [u"Room {}: {} of {} free head(s) on {} branch line(s).".format(
        space.label, cand.piped, heads_total, len(rows)),
        u"Layout: {}.".format(rc.KIND_TEXT[cand.kind]),
        u"One tee on the main; stem {:.1f} m.".format((cand.feed + cand.stem_len) * 0.3048)]
    if arms:
        lines.append(u"{} arm-over(s) for heads off the branch lines.".format(arms))
    if moved:
        lines.append(u"{} head(s) moved onto their branch line.".format(moved))
    if cand.ext_a or cand.ext_b:
        lines.append(u"Main extended {:.0f} mm (open end, cap it later).".format(
            (cand.ext_a + cand.ext_b) / MM))
    if skipped:
        lines.append(u"{} head(s) NOT piped (see the report).".format(skipped))
    if values.method == u"schedule":
        lines.append(u"Then size by the pipe schedule ({}).".format(hz_note))
    return lines


def _report_rows(output, plan, dry_run):
    table = []
    for k, r in enumerate(plan.rows):
        if r.problem:
            res = u"not piped: {}".format(r.problem)
        elif not r.heads:
            res = u"no heads left"
        elif r.done:
            res = u"would pipe (rolled back)" if dry_run else u"piped"
        else:
            res = u"FAILED: {}".format(r.error or u"not run")
        left = sum(1 for h in r.heads if h.t < 0)
        right = sum(1 for h in r.heads if h.t > 0)
        table.append([k + 1, len(r.heads), u"{} / {}".format(left, right),
                      sum(1 for h in r.heads if h.arm), res,
                      u"; ".join(r.warnings) or u"-"])
    if table:
        output.print_table(table, columns=[u"Branch", u"Heads", u"Each side",
                                           u"Arm-overs", u"Result", u"Notes"])
    skipped = plan.all_skipped()
    if skipped:
        output.print_md(u"### Heads not piped")
        for h, why in skipped:
            output.print_md(u"- {}: {}".format(_link(output, h.id), why))


def _report_layout(output, cand, rp):
    output.print_md(u"Layout: **{}** ({}).".format(rc.KIND_TEXT[cand.kind], cand.label))
    moved = [h for r in cand.plan.ok_rows for h in r.heads if abs(h.move) > MM]
    if moved:
        output.print_md(u"- {} head(s) moved onto their branch line by up to {:.0f} mm: "
                        u"re-check their spacing / wall distances: {}".format(
                            len(moved), max(abs(h.move) for h in moved) / MM,
                            u", ".join(_link(output, h.id) for h in moved[:20])))
    for h, length in cand.long_arms:
        output.print_md(u"- Arm-over to {} is {:.0f} mm: needs a hanger (NFPA 13: an "
                        u"unsupported arm-over to a head is max 610 mm in steel).".format(
                            _link(output, h.id), length / MM))
    others = [c for c in rp.cands if c is not cand]
    if others:
        bits = []
        for c in others:
            if c.problem:
                bits.append(u"{}: {}".format(c.label, c.problem))
            else:
                bits.append(u"{}: {} heads, {:.1f} m of pipe".format(
                    c.label, c.piped, c.length * 0.3048))
        output.print_md(u"_Other stem positions tried: " + u"; ".join(bits[:12]) + u"._")


def _report_sizing(output, sn, res, applied, dry_run):
    if res is None:
        return
    output.print_md(u"## Sizing: NFPA 13 pipe schedule (steel)")
    if res.hazard:
        table = fpd_data.schedule_for(res.hazard)
        output.print_md(u"{} schedule ({}): {} heads.".format(
            u"Light Hazard" if res.hazard == u"light" else u"Ordinary Hazard",
            res.hazard_note,
            u", ".join(u"{:g} mm {}".format(mm, n) for n, mm in table)))
    if sn is not None:
        output.print_md(u"Network: {} head(s), {} pipe(s){}{}.".format(
            sn.heads, sn.pipes,
            u", {} pipe(s) with no head downstream (left as they are)".format(sn.none)
            if sn.none else u"",
            u"; feed taken as the largest pipe" if sn.root_auto else u""))
    if not res.ok:
        output.print_md(u"**Not sized: {}**".format(res.reason))
        return
    by = {}
    for ch in res.changes:
        by.setdefault((ch.old_mm, ch.new_mm), []).append(ch)
    verb = u"would change" if dry_run or applied is None else u"changed"
    output.print_md(u"Sizes: {} pipe(s) {}, {} unchanged.".format(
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
        if applied.red_centred:
            output.print_md(u"- {} reducer(s) put back on the stem's centreline".format(
                applied.red_centred))
        for el, off in applied.red_off[:10]:
            output.print_md(u"- Reducer {} is {:.1f} mm off the pipe's centreline (its "
                            u"family has no OffsetHeight / OffsetWidth to fix it)".format(
                                _el_link(output, el), off / MM))
        if (applied.red_placed or applied.red_moved or applied.red_skipped
                or applied.red_removed):
            output.print_md(u"- {} reducer(s) placed after a tee, {} set back from their "
                            u"fitting, {} not needed and removed; {} not placed".format(
                                applied.red_placed, applied.red_moved,
                                applied.red_removed, len(applied.red_skipped)))
            for el, why in applied.red_skipped[:10]:
                output.print_md(u"  - {}: {}".format(_el_link(output, el), why))
    output.print_md(u"_NFPA 13 allows the pipe schedule for new systems up to 465 m² "
                    u"(5,000 ft²), or larger where the required flow is available at "
                    u"3.4 bar (50 psi) residual at the highest head; never for new "
                    u"Extra Hazard systems._")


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
# sizing
# --------------------------------------------------------------------------
def _apply(doc, sn, res, gap_mm, log):
    """Apply the size changes (skipping pipes owned by other users)."""
    keep = []
    for ch in res.changes:
        if _owned_by_other(doc, ch.pipe):
            ch.ok, ch.note = False, u"owned by another user"
            log(u"size: pipe {} owned by another user: skipped", eid_int(ch.pipe.Id))
        else:
            keep.append(ch)
    all_changes = res.changes
    res.changes = keep
    log(u"size: applying {} change(s), reducer distance {:g} mm (shrinks to fit)",
        len(keep), gap_mm)
    applied = sizing.apply_sizes(doc, sn, res, FailureCollector(), gap_mm, log)
    res.changes = all_changes
    return applied


def _finish_group(tg, dry_run, changed):
    if dry_run or not changed:
        tg.RollBack()
    else:
        tg.Assimilate()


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

    log = ct_log.RunLog(LOG_TOOL, TITLE, on=values.debug)
    lv = doc.GetElement(values.level_id) if values.level_id else None
    log(u"run: doc '{}', view '{}', dry run {}; level '{}' at {:.3f} m; pipe type '{}' ({})",
        doc.Title, elem_name(view), u"yes" if dry_run else u"no",
        elem_name(lv) if lv else u"-", lv.ProjectElevation * 0.3048 if lv else 0.0,
        values.type_name, eid_int(values.type_id) if values.type_id else u"-")
    opts = values.to_dict()
    log(u"run: options {}", u" ".join(u"{}={}".format(k, opts[k]) for k in sorted(opts)
                                      if k != u"type_name"))
    try:
        if values.mode == MODE_SIZE:
            _run_size_only(doc, uidoc, output, values, dry_run, log)
        else:
            _run_room(doc, uidoc, output, values, dry_run, log)
    except Exception:
        log.exc(u"run")
        raise
    finally:
        log.close()
        ct_log.print_link(output, log)


def _no_transition(pipe_type, values):
    """Alert text when sizing would need reducers the pipe type can't make."""
    if values.method != u"schedule" or values.reducer_gap_mm <= 0:
        return None
    if sizing.has_transitions(pipe_type):
        return None
    return (u"The pipe type '{}' has no Transition (reducer) in its routing "
            u"preferences, so no reducer can be placed after the tees.\n\nAdd a reducer "
            u"family under Edit Type > Routing Preferences > Transitions, or set the "
            u"reducer distance to 0 (size changes then stay inside reducing tees)."
            .format(elem_name(pipe_type)))


def _run_size_only(doc, uidoc, output, values, dry_run, log):
    try:
        ref = uidoc.Selection.PickObject(
            ObjectType.Element, _CatFilter(_is_pipe),
            u"{}: pick the inlet pipe, near the end the water comes IN".format(TITLE))
    except OperationCanceledException:
        return
    pipe = doc.GetElement(ref.ElementId)
    why = _no_transition(doc.GetElement(pipe.GetTypeId()), values)
    if why:
        forms.alert(why, title=TITLE)
        return
    c = pipe.Location.Curve
    gp = ref.GlobalPoint or c.Evaluate(0.5, True)
    a, b = c.GetEndPoint(0), c.GetEndPoint(1)
    inlet = a if a.DistanceTo(gp) <= b.DistanceTo(gp) else b
    log.section(u"size only")
    log(u"size only: pipe {} picked at {} m, inlet end {} m", eid_int(pipe.Id), _p3(gp),
        _p3(inlet))
    t0 = time.time()
    sn, res = sizing.size_schedule(doc, [pipe], pipe, None, inlet, values.sched_hazard,
                                   log=log)
    if not res.ok:
        log(u"size only: NOT sized: {}", res.reason)
    _header(output, dry_run, u"Size only, network of pipe {} (inlet end nearest the "
                             u"pick).".format(_el_link(output, pipe)))
    applied = None
    if res.ok and res.changes and not dry_run:
        if forms.alert(u"{} pipe(s) to resize ({} unchanged). Apply?".format(
                len(res.changes), res.same), title=TITLE, yes=True, no=True):
            tg = DB.TransactionGroup(doc, TITLE)
            tg.Start()
            try:
                applied = _apply(doc, sn, res, values.reducer_gap_mm, log)
                _finish_group(tg, False, True)
            except Exception:
                if tg.HasStarted() and not tg.HasEnded():
                    tg.RollBack()
                raise
    if not res.ok:
        log.summary(u"result", u"size only, pipe {}: NOT sized: {}", eid_int(pipe.Id), res.reason)
    else:
        log.summary(u"result", u"size only, pipe {}: {} head(s), {} pipe(s) to change, {} "
                    u"unchanged; {}", eid_int(pipe.Id), sn.heads, len(res.changes), res.same,
                    u"applied" if applied is not None else
                    (u"dry run" if dry_run else u"not applied"))
    if applied is not None:
        log.summary(u"reducers", u"{} placed after tees, {} slid{}", applied.red_placed,
                    applied.red_moved, u", {} FAILED ({})".format(
                        len(applied.red_skipped), _skipped_ids(applied))
                    if applied.red_skipped else u"")
    _report_sizing(output, sn, res, applied, dry_run)
    output.print_md(u"_{:.1f} s_".format(time.time() - t0))


def _skipped_ids(applied):
    """Ids of the fittings in applied.red_skipped; after a dry run's
    rollback the elements are gone, so reading .Id would throw."""
    out = []
    for el, why in applied.red_skipped:
        if el is None:
            continue
        try:
            out.append(u"{}".format(eid_int(el.Id)))
        except Exception:
            out.append(u"(rolled back)")
    return u",".join(out) or u"-"


def _room_summary(log, space, infos, plan, cand, error, res, applied, opened, dry_run):
    """The '## summary' lines at the top of the run log."""
    rows = plan.ok_rows
    done = [r for r in rows if r.done]
    piped = sum(len(r.heads) for r in done)
    if error:
        log.summary(u"result", u"NOT piped ({}): {}", space.label, error)
    else:
        log.summary(u"result", u"{}piped {}/{} heads on {}/{} branches in '{}' ({}){}",
                    u"DRY RUN: would have " if dry_run else u"", piped, len(infos),
                    len(done), len(rows), space.label, cand.label,
                    u", {} branch(es) FAILED".format(len(rows) - len(done))
                    if len(done) < len(rows) else u"")
    skipped = plan.all_skipped()
    if skipped:
        log.summary(u"skipped heads", u"{}: {}", len(skipped), u"; ".join(
            u"{} ({})".format(h.id, why) for h, why in skipped[:5]))
    if res is not None:
        if not res.ok:
            log.summary(u"sizing", u"NOT sized: {}", res.reason)
        else:
            log.summary(u"sizing", u"{} pipe(s) changed, {} unchanged{}", len(res.changes),
                        res.same, u", {} beyond the schedule".format(len(res.over))
                        if res.over else u"")
    if applied is not None:
        log.summary(u"reducers", u"{} placed after tees, {} slid{}", applied.red_placed,
                    applied.red_moved, u", {} FAILED ({})".format(
                        len(applied.red_skipped), _skipped_ids(applied))
                    if applied.red_skipped else u"")
        if applied.fit_bad:
            log.summary(u"fittings", u"{} still differ from their pipes", len(applied.fit_bad))
    if opened:
        log.summary(u"open ends", ct_log.ids([h for h, n in opened]))


def _run_room(doc, uidoc, output, values, dry_run, log):
    level = doc.GetElement(values.level_id)
    log.section(u"room")
    links = spc.loaded_links(doc)
    rooms = spc.rooms_on_level(links, level.ProjectElevation) if links else []
    failures = []
    space = _pick_space(doc, uidoc, level, links, rooms, failures, log)
    if space is None:
        for w, y in failures:
            log(u"room: not used: {}: {}", w, y)
        if failures:
            forms.alert(u"\n".join(u"{}: {}".format(w, y) for w, y in failures), title=TITLE)
        return
    _log_space(log, space)
    log.section(u"heads")
    pairs, connected = _room_heads(doc, space, level, log)
    if not pairs:
        forms.alert(u"No free sprinkler in {} ({} already connected).".format(
            space.label, len(connected)), title=TITLE)
        return
    try:
        ref = uidoc.Selection.PickObject(
            ObjectType.Element, _CatFilter(_is_pipe),
            u"{}: pick the main for {}".format(TITLE, space.label))
    except OperationCanceledException:
        log(u"main: pick cancelled")
        return
    main = doc.GetElement(ref.ElementId)
    log.section(u"main")
    mc = main.Location.Curve
    log(u"main: picked {} '{}' {} -> {} m, {:.0f} mm", eid_int(main.Id),
        elem_name(main), _p3(mc.GetEndPoint(0)), _p3(mc.GetEndPoint(1)),
        sizing.pipe_diameter_mm(main))
    problem = _main_problem(doc, main)
    if problem:
        log(u"main: REFUSED: {}", problem)
        forms.alert(problem, title=TITLE)
        return

    heads = [el for el, hi in pairs]
    infos = [hi for el, hi in pairs]
    heads_by_id = dict((eid_int(h.Id), h) for h in heads)
    hz_key, hz_note = sizing.resolve_hazard(values.sched_hazard, heads)
    log(u"hazard: choice '{}' -> schedule {} ({})", values.sched_hazard, hz_key, hz_note)
    if hz_key is None and values.method == u"schedule":
        forms.alert(u"Not piped: {}.\n\nSet the sizing method to 'Don't size' to pipe "
                    u"the room without sizing.".format(hz_note), title=TITLE)
        return
    stem_mm = fpd_data.schedule_size_mm(hz_key or u"oh1", len(infos)) or 100.0
    stem_mm = max(stem_mm, values.drop_mm)
    drop_dia = values.drop_mm * MM
    pipe_type = doc.GetElement(values.type_id)
    why = _no_transition(pipe_type, values)
    if why:
        forms.alert(why, title=TITLE)
        return

    ctx = core.Ctx(doc, main, values.type_id, level, drop_dia)
    # never draw the stem bigger than the main (the tee's branch would beat
    # its run); sizing sets the real size afterwards
    main_small = stem_mm * MM > ctx.main_dia + 0.5 * MM
    stem_dia = min(stem_mm * MM, ctx.main_dia)
    log(u"main: run {} -> {} m ({:.0f} mm), pieces {}, z {:.3f} m, {:.0f} mm, free ends "
        u"{}/{}, fittings at s {} mm, taps {}, system '{}'", ct_log.xy(ctx.a), ct_log.xy(ctx.b),
        ctx.L / MM, ct_log.ids(ctx.main_run), ctx.zm * 0.3048, ctx.main_dia / MM,
        ctx.free_a, ctx.free_b, [int(round(b / MM)) for b in ctx.blocked] or u"-",
        ctx.main_tap, ctx.system_name)
    zb = level.ProjectElevation + values.elev_mm * MM
    dz = zb - ctx.zm
    riser_min = values.min_straight_mm * MM + ctx.main_dia / 2.0 + stem_dia
    log(u"stem: schedule {:g} mm for {} heads, drawn {:.0f} mm{}; branches z {:.3f} m, "
        u"{:.0f} mm from the main (riser needs {:.0f}+, 0 = tee straight in)", stem_mm,
        len(infos), stem_dia / MM, u" (capped at the main)" if main_small else u"",
        zb * 0.3048, dz / MM, riser_min / MM)
    if abs(dz) <= core.LEVEL_EPS:
        zb = ctx.zm
    elif abs(dz) < riser_min:
        log(u"stem: REFUSED: the elevation difference is too small for a riser")
        forms.alert(u"The branch elevation is {:.0f} mm from the main's centre: use the "
                    u"main's elevation, or at least {:.0f} mm above or below it (riser "
                    u"+ fittings).".format(abs(dz) / MM, riser_min / MM), title=TITLE)
        return

    def size_for(n):
        # schedule size of a pipe feeding n heads (spaces the tees so a
        # reducer fits between any two)
        mm = fpd_data.schedule_size_mm(hz_key or u"oh1", n) or 100.0
        return max(mm, values.drop_mm) * MM

    # reducers are only placed when sizing runs with a reducer distance
    reducers = values.method == u"schedule" and values.reducer_gap_mm > 0

    ro = rc.RoomOpts(core.Opts(values.row_tol_mm, values.min_straight_mm, values.snap),
                     stem_dia, drop_dia,
                     tap=core._is_tap(pipe_type),
                     max_ext=values.max_ext_mm * MM if values.extend else 0.0,
                     branch_dir=values.branch_dir,
                     size_for=size_for if reducers else None,
                     red_gap=values.reducer_gap_mm * MM if reducers else 0.0)
    room = _room_model(space, rooms, ctx, [(h.x, h.y) for h in infos], log)
    log.section(u"plan")
    with forms.ProgressBar(title=u"Planning the room's piping...", indeterminate=True,
                           cancellable=False):
        rp = rc.plan_room(infos, rc.MainInfo.from_ctx(ctx), zb, room, ro, log)
    if rp.error:
        log(u"plan: NOT piped: {}", rp.error)
        log.summary(u"result", u"NOT piped ('{}'): {}", space.label, rp.error)
        for t in rp.tried_text():
            log.summary(u"tried: " + t)
        _header(output, dry_run, u"Room {}: **not piped: {}**".format(space.label, rp.error))
        for t in rp.tried_text():
            output.print_md(u"- {}".format(t))
        forms.alert(u"{}: {}.\n\nSee the report for every stem position tried.".format(
            space.label, rp.error), title=TITLE)
        return
    cand = rp.best
    if not dry_run:
        lines = _summary(cand, space, len(infos), hz_note, values)
        if main_small:
            lines.append(u"WARNING: the room needs a {:g} mm feed, the main is {:.0f} mm."
                         .format(stem_mm, ctx.main_dia / MM))
        log(u"confirm: {}", u" / ".join(lines))
        if not forms.alert(u"\n".join(lines) + u"\n\nPipe the room?", title=TITLE,
                           yes=True, no=True):
            log(u"confirm: answered No")
            log.summary(u"result", u"cancelled at the confirm ({} heads planned)", cand.piped)
            return

    log.section(u"build")
    t0 = time.time()
    plan = cand.plan
    sn = res = applied = None
    new_ids = []
    opened = []
    error = None
    tg = DB.TransactionGroup(doc, TITLE)
    tg.Start()
    try:
        err = None
        if cand.ext_a or cand.ext_b:
            log(u"build: extending the main {:.0f} mm at its start, {:.0f} mm at its end",
                cand.ext_a / MM, cand.ext_b / MM)
            err = core.extend_main(ctx, cand.ext_a, cand.ext_b, FailureCollector,
                                   start_transaction)
            log(u"build: main extension {}", err or u"done")
            if err:
                error = u"could not extend the main: {}".format(err)
        bt = None
        if error is None:
            bt, err = rc.build_stem(doc, ctx, cand, values.type_id, level, zb, stem_dia,
                                    FailureCollector, start_transaction, log)
            if err:
                error = u"could not model the tee / stem: {}".format(err)
        if error is None:
            # the run, system and tap data from the model; the frame from the
            # plan (the fitting at the main trims the stem's start, so the
            # model's start point sits a take-off away from the planned one)
            sctx = core.Ctx(doc, bt.stem, values.type_id, level, drop_dia)
            sd = cand.stem_dir
            log(u"build: stem read back {} -> {} m, start {:.0f} mm off the plan, dir "
                u"matches {}", ct_log.xy(sctx.a), ct_log.xy(sctx.b),
                ((sctx.a[0] - cand.stem_a[0]) ** 2 +
                 (sctx.a[1] - cand.stem_a[1]) ** 2) ** 0.5 / MM,
                sctx.u[0] * sd[0] + sctx.u[1] * sd[1] >= 0.999)
            if sctx.u[0] * sd[0] + sctx.u[1] * sd[1] < 0.999:
                error = u"the stem was read back reversed (please report this room)"
            else:
                sctx.a, sctx.b = cand.stem_a, cand.stem_end()
                sctx.u, sctx.n, sctx.L = core.frame(sctx.a, sctx.b)
                sctx.free_a, sctx.free_b = False, True
        if error is None:
            sctx.zb, sctx.riser = zb, False
            rows = plan.ok_rows
            with forms.ProgressBar(title=u"Piping branch {value} of {max_value}",
                                   cancellable=False) as pb:
                for i, r in enumerate(rows):
                    log.section(u"branch {} of {}".format(i + 1, len(rows)))
                    core.apply_row(sctx, r, heads_by_id, FailureCollector, start_transaction,
                                   log)
                    log(u"branch {}: {}, {} new{}", i + 1,
                        u"done" if r.done else u"FAILED: {}".format(r.error or u"?"),
                        len(r.new_ids), u", warnings: " + u"; ".join(r.warnings)
                        if r.warnings else u"")
                    pb.update_progress(i + 1, len(rows))
            new_ids = list(bt.new_ids) + [eid for r in rows for eid in r.new_ids]
            new_ids += [i for i in sctx.main_run if not any(i.Equals(j) for j in new_ids)]
            done = any(r.done for r in rows)
            # before a dry run rolls them back: open ends (e.g. the stem past a
            # last branch that failed)
            opened = [(eid_int(el.Id), elem_name(el)) for el in _open_ends(doc, new_ids)]
            log(u"build: {} of {} branch line(s) piped; {} new element(s); open ends {}",
                sum(1 for r in rows if r.done), len(rows), len(new_ids),
                ct_log.ids([h for h, n in opened]))
            if done and values.method == u"schedule":
                log.section(u"sizing")
                root = rc.root_pipe(doc, bt, ctx.u)
                log(u"size: root pipe {} at the main's tee, inlet {} m",
                    eid_int(root.Id), _p3(bt.p_main))
                sn, res = sizing.size_schedule(doc, [root], root, None, bt.p_main,
                                               values.sched_hazard, log=log)
                if not res.ok:
                    log(u"size: NOT sized: {}", res.reason)
                if res.ok and res.changes:
                    applied = _apply(doc, sn, res, values.reducer_gap_mm, log)
                    log(u"size: fittings fixed {}, still bad {}, reducers placed {}, "
                        u"moved {}, not placed {}", applied.fit_fixed, len(applied.fit_bad),
                        applied.red_placed, applied.red_moved, len(applied.red_skipped))
            _finish_group(tg, dry_run, done)
            log(u"build: group {}", u"rolled back (dry run)" if dry_run else
                (u"kept (one undo)" if done else u"rolled back (nothing piped)"))
        else:
            log(u"build: STOPPED: {}; group rolled back", error)
            tg.RollBack()
    except Exception:
        log.exc(u"build")
        if tg.HasStarted() and not tg.HasEnded():
            tg.RollBack()
        raise

    _room_summary(log, space, infos, plan, cand, error, res, applied, opened, dry_run)
    _header(output, dry_run, u"Room **{}** ({} free head(s), {} already connected) to "
                             u"main {} ({}); stem and branches at {:g} mm from {}.".format(
                                 space.label, len(infos), len(connected),
                                 _el_link(output, main), ctx.system_name or u"no system",
                                 values.elev_mm, elem_name(level)))
    if error:
        output.print_md(u"**Nothing was changed: {}.**".format(error))
        return
    _report_layout(output, cand, rp)
    _report_rows(output, plan, dry_run)
    if not any(r.done for r in plan.ok_rows):
        output.print_md(u"**No branch line could be modelled: nothing was changed.**")
    else:
        if opened:
            output.print_md(u"### Open pipe ends on new pipes: {} (connect or cap)".format(
                len(opened)))
            for hid, name in opened[:30]:
                output.print_md(u"- {} {}".format(name, _link(output, hid)))
        else:
            output.print_md(u"Self-check: no open end on the new pipes.")
        output.print_md(u"The main was not resized: it now feeds {} more head(s), "
                        u"check its size.".format(sum(len(r.heads) for r in plan.ok_rows
                                                     if r.done)))
    _report_sizing(output, sn, res, applied, dry_run)
    output.print_md(u"_First-pass design: to be reviewed and sealed by a licensed fire "
                    u"protection engineer and accepted by the AHJ. {:.1f} s_".format(
                        time.time() - t0))
