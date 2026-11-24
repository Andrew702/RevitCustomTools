# -*- coding: utf-8 -*-
"""Room-scoped F piping for "Pipe & Size Sprinklers" V2.1.

One room, one main, one connection: the room's heads hang off branch lines
that all come off ONE stem (the room's cross main), and the stem joins the
main with ONE tee. Every new pipe stays inside the room; only the feed
crosses its wall (and the room the main runs in).

Frame: the main A -> B; s along it, t across it; the room lies on one side
(side = +1 / -1), d = side * t is the depth into the room.

Every branch line leaves the stem on ONE side only, on a tee (an elbow at
the stem's end): no crosses, no branch fed from its middle. A layout that
would put more than 8 heads on a branch (NFPA 13 pipe schedule) is refused.

Candidates (the cheapest feasible one is kept):
  side    stem ACROSS the main (along n), between a side wall and the
          nearest head column; branch lines parallel to the main, all on
          one side of the stem; the last one on an elbow (an F). The feed is
          the stem itself, one straight pipe from the main's tee.
  along   stem ALONG the main, between the wall facing the main and the
          first head row; branch lines across the main, away from it; the
          feed comes from the main's tee and joins the stem's end on an
          elbow.
The branch lines and their heads (rows, lone heads on arm-overs, snapping,
clearances) are planned by sprinklerpipe_core.plan_rows, with the stem
treated as the main.

plan_room() is pure (feet, host XY; the room is given as callables), so it
runs without Revit. build_stem() makes the model changes for the tee, the
riser, the feed and the stem.
"""
from __future__ import division, print_function

import copy
import math

import sprinklerpipe_core as core

MM = core.MM
MAX_PER_SIDE = core.MAX_PER_SIDE
STEP = 50 * MM              # sample step along a new pipe inside the room
OUT_STEP = 200 * MM         # ... outside it (room lookups are slow)
RAY_STEP = 25 * MM
RAY_LIMIT = 60000 * MM
WALL_CLEAR = 75 * MM        # branch / arm centreline from a wall
ENTRY_FREE = 600 * MM       # the stem may hug the wall this long past the crossing
GRID_TOL_DEG = 1.0          # head grid vs main
MARGIN = 3000 * MM          # the planning stem runs this far past the last head
HANGER_ARM = 610 * MM       # NFPA 13: unsupported arm-over to a head, steel

KIND_SIDE = u"side"
KIND_ALONG = u"along"
KIND_TEXT = {KIND_SIDE: u"F, stem across the main, branches on one side",
             KIND_ALONG: u"F, stem along the main, branches away from it"}

BRANCH_AUTO = u"auto"
BRANCH_PARALLEL = u"parallel"   # branch lines parallel to the main (side)
BRANCH_ACROSS = u"across"       # branch lines across the main (along)
BRANCH_DIRS = [BRANCH_AUTO, BRANCH_PARALLEL, BRANCH_ACROSS]


def _mm(ft):
    return ft / MM


def _nolog(msg, *args):
    pass


def xy_text(p):
    """'(x, y) m' of a host XY point in feet."""
    if p is None:
        return u"-"
    return u"({:.3f}, {:.3f}) m".format(p[0] * 0.3048, p[1] * 0.3048)


# --------------------------------------------------------------------------
# inputs
# --------------------------------------------------------------------------
class MainInfo(object):
    """The picked main, as plain numbers (from sprinklerpipe_core.Ctx)."""

    def __init__(self, a, b, zm, dia, free_a=False, free_b=False, blocked=(),
                 tap=False):
        self.a, self.b = a, b
        self.zm = zm
        self.dia = dia
        self.free_a, self.free_b = free_a, free_b
        self.blocked = list(blocked)
        self.tap = tap

    @classmethod
    def from_ctx(cls, ctx):
        return cls(ctx.a, ctx.b, ctx.zm, ctx.main_dia, ctx.free_a, ctx.free_b,
                   ctx.blocked, ctx.main_tap)


class Room(object):
    """The room as callables: contains(x, y), clearance(x, y) (distance to
    its nearest wall) and outside_ok(x, y) (a point outside the room the
    feed may cross: not inside a third room)."""

    def __init__(self, contains, clearance, outside_ok=None, label=u""):
        self.contains = contains
        self.clearance = clearance
        self.outside_ok = outside_ok or (lambda x, y: True)
        self.label = label


