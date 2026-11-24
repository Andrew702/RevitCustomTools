# -*- coding: utf-8 -*-
"""
Fire Pipe Schedule Sizer (NFPA 13 - Ordinary Hazard, No 3.5" Size)
pyRevit Pushbutton Script for Revit 2025
- Zero-Disconnect Sizing: Never disconnects Tees or Elbows from their pipes
- When diameter increases at a Tee: splits the smaller pipe after the Tee (PlumbingUtils.BreakCurve),
  assigns the large diameter to the extension piece after the Tee (so the Tee takes the large diameter
  and the large pipe extends past the Tee), and places a Reducer Pipe-to-Pipe after the extension
- Locks Tee branch orientation (especially for pipes > 50 mm) so Tees never flip opposite to sprinkler branches
- Places an IndependentTag without leader ONLY on pipes >= 1000 mm (skips short pipes)
"""

from __future__ import print_function

import math
from collections import deque

import ct_log

import clr
clr.AddReference("RevitAPI")
clr.AddReference("RevitAPIUI")

from Autodesk.Revit.DB import (
    BuiltInCategory,
    BuiltInParameter,
    ConnectorType,
    Domain,
    ElementId,
    ElementTransformUtils,
    FailureProcessingResult,
    FailureSeverity,
    FamilyInstance,
    FilteredElementCollector,
    IFailuresPreprocessor,
    IndependentTag,
    Line,
    LocationCurve,
    LocationPoint,
    MEPCurve,
    PartType,
    Reference,
    TagMode,
    TagOrientation,
    Transaction,
    TransactionGroup,
    ViewType,
    XYZ,
)
from Autodesk.Revit.DB.Plumbing import Pipe, PlumbingUtils
from Autodesk.Revit.DB.Mechanical import MechanicalFitting
from Autodesk.Revit.UI import TaskDialog
from Autodesk.Revit.UI.Selection import ISelectionFilter, ObjectType

uidoc = __revit__.ActiveUIDocument
doc = uidoc.Document
active_view = doc.ActiveView

# Minimum pipe length to get a Tag: 1000 mm (1.0 meter) -> skips short drops, arm-overs, and short pieces
MIN_PIPE_LENGTH_FOR_TAG_MM = 1000.0
MIN_PIPE_LENGTH_FOR_TAG_FEET = MIN_PIPE_LENGTH_FOR_TAG_MM / 304.8

# Minimum extension length of the large pipe past the Tee before placing the Reducer (~260 mm / 0.85 ft)
MIN_LARGE_PIPE_EXTENSION_AFTER_TEE_FEET = 0.85

# run log (logs/fire-pipe-sizer/), set in main(); counts for its summary
LOG = ct_log.RunLog(u"Fire Pipe Sizer", on=False)
STATS = {"red_ok": 0, "red_failed": [], "split_failed": []}


def _mm(feet):
    return feet * 304.8


def get_id_val(element_id):
    return element_id.Value          # Revit 2025: ElementId.Value (Int64)


def is_sprinkler(el):
    return el is not None and el.Category is not None and get_id_val(el.Category.Id) == int(BuiltInCategory.OST_Sprinklers)


def is_pipe_fitting(el):
    return el is not None and el.Category is not None and get_id_val(el.Category.Id) == int(BuiltInCategory.OST_PipeFitting)


def is_transition_fitting(el):
    if not isinstance(el, FamilyInstance) or not is_pipe_fitting(el):
        return False
    mep_model = el.MEPModel
    if isinstance(mep_model, MechanicalFitting):
        return mep_model.PartType == PartType.Transition
    return False


class FireNetworkSelectionFilter(ISelectionFilter):
    def AllowElement(self, elem):
        if elem is None or elem.Category is None:
            return False
        cid = get_id_val(elem.Category.Id)
        return cid in (
            int(BuiltInCategory.OST_Sprinklers),
            int(BuiltInCategory.OST_PipeCurves),
            int(BuiltInCategory.OST_PipeFitting),
        )

    def AllowReference(self, reference, position):
        return False


class PipeSizingWarningSwallower(IFailuresPreprocessor):
    def PreprocessFailures(self, failuresAccessor):
        failures = failuresAccessor.GetFailureMessages()
        for f in failures:
            if f.GetSeverity() == FailureSeverity.Warning:
                failuresAccessor.DeleteWarning(f)
        return FailureProcessingResult.Continue


def get_ordinary_hazard_diameter_inches(sprinkler_count):
    if sprinkler_count <= 2:
        return 1.0
    elif sprinkler_count == 3:
        return 1.25
    elif sprinkler_count <= 5:
        return 1.5
    elif sprinkler_count <= 10:
        return 2.0
    elif sprinkler_count <= 20:
        return 2.5
    elif sprinkler_count <= 40:
        return 3.0
    elif sprinkler_count <= 100:
        return 4.0  # Jumps directly to 4" (no 3.5")
    elif sprinkler_count <= 160:
        return 5.0
    else:
        return 6.0


