# -*- coding: utf-8 -*-
"""Core logic for the "Measure Area" button.

Two ways to measure:
- Selection: elements with an area (rooms, spaces, areas, floors, ceilings,
  roofs, walls, filled regions, duct/pipe surface area...) are summed and
  broken down by category.
- Drawing: a quick rectangle (2 clicks) or polyline (click corners) drawn in
  the active view. Area and perimeter are shown while you draw (status bar)
  and at the end (dialog).

Preview lines and the work plane live inside a TransactionGroup that is
always rolled back: nothing stays in the model and nothing goes on Undo.

Revit 2025 + pyRevit, IronPython 2.7 compatible. Internal units are feet.
"""
from __future__ import print_function

from collections import OrderedDict

from pyrevit import DB, forms, script
from Autodesk.Revit.UI.Selection import ObjectSnapTypes
from Autodesk.Revit.Exceptions import OperationCanceledException

TITLE = "Measure Area"

SNAPS = (ObjectSnapTypes.Endpoints | ObjectSnapTypes.Intersections |
         ObjectSnapTypes.Midpoints | ObjectSnapTypes.Nearest |
         ObjectSnapTypes.Perpendicular | ObjectSnapTypes.Centers |
         ObjectSnapTypes.Quadrants)

AREA_PARAMS = [
    DB.BuiltInParameter.ROOM_AREA,               # rooms, spaces, areas
    DB.BuiltInParameter.HOST_AREA_COMPUTED,      # floors, ceilings, roofs, walls
    DB.BuiltInParameter.RBS_CURVE_SURFACE_AREA,  # duct / pipe surface area
]

OPT_RECT = u"Rectangle"
OPT_POLY = u"Polyline"
DRAW_VIEWS = (DB.ViewPlan, DB.ViewSection, DB.ViewDrafting)
RETRY = "retry"

logger = script.get_logger()


# --- Formatting --------------------------------------------------------------
def _to_sqm(value):
    return DB.UnitUtils.ConvertFromInternalUnits(value, DB.UnitTypeId.SquareMeters)


def _to_m(value):
    return DB.UnitUtils.ConvertFromInternalUnits(value, DB.UnitTypeId.Meters)


def sqm(value):
    return u"{:,.2f} m²".format(_to_sqm(value))


def metres(value):
    return u"{:,.2f} m".format(_to_m(value))


def area_number(value):
    """Plain number for the clipboard, e.g. 12.35"""
    return "{:.2f}".format(_to_sqm(value))


def copy(text):
    try:
        script.clipboard_copy(text)
    except Exception:
        pass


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


def sum_selection(doc, ids):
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
    """Shows the totals. Returns True if the user wants to draw instead."""
    total, by_cat, skipped = result
    lines = []
    for cat, (n, a) in sorted(by_cat.items(), key=lambda kv: -kv[1][1]):
        lines.append(u"{}  ({}):  {}".format(cat, n, sqm(a)))
    if skipped:
        lines.append(u"")
        lines.append(u"{} selected element(s) have no area and were left out."
                     .format(skipped))
    choice = forms.alert(u"Total: {}".format(sqm(total)), title=TITLE,
                         sub_msg=u"\n".join(lines), warn_icon=False,
                         options=["Copy total", "Draw a shape to measure", "Close"])
    if choice == "Copy total":
        copy(area_number(total))
    return choice == "Draw a shape to measure"


# --- Geometry ----------------------------------------------------------------
def view_plane(view):
    if isinstance(view, DB.ViewPlan):
        level = view.GenLevel
        # ProjectElevation = internal Z (Elevation depends on the level's base).
        z = level.ProjectElevation if level is not None else view.Origin.Z
        return DB.Plane.CreateByNormalAndOrigin(DB.XYZ.BasisZ, DB.XYZ(0, 0, z))
    return DB.Plane.CreateByNormalAndOrigin(view.ViewDirection, view.Origin)


def polygon_area_perimeter(view, points, closed=True):
    """Shoelace area and perimeter in the view's plane (feet units)."""
    right, up = view.RightDirection, view.UpDirection
    o = points[0]
    uv = [((p - o).DotProduct(right), (p - o).DotProduct(up)) for p in points]
    n = len(uv)
    area, perim = 0.0, 0.0
    for i in range(n):
        if not closed and i == n - 1:
            break
        x1, y1 = uv[i]
        x2, y2 = uv[(i + 1) % n]
        area += x1 * y2 - x2 * y1
        perim += ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
    return abs(area) / 2.0, perim


