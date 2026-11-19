# -*- coding: utf-8 -*-
"""UI flow for "Distribute Sprinklers": options, pick spaces, plan,
confirm, place, report. Layout logic: sprinklerlayout_core; spaces:
sprinklerlayout_space."""
from __future__ import print_function

import json
import time

from pyrevit import revit, forms, script, DB, EXEC_PARAMS
from Autodesk.Revit.UI.Selection import ObjectType, ObjectSnapTypes, PickBoxStyle, ISelectionFilter
from Autodesk.Revit.Exceptions import OperationCanceledException

import sprinklerlayout_core as core
import sprinklerlayout_space as spc
from sprinklerlayout_dialog import SprinklerDialog
from mepalign_core import eid_int

MM = core.MM
CONFIG_SECTION = "CustomTools_DistributeSprinklers"


def _load_options():
    """The last OK'd dialog values, from pyRevit's config (they survive
    Reload and Revit restarts)."""
    try:
        cfg = script.get_config(CONFIG_SECTION)
        raw = cfg.get_option("last", "")
        if raw:
            return core.Options.from_dict(json.loads(raw))
    except Exception:
        pass
    return core.Options()


def _save_options(opts):
    try:
        cfg = script.get_config(CONFIG_SECTION)
        cfg.last = json.dumps(opts.to_dict())
        script.save_config()
    except Exception:
        pass


class _LinkedWallFilter(ISelectionFilter):
    def __init__(self, doc):
        self.doc = doc

    def AllowElement(self, el):
        return isinstance(el, DB.RevitLinkInstance)

    def AllowReference(self, ref, pt):
        try:
            inst = self.doc.GetElement(ref.ElementId)
            ld = inst.GetLinkDocument()
            el = ld.GetElement(ref.LinkedElementId)
            return isinstance(el, DB.Wall)
        except Exception:
            return False


def _sprinkler_types(doc):
    out = []
    syms = (DB.FilteredElementCollector(doc)
            .OfCategory(DB.BuiltInCategory.OST_Sprinklers)
            .WhereElementIsElementType())
    for s in syms:
        if not isinstance(s, DB.FamilySymbol):
            continue
        label = u"{} : {}".format(s.Family.Name, spc.elem_name(s))
        out.append((label, s.Id, core.placement_ok(s)))
    out.sort(key=lambda t: t[0])
    return out


def _host_levels(doc):
    """[(label, ElementId)] of the host levels, lowest first."""
    lv = list(DB.FilteredElementCollector(doc).OfClass(DB.Level))
    lv.sort(key=lambda l: l.ProjectElevation)
    out = []
    for l in lv:
        out.append((u"{}   ({:+.3f} m)".format(spc.elem_name(l), l.ProjectElevation * 0.3048),
                    l.Id))
    return out


# --------------------------------------------------------------------------
# picking
# --------------------------------------------------------------------------
def _pick_clicks(uidoc, links, rooms, z, failures):
    spaces = []
    keys = set()
    n = 0
    while True:
        try:
            p = uidoc.Selection.PickPoint(
                getattr(ObjectSnapTypes, "None"),
                u"Click inside a space ({} so far). Esc when done.".format(len(spaces)))
        except OperationCanceledException:
            break
        n += 1
        rr = spc.room_at(rooms, p.X, p.Y)
        sp, why = None, None
        if rr is not None:
            try:
                sp = spc.space_from_room(rr, links)
                if sp is None:
                    why = u"room {} has no boundary".format(rr.room.Number)
            except Exception as ex:
                why = u"room boundary: {}".format(ex)
        if sp is None and why is None:
            try:
                sp, why = spc.space_from_walls(links, p.X, p.Y, z)
            except Exception as ex:
                sp, why = None, u"tracing walls: {}".format(ex)
        if sp is None:
            failures.append((u"click {} at ({:.2f}, {:.2f}) m".format(
                n, p.X * 0.3048, p.Y * 0.3048), why))
            continue
        if sp.key in keys:
            continue
        keys.add(sp.key)
        spaces.append(sp)
    return spaces


