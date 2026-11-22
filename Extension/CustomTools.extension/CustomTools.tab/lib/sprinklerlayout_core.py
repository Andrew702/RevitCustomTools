# -*- coding: utf-8 -*-
"""Layout and placement for "Distribute Sprinklers" (V1.3).

The layout follows the fire-sprinkler-design skill (scripts/fpdesign/
layout.py), adapted to spaces that answer contains()/clearance() (linked
rooms with column holes, or spaces traced from walls):

* right-angled spaces are cut into rectangles. The outline is squared up
  first: edges within 100 mm / 1.5 deg of an axis go onto it and jogs
  up to 600 mm are flattened (sketches and room boundaries are
  rarely exact). Each rectangle gets the exact minimum head count
  (column/row counts enumerated; ties go to fewer rows = fewer branch
  lines). Its rows are placed by dynamic programming so they line up with
  the rows of the rectangles already laid in the same space. Both grid
  directions are tried.
* the grid of the biggest near-full rectangle of the outline is also
  carried over the whole space ("main rectangle"), so a hall with a bay or
  a notch keeps one pattern and only the bay gets extra heads.
* any space also gets a grid search over pitch and offset (can be turned
  off in the dialog unless no rectangle layout exists), then greedy
  repair of uncovered pockets (set cover), with extra heads kept on the
  existing rows / columns when that costs little coverage (both repairs
  are tried for rectangles).
* heads that break the spacing rules are moved, else split in two, while
  that lowers the breaches around them and opens no gap (_fix_violations).
* the candidate with the fewest breaches (uncovered spots count as
  breaches), the least excess over the limits, fewest heads, fewest heads
  off the pattern and fewest rows wins.
* every head is checked (NFPA 13 Ch. 10, standard spray): S (along the
  rows) and L (across) = the larger of the distance to the next head on
  each side or twice the wall distance; S, L <= max spacing; S x L <= max
  area per head; >= min wall distance; >= min spacing between heads; every
  spot within half the max spacing of a head that sees it. A space that
  fails is reported as CHECK.

Planning works on plain data; only apply_layouts() touches the model.
Dialog values are mm / m2; everything here is in feet.
"""
from __future__ import division, print_function

import math
import time

from pyrevit import DB

import fpd_data
import fpd_store
from mepalign_core import start_transaction, FailureCollector

MM = 1.0 / 304.8
M2 = 1.0 / (0.3048 * 0.3048)      # 1 m2 in ft2
TOL = 25 * MM                     # slack on spacing checks
SAMPLE = 300 * MM                 # coverage sample step
MAX_FILL = 60                     # extra heads per space, at most
ROW_BAND = 300 * MM               # heads this close across share a row
DP_STEP = 100 * MM                # row position grid of the DP
ALIGN_TOL = 15 * MM
GRID_TRIALS_FILLED = 4            # grid candidates that get the greedy repair

PENDENT = u"Pendent"
UPRIGHT = u"Upright"
KINDS = [PENDENT, UPRIGHT]

# how spaces are picked
PICK_CLICK = u"click"      # click inside: linked room, else walls around it
PICK_SKETCH = u"sketch"    # Revit's filled-region sketch; runs on Finish
PICK_MODES = [PICK_CLICK, PICK_SKETCH]


def _hazard_rows():
    """(label, key, max spacing mm, max area m2, max wall mm) from the skill."""
    out = []
    for k in fpd_data.HAZARD_KEYS:
        h = fpd_data.HAZARDS[k]
        smax = round(h["max_spacing"] / MM)
        out.append((h["label"], k, float(smax),
                    round(h["max_area_per_head"] / M2, 1), float(round(smax / 2.0))))
    return out


HAZARDS = _hazard_rows()
HAZARD_LABELS = [h[0] for h in HAZARDS]


def hazard_hint(label):
    """One line of design criteria for the dialog."""
    k = fpd_data.hazard_key(label)
    if k is None:
        return u""
    h = fpd_data.HAZARDS[k]
    return (u"Design: {:.1f} mm/min over {:.0f} m², K-{:.0f} ({:g} US), hose "
            u"{:.0f} L/min, {} min".format(
                h["density"] * 40.746, h["area"] / M2, h["k"] * fpd_data.K_METRIC_PER_US,
                h["k"], fpd_data.lpm(h["hose_gpm"]), h["duration_min"]))


class Options(object):
    """Everything the dialog sets (mm / m2)."""

    # saved between runs (plain values only; ids are per project)
    SAVED = ("kind", "height_mm", "hazard", "max_spacing_mm", "max_area_m2",
             "max_wall_mm", "min_wall_mm", "min_spacing_mm",
             "pick_mode", "skip_existing", "use_grid", "type_by_kind",
             "level_name", "level_view")

    def __init__(self):
        self.kind = PENDENT
        self.symbol_id = None
        self.type_by_kind = {}      # kind -> "Family : Type" last used for it
        self.level_id = None        # reference level (host)
        self.level_name = u""
        self.level_view = u""       # "<project>|<view id>" it was chosen in
        self.height_mm = 3000.0
        self.hazard = HAZARDS[1][0]
        self.max_spacing_mm = HAZARDS[1][2]
        self.max_area_m2 = HAZARDS[1][3]
        self.max_wall_mm = HAZARDS[1][4]
        self.min_wall_mm = 102.0
        self.min_spacing_mm = 1830.0
        self.pick_mode = PICK_CLICK
        self.skip_existing = True
        self.use_grid = True        # also try free grid layouts

    @property
    def hazard_key(self):
        return fpd_data.hazard_key(self.hazard) or "oh1"

    def to_dict(self):
        return dict((k, getattr(self, k)) for k in self.SAVED)

    @classmethod
    def from_dict(cls, d):
        """Options from saved values; anything missing, of the wrong type or
        from V1.0 (sidewall, old hazard names) keeps its default."""
        o = cls()
        for k in cls.SAVED:
            if k not in d:
                continue
            cur, val = getattr(o, k), d[k]
            try:
                if isinstance(cur, bool):
                    val = bool(val)
                elif isinstance(cur, float):
                    val = float(val)
                elif isinstance(cur, dict):
                    val = dict(val)
                else:
                    val = u"{}".format(val)
            except Exception:
                continue
            setattr(o, k, val)
        if o.kind not in KINDS:
            o.kind = PENDENT
        if o.pick_mode not in PICK_MODES:
            o.pick_mode = PICK_CLICK
        if o.hazard not in HAZARD_LABELS:
            o.apply_hazard(HAZARDS[1][0])
        return o

    def apply_hazard(self, name):
        for h in HAZARDS:
            if h[0] == name:
                self.hazard = name
                self.max_spacing_mm, self.max_area_m2, self.max_wall_mm = h[2:]


