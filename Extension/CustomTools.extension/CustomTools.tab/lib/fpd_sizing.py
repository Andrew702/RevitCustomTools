# -*- coding: utf-8 -*-
"""Least-cost pipe sizing under NFPA 13 hydraulic constraints.

Ported from the fire-sprinkler-design skill (scripts/fpdesign/sizing.py).

Variables:   nominal size of every pipe edge (discrete list).
Objective:   installed cost = sum((length + fittings x fit_ft) x unit_cost).
Constraints: for EVERY candidate design area, required inlet pressure
             <= budget B; area flow <= max_ratio x its nominal flow; sizes
             never decrease toward the inlet (telescoping); minimum size
             per role; optional velocity limit.
Algorithm:   1. greedy marginal analysis on the governing area's critical
             path; 2. downsizing local search; 3. genetic algorithm seeded
             with (2), then downsizing again. The cheapest feasible wins.
"""
from __future__ import division, print_function

import math
import random
import time

import fpd_data as data


class SizingProblem(object):
    def __init__(self, hy, areas, budget, min_size, unit_cost, fit_ft,
                 vmax=None, max_ratio=None, fixed=None):
        """min_size: {role: nominal in}; unit_cost: {nominal in: cost/ft};
        vmax: ft/s or None; max_ratio: over-discharge limit or None;
        fixed: {node: size index} of edges that keep their size (existing
        pipes): never resized, never forced up by telescoping."""
        self.fixed = dict(fixed or {})
        self.hy = hy
        self.net = hy.net
        self.areas = areas
        self.prepared = [hy.prepare_area(a["flowing"]) for a in areas]
        self.budget = budget
        self.vmax = vmax
        self.max_ratio = max_ratio
        self.qnom = [sum(hy.K[f] * math.sqrt(hy.pmin[f]) for f in pa["flowing"])
                     for pa in self.prepared]
        sizes = hy.sizes
        self.ns = len(sizes)
        n = self.net.n
        self.edges = [i for i in range(n) if self.net.parent[i] >= 0]
        self.min_idx = [0] * n
        for i in self.edges:
            want = float(min_size.get(self.net.role[i], sizes[0]))
            idx = self.ns - 1
            for k, s in enumerate(sizes):
                if s >= want - 1e-9:
                    idx = k
                    break
            self.min_idx[i] = idx
        self.ub = [self.ns - 1] * n
        for e, k in self.fixed.items():
            self.min_idx[e] = k
            self.ub[e] = k
        # lower bound with telescoping: lb[e] >= lb[children]
        self.lb = [0] * n
        for v in sorted(range(n), key=lambda v: -hy.depth[v]):
            lbv = self.min_idx[v]
            for c in hy.children[v]:
                lbv = max(lbv, self.lb[c])
            self.lb[v] = self.fixed[v] if v in self.fixed else lbv

        def ucost(nom):
            if nom in unit_cost:
                return unit_cost[nom]
            k = min(unit_cost, key=lambda s: abs(s - nom))
            return unit_cost[k] * (nom / k) ** 1.2
        self.cost = [[0.0] * self.ns for _ in range(n)]
        for i in self.edges:
            if self.net.role[i] == "head" or i in self.fixed:
                continue            # head nipples and kept pipes: no cost
            nf = len(self.net.fittings[i])
            for k, nom in enumerate(sizes):
                self.cost[i][k] = (self.net.length[i] + nf * fit_ft) * ucost(nom)
        self.free = [e for e in self.edges
                     if e not in self.fixed and self.net.role[e] != "head"]
        self.area_of_edge = [[] for _ in range(n)]
        for ai, pa in enumerate(self.prepared):
            for v in pa["order"]:
                if v != hy.root:
                    self.area_of_edge[v].append(ai)
        self.evals = 0
        self.penalty = 1.0

    # ---------------------------------------------------------------- helpers
    def total_cost(self, s):
        c = self.cost
        return sum(c[e][s[e]] for e in self.edges)

    def area_pressure(self, ai, s):
        self.evals += 1
        return self.hy.tree_calc(self.prepared[ai], s)

    def violation(self, ai, P, Q):
        """Normalised constraint value: <= 1 is feasible."""
        v = P / self.budget
        if self.max_ratio:
            v = max(v, Q / (self.max_ratio * self.qnom[ai]))
        return v

    def area_violation(self, ai, s):
        P, Q, c, _, _ = self.area_pressure(ai, s)
        return self.violation(ai, P, Q), P, c

    def evaluate(self, s):
        """(worst violation, worst area, its critical path, per-area)."""
        worst, wa, crit = -1.0, -1, []
        vs = []
        for ai in range(len(self.prepared)):
            v, P, c = self.area_violation(ai, s)
            vs.append(v)
            if v > worst:
                worst, wa, crit = v, ai, c
        return worst, wa, crit, vs

    def velocity_violations(self, s, areas=None):
        if not self.vmax:
            return []
        bad = {}
        ids = self.hy.ids
        for ai in (areas if areas is not None else range(len(self.prepared))):
            pa = self.prepared[ai]
            P, Q, _, Qn, Pn = self.hy.tree_calc(pa, s)
            fl = self.hy.edge_flows(pa, s, Qn, Pn)
            for e, q in fl.items():
                if self.net.role[e] == "head" or e in self.fixed:
                    continue
                v = data.velocity_fps(q, ids[self.hy.sizes[s[e]]])
                if v > self.vmax + 1e-9:
                    bad[e] = max(bad.get(e, 0), v)
        return sorted(bad, key=lambda e: -bad[e])

    def raise_ancestors(self, s, e):
        """Keep telescoping after s[e] went up. Returns the edges changed.
        A fixed (existing) pipe is never raised."""
        changed = []
        v = self.net.parent[e]
        child = e
        while v >= 0 and v != self.hy.root:
            if s[v] < s[child] and v not in self.fixed:
                s[v] = s[child]
                changed.append(v)
                child = v
                v = self.net.parent[v]
            else:
                break
        return changed

    def clamp_descendants(self, s, e):
        stack = [e]
        while stack:
            v = stack.pop()
            for c in self.hy.children[v]:
                if s[c] > s[v]:
                    s[c] = max(s[v], self.lb[c])
                    stack.append(c)

    def feasible(self, s):
        worst = self.evaluate(s)[0]
        return worst <= 1 + 1e-9 and not self.velocity_violations(s)

    def tied_bundles(self, ai, s, tol=0.03):
        """Edges grouped by tree depth over every path that is within `tol`
        of the governing pressure at its junction (only groups of 2+)."""
        pa = self.prepared[ai]
        hy = self.hy
        P, Q, crit, Qn, Pn = hy.tree_calc(pa, s)
        R, dz = hy.R, hy.dz
        near = []
        stack = [hy.root]
        while stack:
            v = stack.pop()
            ents = []
            for c in pa["kids"][v]:
                ents.append((Pn[c] + R[c][s[c]] * Qn[c] ** 1.85 + dz[c], c))
            if not ents:
                continue
            pm = max(p for p, c in ents)
            for p, c in ents:
                if p >= pm * (1.0 - tol):
                    if self.net.role[c] != "head" and c not in self.fixed:
                        near.append(c)
                    stack.append(c)
        by_depth = {}
        for e in near:
            by_depth.setdefault(hy.depth[e], []).append(e)
        return [g for d, g in sorted(by_depth.items()) if len(g) > 1]

    # ---------------------------------------------------------------- stage 1
    def greedy(self, trace, deadline=None):
        s = list(self.lb)
        steps = 0
        while True:
            worst, wa, crit, _ = self.evaluate(s)
            if worst <= 1 + 1e-9:
                vv = self.velocity_violations(s)
                if not vv:
                    break
                e = vv[0]
                if s[e] + 1 > self.ub[e]:
                    trace.append(u"velocity limit cannot be met with the largest size")
                    break
                s[e] += 1
                self.raise_ancestors(s, e)
                continue
            best = None
            # single pipes on the critical path, then "bundles": the pipes at
            # the same depth of every branch that ties for the governing
            # pressure (parallel branch lines off a kept main). Upsizing one
            # of two tied lines alone never lowers the maximum.
            moves = [[e] for e in crit if self.net.role[e] != "head"]
            for group in self.tied_bundles(wa, s):
                moves.append(group)
            for move in moves:
                move = [e for e in move if s[e] + 1 <= self.ub[e]]
                if not move:
                    continue
                s2 = list(s)
                changed = []
                for e in move:
                    if s2[e] == s[e]:
                        s2[e] += 1
                        changed.append(e)
                    changed.extend(self.raise_ancestors(s2, e))
                dP = worst - self.area_violation(wa, s2)[0]
                if dP <= 1e-9:
                    continue
                dc = sum(self.cost[x][s2[x]] - self.cost[x][s[x]] for x in set(changed))
                score = dP / max(dc, 1e-6)
                if best is None or score > best[0]:
                    best = (score, s2)
            if best is None:
                trace.append(u"greedy: the budget can't be met (best normalised "
                             u"violation {:.3f}, i.e. {:.2f} bar needed at best)"
                             .format(worst, data.bar(worst * self.budget)))
                return s, False, worst
            s = best[1]
            steps += 1
            if steps > 20000 or (deadline is not None and time.time() > deadline):
                trace.append(u"greedy: stopped after {} steps (time limit)".format(steps))
                worst = self.evaluate(s)[0]
                return s, worst <= 1 + 1e-9, worst
        trace.append(u"greedy: {} upsizing steps, cost {:,.0f}".format(
            steps, self.total_cost(s)))
        return s, True, self.evaluate(s)[0]

    # ---------------------------------------------------------------- stage 2
    def downsize(self, s, trace=None, label=u"downsize", deadline=None):
        s = list(s)
        changed_total = 0
        improved = True
        while improved:
            improved = False
            order = sorted(self.edges, key=lambda e: -(self.cost[e][s[e]]
                                                       - self.cost[e][max(s[e] - 1, 0)]))
            for e in order:
                if deadline is not None and time.time() > deadline:
                    improved = False
                    break
                if s[e] <= self.lb[e]:
                    continue
                if any(s[c] > s[e] - 1 for c in self.hy.children[e]):
                    continue
                s[e] -= 1
                ok = True
                for ai in self.area_of_edge[e]:
                    if self.area_violation(ai, s)[0] > 1 + 1e-9:
                        ok = False
                        break
                if ok and self.vmax and self.velocity_violations(s, self.area_of_edge[e]):
                    ok = False
                if ok:
                    improved = True
                    changed_total += 1
                else:
                    s[e] += 1
        if trace is not None:
            trace.append(u"{}: {} pipes reduced, cost {:,.0f}".format(
                label, changed_total, self.total_cost(s)))
        return s

    # ---------------------------------------------------------------- stage 3
    def fitness(self, s):
        worst = self.evaluate(s)[0]
        c = self.total_cost(s)
        excess = max(0.0, worst - 1.0) * self.budget
        pen = excess * self.penalty
        if self.vmax and excess == 0 and self.velocity_violations(s):
            pen += self.penalty
        return c + pen, excess == 0

    def genetic(self, seed_s, seconds, pop_size, rng, trace):
        if seconds <= 0 or len(self.edges) < 2:
            return seed_s
        self.penalty = self.total_cost(list(self.ub)) + 1.0
        edges = self.free
        if not edges:
            return seed_s

        def mutate(s):
            s = list(s)
            for _ in range(rng.randint(1, 4)):
                e = rng.choice(edges)
                if rng.random() < 0.5 and s[e] + 1 <= self.ub[e]:
                    s[e] += 1
                    self.raise_ancestors(s, e)
                elif s[e] > self.lb[e]:
                    s[e] -= 1
                    self.clamp_descendants(s, e)
            return s

        def crossover(a, b):
            child = list(a)
            e = rng.choice(edges)
            stack = [e]
            while stack:
                v = stack.pop()
                child[v] = b[v]
                stack.extend(self.hy.children[v])
            self.raise_ancestors(child, e)
            return child

        pop = [list(seed_s)] + [mutate(seed_s) for _ in range(pop_size - 1)]
        scored = [(self.fitness(s), s) for s in pop]
        t0 = time.time()
        gens = 0
        while time.time() - t0 < seconds:
            gens += 1
            scored.sort(key=lambda t: t[0][0])
            elite = scored[:max(2, pop_size // 6)]
            new = [s for _, s in elite]
            while len(new) < pop_size:
                def pick():
                    cand = rng.sample(scored, min(3, len(scored)))
                    return min(cand, key=lambda t: t[0][0])[1]
                child = crossover(pick(), pick()) if rng.random() < 0.7 else list(pick())
                if rng.random() < 0.8:
                    child = mutate(child)
                new.append(child)
            scored = list(elite) + [(self.fitness(s), s) for s in new[len(elite):]]
        scored.sort(key=lambda t: t[0][0])
        best = seed_s
        for (f, ok), s in scored:
            if ok:
                best = s
                break
        trace.append(u"genetic: {} generations x {}, best feasible cost {:,.0f}".format(
            gens, pop_size, self.total_cost(best)))
        return best


def optimise(problem, ga_seconds, trace, pop_size=24, seed=7, time_limit=60.0):
    """Returns (sizes per node, feasible, worst normalised violation)."""
    rng = random.Random(seed)
    deadline = time.time() + time_limit
    s_g, ok, worst = problem.greedy(trace, deadline)
    if not ok:
        return s_g, False, worst
    s_d = problem.downsize(s_g, trace, u"downsize (after greedy)", deadline)
    s_ga = problem.genetic(s_d, ga_seconds, pop_size, rng, trace)
    if s_ga is not s_d:
        s_ga = problem.downsize(s_ga, trace, u"downsize (after GA)", deadline)
    best = min((s_d, s_ga), key=problem.total_cost)
    if not problem.feasible(best):
        best = s_d
    trace.append(u"selected: cost {:,.0f}".format(problem.total_cost(best)))
    return best, True, problem.evaluate(best)[0]