def _pick_box(uidoc, links, rooms, failures):
    try:
        box = uidoc.Selection.PickBox(PickBoxStyle.Enclosing,
                                      u"Drag a box over the rooms to fill")
    except OperationCanceledException:
        return []
    x0, x1 = sorted((box.Min.X, box.Max.X))
    y0, y1 = sorted((box.Min.Y, box.Max.Y))
    spaces = []
    found = spc.rooms_in_box(rooms, x0, y0, x1, y1)
    if not found:
        failures.append((u"box", u"no linked room centre inside the box on this "
                                 u"level (use Click mode for spaces without rooms)"))
    for rr in found:
        try:
            sp = spc.space_from_room(rr, links)
        except Exception as ex:
            sp = None
            failures.append((u"room {} {}".format(rr.room.Number, spc.room_name(rr.room)),
                             u"boundary: {}".format(ex)))
            continue
        if sp is not None:
            spaces.append(sp)
    return spaces


def _pick_trace(doc, uidoc, view, links, z, failures):
    """The user clicks the corners of each space (snaps on), Esc closes it;
    Esc on the first corner of the next one ends. Preview lines stay until
    the end and are then rolled back (Measure Polyline's sketch)."""
    import measurearea_core as ma
    spaces = []
    sketch = ma.Sketch(doc, uidoc, view)
    try:
        if not sketch.start():
            failures.append((u"trace", u"the view has no work plane to click on"))
            return spaces
        k = 0
        while True:
            k += 1
            pts, n = ma.pick_polyline(
                sketch, 50 * MM,
                prefix=u"Distribute Sprinklers - space {} (Esc on corner 1 = done)".format(k))
            if pts is None:
                if n:
                    failures.append((u"traced space {}".format(k),
                                     u"fewer than 3 corners"))
                break
            sp, why = spc.space_from_polygon([(p.X, p.Y) for p in pts], z, links, k)
            if sp is None:
                failures.append((u"traced space {}".format(k), why))
                continue
            spaces.append(sp)
    finally:
        sketch.close()          # removes the preview lines, nothing on Undo
    return spaces


def _pick_walls(doc, uidoc, links, z, failures):
    """For each space: pick the linked walls around it (Finish), then click
    inside it. Only those walls (and linked columns) bound the space."""
    by_id = dict((lk.id, lk) for lk in links)
    spaces = []
    k = 0
    while True:
        k += 1
        try:
            refs = uidoc.Selection.PickObjects(
                ObjectType.LinkedElement, _LinkedWallFilter(doc),
                u"Space {}: pick the linked walls around it, then Finish  |  "
                u"Esc when all spaces are done".format(k))
        except OperationCanceledException:
            break
        if not refs:
            break
        pairs = []
        for ref in refs:
            lk = by_id.get(eid_int(ref.ElementId))
            if lk is None:
                continue
            w = lk.doc.GetElement(ref.LinkedElementId)
            if isinstance(w, DB.Wall):
                pairs.append((w, lk))
        try:
            p = uidoc.Selection.PickPoint(
                getattr(ObjectSnapTypes, "None"),
                u"Space {}: click inside the space".format(k))
        except OperationCanceledException:
            break
        try:
            sp, why = spc.space_from_walls(links, p.X, p.Y, z, walls=pairs)
        except Exception as ex:
            sp, why = None, u"tracing walls: {}".format(ex)
        if sp is None:
            failures.append((u"space {} ({} wall(s) picked)".format(k, len(pairs)), why))
            continue
        sp.name = u"Picked walls {}".format(k)
        spaces.append(sp)
    return spaces


class _LineFilter(ISelectionFilter):
    def AllowElement(self, el):
        return isinstance(el, DB.CurveElement)

    def AllowReference(self, ref, pt):
        return False


def _curve_xy(curve):
    try:
        pts = list(curve.Tessellate())
    except Exception:
        pts = [curve.GetEndPoint(0), curve.GetEndPoint(1)]
    return [(p.X, p.Y) for p in pts]


def _pick_lines(doc, uidoc, links, z, failures, preselected):
    """Spaces from closed loops of lines the user drew (detail or model
    lines; arcs too). Loops inside loops are holes."""
    lines = [doc.GetElement(i) for i in preselected]
    lines = [el for el in lines if isinstance(el, DB.CurveElement)]
    if not lines:
        try:
            refs = uidoc.Selection.PickObjects(
                ObjectType.Element, _LineFilter(),
                u"Select the lines of the closed outline(s) you drew, then Finish")
        except OperationCanceledException:
            return []
        lines = [doc.GetElement(r.ElementId) for r in refs]
    curves = []
    for el in lines:
        try:
            curves.append(_curve_xy(el.GeometryCurve))
        except Exception:
            continue
    loops, opened = spc.chain_loops(curves)
    if opened:
        failures.append((u"lines", u"{} line(s) don't close a loop (ends must meet "
                                   u"within 5 mm)".format(opened)))
    if not loops:
        if not opened:
            failures.append((u"lines", u"no closed outline in the selection"))
        return []
    spaces = []
    for k, (outer, holes) in enumerate(spc.nest_loops(loops)):
        sp, why = spc.space_from_polygon(outer, z, links, k + 1, holes=holes,
                                         name=u"Outline {}".format(k + 1))
        if sp is None:
            failures.append((u"outline {}".format(k + 1), why))
            continue
        sp.key = (u"lines", k + 1)
        spaces.append(sp)
    return spaces