class Rules(object):
    """Options in feet."""

    def __init__(self, opts):
        self.smax = opts.max_spacing_mm * MM
        self.amax = opts.max_area_m2 * M2
        self.wmax = opts.max_wall_mm * MM
        self.wmin = opts.min_wall_mm * MM
        self.smin = opts.min_spacing_mm * MM
        self.half = self.smax / 2.0 + TOL       # coverage reach of a head


class Layout(object):
    """Planned heads for one space."""

    def __init__(self, space):
        self.space = space
        self.heads = []          # [(x, y)]
        self.sl = []             # [(S, L)] per head, ft (S along the rows)
        self.angle = 0.0         # direction of the rows (radians, host XY)
        self.sx = 0.0
        self.sy = 0.0
        self.uncovered = 0
        self.rows = 0
        self.issues = []         # NFPA checks that failed -> CHECK
        self.warnings = []
        self.skipped = None      # reason, when the space gets no heads
        self.existing = 0
        self.placed = []         # FamilyInstances after apply
        self.failed = None
        self.method = u""
        self.candidates = []     # [(method, angle deg, heads, breaches, chosen)]

    @property
    def area_per_head(self):
        return self.space.area / len(self.heads) if self.heads else 0.0

    @property
    def status(self):
        return u"CHECK" if self.issues else u"OK"


# --------------------------------------------------------------------------
# frame helpers
# --------------------------------------------------------------------------
def _rot(x, y, c, s):
    return x * c - y * s, x * s + y * c


def _local_extent(space, c, s):
    """Local-frame (u0, v0, u1, v1) of a space, rotated by -angle."""
    if hasattr(space, "outer"):
        pts = space.outer
    else:
        x0, y0, x1, y1 = space.bbox
        pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    us, vs = [], []
    for x, y in pts:
        u, v = _rot(x, y, c, -s)
        us.append(u)
        vs.append(v)
    return min(us), min(vs), max(us), max(vs)


def _valid(space, x, y, wmin):
    return space.contains(x, y) and space.clearance(x, y) >= wmin


def _nudge(space, x, y, c, s, reach, wmin):
    """Nearest valid spot around (x, y) within reach, searched in the
    local frame (so heads stay on their row or column when possible)."""
    if _valid(space, x, y, wmin):
        return x, y
    step = 100 * MM
    n = int(reach / step)
    for r in range(1, n + 1):
        d = r * step
        for du, dv in ((d, 0), (-d, 0), (0, d), (0, -d),
                       (d, d), (-d, d), (d, -d), (-d, -d)):
            ox, oy = _rot(du, dv, c, s)
            if _valid(space, x + ox, y + oy, wmin):
                return x + ox, y + oy
    return None


# --------------------------------------------------------------------------
# coverage
# --------------------------------------------------------------------------
def _samples(space, c, s, ext):
    u0, v0, u1, v1 = ext
    out = []
    step = SAMPLE
    nu = max(1, int((u1 - u0) / step))
    nv = max(1, int((v1 - v0) / step))
    for j in range(nv + 1):
        v = v0 + (j + 0.5) * (v1 - v0) / (nv + 1)
        for i in range(nu + 1):
            u = u0 + (i + 0.5) * (u1 - u0) / (nu + 1)
            x, y = _rot(u, v, c, s)
            if space.contains(x, y):
                out.append((u, v, x, y))
    return out


def _covers(space, head_uv, head_xy, smp, half, memo=None):
    if abs(smp[0] - head_uv[0]) > half or abs(smp[1] - head_uv[1]) > half:
        return False
    # line of sight: the middle of the way must be inside (L-shape corners)
    mx = (smp[2] + head_xy[0]) / 2.0
    my = (smp[3] + head_xy[1]) / 2.0
    if memo is None:
        return space.contains(mx, my)
    key = (round(mx, 3), round(my, 3))
    r = memo.get(key)
    if r is None:
        r = memo[key] = space.contains(mx, my)
    return r


def _uncovered(space, heads_uv, heads_xy, samples, half):
    """Samples no head covers (heads bucketed by 2*half cells)."""
    b = 2.0 * half
    table = {}
    for k in range(len(heads_uv)):
        key = (int(math.floor(heads_uv[k][0] / b)), int(math.floor(heads_uv[k][1] / b)))
        table.setdefault(key, []).append(k)
    out = []
    for smp in samples:
        ki = int(math.floor(smp[0] / b))
        kj = int(math.floor(smp[1] / b))
        ok = False
        for i in (ki - 1, ki, ki + 1):
            for j in (kj - 1, kj, kj + 1):
                for k in table.get((i, j), ()):
                    if _covers(space, heads_uv[k], heads_xy[k], smp, half):
                        ok = True
                        break
                if ok:
                    break
            if ok:
                break
        if not ok:
            out.append(smp)
    return out


FILL_SNAP = 600 * MM      # an extra head may shift this much onto a row / column
FILL_ALIGNED = 0.7        # ... if it still covers this share of the best spot


def _line_near(lines, x):
    """The value in `lines` nearest x, if within FILL_SNAP."""
    best = None
    for w in lines:
        if abs(w - x) <= FILL_SNAP and (best is None or abs(w - x) < abs(best - x)):
            best = w
    return best


