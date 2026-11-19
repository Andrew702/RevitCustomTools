# -*- coding: utf-8 -*-
"""Mode B of "Pipe & Size Sprinklers": route the cross/feed mains from a
riser point to the heads' branch lines (fire-sprinkler-design skill
routing: rows, split at lifts/shafts, obstacle-avoiding rectilinear
Steiner tree), then model the mains as pipes with elbows, tees and
crosses. The branch lines are then piped onto each straight main run by
the Mode A code (sprinklerpipe_core.plan_rows / apply_row).

plan_mains() is pure data (feet, host XY); build_mains() changes the model.
"""
from __future__ import division, print_function

import math

import fpd_routing
import sprinklerpipe_core as core

MM = core.MM


class MainPlan(object):
    def __init__(self):
        self.angle = 0.0          # branch-line direction (radians, host XY)
        self.routing = None
        self.runs = []            # [{'a': (x, y), 'b': (x, y), 'pts': [...], 'heads': [ids]}]
        self.joints = []          # [(xy, [(run index, 'end'|'mid')])]
        self.unreached = []       # (head id, reason)
        self.error = None
        self.root_xy = None

    @property
    def main_length(self):
        return self.routing.main_length if self.routing else 0.0


def head_grid_angle(pts):
    """Dominant direction (0-90 deg, radians) of the vectors from each head
    to its nearest neighbour: the head grid's axis."""
    if len(pts) < 2:
        return 0.0
    votes = {}
    for i, (x, y) in enumerate(pts):
        best, bd = None, None
        for j, (x2, y2) in enumerate(pts):
            if i == j:
                continue
            d = (x2 - x) ** 2 + (y2 - y) ** 2
            if d > 1e-6 and (bd is None or d < bd):
                best, bd = (x2 - x, y2 - y), d
        if best is None:
            continue
        a = int(round(math.degrees(math.atan2(best[1], best[0])))) % 90
        votes[a] = votes.get(a, 0) + 1
    if not votes:
        return 0.0
    a = max(votes, key=lambda k: votes[k] + 0.5 * (votes.get((k - 1) % 90, 0) +
                                                   votes.get((k + 1) % 90, 0)))
    return math.radians(a)


def _to_frame(c, s):
    def f(x, y):
        return x * c + y * s, -x * s + y * c
    return f


def _to_host(c, s):
    def f(u, v):
        return u * c - v * s, u * s + v * c
    return f


def _route_at(heads, riser_xy, angle, row_tol, clear, obstacles):
    c, s = math.cos(angle), math.sin(angle)
    tf = _to_frame(c, s)
    hs = []
    for h in heads:
        u, v = tf(h.x, h.y)
        hs.append(dict(x=u, y=v, id=h.id))
    obs = [[tf(x, y) for x, y in pl] for pl in obstacles]
    r = tf(riser_xy[0], riser_xy[1])
    return fpd_routing.route(hs, r, row_tol, obs, clear)


def plan_mains(heads, riser_xy, axis, row_tol, clear, obstacles):
    """heads: [HeadInfo]; axis: 'auto' | 'x' | 'y' (branch lines along the
    head grid's first or second axis); obstacles: host XY polygons."""
    plan = MainPlan()
    plan.root_xy = riser_xy
    if not heads:
        plan.error = u"no heads to pipe"
        return plan
    base = head_grid_angle([(h.x, h.y) for h in heads])
    options = []
    if axis in (u"auto", u"x"):
        options.append(base)
    if axis in (u"auto", u"y"):
        options.append(base + math.pi / 2.0)
    best = None
    for ang in options:
        res = _route_at(heads, riser_xy, ang, row_tol, clear, obstacles)
        fed = sum(len(sg["heads"]) for sg in res.segs if sg["feed"] is not None)
        score = (-fed, res.main_length + res.branch_length)
        if best is None or score < best[0]:
            best = (score, ang, res)
    _, ang, res = best
    plan.angle = ang
    plan.routing = res
    c, s = math.cos(ang), math.sin(ang)
    th = _to_host(c, s)
    for sg, why in res.warnings:
        for h in sg["heads"]:
            plan.unreached.append((h["id"], why))
    if not res.edges:
        if not plan.unreached:
            plan.error = u"no main could be routed"
        return plan
    runs, joints = fpd_routing.straight_runs(res)
    for r in runs:
        a = th(*res.nodes[r["pts"][0]])
        b = th(*res.nodes[r["pts"][-1]])
        plan.runs.append(dict(a=a, b=b, pts=r["pts"], dir=r["dir"], heads=[],
                              leaf_a=False, leaf_b=False))
    for key, lst in joints.items():
        plan.joints.append((th(*res.nodes[key]), lst))
    # which run feeds which branch line
    where = {}
    for ri, r in enumerate(runs):
        for key in r["pts"]:
            where.setdefault(key, []).append(ri)
    for sg in res.segs:
        if sg["feed"] is None:
            continue
        ris = where.get(sg["feed"], [])
        # the run across the branch line (mains never run along one)
        ri = None
        for k in ris:
            if runs[k]["dir"] == u"y":
                ri = k
        if ri is None:
            for h in sg["heads"]:
                plan.unreached.append((h["id"], u"no main runs across its branch line"))
            continue
        plan.runs[ri]["heads"].extend(h["id"] for h in sg["heads"])
    # free (leaf) ends may be extended for a tee near them; the riser end not
    joint_keys = set(joints)
    for pr, r in zip(plan.runs, runs):
        pr["leaf_a"] = r["pts"][0] not in joint_keys and r["pts"][0] != res.root
        pr["leaf_b"] = r["pts"][-1] not in joint_keys and r["pts"][-1] != res.root
    return plan


