# -*- coding: utf-8 -*-
"""Conditions for the Advanced Filter: "parameter / operator / value" rules,
like Revit view filters, evaluated on a list of element ids.

Parameters are grouped by name and storage: every family has its own
"Width" (its own parameter id), but the user means one "Width". A rule
checks whichever of those ids each element carries.

Rules run natively through ElementParameterFilter (ParameterFilterRuleFactory),
one FilteredElementCollector pass per parameter id. Found in Revit 2025:
- equals / greater / less on a type parameter do match the instances, but
  "has (no) value" don't, so type parameters run on the distinct types and
  instances whose type passed are kept;
- "does not equal" (and the other negative rules) also pass elements that
  don't have the parameter at all, so a negative rule is evaluated as
  "carries the parameter" minus "passes the positive rule";
- ids that aren't a ParameterElement (rare) are read by name in Python.

Everything handed back to the window is plain Python data (ints, strings,
floats). No Element objects are kept between calls.
"""
from __future__ import print_function

import math
from collections import OrderedDict

from System import Enum, Int64
from System.Collections.Generic import List

from pyrevit import DB

from mepalign_core import eid_int, MM

S_STRING = "String"
S_DOUBLE = "Double"
S_INTEGER = "Integer"
S_ID = "ElementId"

MODE_ALL = "all"
MODE_ANY = "any"

OP_LABELS = OrderedDict([
    ("eq", u"equals"),
    ("ne", u"does not equal"),
    ("gt", u"is greater than"),
    ("ge", u"is greater than or equal to"),
    ("lt", u"is less than"),
    ("le", u"is less than or equal to"),
    ("contains", u"contains"),
    ("not_contains", u"does not contain"),
    ("begins", u"begins with"),
    ("not_begins", u"does not begin with"),
    ("ends", u"ends with"),
    ("not_ends", u"does not end with"),
    ("has", u"has a value"),
    ("has_not", u"has no value"),
])
NO_VALUE_OPS = ("has", "has_not")
# Negative op -> the positive op it is the opposite of.
_NEGATIVE = {"ne": "eq", "not_contains": "contains",
             "not_begins": "begins", "not_ends": "ends"}
_CARRY = "carry"            # internal op: the element has the parameter

_OPS_BY_STORAGE = {
    S_STRING: ("eq", "ne", "contains", "not_contains", "begins", "not_begins",
               "ends", "not_ends", "has", "has_not"),
    S_DOUBLE: ("eq", "ne", "gt", "ge", "lt", "le", "has", "has_not"),
    S_INTEGER: ("eq", "ne", "gt", "ge", "lt", "le", "has", "has_not"),
    S_ID: ("eq", "ne", "has", "has_not"),
}

_F = DB.ParameterFilterRuleFactory
_FACTORY = {
    "eq": _F.CreateEqualsRule,
    "gt": _F.CreateGreaterRule, "ge": _F.CreateGreaterOrEqualRule,
    "lt": _F.CreateLessRule, "le": _F.CreateLessOrEqualRule,
    "contains": _F.CreateContainsRule,
    "begins": _F.CreateBeginsWithRule,
    "ends": _F.CreateEndsWithRule,
}

LENGTH_TOL = 0.5 * MM
OTHER_TOL = 1e-6
MAX_VALUES = 300
INT_MIN, INT_MAX = -2 ** 31, 2 ** 31 - 1


# --------------------------------------------------------------------------
# Parameters
# --------------------------------------------------------------------------
class _PidUse(object):
    """Where one parameter id was seen."""

    def __init__(self, native):
        self.native = native      # Revit can build a filter rule for it
        self.inst = False         # seen on instances
        self.type = False         # seen on types


class ParamInfo(object):
    """A parameter name (one or more parameter ids). Plain data only."""

    def __init__(self, key, name, storage, spec):
        self.key = key            # "<name>|<storage>"
        self.name = name
        self.storage = storage    # S_STRING / S_DOUBLE / S_INTEGER / S_ID
        self.spec = spec          # ForgeTypeId.TypeId string, or ""
        self.pids = {}            # int parameter id -> _PidUse

    @property
    def on_inst(self):
        return any(u.inst for u in self.pids.values())

    @property
    def on_type(self):
        return any(u.type for u in self.pids.values())

    @property
    def label(self):
        if self.on_type and not self.on_inst:
            return u"{}  [type]".format(self.name)
        return self.name


