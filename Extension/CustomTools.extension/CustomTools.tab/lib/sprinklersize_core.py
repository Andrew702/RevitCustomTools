# -*- coding: utf-8 -*-
"""Pipe-schedule sizing shared by "Pipe & Size Sprinklers".

- build_network / components / sprinklers_below: walk a pipe network
  through its connectors (pipes, fittings, accessories, sprinklers) and
  count the heads each pipe feeds;
- size_schedule: NFPA 13 pipe schedule (Light or Ordinary Hazard, steel) by
  heads fed downstream of the inlet;
- apply_sizes / apply_plan: set the new diameters, resize the fittings to
  their pipes and slide reducers a set distance off the fitting they would
  otherwise touch (one undo step);
- make_plan: the older Ordinary Hazard sizing of a whole view (kept for
  reference).

Python 2/3 compatible syntax. No UI here.
"""
from __future__ import print_function

import time

from pyrevit import DB
from Autodesk.Revit.DB.Plumbing import Pipe

import fpd_data as data
import fpd_store
from mepalign_core import MM, eid_int, physical_connectors

BIC = DB.BuiltInCategory
CAT_PIPE = int(BIC.OST_PipeCurves)
CAT_SPRINKLER = int(BIC.OST_Sprinklers)
NETWORK_CATS = (CAT_PIPE, CAT_SPRINKLER,
                int(BIC.OST_PipeFitting), int(BIC.OST_PipeAccessory),
                int(BIC.OST_FlexPipeCurves))

# NFPA 13 Ordinary Hazard pipe schedule (steel): (max sprinklers, nominal mm)
#   1" 2, 1-1/4" 3, 1-1/2" 5, 2" 10, 2-1/2" 20, 3" 40, 3-1/2" 65, 4" 100
SCHEDULE = [(2, 25.0), (3, 32.0), (5, 40.0), (10, 50.0), (20, 65.0),
            (40, 80.0), (65, 90.0), (100, 100.0)]
MAX_SCHEDULE_COUNT = SCHEDULE[-1][0]
TOL_MM = 0.5


def _nolog(msg, *args):
    pass


def required_size_mm(count):
    """Nominal size (mm) for a pipe feeding `count` sprinklers, or None when
    the schedule does not apply (0 sprinklers, or more than 100)."""
    if count <= 0 or count > MAX_SCHEDULE_COUNT:
        return None
    for limit, size in SCHEDULE:
        if count <= limit:
            return size
    return None


def _cat(el):
    try:
        return eid_int(el.Category.Id)
    except Exception:
        return None


def pipe_diameter_mm(pipe):
    p = pipe.get_Parameter(DB.BuiltInParameter.RBS_PIPE_DIAMETER_PARAM)
    return p.AsDouble() / MM if p is not None else 0.0


def is_fire_protection(doc, pipe):
    """True when the pipe's system classification is a fire-protection one."""
    p = pipe.get_Parameter(
        DB.BuiltInParameter.RBS_SYSTEM_CLASSIFICATION_PARAM)
    text = (p.AsString() if p is not None else None) or u""
    return u"fire" in text.lower()


def available_sizes_mm(pipe):
    """Sorted nominal sizes (mm) of the pipe's segment, or [] if unknown."""
    try:
        seg = pipe.PipeSegment
        if seg is None:
            return []
        return sorted(s.NominalDiameter / MM for s in seg.GetSizes())
    except Exception:
        return []


def pick_available(target_mm, sizes):
    """Smallest available size >= target (no list: the target itself)."""
    if not sizes:
        return target_mm
    for s in sizes:
        if s >= target_mm - TOL_MM:
            return s
    return None


# --------------------------------------------------------------------------
# Network
# --------------------------------------------------------------------------
def _neighbours(doc, el, cache, skip_conn=None):
    """Elements joined to `el` through its connectors (network cats only),
    never through the connector whose Id is skip_conn."""
    out = []
    for c in physical_connectors(el):
        if not c.IsConnected:
            continue
        if skip_conn is not None and c.Id == skip_conn:
            continue
        for r in c.AllRefs:
            owner = r.Owner
            if owner is None or owner.Id == el.Id:
                continue
            if _cat(owner) in NETWORK_CATS:
                out.append(owner)
                cache[eid_int(owner.Id)] = owner
    return out


def build_network(doc, seeds, stop=None):
    """Walk the connectors from `seeds`. stop: (element id int, connector
    Id) the walk never leaves that element by (the inlet end, so nothing
    upstream of the supply is counted). Returns ({id: element},
    {id: [neighbour ids]})."""
    elems = {}
    adj = {}
    stack = list(seeds)
    for s in seeds:
        elems[eid_int(s.Id)] = s
    while stack:
        el = stack.pop()
        k = eid_int(el.Id)
        if k in adj:
            continue
        found = {}
        skip = stop[1] if stop is not None and stop[0] == k else None
        ns = _neighbours(doc, el, found, skip)
        adj[k] = sorted(set(eid_int(n.Id) for n in ns))
        for n in ns:
            nk = eid_int(n.Id)
            if nk not in elems:
                elems[nk] = n
            if nk not in adj:
                stack.append(n)
    return elems, adj


def components(adj):
    seen = set()
    out = []
    for start in sorted(adj):
        if start in seen:
            continue
        comp = []
        stack = [start]
        seen.add(start)
        while stack:
            k = stack.pop()
            comp.append(k)
            for n in adj.get(k, ()):
                if n not in seen and n in adj:
                    seen.add(n)
                    stack.append(n)
        out.append(comp)
    return out


def _has_open_end(el):
    return any(not c.IsConnected for c in physical_connectors(el))