def snap_to_pipe_segment_size(pipe, target_feet):
    segment = pipe.PipeSegment
    if segment is None:
        return target_feet
    sizes = segment.GetSizes()
    if not sizes:
        return target_feet

    best_nominal = target_feet
    min_diff = 999.0
    for sz in sizes:
        diff = abs(sz.NominalDiameter - target_feet)
        if diff < min_diff:
            min_diff = diff
            best_nominal = sz.NominalDiameter

    return best_nominal if min_diff < 0.02 else target_feet


def get_element_connectors(el):
    conns = []
    conn_set = None
    if isinstance(el, MEPCurve):
        if el.ConnectorManager:
            conn_set = el.ConnectorManager.Connectors
    elif isinstance(el, FamilyInstance):
        if el.MEPModel and el.MEPModel.ConnectorManager:
            conn_set = el.MEPModel.ConnectorManager.Connectors

    if conn_set:
        for c in conn_set:
            if c.Domain == Domain.DomainPiping:
                conns.append(c)
    return conns


def build_adjacency_graph(selected_elements, selected_id_set):
    adjacency = {}
    for el in selected_elements:
        eid = get_id_val(el.Id)
        if eid not in adjacency:
            adjacency[eid] = []

        for conn in get_element_connectors(el):
            if not conn.IsConnected:
                continue
            for ref_conn in conn.AllRefs:
                if ref_conn.Owner is None:
                    continue
                if ref_conn.ConnectorType not in (ConnectorType.End, ConnectorType.Curve, ConnectorType.Physical):
                    continue
                nid = get_id_val(ref_conn.Owner.Id)
                if nid != eid and nid in selected_id_set:
                    if nid not in adjacency[eid]:
                        adjacency[eid].append(nid)
    return adjacency


def find_network_root(selected_elements, selected_id_set):
    for el in selected_elements:
        if is_sprinkler(el):
            continue
        for conn in get_element_connectors(el):
            if not conn.IsConnected:
                continue
            for ref_conn in conn.AllRefs:
                if ref_conn.Owner is None or get_id_val(ref_conn.Owner.Id) == get_id_val(el.Id):
                    continue
                if isinstance(ref_conn.Owner, (Pipe, FamilyInstance)):
                    if get_id_val(ref_conn.Owner.Id) not in selected_id_set:
                        return get_id_val(el.Id)

    for el in selected_elements:
        if isinstance(el, Pipe):
            for conn in get_element_connectors(el):
                if conn.ConnectorType == ConnectorType.End and not conn.IsConnected:
                    return get_id_val(el.Id)

    pipes = [el for el in selected_elements if isinstance(el, Pipe)]
    if pipes:
        pipes.sort(key=lambda p: p.Diameter, reverse=True)
        return get_id_val(pipes[0].Id)

    return get_id_val(selected_elements[0].Id)


def build_directed_tree(root_id, adjacency):
    visited = set([root_id])
    queue = deque([root_id])
    parent_map = {root_id: None}
    children_map = {}
    bfs_order = []

    while queue:
        curr = queue.popleft()
        bfs_order.append(curr)
        children_map[curr] = []

        for nbr in adjacency.get(curr, []):
            if nbr not in visited:
                visited.add(nbr)
                parent_map[nbr] = curr
                children_map[curr].append(nbr)
                queue.append(nbr)

    return parent_map, children_map, bfs_order


def calculate_cumulative_sprinklers(bfs_order, children_map, element_map):
    counts = {}
    for eid in reversed(bfs_order):
        el = element_map[eid]
        total = 1 if is_sprinkler(el) else 0
        for child_id in children_map.get(eid, []):
            total += counts.get(child_id, 0)
        counts[eid] = total
    return counts


def set_pipe_diameter_safe(pipe, diam_feet):
    if pipe is None or not pipe.IsValidObject:
        return
    p = pipe.get_Parameter(BuiltInParameter.RBS_PIPE_DIAMETER_PARAM)
    if p and not p.IsReadOnly and abs(p.AsDouble() - diam_feet) > 1e-4:
        p.Set(diam_feet)


def get_directly_connected_pipe(fitting_conn):
    if not fitting_conn.IsConnected:
        return None, None
    for ref_conn in fitting_conn.AllRefs:
        if isinstance(ref_conn.Owner, Pipe) and get_id_val(ref_conn.Owner.Id) != get_id_val(fitting_conn.Owner.Id):
            return ref_conn.Owner, ref_conn
    return None, None


