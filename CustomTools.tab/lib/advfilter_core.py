# -*- coding: utf-8 -*-
"""Advanced Filter logic, with no UI.

    collect(doc, uidoc, scope)   -> elements in the selection / view / project
    Dataset(doc, elements)       -> one row per element (category, family,
                                    type) plus lazily read property values
    PROPS / PROP_BY_KEY          -> the property registry (sizes, length,
                                    orientation, level, elevation, ...)
    Rule                         -> one "property op value" condition
    parse_length / fmt_length    -> project display units <-> internal feet
    load_presets / save_presets  -> JSON presets shared across projects
    Timer                        -> phase timings for Ctrl+Click debug runs

Performance notes:
- Category filtering happens inside FilteredElementCollector (native code).
- Type and category names are read once per type / category, not per element.
- A property is read from the elements only the first time a rule uses it.
  After that, every recount works on cached Python lists.
- Rows are indexed by (category, family, type), so ticking tree entries
  never scans every row.

To add a filterable property, append a Prop to PROPS. Its getter takes
(element, element_type, ctx) and returns:
  kind "length" -> feet, kind "angle" -> degrees, kind "text" -> a string,
or None when the element doesn't have that property. `ctx` is the Dataset's
Context (doc, Project Base Point elevation, level-name and bounding-box caches).
"""
from __future__ import print_function

import io
import json
import math
import os
import re
import time

import clr
import System
from System.Collections.Generic import List

from pyrevit import DB

import mepalign_core as core

SCOPE_SELECTION = "selection"
SCOPE_VIEW = "view"
SCOPE_PROJECT = "project"

LARGE_SCOPE = 30000              # ask before reading more elements than this
DEFAULT_TOL = core.TOL           # 0.5 mm, for lengths
DEFAULT_ANGLE_TOL = 1.0          # degrees, for angles
FLAT_DEG = 0.5                   # slope at or below this = Horizontal
UPRIGHT_DEG = 89.5               # slope at or above this = Vertical
NO_TYPE = u"(no type)"

# Model categories that only add noise to a whole-view / whole-project scope.
_SKIP_CATEGORIES = ("OST_Cameras", "OST_SketchLines", "OST_Elev",
                    "OST_Viewers", "OST_SectionBox", "OST_IOSModelGroups",
                    "OST_RvtLinks")


# --------------------------------------------------------------------------
# Timings (Ctrl+Click = pyRevit debug mode)
# --------------------------------------------------------------------------
class Timer(object):
    """Collects (label, seconds) laps. Does nothing when disabled."""

    def __init__(self, enabled=False):
        self.enabled = enabled
        self.laps = []
        self._t = time.time()

    def restart(self):
        self._t = time.time()

    def lap(self, label):
        if not self.enabled:
            return
        now = time.time()
        self.laps.append((label, now - self._t))
        self._t = now

    def lines(self):
        return [u"{:>8.3f} s  {}".format(sec, label) for label, sec in self.laps]


# --------------------------------------------------------------------------
# Scope
# --------------------------------------------------------------------------
def _model_category_filter(doc):
    skip = set()
    for name in _SKIP_CATEGORIES:
        bic = getattr(DB.BuiltInCategory, name, None)
        if bic is not None:
            skip.add(core.eid_int(DB.ElementId(bic)))
    ids = List[DB.ElementId]()
    for cat in doc.Settings.Categories:
        if cat.CategoryType != DB.CategoryType.Model:
            continue
        if core.eid_int(cat.Id) in skip:
            continue
        ids.Add(cat.Id)
    return DB.ElementMulticategoryFilter(ids)


def scope_collector(doc, uidoc, scope):
    """FilteredElementCollector for the scope, or None if it is empty."""
    if scope == SCOPE_SELECTION:
        ids = uidoc.Selection.GetElementIds()
        if ids.Count == 0:
            return None
        # Keep annotation too: if the user selected tags, filter tags.
        return (DB.FilteredElementCollector(doc, ids)
                .WhereElementIsNotElementType())
    if scope == SCOPE_VIEW:
        col = DB.FilteredElementCollector(doc, doc.ActiveView.Id)
    else:
        col = DB.FilteredElementCollector(doc)
    return (col.WhereElementIsNotElementType()
            .WherePasses(_model_category_filter(doc)))