def _fill(space, heads_uv, heads_xy, samples, half, wmin, smin, c, s, aligned=True):
    """Greedy set cover: extra heads for samples no head covers (notches,
    L-shapes), each where it covers the most uncovered spots, but on an
    existing row or column when that covers nearly as many (aligned)."""
    unc = _uncovered(space, heads_uv, heads_xy, samples, half)
    if not unc:
        return unc, 0
    bw = half * 2.0

    def _key(u, v):
        return int(math.floor(u / bw)), int(math.floor(v / bw))

    cands = {}
    for smp in samples:
        if space.clearance(smp[2], smp[3]) >= wmin:
            cands.setdefault(_key(smp[0], smp[1]), []).append(smp)
    heads = {}
    for h_uv, h_xy in zip(heads_uv, heads_xy):
        heads.setdefault(_key(h_uv[0], h_uv[1]), []).append(h_xy)
    reach = int(math.ceil(smin / bw)) + 1

    def _near(table, u, v, r):
        ki, kj = _key(u, v)
        for i in range(ki - r, ki + r + 1):
            for j in range(kj - r, kj + r + 1):
                for item in table.get((i, j), ()):
                    yield item

    rows = [h[1] for h in heads_uv]
    cols = [h[0] for h in heads_uv]

    valid = {}
    memo = {}                 # midpoint -> inside (line of sight)

    def _variants(cd):
        """The spot itself, then (aligned) the spot moved onto a row /
        column."""
        yield cd, 0
        if not aligned:
            return
        vr, uc = _line_near(rows, cd[1]), _line_near(cols, cd[0])
        for u, v, n in ((cd[0], vr, 1), (uc, cd[1], 1), (uc, vr, 2)):
            if u is None or v is None or (u == cd[0] and v == cd[1]):
                continue
            x, y = _rot(u, v, c, s)
            key = (round(u, 4), round(v, 4))
            if key not in valid:
                valid[key] = _valid(space, x, y, wmin)
            if valid[key]:
                yield (u, v, x, y), n

    added = 0
    stuck = []
    while unc and added < MAX_FILL:
        tgt = unc[0]
        best, gain = None, 0
        al_best, al_gain, al_n = None, 0, 0
        local = [p for p in unc if abs(p[0] - tgt[0]) <= 2 * half and abs(p[1] - tgt[1]) <= 2 * half]
        for cd0 in _near(cands, tgt[0], tgt[1], 1):
            for cd, n in _variants(cd0):
                if abs(cd[0] - tgt[0]) > half or abs(cd[1] - tgt[1]) > half:
                    continue
                if any(math.hypot(cd[2] - h[0], cd[3] - h[1]) < smin
                       for h in _near(heads, cd[0], cd[1], reach)):
                    continue
                g = 0
                for smp in local:
                    if _covers(space, (cd[0], cd[1]), (cd[2], cd[3]), smp, half, memo):
                        g += 1
                if g > gain:
                    best, gain = cd, g
                if n and (n, g) > (al_n, al_gain):
                    al_best, al_gain, al_n = cd, g, n
        if aligned and al_best is not None and al_gain >= FILL_ALIGNED * gain:
            best = al_best
        if best is None:
            stuck.append(unc.pop(0))      # nothing can cover it: report it
            continue
        heads_uv.append((best[0], best[1]))
        heads_xy.append((best[2], best[3]))
        heads.setdefault(_key(best[0], best[1]), []).append((best[2], best[3]))
        rows.append(best[1])
        cols.append(best[0])
        added += 1
        unc = [p for p in unc
               if not _covers(space, (best[0], best[1]), (best[2], best[3]), p, half, memo)]
    return unc + stuck, added


# --------------------------------------------------------------------------
# rectangles (skill: exact minimum count + DP row alignment)
# --------------------------------------------------------------------------
RECT_TOL = 20 * MM       # an edge this close to the axes is square
MIN_RECT = 500 * MM      # thinner rectangles (niches, jogs) get no grid
JOG = 600 * MM           # walls closer than this are flattened into one
SNAP_ABS = 100 * MM      # an edge off the axis by this much is still square
SNAP_TAN = math.tan(math.radians(1.5))   # ... or by this angle
CLEAN_AREA = 0.03        # cleaning may change the area by this share at most


def _poly_area(pl):
    a = 0.0
    n = len(pl)
    for i in range(n):
        a += pl[i][0] * pl[(i + 1) % n][1] - pl[(i + 1) % n][0] * pl[i][1]
    return a / 2.0


def _drop_redundant(pl):
    """Remove repeated points and points on a straight run (axis polygons)."""
    eps = 1e-6
    changed = True
    while changed and len(pl) > 4:
        changed = False
        n = len(pl)
        for i in range(n):
            a, b, d = pl[i - 1], pl[i], pl[(i + 1) % n]
            same = abs(a[0] - b[0]) < eps and abs(a[1] - b[1]) < eps
            on_u = abs(a[0] - b[0]) < eps and abs(b[0] - d[0]) < eps
            on_v = abs(a[1] - b[1]) < eps and abs(b[1] - d[1]) < eps
            if same or on_u or on_v:
                pl = pl[:i] + pl[i + 1:]
                changed = True
                break
    return pl


def _cluster(values):
    """values [(coord, weight)] -> {coord: merged coord}: coords closer than
    JOG become the coord of the heaviest (longest edge) among them."""
    out = {}
    group = []
    for v, w in sorted(values) + [(None, 0.0)]:
        if group and (v is None or v - group[-1][0] >= JOG):
            keep = max(group, key=lambda g: g[1])[0]
            for g in group:
                out[g[0]] = keep
            group = []
        if v is not None:
            group.append((v, w))
    return out


def _clean_outline(pl):
    """Square up a nearly right-angled outline (grid frame, (u, v) points):
    edges within SNAP_ABS / 1.5 deg of an axis go onto it, jogs thinner than
    JOG are flattened (the longer wall wins). Returns (points, None),
    or (None, reason) when the outline is not right-angled."""
    n = len(pl)
    kinds = []
    worst = 0.0
    for i in range(n):
        (u0, v0), (u1, v1) = pl[i], pl[(i + 1) % n]
        du, dv = abs(u1 - u0), abs(v1 - v0)
        off = min(du, dv)
        if off > max(SNAP_ABS, SNAP_TAN * max(du, dv)):
            worst = max(worst, off)
            kinds.append(None)
        else:
            kinds.append(u"h" if du >= dv else u"v")
    if worst:
        return None, u"outline not right-angled (an edge is {:.0f} mm off square)".format(
            worst / MM)
    # runs of edges of one kind -> one wall each (coordinate, length)
    start = 0
    while kinds[start] == kinds[start - 1] and start < n - 1:
        start += 1
    runs = []
    for k in range(n):
        i = (start + k) % n
        (u0, v0), (u1, v1) = pl[i], pl[(i + 1) % n]
        L = math.hypot(u1 - u0, v1 - v0)
        co = (v0 + v1) / 2.0 if kinds[i] == u"h" else (u0 + u1) / 2.0
        if runs and runs[-1][0] == kinds[i]:
            r = runs[-1]
            r[1] = (r[1] * r[2] + co * L) / max(r[2] + L, 1e-9)
            r[2] += L
        else:
            runs.append([kinds[i], co, L])
    if len(runs) < 4 or len(runs) % 2:
        return None, u"outline not right-angled"
    hmap = _cluster([(r[1], r[2]) for r in runs if r[0] == u"h"])
    vmap = _cluster([(r[1], r[2]) for r in runs if r[0] == u"v"])
    out = []
    m = len(runs)
    for k in range(m):
        a, b = runs[k], runs[(k + 1) % m]
        if a[0] == u"h":
            out.append((vmap[b[1]], hmap[a[1]]))
        else:
            out.append((vmap[a[1]], hmap[b[1]]))
    out = _drop_redundant(out)
    a0, a1 = abs(_poly_area(pl)), abs(_poly_area(out)) if len(out) >= 4 else 0.0
    if len(out) < 4 or abs(a1 - a0) > CLEAN_AREA * a0:
        return None, u"outline too irregular to square up"
    return out, None


def _rect_splits(space, c, s):
    """Rectangle decompositions of a right-angled outline (grid frame):
    ([rects cut along u, rects cut along v], reason). [[whole]] for a
    rectangle; [] with the reason for other shapes and for spaces traced
    from walls. The outline is squared up first (_clean_outline): the
    rectangles only plan the heads, every check uses the real space."""
    outer = getattr(space, "outer", None)
    if not outer:
        return [], u"traced from walls"
    pl, why = _clean_outline([_rot(x, y, c, -s) for x, y in outer])
    if pl is None:
        return [], why
    out = []
    for axis in (0, 1):
        rects = _slabs(pl, axis)
        if rects and rects not in out:
            out.append(rects)
    return out, None