def _pick_root(elems, comp):
    """Largest pipe; ties prefer an open end, then the lowest elevation."""
    best, best_key = None, None
    for k in comp:
        el = elems[k]
        if not isinstance(el, Pipe):
            continue
        try:
            z = el.get_BoundingBox(None).Min.Z
        except Exception:
            z = 0.0
        key = (round(pipe_diameter_mm(el), 1), _has_open_end(el), -z)
        if best_key is None or key > best_key:
            best, best_key = k, key
    return best


def sprinklers_below(elems, adj, comp, root=None):
    """Spanning tree from `root` (an element id in comp), else from the
    largest pipe. Returns (root id, {id: sprinklers at or below}, loop edge
    count)."""
    if root is None or root not in comp:
        root = _pick_root(elems, comp)
    if root is None:
        return None, {}, 0
    parent = {root: None}
    order = []
    loops = 0
    stack = [root]
    while stack:
        k = stack.pop()
        order.append(k)
        for n in adj.get(k, ()):
            if n not in parent:
                parent[n] = k
                stack.append(n)
            elif n != parent[k] and k < n:
                loops += 1          # an edge that is not in the tree
    count = {}
    for k in reversed(order):
        c = count.get(k, 0)
        if _cat(elems[k]) == CAT_SPRINKLER:
            c += 1
        count[k] = c
        p = parent[k]
        if p is not None:
            count[p] = count.get(p, 0) + c
    return root, count, loops


# --------------------------------------------------------------------------
# Plan and apply
# --------------------------------------------------------------------------
class Change(object):
    def __init__(self, pipe, old_mm, new_mm, count):
        self.pipe = pipe
        self.old_mm = old_mm
        self.new_mm = new_mm
        self.count = count
        self.ok = None
        self.note = u""


class Plan(object):
    def __init__(self):
        self.changes = []        # Change objects that differ from the model
        self.same = 0            # already the right size
        self.over = []           # (pipe, count) beyond the schedule
        self.none = []           # pipes with no sprinkler downstream
        self.nosize = []         # (pipe, wanted mm): size not in segment
        self.loop_nets = []      # (root pipe, loop count)
        self.sprinklers = 0
        self.networks = 0
        self.elems = {}          # {id: element} of the walked network
        self.fit_fixed = 0       # fitting connectors resized to their pipe
        self.fit_bad = []        # (fitting, text) still mismatched
        self.red_moved = 0       # reducers slid off their fitting
        self.red_placed = 0      # reducers placed after a tee's run
        self.red_removed = 0     # reducers Revit added that were not needed
        self.red_centred = 0     # eccentric-placed reducers put back on axis
        self.red_off = []        # (reducer, ft) still off the pipe's axis
        self.red_skipped = []    # (reducer, text)
        self.log = _nolog        # log(msg, *format args): debug lines


def make_plan(doc, view, only_ids=None, pipes=None):
    """Work out the new size of every fire-protection pipe in the view.
    With `only_ids` (set of ints) only those pipes are changed, but the
    whole network is still walked so the sprinkler counts stay right.
    With `pipes` (a list of Pipe) those are sized instead of the view's, so
    pipes the view doesn't show are not missed."""
    plan = Plan()
    if pipes is None:
        pipes = [p for p in (DB.FilteredElementCollector(doc, view.Id)
                             .OfCategory(BIC.OST_PipeCurves)
                             .WhereElementIsNotElementType())
                 if isinstance(p, Pipe) and is_fire_protection(doc, p)]
    else:
        pipes = [p for p in pipes if isinstance(p, Pipe)]
    in_view = dict((eid_int(p.Id), p) for p in pipes)
    if not pipes:
        return plan

    elems, adj = build_network(doc, pipes)
    plan.elems = elems
    plan.sprinklers = len([1 for e in elems.values()
                           if _cat(e) == CAT_SPRINKLER])
    for comp in components(adj):
        root, count, loops = sprinklers_below(elems, adj, comp)
        if root is None:
            continue
        plan.networks += 1
        if loops:
            plan.loop_nets.append((elems[root], loops))
        for k in comp:
            pipe = in_view.get(k)
            if pipe is None:
                continue
            if only_ids is not None and k not in only_ids:
                continue
            n = count.get(k, 0)
            if n <= 0:
                plan.none.append(pipe)
                continue
            if n > MAX_SCHEDULE_COUNT:
                plan.over.append((pipe, n))
                continue
            want = required_size_mm(n)
            use = pick_available(want, available_sizes_mm(pipe))
            if use is None:
                plan.nosize.append((pipe, want))
                continue
            old = pipe_diameter_mm(pipe)
            if abs(old - use) <= TOL_MM:
                plan.same += 1
            else:
                plan.changes.append(Change(pipe, old, use, n))
    return plan


GAP_MM = 150.0          # default clear pipe between a fitting and a slid reducer
MIN_LEFT_MM = 50.0      # keep at least this much pipe on the far side
MIN_SLIDE_MM = 25.0     # a shorter slide leaves the reducer against its fitting
R_TOL = 0.0005          # feet; connector radii closer than this match


def _part_type(el):
    try:
        return el.MEPModel.PartType
    except Exception:
        return None


def _pipe_end(c):
    """The pipe connector joined to `c`, or None."""
    for r in c.AllRefs:
        if isinstance(r.Owner, Pipe):
            return r
    return None


def _fittings_near(plan):
    """Fittings (not pipes/sprinklers) that touch a pipe that was resized,
    read from the pipes themselves: the reducers Revit adds while the
    diameters change are not in the network walked before."""
    out = {}
    fit_cat = int(BIC.OST_PipeFitting)
    for ch in plan.changes:
        if not ch.ok:
            continue
        try:
            conns = physical_connectors(ch.pipe)
        except Exception:
            continue
        for c in conns:
            if not c.IsConnected:
                continue
            for r in c.AllRefs:
                owner = r.Owner
                if owner is not None and _cat(owner) == fit_cat:
                    out[eid_int(owner.Id)] = owner
    return out


