"""Least-cost pipe sizing under NFPA 13 hydraulic constraints.

Decision variables: nominal size of every pipe segment (discrete catalogue).
Objective:          installed cost = sum(length * unit_cost(size)
                                        + fittings * fit_equiv_ft * unit_cost(size))
Constraints:        for EVERY candidate design area, required inlet pressure at
                    the floor control assembly <= pressure budget B
                    (all sprinklers >= max(7 psi, (density*area/K)^2));
                    area flow <= max_overdischarge_ratio x its nominal flow
                    (keeps the system balanced, the pump and the tank small);
                    sizes never decrease toward the riser (telescoping);
                    role minimum sizes; optional velocity limit.

Algorithm (three stages):
  1. Greedy marginal analysis: from the smallest sizes, repeatedly upsize the
     pipe on the critical path of the governing area with the best
     (psi saved / cost added) ratio until all areas are feasible.
  2. Downsizing local search: try to step every pipe down (most cost saved
     first) while all areas stay feasible.
  3. Genetic algorithm seeded with the greedy design: subtree crossover,
     +/-1 size mutation, monotonic repair, elitism, penalty for infeasibility;
     finished with another downsizing pass. The best of (2) and (3) is kept.
"""
import math
import random
import time

from . import data


class SizingProblem:
    def __init__(self, hy, areas, budget, system, costs, vmax=None, max_ratio=None):
        self.hy = hy
        self.net = hy.net
        self.areas = areas
        self.prepared = [hy.prepare_area(a["flowing"]) for a in areas]
        self.budget = budget
        self.vmax = vmax
        self.max_ratio = max_ratio
        self.qnom = [sum(hy.K[f] * math.sqrt(hy.pmin[f]) for f in pa["flowing"]) for pa in self.prepared]
        sizes = hy.sizes
        self.ns = len(sizes)
        n = self.net.n
        self.edges = [i for i in range(n) if self.net.parent[i] >= 0]
        mins = system["min_size"]
        self.min_idx = [0] * n
        for i in self.edges:
            want = float(mins.get(self.net.role[i], sizes[0]))
            self.min_idx[i] = next((k for k, s in enumerate(sizes) if s >= want - 1e-9), self.ns - 1)
        # lower bound respecting telescoping: lb[e] >= lb[children]
        self.lb = [0] * n
        for v in sorted(range(n), key=lambda v: -hy.depth[v]):
            lbv = self.min_idx[v]
            for c in hy.children[v]:
                lbv = max(lbv, self.lb[c])
            self.lb[v] = lbv
        unit = costs["pipe_per_ft"]
        fit_ft = costs["fitting_ft_equivalent"]

        def unit_cost(nom):
            if nom in unit:
                return unit[nom]
            k = min(unit, key=lambda s: abs(s - nom))
            return unit[k] * (nom / k) ** 1.2
        self.cost = [[0.0] * self.ns for _ in range(n)]
        for i in self.edges:
            nf = len(self.net.fittings[i])
            for k, nom in enumerate(sizes):
                self.cost[i][k] = (self.net.length[i] + nf * fit_ft) * unit_cost(nom)
        self.area_of_edge = [[] for _ in range(n)]
        for ai, pa in enumerate(self.prepared):
            for v in pa["order"]:
                if v != hy.root:
                    self.area_of_edge[v].append(ai)
        self.evals = 0

    # ---------------------------------------------------------------- helpers
    def total_cost(self, s):
        return sum(self.cost[e][s[e]] for e in self.edges)

    def area_pressure(self, ai, s):
        self.evals += 1
        return self.hy.tree_calc(self.prepared[ai], s)

    def violation(self, ai, P, Q):
        """Normalised constraint value: <= 1 means feasible."""
        v = P / self.budget
        if self.max_ratio:
            v = max(v, Q / (self.max_ratio * self.qnom[ai]))
        return v

    def area_violation(self, ai, s):
        P, Q, c, _, _ = self.area_pressure(ai, s)
        return self.violation(ai, P, Q), P, c

    def evaluate(self, s):
        """Returns (worst violation, worst area, its critical path, per-area violations)."""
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
                v = data.velocity_fps(q, ids[self.hy.sizes[s[e]]])
                if v > self.vmax + 1e-9:
                    bad[e] = max(bad.get(e, 0), v)
        return sorted(bad, key=lambda e: -bad[e])

    def raise_ancestors(self, s, e):
        v = self.net.parent[e]
        child = e
        while v >= 0 and v != self.hy.root:
            if s[v] < s[child]:
                s[v] = s[child]
                child = v
                v = self.net.parent[v]
            else:
                break

    def clamp_descendants(self, s, e):
        stack = [e]
        while stack:
            v = stack.pop()
            for c in self.hy.children[v]:
                if s[c] > s[v]:
                    s[c] = max(s[v], self.lb[c])
                    stack.append(c)

    def feasible(self, s):
        worst, _, _, _ = self.evaluate(s)
        return worst <= 1 + 1e-9 and not self.velocity_violations(s)

    # ---------------------------------------------------------------- stage 1
    def greedy(self, trace):
        s = list(self.lb)
        steps = 0
        while True:
            worst, wa, crit, _ = self.evaluate(s)
            if worst <= 1 + 1e-9:
                vv = self.velocity_violations(s)
                if not vv:
                    break
                e = vv[0]
                if s[e] + 1 >= self.ns:
                    trace.append("velocity limit cannot be met with largest size")
                    break
                s[e] += 1
                self.raise_ancestors(s, e)
                continue
            base_cost = self.total_cost(s)
            best = None
            for e in crit:
                if s[e] + 1 >= self.ns:
                    continue
                s2 = list(s)
                s2[e] += 1
                self.raise_ancestors(s2, e)
                dP = worst - self.area_violation(wa, s2)[0]
                dc = self.total_cost(s2) - base_cost
                if dP <= 1e-9:
                    continue
                score = dP / max(dc, 1e-6)
                if best is None or score > best[0]:
                    best = (score, s2)
            if best is None:
                trace.append(f"greedy: constraints unreachable at {self.budget:.1f} psi "
                             f"(best normalised violation {worst:.3f})")
                return s, False
            s = best[1]
            steps += 1
            if steps > 20000:
                break
        trace.append(f"greedy: {steps} upsizing steps, cost {self.total_cost(s):,.0f}")
        return s, True

    # ---------------------------------------------------------------- stage 2
    def downsize(self, s, trace=None, label="downsize"):
        s = list(s)
        Ps = self.evaluate(s)[3]
        changed_total = 0
        improved = True
        while improved:
            improved = False
            order = sorted(self.edges, key=lambda e: -(self.cost[e][s[e]] - self.cost[e][max(s[e] - 1, 0)]))
            for e in order:
                if s[e] <= self.lb[e]:
                    continue
                if any(s[c] > s[e] - 1 for c in self.hy.children[e]):
                    continue
                s[e] -= 1
                ok = True
                newP = {}
                for ai in self.area_of_edge[e]:
                    P = self.area_violation(ai, s)[0]
                    if P > 1 + 1e-9:
                        ok = False
                        break
                    newP[ai] = P
                if ok and self.vmax and self.velocity_violations(s, self.area_of_edge[e]):
                    ok = False
                if ok:
                    for ai, P in newP.items():
                        Ps[ai] = P
                    improved = True
                    changed_total += 1
                else:
                    s[e] += 1
        if trace is not None:
            trace.append(f"{label}: {changed_total} pipes reduced, cost {self.total_cost(s):,.0f}")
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
        self.penalty = self.total_cost([self.ns - 1] * self.net.n) + 1.0
        edges = self.edges

        def mutate(s):
            s = list(s)
            for _ in range(rng.randint(1, 4)):
                e = rng.choice(edges)
                if rng.random() < 0.5 and s[e] + 1 < self.ns:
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
            elite = scored[: max(2, pop_size // 6)]
            new = [s for _, s in elite]
            while len(new) < pop_size:
                def pick():
                    cand = rng.sample(scored, 3)
                    return min(cand, key=lambda t: t[0][0])[1]
                child = crossover(pick(), pick()) if rng.random() < 0.7 else list(pick())
                if rng.random() < 0.8:
                    child = mutate(child)
                new.append(child)
            scored = [(f, s) for f, s in elite] + [(self.fitness(s), s) for s in new[len(elite):]]
        scored.sort(key=lambda t: t[0][0])
        best = next((s for (f, ok), s in scored if ok), seed_s)
        trace.append(f"genetic: {gens} generations x {pop_size}, best feasible cost {self.total_cost(best):,.0f}")
        return best


def optimise(problem, opt, trace):
    rng = random.Random(opt.get("seed", 7))
    s_g, ok = problem.greedy(trace)
    if not ok:
        return s_g, False
    s_d = problem.downsize(s_g, trace, "downsize (after greedy)")
    s_ga = problem.genetic(s_d, float(opt.get("ga_seconds", 10)), int(opt.get("ga_population", 30)), rng, trace)
    s_ga = problem.downsize(s_ga, trace, "downsize (after GA)")
    best = min((s_d, s_ga), key=problem.total_cost)
    if not problem.feasible(best):
        best = s_d
    trace.append(f"selected: cost {problem.total_cost(best):,.0f}")
    return best, True