def get_connected_pipe_through_optional_transition(fitting_conn):
    if not fitting_conn.IsConnected:
        return None, None
    for ref_conn in fitting_conn.AllRefs:
        if ref_conn.Owner is None or get_id_val(ref_conn.Owner.Id) == get_id_val(fitting_conn.Owner.Id):
            continue
        if isinstance(ref_conn.Owner, Pipe):
            return ref_conn.Owner, ref_conn
        if isinstance(ref_conn.Owner, FamilyInstance) and is_transition_fitting(ref_conn.Owner):
            for trans_conn in get_element_connectors(ref_conn.Owner):
                if trans_conn.Id == ref_conn.Id or not trans_conn.IsConnected:
                    continue
                for other_ref in trans_conn.AllRefs:
                    if isinstance(other_ref.Owner, Pipe):
                        return other_ref.Owner, other_ref
    return None, None


def try_find_collinear_run_pair(connectors):
    n = len(connectors)
    for i in range(n):
        for j in range(i + 1, n):
            d1 = connectors[i].CoordinateSystem.BasisZ
            d2 = connectors[j].CoordinateSystem.BasisZ
            if d1.DotProduct(d2) < -0.95:
                return connectors[i], connectors[j]
    return None, None


def get_tee_branch_connector(tee):
    conns = get_element_connectors(tee)
    run1, run2 = try_find_collinear_run_pair(conns)
    if run1 is None or run2 is None:
        return None
    for c in conns:
        if c != run1 and c != run2:
            return c
    return None


def get_true_branch_direction(tee_center, branch_conn, branch_pipe):
    if branch_pipe is not None and isinstance(branch_pipe.Location, LocationCurve) and isinstance(branch_pipe.Location.Curve, Line):
        line = branch_pipe.Location.Curve
        p0 = line.GetEndPoint(0)
        p1 = line.GetEndPoint(1)
        far_end = p0 if p0.DistanceTo(tee_center) >= p1.DistanceTo(tee_center) else p1
        vec = far_end - tee_center
        if not vec.IsZeroLength():
            return vec.Normalize()
    return branch_conn.CoordinateSystem.BasisZ.Normalize()


def get_pipe_midpoint(pipe):
    if isinstance(pipe.Location, LocationCurve) and pipe.Location.Curve is not None:
        c = pipe.Location.Curve
        return (c.GetEndPoint(0) + c.GetEndPoint(1)) * 0.5
    return XYZ.Zero


def find_closest_end_connector(pipe, target_pt):
    best = None
    min_dist = 999999.0
    for c in get_element_connectors(pipe):
        if c.ConnectorType != ConnectorType.End:
            continue
        d = c.Origin.DistanceTo(target_pt)
        if d < min_dist:
            min_dist = d
            best = c
    return best


def is_short_pipe_already_ending_at_transition(pipe, tee_conn):
    if not isinstance(pipe.Location, LocationCurve) or pipe.Location.Curve is None:
        return False, None
    if pipe.Location.Curve.Length > 2.0:
        return False, None

    for c in get_element_connectors(pipe):
        if c.Origin.DistanceTo(tee_conn.Origin) < 0.05:
            continue
        if not c.IsConnected:
            continue
        for ref_conn in c.AllRefs:
            if isinstance(ref_conn.Owner, FamilyInstance) and is_transition_fitting(ref_conn.Owner):
                for tc in get_element_connectors(ref_conn.Owner):
                    if tc.Id == ref_conn.Id or not tc.IsConnected:
                        continue
                    for other_ref in tc.AllRefs:
                        if isinstance(other_ref.Owner, Pipe) and get_id_val(other_ref.Owner.Id) != get_id_val(pipe.Id):
                            return True, other_ref.Owner
                return True, None
    return False, None


