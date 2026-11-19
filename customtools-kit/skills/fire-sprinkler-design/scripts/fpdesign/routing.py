"""Tree-system routing for one floor (branch frame: branch lines parallel to x).

1. Sprinklers are clustered into rows (branch lines). Sprinklers within
   `arm_over_max_ft` of a line hang from it on arm-overs.
2. Each row is split wherever the straight branch line would pass through a
   no-pipe zone (lift hoistways, user-marked rooms) -> branch-line segments.
3. Feed/cross mains are routed with an obstacle-avoiding rectilinear Steiner
   tree heuristic (Prim-style): starting from the riser, repeatedly connect the
   branch-line segment that is cheapest to reach from the existing pipe tree,
   via Dijkstra on a Hanan-type grid (all branch-line, riser and obstacle
   coordinates). Running mains along branch lines is penalised. Each segment is
   fed at the point that minimises path length (ties -> nearest its centre, i.e.
   centre-fed branch lines, which halves branch-line friction).
"""
import heapq
import statistics
from dataclasses import dataclass, field

import numpy as np

from . import geometry

MIN_LEN = 0.1
ALONG_ROW_PENALTY = 4.0


@dataclass
class Net:
    x: list = field(default_factory=list)
    y: list = field(default_factory=list)
    z: list = field(default_factory=list)
    kind: list = field(default_factory=list)     # riser | cross | branch_node | head
    parent: list = field(default_factory=list)
    length: list = field(default_factory=list)   # edge parent->node, ft
    fittings: list = field(default_factory=list)  # fitting names on that edge
    role: list = field(default_factory=list)     # feed_main | cross_main | branch | armover
    head: list = field(default_factory=list)     # head dict or None
    rows: list = field(default_factory=list)     # [{'y':..,'heads':[node ids sorted by x]}]
    warnings: list = field(default_factory=list)

    def add(self, x, y, z, kind, parent, length, fittings, role, head=None):
        self.x.append(x); self.y.append(y); self.z.append(z); self.kind.append(kind)
        self.parent.append(parent); self.length.append(max(length, MIN_LEN) if parent >= 0 else 0.0)
        self.fittings.append(list(fittings)); self.role.append(role); self.head.append(head)
        return len(self.x) - 1

    @property
    def n(self):
        return len(self.x)


def cluster_rows(heads, arm_tol):
    hs = sorted(heads, key=lambda h: h["y"])
    groups, cur = [], []
    for h in hs:
        if cur and h["y"] - cur[0]["y"] > arm_tol:
            groups.append(cur)
            cur = []
        cur.append(h)
    if cur:
        groups.append(cur)
    out = []
    for r in groups:
        ys = [h["y"] for h in r]
        mode = max(set(round(v, 3) for v in ys), key=lambda v: sum(abs(v - u) < 0.01 for u in ys))
        if sum(abs(mode - u) < 0.01 for u in ys) == 1:
            mode = statistics.median(ys)
        out.append(dict(y=mode, heads=sorted(r, key=lambda h: h["x"])))
    return out


