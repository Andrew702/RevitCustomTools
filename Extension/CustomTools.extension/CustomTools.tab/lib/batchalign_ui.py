# -*- coding: utf-8 -*-
"""Shared UI flow for the "Batch Align" and "Batch Align + Orient" buttons.

    run(orient=False)   Batch Align (align + lock only)
    run(orient=True)    Batch Align + Orient (turn each component to face the
                        same way as the anchor first, then align + lock)

Orientation source:
  - anchor is a family instance  -> the anchor's facing / left-right
  - anchor is a reference plane, duct or wall (no "front")
                                 -> the FIRST selected family instance
"""
from __future__ import print_function

from pyrevit import revit, DB, forms, script, EXEC_PARAMS
from Autodesk.Revit.UI.Selection import ObjectType, ISelectionFilter
from Autodesk.Revit.Exceptions import OperationCanceledException
from System.Collections.Generic import List

import mepalign_core as core

# Set by run() - this module may be cached between button clicks, so the
# document / view must never be captured at import time.
doc = None
uidoc = None
view = None


class AnchorFilter(ISelectionFilter):
    def AllowElement(self, el):
        return isinstance(el, (DB.MEPCurve, DB.FamilyInstance,
                               DB.ReferencePlane, DB.Wall))

    def AllowReference(self, ref, pt):
        return False


# --------------------------------------------------------------------------
# Anchor helpers
# --------------------------------------------------------------------------
class Candidate(object):
    def __init__(self, ref, origin, normal, key, label, is_face):
        self.ref = ref
        self.origin = origin
        self.n = normal            # flattened unit normal
        self.key = key             # ("type", rtype, label) | ("name", nm) | None
        self.label = label
        self.is_face = is_face     # True = outward normal is known
        self.dist = None


def flat_point(p):
    return DB.XYZ(p.X, p.Y, 0.0)


def plane_distance(cand, point):
    return abs(flat_point(point).Subtract(flat_point(cand.origin))
               .DotProduct(cand.n))


def same_plane(a, b):
    return (core.is_parallel(a.n, b.n) and
            abs(a.origin.Subtract(b.origin).DotProduct(a.n)) < core.TOL)


def anchor_candidates(anchor):
    """Every vertical reference / face of the anchor, as global planes.
    Must run inside an open transaction that is rolled back (probing):
    the probe sketch planes are left for the rollback to remove."""
    cands = []
    trash = []
    if isinstance(anchor, DB.FamilyInstance):
        for label, rtype in core.PLAN_REF_TYPES:
            for r in anchor.GetReferences(rtype):
                pl = core.probe_plane(doc, r, trash)
                if pl and abs(pl[1].Normalize().Z) < core.PERP_TOL:
                    cands.append(Candidate(r, pl[0], core.flatten(pl[1]),
                                           ("type", rtype, label), label, False))
        for rtype in core.NAMED_REF_TYPES:
            for r in anchor.GetReferences(rtype):
                try:
                    name = anchor.GetReferenceName(r)
                except Exception:
                    name = None
                if not name:
                    continue
                pl = core.probe_plane(doc, r, trash)
                if pl and abs(pl[1].Normalize().Z) < core.PERP_TOL:
                    cands.append(Candidate(r, pl[0], core.flatten(pl[1]),
                                           ("name", name), name, False))
    for solid, tf in core.get_solids(anchor, view):
        for f in solid.Faces:
            if not isinstance(f, DB.PlanarFace) or f.Reference is None:
                continue
            nn = tf.OfVector(f.FaceNormal).Normalize()
            if abs(nn.Z) >= core.PERP_TOL:
                continue
            cands.append(Candidate(f.Reference, tf.OfPoint(f.Origin),
                                   core.flatten(nn), None, "face", True))
    return cands


def hub_from_reference_plane(rp, targets):
    normal = rp.Normal
    if abs(normal.Normalize().Z) > core.PERP_TOL:
        raise core.SkipElement("That reference plane is not vertical, so it "
                               "can't be used in a plan view.")
    n = core.flatten(normal)
    origin = rp.BubbleEnd

    # No "front" on a reference plane: make n point from the targets
    # toward the plane, so the target faces that face the plane are used.
    centers = [c for c in (core.bbox_center(t) for t in targets) if c is not None]
    if centers:
        c = centers[0]
        for p in centers[1:]:
            c = c.Add(p)
        c = c.Multiply(1.0 / len(centers))
        if origin.Subtract(c).DotProduct(n) < 0:
            n = n.Negate()

    hub = core.Hub()
    hub.elem = rp
    hub.picked_ref = rp.GetReference()
    hub.lock_ref = hub.picked_ref
    hub.origin = origin
    hub.n = n
    hub.lock_normal = n
    hub.key = None
    hub.key_label = u'reference plane "{}"'.format(rp.Name or "unnamed")
    return hub


