# -*- coding: utf-8 -*-
"""Branch-line piping for "Pipe & Size Sprinklers": pipe free heads to a
straight main (picked by the user, or a main run routed from a riser).

Layout (perpendicular rows, a classic tree):
- The main is a straight horizontal pipe A -> B. u = along it, n = across
  it (horizontal). Every head connector gets s (along) and t (across).
- Heads whose s fall within the row tolerance share a ROW: one branch line
  across the main at s_r, at the branch elevation zb.
- A head off its row by less than the min straight length is snapped onto
  it (moved along u) when allowed; further off, it gets an ARM-OVER (a short
  pipe along u at zb, then its drop).
- zb != zm: a vertical RISER joins main and branch (tee on the main; tee on
  the branch when heads are on both sides, elbow when only on one).
  zb == zm: the branch tees straight into the main (never a cross: a
  centre-fed branch at the main's elevation is refused).
- Each head hangs off the branch on a vertical DROP (pendent, connector
  pointing up) or SPRIG (upright, pointing down): tee on the branch, elbow at
  the branch's last head.

plan_rows() works on plain numbers (feet) so it can be tested without Revit.
apply_row() makes the model changes for one row.
"""
from __future__ import print_function

import math

MM = 1.0 / 304.8
SNAP_EPS = 1.0 * MM          # a head this close to its row is on it
LEVEL_EPS = 1.0 * MM         # branch elevation == main elevation
MAX_PER_SIDE = 8             # NFPA 13 pipe schedule, heads per side of a branch


class Opts(object):
    """Dialog values (mm) in feet where noted."""

    def __init__(self, row_tol_mm=300.0, min_straight_mm=150.0, snap=True,
                 max_arm_mm=4600.0):
        self.row_tol = row_tol_mm * MM
        self.min_straight = min_straight_mm * MM
        self.snap = snap
        self.max_arm = max_arm_mm * MM     # longest arm off a nearby branch


class HeadInfo(object):
    """One selected head, read from the model into plain values."""

    def __init__(self, hid, x, y, z, dir_z, radius, connected, label=u""):
        self.id = hid
        self.x, self.y, self.z = x, y, z      # connector origin (ft)
        self.dir_z = dir_z                    # connector direction, z part
        self.radius = radius                  # connector radius (ft)
        self.connected = connected
        self.label = label
        self.s = 0.0
        self.t = 0.0
        self.ds = 0.0         # s - s_r
        self.move = 0.0       # snap distance along u (ft), 0 = no move
        self.arm = False      # needs an arm-over
        self.lt = None        # L-shaped arm-over: t where it leaves the branch


class Row(object):
    def __init__(self, s):
        self.s = s
        self.heads = []
        self.centre = False
        self.t_start = 0.0
        self.t_end = 0.0
        self.skipped = []      # (head, reason) dropped from this row
        self.members = []      # heads assigned to this line (before checks)
        self.joined = []       # lone heads from elsewhere hooked onto it
        self.problem = None    # the whole row is not piped (reason)
        self.warnings = []
        # filled by apply_row
        self.done = False
        self.error = None
        self.new_ids = []


class PipePlan(object):
    def __init__(self):
        self.rows = []
        self.clearances = (0.0, 0.0, 0.0)   # main, riser, branch (ft)
        self.skipped = []      # (head, reason) never put in a row
        self.error = None      # the whole run can't go ahead
        self.zb = 0.0
        self.riser = False
        self.ext_a = 0.0       # main extension before its start (ft)
        self.ext_b = 0.0       # main extension past its end (ft)

    @property
    def ok_rows(self):
        return [r for r in self.rows if not r.problem and r.heads]

    @property
    def piped_heads(self):
        return sum(len(r.heads) for r in self.ok_rows)

    def all_skipped(self):
        out = list(self.skipped)
        for r in self.rows:
            out.extend(r.skipped)
            if r.problem:
                out.extend((h, r.problem) for h in r.heads)
        return out


