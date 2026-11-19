"""End-to-end design orchestration."""
import copy
import math
import time

from . import areas as areas_mod
from . import data, highrise, hydraulics, layout, routing, sizing
from .model import Room


def _swap(poly):
    return [(y, x) for x, y in poly]


class FloorVariant:
    """Layout + routing + hydraulic model of one floor type in one branch direction."""

    def __init__(self, project, ft, axis):
        self.project, self.ft, self.axis = project, ft, axis
        sysd = project.system
        rooms = ft.rooms
        riser = ft.riser
        if axis == "y":
            rooms = [Room(r.name, _swap(r.polygon), r.hazard, r.ceiling_height, r.construction, r.rules, r.no_pipe)
                     for r in rooms]
            riser = (riser[1], riser[0])
        self.rooms = rooms
        self.heads, self.room_reports = layout.layout_floor(rooms, sysd)
        if not self.heads:
            raise RuntimeError(f"floor type {ft.name}: no sprinklered rooms")
        obstacles = [r.polygon for r in rooms if r.no_pipe]
        self.net = routing.build_network(self.heads, riser, ft.pipe_height, sysd["arm_over_max_ft"], obstacles)
        for w in self.net.warnings:
            project.warnings.append(f"{ft.name}: {w}")
        self.hy = hydraulics.Hydraulics(self.net, sysd)
        self.areas = areas_mod.candidate_areas(self.net, project.hazards)
        self.hose_gpm = max(project.hazards[h["hazard"]]["hose_gpm"] for h in self.heads)
        self.duration = max(project.hazards[h["hazard"]]["duration_min"] for h in self.heads)

    def to_plan(self, x, y):
        return (y, x) if self.axis == "y" else (x, y)

    def size(self, budget, ga_seconds):
        p = self.project
        opt = dict(p.optimization)
        opt["ga_seconds"] = ga_seconds
        prob = sizing.SizingProblem(self.hy, self.areas, budget, p.system, p.costs,
                                    p.system.get("max_velocity_fps"),
                                    p.system.get("max_overdischarge_ratio"))
        trace = []
        t0 = time.time()
        s, ok = sizing.optimise(prob, opt, trace)
        trace.append(f"{prob.evals} hydraulic evaluations in {time.time() - t0:.1f} s")
        res = dict(axis=self.axis, budget=budget, feasible=ok, sidx=s, trace=trace,
                   pipe_cost=prob.total_cost(s), problem=prob,
                   head_cost=len(self.heads) * p.costs["head"], hose_gpm=self.hose_gpm,
                   duration_min=self.duration)
        if not ok:
            return res
        tc = [prob.area_pressure(ai, s) for ai in range(len(self.areas))]
        ps = [t[0] for t in tc]
        qs = [t[1] for t in tc]
        ip = max(range(len(ps)), key=lambda i: ps[i])
        iq = max(range(len(qs)), key=lambda i: qs[i])
        exact = {}
        for ai in {ip, iq}:
            exact[ai] = self.hy.verify(prob.prepared[ai], s, ps[ai])
        res.update(governing_area=ip, max_flow_area=iq, exact=exact,
                   demand_points=[(e["q_root"], e["p_root"]) for e in exact.values()],
                   area_pressures=ps, area_flows=qs,
                   overdischarge=[q / n for q, n in zip(qs, prob.qnom)])
        return res


def _budget_for_curve(project, ft_name, q_est, hose):
    sup, sysd = project.supply, project.system
    ft = project.floor_types[ft_name]
    worst = math.inf
    for fl in project.floors:
        if fl.type != ft_name:
            continue
        z_root = fl.elevation + ft.pipe_height
        L = max(z_root - sup["elevation"], 0) + sup["riser_horizontal_ft"]
        b = (highrise.supply_pressure(sup, q_est + hose) - sysd["safety_margin_psi"]
             - sysd["floor_assembly_loss_psi"] - data.PSI_PER_FT_WATER * (z_root - sup["elevation"])
             - highrise.riser_loss(q_est, L, sup["riser_size_in"], sysd))
        worst = min(worst, b)
    return worst


