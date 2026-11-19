"""Candidate remote design areas (density/area method, NFPA 13 Ch. 19 & 28).

For an anchor sprinkler with hazard h:
  n_b = ceil(1.2 * sqrt(A_design) / S)         sprinklers along the branch line
The area is grown rectangularly: n_b sprinklers on the anchor's branch line
(nearest the anchor), then n_b on each adjacent branch line, until the summed
protection areas (S x L) of the selected sprinklers reach A_design. (With
uniform spacing this equals N = ceil(A_design / A_s); with mixed coverages it
avoids over- or under-sized areas.)

Anchors: both ends of every branch line, plus the extreme sprinklers of each
hazard class on every line (so a small ordinary-hazard room inside a light-
hazard floor is also tried). Every candidate is evaluated and the
hydraulically most demanding one governs — the optimiser must satisfy all.
"""
import math


def candidate_areas(net, hazards):
    heads = {i for i in range(net.n) if net.head[i] is not None}
    rows = [r for r in net.rows if r["heads"]]
    areas = {}
    for ri, row in enumerate(rows):
        hlist = row["heads"]
        anchors = {hlist[0], hlist[-1]}
        by_hz = {}
        for i in hlist:
            by_hz.setdefault(net.head[i]["hazard"], []).append(i)
        for ids in by_hz.values():
            anchors.update((ids[0], ids[-1]))
        for a in anchors:
            ha = net.head[a]
            hz = hazards[ha["hazard"]]
            A = hz["area"]
            nb = max(1, math.ceil(1.2 * math.sqrt(A) / max(ha["S"], 1e-6) - 1e-9))
            for direction in (1, -1):
                sel = _grow(net, rows, ri, a, A, nb, direction)
                N = len(sel)
                key = frozenset(sel)
                if key not in areas:
                    areas[key] = dict(flowing=sel, anchor=a, hazard=ha["hazard"],
                                      design_area=A, density=hz["density"], N=N, nb=nb,
                                      hose_gpm=hz["hose_gpm"], duration_min=hz["duration_min"])
    return list(areas.values())


def _grow(net, rows, ri, anchor, A, nb, direction):
    row = rows[ri]["heads"]
    xa = net.x[anchor]
    sel, covered = [], 0.0
    for i in sorted(row, key=lambda i: (abs(net.x[i] - xa), i))[:nb]:
        if covered >= A - 1e-6:
            break
        sel.append(i)
        covered += net.head[i]["area"]
    first = list(sel)
    xr = (min(net.x[i] for i in first), max(net.x[i] for i in first))
    y0 = rows[ri]["y"]
    others = [j for j in range(len(rows)) if j != ri]
    # rows on the preferred side first (nearest first), then the other side
    others.sort(key=lambda j: (0 if (rows[j]["y"] - y0) * direction > 0 else 1, abs(rows[j]["y"] - y0)))
    for j in others:
        if covered >= A - 1e-6:
            break

        def dist(i):
            x = net.x[i]
            return 0.0 if xr[0] <= x <= xr[1] else min(abs(x - xr[0]), abs(x - xr[1]))
        cand = sorted(rows[j]["heads"], key=lambda i: (dist(i), abs(net.x[i] - xa)))
        for i in cand[:nb]:
            if covered >= A - 1e-6:
                break
            sel.append(i)
            covered += net.head[i]["area"]
    return sel