def resize_fittings(doc, plan):
    """Match every fitting connector to the pipe now joined to it (two
    passes: a connector that refuses first often accepts after the others
    changed)."""
    log = plan.log
    fits = _fittings_near(plan)
    log(u"fittings: {} touch a resized pipe: {}", len(fits),
        u", ".join(u"{} {}".format(k, _part_type(el)) for k, el in sorted(fits.items())))
    n_set = 0
    for npass in range(2):
        for k, el in fits.items():
            for c in physical_connectors(el):
                other = _pipe_end(c) if c.IsConnected else None
                if other is None or abs(c.Radius - other.Radius) <= R_TOL:
                    continue
                try:
                    c.Radius = other.Radius
                    n_set += 1
                except Exception as ex:
                    log(u"fittings: pass {}: fitting {} connector {} refused {:.0f} mm: {}",
                        npass + 1, k, c.Id, other.Radius * 2 / MM, ex)
        doc.Regenerate()
    if n_set:
        log(u"fittings: {} connector(s) matched to their pipe", n_set)
    for el in fits.values():
        bad = False
        for c in physical_connectors(el):
            other = _pipe_end(c) if c.IsConnected else None
            if other is None:
                continue
            if abs(c.Radius - other.Radius) <= R_TOL:
                plan.fit_fixed += 1
            else:
                bad = True
        if bad:
            log(u"fittings: fitting {} still differs from its pipe(s)", eid_int(el.Id))
            plan.fit_bad.append(
                (el, u"connector size differs from its pipe - needs a "
                     u"reducer or a manual resize"))
    return fits


def _other_side(t, c):
    for x in physical_connectors(t):
        if x.Id != c.Id:
            return x
    return None


def separate_reducers(doc, plan, fits, gap_mm=GAP_MM):
    """Slide each reducer that sits right against another fitting (a tee,
    an elbow...) gap_mm along its pipe, and join the fitting to it with a
    new piece of pipe."""
    log = plan.log
    for k, t in list(fits.items()):
        if _part_type(t) != DB.PartType.Transition:
            continue
        conns = physical_connectors(t)
        if len(conns) != 2:
            log(u"reducer {}: {} connectors, not 2: left", k, len(conns))
            continue
        # side glued to another fitting (not a pipe)
        glued, far = None, None
        for c in conns:
            if not c.IsConnected:
                continue
            refs = [r for r in c.AllRefs if not isinstance(r.Owner, Pipe)
                    and _cat(r.Owner) == int(BIC.OST_PipeFitting)]
            if refs:
                glued = (c, refs[0])
        if glued is None:
            log(u"reducer {}: not against another fitting: left", k)
            continue
        gc, gref = glued
        if _is_run_port(gref) and _sized_run(gref.Owner, plan):
            continue            # on a tee's run: place_run_reducers sets it back
        oc = _other_side(t, gc)
        pipe_ref = _pipe_end(oc) if oc is not None and oc.IsConnected else None
        if pipe_ref is None:
            log(u"reducer {}: against fitting {}, no pipe on its far side: left", k,
                eid_int(gref.Owner.Id))
            plan.red_skipped.append((t, u"no pipe on its far side"))
            continue
        pipe = pipe_ref.Owner
        axis = oc.Origin.Subtract(gc.Origin)
        if axis.GetLength() < 1e-6:
            axis = gc.CoordinateSystem.BasisZ.Negate()
        axis = axis.Normalize()
        try:
            room = pipe.Location.Curve.Length / MM
        except Exception:
            room = 0.0
        # the dialog's distance when there is room, else as far as fits
        slide = min(gap_mm, room - MIN_LEFT_MM)
        log(u"reducer {}: against fitting {}; far pipe {} is {:.0f} mm long; slide {:.0f} mm "
            u"(wanted {:.0f})", k, eid_int(gref.Owner.Id), eid_int(pipe.Id), room,
            max(slide, 0.0), gap_mm)
        # a slide shorter than this makes a spool Revit can't model; a
        # dialog distance below it is taken as asked
        least = min(gap_mm, MIN_SLIDE_MM)
        if slide < least:
            log(u"reducer {}: too little pipe beyond it to slide: left against the "
                u"fitting", k)
            plan.red_skipped.append((t, u"only {:.0f} mm of pipe beyond it, {:.0f} mm "
                                        u"needed to set it back".format(
                                            room, least + MIN_LEFT_MM)))
            continue
        sub = DB.SubTransaction(doc)
        sub.Start()
        try:
            gc.DisconnectFrom(gref)
            DB.ElementTransformUtils.MoveElement(
                doc, t.Id, axis.Multiply(slide * MM))
            doc.Regenerate()
            if not oc.IsConnected:
                raise Exception("far pipe came loose")
            spool = Pipe.Create(doc, pipe.GetTypeId(), pipe.ReferenceLevel.Id,
                                gref, gc)
            sub.Commit()
            plan.red_moved += 1
            log(u"reducer {}: moved; new spool pipe {}", k, eid_int(spool.Id))
        except Exception as ex:
            sub.RollBack()
            log(u"reducer {}: move FAILED, rolled back: {}", k, ex)
            plan.red_skipped.append((t, u"{}".format(ex)))


def _run_pair(fit):
    """The two opposite (run) connectors of a tee, or None (crosses and
    other fittings are left alone)."""
    if _part_type(fit) != DB.PartType.Tee:
        return None
    cs = [c for c in physical_connectors(fit) if c.ConnectorType == DB.ConnectorType.End]
    if len(cs) != 3:
        return None
    for i in range(len(cs)):
        for j in range(i + 1, len(cs)):
            zi = cs[i].CoordinateSystem.BasisZ
            zj = cs[j].CoordinateSystem.BasisZ
            if zi.DotProduct(zj) < -0.999:
                return cs[i], cs[j]
    return None