class RoomOpts(object):
    def __init__(self, pipe_opts, stem_dia, drop_dia, tap=False,
                 max_ext=0.0, branch_dir=BRANCH_AUTO, size_for=None, red_gap=0.0):
        self.pipe = pipe_opts          # sprinklerpipe_core.Opts
        self.stem_dia = stem_dia
        self.drop_dia = drop_dia
        # size_for(n): pipe diameter (ft) feeding n heads (the schedule);
        # spaces the tees so a reducer fits between any two. None: no
        # reducers will be placed (no sizing / reducer distance 0), so the
        # tees only keep the fitting clearances
        self.size_for = size_for
        self.red_gap = red_gap         # dialog's clear pipe before a reducer (ft)
        self.tap = tap                # ... makes taps
        self.max_ext = max_ext         # main extension allowed at a free end
        self.branch_dir = branch_dir


# --------------------------------------------------------------------------
# results
# --------------------------------------------------------------------------
class Cand(object):
    def __init__(self, kind, label):
        self.kind = kind
        self.label = label           # e.g. "side, start"
        self.s_f = 0.0               # tee on the main (s)
        self.d_stem = 0.0            # along: stem depth into the room
        self.stem_a = None           # stem start (host XY)
        self.stem_dir = None         # unit (host XY)
        self.stem_len = 0.0          # trimmed to the last branch
        self.feed = 0.0              # along: feed length from the main
        self.plan = None             # sprinklerpipe_core.PipePlan on the stem
        self.ext_a = self.ext_b = 0.0   # main extensions
        self.problem = None
        self.length = 0.0            # new pipe, ft
        self.max_side = 0            # most heads on a branch line
        self.long_arms = []          # (head, arm length ft) needing a hanger
        self.notes = []

    @property
    def piped(self):
        return self.plan.piped_heads if self.plan is not None else 0

    def key(self):
        # the most heads piped, then the least pipe
        return (-self.piped, round(self.length, 2))

    def stem_end(self):
        return (self.stem_a[0] + self.stem_dir[0] * self.stem_len,
                self.stem_a[1] + self.stem_dir[1] * self.stem_len)

    def main_point(self, main):
        u, n, L = core.frame(main.a, main.b)
        return (main.a[0] + u[0] * self.s_f, main.a[1] + u[1] * self.s_f)


class RoomPlan(object):
    def __init__(self):
        self.best = None
        self.cands = []
        self.error = None
        self.side = 1
        self.heads = 0

    def tried_text(self):
        out = []
        for c in self.cands:
            if c.problem:
                out.append(u"{}: {}".format(c.label, c.problem))
        return out


# --------------------------------------------------------------------------
# geometry helpers
# --------------------------------------------------------------------------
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


def _angle_off(a, b):
    """Difference of two directions modulo 90 deg, in degrees (0-45)."""
    d = abs(math.degrees(a) - math.degrees(b)) % 90.0
    return min(d, 90.0 - d)


def _ray(room, x, y, dx, dy):
    """Distance from (x, y) along (dx, dy) to where the room ends."""
    d = 0.0
    while d < RAY_LIMIT:
        d += RAY_STEP
        if not room.contains(x + dx * d, y + dy * d):
            return d - RAY_STEP / 2.0
    return RAY_LIMIT


def _samples(p0, p1, step):
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    L = math.hypot(dx, dy)
    n = max(1, int(math.ceil(L / step)))
    return [(p0[0] + dx * k / n, p0[1] + dy * k / n, L * k / n) for k in range(n + 1)]


def _inside_path(room, p0, p1, clear):
    """True when the segment stays in the room, `clear` from its walls."""
    for x, y, _ in _samples(p0, p1, STEP):
        if not room.contains(x, y) or room.clearance(x, y) < clear - 1e-6:
            return False
    return True


def _feed_path(room, segs, stem_clear):
    """Problem text, or None: the feed / stem path (list of (p0, p1)) may
    start outside the room (crossing only allowed rooms), must enter it at
    most once and never leave it again, and keep stem_clear from the walls
    once past the crossing."""
    state = u"out"
    entry = None
    run = 0.0
    for p0, p1 in segs:
        last = None
        for x, y, dist in _samples(p0, p1, STEP):
            here = run + dist
            inside = room.contains(x, y)
            if inside:
                if state == u"out":
                    state, entry = u"in", here
                elif state == u"left":
                    return u"the stem would leave the room and come back (a column or wall in the way)"
                if here - entry > ENTRY_FREE and room.clearance(x, y) < stem_clear - 1e-6:
                    return (u"the stem would run within {:.0f} mm of a wall".format(
                        _mm(stem_clear)))
            else:
                if state == u"in":
                    state = u"left"
                elif state == u"out":
                    # coarse check against other rooms
                    if last is None or here - last >= OUT_STEP - 1e-6:
                        last = here
                        if not room.outside_ok(x, y):
                            return u"the feed would cross another room"
        run += math.hypot(p1[0] - p0[0], p1[1] - p0[1])
    if state == u"out":
        return u"the stem never reaches the room"
    if state == u"left":
        return u"the stem would leave the room (a column or wall in the way)"
    return None


