# -*- coding: utf-8 -*-
"""UI flow for "Distribute Sprinklers": options, pick spaces, plan,
confirm, place, report. Layout logic: sprinklerlayout_core; spaces:
sprinklerlayout_space."""
from __future__ import print_function

import json
import time

from pyrevit import revit, forms, script, DB, EXEC_PARAMS
from Autodesk.Revit.UI.Selection import ObjectSnapTypes
from Autodesk.Revit.Exceptions import OperationCanceledException

import ct_log
import sprinklerlayout_core as core
import sprinklerlayout_space as spc
from sprinklerlayout_dialog import SprinklerDialog
from mepalign_core import eid_int

MM = core.MM
CONFIG_SECTION = "CustomTools_DistributeSprinklers"
TITLE = u"Distribute Sprinklers V1.3"
LOG_TOOL = u"Distribute Sprinklers"      # logs/distribute-sprinklers/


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


def _saved_level(doc, view, view_key, opts):
    """Same view as last time: the level chosen then; otherwise the view's
    own level. Sets opts.level_id (None if neither)."""
    opts.level_id = None
    if opts.level_view == view_key and opts.level_name:
        for lv in DB.FilteredElementCollector(doc).OfClass(DB.Level):
            if spc.elem_name(lv) == opts.level_name:
                opts.level_id = lv.Id
                break
    if opts.level_id is None and view.GenLevel is not None:
        opts.level_id = view.GenLevel.Id


def _saved_symbol(opts, types):
    """Set opts.symbol_id from the type last used for opts.kind; False when
    it is no longer loaded or can't be placed."""
    want = opts.type_by_kind.get(opts.kind)
    for label, tid, ok in types:
        if ok and label == want:
            opts.symbol_id = tid
            return True
    return False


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


def _curve_xy(curve):
    try:
        pts = list(curve.Tessellate())
    except Exception:
        pts = [curve.GetEndPoint(0), curve.GetEndPoint(1)]
    return [(p.X, p.Y) for p in pts]


# --------------------------------------------------------------------------
# sketch mode: Revit's Filled Region sketch; the button runs again on Finish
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


def _start_sketch(uidoc, doc, view, view_key, dry_run):
    """Open Revit's Filled Region sketch and leave a watcher that runs this
    button again when the user clicks Finish."""
    import sprinklerlayout_watch as watch
    from Autodesk.Revit.UI import RevitCommandId, PostableCommand
    watch.disarm()
    cmd = RevitCommandId.LookupPostableCommandId(PostableCommand.FilledRegion)
    uiapp = uidoc.Application
    if not uiapp.CanPostCommand(cmd):
        forms.alert(u"Revit can't open the Filled Region sketch in this view.",
                    title=u"Distribute Sprinklers")
        return
    ids = [eid_int(r.Id) for r in _view_regions(doc, view)]
    known = _known_regions()
    known[view_key] = ids
    _save_known(known)
    # the watcher needs this button's engine kept alive (bundle.yaml)
    persistent = getattr(EXEC_PARAMS, "needs_persistent_engine", True)
    button = watch.button_command() if persistent else None
    if button is None:
        forms.alert(u"Revit will now open the Filled Region sketch. Draw the outline, "
                    u"click Finish, then click Distribute Sprinklers again "
                    u"(the button could not be found to start it by itself).",
                    title=u"Distribute Sprinklers - sketch")
    else:
        watch.arm(uiapp, doc, view.Id, ids, button,
                  {"view": view_key, "dry_run": bool(dry_run)})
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