def _one_reducer(doc, plan, f, gap_mm):
    """Reducer after tee f (see place_run_reducers), inside an open
    transaction. Returns a note, None when the tee needs none, or raises."""
    from mepalign_core import nearest_connector
    pair = _run_pair(f)
    if pair is None:
        return None
    ca, cb = pair
    ra = _pipe_end(ca) if ca.IsConnected else None
    rb = _pipe_end(cb) if cb.IsConnected else None
    if ra is None or rb is None:
        return None
    if eid_int(ra.Owner.Id) not in plan.elems or eid_int(rb.Owner.Id) not in plan.elems:
        return None
    if abs(ra.Radius - rb.Radius) <= R_TOL:
        return None
    if ra.Radius > rb.Radius:
        cd, rd, r_up = cb, rb, ra.Radius
    else:
        cd, rd, r_up = ca, ra, rb.Radius
    r_dn = rd.Radius
    pipe = rd.Owner
    # along the pipe itself (not the tee's axis), from its end at the tee
    c = pipe.Location.Curve
    p0, p1 = c.GetEndPoint(0), c.GetEndPoint(1)
    near_is_0 = p0.DistanceTo(cd.Origin) < p1.DistanceTo(cd.Origin)
    far = p1 if near_is_0 else p0
    near = p0 if near_is_0 else p1
    d = far.Subtract(near).Normalize()
    # clear pipe + about half a reducer; the clear pipe is gap_mm when there
    # is room, else as much as fits (down to none: the bare minimum)
    # budget the tee's growth on its outlet (its port is set to r_up below)
    # and keep at least MIN_SLIDE_MM of clear spool: Revit refuses a
    # reducer on a spool it eats entirely
    need = 4.0 * r_up + 2.0 * (r_up - r_dn) + (MIN_LEFT_MM + MIN_SLIDE_MM) * MM
    spare = c.Length - need + MIN_SLIDE_MM * MM
    if spare < MIN_SLIDE_MM * MM:
        raise Exception(u"only {:.0f} mm of pipe after it for the reducer (needs "
                        u"{:.0f} mm)".format(c.Length / MM, need / MM))
    gap = max(min(gap_mm * MM, spare), MIN_SLIDE_MM * MM)
    off = gap + 2.0 * r_up
    cd.DisconnectFrom(rd)
    cd.Radius = r_up
    doc.Regenerate()
    # the tee's other ports must still match their pipes (families that
    # drive every port from one size)
    for oc in physical_connectors(f):
        if oc.Id == cd.Id or not oc.IsConnected:
            continue
        o = _pipe_end(oc)
        if o is not None and abs(o.Radius - oc.Radius) > R_TOL:
            raise Exception(u"the tee family resizes its other ports with the run")
    origin = cd.Origin                           # re-read: the tee may have grown
    x = origin.Add(d.Multiply(off))
    if near_is_0:
        pipe.Location.Curve = DB.Line.CreateBound(x, far)
    else:
        pipe.Location.Curve = DB.Line.CreateBound(far, x)
    spool = Pipe.Create(doc, pipe.GetTypeId(), pipe.ReferenceLevel.Id, cd, x)
    par = spool.get_Parameter(DB.BuiltInParameter.RBS_PIPE_DIAMETER_PARAM)
    if par is not None and not par.IsReadOnly:
        par.Set(2.0 * r_up)
    doc.Regenerate()
    red = doc.Create.NewTransitionFitting(nearest_connector(spool, x),
                                          nearest_connector(pipe, x))
    if red is None:
        # commit would leave the spool and the pipe unjoined
        raise Exception(u"Revit placed no reducer")
    return u"{:.0f} -> {:.0f} mm, reducer {}, spool {}, clear pipe {:.0f} mm{}".format(
        2.0 * r_up / MM, 2.0 * r_dn / MM, eid_int(red.Id) if red is not None else u"-",
        eid_int(spool.Id), gap / MM,
        u" (shrunk to fit)" if gap < gap_mm * MM - 1e-6 else u"")


def place_run_reducers(doc, plan, fits, gap_mm, collector_factory):
    """A tee whose run joins two pipe sizes keeps the larger size through
    its run; the smaller pipe gets a reducer about gap_mm along it, joined
    to the tee by a short pipe of the larger size. Only tees whose two run
    pipes are in the sized network (never the main's). One transaction per
    tee, so a tee Revit refuses rolls back alone. A reducer Revit glued
    straight onto the tee's run is removed in that same transaction, so when
    the set-back reducer can't be placed the rollback keeps Revit's reducer
    on the tee: the tee never ends up with two run sizes and nothing
    between. Call with no transaction open."""
    from mepalign_core import start_transaction
    log = plan.log
    # the tees: those touching a resized pipe, plus those reached only
    # through a reducer glued on their run (the resized pipe touches the
    # reducer, not the tee)
    tees = {}
    for el in list(fits.values()):
        pt = _part_type(el)
        if pt == DB.PartType.Tee:
            tees[eid_int(el.Id)] = el
        elif pt == DB.PartType.Transition:
            g = _glued(el)
            if g is not None and _is_run_port(g[0][1]):
                tee = g[0][1].Owner
                tees[eid_int(tee.Id)] = tee
    for k, f in sorted(tees.items()):
        if not f.IsValidObject or _run_pair(f) is None:
            continue
        collector = collector_factory()
        t = start_transaction(doc, "Reducer after a tee", collector)
        glued = 0
        try:
            steps = _run_steps(f)
            glued = len(steps)
            for red in steps:
                _unglue(doc, red)
            if steps:
                doc.Regenerate()
            note = _one_reducer(doc, plan, f, gap_mm)
            if note is None:
                t.RollBack()
                if glued:
                    log(u"reducer after {}: run not both in the sized network: Revit's "
                        u"reducer left on the tee", k)
                continue
            status = t.Commit()
        except Exception as ex:
            if t.HasStarted() and not t.HasEnded():
                t.RollBack()
            kept = (u"; Revit's reducer kept on the tee" if glued else
                    u"; the tee joins two sizes directly")
            plan.red_skipped.append((f, u"reducer after it failed: {}{}".format(ex, kept)))
            log(u"reducer after {}: FAILED, rolled back{}: {}", k, kept, ex)
            continue
        if status != DB.TransactionStatus.Committed:
            why = u"; ".join(_uniq(collector.errors)[:2]) or u"rolled back"
            kept = (u"; Revit's reducer kept on the tee" if glued else
                    u"; the tee joins two sizes directly")
            plan.red_skipped.append((f, u"reducer after it rolled back: {}{}".format(why, kept)))
            log(u"reducer after {}: rolled back{}: {}", k, kept, why)
            continue
        plan.red_placed += 1
        # the tee is fine now: drop its 'size differs' line
        plan.fit_bad = [(el, w) for el, w in plan.fit_bad
                        if el is None or el.Id != f.Id]
        log(u"reducer after {}: {}", k, note)


