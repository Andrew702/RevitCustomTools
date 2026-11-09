# -*- coding: utf-8 -*-
"""Core logic for the ModAlign "Batch Align" and "Check Refs" buttons.

Written for Revit 2025 + pyRevit (IronPython engine). Python 2/3 compatible
syntax. Revit internal units are decimal feet.
"""
from __future__ import print_function

import math

from pyrevit import DB

# --------------------------------------------------------------------------
# Constants
# --------------------------------------------------------------------------
MM = 1.0 / 304.8                 # 1 mm in feet
TOL = 0.5 * MM                   # "already aligned" tolerance
PARALLEL_TOL = 0.9998            # |cos(angle)| above this = parallel (~1.1 deg)
PERP_TOL = 0.02                  # |cos(angle)| below this = perpendicular
MIN_SEGMENT = 10.0 * MM          # shortest duct segment we will leave behind
ANGLE_TOL = math.radians(0.01)   # free element: turn if off by more than this
ANGLE_TOL_INLINE = math.acos(PARALLEL_TOL)   # inline: ignore duct skew (~1.1 deg)

RT = DB.FamilyInstanceReferenceType

# Reference types that show as lines in a plan view
PLAN_REF_TYPES = [
    ("Left", RT.Left),
    ("Right", RT.Right),
    ("Front", RT.Front),
    ("Back", RT.Back),
    ("Center (Left/Right)", RT.CenterLeftRight),
    ("Center (Front/Back)", RT.CenterFrontBack),
]
NAMED_REF_TYPES = [RT.StrongReference, RT.WeakReference]


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------
class SkipElement(Exception):
    """Raised when an element cannot / should not be aligned."""
    pass


def eid_int(eid):
    """ElementId -> int (Revit 2024+ uses .Value)."""
    try:
        return eid.Value
    except AttributeError:
        return eid.IntegerValue


def flatten(vec):
    """Project a vector onto the XY plane and normalize. None if vertical."""
    if vec is None:
        return None
    v = DB.XYZ(vec.X, vec.Y, 0.0)
    if v.GetLength() < 1e-9:
        return None
    return v.Normalize()


def to_mm(feet):
    return feet / MM


def is_parallel(a, b):
    return abs(a.DotProduct(b)) > PARALLEL_TOL


def type_label(el):
    """'Family : Type' for any element that has a type."""
    doc = el.Document
    t = doc.GetElement(el.GetTypeId())
    if t is None:
        return "-"
    fam = t.get_Parameter(DB.BuiltInParameter.SYMBOL_FAMILY_NAME_PARAM)
    nam = t.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM)
    fam = fam.AsString() if fam else ""
    nam = nam.AsString() if nam else ""
    return "{} : {}".format(fam, nam)


def category_name(el):
    return el.Category.Name if el.Category else "-"


# --------------------------------------------------------------------------
# Failure handling: warnings are swallowed (and logged), errors roll back
# --------------------------------------------------------------------------
class FailureCollector(DB.IFailuresPreprocessor):
    def __init__(self):
        self.errors = []
        self.warnings = []

    def PreprocessFailures(self, accessor):
        has_error = False
        for msg in accessor.GetFailureMessages():
            text = msg.GetDescriptionText()
            if msg.GetSeverity() == DB.FailureSeverity.Warning:
                self.warnings.append(text)
                accessor.DeleteWarning(msg)
            else:
                self.errors.append(text)
                has_error = True
        if has_error:
            return DB.FailureProcessingResult.ProceedWithRollBack
        return DB.FailureProcessingResult.Continue


def start_transaction(doc, name, collector):
    t = DB.Transaction(doc, name)
    opts = t.GetFailureHandlingOptions()
    opts.SetFailuresPreprocessor(collector)
    opts.SetClearAfterRollback(True)
    t.SetFailureHandlingOptions(opts)
    t.Start()
    return t


# --------------------------------------------------------------------------
# Geometry probing
# --------------------------------------------------------------------------
def probe_plane(doc, ref):
    """Global (origin, normal) of a planar reference (face or family
    reference plane). Uses a temporary SketchPlane, so it MUST be called
    inside an open transaction. Returns None if the reference is not planar.
    """
    try:
        sp = DB.SketchPlane.Create(doc, ref)
    except Exception:
        return None
    try:
        pl = sp.GetPlane()
        return (pl.Origin, pl.Normal)
    finally:
        try:
            doc.Delete(sp.Id)
        except Exception:
            pass