def _report_grid_details(output, lay):
    """When a space fell back to the grid search: the candidates and the
    outline, so the layout can be reproduced."""
    if not lay.method.startswith(u"grid") or not lay.candidates:
        return
    sp = lay.space
    output.print_md(u"**{}**: layout candidates (heads / breaches): {}".format(
        sp.label, u"; ".join(
            u"{}{} {} deg {} / {}".format(u"> " if chosen else u"", m, a, n, b)
            for m, a, n, b, chosen in lay.candidates)))
    outer = getattr(sp, "outer", None)
    if outer:
        pts = u" ".join(u"{:.0f},{:.0f}".format(x * 304.8, y * 304.8) for x, y in outer)
        output.print_md(u"Outline (host XY, mm, {} points{}): {}".format(
            len(outer), u", {} hole(s)".format(len(sp.holes)) if sp.holes else u"", pts))


def _log_space(log, sp):
    """The space as the layout saw it: enough to reproduce it offline."""
    log(u"space '{}' from {}: {:.2f} m2, angle {:.2f} deg, notes {}", sp.label, sp.source,
        sp.area * 0.09290304, getattr(sp, "angle", 0.0) * 57.29578,
        u"; ".join(sp.notes) or u"-")
    outer = getattr(sp, "outer", None)
    if outer:
        log(u"  outline mm: {}", u" ".join(u"{:.0f},{:.0f}".format(x / MM, y / MM)
                                           for x, y in outer))
        for k, h in enumerate(getattr(sp, "holes", []) or []):
            log(u"  hole {} mm: {}", k + 1, u" ".join(u"{:.0f},{:.0f}".format(x / MM, y / MM)
                                                     for x, y in h))


def _log_layout(log, lay):
    """One line per planned space (plus its candidates when the grid search
    ran)."""
    # TODO(human): log one compact line for this Layout (see core.Layout:
    # heads, rows, sx/sy, sl, issues, warnings, skipped, failed, method,
    # candidates, existing). Decide what a reviewer needs to tell a good
    # layout from a bad one without opening Revit.
    pass


def _report(output, layouts, failures, opts, symbol_label, dry_run, secs, log=None):
    if log is not None:
        log.section(u"result")
        for l in layouts:
            if l.placed or l.failed:
                log(u"'{}': placed {}{}", l.space.label, len(l.placed),
                    u", FAILED: {}".format(l.failed) if l.failed else u"")
        for what, why in failures:
            log(u"not used: {}: {}", what, why)
        planned = sum(len(l.heads) for l in layouts if not l.skipped)
        placed = sum(len(l.placed) for l in layouts)
        log.summary(u"result", u"{} {} heads in {} space(s){}",
                    u"DRY RUN: would place" if dry_run else u"placed",
                    planned if dry_run else placed, len(layouts),
                    u", {} planned".format(planned) if not dry_run and placed != planned
                    else u"")
        check = [l.space.label for l in layouts if l.heads and l.issues]
        if check:
            log.summary(u"NFPA CHECK", u", ".join(check))
        bad = [u"{} ({})".format(l.space.label, l.skipped or l.failed)
               for l in layouts if l.skipped or l.failed]
        if bad:
            log.summary(u"skipped/failed", u"; ".join(bad[:5]))
        if failures:
            log.summary(u"not used", u"; ".join(u"{}: {}".format(w, y) for w, y in failures[:5]))
    output.print_md(u"## Distribute Sprinklers V1.3{}".format(u" (dry run)" if dry_run else u""))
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
        notes = list(sp.notes)
        if l.method:
            notes.append(u"layout: {}".format(l.method))
        rows.append([sp.label, sp.source, u"{:.1f}".format(sp.area * 0.09290304),
                     len(l.heads), l.rows, spacing, worst, nfpa,
                     status, u"; ".join(notes + l.warnings) or u"-"])
    if rows:
        output.print_table(rows, columns=[u"Space", u"From", u"Area m2", u"Heads", u"Rows",
                                          u"Grid m", u"Max S / L m / S×L m2", u"NFPA 13",
                                          u"Result", u"Notes"])
    for l in layouts:
        _report_grid_details(output, l)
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
    if log is not None:
        log.close()
        ct_log.print_link(output, log)


