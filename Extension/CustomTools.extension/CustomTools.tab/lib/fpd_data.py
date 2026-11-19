# -*- coding: utf-8 -*-
"""Fire sprinkler design data (US customary: ft, gpm, psi, in).

Ported from the fire-sprinkler-design skill (scripts/fpdesign/data.py),
pure Python 2/3, no Revit. NFPA 13 (2022) density/area method,
standard-spray spacing, equivalent lengths and pipe schedules. These are
DEFAULTS: the adopted code edition and AHJ amendments govern, and a
licensed fire protection engineer must verify the design.
"""
from __future__ import division, print_function

FT_PER_M = 3.280839895
MM = 1.0 / 304.8                 # 1 mm in ft
M2 = FT_PER_M * FT_PER_M         # 1 m2 in ft2
PSI_PER_BAR = 14.503773773
GPM_PER_LPM = 0.264172052
LPM_PER_GPM = 1.0 / GPM_PER_LPM
PSI_PER_FT_WATER = 0.433
K_METRIC_PER_US = 14.4           # K (L/min/bar^0.5) = 14.4 x K (gpm/psi^0.5)
FPS_PER_MPS = FT_PER_M

# --------------------------------------------------------------------------
# Hazard classes (NFPA 13 Fig. 19.3.3.1.1 curve end points, Table 19.3.3.1.2
# hose / duration, Tables 10.2.4.2.1(a)-(c) standard-spray limits)
# --------------------------------------------------------------------------
HAZARD_KEYS = ["light", "oh1", "oh2", "eh1", "eh2"]
HAZARDS = {
    "light": dict(label=u"Light Hazard", density=0.10, area=1500.0,
                  max_area_per_head=225.0, max_spacing=15.0,
                  hose_gpm=100.0, duration_min=30, k=5.6),
    "oh1": dict(label=u"Ordinary Hazard 1", density=0.15, area=1500.0,
                max_area_per_head=130.0, max_spacing=15.0,
                hose_gpm=250.0, duration_min=60, k=5.6),
    "oh2": dict(label=u"Ordinary Hazard 2", density=0.20, area=1500.0,
                max_area_per_head=130.0, max_spacing=15.0,
                hose_gpm=250.0, duration_min=90, k=5.6),
    "eh1": dict(label=u"Extra Hazard 1", density=0.30, area=2500.0,
                max_area_per_head=100.0, max_spacing=12.0,
                hose_gpm=500.0, duration_min=90, k=8.0),
    "eh2": dict(label=u"Extra Hazard 2", density=0.40, area=2500.0,
                max_area_per_head=100.0, max_spacing=12.0,
                hose_gpm=500.0, duration_min=120, k=8.0),
}

MIN_HEAD_PRESSURE_PSI = 7.0      # standard spray minimum
MIN_SPACING_FT = 6.0             # between sprinklers
MIN_WALL_DISTANCE_FT = 4.0 / 12  # from walls
DESIGN_AREA_LENGTH_FACTOR = 1.2  # long side of the design area = 1.2 sqrt(A)

# Occupancy keyword -> hazard (NFPA 13 Annex A.4.3 examples); first hit wins.
OCCUPANCY_HAZARD = [
    ("lobby", "light"), ("tank room", "light"),
    ("shaft", "none"), ("riser", "none"), ("duct", "none"), ("void", "none"),
    ("lift", "none"), ("elevator", "none"), ("stair", "none"),
    ("parking", "oh1"), ("garage", "oh1"), ("car park", "oh1"),
    ("kitchen", "oh1"), ("laundry", "oh1"), ("mechanical", "oh1"),
    ("plant", "oh1"), ("pump", "oh1"), ("electrical", "oh1"), ("elec", "oh1"),
    ("generator", "oh1"), ("bakery", "oh1"),
    ("storage", "oh2"), ("store", "oh2"), ("retail", "oh2"), ("shop", "oh2"),
    ("mercantile", "oh2"), ("library stack", "oh2"), ("stage", "oh2"),
    ("workshop", "oh2"), ("archive", "oh2"),
    ("office", "light"), ("meeting", "light"), ("conference", "light"),
    ("corridor", "light"), ("toilet", "light"), ("wc", "light"),
    ("restroom", "light"), ("pantry", "light"), ("residential", "light"),
    ("apartment", "light"), ("bedroom", "light"), ("living", "light"),
    ("hotel", "light"), ("guest", "light"), ("classroom", "light"),
    ("hospital", "light"), ("ward", "light"), ("restaurant", "light"),
    ("dining", "light"), ("museum", "light"), ("auditorium", "light"),
    ("church", "light"),
]

# rooms pipes must not cross (lift hoistways, shafts)
NO_PIPE_KEYWORDS = ("lift", "elevator", "hoist", "shaft")


def hazard_for_name(name):
    text = (name or u"").lower()
    for key, hz in OCCUPANCY_HAZARD:
        if key in text:
            return hz
    return None


def hazard_key(label_or_key):
    """'oh1' from 'Ordinary Hazard 1' or 'oh1'; None if unknown."""
    if label_or_key in HAZARDS:
        return label_or_key
    for k in HAZARD_KEYS:
        if HAZARDS[k]["label"] == label_or_key:
            return k
    return None


# --------------------------------------------------------------------------
# Pipe data
# --------------------------------------------------------------------------
NOMINAL_SIZES = [1.0, 1.25, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0, 8.0]
# nominal inch <-> DN mm
DN_MM = {1.0: 25.0, 1.25: 32.0, 1.5: 40.0, 2.0: 50.0, 2.5: 65.0, 3.0: 80.0,
         3.5: 90.0, 4.0: 100.0, 5.0: 125.0, 6.0: 150.0, 8.0: 200.0}
INCH_OF_DN = dict((v, k) for k, v in DN_MM.items())