def try_split_pipe_after_tee(smaller_run_pipe, tee_small_run_conn, large_diam_feet):
    if not isinstance(smaller_run_pipe.Location, LocationCurve) or not isinstance(smaller_run_pipe.Location.Curve, Line):
        return None, None, None

    line = smaller_run_pipe.Location.Curve
    p0 = line.GetEndPoint(0)
    p1 = line.GetEndPoint(1)
    pipe_len = p0.DistanceTo(p1)

    desired_ext = max(MIN_LARGE_PIPE_EXTENSION_AFTER_TEE_FEET, large_diam_feet * 3.0)
    if pipe_len < desired_ext * 1.8:
        if pipe_len > 0.7:
            desired_ext = pipe_len * 0.42
        else:
            return None, None, None

    tee_origin = tee_small_run_conn.Origin
    p0_near = p0.DistanceTo(tee_origin) <= p1.DistanceTo(tee_origin)
    pt_near = p0 if p0_near else p1
    pt_far = p1 if p0_near else p0

    dir_vec = (pt_far - pt_near).Normalize()
    split_pt = pt_near + dir_vec * desired_ext

    try:
        new_pipe_id = PlumbingUtils.BreakCurve(doc, smaller_run_pipe.Id, split_pt)
        if new_pipe_id is None or new_pipe_id == ElementId.InvalidElementId:
            return None, None, None

        pipe_a = smaller_run_pipe
        pipe_b = doc.GetElement(new_pipe_id)
        if not isinstance(pipe_b, Pipe):
            return None, None, None

        mid_a = get_pipe_midpoint(pipe_a)
        mid_b = get_pipe_midpoint(pipe_b)

        if mid_a.DistanceTo(pt_near) <= mid_b.DistanceTo(pt_near):
            ext_pipe, rem_pipe = pipe_a, pipe_b
        else:
            ext_pipe, rem_pipe = pipe_b, pipe_a

        ext_tee_conn = find_closest_end_connector(ext_pipe, tee_origin)
        if ext_tee_conn is not None and not tee_small_run_conn.IsConnectedTo(ext_tee_conn):
            try:
                tee_small_run_conn.ConnectTo(ext_tee_conn)
            except Exception:
                pass

        return ext_pipe, rem_pipe, split_pt
    except Exception:
        return None, None, None


def ensure_tee_ports_connected(snap):
    tee = snap["tee"]
    if tee is None or not tee.IsValidObject:
        return
    conns = get_element_connectors(tee)
    run1, run2 = try_find_collinear_run_pair(conns)
    if run1 is None or run2 is None:
        return
    branch_conn = get_tee_branch_connector(tee)

    run_pipes = [snap["run_pipe1"], snap["run_pipe2"]]
    for r_conn in (run1, run2):
        if r_conn.IsConnected:
            continue
        for rp in run_pipes:
            if rp is None or not rp.IsValidObject:
                continue
            p_conn = find_closest_end_connector(rp, r_conn.Origin)
            if p_conn is not None and not p_conn.IsConnected and p_conn.Origin.DistanceTo(r_conn.Origin) < 1.0:
                try:
                    r_conn.ConnectTo(p_conn)
                    break
                except Exception:
                    pass

    if branch_conn is not None and not branch_conn.IsConnected and snap["branch_pipe"] is not None and snap["branch_pipe"].IsValidObject:
        b_conn = find_closest_end_connector(snap["branch_pipe"], branch_conn.Origin)
        if b_conn is not None and not b_conn.IsConnected and b_conn.Origin.DistanceTo(branch_conn.Origin) < 1.5:
            try:
                branch_conn.ConnectTo(b_conn)
            except Exception:
                pass


def fix_flipped_tee_if_needed(snap):
    tee = snap["tee"]
    true_branch_dir = snap["true_branch_dir"]
    if tee is None or not tee.IsValidObject or true_branch_dir is None:
        return

    branch_conn = get_tee_branch_connector(tee)
    if branch_conn is None:
        return

    curr_dir = branch_conn.CoordinateSystem.BasisZ.Normalize()
    if curr_dir.DotProduct(true_branch_dir) >= 0.1:
        return

    # Attempt 1: Native flipFacing
    if getattr(tee, "CanFlipFacing", False):
        try:
            tee.flipFacing()
            doc.Regenerate()
        except Exception:
            pass

    branch_conn = get_tee_branch_connector(tee)
    if branch_conn is not None and branch_conn.CoordinateSystem.BasisZ.Normalize().DotProduct(true_branch_dir) >= 0.1:
        ensure_tee_ports_connected(snap)
        return

    # Attempt 2: Rotate 180 degrees around the Run axis
    try:
        loc_pt = tee.Location.Point if isinstance(tee.Location, LocationPoint) else snap["tee_center"]
        run_axis = Line.CreateUnbound(loc_pt, snap["run_axis_dir"])
        ElementTransformUtils.RotateElement(doc, tee.Id, run_axis, math.pi)
        doc.Regenerate()
    except Exception:
        pass

    ensure_tee_ports_connected(snap)


