"""Planar graph of a drawing for interactive SURFACE TRACING (web converter, step "Trace").

Everything here works in local metres (the web canvas frame). Built once per (window, visible layers, frame,
tolerances) and cached by the server; queries are fast:

  * ``PlanarGraph(segs, snap, gap)``
      1. candidate pairs from a uniform grid (each segment is sampled along its length, so long diagonal
         lines do not fill whole bounding boxes of cells);
      2. every pair is intersected (proper crossings, T-junctions within ``snap``, collinear overlaps) and the
         segments are split at those points;
      3. end points closer than ``snap`` are merged into one node;
      4. small gaps are closed: a dangling end within ``gap`` of another node or of an edge gets a CLOSURE edge
         (kept apart so the UI can show where the outline was closed);
      5. faces by the leftmost-turn walk over half-edges (bounded faces are counter-clockwise, area > 0).
  * ``pick(x, y)``      smallest bounded face that contains the point -> outline, area, closures used
  * ``snap(x, y, r)``   end point > intersection > midpoint > nearest > perpendicular (from the previous point)
  * ``chains(a, b)``    walk along the graph from node b (coming from a) until the next branch node
  * ``split_polygon``   cut a surface by a line (pieces add up to the original area)
  * ``triangulate``     ear clipping with holes (bridged), used by the 3D writer and the 3D preview
"""
from __future__ import annotations

import math

import numpy as np

SNAP_KINDS = ("end", "int", "mid", "near", "perp")


# ============================================================================ small polygon helpers
def area(pts) -> float:
    n = len(pts)
    if n < 3:
        return 0.0
    s = 0.0
    for i in range(n):
        x1, y1 = pts[i][0], pts[i][1]
        x2, y2 = pts[(i + 1) % n][0], pts[(i + 1) % n][1]
        s += x1 * y2 - x2 * y1
    return s / 2.0


def pip(x, y, pts) -> bool:
    c = False
    n = len(pts)
    j = n - 1
    for i in range(n):
        xi, yi = pts[i][0], pts[i][1]
        xj, yj = pts[j][0], pts[j][1]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-300) + xi:
            c = not c
        j = i
    return c


def _pip_np(x, y, P: np.ndarray) -> bool:
    xi, yi = P[:, 0], P[:, 1]
    xj, yj = np.roll(xi, 1), np.roll(yi, 1)
    cond = (yi > y) != (yj > y)
    with np.errstate(divide="ignore", invalid="ignore"):
        xc = (xj - xi) * (y - yi) / np.where(yj - yi == 0, 1e-300, yj - yi) + xi
    return bool(np.count_nonzero(cond & (x < xc)) % 2)


def simplify(pts, tol=1e-6):
    """Remove repeated points, spikes (A-B-A) and collinear vertices of a closed ring."""
    P = [tuple(p) for p in pts]
    changed = True
    while changed and len(P) > 3:
        changed = False
        out = []
        for p in P:
            if out and abs(out[-1][0] - p[0]) < tol and abs(out[-1][1] - p[1]) < tol:
                continue
            out.append(p)
        if len(out) > 1 and abs(out[0][0] - out[-1][0]) < tol and abs(out[0][1] - out[-1][1]) < tol:
            out.pop()
        n = len(out)
        keep = []
        for i in range(n):
            a, b, c = out[i - 1], out[i], out[(i + 1) % n]
            cr = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
            lab = math.hypot(b[0] - a[0], b[1] - a[1])
            lbc = math.hypot(c[0] - b[0], c[1] - b[1])
            if lab < tol or lbc < tol or abs(cr) <= tol * max(lab, lbc):
                changed = True  # collinear or spike: drop b
                continue
            keep.append(b)
        if len(keep) < 3:
            return keep
        P = keep
    return P


def inside_poly(inner, outer, tol=1e-6) -> bool:
    """All vertices of ``inner`` inside (or on) ``outer`` - containment test for parent / child surfaces."""
    if len(inner) < 3 or len(outer) < 3:
        return False
    ob = bbox(outer)
    ib = bbox(inner)
    if ib[0] < ob[0] - tol or ib[1] < ob[1] - tol or ib[2] > ob[2] + tol or ib[3] > ob[3] + tol:
        return False
    cx = sum(p[0] for p in inner) / len(inner)
    cy = sum(p[1] for p in inner) / len(inner)
    pts = list(inner) + [(cx, cy)]
    ins = 0
    for p in pts:
        if pip(p[0], p[1], outer) or _on_boundary(p, outer, max(tol, 1e-4)):
            ins += 1
    return ins == len(pts)


def _on_boundary(p, poly, tol):
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        if _seg_dist(p[0], p[1], a[0], a[1], b[0], b[1])[0] <= tol:
            return True
    return False


def bbox(pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def _seg_dist(x, y, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 <= 0 else max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / L2))
    px, py = x1 + t * dx, y1 + t * dy
    return math.hypot(x - px, y - py), (px, py), t


def is_axis_rect(pts, tol=1e-4) -> bool:
    P = simplify(pts)
    if len(P) != 4:
        return False
    b = bbox(P)
    return abs(abs(area(P)) - (b[2] - b[0]) * (b[3] - b[1])) <= tol * max(1.0, (b[2] - b[0]) * (b[3] - b[1]))


# ============================================================================ triangulation (with holes)
def _ear_clip(pts):
    n = len(pts)
    if n < 3:
        return []
    idx = list(range(n))
    if area(pts) < 0:
        idx.reverse()
    tris, guard = [], 0
    X, Y = np.array([p[0] for p in pts], float), np.array([p[1] for p in pts], float)
    live, blocked = np.ones(n, bool), {}      # blocked: an ear that is no ear -> the corner that lies in it

    def in_it(i0, i1, i2, a, b, c):
        """A corner inside the triangle (corners at the same place as its own are bridge duplicates), or None."""
        j = blocked.get((i0, i1, i2))
        if j is not None and live[j]:
            return j
        d1 = (b[0] - a[0]) * (Y - a[1]) - (b[1] - a[1]) * (X - a[0])
        d2 = (c[0] - b[0]) * (Y - b[1]) - (c[1] - b[1]) * (X - b[0])
        d3 = (a[0] - c[0]) * (Y - c[1]) - (a[1] - c[1]) * (X - c[0])
        w = np.flatnonzero((d1 > 1e-12) & (d2 > 1e-12) & (d3 > 1e-12) & live)
        w = [int(j) for j in w if j not in (i0, i1, i2) and tuple(pts[j][:2]) not in (a[:2], b[:2], c[:2])]
        if not w:
            return None
        blocked[(i0, i1, i2)] = w[0]
        return w[0]
    while len(idx) > 3 and guard < 20 * n:
        guard += 1
        m = len(idx)
        for k in range(m):
            i0, i1, i2 = idx[k - 1], idx[k], idx[(k + 1) % m]
            a, b, c = pts[i0], pts[i1], pts[i2]
            cr = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
            if cr <= 1e-14:
                continue
            if in_it(i0, i1, i2, a, b, c) is not None:
                continue
            tris.append((i0, i1, i2))
            live[idx.pop(k)] = False
            break
        else:  # degenerate leftovers: drop a collinear vertex and go on
            for k in range(len(idx)):
                a, b, c = pts[idx[k - 1]], pts[idx[k]], pts[idx[(k + 1) % len(idx)]]
                cr = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
                if abs(cr) <= 1e-12:
                    live[idx.pop(k)] = False
                    break
            else:
                break
    if len(idx) == 3:
        a, b, c = (pts[i] for i in idx)
        if abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])) > 1e-14:
            tris.append(tuple(idx))
    return tris


