# -*- coding: utf-8 -*-
"""Spaces for "Distribute Sprinklers": where heads may go, read from the
linked architectural (and structural) models.

A space answers three questions in host-model XY (feet):
  contains(x, y)   inside the space, outside columns and shafts;
  clearance(x, y)  distance to the nearest wall, column or hole edge;
  angle            the main wall direction (radians), for the head grid.

Two sources:
  PolySpace  from a linked Room (finish faces of its boundary).
  MaskSpace  traced from linked walls and columns around a click, on a
             100 mm grid, when no room is there.

Elevations use Level.ProjectElevation. Level.Elevation follows the
"Elevation Base" setting and in this project's links sits ~240 m above the
geometry, so it must not be used for geometry.
"""
from __future__ import print_function

import math
from collections import deque

from pyrevit import DB

MM = 1.0 / 304.8
LEVEL_TOL = 1.0                 # ft: a link level matches the view level
BAND_LO = 500 * MM              # wall/column search band above the level
BAND_HI = 1500 * MM
CELL = 100 * MM                 # walls fallback grid cell
SEARCH = 60000 * MM             # walls fallback search box (side)
WALL_PAD = 5 * MM               # added to each side of a wall footprint
MIN_WALL_W = 50 * MM            # curtain walls etc.


# --------------------------------------------------------------------------
# small geometry helpers (plain tuples)
# --------------------------------------------------------------------------
def poly_area(pl):
    s = 0.0
    n = len(pl)
    for i in range(n):
        x0, y0 = pl[i]
        x1, y1 = pl[(i + 1) % n]
        s += x0 * y1 - x1 * y0
    return s / 2.0


def point_in_poly(x, y, pl):
    inside = False
    n = len(pl)
    j = n - 1
    for i in range(n):
        xi, yi = pl[i]
        xj, yj = pl[j]
        if (yi > y) != (yj > y):
            xc = xi + (y - yi) * (xj - xi) / (yj - yi)
            if x < xc:
                inside = not inside
        j = i
    return inside


def seg_dist(x, y, a, b):
    ax, ay = a
    bx, by = b
    dx = bx - ax
    dy = by - ay
    L2 = dx * dx + dy * dy
    if L2 < 1e-12:
        return math.hypot(x - ax, y - ay)
    t = ((x - ax) * dx + (y - ay) * dy) / L2
    t = max(0.0, min(1.0, t))
    return math.hypot(x - (ax + t * dx), y - (ay + t * dy))


def dominant_angle(segments):
    """Main direction (radians, 0..pi/2) of [(a, b)] weighted by length."""
    bins = {}
    for a, b in segments:
        dx = b[0] - a[0]
        dy = b[1] - a[1]
        L = math.hypot(dx, dy)
        if L < 300 * MM:
            continue
        ang = math.atan2(dy, dx) % (math.pi / 2.0)
        k = int(round(math.degrees(ang) * 2.0)) % 180   # 0.5 deg bins
        bins[k] = bins.get(k, 0.0) + L
    if not bins:
        return 0.0
    k = max(bins, key=lambda q: bins[q])
    return math.radians(k / 2.0)


def _curve_points(curve, t):
    """Host XY points along a curve, the end point excluded."""
    try:
        pts = list(curve.Tessellate())
    except Exception:
        pts = [curve.GetEndPoint(0), curve.GetEndPoint(1)]
    out = []
    for p in pts[:-1]:
        h = t.OfPoint(p)
        out.append((h.X, h.Y))
    return out


def _host_bbox_to_link_outline(t, x0, y0, z0, x1, y1, z1):
    inv = t.Inverse
    xs, ys, zs = [], [], []
    for x in (x0, x1):
        for y in (y0, y1):
            for z in (z0, z1):
                p = inv.OfPoint(DB.XYZ(x, y, z))
                xs.append(p.X)
                ys.append(p.Y)
                zs.append(p.Z)
    return DB.Outline(DB.XYZ(min(xs), min(ys), min(zs)),
                      DB.XYZ(max(xs), max(ys), max(zs)))


