# -*- coding: utf-8 -*-
"""Core logic for the "Check Levels" button.

Finds MEP elements whose level association will break connections when a
level's elevation changes, and re-associates the ones the API allows.

Why connections break: when a level moves, only elements tied to THAT level
move with it. Elements on another level, hosted on a floor / ceiling / wall
face (local or linked), on a reference plane, or with no level stay put, so
where the two groups meet, the connectors pull apart.

Written for Revit 2025 + pyRevit (IronPython engine). Python 2/3 compatible
syntax. Revit internal units are decimal feet. No UI in this module.
"""
from __future__ import print_function

from pyrevit import DB
from System.Collections.Generic import List

import mepalign_core as core

TOL = 0.5 * core.MM          # "did not move" tolerance

# --------------------------------------------------------------------------
# Issue codes
# --------------------------------------------------------------------------
NO_LEVEL = "NO_LEVEL"              # no valid level at all
MIXED_NETWORK = "MIXED_NETWORK"    # level differs from its connected run
HOST_FACE = "HOST_FACE"            # hosted on a floor/ceiling/wall/linked face
HOST_REFPLANE = "HOST_REFPLANE"    # hosted on a reference plane
HOST_LOST = "HOST_LOST"            # work-plane / face based with no host
LEVEL_MISMATCH = "LEVEL_MISMATCH"  # level far from the element's height

ISSUE_TEXT = {
    NO_LEVEL: "No level",
    MIXED_NETWORK: "Level differs from its connected run",
    HOST_FACE: "Hosted on a face (moves with the floor/ceiling, not the level)",
    HOST_REFPLANE: "Hosted on a reference plane",
    HOST_LOST: "Host lost / no work plane",
    LEVEL_MISMATCH: "Level doesn't match its height",
}
MANUAL_ISSUES = (HOST_FACE, HOST_REFPLANE, HOST_LOST)

# Host kinds
H_CURVE = "-"
H_LEVEL = "Level"
H_NONE = "None"
H_LINKED = "Linked model face"
H_REFPLANE = "Reference plane"
H_LOST = "None (lost)"

_CATEGORY_NAMES = [
    "OST_DuctCurves", "OST_FlexDuctCurves", "OST_DuctFitting",
    "OST_DuctAccessory", "OST_DuctTerminal",
    "OST_PipeCurves", "OST_FlexPipeCurves", "OST_PipeFitting",
    "OST_PipeAccessory", "OST_PlumbingFixtures", "OST_PlumbingEquipment",
    "OST_Sprinklers", "OST_MechanicalEquipment",
    "OST_CableTray", "OST_CableTrayFitting", "OST_Conduit",
    "OST_ConduitFitting", "OST_ElectricalEquipment", "OST_ElectricalFixtures",
    "OST_LightingFixtures", "OST_LightingDevices", "OST_DataDevices",
    "OST_CommunicationDevices", "OST_FireAlarmDevices", "OST_SecurityDevices",
    "OST_NurseCallDevices", "OST_TelephoneDevices",
]


def mep_categories():
    """BuiltInCategory list; names missing in this Revit version are skipped."""
    cats = []
    for name in _CATEGORY_NAMES:
        bic = getattr(DB.BuiltInCategory, name, None)
        if bic is not None:
            cats.append(bic)
    return cats


# --------------------------------------------------------------------------
# Collecting
# --------------------------------------------------------------------------
def is_candidate(el):
    return isinstance(el, (DB.MEPCurve, DB.FamilyInstance))


def collect_view(doc, view):
    cats = List[DB.BuiltInCategory](mep_categories())
    col = (DB.FilteredElementCollector(doc, view.Id)
           .WherePasses(DB.ElementMulticategoryFilter(cats))
           .WhereElementIsNotElementType())
    return [el for el in col if is_candidate(el)]


def levels_sorted(doc):
    lvls = (DB.FilteredElementCollector(doc)
            .OfClass(DB.Level)
            .WhereElementIsNotElementType())
    return sorted(lvls, key=lambda l: l.ProjectElevation)