def _collect_solids(geo, transform, out):
    if geo is None:
        return
    for obj in geo:
        if isinstance(obj, DB.Solid):
            if obj.Volume > 1e-9 and obj.Faces.Size > 0:
                out.append((obj, transform))
        elif isinstance(obj, DB.GeometryInstance):
            # Symbol geometry keeps references that are valid for locks
            _collect_solids(obj.GetSymbolGeometry(),
                            transform.Multiply(obj.Transform), out)


def get_solids(el, view):
    """All solids of an element with their symbol->world transforms.
    Tries the view's own geometry first (references valid in this view),
    then falls back to fine 3D geometry."""
    for use_view in (True, False):
        opts = DB.Options()
        opts.ComputeReferences = True
        opts.IncludeNonVisibleObjects = False
        if use_view:
            opts.View = view
        else:
            opts.DetailLevel = DB.ViewDetailLevel.Fine
        solids = []
        try:
            _collect_solids(el.get_Geometry(opts), DB.Transform.Identity, solids)
        except Exception:
            solids = []
        if solids:
            return solids
    return []


class Match(object):
    """The face/reference on a target that corresponds to the hub face."""
    def __init__(self, ref, origin, normal, method):
        self.ref = ref
        self.origin = origin
        self.normal = normal
        self.method = method      # "named", "same type", "direction", "duct face"
        self.opposite = False


def outermost_face(el, view, n, largest_only):
    """Planar face pointing the same way as n that lies furthest along n."""
    solids = get_solids(el, view)
    if not solids:
        return None
    if largest_only:
        solids = [max(solids, key=lambda s: s[0].Volume)]
    best = None
    best_s = None
    for solid, tf in solids:
        for f in solid.Faces:
            if not isinstance(f, DB.PlanarFace) or f.Reference is None:
                continue
            nn = tf.OfVector(f.FaceNormal).Normalize()
            if nn.DotProduct(n) < PARALLEL_TOL:
                continue
            o = tf.OfPoint(f.Origin)
            s = o.DotProduct(n)
            if best_s is None or s > best_s:
                best_s = s
                best = Match(f.Reference, o, nn, "direction")
    return best


# --------------------------------------------------------------------------
# Connectors
# --------------------------------------------------------------------------
def _connector_manager(el):
    if isinstance(el, DB.MEPCurve):
        return el.ConnectorManager
    mep = getattr(el, "MEPModel", None)
    if mep is None:
        return None
    return mep.ConnectorManager


def physical_connectors(el):
    cm = _connector_manager(el)
    if cm is None:
        return []
    return [c for c in cm.Connectors
            if c.ConnectorType != DB.ConnectorType.Logical]


def connected_connectors(el):
    return [c for c in physical_connectors(el) if c.IsConnected]


def nearest_connector(el, point):
    best, best_d = None, None
    for c in physical_connectors(el):
        d = c.Origin.DistanceTo(point)
        if best_d is None or d < best_d:
            best, best_d = c, d
    return best


# --------------------------------------------------------------------------
# Hub (the reference face the user picked)
# --------------------------------------------------------------------------
class Hub(object):
    def __init__(self):
        self.elem = None
        self.picked_ref = None
        self.lock_ref = None       # reference used for the locks
        self.lock_normal = None
        self.origin = None         # point on the reference plane
        self.n = None              # outward, flattened unit normal
        self.key = None            # ("type", RT, label) | ("name", str) | None
        self.key_label = "picked face"
        self.stable = None         # stable representation of picked face
        # Orientation matching ("Batch Align + Orient"). None = don't turn.
        self.orient_facing = None  # flattened FacingOrientation to copy
        self.orient_hand = None    # flattened HandOrientation to copy
        self.orient_src = None     # element the orientation is taken from


def _coplanar(plane, origin, n):
    if plane is None:
        return False
    o, nn = plane
    if not is_parallel(nn, n):
        return False
    return abs(origin.Subtract(o).DotProduct(n)) < TOL


