# -*- coding: utf-8 -*-
"""Core logic for the "Smart Tag" button: tag pipes in the active view with
the tag type chosen for their system, one tag per run, and place each tag
where it does not overlap other tags, text or pipes.

Everything is solved in 2D "view coordinates":
    U = distance along view.RightDirection, V = along view.UpDirection
so the same code works in plans, sections and elevations.

No UI here (see smarttag_ui.py). Python 2/3 compatible syntax.
"""
from __future__ import print_function

import math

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

# Where along the visible part of a segment a tag may go (0..1), best first.
ALONG = (0.5, 0.35, 0.65, 0.2, 0.8)
# Extra distance from the pipe (in tag heights) for leader candidates.
LEADER_STEPS = (1.5, 3.0)


class Options(object):
    def __init__(self):
        self.min_length_mm = 300.0   # shortest visible segment to tag (model)
        self.gap_mm = 1.5            # clear space around a tag (paper mm)
        self.per_segment = False     # True = tag every segment, not per run
        self.leaders = True          # allow leader positions further away
        self.follow_pipe = True      # rotate tags with the pipe direction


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

    def box(self, bb):
        """BoundingBoxXYZ -> (u0, v0, u1, v1) in view coordinates."""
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

    def cost(self, box):
        """0 when the box is clear; otherwise grows with the overlap."""
        seen = set()
        total = 0.0
        area = max((box[2] - box[0]) * (box[3] - box[1]), 1e-9)
        for key in self._cells(box):
            for idx in self.grid.get(key, ()):
                if idx in seen:
                    continue
                seen.add(idx)
                it = self.items[idx]
                if it[0] == "box":
                    ov = box_overlap(box, it[1])
                    if ov > 0:
                        total += 1.0 + ov / area
                else:
                    d = seg_box_dist(it[1], it[2], box)
                    if d < it[3]:
                        total += 1.0 + (it[3] - d) / max(it[3], 1e-9)
        return total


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
        self.box = None


def _create_tag(doc, view, seg, tag_type_id, head, follow_pipe):
    ref = DB.Reference(seg.pipe)
    orient = (DB.TagOrientation.AnyModelDirection if follow_pipe
              else DB.TagOrientation.Horizontal)
    try:
        return DB.IndependentTag.Create(doc, tag_type_id, view.Id, ref,
                                        False, orient, head)
    except Exception:
        if not follow_pipe:
            raise
        return DB.IndependentTag.Create(doc, tag_type_id, view.Id, ref,
                                        False, DB.TagOrientation.Horizontal,
                                        head)


def _candidates(seg, rel, frame, opts):
    """Yield (t, du, dv, leader) offsets of the tag box centre from the pipe
    point at fraction t, best first. rel = tag box relative to its head."""
    w = rel[2] - rel[0]
    h = rel[3] - rel[1]
    d = seg.direction()
    n = (-d[1], d[0])                      # pipe normal in the view
    if n[1] < 0 or (abs(n[1]) < 1e-9 and n[0] < 0):
        n = (-n[0], -n[1])                 # "above" first
    gap = frame.paper(opts.gap_mm)
    # half extent of the tag box measured along the normal
    half_n = 0.5 * (abs(n[0]) * w + abs(n[1]) * h)
    base = seg.half + gap + half_n
    for t in ALONG:
        for side in (1, -1):
            yield t, side * n[0] * base, side * n[1] * base, False
    if opts.leaders:
        tag_h = min(w, h)
        for step in LEADER_STEPS:
            off = base + step * tag_h + gap
            for t in ALONG[:3]:
                for side in (1, -1):
                    yield t, side * n[0] * off, side * n[1] * off, True


def _set_leader(tag, seg, end_point):
    tag.HasLeader = True
    try:
        tag.LeaderEndCondition = DB.LeaderEndCondition.Free
        tag.SetLeaderEnd(DB.Reference(seg.pipe), end_point)
    except Exception:
        try:
            tag.LeaderEndCondition = DB.LeaderEndCondition.Attached
        except Exception:
            pass


def place_run(doc, view, frame, run, tag_type_id, obstacles, opts):
    """Tag one run. Returns a Placed."""
    seg = run[0]
    start_uv, start_pt = seg.point_at(0.5)
    tag = _create_tag(doc, view, seg, tag_type_id, start_pt,
                      opts.follow_pipe)
    doc.Regenerate()
    head_uv = frame.uv(tag.TagHeadPosition)
    box = frame.box(tag.get_BoundingBox(view))
    if box is None:
        res = Placed(seg, Placed.OK, u"tag has no size in this view", tag,
                     len(run))
        return res
    rel = shift(box, -head_uv[0], -head_uv[1])
    rel_cx = 0.5 * (rel[0] + rel[2])
    rel_cy = 0.5 * (rel[1] + rel[3])
    margin = frame.paper(opts.gap_mm) * 0.5

    best = None
    for t, du, dv, leader in _candidates(seg, rel, frame, opts):
        uv, pt = seg.point_at(t)
        cx, cy = uv[0] + du, uv[1] + dv
        cand = shift(rel, cx - rel_cx, cy - rel_cy)
        c = obstacles.cost(grow(cand, margin))
        if frame.crop is not None and not inside(cand, frame.crop):
            c += HUGE
        if best is None or c < best[0]:
            best = (c, t, du, dv, leader, cand, pt, uv)
        if c == 0:
            break

    c, t, du, dv, leader, cand, pt, uv = best
    if leader:
        _set_leader(tag, seg, pt)
    head_u = cand[0] - rel[0]
    head_v = cand[1] - rel[1]
    tag.TagHeadPosition = frame.to_model(pt, head_u - uv[0], head_v - uv[1])

    status = Placed.OK if c == 0 else Placed.OVERLAP
    detail = u""
    if c >= HUGE:
        detail = u"no room inside the crop region"
    elif c > 0:
        detail = u"no clear spot found - placed where it overlaps least"
    res = Placed(seg, status, detail, tag, len(run))
    res.leader = leader
    res.box = cand
    obstacles.add_box(cand, tag.Id)
    return res


def final_overlaps(view, frame, placed, other_boxes):
    """Re-measure the new tags after the last regenerate. Returns the set of
    tag id ints that still touch another tag or text note."""
    boxes = []
    for p in placed:
        if p.tag is None:
            continue
        b = frame.box(p.tag.get_BoundingBox(view))
        if b is not None:
            boxes.append((eid_int(p.tag.Id), b))
    bad = set()
    for i in range(len(boxes)):
        ia, ba = boxes[i]
        for j in range(i + 1, len(boxes)):
            ib, bb = boxes[j]
            if box_overlap(ba, bb) > 0:
                bad.add(ia)
                bad.add(ib)
        for ob in other_boxes:
            if box_overlap(ba, ob) > 0:
                bad.add(ia)
    return bad