def execute_connected_sizing_with_pipe_extension_and_reducers(element_map, target_pipe_diameters):
    tee_snapshots = []
    pending_splits = []
    already_split_pipes = set()

    all_tees = [
        el for el in element_map.values()
        if isinstance(el, FamilyInstance) and el.IsValidObject and is_pipe_fitting(el) and not is_transition_fitting(el)
    ]

    # Step 1: Inspect all Tees, record true branch direction, and split smaller downstream run pipes
    for fitting in all_tees:
        conns = get_element_connectors(fitting)
        if len(conns) < 3:
            continue
        run1, run2 = try_find_collinear_run_pair(conns)
        if run1 is None or run2 is None:
            continue
        branch_conn = get_tee_branch_connector(fitting)
        if branch_conn is None:
            continue

        run_pipe1, _ = get_directly_connected_pipe(run1)
        run_pipe2, _ = get_directly_connected_pipe(run2)
        branch_pipe, _ = get_connected_pipe_through_optional_transition(branch_conn)

        if run_pipe1 is None or run_pipe2 is None:
            continue

        id1 = get_id_val(run_pipe1.Id)
        id2 = get_id_val(run_pipe2.Id)
        diam1 = target_pipe_diameters.get(id1, run_pipe1.Diameter)
        diam2 = target_pipe_diameters.get(id2, run_pipe2.Diameter)

        if branch_pipe is not None:
            branch_diam = target_pipe_diameters.get(get_id_val(branch_pipe.Id), branch_pipe.Diameter)
        else:
            branch_diam = min(diam1, diam2)

        max_run_diam = max(diam1, diam2)
        min_run_diam = min(diam1, diam2)

        tee_center = fitting.Location.Point if isinstance(fitting.Location, LocationPoint) else branch_conn.Origin
        run_axis_dir = run1.CoordinateSystem.BasisZ.Normalize()
        if run_axis_dir.IsZeroLength():
            run_axis_dir = (run1.Origin - run2.Origin).Normalize()

        true_branch_dir = get_true_branch_direction(tee_center, branch_conn, branch_pipe)

        final_run_pipe1 = run_pipe1
        final_run_pipe2 = run_pipe2

        if max_run_diam - min_run_diam > 1e-4:
            smaller_run_pipe = run_pipe1 if diam1 < diam2 else run_pipe2
            tee_small_run_conn = run1 if diam1 < diam2 else run2
            smaller_id = get_id_val(smaller_run_pipe.Id)

            already_short, next_small_pipe = is_short_pipe_already_ending_at_transition(smaller_run_pipe, tee_small_run_conn)
            if already_short:
                LOG(u"tee {}: run {:.0f}/{:.0f} mm: pipe {} already ends at a reducer: "
                    u"set to {:.0f} mm", get_id_val(fitting.Id), _mm(diam1), _mm(diam2),
                    smaller_id, _mm(max_run_diam))
                target_pipe_diameters[smaller_id] = max_run_diam
                if next_small_pipe is not None:
                    target_pipe_diameters[get_id_val(next_small_pipe.Id)] = min_run_diam
            elif smaller_id not in already_split_pipes:
                ext_pipe, rem_pipe, split_pt = try_split_pipe_after_tee(
                    smaller_run_pipe, tee_small_run_conn, max_run_diam
                )
                LOG(u"tee {}: run {:.0f}/{:.0f} mm: split smaller pipe {} -> {}",
                    get_id_val(fitting.Id), _mm(diam1), _mm(diam2), smaller_id,
                    u"ext {} + rest {}".format(get_id_val(ext_pipe.Id), get_id_val(rem_pipe.Id))
                    if ext_pipe is not None and rem_pipe is not None else u"FAILED (not split)")
                if ext_pipe is None or rem_pipe is None:
                    STATS["split_failed"].append(get_id_val(fitting.Id))
                if ext_pipe is not None and rem_pipe is not None:
                    ext_id = get_id_val(ext_pipe.Id)
                    rem_id = get_id_val(rem_pipe.Id)
                    already_split_pipes.add(smaller_id)
                    already_split_pipes.add(ext_id)
                    already_split_pipes.add(rem_id)

                    element_map[ext_id] = ext_pipe
                    element_map[rem_id] = rem_pipe

                    target_pipe_diameters[ext_id] = max_run_diam
                    target_pipe_diameters[rem_id] = min_run_diam

                    if smaller_run_pipe == run_pipe1:
                        final_run_pipe1 = ext_pipe
                    else:
                        final_run_pipe2 = ext_pipe

                    pending_splits.append({
                        "ext_pipe": ext_pipe,
                        "rem_pipe": rem_pipe,
                        "split_pt": split_pt,
                        "large_diam": max_run_diam,
                        "small_diam": min_run_diam,
                    })

        tee_snapshots.append({
            "tee": fitting,
            "tee_center": tee_center,
            "run_axis_dir": run_axis_dir,
            "true_branch_dir": true_branch_dir,
            "run_pipe1": final_run_pipe1,
            "run_pipe2": final_run_pipe2,
            "branch_pipe": branch_pipe,
            "target_run_diam": max_run_diam,
            "target_branch_diam": branch_diam,
        })

    doc.Regenerate()

    # Step 2: Resize all pipes without disconnecting any fitting
    for pid, target_diam in list(target_pipe_diameters.items()):
        el = element_map.get(pid)
        if isinstance(el, Pipe) and el.IsValidObject:
            set_pipe_diameter_safe(el, target_diam)

    for snap in tee_snapshots:
        tee = snap["tee"]
        if tee is None or not tee.IsValidObject:
            continue
        conns = get_element_connectors(tee)
        r1, r2 = try_find_collinear_run_pair(conns)
        b_conn = get_tee_branch_connector(tee)
        if r1 and r2:
            try:
                r1.Radius = snap["target_run_diam"] * 0.5
            except Exception:
                pass
            try:
                r2.Radius = snap["target_run_diam"] * 0.5
            except Exception:
                pass
        if b_conn:
            try:
                b_conn.Radius = snap["target_branch_diam"] * 0.5
            except Exception:
                pass

    doc.Regenerate()

    # Step 3: Verify Tees (especially > 50 mm pipes) for branch orientation and branch reducer needs
    for snap in tee_snapshots:
        tee = snap["tee"]
        if tee is None or not tee.IsValidObject:
            continue

        fix_flipped_tee_if_needed(snap)

        conns = get_element_connectors(tee)
        r1, r2 = try_find_collinear_run_pair(conns)
        b_conn = get_tee_branch_connector(tee)
        if r1 is None or b_conn is None:
            continue

        run_sized_ok = abs(r1.Radius * 2.0 - snap["target_run_diam"]) < 0.005
        branch_pipe = snap["branch_pipe"]

        if (not run_sized_ok) and branch_pipe is not None and branch_pipe.IsValidObject and (snap["target_run_diam"] > snap["target_branch_diam"] + 1e-4):
            b_stub, b_rem, b_split_pt = try_split_pipe_after_tee(
                branch_pipe, b_conn, snap["target_run_diam"]
            )
            LOG(u"tee {}: run port refused {:.0f} mm: branch {} split for a stub -> {}",
                get_id_val(tee.Id), _mm(snap["target_run_diam"]), get_id_val(branch_pipe.Id),
                u"done" if b_stub is not None and b_rem is not None else u"FAILED")
            if b_stub is not None and b_rem is not None:
                stub_id = get_id_val(b_stub.Id)
                rem_id = get_id_val(b_rem.Id)
                element_map[stub_id] = b_stub
                element_map[rem_id] = b_rem
                target_pipe_diameters[stub_id] = snap["target_run_diam"]
                target_pipe_diameters[rem_id] = snap["target_branch_diam"]

                set_pipe_diameter_safe(b_stub, snap["target_run_diam"])
                set_pipe_diameter_safe(b_rem, snap["target_branch_diam"])
                set_pipe_diameter_safe(snap["run_pipe1"], snap["target_run_diam"])
                set_pipe_diameter_safe(snap["run_pipe2"], snap["target_run_diam"])

                try:
                    r1.Radius = snap["target_run_diam"] * 0.5
                except Exception:
                    pass
                try:
                    r2.Radius = snap["target_run_diam"] * 0.5
                except Exception:
                    pass
                try:
                    b_conn.Radius = snap["target_run_diam"] * 0.5
                except Exception:
                    pass

                snap["branch_pipe"] = b_stub
                pending_splits.append({
                    "ext_pipe": b_stub,
                    "rem_pipe": b_rem,
                    "split_pt": b_split_pt,
                    "large_diam": snap["target_run_diam"],
                    "small_diam": snap["target_branch_diam"],
                })

        fix_flipped_tee_if_needed(snap)
        ensure_tee_ports_connected(snap)

    doc.Regenerate()

    # Step 4: Place Reducers (Pipe-to-Pipe) at each split point after the Tee extension
    for sp in pending_splits:
        ext_p = sp["ext_pipe"]
        rem_p = sp["rem_pipe"]
        if ext_p is None or not ext_p.IsValidObject or rem_p is None or not rem_p.IsValidObject:
            continue

        set_pipe_diameter_safe(ext_p, sp["large_diam"])
        set_pipe_diameter_safe(rem_p, sp["small_diam"])

        c_large = find_closest_end_connector(ext_p, sp["split_pt"])
        c_small = find_closest_end_connector(rem_p, sp["split_pt"])
        if c_large is not None and c_small is not None and not c_large.IsConnected and not c_small.IsConnected:
            try:
                red = doc.Create.NewTransitionFitting(c_large, c_small)
                STATS["red_ok"] += 1
                LOG(u"reducer {} {:.0f}->{:.0f} mm between {} and {}",
                    get_id_val(red.Id) if red is not None else u"-", _mm(sp["large_diam"]),
                    _mm(sp["small_diam"]), get_id_val(ext_p.Id), get_id_val(rem_p.Id))
            except Exception as ex:
                STATS["red_failed"].append(get_id_val(ext_p.Id))
                LOG(u"reducer {:.0f}->{:.0f} mm between {} and {}: FAILED: {}",
                    _mm(sp["large_diam"]), _mm(sp["small_diam"]), get_id_val(ext_p.Id),
                    get_id_val(rem_p.Id), ex)
        else:
            LOG(u"reducer between {} and {}: skipped (ends missing or already connected)",
                get_id_val(ext_p.Id), get_id_val(rem_p.Id))

    doc.Regenerate()

    # Step 5: Final orientation verification on all Tees
    for snap in tee_snapshots:
        fix_flipped_tee_if_needed(snap)


