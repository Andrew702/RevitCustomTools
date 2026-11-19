# -*- coding: utf-8 -*-
"""Tree routing of the cross/feed mains for one floor (branch frame:
branch lines run along x). Ported from the fire-sprinkler-design skill
(scripts/fpdesign/routing.py), pure Python 2/3, no Revit.

1. Heads are clustered into rows (branch lines): heads within `row_tol`
   across share a row.
2. A row is split wherever its straight line would pass through a no-pipe
   zone (lift hoistways, shafts) -> branch-line segments.
3. The mains are an obstacle-avoiding rectilinear Steiner tree (Prim-style):
   starting from the riser, repeatedly connect the segment that is cheapest
   to reach from the pipe already routed, by Dijkstra on a Hanan-type grid.
   Each segment is fed where the path is shortest; ties go to the point
   nearest its centre (centre feed).

Differences from the skill, for modelling in Revit:
- mains never run ALONG a row's line (x edges on a row's y are removed and
  mid-lines between rows are added), so every main meets a branch line
  square-on and the branch can be teed (or risered) onto it;
- the result is geometry (nodes, edges, feed points), not a hydraulic net:
  the hydraulics are read back from the modelled pipes.
"""
from __future__ import division, print_function

import heapq

ALONG_ROW_PENALTY = 4.0
EPS = 1e-6


def _r(v):
    return round(v, 4)


# ------------------------------------------------------------------ geometry
def point_in_poly(x, y, pl):
    inside = False
    n = len(pl)
    j = n - 1
    for i in range(n):
        xi, yi = pl[i]
        xj, yj = pl[j]
        if (yi > y) != (yj > y):
            xc = xi + (y - yi) * (xj - xi) / (yj - yi)
            if x < xc:
                inside = not inside
        j = i
    return inside


def _seg_dist(x, y, a, b):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    if L2 < 1e-12:
        return ((x - ax) ** 2 + (y - ay) ** 2) ** 0.5
    t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / L2))
    px, py = ax + t * dx, ay + t * dy
    return ((x - px) ** 2 + (y - py) ** 2) ** 0.5


def _deep_inside(x, y, poly, margin=0.05):
    if not point_in_poly(x, y, poly):
        return False
    n = len(poly)
    return min(_seg_dist(x, y, poly[i], poly[(i + 1) % n]) for i in range(n)) > margin


class Obstacle(object):
    def __init__(self, poly):
        self.poly = poly
        xs = [p[0] for p in poly]
        ys = [p[1] for p in poly]
        self.bbox = (min(xs), min(ys), max(xs), max(ys))

    def touches(self, x0, y0, x1, y1):
        b = self.bbox
        return not (x1 < b[0] or x0 > b[2] or y1 < b[1] or y0 > b[3])

    def deep_inside(self, x, y):
        return self.touches(x, y, x, y) and _deep_inside(x, y, self.poly)


def _blocked(p, q, obstacles, step=0.5):
    if not obstacles:
        return False
    x0, x1 = min(p[0], q[0]), max(p[0], q[0])
    y0, y1 = min(p[1], q[1]), max(p[1], q[1])
    near = [o for o in obstacles if o.touches(x0, y0, x1, y1)]
    if not near:
        return False
    L = abs(q[0] - p[0]) + abs(q[1] - p[1])
    n = max(2, int(L / step) + 2)
    for k in range(1, n):
        t = float(k) / n
        x = p[0] + (q[0] - p[0]) * t
        y = p[1] + (q[1] - p[1]) * t
        for o in near:
            if o.deep_inside(x, y):
                return True
    return False


