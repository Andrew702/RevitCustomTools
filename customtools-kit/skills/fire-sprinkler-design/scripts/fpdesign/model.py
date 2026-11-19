"""Project model: loads the building JSON, converts to ft/psi/gpm, applies defaults."""
import copy
import json
import os
from dataclasses import dataclass, field

from . import data, geometry


@dataclass
class Room:
    name: str
    polygon: list            # [(x, y)] in ft
    hazard: str              # light|oh1|oh2|eh1|eh2|none
    ceiling_height: float    # ft above floor
    construction: str = "noncombustible"
    rules: dict = field(default_factory=dict)
    no_pipe: bool = False    # pipes may not cross (lift hoistways etc.)

    @property
    def area(self):
        return geometry.area(self.polygon)


@dataclass
class FloorType:
    name: str
    rooms: list
    riser: tuple             # (x, y) ft — floor control assembly outlet
    branch_axis: str = "auto"
    pipe_height: float = 0.0  # ft above floor where pipes run


@dataclass
class Floor:
    name: str
    type: str
    elevation: float         # ft, finished floor level relative to project datum


@dataclass
class Project:
    name: str
    input_units: str
    hazards: dict
    system: dict
    costs: dict
    supply: dict
    standpipes: dict
    highrise: dict
    optimization: dict
    floor_types: dict
    floors: list
    warnings: list = field(default_factory=list)
    source_path: str = ""

    def unit_scale(self):
        return data.FT_PER_M if self.input_units == "m" else 1.0


NO_PIPE_KEYWORDS = ("lift", "elevator", "hoist")

DEFAULT_SYSTEM = {
    "material": "steel_mixed",
    "c_factor": None,              # None -> material default
    "min_size": {"branch": 1.0, "armover": 1.0, "cross_main": 2.0, "feed_main": 2.0},
    "max_velocity_fps": None,      # optional design limit (not an NFPA 13 requirement)
    "max_overdischarge_ratio": 1.5,  # area flow / nominal flow; None disables (balance limit)
    "arm_over_max_ft": 2.0,        # heads within this offset of a branch line hang on arm-overs
    "floor_assembly_loss_psi": 5.0,  # floor control valve + flow switch + check (use mfr data)
    "safety_margin_psi": 5.0,      # margin between demand and supply curve
    "min_head_pressure_psi": data.MIN_HEAD_PRESSURE_PSI,
    "k_factor": None,              # None -> per-hazard default
}

DEFAULT_COSTS = {
    "currency": "USD",
    "pipe_per_ft": data.DEFAULT_PIPE_COST_PER_FT,
    "fitting_ft_equivalent": data.DEFAULT_FITTING_COST_FT_EQUIV,
    "head": data.DEFAULT_HEAD_COST,
    "pump_per_hp": 1200.0,         # fire pump set incl. controller, per rated hp
    "pump_fixed": 25000.0,         # per pump (jockey, room, testing) — placeholder
    "prv_each": 900.0,             # pressure reducing valve at floor/hose outlet
    "high_pressure_premium_per_floor": 2500.0,  # riser valves/fittings rated > 175 psi
}

DEFAULT_SUPPLY = {
    # "pump" : tank or other source + fire pump sized by this tool
    # "curve": existing supply described by a flow test (no pump unless needed)
    "type": "pump",
    "elevation": None,             # pump / supply reference elevation (input units)
    "suction_static_psi": 0.0,     # positive suction pressure at pump (tank head)
    "suction_residual_psi": None,  # for city-fed pumps: residual at test flow
    "suction_test_flow_gpm": None,
    "static_psi": None, "residual_psi": None, "test_flow_gpm": None,
    "riser_size_in": 6.0,          # combined sprinkler/standpipe riser
    "riser_horizontal_ft": 60.0,   # pump -> riser base horizontal run
    "churn_ratio": 1.20,           # churn pressure / rated pressure (NFPA 20 limit 1.40)
    "pump_efficiency": 0.65,
}

DEFAULT_STANDPIPES = {
    "count": 2,                    # number of Class I standpipes
    "class": "I",
    "hose_valve_loss_psi": 0.0,
    "top_outlet_above_floor_ft": 4.0,
    "include": True,
}

DEFAULT_HIGHRISE = {
    "sprinkler_component_rating_psi": 175.0,  # floors above this static pressure get PRVs
    "system_max_psi": data.STANDPIPE["system_max_psi"],
    "budgets_psi": [35, 45, 55, 65, 80],      # floor-inlet pressure budgets to explore
    "zone_limits_psi": [175, 250, 350],       # max static pressure per zone to explore
}

DEFAULT_OPTIMIZATION = {
    "ga_seconds": 12.0,
    "ga_population": 30,
    "seed": 7,
    "branch_axis": "auto",
}