def level_name(doc, level_id):
    if level_id is None or level_id == DB.ElementId.InvalidElementId:
        return "-"
    lvl = doc.GetElement(level_id)
    return lvl.Name if lvl is not None else "-"


# --------------------------------------------------------------------------
# Per-element facts
# --------------------------------------------------------------------------
def _valid(eid):
    return eid is not None and eid != DB.ElementId.InvalidElementId


def level_param(el):
    if isinstance(el, DB.MEPCurve):
        return el.get_Parameter(DB.BuiltInParameter.RBS_START_LEVEL_PARAM)
    return el.get_Parameter(DB.BuiltInParameter.FAMILY_LEVEL_PARAM)


def elevation_param(el):
    """The writable parameter that sets the element's height above its level."""
    if isinstance(el, DB.MEPCurve):
        names = ["RBS_OFFSET_PARAM"]
    else:
        names = ["INSTANCE_ELEVATION_PARAM", "INSTANCE_FREE_HOST_OFFSET_PARAM"]
    for name in names:
        bip = getattr(DB.BuiltInParameter, name, None)
        if bip is None:
            continue
        p = el.get_Parameter(bip)
        if p is not None and not p.IsReadOnly \
                and p.StorageType == DB.StorageType.Double:
            return p
    return None


def element_level_id(el):
    if isinstance(el, DB.MEPCurve):
        p = el.get_Parameter(DB.BuiltInParameter.RBS_START_LEVEL_PARAM)
        lid = p.AsElementId() if p is not None else None
        return lid if _valid(lid) else None
    lid = el.LevelId
    if _valid(lid):
        return lid
    for bip in (DB.BuiltInParameter.FAMILY_LEVEL_PARAM,
                DB.BuiltInParameter.INSTANCE_SCHEDULE_ONLY_LEVEL_PARAM):
        p = el.get_Parameter(bip)
        if p is not None and p.StorageType == DB.StorageType.ElementId:
            lid = p.AsElementId()
            if _valid(lid):
                return lid
    return None


def _placement(fi):
    try:
        return fi.Symbol.Family.FamilyPlacementType
    except Exception:
        return None


def host_kind(fi):
    """(kind text, host element or None, issue code or None)."""
    host = fi.Host
    if host is None:
        if _placement(fi) == DB.FamilyPlacementType.WorkPlaneBased:
            return H_LOST, None, HOST_LOST
        return H_NONE, None, None
    if isinstance(host, DB.Level):
        return H_LEVEL, host, None
    if isinstance(host, DB.RevitLinkInstance):
        return H_LINKED, host, HOST_FACE
    if isinstance(host, DB.ReferencePlane):
        return H_REFPLANE, host, HOST_REFPLANE
    cat = host.Category.Name if host.Category else host.GetType().Name
    return cat, host, HOST_FACE


def measure_z(el):
    """Absolute Z of the element: mean connector height, else location."""
    zs = [c.Origin.Z for c in core.physical_connectors(el)]
    if zs:
        return sum(zs) / len(zs)
    loc = el.Location
    if isinstance(loc, DB.LocationPoint):
        return loc.Point.Z
    if isinstance(loc, DB.LocationCurve):
        return loc.Curve.Evaluate(0.5, True).Z
    c = core.bbox_center(el)
    return c.Z if c is not None else None


def expected_level(levels, z):
    """Highest level at or below z (lowest level if z is below all)."""
    if not levels or z is None:
        return None
    best = levels[0]
    for lvl in levels:
        if lvl.ProjectElevation <= z + TOL:
            best = lvl
        else:
            break
    return best


def neighbours(el):
    """Elements physically connected to el."""
    out = []
    seen = set()
    for c in core.connected_connectors(el):
        for ref in c.AllRefs:
            if ref.ConnectorType == DB.ConnectorType.Logical:
                continue
            owner = ref.Owner
            if owner is None or owner.Id == el.Id or not is_candidate(owner):
                continue
            key = core.eid_int(owner.Id)
            if key not in seen:
                seen.add(key)
                out.append(owner)
    return out


