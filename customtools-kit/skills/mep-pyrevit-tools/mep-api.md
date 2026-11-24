# MEP API patterns (Revit 2025, IronPython 2.7)

Signatures below were checked against the offline `revit-api-reference`. Behaviour notes come from practice; if a tool depends on one, confirm it on the user's model in phase 2 or the click test. All code must stay Py2/Py3 compatible (see `AGENTS.md`).

```python
from Autodesk.Revit import DB
from Autodesk.Revit.DB import Mechanical, Plumbing
BIP = DB.BuiltInParameter
```

## Element classes
| What | Class | Notes |
|---|---|---|
| Duct, pipe, flex duct, flex pipe, cable tray, conduit | `DB.MEPCurve` subclasses (`Mechanical.Duct`, `Plumbing.Pipe`, `Mechanical.FlexDuct`, `Plumbing.FlexPipe`) | Flex: `LocationCurve.Curve` is a spline, never assume `Line`. |
| Fitting, accessory, equipment, terminal, fixture, sprinkler | `DB.FamilyInstance` | Connectors via `fi.MEPModel.ConnectorManager`; `MEPModel` can be `None`. |
| Fabrication part | `DB.FabricationPart` | Different API; exclude unless the spec says otherwise. |
| Insulation / lining | `Mechanical.DuctInsulation`, `Plumbing.PipeInsulation`, `Mechanical.DuctLining` | Hosted; follows the host. Exclude from selections. |

Collect with a category or class filter, always:
```python
pipes = (DB.FilteredElementCollector(doc, view.Id)
         .OfClass(Plumbing.Pipe).WhereElementIsNotElementType().ToElements())
fittings = (DB.FilteredElementCollector(doc)
            .OfCategory(DB.BuiltInCategory.OST_DuctFitting)
            .WhereElementIsNotElementType().ToElements())
```
Categories: `OST_DuctCurves`, `OST_DuctFitting`, `OST_DuctAccessory`, `OST_DuctTerminal`, `OST_FlexDuctCurves`, `OST_PipeCurves`, `OST_PipeFitting`, `OST_PipeAccessory`, `OST_FlexPipeCurves`, `OST_PlumbingFixtures`, `OST_MechanicalEquipment`, `OST_Sprinklers`.

## Connectors
```python
def connectors(el):
    """Physical connectors of any MEP element, [] if it has none."""
    if isinstance(el, DB.MEPCurve):
        cm = el.ConnectorManager
    else:
        mep = getattr(el, "MEPModel", None)
        cm = mep.ConnectorManager if mep is not None else None
    if cm is None:
        return []
    return [c for c in cm.Connectors
            if c.ConnectorType in (DB.ConnectorType.End, DB.ConnectorType.Curve)]

def neighbours(c):
    """Elements physically joined at connector c (no systems, no self)."""
    out = []
    if not c.IsConnected:
        return out
    for r in c.AllRefs:
        o = r.Owner
        if o is None or o.Id == c.Owner.Id or isinstance(o, DB.MEPSystem):
            continue
        if r.ConnectorType not in (DB.ConnectorType.End, DB.ConnectorType.Curve):
            continue
        out.append((o, r))
    return out
```
- `mepalign_core` already has `physical_connectors`, `connected_connectors`, `nearest_connector`; `sprinklersize_core` has a network walk (`build_network`). Reuse them.
- `Connector.Origin`, `.CoordinateSystem` (BasisZ points out of the element; BasisX/BasisY give the rectangular orientation), `.Shape` (`ConnectorProfileType.Round|Rectangular|Oval`), `.Radius`, `.Width`, `.Height`, `.Domain`.
- Connector objects go stale after the owner is regenerated, broken or replaced. Re-fetch from the element after any change; don't keep connectors across transactions.
- Network walks: BFS over element ids with a visited set (edge case C7) and a hard element limit.

## Sizes
| Element | Read/write |
|---|---|
| Pipe | `BIP.RBS_PIPE_DIAMETER_PARAM` (nominal). `pipe.Diameter` read-only shortcut. |
| Round duct | `BIP.RBS_CURVE_DIAMETER_PARAM` |
| Rect / oval duct | `BIP.RBS_CURVE_WIDTH_PARAM`, `BIP.RBS_CURVE_HEIGHT_PARAM` |
- Duct shape: check `duct.DuctType.Shape` or the end connector's `.Shape`; don't guess from which parameters exist.
- Available pipe sizes: the routing preference's segment, `PipeSegment.GetSizes()` → `MEPSize.NominalDiameter` (feet). See `sprinklersize_core.available_sizes_mm`.
- Available duct sizes: `Mechanical.DuctSizeSettings.GetDuctSizeSettings(doc)`, keyed by `DuctShape`.
- After setting a size, read it back: Revit may round to an available size (edge case S4). Report the value actually set.
- Resizing a curve does not always resize its fittings; `sprinklersize_core.resize_fittings` shows how to follow up.

