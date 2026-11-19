# -*- coding: utf-8 -*-
"""Sizing for "Pipe & Size Sprinklers": read a piped sprinkler network from
the model into a hydraulic tree, then size it hydraulically (the
fire-sprinkler-design skill: design areas + least-cost optimizer + exact
check) or by the NFPA 13 pipe schedule, and build the size changes.

Reading the network (from the inlet pipe and its inlet end):
- elements are walked through their connectors (pipes, fittings, accessories,
  sprinklers), never back through the inlet connector; a second way into an
  element is a loop: the network is not a tree and is not sized;
- every pipe is one hydraulic edge (its 3D length) ending at a node at its
  downstream end; fittings between a pipe and its upstream pipe add their
  equivalent length to it: an elbow, or a tee / cross / tap when the flow
  turns. In-line runs through tees, reducers and couplings add nothing;
- every head is a node on the pipe that feeds it;
- branch lines (rows, for the design areas) are the horizontal pipe chains
  that run along the branch direction; a pipe feeding heads of one row is a
  "branch" pipe (min 25 mm), one feeding several rows is a "main" (min 50).

No UI here. Units: feet / psi / gpm inside; mm and bar at the edges.
"""
from __future__ import division, print_function

import math
import time

from pyrevit import DB
from Autodesk.Revit.DB.Plumbing import Pipe, FlexPipe

import fpd_data as data
import fpd_store
import fpd_areas
import fpd_hydraulics
import fpd_sizing
import sprinklersize_core as sizing
from mepalign_core import MM, eid_int, physical_connectors

BIC = DB.BuiltInCategory
CAT_PIPE = int(BIC.OST_PipeCurves)
CAT_SPRINKLER = int(BIC.OST_Sprinklers)
CAT_FITTING = int(BIC.OST_PipeFitting)
CAT_ACCESSORY = int(BIC.OST_PipeAccessory)
CAT_FLEX = int(BIC.OST_FlexPipeCurves)
NETWORK_CATS = (CAT_PIPE, CAT_SPRINKLER, CAT_FITTING, CAT_ACCESSORY, CAT_FLEX)
K_NAMES = (u"k-factor", u"k factor", u"kfactor", u"sprkl_k_factor", u"k_factor", u"k")
HEAD_EDGE = 0.1          # ft: nipple from a pipe end into a head
ROW_MERGE = 100 * MM     # chains this close across are one branch line


class Options(object):
    """Sizing inputs (dialog units: mm, bar, m/s)."""

    def __init__(self):
        self.method = u"hydraulic"        # hydraulic | schedule
        self.hazard = u"oh1"              # heads without stored data
        self.budget_bar = 3.5
        self.c = 120.0
        self.material = u"steel_sch40"
        self.min_head_bar = 0.5
        self.min_branch_mm = 25.0
        self.min_main_mm = 50.0
        self.ratio = 1.5
        self.vmax_mps = 0.0
        self.ga_s = 5.0
        self.costs = dict(data.DEFAULT_PIPE_COST_PER_FT)   # nominal in -> relative
        self.keep_existing = True
        self.new_ids = set()              # ids of pipes this run made


# --------------------------------------------------------------------------
# small helpers
# --------------------------------------------------------------------------
def _cat(el):
    try:
        return eid_int(el.Category.Id)
    except Exception:
        return None


def _part_type(el):
    try:
        return el.MEPModel.PartType
    except Exception:
        return None


def _pt(xyz):
    return (xyz.X, xyz.Y, xyz.Z)


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _unit(v):
    L = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    return (v[0] / L, v[1] / L, v[2] / L) if L > 1e-9 else (0.0, 0.0, 0.0)


def _len(v):
    return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _type_param_value(el, names):
    """A number from an instance or type parameter whose name is in names."""
    targets = [n.lower() for n in names]
    for owner in (el, el.Document.GetElement(el.GetTypeId())):
        if owner is None:
            continue
        try:
            for p in owner.Parameters:
                try:
                    name = p.Definition.Name.lower().strip()
                except Exception:
                    continue
                if name not in targets or not p.HasValue:
                    continue
                if p.StorageType == DB.StorageType.Double:
                    return p.AsDouble()
                if p.StorageType == DB.StorageType.Integer:
                    return float(p.AsInteger())
                if p.StorageType == DB.StorageType.String:
                    try:
                        return float((p.AsString() or u"").replace(u",", u"."))
                    except ValueError:
                        continue
        except Exception:
            continue
    return None


