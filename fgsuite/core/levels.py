"""Heights of pipes that are drawn in 3D.

The plan of a drawing is flat (picks, faces and snaps need it so); this module reads the third coordinate the drawing
index keeps next to it. A line drawn at Z = 0 has no height: the functions answer None and the caller uses the typed one.

* ``follow``: one click on a centre line -> the pipe in 3D. Lines are joined where they meet in SPACE, so risers are
  followed and pipes that only cross in the plan are not mixed.
* ``of_path``: a pipe found in the plan from its two edge lines -> its height at every corner.
* ``pipes_from_lines``: selected drawing lines -> pipe items.
"""
from __future__ import annotations

import math

import numpy as np

from . import cad as C
from . import geom_ops as GO
from .spatial import BoxTree
from .tolerances import WORLD

FLAT = 1e-3          # m: a line that stays closer than this to Z = 0 carries no height
STRAIGHT = math.cos(math.radians(25.0))
PIPE_TYPES = ("pipe", "pipe_run")
NOTE = "height from the drawing"


class Levels:
    """Every drawn line that carries a height, in local metres: ``ent`` = [(N, 3) points], ``src`` = its id in the
    drawing index (-1 = vertical line, which the plan does not hold)."""

    def __init__(self, idx, st, ids, skip=()):
        tf = st.transform()
        c, n = math.cos(math.radians(tf.rot_deg)), math.sin(math.radians(tf.rot_deg))
        R = np.array([[c, n], [-n, c]]) * tf.scale
        o = np.array([tf.origin_x, tf.origin_y])

        def local(q, z):
            return np.column_stack([(q - o) @ R, np.asarray(z, float) * tf.scale])
        self.ent, self.src, self.closed, self.layer = [], [], [], []
        for i in map(int, ids):
            for z in idx.heights(i):
                self.ent.append(local(idx.polys[i], z))
                self.src.append(i)
                self.closed.append(bool(idx.closed[i]))
                self.layer.append(str(idx.layers[i]))
        for lay, q in idx.vertical:
            if str(lay).lower() not in skip:
                self.ent.append(local(q[:, :2], q[:, 2]))
                self.src.append(-1)
                self.closed.append(False)
                self.layer.append(str(lay))
        n = [len(q) - 1 for q in self.ent]
        self.A = np.concatenate([q[:-1] for q in self.ent]) if n else np.zeros((0, 3))
        self.B = np.concatenate([q[1:] for q in self.ent]) if n else np.zeros((0, 3))
        self.eid = np.repeat(np.arange(len(n)), n)                                  # segment -> line
        self.pos = np.concatenate([np.arange(k) for k in n]) if n else np.zeros(0, int)   # ... and its place in it
        self.tree = BoxTree(np.column_stack([np.minimum(self.A, self.B)[:, :2], np.maximum(self.A, self.B)[:, :2]]))

    def near(self, x, y, r):
        """(segment ids, distance in plan, point on the segment) within r of a plan point."""
        k = self.tree.query(x - r, y - r, x + r, y + r)
        A, D = self.A[k], self.B[k] - self.A[k]
        t = np.clip(((x - A[:, 0]) * D[:, 0] + (y - A[:, 1]) * D[:, 1]) / np.maximum((D[:, :2] ** 2).sum(1), 1e-30), 0, 1)
        P = A + t[:, None] * D
        d = np.hypot(P[:, 0] - x, P[:, 1] - y)
        m = d <= r
        return k[m], d[m], P[m]


_LAST: dict = {}


def of_session(s) -> Levels | None:
    """The lines with heights of the open drawing (visible, unlocked layers); None when everything is at Z = 0."""
    from . import cad_convert as K
    idx = C.get_index(s.source)
    if not idx.has_z:
        return None
    key = K.trace_key(s, 0, 0, "snap")
    if key not in _LAST:
        st = s.cad_settings()
        skip = K.trace_layers_skipped(s, "snap")
        lv = Levels(idx, st, K._visible_ids(idx, skip, st.window), skip)
        _LAST.clear()
        _LAST[key] = lv
    return _LAST[key]


def _unit(v):
    n = float(np.linalg.norm(v))
    return v / n if n > 1e-12 else None


def _modelled(items, x, y, z) -> bool:
    """Is there already a pipe through this point?"""
    from . import shapes as SH
    for it in items or ():
        if it.kind not in ("run", "pipe"):
            continue
        path = [(*p, it.z)[:3] if len(p) < 3 else p for p in it.path] if it.kind == "run" else [(it.x1, it.y1, it.z), (it.x2, it.y2, it.z)]
        n = SH.nearest_on_path(path, x, y)
        if n and n[0] < .02 and abs(n[1][2] - z) < .02:
            return True
    return False