def _segs_cross(p1, p2, q1, q2):
    def o(a, b, c):
        v = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        return 0 if abs(v) < 1e-14 else (1 if v > 0 else -1)
    return o(p1, p2, q1) * o(p1, p2, q2) < 0 and o(q1, q2, p1) * o(q1, q2, p2) < 0


def _bridge(outer, hole):
    """Join a hole (clockwise) to the outer ring (counter-clockwise) with a two-way bridge."""
    hi = max(range(len(hole)), key=lambda i: (hole[i][0], hole[i][1]))
    m = hole[hi]
    cand = sorted(range(len(outer)), key=lambda i: (outer[i][0] - m[0]) ** 2 + (outer[i][1] - m[1]) ** 2)
    edges = [(outer[i], outer[(i + 1) % len(outer)]) for i in range(len(outer))] + \
            [(hole[i], hole[(i + 1) % len(hole)]) for i in range(len(hole))]
    pick = cand[0]
    for i in cand:
        p = outer[i]
        if any(_segs_cross(m, p, a, b) for a, b in edges if a != p and b != p and a != m and b != m):
            continue
        pick = i
        break
    ring = hole[hi:] + hole[:hi + 1]
    return outer[:pick + 1] + ring + outer[pick:]


def self_crossing(pts):
    """First pair of edges (i, j) of a closed outline that cross, or None."""
    n = len(pts)
    if n < 12:
        for i in range(n):
            a, b = pts[i], pts[(i + 1) % n]
            for j in range(i + 2, n):
                if not (i == 0 and j == n - 1) and _segs_cross(a, b, pts[j], pts[(j + 1) % n]):
                    return i, j
        return None
    A = np.array([p[:2] for p in pts], float)
    D = np.roll(A, -1, 0) - A

    def side(p, d, q):                    # sign of (d x (q - p)), 0 within the same limit as _segs_cross
        v = d[..., 0] * (q[..., 1] - p[..., 1]) - d[..., 1] * (q[..., 0] - p[..., 0])
        return np.where(np.abs(v) < 1e-14, 0, np.sign(v))
    B = np.roll(A, -1, 0)
    for i0 in range(0, n, 256):
        k = np.arange(i0, min(i0 + 256, n))
        p, d, e = A[k, None], D[k, None], B[k, None]
        x = (side(p, d, A[None]) * side(p, d, B[None]) < 0) & (side(A[None], D[None], p) * side(A[None], D[None], e) < 0)
        x &= np.arange(n)[None] >= k[:, None] + 2
        if i0 == 0:
            x[0, n - 1] = False
        if x.any():
            i, j = np.unravel_index(int(np.argmax(x)), x.shape)
            return int(i) + i0, int(j)
    return None


def untangle(pts) -> list:
    """Simple outlines (no crossing) that cover the same area as a self-crossing / self-touching one."""
    P = [tuple(map(float, p)) for p in simplify(pts)]
    if len(P) < 3:
        return []
    x0, y0, x1, y1 = bbox(P)
    tol = max(math.hypot(x1 - x0, y1 - y0) * 1e-7, 1e-7)
    g = PlanarGraph([[*P[i], *P[(i + 1) % len(P)]] for i in range(len(P))], snap=tol, gap=0.0, close_gaps=False)
    out = []
    for f in range(g.n_faces):
        if g.face_area[f] <= tol:
            continue
        ring = simplify([tuple(map(float, g.nodes[g.he_org[h]])) for h in g.face_ring(f)], tol=tol)
        tris = triangulate(ring) if len(ring) >= 3 else []
        if not tris:
            continue
        t = max(tris, key=lambda t: abs(area(t)))
        cx, cy = sum(p[0] for p in t) / 3, sum(p[1] for p in t) / 3
        if winding(cx, cy, P) != 0:
            out.append([[round(p[0], 4), round(p[1], 4)] for p in ring])
    return out


def union(polys) -> list:
    """Outlines of the union of several closed outlines (one per separate island; inner openings are filled)."""
    P = [[tuple(map(float, p[:2])) for p in simplify(q)] for q in polys if len(q) >= 3]
    if not P:
        return []
    x0, y0, x1, y1 = bbox([p for q in P for p in q])
    tol = max(math.hypot(x1 - x0, y1 - y0) * 1e-7, 1e-4)
    segs = [[*q[i], *q[(i + 1) % len(q)]] for q in P for i in range(len(q))]
    g = PlanarGraph(segs, snap=tol, gap=0.0, close_gaps=False)
    edges = set()
    for f in range(g.n_faces):
        if g.face_area[f] <= tol * tol:
            continue
        N_ = [int(g.he_org[h]) for h in g.face_ring(f)]
        tris = triangulate([tuple(map(float, g.nodes[n])) for n in N_])
        if not tris:
            continue
        t = max(tris, key=lambda t: abs(area(t)))
        cx, cy = sum(p[0] for p in t) / 3, sum(p[1] for p in t) / 3
        if any(winding(cx, cy, q) for q in P):
            edges |= set(zip(N_, N_[1:] + N_[:1]))
    nxt = {}
    for a, b in edges:
        if (b, a) not in edges:  # inner edges cancel out
            nxt.setdefault(a, []).append(b)
    out = []
    while nxt:
        a0 = next(iter(nxt))
        ring, a = [], a0
        while a in nxt:
            b = nxt[a].pop()
            if not nxt[a]:
                del nxt[a]
            ring.append(tuple(map(float, g.nodes[a])))
            a = b
            if a == a0:
                break
        ring = simplify(ring, tol=tol)
        if len(ring) >= 3 and area(ring) > tol * tol:  # clockwise rings are openings
            out.append([[round(p[0], 4), round(p[1], 4)] for p in ring])
    out.sort(key=lambda r: -abs(area(r)))
    return [r for k, r in enumerate(out) if not any(inside_poly(r, big) for big in out[:k])]


def winding(x, y, pts) -> int:
    """How many times the outline goes around the point."""
    w, n = 0, len(pts)
    for i in range(n):
        (x1, y1), (x2, y2) = pts[i][:2], pts[(i + 1) % n][:2]
        c = (x2 - x1) * (y - y1) - (x - x1) * (y2 - y1)
        if y1 <= y < y2 and c > 0:
            w += 1
        elif y2 <= y < y1 and c < 0:
            w -= 1
    return w


def triangulate(outer, holes=()):
    """Triangles (list of 3 points) of a polygon with optional holes (any orientation in)."""
    O = [tuple(p) for p in simplify(outer)]
    if len(O) < 3:
        return []
    if area(O) < 0:
        O.reverse()
    Hs = []
    for h in holes or ():
        H = [tuple(p) for p in simplify(h)]
        if len(H) >= 3:
            if area(H) > 0:
                H.reverse()
            Hs.append(H)
    Hs.sort(key=lambda h: -max(p[0] for p in h))
    want = area(O) + sum(area(h) for h in Hs)
    tris = best = None
    for how in ((_earcut, _bridged, _turned) if Hs else (_bridged, _earcut, _turned)):
        tris = how(O, Hs)
        miss = abs(sum(abs(area(t)) for t in tris) - want)
        if best is None or miss < best[0]:
            best = (miss, tris)
        if miss <= 1e-9 * max(want, 1.0):
            break
    return _conform(best[1], O + [p for H in Hs for p in H])