class Info(object):
    def __init__(self, el):
        self.el = el
        self.key = core.eid_int(el.Id)
        self.is_curve = isinstance(el, DB.MEPCurve)
        self.level_id = None
        self.host_text = H_CURVE
        self.host = None
        self.z = None
        self.expected = None
        self.net = None
        self.issues = []
        self.target = None          # Level to fix to, set by plan_fixes()

    @property
    def manual(self):
        return any(i in MANUAL_ISSUES for i in self.issues)

    @property
    def in_group(self):
        return _valid(self.el.GroupId)


def analyse_element(el, levels):
    info = Info(el)
    info.level_id = element_level_id(el)
    if not info.is_curve:
        info.host_text, info.host, code = host_kind(el)
        if code:
            info.issues.append(code)
    if info.level_id is None:
        info.issues.append(NO_LEVEL)
    info.z = measure_z(el)
    info.expected = expected_level(levels, info.z)
    return info


# --------------------------------------------------------------------------
# Networks
# --------------------------------------------------------------------------
class Network(object):
    def __init__(self, index):
        self.index = index
        self.members = []          # Info
        self.level_counts = {}     # level id int -> count
        self.majority = None       # level id int or None
        self.majority_id = None    # the same, as an ElementId
        self.joints = 0            # connections between different levels

    @property
    def mixed(self):
        return len(self.level_counts) > 1


def analyse(doc, elements, expand=True, progress=None):
    """Analyse elements (and, with expand, everything connected to them).

    Returns (infos by key, networks list).
    """
    levels = levels_sorted(doc)
    infos = {}
    nets = []
    done = 0

    # Depth-first over connectors: each connected run becomes a Network.
    pending = {}
    for el in elements:
        pending[core.eid_int(el.Id)] = el
    order = list(pending.keys())
    for start_key in order:
        if start_key in infos:
            continue
        net = Network(len(nets) + 1)
        stack = [pending[start_key]]
        infos[start_key] = None    # reserve
        while stack:
            el = stack.pop()
            info = analyse_element(el, levels)
            info.net = net.index
            infos[info.key] = info
            net.members.append(info)
            done += 1
            if progress is not None:
                progress(done)
            for nb in neighbours(el):
                k = core.eid_int(nb.Id)
                if k in infos:
                    continue
                if not expand and k not in pending:
                    continue
                infos[k] = None
                stack.append(nb)
        nets.append(net)

    for net in nets:
        _finish_network(net, infos)
    return infos, nets


def _finish_network(net, infos):
    counts = {}
    ids = {}
    for m in net.members:
        if m.level_id is not None:
            k = core.eid_int(m.level_id)
            counts[k] = counts.get(k, 0) + 1
            ids[k] = m.level_id
    net.level_counts = counts
    if counts:
        top = max(counts.values())
        winners = [k for k, v in counts.items() if v == top]
        if len(winners) == 1:
            net.majority = winners[0]
        else:
            # Tie: the level most members sit on by height, else the first.
            votes = {}
            for m in net.members:
                if m.expected is not None:
                    ek = core.eid_int(m.expected.Id)
                    if ek in winners:
                        votes[ek] = votes.get(ek, 0) + 1
            if votes:
                net.majority = max(votes, key=lambda k: votes[k])
            else:
                net.majority = sorted(winners)[0]
        net.majority_id = ids[net.majority]

    joints = 0
    keys = set(m.key for m in net.members)
    for m in net.members:
        mine = core.eid_int(m.level_id) if m.level_id is not None else None
        for nb in neighbours(m.el):
            k = core.eid_int(nb.Id)
            if k <= m.key or k not in keys:
                continue
            other = infos.get(k)
            theirs = (core.eid_int(other.level_id)
                      if other is not None and other.level_id is not None
                      else None)
            if mine != theirs:
                joints += 1
    net.joints = joints

    for m in net.members:
        if net.mixed and m.level_id is not None \
                and core.eid_int(m.level_id) != net.majority:
            m.issues.append(MIXED_NETWORK)
        elif not net.mixed and m.level_id is not None \
                and m.expected is not None \
                and m.expected.Id != m.level_id \
                and MIXED_NETWORK not in m.issues:
            m.issues.append(LEVEL_MISMATCH)