def frame(a, b):
    """(u, n, length) of the main A->B in XY."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dy)
    u = (dx / L, dy / L)
    n = (-u[1], u[0])
    return u, n, L


def _mm(ft):
    return ft / MM


RED_LEFT = 50 * MM           # pipe kept past a reducer (sprinklersize_core.MIN_LEFT_MM)
RED_SPOOL = 25 * MM          # least clear spool before it (sprinklersize_core.MIN_SLIDE_MM)


def tee_spacing(dia):
    """Centre-to-centre distance two tees on a pipe of diameter dia (ft)
    need so a reducer fits between them at the bare minimum the sizing step
    places: about one diameter of tee body each side, two of reducer, half
    a diameter for the tee growing to the larger size, the shortest clear
    spool and the pipe kept past the reducer."""
    return 4.5 * dia + RED_SPOOL + RED_LEFT


def plan_rows(a, b, zm, heads, zb, opts, main_dia=0.0, drop_dia=0.0,
              main_tap=False, cross_ok=True, free_a=False, free_b=False,
              max_ext=0.0, blocked=(), path_ok=None, main_spacing=0.0,
              node_clear=None):
    """a, b: main end points (x, y); zm: main centre z; zb: branch z.
    main_dia / drop_dia (ft) size the fittings, so the clearances below are
    straight pipe PLUS fitting body, not centre to centre.
    main_tap: the main's type makes taps; cross_ok: its prefs have a cross.
    free_a / free_b: the main's start / end connects to nothing, so it may
    be extended by up to max_ext (ft) for a branch at (or past) that end.
    blocked: s of fittings already on the main; new tees keep clear of them.
    path_ok(s0, t0, s1, t1): when given, a new pipe from (s0, t0) to (s1, t1)
    must pass it (e.g. stay inside a room); a lone head only joins a branch,
    or gets its own, along pipes that pass.
    main_spacing (ft): tees on the main keep at least this far apart (and
    from its ends / fittings), when more than straight pipe + fitting.
    node_clear(n): when given, the least distance (ft) between the tees on
    a branch line of n heads (e.g. tee_spacing of its pipe size).
    Rows of 2+ heads get a branch line each; every lone head goes to its
    NEAREST line: an arm off one of those branches, or its own short branch
    to the main when the main is nearer.
    Returns a PipePlan (pure data); plan.ext_a / ext_b = extensions."""
    plan = PipePlan()
    plan.zb = zb
    dz = zb - zm
    # fitting allowances: a tee on the main reaches about one main diameter
    # each way; on the branch, about one drop diameter
    main_clear = max(opts.min_straight + main_dia, main_spacing)
    riser_min = opts.min_straight + main_dia / 2.0 + drop_dia
    branch_clear = opts.min_straight + drop_dia
    plan.clearances = (main_clear, riser_min, branch_clear)
    if abs(dz) <= LEVEL_EPS:
        plan.riser = False
        plan.zb = zm           # exactly on the main's centreline
        zb = zm
    elif abs(dz) < riser_min:
        plan.error = (u"The branch elevation is {:.0f} mm from the main's centre: "
                      u"use the main's elevation, or at least {:.0f} mm above or "
                      u"below it (straight pipe + fittings).".format(
                          _mm(abs(dz)), _mm(riser_min)))
        return plan
    else:
        plan.riser = True
    u, n, L = frame(a, b)

    usable = []
    for h in heads:
        if h.connected:
            plan.skipped.append((h, u"already connected"))
            continue
        if abs(h.dir_z) < 0.9:
            plan.skipped.append((h, u"connector is not vertical (sidewall?): not "
                                    u"supported yet"))
            continue
        gap = (zb - h.z) if h.dir_z > 0 else (h.z - zb)
        if gap < branch_clear:
            side = u"below" if h.dir_z > 0 else u"above"
            plan.skipped.append((h, u"its connector must be at least {:.0f} mm {} "
                                    u"the branch elevation".format(
                                        _mm(branch_clear), side)))
            continue
        h.s = (h.x - a[0]) * u[0] + (h.y - a[1]) * u[1]
        h.t = (h.x - a[0]) * n[0] + (h.y - a[1]) * n[1]
        if abs(h.t) < opts.min_straight + main_dia / 2.0 + drop_dia:
            plan.skipped.append((h, u"right over the main ({:.0f} mm across)".format(
                _mm(abs(h.t)))))
            continue
        usable.append(h)

    # rows: a row spans at most the row tolerance along the main
    usable.sort(key=lambda h: h.s)
    groups = []
    for h in usable:
        if groups and h.s - groups[-1][0].s <= opts.row_tol:
            groups[-1].append(h)
        else:
            groups.append([h])

    def _median(g):
        ss = sorted(h.s for h in g)
        m = len(ss) // 2
        return ss[m] if len(ss) % 2 else (ss[m - 1] + ss[m]) / 2.0

    # extend a free end of the main just enough for the tees near it
    for s_r in [_median(g) for g in groups]:
        need_a = main_clear - s_r            # > 0: too close to / past start
        need_b = s_r - (L - main_clear)      # > 0: too close to / past end
        if need_a > 0 and free_a and need_a <= max_ext:
            plan.ext_a = max(plan.ext_a, need_a)
        if need_b > 0 and free_b and need_b <= max_ext:
            plan.ext_b = max(plan.ext_b, need_b)
    lo = main_clear - plan.ext_a
    hi = L + plan.ext_b - main_clear
    taken = []                               # tee positions used on the main

    def _tee_at(s):
        """(s on the main for a new tee near s, None) or (None, reason)."""
        if s < lo - 1e-6 or s > hi + 1e-6:
            return None, _end_problem(s < lo, free_a if s < lo else free_b,
                                      main_clear - s if s < lo else s - (L - main_clear),
                                      main_clear, max_ext)
        near = list(blocked) + taken
        if _clear_of(s, near, main_clear):
            return s, None
        moved = _slide_clear(s, near, main_clear, lo, hi, opts.row_tol)
        if moved is None:
            return None, (u"its tee would land within {:.0f} mm of a fitting or "
                          u"another branch on the main, with no room to slide it"
                          .format(_mm(main_clear)))
        return moved, None

    # 1) rows of 2+ heads: a branch line each, teed into the main
    trunks = []
    lone = []
    for g in groups:
        if len(g) < 2:
            lone.extend(g)
            continue
        s_r, why = _tee_at(_median(g))
        row = Row(s_r if s_r is not None else _median(g))
        plan.rows.append(row)
        if why:
            row.heads = g
            row.problem = why
            continue
        if abs(s_r - _median(g)) > 1e-6:
            row.warnings.append(u"tee slid {:.0f} mm to clear a fitting on the "
                                u"main".format(_mm(abs(s_r - _median(g)))))
        taken.append(s_r)
        row.members = list(g)
        trunks.append(row)

    # 2) every lone head goes to its nearest line: its own short branch to
    #    the main, or an arm off a branch line made in step 1
    def _ok(s0, t0, s1, t1):
        return path_ok is None or path_ok(s0, t0, s1, t1)

    for h in sorted(lone, key=lambda x: abs(x.t)):
        best, cost = None, abs(h.t)          # own branch: |t| of new pipe
        own_s, own_why = _tee_at(h.s)
        if own_s is not None and not _ok(own_s, 0.0, own_s, h.t):
            own_s, own_why = None, u"its own branch line would leave the room"
        if own_s is None:
            cost = None
        for r in trunks:
            side = [m.t for m in r.members if m.t * h.t > 0]
            if not side or abs(h.s - r.s) > opts.max_arm:
                continue                     # other side of the main, or too far
            reach = max(abs(t) for t in side)
            if not _ok(r.s, h.t, h.s, h.t):
                continue                     # the arm-over would leave the room
            if abs(h.t) > reach and not _ok(r.s, math.copysign(reach, h.t), r.s, h.t):
                continue                     # so would the branch extension
            c = abs(h.s - r.s) + max(0.0, abs(h.t) - reach)
            if cost is None or c < cost:
                best, cost = r, c
        if best is not None:
            best.members.append(h)
            best.joined.append(h)
            continue
        if own_s is None:
            plan.skipped.append((h, own_why))
            continue
        row = Row(own_s)
        plan.rows.append(row)
        taken.append(own_s)
        row.members = [h]
        trunks.append(row)

    def _fill_row(row):
        node = branch_clear
        if node_clear is not None:
            node = max(node, node_clear(len(row.members)))
        _fill_row_impl(row, plan.riser, opts, branch_clear, main_tap, cross_ok, node)

    # 3) heads on each line: snap / arm-over, spacing along the branch
    for row in list(trunks):
        _fill_row(row)
        # a joined head that collides on that branch: its own branch instead
        for h, why in list(row.skipped):
            if h not in row.joined:
                continue
            own_s, _ = _tee_at(h.s)
            if own_s is None or not _ok(own_s, 0.0, own_s, h.t):
                continue
            row.skipped.remove((h, why))
            row.joined.remove(h)
            alone = Row(own_s)
            plan.rows.append(alone)
            taken.append(own_s)
            alone.members = [h]
            _fill_row(alone)
    plan.rows.sort(key=lambda r: r.s)
    # extend only for branches that are really piped
    ok = plan.ok_rows
    plan.ext_a = max([main_clear - r.s for r in ok if r.s < main_clear] + [0.0])
    plan.ext_b = max([r.s - (L - main_clear) for r in ok if r.s > L - main_clear] + [0.0])
    return plan


def _fill_row_impl(row, riser, opts, branch_clear, main_tap, cross_ok, node_clear=None):
    """Heads of one line: snap or arm-over each, spacing along the branch
    (node_clear between tees, default branch_clear), centre-feed checks."""
    for h in row.members:
        h.ds = h.s - row.s
        h.move = 0.0
        h.arm = False
        h.lt = None
        if abs(h.ds) <= SNAP_EPS:
            if h.ds:
                h.move = -h.ds      # tiny: always put it exactly on the row
        elif abs(h.ds) < branch_clear:
            if opts.snap:
                h.move = -h.ds
            else:
                row.skipped.append((h, u"{:.0f} mm off its branch line: too "
                                       u"short for an arm-over (turn on snapping "
                                       u"or move it)".format(_mm(abs(h.ds)))))
                continue
        else:
            h.arm = True
        row.heads.append(h)
    _place_nodes(row, node_clear or branch_clear, branch_clear)
    if row.heads and not riser and row.centre:
        if main_tap:
            row.problem = (u"heads on both sides at the main's elevation can't "
                           u"use taps: set a branch elevation above or below")
        elif not cross_ok:
            row.problem = (u"heads on both sides at the main's elevation need a "
                           u"cross, and the main's pipe type has none: set a "
                           u"branch elevation above or below")


def _clear_of(s, spots, clear):
    return all(abs(s - b) >= clear - 1e-6 for b in spots)


def _slide_clear(s, spots, clear, lo, hi, tol):
    """Nearest s' within tol of s that is `clear` from every spot and inside
    [lo, hi], or None."""
    cands = []
    for b in spots:
        for c in (b - clear, b + clear):
            if lo - 1e-6 <= c <= hi + 1e-6 and abs(c - s) <= tol + 1e-6 \
                    and _clear_of(c, spots, clear):
                cands.append(c)
    return min(cands, key=lambda c: abs(c - s)) if cands else None


def _end_problem(at_start, free, need, main_clear, max_ext):
    end = u"start" if at_start else u"end"
    if need > main_clear:
        head = u"its branch is {:.0f} mm past the main's {}".format(
            _mm(need - main_clear), end)
    else:
        head = (u"its branch would be within {:.0f} mm (tee + straight pipe) of "
                u"the main's {}".format(_mm(main_clear), end))
    if not free:
        return head + u", which is connected: the main can't be extended there"
    if max_ext <= 0:
        return head + u": tick 'Extend the main' or extend it by hand"
    return (head + u": it needs {:.0f} mm more main, over the {:.0f} mm "
            u"extension limit".format(_mm(need), _mm(max_ext)))


def _place_nodes(row, clear, first_clear=None):
    """Keep heads whose junction on the branch is at least `clear` from
    every other head junction, and `first_clear` (default clear) from the
    main/riser junction at t = 0: the pipe from there to the first head
    tee carries the whole branch, so it never needs a reducer."""
    first = clear if first_clear is None else first_clear
    taken = []
    keep = []
    for h in sorted(row.heads, key=lambda h: abs(h.t)):
        if abs(h.t) < first or any(abs(h.t - t) < clear for t in taken):
            row.skipped.append((h, u"too close along the branch to another head "
                                   u"or the main (min {:.0f} mm with the fittings)"
                                   .format(_mm(clear if abs(h.t) >= first else first))))
            continue
        taken.append(h.t)
        keep.append(h)
    row.heads = sorted(keep, key=lambda h: h.t)
    if not row.heads:
        return
    ts = [h.t for h in row.heads]
    row.centre = min(ts) < 0 < max(ts)
    row.t_start = min(min(ts), 0.0)
    row.t_end = max(max(ts), 0.0)
    for side in (-1, 1):
        k = sum(1 for t in ts if t * side > 0)
        if k > MAX_PER_SIDE:
            row.warnings.append(u"{} heads on one side of the main (NFPA pipe "
                                u"schedule allows {})".format(k, MAX_PER_SIDE))


# --------------------------------------------------------------------------
# Revit side
# --------------------------------------------------------------------------
def _db():
    from pyrevit import DB
    return DB


RUN_TOL = 2.0 * MM       # a piece this close to the line is on it
END_EPS = 2.0 * MM       # a row this close to the main's end sits on it


class Run(object):
    def __init__(self):
        self.pieces = []
        self.fittings = []          # (x, y) where a fitting or tap meets the line
        self.a = self.b = None      # extreme XY points of the line
        self.z = 0.0
        self.piece_a = self.piece_b = None
        self.free_a = self.free_b = False


def _on_line(p, o, d):
    """Distance of XYZ p from the line through o along unit d (3D)."""
    v = p.Subtract(o)
    return v.Subtract(d.Multiply(v.DotProduct(d))).GetLength()


def walk_run(doc, pipe):
    """The straight line of pipes through `pipe`: walk out of both ends
    through any fitting that continues in line (tee, coupling, reducer...)
    to the next collinear pipe; stop at elbows, equipment or open ends."""
    from Autodesk.Revit.DB.Plumbing import Pipe
    from mepalign_core import physical_connectors, nearest_connector, eid_int
    DB = _db()
    c = pipe.Location.Curve
    o = c.GetEndPoint(0)
    d = c.GetEndPoint(1).Subtract(o).Normalize()
    run = Run()
    run.pieces = [pipe]
    seen = set([eid_int(pipe.Id)])
    ends = {}                        # +1 / -1 -> (piece, end XYZ, free)

    for sign in (-1, 1):
        cur = pipe
        cur_end = c.GetEndPoint(0) if sign < 0 else c.GetEndPoint(1)
        free = False
        for _ in range(500):
            con = nearest_connector(cur, cur_end)
            if con is None or not con.IsConnected:
                free = True
                break
            nxt, at = None, None
            for ref in con.AllRefs:
                owner = ref.Owner
                if owner is None or eid_int(owner.Id) in seen:
                    continue
                if ref.ConnectorType != DB.ConnectorType.End:
                    continue
                if isinstance(owner, Pipe):           # pipe joined straight on
                    nxt, at = owner, ref
                    break
                run.fittings.append((con.Origin.X, con.Origin.Y))
                # the fitting's connector that carries on along the line
                for fc in physical_connectors(owner):
                    if fc.Id == ref.Id or not fc.IsConnected:
                        continue
                    ahead = fc.Origin.Subtract(con.Origin).DotProduct(d) * sign
                    if ahead <= RUN_TOL or _on_line(fc.Origin, o, d) > RUN_TOL:
                        continue
                    for r2 in fc.AllRefs:
                        if isinstance(r2.Owner, Pipe) and eid_int(r2.Owner.Id) not in seen:
                            nxt, at = r2.Owner, r2
                    if nxt is not None:
                        run.fittings.append((fc.Origin.X, fc.Origin.Y))
                        break
                break
            if nxt is None:
                break                                 # elbow, equipment, ...
            nc = nxt.Location.Curve
            q0, q1 = nc.GetEndPoint(0), nc.GetEndPoint(1)
            if _on_line(q0, o, d) > RUN_TOL or _on_line(q1, o, d) > RUN_TOL:
                break                                 # not in line
            seen.add(eid_int(nxt.Id))
            run.pieces.append(nxt)
            cur = nxt
            cur_end = q1 if q0.DistanceTo(at.Origin) < q1.DistanceTo(at.Origin) else q0
        ends[sign] = (cur, cur_end, free)

    # taps (and other fittings) sitting on the pieces' sides
    for p in run.pieces:
        for con in physical_connectors(p):
            if con.ConnectorType == DB.ConnectorType.Curve and con.IsConnected:
                run.fittings.append((con.Origin.X, con.Origin.Y))

    pa, ea, fa = ends[-1]
    pb, eb, fb = ends[1]
    run.a, run.b = (ea.X, ea.Y), (eb.X, eb.Y)
    run.z = (c.GetEndPoint(0).Z + c.GetEndPoint(1).Z) / 2.0
    run.piece_a, run.piece_b = pa, pb
    run.free_a, run.free_b = fa, fb
    return run


class Ctx(object):
    """Everything apply_row needs, read once."""

    def __init__(self, doc, main, pipe_type_id, level, drop_dia):
        DB = _db()
        self.doc = doc
        self.type_id = pipe_type_id
        self.level = level
        self.dia = drop_dia
        self.sys_id = main.get_Parameter(
            DB.BuiltInParameter.RBS_PIPING_SYSTEM_TYPE_PARAM).AsElementId()
        # the "main" is the whole straight line through the picked pipe:
        # every collinear piece reached through tees / couplings / reducers
        run = walk_run(doc, main)
        self.a, self.b = run.a, run.b
        self.zm = run.z
        self.u, self.n, self.L = frame(self.a, self.b)
        self.zb = self.zm                   # set from the plan
        self.riser = False                  # set from the plan
        self.main_run = [p.Id for p in run.pieces]   # grows as it gets split
        self.run_count = len(run.pieces)
        self.piece_a, self.piece_b = run.piece_a, run.piece_b
        self.free_a, self.free_b = run.free_a, run.free_b
        # where existing fittings / taps sit along the line (s, ft)
        self.blocked = [(p[0] - self.a[0]) * self.u[0] + (p[1] - self.a[1]) * self.u[1]
                        for p in run.fittings]
        main_type = doc.GetElement(main.GetTypeId())
        self.main_tap = _is_tap(main_type)
        self.main_cross = _has_rules(main_type, "Crosses")
        self.branch_tap = _is_tap(doc.GetElement(pipe_type_id))
        self.main_dia = max(p.get_Parameter(
            DB.BuiltInParameter.RBS_PIPE_DIAMETER_PARAM).AsDouble() for p in run.pieces)
        self.main = main
        try:
            self.system_name = main.MEPSystem.Name if main.MEPSystem else u""
        except Exception:
            self.system_name = u""

    def pt(self, s, t, z):
        DB = _db()
        return DB.XYZ(self.a[0] + self.u[0] * s + self.n[0] * t,
                      self.a[1] + self.u[1] * s + self.n[1] * t, z)


def _is_tap(pipe_type):
    DB = _db()
    try:
        return (pipe_type.RoutingPreferenceManager.PreferredJunctionType
                == DB.PreferredJunctionType.Tap)
    except Exception:
        return False


def _has_rules(pipe_type, group):
    """True when the type's routing preferences have rules in `group`
    (e.g. "Crosses"); True when it can't be read, so nothing is blocked."""
    DB = _db()
    try:
        g = getattr(DB.RoutingPreferenceRuleGroupType, group)
        return pipe_type.RoutingPreferenceManager.GetNumberOfRules(g) > 0
    except Exception:
        return True


