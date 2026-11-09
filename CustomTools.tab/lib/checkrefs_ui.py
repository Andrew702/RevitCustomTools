# -*- coding: utf-8 -*-
"""Logic for the "Check Refs" button: list which of the selected families
have the plan references (Left / Right / Front / Back / centres) that Batch
Align uses for exact matching. Changes nothing in the model.
"""
from __future__ import print_function

from pyrevit import revit, DB, script
from Autodesk.Revit.UI.Selection import ObjectType
from Autodesk.Revit.Exceptions import OperationCanceledException

import mepalign_core as core

YES = u"✔"
NO = u"✖"
SIDES = ["Left", "Right", "Front", "Back"]
CENTERS = ["Center (Left/Right)", "Center (Front/Back)"]


def run():
    # Set here, not at import: lib modules are cached between clicks.
    doc = revit.doc
    uidoc = revit.uidoc
    output = script.get_output()

    elements = [doc.GetElement(i) for i in uidoc.Selection.GetElementIds()]
    if not elements:
        try:
            refs = uidoc.Selection.PickObjects(
                ObjectType.Element, core.AlignableFilter(),
                "Select the elements to check, then click Finish")
            elements = [doc.GetElement(r) for r in refs]
        except OperationCanceledException:
            script.exit()
    if not elements:
        script.exit()

    # One representative instance per family (references are defined per family)
    families = {}         # family id -> dict
    system_counts = {}    # category -> count
    other = 0
    for el in elements:
        if isinstance(el, DB.FamilyInstance):
            fam = el.Symbol.Family
            key = core.eid_int(fam.Id)
            if key not in families:
                families[key] = {"fam": fam, "inst": el, "count": 0, "types": set()}
            families[key]["count"] += 1
            families[key]["types"].add(core.eid_int(el.GetTypeId()))
        elif isinstance(el, DB.MEPCurve):
            cat = core.category_name(el)
            system_counts[cat] = system_counts.get(cat, 0) + 1
        else:
            other += 1

    output.set_title("MEP Check Refs")
    output.print_md("## Family references for Batch Align")

    rows = []
    needs_work = []
    for info in sorted(families.values(), key=lambda d: d["fam"].Name.lower()):
        flags, names = core.family_reference_status(info["inst"])
        sides_ok = all(flags[s] for s in SIDES)
        missing = [s for s in SIDES + CENTERS if not flags[s]]
        if sides_ok:
            verdict = YES + " ready"
        elif any(flags[s] for s in SIDES):
            verdict = u"⚠ partial"
        else:
            verdict = NO + " none - direction guess only"
        if not sides_ok:
            needs_work.append((info["fam"].Name, missing))
        rows.append(
            [info["fam"].Name + u" ({})".format(output.linkify(info["inst"].Id)),
             core.category_name(info["inst"]),
             "{} / {}".format(info["count"], len(info["types"]))]
            + [YES if flags[s] else NO for s in SIDES + CENTERS]
            + [", ".join(names) if names else "-", verdict])

    if rows:
        output.print_table(
            table_data=rows,
            columns=["Family (sample)", "Category", "Instances / Types",
                     "Left", "Right", "Front", "Back", "C L/R", "C F/B",
                     "Custom named", "Status"])
    else:
        output.print_md("*No loadable families in the selection.*")

    if system_counts:
        output.print_md("### System families (no reference planes - Batch Align "
                        "uses their faces)")
        output.print_table(
            table_data=[[k, v] for k, v in sorted(system_counts.items())],
            columns=["Category", "Selected"])

    if other:
        output.print_md("*{} other element(s) ignored.*".format(other))

    if needs_work:
        output.print_md("### To fix")
        for name, missing in needs_work:
            output.print_md(u"- **{}** - set *Is Reference* on the planes at its "
                            u"physical faces: missing {}".format(
                                name, ", ".join(missing)))
        output.print_md(
            "In the family editor: select the reference plane at the face -> "
            "Properties -> **Is Reference** = Left / Right / Front / Back. "
            "Make sure each plane is locked to the geometry so it follows size "
            "changes, then load the family back into the project.")
    else:
        if families:
            output.print_md(YES + " All selected families have Left/Right/Front/"
                            "Back references.")