def _layout_one(sp, opts, existing):
    lay = core.layout_area(sp, opts)
    if existing:
        lay.existing = sum(1 for x, y in existing if sp.contains(x, y))
        if lay.existing and not lay.skipped:
            lay.skipped = u"already has {} sprinkler(s)".format(lay.existing)
    return lay


# --------------------------------------------------------------------------
def run():
    state = {}
    try:
        _run(state)
    except Exception:
        log = state.get("log")
        if log is not None:
            log.exc(u"run")
        raise
    finally:
        log = state.get("log")
        if log is not None:
            log.close()          # no-op when _report already closed it


def _run(state):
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

    import sprinklerlayout_watch as watch
    watch.disarm()          # a sketch watcher left by an earlier click
    view_key = u"{}|{}".format(doc.Title, eid_int(view.Id))
    opts = _load_options()
    _saved_level(doc, view, view_key, opts)

    # posted by the watcher after the user clicked Finish on the sketch:
    # the dialog was OK'd before the sketch opened, so skip it
    sketched = None
    fired = watch.take_fired()
    if fired is not None and fired.get("view") == view_key:
        dry_run = bool(fired.get("dry_run"))     # a posted run is never shift-clicked
        if opts.pick_mode == core.PICK_SKETCH:
            sketched = _pending_sketches(doc, view, view_key, [])
            if not (sketched and opts.level_id is not None and _saved_symbol(opts, types)):
                sketched = None
    if sketched is None:
        dlg = SprinklerDialog(types, _host_levels(doc), opts, dry_run)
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
    if opts.pick_mode == core.PICK_SKETCH:
        if not sketched:
            sketched = _pending_sketches(doc, view, view_key, preselected)
        if not sketched:
            # this click only opens the sketch: the run (and its log)
            # happens when the watcher posts the button again
            _start_sketch(uidoc, doc, view, view_key, dry_run)
            return
    log = state["log"] = ct_log.RunLog(LOG_TOOL, TITLE)
    log(u"run: doc '{}', view '{}', dry run {}; level '{}' at {:.3f} m; type '{}'; "
        u"{} link(s)", doc.Title, spc.elem_name(view), u"yes" if dry_run else u"no",
        opts.level_name, z * 0.3048, symbol_label, len(links))
    od = opts.to_dict()
    log(u"run: options {}", u" ".join(u"{}={}".format(k, od[k]) for k in sorted(od)))
    failures = []
    if opts.pick_mode == core.PICK_SKETCH:
        spaces = _spaces_from_regions(sketched, z, links, failures)
    else:
        rooms = spc.rooms_on_level(links, z)
        spaces = _pick_clicks(uidoc, links, rooms, z, failures)
    if not spaces:
        log(u"run: no space picked")
        if failures:
            _report(output, [], failures, opts, symbol_label, dry_run, 0.0, log)
        return
    log.section(u"spaces")
    for sp in spaces:
        _log_space(log, sp)

    t0 = time.time()
    existing = (core.existing_heads(doc, z, core.next_level_z(doc, z))
                if opts.skip_existing else [])
    log(u"existing heads on the level: {}", len(existing) if opts.skip_existing
        else u"not checked")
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
    log.section(u"layout")
    for l in layouts:
        _log_layout(log, l)

    if dry_run:
        _report(output, layouts, failures, opts, symbol_label, True, time.time() - t0, log)
        return
    todo = [l for l in layouts if l.heads and not l.skipped]
    if not todo:
        _report(output, layouts, failures, opts, symbol_label, False, time.time() - t0, log)
        return
    if not forms.alert(_summary_text(layouts) + u"\n\nPlace them?",
                       title=u"Distribute Sprinklers V1.3", yes=True, no=True):
        log(u"confirm: answered No")
        log.summary(u"result", u"cancelled at the confirm ({} heads planned)",
                    sum(len(l.heads) for l in todo))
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
    _report(output, layouts, failures, opts, symbol_label, False, time.time() - t0, log)
