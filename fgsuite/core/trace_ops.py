"""Tracing on top of the planar graph of the drawing (``surface_graph.PlanarGraph``), headless.

* ``auto_trace``     closed loop from one click: which loop is wanted is a POLICY (see ``POLICIES``), islands inside it
                     come back as holes, and when nothing closed is there the nearest open gaps are returned with their size.
* ``gaps``           every open line end with something to connect to: ``{a, b, d, kind}``; ``bridge`` lines of the
                     session are added to the graph, the DXF is never changed.
* ``shortest_path``  way along the drawing lines between two points (magnetic tracing), with time and node limits.
* ``face_regions``   all closed areas as (outer, holes).
"""
from __future__ import annotations

import heapq
import math
import time

import numpy as np

from . import surface_graph as SG
from .tolerances import LIMITS, WORLD

POLICIES = {"inner": "smallest closed area around the click", "shortest": "shortest closed loop through the nearest line",
            "outer": "outer envelope of everything connected to it"}


# ============================================================================ components, islands
def components(g) -> np.ndarray:
    """Component number of every node (connected lines have the same number); kept on the graph."""
    c = getattr(g, "_comp", None)
    if c is not None:
        return c
    n = len(g.nodes)
    lab = np.arange(n)
    if len(g.edges):
        u, v = g.edges[:, 0], g.edges[:, 1]
        while True:   # label propagation with pointer jumping: a few vectorised rounds
            m = np.minimum(lab[u], lab[v])
            new = lab.copy()
            np.minimum.at(new, u, m)
            np.minimum.at(new, v, m)
            np.minimum.at(new, lab[u], m)
            np.minimum.at(new, lab[v], m)
            new = new[new]
            if (new == lab).all():
                break
            lab = new
    g._comp = lab
    return lab


def _envelopes(g):
    """Outer walk of every component: (face ids, bbox) of the clockwise faces with a real area."""
    e = getattr(g, "_env", None)
    if e is None:
        f = np.nonzero(g.face_area < -1e-9)[0] if g.n_faces else np.zeros(0, np.int64)
        g._env = e = (f, g.face_bbox[f] if len(f) else np.zeros((0, 4)))
    return e


def _ring(g, f, tol=None):
    hs = g.face_ring(int(f))
    return hs, SG.simplify([tuple(map(float, g.nodes[g.he_org[h]])) for h in hs], tol=g.snap * 0.05 if tol is None else tol)


def islands(g, f, min_area=None):
    """Outlines lying loose inside face f (columns, cutouts), only the outermost of nested ones."""
    min_area = WORLD["min_hole"] if min_area is None else min_area
    env, B = _envelopes(g)
    if not len(env):
        return []
    P = g.nodes[g.he_org[g.face_ring(int(f))]]
    b = g.face_bbox[int(f)]
    m = (B[:, 0] > b[0]) & (B[:, 1] > b[1]) & (B[:, 2] < b[2]) & (B[:, 3] < b[3]) & (g.face_area[env] < -min_area)
    comp = components(g)
    own = comp[g.he_org[g.face_start[int(f)]]]
    out = []
    for q in env[m][np.argsort(g.face_area[env[m]])].tolist():   # largest first
        n0 = g.he_org[g.face_start[q]]
        if comp[n0] == own:
            continue
        x, y = map(float, g.nodes[n0])
        if not SG._pip_np(x, y, P) or any(SG.pip(x, y, r) for r in out):
            continue
        ring = _ring(g, q)[1]
        if len(ring) >= 3 and abs(SG.area(ring)) > min_area:
            out.append(ring[::-1])
    return out


def face_regions(g, tol=None):
    """Every bounded face as (outer ring counter-clockwise, [holes clockwise])."""
    out = []
    for f in range(g.n_faces):
        if g.face_area[f] <= max((tol or 0) ** 2, 1e-12):
            continue
        ring = _ring(g, f, tol)[1]
        if len(ring) >= 3 and SG.area(ring) > 0:
            out.append((ring, [h[::-1] for h in islands(g, f, 1e-9)]))
    return out