def scope_count(doc, uidoc, scope):
    col = scope_collector(doc, uidoc, scope)
    return col.GetElementCount() if col is not None else 0


def collect(doc, uidoc, scope):
    col = scope_collector(doc, uidoc, scope)
    if col is None:
        return []
    return list(col)


# --------------------------------------------------------------------------
# Names
# --------------------------------------------------------------------------
def get_type_name(t):
    p = t.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM)
    if p and p.AsString():
        return p.AsString()
    try:
        return t.Name
    except Exception:
        return DB.Element.Name.GetValue(t)


def get_family_name(t):
    p = t.get_Parameter(DB.BuiltInParameter.SYMBOL_FAMILY_NAME_PARAM)
    if p and p.AsString():
        return p.AsString()
    try:
        return t.FamilyName or u"-"
    except Exception:
        return u"-"


# --------------------------------------------------------------------------
# Context shared by the getters of one Dataset
# --------------------------------------------------------------------------
class Context(object):
    def __init__(self, doc):
        self.doc = doc
        self._levels = {}
        self._bboxes = {}
        self._pbp_z = None

    @property
    def pbp_z(self):
        """Project Base Point elevation (internal feet), read once."""
        if self._pbp_z is None:
            try:
                self._pbp_z = DB.BasePoint.GetProjectBasePoint(self.doc).Position.Z
            except Exception:
                self._pbp_z = 0.0
        return self._pbp_z

    def level_name(self, level_id):
        if level_id is None:
            return None
        k = core.eid_int(level_id)
        if k < 0:
            return None
        if k not in self._levels:
            lvl = self.doc.GetElement(level_id)
            self._levels[k] = lvl.Name if lvl is not None else None
        return self._levels[k]

    def bbox_z(self, el):
        """(min Z, max Z) of the model bounding box, or None. Cached, so
        top and bottom elevation rules share one read."""
        k = core.eid_int(el.Id)
        if k not in self._bboxes:
            bb = el.get_BoundingBox(None)
            self._bboxes[k] = (bb.Min.Z, bb.Max.Z) if bb is not None else None
        return self._bboxes[k]


# --------------------------------------------------------------------------
# Property getters
# --------------------------------------------------------------------------
def _bip(name):
    return getattr(DB.BuiltInParameter, name, None)


def _double(p):
    if p is None or not p.HasValue or p.StorageType != DB.StorageType.Double:
        return None
    return p.AsDouble()


def _first_double(el, el_type, bips, names=()):
    """First value among built-in params, then named instance / type params.

    Named params only count when they hold a number: a text "Width" on some
    family is ignored rather than misread.
    """
    for b in bips:
        if b is None:
            continue
        v = _double(el.get_Parameter(b))
        if v is not None:
            return v
    for name in names:
        v = _double(el.LookupParameter(name))
        if v is not None:
            return v
        if el_type is not None:
            v = _double(el_type.LookupParameter(name))
            if v is not None:
                return v
    return None


_WIDTH = [_bip("RBS_CURVE_WIDTH_PARAM"), _bip("RBS_CABLETRAY_WIDTH_PARAM")]
_HEIGHT = [_bip("RBS_CURVE_HEIGHT_PARAM"), _bip("RBS_CABLETRAY_HEIGHT_PARAM")]
_DIAM = [_bip("RBS_CURVE_DIAMETER_PARAM"), _bip("RBS_PIPE_DIAMETER_PARAM"),
         _bip("RBS_CONDUIT_DIAMETER_PARAM")]
_LENGTH = _bip("CURVE_ELEM_LENGTH")
_SIZE = _bip("RBS_CALCULATED_SIZE")
_OFFSET = [_bip("RBS_OFFSET_PARAM"), _bip("INSTANCE_ELEVATION_PARAM"),
           _bip("INSTANCE_FREE_HOST_OFFSET_PARAM"), _bip("WALL_BASE_OFFSET")]