# --------------------------------------------------------------------------
# planning
# --------------------------------------------------------------------------
def _main_tee(main, s, clear, max_ext):
    """(ext_a, ext_b, problem) for a tee on the main at s."""
    u, n, L = core.frame(main.a, main.b)
    ext_a = ext_b = 0.0
    if s < clear:
        need = clear - s
        if not main.free_a:
            return 0, 0, (u"the room's tee would be {:.0f} mm before the main's "
                          u"start, which is connected".format(_mm(need)))
        if need > max_ext:
            return 0, 0, (u"the main would need {:.0f} mm more at its start "
                          u"(limit {:.0f} mm)".format(_mm(need), _mm(max_ext)))
        ext_a = need
    if s > L - clear:
        need = s - (L - clear)
        if not main.free_b:
            return 0, 0, (u"the room's tee would be {:.0f} mm past the main's "
                          u"end, which is connected".format(_mm(need)))
        if need > max_ext:
            return 0, 0, (u"the main would need {:.0f} mm more at its end "
                          u"(limit {:.0f} mm)".format(_mm(need), _mm(max_ext)))
        ext_b = need
    for b in main.blocked:
        if abs(s - b) < clear - 1e-6:
            return 0, 0, (u"the room's tee would land {:.0f} mm from a fitting on "
                          u"the main (min {:.0f} mm)".format(_mm(abs(s - b)), _mm(clear)))
    return ext_a, ext_b, None