# ============================================================================ a centre line in space
def follow(lv: Levels | None, x: float, y: float, r: float, tol: float = 0.01, items=()) -> dict | None:
    """The pipe whose centre line passes (x, y): {path [[x, y, z]], length, levels, more, steps}, or None when the lines
    there carry no height. Of several pipes above each other the lowest one that is not in ``items`` yet is taken
    (``more`` = how many are left). ``steps``: ends where a line goes on in the plan at another height."""
    if lv is None:
        return None
    k, d, P = lv.near(x, y, r)
    if not len(k):
        return None
    m = d <= d.min() + 1e-3
    cand = {}
    for j, p in zip(k[m], P[m]):
        cand.setdefault(int(lv.eid[j]), p)
    rank = sorted((abs(p[2]) < FLAT, _modelled(items, *p), float(p[2]), e) for e, p in cand.items())
    level = {round(q[2], 3) for q in rank if not q[0] and not q[1]}
    first = rank[0][3]
    q0 = lv.ent[first]
    seen, steps = {first}, []
    if lv.closed[first] or np.linalg.norm(q0[0] - q0[-1]) <= tol:
        pts = list(q0)
    else:
        fw = _walk(lv, list(q0), seen, tol, steps)
        pts = _walk(lv, fw[::-1], seen, tol, steps)[::-1]
    pts = simplify(pts, 1e-4)
    if np.abs(pts[:, 2]).max() < FLAT:
        return None
    return {"path": _round(pts), "length": round(float(np.linalg.norm(np.diff(pts, axis=0), axis=1).sum()), 3), **span(pts),
            "more": len(level - {round(rank[0][2], 3)}), "steps": steps}


def _walk(lv, pts, seen, tol, steps):
    """Go on from the last point: the only line that starts there, else the one that goes straight on."""
    while True:
        P = pts[-1]
        din = next((u for u in (_unit(P - q) for q in pts[-2::-1] if np.linalg.norm(P - q) > tol) if u is not None), None)
        if din is None:
            return pts
        k, _, _ = lv.near(P[0], P[1], tol)
        ends, mids, others = [], [], []
        for e in {int(e) for e in lv.eid[k]} - seen:
            q = lv.ent[e]
            a, b = np.linalg.norm(q[0] - P), np.linalg.norm(q[-1] - P)
            if min(a, b) <= tol:
                ends.append((e, q[1:] if a <= b else q[-2::-1]))
                continue
            for j in k[lv.eid[k] == e]:                      # passes through: both ways are possible
                D = lv.B[j] - lv.A[j]
                t = float(np.clip((P - lv.A[j]) @ D / max(D @ D, 1e-30), 0, 1))
                gap = lv.A[j] + t * D - P
                i = int(lv.pos[j])
                if np.linalg.norm(gap) <= tol:
                    mids += [(e, q[i + 1:]), (e, q[i::-1])]
                    break
            else:
                z = min((q[0], q[-1]), key=lambda v: math.hypot(v[0] - P[0], v[1] - P[1]))
                if math.hypot(z[0] - P[0], z[1] - P[1]) <= tol:
                    others.append(float(z[2]))

        def turn(rest):
            u = next((u for u in (_unit(v - P) for v in rest if np.linalg.norm(v - P) > tol) if u is not None), None)
            return -2.0 if u is None else float(u @ din)
        best = max(ends + mids, key=lambda c: turn(c[1]), default=None)
        if best is not None and not (turn(best[1]) > STRAIGHT or len(ends) == 1 and not mids and turn(best[1]) > -.99):
            best = None
        if best is None:
            if others and not ends and not mids:
                z = min(others, key=lambda v: abs(v - P[2]))
                steps.append({"x": round(float(P[0]), 4), "y": round(float(P[1]), 4), "z": round(float(P[2]), 4), "to": round(z, 4)})
            return pts
        seen.add(best[0])
        pts = pts + list(best[1])


def simplify(pts, tol):
    """Ramer-Douglas-Peucker in space."""
    P = np.asarray(pts, float).reshape(-1, 3)
    keep = np.zeros(len(P), bool)
    keep[[0, -1]] = True
    todo = [(0, len(P) - 1)]
    while todo:
        i, j = todo.pop()
        if j <= i + 1:
            continue
        D, S = P[j] - P[i], P[i + 1:j] - P[i]
        t = np.clip(S @ D / max(D @ D, 1e-30), 0, 1)
        d = np.linalg.norm(S - t[:, None] * D, axis=1)
        k = int(np.argmax(d))
        if d[k] > tol:
            keep[i + 1 + k] = True
            todo += [(i, i + 1 + k), (i + 1 + k, j)]
    return P[keep]


def _round(pts):
    return [[round(float(v), 4) + 0.0 for v in p] for p in pts]


def span(pts) -> dict:
    """Lowest and highest centre line of a path."""
    z = np.asarray(pts, float)[:, 2]
    return {"levels": [round(float(z.min()), 4), round(float(z.max()), 4)]}


