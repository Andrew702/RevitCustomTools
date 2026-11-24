# NFPA 13 pipe schedule (steel) as used by CustomTools

Source in the repo: `CustomTools.tab/lib/fpd_data.py` (`SCHEDULE_LH`, `SCHEDULE_OH`, `schedule_size_mm`). Keep this table in step with that file.

Each row: the most heads a pipe may feed at that nominal size.

| Size (DN, mm) | Light Hazard | Ordinary Hazard |
|---|---|---|
| 25 | 2 | 2 |
| 32 | 3 | 3 |
| 40 | 5 | 5 |
| 50 | 10 | 10 |
| 65 | 30 | 20 |
| 80 | 60 | 40 |
| 90 | 100 | 65 |
| 100 | - | 100 |

- Size for N heads = the first row whose limit is >= N. More than the last row: beyond the schedule (report it, don't size).
- Extra Hazard: no schedule for new systems; refuse.
- "Ordinary Hazard" covers OH1 and OH2 here.

## Limits around the table
- **8 heads per branch line**, on one side of a cross main (branch lines in CustomTools are always one-sided, so: 8 per branch).
- Pipe schedule only for new systems up to **465 m² (5,000 ft²)**, or larger where the required flow is available at **3.4 bar (50 psi) residual at the highest head**.
- **Arm-overs** to a head: max **610 mm (24 in)** unsupported in steel, else a hanger.
- Hazard for a network: from the heads' Distribute Sprinklers data when "auto", else the dialog; mixed hazards in one network are reported.

## Worked example (OH, one branch of 6 heads, fed from one end)
From the stem: pipe feeding 6 heads -> 50; after the 1st head tee 5 -> 40; after the 2nd, 4 -> 40; after the 3rd, 3 -> 32; after the 4th, 2 -> 25; after the 5th, 1 -> 25.
Size changes (and so reducers) after the 1st tee (50->40), the 3rd (40->32) and the 4th (32->25). Each needs reducer spacing between that tee and the next one (about 300, 255 and 219 mm centre to centre, from the 4.5·D + 75 mm rule with D the larger size).
