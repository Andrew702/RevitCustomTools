# -*- coding: utf-8 -*-
"""Advanced Filter logic, with no UI.

    collect(doc, uidoc, scope)   -> elements in the selection / view / project
    Dataset(doc, elements)       -> one row per element (category, family,
                                    type) plus lazily read property values
    PROPS / PROP_BY_KEY          -> the property registry (sizes, length, ...)
    Rule                         -> one "property op value" condition
    parse_length / fmt_length    -> project display units <-> internal feet
    load_presets / save_presets  -> JSON presets shared across projects

Performance notes:
- Category filtering happens inside FilteredElementCollector (native code).
- Type names are read once per type, never once per element.
- A property is read from the elements only the first time a rule uses it.
  After that, every recount works on cached Python lists.

To add a filterable property, append a Prop to PROPS. Its getter takes
(element, element_type) and returns feet (kind "length"), a string (kind
"text") or None when the element doesn't have that property.
"""
from __future__ import print_function

import io
import json
import os
import re

import clr
import System
from System.Collections.Generic import List

from pyrevit import DB

import mepalign_core as core

SCOPE_SELECTION = "selection"
SCOPE_VIEW = "view"
SCOPE_PROJECT = "project"

LARGE_SCOPE = 30000              # ask before reading more elements than this
DEFAULT_TOL = core.TOL           # 0.5 mm, for "=" / "!=" on lengths
NO_TYPE = u"(no type)"

# Model categories that only add noise to a whole-view / whole-project scope.
_SKIP_CATEGORIES = ("OST_Cameras", "OST_SketchLines", "OST_Elev",
                    "OST_Viewers", "OST_SectionBox", "OST_IOSModelGroups",
                    "OST_RvtLinks")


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
    return [el for el in col if el.Category is not None]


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
# Property registry
# --------------------------------------------------------------------------
def _bip(name):
    return getattr(DB.BuiltInParameter, name, None)


def _double(p):
    if p is None or not p.HasValue or p.StorageType != DB.StorageType.Double:
        return None
    return p.AsDouble()


def _first_double(el, el_type, bips, names):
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


def get_width(el, el_type):
    return _first_double(el, el_type, _WIDTH, ("Width", "Duct Width"))


def get_height(el, el_type):
    return _first_double(el, el_type, _HEIGHT, ("Height", "Duct Height"))


def get_diameter(el, el_type):
    return _first_double(el, el_type, _DIAM,
                         ("Diameter", "Nominal Diameter", "Duct Diameter"))


def get_length(el, el_type):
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


def get_size(el, el_type):
    if _SIZE is None:
        return None
    p = el.get_Parameter(_SIZE)
    if p is None or not p.HasValue:
        return None
    s = p.AsString()
    return s if s else None


class Prop(object):
    def __init__(self, key, label, kind, getter, hint=u""):
        self.key = key
        self.label = label
        self.kind = kind            # "length" | "text"
        self.getter = getter
        self.hint = hint


PROPS = [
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
]
PROP_BY_KEY = dict((p.key, p) for p in PROPS)

LENGTH_OPS = [u"=", u"≠", u"<", u"≤", u">", u"≥", u"between"]
TEXT_OPS = [u"is", u"is not", u"contains", u"doesn't contain"]


def ops_for(prop):
    return LENGTH_OPS if prop.kind == "length" else TEXT_OPS


# --------------------------------------------------------------------------
# Dataset
# --------------------------------------------------------------------------
class Dataset(object):
    """Rows for the scoped elements. Index i means elements[i]."""

    def __init__(self, doc, elements):
        self.doc = doc
        self.elements = []
        self.ids = []
        self.keys = []              # (category, family, type) per row
        self.types = []             # ElementType or None per row
        self._values = {}           # prop key -> list of values per row
        type_cache = {}             # type id int -> (family, type, ElementType)
        for el in elements:
            cat = el.Category
            if cat is None:
                continue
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
            self.elements.append(el)
            self.ids.append(el.Id)
            self.keys.append((cat.Name, info[0], info[1]))
            self.types.append(info[2])

    def __len__(self):
        return len(self.elements)

    def values(self, prop_key):
        """Value of a property for every row (read once, then cached)."""
        vals = self._values.get(prop_key)
        if vals is None:
            getter = PROP_BY_KEY[prop_key].getter
            vals = []
            for el, t in zip(self.elements, self.types):
                try:
                    vals.append(getter(el, t))
                except Exception:
                    vals.append(None)
            self._values[prop_key] = vals
        return vals

    def tree(self):
        """{category: {family: {type: count}}}"""
        out = {}
        for cat, fam, typ in self.keys:
            fams = out.setdefault(cat, {})
            types = fams.setdefault(fam, {})
            types[typ] = types.get(typ, 0) + 1
        return out

    def rule_mask(self, rules):
        """(list of bools per row, {rule index: rows with no value})."""
        mask = [True] * len(self.elements)
        missing = {}
        for ri, rule in enumerate(rules):
            vals = self.values(rule.prop.key)
            miss = 0
            for i, v in enumerate(vals):
                if not mask[i]:
                    continue
                if v is None:
                    miss += 1
                    mask[i] = False
                elif not rule.test(v):
                    mask[i] = False
            if miss:
                missing[ri] = miss
        return mask, missing

    def distinct(self, prop_key, rows):
        """[(value, count)] for the given rows, sorted, None left out.

        Lengths that differ by less than 0.01 mm are merged.
        """
        vals = self.values(prop_key)
        counts = {}
        for i in rows:
            v = vals[i]
            if v is None:
                continue
            k = round(v / core.MM, 2) if isinstance(v, float) else v
            if k in counts:
                counts[k][1] += 1
            else:
                counts[k] = [v, 1]
        return [tuple(counts[k]) for k in sorted(counts)]


# --------------------------------------------------------------------------
# Rules
# --------------------------------------------------------------------------
class Rule(object):
    """prop op a [and b]. Lengths are in feet; tol applies to = and !=."""

    def __init__(self, prop, op, a, b=None, tol=DEFAULT_TOL):
        self.prop = prop
        self.op = op
        self.a = a
        self.b = b
        self.tol = tol if tol is not None else DEFAULT_TOL
        if prop.kind == "text":
            self._a_low = (a or u"").lower()

    def test(self, v):
        op = self.op
        if self.prop.kind == "text":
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
            return abs(v - a) <= self.tol
        if op == u"≠":
            return abs(v - a) > self.tol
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
# Units
# --------------------------------------------------------------------------
_COUNT_SUFFIX = re.compile(r"\s*\(\d+\)\s*$")


def fmt_length(doc, feet):
    try:
        return DB.UnitFormatUtils.Format(doc.GetUnits(), DB.SpecTypeId.Length,
                                         feet, False)
    except Exception:
        return u"{:g} mm".format(round(core.to_mm(feet), 2))


def parse_length(doc, text):
    """Feet from text typed in project units ("300", "300 mm", "1'-0\""),
    or None. A trailing "  (42)" count from the value list is ignored."""
    text = _COUNT_SUFFIX.sub(u"", text or u"").strip()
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


def clean_text(text):
    return _COUNT_SUFFIX.sub(u"", text or u"").strip()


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
