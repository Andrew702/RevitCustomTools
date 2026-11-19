# Building JSON format

Lengths are in `project.units` (`"m"` or `"ft"`). Pressures are in psi; any supply pressure may be given in bar instead with a `_bar` suffix. Flows are in gpm. Every section except `project`, `floor_types` and `floors` is optional; defaults are shown.

```jsonc
{
  "project": {"name": "Tower A", "units": "m"},

  "system": {
    "material": "steel_mixed",          // steel_mixed | steel_sch40 | steel_sch10 | cpvc | copper_l
    "c_factor": null,                   // null -> material default (steel 120, CPVC/copper 150)
    "k_factor": null,                   // force one K for all heads (else per hazard: LH/OH 5.6, EH 8.0)
    "min_size": {"branch": 1.0, "armover": 1.0, "cross_main": 2.0, "feed_main": 2.0},
    "max_velocity_fps": null,           // optional design limit (e.g. 20)
    "max_overdischarge_ratio": 1.5,     // area flow / nominal flow; null disables
    "arm_over_max_ft": 2.0,
    "floor_assembly_loss_psi": 5.0,     // floor control valve assembly (use manufacturer data)
    "safety_margin_psi": 5.0,
    "min_head_pressure_psi": 7.0
  },

  "hazard_overrides": {                 // adapt to the adopted code edition / insurer
    "oh2": {"density": 0.20, "area": 1500, "max_area_per_head": 130, "max_spacing": 15,
            "hose_gpm": 250, "duration_min": 90, "k": 5.6}
  },
  "occupancy_map": {"server": "oh1"},   // extra name keyword -> hazard rules (checked first)

  "costs": {                            // REPLACE with local installed rates
    "currency": "EGP",
    "pipe_per_ft": {"1.0": 14, "1.25": 17, "1.5": 20, "2.0": 25, "2.5": 31, "3.0": 37,
                    "4.0": 48, "5.0": 62, "6.0": 78, "8.0": 110},
    "fitting_ft_equivalent": 3.0,       // a fitting costs this many ft of same-size pipe
    "head": 45, "pump_per_hp": 1200, "pump_fixed": 25000, "prv_each": 900,
    "high_pressure_premium_per_floor": 2500
  },

  "supply": {
    "type": "pump",                     // "pump" (tank + fire pump sized here) | "curve" (city flow test)
    "elevation": null,                  // pump/supply elevation (default: lowest floor)
    "suction_static_psi": 0.0,          // pump: positive suction from tank
    "suction_residual_psi": null, "suction_test_flow_gpm": null,   // pump fed from city main
    "static_psi": null, "residual_psi": null, "test_flow_gpm": null, // "curve" supplies
    "riser_size_in": 6.0, "riser_horizontal_ft": 60.0,
    "churn_ratio": 1.2, "pump_efficiency": 0.65
  },

  "standpipes": {"count": 2, "include": true, "hose_valve_loss_psi": 0, "top_outlet_above_floor_ft": 4},

  "highrise": {
    "budgets_psi": [35, 45, 55, 65, 80],   // floor-inlet pressure budgets explored
    "zone_limits_psi": [175, 250, 350],     // zone static pressure limits explored
    "sprinkler_component_rating_psi": 175,
    "system_max_psi": 350
  },

  "optimization": {"ga_seconds": 12, "ga_population": 30, "seed": 7, "branch_axis": "auto"},

  "floor_types": {
    "typical": {
      "riser": [15.5, 9.1],             // floor control assembly outlet (plan coordinates)
      "ceiling_height": 2.8,            // default for rooms
      "pipe_height": null,              // default: highest ceiling on the floor
      "branch_axis": "auto",            // auto | x | y
      "construction": "noncombustible", // or combustible_obstructed (LH 168 ft2/head)
      "rooms": [
        {"name": "Open office", "polygon": [[0,0],[42,0],[42,8.2],[0,8.2]]},
        {"name": "Store", "hazard": "oh2", "polygon": [[0,18.5],[5,18.5],[5,21.8],[0,21.8]]},
        {"name": "Lift shaft", "hazard": "none", "no_pipe": true, "polygon": [[17,14],[23,14],[23,20],[17,20]]},
        {"name": "Atrium", "ceiling_height": 9.0, "polygon": [[...]]}
      ],
      "dxf": "plans/typical.dxf",       // optional: add rooms from a DXF
      "dxf_options": {"room_layers": ["A-AREA"], "label_layers": ["A-AREA-IDEN"]}
    }
  },

  "floors": [
    {"name": "B1", "type": "parking", "elevation": -3.5},
    {"repeat": {"type": "typical", "prefix": "L", "from": 1, "to": 29,
                "start_elevation": 5.0, "floor_height": 3.6}}
  ]
}
```

## Hazard values

`light`, `oh1`, `oh2`, `eh1`, `eh2`, `none`.

- `none`: the room gets no sprinklers from this tool. Handle it manually.
- If `hazard` is omitted, the room name is matched against the occupancy keywords in `scripts/fpdesign/data.py` (`OCCUPANCY_HAZARD`), with `occupancy_map` checked first.
- If the name matches nothing, the room is treated as Light Hazard and a warning is raised.

## No-pipe zones

By default, `no_pipe` is true for unsprinklered rooms whose name contains lift, elevator or hoist. Set `"no_pipe": true` on any other room that pipes must not cross, such as electrical substations or transformer rooms. The router sends mains around these zones and splits branch lines at them.

## Rooms and coordinates

- Polygons are simple outlines without holes. Split a ring corridor into rectangles.
- The router and layout assume the plan is axis-aligned. Rotate the plan if needed.
- Every floor type must use the same coordinate origin as its riser.
