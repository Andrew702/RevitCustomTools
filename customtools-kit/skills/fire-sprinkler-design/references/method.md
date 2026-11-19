# Method, code basis and verification checklist

Code references are to NFPA 13 (2022), NFPA 14 (2019) and NFPA 20 (2022). Section numbering differs between editions. The edition adopted by the Authority Having Jurisdiction (AHJ), with any local amendments, governs. All of the tables below live in `scripts/fpdesign/data.py` and can be overridden from the JSON.

## 1. Hazard criteria (density/area method)

| Hazard | Density gpm/ft² | Area ft² | Max ft²/head | Max spacing ft | Hose gpm | Duration min |
|---|---|---|---|---|---|---|
| Light | 0.10 | 1500 | 225 (168 combustible obstructed) | 15 | 100 | 30 |
| Ordinary 1 | 0.15 | 1500 | 130 | 15 | 250 | 60 |
| Ordinary 2 | 0.20 | 1500 | 130 | 15 | 250 | 90 |
| Extra 1 | 0.30 | 2500 | 100 | 12 | 500 | 90 |
| Extra 2 | 0.40 | 2500 | 100 | 12 | 500 | 120 |

- Each sprinkler's minimum is Q = density × (S × L) and P = max(7 psi, (Q/K)²).
- S is the larger of the distance to the next sprinkler on each side along the branch line, or twice the distance to the wall. L is the same measure perpendicular to the branch line (NFPA 13 Ch. 10).
- Hose allowance and duration come from the highest hazard on the floor.
- Water storage is reported as (sprinkler demand + hose) × duration.

## 2. Sprinkler layout

The layout is computed per room.

**Rectangular rooms**
- Enumerate column and row counts (nx, ny) with spacing sx = W/nx and sy = H/ny, subject to:
  - sx, sy ≤ Smax;
  - sx·sy ≤ Amax;
  - spacing ≥ 6 ft.
- The pair with the fewest heads is the optimum. Ties go to fewer rows, i.e. fewer branch lines.
- Row positions are then chosen by dynamic programming to coincide with rows already placed in other rooms:
  - every gap stays ≤ min(Smax, Amax/sx), with wall gaps counted twice;
  - every gap is ≥ 6 ft.
- Aligned rows let several rooms share one branch line, so fewer branch lines and arm-overs are needed.

**Other polygons**
- Search grid pitches and offsets.
- Repair uncovered pockets by greedy set cover, adding a head wherever it covers the most uncovered sample points.
- Pick the candidate with the fewest violations, then the fewest heads, then the best row alignment.

**Verification** on every room checks:
- S, L ≤ Smax and S·L ≤ Amax for every head;
- ≥ 4 in from walls;
- ≥ 6 ft between heads;
- every point within Smax/2 (in x and y) of a head with no wall in between.

Failures are reported as `CHECK` in the report.

## 3. Routing (tree system)

- Sprinklers are clustered into rows. Heads within `arm_over_max_ft` of a row hang from it on arm-overs.
- A row is split wherever its straight line would cross a no-pipe zone.
- The mains form an obstacle-avoiding rectilinear Steiner tree, built Prim-style:
  - Start from the riser.
  - Run a multi-source Dijkstra on a grid built from every branch-line, riser and obstacle coordinate.
  - Connect the branch-line segment that is cheapest to reach, at the feed point closest to its centre among equal-cost options (centre feed).
  - Repeat until every segment is connected.
- Running a main along a branch line costs 4× its length, to discourage it.
- Fittings counted:
  - tees where flow turns 90°: branch take-offs, main take-offs, arm-overs;
  - elbows at turns in the mains.
- The fitting that a sprinkler screws into is excluded, per NFPA 13.

## 4. Design areas

- For each anchor sprinkler, take n_b = ⌈1.2√A / S⌉ heads along its branch line, nearest the anchor.
- Then add the nearest heads (by x) from adjacent branch lines until the summed S×L coverage reaches A.
- Anchors are both ends of every branch line plus the extreme head of each hazard class on every line. Each anchor is grown in both directions.
- Every candidate is a constraint in the optimizer. The governing area is the one with the highest required inlet pressure.
- The highest-flow area is also checked against the supply.

## 5. Hydraulics