def hub_from_component(anchor, click):
    t = DB.Transaction(doc, "MEP Align - probe anchor")
    t.Start()
    try:
        cands = anchor_candidates(anchor)
    finally:
        t.RollBack()
    if not cands:
        raise core.SkipElement("No usable line was found on that element in "
                               "this view (no vertical faces or references).")

    for c in cands:
        c.dist = plane_distance(c, click)
    best = min(cands, key=lambda c: c.dist)
    group = [c for c in cands if same_plane(c, best)]
    named = next((c for c in group if c.key is not None), None)
    face = next((c for c in group if c.is_face), None)
    chosen = named or face or best

    # Outward direction: from the face if we have one, else away from the
    # element's centre (matters only for the direction-rule fallback).
    if face is not None:
        n = face.n
    else:
        n = chosen.n
        ctr = core.bbox_center(anchor)
        if ctr is not None and chosen.origin.Subtract(ctr).DotProduct(n) < 0:
            n = n.Negate()

    hub = core.Hub()
    hub.elem = anchor
    hub.picked_ref = chosen.ref
    hub.lock_ref = chosen.ref
    hub.origin = chosen.origin
    hub.n = n
    hub.lock_normal = chosen.n
    hub.key = chosen.key
    hub.key_label = chosen.label
    if face is not None:
        try:
            hub.stable = face.ref.ConvertToStableRepresentation(doc)
        except Exception:
            hub.stable = None
    return hub, best.dist


def set_orientation_source(hub, anchor, targets):
    """Fill hub.orient_* . Returns the source element or None."""
    candidates = []
    if isinstance(anchor, DB.FamilyInstance):
        candidates.append(anchor)
    else:
        candidates.extend(t for t in targets
                          if isinstance(t, DB.FamilyInstance))
    for el in candidates:
        facing, hand = core.plan_axes(el)
        if facing is not None:
            hub.orient_facing = facing
            hub.orient_hand = hand
            hub.orient_src = el
            return el
        if el is anchor:
            break          # anchor has no plan facing: don't guess
    return None


def pick_click_point(prompt):
    """PickPoint, or None on Esc. PickPoint needs a work plane on the view
    (normal plans have one). If it has none, a temporary one is set inside a
    TransactionGroup that is rolled back, so nothing stays in the model and
    nothing goes on the Undo list (keeps Shift+Click truly dry)."""
    tg = None
    if view.SketchPlane is None:
        tg = DB.TransactionGroup(doc, "Batch Align - work plane")
        tg.Start()
        level = view.GenLevel
        # ProjectElevation = internal Z (Elevation depends on the level's base)
        z = level.ProjectElevation if level is not None else 0.0
        t = DB.Transaction(doc, "Set work plane for Batch Align")
        t.Start()
        try:
            view.SketchPlane = DB.SketchPlane.Create(
                doc, DB.Plane.CreateByNormalAndOrigin(DB.XYZ.BasisZ,
                                                      DB.XYZ(0, 0, z)))
            t.Commit()
        except Exception:
            if t.HasStarted() and not t.HasEnded():
                t.RollBack()
    try:
        if view.SketchPlane is None:
            forms.alert("Couldn't set a work plane in this view (is it owned "
                        "by another user?). Try another plan view.")
            return None
        return uidoc.Selection.PickPoint(prompt)
    except OperationCanceledException:
        return None
    finally:
        if tg is not None and tg.HasStarted() and not tg.HasEnded():
            tg.RollBack()