def resolve_hub(doc, el, picked_ref):
    """Build the Hub from the picked face. Raises SkipElement with a
    user-facing message if the face can't be used."""
    hub = Hub()
    hub.elem = el
    hub.picked_ref = picked_ref
    hub.lock_ref = picked_ref

    geo = el.GetGeometryObjectFromReference(picked_ref)
    if not isinstance(geo, DB.PlanarFace):
        raise SkipElement("The picked face is not flat. Pick a flat face "
                          "that shows as a straight line in plan.")

    # Outward normal: the picked face may be in symbol or world coordinates
    gp = picked_ref.GlobalPoint
    transforms = [DB.Transform.Identity]
    if isinstance(el, DB.FamilyInstance):
        transforms.append(el.GetTotalTransform())
    normal = None
    if gp is not None:
        for tf in transforms:
            pr = geo.Project(tf.Inverse.OfPoint(gp))
            if pr is not None and pr.Distance < 1e-4:
                normal = tf.OfVector(geo.FaceNormal).Normalize()
                break

    t = DB.Transaction(doc, "MEP Align - probe reference")
    t.Start()
    try:
        plane = probe_plane(doc, picked_ref)
        if normal is None:
            normal = plane[1] if plane else transforms[-1].OfVector(geo.FaceNormal)
        origin = gp
        if origin is None:
            origin = plane[0] if plane else transforms[-1].OfPoint(geo.Origin)

        if abs(normal.Normalize().Z) > PERP_TOL:
            raise SkipElement("The picked face is not vertical, so it can't "
                              "be aligned in a plan view. Pick a face that "
                              "shows as a line in plan.")
        hub.n = flatten(normal)
        hub.origin = origin
        hub.lock_normal = hub.n

        try:
            hub.stable = picked_ref.ConvertToStableRepresentation(doc)
        except Exception:
            hub.stable = None

        # Prefer a named family reference that lies on the picked face
        if isinstance(el, DB.FamilyInstance):
            found = False
            for label, rtype in PLAN_REF_TYPES:
                for r in el.GetReferences(rtype):
                    pl = probe_plane(doc, r)
                    if _coplanar(pl, hub.origin, hub.n):
                        hub.key = ("type", rtype, label)
                        hub.key_label = label
                        hub.lock_ref = r
                        hub.lock_normal = pl[1]
                        found = True
                        break
                if found:
                    break
            if not found:
                for rtype in NAMED_REF_TYPES:
                    for r in el.GetReferences(rtype):
                        try:
                            name = el.GetReferenceName(r)
                        except Exception:
                            name = None
                        if not name:
                            continue
                        pl = probe_plane(doc, r)
                        if _coplanar(pl, hub.origin, hub.n):
                            hub.key = ("name", name)
                            hub.key_label = name
                            hub.lock_ref = r
                            hub.lock_normal = pl[1]
                            found = True
                            break
                    if found:
                        break
    finally:
        t.RollBack()
    return hub


# --------------------------------------------------------------------------
# Matching a target's face to the hub face
# --------------------------------------------------------------------------
def _named_match(doc, hub, el):
    if hub.key is None:
        return None
    refs = []
    if hub.key[0] == "type":
        refs = list(el.GetReferences(hub.key[1]))
    else:
        try:
            r = el.GetReferenceByName(hub.key[1])
            if r is not None:
                refs = [r]
        except Exception:
            refs = []
    for r in refs:
        pl = probe_plane(doc, r)
        if pl is None:
            continue
        if not is_parallel(pl[1], hub.n):
            raise SkipElement("Its '{}' reference is not parallel to the "
                              "reference face (rotated?)".format(hub.key_label))
        m = Match(r, pl[0], pl[1], "named")
        if hub.lock_normal is not None and pl[1].DotProduct(hub.lock_normal) < 0:
            m.opposite = True
        return m
    return None


def _same_type_match(doc, hub, el):
    if hub.stable is None or not isinstance(hub.elem, DB.FamilyInstance):
        return None
    if el.GetTypeId() != hub.elem.GetTypeId():
        return None
    uid = hub.elem.UniqueId
    if not hub.stable.startswith(uid):
        return None
    try:
        r = DB.Reference.ParseFromStableRepresentation(
            doc, el.UniqueId + hub.stable[len(uid):])
    except Exception:
        return None
    pl = probe_plane(doc, r)
    if pl is None or not is_parallel(pl[1], hub.n):
        return None
    return Match(r, pl[0], pl[1], "same type")


def resolve_target(doc, view, hub, el):
    """Find the face on `el` that corresponds to the hub face.
    Must run inside an open transaction (probing)."""
    if isinstance(el, DB.MEPCurve):
        m = outermost_face(el, view, hub.n, largest_only=False)
        if m is None:
            raise SkipElement("No flat face facing the same way as the "
                              "reference face (round duct side?)")
        m.method = "duct face"
        return m

    m = _named_match(doc, hub, el)
    if m is not None:
        return m
    m = _same_type_match(doc, hub, el)
    if m is not None:
        return m
    m = outermost_face(el, view, hub.n, largest_only=True)
    if m is not None:
        return m
    raise SkipElement("No matching face found (no '{}' reference and no "
                      "flat face facing the same way)".format(hub.key_label))


