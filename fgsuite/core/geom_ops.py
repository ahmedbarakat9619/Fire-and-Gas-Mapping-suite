"""2D CAD geometry operations, headless (no drawing, no session, no UI): the ONE place with this mathematics.

Geometry IR
-----------
* point    ``(x, y)`` in local metres.
* path     list of points (open).            ring: list of points, closed, the first point is not repeated.
* ctrl     list of ``[x, y, bulge]``: a path / ring whose side from this vertex to the next is an arc when the bulge is
           not 0 (AutoCAD rule: bulge = tan(sweep / 4), + = counter-clockwise). ``flatten`` turns it into points.
* region   ``(outer ring, [hole rings])``: outer counter-clockwise, holes clockwise.

Everything returns new objects; nothing is changed in place. Errors are ``ValueError`` with a text for the user.
"""
from __future__ import annotations

import math

import numpy as np

from . import surface_graph as SG
from .tolerances import WORLD

EPS = 1e-9


# ============================================================================ arcs (bulges)
def arc_of(a, b, bulge):
    """(cx, cy, r, start angle, sweep) of the side a -> b; None for a straight side."""
    L = math.hypot(b[0] - a[0], b[1] - a[1])
    if abs(bulge) < 1e-9 or L < EPS:
        return None
    sweep = 4 * math.atan(bulge)
    r = L * (1 + bulge * bulge) / (4 * abs(bulge))
    h = L / 2 * (1 - bulge * bulge) / (2 * bulge)   # signed distance of the centre to the left of a -> b
    nx, ny = -(b[1] - a[1]) / L, (b[0] - a[0]) / L
    cx, cy = (a[0] + b[0]) / 2 + nx * h, (a[1] + b[1]) / 2 + ny * h
    return cx, cy, r, math.atan2(a[1] - cy, a[0] - cx), sweep


def bulge_points(a, b, bulge, tol=None):
    """Points of the side a -> b after ``a`` and up to ``b`` (chord error <= tol)."""
    c = arc_of(a, b, bulge)
    if c is None:
        return [(b[0], b[1])]
    cx, cy, r, t0, sw = c
    tol = min(tol or WORLD["curve"], r * 0.1)
    n = max(2, min(180, math.ceil(abs(sw) / (2 * math.acos(max(-1.0, 1 - tol / r))))))
    return [(cx + r * math.cos(t0 + sw * k / n), cy + r * math.sin(t0 + sw * k / n)) for k in range(1, n)] + \
        [(b[0], b[1])]


def bulge_3pt(a, b, m) -> float:
    """Bulge of the arc a -> b through m (0 when the three points are on one line)."""
    ax, ay, bx, by = a[0] - m[0], a[1] - m[1], b[0] - m[0], b[1] - m[1]
    ang = math.atan2(ax * by - ay * bx, ax * bx + ay * by)   # signed angle a-m-b
    if abs(abs(ang) - math.pi) < 1e-9 or abs(ang) < 1e-12:
        return 0.0
    sweep = 2 * math.pi - 2 * abs(ang)
    return -math.copysign(math.tan(sweep / 4), ang)


def bulge_tangent(direction, a, b) -> float:
    """Bulge of the arc that leaves a in ``direction`` (dx, dy) and ends in b."""
    cx, cy = b[0] - a[0], b[1] - a[1]
    th = math.atan2(direction[0] * cy - direction[1] * cx, direction[0] * cx + direction[1] * cy)  # tangent -> chord
    return math.tan(max(-3.1, min(3.1, th)) / 2) if abs(th) > 1e-9 else 0.0


def end_direction(ctrl):
    """Direction of the path at its last point (the tangent when the last side is an arc)."""
    a, b = ctrl[-2], ctrl[-1]
    th = 2 * math.atan(a[2] if len(a) > 2 else 0.0)
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dy) or 1.0
    return (dx * math.cos(th) - dy * math.sin(th)) / L, (dx * math.sin(th) + dy * math.cos(th)) / L


def flatten(ctrl, closed=False, tol=None):
    """ctrl -> points."""
    P = [(float(p[0]), float(p[1]), float(p[2]) if len(p) > 2 else 0.0) for p in ctrl]
    if not P:
        return []
    out = [P[0][:2]]
    n = len(P)
    for i in range(n if closed else n - 1):
        out += bulge_points(P[i], P[(i + 1) % n], P[i][2], tol)
    if closed and len(out) > 1:
        out.pop()
    return out


