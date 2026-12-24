"""Following the drawing lines by hand: the way between two clicks round an area, and the pipe between two edge lines.

Both work on the lines near the clicks only, joined to a millimetre, so parts that are a few millimetres wide keep their
corners (the graph of the whole drawing joins everything closer than its snap distance, 10 mm by default).

* ``between``: the ways from one corner to the next. Once a few corners are clicked, the area whose outline carries all of
  them is known and the way stays on that outline; before that, it is the shortest way along the lines.
* ``pipe_between``: the axis and diameter between two edge lines, straight, curved, cut by other lines or not equally long.
"""
from __future__ import annotations

import math

import numpy as np

from . import shapes as SH
from . import surface_graph as SG
from . import trace_ops as TO

FINE = 0.001                 # lines this close belong together (m)
GAP = 0.02                   # open corners up to this are closed (m)
MAX_LINES = 9000             # more lines in the window: use the graph of the whole drawing


# ============================================================================ the way round an area
def _window(P, share, least):
    x0, y0 = min(p[0] for p in P), min(p[1] for p in P)
    x1, y1 = max(p[0] for p in P), max(p[1] for p in P)
    d = max(least, share * max(x1 - x0, y1 - y0))
    return x0 - d, y0 - d, x1 + d, y1 + d


def local(g, P):
    """Fine graph of the lines round the points P (kept until the points leave its window), None = too many lines."""
    if g is None or g._seg_grid is None or not len(g.segs):
        return None
    need = _window(P, .3, .15)
    c = getattr(g, "_walk", None)
    if c and c[0][0] <= need[0] and c[0][1] <= need[1] and c[0][2] >= need[2] and c[0][3] >= need[3]:
        return c[1]
    for share, least in ((1.0, .8), (.3, .15)):
        w = _window(P, share, least)
        i = g._seg_grid.query(*w)
        if len(i) <= MAX_LINES:
            break
    else:
        return None
    f = SG.PlanarGraph(g.segs[i], snap=FINE, gap=min(GAP, g.gap)) if len(i) else None
    g._walk = (w, f)
    return f


def _at_line(f, p, r):
    """(foot, edges through the foot) of the line nearest to p."""
    e = TO.nearest_edge(f, float(p[0]), float(p[1]), r)
    if e is None:
        return None
    x, y = e[2]
    tol = 1.5 * f.snap
    c = f._egrid.query(x - tol, y - tol, x + tol, y + tol)
    S = f._eseg[c]
    D = S[:, 2:] - S[:, :2]
    t = np.clip(((x - S[:, 0]) * D[:, 0] + (y - S[:, 1]) * D[:, 1]) / np.maximum((D ** 2).sum(1), 1e-30), 0, 1)
    d = np.hypot(S[:, 0] + t * D[:, 0] - x, S[:, 1] + t * D[:, 1] - y)
    k = d <= tol
    return (x, y), {int(i): float(q) for i, q in zip(c[k], t[k])}, e[1]


def _faces(f, at):
    return {int(f.he_face[h]) for i in at[1] for h in (2 * i, 2 * i + 1)}


def _no_way_back(P, tol):
    """The same way without the pieces that are walked to and fro (a line that ends in the area)."""
    out = []
    for p in P:
        if out and math.dist(out[-1], p) <= tol:
            continue
        out.append(p)
        while len(out) > 2 and math.dist(out[-1], out[-3]) <= tol:
            del out[-2:]
    return out


def _arcs(f, face, a, b):
    """Both ways along the outline of a face from a to b: [points, ...]."""
    hs = f.face_ring(face)
    if len(hs) > 20000:
        return []
    at = {}
    for k, h in enumerate(hs):
        at.setdefault(h >> 1, []).append((k, h & 1))

    def where(q):
        o = []
        for e, t in q[1].items():
            o += [k + (1 - t if back else t) for k, back in at.get(e, ())]
        return sorted(o)
    A, B, n, out = where(a), where(b), len(hs), []
    N = f.nodes[f.he_org[hs]]
    for p, q, turn in ((A, B, False), (B, A, True)):
        best = None
        for s in p:
            for e in q:
                d = (e - s) % n
                if best is None or d < best[0]:
                    best = (d, s)
        if best is None:
            continue
        s, e = best[1], best[1] + best[0]
        P = [tuple(map(float, N[k % n])) for k in range(math.floor(s) + 1, math.ceil(e))]
        P = [(a if not turn else b)[0]] + P + [(b if not turn else a)[0]]
        out.append(P[::-1] if turn else P)
    return out


