# -*- coding: utf-8 -*-
"""Quick area measure.

- Elements selected that have an area (rooms, spaces, areas, floors,
  ceilings, roofs, walls, filled regions, duct surface area...): shows the
  total, broken down by category.
- Nothing (or nothing with an area) selected: click the corners of the area
  in the view, press Esc to finish. Shows area and perimeter.

Works in plans, sections/elevations and drafting views. Preview lines are
temporary: nothing is left in the model and nothing goes on the Undo list.
"""
from collections import OrderedDict

from pyrevit import revit, DB, forms, script
from Autodesk.Revit.UI.Selection import ObjectSnapTypes
from Autodesk.Revit.Exceptions import OperationCanceledException

SNAPS = (ObjectSnapTypes.Endpoints | ObjectSnapTypes.Intersections |
         ObjectSnapTypes.Midpoints | ObjectSnapTypes.Nearest |
         ObjectSnapTypes.Perpendicular | ObjectSnapTypes.Centers |
         ObjectSnapTypes.Quadrants)

AREA_PARAMS = [
    DB.BuiltInParameter.ROOM_AREA,               # rooms, spaces, areas
    DB.BuiltInParameter.HOST_AREA_COMPUTED,      # floors, ceilings, roofs, walls
    DB.BuiltInParameter.RBS_CURVE_SURFACE_AREA,  # duct / pipe surface area
]

doc = revit.doc
uidoc = revit.uidoc
view = doc.ActiveView


# --- Formatting --------------------------------------------------------------
def sqm(value):
    return u"{:,.2f} m\u00b2".format(
        DB.UnitUtils.ConvertFromInternalUnits(value, DB.UnitTypeId.SquareMeters))


def metres(value):
    return u"{:,.2f} m".format(
        DB.UnitUtils.ConvertFromInternalUnits(value, DB.UnitTypeId.Meters))


def copy(text):
    try:
        script.clipboard_copy(text)
    except Exception:
        pass


def area_number(value):
    """Plain number for the clipboard, e.g. 12.35"""
    return "{:.2f}".format(
        DB.UnitUtils.ConvertFromInternalUnits(value, DB.UnitTypeId.SquareMeters))


# --- Mode 1: sum of selected elements ----------------------------------------
def element_area(el):
    for bip in AREA_PARAMS:
        p = el.get_Parameter(bip)
        if p is not None and p.HasValue and p.StorageType == DB.StorageType.Double:
            if p.AsDouble() > 0:
                return p.AsDouble()
    p = el.LookupParameter("Area")                 # filled regions, families
    if p is not None and p.HasValue and p.StorageType == DB.StorageType.Double:
        try:
            if p.Definition.GetDataType() == DB.SpecTypeId.Area and p.AsDouble() > 0:
                return p.AsDouble()
        except Exception:
            pass
    return None


def sum_selection(ids):
    """Returns (total, {category: (count, area)}, skipped) or None if no areas."""
    by_cat = OrderedDict()
    total, skipped = 0.0, 0
    for eid in ids:
        el = doc.GetElement(eid)
        a = element_area(el) if el is not None else None
        if a is None:
            skipped += 1
            continue
        cat = el.Category.Name if el.Category is not None else "Other"
        n, s = by_cat.get(cat, (0, 0.0))
        by_cat[cat] = (n + 1, s + a)
        total += a
    if not by_cat:
        return None
    return total, by_cat, skipped


def report_selection(result):
    total, by_cat, skipped = result
    lines = [u"Total: {}".format(sqm(total)), u""]
    for cat, (n, a) in sorted(by_cat.items(), key=lambda kv: -kv[1][1]):
        lines.append(u"{}  ({}):  {}".format(cat, n, sqm(a)))
    if skipped:
        lines.append(u"")
        lines.append(u"{} selected element(s) have no area and were left out."
                     .format(skipped))
    choice = forms.alert(u"\n".join(lines), title="Measure Area",
                         options=["Copy total", "Measure by points", "Close"])
    if choice == "Copy total":
        copy(area_number(total))
    return choice == "Measure by points"