def extend_main(ctx, ext_a, ext_b, collector_factory, start_transaction):
    """Lengthen the main past its free start/end (its own transaction, before
    any branch). Returns None, or the reason it failed."""
    DB = _db()
    if ext_a <= 0 and ext_b <= 0:
        return None
    doc = ctx.doc
    collector = collector_factory()
    t = start_transaction(doc, u"Connect sprinklers: extend main", collector)
    try:
        d = DB.XYZ(ctx.u[0], ctx.u[1], 0)
        # (piece, which end of the line it carries, signed move along u)
        moves = []
        if ext_a > 0:
            moves.append((ctx.piece_a, ctx.a, -ext_a))
        if ext_b > 0:
            moves.append((ctx.piece_b, ctx.b, ext_b))
        for piece, end_xy, dist in moves:
            c = piece.Location.Curve
            p0, p1 = c.GetEndPoint(0), c.GetEndPoint(1)
            far = DB.XYZ(end_xy[0], end_xy[1], p0.Z)
            move = d.Multiply(dist)
            if p0.DistanceTo(far) < p1.DistanceTo(far):
                p0 = p0.Add(move)
            else:
                p1 = p1.Add(move)
            piece.Location.Curve = DB.Line.CreateBound(p0, p1)
        if t.Commit() != DB.TransactionStatus.Committed:
            return u"; ".join(collector.errors[:2]) or u"rolled back"
        return None
    except Exception as ex:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        return u"{}".format(ex)