def _bbox_footprint(el, t):
    bb = el.get_BoundingBox(None)
    if bb is None:
        return None
    pts = []
    for x, y in ((bb.Min.X, bb.Min.Y), (bb.Max.X, bb.Min.Y),
                 (bb.Max.X, bb.Max.Y), (bb.Min.X, bb.Max.Y)):
        h = t.OfPoint(DB.XYZ(x, y, bb.Min.Z))
        pts.append((h.X, h.Y))
    return pts


def _half_width(wall):
    try:
        return max(wall.Width, MIN_WALL_W) / 2.0
    except Exception:
        return MIN_WALL_W / 2.0


def _center_shift(wall, half):
    """Signed distance from the location line to the wall centreline, along
    wall.Orientation (the exterior normal). The location line follows the
    wall's Location Line setting (finish face, core face ...), so it is not
    always the centreline."""
    loc = wall.Location
    p0 = loc.Curve.GetEndPoint(0)
    # 1) measure against the exterior side face (exact for planar faces)
    try:
        refs = DB.HostObjectUtils.GetSideFaces(wall, DB.ShellLayerType.Exterior)
        for ref in refs:
            face = wall.GetGeometryObjectFromReference(ref)
            if isinstance(face, DB.PlanarFace):
                d_ext = (face.Origin - p0).DotProduct(wall.Orientation)
                return d_ext - half
    except Exception:
        pass
    # 2) the compound structure's offset for the location line setting
    try:
        key = wall.get_Parameter(DB.BuiltInParameter.WALL_KEY_REF_PARAM).AsInteger()
        if key == 0:
            return 0.0
        cs = wall.WallType.GetCompoundStructure()
        if cs is not None:
            from System import Enum
            line = Enum.ToObject(DB.WallLocationLine, key)
            return -cs.GetOffsetForLocationLine(line)
    except Exception:
        pass
    return 0.0


def _wall_centerline(wall, t):
    """Host XY points along the wall centreline, or None."""
    loc = wall.Location
    if not isinstance(loc, DB.LocationCurve):
        return None
    half = _half_width(wall)
    c = loc.Curve
    try:
        raw = list(c.Tessellate())
    except Exception:
        raw = [c.GetEndPoint(0), c.GetEndPoint(1)]
    pts = []
    for p in raw:
        h = t.OfPoint(p)
        pts.append((h.X, h.Y))
    if len(pts) < 2:
        return None
    s = _center_shift(wall, half)
    if abs(s) < 1e-6:
        return pts
    o = t.OfVector(wall.Orientation)
    out = []
    sign = None
    for i, (x, y) in enumerate(pts):
        a = pts[max(0, i - 1)] if i == len(pts) - 1 else pts[i]
        b = pts[i] if i == len(pts) - 1 else pts[i + 1]
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / L, dx / L
        if sign is None:
            sign = 1.0 if nx * o.X + ny * o.Y >= 0 else -1.0
        out.append((x + sign * s * nx, y + sign * s * ny))
    return out


def _wall_footprints(wall, t):
    """Quads (host XY) covering a wall's thickness along its centreline.
    Openings are ignored on purpose: a door must not let the fill leak.
    Thin walls are widened to 1.5 cells, so the raster never has gaps."""
    pts = _wall_centerline(wall, t)
    if not pts:
        return []
    half = max(_half_width(wall) + WALL_PAD, 0.75 * CELL)
    quads = []
    for i in range(len(pts) - 1):
        (ax, ay), (bx, by) = pts[i], pts[i + 1]
        dx, dy = bx - ax, by - ay
        L = math.hypot(dx, dy)
        if L < 1e-6:
            continue
        ux, uy = dx / L, dy / L
        nx, ny = -uy * half, ux * half
        # stretch the ends a little so corners close
        ax2, ay2 = ax - ux * WALL_PAD, ay - uy * WALL_PAD
        bx2, by2 = bx + ux * WALL_PAD, by + uy * WALL_PAD
        quads.append([(ax2 + nx, ay2 + ny), (bx2 + nx, by2 + ny),
                      (bx2 - nx, by2 - ny), (ax2 - nx, ay2 - ny)])
    return quads