# --------------------------------------------------------------------------
# sketch mode: Revit's Filled Region sketch, then a second click
# --------------------------------------------------------------------------
def _view_regions(doc, view):
    return [r for r in DB.FilteredElementCollector(doc, view.Id)
            .OfClass(DB.FilledRegion) if not r.IsMasking]


def _known_regions():
    try:
        raw = script.get_config(CONFIG_SECTION).get_option("sketch_known", "")
        return json.loads(raw) if raw else {}
    except Exception:
        return {}


def _save_known(known):
    try:
        cfg = script.get_config(CONFIG_SECTION)
        cfg.sketch_known = json.dumps(known)
        script.save_config()
    except Exception:
        pass


def _pending_sketches(doc, view, view_key, preselected):
    """Filled regions to use: the ones selected, else the ones sketched in
    this view since the tool opened the sketch (never older regions)."""
    sel = [doc.GetElement(i) for i in preselected]
    sel = [r for r in sel if isinstance(r, DB.FilledRegion)]
    if sel:
        return sel
    known = _known_regions().get(view_key)
    if known is None:
        return []
    old = set(known)
    return [r for r in _view_regions(doc, view) if eid_int(r.Id) not in old]


def _start_sketch(uidoc, doc, view, view_key):
    known = _known_regions()
    known[view_key] = [eid_int(r.Id) for r in _view_regions(doc, view)]
    _save_known(known)
    from Autodesk.Revit.UI import RevitCommandId, PostableCommand
    cmd = RevitCommandId.LookupPostableCommandId(PostableCommand.FilledRegion)
    uiapp = uidoc.Application
    if not uiapp.CanPostCommand(cmd):
        forms.alert(u"Revit can't open the Filled Region sketch in this view.",
                    title=u"Distribute Sprinklers")
        return
    forms.alert(u"Revit will now open the Filled Region sketch.\n\n"
                u"1. Draw the room outline (Line, Arc, Pick Walls...). A loop drawn "
                u"inside it becomes a hole. You can sketch several rooms, one region "
                u"each.\n"
                u"2. Click Finish (green check).\n"
                u"3. Click Distribute Sprinklers again: your outlines become the "
                u"spaces, and they are deleted once the heads are placed.",
                title=u"Distribute Sprinklers - sketch")
    uiapp.PostCommand(cmd)


def _loop_xy(loop):
    pts = []
    for c in loop:
        pts.extend(_curve_xy(c)[:-1])
    return pts


def _spaces_from_regions(regions, z, links, failures):
    spaces = []
    k = 0
    for reg in regions:
        try:
            loops = [_loop_xy(lp) for lp in reg.GetBoundaries()]
        except Exception as ex:
            failures.append((u"sketch {}".format(eid_int(reg.Id)), u"{}".format(ex)))
            continue
        loops = [lp for lp in loops if len(lp) >= 3]
        for outer, holes in spc.nest_loops(loops):
            k += 1
            sp, why = spc.space_from_polygon(outer, z, links, k, holes=holes,
                                             name=u"Sketch {}".format(k))
            if sp is None:
                failures.append((u"sketch {}".format(k), why))
                continue
            sp.key = (u"sketch", k)
            spaces.append(sp)
    return spaces


def _delete_sketches(doc, regions, failures):
    """Remove the sketched outlines (inside the tool's TransactionGroup, so
    the same Undo brings them back with the heads)."""
    t = DB.Transaction(doc, u"Remove sketched outlines")
    t.Start()
    try:
        for r in regions:
            try:
                doc.Delete(r.Id)
            except Exception:
                pass
        if t.Commit() != DB.TransactionStatus.Committed:
            failures.append((u"sketch", u"outlines could not be deleted: delete them by hand"))
    except Exception:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        failures.append((u"sketch", u"outlines could not be deleted: delete them by hand"))


# --------------------------------------------------------------------------
# report
# --------------------------------------------------------------------------
def _m(ft):
    return u"{:.2f}".format(ft * 0.3048)


