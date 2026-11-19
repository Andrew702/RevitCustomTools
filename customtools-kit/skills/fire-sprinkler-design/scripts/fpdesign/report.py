"""Deliverables: Markdown report, SVG plans, CSV hydraulic tables, DXF, JSON."""
import csv
import json
import math
import os
from collections import defaultdict

from . import data, geometry

HAZARD_FILL = {"light": "#e8f1ff", "oh1": "#fff3dc", "oh2": "#ffe4cc", "eh1": "#ffd5d5",
               "eh2": "#ffc2c2", "none": "#ececec"}
SIZE_COLOR = {1.0: "#1f77b4", 1.25: "#17becf", 1.5: "#2ca02c", 2.0: "#bcbd22", 2.5: "#ff7f0e",
              3.0: "#d62728", 4.0: "#9467bd", 5.0: "#8c564b", 6.0: "#e377c2", 8.0: "#7f7f7f"}


def fmt_size(s):
    whole = int(s)
    frac = s - whole
    fr = {0.25: "-1/4", 0.5: "-1/2", 0.75: "-3/4"}.get(round(frac, 2), "")
    return f"{whole}{fr}\""


def _plan_scale(project):
    return 1.0 / project.unit_scale()


def _bar(psi):
    return psi / data.PSI_PER_BAR


def _lpm(gpm):
    return gpm / data.GPM_PER_LPM


def write_all(out, outdir):
    os.makedirs(outdir, exist_ok=True)
    project = out["project"]
    files = []
    summary = {}
    for name, v in out["variants"].items():
        res = out["results"][name]
        files.append(write_svg(project, name, v, res, os.path.join(outdir, f"plan_{name}.svg")))
        files.extend(write_csv(project, name, v, res, outdir))
        dxf = write_dxf(project, name, v, res, os.path.join(outdir, f"plan_{name}.dxf"))
        if dxf:
            files.append(dxf)
        summary[name] = floor_summary(project, v, res)
    files.append(write_json(out, summary, os.path.join(outdir, "results.json")))
    files.append(write_markdown(out, summary, os.path.join(outdir, "design_report.md")))
    return files


# ------------------------------------------------------------------ summaries
def pipe_records(project, v, res):
    net, hy = v.net, v.hy
    k = _plan_scale(project)
    recs = []
    for e in range(net.n):
        p = net.parent[e]
        if p < 0:
            continue
        size = hy.sizes[res["sidx"][e]]
        x1, y1 = v.to_plan(net.x[p], net.y[p])
        x2, y2 = v.to_plan(net.x[e], net.y[e])
        recs.append(dict(id=e, from_node=p, to_node=e, role=net.role[e], size_in=size,
                         length_ft=net.length[e], fittings="+".join(net.fittings[e]),
                         eq_length_ft=hy.eqlen[e][res["sidx"][e]],
                         x1=x1 * k, y1=y1 * k, x2=x2 * k, y2=y2 * k))
    return recs


def floor_summary(project, v, res):
    recs = pipe_records(project, v, res)
    bom = defaultdict(float)
    for r in recs:
        bom[r["size_in"]] += r["length_ft"]
    s = dict(heads=len(v.heads), branch_axis=v.axis, rows=len(v.net.rows),
             pipe_length_ft=sum(bom.values()), bom={str(k): round(l, 1) for k, l in sorted(bom.items())},
             pipe_cost=res["pipe_cost"], head_cost=res["head_cost"], budget_psi=res["budget"],
             hose_gpm=v.hose_gpm, duration_min=v.duration, candidate_areas=len(v.areas))
    if res.get("feasible"):
        g = res["exact"][res["governing_area"]]
        a = v.areas[res["governing_area"]]
        s.update(q_sprinkler=g["q_root"], p_inlet=g["p_root"], governing=a)
        mq = res["exact"][res["max_flow_area"]]
        s.update(q_max_area=mq["q_root"], p_max_area=mq["p_root"])
    return s