def _merge(base, override):
    out = copy.deepcopy(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def _to_float_keys(d):
    return {float(k): float(v) for k, v in d.items()}


def load_project(path):
    with open(path) as fh:
        raw = json.load(fh)
    return build_project(raw, source_path=path)


def build_project(raw, source_path=""):
    proj_meta = raw.get("project", {})
    units = proj_meta.get("units", "m").lower()
    if units not in ("m", "ft"):
        raise ValueError("project.units must be 'm' or 'ft'")
    s = data.FT_PER_M if units == "m" else 1.0

    hazards = copy.deepcopy(data.HAZARDS)
    for hz, over in raw.get("hazard_overrides", {}).items():
        hazards.setdefault(hz, {}).update(over)

    system = _merge(DEFAULT_SYSTEM, raw.get("system"))
    mat = data.MATERIALS.get(system["material"])
    if mat is None:
        raise ValueError(f"unknown pipe material {system['material']!r}; "
                         f"choose from {sorted(data.MATERIALS)}")
    system["ids"] = dict(mat["ids"])
    system["c"] = float(system["c_factor"] or mat["c"])
    system["material_label"] = mat["label"]

    costs = _merge(DEFAULT_COSTS, raw.get("costs"))
    costs["pipe_per_ft"] = _to_float_keys(costs["pipe_per_ft"])
    supply = _merge(DEFAULT_SUPPLY, raw.get("supply"))
    standpipes = _merge(DEFAULT_STANDPIPES, raw.get("standpipes"))
    highrise = _merge(DEFAULT_HIGHRISE, raw.get("highrise"))
    optimization = _merge(DEFAULT_OPTIMIZATION, raw.get("optimization"))
    occ_map = raw.get("occupancy_map", {})
    warnings = []

    base_dir = os.path.dirname(os.path.abspath(source_path)) if source_path else "."
    floor_types = {}
    for ft_name, ft in raw["floor_types"].items():
        rooms_raw = list(ft.get("rooms", []))
        if "dxf" in ft:
            from .importers import rooms_from_dxf
            rooms_raw += rooms_from_dxf(os.path.join(base_dir, ft["dxf"]), **ft.get("dxf_options", {}))
        default_ceiling = float(ft.get("ceiling_height", 2.8 if units == "m" else 9.0))
        rooms = []
        for i, r in enumerate(rooms_raw):
            name = r.get("name", f"Room {i + 1}")
            hz = r.get("hazard") or data.hazard_for_name(name, occ_map)
            if hz is None:
                hz = "light"
                warnings.append(f"{ft_name}/{name}: occupancy not recognised — assumed Light Hazard; set 'hazard' explicitly")
            hz = hz.lower()
            if hz != "none" and hz not in hazards:
                raise ValueError(f"{ft_name}/{name}: unknown hazard {hz!r}")
            poly = geometry.clean_polygon([(x * s, y * s) for x, y in r["polygon"]])
            if len(poly) < 3:
                warnings.append(f"{ft_name}/{name}: degenerate polygon skipped")
                continue
            construction = r.get("construction", ft.get("construction", "noncombustible"))
            rules = {}
            if hz != "none":
                rules = dict(hazards[hz])
                rules.update(data.CONSTRUCTION_OVERRIDES.get(construction, {}).get(hz, {}))
                rules.update(r.get("rules", {}))
                if system.get("k_factor"):
                    rules["k"] = float(system["k_factor"])
            no_pipe = r.get("no_pipe")
            if no_pipe is None:
                no_pipe = hz == "none" and any(k in name.lower() for k in NO_PIPE_KEYWORDS)
            rooms.append(Room(name=name, polygon=poly, hazard=hz,
                              ceiling_height=float(r.get("ceiling_height", default_ceiling)) * s,
                              construction=construction, rules=rules, no_pipe=bool(no_pipe)))
        if "riser" not in ft:
            raise ValueError(f"floor type {ft_name!r} needs a 'riser' [x, y] location")
        rx, ry = ft["riser"]
        pipe_h = ft.get("pipe_height")
        pipe_h = float(pipe_h) * s if pipe_h is not None else max(r.ceiling_height for r in rooms)
        floor_types[ft_name] = FloorType(name=ft_name, rooms=rooms, riser=(rx * s, ry * s),
                                         branch_axis=ft.get("branch_axis", optimization["branch_axis"]),
                                         pipe_height=pipe_h)

    floors = []
    for f in raw["floors"]:
        if "repeat" in f:
            rp = f["repeat"]
            for i, n in enumerate(range(int(rp["from"]), int(rp["to"]) + 1)):
                floors.append(Floor(name=f"{rp.get('prefix', 'L')}{n:02d}", type=rp["type"],
                                    elevation=(rp["start_elevation"] + i * rp["floor_height"]) * s))
        else:
            floors.append(Floor(name=f["name"], type=f["type"], elevation=float(f["elevation"]) * s))
    for fl in floors:
        if fl.type not in floor_types:
            raise ValueError(f"floor {fl.name}: unknown floor type {fl.type!r}")
    floors.sort(key=lambda fl: fl.elevation)

    if supply.get("elevation") is None:
        supply["elevation"] = floors[0].elevation
    else:
        supply["elevation"] = float(supply["elevation"]) * s
    for key in ("static", "residual", "suction_static", "suction_residual"):
        bar_key = f"{key}_bar"
        if supply.get(bar_key) is not None:
            supply[f"{key}_psi"] = supply[bar_key] * data.PSI_PER_BAR

    return Project(name=proj_meta.get("name", "Untitled"), input_units=units, hazards=hazards,
                   system=system, costs=costs, supply=supply, standpipes=standpipes,
                   highrise=highrise, optimization=optimization, floor_types=floor_types,
                   floors=floors, warnings=warnings, source_path=source_path)
