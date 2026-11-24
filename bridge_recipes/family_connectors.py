# Recipe family_connectors (read): connector elements and family parameters of the
# ACTIVE FAMILY DOCUMENT (family editor), e.g. an air terminal or plumbing fixture.
# Params: param_filter (substring of family parameter names to list, "" = all).
# ROWS: kind=connector, one per ConnectorElement parameter (name, value, the family
# parameter it is associated to); kind=family_param, one per matching family parameter
# (type/instance, shared, spec, formula, current-type value, what it drives).


def _val(p):
    try:
        s = p.AsValueString()
        if s is not None:
            return s
    except Exception:
        pass
    try:
        st = p.StorageType
        if st == StorageType.String:
            return p.AsString() or ""
        if st == StorageType.Integer:
            return str(p.AsInteger())
        if st == StorageType.Double:
            return "%.6g" % p.AsDouble()
        if st == StorageType.ElementId:
            return str(eid(p.AsElementId()))
    except Exception:
        pass
    return ""


def _fp_value(fm, fp):
    t = fm.CurrentType
    if t is None:
        return ""
    try:
        s = t.AsValueString(fp)
        if s is not None:
            return s
    except Exception:
        pass
    try:
        st = fp.StorageType
        if st == StorageType.Double:
            v = t.AsDouble(fp)
            return "" if v is None else "%.6g" % v
        if st == StorageType.Integer:
            v = t.AsInteger(fp)
            return "" if v is None else str(v)
        if st == StorageType.String:
            return t.AsString(fp) or ""
    except Exception:
        pass
    return ""


def main():
    doc_meta()
    p = load_params()
    flt = str(p.get("param_filter", "flow") or "").lower()
    if not doc.IsFamilyDocument:
        error("not_family_document", "the active document is a project; open the family in the family editor")
        return
    fm = doc.FamilyManager
    try:
        info("FAMILY_CATEGORY", doc.OwnerFamily.FamilyCategory.Name)
    except Exception:
        pass
    try:
        info("CURRENT_TYPE", fm.CurrentType.Name if fm.CurrentType is not None else "")
    except Exception:
        pass

    ncon = 0
    for ce in FilteredElementCollector(doc).OfClass(ConnectorElement):
        ncon += 1
        head = [("kind", "connector"), ("id", eid(ce))]
        try:
            head.append(("domain", str(ce.Domain)))
        except Exception:
            pass
        try:
            head.append(("system_class", str(ce.SystemClassification)))
        except Exception:
            pass
        try:
            head.append(("is_primary", ce.IsPrimary))
        except Exception:
            pass
        try:
            head.append(("group_id", eid(ce.GroupId)))
        except Exception:
            pass
        for prm in ce.Parameters:
            try:
                nm = prm.Definition.Name
            except Exception:
                continue
            assoc = ""
            try:
                afp = fm.GetAssociatedFamilyParameter(prm)
                if afp is not None:
                    assoc = afp.Definition.Name
            except Exception:
                pass
            row(head + [("param", nm), ("value", _val(prm)), ("associated_to", assoc),
                        ("read_only", prm.IsReadOnly)])
    if ncon == 0:
        info("NO_CONNECTORS", "no ConnectorElement in this family document")

    nfp = 0
    for fp in fm.Parameters:
        nm = fp.Definition.Name
        if flt and flt not in nm.lower():
            continue
        nfp += 1
        spec = ""
        try:
            spec = fp.Definition.GetDataType().TypeId
        except Exception:
            pass
        drives = []
        try:
            for ap in fp.AssociatedParameters:
                drives.append("%d:%s" % (eid(ap.Element), ap.Definition.Name))
        except Exception:
            pass
        row([("kind", "family_param"), ("param", nm),
             ("instance", fp.IsInstance), ("shared", fp.IsShared),
             ("reporting", fp.IsReporting), ("spec", spec),
             ("formula", fp.Formula or ""), ("value", _fp_value(fm, fp)),
             ("drives", "; ".join(drives))])
    summary("%d connector(s), %d family parameter(s) matching '%s'" % (ncon, nfp, flt))


__output__ = run_main(main)
