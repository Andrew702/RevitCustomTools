# Recipe mep_chain (read): walk the connected network outward from one MEP element.
# Params: id (start element), max_hops (default 6, at most 40), max_elements (default 60).
# One ROW per element reached: hop, id, category, family/type, size, location (ft).


def _label(e):
    try:
        if isinstance(e, FamilyInstance):
            return "%s | %s" % (e.Symbol.Family.Name, ename(e.Symbol))
    except Exception:
        pass
    return ename(e)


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


def _where(e):
    loc = e.Location
    try:
        c = loc.Curve
        a = c.GetEndPoint(0)
        b = c.GetEndPoint(1)
        return "(%.3f,%.3f,%.3f)-(%.3f,%.3f,%.3f)" % (a.X, a.Y, a.Z, b.X, b.Y, b.Z)
    except Exception:
        pass
    try:
        q = loc.Point
        return "(%.3f,%.3f,%.3f)" % (q.X, q.Y, q.Z)
    except Exception:
        return ""


def _size(e):
    for bip in (BuiltInParameter.RBS_PIPE_DIAMETER_PARAM, BuiltInParameter.RBS_CURVE_DIAMETER_PARAM):
        try:
            pr = e.get_Parameter(bip)
            if pr is not None and pr.HasValue:
                return "%.0f mm" % (pr.AsDouble() * 304.8)
        except Exception:
            pass
    try:
        pr = e.get_Parameter(BuiltInParameter.RBS_CALCULATED_SIZE)
        if pr is not None:
            return pr.AsString() or ""
    except Exception:
        pass
    return ""


def main():
    doc_meta()
    p = load_params()
    start = doc.GetElement(ElementId(int(p.get("id"))))
    if start is None:
        error("invalid_input", "id not in the document")
        return
    max_hops = int(p.get("max_hops", 6))
    cap = int(p.get("max_elements", 60))
    seen = {eid(start): 0}
    queue = [start]
    order = [start]
    while queue:
        e = queue.pop(0)
        hop = seen[eid(e)]
        if hop >= max_hops:
            continue
        for c in _connectors(e):
            try:
                refs = list(c.AllRefs)
            except Exception:
                refs = []
            for r in refs:
                ow = r.Owner
                if ow is None or r.ConnectorType == ConnectorType.Logical:
                    continue
                k = eid(ow)
                if k in seen or ow.Category is None:
                    continue
                if isinstance(ow, MEPSystem):
                    continue
                seen[k] = hop + 1
                queue.append(ow)
                order.append(ow)
                if len(order) >= cap:
                    queue = []
                    info("CAP_REACHED", "stopped at %d elements (raise max_elements)" % cap)
                    break
            if not queue and len(order) >= cap:
                break
    for e in order:
        row([("hop", seen[eid(e)]), ("id", eid(e)), ("category", cat_name(e)),
             ("type", _label(e)), ("size", _size(e)), ("location_ft", _where(e))])
    summary("%d element(s) within %d hop(s) of %d" % (len(order), max_hops, eid(start)))


__output__ = run_main(main)