MAIN_FULL = 0.9          # a main rectangle is at least this share inside
MAIN_TRIES = 3           # main rectangles tried per grid direction


def _main_rects(slabs):
    """The largest rectangles spanned by the outline's own coordinates that
    lie (almost) wholly inside it: [(u0, u1, v0, v1)], biggest first. Their
    grid is carried into the rest of the space, so a big hall with a bay or
    a notch keeps one clean pattern instead of a grid per slab."""
    us = sorted(set([round(r[0], 4) for r in slabs] + [round(r[1], 4) for r in slabs]))
    vs = sorted(set([round(r[2], 4) for r in slabs] + [round(r[3], 4) for r in slabs]))
    found = []
    for i in range(len(us)):
        for j in range(i + 1, len(us)):
            for k in range(len(vs)):
                for m in range(k + 1, len(vs)):
                    a0, a1, b0, b1 = us[i], us[j], vs[k], vs[m]
                    area = (a1 - a0) * (b1 - b0)
                    inside = 0.0
                    for u0, u1, v0, v1 in slabs:
                        du = min(a1, u1) - max(a0, u0)
                        dv = min(b1, v1) - max(b0, v0)
                        if du > 0 and dv > 0:
                            inside += du * dv
                    if inside >= MAIN_FULL * area:
                        found.append((inside, (a0, a1, b0, b1)))
    found.sort(key=lambda t: -t[0])
    return [r for _, r in found[:MAIN_TRIES]]


def _main_grids(main, ext, rl):
    """(sx, sy, ou, ov) of the minimum-count grids of a main rectangle,
    offsets moved back to the extent's start so _grid covers the space."""
    u0, u1, v0, v1 = main
    options = _rect_counts(u1 - u0, v1 - v0, rl)
    out = []
    for count, ny, nx in options:
        if count > options[0][0]:
            break
        sx, sy = (u1 - u0) / nx, (v1 - v0) / ny
        ou = u0 + sx / 2.0
        ov = v0 + sy / 2.0
        ou -= sx * math.floor((ou - ext[0]) / sx)
        ov -= sy * math.floor((ov - ext[1]) / sy)
        out.append((sx, sy, ou, ov))
    return out


def _slabs(pl, axis):
    """Rectangles (u0, u1, v0, v1) of a right-angled polygon: cut into strips
    across `axis` at every corner, then merge neighbouring strips that span
    the same interval."""
    if axis == 1:
        pl = [(v, u) for u, v in pl]
    n = len(pl)
    xs = []
    for x in sorted(p[0] for p in pl):
        if not xs or x - xs[-1] > RECT_TOL:
            xs.append(x)
    rects = []
    open_ = {}
    for i in range(len(xs) - 1):
        x0, x1 = xs[i], xs[i + 1]
        mid = (x0 + x1) / 2.0
        ys = []
        for k in range(n):
            (ax, ay), (bx, by) = pl[k], pl[(k + 1) % n]
            if abs(ay - by) <= RECT_TOL and min(ax, bx) < mid < max(ax, bx):
                ys.append((ay + by) / 2.0)
        ys.sort()
        now = {}
        for j in range(0, len(ys) - 1, 2):
            key = (int(round(ys[j] / RECT_TOL)), int(round(ys[j + 1] / RECT_TOL)))
            r = open_.pop(key, None)
            if r is not None:
                r[1] = x1
            else:
                r = [x0, x1, ys[j], ys[j + 1]]
            now[key] = r
        rects.extend(open_.values())
        open_ = now
    rects.extend(open_.values())
    if axis == 1:
        rects = [[r[2], r[3], r[0], r[1]] for r in rects]
    return [tuple(r) for r in rects]


def _choose_rows(v0, v1, ny, lmax, smin, wmin, grows):
    """DP: ny row positions in [v0, v1] that line up with `grows` (rows of
    rectangles already laid) as much as possible, every gap <= lmax (wall
    gaps counted twice) and >= smin. Returns (rows, aligned count)."""
    eps = 1e-6
    h = v1 - v0
    uniform = [v0 + h / ny * (j + 0.5) for j in range(ny)]
    lo, hi = v0 + wmin, v1 - wmin
    pos = set(round(u, 4) for u in uniform)
    pos.update(round(g, 4) for g in grows if lo - eps <= g <= hi + eps)
    v = lo
    while v <= hi + eps:
        pos.add(round(v, 4))
        v += DP_STEP
    P = sorted(pos)

    def aligned(p):
        return any(abs(p - g) < ALIGN_TOL for g in grows)

    m = len(P)
    NEG = -1e18
    best = [[NEG] * m for _ in range(ny)]
    back = [[-1] * m for _ in range(ny)]
    for i, p in enumerate(P):
        if 2 * (p - v0) <= lmax + eps:
            best[0][i] = (10.0 if aligned(p) else 0.0) - abs(p - uniform[0])
    for j in range(1, ny):
        for k, pk in enumerate(P):
            gain = (10.0 if aligned(pk) else 0.0) - abs(pk - uniform[j])
            bv, bi = NEG, -1
            for i in range(k - 1, -1, -1):
                d = pk - P[i]
                if d > lmax + eps:
                    break
                if d < smin - eps or best[j - 1][i] <= NEG / 2:
                    continue
                if best[j - 1][i] > bv:
                    bv, bi = best[j - 1][i], i
            if bi >= 0:
                best[j][k] = bv + gain
                back[j][k] = bi
    end_best, end_i = NEG, -1
    for i, p in enumerate(P):
        if best[ny - 1][i] > end_best and 2 * (v1 - p) <= lmax + eps:
            end_best, end_i = best[ny - 1][i], i
    if end_i < 0:
        return uniform, 0
    rows = []
    i = end_i
    for j in range(ny - 1, -1, -1):
        rows.append(P[i])
        i = back[j][i]
    rows.reverse()
    return rows, sum(1 for r in rows if aligned(r))


def _rect_counts(W, H, rl):
    """Minimum-count (nx, ny) options: [(count, ny, nx)], fewest first."""
    eps = 1e-6
    options = []
    nx_min = max(1, int(math.ceil(W / rl.smax - eps)))
    ny_min = max(1, int(math.ceil(H / rl.smax - eps)))
    for nx in range(nx_min, nx_min + 6):
        sx = W / nx
        if nx > 1 and sx < rl.smin - eps:
            break
        for ny in range(ny_min, ny_min + 6):
            sy = H / ny
            if ny > 1 and sy < rl.smin - eps:
                break
            if sx * sy <= rl.amax + eps:
                options.append((nx * ny, ny, nx))
                break
    options.sort()
    return options