def reverse(ctrl, closed=False):
    """The same shape walked the other way (bulges move to the new start of their side and change sign)."""
    n = len(ctrl)
    b = [p[2] if len(p) > 2 else 0.0 for p in ctrl]
    out = []
    for k in range(n):
        i = n - 1 - k
        out.append([ctrl[i][0], ctrl[i][1], -b[i - 1] if (closed or i > 0) and b[i - 1] else 0.0])
    return out


def has_arcs(ctrl) -> bool:
    return any(len(p) > 2 and abs(p[2]) > 1e-9 for p in ctrl)


# ============================================================================ lines
def line_hit(p, r, q, s):
    """(t, u) with p + t r = q + u s; None when parallel."""
    den = r[0] * s[1] - r[1] * s[0]
    if abs(den) <= 1e-12 * math.hypot(*r) * math.hypot(*s) or den == 0:
        return None
    dx, dy = q[0] - p[0], q[1] - p[1]
    return (dx * s[1] - dy * s[0]) / den, (dx * r[1] - dy * r[0]) / den


def _sides(P, closed):
    n = len(P)
    return [(P[i], P[(i + 1) % n]) for i in range(n if closed else n - 1)]


def _cum(P, closed):
    L = [0.0]
    for a, b in _sides(P, closed):
        L.append(L[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    return L


def nearest(P, closed, x, y):
    """(distance, position along the path, side index, foot point) of the path point nearest to (x, y)."""
    cum, best = _cum(P, closed), None
    for i, (a, b) in enumerate(_sides(P, closed)):
        d, q, t = SG._seg_dist(x, y, a[0], a[1], b[0], b[1])
        if best is None or d < best[0] - 1e-12:
            best = (d, cum[i] + t * (cum[i + 1] - cum[i]), i, q)
    return best


def as_segments(cutters) -> np.ndarray:
    """Cutting edges as an (N, 4) array: given like that, or as [(points, closed), ...]."""
    if isinstance(cutters, np.ndarray):
        return cutters.reshape(-1, 4)
    return np.array([[*a[:2], *b[:2]] for P, c in cutters for a, b in _sides(P, c)], float).reshape(-1, 4)


def _hits(p, r, S):
    """(t, u, length of each cutter) of p + t r with every cutter; parallel ones are nan."""
    dx, dy = S[:, 2] - S[:, 0], S[:, 3] - S[:, 1]
    M = np.hypot(dx, dy)
    den = r[0] * dy - r[1] * dx
    ok = np.abs(den) > 1e-12 * math.hypot(*r) * np.maximum(M, EPS)
    den = np.where(ok, den, np.nan)
    ex, ey = S[:, 0] - p[0], S[:, 1] - p[1]
    return (ex * dy - ey * dx) / den, (ex * r[1] - ey * r[0]) / den, np.maximum(M, EPS)


def cuts_along(P, closed, cutters, tol=1e-6):
    """Sorted positions along the path where any cutting edge crosses or touches it."""
    cum, out, S = _cum(P, closed), [], as_segments(cutters)
    for i, (a, b) in enumerate(_sides(P, closed)):
        r = (b[0] - a[0], b[1] - a[1])
        L = math.hypot(*r)
        if L < EPS or not len(S):
            continue
        with np.errstate(invalid="ignore"):
            t, u, M = _hits(a, r, S)
            m = (t >= -tol / L) & (t <= 1 + tol / L) & (u >= -tol / M) & (u <= 1 + tol / M)
        out += (cum[i] + np.clip(t[m], 0, 1) * L).tolist()
    out.sort()
    uniq = []
    for v in out:
        if not uniq or v - uniq[-1] > tol * 10:
            uniq.append(v)
    return uniq


def sub_path(P, closed, s0, s1):
    """Points of the path between the positions s0 and s1 (closed paths may wrap around: s1 < s0)."""
    cum = _cum(P, closed)
    tot = cum[-1]
    if closed and s1 <= s0:
        s1 += tot
    pts = list(P) + ([P[0]] if closed else [])
    if closed:
        cum = cum + [c + tot for c in cum[1:]]
        pts = pts + pts[1:]

    def at(s):
        for i in range(len(cum) - 1):
            if s <= cum[i + 1] + 1e-12:
                L = cum[i + 1] - cum[i]
                t = (s - cum[i]) / L if L > EPS else 0.0
                a, b = pts[i], pts[i + 1]
                return tuple(a[k] + t * (b[k] - a[k]) for k in range(len(a)))
        return tuple(pts[-1])
    return clean([at(s0)] + [tuple(p) for c, p in zip(cum, pts) if s0 + 1e-9 < c < s1 - 1e-9] + [at(s1)])


def clean(P, tol=1e-7):
    out = []
    for p in P:
        if not out or math.dist(out[-1][:2], p[:2]) > tol or len(p) > 2 and abs(out[-1][2] - p[2]) > tol:
            out.append(tuple(p))
    return out


# ============================================================================ trim / extend / break / join
def trim(P, closed, cutters, pick):
    """Cut away the piece of the path under ``pick`` between its neighbouring cutting edges -> remaining open paths."""
    pos = nearest(P, closed, *pick)[1]
    cuts, tot = cuts_along(P, closed, cutters), _cum(P, closed)[-1]
    if closed:
        if len(cuts) < 2:
            raise ValueError("Trim needs two crossings with other lines on a closed outline.")
        lo = max((c for c in cuts if c <= pos), default=cuts[-1])
        hi = min((c for c in cuts if c > pos), default=cuts[0])
        return [sub_path(P, True, hi, lo)]
    cuts = [c for c in cuts if 1e-6 < c < tot - 1e-6]
    if not cuts:
        raise ValueError("No other line crosses this one here: nothing to trim to.")
    lo = max((c for c in cuts if c <= pos), default=None)
    hi = min((c for c in cuts if c > pos), default=None)
    out = []
    if lo is not None:
        out.append(sub_path(P, False, 0.0, lo))
    if hi is not None:
        out.append(sub_path(P, False, hi, tot))
    return out


def _ray(p, d, cutters, min_t=1e-6):
    """Smallest distance along the unit direction d from p to a cutting edge, or None."""
    S = as_segments(cutters)
    if not len(S):
        return None
    with np.errstate(invalid="ignore"):
        t, u, M = _hits(p, d, S)
        m = (t > min_t) & (u >= -1e-6 / M) & (u <= 1 + 1e-6 / M)
    return float(t[m].min()) if m.any() else None


def extend(P, cutters, pick):
    """Lengthen the open path at the end nearest to ``pick`` up to the next boundary line."""
    first = math.dist(P[0][:2], pick) < math.dist(P[-1][:2], pick)
    Q = list(P[::-1]) if first else list(P)
    a = next((q for q in Q[-2::-1] if math.dist(q[:2], Q[-1][:2]) > EPS), None)
    if a is None:
        raise ValueError("This line has no direction to extend.")
    L = math.dist(a[:2], Q[-1][:2])
    d = ((Q[-1][0] - a[0]) / L, (Q[-1][1] - a[1]) / L)
    t = _ray(Q[-1][:2], d, cutters)
    if t is None:
        raise ValueError("No line lies ahead of this end: nothing to extend to.")
    Q[-1] = (Q[-1][0] + d[0] * t, Q[-1][1] + d[1] * t, *Q[-1][2:])
    return Q[::-1] if first else Q


def extend_side(ring, i, cutters):
    """Extend a surface (a wall, a slab ...) at its side i up to the next boundary: both corners of the side slide
    along the neighbouring sides, so an oblique boundary gives an oblique end."""
    R = [tuple(p[:2]) for p in ring]
    n = len(R)
    a0, a, b, b1 = R[i - 1], R[i], R[(i + 1) % n], R[(i + 2) % n]
    u = [(a[0] - a0[0], a[1] - a0[1]), (b[0] - b1[0], b[1] - b1[1])]
    if any(math.hypot(*v) < EPS for v in u):
        raise ValueError("This side cannot be extended.")
    u = [(v[0] / math.hypot(*v), v[1] / math.hypot(*v)) for v in u]
    t = [_ray(a, u[0], cutters), _ray(b, u[1], cutters)]
    if t == [None, None]:
        raise ValueError("No line lies ahead of this side: nothing to extend to.")
    t = [t[0] if t[0] is not None else t[1], t[1] if t[1] is not None else t[0]]
    R[i] = (a[0] + u[0][0] * t[0], a[1] + u[0][1] * t[0])
    R[(i + 1) % n] = (b[0] + u[1][0] * t[1], b[1] + u[1][1] * t[1])
    return R


def split_at(P, closed, p, q=None):
    """Break the path at p (or remove the piece p..q): open path -> two paths, closed -> one open path."""
    s0 = nearest(P, closed, *p)[1]
    s1 = nearest(P, closed, *q)[1] if q is not None else s0
    tot = _cum(P, closed)[-1]
    if closed:
        return [sub_path(P, True, s1, s0)]
    s0, s1 = min(s0, s1), max(s0, s1)
    out = [sub_path(P, False, 0.0, s0)] if s0 > 1e-6 else []
    if s1 < tot - 1e-6:
        out.append(sub_path(P, False, s1, tot))
    if q is None and len(out) < 2:
        raise ValueError("Click inside the line, not on its end.")
    if not out:
        raise ValueError("That would remove the whole line.")
    return out


def join(paths, tol=None, dim=2):
    """Weld open paths whose ends meet within tol -> [(points, closed)]. Longer welds are made at the mid point.
    dim=3: the ends must meet in space, not only in the plan."""
    tol = WORLD["coincident"] if tol is None else tol
    left = [list(map(tuple, p)) for p in paths if len(p) > 1]
    out = []
    while left:
        cur = left.pop(0)
        grown = True
        while grown:
            grown = False
            if len(cur) > 2 and math.dist(cur[0][:dim], cur[-1][:dim]) <= tol:
                break
            best = None
            for k, q in enumerate(left):
                for tail in (0, 1):
                    for rev in (0, 1):
                        a = cur[-1] if tail else cur[0]
                        b = q[-1] if rev else q[0]
                        d = math.dist(a[:dim], b[:dim])
                        if d <= tol and (best is None or d < best[0]):
                            best = (d, k, tail, rev)
            if best:
                _, k, tail, rev = best
                q = left.pop(k)
                if not tail:
                    cur.reverse()
                if rev:
                    q.reverse()
                mid = tuple((a + b) / 2 for a, b in zip(cur[-1], q[0]))
                cur = cur[:-1] + [mid] + q[1:]
                if not tail:
                    cur.reverse()
                grown = True
        closed = len(cur) > 3 and math.dist(cur[0][:dim], cur[-1][:dim]) <= tol
        out.append((cur[:-1] if closed else cur, closed))
    return out


# ============================================================================ corners: fillet / chamfer
def _corner(ctrl, closed, i):
    n = len(ctrl)
    if not closed and not 0 < i < n - 1:
        raise ValueError("The end of an open line has no corner.")
    a, p, b = ctrl[i - 1], ctrl[i], ctrl[(i + 1) % n]
    if (len(a) > 2 and a[2]) or (len(p) > 2 and p[2]):
        raise ValueError("This corner already touches an arc.")
    u, v = (a[0] - p[0], a[1] - p[1]), (b[0] - p[0], b[1] - p[1])
    lu, lv = math.hypot(*u), math.hypot(*v)
    if min(lu, lv) < EPS:
        raise ValueError("This corner has a zero-length side.")
    return p, (u[0] / lu, u[1] / lu), (v[0] / lv, v[1] / lv), lu, lv


def fillet(ctrl, closed, i, r):
    """Round corner i with radius r (exact arc: a bulge). ValueError when the sides are too short."""
    p, u, v, lu, lv = _corner(ctrl, closed, i)
    ang = math.acos(max(-1.0, min(1.0, u[0] * v[0] + u[1] * v[1])))
    if math.pi - ang < 1e-6:
        raise ValueError("The two sides are on one line: there is no corner.")
    t = r / math.tan(ang / 2)
    if not r > 0:
        raise ValueError("The radius must be above 0.")
    if t > min(lu, lv) + 1e-9:
        raise ValueError(f"The radius is too large here (at most {min(lu, lv) * math.tan(ang / 2):.3f} m).")
    s = (-u[0] * v[1] + u[1] * v[0])     # > 0: the path turns left at p
    bul = math.copysign(math.tan((math.pi - ang) / 4), s)
    new = [[p[0] + u[0] * t, p[1] + u[1] * t, bul], [p[0] + v[0] * t, p[1] + v[1] * t, 0.0]]
    return _put(ctrl, i, new)


def chamfer(ctrl, closed, i, d1, d2=None):
    """Cut corner i: d1 on the side before it, d2 on the side after it."""
    p, u, v, lu, lv = _corner(ctrl, closed, i)
    d2 = d1 if d2 is None else d2
    if not (d1 > 0 and d2 > 0):
        raise ValueError("The distances must be above 0.")
    if d1 > lu + 1e-9 or d2 > lv + 1e-9:
        raise ValueError(f"The distance is longer than the side ({min(lu, lv):.3f} m).")
    return _put(ctrl, i, [[p[0] + u[0] * d1, p[1] + u[1] * d1, 0.0], [p[0] + v[0] * d2, p[1] + v[1] * d2, 0.0]])


def _put(ctrl, i, new):
    C = [[p[0], p[1], p[2] if len(p) > 2 else 0.0] for p in ctrl]
    out = C[:i] + new + C[i + 1:]
    keep = [out[0]]  # sides of zero length left by a tangent point that fell on a neighbour
    for q in out[1:]:
        if math.dist(keep[-1][:2], q[:2]) < 1e-7:
            keep[-1] = [keep[-1][0], keep[-1][1], q[2]]
        else:
            keep.append(q)
    if len(keep) > 3 and math.dist(keep[0][:2], keep[-1][:2]) < 1e-7:
        keep.pop()
    return keep


def corner_of(A, B, pick_a, pick_b):
    """Join two open paths at the crossing of the lines under the picks (each keeps its picked part) -> (path, index
    of the new corner). The lines are trimmed or extended to meet, like FILLET with radius 0."""
    ia, ib = nearest(A, False, *pick_a)[2], nearest(B, False, *pick_b)[2]
    a0, a1, b0, b1 = A[ia], A[ia + 1], B[ib], B[ib + 1]
    r, s = (a1[0] - a0[0], a1[1] - a0[1]), (b1[0] - b0[0], b1[1] - b0[1])
    h = line_hit(a0, r, b0, s)
    if h is None:
        raise ValueError("The two lines are parallel.")
    x = (a0[0] + r[0] * h[0], a0[1] + r[1] * h[0])
    ta = SG._seg_dist(*pick_a, *a0[:2], *a1[:2])[2]
    tb = SG._seg_dist(*pick_b, *b0[:2], *b1[:2])[2]
    head = list(A[:ia + 1]) if ta <= h[0] else list(A[:ia:-1])      # towards the crossing
    tail = list(B[ib::-1]) if tb <= h[1] else list(B[ib + 1:])      # away from it
    z = head[-1][2:]
    return clean([tuple(p) for p in head]) + [(*x, *z)] + clean([tuple(p) for p in tail]), len(clean(head))


# ============================================================================ simplify
def douglas_peucker(P, tol, closed=False):
    """Fewest points that keep the line within tol of the original."""
    P = [tuple(p) for p in P]
    if len(P) < 3 or closed and len(P) < 4:
        return P
    if closed:  # from two far corners that are certainly kept
        i = max(range(len(P)), key=lambda k: math.dist(P[0][:2], P[k][:2]))
        j = max(range(len(P)), key=lambda k: math.dist(P[i][:2], P[k][:2]))
        i, j = min(i, j), max(i, j)
        if i == j:
            return P
        a = douglas_peucker(P[i:j + 1], tol)
        b = douglas_peucker(P[j:] + P[:i + 1], tol)
        out = a[:-1] + b[:-1]
        return out if len(out) >= 3 else P
    keep = {0, len(P) - 1}
    st = [(0, len(P) - 1)]
    while st:
        a, b = st.pop()
        m, mi = tol, None
        for k in range(a + 1, b):
            d = SG._seg_dist(P[k][0], P[k][1], P[a][0], P[a][1], P[b][0], P[b][1])[0]
            if d > m:
                m, mi = d, k
        if mi is not None:
            keep.add(mi)
            st += [(a, mi), (mi, b)]
    return [P[k] for k in sorted(keep)]


# ============================================================================ regions (outer ring + holes)
def _wind(X, Y, rings):
    """Winding number of every ring (rows) around every point: array (rings, points)."""
    W = np.zeros((len(rings), len(X)), np.int64)
    for k, R in enumerate(rings):
        A = np.asarray([p[:2] for p in R], float)
        B = np.roll(A, -1, 0)
        for (x1, y1), (x2, y2) in zip(A.tolist(), B.tolist()):
            if y1 == y2:
                continue
            c = (x2 - x1) * (Y - y1) - (X - x1) * (y2 - y1)
            W[k] += ((y1 <= Y) & (Y < y2) & (c > 0)).astype(np.int64) - ((y2 <= Y) & (Y < y1) & (c < 0))
    return W


def _boundary(rings, inside, tol=None):
    """Regions whose points satisfy ``inside(W)`` (W = winding numbers of the rings): the boundary is made of the
    pieces of the input lines with inside on one side only."""
    rings = [r for r in rings if len(r) >= 3]
    if not rings:
        return []
    x0, y0, x1, y1 = SG.bbox([p for r in rings for p in r])
    tol = tol or max(math.hypot(x1 - x0, y1 - y0) * 1e-8, 1e-7)
    segs = [[*r[i][:2], *r[(i + 1) % len(r)][:2]] for r in rings for i in range(len(r))]
    g = SG.PlanarGraph(segs, snap=tol, gap=0.0, close_gaps=False)
    if not len(g.edges):
        return []
    A, B = g.nodes[g.edges[:, 0]], g.nodes[g.edges[:, 1]]
    D = B - A
    L = np.maximum(np.hypot(D[:, 0], D[:, 1]), 1e-30)
    e = np.minimum(L * 0.05, tol * 20)
    N_ = np.stack([-D[:, 1], D[:, 0]], 1) / L[:, None] * e[:, None]
    M = (A + B) / 2
    left = inside(_wind(M[:, 0] + N_[:, 0], M[:, 1] + N_[:, 1], rings))
    right = inside(_wind(M[:, 0] - N_[:, 0], M[:, 1] - N_[:, 1], rings))
    out = {}
    for k in np.nonzero(left != right)[0].tolist():
        u, v = map(int, g.edges[k])
        a, b = (u, v) if left[k] else (v, u)   # inside on the left hand
        out.setdefault(a, []).append(b)
    loops = []
    while out:
        a0 = next(iter(out))
        a, ring, back = a0, [], None
        for _ in range(4 * len(g.edges) + 4):
            nb = out.get(a)
            if not nb:
                break
            j = 0
            if back is not None and len(nb) > 1:  # stay on the same side of a corner where two parts touch
                j = min(range(len(nb)), key=lambda q: (back - math.atan2(
                    g.nodes[nb[q], 1] - g.nodes[a, 1], g.nodes[nb[q], 0] - g.nodes[a, 0]) - 1e-9) % (2 * math.pi))
            b = nb.pop(j)
            if not nb:
                del out[a]
            ring.append(tuple(map(float, g.nodes[a])))
            back = math.atan2(g.nodes[a, 1] - g.nodes[b, 1], g.nodes[a, 0] - g.nodes[b, 0])
            a = b
            if a == a0:
                break
        ring = SG.simplify(ring, tol=tol)
        if len(ring) >= 3 and abs(SG.area(ring)) > max(tol * tol * 100, 1e-9):
            loops.append(ring)
    return nest(loops)


def nest(loops):
    """Counter-clockwise loops are outlines, clockwise ones are holes of the smallest outline around them."""
    outs = sorted(([r, []] for r in loops if SG.area(r) > 0), key=lambda q: SG.area(q[0]))
    for h in (r for r in loops if SG.area(r) < 0):
        x, y = _point_in(h[::-1])
        for q in outs:
            if SG.area(q[0]) > -SG.area(h) and SG.pip(x, y, q[0]):
                q[1].append(h)
                break
    outs.sort(key=lambda q: -SG.area(q[0]))
    return [(o, h) for o, h in outs]


def _point_in(ring):
    """A point certainly inside a simple ring."""
    t = SG.triangulate(ring)
    if not t:
        return ring[0]
    b = max(t, key=lambda q: abs(SG.area(q)))
    return sum(p[0] for p in b) / 3, sum(p[1] for p in b) / 3


def ccw(ring):
    R = [tuple(p[:2]) for p in ring]
    return R if SG.area(R) >= 0 else R[::-1]


def region(outer, holes=()):
    return ccw(outer), [ccw(h)[::-1] for h in holes or () if len(h) >= 3]


def region_area(reg) -> float:
    return SG.area(reg[0]) + sum(SG.area(h) for h in reg[1])


def boolean(A, B, op):
    """Boolean of two lists of regions: 'union' | 'difference' (A - B) | 'intersection' -> list of regions."""
    rings, own = [], []
    for s, regs in enumerate((A, B)):
        for o, hs in (region(*r) for r in regs):
            rings += [o, *hs]
            own += [s] * (1 + len(hs))
    own = np.array(own, int)
    if not len(own):
        return []

    def inside(W):
        a, b = W[own == 0].sum(0) > 0, W[own == 1].sum(0) > 0
        return a | b if op == "union" else a & ~b if op == "difference" else a & b
    if op not in ("union", "difference", "intersection"):
        raise ValueError(f"unknown boolean '{op}'")
    return _boundary(rings, inside)


def offset_region(outer, holes, d, joins="miter"):
    """Regions of the outline moved outwards by d (inwards when d < 0; holes shrink / grow accordingly). An outline
    that is too small for the distance gives []."""
    o, hs = region(outer, holes)
    if abs(d) < 1e-9:
        return [(o, hs)]
    rings = [_raw_offset(SG.simplify(r), d, joins) for r in [o, *hs]]
    out = _boundary(rings, lambda W: W.sum(0) > 0)
    src = [o, *hs]

    def far(ring):  # rings of the raw curve that come closer than d to the source are leftovers
        return min(min(nearest(r, True, *p)[0] for r in src) for p in ring) >= abs(d) * 0.98 - 1e-6
    good = [(a, [h for h in b if far(h)]) for a, b in out if far(a)]
    return good


def _raw_offset(R, d, joins):
    """Every side moved to its right by d; convex corners get a miter or a round join, the others go back through
    the corner (those parts wind the wrong way and disappear in the boolean)."""
    n, out = len(R), []
    u = []
    for i in range(n):
        a, b = R[i], R[(i + 1) % n]
        L = math.dist(a, b) or 1.0
        u.append(((b[0] - a[0]) / L, (b[1] - a[1]) / L))
    for i in range(n):
        p, u0, u1 = R[i], u[i - 1], u[i]
        n0, n1 = (u0[1] * d, -u0[0] * d), (u1[1] * d, -u1[0] * d)
        cr, dt = u0[0] * u1[1] - u0[1] * u1[0], u0[0] * u1[0] + u0[1] * u1[1]
        a, b = (p[0] + n0[0], p[1] + n0[1]), (p[0] + n1[0], p[1] + n1[1])
        if cr * d <= 0 and abs(cr) > 1e-9:
            out += [a, p, b]
        elif abs(cr) <= 1e-9 and dt > 0:
            out.append(a)
        elif joins == "round":
            sw = math.atan2(cr, dt)
            out.append(a)
            out += [q for q in bulge_points(a, b, math.tan(sw / 4))]
        else:
            k = 1 / max(1 + dt, 1e-9)
            if math.hypot(n0[0] + n1[0], n0[1] + n1[1]) * k > 4 * abs(d):   # very sharp: cut the tip
                out += [a, b]
            else:
                out.append((p[0] + (n0[0] + n1[0]) * k, p[1] + (n0[1] + n1[1]) * k))
    return out


def offset_path(P, d, joins="miter"):
    """Parallel copy of an open path at distance d to its left -> list of paths (loops of tight bends removed)."""
    P2 = clean([p[:2] for p in P])
    if len(P2) < 2:
        return []
    u = []
    for a, b in zip(P2, P2[1:]):
        L = math.dist(a, b)
        u.append(((b[0] - a[0]) / L, (b[1] - a[1]) / L))
    out = [(P2[0][0] - u[0][1] * d, P2[0][1] + u[0][0] * d)]
    for i in range(1, len(P2) - 1):
        p, u0, u1 = P2[i], u[i - 1], u[i]
        cr, dt = u0[0] * u1[1] - u0[1] * u1[0], u0[0] * u1[0] + u0[1] * u1[1]
        n0, n1 = (-u0[1] * d, u0[0] * d), (-u1[1] * d, u1[0] * d)
        if joins == "round" and cr * d < -1e-9:
            a = (p[0] + n0[0], p[1] + n0[1])
            out += [a, *bulge_points(a, (p[0] + n1[0], p[1] + n1[1]), math.tan(math.atan2(cr, dt) / 4))]
            continue
        k = 1 / max(1 + dt, 0.0625)
        out.append((p[0] + (n0[0] + n1[0]) * k, p[1] + (n0[1] + n1[1]) * k))
    out.append((P2[-1][0] - u[-1][1] * d, P2[-1][1] + u[-1][0] * d))
    cuts = []
    S = _sides(out, False)
    cum = _cum(out, False)
    for i in range(len(S)):   # crossings of the raw copy with itself
        for j in range(i + 2, len(S)):
            (a, b), (c, e) = S[i], S[j]
            h = line_hit(a, (b[0] - a[0], b[1] - a[1]), c, (e[0] - c[0], e[1] - c[1]))
            if h and 0 <= h[0] <= 1 and 0 <= h[1] <= 1:
                cuts += [cum[i] + h[0] * (cum[i + 1] - cum[i]), cum[j] + h[1] * (cum[j + 1] - cum[j])]
    marks = sorted({0.0, cum[-1], *cum, *cuts})
    keep = []
    for a, b in zip(marks, marks[1:]):
        if b - a < 1e-9:
            continue
        q = sub_path(out, False, a, b)
        m = ((q[0][0] + q[-1][0]) / 2, (q[0][1] + q[-1][1]) / 2)
        if nearest(P2, False, *m)[0] >= abs(d) * 0.995 - 1e-7:
            keep.append(q)
    return [p if not c else [*p, p[0]] for p, c in join(keep, 1e-6)] if keep else []


def split_region(outer, holes, paths):
    """Pieces of a region cut by any open / closed paths [(points, closed)] -> list of regions."""
    from .trace_ops import face_regions
    o, hs = region(outer, holes)
    segs = [[*a[:2], *b[:2]] for r in [o, *hs] for a, b in _sides(r, True)]
    segs += [[*a[:2], *b[:2]] for P, c in paths for a, b in _sides(P, c)]
    x0, y0, x1, y1 = SG.bbox(o)
    tol = max(math.hypot(x1 - x0, y1 - y0) * 1e-7, 1e-6)
    g = SG.PlanarGraph(segs, snap=tol, gap=0.0, close_gaps=False)
    out = []
    for r, h in face_regions(g, tol):
        x, y = _region_point(r, h)
        if SG.pip(x, y, o) and not any(SG.pip(x, y, q) for q in hs):
            out.append((r, h))
    return out


def _region_point(outer, holes):
    t = SG.triangulate(outer, holes)
    if not t:
        return outer[0]
    b = max(t, key=lambda q: abs(SG.area(q)))
    return sum(p[0] for p in b) / 3, sum(p[1] for p in b) / 3


def thickness_at(ring, x, y, angle):
    """(near, far) signed distances from (x, y) to the outline along ``angle`` (radians) on both sides, or None."""
    d = (math.cos(angle), math.sin(angle))
    t = []
    for a, b in _sides(ring, True):
        h = line_hit((x, y), d, a, (b[0] - a[0], b[1] - a[1]))
        if h and -1e-9 <= h[1] <= 1 + 1e-9:
            t.append(h[0])
    lo, hi = [v for v in t if v <= 1e-6], [v for v in t if v >= -1e-6]
    return (max(lo), min(hi)) if lo and hi else None


# ============================================================================ arrangement of several boxes
def polar_steps(n, total_deg):
    """Rotation of each copy (degrees) of a polar array: a full circle does not repeat the first one."""
    n = int(n)
    if n < 2:
        raise ValueError("At least 2 items are needed.")
    step = total_deg / n if abs(abs(total_deg) - 360) < 1e-9 else total_deg / (n - 1)
    return [step * k for k in range(1, n)]


ALIGN = ("left", "right", "top", "bottom", "cx", "cy")


def align_moves(boxes, how):
    """(dx, dy) of every box (x0, y0, x1, y1) so that they line up with the common edge / with the first centre."""
    if how == "left":
        v = min(b[0] for b in boxes)
        return [(v - b[0], 0.0) for b in boxes]
    if how == "right":
        v = max(b[2] for b in boxes)
        return [(v - b[2], 0.0) for b in boxes]
    if how == "bottom":
        v = min(b[1] for b in boxes)
        return [(0.0, v - b[1]) for b in boxes]
    if how == "top":
        v = max(b[3] for b in boxes)
        return [(0.0, v - b[3]) for b in boxes]
    if how in ("cx", "cy"):
        k = 0 if how == "cx" else 1
        v = (boxes[0][k] + boxes[0][k + 2]) / 2
        m = [v - (b[k] + b[k + 2]) / 2 for b in boxes]
        return [(d, 0.0) if k == 0 else (0.0, d) for d in m]
    raise ValueError(f"unknown alignment '{how}'")


def distribute_moves(boxes, axis):
    """Equal clear gaps between the boxes along 'x' or 'y'; the outer two stay."""
    if len(boxes) < 3:
        raise ValueError("Select three or more items to distribute.")
    k = 0 if axis == "x" else 1
    o = sorted(range(len(boxes)), key=lambda i: boxes[i][k] + boxes[i][k + 2])
    size = [boxes[i][k + 2] - boxes[i][k] for i in o]
    gap = (boxes[o[-1]][k + 2] - boxes[o[0]][k] - sum(size)) / (len(o) - 1)
    pos, out = boxes[o[0]][k], [(0.0, 0.0)] * len(boxes)
    for i, s in zip(o, size):
        d = pos - boxes[i][k]
        out[i] = (d, 0.0) if k == 0 else (0.0, d)
        pos += s + gap
    return out
