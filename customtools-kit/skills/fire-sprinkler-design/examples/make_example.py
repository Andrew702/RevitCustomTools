#!/usr/bin/env python3
"""Generates the example high-rise: examples/highrise_office.json (+ typical_office.dxf).

32 levels: B2-B1 parking (OH1), ground retail/restaurant (OH2/OH1/LH), L01-L29
offices (LH with OH1 IT room and OH2 storage). Units: metres. The typical office
floor is supplied as a DXF to exercise the importer.
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def rect(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


CORE = [
    ("Stair A", rect(14, 10, 17, 20)),
    ("Lift shaft", rect(17, 14, 23, 20)),
    ("Lift lobby", rect(17, 10, 23, 14)),
    ("Riser shaft", rect(23, 10, 25, 15)),
    ("Electrical room", rect(25, 10, 28, 15)),
    ("Toilets", rect(23, 15, 28, 20)),
    ("Corridor S", rect(12.2, 8.2, 29.8, 10)),
    ("Corridor N", rect(12.2, 20, 29.8, 21.8)),
    ("Corridor W", rect(12.2, 10, 14, 20)),
    ("Corridor E", rect(28, 10, 29.8, 20)),
]

OFFICE = CORE + [
    ("Open office North", rect(0, 21.8, 42, 30)),
    ("Open office South", rect(0, 0, 42, 8.2)),
    ("Meeting room", rect(0, 8.2, 6, 15)),
    ("Office W", rect(6, 8.2, 12.2, 15)),
    ("Executive office", [[0, 15], [12.2, 15], [12.2, 21.8], [5, 21.8], [5, 18.5], [0, 18.5]]),
    ("Storage OH2", rect(0, 18.5, 5, 21.8)),
    ("Conference", rect(29.8, 8.2, 36, 15)),
    ("Pantry", rect(36, 8.2, 42, 15)),
    ("IT room OH1", rect(29.8, 15, 34, 21.8)),
    ("Office E", rect(34, 15, 42, 21.8)),
]

RETAIL = CORE + [
    ("Retail unit 1", rect(0, 0, 42, 8.2)),
    ("Retail unit 2", rect(0, 21.8, 42, 30)),
    ("Main lobby", rect(0, 8.2, 12.2, 21.8)),
    ("Restaurant dining", rect(29.8, 8.2, 42, 15)),
    ("Restaurant kitchen", rect(29.8, 15, 42, 21.8)),
]

PARKING = [
    ("Parking A", rect(0, 0, 60, 15)),
    ("Parking B", rect(0, 30, 60, 45)),
    ("Parking C", rect(0, 15, 20, 30)),
    ("Parking D", rect(40, 15, 60, 30)),
    ("Pump room", rect(20, 15, 28, 22)),
    ("Water tank room", rect(28, 15, 40, 22)),
    ("Stair A", rect(20, 22, 24, 30)),
    ("Lift shaft", rect(24, 22, 30, 30)),
    ("Lift lobby", rect(30, 22, 40, 30)),
]


def write_dxf(path):
    import ezdxf
    doc = ezdxf.new("R2010")
    doc.units = 6
    doc.layers.add("A-AREA", color=3)
    doc.layers.add("A-AREA-IDEN", color=7)
    msp = doc.modelspace()
    for name, poly in OFFICE:
        msp.add_lwpolyline([tuple(p) for p in poly], close=True, dxfattribs={"layer": "A-AREA"})
        xs = [p[0] for p in poly]
        ys = [p[1] for p in poly]
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        if name == "Executive office":
            cx, cy = 6, 16.5
        msp.add_text(name, height=0.3, dxfattribs={"layer": "A-AREA-IDEN"}).set_placement((cx, cy))
    doc.saveas(path)


def main():
    dxf = os.path.join(HERE, "typical_office.dxf")
    write_dxf(dxf)
    proj = {
        "project": {"name": "Example 32-storey office tower", "units": "m"},
        "system": {"material": "steel_mixed", "floor_assembly_loss_psi": 5.0, "safety_margin_psi": 5.0},
        "costs": {"currency": "USD"},
        "supply": {"type": "pump", "suction_static_psi": 4.0, "elevation": -7.0, "riser_size_in": 6.0,
                   "riser_horizontal_ft": 80},
        "standpipes": {"count": 2},
        "highrise": {"budgets_psi": [30, 40, 50, 65, 80]},
        "optimization": {"ga_seconds": 8},
        "floor_types": {
            "parking": {"ceiling_height": 3.0, "riser": [22, 21],
                        "rooms": [{"name": n, "polygon": p} for n, p in PARKING]},
            "retail": {"ceiling_height": 4.5, "riser": [15.5, 9.1],
                       "rooms": [{"name": n, "polygon": p} for n, p in RETAIL]},
            "office": {"ceiling_height": 2.8, "riser": [15.5, 9.1], "dxf": "typical_office.dxf",
                       "dxf_options": {"room_layers": ["A-AREA"], "label_layers": ["A-AREA-IDEN"]}},
        },
        "floors": [
            {"name": "B2", "type": "parking", "elevation": -7.0},
            {"name": "B1", "type": "parking", "elevation": -3.5},
            {"name": "GF", "type": "retail", "elevation": 0.0},
            {"repeat": {"type": "office", "prefix": "L", "from": 1, "to": 29,
                        "start_elevation": 5.0, "floor_height": 3.6}},
        ],
    }
    with open(os.path.join(HERE, "highrise_office.json"), "w") as fh:
        json.dump(proj, fh, indent=1)
    print("wrote highrise_office.json and typical_office.dxf")


if __name__ == "__main__":
    main()