def _rect_layout(space, c, s, rects, rl):
    """Heads of a right-angled space, rectangle by rectangle (largest
    first). Returns (heads_uv, heads_xy, spacing of the largest)."""
    huv, hxy = [], []
    grows = []
    spacing = (0.0, 0.0)
    for k, (u0, u1, v0, v1) in enumerate(sorted(rects, key=lambda r: -(r[1] - r[0]) * (r[3] - r[2]))):
        W, H = u1 - u0, v1 - v0
        if min(W, H) < MIN_RECT:
            continue
        options = _rect_counts(W, H, rl)
        if not options:
            continue
        best = None
        for count, ny, nx in options:
            if count > options[0][0]:
                break
            sx = W / nx
            lmax = min(rl.smax, rl.amax / sx)
            rows, n_al = _choose_rows(v0, v1, ny, lmax, rl.smin, rl.wmin, grows)
            key = (count, ny, -n_al)
            if best is None or key < best[0]:
                best = (key, nx, rows)
        _, nx, rows = best
        sx = W / nx
        if k == 0:
            spacing = (sx, (v1 - v0) / max(len(rows), 1))
        reach = 0.3 * min(sx, rl.smax)
        for v in rows:
            for i in range(nx):
                x, y = _rot(u0 + sx * (i + 0.5), v, c, s)
                p = _nudge(space, x, y, c, s, reach, rl.wmin)
                if p is None:
                    continue
                hxy.append(p)
                huv.append(_rot(p[0], p[1], c, -s))
        for v in rows:
            if not any(abs(v - g) < ALIGN_TOL for g in grows):
                grows.append(v)
    return huv, hxy, spacing


# --------------------------------------------------------------------------
# other shapes (skill: grid search over pitch / offset + greedy repair)
# --------------------------------------------------------------------------
def _grid_trials(ext, rl):
    u0, v0, u1, v1 = ext
    W, H = u1 - u0, v1 - v0
    pitches = set()
    k0 = max(1, int(math.ceil(W / rl.smax)))
    for k in range(k0, k0 + 3):
        pitches.add(min(rl.smax, max(rl.smin, W / k)))
    pitches.add(rl.smax)
    trials = []
    for sx in sorted(pitches):
        sy_max = min(rl.smax, rl.amax / sx)
        sys_ = set([sy_max])
        k1 = max(1, int(math.ceil(H / sy_max)))
        for k in (k1, k1 + 1):
            sys_.add(min(sy_max, max(rl.smin, H / k)))
        for sy in sorted(sys_):
            for fx in (0.5, 0.25, 0.75):
                for fy in (0.5, 0.25, 0.75):
                    trials.append((sx, sy, u0 + fx * sx, v0 + fy * sy))
    return trials


def _grid(space, c, s, ext, sx, sy, ou, ov, rl):
    u0, v0, u1, v1 = ext
    huv, hxy = [], []
    # start one pitch before the offset: the offset may leave room for a
    # column / row nearer the wall
    nu = int((u1 - ou) / sx) + 3
    nv = int((v1 - ov) / sy) + 3
    reach = 0.3 * min(sx, sy)
    for j in range(nv):
        v = ov + (j - 1) * sy
        if v < v0:
            continue
        if v > v1:
            break
        for i in range(nu):
            u = ou + (i - 1) * sx
            if u < u0:
                continue
            if u > u1:
                break
            x, y = _rot(u, v, c, s)
            if not space.contains(x, y):
                continue
            p = _nudge(space, x, y, c, s, reach, rl.wmin)
            if p is None:
                continue
            hxy.append(p)
            huv.append(_rot(p[0], p[1], c, -s))
    return huv, hxy


# --------------------------------------------------------------------------
# NFPA checks per head
# --------------------------------------------------------------------------
def _ray(space, x, y, dx, dy, limit):
    """Distance from (x, y) along (dx, dy) to the space's wall (<= limit).
    Columns inside the space don't stop it: they are obstructions, not the
    walls S and L are measured to."""
    inside = getattr(space, "contains_outline", space.contains)
    step = 100 * MM
    d = 0.0
    while d < limit:
        if not inside(x + dx * (d + step), y + dy * (d + step)):
            lo, hi = d, d + step           # refine to ~1 mm
            for _ in range(7):
                mid = (lo + hi) / 2.0
                if inside(x + dx * mid, y + dy * mid):
                    lo = mid
                else:
                    hi = mid
            return (lo + hi) / 2.0
        d += step
    return limit


def head_sl(space, heads_uv, heads_xy, c, s, smax, idxs=None, rays=None):
    """(S, L) per head: S along the rows (u), L across (v). Each side is the
    distance to the next head in line (if no wall comes first) or twice the
    distance to the wall. idxs: only these heads (same order); rays: a dict
    that caches wall distances by head position between calls."""
    out = []
    limit = 2.0 * smax
    n = len(heads_uv)
    for i in (range(n) if idxs is None else idxs):
        u, v = heads_uv[i]
        x, y = heads_xy[i]

        def side(axis, sign):
            other = 1 - axis
            best = None          # next head in line (same row)
            cone = None          # else the nearest head ahead (repair heads)
            for j in range(n):
                if j == i:
                    continue
                d = (heads_uv[j][axis] - heads_uv[i][axis]) * sign
                if d <= 0.01:
                    continue
                off = abs(heads_uv[j][other] - heads_uv[i][other])
                if off <= ROW_BAND:
                    if best is None or d < best:
                        best = d
                elif off <= d and (cone is None or d < cone):
                    cone = d
            if best is None:
                best = cone
            key = (round(x, 5), round(y, 5), axis, sign)
            wall = rays.get(key) if rays is not None else None
            if wall is None:
                du, dv = (sign, 0.0) if axis == 0 else (0.0, sign)
                dx, dy = _rot(du, dv, c, s)
                wall = _ray(space, x, y, dx, dy, limit)
                if rays is not None:
                    rays[key] = wall
            if best is not None and best <= wall + 1e-6:
                return best
            return 2.0 * wall
        S = max(side(0, 1), side(0, -1))
        L = max(side(1, 1), side(1, -1))
        out.append((S, L))
    return out


def _min_pair(heads_xy):
    best = None
    n = len(heads_xy)
    for i in range(n):
        for j in range(i + 1, n):
            d = math.hypot(heads_xy[i][0] - heads_xy[j][0], heads_xy[i][1] - heads_xy[j][1])
            if best is None or d < best:
                best = d
    return best


def _bad_head(S, L, rl):
    return S > rl.smax + TOL or L > rl.smax + TOL or S * L > rl.amax * 1.002


def _violations(sl, rl):
    return sum(1 for S, L in sl if _bad_head(S, L, rl))