def _summary_text(layouts):
    ok = [l for l in layouts if l.heads and not l.skipped]
    heads = sum(len(l.heads) for l in ok)
    check = sum(1 for l in ok if l.issues)
    skip = sum(1 for l in layouts if l.skipped)
    lines = [u"{} head(s) in {} space(s).".format(heads, len(ok))]
    if check:
        lines.append(u"{} space(s) marked CHECK by the NFPA 13 checks (see the "
                     u"report).".format(check))
    if skip:
        lines.append(u"{} space(s) skipped.".format(skip))
    for l in ok[:12]:
        lines.append(u"  {}: {} head(s)  {}".format(l.space.label, len(l.heads), l.status))
    if len(ok) > 12:
        lines.append(u"  ... and {} more".format(len(ok) - 12))
    return u"\n".join(lines)


def _report(output, layouts, failures, opts, symbol_label, dry_run, secs):
    output.print_md(u"## Distribute Sprinklers V1.1{}".format(u" (dry run)" if dry_run else u""))
    output.print_md(u"{} / {} / {} mm above level **{}** / {}: max spacing {:g} mm, "
                    u"max {:g} m2 per head".format(
                        opts.kind, symbol_label, u"{:g}".format(opts.height_mm),
                        getattr(opts, "level_name", u"?"), opts.hazard,
                        opts.max_spacing_mm, opts.max_area_m2))
    output.print_md(core.hazard_hint(opts.hazard))
    rows = []
    for l in layouts:
        sp = l.space
        if l.skipped:
            status = u"skipped: {}".format(l.skipped)
        elif l.failed:
            status = u"FAILED: {}".format(l.failed)
        elif dry_run:
            status = u"would place {}".format(len(l.heads))
        else:
            status = u"placed {}".format(len(l.placed))
        spacing = u"{} x {}".format(_m(l.sx), _m(l.sy))
        if l.sl:
            worst = u"{} / {} / {:.1f}".format(
                _m(max(a for a, b in l.sl)), _m(max(b for a, b in l.sl)),
                max(a * b for a, b in l.sl) * 0.09290304)
        else:
            worst = u"-"
        nfpa = u"-" if l.skipped or not l.heads else (
            u"CHECK: " + u"; ".join(l.issues) if l.issues else u"OK")
        rows.append([sp.label, sp.source, u"{:.1f}".format(sp.area * 0.09290304),
                     len(l.heads), l.rows, spacing, worst, nfpa,
                     status, u"; ".join(sp.notes + l.warnings) or u"-"])
    if rows:
        output.print_table(rows, columns=[u"Space", u"From", u"Area m2", u"Heads", u"Rows",
                                          u"Grid m", u"Max S / L m / S×L m2", u"NFPA 13",
                                          u"Result", u"Notes"])
    output.print_md(u"_First-pass layout: obstructions (beams, ducts, lights), "
                    u"deflector distances, concealed spaces, stairs and shafts are "
                    u"not checked. To be reviewed and sealed by a licensed fire "
                    u"protection engineer and accepted by the AHJ._")
    if failures:
        output.print_md(u"### Not used")
        for what, why in failures:
            output.print_md(u"- {}: {}".format(what, why))
    placed = [fi for l in layouts for fi in l.placed]
    if placed:
        try:
            output.print_md(u"### Placed: {}".format(
                output.linkify([fi.Id for fi in placed], title=u"select all {}".format(len(placed)))))
        except Exception:
            pass
    output.print_md(u"_{:.1f} s_".format(secs))


def _layout_one(sp, opts, existing):
    lay = core.layout_area(sp, opts)
    if existing:
        lay.existing = sum(1 for x, y in existing if sp.contains(x, y))
        if lay.existing and not lay.skipped:
            lay.skipped = u"already has {} sprinkler(s)".format(lay.existing)
    return lay