def ops_for(info):
    """[(op key, label)] that make sense for the parameter's storage."""
    return [(op, OP_LABELS[op]) for op in _OPS_BY_STORAGE.get(info.storage, ())]


def _storage_name(p):
    st = p.StorageType
    if st == DB.StorageType.String:
        return S_STRING
    if st == DB.StorageType.Double:
        return S_DOUBLE
    if st == DB.StorageType.Integer:
        return S_INTEGER
    if st == DB.StorageType.ElementId:
        return S_ID
    return None


def _spec_of(p):
    try:
        spec = p.Definition.GetDataType()
        return spec.TypeId if spec is not None else u""
    except Exception:
        return u""


def _samples(doc, ids):
    """One instance per type (and per category for untyped elements), so
    parameter discovery reads a handful of elements, not all of them."""
    seen = set()
    for eid in ids:
        el = doc.GetElement(eid)
        if el is None:
            continue
        tid = el.GetTypeId()
        if tid is not None and tid != DB.ElementId.InvalidElementId:
            key = ("t", eid_int(tid))
        else:
            key = ("c", el.Category.Name if el.Category else u"")
        if key in seen:
            continue
        seen.add(key)
        yield el, (doc.GetElement(tid) if key[0] == "t" else None)


def discover_params(doc, ids):
    """[ParamInfo] for every parameter on the elements or their types,
    sorted by name."""
    found = {}
    native_cache = {}

    def is_native(p, pid, name):
        """A built-in, or a ParameterElement that really is this parameter
        (family, project and shared parameters all have one)."""
        if pid == -1:
            return False
        if pid < 0:
            return True
        if pid not in native_cache:
            ok = False
            try:
                pe = doc.GetElement(p.Id)
                ok = (isinstance(pe, DB.ParameterElement) and
                      pe.GetDefinition() is not None and
                      pe.GetDefinition().Name == name)
            except Exception:
                ok = False
            native_cache[pid] = ok
        return native_cache[pid]

    def add(p, is_type):
        storage = _storage_name(p)
        if storage is None:
            return
        name = p.Definition.Name
        if not name:
            return
        key = u"{}|{}".format(name, storage)
        info = found.get(key)
        if info is None:
            info = ParamInfo(key, name, storage, _spec_of(p))
            found[key] = info
        pid = eid_int(p.Id)
        use = info.pids.get(pid)
        if use is None:
            use = _PidUse(is_native(p, pid, name))
            info.pids[pid] = use
        if is_type:
            use.type = True
        else:
            use.inst = True

    for el, el_type in _samples(doc, ids):
        for p in el.Parameters:
            add(p, False)
        if el_type is not None:
            for p in el_type.Parameters:
                add(p, True)

    infos = list(found.values())
    # The same name with two storages (e.g. a number and a text "Width").
    labels = {}
    for info in infos:
        labels.setdefault(info.label, []).append(info)
    for same in labels.values():
        if len(same) > 1:
            for info in same:
                info.name = u"{} ({})".format(info.name, info.storage.lower())
    infos.sort(key=lambda i: i.label.lower())
    return infos


def _param_id(pid):
    if pid < 0:
        return DB.ElementId(Enum.ToObject(DB.BuiltInParameter, pid))
    return DB.ElementId(Int64(pid))


class _ParamReader(object):
    """Reads the parameter from an element, whichever of the ids it has."""

    def __init__(self, doc, info, native_only=None):
        self.info = info
        self._getters = []        # BuiltInParameter or Definition
        self._by_name = False
        for pid, use in info.pids.items():
            if native_only is not None and use.native != native_only:
                continue
            if not use.native:
                self._by_name = True
            elif pid < 0:
                self._getters.append(Enum.ToObject(DB.BuiltInParameter, pid))
            else:
                pe = doc.GetElement(DB.ElementId(Int64(pid)))
                if isinstance(pe, DB.ParameterElement):
                    self._getters.append(pe.GetDefinition())

    def get(self, el):
        if el is None:
            return None
        for g in self._getters:
            try:
                p = el.get_Parameter(g)
            except Exception:
                p = None
            if p is not None and _storage_name(p) == self.info.storage:
                return p
        if self._by_name:
            return self._lookup(el)
        return None

    def _lookup(self, el):
        """By name: same storage, not shared preferred."""
        best = None
        try:
            params = el.GetParameters(self.info.name)
        except Exception:
            return None
        for p in params:
            if _storage_name(p) != self.info.storage:
                continue
            if not p.IsShared:
                return p
            if best is None:
                best = p
        return best


