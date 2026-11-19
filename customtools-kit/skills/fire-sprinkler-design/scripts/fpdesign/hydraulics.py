"""Hydraulic calculation (NFPA 13 Ch. 28 method).

* Hazen-Williams friction: p = 4.52 Q^1.85 / (C^1.85 d^4.87) psi/ft
* Sprinkler discharge: Q = K sqrt(P); P >= max(7 psi, (density*area/K)^2)
* Elevation: 0.433 psi/ft

Two solvers:
  TreeCalc  — classic "most remote sprinkler backwards" calc with K-factor
              balancing at junctions. O(n), used inside the optimiser.
  solve_exact — Newton/global-gradient solution of the full nonlinear network
              (works for trees, loops and grids). Used to verify the final
              design and to produce the node/pipe tables; it raises the inlet
              pressure until every flowing sprinkler meets its minimum.
"""
import math

import numpy as np

from . import data

PSI_FT = data.PSI_PER_FT_WATER


class Hydraulics:
    def __init__(self, net, system, sizes=None):
        self.net = net
        self.c = system["c"]
        self.ids = system["ids"]
        self.sizes = sizes or sorted(self.ids)
        n = net.n
        self.children = [[] for _ in range(n)]
        for i, p in enumerate(net.parent):
            if p >= 0:
                self.children[p].append(i)
        self.depth = [0] * n
        for i in range(n):  # parents are always created before children
            if net.parent[i] >= 0:
                self.depth[i] = self.depth[net.parent[i]] + 1
        self.root = 0
        # resistance per edge per size: psi per gpm^1.85
        self.eqlen = [[0.0] * len(self.sizes) for _ in range(n)]
        self.R = [[0.0] * len(self.sizes) for _ in range(n)]
        for i in range(n):
            if net.parent[i] < 0:
                continue
            for s, nom in enumerate(self.sizes):
                d = self.ids[nom]
                le = sum(data.equivalent_length_ft(f, nom, d, self.c) for f in net.fittings[i])
                self.eqlen[i][s] = le
                self.R[i][s] = 4.52 * (net.length[i] + le) / (self.c ** 1.85 * d ** 4.87)
        self.dz = [0.0] * n
        for i in range(n):
            p = net.parent[i]
            if p >= 0:
                self.dz[i] = PSI_FT * (net.z[i] - net.z[p])
        self.K = [h["k"] if h else 0.0 for h in net.head]
        self.pmin = [h["pmin"] if h else 0.0 for h in net.head]

    # ------------------------------------------------------------ areas
    def prepare_area(self, flowing):
        flowing = set(flowing)
        active = set()
        for f in flowing:
            v = f
            while v >= 0 and v not in active:
                active.add(v)
                v = self.net.parent[v]
        order = sorted(active, key=lambda v: -self.depth[v])
        kids = {v: [c for c in self.children[v] if c in active] for v in order}
        return dict(flowing=flowing, order=order, kids=kids)

    # ------------------------------------------------------------ tree calc
    def tree_calc(self, area, sidx):
        """Return (P_root, Q_root, critical_edges, Q, P). P/Q are per-node values
        at the governing condition (before downward scaling)."""
        Q, P, gov = {}, {}, {}
        R, dz, K, pmin = self.R, self.dz, self.K, self.pmin
        flowing = area["flowing"]
        for v in area["order"]:
            ents = []
            if v in flowing:
                p0 = pmin[v]
                ents.append((K[v] * math.sqrt(p0), p0, -1))
            for c in area["kids"][v]:
                q = Q[c]
                p = P[c] + R[c][sidx[c]] * q ** 1.85 + dz[c]
                ents.append((q, max(p, 1e-6), c))
            pm = max(e[1] for e in ents)
            qs = 0.0
            g = -1
            for q, p, c in ents:
                if p >= pm:
                    g = c
                    qs += q
                else:
                    qs += q * math.sqrt(pm / p)
            Q[v], P[v], gov[v] = qs, pm, g
        crit = []
        v = self.root
        while gov.get(v, -1) >= 0:
            v = gov[v]
            crit.append(v)
        return P[self.root], Q[self.root], crit, Q, P

    def edge_flows(self, area, sidx, Q, P):
        """Top-down pass: actual flow in each active edge at the governing inlet pressure."""
        flows = {}
        actualP = {self.root: P[self.root]}
        for v in reversed(area["order"]):  # parents first
            pv = actualP[v]
            for c in area["kids"][v]:
                p_need = max(P[c] + self.R[c][sidx[c]] * Q[c] ** 1.85 + self.dz[c], 1e-6)
                f = math.sqrt(max(pv, 1e-6) / p_need)
                flows[c] = Q[c] * f
                actualP[c] = P[c] * f * f
        return flows

    # ------------------------------------------------------------ exact solver
    def solve_exact(self, area, sidx, p_root, max_iter=60):
        net = self.net
        nodes = [v for v in area["order"] if v != self.root]
        idx = {v: i for i, v in enumerate(nodes)}
        links = []  # (from, to, r, n, fixed_from_head, fixed_to_head)
        H0 = p_root + PSI_FT * net.z[self.root]
        for v in nodes:
            p = net.parent[v]
            links.append((p, v, self.R[v][sidx[v]], 1.85))
        for f in sorted(area["flowing"]):
            links.append((f, None, 1.0 / self.K[f] ** 2, 2.0))
        m, nn = len(links), len(nodes)
        A = np.zeros((m, nn))
        b0 = np.zeros(m)   # fixed-head contribution: F1 = r|Q|^{n-1}Q + A H + b0
        r = np.array([l[2] for l in links])
        ex = np.array([l[3] for l in links])
        for j, (a, bnode, _, _) in enumerate(links):
            if a == self.root:
                b0[j] -= H0
            else:
                A[j, idx[a]] = -1.0
            if bnode is None:
                b0[j] += PSI_FT * net.z[a]   # emitter discharges to atmosphere at its elevation
            else:
                A[j, idx[bnode]] = 1.0
        Qv = np.full(m, 10.0)
        H = np.full(nn, H0)
        for _ in range(max_iter):
            aq = np.maximum(np.abs(Qv), 1e-4)
            F1 = r * aq ** (ex - 1) * Qv + A @ H + b0
            F2 = A.T @ Qv
            if np.abs(F1).max() < 1e-7 and np.abs(F2).max() < 1e-7:
                break
            D = ex * r * aq ** (ex - 1)
            Dinv = 1.0 / D
            M = A.T @ (Dinv[:, None] * A)
            rhs = F2 - A.T @ (Dinv * F1)
            dH = np.linalg.solve(M, rhs)
            dQ = Dinv * (-F1 - A @ dH)
            Qv += dQ
            H += dH
        press = {self.root: p_root}
        for v, i in idx.items():
            press[v] = H[i] - PSI_FT * net.z[v]
        flow = {v: float(Qv[j]) for j, v in enumerate(nodes)}
        head_q = {f: float(Qv[len(nodes) + j]) for j, f in enumerate(sorted(area["flowing"]))}
        return press, flow, head_q

    def verify(self, area, sidx, p_start):
        """Exact solution with the inlet pressure raised until every flowing
        sprinkler delivers at least K*sqrt(pmin)."""
        p_root = p_start
        for _ in range(25):
            press, flow, head_q = self.solve_exact(area, sidx, p_root)
            ratio = min(head_q[f] / (self.K[f] * math.sqrt(self.pmin[f])) for f in area["flowing"])
            if ratio >= 1 - 1e-5:
                break
            p_root *= (1.0 / ratio) ** 2 * 1.0005
        total = sum(head_q.values())
        return dict(p_root=p_root, q_root=total, press=press, flow=flow, head_q=head_q)
