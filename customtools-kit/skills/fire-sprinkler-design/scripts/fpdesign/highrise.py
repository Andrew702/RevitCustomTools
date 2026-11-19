"""Building-level hydraulics for high-rise combined sprinkler/standpipe systems.

* Demand at pump discharge for each floor: floor-inlet requirement + floor
  control assembly loss + elevation + riser friction (Hazen-Williams).
* Standpipe demand (NFPA 14, Class I, fully sprinklered): 500 gpm for the first
  standpipe + 250 gpm per additional, max 1000 gpm, 100 psi residual at the
  topmost 2-1/2 in outlet. In a fully sprinklered building the sprinkler demand
  is not added to the standpipe demand — both are checked as separate points.
* Fire pump (NFPA 20): curve modelled through churn (<=140 % rated, default
  120 %), rated point and 150 % flow at 65 % pressure. Smallest-hp standard
  rating that envelops every demand point (+ safety margin) is selected.
* Pressure zones: floors are grouped bottom-up so that the static (churn)
  pressure anywhere in a zone stays <= system_max_psi (NFPA 14: 350 psi).
  Upper-zone pumps are placed at the zone's lowest floor (series pump or
  break tank — confirm the arrangement with the AHJ).
* PRVs: floor control assemblies where static pressure exceeds the sprinkler
  component rating (175 psi default) and hose valves where static > 175 psi.
"""
import math

from . import data

PSI_FT = data.PSI_PER_FT_WATER
MOTOR_HP = [5, 7.5, 10, 15, 20, 25, 30, 40, 50, 60, 75, 100, 125, 150, 200, 250, 300,
            350, 400, 450, 500, 600, 700, 800]


def supply_pressure(supply, q):
    """Pressure available at pump suction (or at the system, for 'curve' supplies)."""
    if supply["type"] == "curve":
        st, res, qt = supply["static_psi"], supply["residual_psi"], supply["test_flow_gpm"]
        return st - (st - res) * (q / qt) ** 1.85
    if supply.get("suction_residual_psi") is not None and supply.get("suction_test_flow_gpm"):
        st = supply["suction_static_psi"]
        res, qt = supply["suction_residual_psi"], supply["suction_test_flow_gpm"]
        return st - (st - res) * (q / qt) ** 1.85
    return supply.get("suction_static_psi", 0.0)


def riser_loss(q, length_ft, size_in, system):
    ids = system["ids"]
    d = ids.get(size_in) or data.SCH40_ID.get(size_in) or size_in
    return data.friction_psi_per_ft(q, d, system["c"]) * length_ft


def pump_shape(x, churn):
    b = (0.5 * churn - 0.85) / 0.75
    a = 1.0 - churn - b
    return churn + a * x + b * x * x


def select_pump(points, supply, margin, require_rated_ge_demand=True):
    """points: list of (Q gpm, P_required at pump discharge psi)."""
    churn = supply.get("churn_ratio", 1.2)
    eff = supply.get("pump_efficiency", 0.65)
    qmax = max(q for q, _ in points)
    best = None
    for qr in data.STANDARD_PUMP_FLOWS:
        if require_rated_ge_demand and qr < qmax:
            continue
        if 1.5 * qr < qmax:
            continue
        pr = 0.0
        for q, p in points:
            net = p + margin - supply_pressure(supply, q)
            pr = max(pr, net / pump_shape(q / qr, churn))
        if pr <= 0:
            return None  # supply alone is adequate
        pr = math.ceil(pr / 5.0) * 5.0
        bhp = qr * pr / (1714.0 * eff)
        hp = next((m for m in MOTOR_HP if m >= bhp), math.ceil(bhp))
        cand = dict(rated_gpm=qr, rated_psi=pr, churn_psi=round(pr * churn, 1),
                    p150_psi=round(0.65 * pr, 1), hp=hp, bhp=round(bhp, 1))
        if best is None or (hp, qr) < (best["hp"], best["rated_gpm"]):
            best = cand
    return best


def floor_points(fl, ftres, z_pump, project):
    """Demand points (Q, P at pump discharge) for one floor."""
    sysd, sup = project.system, project.supply
    z_root = fl.elevation + project.floor_types[fl.type].pipe_height
    L = max(z_root - z_pump, 0) + sup["riser_horizontal_ft"]
    pts = []
    for q, p in ftres["demand_points"]:
        pd = (p + sysd["floor_assembly_loss_psi"] + PSI_FT * (z_root - z_pump)
              + riser_loss(q, L, sup["riser_size_in"], sysd))
        pts.append((q + ftres["hose_gpm"], pd, q))
    return pts