# --------------------------------------------------------------------------
# Moving within each element's degrees of freedom
# --------------------------------------------------------------------------
def _move_mep_curve(doc, el, n, dist):
    loc = el.Location
    crv = loc.Curve if isinstance(loc, DB.LocationCurve) else None
    if not isinstance(crv, DB.Line):
        raise SkipElement("Curved segment - not supported")
    d = flatten(crv.Direction)
    if d is None:
        raise SkipElement("Vertical segment (riser) - can't be aligned in plan")

    dot = abs(d.DotProduct(n))
    if dot > PARALLEL_TOL:
        # End face: extend / trim the open end along the axis
        p0, p1 = crv.GetEndPoint(0), crv.GetEndPoint(1)
        idx = 0 if p0.DotProduct(n) > p1.DotProduct(n) else 1
        end = crv.GetEndPoint(idx)
        other = crv.GetEndPoint(1 - idx)
        con = nearest_connector(el, end)
        if con is not None and con.IsConnected:
            raise SkipElement("That end is connected - only open ends are "
                              "extended/trimmed")
        new_end = end.Add(n.Multiply(dist))
        if (new_end.DistanceTo(other) < MIN_SEGMENT or
                new_end.Subtract(other).DotProduct(end.Subtract(other)) <= 0):
            raise SkipElement("Would make the segment shorter than 10 mm")
        longer = new_end.DistanceTo(other) > end.DistanceTo(other)
        if idx == 0:
            loc.Curve = DB.Line.CreateBound(new_end, other)
        else:
            loc.Curve = DB.Line.CreateBound(other, new_end)
        return "open end extended" if longer else "open end trimmed"
    elif dot < PERP_TOL:
        # Side face: only a free segment may shift sideways
        if connected_connectors(el):
            raise SkipElement("Connected - shifting it sideways would break "
                              "its connections")
        DB.ElementTransformUtils.MoveElement(doc, el.Id, n.Multiply(dist))
        return "shifted"
    raise SkipElement("Segment runs at an angle to the reference face")


def _move_family_instance(doc, el, n, dist):
    conns = connected_connectors(el)
    if conns:
        axis = None
        for c in conns:
            axis = flatten(c.CoordinateSystem.BasisZ)
            if axis is not None:
                break
        if axis is None:
            raise SkipElement("Sits in a vertical duct - can't move in plan")
        if not is_parallel(axis, n):
            raise SkipElement("Inline: it can only slide along its duct, and "
                              "the reference face doesn't cross the duct")
    before = len(conns)
    DB.ElementTransformUtils.MoveElement(doc, el.Id, n.Multiply(dist))
    doc.Regenerate()
    if len(connected_connectors(el)) < before:
        raise SkipElement("Moving it would disconnect it from the duct")
    return "slid along duct" if conns else "moved"


# --------------------------------------------------------------------------
# Orientation matching (turn the target to face the same way as the source)
# --------------------------------------------------------------------------
def plan_axes(fi):
    """(facing, hand) of a family instance, flattened to plan. Either can
    be None (e.g. a family hosted on a vertical face)."""
    try:
        return flatten(fi.FacingOrientation), flatten(fi.HandOrientation)
    except Exception:
        return None, None


def _signed_angle(a, b):
    """Angle (radians, about +Z) that turns plan vector a onto b."""
    cross = a.X * b.Y - a.Y * b.X
    dot = a.X * b.X + a.Y * b.Y
    return math.atan2(cross, dot)


def _turn(v, ang):
    c, s = math.cos(ang), math.sin(ang)
    return DB.XYZ(v.X * c - v.Y * s, v.X * s + v.Y * c, 0.0)


def _family_id(el):
    sym = getattr(el, "Symbol", None)
    return sym.Family.Id if sym is not None else None