def _excess(sl, rl):
    """How far past the limits (with their slack) the heads are, in ft;
    area over the limit counts as area / smax."""
    e = 0.0
    smax, amax = rl.smax + TOL, rl.amax * 1.002
    for S, L in sl:
        e += max(0.0, S - smax) + max(0.0, L - smax)
        e += max(0.0, S * L - amax) / rl.smax
    return e


FIX_PASSES = 3
FIX_STEP = 150 * MM
FIX_SECONDS = 4.0        # per space, all candidates together
# a head split in two: (half the gap, shift of the pair) as shares of its S / L
SPLITS = [(f, m) for f in (0.25, 0.3, 1.0 / 3.0) for m in (0.0, -0.15, 0.15)]


def _fix_violations(space, huv, hxy, c, s, rl, samples, deadline):
    """Move, else split, heads that break S / L / S x L, as long as that
    lowers (violations, excess) around them and opens no gap in coverage.
    Edits huv / hxy in place; returns (moved, added)."""
    rays = {}
    reach = 2.5 * rl.smax
    moved = added = 0

    def near(p):
        return [j for j in range(len(huv))
                if abs(huv[j][0] - p[0]) <= reach and abs(huv[j][1] - p[1]) <= reach]

    def score(idxs):
        sl = head_sl(space, huv, hxy, c, s, rl.smax, idxs, rays)
        return (_violations(sl, rl), round(_excess(sl, rl), 3))

    def at_risk(i):
        """Samples head i covers now: the only ones a move can uncover."""
        h = rl.half
        u, v = huv[i]
        return [m for m in samples if abs(m[0] - u) <= h and abs(m[1] - v) <= h
                and _covers(space, huv[i], hxy[i], m, h)]

    def gaps(smp):
        return len(_uncovered(space, huv, hxy, smp, rl.half))

    def spaced(x, y, others):
        return all(math.hypot(x - hxy[j][0], y - hxy[j][1]) >= rl.smin - 1e-6
                   for j in others)

    steps = int(0.5 * rl.smax / FIX_STEP)
    moves = []
    for k in range(1, steps + 1):
        d = k * FIX_STEP
        for du, dv in ((d, 0), (-d, 0), (0, d), (0, -d),
                       (d, d), (-d, d), (d, -d), (-d, -d)):
            moves.append((du, dv))
    for _ in range(FIX_PASSES):
        sl = head_sl(space, huv, hxy, c, s, rl.smax, None, rays)
        bad = [i for i in range(len(sl)) if _bad_head(sl[i][0], sl[i][1], rl)]
        if not bad:
            break
        changed = False
        for i in bad:
            if time.time() > deadline:
                return moved, added
            u, v = huv[i]
            nb = near((u, v))
            base = score(nb)
            if base[0] == 0:
                continue
            smp = at_risk(i)
            gaps0 = 0
            others = [j for j in nb if j != i]
            orig = (huv[i], hxy[i])
            own0 = score([i])
            # 1) move
            best = None
            for du, dv in moves:
                nu, nv = u + du, v + dv
                x, y = _rot(nu, nv, c, s)
                if not _valid(space, x, y, rl.wmin) or not spaced(x, y, others):
                    continue
                huv[i], hxy[i] = (nu, nv), (x, y)
                if score([i]) < own0:           # cheap test on the head first
                    sc = score(nb)
                    if sc < base and (best is None or sc < best[0]) and gaps(smp) <= gaps0:
                        best = (sc, (nu, nv), (x, y))
                huv[i], hxy[i] = orig
            if best is not None:
                huv[i], hxy[i] = best[1], best[2]
                moved += 1
                changed = True
                continue
            # 2) split along the axis that breaks the limits most
            S, L = head_sl(space, huv, hxy, c, s, rl.smax, [i], rays)[0]
            for axis in ((0, 1) if S >= L else (1, 0)):
                ext = S if axis == 0 else L
                for f, shift in SPLITS:
                    d = ext * f
                    m = ext * shift
                    pts = []
                    for sign in (-1, 1):
                        off = m + sign * d
                        pu = (u + off, v) if axis == 0 else (u, v + off)
                        x, y = _rot(pu[0], pu[1], c, s)
                        p = _nudge(space, x, y, c, s, 0.3 * d, rl.wmin)
                        if p is None or not spaced(p[0], p[1], others):
                            break
                        pts.append(p)
                    if len(pts) < 2 or math.hypot(pts[0][0] - pts[1][0],
                                                  pts[0][1] - pts[1][1]) < rl.smin - 1e-6:
                        continue
                    huv[i], hxy[i] = _rot(pts[0][0], pts[0][1], c, -s), pts[0]
                    huv.append(_rot(pts[1][0], pts[1][1], c, -s))
                    hxy.append(pts[1])
                    sc = score(nb + [len(huv) - 1])
                    if sc < base and (best is None or sc < best[0]) and gaps(smp) <= gaps0:
                        best = (sc, pts)
                    huv.pop()
                    hxy.pop()
                    huv[i], hxy[i] = orig
            if best is not None:
                p0, p1 = best[1]
                huv[i], hxy[i] = _rot(p0[0], p0[1], c, -s), p0
                huv.append(_rot(p1[0], p1[1], c, -s))
                hxy.append(p1)
                added += 1
                changed = True
        if not changed:
            break
    return moved, added


def _rows_of(heads_uv):
    rows = []
    for u, v in sorted(heads_uv, key=lambda h: h[1]):
        if not rows or v - rows[-1] > ROW_BAND:
            rows.append(v)
    return len(rows)


# --------------------------------------------------------------------------
# layout of one space
# --------------------------------------------------------------------------
class _Cand(object):
    def __init__(self, angle, huv, hxy, unc, added, method, spacing, samples):
        self.angle = angle
        self.huv = huv
        self.hxy = hxy
        self.unc = unc
        self.added = added
        self.method = method
        self.spacing = spacing
        self.samples = samples
        self.sl = []
        self.viol = 0
        self.excess = 0.0
        self.moved = 0

    def gaps(self, rl):
        """Uncovered spots counted like heads in breach: their area over
        the max area per head, rounded up."""
        if not self.unc:
            return 0
        return int(math.ceil(len(self.unc) * SAMPLE * SAMPLE / rl.amax - 1e-9))

    def key(self, rl):
        """Fewest breaches (and least excess), then fewest heads, then the
        tidiest: fewest heads off the pattern, fewest rows."""
        return (self.viol + self.gaps(rl), round(self.excess, 2), len(self.hxy),
                self.added + self.moved, _rows_of(self.huv), len(self.unc))


N_CHECKED = 9            # candidates that get the NFPA check and the fixer
N_PER_FAMILY = 3         # ... of which rectangles / main rectangle get this many each


