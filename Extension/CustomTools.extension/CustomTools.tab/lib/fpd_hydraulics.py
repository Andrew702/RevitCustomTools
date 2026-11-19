# -*- coding: utf-8 -*-
"""Hydraulic network and calculation (NFPA 13 Ch. 28 method).

Ported from the fire-sprinkler-design skill (scripts/fpdesign/hydraulics.py
and routing.Net), pure Python 2/3, no numpy, no Revit.

* Hazen-Williams friction: p = 4.52 Q^1.85 / (C^1.85 d^4.87) psi/ft
* Sprinkler discharge: Q = K sqrt(P); P >= max(7 psi, (density x area / K)^2)
* Elevation: 0.433 psi/ft

Two solvers:
  tree_calc    "most remote head backwards" with K-factor balancing at
               junctions. O(n); used inside the optimizer.
  solve_exact  Newton / global-gradient solution of the network. The
               network is a tree, so each Newton step is solved by tree
               elimination in O(n) (no dense matrix).
"""
from __future__ import division, print_function

import math

import fpd_data as data

PSI_FT = data.PSI_PER_FT_WATER
MIN_LEN = 0.0


class Net(object):
    """A tree rooted at node 0 (the inlet). Every other node has the edge
    parent -> node: its length (ft), fittings (names from
    data.EQUIVALENT_LENGTH), role (main | branch | head) and an optional
    `head` dict (k, pmin, hazard, area, S, ...). Parents are added before
    their children."""

    def __init__(self):
        self.x = []
        self.y = []
        self.z = []
        self.parent = []
        self.length = []
        self.fittings = []
        self.role = []
        self.head = []
        self.ref = []          # what the node stands for (e.g. a pipe id)
        self.rows = []         # [{'y': .., 'heads': [node ids sorted by x]}]
        self.warnings = []

    def add(self, x, y, z, parent, length, fittings, role, head=None, ref=None):
        self.x.append(x)
        self.y.append(y)
        self.z.append(z)
        self.parent.append(parent)
        self.length.append(max(length, MIN_LEN) if parent >= 0 else 0.0)
        self.fittings.append(list(fittings))
        self.role.append(role)
        self.head.append(head)
        self.ref.append(ref)
        return len(self.x) - 1

    @property
    def n(self):
        return len(self.x)

    def head_nodes(self):
        return [i for i in range(self.n) if self.head[i] is not None]