def run(project, log=print):
    opt = project.optimization
    ga_final = float(opt.get("ga_seconds", 12))
    variants = {}
    for name, ft in project.floor_types.items():
        if not any(fl.type == name for fl in project.floors):
            continue
        axes = ["x", "y"] if ft.branch_axis == "auto" else [ft.branch_axis]
        cands = []
        for ax in axes:
            v = FloorVariant(project, ft, ax)
            ref_budget = sorted(project.highrise["budgets_psi"])[len(project.highrise["budgets_psi"]) // 2]
            r = v.size(ref_budget, 0)
            score = (r["pipe_cost"] + r["head_cost"]) if r["feasible"] else math.inf
            log(f"[{name}] branch lines along {ax}: {len(v.heads)} heads, {len(v.areas)} candidate design areas, "
                f"pipe+head cost {score:,.0f} @ {ref_budget} psi")
            cands.append((score, ax, v))
        cands.sort(key=lambda t: t[0])
        variants[name] = cands[0][2]
        log(f"[{name}] selected branch direction: {cands[0][1]}")

    sweep = []
    if project.supply["type"] == "curve":
        chosen = {}
        pump_needed = False
        for name, v in variants.items():
            q_est = max(project.hazards[h["hazard"]]["density"] * project.hazards[h["hazard"]]["area"] for h in v.heads) * 1.15
            res = None
            for _ in range(3):
                B = _budget_for_curve(project, name, q_est, v.hose_gpm)
                if B < 10:
                    break
                res = v.size(B, 0)
                if not res["feasible"]:
                    break
                q_new = max(q for q, _ in res["demand_points"])
                if abs(q_new - q_est) < 2:
                    break
                q_est = q_new
            if res is None or not res["feasible"]:
                pump_needed = True
                break
            chosen[name] = B
        if pump_needed:
            log("supply curve cannot meet demand at a practical floor pressure -> sizing a fire pump")
            project.warnings.append("Supply curve inadequate without a pump: fire pump sized by the tool.")
        else:
            final = {n: variants[n].size(b, ga_final) for n, b in chosen.items()}
            return _finish(project, variants, final, sweep, log)

    budgets = sorted(project.highrise["budgets_psi"])
    best = None
    for B in budgets:
        results = {}
        ok = True
        for name, v in variants.items():
            r = v.size(B, 0)
            if not r["feasible"]:
                ok = False
                break
            results[name] = r
        if not ok:
            sweep.append(dict(budget=B, feasible=False))
            log(f"budget {B} psi: infeasible for at least one floor type")
            continue
        pipe = sum(results[fl.type]["pipe_cost"] for fl in project.floors)
        heads = sum(results[fl.type]["head_cost"] for fl in project.floors)
        for zl in project.highrise["zone_limits_psi"]:
            bld = highrise.analyse_building(project, results, zl)
            if bld is None:
                sweep.append(dict(budget=B, zone_limit=zl, feasible=False))
                continue
            total = pipe + heads + bld["pump_cost"] + bld["prv_cost"] + bld["hp_cost"]
            hp = sum(z["pump"]["hp"] for z in bld["zones"] if z["pump"])
            sweep.append(dict(budget=B, zone_limit=zl, feasible=True, pipe_cost=pipe, pump_cost=bld["pump_cost"],
                              prv_cost=bld["prv_cost"], hp_cost=bld["hp_cost"], total=total,
                              zones=len(bld["zones"]), pump_hp=hp))
            log(f"budget {B} psi, zone limit {zl} psi: pipe {pipe:,.0f} + pumps {bld['pump_cost']:,.0f} "
                f"({len(bld['zones'])} zone(s), {hp} hp) + PRVs {bld['prv_cost']:,.0f} + HP-rated "
                f"{bld['hp_cost']:,.0f} = {total:,.0f}")
            if best is None or total < best[0]:
                best = (total, B, zl)
    if best is None:
        raise RuntimeError("no pressure budget / zone limit is feasible — check budgets_psi, zone_limits_psi")
    _, B, zl = best
    log(f"optimum: floor-inlet budget {B} psi, zone static limit {zl} psi — running final GA refinement")
    final = {name: v.size(B, ga_final) for name, v in variants.items()}
    return _finish(project, variants, final, sweep, log, zl)


def _finish(project, variants, final, sweep, log, zone_limit=None):
    bld = highrise.analyse_building(project, final, zone_limit)
    if bld is None:
        bld = highrise.analyse_building(project, final)
    for name, r in final.items():
        for line in r["trace"]:
            log(f"[{name}] {line}")
    return dict(project=project, variants=variants, results=final, building=bld, sweep=sweep)