def head_k(head):
    """K (gpm/psi^0.5) of a head from its K-Factor parameter, or None."""
    return data.k_us(_type_param_value(head, K_NAMES))


def nominal_in(size_mm):
    """Nominal inch of a segment size given in mm: a metric DN (25, 32,
    40 ...) or an imperial size (25.4, 31.75, 38.1 ...). None when it is
    not in the table."""
    for dn, inch in data.INCH_OF_DN.items():
        if abs(dn - size_mm) < 0.6 or abs(size_mm / 25.4 - inch) < 0.05:
            return inch
    return None


def pick_size_mm(pipe, inch):
    """The pipe type's own segment size (mm) for a nominal inch; else the
    smallest available size >= its DN; None when there is none."""
    avail = sizing.available_sizes_mm(pipe)
    for mm in avail:
        if nominal_in(mm) == inch:
            return mm
    return sizing.pick_available(data.DN_MM[inch], avail)


# --------------------------------------------------------------------------
# the hydraulic tree
# --------------------------------------------------------------------------
class Network(object):
    def __init__(self):
        self.net = fpd_hydraulics.Net()
        self.elems = {}          # id -> element (everything walked)
        self.pipe_node = {}      # pipe id -> node
        self.node_pipe = {}      # node -> Pipe
        self.head_node = {}      # head id -> node
        self.node_elem = {}      # node -> head element
        self.loops = 0
        self.skipped_heads = []  # (head, reason)
        self.notes = []
        self.angle = 0.0         # branch direction (radians, host XY)
        self.sizes = []          # nominal inches every pipe type can take
        self.no_k = 0
        self.no_data = 0
        self.taps = 0
        self.pdir = {}           # pipe node -> unit flow direction (its curve)
        self.flex = {}           # flex-pipe node -> nominal inch (not resized)


def _neighbours(el, skip_conn_id=None):
    """[(own connector, other connector, other element)] through physical
    connectors, network categories only."""
    out = []
    for c in physical_connectors(el):
        if not c.IsConnected:
            continue
        if skip_conn_id is not None and c.Id == skip_conn_id:
            continue
        for r in c.AllRefs:
            owner = r.Owner
            if owner is None or owner.Id == el.Id:
                continue
            if r.ConnectorType not in (DB.ConnectorType.End, DB.ConnectorType.Curve):
                continue
            if _cat(owner) not in NETWORK_CATS:
                continue
            out.append((c, r, owner))
    return out


def _inlet_connector(pipe, inlet_xyz):
    best, bd = None, None
    for c in physical_connectors(pipe):
        if c.ConnectorType != DB.ConnectorType.End:
            continue
        d = c.Origin.DistanceTo(inlet_xyz)
        if bd is None or d < bd:
            best, bd = c, d
    return best