def rectangle_corners(view, p1, p2):
    """Axis-aligned (to the view) rectangle from two opposite corners.
    Returns ([4 corners], width, height)."""
    right, up = view.RightDirection, view.UpDirection
    d = p2 - p1
    dx, dy = d.DotProduct(right), d.DotProduct(up)
    corners = [p1,
               p1 + right * dx,
               p1 + right * dx + up * dy,
               p1 + up * dy]
    return corners, abs(dx), abs(dy)


# --- Temporary drawing -------------------------------------------------------
class Sketch(object):
    """Preview lines and a work plane that are always rolled back."""

    def __init__(self, doc, uidoc, view):
        self.doc, self.uidoc, self.view = doc, uidoc, view
        self.group = DB.TransactionGroup(doc, TITLE)

    def start(self):
        """Returns False if no usable work plane could be set."""
        self.group.Start()
        doc, view = self.doc, self.view

        # Use our own plane in the view's plane, so picked points never land
        # on some unrelated work plane the view already had.
        def set_plane():
            view.SketchPlane = DB.SketchPlane.Create(doc, view_plane(view))

        if _run_tx(doc, TITLE + " - work plane", set_plane):
            return True
        # e.g. a workshared view owned by someone else: keep its own plane.
        return view.SketchPlane is not None

    def draw(self, segments, remove=None):
        """Draws (a, b) preview segments and deletes the ids in `remove`.
        Returns the new ids, one per segment (None where a line failed)."""
        doc, view = self.doc, self.view
        ids = []

        def action():
            for eid in (remove or []):
                try:
                    doc.Delete(eid)
                except Exception:
                    pass
            for a, b in segments:
                try:
                    line = DB.Line.CreateBound(a, b)
                    ids.append(doc.Create.NewDetailCurve(view, line).Id)
                except Exception as ex:
                    logger.debug("Preview line failed: %s", ex)
                    ids.append(None)

        if not _run_tx(doc, TITLE + " - preview", action):
            ids = [None] * len(segments)    # preview only; measuring still works
        self.uidoc.RefreshActiveView()
        return ids

    def close(self):
        try:
            if self.group.HasStarted() and not self.group.HasEnded():
                self.group.RollBack()
        except Exception as ex:
            logger.warning("Measure Area: could not roll back preview: %s", ex)


def _run_tx(doc, name, action):
    """Runs action() in a Transaction. Returns True if it committed; never
    leaves the transaction open."""
    t = DB.Transaction(doc, name)
    t.Start()
    try:
        action()
        ok = t.Commit() == DB.TransactionStatus.Committed
    except Exception as ex:
        logger.debug("%s failed: %s", name, ex)
        ok = False
    finally:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
    return ok


def _pick(uidoc, prompt):
    """PickPoint, or None on Esc."""
    try:
        return uidoc.Selection.PickPoint(SNAPS, prompt)
    except OperationCanceledException:
        return None


# --- Mode 2: draw a shape ----------------------------------------------------
def pick_rectangle(sketch, min_len):
    """Returns (corners, width, height), None if cancelled, RETRY if zero size."""
    uidoc, view = sketch.uidoc, sketch.view
    p1 = _pick(uidoc, u"Measure Area: click the FIRST corner of the rectangle  |  Esc to cancel")
    if p1 is None:
        return None
    p2 = _pick(uidoc, u"Measure Area: click the OPPOSITE corner  |  Esc to cancel")
    if p2 is None:
        return None
    corners, w, h = rectangle_corners(view, p1, p2)
    if w < min_len or h < min_len:
        forms.alert(u"The rectangle has no width or height ({} × {}).\n"
                    u"Click two opposite corners, not two points on one line."
                    .format(metres(w), metres(h)), title=TITLE)
        return RETRY
    sketch.draw([(corners[i], corners[(i + 1) % 4]) for i in range(4)])
    return corners, w, h


