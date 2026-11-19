#!/usr/bin/env python3
"""Run the full sprinkler design for a building JSON.

usage: python run_design.py building.json --out out_dir [--ga-seconds 12] [--budgets 40,55,70]
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fpdesign import design, model, report  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project")
    ap.add_argument("--out", default="fp_design_out")
    ap.add_argument("--ga-seconds", type=float, help="genetic algorithm time per floor type (final run)")
    ap.add_argument("--budgets", help="comma-separated floor-inlet pressure budgets in psi to explore")
    ap.add_argument("--axis", choices=["auto", "x", "y"], help="force branch-line direction for all floor types")
    args = ap.parse_args()

    t0 = time.time()
    project = model.load_project(args.project)
    if args.ga_seconds is not None:
        project.optimization["ga_seconds"] = args.ga_seconds
    if args.budgets:
        project.highrise["budgets_psi"] = [float(b) for b in args.budgets.split(",")]
    if args.axis:
        for ft in project.floor_types.values():
            ft.branch_axis = args.axis
    print(f"Project: {project.name} — {len(project.floors)} floors, {len(project.floor_types)} floor types")
    for w in project.warnings:
        print("WARNING:", w)
    out = design.run(project)
    files = report.write_all(out, args.out)
    print(f"\nDone in {time.time() - t0:.0f} s. Files:")
    for f in files:
        print("  ", f)


if __name__ == "__main__":
    main()