def _sources(doc, ids, info):
    """Elements (and/or their distinct types) that may carry the parameter."""
    type_ids = set()
    on_inst, on_type = info.on_inst, info.on_type
    for eid in ids:
        el = doc.GetElement(eid)
        if el is None:
            continue
        if on_inst:
            yield el
        if on_type:
            tid = el.GetTypeId()
            if tid is not None and eid_int(tid) not in type_ids:
                type_ids.add(eid_int(tid))
                t = doc.GetElement(tid)
                if t is not None:
                    yield t


def _raw_and_display(doc, p, storage):
    """(raw value, shown text) of a parameter that has a value."""
    if storage == S_STRING:
        s = p.AsString()
        return s, s
    if storage == S_DOUBLE:
        return p.AsDouble(), p.AsValueString() or u"{:g}".format(p.AsDouble())
    if storage == S_INTEGER:
        return p.AsInteger(), p.AsValueString() or u"{}".format(p.AsInteger())
    eid = p.AsElementId()
    shown = p.AsValueString()
    if not shown:
        el = doc.GetElement(eid)
        shown = getattr(el, "Name", None) or u"{}".format(eid_int(eid))
    return eid_int(eid), shown


def distinct_values(doc, ids, info):
    """OrderedDict {shown text: raw value} of the values found on the
    elements, for the value dropdown (at most MAX_VALUES).

    Doubles are rounded for display, so several raw values can share one
    text: for them the raw value is (lowest, highest) seen with that text,
    and make_rule matches the whole range."""
    reader = _ParamReader(doc, info)
    values = {}
    for src in _sources(doc, ids, info):
        p = reader.get(src)
        if p is None or not p.HasValue:
            continue
        try:
            raw, shown = _raw_and_display(doc, p, info.storage)
        except Exception:
            continue
        if not shown:
            continue
        if info.storage == S_DOUBLE:
            lo, hi = values.get(shown, (raw, raw))
            values[shown] = (min(lo, raw), max(hi, raw))
        elif shown not in values:
            if len(values) >= MAX_VALUES:
                continue
            values[shown] = raw
    if info.storage in (S_DOUBLE, S_INTEGER):
        order = sorted(values, key=lambda k: values[k])
    else:
        order = sorted(values, key=lambda k: k.lower())
    return OrderedDict((k, values[k]) for k in order)


# --------------------------------------------------------------------------
# Rules
# --------------------------------------------------------------------------
class Rule(object):
    """A checked, ready-to-run condition (plain data only)."""

    def __init__(self, info, op, value, tol, text):
        self.info = info
        self.op = op
        self.value = value        # str / float (feet) / int / int element id
        self.tol = tol
        self.text = text          # as typed, for reports

    def describe(self):
        if self.op in NO_VALUE_OPS:
            return u"{} {}".format(self.info.label, OP_LABELS[self.op])
        return u"{} {} \"{}\"".format(self.info.label, OP_LABELS[self.op],
                                      self.text)


def _measurable(spec):
    """ForgeTypeId of a spec with units, else None."""
    if not spec:
        return None
    spec_id = DB.ForgeTypeId(spec)
    try:
        return spec_id if DB.UnitUtils.IsMeasurableSpec(spec_id) else None
    except Exception:
        return None


def _try_parse(units, spec_id, text):
    """UnitFormatUtils.TryParse with the (..., out double) overload picked
    explicitly (there are two 3-input overloads)."""
    try:
        import clr
        ref = clr.Reference[float]()
        ok = DB.UnitFormatUtils.TryParse(units, spec_id, text, ref)
        return bool(ok), ref.Value
    except (ImportError, AttributeError):
        result = DB.UnitFormatUtils.TryParse(units, spec_id, text)
        return bool(result[0]), result[1]


def _parse_double(doc, spec, text):
    """Typed text -> internal units. Text in project units ("300", "300 mm",
    "1'-6\\"") for specs with units; a plain number otherwise."""
    spec_id = _measurable(spec)
    if spec_id is not None:
        ok, value = _try_parse(doc.GetUnits(), spec_id, text)
        if not ok:
            raise ValueError(text)
        value = float(value)
    else:
        value = float(text.replace(u",", u"."))
    if math.isnan(value) or math.isinf(value):
        raise ValueError(text)
    return value


_TOL_CACHE = {}