def _bridged(O, Hs):
    ring = O
    for H in Hs:
        ring = _bridge(ring, H)
    return [(ring[a], ring[b], ring[c]) for a, b, c in _ear_clip(ring)]


def _turned(O, Hs):
    """Aligned corners are what confuses the ear cutter: the same outline turned a little has none."""
    out = []
    for ang in (0.37, 1.13, 2.01):
        c, s, back = math.cos(ang), math.sin(ang), {}

        def f(p):
            q = (p[0] * c - p[1] * s, p[0] * s + p[1] * c)
            back[q] = p
            return q
        out = [tuple(back.get(p, p) for p in t) for t in _earcut([f(p) for p in O], [[f(p) for p in H] for H in Hs])]
        if abs(sum(abs(area(t)) for t in out) - area(O) - sum(area(h) for h in Hs)) <= 1e-9 * max(area(O), 1.0):
            break
    return out


def _earcut(O, Hs):
    from ezdxf.math.triangulation import mapbox_earcut_2d
    out = []
    for t in mapbox_earcut_2d(O, Hs):
        t = tuple((float(p.x), float(p.y)) for p in t)
        a = area(t)
        if abs(a) > 1e-14:
            out.append(t if a > 0 else t[::-1])
    return out


def _conform(tris, verts, tol=1e-7):
    """No corner of the outline lies inside the side of a triangle (a T-joint: the walls next to it would not share
    that side and the solid would not be watertight). Such triangles are divided at the corner."""
    if len(tris) < 2:
        return tris
    V = np.array(verts, float)
    A = np.array([t[k] for t in tris for k in range(3)], float)
    B = np.array([t[(k + 1) % 3] for t in tris for k in range(3)], float)
    D = B - A
    L2 = np.maximum((D ** 2).sum(1), 1e-30)
    R = V[None, :, :] - A[:, None, :]
    T = (R * D[:, None, :]).sum(2) / L2[:, None]
    off = np.abs(R[:, :, 0] * D[:, None, 1] - R[:, :, 1] * D[:, None, 0]) / np.sqrt(L2)[:, None]
    e = (tol / np.sqrt(L2))[:, None]
    on = (off <= tol) & (T > e) & (T < 1 - e)
    if not on.any():
        return tris
    out = []

    def split(t, pts):
        for k in range(3):
            a, b, c = t[k], t[(k + 1) % 3], t[(k + 2) % 3]
            d2 = (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2
            for p in pts:
                u = ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / (d2 or 1e-30)
                if 1e-9 < u < 1 - 1e-9 and p != a and p != b and \
                        abs((p[0] - a[0]) * (b[1] - a[1]) - (p[1] - a[1]) * (b[0] - a[0])) <= tol * math.sqrt(d2):
                    split((a, p, c), pts)
                    return split((p, b, c), pts)
        out.append(t)
    for i, t in enumerate(tris):
        k = np.nonzero(on[3 * i:3 * i + 3].any(0))[0]
        if len(k):
            split(t, [verts[j] for j in k])
        else:
            out.append(t)
    return out


# ============================================================================ grid helpers
def _uniq(a):
    """np.unique of whole numbers by sorting: for many millions quicker than its hash table."""
    a = np.sort(a)
    return a[np.r_[True, a[1:] != a[:-1]]] if len(a) else a


def _cells_for_segments(S: np.ndarray, h: float, ox: float, oy: float, pad: float):
    """(segment id, cell key) pairs: each segment is sampled every h/2 and every sample is widened by pad."""
    if not len(S):
        return np.zeros(0, np.int64), np.zeros(0, np.int64)
    L = np.hypot(S[:, 2] - S[:, 0], S[:, 3] - S[:, 1])
    ns = np.maximum(2, np.ceil(L / (h * 0.5)).astype(np.int64) + 1)
    sid = np.repeat(np.arange(len(S)), ns)
    start = np.repeat(np.cumsum(ns) - ns, ns)
    k = np.arange(len(sid)) - start
    t = k / (ns[sid] - 1)
    x = S[sid, 0] + t * (S[sid, 2] - S[sid, 0])
    y = S[sid, 1] + t * (S[sid, 3] - S[sid, 1])
    e = h * 0.25 + pad
    ids, keys = [], []
    for dx in (-e, e):
        for dy in (-e, e):
            cx = np.floor((x + dx - ox) / h).astype(np.int64)
            cy = np.floor((y + dy - oy) / h).astype(np.int64)
            ids.append(sid)
            keys.append(cx * 1_000_003 + cy)
    ids = np.concatenate(ids)
    keys = np.concatenate(keys)
    lo = int(keys.min())                      # one number per pair: sorting numbers is far quicker than sorting rows
    m = int(keys.max()) - lo + 1
    u = _uniq(ids * m + (keys - lo))
    return u // m, u % m + lo


class _Grid:
    """Sorted (cell key -> ids) lookup."""

    def __init__(self, ids, keys, h, ox, oy):
        o = np.argsort(keys, kind="stable")
        self.keys = keys[o]
        self.ids = ids[o]
        self.h, self.ox, self.oy = h, ox, oy

    def query(self, x0, y0, x1, y1, raw=False):
        """Ids in the cells of a box, each once in rising order; ``raw``: as they come, an id may repeat."""
        cx0 = int(math.floor((x0 - self.ox) / self.h))
        cx1 = int(math.floor((x1 - self.ox) / self.h))
        cy0 = int(math.floor((y0 - self.oy) / self.h))
        cy1 = int(math.floor((y1 - self.oy) / self.h))
        if cx1 - cx0 >= len(self.keys):                       # wider than everything there is
            return np.unique(self.ids)
        col = np.arange(cx0, cx1 + 1, dtype=np.int64) * 1_000_003
        lo, hi = self.keys.searchsorted(col + cy0, "left"), self.keys.searchsorted(col + cy1, "right")
        out = [self.ids[a:b] for a, b in zip(lo.tolist(), hi.tolist()) if b > a]
        if raw:
            return out[0] if len(out) == 1 else np.concatenate(out) if out else np.zeros(0, np.int64)
        return np.unique(np.concatenate(out)) if out else np.zeros(0, np.int64)


    def near(self, P, r):
        """All pairs (row of P, id in one of the cells within r of it); a pair may come more than once."""
        cx0, cx1 = (np.floor((P[:, 0] + s - self.ox) / self.h).astype(np.int64) for s in (-r, r))
        cy0, cy1 = (np.floor((P[:, 1] + s - self.oy) / self.h).astype(np.int64) for s in (-r, r))
        rows, ids = [], []
        for k in range(int((cx1 - cx0).max()) + 1 if len(P) else 0):
            q = np.nonzero(cx0 + k <= cx1)[0]
            col = (cx0[q] + k) * 1_000_003
            lo, hi = self.keys.searchsorted(col + cy0[q], "left"), self.keys.searchsorted(col + cy1[q], "right")
            n = hi - lo
            rows.append(np.repeat(q, n))
            ids.append(self.ids[np.repeat(lo - (np.cumsum(n) - n), n) + np.arange(int(n.sum()))])
        z = np.zeros(0, np.int64)
        return (np.concatenate(rows), np.concatenate(ids)) if rows else (z, z)


def _point_grid(P: np.ndarray, h: float, ox: float, oy: float) -> _Grid:
    cx = np.floor((P[:, 0] - ox) / h).astype(np.int64)
    cy = np.floor((P[:, 1] - oy) / h).astype(np.int64)
    return _Grid(np.arange(len(P)), cx * 1_000_003 + cy, h, ox, oy)


# ============================================================================ the graph
def _pairs(keys, ids, n, small=8):
    """Unique (a < b) pairs of ids sharing a cell; vectorised for small cells, triu for crowded ones."""
    if not len(keys):
        z = np.zeros(0, np.int64)
        return z, z
    o = np.argsort(keys, kind="stable")
    k, sid = keys[o], ids[o]
    uk, st, cnt = np.unique(k, return_index=True, return_counts=True)
    big = cnt > small + 1
    gsize = np.repeat(cnt, cnt)
    A, B = [], []
    m_small = gsize <= small + 1
    for d in range(1, small + 1):
        same = (k[d:] == k[:-d]) & m_small[d:]
        if not same.any():
            break
        A.append(sid[:-d][same])
        B.append(sid[d:][same])
    for s0, c in zip(st[big].tolist(), cnt[big].tolist()):
        g = sid[s0:s0 + c]
        i, j = np.triu_indices(c, 1)
        A.append(g[i])
        B.append(g[j])
    if not A:
        z = np.zeros(0, np.int64)
        return z, z
    a = np.concatenate(A)
    b = np.concatenate(B)
    lo, hi = np.minimum(a, b), np.maximum(a, b)
    m = lo != hi
    pr = lo[m] * n + hi[m]
    pr.sort()
    if len(pr):
        pr = pr[np.concatenate([[True], pr[1:] != pr[:-1]])]
    return pr // n, pr % n


class PlanarGraph:
    def __init__(self, segs, snap: float = 0.01, gap: float = 0.05, close_gaps: bool = True, only_lines: bool = False):
        """``only_lines``: which lines are near a place and nothing else (recognition needs no more, and it is much faster)."""
        S = np.asarray(segs, float).reshape(-1, 4)
        if len(S):
            S = S[np.hypot(S[:, 2] - S[:, 0], S[:, 3] - S[:, 1]) > snap * 0.25]
        self.snap, self.gap = float(snap), float(gap)
        self.segs = S
        self.n_input = len(S)
        self.overlaps = 0
        if not len(S):
            self.nodes = np.zeros((0, 2))
            self.edges = np.zeros((0, 2), np.int64)
            self.closure = np.zeros(0, bool)
            self.node_int = np.zeros(0, bool)
            self._faces()
            self._seg_grid = None
            return
        x0, y0 = S[:, [0, 2]].min(), S[:, [1, 3]].min()
        x1, y1 = S[:, [0, 2]].max(), S[:, [1, 3]].max()
        ext = max(x1 - x0, y1 - y0, 1e-6)
        self.ox, self.oy = x0 - 1.0, y0 - 1.0
        h = max(math.sqrt((x1 - x0 + 1e-3) * (y1 - y0 + 1e-3) / len(S)) * 0.6, 10 * snap, 2 * gap, ext / 4000)
        self.h = h
        ids, keys = _cells_for_segments(S, h, self.ox, self.oy, max(snap, 1e-9))
        self._seg_grid = _Grid(ids, keys, h, self.ox, self.oy)
        if only_lines:
            return
        self._split(S, ids, keys)
        if close_gaps and gap > 0:
            self._close_gaps()
        self._faces()

    def with_gaps_closed(self) -> "PlanarGraph":
        """The same graph with the small gaps closed (much cheaper than building it again from the segments)."""
        import copy
        g = copy.copy(self)
        for k in ("_egrid", "_eseg", "_comp", "_env"):
            g.__dict__.pop(k, None)
        if len(g.nodes) and g.gap > 0:
            g._close_gaps()
            g._faces()
        return g

    # ------------------------------------------------------------------ build
    def _split(self, S, ids, keys):
        snap = self.snap
        n = len(S)
        a, b = _pairs(keys, ids, n)
        P1, P2 = S[:, :2], S[:, 2:]
        R = P2 - P1
        Ln = np.hypot(R[:, 0], R[:, 1])
        lo = np.minimum(P1, P2) - snap
        hi = np.maximum(P1, P2) + snap
        # rows: (segment, t, flag) flag 0 = input end point, 1 = crossing, 2 = other split point
        ts = [np.stack([np.arange(n), np.zeros(n), np.zeros(n)], 1), np.stack([np.arange(n), np.ones(n), np.zeros(n)], 1)]
        CH = 1_000_000
        for c0 in range(0, len(a), CH):
            ca, cb = a[c0:c0 + CH], b[c0:c0 + CH]
            ov = (lo[ca, 0] <= hi[cb, 0]) & (lo[cb, 0] <= hi[ca, 0]) & (lo[ca, 1] <= hi[cb, 1]) & (lo[cb, 1] <= hi[ca, 1])
            ca, cb = ca[ov], cb[ov]
            if not len(ca):
                continue
            p, r, q, s = P1[ca], R[ca], P1[cb], R[cb]
            den = r[:, 0] * s[:, 1] - r[:, 1] * s[:, 0]
            qp = q - p
            La, Lb = Ln[ca], Ln[cb]
            npar = np.abs(den) / (La * Lb) > 1e-9
            with np.errstate(divide="ignore", invalid="ignore"):
                t = (qp[:, 0] * s[:, 1] - qp[:, 1] * s[:, 0]) / den
                u = (qp[:, 0] * r[:, 1] - qp[:, 1] * r[:, 0]) / den
            ta, tb = snap / La, snap / Lb
            hit = npar & (t >= -ta) & (t <= 1 + ta) & (u >= -tb) & (u <= 1 + tb)
            tc, uc = np.clip(t[hit], 0, 1), np.clip(u[hit], 0, 1)
            inner = ((tc > ta[hit]) & (tc < 1 - ta[hit]) & (uc > tb[hit]) & (uc < 1 - tb[hit])).astype(float)
            fl = np.where(inner > 0, 1.0, 2.0)
            ts.append(np.stack([ca[hit], tc, fl], 1))
            ts.append(np.stack([cb[hit], uc, fl], 1))
            par = ~npar
            if par.any():  # collinear overlaps: project the end points of each onto the other
                ap, bp = ca[par], cb[par]
                for (x, y) in ((ap, bp), (bp, ap)):
                    px, rx, Lx = P1[x], R[x], Ln[x]
                    for E in (P1[y], P2[y]):
                        v = E - px
                        dist = np.abs(v[:, 0] * rx[:, 1] - v[:, 1] * rx[:, 0]) / Lx
                        tt = (v[:, 0] * rx[:, 0] + v[:, 1] * rx[:, 1]) / (Lx * Lx)
                        ok = (dist <= snap) & (tt > 0) & (tt < 1)
                        ts.append(np.stack([x[ok], tt[ok], np.full(int(ok.sum()), 2.0)], 1))
        T = np.concatenate(ts)
        o = np.lexsort((T[:, 1], T[:, 0]))
        T = T[o]
        sid = T[:, 0].astype(np.int64)
        same = sid[1:] == sid[:-1]
        i0 = np.nonzero(same)[0]
        s_ = sid[i0]
        tA, tB = T[i0, 1], T[i0 + 1, 1]
        fA, fB = T[i0, 2], T[i0 + 1, 2]
        keep = (tB - tA) * Ln[s_] > snap * 0.25
        s_, tA, tB, fA, fB = s_[keep], tA[keep], tB[keep], fA[keep], fB[keep]
        PA = P1[s_] + tA[:, None] * R[s_]
        PB = P1[s_] + tB[:, None] * R[s_]
        pts = np.concatenate([PA, PB])
        fl = np.concatenate([fA, fB])
        node_of, nodes = self._merge_points(pts)
        m = len(PA)
        u, v = node_of[:m], node_of[m:]
        ok = u != v
        e = np.stack([np.minimum(u[ok], v[ok]), np.maximum(u[ok], v[ok])], 1)
        m0 = len(e)
        e = np.unique(e, axis=0) if len(e) else e.reshape(0, 2)
        self.overlaps = m0 - len(e)     # pieces of lines drawn on top of other lines (counted once)
        self.nodes = nodes
        self.edges = e.astype(np.int64)
        self.closure = np.zeros(len(e), bool)
        nn = len(nodes)
        self.node_end = np.bincount(node_of, (fl == 0).astype(float), minlength=nn) > 0
        self.node_int = (np.bincount(node_of, (fl == 1).astype(float), minlength=nn) > 0) & ~self.node_end

    def _merge_points(self, pts):
        snap = self.snap
        base = pts.min(0) - snap * 4
        q = np.floor((pts - base) / snap).astype(np.int64)
        K = int(q[:, 1].max()) + 4
        key = q[:, 0] * K + q[:, 1]
        uk, inv = np.unique(key, return_inverse=True)
        inv = inv.ravel()
        cnt = np.bincount(inv)
        cx = np.bincount(inv, pts[:, 0]) / cnt
        cy = np.bincount(inv, pts[:, 1]) / cnt
        parent = list(range(len(uk)))

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i
        close = []
        for n, d in enumerate((K, 1, K + 1, K - 1)):             # the cells beside, above and across
            j = np.minimum(np.searchsorted(uk, uk + d), len(uk) - 1)
            i = np.nonzero(uk[j] == uk + d)[0]
            j = j[i]
            ok = np.hypot(cx[i] - cx[j], cy[i] - cy[j]) < snap
            close.append(np.stack([i[ok], np.full(int(ok.sum()), n), j[ok]], 1))
        close = np.concatenate(close)
        for i, _n, j in close[np.lexsort((close[:, 1], close[:, 0]))].tolist():
            ri, rj = find(i), find(j)
            if ri != rj:
                parent[rj] = ri
        roots = np.array([find(i) for i in range(len(uk))])
        ur, rinv = np.unique(roots, return_inverse=True)
        w = cnt.astype(float)
        nx = np.bincount(rinv, cx * w) / np.bincount(rinv, w)
        ny = np.bincount(rinv, cy * w) / np.bincount(rinv, w)
        return rinv[inv], np.stack([nx, ny], 1)

    def _nearest_nodes(self, P):
        g = getattr(self, "_ngrid", None)
        if g is None or len(g.ids) != len(self.nodes):
            self._ngrid = g = _point_grid(self.nodes, max(self.snap * 4, 1e-6), self.ox, self.oy)
        out = []
        r = self.snap * 1.5
        for x, y in P:
            c = g.query(x - r, y - r, x + r, y + r)
            if len(c):
                d = np.hypot(self.nodes[c, 0] - x, self.nodes[c, 1] - y)
                j = int(np.argmin(d))
                if d[j] <= r:
                    out.append(int(c[j]))
        return np.array(out, np.int64)

    def degree(self):
        return np.bincount(self.edges.ravel(), minlength=len(self.nodes)) if len(self.edges) else \
            np.zeros(len(self.nodes), np.int64)

    def _close_gaps(self):
        gap = self.gap
        deg = self.degree()
        dang = np.nonzero(deg == 1)[0]
        if not len(dang):
            return
        N, E = self.nodes, self.edges
        ng = _point_grid(N, max(gap, 1e-6), self.ox, self.oy)
        joined = np.sort(E[:, 0] * len(N) + E[:, 1])             # edges hold their lower node first
        dset = set(dang.tolist())
        new_edges = []
        done = set()
        # 1) end point -> nearest node (dangling partners first)
        near = {}
        for c0 in range(0, len(dang), 50000):
            part = dang[c0:c0 + 50000]
            q, j = ng.near(N[part], gap)
            i = part[q]
            d = np.hypot(N[j, 0] - N[i, 0], N[j, 1] - N[i, 1])
            ok = (j != i) & (d <= gap) & (d >= 1e-12)
            i, j, d = i[ok], j[ok], d[ok]
            key = np.minimum(i, j) * len(N) + np.maximum(i, j)
            at = np.minimum(np.searchsorted(joined, key), max(len(joined) - 1, 0))
            ok = joined[at] != key
            i, j, d = i[ok], j[ok], d[ok]
            o = np.lexsort((j, i))
            for p, r, v in zip(i[o].tolist(), j[o].tolist(), d[o].tolist()):
                near.setdefault(p, []).append((r, v))
        for i in sorted(near):
            if i in done:
                continue
            best = None
            for j, d in near[i]:
                score = d - (gap if j in dset and j not in done else 0)
                if best is None or score < best[0]:
                    best = (score, j)
            j = best[1]
            new_edges.append((min(i, j), max(i, j)))
            done.add(i)
            if j in dset:
                done.add(j)
        # 2) remaining dangling ends -> nearest point on an edge (undershoot T)
        rest = np.array([i for i in dang.tolist() if i not in done], np.int64)
        split_new = []  # (edge index, x, y, from node)
        if len(rest):
            SA, SB = N[E[:, 0]], N[E[:, 1]]
            eids, ekeys = _cells_for_segments(np.concatenate([SA, SB], 1), self.h, self.ox, self.oy, gap)
            eg = _Grid(eids, ekeys, self.h, self.ox, self.oy)
            for c0 in range(0, len(rest), 20000):
                part = rest[c0:c0 + 20000]
                q, e = eg.near(N[part], 0.0)                     # the edges are in every cell within the gap
                i = part[q]
                ok = (E[e, 0] != i) & (E[e, 1] != i)
                i, e = i[ok], e[ok]
                R = SB[e] - SA[e]
                L2 = R[:, 0] ** 2 + R[:, 1] ** 2
                w = N[i] - SA[e]
                with np.errstate(divide="ignore", invalid="ignore"):
                    s = np.where(L2 > 1e-30, (w[:, 0] * R[:, 0] + w[:, 1] * R[:, 1]) / L2, 0.0)
                p = SA[e] + s[:, None] * R
                d = np.hypot(p[:, 0] - N[i, 0], p[:, 1] - N[i, 1])
                ok = (s > 1e-9) & (s < 1 - 1e-9) & (d <= gap)
                i, e, p, d = i[ok], e[ok], p[ok], d[ok]
                o = np.lexsort((e, d, i))
                i, e, p = i[o], e[o], p[o]
                k = np.nonzero(np.r_[True, i[1:] != i[:-1]])[0] if len(i) else []
                split_new += [(int(e[n]), float(p[n, 0]), float(p[n, 1]), int(i[n])) for n in k]
        n0, ne = len(N), len(E)
        nodes, edges, closure = [], [], []                       # what is added to the ones that are there
        for e in new_edges:
            edges.append(e)
            closure.append(True)
        # split edges at the projected points
        by_edge = {}
        for e, px, py, i in split_new:
            by_edge.setdefault(e, []).append((px, py, i))
        drop = set()
        for e, lst in by_edge.items():
            u, v = int(E[e, 0]), int(E[e, 1])
            (ux, uy), (vx, vy) = N[u].tolist(), N[v].tolist()
            L2 = (vx - ux) ** 2 + (vy - uy) ** 2 or 1e-30
            lst.sort(key=lambda r: ((r[0] - ux) * (vx - ux) + (r[1] - uy) * (vy - uy)) / L2)
            chain = [u]
            for px, py, i in lst:
                nodes.append((px, py))
                k = n0 + len(nodes) - 1
                chain.append(k)
                edges.append((min(i, k), max(i, k)))
                closure.append(True)
            chain.append(v)
            drop.add(e)
            for a, b in zip(chain, chain[1:]):
                if a != b:
                    edges.append((min(a, b), max(a, b)))
                    closure.append(bool(self.closure[e]) if e < len(self.closure) else False)
        old = np.ones(ne, bool)
        old[list(drop)] = False
        extra = np.array(edges, np.int64).reshape(-1, 2)
        ok = extra[:, 0] != extra[:, 1]
        E = np.concatenate([E[old], extra[ok]])
        C = np.concatenate([np.zeros(int(old.sum()), bool), np.array(closure, bool)[ok]])
        if len(E):
            key = E[:, 0] * (n0 + len(nodes) + 1) + E[:, 1]
            _, first = np.unique(key, return_index=True)
            first.sort()
            E, C = E[first], C[first]
        add = len(nodes)
        self.nodes = np.concatenate([N, np.array(nodes, float).reshape(-1, 2)])
        self.node_int = np.concatenate([self.node_int, np.zeros(add, bool)])
        self.node_end = np.concatenate([self.node_end, np.zeros(add, bool)])
        self.edges, self.closure = E, C

    # ------------------------------------------------------------------ faces
    def _faces(self):
        E = self.edges
        N = self.nodes
        nE = len(E)
        if not nE:
            self.he_org = self.he_dst = self.he_next = self.he_face = np.zeros(0, np.int64)
            self.face_area = np.zeros(0)
            self.face_bbox = np.zeros((0, 4))
            self.face_start = np.zeros(0, np.int64)
            self.n_faces = 0
            return
        org = np.empty(2 * nE, np.int64)
        dst = np.empty(2 * nE, np.int64)
        org[0::2], dst[0::2] = E[:, 0], E[:, 1]
        org[1::2], dst[1::2] = E[:, 1], E[:, 0]
        ang = np.arctan2(N[dst, 1] - N[org, 1], N[dst, 0] - N[org, 0])
        order = np.lexsort((ang, org))
        pos = np.empty_like(order)
        pos[order] = np.arange(len(order))
        deg = np.bincount(org, minlength=len(N))
        start = np.cumsum(deg) - deg
        twin = np.arange(2 * nE) ^ 1
        b = dst
        pt = pos[twin] - start[b]
        nxt = order[start[b] + (pt - 1) % deg[b]]
        lab, jump = np.arange(2 * nE), nxt                       # every ring takes the number of its first half edge
        while True:
            new = np.minimum(lab, lab[jump])
            if np.array_equal(new, lab):
                break
            lab, jump = new, jump[jump]
        fstart = np.nonzero(lab == np.arange(2 * nE))[0]
        face = np.searchsorted(fstart, lab)
        f = len(fstart)
        cr = N[org, 0] * N[dst, 1] - N[dst, 0] * N[org, 1]
        A = np.bincount(face, cr, minlength=f) / 2.0
        bb = np.full((f, 4), np.nan)
        bb[:, 0] = np.inf
        bb[:, 1] = np.inf
        bb[:, 2] = -np.inf
        bb[:, 3] = -np.inf
        np.minimum.at(bb[:, 0], face, N[org, 0])
        np.minimum.at(bb[:, 1], face, N[org, 1])
        np.maximum.at(bb[:, 2], face, N[org, 0])
        np.maximum.at(bb[:, 3], face, N[org, 1])
        self.he_org, self.he_dst, self.he_next, self.he_face = org, dst, nxt, face
        self.he_closure = np.repeat(self.closure, 2) if len(self.closure) else np.zeros(2 * nE, bool)
        self.face_area, self.face_bbox, self.face_start = A, bb, fstart
        self.n_faces = f
        self._adj_order, self._adj_start, self._adj_deg = order, start, deg

    def face_ring(self, f: int):
        h0 = int(self.face_start[f])
        hs = [h0]
        h = int(self.he_next[h0])
        guard = 0
        while h != h0 and guard < 10_000_000:
            hs.append(h)
            h = int(self.he_next[h])
            guard += 1
        return hs

    # ------------------------------------------------------------------ queries
    def pick(self, x: float, y: float, min_area: float = 1e-6):
        """Smallest bounded face around (x, y) -> dict(pts, area, closures) or None."""
        if not self.n_faces:
            return None
        A, B = self.face_area, self.face_bbox
        m = (A > min_area) & (B[:, 0] <= x) & (B[:, 2] >= x) & (B[:, 1] <= y) & (B[:, 3] >= y)
        cand = np.nonzero(m)[0]
        cand = cand[np.argsort(A[cand])]
        for f in cand.tolist():
            hs = self.face_ring(f)
            P = self.nodes[self.he_org[hs]]
            if _pip_np(x, y, P):
                pts = simplify([tuple(map(float, p)) for p in P], tol=self.snap * 0.05)
                clos = [[*map(float, self.nodes[self.he_org[h]]), *map(float, self.nodes[self.he_dst[h]])]
                        for h in hs if self.he_closure[h]]
                return {"pts": [[round(p[0], 4), round(p[1], 4)] for p in pts], "area": float(A[f]),
                        "closures": [[round(c, 4) for c in s] for s in clos], "face": int(f)}
        return None

    def snap_point(self, x: float, y: float, r: float, last=None, kinds=SNAP_KINDS):
        """Best snap point within r: end > int > mid > near > perp. Returns dict(kind, x, y) or None."""
        cands = []
        if len(self.nodes) and ("end" in kinds or "int" in kinds):
            g = getattr(self, "_ngrid", None)
            if g is None or len(g.ids) != len(self.nodes):
                self._ngrid = g = _point_grid(self.nodes, max(self.snap * 4, 1e-6), self.ox, self.oy)
            if (2 * r / g.h) ** 2 > 4000:  # very coarse zoom: use the segment grid instead
                c = None
            else:
                c = g.query(x - r, y - r, x + r, y + r)
            if c is not None and len(c):
                d = np.hypot(self.nodes[c, 0] - x, self.nodes[c, 1] - y)
                for kind, flag in (("end", self.node_end), ("int", self.node_int)):
                    if kind not in kinds:
                        continue
                    mm = (d <= r) & flag[c]
                    if mm.any():
                        j = int(np.argmin(np.where(mm, d, np.inf)))
                        cands.append((SNAP_KINDS.index(kind), float(d[j]), kind, *map(float, self.nodes[c[j]])))
        if self._seg_grid is not None and len(self.segs):
            c = self._seg_grid.query(x - r, y - r, x + r, y + r)
            if len(c):
                S = self.segs[c]
                if "end" in kinds:
                    for E in (S[:, :2], S[:, 2:]):
                        d = np.hypot(E[:, 0] - x, E[:, 1] - y)
                        j = int(np.argmin(d))
                        if d[j] <= r:
                            cands.append((0, float(d[j]), "end", float(E[j, 0]), float(E[j, 1])))
                if "mid" in kinds:
                    M = (S[:, :2] + S[:, 2:]) / 2
                    d = np.hypot(M[:, 0] - x, M[:, 1] - y)
                    j = int(np.argmin(d))
                    if d[j] <= r:
                        cands.append((2, float(d[j]), "mid", float(M[j, 0]), float(M[j, 1])))
                D = S[:, 2:] - S[:, :2]
                L2 = np.maximum((D ** 2).sum(1), 1e-30)
                if "near" in kinds:
                    t = np.clip(((x - S[:, 0]) * D[:, 0] + (y - S[:, 1]) * D[:, 1]) / L2, 0, 1)
                    px, py = S[:, 0] + t * D[:, 0], S[:, 1] + t * D[:, 1]
                    d = np.hypot(px - x, py - y)
                    j = int(np.argmin(d))
                    if d[j] <= r * 0.5:  # "nearest" captures closer than the others, so "perp" can win
                        cands.append((3, float(d[j]), "near", float(px[j]), float(py[j])))
                if "perp" in kinds and last is not None:
                    lx, ly = last
                    t = ((lx - S[:, 0]) * D[:, 0] + (ly - S[:, 1]) * D[:, 1]) / L2
                    ok = (t > 0) & (t < 1)
                    px, py = S[:, 0] + t * D[:, 0], S[:, 1] + t * D[:, 1]
                    d = np.where(ok, np.hypot(px - x, py - y), np.inf)
                    j = int(np.argmin(d))
                    if d[j] <= r:
                        cands.append((4, float(d[j]), "perp", float(px[j]), float(py[j])))
        if not cands:
            return None
        cands.sort(key=lambda c: (c[0], c[1]))
        _, d, kind, px, py = cands[0]
        if kind == "end":                       # the graph joins ends closer than its snap distance: take the drawn end
            d, px, py = min(((c[1], c[3], c[4]) for c in cands if c[2] == "end" and self._drawn_end(c[3], c[4])), default=(d, px, py))
        elif kind == "int":
            px, py = self._crossing(px, py)
        return {"kind": kind, "x": round(px, 5), "y": round(py, 5), "d": d}

    def _drawn_end(self, x, y, tol=1e-6):
        S = self.segs[self._seg_grid.query(x - tol, y - tol, x + tol, y + tol)]
        return bool(len(S)) and bool(((np.abs(S[:, [0, 2]] - x) <= tol) & (np.abs(S[:, [1, 3]] - y) <= tol)).any())

    def _crossing(self, x, y):
        """The crossing of the drawn lines a node stands for (it lies up to the snap distance beside it)."""
        r = self.snap * 1.5
        S = self.segs[self._seg_grid.query(x - r, y - r, x + r, y + r)]
        if not 1 < len(S) <= 400:
            return x, y
        D = S[:, 2:] - S[:, :2]
        t = np.clip(((x - S[:, 0]) * D[:, 0] + (y - S[:, 1]) * D[:, 1]) / np.maximum((D ** 2).sum(1), 1e-30), 0, 1)
        S = S[np.hypot(S[:, 0] + t * D[:, 0] - x, S[:, 1] + t * D[:, 1] - y) <= r][:40]
        best = None
        for i in range(len(S)):
            a, b = S[i, :2], S[i, 2:]
            for j in range(i):
                c, e = S[j, :2], S[j, 2:]
                u, v = b - a, e - c
                den = u[0] * v[1] - u[1] * v[0]
                if abs(den) < 1e-3 * math.hypot(*u) * math.hypot(*v):
                    continue
                s_, k = ((c[0] - a[0]) * v[1] - (c[1] - a[1]) * v[0]) / den, ((c[0] - a[0]) * u[1] - (c[1] - a[1]) * u[0]) / den
                if -.05 <= s_ <= 1.05 and -.05 <= k <= 1.05:
                    q = (float(a[0] + s_ * u[0]), float(a[1] + s_ * u[1]))
                    d = math.hypot(q[0] - x, q[1] - y)
                    if d <= r and (best is None or d < best[0]):
                        best = (d, q)
        return best[1] if best else (x, y)

    def nearest_node(self, x, y, r):
        if not len(self.nodes):
            return None
        d = np.hypot(self.nodes[:, 0] - x, self.nodes[:, 1] - y)
        j = int(np.argmin(d))
        return j if d[j] <= r else None

    def neighbours(self, n: int):
        s, d = self._adj_start[n], self._adj_deg[n]
        hs = self._adj_order[s:s + d]
        return [int(self.he_dst[h]) for h in hs]

    def chains(self, ax, ay, bx, by, r=None, max_nodes=20000, avoid=None):
        """From node b (reached from a) follow the graph through degree-2 nodes; one chain per branch.

        Never goes back the way it came: a branch that leaves b towards a (a may be several nodes away when the
        user clicked two far corners of one line) is skipped. A chain stops when it comes back to a point in
        ``avoid`` (the points already walked) and that point is included, so the caller can close the outline."""
        r = r if r is not None else max(self.snap * 3, 1e-4)
        a = self.nearest_node(ax, ay, r)
        b = self.nearest_node(bx, by, r)
        if b is None:
            return []
        deg = self.degree()
        inx, iny = (bx - ax, by - ay)
        Lin = math.hypot(inx, iny)
        av = None
        if avoid:
            A = np.asarray(avoid, float).reshape(-1, 2)
            av = A
        tol = max(self.snap * 2, 1e-6)
        out = []
        for c in self.neighbours(b):
            if c == a or c == b:
                continue
            ox_, oy_ = self.nodes[c] - self.nodes[b]
            Lo = math.hypot(ox_, oy_)
            if Lin > 1e-9 and Lo > 1e-12 and (inx * ox_ + iny * oy_) / (Lin * Lo) < -0.995:
                continue  # straight back along the line just walked
            path = [b, c]
            seen = {b, c} | ({a} if a is not None else set())
            prev, cur = b, c
            stop = av is not None and bool((np.hypot(av[:, 0] - self.nodes[c, 0], av[:, 1] - self.nodes[c, 1]) < tol).any())
            while not stop and deg[cur] == 2 and len(path) < max_nodes:
                nb = [k for k in self.neighbours(cur) if k != prev]
                if not nb:
                    break
                nxt_ = nb[0]
                path.append(nxt_)
                if nxt_ in seen:
                    break
                if av is not None and (np.hypot(av[:, 0] - self.nodes[nxt_, 0], av[:, 1] - self.nodes[nxt_, 1]) < tol).any():
                    break
                seen.add(nxt_)
                prev, cur = cur, nxt_
            turn = math.atan2(inx * oy_ - iny * ox_, inx * ox_ + iny * oy_)
            out.append((turn, [[round(float(self.nodes[k, 0]), 5), round(float(self.nodes[k, 1]), 5)]
                               for k in path[1:]]))
        out.sort(key=lambda t: abs(t[0]))  # straight on first, then the smaller turns
        return [p for _, p in out]

    def stats(self):
        deg = self.degree()
        return {"segments": int(self.n_input), "nodes": int(len(self.nodes)), "edges": int(len(self.edges)),
                "faces": int((self.face_area > 1e-6).sum()) if self.n_faces else 0,
                "closures": int(self.closure.sum()), "overlaps": int(self.overlaps), "dangling": int((deg == 1).sum())}

    def intersections(self, limit=20000):
        P = self.nodes[self.node_int]
        return np.round(P[:limit], 4).tolist()

    def closure_segments(self):
        E = self.edges[self.closure]
        return [[*map(float, self.nodes[u]), *map(float, self.nodes[v])] for u, v in E]


# ============================================================================ polylines -> segments
def polylines_to_segments(polys) -> np.ndarray:
    out = [np.concatenate([q[:-1], q[1:]], 1) for q in polys if len(q) > 1]
    return np.concatenate(out) if out else np.zeros((0, 4))


# ============================================================================ split a surface by a line
def split_polygon(pts, a, b):
    """Pieces of ``pts`` cut by the line through a-b (extended across the polygon); [] if it does not cut."""
    P = [tuple(map(float, p)) for p in simplify(pts)]
    if len(P) < 3:
        return []
    x0, y0, x1, y1 = bbox(P)
    diag = math.hypot(x1 - x0, y1 - y0) + 1.0
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dy)
    if L < 1e-9:
        return []
    ux, uy = dx / L, dy / L
    cx, cy = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    # project the polygon centre to the line, then reach past the polygon on both sides
    t0 = (x0 + x1) / 2 - cx, (y0 + y1) / 2 - cy
    tt = t0[0] * ux + t0[1] * uy
    mx, my = cx + tt * ux, cy + tt * uy
    cut = [mx - ux * diag * 2, my - uy * diag * 2, mx + ux * diag * 2, my + uy * diag * 2]
    segs = [[P[i][0], P[i][1], P[(i + 1) % len(P)][0], P[(i + 1) % len(P)][1]] for i in range(len(P))] + [cut]
    tol = max(diag * 1e-7, 1e-7)
    g = PlanarGraph(segs, snap=tol, gap=0.0, close_gaps=False)
    out = []
    for f in range(g.n_faces):
        if g.face_area[f] <= tol:
            continue
        ring = simplify([tuple(map(float, g.nodes[g.he_org[h]])) for h in g.face_ring(f)], tol=tol)
        if len(ring) < 3:
            continue
        tris = triangulate(ring)
        if not tris:
            continue
        big = max(tris, key=lambda t: abs(area(t)))
        qx = sum(p[0] for p in big) / 3
        qy = sum(p[1] for p in big) / 3
        if pip(qx, qy, P):
            out.append([[round(p[0], 5), round(p[1], 5)] for p in ring])
    return out if len(out) > 1 else []