def _fills(space, huv, hxy, samples, rl, c, s, modes=(True, False)):
    """The layout repaired once per mode: extra heads kept on the rows /
    columns (True) or anywhere (False). [(huv, hxy, uncovered, added)],
    repeats dropped."""
    out = []
    for aligned in modes:
        u2, x2 = list(huv), list(hxy)
        unc, added = _fill(space, u2, x2, samples, rl.half, rl.wmin, rl.smin, c, s, aligned)
        if not any(x2 == o[1] for o in out):
            out.append((u2, x2, unc, added))
    return out


def layout_area(space, opts):
    lay = Layout(space)
    rl = Rules(opts)
    cands = []
    frames = []
    for ang in (space.angle, space.angle + math.pi / 2.0):
        c, s = math.cos(ang), math.sin(ang)
        ext = _local_extent(space, c, s)
        samples = _samples(space, c, s, ext)
        if samples:
            frames.append((ang, c, s, ext, samples))
    # 1) right-angled spaces: rectangles, exact minimum count
    no_rect = None
    for ang, c, s, ext, samples in frames:
        splits, why = _rect_splits(space, c, s)
        no_rect = no_rect or why
        for rects in splits:
            huv, hxy, spacing = _rect_layout(space, c, s, rects, rl)
            if not hxy:
                continue
            method = u"rectangles" if len(rects) > 1 else u"rectangle"
            for huv2, hxy2, unc, added in _fills(space, huv, hxy, samples, rl, c, s):
                cands.append(_Cand(ang, huv2, hxy2, unc, added, method, spacing, samples))
        # 1b) the grid of the biggest near-full rectangle, carried into the
        #     bays and notches around it
        if len(splits) == 1 and len(splits[0]) == 1:
            continue
        seen = set()
        for main in (_main_rects(splits[0]) if splits else []):
            for sx, sy, ou, ov in _main_grids(main, ext, rl):
                key = (round(sx, 3), round(sy, 3), round(ou, 3), round(ov, 3))
                if key in seen:
                    continue
                seen.add(key)
                huv, hxy = _grid(space, c, s, ext, sx, sy, ou, ov, rl)
                if not hxy:
                    continue
                for huv2, hxy2, unc, added in _fills(space, huv, hxy, samples, rl, c, s):
                    cands.append(_Cand(ang, huv2, hxy2, unc, added, u"main rectangle",
                                       (sx, sy), samples))
    # 2) grid search over pitch / offset; only grids that could beat a clean
    #    rectangle layout (fewer heads before repair) get the greedy repair
    #    (off in the dialog: grids only when no rectangle layout exists)
    clean = [len(cd.hxy) for cd in cands if not cd.unc]
    beat = min(clean) if clean else None
    grids = []
    for ang, c, s, ext, samples in (frames if getattr(opts, "use_grid", True) or not cands
                                    else []):
        for sx, sy, ou, ov in _grid_trials(ext, rl):
            huv, hxy = _grid(space, c, s, ext, sx, sy, ou, ov, rl)
            if hxy and (beat is None or len(hxy) < beat):
                grids.append((len(hxy), ang, samples, (sx, sy), huv, hxy))
    grids.sort(key=lambda g: g[0])
    for n, ang, samples, spacing, huv, hxy in grids[:GRID_TRIALS_FILLED]:
        c, s = math.cos(ang), math.sin(ang)
        for huv2, hxy2, unc, added in _fills(space, huv, hxy, samples, rl, c, s):
            cands.append(_Cand(ang, huv2, hxy2, unc, added, u"grid", spacing, samples))
    if not cands:
        lay.skipped = u"space too small, or no spot keeps {:g} mm off the walls".format(
            opts.min_wall_mm)
        return lay
    # NFPA check on the few best, fix what breaks it, then pick
    # rectangle layouts always get checked: grids with fewer heads but
    # breaches must not crowd them out
    cands.sort(key=lambda cd: (cd.gaps(rl), len(cd.hxy)))
    checked = []
    for fam in (u"main rectangle", None):
        checked += [cd for cd in cands if cd.method != u"grid" and
                    (cd.method == u"main rectangle") == (fam is not None)][:N_PER_FAMILY]
    grid_c = [cd for cd in cands if cd.method == u"grid"]
    checked += grid_c[:max(0, N_CHECKED - len(checked))]
    for cd in checked:
        c, s = math.cos(cd.angle), math.sin(cd.angle)
        cd.sl = head_sl(space, cd.huv, cd.hxy, c, s, rl.smax)
        cd.viol = _violations(cd.sl, rl)
        cd.excess = _excess(cd.sl, rl)
    # fix the ones in breach that could still beat the best clean layout,
    # most promising first
    deadline = time.time() + FIX_SECONDS
    for cd in sorted(checked, key=lambda k: k.key(rl)):
        clean = [len(k.hxy) for k in checked if not k.viol and not k.gaps(rl)]
        if not cd.viol or (clean and (len(cd.hxy) > min(clean) or (
                len(cd.hxy) == min(clean) and cd.method == u"grid"))):
            continue
        if time.time() > deadline:
            break
        c, s = math.cos(cd.angle), math.sin(cd.angle)
        cd.moved, extra = _fix_violations(space, cd.huv, cd.hxy, c, s, rl,
                                          cd.samples, deadline)
        if cd.moved or extra:
            cd.added += extra
            cd.unc = _uncovered(space, cd.huv, cd.hxy, cd.samples, rl.half)
            cd.sl = head_sl(space, cd.huv, cd.hxy, c, s, rl.smax)
            cd.viol = _violations(cd.sl, rl)
            cd.excess = _excess(cd.sl, rl)
    best = min(checked, key=lambda cd: cd.key(rl))
    for cd in sorted(checked, key=lambda k: k.key(rl)):
        lay.candidates.append((cd.method, int(round(math.degrees(cd.angle))) % 180,
                               len(cd.hxy), cd.viol + cd.gaps(rl), cd is best))
    lay.heads = list(best.hxy)
    lay.sl = list(best.sl)
    lay.angle = best.angle
    lay.sx, lay.sy = best.spacing
    lay.uncovered = len(best.unc)
    lay.rows = _rows_of(best.huv)
    lay.method = best.method
    if best.method == u"grid" and no_rect:
        lay.method = u"grid ({})".format(no_rect)
    _checks(lay, best, rl, opts)
    if best.added:
        lay.warnings.append(u"{} extra head(s) for corners/notches".format(best.added))
    if best.moved:
        lay.warnings.append(u"{} head(s) moved off the pattern to meet NFPA 13".format(
            best.moved))
    return lay