# --- Mode 2: click points ------------------------------------------------------
def view_plane():
    if isinstance(view, DB.ViewPlan):
        level = view.GenLevel
        z = level.Elevation if level is not None else 0.0
        return DB.Plane.CreateByNormalAndOrigin(DB.XYZ.BasisZ, DB.XYZ(0, 0, z))
    return DB.Plane.CreateByNormalAndOrigin(view.ViewDirection, view.Origin)


def polygon_area_perimeter(points):
    """Shoelace area and perimeter in the view's plane (feet units)."""
    right, up = view.RightDirection, view.UpDirection
    o = points[0]
    uv = [((p - o).DotProduct(right), (p - o).DotProduct(up)) for p in points]
    area, perim = 0.0, 0.0
    for i in range(len(uv)):
        x1, y1 = uv[i]
        x2, y2 = uv[(i + 1) % len(uv)]
        area += x1 * y2 - x2 * y1
        perim += ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
    return abs(area) / 2.0, perim


def draw_line(a, b):
    """Temporary preview line; returns its id or None."""
    try:
        return doc.Create.NewDetailCurve(view, DB.Line.CreateBound(a, b)).Id
    except Exception:
        return None


def pick_polygon():
    """Returns (area, perimeter, n_points) or None if cancelled early."""
    points = []
    closing = None
    min_len = doc.Application.ShortCurveTolerance
    group = DB.TransactionGroup(doc, "Measure Area")
    group.Start()
    try:
        if view.SketchPlane is None:
            t = DB.Transaction(doc, "Measure Area - work plane")
            t.Start()
            view.SketchPlane = DB.SketchPlane.Create(doc, view_plane())
            t.Commit()
        while True:
            if len(points) >= 3:
                a, _ = polygon_area_perimeter(points)
                prompt = u"Point {}  |  area so far {}  |  Esc to finish".format(
                    len(points) + 1, sqm(a))
            else:
                prompt = u"Measure Area: click corner {} (Esc to cancel)".format(
                    len(points) + 1)
            try:
                p = uidoc.Selection.PickPoint(SNAPS, prompt)
            except OperationCanceledException:
                break
            if points and p.DistanceTo(points[-1]) < min_len:
                continue
            t = DB.Transaction(doc, "Measure Area - preview")
            t.Start()
            if points:
                draw_line(points[-1], p)
            if closing is not None:
                try:
                    doc.Delete(closing)
                except Exception:
                    pass
                closing = None
            points.append(p)
            if len(points) >= 3 and p.DistanceTo(points[0]) >= min_len:
                closing = draw_line(p, points[0])
            t.Commit()
            uidoc.RefreshActiveView()
    finally:
        # Throw away preview lines and the temporary work plane.
        group.RollBack()
    if len(points) < 3:
        return None
    area, perim = polygon_area_perimeter(points)
    return area, perim, len(points)


def measure_points():
    if not isinstance(view, (DB.ViewPlan, DB.ViewSection, DB.ViewDrafting)):
        forms.alert("Measure by points works in plan, section, elevation and "
                    "drafting views.", title="Measure Area")
        return
    while True:
        result = pick_polygon()
        if result is None:
            return
        area, perim, n = result
        choice = forms.alert(
            u"Area: {}\nPerimeter: {}\n\n{} points, measured in the view plane."
            .format(sqm(area), metres(perim), n),
            title="Measure Area",
            options=["Copy area", "Measure again", "Close"])
        if choice == "Copy area":
            copy(area_number(area))
        if choice != "Measure again":
            return


# --- Main ----------------------------------------------------------------------
selected = list(uidoc.Selection.GetElementIds())
summed = sum_selection(selected) if selected else None
if summed is None or report_selection(summed):
    measure_points()