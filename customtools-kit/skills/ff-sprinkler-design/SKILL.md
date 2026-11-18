---
name: ff-sprinkler-design
description: Fire-fighting (FF) sprinkler design for high-rise buildings per NFPA 13 / NFPA 14 / NFPA 20 - hazard classes, sprinkler spacing and coverage, wall distances, deflector position, tree-system layout (cross main, branch lines, drops), Ordinary Hazard pipe schedule, floor control assemblies, pressure zoning and standpipes. Use when laying out sprinklers and pipes in a Revit room (for example "distribute sprinklers in the room of the selected entry pipe"), checking a layout against NFPA 13, or planning the FF riser/zoning of a tall building.
---

# FF sprinkler design (NFPA 13, high-rise)

Values are the NFPA 13 (2019/2022) defaults for **standard-coverage spray sprinklers** (K5.6, pendent or upright). Revit lengths are **feet**. Ask the user before deviating (extended-coverage heads, storage, obstructions, a local code such as the Egyptian fire code that is stricter).

## 1. Hazard classes and design basis
| Class | Typical spaces | Density / area (density-area method) | Max coverage per head | Max spacing |
|---|---|---|---|---|
| Light (LH) | offices, residential, hotel rooms, classrooms | 0.10 gpm/ft² over 1500 ft² | 225 ft² (20.9 m²) hydraulic, 200 ft² (18.6 m²) pipe schedule | 15 ft (4.6 m) |
| Ordinary 1 (OH1) | parking garages, mech rooms, laundries, restaurant service | 0.15 gpm/ft² over 1500 ft² | **130 ft² (12.1 m²)** | **15 ft (4.6 m)** |
| Ordinary 2 (OH2) | retail/mercantile, stages, workshops, library stacks | 0.20 gpm/ft² over 1500 ft² | **130 ft² (12.1 m²)** | **15 ft (4.6 m)** |
| Extra (EH) | flammable liquids, heavy combustibles | 0.30-0.40 gpm/ft² over 2500 ft² | 100 ft² (9.3 m²) hydraulic | 12 ft (3.7 m) |

Hose allowance (inside + outside): LH 100 gpm / 30 min, OH 250 gpm / 60-90 min. One system riser serves at most **52,000 ft² (4831 m²) per floor** for LH/OH.

