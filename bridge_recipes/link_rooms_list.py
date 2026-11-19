# Recipe link_rooms_list (read): every Room in the host model and loaded links whose level sits
# at a host elevation, with placement state, area, phase, location and point-in-room tests.
# Params: level_z (host feet), tol_ft (default 2), max_rows (default 300).
# One INFO line per link with its transform (origin, BasisX) and phases.
# One ROW per room: area, unbounded height, phase, location (host xy), boundary loop count
# (Finish), and IsPointInRoom at the location point (at its own z and at level + 1 ft).
# Elevations use Level.ProjectElevation: Level.Elevation follows the Elevation Base setting.


def _phase_name(r):
    try:
        p = r.get_Parameter(BuiltInParameter.ROOM_PHASE)
        if p is not None and p.HasValue:
            return p.AsValueString() or ""
    except Exception:
        pass
    return ""


def _scan(d, t, model, level_z, tol, out, max_rows):
    try:
        names = [ph.Name for ph in d.Phases]
    except Exception:
        names = []
    o = t.Origin
    bx = t.BasisX
    info("MODEL", "%s origin=(%.3f,%.3f,%.3f) basisX=(%.4f,%.4f) phases=%s" % (
        model, o.X, o.Y, o.Z, bx.X, bx.Y, "|".join(names)))
    opts = SpatialElementBoundaryOptions()
    opts.SpatialElementBoundaryLocation = SpatialElementBoundaryLocation.Finish
    rooms = FilteredElementCollector(d).OfCategory(BuiltInCategory.OST_Rooms).WhereElementIsNotElementType()
    for r in rooms:
        if len(out) >= max_rows:
            return
        lvl = r.Level
        if lvl is None:
            continue
        host_z = t.OfPoint(XYZ(0, 0, lvl.ProjectElevation)).Z
        if abs(host_z - level_z) > tol:
            continue
        out.append(1)
        loc = r.Location
        lx = ly = hx = hy = 0.0
        in_own = in_lvl = "no_location"
        if loc is not None and hasattr(loc, "Point"):
            p = loc.Point
            lx, ly = p.X, p.Y
            h = t.OfPoint(p)
            hx, hy = h.X, h.Y
            try:
                in_own = str(r.IsPointInRoom(p))
                in_lvl = str(r.IsPointInRoom(XYZ(p.X, p.Y, lvl.ProjectElevation + 1.0)))
            except Exception as ex:
                in_own = in_lvl = "error: %s" % ex
        try:
            loops = r.GetBoundarySegments(opts)
            nloops = len(loops) if loops is not None else 0
        except Exception:
            nloops = -1
        row([("model", model), ("room_id", eid(r)), ("number", r.Number), ("name", ename(r)),
             ("level", lvl.Name), ("host_level_z", round(host_z, 3)),
             ("area_sqft", round(r.Area, 2)), ("unbounded_height_ft", round(r.UnboundedHeight, 2)),
             ("phase", _phase_name(r)), ("loops", nloops),
             ("host_x", round(hx, 3)), ("host_y", round(hy, 3)),
             ("link_x", round(lx, 3)), ("link_y", round(ly, 3)),
             ("in_room_at_own_z", in_own), ("in_room_at_level_plus_1ft", in_lvl)])


def main():
    doc_meta()
    p = load_params()
    level_z = float(p.get("level_z"))
    tol = float(p.get("tol_ft", 2))
    max_rows = int(p.get("max_rows", 300))
    out = []
    _scan(doc, Transform.Identity, "host", level_z, tol, out, max_rows)
    for li in FilteredElementCollector(doc).OfClass(RevitLinkInstance):
        ld = li.GetLinkDocument()
        if ld is None:
            continue
        _scan(ld, li.GetTotalTransform(), li.Name, level_z, tol, out, max_rows)
    summary("%d room(s) on host z %.3f +/- %.2f ft" % (len(out), level_z, tol))


__output__ = run_main(main)