- Friction: Hazen-Williams, p = 4.52 Q^1.85 / (C^1.85 d^4.87) psi/ft.
- Fittings: equivalent lengths from the NFPA 13 table, multiplied by the C-factor correction and by (ID/Sch 40 ID)^4.87.
- Elevation: 0.433 psi/ft.
- **Tree calc** (used inside the optimizer): work back from the remote heads. At each junction, take the higher pressure and scale the lower branch by Q·√(P_high/P_low) (K-factor balancing). Cost per evaluation is O(n).
- **Exact solve** (used for the report): Newton global-gradient solution of the full nonlinear network.
  - Unknowns: pipe flows, sprinkler discharges as emitters, node heads.
  - The inlet pressure is raised until every flowing sprinkler is at or above its minimum.
  - Validation: a 4-head branch-line hand calculation (65.31 gpm @ 10.37 psi) is reproduced within rounding (`scripts/tests`).

## 6. Pipe-size optimization

minimize Σ cost(size_e) · (length_e + fittings_e × fitting_ft_equivalent)

subject to, for every candidate design area a:

- **Pressure:** P_inlet(a) ≤ B, where B is the floor-inlet pressure budget.
- **Balance:** Q(a) ≤ r · Σ K√Pmin over a's heads. This stops the optimizer from "buying" small pipe with over-discharge, which would enlarge the pump and the tank.
- **Telescoping:** size(pipe) ≥ size(every pipe downstream of it).
- **Minimum sizes** per role.
- **Optional velocity limit.**

Algorithm:
1. **Greedy marginal analysis.** Repeatedly upsize the pipe on the governing area's critical path that gives the largest reduction in normalized violation per unit of cost.
2. **Downsizing local search.** Step pipes down, largest saving first, while all areas stay feasible. Only the areas that use a given pipe are re-evaluated.
3. **Genetic algorithm**, seeded with the result of step 2:
   - subtree crossover;
   - ±1-size mutation with telescoping repair;
   - tournament selection and elitism;
   - an infeasibility penalty larger than any cost;
   - then a final downsizing pass.

The result is the cheapest feasible design found. Optimality is heuristic: it is not guaranteed to be the global optimum. The trace in the report shows each stage's cost.

## 7. Building level (high-rise)

For each pressure budget B and each zone limit Z:

1. Size every floor type for B.
2. Work out the demand at the pump discharge for each floor: floor inlet + floor assembly loss + 0.433·Δz + riser friction (Hazen-Williams on the combined riser), with the hose allowance added at the source.
3. Standpipe demand (NFPA 14 Class I, fully sprinklered building):
   - flow: 500 gpm, plus 250 gpm for each additional standpipe, up to 1000 gpm;
   - pressure: 100 psi residual at the top 2-1/2" outlet.
   - It is checked as a separate demand point, not added to the sprinkler demand.
4. Group floors into zones from the bottom up, so that pump churn plus suction pressure stays ≤ Z (and never above 350 psi).
   - Pumps for upper zones sit at the zone's lowest floor: a series pump or a break tank. Confirm the arrangement with the AHJ.
5. Select the pump for each zone (NFPA 20):
   - The curve is modelled through churn (default 120% of rated, NFPA 20 allows up to 140%), the rated point, and 150% flow at 65% of rated pressure.
   - Rated flow ≥ the largest demand flow.
   - Choose the lowest-horsepower standard rating whose curve covers every demand point plus the safety margin.
6. Add PRVs:
   - at floor control assemblies where static pressure > 175 psi;
   - at hose valves where static pressure > 175 psi.
   - Floors above 175 psi also carry a premium for high-pressure-rated components.
7. Total cost = pipe + heads + pumps + PRVs + high-pressure premium. Choose the lowest-cost (B, Z), then run the full genetic algorithm at that B.

## 8. Engineer's verification checklist (before issue)

- [ ] Hazard classification of every space confirmed (storage commodities, heights).
- [ ] Code edition, local amendments and insurer (FM/IRI) requirements applied through `hazard_overrides`.
- [ ] Obstructions (beams, ducts, light fittings, the three-times rule), deflector distances, ceiling pockets, concealed spaces.
- [ ] Stairs, shafts, lift pits/machine rooms, electrical rooms (omission rules), canopies, small closets.
- [ ] Clash-free routing in BIM; hanger spacing and seismic bracing.
- [ ] Flow test / tank data current; floor control assembly, backflow and PRV losses from manufacturer data.
- [ ] Pump room, jockey pump, fire department connection, test header, drains, inspector's test connections.
- [ ] Final hydraulic calculation printed per NFPA 13 Ch. 28 format and sealed.
