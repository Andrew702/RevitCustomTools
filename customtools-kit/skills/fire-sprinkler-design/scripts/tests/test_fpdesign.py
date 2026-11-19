"""Regression tests. Run: python -m pytest scripts/tests -q   (or: python scripts/tests/test_fpdesign.py)"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from fpdesign import data, design, highrise, hydraulics, layout, model, routing  # noqa: E402

SYS40 = dict(c=120.0, ids=data.SCH40_ID)


def _head(k=5.6, density=0.15, area=100.0):
    return dict(k=k, pmin=max(7.0, (density * area / k) ** 2))


def test_hazen_williams_value():
    # 100 gpm in 2" Sch 40 (ID 2.067), C=120 -> ~0.094 psi/ft (standard friction-loss tables)
    assert abs(data.friction_psi_per_ft(100, 2.067, 120) - 0.094) < 0.0005


def test_equivalent_length_c_factor():
    assert abs(data.equivalent_length_ft("tee", 2.0, data.SCH40_ID[2.0], 150) - 10 * 1.51) < 1e-6
    assert data.equivalent_length_ft("elbow90", 4.0, data.SCH40_ID[4.0], 120) == 10


def test_branch_line_hand_calc():
    """4-head branch, K5.6, 0.15 gpm/ft2 x 100 ft2, 10 ft spacing (1", 1-1/4", 1-1/4").
    Hand calculation: 65.31 gpm @ 10.37 psi at the cross-main connection."""
    net = routing.Net()
    n0 = net.add(30, 0, 10, "head", -1, 0, [], "riser", _head())
    n1 = net.add(20, 0, 10, "head", n0, 10, [], "branch", _head())
    n2 = net.add(10, 0, 10, "head", n1, 10, [], "branch", _head())
    n3 = net.add(0, 0, 10, "head", n2, 10, [], "branch", _head())
    hy = hydraulics.Hydraulics(net, SYS40)
    s = hy.sizes
    sidx = [0, s.index(1.25), s.index(1.25), s.index(1.0)]
    area = hy.prepare_area([n0, n1, n2, n3])
    P, Q, crit, _, _ = hy.tree_calc(area, sidx)
    assert abs(Q - 65.31) < 0.2 and abs(P - 10.37) < 0.05
    ex = hy.verify(area, sidx, P)
    assert abs(ex["q_root"] - Q) < 0.2 and abs(ex["press"][n3] - 7.17) < 0.02


def test_exact_solver_mass_balance_and_elevation():
    net = routing.Net()
    r = net.add(0, 0, 0, "riser", -1, 0, [], "riser")
    a = net.add(0, 0, 20, "cross", r, 20, ["elbow90"], "cross_main")     # 20 ft rise
    h1 = net.add(10, 0, 20, "head", a, 10, ["tee"], "branch", _head())
    h2 = net.add(20, 0, 20, "head", h1, 10, [], "branch", _head())
    hy = hydraulics.Hydraulics(net, SYS40)
    sidx = [0, 3, 0, 0]
    area = hy.prepare_area([h1, h2])
    P, Q, *_ = hy.tree_calc(area, sidx)
    ex = hy.verify(area, sidx, P)
    assert abs(sum(ex["head_q"].values()) - ex["flow"][a]) < 1e-6
    # pressure at top of the rise = riser pressure - 0.433*20 - friction
    assert ex["press"][a] < ex["p_root"] - 0.433 * 20 + 1e-6
    assert all(ex["head_q"][h] >= hy.K[h] * math.sqrt(hy.pmin[h]) * (1 - 1e-4) for h in (h1, h2))


def test_rectangle_layout_minimum_heads():
    room = model.Room("Office", [(0, 0), (30, 0), (30, 20), (0, 20)], "light", 9.0,
                      rules=dict(data.HAZARDS["light"]))
    heads, rep = layout.layout_floor([room], dict(model.DEFAULT_SYSTEM))
    assert len(heads) == 4 and not rep[0]["issues"]


def test_lshape_layout_passes_checks():
    poly = [(0, 0), (40, 0), (40, 22), (16, 22), (16, 11), (0, 11)]
    room = model.Room("L-room", poly, "oh1", 9.0, rules=dict(data.HAZARDS["oh1"]))
    heads, rep = layout.layout_floor([room], dict(model.DEFAULT_SYSTEM))
    assert heads and not rep[0]["issues"], rep[0]["issues"]
    assert all(h["area"] <= 130 + 1e-6 and h["S"] <= 15 + 1e-6 and h["L"] <= 15 + 1e-6 for h in heads)


def test_pump_selection_envelops_demands():
    sup = dict(type="pump", suction_static_psi=5.0, churn_ratio=1.2, pump_efficiency=0.65)
    pts = [(500, 120), (750, 150)]
    pump = highrise.select_pump(pts, sup, 5.0)
    for q, p in pts:
        avail = 5.0 + pump["rated_psi"] * highrise.pump_shape(q / pump["rated_gpm"], 1.2)
        assert avail >= p + 5.0 - 1e-6
    assert pump["rated_gpm"] >= 750


def test_end_to_end_small_building():
    raw = {
        "project": {"name": "test", "units": "ft"},
        "optimization": {"ga_seconds": 1},
        "highrise": {"budgets_psi": [40, 60]},
        "floor_types": {"t": {"riser": [2, 2], "ceiling_height": 9, "rooms": [
            {"name": "Office", "polygon": [[0, 0], [60, 0], [60, 40], [0, 40]]},
            {"name": "Storage", "polygon": [[60, 0], [80, 0], [80, 40], [60, 40]]},
            {"name": "Lift shaft", "polygon": [[25, 15], [35, 15], [35, 25], [25, 25]], "hazard": "none"}]}},
        "floors": [{"repeat": {"type": "t", "prefix": "L", "from": 1, "to": 12,
                               "start_elevation": 0, "floor_height": 12}}],
    }
    proj = model.build_project(raw)
    out = design.run(proj, log=lambda *_: None)
    v, res = out["variants"]["t"], out["results"]["t"]
    assert res["feasible"]
    # every flowing sprinkler of every verified area meets its minimum
    for ai, ex in res["exact"].items():
        for f, q in ex["head_q"].items():
            assert q >= v.hy.K[f] * math.sqrt(v.hy.pmin[f]) * (1 - 1e-4)
    # no pipe crosses the lift shaft
    shaft = [r.polygon for r in v.rooms if r.no_pipe]
    for e in range(v.net.n):
        p = v.net.parent[e]
        if p >= 0:
            assert not routing._blocked((v.net.x[p], v.net.y[p]), (v.net.x[e], v.net.y[e]), shaft)
    # telescoping: no pipe smaller than its downstream pipes
    s = res["sidx"]
    for e in range(v.net.n):
        p = v.net.parent[e]
        if p > 0:
            assert s[p] >= s[e]
    assert out["building"]["zones"]


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