def _tolerance(info):
    """0.5 mm for anything measured in lengths (offsets, duct and pipe
    sizes...), a tiny value otherwise."""
    if info.storage != S_DOUBLE:
        return OTHER_TOL
    if info.spec not in _TOL_CACHE:
        tol = OTHER_TOL
        spec_id = _measurable(info.spec)
        if spec_id is not None:
            try:
                mm = DB.UnitTypeId.Millimeters.TypeId
                if any(u.TypeId == mm for u in DB.UnitUtils.GetValidUnits(spec_id)):
                    tol = LENGTH_TOL
            except Exception:
                pass
        _TOL_CACHE[info.spec] = tol
    return _TOL_CACHE[info.spec]


def _positive_op(op):
    return _NEGATIVE.get(op, op)


def _check(rule):
    """Build the Revit rules once so a bad value is reported in the window,
    not after it has closed."""
    op = _positive_op(rule.op)
    for pid, use in rule.info.pids.items():
        if not use.native:
            continue
        try:
            _element_filter(pid, op, rule).Dispose()
        except Exception as ex:
            raise ValueError(u"{}: {}".format(rule.describe(), ex))
    return rule


def make_rule(doc, info, op, text, value_map=None):
    """Rule from what the user typed or picked. Raises ValueError with a
    message for the user when the value can't be read."""
    if op not in _OPS_BY_STORAGE.get(info.storage, ()):
        raise ValueError(u"\"{}\" can't be used with {}".format(
            OP_LABELS.get(op, op), info.label))
    text = (text or u"").strip()
    tol = _tolerance(info)
    if op in NO_VALUE_OPS:
        return _check(Rule(info, op, None, tol, u""))
    if value_map and text in value_map:
        raw = value_map[text]
        if info.storage == S_DOUBLE:
            # Every raw value shown with this text matches.
            lo, hi = raw
            return _check(Rule(info, op, (lo + hi) / 2.0,
                               tol + (hi - lo) / 2.0, text))
        return _check(Rule(info, op, raw, tol, text))
    if info.storage == S_STRING:
        return _check(Rule(info, op, text, tol, text))
    if not text:
        raise ValueError(u"{}: enter a value".format(info.label))
    if info.storage == S_DOUBLE:
        try:
            value = _parse_double(doc, info.spec, text)
        except (ValueError, TypeError):
            raise ValueError(u"{}: \"{}\" is not a number or length".format(
                info.label, text))
        return _check(Rule(info, op, value, tol, text))
    if info.storage == S_INTEGER:
        low = text.lower()
        if low in (u"yes", u"true"):
            return _check(Rule(info, op, 1, tol, text))
        if low in (u"no", u"false"):
            return _check(Rule(info, op, 0, tol, text))
        try:
            value = int(text)
        except ValueError:
            value = None
        if value is None or not INT_MIN <= value <= INT_MAX:
            raise ValueError(u"{}: \"{}\" is not a whole number".format(
                info.label, text))
        return _check(Rule(info, op, value, tol, text))
    raise ValueError(u"{}: pick a value from the list".format(info.label))


def _element_filter(pid, op, rule):
    """ElementParameterFilter for one parameter id and a positive op (or
    _CARRY: has the parameter, with or without a value)."""
    param_id = _param_id(pid)
    if op == _CARRY:
        return DB.LogicalOrFilter(
            DB.ElementParameterFilter(_F.CreateHasValueParameterRule(param_id)),
            DB.ElementParameterFilter(_F.CreateHasNoValueParameterRule(param_id)))
    if op == "has":
        return DB.ElementParameterFilter(_F.CreateHasValueParameterRule(param_id))
    if op == "has_not":
        return DB.ElementParameterFilter(
            _F.CreateHasNoValueParameterRule(param_id))
    make = _FACTORY[op]
    storage = rule.info.storage
    if storage == S_STRING:
        frule = make(param_id, rule.value)    # never case sensitive (2023+)
    elif storage == S_DOUBLE:
        frule = make(param_id, float(rule.value), float(rule.tol))
    elif storage == S_INTEGER:
        frule = make(param_id, int(rule.value))
    else:
        frule = make(param_id, DB.ElementId(Int64(rule.value)))
    return DB.ElementParameterFilter(frule)


def _collect(doc, ids, element_types, efilter):
    """Ints of the ids that pass the filter, in one native collector pass."""
    if not ids:
        return set()
    col = DB.FilteredElementCollector(doc, List[DB.ElementId](ids))
    try:
        col = (col.WhereElementIsElementType() if element_types
               else col.WhereElementIsNotElementType())
        return set(eid_int(i) for i in col.WherePasses(efilter).ToElementIds())
    finally:
        col.Dispose()