def has_transitions(pipe_type):
    """True when the pipe type's routing preferences have a Transition
    (reducer) rule; True when they can't be read, so nothing is blocked."""
    try:
        return pipe_type.RoutingPreferenceManager.GetNumberOfRules(
            DB.RoutingPreferenceRuleGroupType.Transitions) > 0
    except Exception:
        return True


def _glued(t):
    """A transition t between a fitting and a pipe: ((t conn, fitting
    conn), (t conn, pipe conn)), else None."""
    conns = physical_connectors(t)
    if len(conns) != 2:
        return None
    fit_side = pipe_side = None
    fit_cat = int(BIC.OST_PipeFitting)
    for c in conns:
        if not c.IsConnected:
            return None
        for r in c.AllRefs:
            o = r.Owner
            if o is None or o.Id == t.Id:
                continue
            if isinstance(o, Pipe):
                pipe_side = (c, r)
            elif _cat(o) == fit_cat:
                fit_side = (c, r)
    if fit_side is None or pipe_side is None:
        return None
    return fit_side, pipe_side


def _beyond_radius(fc):
    """Radius of the pipe joined to fitting connector fc, directly or
    through one transition; None when there is none."""
    for r in fc.AllRefs:
        o = r.Owner
        if o is None or o.Id == fc.Owner.Id:
            continue
        if isinstance(o, Pipe):
            return r.Radius
        if _part_type(o) == DB.PartType.Transition:
            g = _glued(o)
            if g is not None:
                return g[1][1].Radius
    return None


def _wanted_radius(f, fc):
    """The size fitting port fc should have: an elbow and a tee's run carry
    the larger (upstream) size of their pipes; a tee's branch port takes
    its pipe's size (reducing outlet). None: unknown, leave it."""
    pt = _part_type(f)
    if pt == DB.PartType.Tee:
        pair = _run_pair(f)
        if pair is None:
            return None
        if fc.Id not in [c.Id for c in pair]:
            return _beyond_radius(fc)
        ports = pair
    elif pt == DB.PartType.Elbow:
        ports = [c for c in physical_connectors(f) if c.IsConnected]
    else:
        return None
    rs = [_beyond_radius(c) for c in ports]
    if not rs or None in rs:
        return None
    return max(rs)


def _unglue(doc, t):
    """Delete transition t that sits against a fitting and join its pipe to
    the fitting directly (the fitting port takes the pipe's size). Inside
    an open transaction."""
    from mepalign_core import nearest_connector
    (tc, fc), (pc_t, pref) = _glued(t)
    f = fc.Owner
    pipe = pref.Owner
    r_p = pref.Radius
    f_pt = fc.Origin
    t_end = pref.Origin
    doc.Delete(t.Id)
    doc.Regenerate()
    fcon = nearest_connector(f, f_pt)
    fcon.Radius = r_p
    doc.Regenerate()
    c = pipe.Location.Curve
    p0, p1 = c.GetEndPoint(0), c.GetEndPoint(1)
    tgt = fcon.Origin
    if p0.DistanceTo(t_end) < p1.DistanceTo(t_end):
        pipe.Location.Curve = DB.Line.CreateBound(tgt, p1)
    else:
        pipe.Location.Curve = DB.Line.CreateBound(p0, tgt)
    doc.Regenerate()
    nearest_connector(pipe, tgt).ConnectTo(fcon)


def _run_steps(f):
    """Reducers glued straight onto tee f's run ports (Revit's size step at
    the tee), as [transition]."""
    pair = _run_pair(f)
    if pair is None:
        return []
    out = []
    for c in pair:
        for r in c.AllRefs:
            o = r.Owner
            if o is None or o.Id == f.Id or _part_type(o) != DB.PartType.Transition:
                continue
            g = _glued(o)
            if g is not None and g[0][1].Owner.Id == f.Id:
                out.append(o)
    return out


def _is_run_port(fc):
    """True when fitting connector fc is one of a tee's two run ports."""
    f = fc.Owner
    if _part_type(f) != DB.PartType.Tee:
        return False
    pair = _run_pair(f)
    return pair is not None and fc.Id in [c.Id for c in pair]


def _run_pipe(c):
    """The pipe on fitting connector c, joined directly or through one
    glued transition; None when there is none."""
    p = _pipe_end(c) if c.IsConnected else None
    if p is not None:
        return p.Owner
    for r in c.AllRefs:
        o = r.Owner
        if o is not None and o.Id != c.Owner.Id and _part_type(o) == DB.PartType.Transition:
            g = _glued(o)
            if g is not None:
                return g[1][1].Owner
    return None


