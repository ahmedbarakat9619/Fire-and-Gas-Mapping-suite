"""What a click in the drawing means: a pipe, a fitting, a standing cylinder or a surface - with its size, direction,
class and level.

* ``fitting_at``: the reducer / flange drawn round a point, or the gap a valve fills in a pipe: true ends, sizes, angle.
* ``read``: one click of the automatic pick -> what is there (pipe, fitting, riser, area).
* ``class_of``: class and height of an outline from its neighbours in the model, its layer and its shape.
* ``pipe_level`` / ``support``: the level a new item takes from what it touches or stands on.

Nothing here changes the session. Every answer carries ``why`` in plain words, so the engineer can judge the guess.
"""
from __future__ import annotations

import copy
import math

import numpy as np

from . import cad as C
from . import fittings as FT
from . import pipe_data as PD
from . import shapes as SH
from . import surface_graph as SG

FLAT_CLS = ("slab", "structure", "roof")
PIPE_KINDS = ("run", "pipe")
AUTO = "auto"


# ============================================================================ small geometry
def _u(a, b):
    d = math.dist(a[:2], b[:2])
    return ((b[0] - a[0]) / d, (b[1] - a[1]) / d) if d > 1e-12 else (1.0, 0.0)


def _mid(a, b):
    return ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)


def _in(p, ring, tol=0.0):
    """Point in a polygon (tol > 0: also this close to its edge)."""
    x, y, c = p[0], p[1], False
    for a, b in zip(ring, [*ring[1:], ring[0]]):
        if (a[1] > y) != (b[1] > y) and x < (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]) + a[0]:
            c = not c
    return c or tol > 0 and any(_seg_d(p, a, b) <= tol for a, b in zip(ring, [*ring[1:], ring[0]]))


def _at(p, t, s, k=0.0):
    """p moved by s along t and k to its left."""
    return (p[0] + t[0] * s - t[1] * k, p[1] + t[1] * s + t[0] * k)


def _corners(pts):
    """The outline without points that only sit on a straight side."""
    P = [tuple(map(float, p[:2])) for p in pts]
    if len(P) < 3:                              # a finely drawn circle has no corners at all
        return []
    size = max(max(p[0] for p in P) - min(p[0] for p in P), max(p[1] for p in P) - min(p[1] for p in P))
    return SG.simplify(P, tol=max(size * 0.004, 1e-4))


def circle_of(pts):
    """(x, y, r) when the outline is drawn as a circle."""
    P = np.array([p[:2] for p in pts], float)
    if len(P) < 8:
        return None
    c = (P.min(0) + P.max(0)) / 2
    r = np.hypot(*(P - c).T)
    m = float(r.mean())
    side = np.hypot(*(np.roll(P, -1, 0) - P).T)
    if m <= 0 or float(np.abs(r - m).max()) > 0.03 * m or float(side.max()) > 1.1 * m:
        return None
    return float(c[0]), float(c[1]), m


def ends_of(pts):
    """Outline of a fitting seen from above -> its two ends: {'kind': 'taper' | 'rect', 'a', 'b' (middles of the ends),
    'wa', 'wb' (their widths), 'off' (end b lies this far to the left of the axis)}. The wide end of a taper is a."""
    P = _corners(pts)
    n = len(P)
    if n == 3:
        best = None
        for i in range(3):
            a, b, c = P[i], P[(i + 1) % 3], P[(i + 2) % 3]
            skew = abs(math.dist(a, c) - math.dist(b, c)) / math.dist(a, b)
            if best is None or skew < best[0]:
                best = (skew, a, b, c)
        skew, a, b, c = best
        return {"kind": "taper", "a": _mid(a, b), "b": c, "wa": math.dist(a, b), "wb": 0.0, "off": 0.0} if skew < 0.05 else None
    if n > 4:
        return _bell(P)
    if n != 4:
        return None
    s = [(P[i], P[(i + 1) % 4]) for i in range(4)]
    d = [_u(*q) for q in s]
    w = [math.dist(*q) for q in s]
    par = [abs(d[i][0] * d[i + 2][1] - d[i][1] * d[i + 2][0]) < math.sin(math.radians(1.5)) for i in (0, 1)]
    if par[0] and par[1]:
        if abs(d[0][0] * d[1][0] + d[0][1] * d[1][1]) > math.sin(math.radians(2)):
            return None
        i = 0 if w[0] >= w[1] else 1                 # the ends are the long sides (a flange is thin along the pipe)
        return {"kind": "rect", "a": _mid(*s[i]), "b": _mid(*s[i + 2]), "wa": w[i], "wb": w[i + 2], "off": 0.0}
    if not (par[0] or par[1]):
        return None
    i = 0 if par[0] else 1
    e, f = (i, i + 2) if w[i] >= w[i + 2] else (i + 2, i)
    a, b, t = _mid(*s[e]), _mid(*s[f]), d[e]
    n1 = (-t[1], t[0])
    L = (b[0] - a[0]) * n1[0] + (b[1] - a[1]) * n1[1]
    ax = n1 if L > 0 else (-n1[0], -n1[1])
    off = (b[0] - a[0]) * -ax[1] + (b[1] - a[1]) * ax[0]
    if abs(off) > 0.6 * w[e] or abs(L) < 1e-4:
        return None
    return {"kind": "taper", "a": a, "b": _at(a, ax, abs(L)), "wa": w[e], "wb": w[f], "off": off if abs(off) > 0.01 * w[e] else 0.0}


def _bell(P):
    """A taper whose sides are not straight (swaged or drawn with a curve): two parallel ends, everything between them."""
    n = len(P)
    if n > 60:
        return None
    s = [(P[i], P[(i + 1) % n]) for i in range(n)]
    best = None
    for i in range(n):
        for j in range(i + 2, n):
            if (j + 1) % n == i:
                continue
            u, v = _u(*s[i]), _u(*s[j])
            if u[0] * v[0] + u[1] * v[1] > -.9995:
                continue
            e, f = (i, j) if math.dist(*s[i]) >= math.dist(*s[j]) else (j, i)
            a, b, wa, wb, t = _mid(*s[e]), _mid(*s[f]), math.dist(*s[e]), math.dist(*s[f]), _u(a := _mid(*s[e]), _mid(*s[f]))
            L = math.dist(a, b)
            q = _u(*s[e])
            if L < 1e-4 or abs(t[0] * q[0] + t[1] * q[1]) > .02 or wb < .2 * wa or wb > .97 * wa:
                continue
            k = [((p[0] - a[0]) * t[0] + (p[1] - a[1]) * t[1], abs((p[1] - a[1]) * t[0] - (p[0] - a[0]) * t[1])) for p in P]
            if min(x for x, _y in k) < -.01 * L or max(x for x, _y in k) > 1.01 * L or max(y for _x, y in k) > .505 * wa + 1e-3:
                continue
            if any(m not in (i, j) and math.dist(*s[m]) > .04 * wa and abs(_u(*s[m])[0] * t[0] + _u(*s[m])[1] * t[1]) < .17 for m in range(n)):
                continue                                         # a step: the outline of a branch, not of a reducer
            if best is None or wa + wb > best["wa"] + best["wb"]:
                best = {"kind": "taper", "a": a, "b": b, "wa": wa, "wb": wb, "off": 0.0, "bell": True}
    return best


def _grow(R, e):
    """The taper in full, when a line that does not belong to it (an axis, a hatch) cuts it: both sides are followed."""
    if e["kind"] != "taper" or e.get("bell") or e["off"]:
        return e
    t, L = _u(e["a"], e["b"]), math.dist(e["a"], e["b"])
    k = (e["wb"] - e["wa"]) / 2 / L                              # half width per metre along the axis

    def side(s, sg):
        h = e["wa"] / 2 + k * s
        x, y = _at(e["a"], t, s, sg * h)
        c = R.grid.query(x - .002, y - .002, x + .002, y + .002)
        d = SH._u2(t[0] - t[1] * sg * k, t[1] + t[0] * sg * k)
        return any(SH._parallel(R.seg_dir(j), d, 1.5) and _seg_d((x, y), R.S[j][:2], R.S[j][2:]) <= .0015 for j in c.tolist())

    def run(s, sg, stop):
        step = .01 * max(L, .02) * sg
        n = 0
        while n < 600 and (stop is None or (s + step - stop) * sg <= 0) and side(s + step, 1) and side(s + step, -1):
            s, n = s + step, n + 1
        for _ in range(7):                                       # to the end of the lines
            step /= 2
            if (stop is None or (s + step - stop) * sg <= 0) and side(s + step, 1) and side(s + step, -1):
                s += step
        return s
    tip = L if k == 0 else -e["wa"] / 2 / k
    lo, hi = run(.02 * L, -1, None), run(.98 * L, 1, tip - 1e-4 if k < 0 else None) if e["wb"] else L
    lo, hi = min(lo, 0.0) if lo < -.01 * L else 0.0, hi if hi > 1.01 * L else L
    wb = e["wa"] + 2 * k * hi if hi != L else e["wb"]
    return {**e, "a": _at(e["a"], t, lo), "b": _at(e["a"], t, hi), "wa": e["wa"] + 2 * k * lo, "wb": wb if wb > .004 else 0.0}


