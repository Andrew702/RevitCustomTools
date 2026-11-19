#!/usr/bin/env python3
"""Create a starter building JSON from an architectural DXF or IFC file.

  python import_plan.py plan.dxf --out building.json --units m [--layers A-AREA,ROOMS] [--riser 12.5,8]
  python import_plan.py model.ifc --out building.json

Review the result: fix hazard classes, the riser location, typical-floor
grouping and the floors list before running run_design.py.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fpdesign import data, geometry, importers  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("plan")
    ap.add_argument("--out", required=True)
    ap.add_argument("--units", default="m", choices=["m", "ft"])
    ap.add_argument("--layers", help="comma-separated room outline layers (DXF)")
    ap.add_argument("--label-layers", help="comma-separated room label layers (DXF)")
    ap.add_argument("--riser", help="x,y of the floor control assembly / riser (plan units)")
    args = ap.parse_args()

    ext = os.path.splitext(args.plan)[1].lower()
    floor_types, floors = {}, []
    if ext == ".dxf":
        rooms = importers.rooms_from_dxf(args.plan,
                                         room_layers=args.layers.split(",") if args.layers else None,
                                         label_layers=args.label_layers.split(",") if args.label_layers else None)
        floor_types["typical"] = dict(rooms=rooms)
        floors.append({"name": "L01", "type": "typical", "elevation": 0.0})
        units = args.units
    elif ext == ".ifc":
        storeys = importers.rooms_from_ifc(args.plan)
        units = "m"
        for i, (name, st) in enumerate(sorted(storeys.items(), key=lambda kv: kv[1]["elevation"])):
            key = f"st{i:02d}_{name}".replace(" ", "_")
            floor_types[key] = dict(rooms=st["rooms"])
            floors.append({"name": name, "type": key, "elevation": round(st["elevation"], 3)})
    else:
        sys.exit("plan must be .dxf or .ifc")

    for key, ft in floor_types.items():
        if not ft["rooms"]:
            print(f"WARNING: no rooms found for {key}")
            continue
        if args.riser:
            ft["riser"] = [float(v) for v in args.riser.split(",")]
        else:
            # placeholder: centre of the largest room — EDIT to the real riser position
            big = max(ft["rooms"], key=lambda r: geometry.area(r["polygon"]))
            ft["riser"] = [round(c, 3) for c in geometry.interior_point(big["polygon"])]
        for r in ft["rooms"]:
            if "hazard" not in r:
                r["hazard"] = data.hazard_for_name(r["name"]) or "light"
                r["hazard_guessed"] = True
    proj = {
        "project": {"name": os.path.splitext(os.path.basename(args.plan))[0], "units": units},
        "system": {"material": "steel_mixed"},
        "supply": {"type": "pump", "suction_static_psi": 5.0},
        "standpipes": {"count": 2},
        "floor_types": floor_types,
        "floors": floors,
    }
    with open(args.out, "w") as fh:
        json.dump(proj, fh, indent=1)
    n = sum(len(ft["rooms"]) for ft in floor_types.values())
    print(f"wrote {args.out}: {len(floor_types)} floor type(s), {n} rooms. "
          "Review hazards (hazard_guessed), riser position and floors before designing.")


if __name__ == "__main__":
    main()