def plan_room(heads, main, zb, room, ro, log=None):
    """heads: [sprinklerpipe_core.HeadInfo] of the room (not connected);
    main: MainInfo; zb: branch / stem elevation; room: Room; ro: RoomOpts;
    log(msg, *format args): debug lines. Returns a RoomPlan (best = the
    Cand to build, or error)."""
    log = log or _nolog
    rp = RoomPlan()
    po = ro.pipe
    heads = [h for h in heads if not h.connected]
    rp.heads = len(heads)
    if not heads:
        rp.error = u"no free sprinkler in the room"
        return rp
    u, n, L = core.frame(main.a, main.b)

    def S(x, y):
        return (x - main.a[0]) * u[0] + (y - main.a[1]) * u[1]

    def T(x, y):
        return (x - main.a[0]) * n[0] + (y - main.a[1]) * n[1]

    ts = [T(h.x, h.y) for h in heads]
    pos = sum(1 for t in ts if t > 0)
    if 0 < pos < len(ts):
        rp.error = (u"the main runs between the room's heads: pick a main that runs "
                    u"outside the room or along its edge")
        return rp
    side = 1 if pos else -1
    rp.side = side
    off = 0.0
    if len(heads) >= 2:
        off = _angle_off(head_grid_angle([(h.x, h.y) for h in heads]),
                         math.atan2(u[1], u[0]))
    log(u"plan: {} free heads; main {:.0f} mm long; room on its {} side; head grid "
        u"{:.2f} deg off the main (limit {:g})", len(heads), _mm(L),
        u"left" if side > 0 else u"right", off, GRID_TOL_DEG)
    if len(heads) >= 2:
        if off > GRID_TOL_DEG:
            rp.error = (u"the heads' grid is turned {:.1f} deg to the main: pick a "
                        u"main square to the room's head grid".format(off))
            return rp

    def host(s, d):
        t = side * d
        return (main.a[0] + u[0] * s + n[0] * t, main.a[1] + u[1] * s + n[1] * t)

    hs = [S(h.x, h.y) for h in heads]
    hd = [side * t for t in ts]
    clear_head = po.min_straight + ro.stem_dia / 2.0 + ro.drop_dia + 5 * MM
    stem_clear = max(WALL_CLEAR, ro.stem_dia / 2.0 + 50 * MM)
    reducers = ro.size_for is not None
    stem_tee = max(po.min_straight + ro.stem_dia,   # plan_rows' main clearance
                   core.tee_spacing(ro.stem_dia) if reducers else 0.0)
    main_clear = po.min_straight + main.dia
    dvec = (n[0] * side, n[1] * side)                # into the room
    cands = []
    log(u"plan: heads s {:.0f}..{:.0f}, depth {:.0f}..{:.0f} mm; stem {:.0f}, drops {:.0f} mm, "
        u"taps {}, main ext <= {:.0f} mm, branch lines {}",
        _mm(min(hs)), _mm(max(hs)), _mm(min(hd)), _mm(max(hd)), _mm(ro.stem_dia),
        _mm(ro.drop_dia), ro.tap, _mm(ro.max_ext), ro.branch_dir)
    log(u"plan: clear mm: head-stem {:.0f}, stem-wall {:.0f}, main tee {:.0f}; tee spacing "
        u"stem {:.0f}, branch of 2/3/5/8 heads {}", _mm(clear_head), _mm(stem_clear),
        _mm(main_clear), _mm(stem_tee), u"/".join(
            u"{:.0f}".format(_mm(core.tee_spacing(ro.size_for(k)))) for k in (2, 3, 5, 8))
        + u" (+{:.0f} preferred on arm-over tees)".format(_mm(ro.red_gap))
        if reducers else u"fitting clearance only (no reducers)")

    if ro.branch_dir in (BRANCH_AUTO, BRANCH_PARALLEL):
        # stem across the main, at s_stem, from the main into the room
        for end in (-1, 1):
            name = u"side, {} end".format(u"start" if end < 0 else u"end")
            c = Cand(KIND_SIDE, name)
            walls = []
            for i in range(len(heads)):
                x, y = host(hs[i], hd[i])
                walls.append(hs[i] + end * _ray(room, x, y, u[0] * end, u[1] * end))
            if end < 0:
                lo, hi = max(walls) + stem_clear, min(hs) - clear_head
                want = (max(walls) + min(hs)) / 2.0
            else:
                lo, hi = max(hs) + clear_head, min(walls) - stem_clear
                want = (min(walls) + max(hs)) / 2.0
            log(u"plan: {}: walls at s {:.0f}..{:.0f} mm, stem window {:.0f}..{:.0f} mm",
                name, _mm(min(walls)), _mm(max(walls)), _mm(lo), _mm(hi))
            if lo > hi:
                c.problem = (u"no room for the stem between the wall and the heads "
                             u"(needs {:.0f} mm)".format(_mm(clear_head + stem_clear)))
                cands.append(c)
                continue
            c.s_f = min(max(want, lo), hi)
            c.stem_a = host(c.s_f, 0.0)
            c.stem_dir = dvec
            cands.append(c)

    if ro.branch_dir in (BRANCH_AUTO, BRANCH_ACROSS):
        # stem along the main at depth d_stem; the feed joins its end
        walls = []
        for i in range(len(heads)):
            x, y = host(hs[i], hd[i])
            walls.append(hd[i] - _ray(room, x, y, -dvec[0], -dvec[1]))
        lo = max(walls) + stem_clear
        hi = min(hd) - clear_head
        lo = max(lo, main.dia / 2.0 + ro.stem_dia + po.min_straight)
        log(u"plan: along: near wall at depth {:.0f} mm, stem depth window "
            u"{:.0f}..{:.0f} mm", _mm(max(walls)), _mm(lo), _mm(hi))
        for end in (-1, 1):
            name = u"along, {} end".format(u"start" if end < 0 else u"end")
            c = Cand(KIND_ALONG, name)
            cands.append(c)
            if lo > hi:
                c.problem = (u"no room for the stem between the wall facing the main "
                             u"and the first heads")
                continue
            c.d_stem = min(max((max(walls) + min(hd)) / 2.0, lo), hi)
            first = min(hs) if end < 0 else max(hs)
            x, y = host(first, c.d_stem)
            if not room.contains(x, y):
                c.problem = u"the stem's start would be outside the room"
                continue
            wall = first + end * _ray(room, x, y, u[0] * end, u[1] * end)
            if end < 0:
                lo_s, hi_s = wall + stem_clear, first - stem_tee
            else:
                lo_s, hi_s = first + stem_tee, wall - stem_clear
            if lo_s > hi_s:
                c.problem = u"no room for the stem's end between the side wall and the heads"
                continue
            c.s_f = min(max((wall + first) / 2.0, lo_s), hi_s)
            c.stem_a = host(c.s_f, c.d_stem)
            c.stem_dir = (-u[0] * end, -u[1] * end)
            c.feed = c.d_stem
    for c in cands:
        if c.problem is None:
            _plan_cand(c, heads, main, zb, room, ro, host, stem_clear, main_clear)
        log_cand(log, c)
    rp.cands = cands
    ok = [c for c in cands if c.problem is None and c.piped]
    if not ok:
        rp.error = u"no stem layout fits this room"
        log(u"plan: NO candidate fits")
        return rp
    ok.sort(key=lambda c: c.key())
    rp.best = ok[0]
    log(u"plan: chosen [{}]", rp.best.label)
    return rp


