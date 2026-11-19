# -*- coding: utf-8 -*-
"""Candidate remote design areas (density/area method, NFPA 13 Ch. 19, 28).

Ported from the fire-sprinkler-design skill (scripts/fpdesign/areas.py).

For an anchor head with hazard h:
  n_b = ceil(1.2 sqrt(A_design) / S)   heads along its branch line
The area takes n_b heads on the anchor's branch line (nearest the anchor),
then heads from the neighbouring lines, until the summed coverage (S x L)
reaches A_design. Anchors: both ends of every branch line plus the end
heads of each hazard on every line. Every candidate is evaluated; the most
demanding governs.

net.rows: [{'y': across, 'heads': [node ids sorted by net.x]}] in the
branch frame (branch lines along x).
"""
from __future__ import division, print_function

import math


def candidate_areas(net, hazards):
    rows = [r for r in net.rows if r["heads"]]
    areas = {}
    for ri, row in enumerate(rows):
        hlist = row["heads"]
        anchors = set([hlist[0], hlist[-1]])
        by_hz = {}
        for i in hlist:
            by_hz.setdefault(net.head[i]["hazard"], []).append(i)
        for ids in by_hz.values():
            anchors.update((ids[0], ids[-1]))
        for a in sorted(anchors):
            ha = net.head[a]
            hz = hazards[ha["hazard"]]
            A = hz["area"]
            nb = max(1, int(math.ceil(1.2 * math.sqrt(A) / max(ha["S"], 1e-6) - 1e-9)))
            for direction in (1, -1):
                sel = _grow(net, rows, ri, a, A, nb, direction)
                key = frozenset(sel)
                if key not in areas:
                    areas[key] = dict(flowing=sel, anchor=a, hazard=ha["hazard"],
                                      design_area=A, density=hz["density"],
                                      N=len(sel), nb=nb, hose_gpm=hz["hose_gpm"],
                                      duration_min=hz["duration_min"])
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
    others.sort(key=lambda j: (0 if (rows[j]["y"] - y0) * direction > 0 else 1,
                               abs(rows[j]["y"] - y0)))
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