# --------------------------------------------------------------------------
# Revit side
# --------------------------------------------------------------------------
def _db():
    from pyrevit import DB
    return DB


def fire_system_type(doc):
    """(id, name) of the first Fire Protection Wet piping system type, else
    the first piping system type."""
    DB = _db()
    from Autodesk.Revit.DB.Plumbing import PipingSystemType
    from sprinklerlayout_space import elem_name
    first = None
    for st in DB.FilteredElementCollector(doc).OfClass(PipingSystemType):
        if first is None:
            first = st
        try:
            if st.SystemClassification == DB.MEPSystemClassification.FireProtectWet:
                return st.Id, elem_name(st)
        except Exception:
            continue
    if first is None:
        return None, u""
    return first.Id, elem_name(first)


def build_mains(doc, plan, type_id, sys_id, level, z, dia, cross_ok):
    """Model the main runs at elevation z (one call, inside a transaction).
    Returns [list of piece ids per run]; raises on failure."""
    DB = _db()
    from Autodesk.Revit.DB.Plumbing import Pipe
    run_ids = []
    for r in plan.runs:
        p0 = DB.XYZ(r["a"][0], r["a"][1], z)
        p1 = DB.XYZ(r["b"][0], r["b"][1], z)
        pipe = Pipe.Create(doc, sys_id, type_id, level.Id, p0, p1)
        par = pipe.get_Parameter(DB.BuiltInParameter.RBS_PIPE_DIAMETER_PARAM)
        if par is not None and not par.IsReadOnly:
            par.Set(dia)
        run_ids.append([pipe.Id])
    doc.Regenerate()
    for xy, lst in plan.joints:
        P = DB.XYZ(xy[0], xy[1], z)
        ends = [ri for ri, w in lst if w == u"end"]
        mids = [ri for ri, w in lst if w == u"mid"]
        if not mids and len(ends) == 2:
            a = core._conn_at(core._end_piece(doc, run_ids[ends[0]], P), P)
            b = core._conn_at(core._end_piece(doc, run_ids[ends[1]], P), P)
            doc.Create.NewElbowFitting(a, b)
        elif len(mids) == 1 and len(ends) == 1:
            c1, c2 = core._split(doc, run_ids[mids[0]], P)
            e = core._conn_at(core._end_piece(doc, run_ids[ends[0]], P), P)
            doc.Create.NewTeeFitting(c1, c2, e)
        elif len(mids) == 1 and len(ends) == 2 or len(mids) == 2 and not ends:
            if not cross_ok:
                raise Exception(u"the mains cross at ({:.2f}, {:.2f}) m and the pipe "
                                u"type has no cross fitting".format(
                                    xy[0] * 0.3048, xy[1] * 0.3048))
            c1, c2 = core._split(doc, run_ids[mids[0]], P)
            if ends:
                c3 = core._conn_at(core._end_piece(doc, run_ids[ends[0]], P), P)
                c4 = core._conn_at(core._end_piece(doc, run_ids[ends[1]], P), P)
            else:
                c3, c4 = core._split(doc, run_ids[mids[1]], P)
            doc.Create.NewCrossFitting(c1, c2, c3, c4)
        else:
            raise Exception(u"unsupported main junction ({} ends, {} through) at "
                            u"({:.2f}, {:.2f}) m".format(len(ends), len(mids),
                                                        xy[0] * 0.3048, xy[1] * 0.3048))
        doc.Regenerate()
    return run_ids
