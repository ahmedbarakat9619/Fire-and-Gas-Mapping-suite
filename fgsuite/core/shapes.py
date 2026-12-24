"""General 3D shapes and piping for the drawing workspace (local metres, z up).

* Pipe / tube RUNS: any 3D polyline (horizontal legs, risers, sloped legs) with an outside diameter and a bend
  radius; elbows are generated as real arcs (fillets) at the corners; tees / reducers are separate runs.
* ``trace_pipe``: one click on a double-line pipe -> the whole run is followed through elbows (concentric arcs or
  mitred corners), across fitting gaps (valves, flanges, tees) until it ends; the gaps are reported so they can be
  proposed as leak sources.
* ``centreline_chain``: one click on a single-line pipe (lines / polylines / arcs) -> its centre line up to the
  next branch (straight through tees).
* Shapes from any traced footprint: extrusion (prism), vertical cylinder, horizontal cylinder, sphere.
* Meshes (3DFACE / WebGL): swept tubes with mitred rings, spheres.
"""
from __future__ import annotations

import math

import numpy as np

# ============================================================================ small vector helpers


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _mul(a, k):
    return (a[0] * k, a[1] * k, a[2] * k)


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _norm(a):
    return math.sqrt(_dot(a, a))


def _unit(a):
    n = _norm(a)
    return (a[0] / n, a[1] / n, a[2] / n) if n > 1e-12 else (0.0, 0.0, 0.0)


def _p3(p, z=0.0):
    return (float(p[0]), float(p[1]), float(p[2]) if len(p) > 2 else float(z))


def clean_path(path, tol=1e-6):
    """3D points without consecutive duplicates."""
    out = []
    for p in path:
        q = _p3(p)
        if not out or _norm(_sub(q, out[-1])) > tol:
            out.append(q)
    return out


def path_length(path) -> float:
    P = clean_path(path)
    return sum(_norm(_sub(P[i + 1], P[i])) for i in range(len(P) - 1))


# ============================================================================ elbows (fillets)
def fillet_path(path, radius: float, seg_deg: float = 15.0, min_turn_deg: float = 20.0):
    """Replace each corner by a circular arc of the given (centre-line) bend radius, in the plane of the two legs.

    Corners turning less than ``min_turn_deg`` are left alone (already smooth, e.g. a traced arc); the tangent length
    is limited to half of the shorter adjacent leg so short legs never overlap."""
    P = clean_path(path)
    if radius <= 0 or len(P) < 3:
        return P
    out = [P[0]]
    for i in range(1, len(P) - 1):
        a, b, c = out[-1], P[i], P[i + 1]
        u, v = _unit(_sub(b, a)), _unit(_sub(c, b))
        cosang = max(-1.0, min(1.0, _dot(u, v)))
        turn = math.acos(cosang)
        if turn < math.radians(min_turn_deg) or turn > math.radians(179):
            out.append(b)
            continue
        la, lc = _norm(_sub(b, a)), _norm(_sub(c, b))
        t = radius * math.tan(turn / 2)
        t = min(t, la * 0.5 if i > 1 else la, lc * 0.5 if i < len(P) - 2 else lc)
        R = t / math.tan(turn / 2)
        p0 = _sub(b, _mul(u, t))
        p1 = _add(b, _mul(v, t))
        # arc centre: from p0 towards the inside of the bend
        w = _unit(_sub(v, u))  # bisector direction towards the inside
        k = _cross(u, v)
        nin = _unit(_cross(k, u))  # in-plane normal of leg 1, pointing to the inside
        if _dot(nin, w) < 0:
            nin = _mul(nin, -1)
        cen = _add(p0, _mul(nin, R))
        n = max(2, int(math.ceil(math.degrees(turn) / seg_deg)))
        r0 = _sub(p0, cen)
        r1 = _sub(p1, cen)
        for j in range(n + 1):
            s = j / n
            # slerp between r0 and r1 (same length R)
            ang = turn * s
            q = _add(_mul(r0, math.sin(turn - ang) / math.sin(turn)), _mul(r1, math.sin(ang) / math.sin(turn)))
            out.append(_add(cen, q))
    out.append(P[-1])
    return clean_path(out)


# ============================================================================ meshes
def tube_faces(path, r: float, F: list, n: int = 16, caps: bool = True):
    """Swept circular tube along a 3D polyline with mitred joints (no gaps, no overlaps)."""
    P = clean_path(path)
    if len(P) < 2 or r <= 0:
        return
    dirs = [_unit(_sub(P[i + 1], P[i])) for i in range(len(P) - 1)]
    # parallel-transported reference vector per leg
    ref = (0.0, 0.0, 1.0) if abs(dirs[0][2]) < 0.9 else (1.0, 0.0, 0.0)
    us = [_unit(_cross(dirs[0], ref))]
    for i in range(1, len(dirs)):
        a, b = dirs[i - 1], dirs[i]
        ax = _cross(a, b)
        u = us[-1]
        if _norm(ax) > 1e-9:
            u = _rot(u, _unit(ax), math.atan2(_norm(ax), _dot(a, b)))
        us.append(_unit(_sub(u, _mul(b, _dot(u, b)))))
    angs = [2 * math.pi * k / n for k in range(n)]
    rings = []
    for i, p in enumerate(P):
        leg = min(i, len(dirs) - 1) if i == 0 else i - 1
        d = dirs[leg]
        u = us[leg]
        w = _cross(d, u)
        if 0 < i < len(P) - 1:
            pn = _unit(_add(dirs[i - 1], dirs[i]))
            if _norm(pn) < 1e-9:
                pn = d
        else:
            pn = d
        den = _dot(d, pn)
        ring = []
        for a in angs:
            q = _add(p, _add(_mul(u, r * math.cos(a)), _mul(w, r * math.sin(a))))
            s = _dot(_sub(p, q), pn) / den if abs(den) > 1e-9 else 0.0
            ring.append(_add(q, _mul(d, s)))
        rings.append(ring)
    for i in range(len(rings) - 1):
        A, B = rings[i], rings[i + 1]
        for k in range(n):
            k2 = (k + 1) % n
            F.append((A[k], A[k2], B[k2], B[k]))
    if caps:  # both caps face outwards (the rings run counter-clockwise seen along the path)
        for k in range(n):
            F.append((P[0], rings[0][(k + 1) % n], rings[0][k]))
            F.append((P[-1], rings[-1][k], rings[-1][(k + 1) % n]))