# ------------------------------------------------------------------ SVG
def write_svg(project, name, v, res, path):
    k = _plan_scale(project)
    polys = [[v.to_plan(x, y) for x, y in r.polygon] for r in v.rooms]
    xs = [p[0] for poly in polys for p in poly]
    ys = [p[1] for poly in polys for p in poly]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    W = 1400.0
    sc = (W - 260) / max(x1 - x0, 1e-6)
    H = (y1 - y0) * sc + 120
    def X(x): return 40 + (x - x0) * sc
    def Y(y): return 80 + (y1 - y) * sc
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W:.0f}" height="{H:.0f}" viewBox="0 0 {W:.0f} {H:.0f}" font-family="Arial, sans-serif">',
           '<rect width="100%" height="100%" fill="#ffffff"/>',
           f'<text x="40" y="32" font-size="20" font-weight="bold">{project.name} — floor type "{name}"</text>',
           f'<text x="40" y="56" font-size="13" fill="#444">{len(v.heads)} sprinklers · branch lines along plan {v.axis.upper()} · '
           f'floor inlet budget {res["budget"]:.0f} psi · units: {project.input_units}</text>']
    for r, poly in zip(v.rooms, polys):
        pts = " ".join(f"{X(x):.1f},{Y(y):.1f}" for x, y in poly)
        out.append(f'<polygon points="{pts}" fill="{HAZARD_FILL.get(r.hazard, "#fff")}" stroke="#555" stroke-width="1"/>')
        cx, cy = geometry.interior_point(poly)
        out.append(f'<text x="{X(cx):.1f}" y="{Y(cy):.1f}" font-size="10" fill="#333" text-anchor="middle">{r.name} ({r.hazard.upper()})</text>')
    net, hy = v.net, v.hy
    s = res["sidx"]
    for e in range(net.n):
        p = net.parent[e]
        if p < 0:
            continue
        size = hy.sizes[s[e]]
        ax, ay = v.to_plan(net.x[p], net.y[p])
        bx, by = v.to_plan(net.x[e], net.y[e])
        out.append(f'<line x1="{X(ax):.1f}" y1="{Y(ay):.1f}" x2="{X(bx):.1f}" y2="{Y(by):.1f}" '
                   f'stroke="{SIZE_COLOR.get(size, "#000")}" stroke-width="{1.2 + size * 1.1:.1f}" stroke-linecap="round"/>')
        pe = net.parent[p]
        if net.role[e] != "armover" and (pe < 0 or s[p] != s[e] or net.role[p] != net.role[e]):
            mx, my = (X(ax) + X(bx)) / 2, (Y(ay) + Y(by)) / 2
            out.append(f'<text x="{mx:.1f}" y="{my - 4:.1f}" font-size="9" fill="#000" text-anchor="middle">{fmt_size(size)}</text>')
    flowing = set()
    if res.get("feasible"):
        flowing = set(v.areas[res["governing_area"]]["flowing"])
    for i in range(net.n):
        if net.head[i] is None:
            continue
        hx, hy_ = v.to_plan(net.x[i], net.y[i])
        if i in flowing:
            out.append(f'<circle cx="{X(hx):.1f}" cy="{Y(hy_):.1f}" r="6" fill="none" stroke="#ff7f0e" stroke-width="2"/>')
        out.append(f'<circle cx="{X(hx):.1f}" cy="{Y(hy_):.1f}" r="3.2" fill="#d62728"/>')
    rx, ry = v.to_plan(net.x[0], net.y[0])
    out.append(f'<rect x="{X(rx) - 6:.1f}" y="{Y(ry) - 6:.1f}" width="12" height="12" fill="#1f3a93"/>')
    out.append(f'<text x="{X(rx) + 9:.1f}" y="{Y(ry) + 4:.1f}" font-size="11" fill="#1f3a93" font-weight="bold">RISER / FCA</text>')
    lx, ly = W - 200, 90
    out.append(f'<text x="{lx}" y="{ly}" font-size="13" font-weight="bold">Pipe sizes</text>')
    used = sorted({hy.sizes[s[e]] for e in range(net.n) if net.parent[e] >= 0})
    for j, size in enumerate(used):
        yy = ly + 20 + j * 18
        out.append(f'<line x1="{lx}" y1="{yy}" x2="{lx + 40}" y2="{yy}" stroke="{SIZE_COLOR.get(size, "#000")}" stroke-width="{1.2 + size * 1.1:.1f}"/>')
        out.append(f'<text x="{lx + 50}" y="{yy + 4}" font-size="12">{fmt_size(size)}</text>')
    yy = ly + 40 + len(used) * 18
    out.append(f'<circle cx="{lx + 6}" cy="{yy}" r="3.2" fill="#d62728"/><text x="{lx + 20}" y="{yy + 4}" font-size="12">Sprinkler</text>')
    out.append(f'<circle cx="{lx + 6}" cy="{yy + 20}" r="6" fill="none" stroke="#ff7f0e" stroke-width="2"/><text x="{lx + 20}" y="{yy + 24}" font-size="12">Governing design area</text>')
    for j, (hz, col) in enumerate(HAZARD_FILL.items()):
        y2 = yy + 48 + j * 18
        out.append(f'<rect x="{lx}" y="{y2 - 9}" width="14" height="12" fill="{col}" stroke="#555"/><text x="{lx + 20}" y="{y2 + 1}" font-size="12">{hz.upper()}</text>')
    out.append("</svg>")
    with open(path, "w") as fh:
        fh.write("\n".join(out))
    return path