def _sized_run(f, plan):
    """True when both run pipes of tee f are in the sized network (the
    case place_run_reducers handles; a run on the main is not)."""
    pair = _run_pair(f)
    if pair is None:
        return False
    for c in pair:
        p = _run_pipe(c)
        if p is None or eid_int(p.Id) not in plan.elems:
            return False
    return True


def collapse_transitions(doc, plan, collector_factory, take_run_steps=False):
    """Revit adds a reducer at a fitting each time one of its pipes changes
    size. Remove the ones the fitting can do without: the fitting port takes
    its pipe's size and joins it directly (elbows and tee runs at the
    larger size, tee branch ports at their own size). The reducers that
    stay are the real size steps, after the fitting. take_run_steps: also
    remove the real steps glued to a tee's run (the pipe then joins the tee
    directly). Don't use it before place_run_reducers: that step removes
    them itself, in the same transaction as the reducer it places, so a
    failure keeps Revit's reducer instead of leaving the tee with two run
    sizes. One transaction per fitting."""
    from mepalign_core import start_transaction
    log = plan.log
    by_fit = {}
    for k, t in _fittings_near(plan).items():
        if _part_type(t) != DB.PartType.Transition:
            continue
        g = _glued(t)
        if g is None:
            continue
        (tc, fc), (pc_t, pref) = g
        f = fc.Owner
        want = _wanted_radius(f, fc)
        run_step = False
        if take_run_steps and _part_type(f) == DB.PartType.Tee:
            pair = _run_pair(f)
            run_step = pair is not None and fc.Id in [c.Id for c in pair]
        if not run_step and (want is None or abs(want - pref.Radius) > R_TOL):
            continue                                  # a real size step
        by_fit.setdefault(eid_int(f.Id), (f, []))[1].append(t)
    for fk, (f, reds) in by_fit.items():
        collector = collector_factory()
        tx = start_transaction(doc, "Remove reducers not needed", collector)
        try:
            for t in reds:
                _unglue(doc, t)
            # reducers that stay on this fitting: match their fitting side
            for c in physical_connectors(f):
                for r in c.AllRefs:
                    o = r.Owner
                    if o is not None and _part_type(o) == DB.PartType.Transition:
                        if abs(r.Radius - c.Radius) > R_TOL:
                            try:
                                r.Radius = c.Radius
                            except Exception:
                                pass
            doc.Regenerate()
            status = tx.Commit()
        except Exception as ex:
            if tx.HasStarted() and not tx.HasEnded():
                tx.RollBack()
            log(u"collapse at fitting {}: FAILED, rolled back: {}", fk, ex)
            continue
        if status == DB.TransactionStatus.Committed:
            plan.red_removed += len(reds)
            log(u"collapse at fitting {}: removed {} reducer(s) it can do without", fk,
                len(reds))
        else:
            log(u"collapse at fitting {}: rolled back: {}", fk,
                u"; ".join(collector.errors[:2]) or u"-")


OFFSET_PARAMS = ("OffsetHeight", "OffsetWidth")   # reducer families that place
                                                   # the small end by these
ALIGN_TOL = 0.5 * MM


def _off_axis(t):
    """How far (ft) a reducer's small end sits off its large end's axis."""
    cs = physical_connectors(t)
    if len(cs) != 2:
        return 0.0
    a, b = cs
    v = b.Origin.Subtract(a.Origin)
    z = a.CoordinateSystem.BasisZ
    return v.Subtract(z.Multiply(v.DotProduct(z))).GetLength()


def _reducers_near(doc, plan):
    """Transitions touching any pipe of the sized network (re-read: pieces
    and reducers made since the walk included)."""
    out = {}
    pipes = [e for e in plan.elems.values() if isinstance(e, Pipe)]
    pipes += [ch.pipe for ch in plan.changes]
    for p in pipes:
        try:
            if not p.IsValidObject:
                continue
            conns = physical_connectors(p)
        except Exception:
            continue
        for c in conns:
            if not c.IsConnected:
                continue
            for r in c.AllRefs:
                o = r.Owner
                if o is not None and _part_type(o) == DB.PartType.Transition:
                    out[eid_int(o.Id)] = o
    return out


def center_reducers(doc, plan, collector_factory):
    """Keep every reducer concentric: families that place the small end by
    OffsetHeight / OffsetWidth keep the value from the size they were made
    at, so after a resize the small pipe (and all after it) shifts by
    offset - large radius. Set them to the large end's radius, one
    transaction per reducer; a reducer that stays off its axis is listed."""
    from mepalign_core import start_transaction
    log = plan.log
    for k, t in _reducers_near(doc, plan).items():
        off = _off_axis(t)
        if off <= ALIGN_TOL:
            continue
        cs = physical_connectors(t)
        r_big = max(c.Radius for c in cs)
        pars = [t.LookupParameter(n) for n in OFFSET_PARAMS]
        pars = [p for p in pars if p is not None and not p.IsReadOnly]
        if not pars:
            plan.red_off.append((t, off))
            log(u"reducer {}: {:.1f} mm off its axis, no offset parameter to fix it", k,
                off / MM)
            continue
        collector = collector_factory()
        tx = start_transaction(doc, "Centre a reducer", collector)
        try:
            for p in pars:
                p.Set(r_big)
            doc.Regenerate()
            after = _off_axis(t)
            if after > ALIGN_TOL:
                tx.RollBack()
                plan.red_off.append((t, off))
                log(u"reducer {}: still {:.1f} mm off after setting {} = {:.1f} mm: "
                    u"rolled back", k, after / MM, u"/".join(OFFSET_PARAMS), r_big / MM)
                continue
            status = tx.Commit()
        except Exception as ex:
            if tx.HasStarted() and not tx.HasEnded():
                tx.RollBack()
            plan.red_off.append((t, off))
            log(u"reducer {}: centring FAILED: {}", k, ex)
            continue
        if status == DB.TransactionStatus.Committed:
            plan.red_centred += 1
            log(u"reducer {}: was {:.1f} mm off its axis, centred", k, off / MM)
        else:
            plan.red_off.append((t, off))
            log(u"reducer {}: centring rolled back: {}", k,
                u"; ".join(collector.errors[:2]) or u"-")