def _head_text(h):
    """'17854980@-1069 L-arm -2050': head id @ its tee's t on the branch
    (mm), then its arm-over / snap."""
    out = u"{}@{:.0f}".format(h.id, _mm(_node(h)))
    if h.arm:
        out += u" {}arm {:.0f}".format(u"L-" if h.lt is not None else u"", _mm(h.ds))
    if abs(h.move) >= 0.5 * MM:
        out += u" move {:.0f}".format(_mm(h.move))
    return out


def log_cand(log, c):
    """Debug lines for one candidate and its rows."""
    if c.problem:
        log(u"cand [{}]: REJECTED: {}", c.label, c.problem)
        return
    log(u"cand [{}]: main tee at s {:.0f} mm, stem {:.0f} mm, feed {:.0f} mm, piped {}, "
        u"max/branch {}, pipe {:.2f} m{}", c.label, _mm(c.s_f), _mm(c.stem_len),
        _mm(c.feed), c.piped, c.max_side, c.length * 0.3048,
        u", main ext {:.0f}/{:.0f} mm".format(_mm(c.ext_a), _mm(c.ext_b))
        if c.ext_a or c.ext_b else u"")
    if c.plan is None:
        return
    for k, r in enumerate(c.plan.rows):
        log(u"  row {} s {:.0f}: {}{}{}{}", k + 1, _mm(r.s),
            u", ".join(_head_text(h) for h in r.heads) or u"no heads",
            u" CENTRE-FED" if r.centre else u"",
            u" | PROBLEM: {}".format(r.problem) if r.problem else u"",
            u" | " + u"; ".join(r.warnings) if r.warnings else u"")
    for h, why in c.plan.all_skipped():
        log(u"  skipped head {}: {}", h.id, why)


def _far(t, nodes, gap, clear):
    """t keeps `gap` from every head tee and `clear` from the stem junction
    (t = 0): the pipe from the stem to the first tee carries the whole
    branch, so no reducer goes there."""
    return all(abs(t - n) >= (clear if n == 0.0 else gap) - 1e-9 for n in nodes)


def _gaps(gap, pref):
    """Node spacings to try: the preferred one (room for the reducer at the
    dialog's distance) first, then the bare minimum."""
    return [pref, gap] if pref and pref > gap + 1e-9 else [gap]


def _l_arm(r, h, sgn, reach, nodes, path_ok, clear, gap=None, pref=None):
    """t on the branch for an L-shaped arm-over to h (along the stem from
    the branch to the head's line, then across to the head), or None. The
    branch may be extended up to it; every piece stays in the room, each
    leg is at least `clear` long and every node keeps `pref` from the
    others when it can, else `gap` (default clear)."""
    gap = max(gap or clear, clear)
    if abs(h.s - r.s) < clear:
        return None
    for g in _gaps(gap, pref):
        t = abs(h.t) - clear
        while t >= clear - 1e-9:
            tc = t * sgn
            if (_far(tc, nodes, g, clear)
                    and (t <= reach or path_ok(r.s, reach * sgn, r.s, tc))
                    and path_ok(r.s, tc, h.s, tc) and path_ok(h.s, tc, h.s, h.t)):
                return tc
            t -= 25 * MM
    return None


def fit_row_in_room(r, path_ok, clear, gap=None, pref=None):
    """Keep the heads of row r whose branch (and arm-over) stays in the
    room; each other head gets an L-shaped arm-over if one fits (its tee
    `pref` from the others when it can, else `gap`), else it is listed in
    r.skipped. Updates r.heads, t_start / t_end, centre."""
    keep, pulled = [], []
    for sgn in (-1, 1):
        reach = 0.0
        for h in sorted([h for h in r.heads if h.t * sgn > 0], key=lambda h: abs(h.t)):
            ok = path_ok(r.s, reach * sgn, r.s, h.t)
            if ok and h.arm:
                ok = path_ok(r.s, h.t, r.s + h.ds, h.t)
            if ok:
                keep.append(h)
                reach = abs(h.t)
            else:
                pulled.append((h, sgn))
    if not pulled:
        return
    nodes = [0.0] + [h.t for h in keep]
    for h, sgn in pulled:
        reach = max([abs(n) for n in nodes if n * sgn > 0] + [0.0])
        tc = _l_arm(r, h, sgn, reach, nodes, path_ok, clear, gap, pref)
        if tc is None:
            r.skipped.append((h, u"its branch line would leave the room, and no "
                                 u"L-shaped arm-over fits"))
            continue
        h.arm, h.move, h.lt = True, 0.0, tc
        h.ds = h.s - r.s
        keep.append(h)
        nodes.append(tc)
    if not keep:
        r.heads = []
        r.problem = u"no head on it can be reached inside the room"
        return
    r.heads = keep
    _row_extent(r)