# --------------------------------------------------------------------------
def run():
    doc = revit.doc
    uidoc = revit.uidoc
    view = doc.ActiveView
    output = script.get_output()
    dry_run = bool(EXEC_PARAMS.config_mode)
    preselected = list(uidoc.Selection.GetElementIds())   # drawn outlines

    if not isinstance(view, DB.ViewPlan):
        forms.alert(u"Open a floor plan (or ceiling plan) first: spaces are "
                    u"picked in plan.", title=u"Distribute Sprinklers")
        return
    links = spc.loaded_links(doc)
    if not links:
        forms.alert(u"No loaded Revit link. Load the architectural model first.",
                    title=u"Distribute Sprinklers")
        return
    types = _sprinkler_types(doc)
    if not types:
        forms.alert(u"No sprinkler family is loaded in this model.",
                    title=u"Distribute Sprinklers")
        return

    levels = _host_levels(doc)
    opts = _load_options()
    # same view as last time: keep the level chosen then; otherwise start
    # from the view's own level
    view_key = u"{}|{}".format(doc.Title, eid_int(view.Id))
    opts.level_id = None
    if opts.level_view == view_key and opts.level_name:
        for lv in DB.FilteredElementCollector(doc).OfClass(DB.Level):
            if spc.elem_name(lv) == opts.level_name:
                opts.level_id = lv.Id
                break
    if opts.level_id is None and view.GenLevel is not None:
        opts.level_id = view.GenLevel.Id
    dlg = SprinklerDialog(types, levels, opts, dry_run)
    dlg.ShowDialog()
    if dlg.result is None:
        return
    opts = dlg.result
    opts.level_view = view_key
    opts.level_name = spc.elem_name(doc.GetElement(opts.level_id))
    _save_options(opts)
    symbol = doc.GetElement(opts.symbol_id)
    symbol_label = u"{} : {}".format(symbol.Family.Name, spc.elem_name(symbol))

    level = doc.GetElement(opts.level_id)
    opts.level_name = spc.elem_name(level)
    z = level.ProjectElevation
    rooms = spc.rooms_on_level(links, z)
    failures = []
    if opts.pick_mode == core.PICK_BOX:
        spaces = _pick_box(uidoc, links, rooms, failures)
    elif opts.pick_mode == core.PICK_TRACE:
        spaces = _pick_trace(doc, uidoc, view, links, z, failures)
    elif opts.pick_mode == core.PICK_WALLS:
        spaces = _pick_walls(doc, uidoc, links, z, failures)
    elif opts.pick_mode == core.PICK_LINES:
        spaces = _pick_lines(doc, uidoc, links, z, failures, preselected)
    elif opts.pick_mode == core.PICK_SKETCH:
        sketched = _pending_sketches(doc, view, view_key, preselected)
        if not sketched:
            _start_sketch(uidoc, doc, view, view_key)
            return
        spaces = _spaces_from_regions(sketched, z, links, failures)
    else:
        spaces = _pick_clicks(uidoc, links, rooms, z, failures)
    if not spaces:
        if failures:
            _report(output, [], failures, opts, symbol_label, dry_run, 0.0)
        return

    t0 = time.time()
    existing = (core.existing_heads(doc, z, core.next_level_z(doc, z))
                if opts.skip_existing else [])
    layouts = []
    if len(spaces) > 3:
        with forms.ProgressBar(title=u"Laying out space {value} of {max_value}",
                               cancellable=True) as pb:
            for k, sp in enumerate(spaces):
                if pb.cancelled:
                    return
                pb.update_progress(k, len(spaces))
                layouts.append(_layout_one(sp, opts, existing))
    else:
        for sp in spaces:
            layouts.append(_layout_one(sp, opts, existing))

    if dry_run:
        _report(output, layouts, failures, opts, symbol_label, True, time.time() - t0)
        return
    todo = [l for l in layouts if l.heads and not l.skipped]
    if not todo:
        _report(output, layouts, failures, opts, symbol_label, False, time.time() - t0)
        return
    if not forms.alert(_summary_text(layouts) + u"\n\nPlace them?",
                       title=u"Distribute Sprinklers V1.1", yes=True, no=True):
        return

    tg = DB.TransactionGroup(doc, u"Distribute Sprinklers")
    tg.Start()
    try:
        if len(todo) > 20:
            with forms.ProgressBar(title=u"Placing sprinklers ({value} of {max_value})",
                                   cancellable=False) as pb:
                core.apply_layouts(doc, todo, symbol, level, opts,
                                   progress=lambda n: pb.update_progress(n, len(todo)))
        else:
            core.apply_layouts(doc, todo, symbol, level, opts)
        if any(l.placed for l in todo):
            if opts.pick_mode == core.PICK_SKETCH:
                _delete_sketches(doc, sketched, failures)
            tg.Assimilate()
        else:
            tg.RollBack()
    except Exception:
        if tg.HasStarted() and not tg.HasEnded():
            tg.RollBack()
        raise
    _report(output, layouts, failures, opts, symbol_label, False, time.time() - t0)
