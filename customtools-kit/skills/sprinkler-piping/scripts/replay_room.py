#!/usr/bin/env python
"""Replay one room through the CustomTools sprinkler planner, without Revit.

    python -I replay_room.py room.json          # a room from a run log
    python -I replay_room.py --grid 10 3        # synthetic grid of heads
    python -I replay_room.py room.json --lib <path to CustomTools.tab/lib>

Runs sprinklerroom_core.plan_room (the planner Pipe & Size Sprinklers uses)
and prints every candidate layout, its branch rows, and every gap between
neighbouring tees against the spacing a reducer needs there.

room.json (lengths in "units": "m" or "mm"; host XY coordinates):
{
  "units": "m",
  "outline": [[x, y], ...],             # the room's outer loop
  "holes": [[[x, y], ...], ...],        # optional
  "heads": [[id, x, y, z], ...],        # connector origins (z of the head)
  "main": {"a": [x, y], "b": [x, y], "z": z, "dia_mm": 100,
           "free_a": true, "free_b": true},
  "branch_z": z,                        # stem / branch centreline
  "options": {"row_tol_mm": 300, "min_straight_mm": 100, "snap": true,
              "drop_mm": 25, "stem_mm": null, "hazard": "oh1",
              "reducer_gap_mm": 150, "max_ext_mm": 2000,
              "branch_dir": "auto", "sizing": true}
}
Fill it from a run log: "room: outline mm" (convert to m or set units mm),
"heads:" lines (id then x,y,z in m), "main: run a -> b", "stem: ... branches
z". stem_mm null = the schedule size for all the room's heads.

CPython 3 dev tooling (runs outside Revit; the planner modules are Py2/3).
"""
from __future__ import print_function

import argparse
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
LIB = os.path.join(REPO, "Extension", "CustomTools.extension", "CustomTools.tab", "lib")
FT = 0.3048           # m per ft
MM = 1.0 / 304.8      # ft per mm


# --------------------------------------------------------------------------
# room geometry as callables (what plan_room expects)
# --------------------------------------------------------------------------
def _inside(poly, x, y):
    c = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            c = not c
        j = i
    return c


def _seg_dist(px, py, a, b):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


def make_room(rc, outer, holes):
    loops = [outer] + list(holes)

    def contains(x, y):
        return _inside(outer, x, y) and not any(_inside(h, x, y) for h in holes)

    def clearance(x, y):
        return min(_seg_dist(x, y, lp[i - 1], lp[i]) for lp in loops for i in range(len(lp)))

    return rc.Room(contains, clearance, label=u"replay")


# --------------------------------------------------------------------------
def load_case(path):
    with open(path) as f:
        d = json.load(f)
    k = (1.0 / FT) if d.get("units", "m") == "m" else MM   # input unit -> ft

    def pt(p):
        return (p[0] * k, p[1] * k)

    case = {
        "outer": [pt(p) for p in d["outline"]],
        "holes": [[pt(p) for p in h] for h in d.get("holes", [])],
        "heads": [],
        "main": d["main"],
        "zb": d["branch_z"] * k,
        "opts": d.get("options", {}),
        "k": k,
    }
    for i, h in enumerate(d["heads"]):
        hid, x, y, z = (h if len(h) == 4 else [i + 1] + list(h))
        case["heads"].append((hid, x * k, y * k, z * k))
    m = case["main"]
    case["main_ft"] = (pt(m["a"]), pt(m["b"]), m["z"] * k)
    return case


def grid_case(ncols, nrows, sp_mm=3000.0):
    """Rectangular room, heads on a sp_mm grid, main outside along its
    near wall (the synthetic test used while building the planner)."""
    W, H = ncols * sp_mm, 1000.0 + nrows * sp_mm
    outer = [(0, 1000), (W, 1000), (W, H), (0, H)]
    heads = []
    k = 0
    for i in range(ncols):
        for j in range(nrows):
            k += 1
            heads.append((k, (sp_mm / 2 + i * sp_mm) * MM, (1000 + sp_mm / 2 + j * sp_mm) * MM,
                          2800 * MM))
    return {
        "outer": [(x * MM, y * MM) for x, y in outer], "holes": [], "heads": heads,
        "main": {"dia_mm": 100, "free_a": False, "free_b": False},
        "main_ft": ((-5000 * MM, 500 * MM), ((W + 5000) * MM, 500 * MM), 3300 * MM),
        "zb": 3300 * MM, "opts": {"reducer_gap_mm": 150}, "k": MM,
    }


