"""Small numpy-only polygon toolkit (no shapely needed for the core engine)."""
import math

import numpy as np


def clean_polygon(poly, tol=1e-6):
    pts = [tuple(map(float, p[:2])) for p in poly]
    if len(pts) > 1 and math.dist(pts[0], pts[-1]) < tol:
        pts = pts[:-1]
    out = []
    for p in pts:
        if not out or math.dist(out[-1], p) > tol:
            out.append(p)
    # drop collinear vertices
    changed = True
    while changed and len(out) > 3:
        changed = False
        for i in range(len(out)):
            a, b, c = out[i - 1], out[i], out[(i + 1) % len(out)]
            cross = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
            if abs(cross) < tol * max(1.0, math.dist(a, c)):
                out.pop(i)
                changed = True
                break
    return out


def area(poly):
    p = np.asarray(poly)
    x, y = p[:, 0], p[:, 1]
    return 0.5 * abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


def bbox(poly):
    p = np.asarray(poly)
    return p[:, 0].min(), p[:, 1].min(), p[:, 0].max(), p[:, 1].max()


def is_axis_rectangle(poly, tol=1e-3):
    if len(poly) != 4:
        return False
    x0, y0, x1, y1 = bbox(poly)
    return all((abs(px - x0) < tol or abs(px - x1) < tol) and
               (abs(py - y0) < tol or abs(py - y1) < tol) for px, py in poly)


def _edges(poly):
    p = np.asarray(poly, dtype=float)
    return p, np.roll(p, -1, axis=0)


def points_in_polygon(pts, poly):
    pts = np.atleast_2d(np.asarray(pts, dtype=float))
    a, b = _edges(poly)
    x, y = pts[:, 0:1], pts[:, 1:2]
    ax, ay, bx, by = a[:, 0], a[:, 1], b[:, 0], b[:, 1]
    cond = (ay > y) != (by > y)
    with np.errstate(divide="ignore", invalid="ignore"):
        xint = ax + (y - ay) * (bx - ax) / (by - ay)
    hit = cond & (x < xint)
    return np.count_nonzero(hit, axis=1) % 2 == 1


def distance_to_boundary(pts, poly):
    pts = np.atleast_2d(np.asarray(pts, dtype=float))
    a, b = _edges(poly)
    ab = b - a
    ap = pts[:, None, :] - a[None, :, :]
    denom = np.maximum((ab ** 2).sum(axis=1), 1e-12)
    t = np.clip((ap * ab[None]).sum(axis=2) / denom, 0, 1)
    closest = a[None] + t[..., None] * ab[None]
    return np.sqrt(((pts[:, None, :] - closest) ** 2).sum(axis=2)).min(axis=1)


def ray_distance(p, poly, direction):
    """Distance from p along an axis direction ('+x','-x','+y','-y') to the boundary."""
    px, py = p
    best = math.inf
    for (ax, ay), (bx, by) in zip(poly, poly[1:] + poly[:1]):
        if direction in ("+x", "-x"):
            if (ay > py) == (by > py) or ay == by:
                continue
            xi = ax + (py - ay) * (bx - ax) / (by - ay)
            d = xi - px if direction == "+x" else px - xi
        else:
            if (ax > px) == (bx > px) or ax == bx:
                continue
            yi = ay + (px - ax) * (by - ay) / (bx - ax)
            d = yi - py if direction == "+y" else py - yi
        if d >= -1e-9:
            best = min(best, max(d, 0.0))
    return best


def segments_cross_boundary(p, qs, poly, eps=1e-7):
    """For segments p->q (q in qs) return True where the segment properly crosses
    a polygon edge (i.e. passes through a wall). Vectorised over qs and edges."""
    qs = np.atleast_2d(np.asarray(qs, dtype=float))
    a, b = _edges(poly)
    p = np.asarray(p, dtype=float)
    r = qs - p                      # (N,2)
    s = b - a                       # (E,2)
    denom = r[:, None, 0] * s[None, :, 1] - r[:, None, 1] * s[None, :, 0]
    qp = a[None, :, :] - p[None, None, :]
    with np.errstate(divide="ignore", invalid="ignore"):
        t = (qp[..., 0] * s[None, :, 1] - qp[..., 1] * s[None, :, 0]) / denom
        u = (qp[..., 0] * r[:, None, 1] - qp[..., 1] * r[:, None, 0]) / denom
    hit = (np.abs(denom) > 1e-12) & (t > eps) & (t < 1 - eps) & (u > eps) & (u < 1 - eps)
    return hit.any(axis=1)


def sample_points(poly, step):
    x0, y0, x1, y1 = bbox(poly)
    xs = np.arange(x0 + step / 2, x1, step)
    ys = np.arange(y0 + step / 2, y1, step)
    if len(xs) == 0 or len(ys) == 0:
        return np.empty((0, 2))
    gx, gy = np.meshgrid(xs, ys)
    pts = np.column_stack([gx.ravel(), gy.ravel()])
    return pts[points_in_polygon(pts, poly)]


def interior_point(poly, step=None):
    """A point well inside the polygon (approximate pole of inaccessibility)."""
    x0, y0, x1, y1 = bbox(poly)
    step = step or max(min(x1 - x0, y1 - y0) / 20.0, 0.05)
    pts = sample_points(poly, step)
    if len(pts) == 0:
        return ((x0 + x1) / 2, (y0 + y1) / 2)
    d = distance_to_boundary(pts, poly)
    i = int(np.argmax(d))
    return float(pts[i, 0]), float(pts[i, 1])