def tag_sized_pipes_without_leader(element_map, target_pipe_diameters):
    sized_pipe_ids = set(target_pipe_diameters.keys())
    collector = FilteredElementCollector(doc, active_view.Id).OfClass(IndependentTag)

    for existing_tag in list(collector):
        try:
            tagged_ids = existing_tag.GetTaggedLocalElementIds()
            if any(get_id_val(tid) in sized_pipe_ids for tid in tagged_ids):
                doc.Delete(existing_tag.Id)
        except Exception:
            pass

    created_tags = 0
    for pid in target_pipe_diameters.keys():
        pipe = element_map.get(pid)
        if not isinstance(pipe, Pipe) or not pipe.IsValidObject:
            continue
        loc = pipe.Location
        if not isinstance(loc, LocationCurve) or loc.Curve is None:
            continue
        curve = loc.Curve

        # Skip any short pipe (< 1000 mm / 1.0 meter), including the extension pieces after Tees
        if curve.Length < MIN_PIPE_LENGTH_FOR_TAG_FEET:
            continue

        start_pt = curve.GetEndPoint(0)
        end_pt = curve.GetEndPoint(1)
        direction = (end_pt - start_pt).Normalize()

        if abs(direction.Z) > 0.95 and active_view.ViewType in (ViewType.FloorPlan, ViewType.CeilingPlan):
            continue

        mid_pt = (start_pt + end_pt) * 0.5
        pipe_ref = Reference(pipe)

        try:
            tag = IndependentTag.Create(
                doc,
                active_view.Id,
                pipe_ref,
                False,
                TagMode.TM_ADDBY_CATEGORY,
                TagOrientation.Horizontal,
                mid_pt,
            )
            if tag is not None:
                tag.HasLeader = False
                created_tags += 1
        except Exception:
            pass

    return created_tags