_LEVEL_PARAMS = [_bip("RBS_START_LEVEL_PARAM"), _bip("FAMILY_LEVEL_PARAM"),
                 _bip("INSTANCE_REFERENCE_LEVEL_PARAM"),
                 _bip("SCHEDULE_LEVEL_PARAM"), _bip("WALL_BASE_CONSTRAINT")]


def get_width(el, el_type, ctx):
    return _first_double(el, el_type, _WIDTH, ("Width", "Duct Width"))


def get_height(el, el_type, ctx):
    return _first_double(el, el_type, _HEIGHT, ("Height", "Duct Height"))


def get_diameter(el, el_type, ctx):
    return _first_double(el, el_type, _DIAM,
                         ("Diameter", "Nominal Diameter", "Duct Diameter"))


def get_length(el, el_type, ctx):
    v = _double(el.get_Parameter(_LENGTH)) if _LENGTH is not None else None
    if v is not None:
        return v
    loc = el.Location
    if isinstance(loc, DB.LocationCurve):
        try:
            return loc.Curve.Length
        except Exception:
            return None
    return None


def get_size(el, el_type, ctx):
    if _SIZE is None:
        return None
    p = el.get_Parameter(_SIZE)
    if p is None or not p.HasValue:
        return None
    s = p.AsString()
    return s if s else None


# -- orientation -------------------------------------------------------------
def _curve_dir(el):
    """Unit start->end direction of a location curve (chord for arcs)."""
    loc = el.Location
    if not isinstance(loc, DB.LocationCurve):
        return None
    c = loc.Curve
    v = c.GetEndPoint(1).Subtract(c.GetEndPoint(0))
    if v.GetLength() < 1e-9:
        return None
    return v.Normalize()


def _slope_deg(d):
    return math.degrees(math.asin(min(1.0, abs(d.Z))))


def plan_angle(vec, period):
    """Angle of a vector in plan, from project X (east), counter-clockwise,
    wrapped into [0, period). None if the vector is vertical."""
    v = core.flatten(vec)
    if v is None:
        return None
    a = round(math.degrees(math.atan2(v.Y, v.X)), 6) % period
    return 0.0 if a >= period - 1e-6 else a


def get_orientation(el, el_type, ctx):
    d = _curve_dir(el)
    if d is None:
        return None
    s = _slope_deg(d)
    if s <= FLAT_DEG:
        return u"Horizontal"
    if s >= UPRIGHT_DEG:
        return u"Vertical"
    return u"Sloped"


def get_slope(el, el_type, ctx):
    d = _curve_dir(el)
    return _slope_deg(d) if d is not None else None


def get_direction(el, el_type, ctx):
    d = _curve_dir(el)
    if d is None or _slope_deg(d) >= UPRIGHT_DEG:
        return None
    return plan_angle(d, 180.0)


def get_rotation(el, el_type, ctx):
    if not isinstance(el, DB.FamilyInstance):
        return None
    try:
        return plan_angle(el.HandOrientation, 360.0)
    except Exception:
        return None


def get_mirrored(el, el_type, ctx):
    if not isinstance(el, DB.FamilyInstance):
        return None
    return u"Yes" if el.Mirrored else u"No"


# -- level and elevation -----------------------------------------------------
def get_level(el, el_type, ctx):
    lid = el.LevelId
    if lid is not None and core.eid_int(lid) > 0:
        return ctx.level_name(lid)
    rl = getattr(el, "ReferenceLevel", None)      # MEP curves
    if rl is not None:
        return rl.Name
    for b in _LEVEL_PARAMS:
        if b is None:
            continue
        p = el.get_Parameter(b)
        if p is not None and p.StorageType == DB.StorageType.ElementId:
            name = ctx.level_name(p.AsElementId())
            if name:
                return name
    return None


def get_offset(el, el_type, ctx):
    return _first_double(el, el_type, _OFFSET)


def get_elev_mid(el, el_type, ctx):
    loc = el.Location
    if isinstance(loc, DB.LocationCurve):
        c = loc.Curve
        z = (c.GetEndPoint(0).Z + c.GetEndPoint(1).Z) * 0.5
    elif isinstance(loc, DB.LocationPoint):
        z = loc.Point.Z
    else:
        return None
    return z - ctx.pbp_z