def read_network(doc, inlet_pipe, inlet_xyz, opts, hazards):
    """Walk the network downstream of the inlet end of inlet_pipe.
    Returns a Network (net.rows filled), or raises Exception(reason)."""
    nw = Network()
    net = nw.net
    inlet_conn = _inlet_connector(inlet_pipe, inlet_xyz)
    if inlet_conn is None:
        raise Exception(u"the inlet pipe has no end connector")
    root_xyz = _pt(inlet_conn.Origin)
    net.add(root_xyz[0], root_xyz[1], root_xyz[2], -1, 0.0, [], u"main", ref=None)

    # BFS over elements. state per element: (upstream connector id,
    # nearest upstream pipe node, fittings since that pipe, flow dir of
    # that pipe)
    from collections import deque
    k0 = eid_int(inlet_pipe.Id)
    nw.elems[k0] = inlet_pipe
    queue = deque([(inlet_pipe, inlet_conn.Id, 0, [], None)])
    seen = set([k0])
    loop_edges = set()
    while queue:
        el, up_conn_id, up_node, fits, up_dir = queue.popleft()
        k = eid_int(el.Id)
        cat = _cat(el)
        if cat == CAT_PIPE and isinstance(el, Pipe):
            up = None
            for c in physical_connectors(el):
                if c.Id == up_conn_id:
                    up = c
            if up is None:
                up = inlet_conn
            curve = el.Location.Curve
            a, b = _pt(curve.GetEndPoint(0)), _pt(curve.GetEndPoint(1))
            u0 = _pt(up.Origin)
            if math.sqrt(sum(x * x for x in _sub(a, u0))) <= math.sqrt(sum(x * x for x in _sub(b, u0))):
                start, end = a, b
            else:
                start, end = b, a
            d = _unit(_sub(end, start))
            losses = []
            for kind, ang in fits:
                if kind == u"elbow":
                    losses.append(u"elbow45" if ang < 60.0 else u"elbow90")
                elif kind == u"tee":
                    if up_dir is None or _dot(up_dir, d) < 0.7:
                        losses.append(u"tee")
            length = curve.Length
            node = net.add(end[0], end[1], end[2], up_node, length, losses, u"branch",
                           ref=k)
            nw.pipe_node[k] = node
            nw.node_pipe[node] = el
            nw.pdir[node] = d
            nxt_node, nxt_fits, nxt_dir = node, [], d
        elif cat == CAT_FLEX and isinstance(el, FlexPipe):
            # a flexible drop: an edge of its own length and size, never resized
            pts = [_pt(p) for p in el.Points]
            up = None
            for c in physical_connectors(el):
                if c.Id == up_conn_id:
                    up = c
            if up is not None and len(pts) >= 2:
                u0 = _pt(up.Origin)
                if _len(_sub(pts[-1], u0)) < _len(_sub(pts[0], u0)):
                    pts.reverse()
            length = (sum(_len(_sub(b, a)) for a, b in zip(pts, pts[1:]))
                      if len(pts) >= 2 else 0.0)
            end = pts[-1] if pts else (net.x[up_node], net.y[up_node], net.z[up_node])
            node = net.add(end[0], end[1], end[2], up_node, length, [], u"branch", ref=k)
            try:
                dia_mm = el.Diameter / MM
            except Exception:
                dia_mm = 25.0
            nw.flex[node] = nominal_in(dia_mm) or 1.0
            nxt_node, nxt_fits, nxt_dir = node, [], None
        elif cat == CAT_SPRINKLER:
            hc = None
            for c in physical_connectors(el):
                hc = c
                break
            z = hc.Origin.Z if hc is not None else net.z[up_node]
            x = hc.Origin.X if hc is not None else net.x[up_node]
            y = hc.Origin.Y if hc is not None else net.y[up_node]
            node = net.add(x, y, z, up_node, HEAD_EDGE, [], u"head",
                           head={"elem": k}, ref=k)
            nw.head_node[k] = node
            nw.node_elem[node] = el
            continue                 # a head ends the walk
        else:
            nxt_node, nxt_dir = up_node, up_dir
            pt = _part_type(el)
            nxt_fits = list(fits)
            if pt == DB.PartType.Elbow:
                nxt_fits.append((u"elbow", _fitting_angle(el)))
            elif pt in (DB.PartType.Tee, DB.PartType.Cross, DB.PartType.LateralTee,
                        DB.PartType.LateralCross, DB.PartType.Wye):
                nxt_fits.append((u"tee", 90.0))
            elif pt in (DB.PartType.TapPerpendicular, DB.PartType.TapAdjustable,
                        DB.PartType.SpudPerpendicular, DB.PartType.SpudAdjustable):
                nxt_fits.append((u"tee", 90.0))
                nw.taps += 1
        nw.elems[k] = el
        skip = up_conn_id
        for own, other, owner in _neighbours(el, skip):
            ok_ = eid_int(owner.Id)
            if ok_ in seen:
                # the upstream connector is skipped, so reaching an element
                # already reached is a second path: the network has a loop
                loop_edges.add(frozenset((k, ok_)))
                continue
            seen.add(ok_)
            nw.elems[ok_] = owner
            # a pipe joined by a tap meets this element on its curve
            queue.append((owner, other.Id, nxt_node, nxt_fits, nxt_dir))
    nw.loops = len(loop_edges)
    _finish(nw, opts, hazards)
    return nw