# ============================================================================ nearest edge / path search
def nearest_edge(g, x, y, r):
    """(distance, edge index, foot, t) of the graph edge nearest to (x, y) within r, or None."""
    if not len(g.edges):
        return None
    gr = getattr(g, "_egrid", None)
    if gr is None:
        S = np.concatenate([g.nodes[g.edges[:, 0]], g.nodes[g.edges[:, 1]]], 1)
        ids, keys = SG._cells_for_segments(S, g.h, g.ox, g.oy, 1e-9)
        g._egrid = gr = SG._Grid(ids, keys, g.h, g.ox, g.oy)
        g._eseg = S
    c = gr.query(x - r, y - r, x + r, y + r)
    if not len(c):
        return None
    S = g._eseg[c]
    D = S[:, 2:] - S[:, :2]
    t = np.clip(((x - S[:, 0]) * D[:, 0] + (y - S[:, 1]) * D[:, 1]) / np.maximum((D ** 2).sum(1), 1e-30), 0, 1)
    q = S[:, :2] + t[:, None] * D
    d = np.hypot(q[:, 0] - x, q[:, 1] - y)
    j = int(np.argmin(d))
    return (float(d[j]), int(c[j]), (float(q[j, 0]), float(q[j, 1])), float(t[j])) if d[j] <= r else None


def _search(g, starts, goals, target, max_len, skip_edge=None, ms=None, max_nodes=None, blocked=()):
    """A* from {node: cost} to {node: cost}; target = point for the estimate. -> [nodes] or None."""
    t_end = time.perf_counter() + (ms or LIMITS["path_ms"]) / 1000
    lim = max_nodes or LIMITS["path_nodes"]
    N, dst, order, st, dg = g.nodes, g.he_dst, g._adj_order, g._adj_start, g._adj_deg
    tx, ty = target
    dist, prev, done = {}, {}, set(blocked)
    heap = []
    for n, c in starts.items():
        dist[n] = c
        heapq.heappush(heap, (c + math.hypot(N[n, 0] - tx, N[n, 1] - ty), c, n))
    best = None
    k = 0
    while heap:
        f, c, n = heapq.heappop(heap)
        if best is not None and f >= best[0] or f > max_len:
            break
        if n in done:
            continue
        done.add(n)
        k += 1
        if k > lim or k % 256 == 0 and time.perf_counter() > t_end:
            break
        if n in goals and (best is None or c + goals[n] < best[0]):
            best = (c + goals[n], n)
        x, y = N[n]
        for h in order[st[n]:st[n] + dg[n]].tolist():
            if skip_edge is not None and h >> 1 == skip_edge:
                continue
            m = int(dst[h])
            if m in done:
                continue
            w = math.hypot(N[m, 0] - x, N[m, 1] - y)
            nc = c + (w * 1.02 if g.he_closure[h] else w)
            if nc < dist.get(m, 1e300):
                dist[m], prev[m] = nc, n
                heapq.heappush(heap, (nc + math.hypot(N[m, 0] - tx, N[m, 1] - ty), nc, m))
    if best is None:
        return None
    out = [best[1]]
    while out[-1] in prev:
        out.append(prev[out[-1]])
    return out[::-1], best[0]


def shortest_path(g, a, b, r, detour=None, ms=None, avoid=None):
    """Points along the drawing lines from a to b (both within r of a line) or None: then the caller draws a straight
    side. A way more than ``detour`` times the straight distance is refused (it would surprise the user). ``avoid``: points
    the way must not pass again (the outline walked so far)."""
    ea, eb = nearest_edge(g, *a, r), nearest_edge(g, *b, r)
    if ea is None or eb is None or math.dist(ea[2], eb[2]) < 1e-9:
        return None
    d0 = math.dist(ea[2], eb[2])
    pa, pb = ea[2], eb[2]
    if ea[1] == eb[1]:
        return {"pts": [_r(pa), _r(pb)], "length": d0}

    def ends(e):
        u, v = map(int, g.edges[e[1]])
        return {u: math.dist(e[2], g.nodes[u]), v: math.dist(e[2], g.nodes[v])}
    sa, sb, block = ends(ea), ends(eb), set()
    for p in avoid or ():
        e = nearest_edge(g, float(p[0]), float(p[1]), g.snap * 2)
        for n in map(int, g.edges[e[1]]) if e else ():
            d = math.dist(p, g.nodes[n])
            if d <= g.snap * 2 and d < math.dist(p, pa) and d < math.dist(p, pb):
                block.add(n)
    res = _search(g, sa, sb, pb, d0 * (detour or LIMITS["path_detour"]) + 2 * r, ms=ms, blocked=block)
    if res is None:
        return None
    nodes, L = res
    pts = [pa] + [tuple(map(float, g.nodes[n])) for n in nodes] + [pb]
    out = [pts[0]]
    for p in pts[1:]:
        if math.dist(out[-1], p) > 1e-6:
            out.append(p)
    return {"pts": [_r(p) for p in _straight(out)], "length": L}