def _node(h):
    return h.lt if h.lt is not None else h.t


def _row_extent(r):
    r.heads = sorted(r.heads, key=lambda h: h.t)
    ts = [_node(h) for h in r.heads]
    r.centre = min(ts) < 0 < max(ts)
    r.t_start = min(min(ts), 0.0)
    r.t_end = max(max(ts), 0.0)


def _spaced(nodes, gap, clear=0.0):
    """True when the head tees (t on a branch, t = 0 is the stem junction)
    are all at least gap apart (clear from the stem junction)."""
    ns = sorted(nodes)
    return all(ns[i + 1] - ns[i] >= (clear if 0.0 in (ns[i], ns[i + 1]) else gap) - 1e-9
               for i in range(len(ns) - 1))


def merge_lone_rows(plan, path_ok, clear, max_arm, gap_for=None, pref_for=None):
    """A head alone on its own branch joins the nearest branch line of 2+
    heads instead (a straight arm-over, else an L-shaped one) when that fits
    in the room; its own branch is then dropped. gap_for(n): least distance
    between the tees of a branch line of n heads (default clear);
    pref_for(n): the distance tried first (room for the reducer at the
    dialog's distance)."""
    big = [r for r in plan.ok_rows if len(r.heads) >= 2]
    for r in [r for r in plan.ok_rows if len(r.heads) == 1]:
        h = r.heads[0]
        sgn = 1 if h.t > 0 else -1
        for b in sorted(big, key=lambda b: abs(b.s - h.s)):
            if abs(b.s - h.s) > max_arm:
                break
            if abs(b.s - h.s) < clear:
                continue
            if len(b.heads) >= MAX_PER_SIDE:
                continue        # one more head would break the 8-a-branch limit
            gap = max(clear, gap_for(len(b.heads) + 1)) if gap_for else clear
            nodes = [0.0] + [_node(x) for x in b.heads]
            if not _spaced(nodes, gap, clear):
                continue        # one more head would make its pipe too big for its tees
            reach = max([abs(n) for n in nodes if n * sgn > 0] + [0.0])
            pref = pref_for(len(b.heads) + 1) if pref_for else None
            path_straight = ((abs(h.t) <= reach or path_ok(b.s, reach * sgn, b.s, h.t))
                             and path_ok(b.s, h.t, h.s, h.t))
            # straight with the preferred spacing, an L with it, then the
            # same two at the bare minimum
            found, tc = False, None
            for g in _gaps(gap, pref):
                if path_straight and _far(h.t, nodes, g, clear):
                    found, tc = True, None
                    break
                tc = _l_arm(b, h, sgn, reach, nodes, path_ok, clear, g)
                if tc is not None:
                    found = True
                    break
            if not found:
                continue
            h.arm, h.move, h.lt = True, 0.0, tc
            h.ds = h.s - b.s
            b.heads.append(h)
            _row_extent(b)
            plan.rows.remove(r)
            break