def _whole(g, pts):
    """The outline together with its mirror half, when a centre line cuts the symbol in two."""
    P = _corners(pts)
    if not 3 <= len(P) <= 60:                    # a hall or a road outline is no symbol
        return P
    A = abs(SG.area(P))
    c = _inner(P)
    for i in sorted(range(len(P)), key=lambda i: -math.dist(P[i], P[(i + 1) % len(P)]))[:4]:
        a, b = P[i], P[(i + 1) % len(P)]
        t = _u(a, b)

        def mirror(p):
            k = (p[0] - a[0]) * -t[1] + (p[1] - a[1]) * t[0]
            return (p[0] + 2 * k * t[1], p[1] - 2 * k * t[0])
        q = mirror(c)
        f = g.pick(*q)
        if not f or abs(f["area"] - A) > 0.04 * A:
            continue
        M = [mirror(p) for p in P]
        F = _corners(f["pts"])
        tol = 0.02 * math.sqrt(A) + 1e-3
        if len(F) != len(P) or any(min(math.dist(m, v) for v in F) > tol for m in M):
            continue
        ring = P[i + 1:] + P[:i + 1]                 # from b round to a
        return _corners(ring + [mirror(p) for p in ring[::-1]][1:-1])
    return P


def _inner(P):
    """A point inside the outline."""
    c = (sum(p[0] for p in P) / len(P), sum(p[1] for p in P) / len(P))
    if _in(c, P):
        return c
    t = max(SG.triangulate(list(P)), key=lambda t: abs(SG.area(list(t))), default=None)
    if t is None:                                                # an outline without area
        return c
    return (sum(p[0] for p in t) / 3, sum(p[1] for p in t) / 3)


# ============================================================================ pipes drawn round a point
def std_od(w, tol=0.02):
    """Standard outside diameter a drawn width stands for, None when no size is that close."""
    d = min(PD.DN, key=lambda k: abs(PD.OD[k][1] - w))
    return PD.OD[d][1] if abs(PD.OD[d][1] - w) <= tol * w + 0.0015 else None


def pipe_across(R, p, t, max_od=1.25, centred=0.12):
    """Outside diameter of the pipe that runs along t through p: two parallel edges at the same distance, None = none."""
    A = R.hits(p[0], p[1], -t[1], t[0], max_od / 2, n=6)
    B = R.hits(p[0], p[1], t[1], -t[0], max_od / 2, n=6)
    best = None
    for ta, ka in A:
        if not SH._parallel(R.seg_dir(ka), t, 3.0):
            continue
        for tb, kb in B:
            w = ta + tb
            if abs(ta - tb) <= centred * w + 1e-3 and SH._parallel(R.seg_dir(kb), t, 3.0) and std_od(w) and (best is None or w < best):
                best = w
    return best


def dirs_near(R, x, y, d, top=8):
    """Directions drawn round a point, the longest lines first."""
    c = R.grid.query(x - d, y - d, x + d, y + d)
    if not len(c):
        return []
    S = R.S[c]
    v = S[:, 2:] - S[:, :2]
    L = np.hypot(v[:, 0], v[:, 1])
    a = np.degrees(np.arctan2(v[:, 1], v[:, 0])) % 180
    w = {}
    for k, ln, i in zip((np.round(a) % 180).astype(int).tolist(), L.tolist(), range(len(L))):
        if ln > .02:
            q = w.setdefault(k, [0.0, 0.0, 0.0])
            q[0] += min(ln, 2 * d)
            if ln > q[1]:
                q[1], q[2] = ln, a[i]
    return [(math.cos(math.radians(q[2])), math.sin(math.radians(q[2]))) for q in sorted(w.values(), reverse=True)[:top]]


def _miss(w):
    """How far a drawn width is from the standard size it stands for (pipes are drawn exactly, other gaps are not)."""
    return abs(w - std_od(w, .05)) / w if std_od(w, .05) else 1.0


def _traced(g, e, t, w):
    """``trace_pipe`` from the edge point e of a pipe w wide. A pipe that was followed before through this very place is
    not followed again."""
    M = getattr(g, "_traces", None)
    if M is None:
        M = g._traces = {}
    c, old = _at(e, t, 0, -w / 2), M.setdefault(round(w, 3), [])
    for p in old:
        if any(_seg_d(c, a, b) < .03 * w for a, b in zip(p["path"], p["path"][1:])) and all(math.dist(c, (h["x"], h["y"])) > .5 * h["length"] + .5 * w for h in p["gaps"]):
            return p
    p = SH.trace_pipe(g, e[0], e[1], .003, od=w)
    if "od" in p and p["length"] > 4 * w and len(p["path"]) < 200:
        if len(old) > 60:
            old.clear()
        old.append(p)
    return p


def pipe_body(g, x, y, max_od=1.25) -> dict:
    """The pipe whose two edges lie on both sides of the point, traced; {} = the point is not in a pipe."""
    R = SH._Rays(g)
    C = {}
    for t in dirs_near(R, x, y, .4):
        A = [h[0] for h in R.hits(x, y, -t[1], t[0], max_od, n=6) if SH._parallel(R.seg_dir(h[1]), t, 4.0)]
        B = [h[0] for h in R.hits(x, y, t[1], -t[0], max_od, n=6) if SH._parallel(R.seg_dir(h[1]), t, 4.0)]
        for ta in A:
            for tb in B:
                w = ta + tb
                if std_od(w, .012) and PD.dn_of_od(std_od(w, .012)) != 90:                 # 3 1/2" is not used in plants
                    e = _at((x, y), t, 0, ta)
                    C.setdefault((round(w, 3), round(e[0], 2), round(e[1], 2)), (_miss(w) > .0025, w, e, t))
    for _bad, w, e, t in sorted(C.values())[:7]:
        p = _traced(g, e, t, w)
        if "od" not in p and not _bad:                           # a branch or a hole drawn in the pipe just here: start beside it
            p = next((q for k in (.6, -.6) if "od" in (q := SH.trace_pipe(g, *_at(e, t, k * w), .003, od=w))), p)
        if "od" in p and min(_seg_d((x, y), a, b) for a, b in zip(p["path"], p["path"][1:])) <= .55 * p["od"]:
            p = _without_valves(g, stop_at_reducer(g, p, x, y))
            if _is_pipe(p, x, y) and _one_width(R, p) and (p["od"] < .1 or FT.paired(g, p["path"], p["od"])) and FT.looks_real(g, *max(zip(p["path"], p["path"][1:]), key=lambda e: math.dist(*e)), p["od"]):
                return p
    return {}


def pipe_near(g, x, y, r) -> dict:
    """The pipe at a click on one of its lines (or between them): read on both sides of the point first, since a pipe has
    two edges at a standard distance; only then what ``trace_pipe`` makes of the line alone."""
    R = SH._Rays(g)
    best = {}
    e = max(.02, min(r, .08))
    for t in [None] + dirs_near(R, x, y, max(r, .05), top=2):
        for k in ((0,) if t is None else (e, -e, e / 4, -e / 4)):
            p = pipe_body(g, *(_at((x, y), t, 0, k) if t else (x, y)))
            if p and (not best or (p["quality"] >= .7, p["length"]) > (best["quality"] >= .7, best["length"])):
                best = p
        if best and t is None:
            break
    return best or SH.trace_pipe(g, x, y, r)


def _from_face(g, x, y) -> dict:
    """The pipe a click in one of its elbows or round ends belongs to: found from the middle of that piece, or from the
    straight piece that starts behind one of its joints."""
    f = g.pick(x, y)
    if not f or len(f["pts"]) > 120:
        return {}
    P = _corners(f["pts"])
    S = [(a, b, math.dist(a, b)) for a, b in zip(P, P[1:] + P[:1])]
    if f["area"] > 40 or 2 * f["area"] > 1.3 * sum(q[2] for q in S):          # wider than any pipe
        return {}
    cand = []
    for a, b, w in S:
        if std_od(w, .012) and w <= 1.25:
            t = _u(a, b)
            cand += [_at(_mid(a, b), t, 0, s * w) for s in (.25, -.25)]
    for i, (a, b, w) in enumerate(S):
        t = _u(a, b)
        for c, d, v in S[i + 1:]:
            h = (c[0] - a[0]) * -t[1] + (c[1] - a[1]) * t[0]
            if SH._parallel(_u(c, d), t, 1.0) and std_od(abs(h), .012) and min(w, v) > .3 * abs(h):
                cand.append(_at(_mid(a, b), t, 0, h / 2))
    for q in cand[:8]:
        p = pipe_body(g, *q)
        if p and _is_pipe(p, x, y):
            return p
    return {}