# ------------------------------------------------------------------ CSV
def write_csv(project, name, v, res, outdir):
    files = []
    recs = pipe_records(project, v, res)
    flows = {}
    press = {}
    if res.get("feasible"):
        ex = res["exact"][res["governing_area"]]
        flows, press = ex["flow"], ex["press"]
    p1 = os.path.join(outdir, f"pipes_{name}.csv")
    with open(p1, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["pipe", "from", "to", "role", "nominal_in", "internal_dia_in", "length_ft", "fittings",
                    "eq_length_ft", "C", "flow_gpm", "friction_psi_per_ft", "friction_loss_psi", "velocity_fps",
                    f"x1_{project.input_units}", f"y1_{project.input_units}", f"x2_{project.input_units}", f"y2_{project.input_units}"])
        for r in recs:
            q = flows.get(r["id"], 0.0)
            d = project.system["ids"][r["size_in"]]
            pf = data.friction_psi_per_ft(abs(q), d, project.system["c"]) if q else 0.0
            w.writerow([r["id"], r["from_node"], r["to_node"], r["role"], r["size_in"], d, round(r["length_ft"], 2),
                        r["fittings"], round(r["eq_length_ft"], 2), project.system["c"], round(q, 2), round(pf, 4),
                        round(pf * (r["length_ft"] + r["eq_length_ft"]), 3), round(data.velocity_fps(abs(q), d), 2),
                        round(r["x1"], 3), round(r["y1"], 3), round(r["x2"], 3), round(r["y2"], 3)])
    files.append(p1)
    p2 = os.path.join(outdir, f"nodes_{name}.csv")
    k = _plan_scale(project)
    net = v.net
    gov_heads = set(v.areas[res["governing_area"]]["flowing"]) if res.get("feasible") else set()
    head_q = res["exact"][res["governing_area"]]["head_q"] if res.get("feasible") else {}
    with open(p2, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["node", "kind", "room", "hazard", f"x_{project.input_units}", f"y_{project.input_units}",
                    "z_above_floor_ft", "K", "S_ft", "L_ft", "coverage_ft2", "density_gpm_ft2", "required_gpm",
                    "required_psi", "in_design_area", "pressure_psi", "discharge_gpm"])
        for i in range(net.n):
            h = net.head[i]
            x, y = v.to_plan(net.x[i], net.y[i])
            row = [i, net.kind[i], h["room"] if h else "", h["hazard"] if h else "", round(x * k, 3), round(y * k, 3),
                   round(net.z[i], 2)]
            if h:
                row += [h["k"], round(h["S"], 2), round(h["L"], 2), round(h["area"], 1), h["density"],
                        round(h["qmin"], 2), round(h["pmin"], 2)]
            else:
                row += [""] * 7
            row += ["yes" if i in gov_heads else "", round(press[i], 2) if i in press else "",
                    round(head_q[i], 2) if i in head_q else ""]
            w.writerow(row)
    files.append(p2)
    return files