def _straight(P, tol=1e-6):
    """Drop the points in the middle of straight stretches (crossings with other lines)."""
    out = P[:1]
    for i in range(1, len(P) - 1):
        a, b, c = out[-1], P[i], P[i + 1]
        cr = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
        if abs(cr) > tol * max(math.dist(a, b), math.dist(b, c), 1e-9) or \
                (b[0] - a[0]) * (c[0] - b[0]) + (b[1] - a[1]) * (c[1] - b[1]) < 0:
            out.append(b)
    return out + P[-1:]


def _r(p):
    return [round(float(p[0]), 5), round(float(p[1]), 5)]


# ============================================================================ closed loops
def auto_trace(g, x, y, policy="inner", holes=True, r=None, max_gap=None) -> dict:
    """{'face': {pts, holes, area, closures} or None, 'gaps': [...]}; gaps only when nothing closed was found."""
    if policy not in POLICIES:
        raise ValueError(f"unknown policy '{policy}'")
    r = r if r is not None else g.gap * 4
    face = None
    if policy == "inner":
        face = g.pick(x, y)
        if face and holes:
            face["holes"] = [[_r(p) for p in h] for h in islands(g, face["face"])]
    elif policy == "outer":
        face = _outer(g, x, y, r)
    else:
        face = _shortest_loop(g, x, y, r)
    if face:
        face.setdefault("holes", [])
        face["area"] = abs(SG.area(face["pts"])) - sum(abs(SG.area(h)) for h in face["holes"])
        return {"face": face, "gaps": []}
    return {"face": None, "gaps": gaps(g, max_gap, near=(x, y), limit=8)}


def _seed(g, x, y, r):
    """Node of the line system the click means: the area around it, else the nearest line."""
    f = g.pick(x, y)
    if f:
        return int(g.he_org[g.face_start[f["face"]]])
    e = nearest_edge(g, x, y, r)
    return int(g.edges[e[1], 0]) if e else None


def _outer(g, x, y, r):
    n = _seed(g, x, y, r)
    if n is None:
        return None
    comp = components(g)
    env, _ = _envelopes(g)
    own = [f for f in env.tolist() if comp[g.he_org[g.face_start[f]]] == comp[n]]
    if not own:
        return None
    hs, ring = _ring(g, min(own, key=lambda f: g.face_area[f]))
    # parts that touch in one point only make the walk pass a node twice: keep the simple outer loops
    from .geom_ops import nest
    loops = nest([ring[::-1]]) if not SG.self_crossing(ring) else [(q, []) for q in SG.untangle(ring)]
    if not loops:
        return None
    pts = max((o for o, _ in loops), key=lambda q: abs(SG.area(q)))
    return {"pts": [_r(p) for p in pts], "closures": _closures(g, hs)}


def _closures(g, hs):
    return [[*_r(g.nodes[g.he_org[h]]), *_r(g.nodes[g.he_dst[h]])] for h in hs if g.he_closure[h]]