def _rot(v, k, ang):
    """Rodrigues rotation of v about unit axis k."""
    c, s = math.cos(ang), math.sin(ang)
    return _add(_add(_mul(v, c), _mul(_cross(k, v), s)), _mul(k, _dot(k, v) * (1 - c)))


def sphere_faces(c, r: float, F: list, n: int = 12):
    c = _p3(c)
    if r <= 0:
        return
    m = n * 2
    for i in range(n):
        t0, t1 = math.pi * i / n - math.pi / 2, math.pi * (i + 1) / n - math.pi / 2
        for j in range(m):
            p0, p1 = 2 * math.pi * j / m, 2 * math.pi * (j + 1) / m

            def pt(t, p):
                return (c[0] + r * math.cos(t) * math.cos(p), c[1] + r * math.cos(t) * math.sin(p), c[2] + r * math.sin(t))
            a, b, cc, d = pt(t0, p0), pt(t0, p1), pt(t1, p1), pt(t1, p0)
            if i == 0:
                F.append((a, cc, d))
            elif i == n - 1:
                F.append((a, b, cc))
            else:
                F.append((a, b, cc, d))


# ============================================================================ plan outlines (footprints)
def run_outline(path, od: float, max_pts: int = 400):
    """Plan polygon of a run (both sides of the centre line, mitred) - for drawing and hit tests."""
    r = max(od / 2, 1e-4)
    P2 = []
    for p in clean_path(path):
        if not P2 or math.hypot(p[0] - P2[-1][0], p[1] - P2[-1][1]) > 1e-6:
            P2.append((p[0], p[1]))
    if len(P2) < 2:  # vertical riser: a circle
        x, y = P2[0] if P2 else (0.0, 0.0)
        return [(x + r * math.cos(t * math.pi / 12), y + r * math.sin(t * math.pi / 12)) for t in range(24)]
    if len(P2) > max_pts:
        step = len(P2) / max_pts
        P2 = [P2[int(i * step)] for i in range(max_pts)] + [P2[-1]]
    left, right = [], []
    for i, p in enumerate(P2):
        if i == 0:
            d = _u2(P2[1][0] - p[0], P2[1][1] - p[1])
            nrm = (-d[1], d[0])
            k = 1.0
        elif i == len(P2) - 1:
            d = _u2(p[0] - P2[i - 1][0], p[1] - P2[i - 1][1])
            nrm = (-d[1], d[0])
            k = 1.0
        else:
            d1 = _u2(p[0] - P2[i - 1][0], p[1] - P2[i - 1][1])
            d2 = _u2(P2[i + 1][0] - p[0], P2[i + 1][1] - p[1])
            n1, n2 = (-d1[1], d1[0]), (-d2[1], d2[0])
            nrm = _u2(n1[0] + n2[0], n1[1] + n2[1])
            if nrm == (0.0, 0.0):
                nrm = n1
            cosh = nrm[0] * n1[0] + nrm[1] * n1[1]
            k = 1.0 / max(cosh, 0.34)  # mitre, limited to ~3x
        left.append((p[0] + nrm[0] * r * k, p[1] + nrm[1] * r * k))
        right.append((p[0] - nrm[0] * r * k, p[1] - nrm[1] * r * k))
    return left + right[::-1]


def _u2(x, y):
    n = math.hypot(x, y)
    return (x / n, y / n) if n > 1e-12 else (0.0, 0.0)


def circle_pts(x, y, r, n=24):
    return [(x + r * math.cos(2 * math.pi * t / n), y + r * math.sin(2 * math.pi * t / n)) for t in range(n)]