# ------------------------------------------------------------------ DXF
def write_dxf(project, name, v, res, path):
    try:
        import ezdxf
    except ImportError:
        return None
    k = _plan_scale(project)
    doc = ezdxf.new("R2010")
    doc.units = 6 if project.input_units == "m" else 2
    msp = doc.modelspace()
    for lay, col in (("FP-ROOMS", 8), ("FP-SPRK", 1), ("FP-SPRK-DESIGN-AREA", 30), ("FP-TEXT", 7), ("FP-RISER", 5)):
        doc.layers.add(lay, color=col)
    th = 0.12 if project.input_units == "m" else 0.4
    for r in v.rooms:
        pts = [tuple(c * k for c in v.to_plan(x, y)) for x, y in r.polygon]
        msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "FP-ROOMS"})
        cx, cy = geometry.interior_point(pts)
        msp.add_text(f"{r.name} ({r.hazard.upper()})", height=th, dxfattribs={"layer": "FP-TEXT"}).set_placement((cx, cy))
    net, hy = v.net, v.hy
    s = res["sidx"]
    for e in range(net.n):
        p = net.parent[e]
        if p < 0:
            continue
        size = hy.sizes[s[e]]
        lay = f"FP-PIPE-{str(size).replace('.', '_')}"
        if lay not in doc.layers:
            doc.layers.add(lay, color=1 + NOMINAL_INDEX(size))
        a = tuple(c * k for c in v.to_plan(net.x[p], net.y[p]))
        b = tuple(c * k for c in v.to_plan(net.x[e], net.y[e]))
        msp.add_line(a, b, dxfattribs={"layer": lay})
        if net.role[e] != "armover" and (net.parent[p] < 0 or s[p] != s[e] or net.role[p] != net.role[e]):
            msp.add_text(fmt_size(size), height=th * 0.8, dxfattribs={"layer": "FP-TEXT"}).set_placement(
                ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2))
    flowing = set(v.areas[res["governing_area"]]["flowing"]) if res.get("feasible") else set()
    rad = 0.15 if project.input_units == "m" else 0.5
    for i in range(net.n):
        if net.head[i] is None:
            continue
        c = tuple(t * k for t in v.to_plan(net.x[i], net.y[i]))
        msp.add_circle(c, rad, dxfattribs={"layer": "FP-SPRK"})
        if i in flowing:
            msp.add_circle(c, rad * 2, dxfattribs={"layer": "FP-SPRK-DESIGN-AREA"})
    rc = tuple(t * k for t in v.to_plan(net.x[0], net.y[0]))
    msp.add_circle(rc, rad * 2, dxfattribs={"layer": "FP-RISER"})
    msp.add_text("RISER/FCA", height=th, dxfattribs={"layer": "FP-RISER"}).set_placement((rc[0] + rad * 3, rc[1]))
    doc.saveas(path)
    return path


def NOMINAL_INDEX(size):
    return data.NOMINAL_SIZES.index(size) if size in data.NOMINAL_SIZES else 0


# ------------------------------------------------------------------ JSON
def write_json(out, summary, path):
    project = out["project"]
    bld = out["building"]
    js = dict(project=project.name, units_internal="ft, psi, gpm", warnings=project.warnings,
              sweep=out["sweep"], floor_types={}, building=dict(
                  zones=[dict(floors=[f.name for f in z["floors"]], pump=z["pump"], governing=z["governing"],
                              standpipe=z["standpipe"], pump_location=z["pump_location"],
                              max_static_psi=z["max_static_psi"]) for z in bld["zones"]],
                  floors=bld["floors"], prv_count=bld["prv_count"]))
    for name, s in summary.items():
        v = out["variants"][name]
        res = out["results"][name]
        d = {k: val for k, val in s.items() if k != "governing"}
        if "governing" in s:
            g = s["governing"]
            d["governing_area"] = {k: (sorted(val) if isinstance(val, (set, list)) else val) for k, val in g.items()}
        d["rooms"] = v.room_reports
        d["optimization_trace"] = res["trace"]
        d["pipes"] = pipe_records(project, v, res)
        js["floor_types"][name] = d
    with open(path, "w") as fh:
        json.dump(js, fh, indent=1, default=float)
    return path


