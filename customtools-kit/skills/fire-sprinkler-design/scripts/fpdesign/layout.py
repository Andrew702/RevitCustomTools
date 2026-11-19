"""Sprinkler placement per room (standard-spray upright/pendent, NFPA 13 Ch. 10).

Working frame: branch lines run parallel to +x. Rows are lines of constant y.

Rules enforced per head (S along branch line, L between branch lines):
  * S, L <= max spacing; S x L <= max protection area per sprinkler
  * wall distance <= half the allowable spacing (via S = max(spacing, 2 x wall dist))
  * wall distance >= 4 in; spacing between sprinklers >= 6 ft
  * every point of the room lies within half the max spacing (x and y) of a
    sprinkler that "sees" it (no wall in between) — catches gaps in irregular rooms

Optimisation:
  * rectangles: exact enumeration of column/row counts -> minimum head count;
    ties broken by fewer rows (fewer branch lines). Row positions are then chosen
    by dynamic programming to coincide with rows already used in other rooms, so
    rooms share branch lines and arm-overs/extra branch lines are avoided.
  * other polygons: search over grid pitch and offset + greedy repair (set cover)
    for uncovered pockets; best = fewest violations, fewest heads, best alignment.
"""
import math

import numpy as np

from . import data, geometry

EPS = 1e-6
ALIGN_TOL = 0.05


def _rules(room, system):
    r = room.rules
    return dict(smax=r["max_spacing"], amax=r["max_area_per_head"], smin=data.MIN_SPACING_FT,
                wmin=data.MIN_WALL_DISTANCE_FT, density=r["density"], k=r["k"],
                pmin=system.get("min_head_pressure_psi", data.MIN_HEAD_PRESSURE_PSI))


# ---------------------------------------------------------------- rectangles
def _choose_rows(y0, y1, ny, lmax, smin, wmin, grows, step=0.5):
    """DP: choose ny row positions in [y0, y1] maximising alignment with grows."""
    h = y1 - y0
    uniform = [y0 + h / ny * (j + 0.5) for j in range(ny)]
    lo, hi = y0 + wmin, y1 - wmin
    pos = set(round(u, 4) for u in uniform)
    pos.update(round(g, 4) for g in grows if lo - EPS <= g <= hi + EPS)
    pos.update(round(v, 4) for v in np.arange(lo, hi + EPS, step))
    P = sorted(pos)
    gset = [g for g in grows]

    def aligned(p):
        return any(abs(p - g) < ALIGN_TOL for g in gset)

    m = len(P)
    NEG = -1e18
    best = [[NEG] * m for _ in range(ny)]
    back = [[-1] * m for _ in range(ny)]
    for i, p in enumerate(P):
        if 2 * (p - y0) <= lmax + EPS:
            best[0][i] = (10.0 if aligned(p) else 0.0) - abs(p - uniform[0])
    for j in range(1, ny):
        for k, pk in enumerate(P):
            gain = (10.0 if aligned(pk) else 0.0) - abs(pk - uniform[j])
            bv, bi = NEG, -1
            for i in range(k - 1, -1, -1):
                d = pk - P[i]
                if d > lmax + EPS:
                    break
                if d < smin - EPS or best[j - 1][i] <= NEG / 2:
                    continue
                if best[j - 1][i] > bv:
                    bv, bi = best[j - 1][i], i
            if bi >= 0:
                best[j][k] = bv + gain
                back[j][k] = bi
    end_best, end_i = NEG, -1
    for i, p in enumerate(P):
        if best[ny - 1][i] > end_best and 2 * (y1 - p) <= lmax + EPS:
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


def layout_rectangle(poly, rl, grows):
    x0, y0, x1, y1 = geometry.bbox(poly)
    W, H = x1 - x0, y1 - y0
    smax, amax, smin = rl["smax"], rl["amax"], rl["smin"]
    options = []
    nx_min = max(1, math.ceil(W / smax - EPS))
    ny_min = max(1, math.ceil(H / smax - EPS))
    for nx in range(nx_min, nx_min + 6):
        sx = W / nx
        if nx > 1 and sx < smin - EPS:
            break
        for ny in range(ny_min, ny_min + 6):
            sy = H / ny
            if ny > 1 and sy < smin - EPS:
                break
            if sx * sy <= amax + EPS:
                options.append((nx * ny, ny, nx))
                break
    if not options:
        return None
    options.sort()
    best = None
    for count, ny, nx in options:
        if count > options[0][0]:
            break
        sx = W / nx
        lmax = min(smax, amax / sx)
        rows, n_al = _choose_rows(y0, y1, ny, lmax, smin, rl["wmin"], grows)
        key = (count, ny, -n_al)
        if best is None or key < best[0]:
            best = (key, nx, rows)
    _, nx, rows = best
    sx = W / nx
    xs = [x0 + sx * (i + 0.5) for i in range(nx)]
    return [(x, y) for y in rows for x in xs]


