# -*- coding: utf-8 -*-
"""Core logic for the "Pipe Smart Tag" button: tag pipes in the active view
with the tag type chosen for their system, one tag per run, and place each
tag close to its pipe where it does not overlap other tags, text or pipes,
and where possible stays off the linked model (soft obstacles).

Everything is solved in 2D "view coordinates":
    U = distance along view.RightDirection, V = along view.UpDirection
so the same code works in plans, sections and elevations.

No UI here (see smarttag_ui.py). Python 2/3 compatible syntax.
"""
from __future__ import print_function

import math
import random

from pyrevit import DB
from Autodesk.Revit.DB.Plumbing import Pipe

from mepalign_core import (MM, eid_int, connected_connectors,
                           physical_connectors)

BIC = DB.BuiltInParameter
CAT_PIPE = DB.BuiltInCategory.OST_PipeCurves
CAT_PIPE_TAG = DB.BuiltInCategory.OST_PipeTags
INLINE_CATS = (int(DB.BuiltInCategory.OST_PipeFitting),
               int(DB.BuiltInCategory.OST_PipeAccessory))

HUGE = 1e12

# Slider positions along the visible part of a segment (0..1), best first.
ALONG = (0.5, 0.4, 0.6, 0.3, 0.7, 0.2, 0.8, 0.1, 0.9)
# Extra distance from the pipe (in tag heights) for leader candidates.
LEADER_STEPS = (1.2, 2.4)

# Solver weights. Preference costs are in the 0..4 range, so one overlap
# always outweighs any amount of "not the nicest spot".
W_OVERLAP = 20.0          # tag/leader against another new tag/leader
W_FIXED = 20.0            # tag against an existing tag/text/fitting/pipe
W_CROP = 200.0            # tag outside the crop region
W_LINK = 0.6              # per linked-model element under a tag ...
SOFT_CAP = 0.9            # ... capped, so the link only slides a tag along
                          # its pipe: it never flips it to the other side
                          # (PREF_BELOW) or onto a leader (PREF_LEADER)
PREF_BELOW = 1.0          # below / left of the pipe instead of above
PREF_ALONG = 0.6          # x |t - 0.5| * 2: away from the middle
PREF_LEADER = 2.0         # + step: leader instead of beside the pipe
PREF_STACK = 1.2          # stacked column in a rack
PREF_OFFSET = 0.5         # beside the pipe instead of Revit's own spot
AXIS_TOL = 0.035          # ~2 deg: pipe counts as horizontal / vertical
NEAR_SAME_MM = 40.0       # paper mm: a short pipe is skipped only when a
                          # tag of the same system + size is this close
ALIGN_REACH_MM = 150.0    # paper mm: parallel pipes this close get their
                          # tags lined up


class Options(object):
    def __init__(self):
        self.min_length_mm = 300.0   # shortest visible segment to tag (model)
        self.offset_mm = 0.5         # pipe surface -> tag edge (paper mm)
        self.gap_mm = 0.8            # clear space between tags (paper mm)
        self.per_segment = False     # True = tag every segment, not per run
        self.leaders = False         # allow leader positions further away
        self.avoid_link = True       # keep tags off linked-model elements
        self.follow_pipe = True      # rotate tags with the pipe direction
        self.stack = True            # stacked column for parallel racks
        self.skip_short = True       # skip pipes shorter than their tag


# --------------------------------------------------------------------------
# View coordinates
# --------------------------------------------------------------------------
class ViewFrame(object):
    """Projects model points to (U, V) in the view and back."""

    def __init__(self, view):
        self.view = view
        self.o = view.Origin
        self.u = view.RightDirection
        self.v = view.UpDirection
        self.d = view.ViewDirection
        self.scale = float(view.Scale or 1)
        self.crop = self._crop_rect()

    def uv(self, p):
        w = p.Subtract(self.o)
        return (w.DotProduct(self.u), w.DotProduct(self.v))

    def to_model(self, base, du, dv):
        """Model point = base moved by (du, dv) in the view plane."""
        return base.Add(self.u.Multiply(du)).Add(self.v.Multiply(dv))

    def paper(self, mm):
        """Paper millimetres -> model feet at this view's scale."""
        return mm * MM * self.scale

    def box(self, bb, xf=None):
        """BoundingBoxXYZ -> (u0, v0, u1, v1) in view coordinates.
        xf: extra Transform applied after the box's own (e.g. a link's)."""
        if bb is None:
            return None
        t = bb.Transform
        us, vs = [], []
        for x in (bb.Min.X, bb.Max.X):
            for y in (bb.Min.Y, bb.Max.Y):
                for z in (bb.Min.Z, bb.Max.Z):
                    p = DB.XYZ(x, y, z)
                    if t is not None and not t.IsIdentity:
                        p = t.OfPoint(p)
                    if xf is not None:
                        p = xf.OfPoint(p)
                    a, b = self.uv(p)
                    us.append(a)
                    vs.append(b)
        return (min(us), min(vs), max(us), max(vs))

    def _crop_rect(self):
        try:
            if not self.view.CropBoxActive:
                return None
            return self.box(self.view.CropBox)
        except Exception:
            return None


# --------------------------------------------------------------------------
# 2D geometry (plain tuples, fast in IronPython)
# --------------------------------------------------------------------------
def box_overlap(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    return w * h


def grow(b, m):
    return (b[0] - m, b[1] - m, b[2] + m, b[3] + m)


def shift(b, du, dv):
    return (b[0] + du, b[1] + dv, b[2] + du, b[3] + dv)


def inside(b, outer):
    return (b[0] >= outer[0] and b[1] >= outer[1] and
            b[2] <= outer[2] and b[3] <= outer[3])


def _pt_seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    ll = dx * dx + dy * dy
    if ll < 1e-18:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / ll))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _seg_hits_box(a, b, box):
    """Liang-Barsky: does segment a-b touch the box?"""
    t0, t1 = 0.0, 1.0
    dx, dy = b[0] - a[0], b[1] - a[1]
    for p, q in ((-dx, a[0] - box[0]), (dx, box[2] - a[0]),
                 (-dy, a[1] - box[1]), (dy, box[3] - a[1])):
        if abs(p) < 1e-12:
            if q < 0:
                return False
        else:
            r = q / p
            if p < 0:
                t0 = max(t0, r)
            else:
                t1 = min(t1, r)
            if t0 > t1:
                return False
    return True


def seg_box_dist(a, b, box):
    if _seg_hits_box(a, b, box):
        return 0.0
    best = min(_pt_seg_dist(c[0], c[1], a[0], a[1], b[0], b[1])
               for c in ((box[0], box[1]), (box[2], box[1]),
                         (box[0], box[3]), (box[2], box[3])))
    for p in (a, b):
        cx = max(box[0], min(p[0], box[2]))
        cy = max(box[1], min(p[1], box[3]))
        best = min(best, math.hypot(p[0] - cx, p[1] - cy))
    return best


def clip_segment(a, b, rect):
    """Part of segment a-b inside rect, or None."""
    if rect is None:
        return a, b
    t0, t1 = 0.0, 1.0
    dx, dy = b[0] - a[0], b[1] - a[1]
    for p, q in ((-dx, a[0] - rect[0]), (dx, rect[2] - a[0]),
                 (-dy, a[1] - rect[1]), (dy, rect[3] - a[1])):
        if abs(p) < 1e-12:
            if q < 0:
                return None
        else:
            r = q / p
            if p < 0:
                t0 = max(t0, r)
            else:
                t1 = min(t1, r)
            if t0 > t1:
                return None
    return ((a[0] + t0 * dx, a[1] + t0 * dy),
            (a[0] + t1 * dx, a[1] + t1 * dy))