def get_elev_top(el, el_type, ctx):
    zz = ctx.bbox_z(el)
    return zz[1] - ctx.pbp_z if zz is not None else None


def get_elev_bottom(el, el_type, ctx):
    zz = ctx.bbox_z(el)
    return zz[0] - ctx.pbp_z if zz is not None else None


# --------------------------------------------------------------------------
# Property registry
# --------------------------------------------------------------------------
_COUNT_SUFFIX = re.compile(r"\s*\(\d+\)\s*$")


def clean_text(text):
    return _COUNT_SUFFIX.sub(u"", text or u"").strip()


def fmt_length(doc, feet):
    try:
        return DB.UnitFormatUtils.Format(doc.GetUnits(), DB.SpecTypeId.Length,
                                         feet, False)
    except Exception:
        return u"{:g} mm".format(round(core.to_mm(feet), 2))


def parse_length(doc, text):
    """Feet from text typed in project units ("300", "300 mm", "1'-0\""),
    or None. A trailing "  (42)" count from the value list is ignored."""
    text = clean_text(text)
    if not text:
        return None
    ref = clr.Reference[System.Double]()
    try:
        if DB.UnitFormatUtils.TryParse(doc.GetUnits(), DB.SpecTypeId.Length,
                                       text, ref):
            return ref.Value
    except Exception:
        pass
    return None


def fmt_angle(doc, deg):
    return u"{:g}°".format(round(deg, 2))


def parse_angle(doc, text):
    """Degrees from "45", "45°" or "45 deg", or None."""
    text = clean_text(text).lower().replace(u"°", u"")
    text = text.replace(u"degrees", u"").replace(u"deg", u"").strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


class Prop(object):
    def __init__(self, key, label, kind, getter, hint=u"", period=None):
        self.key = key
        self.label = label
        self.kind = kind            # "length" | "angle" | "text"
        self.getter = getter
        self.hint = hint
        self.period = period        # 180 / 360 for wrapping angles

    @property
    def numeric(self):
        return self.kind in ("length", "angle")

    @property
    def default_tol(self):
        if self.kind == "angle":
            return DEFAULT_ANGLE_TOL
        return DEFAULT_TOL if self.kind == "length" else None

    def parse(self, doc, text):
        if self.kind == "length":
            return parse_length(doc, text)
        if self.kind == "angle":
            return parse_angle(doc, text)
        return clean_text(text) or None

    def fmt(self, doc, v):
        if self.kind == "length":
            return fmt_length(doc, v)
        if self.kind == "angle":
            return fmt_angle(doc, v)
        return v

    def bucket(self, v):
        """Key that merges values the user can't tell apart."""
        if self.kind == "length":
            return round(v / core.MM, 2)
        if self.kind == "angle":
            return round(v, 2)
        return v


PROPS = [
    # -- size
    Prop("width", u"Width", "length", get_width,
         u"Rectangular duct / cable tray width, or a family's Width parameter"),
    Prop("height", u"Height", "length", get_height,
         u"Rectangular duct / cable tray height, or a family's Height parameter"),
    Prop("diameter", u"Diameter", "length", get_diameter,
         u"Round duct, pipe (nominal) or conduit diameter"),
    Prop("length", u"Length", "length", get_length,
         u"Length of ducts, pipes, conduits, trays, walls, beams..."),
    Prop("size", u"Size (text)", "text", get_size,
         u"Revit's Size value, e.g. 300x200 or 100ø"),
    # -- orientation
    Prop("orientation", u"Orientation", "text", get_orientation,
         u"Linear elements: Horizontal (slope ≤ {}°), Vertical "
         u"(≥ {}°) or Sloped".format(FLAT_DEG, UPRIGHT_DEG)),
    Prop("slope", u"Slope angle", "angle", get_slope,
         u"Linear elements: degrees from horizontal (0 = flat, 90 = vertical)"),
    Prop("direction", u"Plan direction", "angle", get_direction,
         u"Linear elements: run direction in plan, 0–180° from "
         u"project east, counter-clockwise (0 = east-west, 90 = north-south)",
         period=180.0),
    Prop("rotation", u"Rotation in plan", "angle", get_rotation,
         u"Family instances: angle of the instance's left-right axis in plan, "
         u"0–360° from project east (0 = as placed unrotated)",
         period=360.0),
    Prop("mirrored", u"Mirrored", "text", get_mirrored,
         u"Family instances: Yes or No"),
    # -- level and elevation
    Prop("level", u"Level", "text", get_level,
         u"Reference / base level name"),
    Prop("offset", u"Offset from level", "length", get_offset,
         u"MEP Middle Elevation, family Elevation from Level, wall Base Offset"),
    Prop("elev_mid", u"Elevation: middle", "length", get_elev_mid,
         u"Centre-line / insertion point height above the Project Base Point"),
    Prop("elev_top", u"Elevation: top", "length", get_elev_top,
         u"Top of the element's bounding box, above the Project Base Point"),
    Prop("elev_bottom", u"Elevation: bottom", "length", get_elev_bottom,
         u"Bottom of the element's bounding box, above the Project Base Point"),
]
PROP_BY_KEY = dict((p.key, p) for p in PROPS)