def _rotation_point(el):
    """Vertical rotation axis point. For a connected element: the middle of
    its connected connectors (on the duct axis for an inline damper), so a
    180 deg turn puts its connectors back on the same duct ends."""
    conns = connected_connectors(el)
    if conns:
        p = DB.XYZ(0, 0, 0)
        for c in conns:
            p = p.Add(c.Origin)
        return p.Multiply(1.0 / len(conns))
    loc = el.Location
    if isinstance(loc, DB.LocationPoint):
        return loc.Point
    bb = el.get_BoundingBox(None)
    if bb is not None:
        return bb.Min.Add(bb.Max).Multiply(0.5)
    raise SkipElement("No insertion point - can't turn it")


def _disconnect_all(el):
    """Disconnect every physical connection. Returns [(owner_id, origin)]
    of the partner connectors so they can be reconnected after turning."""
    pairs = []
    for c in physical_connectors(el):
        if not c.IsConnected:
            continue
        for o in c.AllRefs:
            if o.Owner is None or o.Owner.Id == el.Id:
                continue
            if o.ConnectorType == DB.ConnectorType.Logical:
                continue
            pairs.append((c, o))
    links = []
    for c, o in pairs:
        links.append((o.Owner.Id, o.Origin))
        c.DisconnectFrom(o)
    return links


def _reconnect_all(doc, el, links, ang):
    for owner_id, origin in links:
        partner = nearest_connector(doc.GetElement(owner_id), origin)
        mine, best_d = None, None
        for c in physical_connectors(el):
            if c.IsConnected:
                continue
            d = c.Origin.DistanceTo(partner.Origin)
            if best_d is None or d < best_d:
                mine, best_d = c, d
        if mine is None or best_d > TOL:
            raise SkipElement(
                "Turning it {:.0f} deg would take it out of its duct "
                "(connectors no longer line up)".format(math.degrees(ang)))
        try:
            mine.ConnectTo(partner)
        except Exception as ex:
            raise SkipElement("Revit refused to reconnect it after turning: "
                              "{}".format(_clean(ex)))


def orient_element(doc, hub, el, res):
    """Turn (and if needed hand-flip) `el` so it faces the same way as
    hub.orient_src. Connected elements are disconnected, turned about their
    duct axis and reconnected; if any connection can't be restored the whole
    element is skipped (the caller rolls the transaction back)."""
    if hub.orient_facing is None or not isinstance(el, DB.FamilyInstance):
        return
    if hub.orient_src is not None and el.Id == hub.orient_src.Id:
        return

    facing, hand = plan_axes(el)
    if facing is None:
        res.flags.append("no plan facing direction - not turned")
        return

    connected = bool(connected_connectors(el))
    ang = _signed_angle(facing, hub.orient_facing)
    tol = ANGLE_TOL_INLINE if connected else ANGLE_TOL
    need_turn = abs(ang) > tol
    if not need_turn:
        ang = 0.0

    # Mirrored relative to the source? (hand still opposite after turning)
    need_flip = False
    if hub.orient_hand is not None and hand is not None:
        if _turn(hand, ang).DotProduct(hub.orient_hand) < 0:
            if el.CanFlipHand:
                need_flip = True
            else:
                res.flags.append("mirrored vs. anchor - family can't flip "
                                 "left/right, not fixed")

    if not need_turn and not need_flip:
        return

    pt = _rotation_point(el)
    links = _disconnect_all(el)
    if need_turn:
        axis = DB.Line.CreateBound(pt, pt.Add(DB.XYZ.BasisZ))
        DB.ElementTransformUtils.RotateElement(doc, el.Id, axis, ang)
    if need_flip:
        el.flipHand()
    doc.Regenerate()
    if links:
        _reconnect_all(doc, el, links, ang)
        doc.Regenerate()

    new_facing, _ = plan_axes(el)
    if new_facing is None or new_facing.DotProduct(hub.orient_facing) < PARALLEL_TOL:
        raise SkipElement("Could not turn it to face the same way as the "
                          "anchor (held by its host or a constraint)")

    if need_turn:
        res.rotated_deg = math.degrees(ang)
    res.hand_flipped = need_flip
    if hub.orient_src is not None and _family_id(el) != _family_id(hub.orient_src):
        res.flags.append("turned by family facing (different family than "
                         "the orientation source) - check")


# --------------------------------------------------------------------------
# Used by the "Check Refs" button
# --------------------------------------------------------------------------
def family_reference_status(fi):
    """({label: bool} for the plan reference types, [custom names])."""
    flags = {}
    for label, rtype in PLAN_REF_TYPES:
        try:
            flags[label] = len(list(fi.GetReferences(rtype))) > 0
        except Exception:
            flags[label] = False
    names = []
    for rtype in NAMED_REF_TYPES:
        try:
            for r in fi.GetReferences(rtype):
                nm = fi.GetReferenceName(r)
                if nm and nm not in names:
                    names.append(nm)
        except Exception:
            pass
    return flags, names


