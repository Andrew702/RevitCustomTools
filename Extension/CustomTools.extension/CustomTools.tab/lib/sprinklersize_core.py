# -*- coding: utf-8 -*-
"""Core logic for the "Size Sprinkler Pipes" button.

Sizes the fire-protection pipes visible in the active view by the NFPA 13
Ordinary Hazard pipe schedule (steel pipe, Table 19.3.2.2.1): the size of a
pipe depends on how many sprinklers it feeds downstream.

How the flow direction is found: the pipe network is walked through its
connectors (pipes, fittings, accessories, sprinklers). The LARGEST pipe of
each connected network is taken as the feed end, and a spanning tree is
grown from it. Sprinklers below a pipe in that tree are the ones it feeds.
Networks with loops (grids) cannot be sized this way and are reported.

Pipes that feed more than 100 sprinklers are outside the schedule (NFPA 13
needs hydraulic calculations there) and are left unchanged and listed.

Python 2/3 compatible syntax. No UI here (see the pushbutton script).
"""
from __future__ import print_function

from pyrevit import DB
from Autodesk.Revit.DB.Plumbing import Pipe

from mepalign_core import MM, eid_int, physical_connectors

BIC = DB.BuiltInCategory
CAT_PIPE = int(BIC.OST_PipeCurves)
CAT_SPRINKLER = int(BIC.OST_Sprinklers)
NETWORK_CATS = (CAT_PIPE, CAT_SPRINKLER,
                int(BIC.OST_PipeFitting), int(BIC.OST_PipeAccessory))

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
def _neighbours(doc, el, cache):
    """Elements joined to `el` through its connectors (network cats only)."""
    out = []
    for c in physical_connectors(el):
        if not c.IsConnected:
            continue
        for r in c.AllRefs:
            owner = r.Owner
            if owner is None or owner.Id == el.Id:
                continue
            if _cat(owner) in NETWORK_CATS:
                out.append(owner)
                cache[eid_int(owner.Id)] = owner
    return out


def build_network(doc, seeds):
    """Walk the connectors from `seeds`. Returns ({id: element},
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
        ns = _neighbours(doc, el, found)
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


def sprinklers_below(elems, adj, comp):
    """Spanning tree from the root. Returns (root id, {id: sprinklers at or
    below}, loop edge count)."""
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


def make_plan(doc, view, only_ids=None):
    """Work out the new size of every fire-protection pipe in the view.
    With `only_ids` (set of ints) only those pipes are changed, but the
    whole network is still walked so the sprinkler counts stay right."""
    plan = Plan()
    pipes = [p for p in (DB.FilteredElementCollector(doc, view.Id)
                         .OfCategory(BIC.OST_PipeCurves)
                         .WhereElementIsNotElementType())
             if isinstance(p, Pipe) and is_fire_protection(doc, p)]
    in_view = dict((eid_int(p.Id), p) for p in pipes)
    if not pipes:
        return plan

    elems, adj = build_network(doc, pipes)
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


def apply_plan(doc, plan, collector):
    """Set the new diameters. Largest pipes first so fittings follow."""
    from mepalign_core import start_transaction
    t = start_transaction(doc, "Size sprinkler pipes (NFPA 13 OH)", collector)
    try:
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
        status = t.Commit()
        if status != DB.TransactionStatus.Committed:
            for ch in plan.changes:
                ch.ok = False
                ch.note = u"rolled back: " + u"; ".join(collector.errors[:2])
    except Exception:
        t.RollBack()
        raise


def delete_pipe_tags(doc, view):
    """Delete the pipe tags in `view`. Returns how many."""
    ids = [t.Id for t in (DB.FilteredElementCollector(doc, view.Id)
                          .OfCategory(BIC.OST_PipeTags)
                          .WhereElementIsNotElementType())]
    if not ids:
        return 0
    t = DB.Transaction(doc, "Delete pipe tags in view")
    t.Start()
    try:
        for i in ids:
            doc.Delete(i)
        t.Commit()
    except Exception:
        t.RollBack()
        raise
    return len(ids)