def main():
    if active_view.ViewType == ViewType.ThreeD and not getattr(active_view, "IsLocked", False):
        TaskDialog.Show(
            "تنبيه - Fire Pipe Sizer",
            "يرجى تشغيل الأداة داخل مسقط أفقي (Floor Plan / Ceiling Plan) أو منظور ثلاثي الأبعاد مقفول (Locked 3D View) لوضع الـ Tags بشكل صحيح.",
        )
        return

    sel_filter = FireNetworkSelectionFilter()
    selected_ids = uidoc.Selection.GetElementIds()
    selected_elements = []

    if selected_ids and len(selected_ids) > 0:
        for eid in selected_ids:
            el = doc.GetElement(eid)
            if el is not None and sel_filter.AllowElement(el):
                selected_elements.append(el)

    if not selected_elements:
        try:
            picked_refs = uidoc.Selection.PickObjects(
                ObjectType.Element,
                sel_filter,
                "حدد الرشاشات والمواسير والـ Fittings المتصلة بها ثم اضغط Finish",
            )
            for r in picked_refs:
                el = doc.GetElement(r)
                if el is not None:
                    selected_elements.append(el)
        except Exception:
            return

    if not selected_elements:
        return

    sprinkler_total = sum(1 for e in selected_elements if is_sprinkler(e))
    pipe_total = sum(1 for e in selected_elements if isinstance(e, Pipe))

    if sprinkler_total == 0 or pipe_total == 0:
        TaskDialog.Show(
            "تنبيه - Fire Pipe Sizer",
            "يجب أن يحتوي التحديد على رشاش واحد وماسورة واحدة على الأقل.",
        )
        return

    global LOG
    LOG = ct_log.RunLog(u"Fire Pipe Sizer", u"Fire Pipe Sizer (OH schedule)")
    STATS["red_ok"] = 0
    STATS["red_failed"] = []
    STATS["split_failed"] = []
    try:
        _size_and_tag(selected_elements, sprinkler_total, pipe_total)
    except Exception:
        LOG.exc(u"main")
        raise
    finally:
        LOG.close()