# --------------------------------------------------------------------------
# One element, one transaction
# --------------------------------------------------------------------------
class Result(object):
    OK = "ok"
    SKIP = "skip"
    ERROR = "error"

    def __init__(self, el):
        self.el = el
        self.status = None
        self.detail = ""
        self.method = "-"
        self.moved_mm = 0.0
        self.already = False
        self.locked = False
        self.lock_note = ""
        self.flags = []
        self.rotated_deg = 0.0
        self.hand_flipped = False

    @property
    def turned(self):
        return bool(self.rotated_deg) or self.hand_flipped

    @property
    def turn_text(self):
        parts = []
        if self.rotated_deg:
            parts.append(u"{:+.0f}°".format(self.rotated_deg))
        if self.hand_flipped:
            parts.append(u"L/R flipped")
        return u", ".join(parts) or u"0"

    @property
    def needs_review(self):
        return self.status != Result.OK or bool(self.flags) or not self.locked


def _align_inside(doc, view, hub, el, res, do_lock):
    orient_element(doc, hub, el, res)      # no-op unless hub.orient_facing
    m = resolve_target(doc, view, hub, el)
    res.method = m.method
    dist = hub.origin.Subtract(m.origin).DotProduct(hub.n)

    if abs(dist) > TOL:
        if isinstance(el, DB.MEPCurve):
            action = _move_mep_curve(doc, el, hub.n, dist)
        else:
            action = _move_family_instance(doc, el, hub.n, dist)
        doc.Regenerate()
        m = resolve_target(doc, view, hub, el)       # fresh reference
        resid = hub.origin.Subtract(m.origin).DotProduct(hub.n)
        if abs(resid) > TOL:
            raise SkipElement("Could not reach the position (held by its host "
                              "or a constraint) - still {:.1f} mm off"
                              .format(to_mm(abs(resid))))
        res.moved_mm = to_mm(dist)
        res.detail = action
    else:
        res.already = True
        res.detail = "already aligned"

    if m.method == "direction":
        res.flags.append("matched by direction - check")
    if m.opposite:
        res.flags.append("opposite facing (rotated/flipped)")

    if do_lock:
        try:
            doc.Create.NewAlignment(view, hub.lock_ref, m.ref)
            res.locked = True
        except Exception as ex:
            res.lock_note = "lock not created: {}".format(_clean(ex))


def _clean(ex):
    msg = getattr(ex, "Message", None) or str(ex)
    return msg.strip().splitlines()[0] if msg else ex.__class__.__name__


def align_element(doc, view, hub, el):
    res = Result(el)

    if el.Pinned:
        res.status, res.detail = Result.SKIP, "Pinned"
        return res
    if el.GroupId != DB.ElementId.InvalidElementId:
        res.status, res.detail = Result.SKIP, "Inside a group"
        return res
    if not isinstance(el, (DB.MEPCurve, DB.FamilyInstance)):
        res.status, res.detail = Result.SKIP, "Unsupported element type"
        return res

    # Attempt 1: move + lock. Attempt 2 (only if Revit rejected the lock at
    # commit): move only, so a lock conflict doesn't cost the alignment.
    first_errors = []
    for do_lock in (True, False):
        res = Result(el)
        fc = FailureCollector()
        t = start_transaction(doc, "Align {}".format(eid_int(el.Id)), fc)
        try:
            _align_inside(doc, view, hub, el, res, do_lock)
        except SkipElement as ex:
            t.RollBack()
            res.status, res.detail = Result.SKIP, str(ex)
            return res
        except Exception as ex:
            t.RollBack()
            res.status, res.detail = Result.ERROR, _clean(ex)
            return res

        status = t.Commit()
        if status == DB.TransactionStatus.Committed:
            res.status = Result.OK
            if not do_lock:
                res.lock_note = "lock rejected by Revit: {}".format(
                    "; ".join(first_errors) or "constraint conflict")
            return res

        first_errors = fc.errors[:]
        if not do_lock or not res.locked:
            res.status = Result.ERROR
            res.detail = "Conflict - Revit rolled back: {}".format(
                "; ".join(fc.errors) or "unknown error")
            res.moved_mm = 0.0
            return res
        # else: retry without the lock
    return res