## Elevations, levels and slope
- `mep_curve.ReferenceLevel` (get/set) and `BIP.RBS_START_LEVEL_PARAM`.
- `BIP.RBS_OFFSET_PARAM` is **Middle Elevation** (from the reference level) in 2025. `BIP.RBS_START_OFFSET_PARAM` / `RBS_END_OFFSET_PARAM` are the end elevations.
- Top/bottom elevations (`RBS_PIPE_TOP_ELEVATION`, `RBS_PIPE_BOTTOM_ELEVATION`, duct equivalents) depend on size and insulation; confirm the exact BIP name with `revit-api-reference` before use.
- Slope: `BIP.RBS_PIPE_SLOPE`. Changing Middle Elevation keeps the slope; editing one end offset changes it (edge case G2). Vertical elements have different start/end elevations by definition (G1): handle them explicitly.
- Robust alternative to parameter edits: move with `DB.ElementTransformUtils.MoveElement(doc, id, XYZ(0, 0, dz))`. Connected fittings usually follow and the neighbours stretch, like in the UI; verify in the click test, especially at equipment (C3).

## Creating and splitting
```python
pipe = Plumbing.Pipe.Create(doc, system_type_id, pipe_type_id, level_id, p0, p1)
duct = Mechanical.Duct.Create(doc, system_type_id, duct_type_id, level_id, p0, p1)
# From an existing open connector:
pipe = Plumbing.Pipe.Create(doc, pipe_type_id, level_id, start_connector, end_point)
new_id = Plumbing.PlumbingUtils.BreakCurve(doc, pipe.Id, point)      # pipes
new_id = Mechanical.MechanicalUtils.BreakCurve(doc, duct.Id, point)  # ducts
```
- System type: `BIP.RBS_PIPING_SYSTEM_TYPE_PARAM` / `BIP.RBS_DUCT_SYSTEM_TYPE_PARAM` of a neighbour; never hard-code names.
- After `BreakCurve`, both pieces have fresh connectors; any fitting at the break point must be created by you.

## Fittings
```python
doc.Create.NewElbowFitting(c1, c2)
doc.Create.NewTeeFitting(c_main1, c_main2, c_branch)   # third connector is the branch
doc.Create.NewTransitionFitting(c1, c2)
doc.Create.NewUnionFitting(c1, c2)
doc.Create.NewTakeoffFitting(c_branch, main_curve)
```
- The fitting family comes from the type's **routing preferences**. If the preference has no matching rule, or the segments are too short or the angle is impossible, these throw (`Autodesk.Revit.Exceptions.InvalidOperationException` / `ArgumentException`). Wrap each call, record the reason, and continue with the next.
- Do each fitting in its own `SubTransaction` inside the step's transaction so one failure rolls back only that fitting.
- Connectors to join must be coincident (or nearly) and facing each other; compute and check before calling.
- Probe with recipe `pipe_routing_prefs` in phase 2 so the spec knows which fittings will appear.

## Flow, velocity, pressure (calculated values)
| Value | Duct | Pipe |
|---|---|---|
| Flow | `RBS_DUCT_FLOW_PARAM` | `RBS_PIPE_FLOW_PARAM` |
| Velocity | `RBS_VELOCITY` | `RBS_PIPE_VELOCITY_PARAM` |
| Pressure drop | `RBS_PRESSURE_DROP` | `RBS_PIPE_PRESSUREDROP_PARAM` |
- These are empty or stale when the element has no system, the system's calculations are off, or the model hasn't regenerated (edge case M5). Check `el.MEPSystem is not None` and say in the report when values were unavailable.

## Units (projects may be metric or imperial)
Internal values are always feet (length), ft³/s (flow), and Revit's internal pressure/velocity units. Never hard-code display units.
```python
units = doc.GetUnits()
length_unit = units.GetFormatOptions(DB.SpecTypeId.Length).GetUnitTypeId()
mm = DB.UnitUtils.ConvertFromInternalUnits(value_ft, DB.UnitTypeId.Millimeters)   # fixed unit
shown = DB.UnitFormatUtils.Format(units, DB.SpecTypeId.Length, value_ft, False)    # as the project shows it
ok, value_ft = DB.UnitFormatUtils.TryParse(units, DB.SpecTypeId.Length, text)      # user input; out param -> tuple
```
- Spec ids: `SpecTypeId.Length`, `.AirFlow`, `.Flow` (piping), `.HvacVelocity`, `.PipingVelocity`, `.HvacPressure`, `.PipingPressure`.
- Report values with `UnitFormatUtils.Format` so metric users see mm and imperial users see feet-inches.
- Tolerances stay in internal feet (`mepalign_core.TOL`).

## Annotation
```python
tag = DB.IndependentTag.Create(doc, tag_type_id, view.Id, DB.Reference(el), False,
                               DB.TagOrientation.Horizontal, point)
spot = doc.Create.NewSpotElevation(view, ref, origin, bend, end, ref_pt, has_leader)
```
- Linked element: `DB.Reference(linked_el).CreateLinkReference(link_instance)` (edge case A4).
- 3D views must be locked (`view.IsLocked`) before tagging (A2).
- Skip elements already tagged in the view (A3): collect `IndependentTag`s in the view once, build a set of tagged element ids (`tag.GetTaggedLocalElementIds()`), check membership.
- Placement point: midpoint of the curve projected to the view plane; for vertical elements (A6) offset from the connector.
- Spot elevations need a reference to a face or edge: get it from geometry with `Options.ComputeReferences = True` and `View = view`.
- `smarttag_core` holds the existing tagging logic; reuse it.