def _beyond(R, p, t, w, lo=0.0):
    """Pipe that goes on from the end p in direction t (looked for behind a weld neck or a second flange)."""
    for s in (0.03, 0.12, 0.3, 0.55, 0.9):
        od = pipe_across(R, _at(p, t, max(s * w, 0.004)), t)
        if od and lo * w <= od <= 1.04 * w:
            return od
    return None


def legs(it):
    """[(a, b)] of a pipe item, 3D points."""
    if it.kind == "pipe":
        return [((it.x1, it.y1, it.z), (it.x2, it.y2, it.z))]
    P = [(q[0], q[1], q[2] if len(q) > 2 else it.z) for q in it.path]
    return list(zip(P, P[1:]))


def on_pipe(items, x, y, reach=0.0, pid=None):
    """Nearest modelled pipe: (item, point, direction, distance) within its radius + reach."""
    best = None
    for it in items:
        if it.kind not in PIPE_KINDS or it.candidate or pid and it.id != pid:
            continue
        for a, b in legs(it):
            dx, dy = b[0] - a[0], b[1] - a[1]
            L2 = dx * dx + dy * dy
            if L2 < 1e-9:
                continue
            k = max(0.0, min(1.0, ((x - a[0]) * dx + (y - a[1]) * dy) / L2))
            q = (a[0] + k * dx, a[1] + k * dy, a[2] + k * (b[2] - a[2]))
            d = math.dist(q[:2], (x, y))
            if (pid or d <= it.od / 2 + reach) and (best is None or d < best[3]):
                best = (it, q, _u(a, b), d)
    return best


def gap_at(g, x, y, t, od, limit=None):
    """The piece of a pipe where its two edges are not drawn (a valve, flanges, a strainer): (start, end) on the axis,
    None when the pipe simply runs through here."""
    R = SH._Rays(g)
    limit = limit or min(3.0, max(1.2, 7 * od))
    step = max(od * 0.05, 0.004)

    def there(s):
        m = SH._measure(R, _at((x, y), t, s), t, od, max_deg=5.0)
        return m is not None and abs(m[0] + m[1] - od) <= .02 * od + 1e-3
    if there(0.0) and there(step) and there(-step):
        return None
    out = []
    for sg in (1, -1):
        s, run = 0.0, 0
        while s < limit:
            s += step
            run = run + 1 if there(sg * s) else 0
            if run >= 4:
                break
        else:
            return None
        no, yes = s - run * step, s - (run - 1) * step
        for _ in range(6):
            m = (no + yes) / 2
            no, yes = (no, m) if there(sg * m) else (m, yes)
        out.append(sg * yes)
    b, a = out
    return (_at((x, y), t, a), _at((x, y), t, b)) if b - a > 0.15 * od else None


# ============================================================================ fittings
def _dn(w):
    return PD.near(w * 1000) if not std_od(w, 0.05) else PD.dn_of_od(std_od(w, 0.05)) or PD.near(w * 1000)


def _deg(a, b):
    return math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 360


def _mm(v):
    return f"{v * 1000:.0f} mm"


def _reducer(e):
    std1, std2 = std_od(e["wa"], .03), std_od(e["wb"], .03) if e["wb"] else None
    wb = max(e["wb"], 0.02)
    p = {"dn": _dn(e["wa"]), "dn2": _dn(wb), "Lr": round(math.dist(e["a"], e["b"]), 4), "od1": 0.0 if std1 else round(e["wa"], 4),
         "od2": 0.0 if std2 else round(wb, 4), "off": round(e["off"], 4), "type": "concentric"}
    m = _mid(e["a"], e["b"])
    return {"type": "reducer", "x": round(m[0], 4), "y": round(m[1], 4), "rot": round(_deg(e["a"], e["b"]), 4), "params": p,
            "why": f"cone drawn {_mm(e['wa'])} to {_mm(e['wb'])}, {p['Lr']:.3f} m long"}


def _flange(g, e, od):
    """The flange with its twin (a joint is two thin rectangles side by side)."""
    t = _u(e["a"], e["b"])
    T = math.dist(e["a"], e["b"])
    lo, hi = 0.0, T
    for sg in (1, -1):
        for _ in range(2):
            edge = hi if sg > 0 else lo
            hit = None
            for s in (0.5, 0.1, 0.9):
                f = g.pick(*_at(e["a"], t, edge + sg * T * s, 0.011 * e["wa"]))
                q = ends_of(_whole(g, f["pts"])) if f else None
                if q and q["kind"] == "rect" and abs(q["wa"] - e["wa"]) <= 0.04 * e["wa"] and math.dist(q["a"], q["b"]) < 1.6 * T:
                    ks = [(p[0] - e["a"][0]) * t[0] + (p[1] - e["a"][1]) * t[1] for p in (q["a"], q["b"])]
                    if (max(ks) > hi + 1e-4) if sg > 0 else (min(ks) < lo - 1e-4):
                        hit = max(ks) if sg > 0 else min(ks)
                        break
            if hit is None or hi - lo > 2.6 * T:
                break
            hi, lo = (hit, lo) if sg > 0 else (hi, hit)
    a, b = _at(e["a"], t, lo), _at(e["a"], t, hi)
    m = _mid(a, b)
    return {"type": "flange", "x": round(m[0], 4), "y": round(m[1], 4), "rot": round(_deg(a, b), 4),
            "params": {"dn": _dn(od), "ODf": round(e["wa"], 4), "tk": round((hi - lo) / 2, 4), "type": "pair"},
            "why": f"flange drawn {_mm(e['wa'])} across, {_mm(hi - lo)} thick"}


def along_pipe(g, path, od, gaps=()) -> list:
    """The valves, flanges and reducers drawn on a pipe and at its two ends, as ``fitting_at`` answers."""
    out = []

    def add(q):
        if all(math.dist((q["x"], q["y"]), (o["x"], o["y"])) > .4 * min(q["L"], o["L"]) for o in out):
            out.append(q)
    P = [tuple(p[:2]) for p in path]
    for i, (a, b) in enumerate(zip(P, P[1:])):
        L, t = math.dist(a, b), _u(a, b)
        if L < .5 * od:
            continue
        for q in FT.on_axis(g, a, b, od):
            s = (q["x"] - a[0]) * t[0] + (q["y"] - a[1]) * t[1]
            lo, hi = s - q["L"] / 2, s + q["L"] / 2
            if abs(PD.od(q["params"]["dn"]) - od) > .06 * od + .002:
                continue
            if 0 <= s <= L or i == 0 and abs(hi) < .06 or i == len(P) - 2 and abs(lo - L) < .06:
                add(q)
    for h in gaps:                                               # welded valves and cones
        if any(math.dist((h["x"], h["y"]), (q["x"], q["y"])) < .5 * max(q["L"], h["length"]) for q in out):
            continue
        q = fitting_at(g, h["x"], h["y"])
        if q and q["type"] in ("v_ball", "v_check") and abs(PD.od(q["params"]["dn"]) - od) <= .06 * od + .002:
            add({**q, "L": q["params"]["Lv"]})
    for a, b in ((P[1], P[0]), (P[-2], P[-1])):                  # a reducer at the end
        t = _u(a, b)
        q = reducer_after(g, b, t, od)
        if q:
            add({**q, "L": q["params"]["Lr"]})
    return out


def crossed(g, path, od, h) -> bool:
    """Is a gap of a pipe only another pipe that passes over it (or a branch that hides it)? Beside the pipe, further out
    than flanges reach, there are then two lines across, about as far apart as the gap is long (a valve stem is thinner)."""
    P = [tuple(p[:2]) for p in path]
    c, L = (h["x"], h["y"]), h["length"]
    a, b = min(zip(P, P[1:]), key=lambda e: _to_seg(c, *e))
    t = _u(a, b)
    d = 1.5 * od + .01
    for side in (1, -1):
        o = _at(c, t, 0.0, side * d)
        r = .75 * L + .02
        q = [_at(o, t, k * r) for k in (-1, 1)]
        i = g._seg_grid.query(min(q[0][0], q[1][0]), min(q[0][1], q[1][1]), max(q[0][0], q[1][0]), max(q[0][1], q[1][1]))
        S = g.segs[i] - np.array([*o, *o])
        u0, v0 = S[:, 0] * t[0] + S[:, 1] * t[1], S[:, 1] * t[0] - S[:, 0] * t[1]
        u1, v1 = S[:, 2] * t[0] + S[:, 3] * t[1], S[:, 3] * t[0] - S[:, 2] * t[1]
        k = (v0 * v1 <= 0) & (np.abs(v1 - v0) > np.abs(u1 - u0)) & (np.abs(v1 - v0) > .15 * od)
        u = (u0 - v0 * (u1 - u0) / np.where(v1 == v0, 1.0, v1 - v0))[k]
        u = u[np.abs(u) <= r]
        if len(u) > 1 and u.max() - u.min() > .35 * L:
            return True
    return False


