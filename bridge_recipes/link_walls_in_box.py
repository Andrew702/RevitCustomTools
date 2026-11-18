# Recipe link_walls_in_box (read): walls (host and loaded links) whose bounding box overlaps a box,
# with their location line in host coordinates. Use it to find the real faces around a space.
# Params: x0, y0, z0, x1, y1, z1 (host model feet); include_host (default true).
# One ROW per wall: model, id, type, width, base level, start and end of the location line (ft).


def _scan(d, t, model, lo, hi, state):
    inv = t.Inverse
    corners = []
    for x in (lo.X, hi.X):
        for y in (lo.Y, hi.Y):
            for z in (lo.Z, hi.Z):
                corners.append(inv.OfPoint(XYZ(x, y, z)))
    mn = XYZ(min([c.X for c in corners]), min([c.Y for c in corners]), min([c.Z for c in corners]))
    mx = XYZ(max([c.X for c in corners]), max([c.Y for c in corners]), max([c.Z for c in corners]))
    flt = BoundingBoxIntersectsFilter(Outline(mn, mx))
    for w in FilteredElementCollector(d).OfCategory(BuiltInCategory.OST_Walls).WhereElementIsNotElementType().WherePasses(flt):
        try:
            c = w.Location.Curve
        except Exception:
            continue
        a = t.OfPoint(c.GetEndPoint(0))
        b = t.OfPoint(c.GetEndPoint(1))
        lvl = d.GetElement(w.LevelId)
        state["n"] += 1
        row([("model", model), ("id", eid(w)), ("type", ename(w.WallType)),
             ("width_ft", round(w.Width, 3)), ("level", lvl.Name if lvl else ""),
             ("start_ft", "(%.3f,%.3f)" % (a.X, a.Y)), ("end_ft", "(%.3f,%.3f)" % (b.X, b.Y)),
             ("curve", c.GetType().Name)])


def main():
    doc_meta()
    p = load_params()
    lo = XYZ(min(p["x0"], p["x1"]), min(p["y0"], p["y1"]), min(p["z0"], p["z1"]))
    hi = XYZ(max(p["x0"], p["x1"]), max(p["y0"], p["y1"]), max(p["z0"], p["z1"]))
    state = {"n": 0}
    if p.get("include_host", True):
        _scan(doc, Transform.Identity, "host", lo, hi, state)
    for li in FilteredElementCollector(doc).OfClass(RevitLinkInstance):
        ld = li.GetLinkDocument()
        if ld is None:
            info("LINK_NOT_LOADED", li.Name)
            continue
        _scan(ld, li.GetTotalTransform(), li.Name, lo, hi, state)
    summary("%d wall(s) overlap the box" % state["n"])


__output__ = run_main(main)