def _poly_prompt(view, points):
    n = len(points)
    if n == 0:
        return u"Measure Area: click corner 1  |  Esc to cancel"
    if n < 3:
        _, length = polygon_area_perimeter(view, points, closed=False)
        return u"Measure Area: click corner {}  |  length {}  |  Esc to cancel".format(
            n + 1, metres(length))
    area, perim = polygon_area_perimeter(view, points)
    return (u"Measure Area: corner {}  |  AREA {}  |  perimeter {}  |  "
            u"Esc or click corner 1 to finish".format(n + 1, sqm(area), metres(perim)))


def pick_polyline(sketch, min_len):
    """Returns (corners, n_clicked). corners is None if fewer than 3."""
    uidoc, view = sketch.uidoc, sketch.view
    points = []
    closing = None
    while True:
        p = _pick(uidoc, _poly_prompt(view, points))
        if p is None:
            break
        if points and p.DistanceTo(points[-1]) < min_len:
            continue
        if points and p.DistanceTo(points[0]) < min_len:
            if len(points) >= 3:
                break                               # clicked corner 1: done
            continue                                # too early to close
        segs = [(points[-1], p)] if points else []
        points.append(p)
        close_now = len(points) >= 3 and p.DistanceTo(points[0]) >= min_len
        if close_now:
            segs.append((p, points[0]))
        new_ids = sketch.draw(segs, remove=[closing] if closing is not None else None)
        closing = new_ids[-1] if close_now else None
    if len(points) < 3:
        return None, len(points)
    return points, len(points)


def _result_dialog(text):
    return forms.alert(text, title=TITLE, warn_icon=False,
                       sub_msg=u"Measured in the view plane. Nothing was added to the model.",
                       options=["Copy area", "Measure again", "Close"])


def measure_by_drawing(doc, uidoc, view):
    if not isinstance(view, DRAW_VIEWS):
        forms.alert("Drawing a shape works in plan, ceiling, section, elevation "
                    "and drafting views.\nOpen one of those and try again.",
                    title=TITLE)
        return
    mode = forms.alert(u"Draw the shape to measure in the view.",
                       title=TITLE, warn_icon=False,
                       sub_msg=u"Rectangle: click 2 opposite corners.\n"
                               u"Polyline: click the corners. The area shows in the "
                               u"status bar (bottom left) as you go. Press Esc or "
                               u"click the first corner to finish.",
                       options=[OPT_RECT, OPT_POLY, "Cancel"])
    if mode not in (OPT_RECT, OPT_POLY):
        return
    min_len = doc.Application.ShortCurveTolerance
    while True:
        sketch = Sketch(doc, uidoc, view)
        try:
            if not sketch.start():
                forms.alert(u"Couldn't set a work plane in this view (is it "
                            u"owned by another user?). Try another view.",
                            title=TITLE)
                return
            if mode == OPT_RECT:
                rect = pick_rectangle(sketch, min_len)
                if rect is None:
                    return
                if rect == RETRY:
                    continue
                corners, w, h = rect
                area, perim = polygon_area_perimeter(view, corners)
                text = u"Area: {}\nSize: {} × {}\nPerimeter: {}".format(
                    sqm(area), metres(w), metres(h), metres(perim))
            else:
                corners, clicked = pick_polyline(sketch, min_len)
                if corners is None:
                    if clicked:
                        forms.alert(u"Only {} corner(s) clicked. A shape needs at "
                                    u"least 3, so nothing was measured."
                                    .format(clicked), title=TITLE)
                    return
                area, perim = polygon_area_perimeter(view, corners)
                text = u"Area: {}\nPerimeter: {}\n{} corners".format(
                    sqm(area), metres(perim), len(corners))
            # Shown while the preview is still on screen.
            choice = _result_dialog(text)
        finally:
            sketch.close()
        if choice == "Copy area":
            copy(area_number(area))
        if choice != "Measure again":
            return


# --- Entry point ---------------------------------------------------------------
def run():
    from pyrevit import revit
    doc, uidoc = revit.doc, revit.uidoc
    view = doc.ActiveView
    ids = list(uidoc.Selection.GetElementIds())
    summed = sum_selection(doc, ids) if ids else None
    if summed is None or report_selection(summed):
        measure_by_drawing(doc, uidoc, view)
