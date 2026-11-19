---
name: fire-sprinkler-design
description: Automated NFPA 13 fire sprinkler design for buildings, including high-rise towers. Takes architectural plans (DXF, IFC or a JSON room list), lays out sprinklers to NFPA 13 spacing and coverage rules, routes branch lines and mains around lift shafts, runs Hazen-Williams hydraulic calculations over every candidate remote design area, and optimizes pipe sizes for least installed cost (greedy marginal analysis + downsizing + genetic algorithm). At building level it trades pipe cost against fire pump, pressure zones and PRVs (NFPA 14 standpipes, NFPA 20 pumps). Use when a mechanical/fire engineer asks to design, lay out, distribute or size fire sprinklers, sprinkler pipes, fire-fighting piping, risers, fire pumps or standpipes, or asks for a sprinkler hydraulic calculation or remote-area calc.
---

# Fire sprinkler design (NFPA 13 / 14 / 20)

A design aid for the mechanical/fire-protection engineer. It produces a complete,
checked first-pass design: sprinkler layout, pipe routing, optimized pipe sizes,
hydraulic calculations, pump/zoning, drawings and a report. **The output must be
reviewed and sealed by a licensed fire protection engineer and accepted by the
AHJ.** Always say this when presenting results.

## Setup

```bash
pip install numpy ezdxf            # core + DXF in/out
pip install ifcopenshell shapely   # only for IFC import
```

All scripts are in `scripts/` (run them from anywhere; paths below are relative to this skill's folder).

## Workflow

1. **Get the plans into a building JSON.**
   - DXF: `python scripts/import_plan.py plan.dxf --out building.json --units m --layers A-AREA --label-layers A-AREA-IDEN`
     (closed polylines = rooms; the text inside each = room name; `LH/OH1/OH2/EH1/EH2/NS` in a label or layer sets the hazard).
   - IFC: `python scripts/import_plan.py model.ifc --out building.json` (IfcSpace footprints, one floor type per storey).
   - Otherwise write the JSON directly from the drawings the user describes. Format: `references/input-format.md`.
2. **Review the JSON with the user before designing.** These inputs matter most and only the user knows them:
   - the hazard class of every room (`hazard_guessed: true` marks the importer's guesses; the occupancy table is in `scripts/fpdesign/data.py`);
   - the riser / floor control assembly location for each floor type;
   - typical floors grouped as one floor type plus the `floors` list with their elevations;
   - the water supply: a `pump` fed from a tank, or a `curve` from a city flow test (static, residual and test flow);
   - the number of standpipes, the pipe material, and **local unit costs**. The defaults are USD placeholders, and the optimum depends on these costs.
3. **Run:** `python scripts/run_design.py building.json --out out_dir` (options: `--ga-seconds 12`, `--budgets 35,50,65,80`, `--axis auto|x|y`).
   A 32-storey example takes about 30 s: `python examples/make_example.py && python scripts/run_design.py examples/highrise_office.json --out /tmp/fp`.
4. **Check the results** in `out_dir/design_report.md`:
   - any room with status `CHECK`, and the warnings;
   - the governing area: it should sit at the far end of the system;
   - the pump, the zones and the pressure-reducing valves (PRVs);
   - the cost trade-off table.

   If something is off, fix the input (hazard, riser position, `no_pipe` rooms, costs) and run again.
5. **Deliver** to the user:
   - `design_report.md`
   - `plan_<type>.svg` (for review) and `plan_<type>.dxf` (layers `FP-SPRK`, `FP-PIPE-<size>`, `FP-SPRK-DESIGN-AREA`, `FP-RISER`), in project units
   - `pipes_<type>.csv` and `nodes_<type>.csv`: the hydraulic tables
   - `results.json`

   Also state the limitations listed in the report.

## What the engine does

| Stage | Method | Detail |
|---|---|---|
| Hazard criteria | NFPA 13 density/area method, hose stream allowance, standard-spray coverage limits | `references/method.md` §1 |
| Sprinkler layout | Rectangles: exact minimum head count, with rows aligned across rooms by dynamic programming. Other shapes: grid search with greedy repair. Every head is checked: S, L ≤ max spacing; S×L ≤ max area; ≥ 6 ft apart; ≥ 4 in from walls; full coverage | §2 |
| Routing | Rows become branch lines, split wherever they would cross a no-pipe zone. Mains form an obstacle-avoiding rectilinear Steiner tree (Prim + Dijkstra). Both branch directions are tried | §3 |
| Design areas | 1.2√A rectangles anchored at every branch-line end and at every hazard boundary. All are evaluated and the most demanding governs | §4 |
| Hydraulics | Fast tree calculation with K-factor balancing inside the optimizer; exact Newton network solve to verify. Hazen-Williams, equivalent fitting lengths, elevation | §5 |
| Pipe sizing | Minimum-cost discrete sizing: greedy marginal analysis, then downsizing, then a genetic algorithm. Constraints: pressure budget, pipes never smaller than downstream, no excessive over-discharge, optional velocity limit | §6 |
| High-rise | Pressure budget × zone limit sweep. Each option gets its pump selection (NFPA 20 curve), standpipe demand (NFPA 14), zones ≤ the limit, PRVs and cost of components rated above 175 psi. Lowest total cost wins | §7 |

## Guidance for answering

- Hand back **numbers with units and both unit systems**: gpm/psi and L/min/bar. Also give the water storage figure (flow × duration).
- When the user changes a requirement, edit the JSON and run again; don't hand-edit outputs. For example: K-8.0 heads (`system.k_factor`), CPVC pipe, a different code edition (`hazard_overrides`), a velocity limit (`system.max_velocity_fps`), or a different over-discharge limit.
- If the run reports `infeasible`, raise `highrise.budgets_psi` or lower `system.min_size`. For a single floor, also check for a long dead-end branch.
- Out of scope; flag these for manual design:
  - sidewall, extended-coverage, ESFR and in-rack sprinklers, storage occupancies;
  - obstruction rules (beams, ducts);
  - stairs, shafts, concealed spaces;
  - seismic bracing, hangers;
  - dry, preaction and deluge systems, and quick-response area reductions.