# --------------------------------------------------------------------------
def run(case, lib, verbose):
    sys.path.insert(0, lib)
    import sprinklerpipe_core as core
    import sprinklerroom_core as rc
    import fpd_data

    o = case["opts"]
    hazard = o.get("hazard", "oh1")
    drop = o.get("drop_mm", 25.0)
    sizing = o.get("sizing", True)
    red_gap = o.get("reducer_gap_mm", 150.0) or 0.0
    reducers = sizing and red_gap > 0

    def size_mm(n):
        return max(fpd_data.schedule_size_mm(hazard, n) or 100.0, drop)

    def size_for(n):
        return size_mm(n) * MM

    heads = [core.HeadInfo(hid, x, y, z, 1.0, drop / 2.0 * MM, False)
             for hid, x, y, z in case["heads"]]
    m = case["main"]
    a, b, zm = case["main_ft"]
    main = rc.MainInfo(a, b, zm, m.get("dia_mm", 100.0) * MM, m.get("free_a", False),
                       m.get("free_b", False))
    stem_mm = o.get("stem_mm") or size_mm(len(heads))
    stem_mm = min(stem_mm, m.get("dia_mm", 100.0))
    ro = rc.RoomOpts(core.Opts(o.get("row_tol_mm", 300.0), o.get("min_straight_mm", 100.0),
                               o.get("snap", True)),
                     stem_mm * MM, drop * MM, tap=False,
                     max_ext=o.get("max_ext_mm", 0.0) * MM,
                     branch_dir=o.get("branch_dir", "auto"),
                     size_for=size_for if reducers else None,
                     red_gap=red_gap * MM if reducers else 0.0)
    room = make_room(rc, case["outer"], case["holes"])

    def log(msg, *args):
        if verbose:
            print("  log: " + (msg.format(*args) if args else msg))

    rp = rc.plan_room(heads, main, case["zb"], room, ro, log)
    print("heads {}, stem {:g} mm, hazard {}, reducers {} (distance {:g} mm)".format(
        len(heads), stem_mm, hazard, "yes" if reducers else "no", red_gap))
    for c in rp.cands:
        mark = ">" if c is rp.best else " "
        if c.problem:
            print("{} [{}] REJECTED: {}".format(mark, c.label, c.problem))
            continue
        print("{} [{}] piped {}, pipe {:.1f} m, stem {:.0f} mm, max/branch {}".format(
            mark, c.label, c.piped, c.length * FT, c.stem_len / MM, c.max_side))
        if c.plan is None:
            continue
        for k, r in enumerate(c.plan.ok_rows):
            print("    row {} s {:.0f}: {}".format(k + 1, r.s / MM, ", ".join(
                "{}@{:.0f}{}".format(h.id, rc._node(h) / MM,
                                     " L" if h.lt is not None else (" arm" if h.arm else ""))
                for h in sorted(r.heads, key=lambda h: abs(rc._node(h))))))
            _print_gaps(core, rc, r, size_mm, reducers, red_gap)
        for h, why in c.plan.all_skipped():
            print("    skipped {}: {}".format(h.id, why))
    if rp.error:
        print("NOT piped: {}".format(rp.error))
    return rp


def _print_gaps(core, rc, r, size_mm, reducers, red_gap):
    """Each gap between neighbouring tees, outward from the stem. The pipe
    after tee i feeds the heads beyond it; a reducer goes there when that
    size is smaller than the size arriving at tee i."""
    nodes = sorted(((abs(rc._node(h)), h) for h in r.heads), key=lambda x: x[0])
    n_total = len(nodes)
    bits = []
    for i in range(len(nodes) - 1):
        gap = nodes[i + 1][0] - nodes[i][0]
        up, dn = size_mm(n_total - i), size_mm(n_total - i - 1)
        if not reducers or abs(up - dn) < 0.5:
            bits.append("{:.0f}".format(gap / MM))
            continue
        need = core.tee_spacing(up * MM)
        tag = "OK+" if gap >= need + red_gap * MM - 1e-6 else ("OK" if gap >= need - 1e-6
                                                                 else "TIGHT")
        bits.append("{:.0f} {}/{:.0f} ({:g}->{:g})".format(gap / MM, tag, need / MM, up, dn))
    if bits:
        print("       tee gaps mm (need = reducer spacing; OK+ = room for the full "
              "distance): " + "; ".join(bits))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("room", nargs="?", help="room JSON (see the module docstring)")
    ap.add_argument("--grid", nargs=2, type=int, metavar=("COLS", "ROWS"),
                    help="synthetic grid room instead of a JSON file")
    ap.add_argument("--lib", default=LIB, help="CustomTools.tab/lib folder (default: this repo)")
    ap.add_argument("-v", "--verbose", action="store_true", help="print the planner's log lines")
    args = ap.parse_args()
    if args.grid:
        case = grid_case(*args.grid)
    elif args.room:
        case = load_case(args.room)
    else:
        ap.error("give a room JSON or --grid COLS ROWS")
    run(case, args.lib, args.verbose)


if __name__ == "__main__":
    main()
