# Recipe rooms_at_point (read): rooms (host model and loaded links) that contain a point.
# Params: x, y, z (host model feet); level (optional exact level name: only rooms on it);
#         max_level_gap_ft (default 40: skip rooms whose level is further from z); boundary (default true).
# A room is tested at its own level ProjectElevation + 1 ft (Level.Elevation follows the
# Elevation Base setting and can be far off the geometry in links), at the point's x/y, so a point near the
# ceiling (a pipe) still finds the room below it.
# One ROW per room (with its XY extents, height limits and which loop is the outer one); with
# boundary true, the loops in order as INFO lines of CHUNK points each (host coordinates).
# Optional room_id: only that room (its id in its own document).
# segments true: list each boundary segment as start->end (4 per line) instead of points.


CHUNK = 8   # boundary points per INFO line (long lines get cut by the bridge)


def _area(pl):
    s = 0.0
    for i in range(len(pl)):
        x0, y0 = pl[i]
        x1, y1 = pl[(i + 1) % len(pl)]
        s += x0 * y1 - x1 * y0
    return s / 2.0


def _rooms(d):
    return FilteredElementCollector(d).OfCategory(BuiltInCategory.OST_Rooms).WhereElementIsNotElementType()


def _check(d, t, model, pt, lvl_name, gap, boundary, out, only_id=0, segments=False):
    inv = t.Inverse
    lp = inv.OfPoint(pt)
    for r in _rooms(d):
        try:
            if r.Area <= 0 or r.Level is None:
                continue
            if only_id and eid(r) != only_id:
                continue
            if lvl_name and r.Level.Name != lvl_name:
                continue
            if abs(r.Level.ProjectElevation - lp.Z) > gap:
                continue
            if not r.IsPointInRoom(XYZ(lp.X, lp.Y, r.Level.ProjectElevation + 1.0)):
                continue
        except Exception:
            continue
        out.append(1)
        try:
            loops = r.GetBoundarySegments(SpatialElementBoundaryOptions())
        except Exception:
            loops = []
        # every loop as an ordered list of host XY points (start of each segment)
        polys = []
        for loop in loops:
            pts = []
            for s in loop:
                a = t.OfPoint(s.GetCurve().GetEndPoint(0))
                pts.append((a.X, a.Y))
            polys.append(pts)
        allp = [q for pl in polys for q in pl]
        bx = (min(q[0] for q in allp), min(q[1] for q in allp),
              max(q[0] for q in allp), max(q[1] for q in allp)) if allp else (0, 0, 0, 0)
        outer = -1
        best = -1.0
        for i, pl in enumerate(polys):
            ar = abs(_area(pl))
            if ar > best:
                best, outer = ar, i
        row([("model", model), ("room_id", eid(r)), ("number", r.Number), ("name", ename(r)),
             ("level", r.Level.Name), ("area_sqft", round(r.Area, 2)),
             ("unbounded_height_ft", round(r.UnboundedHeight, 2)),
             ("base_offset_ft", round(r.BaseOffset, 3)),
             ("limit_offset_ft", round(r.LimitOffset, 3)),
             ("upper_level", ename(r.UpperLimit) if r.UpperLimit is not None else ""),
             ("loops", len(polys)), ("outer_loop", outer),
             ("min_x", round(bx[0], 3)), ("min_y", round(bx[1], 3)),
             ("max_x", round(bx[2], 3)), ("max_y", round(bx[3], 3))])
        if not boundary:
            continue
        if segments:
            for li, loop in enumerate(loops):
                segs = []
                for s in loop:
                    c = s.GetCurve()
                    a = t.OfPoint(c.GetEndPoint(0))
                    b = t.OfPoint(c.GetEndPoint(1))
                    kind = "arc" if not isinstance(c, Line) else "line"
                    segs.append("%s(%.3f,%.3f)->(%.3f,%.3f)" % (
                        "" if kind == "line" else "ARC ", a.X, a.Y, b.X, b.Y))
                for pi in range(0, len(segs), 4):
                    info("SEGMENTS", "room %d loop %d segs %d-%d of %d: %s" % (
                        eid(r), li, pi, min(pi + 4, len(segs)) - 1, len(segs),
                        " | ".join(segs[pi:pi + 4])))
            continue
        for li, pl in enumerate(polys):
            kind = "outer" if li == outer else "inner"
            n = len(pl)
            parts = max(1, (n + CHUNK - 1) // CHUNK)
            for pi in range(parts):
                seg = pl[pi * CHUNK:(pi + 1) * CHUNK]
                txt = " ".join("(%.3f,%.3f)" % q for q in seg)
                info("BOUNDARY", "room %d loop %d %s n=%d part %d/%d from #%d: %s" % (
                    eid(r), li, kind, n, pi + 1, parts, pi * CHUNK, txt))


def main():
    doc_meta()
    p = load_params()
    pt = XYZ(float(p.get("x")), float(p.get("y")), float(p.get("z")))
    lvl = str(p.get("level", "") or "")
    gap = float(p.get("max_level_gap_ft", 40))
    boundary = bool(p.get("boundary", True))
    only_id = int(p.get("room_id", 0) or 0)
    segments = bool(p.get("segments", False))
    out = []
    _check(doc, Transform.Identity, "host", pt, lvl, gap, boundary, out, only_id, segments)
    for li in FilteredElementCollector(doc).OfClass(RevitLinkInstance):
        ld = li.GetLinkDocument()
        if ld is None:
            info("LINK_NOT_LOADED", li.Name)
            continue
        _check(ld, li.GetTotalTransform(), li.Name, pt, lvl, gap, boundary, out, only_id, segments)
    summary("%d room(s) contain (%.2f, %.2f, %.2f)" % (len(out), pt.X, pt.Y, pt.Z))


__output__ = run_main(main)