def _py_test(p, op, rule):
    """Python version of a positive op, for ids Revit can't build a rule
    for."""
    if p is None or _storage_name(p) != rule.info.storage:
        return False
    if op == _CARRY:
        return True
    if op == "has":
        return p.HasValue
    if op == "has_not":
        return not p.HasValue
    if not p.HasValue:
        return False
    st = rule.info.storage
    if st == S_STRING:
        v = (p.AsString() or u"").lower()
        a = (rule.value or u"").lower()
        return {"eq": lambda: v == a, "contains": lambda: a in v,
                "begins": lambda: v.startswith(a),
                "ends": lambda: v.endswith(a)}[op]()
    if st == S_DOUBLE:
        v, a, tol = p.AsDouble(), rule.value, rule.tol
    elif st == S_INTEGER:
        v, a, tol = p.AsInteger(), rule.value, 0
    else:
        v, a, tol = eid_int(p.AsElementId()), rule.value, 0
    return {"eq": lambda: abs(v - a) <= tol,
            "gt": lambda: v > a + tol, "ge": lambda: v >= a - tol,
            "lt": lambda: v < a - tol, "le": lambda: v <= a + tol}[op]()


class _Scope(object):
    """The candidate ids, plus their types (read once, only if needed)."""

    def __init__(self, doc, ids):
        self.doc = doc
        self.ids = ids
        self._type_of = None

    @property
    def type_of(self):
        """{instance int: type int}."""
        if self._type_of is None:
            self._type_of = {}
            for eid in self.ids:
                el = self.doc.GetElement(eid)
                if el is None:
                    continue
                tid = el.GetTypeId()
                if tid is not None and tid != DB.ElementId.InvalidElementId:
                    self._type_of[eid_int(eid)] = eid_int(tid)
        return self._type_of

    def type_ids(self):
        return [DB.ElementId(Int64(t)) for t in set(self.type_of.values())]


def _passing(scope, rule, op):
    """Ints of the instance ids that pass a positive op on any of the
    parameter's ids."""
    doc = scope.doc
    info = rule.info
    passed = set()
    for pid, use in info.pids.items():
        if not use.native:
            continue
        efilter = _element_filter(pid, op, rule)
        try:
            if use.inst:
                passed |= _collect(doc, scope.ids, False, efilter)
            if use.type:
                ok = _collect(doc, scope.type_ids(), True, efilter)
                if ok:
                    passed |= set(i for i, t in scope.type_of.items()
                                  if t in ok)
        finally:
            efilter.Dispose()
    if any(not use.native for use in info.pids.values()):
        reader = _ParamReader(doc, info, native_only=False)
        type_ok = {}
        for eid in scope.ids:
            key = eid_int(eid)
            if key in passed:
                continue
            p = reader.get(doc.GetElement(eid)) if info.on_inst else None
            if p is not None:
                if _py_test(p, op, rule):
                    passed.add(key)
                continue
            tid = scope.type_of.get(key) if info.on_type else None
            if tid is not None:
                if tid not in type_ok:
                    type_ok[tid] = _py_test(
                        reader.get(doc.GetElement(DB.ElementId(Int64(tid)))),
                        op, rule)
                if type_ok[tid]:
                    passed.add(key)
    return passed


def _rule_set(scope, rule):
    """Ints of the instance ids that pass the rule."""
    if rule.op in _NEGATIVE:
        # Revit's negative rules also pass elements without the parameter.
        return (_passing(scope, rule, _CARRY) -
                _passing(scope, rule, _NEGATIVE[rule.op]))
    return _passing(scope, rule, rule.op)


def apply_rules(doc, ids, rules, mode=MODE_ALL):
    """The ids (ElementIds, original order) that pass the rules: all of
    them (MODE_ALL) or at least one (MODE_ANY)."""
    ids = list(ids)
    if not rules or not ids:
        return ids
    scope = _Scope(doc, ids)
    keep = None
    for rule in rules:
        passed = _rule_set(scope, rule)
        if keep is None:
            keep = passed
        elif mode == MODE_ANY:
            keep |= passed
        else:
            keep &= passed
        if mode == MODE_ALL and not keep:
            break
    return [eid for eid in ids if eid_int(eid) in keep]