def _plan_cand(c, heads, main, zb, room, ro, host, stem_clear, main_clear):
    po = ro.pipe
    c.ext_a, c.ext_b, why = _main_tee(main, c.s_f, main_clear, ro.max_ext)
    if why:
        c.problem = why
        return
    sa, sd = c.stem_a, c.stem_dir
    sn = (-sd[1], sd[0])
    reach = max((h.x - sa[0]) * sd[0] + (h.y - sa[1]) * sd[1] for h in heads)
    if reach <= 0:
        c.problem = u"the heads are not ahead of the stem"
        return
    b = (sa[0] + sd[0] * (reach + MARGIN), sa[1] + sd[1] * (reach + MARGIN))

    def P(s, t):
        return (sa[0] + sd[0] * s + sn[0] * t, sa[1] + sd[1] * s + sn[1] * t)

    def path_ok(s0, t0, s1, t1):
        return _inside_path(room, P(s0, t0), P(s1, t1), WALL_CLEAR)

    def gap_for(n):
        # tees on a branch of n heads: room for a reducer between any two
        # (0 when no reducers are placed: the fitting clearance rules)
        return core.tee_spacing(ro.size_for(n)) if ro.size_for is not None else 0.0

    def pref_for(n):
        # ... with the dialog's clear pipe before the reducer, where a tee
        # can still move (arm-overs)
        return gap_for(n) + ro.red_gap if ro.size_for is not None else 0.0

    hs = [copy.copy(h) for h in heads]
    # the stem starts at the main's tee (on its centreline) or at an elbow:
    # the first branch tee keeps clear of that fitting's body
    start = 0.0
    if c.kind != KIND_ALONG and abs(zb - main.zm) <= core.LEVEL_EPS:
        start = main.dia / 2.0
    # cross_ok=True only so plan_rows keeps a two-sided row as is; the
    # one-sided check below then rejects the whole candidate
    plan = core.plan_rows(sa, b, zb, hs, zb, po, main_dia=ro.stem_dia,
                          drop_dia=ro.drop_dia, main_tap=ro.tap, cross_ok=True,
                          free_a=False, free_b=True, max_ext=0.0, blocked=[start],
                          path_ok=path_ok,
                          main_spacing=(core.tee_spacing(ro.stem_dia)
                                        if ro.size_for is not None else 0.0),
                          node_clear=gap_for)
    c.plan = plan
    if plan.error:
        c.problem = plan.error
        return
    # every branch line and arm-over inside the room: a head that would
    # send its branch through a wall leaves the row and gets an L-shaped
    # arm-over, the rest of the row is kept
    branch_clear = po.min_straight + ro.drop_dia
    for r in plan.ok_rows:
        fit_row_in_room(r, path_ok, branch_clear, gap_for(len(r.heads)),
                        pref_for(len(r.heads)))
    merge_lone_rows(plan, path_ok, branch_clear, po.max_arm, gap_for, pref_for)
    rows = plan.ok_rows
    if not rows:
        c.problem = u"no branch line fits in the room"
        return
    # one-sided branches only: every branch line is collected from its end
    # (a tee on the stem, an elbow at its end), never from its middle
    centre = [r for r in rows if r.centre]
    if centre:
        c.problem = (u"{} branch line(s) would have heads on both sides of the stem "
                     u"(only one-sided branches on tees are allowed)".format(len(centre)))
        return
    c.max_side = max(len(r.heads) for r in rows)
    if c.max_side > MAX_PER_SIDE:
        c.problem = (u"a branch line would carry {} heads (NFPA 13 pipe schedule "
                     u"allows {})".format(c.max_side, MAX_PER_SIDE))
        return
    c.stem_len = max(r.s for r in rows)
    # the stem / feed path from the main
    m0 = c.main_point(main)
    segs = []
    if c.kind == KIND_ALONG:
        segs.append((m0, sa))
    segs.append((sa, c.stem_end()))
    why = _feed_path(room, segs, stem_clear)
    if why:
        c.problem = why
        return
    c.length = abs(zb - main.zm) + c.feed + c.stem_len
    for r in rows:
        c.length += r.t_end - r.t_start
        for h in r.heads:
            if h.arm:
                arm = abs(h.ds) + (abs(h.t - h.lt) if h.lt is not None else 0.0)
                c.length += arm
                if arm > HANGER_ARM:
                    c.long_arms.append((h, arm))
    if c.ext_a or c.ext_b:
        c.notes.append(u"main extended {:.0f} mm".format(_mm(c.ext_a + c.ext_b)))


# --------------------------------------------------------------------------
# Revit side
# --------------------------------------------------------------------------
class Built(object):
    def __init__(self):
        self.stem = None
        self.riser = None
        self.feed = None
        self.p_main = None       # XYZ of the tee on the main
        self.tee = None          # the tee / tap on the main
        self.new_ids = []


def _pipe(doc, sys_id, type_id, level, p0, p1, dia, ids):
    from pyrevit import DB
    from Autodesk.Revit.DB.Plumbing import Pipe
    pipe = Pipe.Create(doc, sys_id, type_id, level.Id, p0, p1)
    par = pipe.get_Parameter(DB.BuiltInParameter.RBS_PIPE_DIAMETER_PARAM)
    if par is not None and not par.IsReadOnly:
        par.Set(dia)
    ids.append(pipe.Id)
    return pipe


