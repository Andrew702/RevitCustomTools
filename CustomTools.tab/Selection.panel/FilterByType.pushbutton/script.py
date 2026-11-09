# -*- coding: utf-8 -*-
"""Filter the current selection by Category / Family / Type.

Select elements, click the button, pick one or more types from the list
(grouped by category, searchable), and the selection is narrowed to them.
"""
__title__ = "Filter\nBy Type"
__author__ = "Andrew Farid"

from collections import OrderedDict
from pyrevit import revit, DB, forms

doc = revit.doc
selection = revit.get_selection()

if not selection.element_ids:
    forms.alert("Select some elements first.", exitscript=True)


def get_type_name(t):
    p = t.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM)
    if p and p.AsString():
        return p.AsString()
    try:
        return t.Name
    except Exception:
        return DB.Element.Name.GetValue(t)


# label -> list of ElementIds, grouped by category for the dropdown
groups = {}          # category -> {label: [ids]}
for eid in selection.element_ids:
    el = doc.GetElement(eid)
    if el is None or el.Category is None:
        continue
    el_type = doc.GetElement(el.GetTypeId())
    if el_type is None:
        continue

    cat = el.Category.Name
    label = u"{} : {}".format(el_type.FamilyName, get_type_name(el_type))
    groups.setdefault(cat, {}).setdefault(label, []).append(eid)

if not groups:
    forms.alert("Nothing in the selection has a family type.", exitscript=True)

# Build the list shown to the user: "Family : Type  (count)"
display_to_ids = {}
context = OrderedDict()
for cat in sorted(groups):
    items = []
    for label in sorted(groups[cat]):
        ids = groups[cat][label]
        display = u"{}  ({})".format(label, len(ids))
        # keep keys unique across categories
        display_to_ids[(cat, display)] = ids
        items.append(display)
    context[cat] = items

# Add an "all categories" group so search works across everything
all_items = []
for cat, items in context.items():
    for d in items:
        all_items.append(u"[{}] {}".format(cat, d))
context["<All categories>"] = all_items

picked = forms.SelectFromList.show(
    context,
    title="Keep only these types",
    multiselect=True,
    group_selector_title="Category:",
    default_group="<All categories>",
    button_name="Select",
)

if not picked:
    forms.alert("Nothing picked, selection unchanged.", exitscript=True)

result = []
for p in picked:
    if p.startswith(u"[") and u"] " in p:          # from the <All categories> group
        cat, display = p[1:].split(u"] ", 1)
    else:
        cat = next(c for c in context if c != "<All categories>" and p in context[c])
        display = p
    result.extend(display_to_ids[(cat, display)])

selection.set_to(result)