class Obstacles(object):
    """Boxes and thick segments, bucketed in a grid for quick lookups."""

    def __init__(self, cell):
        self.cell = max(cell, 1e-3)
        self.grid = {}
        self.items = []     # ("box", box, owner) / ("seg", a, b, r, owner)

    def _cells(self, box):
        c = self.cell
        for i in range(int(math.floor(box[0] / c)),
                       int(math.floor(box[2] / c)) + 1):
            for j in range(int(math.floor(box[1] / c)),
                           int(math.floor(box[3] / c)) + 1):
                yield (i, j)

    def _add(self, item, box):
        idx = len(self.items)
        self.items.append(item)
        for key in self._cells(box):
            self.grid.setdefault(key, []).append(idx)

    def add_box(self, box, owner=None):
        self._add(("box", box, owner), box)

    def add_seg(self, a, b, r, owner=None):
        box = (min(a[0], b[0]) - r, min(a[1], b[1]) - r,
               max(a[0], b[0]) + r, max(a[1], b[1]) + r)
        self._add(("seg", a, b, r, owner), box)

    def __len__(self):
        return len(self.items)

    def cost(self, box, skip=None):
        """0 when the box is clear; otherwise grows with the overlap.
        Items owned by `skip` (e.g. the tag's own pipe) are ignored: the
        candidate geometry already keeps the tag off its own pipe."""
        seen = set()
        total = 0.0
        area = max((box[2] - box[0]) * (box[3] - box[1]), 1e-9)
        for key in self._cells(box):
            for idx in self.grid.get(key, ()):
                if idx in seen:
                    continue
                seen.add(idx)
                it = self.items[idx]
                if skip is not None and it[-1] == skip:
                    continue
                if it[0] == "box":
                    ov = box_overlap(box, it[1])
                    if ov > 0:
                        total += 1.0 + ov / area
                else:
                    d = seg_box_dist(it[1], it[2], box)
                    if d < it[3]:
                        total += 1.0 + (it[3] - d) / max(it[3], 1e-9)
        return total

    def leader_hits(self, a, b):
        """Number of boxes (tags, text, fittings) the leader a-b crosses.
        Pipes are ignored: leaders may cross pipes."""
        box = (min(a[0], b[0]), min(a[1], b[1]),
               max(a[0], b[0]), max(a[1], b[1]))
        seen = set()
        hits = 0
        for key in self._cells(box):
            for idx in self.grid.get(key, ()):
                if idx in seen:
                    continue
                seen.add(idx)
                it = self.items[idx]
                if it[0] == "box" and _seg_hits_box(a, b, it[1]):
                    hits += 1
        return hits


