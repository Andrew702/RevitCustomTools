# Recipe mep_connectors (read): every connector of the given MEP elements.
# Params: ids (comma-separated element ids, at most 200).
# One ROW per connector: id, family/type, index, domain, origin (ft), direction,
# diameter or width/height (mm), connected, and what it connects to.


def _owner_label(e):
    try:
        if isinstance(e, FamilyInstance):
            return "%s | %s" % (e.Symbol.Family.Name, ename(e.Symbol))
    except Exception:
        pass
    return "%s | %s" % (cat_name(e), ename(e))


def _connectors(e):
    try:
        if e.MEPModel is not None and e.MEPModel.ConnectorManager is not None:
            return list(e.MEPModel.ConnectorManager.Connectors)
    except Exception:
        pass
    try:
        return list(e.ConnectorManager.Connectors)
    except Exception:
        return []


def main():
    doc_meta()
    p = load_params()
    ids = [int(x) for x in str(p.get("ids", "")).replace(" ", "").split(",") if x]
    if not ids:
        error("invalid_input", "ids: give at least one element id")
        return
    if len(ids) > 200:
        error("invalid_input", "ids: at most 200 ids")
        return
    n = 0
    for i in ids:
        e = doc.GetElement(ElementId(i))
        if e is None:
            info("ID_NOT_FOUND", str(i))
            continue
        cons = _connectors(e)
        if not cons:
            info("NO_CONNECTORS", "%d %s" % (i, _owner_label(e)))
            continue
        for c in cons:
            if c.ConnectorType == ConnectorType.Logical:
                continue
            o = c.Origin
            d = c.CoordinateSystem.BasisZ
            size = ""
            try:
                if c.Shape == ConnectorProfileType.Round:
                    size = "dia_mm=%.1f" % (c.Radius * 2 * 304.8)
                else:
                    size = "w_mm=%.1f h_mm=%.1f" % (c.Width * 304.8, c.Height * 304.8)
            except Exception:
                pass
            refs = []
            try:
                for r in c.AllRefs:
                    ow = r.Owner
                    if ow is None or eid(ow) == i or r.ConnectorType == ConnectorType.Logical:
                        continue
                    refs.append("%d %s" % (eid(ow), _owner_label(ow)))
            except Exception:
                pass
            row([("id", i), ("element", _owner_label(e)), ("index", c.Id),
                 ("domain", str(c.Domain)),
                 ("x_ft", round(o.X, 3)), ("y_ft", round(o.Y, 3)), ("z_ft", round(o.Z, 3)),
                 ("dir", "%.2f,%.2f,%.2f" % (d.X, d.Y, d.Z)), ("size", size),
                 ("connected", c.IsConnected), ("connected_to", "; ".join(refs))])
            n += 1
    summary("%d connector(s) on %d element(s)" % (n, len(ids)))


__output__ = run_main(main)
