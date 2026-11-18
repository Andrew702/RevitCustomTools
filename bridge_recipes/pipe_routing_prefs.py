# Recipe pipe_routing_prefs (read): routing preference rules of a pipe or duct type.
# Params: type_id (PipeType or DuctType id), or type_name (exact type name) when type_id is 0.
# One ROW per rule: group, order, part (family | type or segment), size range (mm).

GROUPS = ["Segments", "Elbows", "Junctions", "Crosses", "Transitions", "Unions", "MechanicalJoints", "TransitionsRectangularToRound", "TransitionsRectangularToOval", "TransitionsOvalToRound", "Caps"]


def _part(pid):
    el = doc.GetElement(pid)
    if el is None:
        return "?"
    try:
        if isinstance(el, FamilySymbol):
            return "%s | %s" % (el.Family.Name, ename(el))
    except Exception:
        pass
    return ename(el)


def _mm(feet):
    # Revit marks an open-ended size criterion with a huge sentinel value.
    if feet is None or abs(feet) > 1000:
        return "any"
    return "%.0f" % (feet * 304.8)


def main():
    doc_meta()
    p = load_params()
    tid = int(p.get("type_id", 0) or 0)
    t = None
    if tid:
        t = doc.GetElement(ElementId(tid))
    else:
        name = str(p.get("type_name", ""))
        for cls in (Plumbing.PipeType, Mechanical.DuctType):
            for x in FilteredElementCollector(doc).OfClass(cls):
                if ename(x) == name:
                    t = x
                    break
            if t is not None:
                break
    if t is None or not hasattr(t, "RoutingPreferenceManager"):
        error("invalid_input", "no pipe/duct type found for type_id or type_name")
        return
    rpm = t.RoutingPreferenceManager
    n = 0
    for g in GROUPS:
        grp = getattr(RoutingPreferenceRuleGroupType, g, None)
        if grp is None:
            continue
        try:
            count = rpm.GetNumberOfRules(grp)
        except Exception:
            continue
        for k in range(count):
            r = rpm.GetRule(grp, k)
            rng = ""
            try:
                for ci in range(r.NumberOfCriteria):
                    cr = r.GetCriterion(ci)
                    if hasattr(cr, "MinimumSize"):
                        rng = "%s..%s" % (_mm(cr.MinimumSize), _mm(cr.MaximumSize))
            except Exception:
                pass
            row([("group", g), ("order", k), ("part", _part(r.MEPPartId)), ("size_mm", rng)])
            n += 1
    try:
        info("PREFERRED_JUNCTION", str(rpm.PreferredJunctionType))
    except Exception:
        pass
    summary("%d rule(s) on type %d %s" % (n, eid(t), ename(t)))


__output__ = run_main(main)