# ---------------------------------------------------------------- polygons
def _coverage(poly, heads, samples, half, convex):
    if len(heads) == 0:
        return np.zeros(len(samples), bool)
    hs = np.asarray(heads)
    covered = np.zeros(len(samples), bool)
    for h in hs:
        inbox = (np.abs(samples[:, 0] - h[0]) <= half + EPS) & (np.abs(samples[:, 1] - h[1]) <= half + EPS)
        idx = np.nonzero(inbox & ~covered)[0]
        if len(idx) == 0:
            continue
        if not convex:
            vis = ~geometry.segments_cross_boundary(h, samples[idx], poly)
            idx = idx[vis]
        covered[idx] = True
    return covered


def _is_convex(poly):
    sign = 0
    n = len(poly)
    for i in range(n):
        a, b, c = poly[i], poly[(i + 1) % n], poly[(i + 2) % n]
        cr = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
        if abs(cr) < 1e-9:
            continue
        s = 1 if cr > 0 else -1
        if sign == 0:
            sign = s
        elif s != sign:
            return False
    return True


def _min_pair_distance(heads):
    if len(heads) < 2:
        return math.inf
    h = np.asarray(heads)
    d = np.sqrt(((h[:, None, :] - h[None, :, :]) ** 2).sum(axis=2))
    np.fill_diagonal(d, math.inf)
    return float(d.min())


def layout_polygon(poly, rl, grows):
    x0, y0, x1, y1 = geometry.bbox(poly)
    W, H = x1 - x0, y1 - y0
    smax, amax, smin, wmin = rl["smax"], rl["amax"], rl["smin"], rl["wmin"]
    step = max(0.25, min(1.0, min(W, H) / 12))
    samples = geometry.sample_points(poly, step)
    if len(samples) == 0:
        return [geometry.interior_point(poly)]
    clear = geometry.distance_to_boundary(samples, poly)
    cand_pts = samples[clear >= wmin]
    convex = _is_convex(poly)
    half = smax / 2

    pitches = set()
    for k in range(max(1, math.ceil(W / smax)), max(1, math.ceil(W / smax)) + 3):
        pitches.add(min(smax, max(smin, W / k)))
    pitches.add(smax)
    trials = []
    for sx in sorted(pitches):
        sy_max = min(smax, amax / sx)
        sys_ = {sy_max}
        k0 = max(1, math.ceil(H / sy_max))
        sys_.update(min(sy_max, max(smin, H / k)) for k in (k0, k0 + 1))
        for sy in sorted(sys_):
            oys = [y0 + f * sy for f in (0.5, 0.25, 0.75)]
            oys += [g for g in grows if y0 < g < y1][:4]
            for fx in (0.5, 0.25, 0.75):
                for oy in oys:
                    trials.append((sx, sy, x0 + fx * sx, oy))
    best = None
    for sx, sy, ox, oy in trials:
        kx0 = math.floor((x0 - ox) / sx) - 1
        ky0 = math.floor((y0 - oy) / sy) - 1
        xs = ox + sx * np.arange(kx0, kx0 + int(W / sx) + 4)
        ys = oy + sy * np.arange(ky0, ky0 + int(H / sy) + 4)
        gx, gy = np.meshgrid(xs, ys)
        pts = np.column_stack([gx.ravel(), gy.ravel()])
        inside = geometry.points_in_polygon(pts, poly)
        pts = pts[inside]
        if len(pts):
            pts = pts[geometry.distance_to_boundary(pts, poly) >= wmin - EPS]
        heads = [tuple(p) for p in pts]
        # greedy repair of uncovered pockets
        for _ in range(40):
            cov = _coverage(poly, heads, samples, half, convex)
            unc = samples[~cov]
            if len(unc) == 0 or len(cand_pts) == 0:
                break
            cnt = ((np.abs(cand_pts[:, None, 0] - unc[None, :, 0]) <= half) &
                   (np.abs(cand_pts[:, None, 1] - unc[None, :, 1]) <= half)).sum(axis=1).astype(float)
            if heads:
                hd = np.sqrt(((cand_pts[:, None, :] - np.asarray(heads)[None]) ** 2).sum(axis=2)).min(axis=1)
                cnt[hd < smin - EPS] = -1
            i = int(np.argmax(cnt))
            if cnt[i] <= 0:
                break
            heads.append(tuple(cand_pts[i]))
        cov = _coverage(poly, heads, samples, half, convex)
        if not heads:
            continue
        sl = head_SL(poly, heads)
        viol = int((~cov).sum() > 0) * 1000 + sum(1 for S, L in sl if S > smax + EPS or L > smax + EPS or S * L > amax + EPS)
        if _min_pair_distance(heads) < smin - EPS:
            viol += 500
        rows = {round(h[1], 2) for h in heads}
        aligned = sum(1 for r in rows if any(abs(r - g) < ALIGN_TOL for g in grows))
        key = (viol, len(heads), len(rows) - aligned, len(rows))
        if best is None or key < best[0]:
            best = (key, heads)
    if best is None:
        return [geometry.interior_point(poly)]
    return best[1]