def _fitting_angle(el):
    """Bend angle of an elbow (degrees) from its two connectors."""
    try:
        cs = physical_connectors(el)
        if len(cs) >= 2:
            a = cs[0].CoordinateSystem.BasisZ
            b = cs[1].CoordinateSystem.BasisZ
            dot = max(-1.0, min(1.0, -(a.X * b.X + a.Y * b.Y + a.Z * b.Z)))
            return math.degrees(math.acos(dot))
    except Exception:
        pass
    return 90.0


# --------------------------------------------------------------------------
# branch direction, rows, roles, heads
# --------------------------------------------------------------------------
def _children(net):
    ch = [[] for _ in range(net.n)]
    for i, p in enumerate(net.parent):
        if p >= 0:
            ch[p].append(i)
    return ch


def _dir(nw, i):
    """Flow direction of the pipe at node i (from its own curve)."""
    d = nw.pdir.get(i)
    if d is not None:
        return d
    net = nw.net
    p = net.parent[i]
    return _unit((net.x[i] - net.x[p], net.y[i] - net.y[p], net.z[i] - net.z[p]))


def _is_horizontal(nw, i):
    return i in nw.pdir and abs(nw.pdir[i][2]) < 0.02


def _chains(nw):
    """Chain id per horizontal pipe node: a pipe continuing its parent pipe
    straight on (same direction) is in the parent's chain."""
    net = nw.net
    chain = {}
    for i in range(1, net.n):
        if net.role[i] == u"head" or not _is_horizontal(nw, i):
            continue
        p = net.parent[i]
        if p > 0 and p in chain and _dot(_dir(nw, p), _dir(nw, i)) > 0.999:
            chain[i] = chain[p]
        else:
            chain[i] = i
    return chain


def _branch_angle(nw, chain):
    """Dominant direction (mod 180 deg) of the first horizontal pipe above
    each head, weighted by the length of its chain."""
    net = nw.net
    clen = {}
    for i, c in chain.items():
        clen[c] = clen.get(c, 0.0) + net.length[i]
    votes = {}
    for h in net.head_nodes():
        v = net.parent[h]
        while v > 0 and v not in chain:
            v = net.parent[v]
        if v <= 0:
            continue
        d = _dir(nw, v)
        ang = math.degrees(math.atan2(d[1], d[0])) % 180.0
        b = int(round(ang)) % 180
        votes[b] = votes.get(b, 0.0) + clen[chain[v]]
    if not votes:
        return 0.0
    best = max(votes, key=lambda b: votes[b] + 0.5 * (votes.get((b - 1) % 180, 0) +
                                                      votes.get((b + 1) % 180, 0)))
    return math.radians(best)


def _frame(nw):
    c, s = math.cos(nw.angle), math.sin(nw.angle)

    def to_frame(x, y):
        return x * c + y * s, -x * s + y * c
    return to_frame


def _head_chain(nw, chain, h):
    """The branch-line chain a head hangs from: the first horizontal chain
    above it that runs along the branch direction."""
    net = nw.net
    ux, uy = math.cos(nw.angle), math.sin(nw.angle)
    v = net.parent[h]
    while v > 0:
        if v in chain:
            d = _dir(nw, v)
            if abs(d[0] * ux + d[1] * uy) > 0.95:
                return chain[v]
        v = net.parent[v]
    return None


def _build_rows(nw, chain, smax_of):
    """net.rows in the branch frame; net.x / y of heads become frame
    coordinates (along, across) for the design areas."""
    net = nw.net
    to_frame = _frame(nw)
    groups = {}
    for h in net.head_nodes():
        c = _head_chain(nw, chain, h)
        if c is None:
            key = (u"lone", h)
            across = to_frame(net.x[h], net.y[h])[1]
        else:
            key = (u"chain", c)
            across = to_frame(net.x[c], net.y[c])[1]
        groups.setdefault(key, [across, []])[1].append(h)
    # merge chains on the same line (centre-fed branches, lines through
    # risers), then split where heads are far apart along the line
    items = sorted(groups.values(), key=lambda g: g[0])
    lines = []
    for across, hs in items:
        if lines and abs(across - lines[-1][0]) <= ROW_MERGE:
            lines[-1][1].extend(hs)
        else:
            lines.append([across, list(hs)])
    rows = []
    for across, hs in lines:
        hs.sort(key=lambda h: to_frame(net.x[h], net.y[h])[0])
        cur = [hs[0]]
        for a, b in zip(hs, hs[1:]):
            ua = to_frame(net.x[a], net.y[a])[0]
            ub = to_frame(net.x[b], net.y[b])[0]
            if ub - ua > 2.0 * max(smax_of(a), smax_of(b)):
                rows.append((across, cur))
                cur = []
            cur.append(b)
        rows.append((across, cur))
    return rows