def wall_line(wall, t):
    """(a, b, half_width) of a linked wall's centreline (end to end), host
    XY."""
    pts = _wall_centerline(wall, t)
    if not pts:
        return None
    return pts[0], pts[-1], _half_width(wall)


# --------------------------------------------------------------------------
# links
# --------------------------------------------------------------------------
class Link(object):
    def __init__(self, inst, ldoc):
        self.inst = inst
        self.doc = ldoc
        self.t = inst.GetTotalTransform()
        self.name = elem_name(inst)
        try:
            self.id = inst.Id.Value
        except Exception:
            self.id = inst.Id.IntegerValue


def loaded_links(doc):
    out = []
    for inst in DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkInstance):
        try:
            ld = inst.GetLinkDocument()
        except Exception:
            ld = None
        if ld is not None:
            out.append(Link(inst, ld))
    return out


def _collect(link, cats, outline):
    flt = DB.ElementMulticategoryFilter(_cat_list(cats))
    return (DB.FilteredElementCollector(link.doc)
            .WherePasses(flt)
            .WherePasses(DB.BoundingBoxIntersectsFilter(outline))
            .WhereElementIsNotElementType()
            .ToElements())


def _cat_list(cats):
    from System.Collections.Generic import List
    lst = List[DB.BuiltInCategory]()
    for c in cats:
        lst.Add(c)
    return lst


COLUMN_CATS = [DB.BuiltInCategory.OST_Columns,
               DB.BuiltInCategory.OST_StructuralColumns]
WALL_CATS = [DB.BuiltInCategory.OST_Walls]


def columns_in_box(links, z, x0, y0, x1, y1):
    """Footprints (host XY quads) of linked columns crossing the band."""
    out = []
    for lk in links:
        ol = _host_bbox_to_link_outline(lk.t, x0, y0, z + BAND_LO,
                                        x1, y1, z + BAND_HI)
        for el in _collect(lk, COLUMN_CATS, ol):
            fp = _bbox_footprint(el, lk.t)
            if fp:
                out.append(fp)
    return out


# --------------------------------------------------------------------------
# spaces
# --------------------------------------------------------------------------
class Space(object):
    source = u""

    def __init__(self, name, number, z):
        self.name = name
        self.number = number
        self.z = z                    # host level elevation (ProjectElevation)
        self.angle = 0.0
        self.bbox = (0.0, 0.0, 0.0, 0.0)
        self.area = 0.0
        self.key = None
        self.notes = []

    @property
    def label(self):
        if self.number and self.name:
            return u"{} {}".format(self.number, self.name)
        return self.name or self.number or u"(unnamed space)"

    def contains(self, x, y):
        raise NotImplementedError

    def clearance(self, x, y):
        raise NotImplementedError


class PolySpace(Space):
    source = u"room"

    def __init__(self, name, number, z, outer, holes):
        Space.__init__(self, name, number, z)
        self.outer = outer
        self.holes = holes
        self.edges = []
        for pl in [outer] + holes:
            n = len(pl)
            for i in range(n):
                self.edges.append((pl[i], pl[(i + 1) % n]))
        xs = [p[0] for p in outer]
        ys = [p[1] for p in outer]
        self.bbox = (min(xs), min(ys), max(xs), max(ys))
        self.area = abs(poly_area(outer)) - sum(abs(poly_area(h)) for h in holes)
        self.angle = dominant_angle(self.edges[:len(outer)])

    def add_holes(self, quads):
        for q in quads:
            self.holes.append(q)
            for i in range(len(q)):
                self.edges.append((q[i], q[(i + 1) % len(q)]))

    def contains(self, x, y):
        if not point_in_poly(x, y, self.outer):
            return False
        for h in self.holes:
            if point_in_poly(x, y, h):
                return False
        return True

    def clearance(self, x, y):
        best = 1e9
        for a, b in self.edges:
            d = seg_dist(x, y, a, b)
            if d < best:
                best = d
        return best