def segs_cross(a, b, c, d):
    """Proper crossing of segments a-b and c-d (touching ends don't count)."""
    def orient(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    o1, o2 = orient(a, b, c), orient(a, b, d)
    o3, o4 = orient(c, d, a), orient(c, d, b)
    return o1 * o2 < 0 and o3 * o4 < 0


# --------------------------------------------------------------------------
# Collecting
# --------------------------------------------------------------------------
def pipe_size(pipe):
    p = pipe.get_Parameter(BIC.RBS_PIPE_DIAMETER_PARAM)
    return p.AsDouble() if p else 0.0


def pipe_outer(pipe):
    p = pipe.get_Parameter(BIC.RBS_PIPE_OUTER_DIAMETER)
    if p and p.AsDouble() > 0:
        return p.AsDouble()
    return pipe_size(pipe)


def system_type_id(pipe):
    p = pipe.get_Parameter(BIC.RBS_PIPING_SYSTEM_TYPE_PARAM)
    if p is None:
        return DB.ElementId.InvalidElementId
    return p.AsElementId()


def element_name(el):
    try:
        return el.Name
    except Exception:
        return DB.Element.Name.GetValue(el)


def system_type_name(doc, pipe):
    st = doc.GetElement(system_type_id(pipe))
    return element_name(st) if st is not None else u"<No system>"


def tag_type_label(sym):
    try:
        fam = sym.FamilyName
    except Exception:
        fam = u"-"
    return u"{} : {}".format(fam, element_name(sym))


def pipe_tag_types(doc):
    """[(label, ElementId)] of every loaded pipe tag type, sorted."""
    syms = (DB.FilteredElementCollector(doc)
            .OfCategory(CAT_PIPE_TAG)
            .WhereElementIsElementType())
    out = [(tag_type_label(s), s.Id) for s in syms]
    out.sort(key=lambda x: x[0].lower())
    return out


def default_pipe_tag(doc):
    try:
        tid = doc.GetDefaultFamilyTypeId(DB.ElementId(CAT_PIPE_TAG))
        if tid is not None and tid != DB.ElementId.InvalidElementId:
            return tid
    except Exception:
        pass
    types = pipe_tag_types(doc)
    return types[0][1] if types else None


def view_pipes(doc, view):
    return list(DB.FilteredElementCollector(doc, view.Id)
                .OfCategory(CAT_PIPE)
                .WhereElementIsNotElementType())


def existing_tags(doc, view):
    """{pipe id int: set(tag type id ints)} for pipe tags already in view."""
    out = {}
    tags = (DB.FilteredElementCollector(doc, view.Id)
            .OfClass(DB.IndependentTag))
    for t in tags:
        try:
            ids = t.GetTaggedLocalElementIds()
        except Exception:
            continue
        for eid in ids:
            out.setdefault(eid_int(eid), set()).add(eid_int(t.GetTypeId()))
    return out


def annotation_boxes(doc, view, frame):
    """View boxes of the tags and text notes already in the view."""
    out = []
    for cls in (DB.IndependentTag, DB.TextNote):
        for el in DB.FilteredElementCollector(doc, view.Id).OfClass(cls):
            b = frame.box(el.get_BoundingBox(view))
            if b is not None:
                out.append(b)
    return out


def inline_boxes(doc, view, frame):
    """View boxes of pipe fittings and accessories (valves, unions...)."""
    out = []
    for cat in (DB.BuiltInCategory.OST_PipeFitting,
                DB.BuiltInCategory.OST_PipeAccessory):
        for el in (DB.FilteredElementCollector(doc, view.Id)
                   .OfCategory(cat).WhereElementIsNotElementType()):
            b = frame.box(el.get_BoundingBox(view))
            if b is not None:
                out.append(b)
    return out


# --------------------------------------------------------------------------
# Linked model (soft obstacles)
# --------------------------------------------------------------------------
LINK_CATS = (DB.BuiltInCategory.OST_Walls,
             DB.BuiltInCategory.OST_Doors,
             DB.BuiltInCategory.OST_Windows,
             DB.BuiltInCategory.OST_Furniture,
             DB.BuiltInCategory.OST_FurnitureSystems,
             DB.BuiltInCategory.OST_Casework,
             DB.BuiltInCategory.OST_PlumbingFixtures,
             DB.BuiltInCategory.OST_Columns,
             DB.BuiltInCategory.OST_StructuralColumns,
             DB.BuiltInCategory.OST_SpecialityEquipment)

DEFAULT_RANGE_FT = 15.0     # view-range height when the top is "Unlimited"


def _plane_z(doc, vr, plane):
    lvl = doc.GetElement(vr.GetLevelId(plane))
    if not isinstance(lvl, DB.Level):
        return None             # Unlimited / Level Above / unset
    return lvl.ProjectElevation + vr.GetOffset(plane)


def view_z_band(doc, view):
    """(z low, z high) of a plan's view range (bottom to top clip), or None
    for sections/elevations or when it cannot be read."""
    if not isinstance(view, DB.ViewPlan):
        return None
    try:
        vr = view.GetViewRange()
        lo = _plane_z(doc, vr, DB.PlanViewPlane.BottomClipPlane)
        hi = _plane_z(doc, vr, DB.PlanViewPlane.TopClipPlane)
    except Exception:
        return None
    if lo is None:
        return None
    if hi is None or hi <= lo:
        hi = lo + DEFAULT_RANGE_FT
    return (lo, hi)


def _link_outline(pts, pad, zband, inv):
    """Outline in link coordinates covering the host points (+ pad), with
    Z limited to the plan's view range when there is one."""
    xs = [p.X for p in pts]
    ys = [p.Y for p in pts]
    zs = [p.Z for p in pts]
    lo = [min(xs) - pad, min(ys) - pad, min(zs) - pad]
    hi = [max(xs) + pad, max(ys) + pad, max(zs) + pad]
    if zband is not None:
        lo[2], hi[2] = zband
    us, vs, ws = [], [], []
    for x in (lo[0], hi[0]):
        for y in (lo[1], hi[1]):
            for z in (lo[2], hi[2]):
                q = inv.OfPoint(DB.XYZ(x, y, z))
                us.append(q.X)
                vs.append(q.Y)
                ws.append(q.Z)
    return DB.Outline(DB.XYZ(min(us), min(vs), min(ws)),
                      DB.XYZ(max(us), max(vs), max(ws)))


# Wall Location Line values: 2 = Finish Face Exterior, 3 = Finish Face
# Interior. Core lines (1, 4, 5) are treated as the centreline (close enough
# for a soft obstacle).
_WALL_SHIFT = {2: -1.0, 3: 1.0}


def _wall_segments(wall, xf, frame):
    """[(a, b, r)] in view coordinates for a wall's centreline (the location
    line moved to the middle of the wall), r = half the wall width."""
    loc = wall.Location
    if not isinstance(loc, DB.LocationCurve):
        return []
    try:
        width = wall.Width
    except Exception:
        return []
    move = None
    try:
        key = wall.get_Parameter(BIC.WALL_KEY_REF_PARAM).AsInteger()
        sign = _WALL_SHIFT.get(key)
        if sign is not None:
            # Orientation = exterior side, already accounts for Flipped.
            move = wall.Orientation.Multiply(sign * 0.5 * width)
    except Exception:
        move = None
    r = max(0.5 * width, frame.paper(0.5))     # curtain walls: ~0 width
    pts = []
    for p in loc.Curve.Tessellate():
        if move is not None:
            p = p.Add(move)
        pts.append(frame.uv(xf.OfPoint(p)))
    return [(pts[i], pts[i + 1], r) for i in range(len(pts) - 1)]


def link_obstacles(doc, view, frame, pts, pad):
    """Obstacles for the linked models visible in `view`, near the host
    points `pts` (pipe ends, model coordinates) within `pad` feet.

    Elements are bounding boxes, except walls in plans, which are their
    location line with half the wall width. Nested links are ignored.
    Returns (Obstacles, element count)."""
    obs = Obstacles(frame.paper(20.0))
    if not pts:
        return obs, 0
    zband = view_z_band(doc, view)
    walls_as_lines = isinstance(view, DB.ViewPlan)
    count = 0
    links = (DB.FilteredElementCollector(doc, view.Id)
             .OfClass(DB.RevitLinkInstance))
    for link in links:
        try:
            ldoc = link.GetLinkDocument()
        except Exception:
            ldoc = None
        if ldoc is None:
            continue                    # unloaded
        xf = link.GetTotalTransform()
        filt = DB.BoundingBoxIntersectsFilter(
            _link_outline(pts, pad, zband, xf.Inverse))
        for cat in LINK_CATS:
            els = (DB.FilteredElementCollector(ldoc).OfCategory(cat)
                   .WhereElementIsNotElementType().WherePasses(filt))
            for el in els:
                if walls_as_lines and isinstance(el, DB.Wall):
                    segs = _wall_segments(el, xf, frame)
                    if segs:
                        for a, b, r in segs:
                            obs.add_seg(a, b, r)
                        count += 1
                        continue
                b = frame.box(el.get_BoundingBox(None), xf)
                if b is not None:
                    obs.add_box(b)
                    count += 1
    return obs, count


# --------------------------------------------------------------------------
# Segments and runs
# --------------------------------------------------------------------------
class Segment(object):
    """A pipe as seen in the view."""

    def __init__(self, pipe, frame):
        self.pipe = pipe
        self.id = eid_int(pipe.Id)
        self.curve = pipe.Location.Curve
        self.p0 = self.curve.GetEndPoint(0)
        self.p1 = self.curve.GetEndPoint(1)
        a, b = frame.uv(self.p0), frame.uv(self.p1)
        self.a, self.b = a, b                 # full segment in view
        self.half = 0.5 * pipe_outer(pipe)
        vis = clip_segment(a, b, frame.crop)
        self.vis = vis                        # visible part, or None
        self.length = 0.0
        if vis is not None:
            self.length = math.hypot(vis[1][0] - vis[0][0],
                                     vis[1][1] - vis[0][1])
        self.key = (eid_int(system_type_id(pipe)),
                    round(pipe_size(pipe) / MM, 1))

    def point_at(self, t):
        """(uv, model point) at fraction t of the visible part."""
        (a, b) = self.vis
        uv = (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
        full = math.hypot(self.b[0] - self.a[0], self.b[1] - self.a[1])
        if full < 1e-9:
            return uv, self.p0
        s = math.hypot(uv[0] - self.a[0], uv[1] - self.a[1]) / full
        return uv, self.curve.Evaluate(max(0.0, min(1.0, s)), True)

    def direction(self):
        (a, b) = self.vis
        dx, dy = b[0] - a[0], b[1] - a[1]
        ln = math.hypot(dx, dy)
        if ln < 1e-12:
            return (1.0, 0.0)
        return (dx / ln, dy / ln)


def _is_inline(el):
    if not isinstance(el, DB.FamilyInstance) or el.Category is None:
        return False
    if eid_int(el.Category.Id) not in INLINE_CATS:
        return False
    return len(physical_connectors(el)) == 2


def _pipe_neighbours(pipe):
    """Pipes joined to `pipe` directly or through a 2-way fitting/valve.
    Tees and crosses end a run."""
    out = []
    for c in connected_connectors(pipe):
        for r in c.AllRefs:
            owner = r.Owner
            if owner is None or owner.Id == pipe.Id:
                continue
            if isinstance(owner, Pipe):
                out.append(owner)
            elif _is_inline(owner):
                for c2 in connected_connectors(owner):
                    for r2 in c2.AllRefs:
                        o2 = r2.Owner
                        if (isinstance(o2, Pipe) and
                                o2.Id != pipe.Id):
                            out.append(o2)
    return out


def build_runs(segments, per_segment=False):
    """Group segments into runs of the same system type and size.
    Returns [[Segment]] (longest visible segment first in each run)."""
    if per_segment:
        return [[s] for s in segments]
    by_id = dict((s.id, s) for s in segments)
    seen = set()
    runs = []
    for s in segments:
        if s.id in seen:
            continue
        seen.add(s.id)
        run, todo = [s], [s]
        while todo:
            cur = todo.pop()
            for nb in _pipe_neighbours(cur.pipe):
                nid = eid_int(nb.Id)
                other = by_id.get(nid)
                if other is None or nid in seen or other.key != s.key:
                    continue
                seen.add(nid)
                run.append(other)
                todo.append(other)
        run.sort(key=lambda x: -x.length)
        runs.append(run)
    return runs


# --------------------------------------------------------------------------
# Placing
#
# Map-labelling approach (Christensen, Marks & Shieber; van Kreveld et al.):
#   1. create every tag and measure its TRUE size (see measure_tags);
#   2. generate candidate spots per tag: slider positions beside the pipe,
#      spots further out with a leader, and stacked-column slots for racks
#      of parallel pipes;
#   3. choose one candidate per tag for ALL tags together: greedy start,
#      then simulated annealing on (overlaps x weight + preference);
#   4. apply the chosen spots, regenerate once, check.
# --------------------------------------------------------------------------
class Placed(object):
    OK = "ok"
    OVERLAP = "overlap"
    SKIP = "skip"
    ERROR = "error"

    def __init__(self, seg, status, detail=u"", tag=None, run_len=1):
        self.seg = seg
        self.status = status
        self.detail = detail
        self.tag = tag
        self.run_len = run_len
        self.leader = False
        self.kind = None          # "beside" / "leader" / "stack"
        self.over_link = False    # sits over a linked-model element
        self.forced = False       # short, tagged as the only one of its size
        self.box = None


class Cand(object):
    """One possible spot for one tag (all in view coordinates)."""
    __slots__ = ("box", "t", "anchor", "elbow", "segs", "pref", "kind",
                 "variant", "fixed", "soft", "ext", "native")

    def __init__(self, box, t, anchor, pref, kind, segs=(), elbow=None,
                 variant=None):
        self.box = box            # tag box (u0, v0, u1, v1)
        self.t = t                # leader end / anchor: fraction along vis
        self.anchor = anchor      # anchor point (u, v) on the pipe
        self.elbow = elbow        # leader elbow (u, v) or None
        self.segs = tuple(segs)   # leader segments [((u, v), (u, v))]
        self.pref = pref
        self.kind = kind
        self.variant = variant    # (rack id, variant id) for stack slots
        self.fixed = 0.0          # cost against existing things
        self.soft = 0.0           # cost against the linked model
        self.ext = None           # bbox of box + leader segs
        self.native = False       # Revit's own spot (origin on the pipe)

    @property
    def leader(self):
        return bool(self.segs)


class Label(object):
    """A tag being placed: its run, its measured size and its candidates."""

    def __init__(self, run, tag_type_id, short=None):
        self.run = run
        self.seg = run[0]
        self.tag_type_id = tag_type_id
        self.short = short        # why it could be skipped as short, or None
        self.forced = False       # short, but the only one of its size near
        self.tag = None
        self.rel = None           # tag box relative to its head point
        self.cands = []
        self.choice = 0
        self.rack = None
        self.d = (1.0, 0.0)       # pipe direction in the view (oriented)
        self.n = (0.0, 1.0)       # normal: "above" / "left"
        self.ext_d = 0.0          # tag extent along the pipe
        self.ext_n = 0.0          # tag extent across the pipe
        self.error = None
        self.orient = None        # TagOrientation name actually used

    @property
    def cand(self):
        return self.cands[self.choice]


def pipe_frame(seg):
    """(d, n): pipe direction pointing right (or up), normal pointing up
    (or left)."""
    d = seg.direction()
    # Near-vertical pipes (within AXIS_TOL) always point up, so parallel
    # drops drawn a hair off axis still share one direction.
    if abs(d[0]) <= AXIS_TOL:
        flip = d[1] < 0
    else:
        flip = d[0] < 0
    if flip:
        d = (-d[0], -d[1])
    return d, (-d[1], d[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1]


def _uv(along, across, d, n):
    return (along * d[0] + across * n[0], along * d[1] + across * n[1])


def _box_at(rel, center):
    cx = 0.5 * (rel[0] + rel[2])
    cy = 0.5 * (rel[1] + rel[3])
    return shift(rel, center[0] - cx, center[1] - cy)


def _extent(box, segs, m):
    u0, v0, u1, v1 = box
    for a, b in segs:
        u0 = min(u0, a[0], b[0])
        v0 = min(v0, a[1], b[1])
        u1 = max(u1, a[0], b[0])
        v1 = max(v1, a[1], b[1])
    return (u0 - m, v0 - m, u1 + m, v1 + m)


def _t_of(seg, along, d):
    """Fraction along seg.vis of the point whose along-pipe coordinate is
    `along`, or None if it falls outside the visible part."""
    s0 = _dot(seg.vis[0], d)
    s1 = _dot(seg.vis[1], d)
    if abs(s1 - s0) < 1e-12:
        return None
    t = (along - s0) / (s1 - s0)
    if t < 0.02 or t > 0.98:
        return None
    return t


def _vis_uv(seg, t):
    (a, b) = seg.vis
    return (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))


# ---- 1. create + measure -----------------------------------------------------
def orientation_for(direction, follow_pipe):
    """Name of the TagOrientation for a pipe running `direction` (u, v) in
    the view, like Revit's own tagging: along a horizontal pipe, rotated
    (reading bottom-to-top) along a vertical one, model direction on a
    diagonal."""
    if not follow_pipe:
        return "Horizontal"
    if abs(direction[1]) < AXIS_TOL:
        return "Horizontal"
    if abs(direction[0]) < AXIS_TOL:
        return "Vertical"
    return "AnyModelDirection"


def _create_tag(doc, view, seg, tag_type_id, head, name):
    """Create the tag. Returns (tag, orientation name actually used)."""
    ref = DB.Reference(seg.pipe)
    tries = [name] if name == "Horizontal" else [name, "Horizontal"]
    last = None
    for nm in tries:
        orient = getattr(DB.TagOrientation, nm, None)
        if orient is None:
            continue
        try:
            tag = DB.IndependentTag.Create(doc, tag_type_id, view.Id, ref,
                                           False, orient, head)
        except Exception as ex:
            last = ex
            continue
        try:
            if tag.TagOrientation != orient:
                tag.TagOrientation = orient
        except Exception:
            pass
        return tag, nm
    raise last or Exception("tag could not be created")


def create_tags(doc, view, labels, opts):
    for lb in labels:
        _, pt = lb.seg.point_at(0.5)
        want = orientation_for(lb.seg.direction(), opts.follow_pipe)
        try:
            lb.tag, lb.orient = _create_tag(doc, view, lb.seg,
                                            lb.tag_type_id, pt, want)
        except Exception as ex:
            lb.error = _msg(ex)
            continue
        if lb.orient != want:
            lb.error = u"{} orientation refused - placed horizontal".format(
                want)


def _collapse_leader(tag, seg, pt):
    """Leader end = elbow = head = pt. Revit's tag box also covers the
    (even hidden) leader up to the tagged element, so this is the only way
    to read the size of the tag itself."""
    ref = DB.Reference(seg.pipe)
    try:
        tag.HasLeader = True
        tag.LeaderEndCondition = DB.LeaderEndCondition.Free
        tag.SetLeaderEnd(ref, pt)
        try:
            tag.SetLeaderElbow(ref, pt)
        except Exception:
            pass
    except Exception:
        pass
    tag.TagHeadPosition = pt


def measure_tags(doc, view, frame, labels):
    """Fill lb.rel (true tag box relative to its head) for every label."""
    live = [lb for lb in labels if lb.tag is not None]
    for lb in live:
        _, pt = lb.seg.point_at(0.5)
        _collapse_leader(lb.tag, lb.seg, pt)
    doc.Regenerate()
    retry = []
    for lb in live:
        if not _read_rel(view, frame, lb):
            retry.append(lb)
    if retry:
        doc.Regenerate()
        for lb in retry:
            if not _read_rel(view, frame, lb):
                # Unknown size: assume a 25 x 3.5 mm (paper) tag.
                w, h = frame.paper(25.0), frame.paper(3.5)
                lb.rel = (-0.5 * w, -0.5 * h, 0.5 * w, 0.5 * h)
    for lb in live:
        _attach_leader(lb.tag)      # never leave a tag in Free mode
        try:
            lb.tag.HasLeader = False
        except Exception:
            pass


def _attach_leader(tag):
    """Leader end attached to the pipe (moves with it), never Free.
    Needs HasLeader = True."""
    att = DB.LeaderEndCondition.Attached
    try:
        if (tag.LeaderEndCondition != att and
                tag.CanLeaderEndConditionBeAssigned(att)):
            tag.LeaderEndCondition = att
    except Exception:
        pass


def _read_rel(view, frame, lb):
    box = frame.box(lb.tag.get_BoundingBox(view))
    if box is None or box[2] - box[0] <= 0:
        return False
    head = frame.uv(lb.tag.TagHeadPosition)
    lb.rel = shift(box, -head[0], -head[1])
    return True


def seg_dist(s1, s2):
    """Distance in the view between the visible parts of two Segments."""
    (a, b), (c, d) = s1.vis, s2.vis
    if segs_cross(a, b, c, d):
        return 0.0
    return min(_pt_seg_dist(a[0], a[1], c[0], c[1], d[0], d[1]),
               _pt_seg_dist(b[0], b[1], c[0], c[1], d[0], d[1]),
               _pt_seg_dist(c[0], c[1], a[0], a[1], b[0], b[1]),
               _pt_seg_dist(d[0], d[1], a[0], a[1], b[0], b[1]))


def keep_lone_sizes(doc, frame, labels, opts, tagged_segs=()):
    """Apply the "short pipe" skips, except that every system + size keeps
    at least one tag in each area: a short run is skipped only when a run
    of the same system and size, tagged (now or already), is within
    NEAR_SAME_MM (paper). Of several short ones together, the longest is
    tagged. Returns (labels to tag, [Placed SKIP])."""
    gap = frame.paper(opts.gap_mm)
    for lb in labels:
        tag_extents(lb)
        if (lb.short is None and opts.skip_short and
                lb.seg.length < lb.ext_d + 2 * gap):
            lb.short = u"pipe shorter than its tag"
    near = frame.paper(NEAR_SAME_MM)
    keep = [lb for lb in labels if lb.short is None]
    refs = [s for s in tagged_segs if s.vis is not None]
    refs += [lb.seg for lb in keep]
    shorts = sorted([lb for lb in labels if lb.short is not None],
                    key=lambda x: -x.seg.length)
    skipped = []
    for lb in shorts:
        if any(r.key == lb.seg.key and seg_dist(r, lb.seg) < near
               for r in refs):
            try:
                doc.Delete(lb.tag.Id)
            except Exception:
                pass
            skipped.append(Placed(lb.seg, Placed.SKIP,
                                  lb.short + u" (same size tagged nearby)",
                                  None, len(lb.run)))
        else:
            lb.forced = True
            keep.append(lb)
            refs.append(lb.seg)
    return keep, skipped


# ---- 2. candidates -------------------------------------------------------------
def native_clear(rel, n, half):
    """True when a tag whose head sits on the pipe centreline keeps its box
    entirely off the pipe (rel = box relative to the head)."""
    across = [rel[0] * n[0] + rel[1] * n[1], rel[0] * n[0] + rel[3] * n[1],
              rel[2] * n[0] + rel[1] * n[1], rel[2] * n[0] + rel[3] * n[1]]
    return min(across) >= half or max(across) <= -half


def native_gap(rel, n, half):
    """Clear distance between the pipe surface and the label at Revit's own
    spot, or None when the label touches the pipe."""
    across = [rel[0] * n[0] + rel[1] * n[1], rel[0] * n[0] + rel[3] * n[1],
              rel[2] * n[0] + rel[1] * n[1], rel[2] * n[0] + rel[3] * n[1]]
    if min(across) >= half:
        return min(across) - half
    if max(across) <= -half:
        return -max(across) - half
    return None


def tag_extents(lb):
    """Set lb.d / lb.n and the tag's extent along / across its pipe."""
    lb.d, lb.n = pipe_frame(lb.seg)
    w = lb.rel[2] - lb.rel[0]
    h = lb.rel[3] - lb.rel[1]
    lb.ext_d = abs(lb.d[0]) * w + abs(lb.d[1]) * h
    lb.ext_n = abs(lb.n[0]) * w + abs(lb.n[1]) * h


def beside_candidates(lb, offset, leaders, tol):
    """Slider positions just beside the pipe (`offset` from its surface),
    then further out with a leader. Tags never sit on their own pipe."""
    seg = lb.seg
    d, n = lb.d, lb.n
    out = []
    # Revit's own spot: tag origin on the pipe centreline, label where the
    # tag family puts it (e.g. just above the pipe). Only when that label
    # clears the pipe at (about) the distance the user asked for; some
    # families centre the label on the origin.
    ngap = native_gap(lb.rel, n, seg.half)
    if ngap is not None and abs(ngap - offset) <= tol:
        for t in ALONG:
            a = _vis_uv(seg, t)
            pref = PREF_ALONG * abs(t - 0.5) * 2
            cand = Cand(shift(lb.rel, a[0], a[1]), t, a, pref, "beside")
            cand.native = True
            out.append(cand)
    near = seg.half + offset + 0.5 * lb.ext_n
    # A negative offset may eat the label padding, but the tag box never
    # crosses the pipe centreline (that would swap the sides).
    near = max(near, 0.5 * lb.ext_n)
    for t in ALONG:
        a = _vis_uv(seg, t)
        for side in (1, -1):
            c = (a[0] + side * n[0] * near, a[1] + side * n[1] * near)
            pref = (PREF_OFFSET + PREF_ALONG * abs(t - 0.5) * 2 +
                    (PREF_BELOW if side < 0 else 0.0))
            out.append(Cand(_box_at(lb.rel, c), t, a, pref, "beside"))
    if leaders:
        for step in LEADER_STEPS:
            off = near + step * lb.ext_n
            for t in ALONG[:5]:
                a = _vis_uv(seg, t)
                for side in (1, -1):
                    c = (a[0] + side * n[0] * off, a[1] + side * n[1] * off)
                    edge = (c[0] - side * n[0] * 0.5 * lb.ext_n,
                            c[1] - side * n[1] * 0.5 * lb.ext_n)
                    pref = (PREF_LEADER + step +
                            PREF_ALONG * abs(t - 0.5) * 2 +
                            (PREF_BELOW if side < 0 else 0.0))
                    out.append(Cand(_box_at(lb.rel, c), t, a, pref,
                                    "leader", segs=[(a, edge)]))
    return out


def find_racks(labels, gap):
    """Union parallel, close, side-by-side pipes into racks.
    Returns [[label index]] with 2+ members."""
    parent = list(range(len(labels)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    info = []
    for lb in labels:
        d, n = lb.d, lb.n
        s = sorted((_dot(lb.seg.vis[0], d), _dot(lb.seg.vis[1], d)))
        p = _dot(_vis_uv(lb.seg, 0.5), n)
        info.append((d, n, s, p))

    for i in range(len(labels)):
        di, ni, si, pi = info[i]
        for j in range(i + 1, len(labels)):
            dj = info[j][0]
            if abs(di[0] * dj[1] - di[1] * dj[0]) > 0.035:     # ~2 deg
                continue
            sj = sorted((_dot(labels[j].seg.vis[0], di),
                         _dot(labels[j].seg.vis[1], di)))
            if min(si[1], sj[1]) - max(si[0], sj[0]) <= 0:
                continue
            pj = _dot(_vis_uv(labels[j].seg, 0.5), ni)
            reach = (labels[i].seg.half + labels[j].seg.half +
                     2.0 * max(labels[i].ext_n, labels[j].ext_n) + 2 * gap)
            if abs(pi - pj) < reach:
                parent[root(i)] = root(j)

    groups = {}
    for i in range(len(labels)):
        groups.setdefault(root(i), []).append(i)
    return [g for g in groups.values() if len(g) >= 2]


def stack_candidates(labels, rack, rack_id, frame, gap, offset):
    """Slots of a stacked column beside the rack, one per tag, with
    staircase leaders that never cross each other:

        pipe 3 ------+                 [tag 3]
        pipe 2 ----+ |  .....   +----- [tag 2]  (column outside the rack)
        pipe 1 --+ | |          ...
    The pipe nearest the column gets the nearest slot and the anchor
    nearest the tags."""
    d, n = labels[rack[0]].d, labels[rack[0]].n
    spans, ps = {}, {}
    for i in rack:
        seg = labels[i].seg
        spans[i] = sorted((_dot(seg.vis[0], d), _dot(seg.vis[1], d)))
        ps[i] = _dot(_vis_uv(seg, 0.5), n)
    step = frame.paper(2.0)
    lo = max(s[0] for s in spans.values())
    hi = min(s[1] for s in spans.values())
    if hi - lo < step * (len(rack) + 1):
        lo = min(s[0] for s in spans.values())
        hi = max(s[1] for s in spans.values())

    out = {}
    vid = 0
    for sigma in (1, -1):
        order = sorted(rack, key=lambda i: -sigma * ps[i])
        edge = max(sigma * ps[i] + labels[i].seg.half for i in rack)
        for tau in (1, -1):
            for f in (0.5, 0.25, 0.75):
                s_c = lo + f * (hi - lo)
                x0 = s_c + tau * step
                level = edge + offset
                for k, i in enumerate(order):
                    lb = labels[i]
                    q = level + 0.5 * lb.ext_n
                    level += lb.ext_n + gap
                    a_k = s_c - tau * k * step
                    t = _t_of(lb.seg, a_k, d)
                    if t is None:
                        continue
                    anchor = _vis_uv(lb.seg, t)
                    p_anchor = _dot(anchor, n)
                    elbow = _uv(a_k, sigma * q, d, n)
                    attach = _uv(x0, sigma * q, d, n)
                    center = _uv(x0 + tau * 0.5 * lb.ext_d, sigma * q, d, n)
                    anchor = _uv(a_k, p_anchor, d, n)
                    pref = (PREF_STACK + 0.3 * abs(f - 0.5) * 2 +
                            (0.05 if tau < 0 else 0.0) +
                            (0.05 if sigma < 0 else 0.0))
                    out.setdefault(i, []).append(
                        Cand(_box_at(lb.rel, center), t, anchor, pref,
                             "stack", segs=[(anchor, elbow), (elbow, attach)],
                             elbow=elbow, variant=(rack_id, vid)))
                vid += 1
    return out


def build_candidates(labels, frame, obstacles, opts, soft=None):
    """soft: optional Obstacles (linked model), weighted W_LINK and kept
    apart from the hard cost so it never flags a tag for a check."""
    gap = frame.paper(opts.gap_mm)
    offset = frame.paper(opts.offset_mm)
    m_fixed = 0.45 * gap
    if soft is not None and not len(soft):
        soft = None
    for lb in labels:
        tag_extents(lb)
        lb.cands = beside_candidates(lb, offset, opts.leaders,
                                     frame.paper(0.3))

    racks = find_racks(labels, gap) if opts.stack else []
    for rid, rack in enumerate(racks):
        for i, cands in stack_candidates(labels, rack, rid, frame,
                                         gap, offset).items():
            labels[i].cands.extend(cands)
            labels[i].rack = rid

    def score(lb, c):
        # The family's own offset from the pipe is trusted as is.
        fixed = W_FIXED * obstacles.cost(
            c.box if c.native else grow(c.box, m_fixed), skip=lb.seg.id)
        for a, b in c.segs:
            fixed += W_FIXED * obstacles.leader_hits(a, b)
        if frame.crop is not None and not inside(c.box, frame.crop):
            fixed += W_CROP
        c.fixed = fixed
        c.soft = 0.0
        if soft is not None:
            c.soft = min(SOFT_CAP, W_LINK * soft.cost(c.box))
        c.ext = _extent(c.box, c.segs, gap)

    for lb in labels:
        for c in lb.cands:
            score(lb, c)
    return score


# ---- 3. choose: greedy + simulated annealing --------------------------------
def conflicts(ci, cj, m):
    """True when two candidates of different tags clash."""
    if box_overlap(grow(ci.box, m), cj.box) > 0:
        return True
    for a, b in ci.segs:
        if _seg_hits_box(a, b, cj.box):
            return True
    for a, b in cj.segs:
        if _seg_hits_box(a, b, ci.box):
            return True
    for a, b in ci.segs:
        for c, d in cj.segs:
            if segs_cross(a, b, c, d):
                return True
    return False


class Solver(object):
    """Keeps the current choice of every label in a grid so the change in
    cost of moving one label is cheap to evaluate."""

    def __init__(self, labels, cell, margin, seed=7):
        self.labels = labels
        self.cell = max(cell, 1e-3)
        self.m = margin
        self.grid = {}
        self.placed = [False] * len(labels)
        self.conf = [0] * len(labels)
        self.bad = set()          # labels that clash with at least one other
        self.rng = random.Random(seed)

    def _cells(self, box):
        c = self.cell
        for i in range(int(math.floor(box[0] / c)),
                       int(math.floor(box[2] / c)) + 1):
            for j in range(int(math.floor(box[1] / c)),
                           int(math.floor(box[3] / c)) + 1):
                yield (i, j)

    def _put(self, i):
        for key in self._cells(self.labels[i].cand.ext):
            self.grid.setdefault(key, set()).add(i)
        self.placed[i] = True

    def _take(self, i):
        for key in self._cells(self.labels[i].cand.ext):
            cell = self.grid.get(key)
            if cell is not None:
                cell.discard(i)
        self.placed[i] = False

    def clashes(self, i, c):
        """Placed labels (other than i) that clash with candidate c."""
        near = set()
        for key in self._cells(c.ext):
            near.update(self.grid.get(key, ()))
        near.discard(i)
        return [j for j in near
                if conflicts(c, self.labels[j].cand, self.m)]

    def own_cost(self, c):
        return c.fixed + c.soft + c.pref

    def _set_conf(self, j, val):
        self.conf[j] = val
        if val > 0:
            self.bad.add(j)
        else:
            self.bad.discard(j)

    def move(self, i, k):
        """Move placed label i to candidate k. Returns the change in total
        cost."""
        lb = self.labels[i]
        old = lb.cand
        old_cl = self.clashes(i, old)
        self._take(i)
        lb.choice = k
        new = lb.cand
        new_cl = self.clashes(i, new)
        for j in old_cl:
            self._set_conf(j, self.conf[j] - 1)
        for j in new_cl:
            self._set_conf(j, self.conf[j] + 1)
        self._set_conf(i, len(new_cl))
        self._put(i)
        return (self.own_cost(new) - self.own_cost(old) +
                W_OVERLAP * (len(new_cl) - len(old_cl)))

    def total_overlaps(self):
        return sum(self.conf) // 2

    # -- greedy start ------------------------------------------------------
    def greedy(self):
        order = sorted(
            range(len(self.labels)),
            key=lambda i: (len([c for c in self.labels[i].cands
                                if c.fixed == 0]),
                           -self.labels[i].seg.length))
        for i in order:
            lb = self.labels[i]
            best, best_k = None, 0
            for k, c in enumerate(lb.cands):
                score = self.own_cost(c)
                if best is not None and score >= best:
                    continue
                score += W_OVERLAP * len(self.clashes(i, c))
                if best is None or score < best:
                    best, best_k = score, k
            lb.choice = best_k
            new_cl = self.clashes(i, lb.cand)
            for j in new_cl:
                self._set_conf(j, self.conf[j] + 1)
            self._set_conf(i, len(new_cl))
            self._put(i)

    # -- annealing ------------------------------------------------------------
    def anneal(self, stages=30, t0=6.0, cool=0.85, cancelled=None):
        n = len(self.labels)
        if n == 0:
            return
        best = [lb.choice for lb in self.labels]
        cur = best_cost = self.score()
        temp = t0
        for stage in range(stages):
            if cancelled is not None and cancelled():
                break
            moves = max(30, 6 * n)
            for _ in range(moves):
                if self.bad and self.rng.random() < 0.9:
                    i = self.rng.choice(list(self.bad))
                else:
                    i = self.rng.randrange(n)
                lb = self.labels[i]
                if len(lb.cands) < 2:
                    continue
                if lb.rack is not None and self.rng.random() < 0.3:
                    delta, undo = self._group_move(i)
                else:
                    k_old = lb.choice
                    k = self.rng.randrange(len(lb.cands) - 1)
                    if k >= k_old:
                        k += 1
                    delta = self.move(i, k)
                    undo = [(i, k_old)]
                if delta <= 0 or self.rng.random() < math.exp(-delta / temp):
                    cur += delta
                    if cur < best_cost - 1e-9:
                        best_cost = cur
                        best = [x.choice for x in self.labels]
                else:
                    for j, k_back in reversed(undo):
                        self.move(j, k_back)
            if self.total_overlaps() == 0 and temp < 0.3:
                break
            temp *= cool
        self.restore(best)

    def _group_move(self, i):
        """Move every label of i's rack to the same stacked-column variant."""
        lb = self.labels[i]
        variants = [c.variant for c in lb.cands if c.variant is not None]
        if not variants:
            return 0.0, []
        var = self.rng.choice(variants)
        delta, undo = 0.0, []
        for j, other in enumerate(self.labels):
            if other.rack != lb.rack:
                continue
            for k, c in enumerate(other.cands):
                if c.variant == var and k != other.choice:
                    undo.append((j, other.choice))
                    delta += self.move(j, k)
                    break
        return delta, undo

    def tidy_racks(self):
        """A crowded rack reads best as ONE column. For every rack where at
        least one tag could not sit beside its pipe, try putting all
        its tags in the same stacked variant and keep the best one, as long
        as it adds no overlaps (the extra "stack" preference is forgiven)."""
        racks = {}
        for i, lb in enumerate(self.labels):
            if lb.rack is not None:
                racks.setdefault(lb.rack, []).append(i)
        for rid, members in racks.items():
            if all(self.labels[i].cand.kind == "beside" and
                   self.conf[i] == 0 for i in members):
                continue                  # fits beside: leave it alone
            variants = []
            for c in self.labels[members[0]].cands:
                if c.variant is not None and c.variant not in variants:
                    variants.append(c.variant)
            start = [self.labels[i].choice for i in members]
            base_over = self.total_overlaps()
            best = None
            for var in variants:
                delta, moved = 0.0, 0
                for i in members:
                    lb = self.labels[i]
                    for k, c in enumerate(lb.cands):
                        if c.variant == var:
                            if lb.cand.kind != "stack":
                                moved += 1
                            if k != lb.choice:
                                delta += self.move(i, k)
                            break
                ok = self.total_overlaps() <= base_over
                gain = delta - moved * (PREF_STACK + 0.5)
                if ok and gain < 0 and (best is None or gain < best[0]):
                    best = (gain, [self.labels[i].choice for i in members])
                for i, k in zip(members, start):
                    if self.labels[i].choice != k:
                        self.move(i, k)
            if best is not None:
                for i, k in zip(members, best[1]):
                    if self.labels[i].choice != k:
                        self.move(i, k)

    def score(self):
        return (sum(self.own_cost(lb.cand) for lb in self.labels) +
                W_OVERLAP * self.total_overlaps())

    def restore(self, choices):
        for i, k in enumerate(choices):
            if self.labels[i].choice != k:
                self.move(i, k)


def solve(labels, frame, opts, cancelled=None):
    gap = frame.paper(opts.gap_mm)
    solver = Solver(labels, frame.paper(15.0), 0.9 * gap)
    solver.greedy()
    if solver.total_overlaps() or any(lb.cand.kind != "beside"
                                      for lb in labels):
        solver.anneal(cancelled=cancelled)
    solver.tidy_racks()
    return solver


# ---- 3b. line up tags of parallel pipes -----------------------------------
def _center(box):
    return (0.5 * (box[0] + box[2]), 0.5 * (box[1] + box[3]))


def _slide(lb, c, delta):
    """Copy of beside candidate c moved `delta` along its pipe, or None when
    its anchor would leave the visible pipe."""
    du, dv = delta * lb.d[0], delta * lb.d[1]
    anchor = (c.anchor[0] + du, c.anchor[1] + dv)
    t = _t_of(lb.seg, _dot(anchor, lb.d), lb.d)
    if t is None:
        return None
    new = Cand(shift(c.box, du, dv), t, anchor, c.pref, c.kind)
    new.native = c.native
    return new


def align_groups(labels, reach):
    """Groups (2+) of labels beside parallel pipes whose spans overlap along
    the pipe and that are at most `reach` apart across it: e.g. the drops
    of a branch line, or a row of parallel branches."""
    idx = [i for i, lb in enumerate(labels)
           if lb.cand.kind == "beside" and not lb.cand.leader]
    parent = dict((i, i) for i in idx)

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for a in range(len(idx)):
        i = idx[a]
        li = labels[i]
        di, ni = li.d, li.n
        si = sorted((_dot(li.seg.vis[0], di), _dot(li.seg.vis[1], di)))
        pi = _dot(li.seg.vis[0], ni)
        for j in idx[a + 1:]:
            lj = labels[j]
            dj = lj.d
            if abs(di[0] * dj[1] - di[1] * dj[0]) > AXIS_TOL:
                continue
            if li.orient != lj.orient:
                continue
            sj = sorted((_dot(lj.seg.vis[0], di), _dot(lj.seg.vis[1], di)))
            if min(si[1], sj[1]) - max(si[0], sj[0]) <= 0:
                continue
            if abs(_dot(lj.seg.vis[0], ni) - pi) > reach:
                continue
            parent[root(i)] = root(j)

    groups = {}
    for i in idx:
        groups.setdefault(root(i), []).append(i)
    return [g for g in groups.values() if len(g) >= 2]


def align_rows(labels, solver, score, frame):
    """Slide the tags of each parallel group along their pipes to one common
    line. Each tag keeps its side and distance from the pipe; a tag that
    would hit something new (hard obstacle or another tag) stays put. The
    common line is the current spot of one of the tags, whichever lines up
    the most tags."""
    tol = frame.paper(0.5)
    for group in align_groups(labels, frame.paper(ALIGN_REACH_MM)):
        d = labels[group[0]].d
        start = dict((i, labels[i].choice) for i in group)
        pos = dict((i, _dot(_center(labels[i].cand.box), d)) for i in group)
        targets = []
        for i in group:
            if all(abs(pos[i] - t) > tol for t in targets):
                targets.append(pos[i])
        if len(targets) < 2:
            continue                      # already in line
        best = None
        for target in targets:
            aligned, cost = 0, 0.0
            for i in group:
                lb = labels[i]
                delta = target - pos[i]
                if abs(delta) <= tol:
                    aligned += 1
                    continue
                base = lb.cands[start[i]]
                sgn = 1.0 if _dot(lb.d, d) >= 0 else -1.0
                c = _slide(lb, base, sgn * delta)
                if c is None:
                    continue
                score(lb, c)
                if (c.fixed > base.fixed + 1e-9 or
                        c.soft > base.soft + 1e-9):
                    continue
                lb.cands.append(c)
                before = set(solver.clashes(i, lb.cand))
                solver.move(i, len(lb.cands) - 1)
                if not set(solver.clashes(i, c)) <= before:
                    solver.move(i, start[i])
                    continue
                aligned += 1
                cost += c.soft
            key = (-aligned, cost)
            if aligned >= 2 and (best is None or key < best[0]):
                best = (key, dict((i, labels[i].choice) for i in group))
            for i in group:
                if labels[i].choice != start[i]:
                    solver.move(i, start[i])
        if best is not None:
            for i, k in best[1].items():
                if labels[i].choice != k:
                    solver.move(i, k)


# ---- 4. apply --------------------------------------------------------------------
def apply_choice(doc, view, frame, lb):
    """Move the Revit tag to the chosen candidate.

    Leaders are always Attached (never Free). An attached leader ends where
    the tag was created on the pipe, so a leader tag is created again at its
    anchor point before its head is moved out."""
    c = lb.cand
    uv, pt = lb.seg.point_at(c.t)
    ref = DB.Reference(lb.seg.pipe)
    head_u = c.box[0] - lb.rel[0]
    head_v = c.box[1] - lb.rel[1]
    head = frame.to_model(pt, head_u - uv[0], head_v - uv[1])
    if c.leader:
        new, _ = _create_tag(doc, view, lb.seg, lb.tag_type_id, pt,
                             lb.orient or "Horizontal")
        try:
            doc.Delete(lb.tag.Id)
        except Exception:
            try:
                doc.Delete(new.Id)          # never leave a duplicate tag
            except Exception:
                pass
            raise
        lb.tag = tag = new
        tag.HasLeader = True
        _attach_leader(tag)
        tag.TagHeadPosition = head
        if c.elbow is not None:
            elbow = frame.to_model(pt, c.elbow[0] - uv[0],
                                   c.elbow[1] - uv[1])
            try:
                tag.SetLeaderElbow(ref, elbow)
            except Exception:
                pass
    else:
        tag = lb.tag
        tag.HasLeader = False
        tag.TagHeadPosition = head


def place_all(doc, view, frame, todo, obstacles, opts, progress=None,
              cancelled=None, soft=None, tagged_segs=()):
    """todo: [(run, tag type id, short reason or None)].
    soft: optional linked-model Obstacles.
    tagged_segs: Segments of runs that already carry their tag (a short pipe
    next to one of the same size may be skipped).
    Returns [Placed]."""
    def step(i, msg):
        if progress is not None:
            progress(i, msg)

    labels = [Label(*item) for item in todo]
    step(1, u"Creating tags")
    create_tags(doc, view, labels, opts)
    results = [Placed(lb.seg, Placed.ERROR, lb.error, None, len(lb.run))
               for lb in labels if lb.tag is None]
    labels = [lb for lb in labels if lb.tag is not None]

    step(2, u"Measuring tags")
    measure_tags(doc, view, frame, labels)

    labels, skipped = keep_lone_sizes(doc, frame, labels, opts, tagged_segs)
    results.extend(skipped)

    step(3, u"Finding spots")
    score = build_candidates(labels, frame, obstacles, opts, soft)

    step(4, u"Arranging tags")
    solver = solve(labels, frame, opts, cancelled)
    align_rows(labels, solver, score, frame)

    step(5, u"Moving tags")
    planned = []
    for idx, lb in enumerate(labels):
        res = Placed(lb.seg, Placed.OK, u"", None, len(lb.run))
        res.orient = lb.orient
        res.note = lb.error           # e.g. orientation refused
        res.kind = lb.cand.kind
        res.leader = lb.cand.leader
        res.box = lb.cand.box
        res.over_link = lb.cand.soft > 0
        res.forced = lb.forced
        try:
            apply_choice(doc, view, frame, lb)
        except Exception as ex:
            res.status = Placed.OVERLAP
            res.detail = u"could not set the leader: {}".format(_msg(ex))
        res.tag = lb.tag                  # leader tags are re-created
        if solver.conf[idx] > 0:
            res.status = Placed.OVERLAP
            res.detail = u"no clear spot - overlaps another new tag"
        elif lb.cand.fixed >= W_CROP:
            res.status = Placed.OVERLAP
            res.detail = u"no room inside the crop region"
        elif lb.cand.fixed > 0:
            res.status = Placed.OVERLAP
            res.detail = u"no clear spot - touches an existing tag or pipe"
        results.append(res)
        planned.append((lb, res))
    doc.Regenerate()

    # Revit can still shift a tag (e.g. on sloped/diagonal pipes): compare
    # the head with the planned one. (Not the box: Revit's box for a tag
    # also covers its hidden leader, see measure_tags.)
    tol = frame.paper(1.0)
    for lb, res in planned:
        if res.status != Placed.OK:
            continue
        try:
            real = frame.uv(lb.tag.TagHeadPosition)
        except Exception:
            continue
        want = (lb.cand.box[0] - lb.rel[0], lb.cand.box[1] - lb.rel[1])
        if abs(real[0] - want[0]) > tol or abs(real[1] - want[1]) > tol:
            res.status = Placed.OVERLAP
            res.detail = u"Revit moved the tag off its planned spot - check"
            continue
        if not lb.cand.leader:
            continue
        # GetLeaderEnd only works for Free leaders. Revit's box of a tag
        # covers its leader, so an attached end that landed elsewhere on the
        # pipe shows up as a box sticking out of the planned tag + leader.
        try:
            real_box = frame.box(lb.tag.get_BoundingBox(view))
        except Exception:
            real_box = None
        if real_box is None:
            continue
        if not inside(real_box, grow(lb.cand.ext, tol)):
            res.status = Placed.OVERLAP
            res.detail = u"attached leader ends off its planned spot - check"
    return results


def _msg(ex):
    msg = getattr(ex, "Message", None) or u"{}".format(ex)
    msg = msg.strip().splitlines()
    return msg[0] if msg else u"error"