# ============================================================================ a pipe found in the plan
def of_path(lv: Levels | None, path, od: float = 0.0, at=None, items=()) -> list | None:
    """The plan path with the height of the lines it was found from (the centre line, or the edges at half the
    diameter, which are taken as drawn at centre-line height). None when most of the path has no line with a height.
    A corner where the height jumps gets a vertical leg."""
    P = [tuple(map(float, p[:2])) for p in path]
    L = [math.dist(a, b) for a, b in zip(P, P[1:])]
    if lv is None or not sum(L):
        return None
    cum = np.concatenate([[0.0], np.cumsum(L)])
    slack = .15 * od + .003
    found, asked = [], 0                       # (segment, length along, heights there)
    for i, (a, b) in enumerate(zip(P, P[1:])):
        if L[i] < 1e-6:
            continue
        ux, uy = (b[0] - a[0]) / L[i], (b[1] - a[1]) / L[i]
        for f in (.08, .3, .5, .7, .92):
            x, y = a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1])
            k, d, Q = lv.near(x, y, od / 2 + slack)
            D = lv.B[k] - lv.A[k]
            n = np.hypot(D[:, 0], D[:, 1])
            ok = (n > 1e-9) & (np.abs(D[:, 0] * uy - D[:, 1] * ux) <= .09 * n) & ((d <= slack) | (np.abs(d - od / 2) <= slack))
            if not ok.any():
                continue
            asked += L[i]
            z = [float(v) for v in Q[ok][:, 2] if abs(v) >= FLAT]
            if z:
                found.append((i, cum[i] + f * L[i], z))
    if not found or sum(L[q[0]] for q in found) < .5 * asked:
        return None
    # pipes above each other: start at the click with the lowest one that is not modelled yet and stay on it
    s0 = 0 if at is None else min(range(len(found)), key=lambda j: math.dist(at[:2], _along(P, cum, found[j][1])))
    x, y = _along(P, cum, found[s0][1])
    z0 = min(found[s0][2], key=lambda z: (_modelled(items, x, y, z), z))
    val = {s0: z0}
    for step in (1, -1):
        z, j = z0, s0 + step
        while 0 <= j < len(found):
            z = val[j] = min(found[j][2], key=lambda v: abs(v - z))
            j += step
    S = np.array([q[1] for q in found])
    Z = np.array([val[j] for j in range(len(found))])

    def seg_z(i, s):
        m = [j for j, q in enumerate(found) if q[0] == i]
        if not m:
            return None
        if len(m) == 1:
            return float(Z[m[0]])
        a, b = m[0], m[-1]
        return float(Z[a] + (Z[b] - Z[a]) * (s - S[a]) / (S[b] - S[a]))
    out = []
    for v, p in enumerate(P):
        zs = [z for z in ((seg_z(v - 1, cum[v]) if v else None), (seg_z(v, cum[v]) if v < len(P) - 1 else None)) if z is not None]
        if len(zs) == 2 and abs(zs[0] - zs[1]) > .05:
            out += [(*p, zs[0]), (*p, zs[1])]
        else:
            out.append((*p, sum(zs) / len(zs) if zs else float(np.interp(cum[v], S, Z))))
    return _round(out)


def _along(P, cum, s):
    i = min(max(int(np.searchsorted(cum, s)) - 1, 0), len(P) - 2)
    f = (s - cum[i]) / max(cum[i + 1] - cum[i], 1e-12)
    return P[i][0] + f * (P[i + 1][0] - P[i][0]), P[i][1] + f * (P[i + 1][1] - P[i][1])


def z_at(path, x, y) -> float:
    """Height of a pipe nearest to a plan point."""
    from . import shapes as SH
    return round(float(SH.nearest_on_path(path, x, y)[1][2]), 4)


# ============================================================================ selected lines
def pipes_from_lines(lv: Levels | None, ids, key: str, params, registry) -> tuple:
    """([Item], ids without a height). Lines are joined where they meet in space; every tier of lines lying above each
    other becomes a pipe, and vertical lines at their ends are taken along."""
    t = registry.get(key)
    if lv is None or key not in PIPE_TYPES:
        return [], list(ids)
    want, by = set(map(int, ids)), {}
    for e, i in enumerate(lv.src):
        if i in want and np.abs(lv.ent[e][:, 2]).max() >= FLAT:
            by.setdefault(i, []).append(e)
    if not by:
        return [], list(ids)
    tol, layers = WORLD["snap"], {}
    for e in (e for l in by.values() for e in l):
        layers.setdefault(lv.layer[e], []).append(e)
    p = registry.clean(key, params)
    out = []
    for lay, use in layers.items():
        ends = np.array([q for e in use for q in (lv.ent[e][0], lv.ent[e][-1])])
        up = [e for e, i in enumerate(lv.src) if i < 0 and lv.layer[e] == lay and
              min(np.linalg.norm(ends - q, axis=1).min() for q in (lv.ent[e][0], lv.ent[e][-1])) <= tol]
        for pts, closed in GO.join([lv.ent[e].tolist() for e in use + up], tol, dim=3):
            it = t.build({"pts": [(0.0, 0.0), (1.0, 0.0)], "closed": False}, p)[0]
            dz = {"bop": it.od / 2, "top": -it.od / 2}.get(p.get("ref"), 0.0)
            it.path = _round(simplify(pts + pts[:1] if closed else pts, WORLD["curve"]) + (0, 0, dz))
            it.z, it.layer, it.src, it.note = it.path[0][2], lay, "convert", NOTE
            out.append(it)
    return out, [i for i in ids if int(i) not in by]