# --------------------------------------------------------------------------
# Main flow
# --------------------------------------------------------------------------
def run(orient=False):
    global doc, uidoc, view
    doc = revit.doc
    uidoc = revit.uidoc
    view = doc.ActiveView
    output = script.get_output()
    dry_run = bool(EXEC_PARAMS.config_mode)     # Shift+Click
    tool_name = "MEP Batch Align + Orient" if orient else "MEP Batch Align"

    # ---- 1. Checks and selection -----------------------------------------
    if not isinstance(view, DB.ViewPlan):
        forms.alert("Batch Align works in plan views only.\n\n"
                    "Open a floor / ceiling plan and run it again.",
                    exitscript=True)

    targets = [doc.GetElement(i) for i in uidoc.Selection.GetElementIds()]
    if not targets:
        try:
            refs = uidoc.Selection.PickObjects(
                ObjectType.Element, core.AlignableFilter(),
                "Select the elements to align, then click Finish")
            targets = [doc.GetElement(r) for r in refs]
        except OperationCanceledException:
            script.exit()
    if not targets:
        script.exit()

    try:
        anchor_ref = uidoc.Selection.PickObject(
            ObjectType.Element, AnchorFilter(),
            "Click the ANCHOR: a component (can be one of the selected ones) "
            "or a reference plane - Esc to cancel")
    except OperationCanceledException:
        script.exit()
    hub_elem = doc.GetElement(anchor_ref)

    click = None
    if not isinstance(hub_elem, DB.ReferencePlane):
        click = pick_click_point(
            "Click NEAR the line of that element to align to - Esc to cancel")
        if click is None:
            script.exit()

    targets = [t for t in targets if t.Id != hub_elem.Id]
    if not targets:
        forms.alert("The only selected element is the anchor itself.",
                    exitscript=True)

    # ---- 2. Align ----------------------------------------------------------
    results = []
    click_dist = None
    orient_src = None
    cancelled = False
    tg = DB.TransactionGroup(doc, tool_name)
    tg.Start()
    try:
        try:
            if isinstance(hub_elem, DB.ReferencePlane):
                hub = hub_from_reference_plane(hub_elem, targets)
            else:
                hub, click_dist = hub_from_component(hub_elem, click)
        except core.SkipElement as ex:
            tg.RollBack()
            forms.alert(str(ex), exitscript=True)

        if orient:
            orient_src = set_orientation_source(hub, hub_elem, targets)

        with forms.ProgressBar(title="Aligning {value} of {max_value}",
                               cancellable=True) as pb:
            for i, el in enumerate(targets):
                if pb.cancelled:
                    cancelled = True
                    break
                results.append(core.align_element(doc, view, hub, el))
                pb.update_progress(i + 1, len(targets))
    except Exception:
        if tg.HasStarted() and not tg.HasEnded():
            tg.RollBack()
        raise

    if dry_run:
        tg.RollBack()
    else:
        tg.Assimilate()

    # ---- 3. Report ---------------------------------------------------------
    ok = [r for r in results if r.status == core.Result.OK]
    skipped = [r for r in results if r.status == core.Result.SKIP]
    errors = [r for r in results if r.status == core.Result.ERROR]
    flagged = [r for r in ok if r.flags]

    output.set_title(tool_name)
    if dry_run:
        output.print_md("## DRY RUN - nothing was changed")
    if cancelled:
        output.print_md(u"**Cancelled after {} of {} elements.** The ones "
                        u"listed below were {}; the rest were not touched."
                        .format(len(results), len(targets),
                                u"checked only" if dry_run else u"processed"))

    anchor_text = output.linkify(hub_elem.Id)
    if not isinstance(hub_elem, DB.ReferencePlane):
        anchor_text += u" ({})".format(core.type_label(hub_elem))
    ref_text = u"*{}*".format(hub.key_label)
    if click_dist is not None:
        ref_text += u" (your click was {:.0f} mm from it)".format(
            core.to_mm(click_dist))

    header = u"**Anchor:** {}  \n**Aligned to:** {}  \n".format(
        anchor_text, ref_text)
    if orient:
        if orient_src is None:
            src_text = (u"*none* - the anchor has no facing direction in plan "
                        u"and no selected component has one, so nothing "
                        u"was turned")
        elif orient_src.Id == hub_elem.Id:
            src_text = u"the anchor"
        else:
            src_text = u"{} ({}) - first selected component".format(
                output.linkify(orient_src.Id), core.type_label(orient_src))
        header += u"**Orientation from:** {}  \n".format(src_text)

    counts = (u"**Aligned:** {} &nbsp;|&nbsp; **Locked:** {}".format(
        len(ok), len([r for r in ok if r.locked])))
    if orient:
        counts += u" &nbsp;|&nbsp; **Turned:** {}".format(
            len([r for r in ok if r.turned]))
    counts += (u" &nbsp;|&nbsp; **Need a check:** {} &nbsp;|&nbsp; "
               u"**Skipped:** {} &nbsp;|&nbsp; **Errors:** {}".format(
                   len(flagged), len(skipped), len(errors)))
    output.print_md(header + counts)

    status_text = {core.Result.OK: u"✔ Aligned",
                   core.Result.SKIP: u"✖ Skipped",
                   core.Result.ERROR: u"✖ Error"}

    rows = []
    order = {core.Result.ERROR: 0, core.Result.SKIP: 1, core.Result.OK: 2}
    for r in sorted(results, key=lambda x: (order[x.status], not x.flags)):
        status = status_text[r.status]
        if r.status == core.Result.OK:
            status += u" + locked" if r.locked else u" (not locked)"
        notes = [r.detail] + r.flags + ([r.lock_note] if r.lock_note else [])
        row = [
            output.linkify(r.el.Id),
            core.category_name(r.el),
            core.type_label(r.el),
            status,
        ]
        if orient:
            row.append(r.turn_text if r.status == core.Result.OK else u"-")
        row += [
            "{:+.1f}".format(r.moved_mm) if r.moved_mm else "0",
            r.method,
            "; ".join([n for n in notes if n]),
        ]
        rows.append(row)

    columns = ["Element", "Category", "Family : Type", "Result"]
    if orient:
        columns.append("Turned")
    columns += ["Moved (mm)", "Matched by", "Notes"]
    output.print_table(table_data=rows, columns=columns)

    # Leave the elements that need attention selected
    review = [r.el.Id for r in results if r.needs_review]
    if review:
        uidoc.Selection.SetElementIds(List[DB.ElementId](review))
        output.print_md("*{} element(s) that were skipped, flagged or not "
                        "locked are now selected.*".format(len(review)))
    else:
        uidoc.Selection.SetElementIds(List[DB.ElementId]())
