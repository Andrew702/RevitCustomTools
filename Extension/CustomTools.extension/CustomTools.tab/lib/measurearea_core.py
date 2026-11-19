# -*- coding: utf-8 -*-
"""Core logic for the "Measure Rectangle" and "Measure Polyline" buttons.

Draw a shape in the active view and get its area and perimeter:
- Rectangle: 2 clicks on opposite corners.
- Polyline: click the corners; Esc or click corner 1 to finish. Area and
  perimeter show in the status bar while you draw.
The result shows in a dialog ("Measure again" repeats the same shape).

Preview lines (and a temporary work plane, only when the view has no usable
one) live inside a TransactionGroup that is always rolled back: nothing stays
in the model and nothing goes on Undo. The view itself is left alone when it
already has a work plane in its own plane: changing the view's work plane makes
Revit redraw the whole view on set AND on rollback, which froze heavy models
for several seconds after the result dialog closed.

Revit 2025 + pyRevit, IronPython 2.7 compatible. Internal units are feet.
"""
from __future__ import print_function

import time

from pyrevit import revit, DB, forms, script
from Autodesk.Revit.UI.Selection import ObjectSnapTypes
from Autodesk.Revit.Exceptions import OperationCanceledException

TITLE = "Measure Area"

SNAPS = (ObjectSnapTypes.Endpoints | ObjectSnapTypes.Intersections |
         ObjectSnapTypes.Midpoints | ObjectSnapTypes.Nearest |
         ObjectSnapTypes.Perpendicular | ObjectSnapTypes.Centers |
         ObjectSnapTypes.Quadrants)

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
    """Preview lines (and a work plane if needed) that are always rolled back.
    The TransactionGroup starts only on the first change, so a cancelled pick
    leaves nothing to roll back."""

    def __init__(self, doc, uidoc, view):
        self.doc, self.uidoc, self.view = doc, uidoc, view
        self.group = DB.TransactionGroup(doc, TITLE)

    def _tx(self, name, action):
        if not self.group.HasStarted():
            self.group.Start()
        return _run_tx(self.doc, name, action)

    def start(self):
        """Returns False if no usable work plane could be set."""
        t0 = time.time()
        doc, view = self.doc, self.view
        if _plane_ok(view):
            logger.debug("Measure Area: view work plane reused (%.3f s)",
                         time.time() - t0)
            return True

        # No plane, or one off the view's plane: use our own in the view's
        # plane, so picked points never land on some unrelated work plane.
        def set_plane():
            view.SketchPlane = DB.SketchPlane.Create(doc, view_plane(view))

        ok = self._tx(TITLE + " - work plane", set_plane)
        logger.debug("Measure Area: temporary work plane set=%s (%.3f s)",
                     ok, time.time() - t0)
        if ok:
            return True
        # e.g. a workshared view owned by someone else: keep its own plane.
        return view.SketchPlane is not None

    def draw(self, segments, remove=None):
        """Draws (a, b) preview segments and deletes the ids in `remove`.
        Returns the new ids, one per segment (None where a line failed)."""
        t0 = time.time()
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

        if not self._tx(TITLE + " - preview", action):
            ids = [None] * len(segments)    # preview only; measuring still works
        self.uidoc.RefreshActiveView()
        logger.debug("Measure Area: preview draw (%d segs) %.3f s",
                     len(segments), time.time() - t0)
        return ids

    def close(self):
        t0 = time.time()
        try:
            if self.group.HasStarted() and not self.group.HasEnded():
                self.group.RollBack()
        except Exception as ex:
            logger.warning("Measure Area: could not roll back preview: %s", ex)
        logger.debug("Measure Area: rollback %.3f s", time.time() - t0)


def _plane_ok(view):
    """True if the view already has a work plane lying in the view's plane
    (normal plans have their level's plane), so it can be used as is."""
    sp = view.SketchPlane
    if sp is None:
        return False
    try:
        have, want = sp.GetPlane(), view_plane(view)
    except Exception:
        return False
    if abs(have.Normal.DotProduct(want.Normal)) < 1.0 - 1e-9:
        return False
    # Same plane: origins are within a hair of each other along the normal.
    return abs((have.Origin - want.Origin).DotProduct(want.Normal)) < 1e-6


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


# --- Drawing a shape ----------------------------------------------------------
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


def _poly_prompt(view, points, prefix=TITLE):
    n = len(points)
    if n == 0:
        return u"{}: click corner 1  |  Esc to cancel".format(prefix)
    if n < 3:
        _, length = polygon_area_perimeter(view, points, closed=False)
        return u"{}: click corner {}  |  length {}  |  Esc to cancel".format(
            prefix, n + 1, metres(length))
    area, perim = polygon_area_perimeter(view, points)
    return (u"{}: corner {}  |  AREA {}  |  perimeter {}  |  "
            u"Esc or click corner 1 to finish".format(prefix, n + 1, sqm(area), metres(perim)))


def pick_polyline(sketch, min_len, prefix=TITLE):
    """Returns (corners, n_clicked). corners is None if fewer than 3.
    prefix: status-bar prompt title (other tools reuse this)."""
    uidoc, view = sketch.uidoc, sketch.view
    points = []
    closing = None
    while True:
        p = _pick(uidoc, _poly_prompt(view, points, prefix))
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


def measure_by_drawing(doc, uidoc, view, mode):
    """mode: OPT_RECT or OPT_POLY."""
    if not isinstance(view, DRAW_VIEWS):
        forms.alert("Measuring works in plan, ceiling, section, elevation "
                    "and drafting views.\nOpen one of those and try again.",
                    title=TITLE)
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
def run(mode):
    """mode: OPT_RECT (Measure Rectangle) or OPT_POLY (Measure Polyline)."""
    # Read here, not at import: lib modules are cached between clicks.
    doc, uidoc = revit.doc, revit.uidoc
    measure_by_drawing(doc, uidoc, doc.ActiveView, mode)
