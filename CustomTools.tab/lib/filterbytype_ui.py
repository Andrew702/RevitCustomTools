# -*- coding: utf-8 -*-
"""Logic for the "Advanced Filter" (FilterByType) button: narrow the current
selection to the Category / Family : Type entries picked from a list.
"""
from __future__ import print_function

from collections import OrderedDict

from pyrevit import revit, DB, forms

ALL_GROUP = "<All categories>"


def get_type_name(t):
    p = t.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM)
    if p and p.AsString():
        return p.AsString()
    try:
        return t.Name
    except Exception:
        return DB.Element.Name.GetValue(t)


def group_by_type(doc, ids):
    """{category: {"Family : Type": [ids]}} for elements that have a type."""
    groups = {}
    for eid in ids:
        el = doc.GetElement(eid)
        if el is None or el.Category is None:
            continue
        el_type = doc.GetElement(el.GetTypeId())
        if el_type is None:
            continue
        label = u"{} : {}".format(el_type.FamilyName, get_type_name(el_type))
        groups.setdefault(el.Category.Name, {}).setdefault(label, []).append(eid)
    return groups


def build_choices(groups):
    """(context for SelectFromList, {shown string: [ids]}).

    Each category group lists "Family : Type  (count)". The extra
    ALL_GROUP lists "[Category] Family : Type  (count)" so search works
    across everything. Both spellings map straight to their ids, so a
    picked string never has to be parsed back.
    """
    context = OrderedDict()
    lookup = {}
    all_items = []
    for cat in sorted(groups):
        items = []
        for label in sorted(groups[cat]):
            ids = groups[cat][label]
            display = u"{}  ({})".format(label, len(ids))
            tagged = u"[{}] {}".format(cat, display)
            items.append(display)
            all_items.append(tagged)
            # The same display can appear under two categories: merge them,
            # since picking it from the category list means that category.
            lookup.setdefault(display, []).append((cat, ids))
            lookup[tagged] = [(cat, ids)]
        context[cat] = items
    context[ALL_GROUP] = all_items
    return context, lookup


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
        title="Keep only these types",
        multiselect=True,
        group_selector_title="Category:",
        default_group=ALL_GROUP,
        button_name="Select",
    )
    if not picked:
        forms.alert("Nothing picked, selection unchanged.", exitscript=True)

    selection.set_to(picked_ids(picked, lookup))


def picked_ids(picked, lookup):
    """ElementIds for the picked strings, without duplicates (the same type
    can be ticked in its category list and in ALL_GROUP)."""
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