# ============================================================================ pipe from its two edge lines
def nearest_segment(g: "PlanarGraph", x: float, y: float, r: float):
    if g._seg_grid is None or not len(g.segs):
        return None
    c = g._seg_grid.query(x - r, y - r, x + r, y + r)
    if not len(c):
        return None
    S = g.segs[c]
    D = S[:, 2:] - S[:, :2]
    L2 = np.maximum((D ** 2).sum(1), 1e-30)
    t = np.clip(((x - S[:, 0]) * D[:, 0] + (y - S[:, 1]) * D[:, 1]) / L2, 0, 1)
    d = np.hypot(S[:, 0] + t * D[:, 0] - x, S[:, 1] + t * D[:, 1] - y)
    j = int(np.argmin(d))
    return S[j].tolist() if d[j] <= r else None


def _collinear_extent(g, seg, tol):
    """Extend a segment along collinear pieces that touch it (pipe edges are often broken at fittings/texts)."""
    x1, y1, x2, y2 = seg
    L = math.hypot(x2 - x1, y2 - y1) or 1e-12
    ux, uy = (x2 - x1) / L, (y2 - y1) / L
    lo, hi = 0.0, L
    S = g.segs
    for _ in range(50):
        grew = False
        for end, sign in ((lo, -1), (hi, 1)):
            px, py = x1 + ux * end, y1 + uy * end
            c = g._seg_grid.query(px - tol, py - tol, px + tol, py + tol)
            for k in c.tolist():
                a = S[k]
                v1 = (a[0] - x1, a[1] - y1)
                v2 = (a[2] - x1, a[3] - y1)
                if abs(-v1[0] * uy + v1[1] * ux) > tol or abs(-v2[0] * uy + v2[1] * ux) > tol:
                    continue
                t1 = v1[0] * ux + v1[1] * uy
                t2 = v2[0] * ux + v2[1] * uy
                a0, a1 = min(t1, t2), max(t1, t2)
                if a0 <= hi + tol and a1 >= lo - tol and (a0 < lo - 1e-9 or a1 > hi + 1e-9):
                    lo, hi = min(lo, a0), max(hi, a1)
                    grew = True
        if not grew:
            break
    return x1, y1, ux, uy, lo, hi


