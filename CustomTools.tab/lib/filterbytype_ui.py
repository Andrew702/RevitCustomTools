# -*- coding: utf-8 -*-
"""Logic for the "Advanced Filter" (FilterByType) button: narrow the current
selection by Family / Type and by conditions like view filter rules.

1. Tick whole families ("Family  (all types, N)") and/or single
   "Family : Type  (N)" entries (nothing ticked = every selected element).
2. Add conditions "parameter / operator / value" (all or any must match).
   They run natively (ElementParameterFilter), see advfilter_rules.py.
3. Select: the selection is set to what is left, after the window is gone.
   Shift+Click = dry run: report what would be selected, change nothing.
"""
from __future__ import print_function

from collections import Counter

from System.Collections.Generic import List

from pyrevit import revit, DB, forms, script, EXEC_PARAMS

from mepalign_core import eid_int
import advfilter_rules as rules_core
from advfilter_dialog import AdvFilterDialog, Entry

REPORT_LINK_MAX = 300


def get_type_name(t):
    p = t.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM)
    if p and p.AsString():
        return p.AsString()
    try:
        return t.Name
    except Exception:
        return DB.Element.Name.GetValue(t)


def get_family_name(t):
    try:
        return t.FamilyName or u"-"
    except Exception:
        return u"-"


def group_by_type(doc, ids):
    """{category: {family: {"Family : Type": [ids]}}} for elements that have
    a type."""
    groups = {}
    for eid in ids:
        el = doc.GetElement(eid)
        if el is None or el.Category is None:
            continue
        el_type = doc.GetElement(el.GetTypeId())
        if el_type is None:
            continue
        fam = get_family_name(el_type)
        label = u"{} : {}".format(fam, get_type_name(el_type))
        (groups.setdefault(el.Category.Name, {})
               .setdefault(fam, {})
               .setdefault(label, []).append(eid))
    return groups


def build_choices(groups):
    """([Entry], {entry key: [ids]}).

    Per category: whole families ("Family  (all types, N)", only for families
    with more than one type) and single "Family : Type  (N)" entries. The key
    is the text tagged with its category, so it is unique and the same entry
    stays ticked whichever group the list shows.
    """
    entries = []
    lookup = {}
    for cat in sorted(groups):
        for fam in sorted(groups[cat]):
            types = groups[cat][fam]
            if len(types) > 1:
                fam_ids = [eid for label in types for eid in types[label]]
                shown = u"{}  (all types, {})".format(fam, len(fam_ids))
                key = u"[{}] {}".format(cat, shown)
                entries.append(Entry(key, cat, shown, True))
                lookup[key] = fam_ids
            for label in sorted(types):
                ids = types[label]
                shown = u"{}  ({})".format(label, len(ids))
                key = u"[{}] {}".format(cat, shown)
                entries.append(Entry(key, cat, shown, False))
                lookup[key] = ids
    return entries, lookup


def picked_ids(keys, lookup, all_ids):
    """ElementIds for the ticked keys, without duplicates (an element can be
    reached from its family and its type). Nothing ticked = all_ids."""
    if not keys:
        return list(all_ids)
    seen = set()
    result = []
    for key in keys:
        for eid in lookup.get(key, ()):
            k = eid_int(eid)
            if k not in seen:
                seen.add(k)
                result.append(eid)
    return result


def report(doc, ids, rules, mode, title):
    output = script.get_output()
    output.print_md(u"### {}".format(title))
    if rules:
        join = u" AND " if mode == rules_core.MODE_ALL else u" OR "
        print(u"Conditions: " + join.join(r.describe() for r in rules))
    counts = Counter()
    for eid in ids:
        el = doc.GetElement(eid)
        counts[el.Category.Name if el is not None and el.Category else u"-"] += 1
    for cat, n in counts.most_common():
        print(u"  {:>6,}  {}".format(n, cat))
    if ids and len(ids) <= REPORT_LINK_MAX:
        print(output.linkify(ids, title=u"Select these {:,}".format(len(ids))))


# --------------------------------------------------------------------------
def run():
    doc = revit.doc
    uidoc = revit.uidoc
    dry_run = bool(EXEC_PARAMS.config_mode)          # Shift+Click
    current = list(uidoc.Selection.GetElementIds())
    if not current:
        forms.alert("Select some elements first.", exitscript=True)

    entries, lookup = build_choices(group_by_type(doc, current))
    params = rules_core.discover_params(doc, current)

    win = AdvFilterDialog(doc, current, entries, lookup, params, dry_run)
    win.ShowDialog()
    result = win.result
    win.clear()
    win = None                     # window gone before the selection changes
    if result is None:
        return

    ids = picked_ids(result["keys"], lookup, current)
    rules = result["rules"]
    mode = result["mode"]
    if rules:
        try:
            ids = rules_core.apply_rules(doc, ids, rules, mode)
        except Exception as ex:
            forms.alert(u"Couldn't apply the conditions, selection "
                        u"unchanged.\n\n{}".format(ex))
            return

    if dry_run:
        report(doc, ids, rules, mode,
               u"Dry run: would select {:,} of {:,} elements".format(
                   len(ids), len(current)))
        return
    if not ids:
        forms.alert(u"No element matches, selection unchanged.")
        return
    if set(eid_int(i) for i in ids) == set(eid_int(i) for i in current):
        return                     # same selection: don't make Revit redraw
    uidoc.Selection.SetElementIds(List[DB.ElementId](ids))
