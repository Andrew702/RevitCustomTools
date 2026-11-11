# -*- coding: utf-8 -*-
"""Logic for the "Advanced Filter" (FilterByType) button: narrow the current
selection by Family / Type, then (optionally) by size.

1. Pick entries from one list, grouped by category: whole families
   ("Family  (all types, N)") and/or single "Family : Type  (N)" entries.
2. If the kept elements come in more than one size, pick the sizes to keep
   (Cancel keeps every size).
The selection is then set to what is left. Plain pyRevit dialogs only.
"""
from __future__ import print_function

from collections import OrderedDict

from pyrevit import revit, DB, forms

ALL_GROUP = "<All categories>"
FAMILY_GROUP = "<Families>"
NO_SIZE = u"(no size)"

_SIZE_BIP = getattr(DB.BuiltInParameter, "RBS_CALCULATED_SIZE", None)
_DIM_NAMES = ((u"W", (u"Width", u"Duct Width")),
              (u"H", (u"Height", u"Duct Height")),
              (u"Ø", (u"Diameter", u"Nominal Diameter")))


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
    """(context for SelectFromList, {shown string: [(category, ids)]}).

    Each category group lists its families first ("Family  (all types, N)",
    only for families with more than one type) and then
    "Family : Type  (N)". ALL_GROUP lists every type tagged "[Category] ...",
    FAMILY_GROUP every family tagged the same way, so search works across
    everything. Every shown string maps straight to its ids, so a picked
    string never has to be parsed back.
    """
    context = OrderedDict()
    lookup = {}
    all_items = []
    family_items = []

    def add(shown, cat, ids):
        # The same text can appear under two categories: merge them, since
        # picking it from the category list means that category.
        lookup.setdefault(shown, []).append((cat, ids))

    for cat in sorted(groups):
        fam_lines = []
        type_lines = []
        for fam in sorted(groups[cat]):
            types = groups[cat][fam]
            if len(types) > 1:
                fam_ids = [eid for label in types for eid in types[label]]
                shown = u"{}  (all types, {})".format(fam, len(fam_ids))
                tagged = u"[{}] {}".format(cat, shown)
                fam_lines.append(shown)
                family_items.append(tagged)
                add(shown, cat, fam_ids)
                lookup[tagged] = [(cat, fam_ids)]
            for label in sorted(types):
                ids = types[label]
                shown = u"{}  ({})".format(label, len(ids))
                tagged = u"[{}] {}".format(cat, shown)
                type_lines.append(shown)
                all_items.append(tagged)
                add(shown, cat, ids)
                lookup[tagged] = [(cat, ids)]
        context[cat] = fam_lines + type_lines
    context[ALL_GROUP] = all_items
    if family_items:
        context[FAMILY_GROUP] = family_items
    return context, lookup


def picked_ids(picked, lookup):
    """ElementIds for the picked strings, without duplicates (the same
    element can be reached from its family, its type and ALL_GROUP)."""
    seen = set()
    result = []
    for p in picked:
        for _cat, ids in lookup.get(p, []):
            for eid in ids:
                key = eid.ToString()
                if key not in seen:
                    seen.add(key)
                    result.append(eid)
    return result


# --------------------------------------------------------------------------
# Sizes
# --------------------------------------------------------------------------
def _length_param(src, names):
    for name in names:
        p = src.LookupParameter(name)
        if p is not None and p.HasValue and \
                p.StorageType == DB.StorageType.Double:
            return p.AsDouble()
    return None


def _fmt_length(doc, feet):
    try:
        return DB.UnitFormatUtils.Format(doc.GetUnits(), DB.SpecTypeId.Length,
                                         feet, False)
    except Exception:
        return u"{:g} mm".format(round(feet * 304.8, 1))


def size_label(doc, el):
    """Revit's Size text (ducts, pipes, fittings, conduit, trays...), else
    the family's Width / Height / Diameter, else NO_SIZE."""
    if _SIZE_BIP is not None:
        p = el.get_Parameter(_SIZE_BIP)
        if p is not None and p.HasValue:
            s = p.AsString()
            if s:
                return s
    el_type = doc.GetElement(el.GetTypeId())
    parts = []
    for tag, names in _DIM_NAMES:
        v = _length_param(el, names)
        if v is None and el_type is not None:
            v = _length_param(el_type, names)
        if v is not None:
            parts.append(u"{} {}".format(tag, _fmt_length(doc, v)))
    return u" × ".join(parts) if parts else NO_SIZE


def group_by_size(doc, ids):
    """OrderedDict {size label: [ids]}, sorted by label (NO_SIZE last)."""
    sizes = {}
    for eid in ids:
        el = doc.GetElement(eid)
        if el is None:
            continue
        try:
            label = size_label(doc, el)
        except Exception:
            label = NO_SIZE
        sizes.setdefault(label, []).append(eid)
    order = sorted((k for k in sizes if k != NO_SIZE), key=lambda k: k.lower())
    if NO_SIZE in sizes:
        order.append(NO_SIZE)
    return OrderedDict((k, sizes[k]) for k in order)


def pick_sizes(doc, ids):
    """Ask which sizes to keep. Returns the ids to keep (all of them if
    there is only one size, or if the user cancels / picks nothing)."""
    sizes = group_by_size(doc, ids)
    if len(sizes) < 2:
        return ids
    shown = OrderedDict(
        (u"{}  ({})".format(label, len(sizes[label])), sizes[label])
        for label in sizes)
    picked = forms.SelectFromList.show(
        list(shown.keys()),
        title="Keep only these sizes (Cancel = keep all sizes)",
        multiselect=True,
        button_name="Select",
    )
    if not picked:
        return ids
    result = []
    for p in picked:
        result.extend(shown.get(p, []))
    return result


# --------------------------------------------------------------------------
def run():
    doc = revit.doc
    selection = revit.get_selection()
    if not selection.element_ids:
        forms.alert("Select some elements first.", exitscript=True)

    groups = group_by_type(doc, selection.element_ids)
    if not groups:
        forms.alert("Nothing in the selection has a family type.",
                    exitscript=True)

    context, lookup = build_choices(groups)
    picked = forms.SelectFromList.show(
        context,
        title="Keep only these families / types",
        multiselect=True,
        group_selector_title="Category:",
        default_group=ALL_GROUP,
        button_name="Next",
    )
    if not picked:
        forms.alert("Nothing picked, selection unchanged.", exitscript=True)

    ids = picked_ids(picked, lookup)
    ids = pick_sizes(doc, ids)
    selection.set_to(ids)