class MaskSpace(Space):
    source = u"walls"

    def __init__(self, name, z, x0, y0, nx, ny, region, dist, angle):
        Space.__init__(self, name, u"", z)
        self.x0 = x0
        self.y0 = y0
        self.nx = nx
        self.ny = ny
        self.region = region          # bytearray, 1 = inside
        self.dist = dist              # list of float (ft) to nearest outside
        self.angle = angle
        cells = [i for i in range(nx * ny) if region[i]]
        ix = [i % nx for i in cells]
        iy = [i // nx for i in cells]
        self.bbox = (x0 + min(ix) * CELL, y0 + min(iy) * CELL,
                     x0 + (max(ix) + 1) * CELL, y0 + (max(iy) + 1) * CELL)
        self.area = len(cells) * CELL * CELL

    def _idx(self, x, y):
        i = int(math.floor((x - self.x0) / CELL))
        j = int(math.floor((y - self.y0) / CELL))
        if i < 0 or j < 0 or i >= self.nx or j >= self.ny:
            return -1
        return j * self.nx + i

    def contains(self, x, y):
        k = self._idx(x, y)
        return k >= 0 and self.region[k] == 1

    def clearance(self, x, y):
        k = self._idx(x, y)
        if k < 0 or not self.region[k]:
            return 0.0
        return self.dist[k]


# --------------------------------------------------------------------------
# rooms
# --------------------------------------------------------------------------
class RoomRef(object):
    def __init__(self, link, room, z):
        self.link = link
        self.room = room
        self.z = z


def rooms_on_level(links, z):
    out = []
    seen = set()
    for lk in links:
        rooms = (DB.FilteredElementCollector(lk.doc)
                 .OfCategory(DB.BuiltInCategory.OST_Rooms)
                 .WhereElementIsNotElementType())
        found = []
        for r in rooms:
            try:
                if r.Area <= 0 or r.Level is None:
                    continue
                rz = lk.t.OfPoint(DB.XYZ(0, 0, r.Level.ProjectElevation)).Z
                if abs(rz - z) > LEVEL_TOL:
                    continue
                p = lk.t.OfPoint(r.Location.Point)
            except Exception:
                continue
            found.append((r, rz, p))
        # renovation links: keep the rooms of the link's last phase, unless
        # that leaves none
        last = _last_phase_id(lk.doc)
        if last is not None:
            cur = [f for f in found if _room_phase_id(f[0]) == last]
            if cur:
                found = cur
        for r, rz, p in found:
            # the two architectural links overlap: keep one copy of a room
            key = (r.Number, room_name(r), round(r.Area, 0),
                   round(p.X, 0), round(p.Y, 0))
            if key in seen:
                continue
            seen.add(key)
            out.append(RoomRef(lk, r, rz))
    return out


def elem_name(el):
    """Element name that works in every IronPython build: `el.Name` is
    hidden on Room/FamilySymbol, and `DB.Element.Name` is a plain descriptor
    (no GetValue) in pyRevit's engine."""
    for bip in (DB.BuiltInParameter.SYMBOL_NAME_PARAM,
                DB.BuiltInParameter.ALL_MODEL_TYPE_NAME):
        try:
            p = el.get_Parameter(bip)
            if p is not None and p.HasValue and p.AsString():
                return p.AsString()
        except Exception:
            pass
    try:
        return el.Name
    except Exception:
        pass
    try:
        return DB.Element.Name.__get__(el)
    except Exception:
        pass
    try:
        return DB.Element.Name.GetValue(el)
    except Exception:
        return u""


def room_name(r):
    """The room's name alone (Element.Name is "<name> <number>"), from the
    ROOM_NAME parameter."""
    try:
        p = r.get_Parameter(DB.BuiltInParameter.ROOM_NAME)
        if p is not None and p.HasValue:
            return p.AsString() or u""
    except Exception:
        pass
    return elem_name(r)


def _last_phase_id(ldoc):
    try:
        phases = ldoc.Phases
        if phases.Size:
            return _eid(phases.get_Item(phases.Size - 1).Id)
    except Exception:
        pass
    return None


def _room_phase_id(r):
    try:
        return _eid(r.get_Parameter(DB.BuiltInParameter.ROOM_PHASE).AsElementId())
    except Exception:
        return None


def room_at(rooms, x, y):
    for rr in rooms:
        lp = rr.link.t.Inverse.OfPoint(DB.XYZ(x, y, rr.z + 1.0))
        try:
            if rr.room.IsPointInRoom(lp):
                return rr
        except Exception:
            continue
    return None


def rooms_in_box(rooms, x0, y0, x1, y1):
    out = []
    for rr in rooms:
        p = rr.link.t.OfPoint(rr.room.Location.Point)
        if x0 <= p.X <= x1 and y0 <= p.Y <= y1:
            out.append(rr)
    return out


def space_from_room(rr, links):
    opts = DB.SpatialElementBoundaryOptions()
    opts.SpatialElementBoundaryLocation = DB.SpatialElementBoundaryLocation.Finish
    loops = rr.room.GetBoundarySegments(opts)
    polys = []
    for loop in loops:
        pts = []
        for seg in loop:
            pts.extend(_curve_points(seg.GetCurve(), rr.link.t))
        if len(pts) >= 3:
            polys.append(pts)
    if not polys:
        return None
    polys.sort(key=lambda pl: -abs(poly_area(pl)))
    sp = PolySpace(room_name(rr.room), rr.room.Number, rr.z, polys[0], polys[1:])
    sp.key = (rr.link.id, _eid(rr.room.Id))
    x0, y0, x1, y1 = sp.bbox
    cols = columns_in_box(links, rr.z, x0, y0, x1, y1)
    inside = [q for q in cols if _quad_touches(sp, q)]
    sp.add_holes(inside)
    if inside:
        sp.notes.append(u"{} column(s) inside".format(len(inside)))
    return sp


def _quad_touches(sp, q):
    cx = sum(p[0] for p in q) / len(q)
    cy = sum(p[1] for p in q) / len(q)
    if point_in_poly(cx, cy, sp.outer):
        return True
    return any(point_in_poly(p[0], p[1], sp.outer) for p in q)


def _eid(eid):
    try:
        return eid.Value
    except Exception:
        return eid.IntegerValue


# --------------------------------------------------------------------------
# walls fallback
# --------------------------------------------------------------------------
def _raster(quads, x0, y0, nx, ny, blocked):
    for q in quads:
        xs = [p[0] for p in q]
        ys = [p[1] for p in q]
        i0 = max(0, int(math.floor((min(xs) - x0) / CELL)))
        i1 = min(nx - 1, int(math.floor((max(xs) - x0) / CELL)))
        j0 = max(0, int(math.floor((min(ys) - y0) / CELL)))
        j1 = min(ny - 1, int(math.floor((max(ys) - y0) / CELL)))
        if i0 > i1 or j0 > j1:
            continue
        for j in range(j0, j1 + 1):
            cy = y0 + (j + 0.5) * CELL
            row = j * nx
            for i in range(i0, i1 + 1):
                if blocked[row + i]:
                    continue
                cx = x0 + (i + 0.5) * CELL
                if point_in_poly(cx, cy, q):
                    blocked[row + i] = 1


def _distance(region, nx, ny):
    """Chamfer (3-4) distance in ft from each inside cell to the outside."""
    big = 10 ** 9
    d = [0 if not region[k] else big for k in range(nx * ny)]
    for j in range(ny):
        for i in range(nx):
            k = j * nx + i
            if not d[k]:
                continue
            v = d[k]
            if i > 0:
                v = min(v, d[k - 1] + 3)
            else:
                v = min(v, 3)
            if j > 0:
                v = min(v, d[k - nx] + 3)
                if i > 0:
                    v = min(v, d[k - nx - 1] + 4)
                if i < nx - 1:
                    v = min(v, d[k - nx + 1] + 4)
            else:
                v = min(v, 3)
            d[k] = v
    for j in range(ny - 1, -1, -1):
        for i in range(nx - 1, -1, -1):
            k = j * nx + i
            if not d[k]:
                continue
            v = d[k]
            if i < nx - 1:
                v = min(v, d[k + 1] + 3)
            else:
                v = min(v, 3)
            if j < ny - 1:
                v = min(v, d[k + nx] + 3)
                if i < nx - 1:
                    v = min(v, d[k + nx + 1] + 4)
                if i > 0:
                    v = min(v, d[k + nx - 1] + 4)
            else:
                v = min(v, 3)
            d[k] = v
    # 3 units = one cell; measure from the cell centre to the cell edge
    return [(v / 3.0 - 0.5) * CELL if v else 0.0 for v in d]


def space_from_polygon(pts, z, links, n, holes=None, name=None):
    """A space the user traced (host XY corners). Linked columns inside it
    become holes, plus the given `holes` (inner loops). Returns (PolySpace,
    None) or (None, reason)."""
    pl = []
    for p in pts:
        q = (p[0], p[1])
        if not pl or math.hypot(q[0] - pl[-1][0], q[1] - pl[-1][1]) > 1e-4:
            pl.append(q)
    if len(pl) >= 2 and math.hypot(pl[0][0] - pl[-1][0], pl[0][1] - pl[-1][1]) < 1e-4:
        pl.pop()
    if len(pl) < 3 or abs(poly_area(pl)) < 0.1:
        return None, u"traced outline has no area"
    if _self_intersects(pl):
        return None, u"traced outline crosses itself"
    sp = PolySpace(name or u"Traced {}".format(n), u"", z, pl, [])
    sp.source = u"traced"
    sp.key = (u"trace", n)
    if holes:
        sp.add_holes([list(h) for h in holes])
        sp.area -= sum(abs(poly_area(h)) for h in holes)
        sp.notes.append(u"{} hole(s) from inner loops".format(len(holes)))
    x0, y0, x1, y1 = sp.bbox
    cols = [q for q in columns_in_box(links, z, x0, y0, x1, y1) if _quad_touches(sp, q)]
    sp.add_holes(cols)
    if cols:
        sp.notes.append(u"{} column(s) inside".format(len(cols)))
    return sp, None


LOOP_TOL = 5 * MM        # line ends this close count as joined


def chain_loops(curves):
    """Closed loops from loose drawn curves.
    curves: [[(x, y), ...]] each curve's points in order (start ... end).
    Returns (loops, open_count): loops are [(x, y), ...] corner lists
    (closing point not repeated); open_count = curves that close no loop."""
    left = [list(c) for c in curves if len(c) >= 2]
    loops = []
    opened = 0

    def near(p, q):
        return math.hypot(p[0] - q[0], p[1] - q[1]) <= LOOP_TOL

    while left:
        chain = left.pop(0)
        start = chain[0]
        closed = near(chain[-1], start) and len(chain) > 2
        grew = True
        while not closed and grew:
            grew = False
            end = chain[-1]
            for i, c in enumerate(left):
                if near(c[0], end):
                    seg = c
                elif near(c[-1], end):
                    seg = list(reversed(c))
                else:
                    continue
                chain.extend(seg[1:])
                left.pop(i)
                grew = True
                break
            closed = near(chain[-1], start) and len(chain) > 2
        if closed:
            loops.append(chain[:-1])
        else:
            opened += 1
    return loops, opened


def nest_loops(loops):
    """[(outer, [holes])]: a loop inside another becomes a hole of the
    smallest loop around it; a loop inside a hole is an outer again."""
    order = sorted(range(len(loops)), key=lambda i: abs(poly_area(loops[i])))
    parent = {}
    for k, i in enumerate(order):
        px, py = loops[i][0]
        for j in order[k + 1:]:
            if point_in_poly(px, py, loops[j]):
                parent[i] = j
                break

    def depth(i):
        d = 0
        while i in parent:
            i = parent[i]
            d += 1
        return d
    out = []
    for i in range(len(loops)):
        if depth(i) % 2 == 0:
            holes = [loops[j] for j in range(len(loops))
                     if parent.get(j) == i]
            out.append((loops[i], holes))
    return out


def _self_intersects(pl):
    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    n = len(pl)
    for i in range(n):
        a, b = pl[i], pl[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue          # neighbours share a corner
            c, d = pl[j], pl[(j + 1) % n]
            d1, d2 = cross(c, d, a), cross(c, d, b)
            d3, d4 = cross(a, b, c), cross(a, b, d)
            if ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0)) \
                    and abs(d1) > 1e-9 and abs(d2) > 1e-9:
                return True
    return False


