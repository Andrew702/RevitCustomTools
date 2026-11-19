# MEP edge-case matrix

Use it twice: in the spec (mark each row *handle*, *skip + report* or *N/A*) and as the click-test list. Row IDs let the spec, the code review and the test results refer to the same case.

## G: Geometry and orientation
| # | Case | Why it breaks tools |
|---|---|---|
| G1 | Vertical segment (riser, drop) | Plan-based math divides by zero or picks a wrong axis; "elevation" is not a single value. |
| G2 | Sloped pipe (drainage, sloped sprinkler mains) | Start and end elevations differ; setting Middle Elevation or moving one end changes the slope. |
| G3 | Skewed in plan (not parallel to X/Y) | Code that assumes axis-aligned directions or uses bounding boxes for direction. |
| G4 | Slightly off-axis (0.01 to 1 degree) | Tolerance comparisons; parallel tests flip between true and false. Use the constants in `mepalign_core`. |
| G5 | Very short segment (shorter than a fitting) | Fitting creation fails; moves collapse the segment. |
| G6 | Overlapping / duplicate elements | Counted twice, connected wrongly, create warnings. |
| G7 | Element far from origin (survey/shared coordinates) | Precision; points from linked models need the link transform. |

## S: Shape and size
| # | Case | Why it breaks tools |
|---|---|---|
| S1 | Round duct | `Width`/`Height` params missing; uses diameter. |
| S2 | Rectangular duct | Width vs height orientation; the duct's rotation about its own axis (connector `CoordinateSystem.BasisX`). |
| S3 | Oval duct | Neither round nor rectangular code paths fit. |
| S4 | Size not available in the type's segment / duct size list | The value is rounded or the change rejected; report what was actually set. |
| S5 | Reducer/transition between two sizes | Resizing one side breaks or flips the transition. |
| S6 | Insulation / lining hosted on the element | It is a separate element that follows the host; filters and counts must exclude it, deletes must not orphan it. |

## C: Connectivity
| # | Case | Why it breaks tools |
|---|---|---|
| C1 | Free (open) ends | No neighbour; network walks must stop cleanly. |
| C2 | Connected to fittings on both ends | Moving or resizing must keep fittings connected and regenerate them. |
| C3 | Connected to equipment / terminal / fixture | You can't move the family to suit; the pipe must adapt, or skip. |
| C4 | Connected to inline accessory (valve, damper) | Accessory has its own connectors and size; it behaves like a fitting for walks, not for resizing. |
| C5 | Tap / takeoff instead of a tee | The branch connects to a curve connector on the main, not an end connector. |
| C6 | Flex duct / flex pipe | `FlexDuct`/`FlexPipe` are MEPCurves with a spline, not a line; `LocationCurve.Curve` is not a `Line`. |
| C7 | Loop in the network | Walks without a visited set never terminate. |
| C8 | Logical connections (system membership, `AllRefs` returning the system) | `Connector.AllRefs` includes non-physical refs; filter by owner and connector type. |
| C9 | Connected across a link or to a placeholder | Not walkable or not editable; skip. |

## M: Model state
| # | Case | Why it breaks tools |
|---|---|---|
| M1 | Workshared, element owned by another user | Edit throws or rolls back the transaction; check out first. |
| M2 | Element in a group / design option / pinned | Edits fail or affect other instances; pinned elements refuse moves. |
| M3 | Element in a linked model (picked through the link) | Read-only; the reference is a link reference; coordinates need the link transform. |
| M4 | Phase: demolished or from another phase | Shown greyed or hidden; usually out of scope. |
| M5 | Undefined / missing system type, or system calculations off | `MEPSystem` is `None`; flow, velocity and pressure parameters are empty or stale. |
| M6 | Fabrication parts mixed in | `FabricationPart` is not an `MEPCurve`/`FamilyInstance` path; exclude explicitly. |
| M7 | Fitting family with `MEPModel` or connectors missing | `MEPModel` is `None` or `ConnectorManager` is `None` for badly built families. |
| M8 | Element deleted or replaced during the run (BreakCurve, fitting regen) | Stale element/connector objects; check `IsValidObject`, re-fetch by id. |

## V: View and selection
| # | Case | Why it breaks tools |
|---|---|---|
| V1 | Pre-selection vs pick | Pre-selection may contain unrelated categories; filter it the same way as picks. |
| V2 | Empty selection / nothing valid picked | Must report and exit, not crash. |
| V3 | Esc during pick or during the run | `OperationCanceledException`; mid-run cancel must roll back the group. |
| V4 | Active view is 3D / section / sheet / schedule | Plan-only math, `SketchPlane`, tags and spots behave differently or are not allowed. |
| V5 | View with crop, view range or filters hiding elements | Collectors with a view id miss elements the user expects. |
| V6 | Mixed units: project metric vs imperial | Input parsing, displayed values and tolerances. |

## A: Annotation (tag, dimension, spot tools)
| # | Case | Why it breaks tools |
|---|---|---|
| A1 | Element not visible in the view | Tag creation fails or creates an orphan. |
| A2 | Unlocked 3D view | Tags need a locked 3D view. |
| A3 | Tag already exists on the element in this view | Duplicates. |
| A4 | Linked element | Needs `Reference.CreateLinkReference`. |
| A5 | Tag family not loaded / wrong category | Must report which family is missing. |
| A6 | Vertical element in plan | Point-like in plan; leader and placement logic fail. |

## Z: Scale
| # | Case | Why it breaks tools |
|---|---|---|
| Z1 | 1 element | Off-by-one paths, empty plans. |
| Z2 | Whole floor / whole system (1,000 to 5,000 elements) | Speed budget, progress bar, memory, output window flooding. |
| Z3 | Same tool run twice in a row | Must be idempotent: the second run reports "unchanged", not a second change. |

## Discipline-specific rows to add when relevant
- **Plumbing / drainage**: slope direction (flows downhill), vertical stacks with wyes, 45 degree fittings, trap arms, slope preserved after any move.
- **Hydronic**: supply/return pairs that must move together, equipment connections with fixed connector sizes, valves inline.
- **HVAC**: taps on rectangular mains, transitions round-to-rect, air terminals on flex duct, duct rotated about its axis.
- **Fire protection**: armovers and drops to heads, grooved vs threaded fitting types from routing preferences, sloped dry systems.
