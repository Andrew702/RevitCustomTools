# -*- coding: utf-8 -*-
"""Network walk and size application shared by "Pipe & Size Sprinklers".

- build_network / components: walk a pipe network through its connectors
  (pipes, fittings, accessories, sprinklers);
- available_sizes_mm / pick_available / pipe_diameter_mm: pipe sizes;
- apply_plan: set new diameters, resize the fittings to their pipes and slide
  reducers that sit against a fitting (one undo step);
- make_plan: the older NFPA 13 Ordinary Hazard pipe-schedule sizing of a
  view (kept for reference; Pipe & Size uses sprinklerhydro_core).

Python 2/3 compatible syntax. No UI here.
"""
from __future__ import print_function

from pyrevit import DB
from Autodesk.Revit.DB.Plumbing import Pipe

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
        self.red_skipped = []    # (reducer, text)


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


GAP_MM = 100.0          # clear pipe between a fitting and a slid reducer
MIN_LEFT_MM = 50.0      # keep at least this much pipe on the far side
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
    """Fittings (not pipes/sprinklers) that touch a pipe that was resized."""
    changed = set(eid_int(ch.pipe.Id) for ch in plan.changes if ch.ok)
    out = {}
    for k, el in plan.elems.items():
        if _cat(el) != int(BIC.OST_PipeFitting):
            continue
        for c in physical_connectors(el):
            if not c.IsConnected:
                continue
            for r in c.AllRefs:
                if eid_int(r.Owner.Id) in changed:
                    out[k] = el
    return out


def resize_fittings(doc, plan):
    """Match every fitting connector to the pipe now joined to it (two
    passes: a connector that refuses first often accepts after the others
    changed)."""
    fits = _fittings_near(plan)
    for _ in range(2):
        for el in fits.values():
            for c in physical_connectors(el):
                other = _pipe_end(c) if c.IsConnected else None
                if other is None or abs(c.Radius - other.Radius) <= R_TOL:
                    continue
                try:
                    c.Radius = other.Radius
                except Exception:
                    pass
        doc.Regenerate()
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
            plan.fit_bad.append(
                (el, u"connector size differs from its pipe - needs a "
                     u"reducer or a manual resize"))
    return fits


def _other_side(t, c):
    for x in physical_connectors(t):
        if x.Id != c.Id:
            return x
    return None


def separate_reducers(doc, plan, fits):
    """Slide each reducer that sits right against another fitting a short
    way along its pipe, and join the fitting to it with a new piece of
    pipe."""
    for k, t in list(fits.items()):
        if _part_type(t) != DB.PartType.Transition:
            continue
        conns = physical_connectors(t)
        if len(conns) != 2:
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
            continue
        gc, gref = glued
        oc = _other_side(t, gc)
        pipe_ref = _pipe_end(oc) if oc is not None and oc.IsConnected else None
        if pipe_ref is None:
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
        if room < GAP_MM + MIN_LEFT_MM:
            plan.red_skipped.append((t, u"only {:.0f} mm of pipe beyond it"
                                     .format(room)))
            continue
        sub = DB.SubTransaction(doc)
        sub.Start()
        try:
            gc.DisconnectFrom(gref)
            DB.ElementTransformUtils.MoveElement(
                doc, t.Id, axis.Multiply(GAP_MM * MM))
            doc.Regenerate()
            if not oc.IsConnected:
                raise Exception("far pipe came loose")
            Pipe.Create(doc, pipe.GetTypeId(), pipe.ReferenceLevel.Id,
                        gref, gc)
            sub.Commit()
            plan.red_moved += 1
        except Exception as ex:
            sub.RollBack()
            plan.red_skipped.append((t, u"{}".format(ex)))


def apply_plan(doc, plan, collector):
    """Set the new diameters, resize the fittings, slide the reducers.
    One undo step."""
    from mepalign_core import start_transaction
    group = DB.TransactionGroup(doc, "Size sprinkler pipes (NFPA 13 OH)")
    group.Start()
    t = t2 = None
    try:
        t = start_transaction(doc, "Set pipe diameters", collector)
        for ch in sorted(plan.changes, key=lambda c: -c.new_mm):
            try:
                par = ch.pipe.get_Parameter(
                    DB.BuiltInParameter.RBS_PIPE_DIAMETER_PARAM)
                if par is None or par.IsReadOnly:
                    ch.ok, ch.note = False, u"diameter is read-only"
                    continue
                par.Set(ch.new_mm * MM)
                ch.ok = True
            except Exception as ex:
                ch.ok, ch.note = False, u"{}".format(ex)
        doc.Regenerate()
        if t.Commit() != DB.TransactionStatus.Committed:
            for ch in plan.changes:
                ch.ok = False
                ch.note = u"rolled back: " + u"; ".join(collector.errors[:2])
            group.RollBack()
            return

        t2 = start_transaction(doc, "Resize fittings and reducers", collector)
        fits = resize_fittings(doc, plan)
        separate_reducers(doc, plan, fits)
        if t2.Commit() != DB.TransactionStatus.Committed:
            plan.fit_bad.append((None, u"fitting/reducer step rolled back: " +
                                 u"; ".join(collector.errors[:2])))
        group.Assimilate()
    except Exception:
        # close an open transaction first, or RollBack() on the group throws
        # and hides the real error
        for tx in (t2, t):
            try:
                if tx is not None and tx.HasStarted() and not tx.HasEnded():
                    tx.RollBack()
            except Exception:
                pass
        if group.HasStarted() and not group.HasEnded():
            group.RollBack()
        raise