NUM_OPS = [u"=", u"≠", u"<", u"≤", u">", u"≥", u"between"]
LENGTH_OPS = NUM_OPS            # old name
TEXT_OPS = [u"is", u"is not", u"contains", u"doesn't contain"]


def ops_for(prop):
    return NUM_OPS if prop.numeric else TEXT_OPS


# --------------------------------------------------------------------------
# Dataset
# --------------------------------------------------------------------------
class Dataset(object):
    """Rows for the scoped elements. Index i means elements[i]."""

    def __init__(self, doc, elements, timer=None):
        self.doc = doc
        self.ctx = Context(doc)
        self.timer = timer or Timer(False)
        self.elements = []
        self.ids = []
        self.keys = []              # (category, family, type) per row
        self.types = []             # ElementType or None per row
        self.rows_by_key = {}       # (category, family, type) -> [rows]
        self._values = {}           # prop key -> list of values per row
        type_cache = {}             # type id int -> (family, type, ElementType)
        cat_names = {}              # category id int -> name
        for el in elements:
            cat = el.Category
            if cat is None:
                continue
            ckey = core.eid_int(cat.Id)
            cname = cat_names.get(ckey)
            if cname is None:
                cname = cat_names[ckey] = cat.Name
            tid = el.GetTypeId()
            tkey = core.eid_int(tid)
            info = type_cache.get(tkey)
            if info is None:
                t = doc.GetElement(tid) if tkey > 0 else None
                if t is None:
                    info = (NO_TYPE, NO_TYPE, None)
                else:
                    info = (get_family_name(t), get_type_name(t), t)
                type_cache[tkey] = info
            key = (cname, info[0], info[1])
            row = len(self.elements)
            self.elements.append(el)
            self.ids.append(el.Id)
            self.keys.append(key)
            self.types.append(info[2])
            rows = self.rows_by_key.get(key)
            if rows is None:
                self.rows_by_key[key] = [row]
            else:
                rows.append(row)

    def __len__(self):
        return len(self.elements)

    def values(self, prop_key):
        """Value of a property for every row (read once, then cached)."""
        vals = self._values.get(prop_key)
        if vals is None:
            self.timer.restart()
            getter = PROP_BY_KEY[prop_key].getter
            ctx = self.ctx
            vals = []
            for el, t in zip(self.elements, self.types):
                try:
                    vals.append(getter(el, t, ctx))
                except Exception:
                    vals.append(None)
            self._values[prop_key] = vals
            self.timer.lap(u"read '{}' for {} elements".format(prop_key,
                                                               len(vals)))
        return vals

    def tree(self):
        """{category: {family: {type: count}}}"""
        out = {}
        for (cat, fam, typ), rows in self.rows_by_key.items():
            out.setdefault(cat, {}).setdefault(fam, {})[typ] = len(rows)
        return out

    def rows_for(self, keys, mask=None):
        """Sorted rows of the given tree keys (and passing mask, if given)."""
        out = []
        for k in keys:
            rows = self.rows_by_key.get(k)
            if not rows:
                continue
            if mask is None:
                out.extend(rows)
            else:
                out.extend(i for i in rows if mask[i])
        out.sort()
        return out

    def rule_mask(self, rules):
        """(list of bools per row, {rule index: rows with no value})."""
        mask = [True] * len(self.elements)
        missing = {}
        for ri, rule in enumerate(rules):
            vals = self.values(rule.prop.key)
            test = rule.test
            miss = 0
            for i, v in enumerate(vals):
                if not mask[i]:
                    continue
                if v is None:
                    miss += 1
                    mask[i] = False
                elif not test(v):
                    mask[i] = False
            if miss:
                missing[ri] = miss
        return mask, missing

    def distinct(self, prop_key, rows):
        """[(value, count)] for the given rows, sorted, None left out."""
        prop = PROP_BY_KEY[prop_key]
        vals = self.values(prop_key)
        counts = {}
        for i in rows:
            v = vals[i]
            if v is None:
                continue
            k = prop.bucket(v)
            if k in counts:
                counts[k][1] += 1
            else:
                counts[k] = [v, 1]
        return [tuple(counts[k]) for k in sorted(counts)]