class Hydraulics(object):
    def __init__(self, net, c, ids, sizes=None):
        """c: Hazen-Williams C; ids: {nominal in: internal diameter in};
        sizes: the nominal sizes the optimizer may use (sorted)."""
        self.net = net
        self.c = c
        self.ids = ids
        self.sizes = sorted(sizes or ids)
        n = net.n
        self.children = [[] for _ in range(n)]
        for i, p in enumerate(net.parent):
            if p >= 0:
                self.children[p].append(i)
        self.depth = [0] * n
        for i in range(n):
            if net.parent[i] >= 0:
                self.depth[i] = self.depth[net.parent[i]] + 1
        self.root = 0
        ns = len(self.sizes)
        self.eqlen = [[0.0] * ns for _ in range(n)]
        self.R = [[0.0] * ns for _ in range(n)]      # psi / gpm^1.85
        for i in range(n):
            if net.parent[i] < 0:
                continue
            for s, nom in enumerate(self.sizes):
                d = ids[nom]
                le = sum(data.equivalent_length_ft(f, nom, d, c) for f in net.fittings[i])
                self.eqlen[i][s] = le
                L = net.length[i] + le
                self.R[i][s] = 4.52 * L / (c ** 1.85 * d ** 4.87) if L > 0 else 0.0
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
        kids = dict((v, [c for c in self.children[v] if c in active]) for v in order)
        return dict(flowing=flowing, order=order, kids=kids)

    # ------------------------------------------------------------ tree calc
    def tree_calc(self, area, sidx):
        """(P_root, Q_root, critical edges, Q, P) at the governing
        condition. sidx: size index per node (edge parent -> node)."""
        Q, P, gov = {}, {}, {}
        R, dz, K, pmin = self.R, self.dz, self.K, self.pmin
        flowing = area["flowing"]
        kids = area["kids"]
        for v in area["order"]:
            ents = []
            if v in flowing:
                p0 = pmin[v]
                ents.append((K[v] * math.sqrt(p0), p0, -1))
            for c in kids[v]:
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
        """Top-down: flow in each active edge at the governing inlet pressure."""
        flows = {}
        actual = {self.root: P[self.root]}
        for v in reversed(area["order"]):
            pv = actual[v]
            for c in area["kids"][v]:
                need = max(P[c] + self.R[c][sidx[c]] * Q[c] ** 1.85 + self.dz[c], 1e-6)
                f = math.sqrt(max(pv, 1e-6) / need)
                flows[c] = Q[c] * f
                actual[c] = P[c] * f * f
        return flows

    # ------------------------------------------------------------ exact solve
    def solve_exact(self, area, sidx, p_root, max_iter=80):
        """Newton global-gradient solve at inlet pressure p_root.
        Returns (pressure per node, flow per edge, discharge per head)."""
        net = self.net
        root = self.root
        nodes = [v for v in area["order"] if v != root]      # deepest first
        flowing = sorted(area["flowing"])
        H0 = p_root + PSI_FT * net.z[root]
        H = dict((v, H0) for v in nodes)
        H[root] = H0
        Qp = dict((v, 10.0) for v in nodes)                    # edge parent->v
        Qe = dict((f, 10.0) for f in flowing)                  # emitter of f
        r_p = dict((v, self.R[v][sidx[v]]) for v in nodes)
        r_e = dict((f, 1.0 / self.K[f] ** 2) for f in flowing)
        z_atm = dict((f, PSI_FT * net.z[f]) for f in flowing)
        par = net.parent
        for _ in range(max_iter):
            # residuals: F1 = r|Q|^(n-1)Q - (H_from - H_to); F2 = inflow - outflow
            F1p, Dp = {}, {}
            for v in nodes:
                q = Qp[v]
                aq = max(abs(q), 1e-4)
                r = r_p[v]
                F1p[v] = r * aq ** 0.85 * q - (H[par[v]] - H[v])
                Dp[v] = max(1.85 * r * aq ** 0.85, 1e-9)
            F1e, De = {}, {}
            for f in flowing:
                q = Qe[f]
                aq = max(abs(q), 1e-4)
                r = r_e[f]
                F1e[f] = r * aq * q - (H[f] - z_atm[f])
                De[f] = max(2.0 * r * aq, 1e-9)
            F2 = dict((v, Qp[v]) for v in nodes)                # inflow
            for v in nodes:
                p = par[v]
                if p != root:
                    F2[p] -= Qp[v]
            for f in flowing:
                if f != root:
                    F2[f] -= Qe[f]
            err = max([abs(x) for x in F1p.values()] + [abs(x) for x in F1e.values()]
                      + [abs(x) for x in F2.values()] + [0.0])
            if err < 1e-7:
                break
            # M dH = rhs, M = A^T D^-1 A (tree Laplacian + emitter diagonal),
            # rhs = F2 - A^T D^-1 F1. A[j, from] = -1, A[j, to] = +1.
            diag = dict((v, 0.0) for v in nodes)
            off = {}                                            # M[v, parent]
            rhs = dict((v, F2[v]) for v in nodes)
            for v in nodes:
                w = 1.0 / Dp[v]
                p = par[v]
                diag[v] += w
                rhs[v] -= w * F1p[v]            # A[j, v] = +1
                if p != root:
                    diag[p] += w
                    off[v] = -w
                    rhs[p] += w * F1p[v]        # A[j, p] = -1
            for f in flowing:
                if f == root:
                    continue                    # fixed head: not an unknown
                w = 1.0 / De[f]
                diag[f] += w
                rhs[f] += w * F1e[f]            # A[j, f] = -1
            # eliminate leaves first (nodes are deepest first)
            piv = {}
            for v in nodes:
                piv[v] = diag[v]
                p = par[v]
                if p != root:
                    o = off[v]
                    diag[p] -= o * o / piv[v]
                    rhs[p] -= o * rhs[v] / piv[v]
            dH = {root: 0.0}
            for v in reversed(nodes):                           # parents first
                p = par[v]
                val = rhs[v]
                if p != root:
                    val -= off[v] * dH[p]
                dH[v] = val / piv[v]
            # dQ = D^-1 (-F1 - A dH)
            for v in nodes:
                p = par[v]
                adh = dH[v] - (dH[p] if p != root else 0.0)
                Qp[v] += (-F1p[v] - adh) / Dp[v]
            for f in flowing:
                Qe[f] += (-F1e[f] + dH[f]) / De[f]
            for v in nodes:
                H[v] += dH[v]
        press = {root: p_root}
        for v in nodes:
            press[v] = H[v] - PSI_FT * net.z[v]
        return press, dict(Qp), dict(Qe)

    def verify(self, area, sidx, p_start):
        """Exact solution with the inlet pressure raised until every
        flowing head delivers at least K sqrt(pmin)."""
        p_root = max(p_start, 1.0)
        press, flow, head_q = {}, {}, {}
        for _ in range(30):
            press, flow, head_q = self.solve_exact(area, sidx, p_root)
            ratio = min(head_q[f] / (self.K[f] * math.sqrt(self.pmin[f]))
                        for f in area["flowing"])
            if ratio >= 1 - 1e-5:
                break
            p_root *= (1.0 / max(ratio, 0.05)) ** 2 * 1.0005
        return dict(p_root=p_root, q_root=sum(head_q.values()), press=press,
                    flow=flow, head_q=head_q)