def _new_pipe(ctx, p0, p1, ids):
    from Autodesk.Revit.DB.Plumbing import Pipe
    DB = _db()
    pipe = Pipe.Create(ctx.doc, ctx.sys_id, ctx.type_id, ctx.level.Id, p0, p1)
    par = pipe.get_Parameter(DB.BuiltInParameter.RBS_PIPE_DIAMETER_PARAM)
    if par is not None and not par.IsReadOnly:
        par.Set(ctx.dia)
    ids.append(pipe.Id)
    return pipe


def _conn_at(el, p):
    from mepalign_core import nearest_connector
    return nearest_connector(el, p)


def _piece_at(doc, run, p):
    """The pipe of a run whose inside (not its ends) holds point p."""
    for pid in run:
        pipe = doc.GetElement(pid)
        if pipe is None:
            continue
        c = pipe.Location.Curve
        a, b = c.GetEndPoint(0), c.GetEndPoint(1)
        L = a.DistanceTo(b)
        da, db = a.DistanceTo(p), b.DistanceTo(p)
        if da > 1e-3 and db > 1e-3 and abs(da + db - L) < 1e-3:
            return pipe
    return None


def _split(doc, run, p):
    """Break the run's pipe at p. Returns (connector, connector) facing p."""
    from Autodesk.Revit.DB.Plumbing import PlumbingUtils
    pipe = _piece_at(doc, run, p)
    if pipe is None:
        raise Exception(u"no straight pipe left at the junction point (inside the "
                        u"previous fitting?): raise the min straight pipe")
    new_id = PlumbingUtils.BreakCurve(doc, pipe.Id, p)
    run.append(new_id)
    other = doc.GetElement(new_id)
    return _conn_at(pipe, p), _conn_at(other, p)


