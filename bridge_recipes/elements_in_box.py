# Recipe elements_in_box (read): elements whose bounding box overlaps a box, in the host model
# and (optionally) every loaded link. Coordinates are host model feet; links are transformed.
# Params: x0, y0, z0, x1, y1, z1 (ft); categories (comma-separated OST_ names or aliases such as
#         ducts, pipes, beams, floors, ceilings); include_links (default true); include_host (default true);
#         max_rows (default 200).
# One ROW per element: model, category, id, name, z range and x/y extent in host coordinates.


def _host_box(e, t):
    bb = e.get_BoundingBox(None)
    if bb is None:
        return None
    xs = []
    ys = []
    zs = []
    for x in (bb.Min.X, bb.Max.X):
        for y in (bb.Min.Y, bb.Max.Y):
            for z in (bb.Min.Z, bb.Max.Z):
                q = t.OfPoint(XYZ(x, y, z))
                xs.append(q.X)
                ys.append(q.Y)
                zs.append(q.Z)
    return min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)


def _scan(d, t, model, lo, hi, bics, cap, state):
    inv = t.Inverse
    corners = []
    for x in (lo.X, hi.X):
        for y in (lo.Y, hi.Y):
            for z in (lo.Z, hi.Z):
                corners.append(inv.OfPoint(XYZ(x, y, z)))
    mn = XYZ(min([c.X for c in corners]), min([c.Y for c in corners]), min([c.Z for c in corners]))
    mx = XYZ(max([c.X for c in corners]), max([c.Y for c in corners]), max([c.Z for c in corners]))
    flt = BoundingBoxIntersectsFilter(Outline(mn, mx))
    for b in bics:
        for e in FilteredElementCollector(d).OfCategory(b).WhereElementIsNotElementType().WherePasses(flt):
            box = _host_box(e, t)
            if box is None:
                continue
            state["n"] += 1
            if state["n"] > cap:
                continue
            row([("model", model), ("category", cat_name(e)), ("id", eid(e)), ("name", ename(e)),
                 ("z_ft", "%.2f-%.2f" % (box[4], box[5])),
                 ("x_ft", "%.2f-%.2f" % (box[0], box[1])),
                 ("y_ft", "%.2f-%.2f" % (box[2], box[3]))])


def main():
    doc_meta()
    p = load_params()
    lo = XYZ(min(p["x0"], p["x1"]), min(p["y0"], p["y1"]), min(p["z0"], p["z1"]))
    hi = XYZ(max(p["x0"], p["x1"]), max(p["y0"], p["y1"]), max(p["z0"], p["z1"]))
    names = [s for s in str(p.get("categories", "")).replace(" ", "").split(",") if s]
    if not names:
        error("invalid_input", "categories: give at least one, for example OST_DuctCurves,beams")
        return
    bics, bad = parse_categories(names)
    if bics is None:
        error("invalid_input", "unknown category '%s' (use OST_ names)" % bad)
        return
    cap = int(p.get("max_rows", 200))
    state = {"n": 0}
    if p.get("include_host", True):
        _scan(doc, Transform.Identity, "host", lo, hi, bics, cap, state)
    if p.get("include_links", True):
        for li in FilteredElementCollector(doc).OfClass(RevitLinkInstance):
            ld = li.GetLinkDocument()
            if ld is None:
                info("LINK_NOT_LOADED", li.Name)
                continue
            _scan(ld, li.GetTotalTransform(), li.Name, lo, hi, bics, cap, state)
    if state["n"] > cap:
        info("LIST_CUT", "%d more element(s) not listed (raise max_rows or shrink the box)" % (state["n"] - cap))
    summary("%d element(s) overlap the box" % state["n"])


__output__ = run_main(main)