def build_stem(doc, main_ctx, cand, type_id, level, zb, stem_dia, collector_factory,
               start_transaction, log=None):
    """The tee on the main, the riser (main and branch elevations differ),
    the feed (stem along the main) and the stem, in one transaction.
    Returns (Built, None) or (None, reason)."""
    import traceback
    from pyrevit import DB
    from mepalign_core import eid_int
    log = log or _nolog
    zm = main_ctx.zm
    mx, my = cand.main_point(MainInfo.from_ctx(main_ctx))
    sx, sy = cand.stem_a
    ex, ey = cand.stem_end()
    p_main = DB.XYZ(mx, my, zm)
    h0 = DB.XYZ(mx, my, zb)
    s0 = DB.XYZ(sx, sy, zb)
    s1 = DB.XYZ(ex, ey, zb)
    bt = Built()
    bt.p_main = p_main
    ids = bt.new_ids
    made = []
    collector = collector_factory()
    t = start_transaction(doc, u"Pipe & Size: room stem", collector)
    step = u"start"
    try:
        sys_id = main_ctx.sys_id
        if abs(zb - zm) > core.LEVEL_EPS:
            step = u"riser pipe"
            bt.riser = _pipe(doc, sys_id, type_id, level, p_main, h0, stem_dia, ids)
            made.append(u"riser {} ({:.0f} mm)".format(eid_int(bt.riser.Id), _mm(abs(zb - zm))))
        if cand.kind == KIND_ALONG:
            step = u"feed pipe"
            bt.feed = _pipe(doc, sys_id, type_id, level, h0, s0, stem_dia, ids)
            step = u"stem pipe"
            bt.stem = _pipe(doc, sys_id, type_id, level, s0, s1, stem_dia, ids)
            made.append(u"feed {}".format(eid_int(bt.feed.Id)))
        else:
            step = u"stem pipe"
            bt.stem = _pipe(doc, sys_id, type_id, level, h0, s1, stem_dia, ids)
        made.append(u"stem {}".format(eid_int(bt.stem.Id)))
        doc.Regenerate()
        first = bt.riser or bt.feed or bt.stem
        step = u"tee / tap on the main"
        fit = core._junction(doc, main_ctx.main_run, p_main, core._conn_at(first, p_main),
                             main_ctx.main_tap)
        bt.tee = fit
        made.append(u"{} {} on the main".format(u"tap" if main_ctx.main_tap else u"tee",
                                                eid_int(fit.Id) if fit is not None else u"-"))
        if bt.riser is not None:
            step = u"elbow riser to horizontal"
            nxt = bt.feed or bt.stem
            el = doc.Create.NewElbowFitting(core._conn_at(bt.riser, h0), core._conn_at(nxt, h0))
            made.append(u"riser elbow {}".format(eid_int(el.Id)))
        if bt.feed is not None:
            step = u"elbow feed to stem"
            el = doc.Create.NewElbowFitting(core._conn_at(bt.feed, s0), core._conn_at(bt.stem, s0))
            made.append(u"feed elbow {}".format(eid_int(el.Id)))
        doc.Regenerate()
        step = u"commit"
        status = t.Commit()
        log(u"stem: {} {} -> {} m at z {:.3f} m, {:.0f} mm: {}; {}", cand.kind,
            xy_text((sx, sy)), xy_text((ex, ey)), zb * 0.3048, _mm(stem_dia),
            u", ".join(made), status)
        if collector.errors or collector.warnings:
            log(u"stem: Revit errors: {}; warnings: {}",
                u" | ".join(core._uniq(collector.errors)) or u"-",
                u" | ".join(core._uniq(collector.warnings)) or u"-")
        if status != DB.TransactionStatus.Committed:
            return None, u"; ".join(collector.errors[:2]) or u"rolled back"
        return bt, None
    except Exception as ex:
        log(u"stem: EXCEPTION at step '{}': {}\n{}", step, ex, traceback.format_exc())
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        return None, u"{} (at: {})".format(ex, step)


def root_pipe(doc, bt, main_u):
    """The new pipe that touches the main's tee: read from the tee's own
    connectors (the stem has been split by the branch tees, and reducers may
    sit in it, so walking the stem is not reliable). main_u: the main's
    direction; the main's own pieces run along it, the room's pipe not."""
    if bt.riser is not None:
        return bt.riser
    if bt.feed is not None:
        return bt.feed
    from Autodesk.Revit.DB.Plumbing import Pipe
    from mepalign_core import physical_connectors
    tee = doc.GetElement(bt.tee.Id) if bt.tee is not None else None
    if tee is not None:
        for c in physical_connectors(tee):
            for r in c.AllRefs:
                o = r.Owner
                if not isinstance(o, Pipe):
                    continue
                crv = o.Location.Curve
                d = crv.GetEndPoint(1).Subtract(crv.GetEndPoint(0)).Normalize()
                if abs(d.X * main_u[0] + d.Y * main_u[1]) < 0.5:
                    return o
    run = core.walk_run(doc, bt.stem)
    return run.piece_a