# --------------------------------------------------------------------------
# Rules
# --------------------------------------------------------------------------
class Rule(object):
    """prop op a [and b]. Lengths in feet, angles in degrees. tol widens
    every numeric comparison; angles with a period compare = / != around
    the circle (179.8 deg is 0.2 deg away from 0 for a 0-180 direction)."""

    def __init__(self, prop, op, a, b=None, tol=None):
        self.prop = prop
        self.op = op
        self.a = a
        self.b = b
        self.tol = tol if tol is not None else prop.default_tol
        if not prop.numeric:
            self._a_low = (a or u"").lower()

    def _diff(self, v, a):
        d = abs(v - a)
        p = self.prop.period
        if p:
            d %= p
            d = min(d, p - d)
        return d

    def test(self, v):
        op = self.op
        if not self.prop.numeric:
            s = v.lower()
            if op == u"is":
                return s == self._a_low
            if op == u"is not":
                return s != self._a_low
            if op == u"contains":
                return self._a_low in s
            return self._a_low not in s
        a = self.a
        if op == u"=":
            return self._diff(v, a) <= self.tol
        if op == u"≠":
            return self._diff(v, a) > self.tol
        if op == u"<":
            return v < a - self.tol
        if op == u"≤":
            return v <= a + self.tol
        if op == u">":
            return v > a + self.tol
        if op == u"≥":
            return v >= a - self.tol
        lo, hi = min(a, self.b), max(a, self.b)
        return lo - self.tol <= v <= hi + self.tol

    def describe(self, doc):
        p = self.prop
        if not p.numeric:
            return u'{} {} "{}"'.format(p.label, self.op, self.a)
        if self.op == u"between":
            text = u"{} between {} and {}".format(p.label, p.fmt(doc, self.a),
                                                  p.fmt(doc, self.b))
        else:
            text = u"{} {} {}".format(p.label, self.op, p.fmt(doc, self.a))
        return text + u" (±{})".format(p.fmt(doc, self.tol))

    def to_dict(self):
        return {"prop": self.prop.key, "op": self.op, "a": self.a,
                "b": self.b, "tol": self.tol}

    @staticmethod
    def from_dict(d):
        prop = PROP_BY_KEY.get(d.get("prop"))
        if prop is None or d.get("op") not in ops_for(prop):
            return None
        return Rule(prop, d["op"], d.get("a"), d.get("b"), d.get("tol"))


# --------------------------------------------------------------------------
# Presets
# --------------------------------------------------------------------------
def load_presets(path):
    if not path or not os.path.isfile(path):
        return {}
    try:
        with io.open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_presets(path, presets):
    text = json.dumps(presets, indent=2, sort_keys=True, ensure_ascii=False)
    if not isinstance(text, type(u"")):
        text = text.decode("utf-8")
    with io.open(path, "w", encoding="utf-8") as f:
        f.write(text)