SCH40_ID = {1.0: 1.049, 1.25: 1.380, 1.5: 1.610, 2.0: 2.067, 2.5: 2.469,
            3.0: 3.068, 4.0: 4.026, 5.0: 5.047, 6.0: 6.065, 8.0: 7.981}
SCH10_ID = {1.0: 1.097, 1.25: 1.442, 1.5: 1.682, 2.0: 2.157, 2.5: 2.635,
            3.0: 3.260, 4.0: 4.260, 5.0: 5.295, 6.0: 6.357, 8.0: 8.249}


def _mixed():
    out = dict((s, SCH40_ID[s]) for s in SCH40_ID if s <= 2.0)
    out.update((s, SCH10_ID[s]) for s in SCH10_ID if s > 2.0)
    return out


MATERIALS = {
    # threaded Sch 40 up to 2", roll-grooved Sch 10 from 2-1/2"
    "steel_mixed": dict(ids=_mixed(), c=120.0,
                        label=u"Black steel (Sch 40 <= 50 mm, Sch 10 >= 65 mm)"),
    "steel_sch40": dict(ids=SCH40_ID, c=120.0, label=u"Black steel Sch 40"),
    "steel_sch10": dict(ids=SCH10_ID, c=120.0, label=u"Black steel Sch 10"),
}
MATERIAL_KEYS = ["steel_sch40", "steel_mixed", "steel_sch10"]

# Equivalent pipe length (ft), Sch 40 steel, C = 120 (NFPA 13 Table 28.2.3.1.1)
_EQ_SIZES = [1.0, 1.25, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0, 8.0]
_EQ = {
    "elbow45": [1, 1, 2, 2, 3, 3, 4, 5, 7, 9],
    "elbow90": [2, 3, 4, 5, 6, 7, 10, 12, 14, 18],
    "tee": [5, 6, 8, 10, 12, 15, 20, 25, 30, 35],   # flow turned 90 deg
    "gate": [0, 0, 0, 1, 1, 1, 2, 2, 3, 4],
}
EQUIVALENT_LENGTH = dict((name, dict(zip(_EQ_SIZES, vals)))
                         for name, vals in _EQ.items())
C_MULTIPLIER = {100: 0.713, 120: 1.0, 130: 1.16, 140: 1.33, 150: 1.51}

# Placeholder RELATIVE installed cost per ft (only the ratios matter for the
# least-cost sizes). Replace with local rates in the dialog.
DEFAULT_PIPE_COST_PER_FT = {1.0: 14, 1.25: 17, 1.5: 20, 2.0: 25, 2.5: 31,
                            3.0: 37, 4.0: 48, 5.0: 62, 6.0: 78, 8.0: 110}
DEFAULT_FITTING_COST_FT_EQUIV = 3.0

# NFPA 13 pipe schedules, steel (Table 28.5.2.2.1 LH, 28.5.3.4 OH):
# (max sprinklers fed, DN mm)
SCHEDULE_LH = [(2, 25.0), (3, 32.0), (5, 40.0), (10, 50.0), (30, 65.0),
               (60, 80.0), (100, 90.0)]
SCHEDULE_OH = [(2, 25.0), (3, 32.0), (5, 40.0), (10, 50.0), (20, 65.0),
               (40, 80.0), (65, 90.0), (100, 100.0)]


def schedule_for(hazard):
    if hazard == "light":
        return SCHEDULE_LH
    if hazard in ("oh1", "oh2"):
        return SCHEDULE_OH
    return None


def schedule_size_mm(hazard, count):
    """DN for a pipe feeding `count` heads, or None (0, too many, EH)."""
    table = schedule_for(hazard)
    if table is None or count <= 0:
        return None
    for limit, size in table:
        if count <= limit:
            return size
    return None


def friction_psi_per_ft(q_gpm, d_in, c):
    """Hazen-Williams (NFPA 13 form)."""
    return 4.52 * q_gpm ** 1.85 / (c ** 1.85 * d_in ** 4.87)


def velocity_fps(q_gpm, d_in):
    return 0.4085 * q_gpm / d_in ** 2


def c_multiplier(c):
    keys = sorted(C_MULTIPLIER)
    if c <= keys[0]:
        return C_MULTIPLIER[keys[0]]
    if c >= keys[-1]:
        return C_MULTIPLIER[keys[-1]]
    for a, b in zip(keys, keys[1:]):
        if a <= c <= b:
            t = (c - a) / float(b - a)
            return C_MULTIPLIER[a] + t * (C_MULTIPLIER[b] - C_MULTIPLIER[a])
    return 1.0


def equivalent_length_ft(fitting, nominal, actual_id, c):
    """Equivalent length corrected for C and for ID ((ID / Sch40 ID)^4.87)."""
    table = EQUIVALENT_LENGTH[fitting]
    base = table.get(nominal)
    if base is None:
        base = table[min(table, key=lambda s: abs(s - nominal))]
    id_adj = (actual_id / SCH40_ID.get(nominal, actual_id)) ** 4.87
    return base * c_multiplier(c) * id_adj


def k_us(value):
    """K in gpm/psi^0.5 from a family parameter that may hold a metric K
    (L/min/bar^0.5, typically 57-360) or a US one (2.8-25)."""
    if value is None or value <= 0:
        return None
    if value > 30.0:
        return value / K_METRIC_PER_US
    return value


def head_pmin(density, area_ft2, k, pmin_floor=MIN_HEAD_PRESSURE_PSI):
    """Minimum head pressure: max(7 psi, (density x area / K)^2)."""
    q = density * area_ft2
    return max(pmin_floor, (q / k) ** 2)


def bar(psi):
    return psi / PSI_PER_BAR


def lpm(gpm):
    return gpm * LPM_PER_GPM