# ============================================================================ shapes from a footprint
def _hull(pts):
    P = sorted(set((round(p[0], 9), round(p[1], 9)) for p in pts))
    if len(P) <= 2:
        return P

    def cr(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, hi = [], []
    for p in P:
        while len(lo) >= 2 and cr(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(P):
        while len(hi) >= 2 and cr(hi[-2], hi[-1], p) <= 0:
            hi.pop()
        hi.append(p)
    return lo[:-1] + hi[:-1]


def min_area_rect(pts):
    """Smallest-area enclosing rectangle: (cx, cy, angle_rad of the long side, length >= width, width)."""
    H = _hull(pts)
    if len(H) < 3:
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        L, W = max(xs) - min(xs), max(ys) - min(ys)
        cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
        return (cx, cy, 0.0, L, W) if L >= W else (cx, cy, math.pi / 2, W, L)
    best = None
    for i in range(len(H)):
        a, b = H[i], H[(i + 1) % len(H)]
        ang = math.atan2(b[1] - a[1], b[0] - a[0])
        c, s = math.cos(ang), math.sin(ang)
        us = [p[0] * c + p[1] * s for p in H]
        vs = [-p[0] * s + p[1] * c for p in H]
        u0, u1, v0, v1 = min(us), max(us), min(vs), max(vs)
        area = (u1 - u0) * (v1 - v0)
        if best is None or area < best[0] - 1e-12:
            uc, vc = (u0 + u1) / 2, (v0 + v1) / 2
            best = (area, uc * c - vc * s, uc * s + vc * c, ang, u1 - u0, v1 - v0)
    _, cx, cy, ang, L, W = best
    if W > L:
        L, W, ang = W, L, ang + math.pi / 2
    return cx, cy, ang, L, W


SHAPES = ("prism", "vcyl", "hcyl", "sphere")


def fit_shape(pts, shape: str, z0: float, h: float) -> dict:
    """Item fields for a shape fitted to a plan footprint (any outline):

    prism  - the outline extruded from z0 to z0 + h
    vcyl   - vertical cylinder inscribed in the outline's smallest rectangle (a circle stays a circle)
    hcyl   - horizontal cylinder along the long side; diameter = the short side; bottom at z0
    sphere - diameter = the short side of the smallest rectangle; bottom at z0
    """
    if shape == "prism":
        return {"kind": "prism", "pts": [[round(p[0], 4), round(p[1], 4)] for p in pts], "z0": z0, "z1": z0 + h}
    cx, cy, ang, L, W = min_area_rect(pts)
    if shape == "vcyl":
        return {"kind": "vcyl", "x": round(cx, 4), "y": round(cy, 4), "r": round(W / 2, 4), "z0": z0, "z1": z0 + h}
    if shape == "sphere":
        return {"kind": "sphere", "x": round(cx, 4), "y": round(cy, 4), "r": round(W / 2, 4), "z": round(z0 + W / 2, 4)}
    if shape == "hcyl":
        dx, dy = math.cos(ang) * L / 2, math.sin(ang) * L / 2
        zc = round(z0 + W / 2, 4)
        return {"kind": "run", "path": [[round(cx - dx, 4), round(cy - dy, 4), zc], [round(cx + dx, 4), round(cy + dy, 4), zc]],
                "od": round(W, 4), "bend": 0.0}
    raise ValueError(f"unknown shape {shape}")


# ============================================================================ simplification
def rdp(points, tol):
    """Ramer-Douglas-Peucker on 2D points."""
    P = np.asarray(points, float)
    if len(P) < 3:
        return P.tolist()
    keep = np.zeros(len(P), bool)
    keep[0] = keep[-1] = True
    stack = [(0, len(P) - 1)]
    while stack:
        i, j = stack.pop()
        if j <= i + 1:
            continue
        a, b = P[i], P[j]
        d = b - a
        L = math.hypot(*d)
        seg = P[i + 1:j]
        if L < 1e-12:
            dist = np.hypot(seg[:, 0] - a[0], seg[:, 1] - a[1])
        else:
            dist = np.abs(d[0] * (seg[:, 1] - a[1]) - d[1] * (seg[:, 0] - a[0])) / L
        k = int(np.argmax(dist))
        if dist[k] > tol:
            m = i + 1 + k
            keep[m] = True
            stack += [(i, m), (m, j)]
    return P[keep].tolist()


# ============================================================================ pipe tracing on a double-line drawing
class _Rays:
    """Ray casting against the segments of a PlanarGraph (uses its segment grid)."""

    def __init__(self, g):
        self.g = g
        self.S = g.segs
        self.grid = g._seg_grid
        self.dirs = {}
        self.keep = set()                                        # ends of the straight pieces a walk went along

    def cast(self, px, py, dx, dy, maxd, eps=1e-5):
        """Nearest hit along (dx, dy) within maxd: (t, seg index) or None."""
        x1, y1 = px + dx * maxd, py + dy * maxd
        c = self.grid.query(min(px, x1), min(py, y1), max(px, x1), max(py, y1))
        if not len(c):
            return None
        S = self.S[c]
        ex, ey = S[:, 2] - S[:, 0], S[:, 3] - S[:, 1]
        den = dx * ey - dy * ex
        ok = np.abs(den) > 1e-12
        den = np.where(ok, den, 1.0)
        wx, wy = S[:, 0] - px, S[:, 1] - py
        t = (wx * ey - wy * ex) / den
        s = (wx * dy - wy * dx) / den
        m = ok & (t > eps) & (t <= maxd) & (s >= -1e-9) & (s <= 1 + 1e-9)
        if not m.any():
            return None
        t = np.where(m, t, np.inf)
        j = int(np.argmin(t))
        return float(t[j]), int(c[j])

    def hits(self, px, py, dx, dy, maxd, n=4, eps=1e-5):
        """Up to n successive hits along a ray: [(t, seg)]."""
        x1, y1 = px + dx * maxd, py + dy * maxd
        c = self.grid.query(min(px, x1), min(py, y1), max(px, x1), max(py, y1), True)
        if not len(c):
            return []
        S = self.S[c]
        ax, ay, bx, by = S.T
        ex, ey = bx - ax, by - ay
        den = dx * ey - dy * ex
        wx, wy = ax - px, ay - py
        with np.errstate(divide="ignore", invalid="ignore"):
            t = (wx * ey - wy * ex) / den
            s = (wx * dy - wy * dx) / den
        j = np.nonzero((np.abs(den) > 1e-12) & (t > eps) & (t <= maxd) & (s >= -1e-9) & (s <= 1 + 1e-9))[0]
        out, last = [], -1.0
        for i in j[np.argsort(t[j], kind="stable")].tolist():
            v = float(t[i])
            if v - last > eps:                                   # lines on top of each other count once
                out.append((v, int(c[i])))
                last = v
                if len(out) >= n:
                    break
        return out

    def seg_dir(self, k):
        d = self.dirs.get(k)
        if d is None:
            s = self.S[k].tolist()
            d = self.dirs[k] = _u2(s[2] - s[0], s[3] - s[1])
        return d


_SIN = {k: math.sin(math.radians(k)) for k in (3.0, 4.0, 12.0, 14.0, 22.0)}


def _parallel(d, t, max_deg):
    return abs(d[0] * t[1] - d[1] * t[0]) <= (_SIN.get(max_deg) or math.sin(math.radians(max_deg)))


def _measure(R: _Rays, p, t, od, max_deg=22.0, reach=0.9):
    """Edges on both sides of p (normal to t): (d_left, d_right, dir_left, dir_right, line_left, line_right) or None.

    Lines between the edges (centre lines, insulation lines) are skipped: the pair of parallel hits whose spacing
    matches the outside diameter is used."""
    nx, ny = -t[1], t[0]
    A = R.hits(p[0], p[1], nx, ny, od * reach + 1e-4)
    B = A and R.hits(p[0], p[1], -nx, -ny, od * reach + 1e-4)
    if not B:
        return None
    best = None
    for ta, ka in A:
        da = R.seg_dir(ka)
        if not _parallel(da, t, max_deg):
            continue
        for tb, kb in B:
            db = R.seg_dir(kb)
            if not _parallel(db, t, max_deg):
                continue
            err = abs(ta + tb - od)
            if err <= 0.12 * od + 2e-3 and (best is None or err < best[0]):
                best = (err, ta, tb, da, db, ka, kb)
    return None if best is None else best[1:]


def _orient(d, t):
    return d if d[0] * t[0] + d[1] * t[1] >= 0 else (-d[0], -d[1])


def _bend_step(R: _Rays, p, t, od, step):
    """The next step in a tight elbow, where the pipe turns more than a straight step allows: (point, measure, t).
    Both edges must turn the same way, keep their distance, and go on doing so."""
    tol = 0.025 * od + 5e-4

    def turn(d, deg):
        a = math.radians(deg)
        return (d[0] * math.cos(a) - d[1] * math.sin(a), d[0] * math.sin(a) + d[1] * math.cos(a))

    def at(q, d):
        m = _measure(R, q, d, od, max_deg=14.0)
        return m if m is not None and abs(m[0] + m[1] - od) <= tol and abs(m[0] - m[1]) <= 0.3 * od else None
    for s in (step, step * 0.5):
        for deg in (12, -12, 24, -24, 36, -36):
            t2, th = turn(t, deg), turn(t, deg / 2)
            q = (p[0] + th[0] * s, p[1] + th[1] * s)
            m = at(q, t2)
            if m is None:
                continue
            side = [math.copysign(1, deg) * (t[0] * e[1] - t[1] * e[0]) for e in (_orient(m[2], t2), _orient(m[3], t2))]
            if min(side) < math.sin(math.radians(3)) or at((p[0] + th[0] * s / 2, p[1] + th[1] * s / 2), th) is None:
                continue
            if any(at((q[0] + d[0] * s * 0.6, q[1] + d[1] * s * 0.6), d) for d in (t2, turn(t2, deg / 2), turn(t2, deg))):
                return q, m, t2
    return (p[0] + t[0] * step, p[1] + t[1] * step), None, t


def _square(R, p, t, od, step):
    """A fitting right behind an elbow: the last direction of the walk is still that of the bend. The weld line there is
    square to the pipe that goes on: [(its middle, the direction)]."""
    for _s, k in R.hits(p[0] - t[0] * step, p[1] - t[1] * step, t[0], t[1], 3 * step, n=4):
        a, b = R.S[k, :2].tolist(), R.S[k, 2:].tolist()
        n = _u2(-(b[1] - a[1]), b[0] - a[0])
        n = _orient(n, t)
        if abs(math.hypot(b[0] - a[0], b[1] - a[1]) - od) <= .03 * od + .002 and .003 < abs(n[0] * t[1] - n[1] * t[0]) < .27:
            return [(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), n)]
    return []


def _walk(R: _Rays, start, t, od, max_len=600.0, jump_max=None, start_pt=None):
    """March along the pipe from start in direction t. Returns (points, gaps)."""
    step = min(max(od * 0.4, 0.01), 0.25)
    jump_max = jump_max if jump_max is not None else min(3.0, max(1.5, od * 8))
    pts = [start]
    gaps = []
    branches = []
    tees = []
    p = start
    total = 0.0
    turns = 0
    been, turned = {}, 0.0
    for _ in range(int(max_len / step) + 10):
        q = (p[0] + t[0] * step, p[1] + t[1] * step)
        m = _measure(R, q, t, od)
        if m is None:
            q, m, t = _bend_step(R, p, t, od, step)
        if m is not None:
            dl, dr, da, db, ka, kb = m
            nx, ny = -t[1], t[0]
            q = (q[0] + nx * (dl - dr) / 2, q[1] + ny * (dl - dr) / 2)
            da, db = _orient(da, t), _orient(db, t)
            t0 = t
            nt = _u2(da[0] + db[0], da[1] + db[1])
            mv = _u2(q[0] - p[0], q[1] - p[1])
            t = _u2(nt[0] * 0.7 + mv[0] * 0.3, nt[1] * 0.7 + mv[1] * 0.3) if nt != (0.0, 0.0) else mv
            total += math.hypot(q[0] - p[0], q[1] - p[1])
            p = q
            pts.append(p)
            if total > max_len:
                break
            if start_pt is not None and total > 19 * step and math.hypot(p[0] - start_pt[0], p[1] - start_pt[1]) < step * 0.8:
                break  # closed loop
            # lines that lead back to where the walk has been (a rope, a spiral, a hatch): what follows is only a repetition
            turned += abs(t0[0] * t[1] - t0[1] * t[0])
            key = (round(p[0] / step), round(p[1] / step), round(math.degrees(math.atan2(t[1], t[0])) / 30))
            if turned > 150 or been.setdefault(key, len(pts)) < len(pts) - 12:
                break
            if abs(da[0] * db[1] - da[1] * db[0]) < .001 and abs(da[0] * t[1] - da[1] * t[0]) < .001:
                # straight on as far as both edges reach: one stride instead of many steps
                a, b = R.S[ka], R.S[kb]
                far = min(max((e[i] - p[0]) * t[0] + (e[i + 1] - p[1]) * t[1] for i in (0, 2)) for e in (a, b)) - 1e-4
                if start_pt is not None and total > 5 * step:
                    k = (start_pt[0] - p[0]) * t[0] + (start_pt[1] - p[1]) * t[1]
                    if 0 < k < far and abs((start_pt[1] - p[1]) * t[0] - (start_pt[0] - p[0]) * t[1]) < step * .8:
                        pts.append(start_pt)
                        break
                if far > .1 * step:
                    R.keep.add(p)
                    p = (p[0] + t[0] * far, p[1] + t[1] * far)
                    R.keep.add(p)
                    total += far
                    pts.append(p)
            continue
        # lost the edges: either a fitting (valve, flange, tee ...) with the pipe going on straight, or a turn
        best = None
        if turns < 200:
            for deg in (90, -90, 45, -45, 60, -60, 30, -30):
                a = math.radians(deg)
                t2 = (t[0] * math.cos(a) - t[1] * math.sin(a), t[0] * math.sin(a) + t[1] * math.cos(a))
                for back in (0.0, od * 0.5):
                    c0 = (p[0] + t[0] * (od * 0.5 - back), p[1] + t[1] * (od * 0.5 - back))
                    probe = (c0[0] + t2[0] * od * 0.9, c0[1] + t2[1] * od * 0.9)
                    m2 = _measure(R, probe, t2, od, max_deg=12.0)
                    if m2 is not None and _measure(R, (probe[0] + t2[0] * od * 0.6, probe[1] + t2[1] * od * 0.6), t2, od, 12.0):
                        best = (c0, t2, m2, deg)
                        break
                if best:
                    break
        if best:
            # the same pipe also goes the other way -> this branch ends on a tee: stop on the header's centre line
            a = math.radians(-best[3])
            t3 = (t[0] * math.cos(a) - t[1] * math.sin(a), t[0] * math.sin(a) + t[1] * math.cos(a))
            c0 = best[0]
            pr3 = (c0[0] + t3[0] * od * 0.9, c0[1] + t3[1] * od * 0.9)
            tee = _measure(R, pr3, t3, od, max_deg=12.0) is not None
            if tee:
                from .fittings import in_joint
                if in_joint(R.g, p, t):                          # lines behind a flange joint, not a header: the pipe goes on
                    tee, best = False, None
            if tee:
                m2 = best[2]
                nx, ny = -best[1][1], best[1][0]
                pr = (c0[0] + best[1][0] * od * 0.9 + nx * (m2[0] - m2[1]) / 2, c0[1] + best[1][1] * od * 0.9 + ny * (m2[0] - m2[1]) / 2)
                t2 = best[1]
                den = t[0] * t2[1] - t[1] * t2[0]
                if abs(den) > 1e-6:
                    k1 = ((pr[0] - p[0]) * t2[1] - (pr[1] - p[1]) * t2[0]) / den
                    if -od <= k1 <= 2 * od:
                        pts.append((p[0] + t[0] * k1, p[1] + t[1] * k1))
                tees.append({"x": round(float(pts[-1][0]), 4), "y": round(float(pts[-1][1]), 4)})
                break
        lim = min(jump_max, max(1.0, 4 * od)) if best else jump_max
        found = None
        for p0, t0, fine in [(p, t, 0.25)] + [(*q, 0.25) for q in _square(R, p, t, od, step)] + [(p, t, 0.08)]:   # last: a short straight behind it
            k = step * 2
            while k <= lim and not found:
                q = (p0[0] + t0[0] * k, p0[1] + t0[1] * k)
                m = _measure(R, q, t0, od, max_deg=8.0)
                if m is not None and abs(m[0] - m[1]) / 2 < 0.15 * od:
                    q2 = (q[0] + t0[0] * step, q[1] + t0[1] * step)
                    # behind the fitting the pipe goes straight on, or turns at once (then its edges must be exactly there)
                    if _measure(R, q2, t0, od, max_deg=8.0) is not None or abs(m[0] + m[1] - od) < 0.015 * od + 5e-4 and abs(m[0] - m[1]) < 0.06 * od \
                            and _bend_step(R, q, t0, od, step)[1] is not None:
                        found = (q, m)
                k += max(od * fine, 0.02)
            if found:
                if t0 is not t:
                    pts[-1:] = [p0] if len(pts) > 1 else [p, p0]
                    R.keep.add(p0)
                p, t = p0, t0
                break
        if found:  # straight on through the fitting (a tee's branch is reported)
            if best:
                branches.append({"x": round(float(best[0][0]), 4), "y": round(float(best[0][1]), 4),
                                 "dx": round(float(best[1][0]), 4), "dy": round(float(best[1][1]), 4)})
            q, m = found
            nx, ny = -t[1], t[0]
            q = (q[0] + nx * (m[0] - m[1]) / 2, q[1] + ny * (m[0] - m[1]) / 2)
            gaps.append({"x": round(float(p[0] + q[0]) / 2, 4), "y": round(float(p[1] + q[1]) / 2, 4),
                         "length": round(float(math.hypot(q[0] - p[0], q[1] - p[1])), 3)})
            total += math.hypot(q[0] - p[0], q[1] - p[1])
            p = q
            pts.append(p)
            if total > max_len:
                break
            continue
        if best:  # mitred / drawn elbow
            c0, t2, m2, _deg = best
            pts.append(c0)
            nx, ny = -t2[1], t2[0]
            pr = (c0[0] + t2[0] * od * 0.9, c0[1] + t2[1] * od * 0.9)
            pr = (pr[0] + nx * (m2[0] - m2[1]) / 2, pr[1] + ny * (m2[0] - m2[1]) / 2)
            # put the corner on the intersection of the two centre lines
            den = t[0] * t2[1] - t[1] * t2[0]
            if abs(den) > 1e-6:
                k1 = ((pr[0] - p[0]) * t2[1] - (pr[1] - p[1]) * t2[0]) / den
                if -od <= k1 <= 2 * od:
                    pts[-1] = (p[0] + t[0] * k1, p[1] + t[1] * k1)
            t = t2
            p = pr
            pts.append(p)
            turns += 1
            continue
        # end of the pipe: finish at the end of the edge lines (within one step)
        lo, hi = 0.0, step
        for _ in range(8):
            mid = (lo + hi) / 2
            if _measure(R, (p[0] + t[0] * mid, p[1] + t[1] * mid), t, od) is not None:
                lo = mid
            else:
                hi = mid
        if lo > 1e-6:
            p = (p[0] + t[0] * lo, p[1] + t[1] * lo)
            pts.append(p)
        break
    return pts, gaps, branches + [dict(t, end_tee=True) for t in tees]


def no_steps_back(pts, od):
    """The walk may run a little into a corner before it turns: such a step forward and back is not part of the pipe."""
    P = [tuple(p) for p in pts]
    i = 1
    while 0 < i < len(P) - 1:
        a, b, c = P[i - 1], P[i], P[i + 1]
        u, v = (b[0] - a[0], b[1] - a[1]), (c[0] - b[0], c[1] - b[1])
        m, n = math.hypot(*u), math.hypot(*v)
        if m < 1e-9 or n < 1e-9 or min(m, n) < 1.5 * od and u[0] * v[0] + u[1] * v[1] < -0.9 * m * n:
            del P[i]
            i = max(i - 1, 1)
        else:
            i += 1
    return P


def _thin(pts, tol, keep):
    """``rdp`` between the ends of the straight pieces, which stay where they are; then without points on a straight line."""
    P = [tuple(p) for p in pts]
    out, i = [P[0]], 0
    for j in range(1, len(P)):
        if j == len(P) - 1 or P[j] in keep:
            out += [tuple(p) for p in rdp(P[i:j + 1], tol)][1:]
            i = j
    return rdp(out, 0.001)


def trim_ends(R: _Rays, pts, od):
    """A pipe that ends on a reducer or a cone: the walk went a little way into it. Back to where the full width starts."""
    def full(p, t):
        m = _measure(R, p, t, od, max_deg=5.0)
        return m is not None and abs(m[0] + m[1] - od) <= 0.015 * od + 5e-4
    P = [tuple(p) for p in pts]
    for _side in (0, 1):
        P.reverse()
        a, L = P[-1], 0.0
        for b in reversed(P[:-1]):                       # the last straight piece
            if math.hypot(a[0] - b[0], a[1] - b[1]) > 1.2 * od:
                L = math.hypot(a[0] - b[0], a[1] - b[1])
                break
        if not L:
            continue
        t = _u2(a[0] - b[0], a[1] - b[1])
        at = lambda k: (a[0] - t[0] * k, a[1] - t[1] * k)  # noqa: E731
        if full(at(0.01 * od), t) or _measure(R, at(0.03 * od), t, od) is None:      # good, or it ends on a header's centre line
            continue
        k = next((k * 0.1 * od for k in range(1, 11) if full(at(k * 0.1 * od), t) and full(at((k + 0.5) * 0.1 * od), t)), None)
        if k is None:
            continue
        lo, hi = k, max(k - 0.1 * od, 0.0)
        for _ in range(6):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if full(at(mid), t) else (lo, mid)
        while len(P) > 2 and (P[-2][0] - at(lo)[0]) * t[0] + (P[-2][1] - at(lo)[1]) * t[1] > -1e-6:
            del P[-2]
        P[-1] = at(lo)
    return P


def _on_parallel_line(R, x, y, t, tol):
    c = R.grid.query(x - tol, y - tol, x + tol, y + tol)
    for k in c.tolist():
        a = R.S[k]
        d = _u2(a[2] - a[0], a[3] - a[1])
        if not _parallel(d, t, 10.0):
            continue
        dx, dy = a[2] - a[0], a[3] - a[1]
        L2 = dx * dx + dy * dy
        u = max(0.0, min(1.0, ((x - a[0]) * dx + (y - a[1]) * dy) / max(L2, 1e-30)))
        if math.hypot(a[0] + u * dx - x, a[1] + u * dy - y) <= tol:
            return True
    return False


def _start_candidates(R, s0, x, y, max_od):
    t = _u2(s0[2] - s0[0], s0[3] - s0[1])
    L2 = (s0[2] - s0[0]) ** 2 + (s0[3] - s0[1]) ** 2
    k = max(0.0, min(1.0, ((x - s0[0]) * (s0[2] - s0[0]) + (y - s0[1]) * (s0[3] - s0[1])) / max(L2, 1e-30)))
    e = (s0[0] + k * (s0[2] - s0[0]), s0[1] + k * (s0[3] - s0[1]))
    n = (-t[1], t[0])
    out = []
    for sg in (1.0, -1.0):
        H = [h for h in R.hits(e[0], e[1], n[0] * sg, n[1] * sg, max_od, n=4)
             if h[0] >= 0.01 and _parallel(R.seg_dir(h[1]), t, 15.0)]
        if not H:
            continue
        d0 = H[0][0]
        out.append((e[0] + n[0] * sg * d0 / 2, e[1] + n[1] * sg * d0 / 2, d0))  # the line is an edge
        for h in H[1:]:
            if abs(h[0] - 2 * d0) < 0.08 * h[0]:  # first line was a centre line
                out.append((e[0] + n[0] * sg * h[0] / 2, e[1] + n[1] * sg * h[0] / 2, h[0]))
                break
        out.append((e[0], e[1], 2 * d0))  # the line is the centre line
    return t, out


# standard pipe outside diameters (ASME B36.10, m) and the nominal sizes some drawings use instead
STD_OD = (0.0213, 0.0267, 0.0334, 0.0422, 0.0483, 0.0603, 0.073, 0.0889, 0.1016, 0.1143, 0.1413, 0.1683, 0.2191,
          0.2731, 0.3239, 0.3556, 0.4064, 0.4572, 0.508, 0.5588, 0.6096, 0.6604, 0.7112, 0.762, 0.8128, 0.8636,
          0.9144, 1.0668, 1.2192)
NOMINAL_IN = (0.5, 0.75, 1, 1.5, 2, 2.5, 3, 4, 6, 8, 10, 12, 14, 16, 18, 20, 24, 30, 36, 42, 48)


def standard_od(od: float):
    """Closest standard size to a measured width (actual OD or nominal inches) or None."""
    best = None
    for v in STD_OD + tuple(n * 0.0254 for n in NOMINAL_IN):
        e = abs(v - od)
        if e <= max(0.004, 0.04 * v) and (best is None or e < best[0]):
            best = (e, v)
    return None if best is None else best[1]


def path_quality(R: _Rays, pts, od) -> float:
    """Share of the traced centre line (by length) where both pipe edges are really found at the measured
    diameter. Gaps at fittings count against it only a little; a run that wanders between unrelated lines scores
    low."""
    ok = tot = 0.0
    for a, b in zip(pts[:-1], pts[1:]):
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        if L < 1e-6:
            continue
        t = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
        n = max(2, min(12, int(L / max(od, 0.05))))
        good = 0
        for k in range(n):
            f = (k + 0.5) / n
            if _measure(R, (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f), t, od, max_deg=15.0) is not None:
                good += 1
        share = good / n
        # a straight jump across a fitting (valve, flange): no edges in the middle but edges at both ends
        if share < 0.5 and L <= max(3.0, od * 10):
            share = max(share, 0.6)
        ok += share * L
        tot += L
    return ok / tot if tot > 0 else 0.0


def trace_pipe(g, x: float, y: float, r: float, max_od: float = 1.25, simplify: bool = True, od: float = 0.0) -> dict:
    """Follow a pipe drawn with two edge lines (optionally a centre line), starting from a click on any of its
    lines. Goes through bends (arcs or mitred), across fittings (valves, flanges, reducers drawn as other shapes)
    and straight on through tees; stops at the pipe's ends or where a branch meets a header.

    Only widths that match a standard pipe size are taken (actual OD or nominal inches), and every candidate is
    checked after the walk: the edges must really be there along the centre line. That keeps walls, valve
    hand-wheels, equipment outlines and text boxes from being read as (oversized, odd-shaped) pipes.
    ``od`` > 0: only a pipe of this diameter (it was measured before)."""
    want = od
    if g is None or g._seg_grid is None or not len(g.segs):
        return {"error": "No lines in the drawing window."}
    R = _Rays(g)
    order = []
    Sg = None
    for rr in (max(r, 1e-4), min(max_od / 2, 10 * max(r, 1e-4))):  # 2nd: clicked between the edges of a wide pipe
        c = g._seg_grid.query(x - rr, y - rr, x + rr, y + rr)
        if not len(c):
            continue
        Sg = g.segs[c]
        D = Sg[:, 2:] - Sg[:, :2]
        L2 = np.maximum((D ** 2).sum(1), 1e-30)
        tt = np.clip(((x - Sg[:, 0]) * D[:, 0] + (y - Sg[:, 1]) * D[:, 1]) / L2, 0, 1)
        d = np.hypot(Sg[:, 0] + tt * D[:, 0] - x, Sg[:, 1] + tt * D[:, 1] - y)
        order = [int(i) for i in np.argsort(d)[:4] if d[i] <= rr]
        if order:
            break
    if not order:
        return {"error": "Click on a line of the pipe."}
    # candidates ranked: a centre line confirmed between the edges first, then the clicked line, then the
    # narrowest pipe (a wider "pipe" between unrelated lines is less likely)
    ranked, seen = [], set()
    for rank, i in enumerate(order):
        t, cands = _start_candidates(R, Sg[i].tolist(), x, y, max_od)
        for cx, cy, od in cands:
            if od < 0.015 or od > max_od or want and abs(od - want) > 0.03 * want + 1e-3:
                continue
            m = _measure(R, (cx, cy), t, od)
            if m is None or abs(m[0] - m[1]) > 0.2 * od:
                continue
            key = (round(cx, 3), round(cy, 3), round(od, 3))
            if key in seen:
                continue
            seen.add(key)
            std = standard_od(od)
            has_centre = _on_parallel_line(R, cx, cy, t, 0.03 * od)
            ranked.append((0 if has_centre else 1, 0 if std else 1, rank, od, cx, cy, t, std))
    ranked.sort(key=lambda c: c[:4])
    best = None
    for k, (_c, _s, _r, od, cx, cy, t, std) in enumerate(ranked[:8]):
        fw, gf, bf = _walk(R, (cx, cy), t, od, start_pt=(cx, cy))
        bw, gb, bb = _walk(R, (cx, cy), (-t[0], -t[1]), od, start_pt=(cx, cy))
        pts = bw[::-1] + fw[1:]
        length = sum(math.hypot(pts[j + 1][0] - pts[j][0], pts[j + 1][1] - pts[j][1]) for j in range(len(pts) - 1))
        if length < od * (0.5 if _c == 0 else 1.5):
            continue  # a symbol (valve diamond, flange) is not a pipe
        pts = trim_ends(R, no_steps_back(pts, od), od)
        sp = _thin(pts, max(od * 0.06, 0.004), R.keep) if simplify else pts
        q = path_quality(R, sp, od)
        # score: real edges along the run, a standard size, and some length (a 1-step "pipe" is a guess)
        score = q + (0.25 if std else 0.0) + min(length / (6 * od), 1.0) * 0.15
        if od > 0.5 and not _c == 0 and q < (0.8 if want else 0.95):
            continue  # big "pipes" without a centre line are nearly always walls / symbol rows: be strict
        cand = (score, q, sp, od, gb[::-1] + gf, bb + bf, length, std)
        if best is None or score > best[0]:
            best = cand
        if q >= 0.85 and std and length >= 3 * od:
            break
    if best is None:
        return {"error": "No pipe found here: click one of the pipe's lines (edge or centre line)."}
    score, q, pts, od, gaps, branches, length, std = best
    if q < 0.6 or (not std and q < 0.85):
        return {"error": f"This does not look like a pipe (two parallel edge lines {od * 1000:.0f} mm apart were "
                         f"not found along it). Click an edge or the centre line of a pipe, or draw it with "
                         f"Route."}
    return {"path": [[round(float(p[0]), 4), round(float(p[1]), 4)] for p in pts], "od": round(float(od), 4),
            "length": round(float(length), 3), "gaps": gaps, "branches": branches, "quality": round(q, 2),
            "standard_od": std}


# ============================================================================ single-line piping (centre lines)
def centreline_chain(g, x: float, y: float, r: float, through_tees: bool = True, max_dev_deg: float = 25.0) -> dict:
    """Centre line of a single-line pipe: from the clicked line, follow connected lines both ways up to the end,
    going straight through tees / crossings when ``through_tees``."""
    if g is None or not len(g.edges):
        return {"error": "No lines in the drawing window."}
    N = g.nodes
    E = g.edges
    A, B = N[E[:, 0]], N[E[:, 1]]
    D = B - A
    L2 = np.maximum((D ** 2).sum(1), 1e-30)
    tt = np.clip(((x - A[:, 0]) * D[:, 0] + (y - A[:, 1]) * D[:, 1]) / L2, 0, 1)
    d = np.hypot(A[:, 0] + tt * D[:, 0] - x, A[:, 1] + tt * D[:, 1] - y)
    if hasattr(g, "closure") and len(g.closure) == len(E):
        d = np.where(g.closure, np.inf, d)
    j = int(np.argmin(d))
    if d[j] > r:
        return {"error": "Click on a line."}
    u0, v0 = int(E[j, 0]), int(E[j, 1])
    deg = g.degree()

    def walk(prev, cur):
        out = [cur]
        seen = {prev, cur}
        for _ in range(100000):
            nb = [k for k in g.neighbours(cur) if k != prev]
            if not nb:
                break
            if deg[cur] == 2:
                nxt = nb[0]
            elif through_tees:
                din = _u2(*(N[cur] - N[prev]))
                bestk, bestc = None, math.cos(math.radians(max_dev_deg))
                for k in nb:
                    dd = _u2(*(N[k] - N[cur]))
                    c = din[0] * dd[0] + din[1] * dd[1]
                    if c > bestc:
                        bestk, bestc = k, c
                if bestk is None:
                    break
                nxt = bestk
            else:
                break
            if nxt in seen:
                out.append(nxt)
                break
            seen.add(nxt)
            out.append(nxt)
            prev, cur = cur, nxt
        return out
    fw = walk(u0, v0)
    bw = walk(v0, u0)
    ids = bw[::-1] + fw
    pts = [[round(float(N[k, 0]), 4), round(float(N[k, 1]), 4)] for k in ids]
    pts = rdp(pts, 1e-4)
    length = sum(math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]) for i in range(len(pts) - 1))
    return {"path": [[round(p[0], 4), round(p[1], 4)] for p in pts], "length": round(length, 3)}


# ============================================================================ geometry queries used by tools
def run_segments(path):
    P = clean_path(path)
    return [(P[i], P[i + 1]) for i in range(len(P) - 1)]


def nearest_on_path(path, x, y):
    """(distance in plan, (px, py, pz)) of the closest point of a 3D path to plan point (x, y)."""
    best = None
    for a, b in run_segments(path):
        dx, dy = b[0] - a[0], b[1] - a[1]
        L2 = dx * dx + dy * dy
        t = 0.0 if L2 < 1e-12 else max(0.0, min(1.0, ((x - a[0]) * dx + (y - a[1]) * dy) / L2))
        p = (a[0] + t * dx, a[1] + t * dy, a[2] + t * (b[2] - a[2]))
        d = math.hypot(p[0] - x, p[1] - y)
        if best is None or d < best[0]:
            best = (d, p)
    return best