def _finish(nw, opts, hazards):
    net = nw.net
    chain = _chains(nw)
    nw.angle = _branch_angle(nw, chain)
    # head data
    hz_default = opts.hazard if opts.hazard in hazards else u"oh1"
    pmin_floor = opts.min_head_bar * data.PSI_PER_BAR
    recs = {}
    for h in net.head_nodes():
        el = nw.node_elem[h]
        rec = fpd_store.read(el)
        hz = rec.get(u"hz") if rec else None
        if hz not in hazards:
            hz = hz_default
        recs[h] = (rec, hz)

    def smax_of(h):
        return hazards[recs[h][1]]["max_spacing"]
    rows = _build_rows(nw, chain, smax_of)
    to_frame = _frame(nw)
    # frame coordinates for the design areas (x along, y across)
    for h in net.head_nodes():
        u, v = to_frame(net.x[h], net.y[h])
        net.x[h], net.y[h] = u, v
    net.rows = [dict(y=across, heads=hs) for across, hs in rows]
    row_of = {}
    for ri, (across, hs) in enumerate(rows):
        for h in hs:
            row_of[h] = ri
    # heads: K, coverage, minimum pressure
    for ri, (across, hs) in enumerate(rows):
        for idx, h in enumerate(hs):
            el = nw.node_elem[h]
            rec, hz = recs[h]
            hzd = hazards[hz]
            k = head_k(el)
            if k is None:
                k = hzd["k"]
                nw.no_k += 1
            S = L = None
            if rec and rec.get(u"S") and rec.get(u"L"):
                # stored S runs along the head's layout rows: swap if the
                # branch lines run across them
                a = float(rec.get(u"a", 0.0))
                if abs(math.cos(a - nw.angle)) >= 0.7:
                    S, L = float(rec[u"S"]), float(rec[u"L"])
                else:
                    S, L = float(rec[u"L"]), float(rec[u"S"])
            if S is None:
                nw.no_data += 1
                gaps = []
                if idx > 0:
                    gaps.append(net.x[h] - net.x[hs[idx - 1]])
                if idx + 1 < len(hs):
                    gaps.append(net.x[hs[idx + 1]] - net.x[h])
                S = min(max(gaps), hzd["max_spacing"]) if gaps else hzd["max_spacing"]
                area = hzd["max_area_per_head"]          # conservative
                L = area / max(S, 1e-6)
            area = S * L
            net.head[h].update(dict(
                k=k, hazard=hz, S=S, L=L, area=area, density=hzd["density"],
                qmin=hzd["density"] * area,
                pmin=data.head_pmin(hzd["density"], area, k, pmin_floor)))
    # roles: a pipe feeding heads of several rows is a main
    kids = _children(net)
    below = [set() for _ in range(net.n)]
    order = sorted(range(net.n), key=lambda i: -_depth(net, i))
    for i in order:
        if i in row_of:
            below[i].add(row_of[i])
        p = net.parent[i]
        if p >= 0:
            below[p] |= below[i]
    for i in range(1, net.n):
        if net.role[i] == u"head":
            continue
        net.role[i] = u"main" if len(below[i]) > 1 else u"branch"
    nw.kids = kids
    nw.below_rows = below


def _depth(net, i):
    d = 0
    while net.parent[i] >= 0:
        i = net.parent[i]
        d += 1
    return d


# --------------------------------------------------------------------------
# sizing
# --------------------------------------------------------------------------
class SizeResult(object):
    def __init__(self):
        self.method = u""
        self.ok = False
        self.reason = u""
        self.changes = []          # sizing.Change
        self.same = 0
        self.trace = []
        self.areas = 0
        self.governing = None      # dict: anchor, hazard, N, p_root, q_root, ...
        self.max_flow = None
        self.head_rows = []        # governing heads: (head id, q, p, pmin)
        self.pipe_rows = []        # governing pipes: (pipe id, dn, q gpm, v fps)
        self.over = []             # schedule: (pipe, count)
        self.nosize = []           # (pipe, wanted mm)
        self.fixed = 0
        self.hose_gpm = 0.0
        self.duration = 0
        self.secs = 0.0
        self.worst = 0.0
        self.budget = 0.0