def pipe_from_edges(g: "PlanarGraph", p1, p2, r: float, max_angle_deg: float = 2.0):
    """Two clicks on the two edge lines of a pipe -> centre line (overlap of both edges) and outside diameter."""
    s1 = nearest_segment(g, p1[0], p1[1], r)
    s2 = nearest_segment(g, p2[0], p2[1], r)
    if s1 is None or s2 is None:
        return {"error": "Click exactly on the two edge lines of the pipe."}
    tol = max(g.snap, 1e-4)
    x1, y1, ux, uy, lo1, hi1 = _collinear_extent(g, s1, tol)
    a2 = math.atan2(s2[3] - s2[1], s2[2] - s2[0])
    a1 = math.atan2(uy, ux)
    dif = abs((math.degrees(a2 - a1) + 90) % 180 - 90)
    if dif > max_angle_deg:
        return {"error": f"The two lines are not parallel ({dif:.1f} deg)."}
    # distance of line 2 from line 1 (signed, along the normal)
    nx, ny = -uy, ux
    m2 = ((s2[0] + s2[2]) / 2 - x1, (s2[1] + s2[3]) / 2 - y1)
    off = m2[0] * nx + m2[1] * ny
    od = abs(off)
    if od < 0.005:
        return {"error": "Both clicks are on the same line."}
    xb, yb, ub, vb, lo2, hi2 = _collinear_extent(g, s2, tol)
    t_b0 = (xb + ub * lo2 - x1) * ux + (yb + vb * lo2 - y1) * uy
    t_b1 = (xb + ub * hi2 - x1) * ux + (yb + vb * hi2 - y1) * uy
    lo, hi = max(lo1, min(t_b0, t_b1)), min(hi1, max(t_b0, t_b1))
    if hi - lo < 0.01:
        return {"error": "The two edge lines do not overlap."}
    cx, cy = x1 + nx * off / 2, y1 + ny * off / 2
    return {"x1": round(cx + ux * lo, 4), "y1": round(cy + uy * lo, 4), "x2": round(cx + ux * hi, 4),
            "y2": round(cy + uy * hi, 4), "od": round(od, 4), "length": round(hi - lo, 3)}