def _junction(doc, run, p, outlet, tap):
    """Tee (or tap) the outlet connector into the run at p."""
    if tap:
        pipe = _piece_at(doc, run, p)
        if pipe is None:
            raise Exception(u"no straight pipe left for the tap (inside the previous "
                            u"fitting?): raise the min straight pipe")
        return doc.Create.NewTakeoffFitting(outlet, pipe)
    c1, c2 = _split(doc, run, p)
    return doc.Create.NewTeeFitting(c1, c2, outlet)


def _xyz_text(p):
    """'36.915,14.433,38.550' (m): compact, for the run log."""
    return u"{:.3f},{:.3f},{:.3f}".format(p.X * 0.3048, p.Y * 0.3048, p.Z * 0.3048)


def _uniq(msgs):
    seen, out = set(), []
    for m in msgs:
        if m not in seen:
            seen.add(m)
            out.append(m)
    return out


def apply_row(ctx, row, heads_by_id, collector_factory, start_transaction, log=None):
    """Pipe one row in its own transaction (an error rolls back only this
    row). Returns True when committed. log(msg, *format args): debug lines."""
    import traceback
    from mepalign_core import eid_int
    DB = _db()
    if log is None:
        def log(msg, *args):
            pass
    doc = ctx.doc
    zb, zm = ctx.zb, ctx.zm
    saved_run = list(ctx.main_run)
    collector = collector_factory()
    t = start_transaction(doc, u"Connect sprinklers: branch", collector)
    ids = []
    tag = u"row s={:.0f}".format(_mm(row.s))
    step = u"start"
    log(u"{}: {} head(s), t {:.0f}..{:.0f} mm{}{}", tag, len(row.heads), _mm(row.t_start),
        _mm(row.t_end), u", riser" if ctx.riser else u"", u", CENTRE-FED" if row.centre else u"")
    try:
        # 0) snap heads onto the row
        step = u"snap heads"
        moved = []
        for h in row.heads:
            if h.move:
                DB.ElementTransformUtils.MoveElement(
                    doc, heads_by_id[h.id].Id,
                    DB.XYZ(ctx.u[0] * h.move, ctx.u[1] * h.move, 0))
                if abs(h.move) >= 0.5 * MM:
                    moved.append(u"{} {:+.0f}".format(h.id, _mm(h.move)))
        if moved:
            log(u"{}: heads moved onto the row (mm): {}", tag, u", ".join(moved))
        doc.Regenerate()

        # 1) pipes
        step = u"create branch / drops"
        q0 = ctx.pt(row.s, 0.0, zb)
        p_start = ctx.pt(row.s, row.t_start, zb)
        p_end = ctx.pt(row.s, row.t_end, zb)
        branch = _new_pipe(ctx, p_start, p_end, ids)
        branch_run = [branch.Id]
        riser = None
        if ctx.riser:
            riser = _new_pipe(ctx, ctx.pt(row.s, 0.0, zm), q0, ids)
        arms, arms2, drops = {}, {}, {}
        made = []
        for h in row.heads:
            nt = h.lt if h.lt is not None else h.t       # node on the branch
            on_branch = ctx.pt(row.s, nt, zb)
            top = ctx.pt(row.s + h.ds, h.t, zb) if h.arm else on_branch
            if h.arm and h.lt is not None:
                # L-shaped arm-over: along the stem, then across to the head
                corner = ctx.pt(row.s + h.ds, nt, zb)
                arms[h.id] = _new_pipe(ctx, on_branch, corner, ids)
                arms2[h.id] = _new_pipe(ctx, corner, top, ids)
            elif h.arm:
                arms[h.id] = _new_pipe(ctx, on_branch, top, ids)
            head_pt = ctx.pt(row.s + h.ds if h.arm else row.s, h.t, h.z)
            drops[h.id] = _new_pipe(ctx, top, head_pt, ids)
            made.append(u"{}{}:{}".format(
                h.id, u"(arm {}{})".format(eid_int(arms[h.id].Id),
                                           u"+{}".format(eid_int(arms2[h.id].Id))
                                           if h.id in arms2 else u"") if h.arm else u"",
                eid_int(drops[h.id].Id)))
        log(u"{}: branch {} {} -> {}{}; head:drop {}", tag, eid_int(branch.Id),
            _xyz_text(p_start), _xyz_text(p_end),
            u", riser {}".format(eid_int(riser.Id)) if riser else u"", u" ".join(made))
        doc.Regenerate()

        # 2) main <-> branch
        p_main = ctx.pt(row.s, 0.0, zm)
        at_main_end = (riser is None and ctx.free_b
                       and abs(row.s - ctx.L) < END_EPS)
        step = u"junction on the main"
        if at_main_end:
            # the row sits on the main's (stem's) free end: elbow on a
            # one-sided branch (top of the F), tee on a centre-fed one
            end_piece = _end_piece(doc, ctx.main_run, p_main)
            # the stem's last piece feeds only this row: draw it at the
            # branch size, so the elbow / tee joins equal sizes
            par = end_piece.get_Parameter(DB.BuiltInParameter.RBS_PIPE_DIAMETER_PARAM)
            if par is not None and not par.IsReadOnly and abs(par.AsDouble() - ctx.dia) > 1e-4:
                log(u"{}: stem end piece {} resized {:.0f} -> {:.0f} mm", tag,
                    eid_int(end_piece.Id), _mm(par.AsDouble()), _mm(ctx.dia))
                par.Set(ctx.dia)
                doc.Regenerate()
            stem_end = _conn_at(end_piece, p_main)
            if row.centre:
                step = u"tee on the branch at the stem's end"
                fit = _junction(doc, branch_run, q0, stem_end, ctx.branch_tap)
            else:
                step = u"elbow at the stem's end"
                fit = doc.Create.NewElbowFitting(_conn_at(branch, q0), stem_end)
        elif riser is not None:
            step = u"tee / tap on the main for the riser"
            fit = _junction(doc, ctx.main_run, p_main, _conn_at(riser, p_main), ctx.main_tap)
            top = _conn_at(riser, q0)
            if row.centre:
                step = u"tee on the branch at the riser top"
                fit = _junction(doc, branch_run, q0, top, ctx.branch_tap)
            else:
                step = u"elbow at the riser top"
                fit = doc.Create.NewElbowFitting(_conn_at(branch, q0), top)
        elif row.centre:
            # crosses are not used: a branch is collected from one side only
            raise Exception(u"branch with heads on both sides at the main's "
                            u"elevation would need a cross (not allowed)")
        else:
            step = u"tee / tap on the main"
            fit = _junction(doc, ctx.main_run, p_main, _conn_at(branch, q0), ctx.main_tap)
        log(u"{}: {} {} at {}", tag, step, eid_int(fit.Id) if fit is not None else u"-",
            _xyz_text(p_main))

        # 3) heads on the branch
        fits = []
        for h in row.heads:
            step = u"fitting for head {}".format(h.id)
            nt = h.lt if h.lt is not None else h.t
            node = ctx.pt(row.s, nt, zb)
            outlet_el = arms.get(h.id) or drops[h.id]
            outlet = _conn_at(outlet_el, node)
            at_end = abs(nt - row.t_start) < 1e-6 or abs(nt - row.t_end) < 1e-6
            if at_end:
                piece = _end_piece(doc, branch_run, node)
                fit = doc.Create.NewElbowFitting(_conn_at(piece, node), outlet)
                kind = u"end-elbow"
            else:
                fit = _junction(doc, branch_run, node, outlet, ctx.branch_tap)
                kind = u"tap" if ctx.branch_tap else u"tee"
            fits.append(u"{} {} {} @t{:.0f}".format(h.id, kind,
                                                   eid_int(fit.Id) if fit is not None else u"-",
                                                   _mm(nt)))
            if h.arm:
                step = u"arm-over elbow for head {}".format(h.id)
                top = ctx.pt(row.s + h.ds, h.t, zb)
                last = arms[h.id]
                if h.id in arms2:
                    corner = ctx.pt(row.s + h.ds, nt, zb)
                    fit = doc.Create.NewElbowFitting(_conn_at(arms[h.id], corner),
                                                     _conn_at(arms2[h.id], corner))
                    fits[-1] += u" +corner {}".format(eid_int(fit.Id))
                    last = arms2[h.id]
                fit = doc.Create.NewElbowFitting(_conn_at(last, top),
                                                 _conn_at(drops[h.id], top))
                fits[-1] += u" +arm-elbow {}".format(eid_int(fit.Id))
        log(u"{}: fittings: {}", tag, u"; ".join(fits))
        doc.Regenerate()

        # 4) only now join the drops to the heads (joining a head to a pipe
        #    that is not yet in the network gives it a system of its own)
        notes = []
        for h in row.heads:
            step = u"connect head {}".format(h.id)
            head = heads_by_id[h.id]
            hc = _head_connector(head)
            drop = drops[h.id]
            dc = _conn_at(drop, hc.Origin)
            gap = dc.Origin.DistanceTo(hc.Origin)
            if abs(dc.Radius - hc.Radius) > 1e-4:
                try:
                    doc.Create.NewTransitionFitting(dc, hc)
                    log(u"{}: head {}: joined with a reducer ({:.0f} -> {:.0f} mm, gap "
                        u"{:.1f} mm)", tag, h.id, _mm(dc.Radius * 2), _mm(hc.Radius * 2),
                        _mm(gap))
                    continue
                except Exception as ex:
                    log(u"{}: head {}: reducer failed ({}), joined directly", tag, h.id, ex)
                    notes.append(h)
            dc.ConnectTo(hc)
            if gap >= 0.5 * MM:
                log(u"{}: head {}: joined directly over a {:.1f} mm gap", tag, h.id, _mm(gap))
        if notes:
            row.warnings.append(u"{} head(s) joined without a reducer (none in the "
                                u"routing preferences)".format(len(notes)))

        step = u"commit"
        status = t.Commit()
        if collector.errors or collector.warnings or \
                status != DB.TransactionStatus.Committed:
            log(u"{}: transaction {}; Revit errors: {}; warnings: {}", tag, status,
                u" | ".join(_uniq(collector.errors)) or u"-",
                u" | ".join(_uniq(collector.warnings)) or u"-")
        if status != DB.TransactionStatus.Committed:
            ctx.main_run[:] = saved_run
            row.error = u"; ".join(collector.errors[:2]) or u"rolled back"
            return False
        row.done = True
        # pieces split off the branch at tees are new pipes too (main
        # pieces are not: they belong to the existing main)
        row.new_ids = list(ids) + [i for i in branch_run[1:]
                                   if not any(i.Equals(j) for j in ids)]
        row.warnings.extend(u"Revit: {}".format(w) for w in collector.warnings[:2])
        return True
    except Exception as ex:
        log(u"{}: EXCEPTION at step '{}': {}\n{}", tag, step, ex, traceback.format_exc())
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        ctx.main_run[:] = saved_run
        row.error = u"{} (at: {})".format(ex, step)
        return False