def allowed_sizes(nw):
    """Nominal inches (table) that every pipe type in the network can make."""
    common = None
    for node, pipe in nw.node_pipe.items():
        avail = set()
        for mm in sizing.available_sizes_mm(pipe):
            inch = nominal_in(mm)
            if inch is not None:
                avail.add(inch)
        if not avail:
            continue
        common = avail if common is None else (common & avail)
    if not common:
        common = set(data.NOMINAL_SIZES)
    return sorted(common)


def size_hydraulic(nw, opts, hazards):
    t0 = time.time()
    res = SizeResult()
    res.method = u"hydraulic"
    net = nw.net
    if not net.head_nodes():
        res.reason = u"no sprinkler in the network"
        return res
    sizes = allowed_sizes(nw)
    mat = data.MATERIALS.get(opts.material) or data.MATERIALS["steel_sch40"]
    ids = dict((s, mat["ids"][s]) for s in sizes if s in mat["ids"])
    sizes = sorted(ids)
    if not sizes:
        res.reason = u"no pipe size of the pipe types is in the sizing table (25-200 mm)"
        return res
    hy = fpd_hydraulics.Hydraulics(net, opts.c, ids, sizes)
    areas = fpd_areas.candidate_areas(net, hazards)
    res.areas = len(areas)
    if not areas:
        res.reason = u"no design area could be formed"
        return res
    res.budget = opts.budget_bar * data.PSI_PER_BAR
    min_size = {u"branch": nominal_in(opts.min_branch_mm) or 1.0,
                u"main": nominal_in(opts.min_main_mm) or 2.0,
                u"head": sizes[0]}
    unit = dict((float(k), float(v)) for k, v in opts.costs.items())
    vmax = opts.vmax_mps * data.FPS_PER_MPS if opts.vmax_mps > 0 else None
    # existing pipes keep their size (lower bound = upper bound = current)
    fixed = {}
    if opts.keep_existing:
        for node, pipe in nw.node_pipe.items():
            if eid_int(pipe.Id) in opts.new_ids:
                continue
            inch = nominal_in(sizing.pipe_diameter_mm(pipe))
            if inch in sizes:
                fixed[node] = sizes.index(inch)
    # flexible drops keep their size whatever the option
    for node, inch in nw.flex.items():
        fixed[node] = sizes.index(inch) if inch in sizes else 0
    prob = fpd_sizing.SizingProblem(hy, areas, res.budget, min_size, unit,
                                    data.DEFAULT_FITTING_COST_FT_EQUIV, vmax,
                                    opts.ratio if opts.ratio > 0 else None, fixed)
    res.fixed = len(fixed)
    best, ok, worst = fpd_sizing.optimise(prob, opts.ga_s, res.trace)
    res.worst = worst
    if not ok:
        res.reason = (u"the {:.2f} bar budget can't be met: at best about {:.2f} bar "
                      u"is needed at the inlet. Raise the budget, lower the minimum "
                      u"sizes or untick 'keep existing sizes'.").format(
                          opts.budget_bar, data.bar(worst * res.budget))
        res.secs = time.time() - t0
        return res
    res.ok = True
    tc = [prob.area_pressure(ai, best) for ai in range(len(areas))]
    gi = max(range(len(areas)), key=lambda i: tc[i][0])
    qi = max(range(len(areas)), key=lambda i: tc[i][1])
    ex = hy.verify(prob.prepared[gi], best, tc[gi][0])
    g = dict(areas[gi])
    anchor = nw.node_elem.get(areas[gi]["anchor"])
    g.update(p_root=ex["p_root"], q_root=ex["q_root"], tree_p=tc[gi][0],
             anchor_id=eid_int(anchor.Id) if anchor is not None else None)
    res.governing = g
    res.max_flow = dict(areas[qi], q_root=tc[qi][1], p_root=tc[qi][0])
    res.hose_gpm = max(hazards[net.head[h]["hazard"]]["hose_gpm"] for h in net.head_nodes())
    res.duration = max(hazards[net.head[h]["hazard"]]["duration_min"] for h in net.head_nodes())
    for f in sorted(areas[gi]["flowing"], key=lambda f: -ex["press"].get(f, 0)):
        res.head_rows.append((eid_int(nw.node_elem[f].Id), ex["head_q"][f],
                              ex["press"][f], hy.pmin[f]))
    for v, q in sorted(ex["flow"].items(), key=lambda t: -t[1]):
        pipe = nw.node_pipe.get(v)
        if pipe is None:
            continue
        d = ids[sizes[best[v]]]
        res.pipe_rows.append((eid_int(pipe.Id), data.DN_MM[sizes[best[v]]], q,
                              data.velocity_fps(q, d)))
    # size changes
    for node, pipe in nw.node_pipe.items():
        if node in fixed:
            res.same += 1
            continue
        want = data.DN_MM[sizes[best[node]]]
        use = pick_size_mm(pipe, sizes[best[node]])
        if use is None:
            res.nosize.append((pipe, want))
            continue
        old = sizing.pipe_diameter_mm(pipe)
        if abs(old - use) <= sizing.TOL_MM:
            res.same += 1
        else:
            res.changes.append(sizing.Change(pipe, old, use, 0))
    res.secs = time.time() - t0
    return res