def _checks(lay, cd, rl, opts):
    over_s = sum(1 for S, L in cd.sl if S > rl.smax + TOL or L > rl.smax + TOL)
    over_a = sum(1 for S, L in cd.sl if S * L > rl.amax * 1.002)
    if over_s:
        lay.issues.append(u"{} head(s) with S or L over {:g} mm".format(
            over_s, opts.max_spacing_mm))
    if over_a:
        lay.issues.append(u"{} head(s) cover over {:g} m2".format(over_a, opts.max_area_m2))
    pd = _min_pair(cd.hxy)
    if pd is not None and pd < rl.smin - 1e-3:
        lay.issues.append(u"heads {:.0f} mm apart (< {:g}): baffles needed".format(
            pd / MM, opts.min_spacing_mm))
    if cd.unc:
        lay.issues.append(u"{} spot(s) of ~0.3x0.3 m not covered".format(len(cd.unc)))
    if lay.space.source == u"walls":
        lay.warnings.append(u"traced from walls (100 mm cells): approximate")


# --------------------------------------------------------------------------
# existing heads
# --------------------------------------------------------------------------
def next_level_z(doc, z):
    """ProjectElevation of the first host level above z (+1 ft), or z + 20 ft."""
    above = []
    for lv in DB.FilteredElementCollector(doc).OfClass(DB.Level):
        e = lv.ProjectElevation
        if e > z + 1.0:
            above.append(e)
    return min(above) if above else z + 20.0


def existing_heads(doc, z, z_top):
    """XY of host sprinklers from just below the level up to the next one."""
    out = []
    els = (DB.FilteredElementCollector(doc)
           .OfCategory(DB.BuiltInCategory.OST_Sprinklers)
           .WhereElementIsNotElementType())
    for el in els:
        loc = getattr(el, "Location", None)
        p = getattr(loc, "Point", None)
        if p is None:
            continue
        if z - 1.0 <= p.Z < z_top:
            out.append((p.X, p.Y))
    return out


# --------------------------------------------------------------------------
# placement
# --------------------------------------------------------------------------
SUPPORTED = (DB.FamilyPlacementType.OneLevelBased,
             DB.FamilyPlacementType.WorkPlaneBased)


def placement_ok(symbol):
    try:
        return symbol.Family.FamilyPlacementType in SUPPORTED
    except Exception:
        return False


def _place_one(doc, symbol, level, x, y, z, height):
    pt = DB.XYZ(x, y, level.ProjectElevation)
    try:
        fi = doc.Create.NewFamilyInstance(
            pt, symbol, level, DB.Structure.StructuralType.NonStructural)
    except Exception:
        if symbol.Family.FamilyPlacementType != DB.FamilyPlacementType.WorkPlaneBased:
            raise
        fi = doc.Create.NewFamilyInstance(
            level.GetPlaneReference(), pt, DB.XYZ.BasisX, symbol)
    _set_level(fi, level)
    for bip in (DB.BuiltInParameter.INSTANCE_ELEVATION_PARAM,
                DB.BuiltInParameter.INSTANCE_FREE_HOST_OFFSET_PARAM):
        p = fi.get_Parameter(bip)
        if p is not None and not p.IsReadOnly:
            p.Set(height)
            return fi, True
    return fi, False


LEVEL_PARAMS = (DB.BuiltInParameter.FAMILY_LEVEL_PARAM,       # level-based
                DB.BuiltInParameter.SCHEDULE_LEVEL_PARAM,     # work-plane based
                DB.BuiltInParameter.INSTANCE_REFERENCE_LEVEL_PARAM)


def _same_id(a, b):
    try:
        return a.Equals(b)
    except Exception:
        return False


def level_of(fi):
    """The reference level id Revit reports for a placed head."""
    for bip in LEVEL_PARAMS:
        p = fi.get_Parameter(bip)
        if p is not None and p.HasValue:
            lid = p.AsElementId()
            if lid is not None and lid != DB.ElementId.InvalidElementId:
                return lid
    return fi.LevelId


def _set_level(fi, level):
    """Make `level` the head's Reference Level (before its height is set,
    since the height is measured from it)."""
    if _same_id(level_of(fi), level.Id):
        return True
    for bip in LEVEL_PARAMS:
        p = fi.get_Parameter(bip)
        if p is not None and not p.IsReadOnly:
            try:
                p.Set(level.Id)
                return True
            except Exception:
                continue
    return False


def _settle(doc, fi, z, by_param):
    """Without a height parameter, move the head up to z."""
    if not by_param:
        dz = z - fi.Location.Point.Z
        if abs(dz) > 0.5 * MM:
            DB.ElementTransformUtils.MoveElement(doc, fi.Id, DB.XYZ(0, 0, dz))


def head_record(lay, i, opts):
    """What is stored on a placed head for Pipe & Size Sprinklers."""
    S, L = lay.sl[i] if i < len(lay.sl) else (0.0, 0.0)
    return {"v": 1, "hz": opts.hazard_key, "S": round(S, 4), "L": round(L, 4),
            "a": round(lay.angle, 6), "space": lay.space.label}


def apply_layouts(doc, layouts, symbol, level, opts, progress=None):
    """Place every planned head and store its design data. One transaction
    per space; a failing space is rolled back and reported, the others go
    on. Call inside a TransactionGroup."""
    height = opts.height_mm * MM
    z = level.ProjectElevation + height
    collector = FailureCollector()
    t = start_transaction(doc, u"Sprinklers: activate type", collector)
    try:
        if not symbol.IsActive:
            symbol.Activate()
            doc.Regenerate()
        fpd_store.schema(create=True)
        status = t.Commit()
    except Exception:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        raise
    if status != DB.TransactionStatus.Committed:
        raise Exception(u"Could not activate the sprinkler type: {}".format(
            u"; ".join(collector.errors) or u"rolled back"))
    done = 0
    for lay in layouts:
        if lay.skipped or not lay.heads:
            continue
        collector = FailureCollector()
        t = start_transaction(doc, u"Sprinklers: {}".format(lay.space.label), collector)
        made = []
        try:
            for x, y in lay.heads:
                made.append(_place_one(doc, symbol, level, x, y, z, height))
            doc.Regenerate()
            nodata = 0
            for i, (fi, by_param) in enumerate(made):
                _settle(doc, fi, z, by_param)
                try:
                    fpd_store.write(fi, head_record(lay, i, opts))
                except Exception:
                    nodata += 1
            status = t.Commit()
            if status != DB.TransactionStatus.Committed:
                lay.failed = u"; ".join(collector.errors) or u"transaction rolled back"
            else:
                lay.placed = [fi for fi, _ in made]
                wrong = sum(1 for fi in lay.placed
                            if not _same_id(level_of(fi), level.Id))
                if wrong:
                    lay.warnings.append(u"{} head(s) kept another reference "
                                        u"level (family won't take it)".format(wrong))
                if nodata:
                    lay.warnings.append(u"{} head(s) without design data (Pipe & "
                                        u"Size will assume max area)".format(nodata))
        except Exception as ex:
            if t.HasStarted() and not t.HasEnded():
                t.RollBack()
            lay.failed = u"{}".format(ex)
        lay.warnings.extend(u"Revit: {}".format(w) for w in collector.warnings[:3])
        done += 1
        if progress is not None:
            progress(done)