def _uniq(msgs):
    seen, out = set(), []
    for m in msgs or []:
        if m not in seen:
            seen.add(m)
            out.append(m)
    return out


def _tx_log(log, what, status, collector):
    """One log line for a transaction, only when it didn't commit cleanly."""
    if status == DB.TransactionStatus.Committed and not collector.errors \
            and not collector.warnings:
        return
    log(u"size: {} transaction {}; Revit errors: {}; warnings: {}", what, status,
        u" | ".join(_uniq(collector.errors)) or u"-",
        u" | ".join(_uniq(collector.warnings)) or u"-")


def apply_plan(doc, plan, collector, gap_mm=GAP_MM):
    """Set the new diameters, resize the fittings, slide the reducers
    gap_mm off the fitting they touch (0: leave them). One undo step."""
    import traceback
    from mepalign_core import start_transaction
    log = plan.log
    group = DB.TransactionGroup(doc, "Size sprinkler pipes (NFPA 13 schedule)")
    group.Start()
    t = t2 = t3 = None
    try:
        t = start_transaction(doc, "Set pipe diameters", collector)
        for ch in sorted(plan.changes, key=lambda c: -c.new_mm):
            try:
                par = ch.pipe.get_Parameter(
                    DB.BuiltInParameter.RBS_PIPE_DIAMETER_PARAM)
                if par is None or par.IsReadOnly:
                    ch.ok, ch.note = False, u"diameter is read-only"
                    log(u"size: pipe {}: diameter is read-only", eid_int(ch.pipe.Id))
                    continue
                par.Set(ch.new_mm * MM)
                ch.ok = True
            except Exception as ex:
                ch.ok, ch.note = False, u"{}".format(ex)
                log(u"size: pipe {}: FAILED {:g} -> {:g} mm: {}", eid_int(ch.pipe.Id),
                    ch.old_mm, ch.new_mm, ex)
        doc.Regenerate()
        status = t.Commit()
        _tx_log(log, u"diameters", status, collector)
        if status != DB.TransactionStatus.Committed:
            for ch in plan.changes:
                ch.ok = False
                ch.note = u"rolled back: " + u"; ".join(collector.errors[:2])
            group.RollBack()
            return

        cf = type(collector)
        # tee-run size steps stay glued here; place_run_reducers swaps each
        # for a set-back reducer in one transaction (or keeps it)
        collapse_transitions(doc, plan, cf, take_run_steps=False)
        c2 = cf()
        t2 = start_transaction(doc, "Resize fittings", c2)
        fits = resize_fittings(doc, plan)
        status = t2.Commit()
        _tx_log(log, u"fittings", status, c2)
        if status != DB.TransactionStatus.Committed:
            plan.fit_bad.append((None, u"fitting resize rolled back: " +
                                 u"; ".join(c2.errors[:2])))
            plan.fit_fixed = 0
        if gap_mm > 0:
            # reducers still glued to an elbow (or other fitting): slide them
            c3 = cf()
            t3 = start_transaction(doc, "Set reducers back from fittings", c3)
            moved = plan.red_moved
            separate_reducers(doc, plan, _fittings_near(plan), gap_mm)
            status = t3.Commit()
            _tx_log(log, u"reducer slide", status, c3)
            if status != DB.TransactionStatus.Committed:
                plan.red_moved = moved
                plan.fit_bad.append((None, u"reducer slide rolled back: " +
                                     u"; ".join(c3.errors[:2])))
            place_run_reducers(doc, plan, _fittings_near(plan), gap_mm, cf)
        else:
            log(u"reducer distance 0: reducers left on their fittings")
        center_reducers(doc, plan, cf)
        group.Assimilate()
    except Exception:
        log(u"size: EXCEPTION\n{}", traceback.format_exc())
        # close an open transaction first, or RollBack() on the group throws
        # and hides the real error
        for tx in (t3, t2, t):
            try:
                if tx is not None and tx.HasStarted() and not tx.HasEnded():
                    tx.RollBack()
            except Exception:
                pass
        if group.HasStarted() and not group.HasEnded():
            group.RollBack()
        raise


# --------------------------------------------------------------------------
# NFPA 13 pipe schedule (Pipe & Size Sprinklers V2.1)
# --------------------------------------------------------------------------
HAZARD_CHOICES = (u"auto", u"light", u"oh1")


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
    avail = available_sizes_mm(pipe)
    for mm in avail:
        if nominal_in(mm) == inch:
            return mm
    return pick_available(data.DN_MM[inch], avail)


def end_connector_near(pipe, xyz):
    """The pipe's end connector nearest xyz."""
    best, bd = None, None
    for c in physical_connectors(pipe):
        if c.ConnectorType != DB.ConnectorType.End:
            continue
        d = c.Origin.DistanceTo(xyz)
        if bd is None or d < bd:
            best, bd = c, d
    return best


def schedule_table_key(hazard):
    """'light' or 'oh1' (the two NFPA 13 steel schedules); None for Extra
    Hazard or an unknown key."""
    if hazard == u"light":
        return u"light"
    if hazard in (u"oh1", u"oh2"):
        return u"oh1"
    return None