class ScheduleNet(object):
    """What the schedule sizing walked (for apply_sizes and the report)."""

    def __init__(self):
        self.elems = {}
        self.networks = 0
        self.heads = 0
        self.pipes = 0
        self.loops = 0
        self.none = 0            # pipes with no head downstream
        self.root_auto = False   # feed taken as the largest pipe


def size_schedule_oh(doc, seeds, root_pipe=None, keep_ids=None, inlet_xyz=None):
    """NFPA 13 Ordinary Hazard pipe schedule (steel), by heads fed
    downstream, nothing else: no hydraulics, velocity, material, cost or
    inlet pressure. The flow runs away from root_pipe when it is known (riser
    end, main end joined to the supply), else from the largest pipe of each
    network. keep_ids: ids (int) of pipes that may change; None = all.
    Returns (ScheduleNet, SizeResult)."""
    t0 = time.time()
    sn = ScheduleNet()
    res = SizeResult()
    res.method = u"schedule"
    stop = None
    if root_pipe is not None and inlet_xyz is not None:
        ic = _inlet_connector(root_pipe, inlet_xyz)
        if ic is not None:
            stop = (eid_int(root_pipe.Id), ic.Id)
    elems, adj = sizing.build_network(doc, list(seeds), stop)
    sn.elems = elems
    sn.heads = sum(1 for e in elems.values() if _cat(e) == CAT_SPRINKLER)
    root_id = eid_int(root_pipe.Id) if root_pipe is not None else None
    for comp in sizing.components(adj):
        root, count, loops = sizing.sprinklers_below(elems, adj, comp, root_id)
        if root is None:
            continue
        sn.networks += 1
        sn.loops += loops
        if root_id is None or root_id not in comp:
            sn.root_auto = True
        for k in comp:
            pipe = elems[k]
            if not isinstance(pipe, Pipe):
                continue
            sn.pipes += 1
            n = count.get(k, 0)
            if n <= 0:
                sn.none += 1
                continue
            if keep_ids is not None and k not in keep_ids:
                res.same += 1
                continue
            want = data.schedule_size_mm(u"oh1", n)
            if want is None:
                res.over.append((pipe, n))
                continue
            use = pick_size_mm(pipe, nominal_in(want))
            if use is None:
                res.nosize.append((pipe, want))
                continue
            old = sizing.pipe_diameter_mm(pipe)
            if abs(old - use) <= sizing.TOL_MM:
                res.same += 1
            else:
                res.changes.append(sizing.Change(pipe, old, use, n))
    if not sn.heads:
        res.reason = u"no sprinkler in the network"
        return sn, res
    if sn.loops:
        res.reason = (u"the network has {} loop(s) (grid / looped mains): the pipe "
                      u"schedule needs a tree".format(sn.loops))
        return sn, res
    res.ok = True
    res.secs = time.time() - t0
    return sn, res


def apply_sizes(doc, nw, res, collector):
    """Set the diameters, resize fittings, slide reducers (one group)."""
    plan = sizing.Plan()
    plan.changes = res.changes
    plan.elems = nw.elems
    if plan.changes:
        sizing.apply_plan(doc, plan, collector)
    return plan