# --------------------------------------------------------------------------
# Fixing
# --------------------------------------------------------------------------
def plan_fixes(doc, infos, nets):
    """Set info.target for every element that should be re-associated.

    Only MIXED_NETWORK and NO_LEVEL are fixed: they go to their run's
    majority level (or, with no run, the level below them). LEVEL_MISMATCH is
    report-only: re-levelling part of a consistent run would create a mixed
    one, which is exactly what breaks connections.
    """
    by_index = dict((n.index, n) for n in nets)
    todo = []
    for info in infos.values():
        if info is None:
            continue
        if MIXED_NETWORK not in info.issues and NO_LEVEL not in info.issues:
            continue
        net = by_index.get(info.net)
        target = None
        if net is not None and net.majority_id is not None:
            target = doc.GetElement(net.majority_id)
        if target is None:
            target = info.expected
        if target is None:
            continue
        info.target = target
        todo.append(info)
    return todo


class FixResult(object):
    OK = "ok"
    SKIP = "skip"
    ERROR = "error"

    def __init__(self, info):
        self.info = info
        self.status = None
        self.detail = ""
        self.old_level = info.level_id
        self.drift_mm = 0.0


def _snapshot(el):
    """[(element, Z)] for the element and its direct neighbours."""
    snap = [(el, measure_z(el))]
    for nb in neighbours(el):
        snap.append((nb, measure_z(nb)))
    return snap


def _max_drift(snap):
    worst = 0.0
    for el, z0 in snap:
        if z0 is None or not el.IsValidObject:
            continue
        z1 = measure_z(el)
        if z1 is None:
            continue
        d = z1 - z0
        if abs(d) > abs(worst):
            worst = d
    return worst


def fix_element(doc, info):
    """Re-associate one element to info.target without moving it."""
    res = FixResult(info)
    el = info.el
    if info.manual:
        res.status = FixResult.SKIP
        res.detail = "Hosted element - re-host manually (Pick New Host)"
        return res
    if info.in_group:
        res.status = FixResult.SKIP
        res.detail = "In a group - edit the group to change it"
        return res
    p = level_param(el)
    if p is None or p.IsReadOnly:
        res.status = FixResult.SKIP
        res.detail = "Level parameter is read-only (work-plane based?)"
        return res

    collector = core.FailureCollector()
    t = core.start_transaction(doc, "Check Levels - set level", collector)
    try:
        snap = _snapshot(el)
        if not p.Set(info.target.Id):
            raise core.SkipElement("Revit refused the new level")
        doc.Regenerate()
        drift = _max_drift(snap)
        z0 = snap[0][1]
        z_now = measure_z(el)
        own = (z_now - z0) if (z_now is not None and z0 is not None) else 0.0
        if abs(own) > TOL:
            ep = elevation_param(el)
            if ep is None:
                raise core.SkipElement(
                    "Would move {:.0f} mm and has no editable offset"
                    .format(core.to_mm(own)))
            ep.Set(ep.AsDouble() - own)
            doc.Regenerate()
            drift = _max_drift(snap)
        if abs(drift) > TOL:
            raise core.SkipElement(
                "Would move {:.1f} mm - left unchanged".format(core.to_mm(drift)))
        res.drift_mm = core.to_mm(drift)
        status = t.Commit()
        if status != DB.TransactionStatus.Committed or collector.errors:
            res.status = FixResult.ERROR
            res.detail = "; ".join(collector.errors) or "Rolled back by Revit"
        else:
            res.status = FixResult.OK
            res.detail = "; ".join(collector.warnings)
    except core.SkipElement as ex:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        res.status = FixResult.SKIP
        res.detail = str(ex)
    except Exception as ex:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        res.status = FixResult.ERROR
        res.detail = str(ex).strip()
    return res