def _to_seg(c, a, b):
    L2 = (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2 or 1e-12
    k = min(1.0, max(0.0, ((c[0] - a[0]) * (b[0] - a[0]) + (c[1] - a[1]) * (b[1] - a[1])) / L2))
    return math.dist(c, (a[0] + k * (b[0] - a[0]), a[1] + k * (b[1] - a[1])))


def reducer_after(g, b, t, od):
    """The reducer that begins where a pipe (going in direction t) ends at b, None = there is none."""
    q = fitting_at(g, *_at(b, t, .1 * od, .01 * od), "reducer")
    if not q or not .2 < q["params"]["Lr"] / od < 4:
        return None
    r = (math.cos(math.radians(q["rot"])), math.sin(math.radians(q["rot"])))
    e = [_at((q["x"], q["y"]), r, k * q["params"]["Lr"] / 2) for k in (-1, 1)]
    w = [q["params"][o] or PD.od(q["params"][d]) for d, o in (("dn", "od1"), ("dn2", "od2"))]
    k = 0 if math.dist(e[0], b) < math.dist(e[1], b) else 1
    ok = math.dist(e[k], b) < .1 * od + .01 and abs(w[k] - od) < .05 * od and .2 * od < w[1 - k] and abs(w[1 - k] - od) > .08 * od
    return q if ok and _beyond(SH._Rays(g), e[1 - k], t, w[1 - k] * 1.05, .85) else None


def stop_at_reducer(g, p, x, y):
    """A pipe ends at its reducer: what the trace found behind one (lines that happen to be as far apart) is cut off."""
    for h in p["gaps"]:
        P = [tuple(q) for q in p["path"]]
        i = min(range(len(P) - 1), key=lambda i: _seg_d((h["x"], h["y"]), P[i], P[i + 1]))
        c = min(range(len(P) - 1), key=lambda i: _seg_d((x, y), P[i], P[i + 1]))
        t = _u(P[i], P[i + 1])
        s = (h["x"] - x) * t[0] + (h["y"] - y) * t[1]
        ahead = i > c or i == c and s > 0
        e = _at((h["x"], h["y"]), t, (-.5 if ahead else .5) * h["length"])
        q = next((q for k in (0, -.15, -.3, -.45, -.6, .12) if (q := reducer_after(g, _at(e, t, (k if ahead else -k) * p["od"]), t if ahead else (-t[0], -t[1]), p["od"]))), None)
        if q is None:
            continue
        r = _u((0, 0), t)
        d = math.radians(q["rot"])
        L = q["params"]["Lr"] / 2
        ends = [_at((q["x"], q["y"]), (math.cos(d), math.sin(d)), k * L) for k in (-1, 1)]
        e = min(ends, key=lambda v: ((v[0] - e[0]) * r[0] + (v[1] - e[1]) * r[1]) * (1 if ahead else -1))
        P = P[:i + 1] + [e] if ahead else [e] + P[i + 1:]
        G = [o for o in p["gaps"] if o is not h and min(_seg_d((o["x"], o["y"]), a, b) for a, b in zip(P, P[1:])) < .1 * p["od"]]
        n = {**p, "path": [[round(float(v), 4) for v in q] for q in P], "gaps": G, "length": round(SH.path_length(P), 3)}
        n["quality"] = round(SH.path_quality(SH._Rays(g), P, p["od"]), 2)
        n["branches"] = [b for b in p["branches"] if min(_seg_d((b["x"], b["y"]), a, c) for a, c in zip(P, P[1:])) < p["od"]]
        return stop_at_reducer(g, n, x, y)
    return p


def _one_width(R, p) -> bool:
    """A wide pipe keeps its width: straight legs that differ by half a percent are pairs of unrelated lines."""
    w = []
    for a, b in zip(p["path"], p["path"][1:]):
        L = math.dist(a, b)
        if p["od"] < .3 or L < p["od"]:
            continue
        m = [SH._measure(R, _at(a, _u(a, b), L * (k + .5) / 7), _u(a, b), p["od"], max_deg=3) for k in range(7)]
        m = sorted(q[0] + q[1] for q in m if q is not None)
        if len(m) > 4:
            w.append(m[len(m) // 2])
    return not w or max(w) - min(w) < .006 * p["od"]


def _without_valves(g, p):
    """The same trace with its quality measured where it is a pipe: the valves and flanges on it have no pipe edges."""
    if not p["gaps"] or p["quality"] >= .85 or p["quality"] * p["length"] < .72 * (p["length"] - sum(h["length"] for h in p["gaps"])):
        return p
    n = 0.0
    P = [tuple(q[:2]) for q in p["path"]]
    for h in p["gaps"]:
        c = (h["x"], h["y"])
        a, b = min(zip(P, P[1:]), key=lambda e: _seg_d(c, *e))
        t, k = _u(a, b), h["length"] / 2 + .3
        n += max((min(h["length"], q["L"]) for q in FT.on_axis(g, _at(c, t, -k), _at(c, t, k), p["od"], .3) if math.dist(c, (q["x"], q["y"])) < .3 * q["L"]), default=0.0)
    return {**p, "quality": round(min(1.0, p["quality"] * p["length"] / max(p["length"] - n, .3 * p["length"])), 2)}


def fitting_at(g, x, y, want="", items=(), on=None):
    """The fitting drawn at a point as {'type', 'x', 'y', 'rot', 'params', 'why'}; None = no such symbol here.

    ``want`` = the library type the user is placing: its shape alone is then enough. Without it, the drawing must also
    show the pipe that goes on from the fitting, so a foundation or a roof is not taken for a reducer."""
    if g is None or g._seg_grid is None or not len(g.segs):
        return None
    R = SH._Rays(g)
    valve = want.startswith("v_")
    if valve or want in ("", "flange"):          # flange joints and valves with their flanges, whatever is drawn over them
        q = FT.at(g, x, y, dirs_near(R, x, y, .4))
        if q and (not want or valve == q["type"].startswith("v_")):
            return {**q, "type": want or q["type"]}
    f = g.pick(x, y)
    if f and not valve:
        e = ends_of(_whole(g, f["pts"]))
        e = _grow(R, e) if e else e
        if e and e["kind"] == "taper" and want in ("", "reducer") and e["wa"] <= (3.0 if want else 1.4):
            L, t = math.dist(e["a"], e["b"]), _u(e["a"], e["b"])
            piped = _beyond(R, e["a"], (-t[0], -t[1]), e["wa"], .3) or _beyond(R, e["b"], t, e["wb"] or e["wa"], .9 if e["wb"] else .3)
            if want or piped and .12 <= L / e["wa"] <= 5:
                if not want and e["wb"] > .75 * e["wa"] and L < .45 * e["wa"]:          # hub of a weld-neck flange
                    q = g.pick(*_at(e["a"], t, -.03 * e["wa"], .01 * e["wa"]))
                    h = ends_of(_whole(g, q["pts"])) if q else None
                    if h and h["kind"] == "rect" and h["wa"] > 1.1 * e["wa"]:
                        return _flange(g, h, e["wb"])
                if not want and e["wb"] < .2 * e["wa"]:                  # a cone up to a point is the symbol of a check valve
                    od = _beyond(R, e["a"], (-t[0], -t[1]), e["wa"], .3) or _beyond(R, e["b"], t, e["wa"], .3)
                    r = _reducer(e)
                    return {**r, "type": "v_check", "params": {"dn": _dn(od), "Lv": r["params"]["Lr"]}, "why": f"cone symbol {L:.2f} m long in the {PD.nps(_dn(od))} pipe"} if od and L > .8 * e["wa"] else None if od else r
                if want or e["wb"] < .93 * e["wa"]:
                    return _reducer(e)
        if e and e["kind"] == "rect" and want in ("flange", "blind") and e["wa"] <= 2.5:
            t, T = _u(e["a"], e["b"]), math.dist(e["a"], e["b"])
            od = max((_beyond(R, e["b"], t, e["wa"], .3) or 0, _beyond(R, e["a"], (-t[0], -t[1]), e["wa"], .3) or 0))
            if not od and want:
                h = on_pipe(items, x, y, .5 * e["wa"])
                od = h[0].od if h else e["wa"] / 1.6
            if od and T <= .4 * e["wa"] and 1.12 * od <= e["wa"] <= 3.2 * od:
                r = _flange(g, e, od)
                r["type"] = want or "flange"
                r["params"]["type"] = "blind" if want == "blind" else "pair"
                return r
    if want and not valve:
        return None
    circ = circle_of(f["pts"]) if f else None
    h = on_pipe(items, x, y, 0.35 if want else 0.1, on)
    if h:
        ways = [(h[0].od, h[2], h[1][:2])]
    else:
        ring = _corners(f["pts"]) if f else []
        c = circ[:2] if circ else _inner(ring) if ring else (x, y)
        ways = []
        for t in dirs_near(R, c[0], c[1], .8):
            for s in (.15, .3, .45, .6, .8, 1.0):
                w1, w2 = pipe_across(R, _at(c, t, s), t), pipe_across(R, _at(c, t, -s), t)
                if w1 and w2 and abs(w1 - w2) < .05 * w1 and all(abs(q[0] - w1) > .02 * w1 or q[1] != t for q in ways):
                    ways.append((w1, t, c))
        ways.sort(key=lambda q: (_miss(q[0]) > .0025, q[0]))
    for od, t, c in ways:
        k = gap_at(g, c[0], c[1], t, od)
        if k and (valve or .75 * od <= math.dist(*k) <= min(7 * od, max(.4, (2.2 if circ else 1.4) * PD.valve_l(_dn(od)))) and (circ and circ[2] > .3 * od or FT.body_in(g, *k, od))):
            break
    else:
        return None
    a, b = k
    L = math.dist(a, b)
    m = _mid(a, b)
    r = {"type": want or "v_gate", "x": round(m[0], 4), "y": round(m[1], 4), "rot": round(_deg(a, b), 4),
         "params": {"dn": _dn(od), "Lv": round(min(L, 10.0), 4)}, "why": f"fills the {L:.2f} m gap in the {PD.nps(_dn(od))} pipe"}
    if not want and circ and circ[2] > .3 * od:
        r["type"] = "v_ball"
    return r


# ============================================================================ layer of an outline, class, height
def layer_of(s, pts):
    """The layer an outline is drawn on: at least half of it must lie on lines of that layer ('' = none)."""
    idx, st = C.get_index(s.source), s.cad_settings()
    tf = st.transform()
    n = len(pts)
    votes, total = {}, 0.0
    b, tol = idx.bbox, 0.006 / tf.scale
    if not len(b) or not n:
        return ""
    for i in range(0, n, max(1, n // 12)):
        p, q = pts[i], pts[(i + 1) % n]
        x, y = tf.to_drawing((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
        L = math.dist(p[:2], q[:2])
        total += L
        for k in np.nonzero((b[:, 0] - tol <= x) & (b[:, 2] + tol >= x) & (b[:, 1] - tol <= y) & (b[:, 3] + tol >= y))[0][:400].tolist():
            P = idx.polys[k]
            A, D = P[:-1], P[1:] - P[:-1]
            t = np.clip(((x - A[:, 0]) * D[:, 0] + (y - A[:, 1]) * D[:, 1]) / np.maximum((D ** 2).sum(1), 1e-30), 0, 1)
            if float(np.min(np.hypot(A[:, 0] + t * D[:, 0] - x, A[:, 1] + t * D[:, 1] - y))) <= tol:
                votes[str(idx.layers[k])] = votes.get(str(idx.layers[k]), 0.0) + L
                break
    lay = max(votes, key=votes.get) if votes else ""
    return lay if lay and votes[lay] >= .5 * total else ""


def generic_layer(s, lay):
    """A layer that says nothing: '0' or one that holds a large part of the drawing."""
    if not lay or lay == "0" or lay.endswith(("_0", "|0", "$0")):
        return True
    n = (s.info or {}).get("layers") or {}
    v = n.get(lay)
    v = v.get("count", 0) if isinstance(v, dict) else v if isinstance(v, (int, float)) else 0
    return v > 0.3 * max((s.info or {}).get("n_entities") or 1, 1)


def _size(pts):
    *_, L, W = SH.min_area_rect([tuple(p[:2]) for p in pts])
    return max(L, W), min(L, W)


def default_h(df, cls):
    return {"equipment": df.equipment_h, "building": df.building_h, "structure": df.structure_h, "slab": df.slab_h, "vessel": df.vessel_h,
            "pit": df.pit_depth, "roof": df.roof_h}.get(cls, df.custom_h)


def class_of(s, pts, layer="", circle=None) -> dict:
    """{'cls', 'h', 'type' (library type or ''), 'why'} for an outline or a circle."""
    from . import recognise_map as RM
    from .type_registry import REGISTRY
    df = s.d()
    L, W = (2 * circle[2],) * 2 if circle else _size(pts)
    generic = generic_layer(s, layer)
    # 1. the same thing was already drawn (and perhaps corrected) by the engineer: do as they did
    twin = None
    for it in reversed(s.items):
        if it.candidate or it.kind not in ("prism", "vcyl", "asset") or it.src == "library" or bool(circle) != (it.kind == "vcyl" or it.kind == "asset" and "D" in it.params):
            continue
        fp = it.pts or it.footprint()
        if len(fp) < 3 or ("" if it.layer.startswith("(") else it.layer) != layer:
            continue
        a, b = (2 * it.r,) * 2 if it.kind == "vcyl" else _size(fp)
        if abs(a - L) <= .1 * L and abs(b - W) <= .1 * W + .01:
            twin = (it, "same shape as")
            break
        if layer and not generic and twin is None and it.kind != "asset" and RM._word(layer, False)[0] != "loading_arm":
            twin = (it, "same layer as")
    if twin:
        it, why = twin
        z0, z1 = it.zrange()
        same = it.asset if it.kind == "asset" and why == "same shape as" else ""
        return {"cls": it.cls, "h": round(z1 - z0, 4), "type": same, "like": it.id, "params": dict(it.params) if same else {}, "why": f"{why} {it.id}"}
    # 2. words in the layer name
    word, w = RM._word(layer, bool(circle))
    if circle and not word and RM._word(layer, False)[0] == "loading_arm":            # its riser
        word, w = RM._word(layer, False)
    if word == "loading_arm":                        # brackets, rails and bolts are drawn on that layer too, and an arm has many parts
        c = (circle[0], circle[1]) if circle else (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
        old = next((it for it in s.items if it.asset == word and not it.candidate and math.dist((it.x, it.y), c) < 2.0), None)
        if old is not None or L < .35 or W < .2:
            return {"cls": "structure", "h": default_h(df, "structure"), "type": "", "why": f"part of {old.id}" if old is not None else "small support / post"}
    if word:
        t = REGISTRY.get(word)
        if t.place in ("point", "axis") and not (circle and t.fit not in ("D", "")):
            p = {"H": 10.5, "reach": 6.0, "dn": 250} if word == "loading_arm" and "MARINE" in layer.upper() else {}      # 12 m to the top
            return {"cls": t.cls, "h": None, "type": word, "params": p, "why": f"layer name says '{w}'"}
        cls = "structure" if t.place == "path" else t.cls
        return {"cls": cls, "h": default_h(df, cls), "type": "", "why": f"layer name says '{w}'"}
    role = s.roles.get(layer, "auto") if not generic else "auto"
    if role in ("building", "structure", "equipment"):
        cls = "slab" if role == "structure" and L * W > 25 else "vessel" if circle and role == "equipment" else role
        return {"cls": cls, "h": default_h(df, cls), "type": "", "why": f"layer role {role}"}
    # 3. shape only
    if circle:
        cls = "vessel" if L >= .6 else "structure"
        return {"cls": cls, "h": default_h(df, cls), "type": "", "why": f"circle {L:.2f} m"}
    ring = [tuple(p[:2]) for p in pts]
    half = sum(math.dist(a, b) for a, b in zip(ring, ring[1:] + ring[:1])) / 2
    if W > .6 and half > 0:                          # a wall that turns or bends: its own length and thickness, not those of its box
        thin = abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1]))) / 2 / half
        if thin <= .6 and half >= 5 * thin:
            L, W = half, thin
    if L * W >= 60:                                  # a bullet or an air cooler can be as large as a slab: its text tells
        from . import cad_convert as K
        from . import equip as EQ
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        q = EQ.Shape((min(xs), min(ys), max(xs), max(ys)), layer=layer)
        EQ.give_texts([q], [t for t in K.local_texts(s, 10 ** 9) if EQ.read_words(t[0]) or EQ.read_tag(t[0])[0]])
        v = EQ.judge(q)
        if v.key and any(x.startswith(("text", "tag")) for x in v.why) and max(L, W) <= v.kind.size[1] and len({EQ.read_tag(t)[0] for _d, t in q.texts} - {""}) < 2:
            return {"cls": "equipment", "h": default_h(df, "equipment"), "type": "", "why": f"{v.kind.en}: {v.why[0]}"}
        return {"cls": "slab", "h": default_h(df, "slab"), "type": "", "why": f"large area {L:.0f} x {W:.0f} m"}
    if W <= .6 and L / max(W, 1e-6) >= 5:
        cls = "building" if L >= 3 and W >= .08 else "structure"
        return {"cls": cls, "h": default_h(df, cls), "type": "", "why": "long and thin"}
    if L <= .8:
        return {"cls": "structure", "h": default_h(df, "structure"), "type": "", "why": "small support / post"}
    return {"cls": "equipment", "h": default_h(df, "equipment"), "type": "", "why": "outline without other information"}


# ============================================================================ loading arms
def _arm_base(s, pts, layer, circle=None):
    """(x, y, axis) of the riser of an arm and the box of everything drawn with it: the parts on its layer that touch each
    other, starting at the outline that was picked. The riser is the round part in the middle, else the middle of the parts."""
    ring = SH.circle_pts(*circle[:3], 16) if circle else [tuple(p[:2]) for p in pts]
    x, y, a, *_ = SH.min_area_rect(ring)
    axis = 0.0 if circle else math.degrees(a) % 90
    box = [min(p[0] for p in ring), min(p[1] for p in ring), max(p[0] for p in ring), max(p[1] for p in ring)]
    idx, tf = C.get_index(s.source), s.cad_settings().transform()
    B, D = [], []
    for P, lay in zip(idx.polys, idx.layers):
        if str(lay) == layer:
            q = np.array([tf.to_local(float(p[0]), float(p[1])) for p in P])
            e = q[1:] - q[:-1]
            B.append((*q.min(0), *q.max(0), len(q)))
            D.append((np.hypot(*e.T), np.degrees(np.arctan2(e[:, 1], e[:, 0])) % 90))
    B = np.array(B, float).reshape(-1, 5)
    if not len(B) or len(B) > 20000:
        return (x, y, axis), box
    got = np.zeros(len(B), bool)
    while True:
        m = ~got & (B[:, 0] <= box[2] + .1) & (B[:, 2] >= box[0] - .1) & (B[:, 1] <= box[3] + .1) & (B[:, 3] >= box[1] - .1)
        if not m.any():
            break
        got |= m
        box = [min(box[0], B[m, 0].min()), min(box[1], B[m, 1].min()), max(box[2], B[m, 2].max()), max(box[3], B[m, 3].max())]
        if max(box[2] - box[0], box[3] - box[1]) > 25:           # the layer holds more than arms
            return (x, y, axis), [min(p[0] for p in ring), min(p[1] for p in ring), max(p[0] for p in ring), max(p[1] for p in ring)]
    Q, turn = B[got], np.zeros(90)
    L, A = (np.concatenate([D[i][k] for i in np.nonzero(got)[0]]) for k in (0, 1))
    np.add.at(turn, np.round(A).astype(int) % 90, L)             # the direction of most of its lines
    k = int(turn.argmax())
    off = (A - k + 45) % 90 - 45
    m = np.abs(off) <= 1
    axis = round(float((k + (off[m] * L[m]).sum() / max(L[m].sum(), 1e-9)) % 90), 2) if m.any() else axis
    axis = 0.0 if min(axis, 90 - axis) < .25 else axis
    w, h = Q[:, 2] - Q[:, 0], Q[:, 3] - Q[:, 1]
    c = Q[(Q[:, 4] >= 9) & (np.abs(w - h) < .03 * np.maximum(w, h)) & (w > .15) & (w < 2.0)]
    M = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
    small = max(box[2] - box[0], box[3] - box[1]) < 4
    if len(c):
        k = max(c.tolist(), key=lambda q: q[2] - q[0] - (.5 * math.dist(M, ((q[0] + q[2]) / 2, (q[1] + q[3]) / 2)) if small else 0))
        x, y = (k[0] + k[2]) / 2, (k[1] + k[3]) / 2
    elif small:
        x, y = M
    return (x, y, axis), box


def _arm_feed(g, items, x, y, axis):
    """(direction in degrees from the riser to the pipe that ends at it, od) of the largest such pipe, modelled or drawn; None = none."""
    best = None

    def take(P, od):
        nonlocal best
        for Q in (P, P[::-1]):
            e, d = Q[0], math.dist(Q[0], (x, y))
            far = max(math.dist(q, (x, y)) for q in Q)
            if not .1 < d < 4.5 or far < d + 2 or od < .08:      # shorter ones belong to the arm itself
                continue
            a = math.degrees(math.atan2(e[1] - y, e[0] - x))
            k = axis + 90 * round((a - axis) / 90)
            if d * abs(math.sin(math.radians(a - k))) < .05 + .15 * od and (best is None or od > best[1] + .005):
                best = (k % 360, od)
    for it in items:
        if it.kind in ("run", "pipe") and it.cls == "pipe" and not it.candidate:
            take([tuple(q[:2]) for q in (it.run_path() if it.kind == "run" else [(it.x1, it.y1), (it.x2, it.y2)])], it.od)
    if best or g is None or g._seg_grid is None or not len(g.segs):
        return best
    F = getattr(g, "_feeds", None)                              # the drawing does not change: read once for each place
    if F is None:
        F = g._feeds = {}
    key = (round(x, 2), round(y, 2), round(axis, 1))
    if key not in F:
        F[key] = _drawn_feed(g, x, y, axis, take, lambda: best)
    return F[key]


def _drawn_feed(g, x, y, axis, take, got):
    """The same pipe looked for in the lines of the drawing."""
    R, found, best = SH._Rays(g), [], None
    for k in range(4):                                           # two edges at the same distance on both sides of the line to the riser
        t = (math.cos(math.radians(axis + 90 * k)), math.sin(math.radians(axis + 90 * k)))
        last = 0.0
        for i in range(24):
            p = _at((x, y), t, 1.0 + .15 * i, 1e-4)
            a, b = (R.hits(*p, s * -t[1], s * t[0], .7, 6) for s in (1, -1))
            w = max((q[0] + v[0] for q in a for v in b if abs(q[0] - v[0]) < .01 + .02 * q[0] and .08 < q[0] + v[0] and std_od(q[0] + v[0], .015)), default=0.0)
            if w and abs(w - last) < .004:
                found.append((w, p))
            last = w
    found.sort(key=lambda q: -q[0])
    seen = []
    for w, p in found:
        if best and w < best[1]:
            break
        if len(seen) >= 6 or any(abs(w - v) < .004 and math.dist(p, q) < .5 for v, q in seen):
            continue
        seen.append((w, p))
        r = pipe_body(g, *p)
        if r and r["quality"] >= .6:
            take([tuple(q[:2]) for q in r["path"]], r["od"])
            best = got()
    for k in range(0 if best else 4):                            # it may end in a bend or a reducer
        for d in (3.4, 3.9, 4.4):
            q = _at((x, y), (math.cos(math.radians(axis + 90 * k)), math.sin(math.radians(axis + 90 * k))), d)
            r = pipe_body(g, *q) or SH.trace_pipe(g, *q, .05)
            if "od" in r and r["quality"] >= .6:
                take([tuple(q[:2]) for q in r["path"]], r["od"])
    return got()


def arm_place(s, g, pts, layer, circle=None) -> dict:
    """Where a loading arm stands and where it points: {'x', 'y', 'rot', 'params', 'why'}.

    An arm that is drawn stretched out points where it is drawn. Else it points away from the pipe that feeds it. An arm
    that the engineer has turned or resized by hand is the example for the next ones on the same layer."""
    (x, y, axis), box = _arm_base(s, pts, layer, circle)
    M = getattr(g, "_arms", None) if g is not None else {}
    if M is None:
        M = g._arms = {}
    n = tuple((i.id, i.od, str(i.path)) for i in s.items if i.kind in ("run", "pipe") and i.cls == "pipe" and not i.candidate)

    def feed(x, y, axis):
        k = (round(x, 2), round(y, 2), round(axis, 1), hash(n))
        if k not in M:
            M[k] = _arm_feed(g, s.items, x, y, axis)
        return M[k]
    out = {"x": round(x, 4), "y": round(y, 4), "rot": None, "params": {}, "why": ""}
    ext = {0: box[2] - x, 90: box[3] - y, 180: x - box[0], 270: y - box[1]}
    a = max(ext, key=ext.get)
    if ext[a] > 3 and ext[a] > 1.6 * ext[(a + 180) % 360] and ext[a] > 1.6 * max(ext[(a + 90) % 360], ext[(a + 270) % 360]):
        return {**out, "rot": float(a), "params": {"reach": round(min(ext[a], 20.0), 2)}, "why": "points where it is drawn"}
    f = feed(x, y, axis)
    old = next((i for i in reversed(s.items) if i.asset == "loading_arm" and not i.candidate and i.layer == layer), None)
    if old is not None:
        out["params"] = {k: old.params[k] for k in ("H", "reach", "dn") if k in old.params}
        q = feed(old.x, old.y, axis)
        if not f or q and (abs((old.rot - q[0]) % 360 - 180) > 1 or f[0] != q[0] and f[1] < .9 * q[1]):
            return {**out, "rot": old.rot, "why": f"turned like {old.id}"}
    if f:
        return {**out, "rot": (f[0] + 180) % 360, "why": f"points away from its {PD.nps(_dn(f[1]))} pipe"}
    return {**out, "rot": axis, "why": "direction not in the drawing: set Turned °"}


# ============================================================================ levels
def _cover(fp, ring):
    """Share of a footprint that lies over a ring (sampled)."""
    x0, x1 = min(p[0] for p in fp), max(p[0] for p in fp)
    y0, y1 = min(p[1] for p in fp), max(p[1] for p in fp)
    fp = [tuple(p[:2]) for p in fp]
    n = k = 0
    for i in range(7):
        for j in range(7):
            q = (x0 + (x1 - x0) * (i + .5) / 7, y0 + (y1 - y0) * (j + .5) / 7)
            if _in(q, fp):
                n += 1
                k += _in(q, ring)
    return k / n if n else 0.0


def support(items, fp, z0=0.0, skip=()):
    """The surface an item with this footprint stands on: the smallest one that carries (nearly) all of it."""
    A = abs(SG.area([tuple(p[:2]) for p in fp]))
    best = None
    for p in items:
        if p.candidate or not p.include or p.kind != "prism" or p.mode == "hole" or p.id in skip or p.z1 <= z0 + 1e-6:
            continue
        ring = [tuple(q[:2]) for q in p.pts]
        a = abs(SG.area(ring))
        if a <= A * 1.02 or best and a >= best[0]:
            continue
        if SG.inside_poly([tuple(q[:2]) for q in fp], ring, 1e-3) or _cover(fp, ring) >= .8:
            if not any(_cover(fp, [tuple(q[:2]) for q in h]) > .2 for h in p.holes):
                best = (a, p)
    return best[1] if best else None


def pipe_level(items, path, od, default):
    """(centre-line level, id it came from, why) of a new pipe: from the pipe, fitting or equipment it touches; else the
    level the engineer typed last, raised only where it would lie inside a slab."""
    r = od / 2
    P = [tuple(p[:2]) for p in path]
    if len(P) == 1:
        tip = [(P[0], (0.0, 0.0))]
    else:
        tip = [(P[0], _u(P[1], P[0])), (P[-1], _u(P[-2], P[-1]))]
    best = None

    def offer(rank, d, z, it, why):
        nonlocal best
        if best is None or (rank, d) < best[:2]:
            best = (rank, d, z, it.id, why)
    for it in items:
        if it.candidate or not it.include:
            continue
        if it.kind in PIPE_KINDS and it.cls == "pipe":
            for p, t in tip:
                h = on_pipe([it], *p, r + .05)
                if h:
                    offer(0, h[3], h[1][2], it, "joins")
                    continue
                L = legs(it)
                for q in (L[0][0], L[-1][1]):                 # goes on behind a valve or a flange
                    v = (q[0] - p[0], q[1] - p[1])
                    s = v[0] * t[0] + v[1] * t[1]
                    if 0 < s <= max(1.2, 7 * min(od, it.od)) and abs(v[0] * t[1] - v[1] * t[0]) <= .2 * min(od, it.od) + .01:
                        offer(1, s, q[2], it, "in line with")
            L = legs(it)
            for q in (L[0][0], L[-1][1]):                     # a branch that was drawn first and ends on this pipe
                for a, b in zip(P, P[1:]):
                    d = _seg_d(q, a, b)
                    if d <= r + .05:
                        offer(2, d, q[2], it, "joins")
        elif it.kind == "asset" and it.cls in ("pipe", "valve") or it.kind == "valve":
            for p, _t in tip:
                fp = [tuple(q[:2]) for q in it.footprint()]
                if len(fp) > 2 and _in(p, fp, .05):
                    offer(1, 0.0, it.z, it, "joins")
        elif it.cls not in FLAT_CLS + ("pit", "building") and it.kind in ("prism", "vcyl", "asset", "sphere", "run"):
            z0, z1 = it.zrange()
            if z1 - z0 < max(.5, 2 * od):
                continue
            for p, _t in tip:
                fp = [tuple(q[:2]) for q in it.footprint()]
                if len(fp) > 2 and _in(p, fp, .05):
                    z = default if z0 + r <= default <= z1 - r else (z0 + z1) / 2
                    offer(3, 0.0, z, it, "nozzle on")
    if best:
        return round(best[2], 4), best[3], best[4]
    for it in items:
        if it.kind == "prism" and it.cls in FLAT_CLS and it.include and not it.candidate and it.mode != "hole" and it.z0 < default - r < it.z1 - 1e-6:
            if all(_in(p, it.pts, 1e-3) for p in P):
                return round(it.z1 + r, 4), it.id, "lies on"
    return round(float(default), 4), "", ""


def _seg_d(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    k = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / max(dx * dx + dy * dy, 1e-30)))
    return math.dist(p[:2], (a[0] + k * dx, a[1] + k * dy))


def same_pipe(items, path, od):
    """Id of the modelled pipe that already covers this path ('' = new)."""
    P = [tuple(p[:2]) for p in path]
    S = []
    for a, b in zip(P, P[1:]):
        n = max(1, min(60, int(math.dist(a, b) / max(od, .05))))
        S += [(a[0] + (b[0] - a[0]) * (i + .5) / n, a[1] + (b[1] - a[1]) * (i + .5) / n) for i in range(n)]
    for it in items:
        if it.kind in PIPE_KINDS and not it.candidate and abs(it.od - od) <= .06 * od + .003 and S:
            lg = [(a, b) for a, b in legs(it)]
            if sum(min(_seg_d(p, a, b) for a, b in lg) <= .3 * od for p in S) >= .85 * len(S):
                return it.id
    return ""


# ============================================================================ one click
def _of_structure(s, p) -> bool:
    """Both edges of the longest leg lie on a layer of the building or the structure: two beams or a wall, no pipe. The same when its
    edges belong to two different things: one of the structure, or one of the piping and one of something else."""
    a, b = max(zip(p["path"], p["path"][1:]), key=lambda e: math.dist(e[0][:2], e[1][:2]))
    t, h = _u(a, b), p["od"] / 2
    lays = [layer_of(s, [(v[0] - t[1] * k, v[1] + t[0] * k) for v in (_at(a, t, .4 * math.dist(a[:2], b[:2])), _at(a, t, .6 * math.dist(a[:2], b[:2])))])
            for k in (h, -h)]
    solid = [not generic_layer(s, lay) and s.roles.get(lay) in ("building", "structure") for lay in lays]
    pipe = [s.roles.get(lay) == "piping" for lay in lays]
    return all(solid) or all(lays) and lays[0] != lays[1] and (any(solid) or pipe[0] != pipe[1])


def drawn_round(s, g, face, x, y):
    """The closed shape that is really drawn round a point although the areas leave its layer out (piping, locked): the smallest closed
    line of the drawing that contains it, when it is smaller than ``face``; without a face the smallest outline of all lines."""
    idx, st = C.get_index(s.source), s.cad_settings()
    tf, best = st.transform(), None
    off = {lay.lower() for lay, r in s.roles.items() if r in ("hide", "annotation")}
    px, py = tf.to_drawing(x, y)
    b = idx.bbox
    if len(b):
        for k in np.nonzero(np.asarray(idx.closed, bool) & (b[:, 0] <= px) & (b[:, 2] >= px) & (b[:, 1] <= py) & (b[:, 3] >= py))[0][:400].tolist():
            if str(idx.layers[k]).lower() in off or len(idx.polys[k]) < 4:
                continue
            P = [tf.to_local(float(q[0]), float(q[1])) for q in idx.polys[k]]
            P = P[:-1] if math.dist(P[0], P[-1]) < 1e-6 else P
            A = abs(SG.area(P))
            if A > 1e-4 and (best is None or A < best["area"]) and SG.pip(x, y, P):
                best = {"pts": [[round(q[0], 4), round(q[1], 4)] for q in P], "area": A, "holes": [], "closures": []}
    if face:
        return best if best and best["area"] < .8 * face["area"] else None
    if best is None:
        q = g.pick(x, y)
        if q and layer_of(s, q["pts"]).lower() not in off:
            best = {"holes": [], "closures": [], **q}
    return best


def read(s, g, face, x, y, r) -> dict:
    """What the automatic pick finds at a point. ``g`` = graph of all visible lines, ``face`` = the area under the cursor."""
    layer = layer_of(s, face["pts"]) if face else ""
    from . import recognise_map as RM
    word, _w = RM._word(layer, False)
    solid = not generic_layer(s, layer) and (word or s.roles.get(layer, "auto") in ("building", "structure", "equipment"))
    if solid:                                                    # a line of the structure crosses it: only what is a flange by its size too
        f = fitting_at(g, x, y, "", s.items)
        if f and f["params"].get("ODf") and FT._flange_of(PD.od(f["params"]["dn"]), f["params"]["ODf"]):
            return {"kind": "part", "layer": layer, **f}
    else:
        f = fitting_at(g, x, y, "", s.items)
        circ = circle_of(face["pts"]) if face else None
        if circ and not (f and f["type"].startswith("v_")):
            od = std_od(2 * circ[2], .03)
            if od:                                           # a round end as wide as the pipe that arrives here: it turns up or down
                R = SH._Rays(g)
                for k in range(8):
                    t = (math.cos(k * math.pi / 4), math.sin(k * math.pi / 4))
                    w = pipe_across(R, _at(circ, t, circ[2] * 1.6), t)
                    if w and abs(w - 2 * circ[2]) < .06 * w:
                        return {"kind": "riser", "x": circ[0], "y": circ[1], "od": od, "layer": layer, "why": "round end of a pipe"}
        if f:
            return {"kind": "part", "layer": layer, **f}
        p = pipe_body(g, x, y) or _from_face(g, x, y) or FT.piece(g, x, y, dirs_near(SH._Rays(g), x, y, .4))
        if p and not _of_structure(s, p):
            return {"kind": "pipe", "layer": layer, **p}
        if circ:
            return {"kind": "area", "circle": circ, "pts": face["pts"], "layer": layer}
    if not face:
        return {"kind": ""}
    circ = circle_of(face["pts"])
    return {"kind": "area", "pts": face["pts"], "holes": face.get("holes", []), "closures": face.get("closures", []), "layer": layer,
            **({"circle": circ} if circ else {})}


def in_part(q, x, y) -> bool:
    """The point lies in a flanged fitting ``fitting_at`` has found."""
    if "L" not in q:
        return False
    r = math.radians(q["rot"])
    dx, dy = x - q["x"], y - q["y"]
    return abs(dx * math.cos(r) + dy * math.sin(r)) <= q["L"] / 2 and abs(dy * math.cos(r) - dx * math.sin(r)) <= q["W"] / 2


def _is_pipe(p, x, y):
    """Is the traced pair of lines a pipe, or just two lines of a wall or a frame?"""
    od = p["od"]
    if not std_od(od, .012) or p["quality"] < (.72 if _miss(od) <= .0025 else .85):
        return False
    if min(_seg_d((x, y), a, b) for a, b in zip(p["path"], p["path"][1:])) > .55 * od:
        return False
    return p["length"] >= 4 * od or p["length"] >= 2.5 * od and (bool(p["gaps"]) or len(p["path"]) > 2)


# ============================================================================ fit a library part to a drawn size
FITTINGS = ("Piping", "Valves", "Piping specials")
_NOT_SIZE = ("c1", "c2", "z0", "zc", "H", "h", "ins", "ach", "pitch", "rise", "x0")


def _local(it):
    """Plan extents of a library part along / across its own axes: ((u0, u1), (v0, v1))."""
    a = math.radians(it.rot)
    c, s = math.cos(a), math.sin(a)
    P = [((p[0] - it.x) * c + (p[1] - it.y) * s, -(p[0] - it.x) * s + (p[1] - it.y) * c) for p in it.footprint()]
    U, V = [p[0] for p in P], [p[1] for p in P]
    return (min(U), max(U)), (min(V), max(V))


def _made(it, params):
    """A copy of the item with other parameters, None when the type cannot be built with them."""
    from . import assets as AS
    from .type_registry import REGISTRY
    n = copy.copy(it)
    n.params = REGISTRY.clean(it.asset, params)
    n.params.pop("z0", None)
    try:
        AS.refresh(n, strict=True)
    except ValueError:
        return None
    return n


def _set_extent(it, ax, want):
    """The item with its extent along (ax 0) or across (ax 1) made ``want``: through the size value of its type that
    drives this extent, else through the drawn-size factor kx / ky."""
    from .type_registry import REGISTRY

    def ext(q):
        a = _local(q)
        return a[0][1] - a[0][0], a[1][1] - a[1][0]
    e0 = ext(it)
    if abs(want - e0[ax]) < 5e-4:
        return it
    first = ("Lr", "Lv", "tk", "L", "reach") if ax == 0 else ("ODf", "W", "D")
    ps = [q["k"] for q in REGISTRY.get(it.asset).params if q["t"] == "len" and q["k"] not in _NOT_SIZE]
    for k in sorted(ps, key=lambda k: first.index(k) if k in first else 9):
        v0 = float(it.params.get(k) or 0)
        v = v0 if v0 > 0 else {"tk": e0[ax] / 2}.get(k, e0[ax]) if k in first + ("od1", "od2") else 0
        if v <= 0 or k in ("od1", "od2", "off"):
            continue
        base = _made(it, {**it.params, k: v})
        step = max(.02 * v, .002)
        up = _made(it, {**it.params, k: v + step})
        if base is None or up is None:
            continue
        b, u = ext(base), ext(up)
        g = (u[ax] - b[ax]) / step
        other = abs(u[1 - ax] - b[1 - ax]) / step
        if g < .3 or other > .3 * g and k != "D":
            continue
        for _ in range(6):
            v += (want - b[ax]) / g
            base = _made(it, {**it.params, k: round(v, 4)}) if v > 0 else None
            if base is None:
                break
            b = ext(base)
            if abs(b[ax] - want) < 1.5e-3:
                return base
    key = "ky" if ax else "kx"
    f = want / max(e0[ax], 1e-6)
    both = circle_of(it.footprint()) is not None                    # a round thing stays round
    n = _made(it, {**it.params, **{k: float(it.params.get(k) or 1) * f for k in (("kx", "ky") if both else (key,))}})
    if n is None:
        raise ValueError("The part cannot have this size.")
    return n


def resize_part(it, a=None, b=None, w=None, params=None):
    """A copy of a library part that reaches from a to b (the middles of its two ends, plan points) and is ``w`` wide.
    What is not given stays. ``params``: other values to set at the same time (the two diameters of a reducer)."""
    (u0, u1), (v0, v1) = _local(it)
    t = math.radians(it.rot)

    def at(u, v):
        return it.x + u * math.cos(t) - v * math.sin(t), it.y + u * math.sin(t) + v * math.cos(t)
    p, q = tuple(a or at(u0, (v0 + v1) / 2)), tuple(b or at(u1, (v0 + v1) / 2))
    L = math.dist(p, q)
    if L < .004 or w is not None and w < .004:
        raise ValueError("Too small.")
    n = it
    if params:
        n = _made(it, {**it.params, **params})
        if n is None:
            raise ValueError("The part cannot have these sizes.")
    if a or b:
        n = _set_extent(n, 0, L)
    if w is not None:
        n = _set_extent(n, 1, w)
    n = copy.copy(n)
    if a or b:
        n.rot = round(math.degrees(math.atan2(q[1] - p[1], q[0] - p[0])) % 360, 5)
    n.x = n.y = 0.0
    (u0, u1), (v0, v1) = _local(n)
    r, m = math.radians(n.rot), _mid(p, q)
    cu, cv = (u0 + u1) / 2, (v0 + v1) / 2 if not params or "off" not in params else 0.0
    if n.asset == "reducer" and n.params.get("off"):
        cv = 0.0
    n.x, n.y = round(m[0] - cu * math.cos(r) + cv * math.sin(r), 5), round(m[1] - cu * math.sin(r) - cv * math.cos(r), 5)
    return n


def fit_length(key, params, L) -> dict:
    """The parameters that make a part of this type L long."""
    from . import assets as AS
    return _set_extent(AS.create(key, params)[0], 0, L).params


def sizes_along(g, key, params, a, b, items) -> dict:
    """The sizes of a fitting drawn from a to b: of the modelled pipes at its two ends, else of the symbol under it."""
    p = dict(params)
    if key == "reducer":
        for q, k, o in ((a, "dn", "od1"), (b, "dn2", "od2")):
            h = on_pipe(items, q[0], q[1], .05)
            if h:
                p.update({k: _dn(h[0].od), o: 0})
                p["_" + k] = 1
    else:
        h = on_pipe(items, a[0], a[1], .05) or on_pipe(items, b[0], b[1], .05)
        if h:
            p.update(dn=_dn(h[0].od), _dn=1)
    seen = {k for k in ("_dn", "_dn2") if p.pop(k, 0)}
    if len(seen) == (2 if key == "reducer" else 1):
        return p
    m = _mid(a, b)
    f = fitting_at(g, m[0], m[1], key, items)
    if not f:
        return p
    r, t = math.radians(f["rot"]), _u(a, b)
    c = math.cos(r) * t[0] + math.sin(r) * t[1]
    if abs(c) < .98 or math.dist((f["x"], f["y"]), m) > .5 * math.dist(a, b):
        return p
    q = dict(f["params"])
    if key == "reducer" and c < 0:
        q.update(dn=q["dn2"], dn2=q["dn"], od1=q.get("od2", 0), od2=q.get("od1", 0), off=q.get("off", 0))
    for k in ("dn", "dn2"):
        if "_" + k in seen:
            q.pop(k, None)
            q.pop({"dn": "od1", "dn2": "od2"}[k], None)
    return {**p, **q}