def resolve_hazard(choice, heads):
    """(schedule key or None, note). choice: 'auto' (the hazard most heads
    carry in their Distribute Sprinklers data), 'light' or 'oh1'."""
    if choice in (u"light", u"oh1"):
        return choice, u"set in the dialog"
    votes = {}
    total = 0
    for h in heads:
        total += 1
        rec = fpd_store.read(h)
        hz = rec.get("hz") if isinstance(rec, dict) else None
        if hz:
            votes[hz] = votes.get(hz, 0) + 1
    if not votes:
        return u"oh1", (u"no Distribute data on the heads: Ordinary Hazard "
                        u"(the more conservative schedule)")
    hz = max(sorted(votes), key=lambda k: votes[k])
    key = schedule_table_key(hz)
    label = data.HAZARDS.get(hz, {}).get("label", hz)
    if key is None:
        return None, (u"the heads are {}: NFPA 13 does not allow the pipe "
                      u"schedule for new Extra Hazard systems (hydraulic "
                      u"calculation needed)".format(label))
    note = u"{}, from the Distribute data of {} of {} head(s)".format(
        label, votes[hz], total)
    if len(votes) > 1:
        note += u" (mixed hazards in the network)"
    return key, note


class SizeResult(object):
    def __init__(self):
        self.ok = False
        self.reason = u""
        self.changes = []        # Change
        self.same = 0
        self.over = []           # (pipe, heads) beyond the schedule
        self.nosize = []         # (pipe, wanted mm) not in its pipe type
        self.hazard = None       # schedule key used
        self.hazard_note = u""
        self.secs = 0.0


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


def size_schedule(doc, seeds, root_pipe=None, keep_ids=None, inlet_xyz=None,
                  hazard=u"auto", log=None):
    """NFPA 13 pipe schedule (steel, Light or Ordinary Hazard) by heads fed
    downstream, nothing else. The flow runs away from root_pipe when it is
    known (the walk never leaves it through its connector at inlet_xyz, so
    nothing upstream is counted or resized), else from the largest pipe of
    each network. keep_ids: ids (int) of pipes that may change; None = all.
    hazard: 'auto' | 'light' | 'oh1'; log(msg, *format args): debug lines.
    Returns (ScheduleNet, SizeResult)."""
    log = log or _nolog
    t0 = time.time()
    sn = ScheduleNet()
    res = SizeResult()
    stop = None
    if root_pipe is not None and inlet_xyz is not None:
        ic = end_connector_near(root_pipe, inlet_xyz)
        if ic is not None:
            stop = (eid_int(root_pipe.Id), ic.Id)
    elems, adj = build_network(doc, list(seeds), stop)
    sn.elems = elems
    heads = [e for e in elems.values() if _cat(e) == CAT_SPRINKLER]
    sn.heads = len(heads)
    key, note = (None, u"") if not sn.heads else resolve_hazard(hazard, heads)
    log(u"schedule: seeds {}, walk stops at root {} connector {}; walked {} element(s), "
        u"{} head(s); hazard '{}' -> table {} ({})",
        u",".join(u"{}".format(eid_int(s.Id)) for s in seeds),
        eid_int(root_pipe.Id) if root_pipe is not None else u"-",
        stop[1] if stop else u"- (whole network)", len(elems), sn.heads, hazard, key, note)
    if not sn.heads:
        res.reason = u"no sprinkler in the network"
        return sn, res
    res.hazard, res.hazard_note = key, note
    if key is None:
        res.reason = note
        return sn, res
    root_id = eid_int(root_pipe.Id) if root_pipe is not None else None
    no_heads, kept, same, changed = [], [], [], []
    for comp in components(adj):
        root, count, loops = sprinklers_below(elems, adj, comp, root_id)
        if root is None:
            continue
        sn.networks += 1
        sn.loops += loops
        log(u"schedule: network from root {} ({} elements, {} loop(s))", root,
            len(comp), loops)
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
                no_heads.append(k)
                continue
            if keep_ids is not None and k not in keep_ids:
                res.same += 1
                kept.append(k)
                continue
            want = data.schedule_size_mm(key, n)
            if want is None:
                res.over.append((pipe, n))
                log(u"schedule: pipe {}: {} heads, BEYOND the schedule", k, n)
                continue
            use = pick_size_mm(pipe, nominal_in(want))
            if use is None:
                res.nosize.append((pipe, want))
                log(u"schedule: pipe {}: {} heads -> {:g} mm, NOT in its pipe type "
                    u"(sizes {})", k, n, want, available_sizes_mm(pipe))
                continue
            old = pipe_diameter_mm(pipe)
            if abs(old - use) <= TOL_MM:
                res.same += 1
                same.append(k)
            else:
                res.changes.append(Change(pipe, old, use, n))
                changed.append(u"{} {}h {:g}->{:g}".format(k, n, old, use))
    log(u"schedule: {} pipe(s) already right{}{}; {} to change{}", len(same),
        u", {} with no head downstream ({})".format(len(no_heads), u",".join(
            u"{}".format(k) for k in no_heads)) if no_heads else u"",
        u", {} existing kept".format(len(kept)) if kept else u"",
        len(changed), u": " + u"; ".join(changed) if changed else u"")
    if sn.loops:
        res.reason = (u"the network has {} loop(s) (grid / looped mains): the pipe "
                      u"schedule needs a tree".format(sn.loops))
        return sn, res
    res.ok = True
    res.secs = time.time() - t0
    return sn, res


def apply_sizes(doc, sn, res, collector, gap_mm=GAP_MM, log=None):
    """Set the diameters, resize fittings, slide reducers gap_mm off the
    fittings (one group). Returns the sizing Plan (report data)."""
    plan = Plan()
    plan.log = log or _nolog
    plan.changes = res.changes
    plan.elems = sn.elems
    if plan.changes:
        apply_plan(doc, plan, collector, gap_mm)
    return plan