def _end_piece(doc, run, p):
    """The branch piece that has an END at p."""
    for pid in run:
        pipe = doc.GetElement(pid)
        if pipe is None:
            continue
        c = pipe.Location.Curve
        if c.GetEndPoint(0).DistanceTo(p) < 1e-3 or c.GetEndPoint(1).DistanceTo(p) < 1e-3:
            return pipe
    raise Exception(u"no branch end at a head")


def nearest_connector_xy(pipe, xy):
    """The pipe's end connector nearest the plan point xy."""
    from mepalign_core import physical_connectors
    DB = _db()
    best, bd = None, None
    for c in physical_connectors(pipe):
        if c.ConnectorType != DB.ConnectorType.End:
            continue
        d = (c.Origin.X - xy[0]) ** 2 + (c.Origin.Y - xy[1]) ** 2
        if bd is None or d < bd:
            best, bd = c, d
    return best


def _head_connector(head):
    from mepalign_core import physical_connectors
    cs = physical_connectors(head)
    if not cs:
        raise Exception(u"head has no connector")
    return cs[0]


def read_head(head, label=u""):
    """HeadInfo from a sprinkler FamilyInstance (its first connector)."""
    from mepalign_core import physical_connectors, eid_int
    cs = physical_connectors(head)
    if not cs:
        return None
    c = cs[0]
    o = c.Origin
    d = c.CoordinateSystem.BasisZ
    return HeadInfo(eid_int(head.Id), o.X, o.Y, o.Z, d.Z, c.Radius,
                    c.IsConnected, label)