def _size_and_tag(selected_elements, sprinkler_total, pipe_total):
    LOG(u"run: doc '{}', view '{}'; selected {} element(s): {} sprinkler(s), {} pipe(s)",
        doc.Title, active_view.Name, len(selected_elements), sprinkler_total, pipe_total)
    selected_id_set = set(get_id_val(e.Id) for e in selected_elements)
    element_map = {get_id_val(e.Id): e for e in selected_elements}
    adjacency = build_adjacency_graph(selected_elements, selected_id_set)
    root_id = find_network_root(selected_elements, selected_id_set)

    parent_map, children_map, bfs_order = build_directed_tree(root_id, adjacency)
    cumulative_sprinklers = calculate_cumulative_sprinklers(bfs_order, children_map, element_map)
    LOG(u"network: root {}, {} element(s) reached, {} head(s) below the root", root_id,
        len(bfs_order), cumulative_sprinklers.get(root_id, 0))

    target_pipe_diameters = {}
    sizes = []
    for eid, el in element_map.items():
        if isinstance(el, Pipe):
            count = cumulative_sprinklers.get(eid, 0)
            if count > 0:
                raw_feet = get_ordinary_hazard_diameter_inches(count) / 12.0
                target_pipe_diameters[eid] = snap_to_pipe_segment_size(el, raw_feet)
                if abs(target_pipe_diameters[eid] - el.Diameter) > 1e-4:
                    sizes.append(u"{} {}h {:.0f}->{:.0f}".format(
                        eid, count, _mm(el.Diameter), _mm(target_pipe_diameters[eid])))
    LOG(u"sizes: {} pipe(s) sized, {} change(s){}", len(target_pipe_diameters), len(sizes),
        u": " + u"; ".join(sizes) if sizes else u"")
    LOG.section(u"model")

    tg = TransactionGroup(doc, "Fire Pipe Schedule Sizing & Tagging")
    tg.Start()

    try:
        t_size = Transaction(doc, "Resize Pipes, Extend Large Pipe Past Tee & Add Reducers")
        t_size.Start()

        fail_opts = t_size.GetFailureHandlingOptions()
        fail_opts.SetFailuresPreprocessor(PipeSizingWarningSwallower())
        t_size.SetFailureHandlingOptions(fail_opts)

        execute_connected_sizing_with_pipe_extension_and_reducers(element_map, target_pipe_diameters)

        doc.Regenerate()
        status = t_size.Commit()
        LOG(u"sizing transaction {}", status)

        t_tag = Transaction(doc, "Tag Sized Fire Pipes (Skip Short Pipes)")
        t_tag.Start()
        tagged_count = tag_sized_pipes_without_leader(element_map, target_pipe_diameters)
        status = t_tag.Commit()
        LOG(u"tags: {} placed (pipes >= {:.0f} mm long); transaction {}", tagged_count,
            MIN_PIPE_LENGTH_FOR_TAG_MM, status)

        tg.Assimilate()
        LOG.summary(u"result", u"sized {} pipe(s) ({} changed) for {} head(s); {} tag(s)",
                    len(target_pipe_diameters), len(sizes),
                    cumulative_sprinklers.get(root_id, sprinkler_total), tagged_count)
        LOG.summary(u"reducers", u"{} placed{}", STATS["red_ok"],
                    u", {} FAILED (after pipes {})".format(
                        len(STATS["red_failed"]), ct_log.ids(STATS["red_failed"]))
                    if STATS["red_failed"] else u"")
        if STATS["split_failed"]:
            LOG.summary(u"splits FAILED", u"at tees {}", ct_log.ids(STATS["split_failed"]))

        TaskDialog.Show(
            "تم الانتهاء - Fire Pipe Sizer",
            "تم حساب وتعديل الأقطار بنجاح (Ordinary Hazard - بدون 3.5 بوصة):\n"
            + "• إجمالي الرشاشات المحسوبة: {}\n".format(cumulative_sprinklers.get(root_id, sprinkler_total))
            + "• عدد المواسير التي تم ضبط مقاسها: {}\n".format(len(target_pipe_diameters))
            + "• عدد الـ Tags الموضوعة (للمواسير الأكبر من {} مم): {}".format(int(MIN_PIPE_LENGTH_FOR_TAG_MM), tagged_count),
        )
    except Exception as ex:
        LOG.exc(u"sizing / tagging (group rolled back)")
        tg.RollBack()
        TaskDialog.Show("خطأ - Fire Pipe Sizer", "حدث خطأ أثناء التنفيذ:\n{}".format(str(ex)))


if __name__ == "__main__":
    main()