def space_from_walls(links, x, y, z, walls=None):
    """Trace the space around (x, y) from linked walls and columns.
    walls: [(Wall, Link)] to use only the walls the user picked; None for
    every linked wall near the click. Returns (MaskSpace, None) or
    (None, reason)."""
    half = SEARCH / 2.0
    x0, y0 = x - half, y - half
    nx = ny = int(math.ceil(SEARCH / CELL))
    blocked = bytearray(nx * ny)
    quads = []
    lines = []
    for lk in links:
        ol = _host_bbox_to_link_outline(lk.t, x0, y0, z + BAND_LO,
                                        x0 + SEARCH, y0 + SEARCH, z + BAND_HI)
        if walls is None:
            pairs = [(w, lk) for w in _collect(lk, WALL_CATS, ol)]
        else:
            pairs = [(w, l) for w, l in walls if l.id == lk.id]
        for w, l in pairs:
            if not isinstance(w, DB.Wall):
                continue
            fq = _wall_footprints(w, l.t)
            quads.extend(fq)
            wl = wall_line(w, l.t)
            if wl:
                lines.append((wl[0], wl[1]))
        for el in _collect(lk, COLUMN_CATS, ol):
            fp = _bbox_footprint(el, lk.t)
            if fp:
                quads.append(fp)
    if not quads:
        return None, u"no linked walls around the click"
    _raster(quads, x0, y0, nx, ny, blocked)
    si = int((x - x0) / CELL)
    sj = int((y - y0) / CELL)
    start = sj * nx + si
    if blocked[start]:
        return None, u"the click is on a wall or column"
    region = bytearray(nx * ny)
    region[start] = 1
    q = deque([start])
    while q:
        k = q.popleft()
        i = k % nx
        j = k // nx
        if i == 0 or j == 0 or i == nx - 1 or j == ny - 1:
            if walls is not None:
                return None, (u"the picked walls don't close the space around "
                              u"the click (pick every wall around it)")
            return None, u"space not closed (no room, and the walls around the click leave a gap)"
        for n in (k - 1, k + 1, k - nx, k + nx):
            if not region[n] and not blocked[n]:
                region[n] = 1
                q.append(n)
    # crop to the filled cells + 1 cell, so the distance pass stays small
    cells = [k for k in range(nx * ny) if region[k]]
    i_lo = max(0, min(k % nx for k in cells) - 1)
    i_hi = min(nx - 1, max(k % nx for k in cells) + 1)
    j_lo = max(0, min(k // nx for k in cells) - 1)
    j_hi = min(ny - 1, max(k // nx for k in cells) + 1)
    cnx = i_hi - i_lo + 1
    cny = j_hi - j_lo + 1
    crop = bytearray(cnx * cny)
    for k in cells:
        crop[(k // nx - j_lo) * cnx + (k % nx - i_lo)] = 1
    cx0 = x0 + i_lo * CELL
    cy0 = y0 + j_lo * CELL
    dist = _distance(crop, cnx, cny)
    bx0, by0 = cx0 - 500 * MM, cy0 - 500 * MM
    bx1, by1 = cx0 + cnx * CELL + 500 * MM, cy0 + cny * CELL + 500 * MM

    def _near(p):
        return bx0 <= p[0] <= bx1 and by0 <= p[1] <= by1
    near = [(a, b) for a, b in lines if _near(a) or _near(b)]
    sp = MaskSpace(u"(picked walls)" if walls is not None else u"(walls)",
                   z, cx0, cy0, cnx, cny, crop, dist, dominant_angle(near))
    sp.key = (u"walls", round(sp.bbox[0], 1), round(sp.bbox[1], 1),
              round(sp.bbox[2], 1), round(sp.bbox[3], 1))
    return sp, None