def standpipe_point(top_floor, z_pump, project):
    sp, sup = project.standpipes, project.supply
    if not sp.get("include", True) or sp.get("count", 0) <= 0:
        return None
    q = min(data.STANDPIPE["first_gpm"] + data.STANDPIPE["additional_gpm"] * (sp["count"] - 1),
            data.STANDPIPE["max_total_gpm"])
    z_out = top_floor.elevation + sp["top_outlet_above_floor_ft"]
    L = max(z_out - z_pump, 0)
    p = (data.STANDPIPE["outlet_residual_psi"] + PSI_FT * (z_out - z_pump)
         + riser_loss(data.STANDPIPE["first_gpm"], L, sup["riser_size_in"], project.system)
         + riser_loss(q, sup["riser_horizontal_ft"], sup["riser_size_in"], project.system)
         + sp.get("hose_valve_loss_psi", 0.0))
    return (q, p)


def design_zone(floors, results, project, z_pump):
    pts = []
    gov = None
    for fl in floors:
        for qt, pd, qs in floor_points(fl, results[fl.type], z_pump, project):
            pts.append((qt, pd))
            if gov is None or pd > gov[2]:
                gov = (fl.name, qt, pd)
    spt = standpipe_point(floors[-1], z_pump, project)
    if spt:
        pts.append(spt)
    margin = project.system["safety_margin_psi"]
    pump = select_pump(pts, project.supply, margin)
    return pts, pump, gov, spt


def analyse_building(project, results, zone_limit=None):
    """results: floor type name -> dict(demand_points=[(Q,P)], hose_gpm=...).
    zone_limit: max static (churn) pressure allowed in a zone (<= system_max_psi)."""
    sup, hr = project.supply, project.highrise
    floors = project.floors
    sprinklered = [fl for fl in floors]
    zmax = min(zone_limit or hr["system_max_psi"], hr["system_max_psi"])
    zones = []
    i = 0
    while i < len(sprinklered):
        z_pump = sup["elevation"] if not zones else sprinklered[i].elevation
        best_j = None
        for j in range(i, len(sprinklered)):
            pts, pump, gov, spt = design_zone(sprinklered[i:j + 1], results, project, z_pump)
            s0 = supply_pressure(sup, 0.0)
            churn_dis = s0 + (pump["churn_psi"] if pump else 0.0)
            static_low = churn_dis - PSI_FT * (sprinklered[i].elevation - z_pump)
            if max(churn_dis, static_low) <= zmax:
                best_j = (j, pts, pump, gov, spt, churn_dis)
            else:
                break
        if best_j is None:
            return None  # this zone pressure limit cannot serve the floor
        j, pts, pump, gov, spt, churn_dis = best_j
        zfloors = sprinklered[i:j + 1]
        zones.append(dict(floors=zfloors, pump=pump, points=pts, governing=gov, standpipe=spt,
                          pump_elevation=z_pump, max_static_psi=churn_dis,
                          pump_location="base supply" if not zones else f"at {zfloors[0].name} (series pump / break tank)"))
        i = j + 1

    floor_rows = []
    prv_count = 0
    hp_floors = 0
    for zi, zn in enumerate(zones):
        s0 = supply_pressure(sup, 0.0)
        churn_dis = s0 + (zn["pump"]["churn_psi"] if zn["pump"] else 0.0)
        for fl in zn["floors"]:
            ft = project.floor_types[fl.type]
            z_root = fl.elevation + ft.pipe_height
            static = churn_dis - PSI_FT * (z_root - zn["pump_elevation"])
            static_hose = churn_dis - PSI_FT * (fl.elevation + project.standpipes["top_outlet_above_floor_ft"] - zn["pump_elevation"])
            fca_prv = static > hr["sprinkler_component_rating_psi"]
            hose_prv = static_hose > data.STANDPIPE["outlet_static_prv_psi"]
            prv_count += int(fca_prv) + (project.standpipes["count"] if hose_prv else 0)
            hp_floors += int(static > hr["sprinkler_component_rating_psi"])
            floor_rows.append(dict(floor=fl.name, type=fl.type, elevation_ft=round(fl.elevation, 2), zone=zi + 1,
                                   static_psi=round(static, 1), fca_prv=fca_prv, hose_prv=hose_prv))
    costs = project.costs
    pump_cost = sum(costs["pump_fixed"] + costs["pump_per_hp"] * z["pump"]["hp"] for z in zones if z["pump"])
    return dict(zones=zones, floors=floor_rows, prv_count=prv_count, pump_cost=pump_cost,
                prv_cost=prv_count * costs["prv_each"], zone_limit=zmax, high_pressure_floors=hp_floors,
                hp_cost=hp_floors * costs["high_pressure_premium_per_floor"])