# ------------------------------------------------------------------ obstacles
def _blocked(p, q, obstacles, step=0.5):
    if not obstacles:
        return False
    n = max(2, int(abs(q[0] - p[0]) + abs(q[1] - p[1])) // step + 2)
    t = np.linspace(0.0, 1.0, int(n))[1:-1] if n > 2 else np.array([0.5])
    pts = np.column_stack([p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t])
    for poly in obstacles:
        ins = geometry.points_in_polygon(pts, poly)
        if ins.any() and (geometry.distance_to_boundary(pts[ins], poly) > 0.05).any():
            return True
    return False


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


# ------------------------------------------------------------------ grid routing
def _grid(segs, riser, obstacles):
    xs, ys = {round(riser[0], 4)}, {round(riser[1], 4)}
    for s in segs:
        ys.add(round(s["y"], 4))
        hx = [h["x"] for h in s["heads"]]
        xs.update(round((a + b) / 2, 4) for a, b in zip(hx, hx[1:]))
        xs.update((round(hx[0] - 1.0, 4), round(hx[-1] + 1.0, 4)))
    for poly in obstacles:
        for vx, vy in poly:
            xs.update((round(vx - 0.5, 4), round(vx, 4), round(vx + 0.5, 4)))
            ys.update((round(vy - 0.5, 4), round(vy, 4), round(vy + 0.5, 4)))
    X, Y = sorted(xs), sorted(ys)
    nodes = {}
    pts = np.array([(x, y) for x in X for y in Y])
    inside = np.zeros(len(pts), bool)
    for poly in obstacles:
        ins = geometry.points_in_polygon(pts, poly)
        if ins.any():
            d = geometry.distance_to_boundary(pts[ins], poly)
            idx = np.nonzero(ins)[0][d > 0.05]
            inside[idx] = True
    k = 0
    for i, x in enumerate(X):
        for j, y in enumerate(Y):
            if not inside[k] or (abs(x - riser[0]) < 1e-6 and abs(y - riser[1]) < 1e-6):
                nodes[(i, j)] = (x, y)
            k += 1
    row_spans = [(s["y"], s["heads"][0]["x"], s["heads"][-1]["x"]) for s in segs]
    adj = {n: [] for n in nodes}
    for (i, j), (x, y) in nodes.items():
        for di, dj in ((1, 0), (0, 1)):
            m = (i + di, j + dj)
            if m not in nodes:
                continue
            x2, y2 = nodes[m]
            if _blocked((x, y), (x2, y2), obstacles):
                continue
            w = abs(x2 - x) + abs(y2 - y)
            if dj == 0 and any(abs(y - ry) < 1e-6 and min(x, x2) < hi and max(x, x2) > lo for ry, lo, hi in row_spans):
                w *= ALONG_ROW_PENALTY
            adj[(i, j)].append((m, w))
            adj[m].append(((i, j), w))
    return X, Y, nodes, adj


def _dijkstra(adj, sources):
    dist = {s: 0.0 for s in sources}
    prev = {}
    pq = [(0.0, s) for s in sources]
    heapq.heapify(pq)
    while pq:
        d, u = heapq.heappop(pq)
        if d > dist.get(u, 1e18):
            continue
        for v, w in adj[u]:
            nd = d + w
            if nd < dist.get(v, 1e18) - 1e-9:
                dist[v] = nd
                prev[v] = u
                heapq.heappush(pq, (nd, v))
    return dist, prev


def build_network(heads, riser, pipe_z, arm_tol, obstacles=None):
    obstacles = obstacles or []
    rows = cluster_rows(heads, arm_tol)
    segs = split_rows(rows, obstacles)
    X, Y, nodes, adj = _grid(segs, riser, obstacles)
    net = Net()
    rkey = (X.index(round(riser[0], 4)), Y.index(round(riser[1], 4)))
    root = net.add(riser[0], riser[1], pipe_z, "riser", -1, 0.0, [], "riser")
    gmap = {rkey: root}          # grid node -> net node
    gdir = {rkey: None}          # direction of the pipe arriving at grid node
    tree = {rkey}
    row_nodes = []
    remaining = list(range(len(segs)))

    # target grid nodes for each segment: on its line, between/outside sprinklers
    targets = {}
    for si, s in enumerate(segs):
        hx = [h["x"] for h in s["heads"]]
        c = (hx[0] + hx[-1]) / 2
        jy = Y.index(round(s["y"], 4))
        t = []
        for i, x in enumerate(X):
            if (i, jy) in nodes and hx[0] - 1.01 <= x <= hx[-1] + 1.01 and min(abs(x - v) for v in hx) > 0.3:
                t.append(((i, jy), abs(x - c)))
        targets[si] = t

    while remaining:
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
                net.warnings.append(f"branch line at y={segs[si]['y']:.1f} unreachable without crossing a no-pipe zone — skipped")
            break
        _, si, key = best
        path = [key]
        while path[-1] not in tree:
            path.append(prev[path[-1]])
        path.reverse()                      # tree node -> ... -> target
        start = path[0]
        for k, g in enumerate(path[1:], 1):
            a = path[k - 1]
            ax, ay = nodes[a]
            bx, by = nodes[g]
            d = "x" if abs(by - ay) < 1e-9 else "y"
            fit = []
            if k == 1:
                # leaving the existing tree: tee off a main, or elbow off the riser outlet
                fit = ["elbow90"] if (start == rkey and not any(net.parent[i] == root for i in range(net.n))) else ["tee"]
            elif gdir.get(a) is not None and gdir[a] != d:
                fit = ["elbow90"]
            role = "feed_main" if gmap[a] == root else "cross_main"
            gmap[g] = net.add(bx, by, pipe_z, "cross", gmap[a], abs(bx - ax) + abs(by - ay), fit, role)
            gdir[g] = d
            tree.add(g)
        attach_branch(net, gmap[key], nodes[key][0], segs[si], row_nodes)
        remaining.remove(si)
    net.rows = sorted(row_nodes, key=lambda r: r["y"])
    return net


def attach_branch(net, cnode, xm, seg, row_nodes):
    ids = []
    y_r = seg["y"]
    for side in (1, -1):
        side_heads = [h for h in seg["heads"] if (h["x"] - xm) * side > 0]
        side_heads.sort(key=lambda h: (h["x"] - xm) * side)
        prev, prev_x, first = cnode, xm, True
        groups = []
        for h in side_heads:
            if groups and abs(groups[-1][0] - h["x"]) < 0.05:
                groups[-1][1].append(h)
            else:
                groups.append((h["x"], [h]))
        for gx, hs in groups:
            fit = ["tee"] if first else []
            first = False
            on_line = [h for h in hs if abs(h["y"] - y_r) < 0.01]
            if len(hs) == 1 and on_line:
                h = hs[0]
                node = net.add(h["x"], y_r, h["z"], "head", prev, abs(h["x"] - prev_x), fit, "branch", h)
                ids.append(node)
            else:
                node = net.add(gx, y_r, net.z[cnode], "branch_node", prev, abs(gx - prev_x), fit, "branch")
                for h in hs:
                    a = net.add(h["x"], h["y"], h["z"], "head", node, max(abs(h["y"] - y_r), 0.5),
                                ["tee", "elbow90"], "armover", h)
                    ids.append(a)
            prev, prev_x = node, gx
    row_nodes.append(dict(y=y_r, heads=sorted(ids, key=lambda i: net.x[i])))


def total_length(net):
    return sum(net.length[i] for i in range(net.n) if net.parent[i] >= 0)