## 2. Ordinary Hazard layout rules (per sprinkler)
- Coverage `A = S x L <= 130 ft²`, where `S` = spacing along the branch line and `L` = spacing between branch lines.
- `S <= 15 ft` and `L <= 15 ft`.
- Distance to a wall `<= S/2` (and `<= L/2` in the other direction), never more than **7.5 ft (2.3 m)**; at least **4 in (102 mm)** from the wall.
- Sprinklers at least **6 ft (1.8 m)** apart (prevents cold soldering), unless baffles are used.
- Deflector **1-12 in (25-305 mm) below the ceiling** for unobstructed construction (pendent heads: put the deflector ~3-4 in below ceiling / ceiling-tile level; set the head's offset accordingly).
- Pipe schedule branch lines: **max 8 sprinklers on each side of a cross main** (LH/OH).
- Sprinklers under obstructions (ducts, beams > 4 ft wide) need extra heads below them: check with the `elements_in_box` recipe.

### Choosing the grid for a rectangular room (Lx by Ly, ft)
1. `nx = ceil(Lx / 15)`, `ny = ceil(Ly / 15)`.
2. While `(Lx/nx) * (Ly/ny) > 130`: increase the count along the longer spacing.
3. Spacings `Sx = Lx/nx`, `Sy = Ly/ny`; first head at `Sx/2`, `Sy/2` from the walls (this satisfies the half-spacing wall rule automatically).
4. Check every spacing `>= 6 ft`; if a room is so small that `Sx < 6` drop to fewer heads (still checking coverage).
5. Branch lines run along the **longer** dimension when that keeps <= 8 heads per side of the cross main; otherwise along the shorter one.

For L-shaped or irregular rooms: split the boundary polygon into rectangles, grid each one, then merge and delete heads closer than 6 ft at the seams. For a grid over the bounding box, drop points outside the polygon and re-check the wall distance of every remaining edge.

## 3. Ordinary Hazard pipe schedule (steel, Sch 40)
| Pipe | 1" (25) | 1-1/4" (32) | 1-1/2" (40) | 2" (50) | 2-1/2" (65) | 3" (80) | 3-1/2" (90) | 4" (100) | 5" (125) | 6" (150) |
|---|---|---|---|---|---|---|---|---|---|---|
| Max heads | 2 | 3 | 5 | 10 | 20 | 40 | 65 | 100 | 160 | 275 |

- Pipe schedule is allowed for new OH systems up to **5000 ft² (465 m²)** of system area (or larger only with >= 50 psi residual at the highest head); beyond that the system must be **hydraulically calculated**. Tell the user when a room exceeds this.
- Minimum branch-line / drop size: **1 in (25 mm)**.
- In this repo, the **Size Sprinkler Pipes** button (`Fire.panel`, `lib/sprinklersize_core.py`) applies this table up to 4" automatically once the network is connected. Lay out first, then ask the user to run it.

## 4. Tree layout in a room from an entry pipe
1. Entry pipe = the feed. Its open end is where the **cross main** starts.
2. Cross main runs perpendicular to the branch lines, at the entry elevation, through the middle of the room (centre feed) when the entry allows it, so each side carries <= 8 heads.
3. Branch lines at the sprinkler rows, at the same elevation (or rising/ falling via the routing preferences' elbows/tees).
4. Each sprinkler joins its branch line with a tee and a short **drop** (pendent) or **sprig** (upright), 1 in.
5. Elevation: pipes **above the ceiling** (typically 6-12 in above the ceiling and below the slab, clear of beams); deflector per section 2.
6. Slope: wet systems are level; dry/preaction slope 1/4 in per 10 ft (branch lines) toward a drain.
7. Every new pipe uses the **entry pipe's pipe type, system type and level**, so the routing preferences place the fittings.

## 5. High-rise specifics (NFPA 13, 14, 20 + IBC 403/905)
- High-rise = occupied floor > **75 ft (23 m)** above fire-department vehicle access. Fully sprinklered, with standpipes.
- **Pressure zones**: system working pressure max **175 psi (12.1 bar)** at any component (300 psi for high-pressure-rated components). Typical zone height 80-100 m with a fire pump per zone or PRVs. Use **pressure-reducing valves** where static pressure exceeds 175 psi on sprinklers or hose outlets exceed 175 psi (NFPA 14).
- **Combined sprinkler/standpipe risers**: Class I standpipes in every exit stair; riser min **6 in (150 mm)** for combined systems in fully sprinklered buildings, hydraulically designed for **100 psi (6.9 bar) residual at the most remote 2½-in outlet**, 500 gpm first standpipe + 250 gpm each additional (1000 gpm max sprinklered building).
- **Floor control valve assembly** at each floor (on the riser in the stair or riser shaft): supervised control valve, check valve, waterflow switch, pressure gauge, inspector's test and drain connection (sized per NFPA 13), and pressure relief valve if PRV-fed.
- **Fire pumps** (NFPA 20): electric + diesel or redundant electric; jockey pump; fire pump test header. Pump room 2-h rated in high-rise. Secondary on-site water supply (IBC 903.3.5.2) in Seismic Design Category C-F.
- **Fire department connection** per zone (or series pumping); a check valve on each FDC line.
- Drains: main drain riser and auxiliary drains at trapped sections.

## 6. Doing it in Revit through aec-model-bridge (leader workflow)
Follow `CLAUDE.md`: reads go to the subagents, writes need an approved plan.
1. **Read (revit-reader, parallel briefs)**: the selected entry pipe (type, system type, diameter, open end XYZ, level, offset) and its room via `rooms_at_point` with `boundary: true`; loaded sprinkler family types; existing sprinklers in the room.
2. **Check obstructions (revit-auditor)** with `elements_in_box` over the room box at the pipe elevation (ducts, beams, cable trays).
3. **Design** (leader): apply sections 2-4, produce a table of head coordinates, branch lines and the cross main. Show it to the user with counts, spacing and coverage per head before any change.
4. **Plan** short steps (see memory: one small step per plan): (a) place sprinklers, (b) cross main + branch lines, (c) connect drops/tees. Each is a `plan_actions` with a minimal write script; stop and wait for the user to approve.
   - Pipe script pattern that worked (Revit 2025): `Pipe.Create(doc, systemTypeId, pipeTypeId, levelId, a, b)`, set `RBS_PIPE_DIAMETER_PARAM`, then `NewTeeFitting` / `NewElbowFitting` on coincident connectors, each in its own `SubTransaction`. Pendent drop: a vertical pipe whose bottom end sits exactly on the head connector (`connector.ConnectTo`). The "20 mm Pendant w/o reducer" connector is 0.2786 ft above its insertion point.
   - **Create the fittings first, then join the drops to the heads.** Joining a head to its drop before the drop is tied into the network gives every head its own piping system (FWP 599, 607, ...). Fix it by deleting the stray `MEPSystem`s after the network is connected, then confirm every element reports the entry's system name.
5. **Verify (revit-reader)**: count heads, check connectivity with `mep_chain` from the entry pipe; **auditor** `graph_audit_disconnected` / `revit_mep_check_elements`.
6. Ask the user to run **Size Sprinkler Pipes** (or its Shift+Click dry run) to size the network by section 3.

## 7. Checklist to report back
- Hazard class assumed, room area, number of heads, `S x L`, coverage per head (<= 130 ft²), max wall distance (<= 7.5 ft and <= S/2), min spacing (>= 6 ft).
- Heads per branch line per side (<= 8), pipe-schedule area (<= 5000 ft² else hydraulic calc needed).
- Anything not done: obstructions not checked, deflector height assumed, hydraulic calculation still required.