def _len(P):
    return sum(math.dist(p, q) for p, q in zip(P, P[1:]))


def _passes(P, walked, tol):
    """Does the way go through a point of the outline again (its two ends do not count)?"""
    if not walked or len(P) < 2:
        return False
    A, E = np.asarray(P[:-1], float), np.asarray(P[1:], float)
    D = E - A
    L2 = np.maximum((D ** 2).sum(1), 1e-30)
    for w in walked:
        if math.dist(w, P[0]) <= 3 * tol or math.dist(w, P[-1]) <= 3 * tol:
            continue
        t = np.clip(((w[0] - A[:, 0]) * D[:, 0] + (w[1] - A[:, 1]) * D[:, 1]) / L2, 0, 1)
        if np.min(np.hypot(A[:, 0] + t * D[:, 0] - w[0], A[:, 1] + t * D[:, 1] - w[1])) <= tol:
            return True
    return False


def between(g, gp, a, b, r, walked=(), limit=6) -> list:
    """The ways along the lines from a to b, the likely one first: [{'pts', 'length'}]. ``walked``: the outline so far
    (without a and b). ``gp``: graph of the whole drawing, for ways too long for the fine one."""
    a, b = tuple(map(float, a[:2])), tuple(map(float, b[:2]))
    walked = [tuple(map(float, p[:2])) for p in walked or ()]
    f = local(g, [a, b] + walked) or local(g, [a, b])
    out, tol = [], 1.5 * FINE
    if f is not None and f.n_faces:
        A, B = _at_line(f, a, r), _at_line(f, b, r)
        if A and B and math.dist(A[0], B[0]) > 1e-9:
            both = _faces(f, A) & _faces(f, B)
            W = [q for q in (_at_line(f, p, 4 * tol) for p in walked[-60:]) if q]
            own = set(both)
            for q in W:
                own &= _faces(f, q)
            sure = bool(W) and bool(own)
            most = max(5 * math.dist(A[0], B[0]), 2 * _len(walked + [a]) if walked else 0.0) + 2 * r     # a longer way would surprise

            def add(P):
                P = [tuple(map(float, p)) for p in TO._straight(_no_way_back(P, 1e-6))] if len(P) > 2 else P
                L = _len(P)
                if len(P) < 2 or L > most or _passes(P, walked, tol):
                    return
                m = P[len(P) // 2]
                if all(abs(L - o["length"]) > 2 * tol or _far(m, o["pts"]) > 3 * tol for o in out):
                    out.append({"pts": [TO._r(p) for p in P], "length": round(L, 5)})
            own_ways = sorted((P for k in (own if W else ()) for P in _arcs(f, k, A, B)), key=_len)
            for P in own_ways:
                add(P)
            n = len(out)
            q = _short(f, A, B, walked, tol, r)
            if q:
                add(q)
            for P in sorted((P for k in both - (own if W else set()) for P in _arcs(f, k, A, B)), key=_len):
                add(P)
            if not sure or not n:
                out.sort(key=lambda o: o["length"])
            else:
                out[n:] = sorted(out[n:], key=lambda o: o["length"])
    if not out and gp is not None:
        q = TO.shortest_path(gp, a, b, r, avoid=walked)
        if q:
            out.append(q)
    return out[:limit]


def _far(p, P):
    return min(SG._seg_dist(p[0], p[1], *u, *v)[0] for u, v in zip(P, P[1:]))


def _short(f, A, B, walked, tol, r):
    """Shortest way in the fine graph; a closed gap counts as a detour, so a drawn line beside it wins."""
    if A[2] == B[2]:
        return [A[0], B[0]]
    N = f.nodes

    def ends(q):
        o = {}
        for e in q[1]:
            for n in map(int, f.edges[e]):
                o[n] = min(o.get(n, 1e9), math.dist(q[0], N[n]))
        return o
    block = set()
    for p in walked:
        q = _at_line(f, p, 4 * tol)
        for e in q[1] if q else ():
            block |= {n for n in map(int, f.edges[e]) if math.dist(N[n], p) <= tol and math.dist(N[n], A[0]) > tol and math.dist(N[n], B[0]) > tol}
    d = math.dist(A[0], B[0])
    res = TO._search(f, ends(A), ends(B), B[0], d * TO.LIMITS["path_detour"] + 2 * r, blocked=block)
    return [A[0]] + [tuple(map(float, N[n])) for n in res[0]] + [B[0]] if res else None


# ============================================================================ a pipe between two lines
MAX_OD = 3.0


def _near_lines(g, p, r, n=6):
    """[(distance, x1, y1, x2, y2)] of the lines within r of p, nearest first."""
    c = g._seg_grid.query(p[0] - r, p[1] - r, p[0] + r, p[1] + r)
    if not len(c):
        return []
    S = g.segs[c]
    D = S[:, 2:] - S[:, :2]
    t = np.clip(((p[0] - S[:, 0]) * D[:, 0] + (p[1] - S[:, 1]) * D[:, 1]) / np.maximum((D ** 2).sum(1), 1e-30), 0, 1)
    d = np.hypot(S[:, 0] + t * D[:, 0] - p[0], S[:, 1] + t * D[:, 1] - p[1])
    return [(float(d[k]), *map(float, S[k])) for k in np.argsort(d)[:n] if d[k] <= r]


def _edge(g, s, gap, turn=32.0, corner=0.0):
    """The drawn edge a line belongs to: followed over its smooth bends and over small breaks, to both sides. ``corner`` =
    also round a sharp (mitred) corner where nothing else is drawn, when the line behind it is at least that long."""
    P = [(s[0], s[1]), (s[2], s[3])]
    lim = math.cos(math.radians(turn))
    for side in (1, 0):
        for _ in range(400):
            a, b = (P[-2], P[-1]) if side else (P[1], P[0])
            L = math.dist(a, b) or 1e-12
            t = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
            i = g._seg_grid.query(b[0] - gap, b[1] - gap, b[0] + gap, b[1] + gap)
            best, turns = None, []
            for x1, y1, x2, y2 in g.segs[i].tolist():
                for p, q in (((x1, y1), (x2, y2)), ((x2, y2), (x1, y1))):
                    l1, dx, dy = math.dist(p, q), p[0] - b[0], p[1] - b[1]
                    if l1 < 1e-6:
                        continue
                    along, off = dx * t[0] + dy * t[1], abs(-dx * t[1] + dy * t[0])
                    c = ((q[0] - p[0]) * t[0] + (q[1] - p[1]) * t[1]) / l1
                    s_end = (q[0] - b[0]) * t[0] + (q[1] - b[1]) * t[1]
                    joined = math.hypot(dx, dy) <= 2 * FINE
                    if corner and joined and -.35 < c < lim:
                        turns.append((l1, q))
                    if not (joined and c >= lim or c > .9995 and off <= FINE and -l1 < along <= gap and s_end > 1e-6):
                        continue
                    if best is None or (joined, c, l1) > best[0]:
                        best = ((joined, c, l1), q)
            if best is None and len(turns) == 1 and turns[0][0] >= corner:
                best = (None, turns[0][1])
            if best is None or any(math.dist(best[1], p) < 1e-6 for p in P):
                break
            P.append(best[1]) if side else P.insert(0, best[1])
    return P


def _turn(P, i):
    a, b = (math.atan2(P[k + 1][1] - P[k][1], P[k + 1][0] - P[k][0]) for k in (i - 1, i))
    return (math.degrees(b - a) + 180) % 360 - 180


def _foot(P, p):
    """(distance, foot, position along the polyline, was the end of the polyline nearest) of p on P."""
    best, s0 = None, 0.0
    for i, (a, b) in enumerate(zip(P, P[1:])):
        d, f, t = SG._seg_dist(p[0], p[1], *a, *b)
        L = math.dist(a, b)
        if best is None or d < best[0] - 1e-9:
            best = (d, f, s0 + t * L, i == 0 and t <= 1e-9 or i == len(P) - 2 and t >= 1 - 1e-9)
        s0 += L
    return best


def _dir(P, s):
    for a, b in zip(P, P[1:]):
        L = math.dist(a, b)
        if s <= L + 1e-9 or b is P[-1]:
            return ((b[0] - a[0]) / (L or 1e-12), (b[1] - a[1]) / (L or 1e-12))
        s -= L


def pipe_between(g, p1, p2, r) -> dict:
    """{'path', 'od', 'length', 'edges'} of the pipe whose two edges are drawn at p1 and p2, else {'error'}.

    The pipe reaches as far as both edges are drawn. Edges that lie side by side only in part, or not at all, give the
    whole stretch between them; its ends can be dragged afterwards."""
    A, B = _near_lines(g, p1, r), _near_lines(g, p2, r)
    if not A or not B:
        return {"error": "Click on the two edge lines of the pipe (zoom in for a small one).", "miss": 1 if not A else 2}
    best = None
    for a in A:
        ta = _dir([a[1:3], a[3:5]], 0)
        for b in B:
            tb = _dir([b[1:3], b[3:5]], 0)
            ang = math.degrees(math.asin(min(1.0, abs(ta[0] * tb[1] - ta[1] * tb[0]))))
            m = ((b[1] + b[3]) / 2 - a[1], (b[2] + b[4]) / 2 - a[2])
            f1, f2 = SG._seg_dist(*p1, *a[1:])[1], SG._seg_dist(*p2, *b[1:])[1]
            off = abs(-(f2[0] - f1[0]) * ta[1] + (f2[1] - f1[1]) * ta[0])
            if off < .004 or abs(-m[0] * ta[1] + m[1] * ta[0]) < .002:
                continue
            short = min(math.dist(a[1:3], a[3:5]), math.dist(b[1:3], b[3:5]))
            if ang > (3 if short > 2 * off else 24):
                continue
            q = (a[0] + b[0]) / r + ang / 12
            if best is None or q < best[0]:
                best = (q, a[1:], b[1:], f1, f2)
    if best is None:
        a, b = A[0], B[0]
        ta, tb = _dir([a[1:3], a[3:5]], 0), _dir([b[1:3], b[3:5]], 0)
        ang = math.degrees(math.asin(min(1.0, abs(ta[0] * tb[1] - ta[1] * tb[0]))))
        return {"error": "Both clicks are on the same line: click on the opposite edge." if ang < 3 else f"The two lines are not parallel ({ang:.0f} deg)."}
    _, a, b, f1, f2 = best
    w = math.dist(f1, _foot([b[:2], b[2:]], f1)[1])
    gap = max(2 * FINE, min(.25 * w, .05))
    P, Q = _edge(g, a, gap, corner=1.3 * w), _edge(g, b, gap, corner=1.3 * w)
    if _far(_mid(b[:2], b[2:]), P) < .3 * w or _far(_mid(a[:2], a[2:]), Q) < .3 * w:        # a round end joins both edges
        P, Q = _edge(g, a, gap, 3.0), _edge(g, b, gap, 3.0)
    if _dir(P, _foot(P, f1)[2])[0] * _dir(Q, _foot(Q, f2)[2])[0] + _dir(P, _foot(P, f1)[2])[1] * _dir(Q, _foot(Q, f2)[2])[1] < 0:
        Q = Q[::-1]
    # width: across the pipe at the clicks
    od = min((q[0] for q in (_foot(Q, f1), _foot(P, f2)) if not q[3]), default=None)
    if od is None:
        t = _dir(P, _foot(P, f1)[2])
        od = abs(-(f2[0] - f1[0]) * t[1] + (f2[1] - f1[1]) * t[0])
    if not .004 <= od <= MAX_OD:
        return {"error": f"The two lines are {od:.2f} m apart: too far for a pipe."}
    # middle points: opposite every corner of both edges, as long as the edges run side by side
    M = []
    tol = .06 * od + .002
    for X, Y, own in ((P, Q, True), (Q, P, False)):
        s = 0.0
        for i, p in enumerate(X):
            s += math.dist(X[i - 1], p) if i else 0.0
            d, f, k, end = _foot(Y, p)
            if abs(d - od) > tol:
                continue
            t = _dir(Y, k)
            if end and abs((p[0] - f[0]) * t[0] + (p[1] - f[1]) * t[1]) > .05 * od + .002:
                continue
            M.append((s if own else k, ((p[0] + f[0]) / 2, (p[1] + f[1]) / 2)))
    sharp = lambda X: [i for i in range(1, len(X) - 1) if abs(_turn(X, i)) > 32]  # noqa: E731
    for i in sharp(P):                                           # a mitred corner: from corner to corner
        for j in sharp(Q):
            h = math.radians(_turn(P, i)) / 2
            if abs(_turn(P, i) - _turn(Q, j)) < 3 and abs(math.dist(P[i], Q[j]) - od / math.cos(h)) <= tol:
                M.append((_len(P[:i + 1]), _mid(P[i], Q[j])))
    M.sort()
    s0 = _foot(P, f1)[2]
    path = [q for _, q in M]
    # a break where the edges run apart: keep the stretch of the clicks
    if len(path) >= 2:
        cut = [0]
        for i in range(1, len(M)):
            m = _mid(path[i - 1], path[i])
            if math.dist(path[i - 1], path[i]) > .5 * od and abs(_foot(P, m)[0] - od / 2) > 2 * tol:
                cut.append(i)
        cut.append(len(M))
        parts = [M[i:j] for i, j in zip(cut, cut[1:]) if j - i > 1]
        M = min(parts, key=lambda q: max(q[0][0] - s0, s0 - q[-1][0], 0)) if parts else []
        path = [q for _, q in M]
    if len(path) < 2 or _len(path) < .01:                     # not side by side: the stretch between the two lines
        t = _dir([a[:2], a[2:]], 0)
        n = (-t[1], t[0])
        off = (f2[0] - f1[0]) * n[0] + (f2[1] - f1[1]) * n[1]
        c = (f1[0] + n[0] * off / 2, f1[1] + n[1] * off / 2)
        K = [(q[0] - c[0]) * t[0] + (q[1] - c[1]) * t[1] for q in (a[:2], a[2:], b[:2], b[2:])]
        path, od = [(c[0] + t[0] * k, c[1] + t[1] * k) for k in (min(K), max(K))], abs(off)
    path = _thin(path, max(.004 * od, 5e-4))
    return {"path": [[round(x, 4), round(y, 4)] for x, y in path], "od": round(od, 4), "length": round(_len(path), 3),
            "edges": [[TO._r(q) for q in P], [TO._r(q) for q in Q]]}


def _mid(p, q):
    return (p[0] + q[0]) / 2, (p[1] + q[1]) / 2


def _thin(P, tol):
    out = [P[0]]
    for p in P[1:]:
        if math.dist(out[-1], p) > max(tol, 1e-4):
            out.append(p)
        elif p == P[-1] and len(out) > 1:
            out[-1] = p
    if len(out) < 2:
        out = [P[0], P[-1]]
    return [tuple(p) for p in SH.rdp(out, tol)]


def edge_at(g, p, r):
    """The drawn edge under the cursor (shown before the first click), None = nothing there."""
    q = _near_lines(g, p, r, 1)
    return [TO._r(v) for v in _edge(g, q[0][1:], 2 * FINE)] if q else None