# ------------------------------------------------------------------ Markdown
def write_markdown(out, summary, path):
    p = out["project"]
    bld = out["building"]
    cur = p.costs["currency"]
    L = []
    L.append(f"# Fire sprinkler design — {p.name}\n")
    L.append("> **Design aid only.** Generated by the `fire-sprinkler-design` skill. Results must be reviewed, "
             "completed (obstructions, ceiling pockets, beams, ducts, stairs, shafts, concealed spaces, seismic "
             "bracing, hangers) and sealed by a licensed fire protection engineer and accepted by the AHJ under "
             "the locally adopted NFPA 13/14/20 editions and amendments.\n")
    L.append("## 1. Design basis\n")
    L.append(f"- Codes: NFPA 13 (2022) density/area method; NFPA 14 (2019) Class I standpipes; NFPA 20 (2022) fire pumps — verify adopted editions.")
    L.append(f"- Pipe: {p.system['material_label']}, Hazen-Williams C = {p.system['c']:.0f}.")
    L.append(f"- Minimum sprinkler pressure {p.system['min_head_pressure_psi']} psi; safety margin {p.system['safety_margin_psi']} psi; "
             f"floor control assembly loss {p.system['floor_assembly_loss_psi']} psi (replace with manufacturer data).")
    L.append(f"- Supply type: `{p.supply['type']}`; combined riser {fmt_size(p.supply['riser_size_in'])}.")
    L.append("- Hazard criteria used:\n")
    L.append("| Hazard | Density (gpm/ft²) | Design area (ft²) | Max area/head (ft²) | Max spacing (ft) | K | Hose (gpm) | Duration (min) |")
    L.append("|---|---|---|---|---|---|---|---|")
    used = sorted({h["hazard"] for v in out["variants"].values() for h in v.heads})
    for hz in used:
        h = p.hazards[hz]
        L.append(f"| {h['label']} | {h['density']} | {h['area']:.0f} | {h['max_area_per_head']:.0f} | {h['max_spacing']:.0f} | {h['k']} | {h['hose_gpm']:.0f} | {h['duration_min']} |")
    if p.warnings:
        L.append("\n**Warnings**\n")
        L.extend(f"- {w}" for w in p.warnings)

    L.append("\n## 2. Summary by floor type\n")
    L.append(f"| Floor type | Floors | Heads | Branch dir. | Pipe (ft) | Pipe cost ({cur}) | Sprinkler demand at floor inlet | Hose (gpm) | Water storage |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    for name, s in summary.items():
        n_fl = sum(1 for fl in p.floors if fl.type == name)
        if "q_sprinkler" in s:
            dem = f"{s['q_sprinkler']:.0f} gpm @ {s['p_inlet']:.1f} psi ({_lpm(s['q_sprinkler']):.0f} L/min @ {_bar(s['p_inlet']):.2f} bar)"
            vol = (s["q_max_area"] + s["hose_gpm"]) * s["duration_min"]
            stor = f"{vol:,.0f} gal ({vol * 3.785 / 1000:.0f} m³) over {s['duration_min']} min"
        else:
            dem, stor = "infeasible", "-"
        L.append(f"| {name} | {n_fl} | {s['heads']} | {s['branch_axis'].upper()} | {s['pipe_length_ft']:,.0f} | {s['pipe_cost']:,.0f} | {dem} | {s['hose_gpm']:.0f} | {stor} |")

    if out["sweep"]:
        L.append("\n## 3. Optimisation — pipe cost vs. pump pressure trade-off\n")
        L.append("Each floor type was re-sized for each floor-inlet pressure budget (greedy + downsizing); the building "
                 "pump/zoning/PRV analysis was repeated for each, and the lowest total installed cost was selected, "
                 "then refined with the genetic algorithm.\n")
        L.append("Pipe cost covers all floors; heads cost the same in every option and are excluded from the "
                 "comparison columns but included in the total.\n")
        L.append(f"| Floor-inlet budget (psi) | Zone static limit (psi) | Pipe ({cur}) | Pumps ({cur}) | PRVs ({cur}) | >175 psi rated ({cur}) | Total ({cur}) | Zones | Pump hp |")
        L.append("|---|---|---|---|---|---|---|---|---|")
        best = min((r for r in out["sweep"] if r.get("feasible")), key=lambda r: r["total"], default=None)
        for r in out["sweep"]:
            if not r.get("feasible"):
                L.append(f"| {r['budget']} | {r.get('zone_limit', '')} | infeasible | | | | | | |")
                continue
            mark = " **← selected**" if r is best else ""
            L.append(f"| {r['budget']}{mark} | {r['zone_limit']} | {r['pipe_cost']:,.0f} | {r['pump_cost']:,.0f} | {r['prv_cost']:,.0f} | "
                     f"{r['hp_cost']:,.0f} | {r['total']:,.0f} | {r['zones']} | {r['pump_hp']} |")

    for name, s in summary.items():
        v = out["variants"][name]
        res = out["results"][name]
        L.append(f"\n## 4. Floor type `{name}`\n")
        L.append(f"Drawing: `plan_{name}.svg` / `plan_{name}.dxf`; tables: `pipes_{name}.csv`, `nodes_{name}.csv`.\n")
        L.append("### 4.1 Sprinkler layout check (NFPA 13 Ch. 10, standard spray)\n")
        L.append("| Room | Hazard | Area (ft²) | Heads | Max S (ft) | Max L (ft) | Max ft²/head | Limits | Status |")
        L.append("|---|---|---|---|---|---|---|---|---|")
        for r in v.room_reports:
            if r["heads"] == 0:
                L.append(f"| {r['room']} | none | | 0 | | | | | {r.get('note', '')} |")
                continue
            st = "OK" if not r["issues"] else "CHECK: " + "; ".join(r["issues"][:3])
            L.append(f"| {r['room']} | {r['hazard'].upper()} | {r['area_ft2']:.0f} | {r['heads']} | {r['max_S']:.2f} | {r['max_L']:.2f} | "
                     f"{r['max_area_per_head']:.1f} | {r['limit_spacing']:.0f} ft / {r['limit_area']:.0f} ft² | {st} |")
        L.append("\n### 4.2 Pipe bill of materials\n")
        L.append("| Size | Length (ft) | Length (m) |")
        L.append("|---|---|---|")
        for size, length in s["bom"].items():
            L.append(f"| {fmt_size(float(size))} | {length:,.1f} | {length / data.FT_PER_M:,.1f} |")
        L.append(f"| **Total** | **{s['pipe_length_ft']:,.1f}** | **{s['pipe_length_ft'] / data.FT_PER_M:,.1f}** |")
        L.append("\n### 4.3 Optimisation trace\n")
        L.extend(f"- {t}" for t in res["trace"])
        if res.get("feasible"):
            a = v.areas[res["governing_area"]]
            ex = res["exact"][res["governing_area"]]
            anchor = v.net.head[a["anchor"]]
            L.append("\n### 4.4 Governing (hydraulically most demanding) design area\n")
            L.append(f"- {len(v.areas)} candidate areas evaluated; governing area anchored in **{anchor['room']}** "
                     f"({p.hazards[a['hazard']]['label']}): {a['density']} gpm/ft² over {a['design_area']:.0f} ft², "
                     f"N = {a['N']} sprinklers, {a['nb']} per branch line (1.2√A rule).")
            L.append(f"- Exact network solution: **{ex['q_root']:.1f} gpm at {ex['p_root']:.1f} psi** at the floor control "
                     f"assembly outlet ({_lpm(ex['q_root']):.0f} L/min @ {_bar(ex['p_root']):.2f} bar); "
                     f"+ hose allowance {v.hose_gpm:.0f} gpm at the source.")
            if res["max_flow_area"] != res["governing_area"]:
                mq = res["exact"][res["max_flow_area"]]
                L.append(f"- Highest-flow area: {mq['q_root']:.1f} gpm at {mq['p_root']:.1f} psi (also checked against the supply).")
            L.append("\n| Node | Room | K | Coverage (ft²) | Required (gpm / psi) | Pressure (psi) | Flow (gpm) |")
            L.append("|---|---|---|---|---|---|---|")
            for f in sorted(a["flowing"], key=lambda i: ex["press"][i]):
                h = v.net.head[f]
                L.append(f"| {f} | {h['room']} | {h['k']} | {h['area']:.1f} | {h['qmin']:.1f} / {h['pmin']:.2f} | "
                         f"{ex['press'][f]:.2f} | {ex['head_q'][f]:.2f} |")

    L.append("\n## 5. Building hydraulics (high-rise)\n")
    for zi, z in enumerate(bld["zones"]):
        fl = z["floors"]
        L.append(f"### Zone {zi + 1}: {fl[0].name} – {fl[-1].name} (pump {z['pump_location']})\n")
        if z["pump"]:
            pm = z["pump"]
            L.append(f"- Fire pump: **{pm['rated_gpm']} gpm @ {pm['rated_psi']:.0f} psi**, churn ≈ {pm['churn_psi']} psi, "
                     f"150 % point {1.5 * pm['rated_gpm']:.0f} gpm @ {pm['p150_psi']} psi, ≈ {pm['hp']} hp motor "
                     f"({_lpm(pm['rated_gpm']):.0f} L/min @ {_bar(pm['rated_psi']):.1f} bar).")
        else:
            L.append("- Supply is adequate without a fire pump.")
        if z["governing"]:
            L.append(f"- Governing sprinkler demand at pump discharge: floor {z['governing'][0]}, "
                     f"{z['governing'][1]:.0f} gpm (incl. hose) @ {z['governing'][2]:.1f} psi.")
        if z["standpipe"]:
            L.append(f"- Standpipe demand (NFPA 14 Class I): {z['standpipe'][0]:.0f} gpm @ {z['standpipe'][1]:.1f} psi at pump discharge "
                     f"(100 psi at top outlet).")
        L.append(f"- Maximum static (churn) pressure at pump discharge: {z['max_static_psi']:.0f} psi "
                 f"(zone limit {bld['zone_limit']:.0f} psi; NFPA 14 system maximum {p.highrise['system_max_psi']:.0f} psi).\n")
    L.append("| Floor | Type | Elevation (ft) | Zone | Static at floor (psi) | FCA PRV | Hose valve PRV |")
    L.append("|---|---|---|---|---|---|---|")
    for r in bld["floors"]:
        L.append(f"| {r['floor']} | {r['type']} | {r['elevation_ft']} | {r['zone']} | {r['static_psi']} | "
                 f"{'yes' if r['fca_prv'] else ''} | {'yes' if r['hose_prv'] else ''} |")
    L.append("\n## 6. Limitations — complete before issue\n")
    for t in [
        "Standard-spray upright/pendent sprinklers only; sidewall, extended coverage, ESFR, CMSA and storage protection are not designed.",
        "Obstructions to discharge (beams, ducts, lights, soffits) and the 3-times rule, deflector distances and ceiling slope are not checked.",
        "Rooms marked `none` (stairs, shafts, lift wells) need manual protection per NFPA 13 Ch. 9.",
        "Design-area shape uses the 1.2√A rule on branch lines; the room design method and quick-response area reduction are not applied.",
        "Pipes are routed in plan without clash detection; coordinate with structure and other MEP services in BIM.",
        "Costs are the unit rates in the input JSON — replace placeholders with local rates for a meaningful optimum.",
        "Floor control assembly, backflow, and valve losses are lumped — replace with manufacturer data.",
    ]:
        L.append(f"- {t}")
    with open(path, "w") as fh:
        fh.write("\n".join(L) + "\n")
    return path