def _shortest_loop(g, x, y, r):
    """Shortest cycle through the line nearest to the click."""
    e = nearest_edge(g, x, y, r)
    if e is None:
        f = g.pick(x, y)
        if not f:
            return None
        P = f["pts"]
        q = min((SG._seg_dist(x, y, *P[i], *P[(i + 1) % len(P)])[:2] for i in range(len(P))), key=lambda t: t[0])
        e = nearest_edge(g, *q[1], max(r, g.snap * 2))
        if e is None:
            return None
    u, v = map(int, g.edges[e[1]])
    res = _search(g, {u: 0.0}, {v: 0.0}, tuple(map(float, g.nodes[v])), 1e18, skip_edge=e[1])
    if res is None:
        return None
    nodes = res[0]
    pts = SG.simplify([tuple(map(float, g.nodes[n])) for n in nodes], tol=g.snap * 0.05)
    if len(pts) < 3 or abs(SG.area(pts)) < WORLD["area"]:
        return None
    pair = {(min(a, b), max(a, b)) for a, b in zip(nodes, nodes[1:] + nodes[:1])}
    clo = [[*_r(g.nodes[a]), *_r(g.nodes[b])] for (a, b), c in zip(g.edges.tolist(), g.closure) if c and
           (a, b) in pair] if g.closure.any() else []
    return {"pts": [_r(p) for p in (pts if SG.area(pts) > 0 else pts[::-1])], "closures": clo}


# ============================================================================ gaps
def gaps(g, max_gap=None, near=None, limit=200) -> list:
    """Open line ends and what they could connect to: [{a, b, d, kind: 'end' | 'side'}], smallest gap first
    (nearest to the point ``near`` first when it is given)."""
    max_gap = WORLD["gap_search"] if max_gap is None else max_gap
    if not len(g.edges) or not max_gap > 0:
        return []
    deg = g.degree()
    ends = np.nonzero(deg == 1)[0]
    if near is not None and len(ends) > 400:
        d = np.hypot(g.nodes[ends, 0] - near[0], g.nodes[ends, 1] - near[1])
        ends = ends[np.argsort(d)[:400]]
    if not len(ends):
        return []
    N = g.nodes
    pg = SG._point_grid(N[ends], max(max_gap, 1e-6), g.ox, g.oy)
    nearest_edge(g, *map(float, N[ends[0]]), g.snap)     # builds the edge grid
    out, seen = [], set()
    for k, i in enumerate(ends.tolist()):
        x, y = map(float, N[i])
        nb = g.neighbours(i)
        best = None
        for j in pg.query(x - max_gap, y - max_gap, x + max_gap, y + max_gap).tolist():
            m = int(ends[j])
            d = math.hypot(N[m, 0] - x, N[m, 1] - y)
            if m == i or m in nb or not 1e-9 < d <= max_gap:
                continue
            if best is None or d < best[0]:
                best = (d, "end", m, (float(N[m, 0]), float(N[m, 1])))
        c = g._egrid.query(x - max_gap, y - max_gap, x + max_gap, y + max_gap)
        if len(c):
            c = c[(g.edges[c, 0] != i) & (g.edges[c, 1] != i)]
        if len(c):
            S = g._eseg[c]
            D = S[:, 2:] - S[:, :2]
            t = np.clip(((x - S[:, 0]) * D[:, 0] + (y - S[:, 1]) * D[:, 1]) / np.maximum((D ** 2).sum(1), 1e-30), 0, 1)
            q = S[:, :2] + t[:, None] * D
            dd = np.hypot(q[:, 0] - x, q[:, 1] - y)
            u = nb[0] if nb else i       # a line ahead counts, one beside the last piece does not
            ux, uy = x - N[u, 0], y - N[u, 1]
            ok = (dd <= max_gap) & (dd > 1e-9) & ((q[:, 0] - x) * ux + (q[:, 1] - y) * uy > -1e-9)
            if ok.any():
                j = int(np.argmin(np.where(ok, dd, np.inf)))
                if best is None or dd[j] < best[0] * 0.67:   # an open end is the more likely partner
                    best = (float(dd[j]), "side", None, (float(q[j, 0]), float(q[j, 1])))
        if best is None:
            continue
        key = (min(i, best[2]), max(i, best[2])) if best[2] is not None else (i, -1)
        if key in seen:
            continue
        seen.add(key)
        out.append({"a": _r((x, y)), "b": _r(best[3]), "d": round(best[0], 5), "kind": best[1]})
    if near is not None:
        out.sort(key=lambda q: SG._seg_dist(near[0], near[1], *q["a"], *q["b"])[0])
    else:
        out.sort(key=lambda q: q["d"])
    return out[:limit]