# ------------------------------------------------------------------ rows
def cluster_rows(heads, row_tol):
    """heads: [{'x','y',...}] -> [{'y', 'heads' sorted by x}]."""
    hs = sorted(heads, key=lambda h: h["y"])
    groups, cur = [], []
    for h in hs:
        if cur and h["y"] - cur[0]["y"] > row_tol:
            groups.append(cur)
            cur = []
        cur.append(h)
    if cur:
        groups.append(cur)
    out = []
    for r in groups:
        ys = sorted(h["y"] for h in r)
        counts = {}
        for v in ys:
            k = round(v, 3)
            counts[k] = counts.get(k, 0) + 1
        mode = max(counts, key=lambda k: (counts[k], -abs(k - ys[len(ys) // 2])))
        if counts[mode] == 1:
            m = len(ys) // 2
            mode = ys[m] if len(ys) % 2 else (ys[m - 1] + ys[m]) / 2.0
        out.append(dict(y=mode, heads=sorted(r, key=lambda h: h["x"])))
    return out


def split_rows(rows, obstacles):
    segs = []
    for r in rows:
        cur = [r["heads"][0]]
        for a, b in zip(r["heads"], r["heads"][1:]):
            if _blocked((a["x"], r["y"]), (b["x"], r["y"]), obstacles):
                segs.append(dict(y=r["y"], heads=cur))
                cur = []
            cur.append(b)
        segs.append(dict(y=r["y"], heads=cur))
    return segs


# ------------------------------------------------------------------ grid
def _grid(segs, riser, obstacles, clear):
    xs = set([_r(riser[0])])
    ys = set([_r(riser[1])])
    row_ys = sorted(set(_r(s["y"]) for s in segs))
    for s in segs:
        ys.add(_r(s["y"]))
        hx = [h["x"] for h in s["heads"]]
        xs.update(_r((a + b) / 2.0) for a, b in zip(hx, hx[1:]))
        xs.update((_r(hx[0] - clear), _r(hx[-1] + clear)))
    # mid-lines between rows (mains may run along x there, not on a row)
    for a, b in zip(row_ys, row_ys[1:]):
        ys.add(_r((a + b) / 2.0))
    if row_ys:
        ys.update((_r(row_ys[0] - clear), _r(row_ys[-1] + clear)))
    for o in obstacles:
        for vx, vy in o.poly:
            xs.update((_r(vx - 0.5), _r(vx + 0.5)))
            ys.update((_r(vy - 0.5), _r(vy + 0.5)))
    X, Y = sorted(xs), sorted(ys)
    row_set = set(row_ys)
    nodes = {}
    for i, x in enumerate(X):
        for j, y in enumerate(Y):
            is_riser = abs(x - riser[0]) < 1e-6 and abs(y - riser[1]) < 1e-6
            if is_riser or not any(o.deep_inside(x, y) for o in obstacles):
                nodes[(i, j)] = (x, y)
    adj = dict((n, []) for n in nodes)
    for (i, j), (x, y) in nodes.items():
        for di, dj in ((1, 0), (0, 1)):
            m = (i + di, j + dj)
            if m not in nodes:
                continue
            if dj == 0 and _r(y) in row_set:
                continue                 # no main along a branch line
            x2, y2 = nodes[m]
            if _blocked((x, y), (x2, y2), obstacles):
                continue
            w = abs(x2 - x) + abs(y2 - y)
            adj[(i, j)].append((m, w))
            adj[m].append(((i, j), w))
    return X, Y, nodes, adj


def _dijkstra(adj, sources, blocked=()):
    dist = dict((s, 0.0) for s in sources)
    prev = {}
    pq = [(0.0, s) for s in sources]
    heapq.heapify(pq)
    while pq:
        d, u = heapq.heappop(pq)
        if d > dist.get(u, 1e18):
            continue
        for v, w in adj[u]:
            if v in blocked:
                continue
            nd = d + w
            if nd < dist.get(v, 1e18) - 1e-9:
                dist[v] = nd
                prev[v] = u
                heapq.heappush(pq, (nd, v))
    return dist, prev


class Routing(object):
    def __init__(self):
        self.nodes = {}        # key -> (x, y)
        self.edges = []        # (key_a, key_b), parent first
        self.root = None
        self.segs = []         # row segments: {'y', 'heads', 'feed': key or None}
        self.warnings = []

    @property
    def main_length(self):
        return sum(abs(self.nodes[a][0] - self.nodes[b][0]) +
                   abs(self.nodes[a][1] - self.nodes[b][1]) for a, b in self.edges)

    @property
    def branch_length(self):
        out = 0.0
        for s in self.segs:
            if s["feed"] is None:
                continue
            fx = self.nodes[s["feed"]][0]
            hx = [h["x"] for h in s["heads"]]
            out += max(hx + [fx]) - min(hx + [fx])
        return out


def route(heads, riser, row_tol, obstacles=None, clear=1.0):
    """heads: [{'x', 'y', ...}] in the branch frame (ft); riser: (x, y).
    clear: how far a feed point stays from a head along its branch (ft).
    Returns a Routing."""
    obstacles = [Obstacle(p) for p in (obstacles or []) if len(p) >= 3]
    res = Routing()
    rows = cluster_rows(heads, row_tol)
    segs = split_rows(rows, obstacles)
    X, Y, nodes, adj = _grid(segs, riser, obstacles, clear)
    res.nodes = nodes
    rkey = (X.index(_r(riser[0])), Y.index(_r(riser[1])))
    res.root = rkey
    tree = set([rkey])
    targets = {}
    for si, s in enumerate(segs):
        s["feed"] = None
        hx = [h["x"] for h in s["heads"]]
        c = (hx[0] + hx[-1]) / 2.0
        jy = Y.index(_r(s["y"]))
        t = []
        for i, x in enumerate(X):
            if (i, jy) not in nodes:
                continue
            if hx[0] - clear - 0.01 <= x <= hx[-1] + clear + 0.01 and \
                    min(abs(x - v) for v in hx) >= clear - 0.01:
                t.append(((i, jy), abs(x - c)))
        targets[si] = t
    res.segs = segs
    remaining = list(range(len(segs)))
    while remaining:
        # the main leaves the riser point once: after the first path the
        # riser is neither a source nor a node a later path may pass
        if res.edges:
            dist, prev = _dijkstra(adj, tree - set([rkey]), blocked=set([rkey]))
        else:
            dist, prev = _dijkstra(adj, tree)
        best = None
        for si in remaining:
            for key, off in targets[si]:
                if key in dist:
                    cost = dist[key] + 0.01 * off
                    if best is None or cost < best[0]:
                        best = (cost, si, key)
        if best is None:
            for si in remaining:
                res.warnings.append(
                    (segs[si], u"branch line can't be reached without crossing a "
                               u"no-pipe zone (lift/shaft)"))
            break
        _, si, key = best
        path = [key]
        while path[-1] not in tree:
            path.append(prev[path[-1]])
        path.reverse()
        for a, b in zip(path, path[1:]):
            res.edges.append((a, b))
            tree.add(b)
        segs[si]["feed"] = key
        remaining.remove(si)
    return res


# ------------------------------------------------------------------ runs
def straight_runs(res):
    """Group the tree edges into maximal straight runs.
    Returns (runs, joints):
      runs:   [{'pts': [key, ...] in order, 'dir': 'x'|'y'}]
      joints: {key: [(run index, 'end'|'mid'), ...]} at every node shared
              by two or more runs (elbows, tees, crosses)."""
    nb = {}
    for a, b in res.edges:
        nb.setdefault(a, []).append(b)
        nb.setdefault(b, []).append(a)

    def d(a, b):
        return "x" if abs(res.nodes[a][1] - res.nodes[b][1]) < EPS else "y"

    used = set()
    runs = []
    for a, b in res.edges:
        if (a, b) in used or (b, a) in used:
            continue
        dirn = d(a, b)
        # walk back to the start of this straight chain
        chain = [a, b]
        used.add((a, b))
        for forward in (True, False):
            while True:
                end = chain[-1] if forward else chain[0]
                prev = chain[-2] if forward else chain[1]
                nxt = None
                for c in nb.get(end, ()):
                    if c == prev or (end, c) in used or (c, end) in used:
                        continue
                    if d(end, c) == dirn:
                        # continue straight (same direction, beyond end)
                        v1 = (res.nodes[end][0] - res.nodes[prev][0],
                              res.nodes[end][1] - res.nodes[prev][1])
                        v2 = (res.nodes[c][0] - res.nodes[end][0],
                              res.nodes[c][1] - res.nodes[end][1])
                        if v1[0] * v2[0] + v1[1] * v2[1] > 0:
                            nxt = c
                            break
                if nxt is None:
                    break
                used.add((end, nxt))
                if forward:
                    chain.append(nxt)
                else:
                    chain.insert(0, nxt)
        runs.append(dict(pts=chain, dir=dirn))
    joints = {}
    for ri, r in enumerate(runs):
        for k, key in enumerate(r["pts"]):
            where = "end" if k in (0, len(r["pts"]) - 1) else "mid"
            joints.setdefault(key, []).append((ri, where))
    joints = dict((k, v) for k, v in joints.items() if len(v) >= 2)
    return runs, joints