# ---------------------------------------------------------------- checks
def head_SL(poly, heads, band=1.0):
    """S (along branch, x) and L (across, y) per NFPA definition: larger of the
    distance to the next sprinkler on each side, or twice the distance to the wall."""
    hs = np.asarray(heads, dtype=float)
    out = []
    for i, (x, y) in enumerate(hs):
        def side(axis, sign):
            other = 1 - axis
            mask = np.abs(hs[:, other] - hs[i, other]) <= band
            d = (hs[:, axis] - hs[i, axis]) * sign
            mask &= d > 0.01
            wall = ray_dist = geometry.ray_distance((x, y), poly, ("+" if sign > 0 else "-") + "xy"[axis])
            if mask.any():
                j = np.nonzero(mask)[0][np.argmin(d[mask])]
                if d[j] <= ray_dist + EPS:
                    return float(d[j])
            return 2 * wall
        S = max(side(0, 1), side(0, -1))
        L = max(side(1, 1), side(1, -1))
        out.append((S, L))
    return out


def verify_room(room, heads, rl):
    issues = []
    poly = room.polygon
    if not heads:
        return issues, []
    sl = head_SL(poly, heads)
    for (x, y), (S, L) in zip(heads, sl):
        if S > rl["smax"] + 1e-3 or L > rl["smax"] + 1e-3:
            issues.append(f"head ({x:.1f},{y:.1f}): spacing/wall distance S={S:.2f} L={L:.2f} ft exceeds {rl['smax']} ft")
        if S * L > rl["amax"] + 1e-3:
            issues.append(f"head ({x:.1f},{y:.1f}): protection area {S * L:.1f} ft2 exceeds {rl['amax']} ft2")
    dmin = geometry.distance_to_boundary(np.asarray(heads), poly).min()
    if dmin < rl["wmin"] - 1e-3:
        issues.append(f"sprinkler {dmin * 12:.1f} in from wall (< 4 in)")
    pd = _min_pair_distance(heads)
    if pd < rl["smin"] - 1e-3:
        issues.append(f"sprinklers {pd:.2f} ft apart (< 6 ft) — baffles required")
    x0, y0, x1, y1 = geometry.bbox(poly)
    step = max(0.25, min(1.0, min(x1 - x0, y1 - y0) / 12))
    samples = geometry.sample_points(poly, step)
    if len(samples):
        cov = _coverage(poly, heads, samples, rl["smax"] / 2, _is_convex(poly))
        if not cov.all():
            issues.append(f"{(~cov).sum()} sample points farther than {rl['smax'] / 2:.1f} ft from a sprinkler")
    return issues, sl


def layout_floor(rooms, system, z_floor=0.0):
    """Lay out all rooms of a floor type (coordinates already in branch frame).
    Returns (heads, room_reports)."""
    grows = []
    heads = []
    reports = []
    order = sorted(range(len(rooms)), key=lambda i: -rooms[i].area)
    for ri in order:
        room = rooms[ri]
        if room.hazard == "none":
            reports.append(dict(room=room.name, hazard="none", heads=0, issues=[], note="not sprinklered by tool — verify (stairs/shafts need specific protection)"))
            continue
        rl = _rules(room, system)
        poly = room.polygon
        pts = None
        if geometry.is_axis_rectangle(poly):
            pts = layout_rectangle(poly, rl, grows)
        if pts is None:
            pts = layout_polygon(poly, rl, grows)
        issues, sl = verify_room(room, pts, rl)
        for (x, y), (S, L) in zip(pts, sl):
            area = S * L
            heads.append(dict(x=float(x), y=float(y), z=z_floor + room.ceiling_height, room=room.name,
                              hazard=room.hazard, k=rl["k"], S=S, L=L, area=area,
                              density=rl["density"], qmin=rl["density"] * area,
                              pmin=max(rl["pmin"], (rl["density"] * area / rl["k"]) ** 2)))
        for y in {round(p[1], 4) for p in pts}:
            if not any(abs(y - g) < ALIGN_TOL for g in grows):
                grows.append(y)
        reports.append(dict(room=room.name, hazard=room.hazard, heads=len(pts), area_ft2=room.area,
                            max_S=max(s for s, _ in sl), max_L=max(l for _, l in sl),
                            max_area_per_head=max(s * l for s, l in sl),
                            limit_spacing=rl["smax"], limit_area=rl["amax"], issues=issues))
    for i, h in enumerate(heads):
        h["id"] = i
    return heads, reports
