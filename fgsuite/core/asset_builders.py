"""Builders of the industrial asset library: ``build(kit, p, g)`` draws one asset with closed solids (see ``solids``).

``p`` = values of its parameters (metres), ``g`` = drawn geometry of assets that follow a line or an outline:
``{"path": [(x, y), ...], "closed": bool, "pts": [...], "holes": [...], "flip": bool}``. Assets with an insertion point are
drawn around (0, 0): x = length, y = width, z = 0 at the insertion level (grade, or the centre line of piping parts).
Real voids stay voids: nothing here fills the space under a vessel, between the tiers of a rack or behind a door.
"""
from __future__ import annotations

import math

from . import geom_ops as GO
from . import pipe_data as PD
from . import shapes as SH
from . import surface_graph as SG
from .solids import head_depth, head_profile, rect

TAU = 2 * math.pi


# ============================================================================ small helpers
def pairs(text, what="D x H") -> list:
    """'3x10; 2 x 8' -> [(3, 10), (2, 8)]"""
    out = []
    for q in str(text).replace(",", ";").split(";"):
        if not q.strip():
            continue
        try:
            a, b = (float(v) for v in q.lower().replace("×", "x").split("x"))
        except ValueError:
            raise ValueError(f"'{q.strip()}' cannot be read: type {what}, for example 3x10; 2x8.") from None
        if a <= 0 or b <= 0:
            raise ValueError(f"'{q.strip()}': both numbers must be above 0.")
        out.append((a, b))
    if not out:
        raise ValueError(f"Type at least one {what}.")
    return out


def levels(text) -> list:
    """'4.5; 6; 7.5' -> [4.5, 6.0, 7.5]"""
    try:
        v = sorted(float(q) for q in str(text).replace(",", ";").split(";") if q.strip())
    except ValueError:
        raise ValueError(f"'{text}' cannot be read: type the levels like 4.5; 6; 7.5.") from None
    if not v or v[0] <= 0:
        raise ValueError("The levels must be above 0.")
    return v


def yes(v):
    return str(v).lower() in ("1", "1.0", "yes", "true", "y")


def along(path, closed, s):
    """(point, direction) at the distance s of a line."""
    P = [tuple(q[:2]) for q in path] + ([tuple(path[0][:2])] if closed else [])
    for a, b in zip(P, P[1:]):
        L = math.dist(a, b)
        if L > 1e-9 and s <= L + 1e-9:
            return (a[0] + (b[0] - a[0]) * s / L, a[1] + (b[1] - a[1]) * s / L), ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
        s -= L
    a, b = P[-2], P[-1]
    L = math.dist(a, b) or 1.0
    return b, ((b[0] - a[0]) / L, (b[1] - a[1]) / L)


def line_len(path, closed=False):
    P = [tuple(q[:2]) for q in path] + ([tuple(path[0][:2])] if closed else [])
    return sum(math.dist(a, b) for a, b in zip(P, P[1:]))


def posts_of(path, closed, spacing):
    """Post positions: every corner, and between corners not farther apart than ``spacing``."""
    P = [tuple(q[:2]) for q in path]
    out = []
    for a, b in zip(P, P[1:] + P[:1] if closed else P[1:]):
        n = max(1, math.ceil(math.dist(a, b) / max(spacing, 0.1) - 1e-9))
        out += [(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n) for k in range(n)]
    return out if closed else out + [P[-1]]


def legs_at(n, r):
    n = max(3, int(n))
    return [(r * math.cos(TAU * (k + 0.5) / n), r * math.sin(TAU * (k + 0.5) / n)) for k in range(n)]


def side_pair(al, t, flip):
    """Offsets (left, right) of a wall t thick."""
    a = {"left": (t, 0.0), "right": (0.0, -t)}.get(al, (t / 2, -t / 2))
    return (-a[1], -a[0]) if flip else a


def need(ok, text):
    if not ok:
        raise ValueError(text)


# ============================================================================ surfaces and civil
def openings_of(p, path, closed):
    """Doors / windows of a wall: [[position along the line, width, sill, head, kind], ...]; a position below 0 is the
    middle of the longest leg (so a preset fits any wall)."""
    P = [tuple(q[:2]) for q in path] + ([tuple(path[0][:2])] if closed else [])
    at, best, mid = 0.0, 0.0, 0.0
    for a, b in zip(P, P[1:]):
        L = math.dist(a, b)
        if L > best + 1e-9:
            best, mid = L, at + L / 2
        at += L
    return [(float(o[0]) if float(o[0]) >= 0 else mid, float(o[1]), float(o[2]), float(o[3]), str(o[4]) if len(o) > 4 else "opening")
            for o in p.get("openings") or []]


def wall(k, p, g):
    a, b = side_pair(p.get("al"), p["t"], g["flip"])
    op = openings_of(p, g["path"], g["closed"])
    k.outline(*k.wall(g["path"], g["closed"], a, b, 0, p["h"], [o[:4] for o in op]))
    for s, w, lo, hi, kind in op:
        (x, y), d = along(g["path"], g["closed"], s)
        n = (-d[1], d[0])
        e = [(x + d[0] * u + n[0] * v, y + d[1] * u + n[1] * v) for u, v in ((-w / 2, a), (-w / 2, b), (w / 2, b), (w / 2, a))]
        k.line(*e, e[0])
        if kind == "louver":
            _blades(k, (x - d[0] * w / 2, y - d[1] * w / 2), (x + d[0] * w / 2, y + d[1] * w / 2), lo, min(hi, p["h"]),
                    (a + b) / 2, n, min(0.1, p["t"]), 0.15)
        elif kind == "door":
            h = e[0]
            k.line(h, *[(h[0] + w * (d[0] * math.cos(q) + n[0] * math.sin(q)), h[1] + w * (d[1] * math.cos(q) + n[1] * math.sin(q)))
                        for q in (0, .4, .8, 1.2, math.pi / 2)], h)
    k.s.info = {"length": round(line_len(g["path"], g["closed"]), 3), "openings": len(op)}


def _blades(k, a, b, z0, z1, off, n, depth, pitch):
    a, b = [(q[0] + n[0] * off, q[1] + n[1] * off) for q in (a, b)]
    d, t = depth / 2, 0.004
    sec = [(-d, -d - t), (d, d - t), (d, d + t), (-d, -d + t)]
    m = max(1, int((z1 - z0) / pitch))
    for i in range(m):
        z = z0 + (z1 - z0) * (i + 0.5) / m
        k.bar((*a, z), (*b, z), sec, "panel", "porous")


def louver(k, p, g):
    """Louver bank: a frame with sloping blades."""
    P, H = [tuple(q[:2]) for q in g["path"]], p["h"]
    for a, b in zip(P, P[1:]):
        d = SH._unit((b[0] - a[0], b[1] - a[1], 0))
        for z in (0.05, H - 0.05):
            k.member((*a, z), (*b, z), p["t"], 0.1)
        _blades(k, a, b, 0.1, H - 0.1, 0, (-d[1], d[0]), p["t"], p["pitch"])
    for x, y in posts_of(P, False, 2.0):
        k.box(x - p["t"] / 2, y - p["t"] / 2, 0, x + p["t"] / 2, y + p["t"] / 2, H, "frame")
    k.outline(SH.run_outline([(*q, 0) for q in P], p["t"]))


def fence(k, p, g):
    P = [tuple(q[:2]) for q in g["path"]]
    r = p["post"] / 2
    for x, y in posts_of(P, g["closed"], p["sp"]):
        k.tube((x, y, 0), (x, y, p["h"]), r, "frame")
        k.ring(x, y, max(r, .06), 8)
    Q = P + P[:1] if g["closed"] else P
    for a, b in zip(Q, Q[1:]):
        k.tube((*a, p["h"] - r), (*b, p["h"] - r), r * .7, "frame")
    k.wall(P, g["closed"], .004, -.004, .05, p["h"] - 2 * r, (), "panel")
    k.line(*Q)
    k.outline(*_band(Q, g["closed"], max(p["post"], .1)))


def _band(Q, closed, w):
    if closed:
        R = GO.ccw(SG.simplify(Q))
        o, i = GO.offset_region(R, [], w / 2), GO.offset_region(R, [], -w / 2)
        if len(o) == 1 and len(i) == 1:
            return [o[0][0], i[0][0]]
    return [SH.run_outline([(*q, 0) for q in Q], w)]


def handrail(k, p, g):
    P = [tuple(q[:2]) for q in g["path"]]
    Q = P + P[:1] if g["closed"] else P
    for x, y in posts_of(P, g["closed"], p["sp"]):
        k.tube((x, y, 0), (x, y, p["h"]), .021, "frame")
    for z in (p["h"], p["h"] / 2):
        for a, b in zip(Q, Q[1:]):
            k.tube((*a, z), (*b, z), .021, "frame")
    k.line(*Q)
    k.outline(*_band(Q, g["closed"], .1))


def grating(k, p, g):
    """Grating deck: beams and posts are steel you cannot look through, the grating itself is open."""
    P, t, b = GO.ccw([tuple(q[:2]) for q in SG.simplify(g["pts"])]), p["t"], p["beam"]
    holes = [[tuple(q[:2]) for q in h] for h in g.get("holes") or []]
    k.outline(P, *holes)
    k.prism([P, *holes], -t, 0, "panel")
    w = min(.15, b)
    k.wall(P, True, w, 0, -t - b, -t, (), "frame")
    x0, y0, x1, y1 = SG.bbox(P)
    ax = 0 if x1 - x0 <= y1 - y0 else 1                         # joists span the short way
    lo, hi = (y0, y1) if ax == 0 else (x0, x1)
    m = max(1, round((hi - lo) / p["sp"]))
    for i in range(1, m):
        v = lo + (hi - lo) * i / m
        for a, c in _inside_spans(P, holes, ax, v):
            u = ((a, v, -t - b / 2), (c, v, -t - b / 2)) if ax == 0 else ((v, a, -t - b / 2), (v, c, -t - b / 2))
            k.member(*u, w * .7, b)
            k.line(*u)
    if p["z_grade"] > t + b:
        for x, y in posts_of(P, True, p["post_sp"]):
            q = _toward(P, (x, y), w)
            k.box(q[0] - .075, q[1] - .075, -p["z_grade"], q[0] + .075, q[1] + .075, -t - b, "frame")


def _toward(P, q, d):
    """q moved d from the edge into the outline."""
    for a in range(24):
        c = (q[0] + d * math.cos(TAU * a / 24), q[1] + d * math.sin(TAU * a / 24))
        if SG.pip(*c, P) and GO.nearest(P, True, *c)[0] > d * .65:
            return c
    return q


def _inside_spans(P, holes, ax, v):
    """Parts of the line y = v (ax 0) or x = v (ax 1) that lie inside the outline."""
    ts = []
    for r in [P, *holes]:
        for a, b in zip(r, r[1:] + r[:1]):
            p, q = (a[1], b[1]) if ax == 0 else (a[0], b[0])
            if (p > v) != (q > v):
                u0, u1 = (a[0], b[0]) if ax == 0 else (a[1], b[1])
                ts.append(u0 + (u1 - u0) * (v - p) / (q - p))
    ts.sort()
    return [(a, b) for a, b in zip(ts[::2], ts[1::2]) if b - a > .05]


def roof_flat(k, p, g):
    k.prism([rect(-p["L"] / 2, -p["W"] / 2, p["L"] / 2, p["W"] / 2)], 0, p["t"])


def _roof_lines(k, L, W, ridge=True):
    k.outline(rect(-L / 2, -W / 2, L / 2, W / 2))
    if ridge:
        k.line((-L / 2, 0), (L / 2, 0))


def roof_gable(k, p, g):
    L, W, r, t = p["L"], p["W"], p["rise"], p["t"]
    w = W / 2
    k.end([(-w, 0), (0, r), (w, 0), (w, t), (0, r + t), (-w, t)], -L / 2, L / 2)
    if yes(p.get("ends")):
        e, i = min(.2, L / 4), min(p.get("in") or 0, w / 2)       # gable walls close the triangle under the roof
        z = r * i / w
        for s in (-1, 1):
            x = s * (L / 2 - i)
            k.end([(-w + i, 0), (w - i, 0), (w - i, z), (0, r), (-w + i, z)] if z > 1e-6 else [(-w, 0), (w, 0), (0, r)],
                  x, x - s * e)
    _roof_lines(k, L, W)


def roof_lean(k, p, g):
    L, W, r, t = p["L"], p["W"], p["rise"], p["t"]
    k.prism([rect(-L / 2, -W / 2, L / 2, W / 2)], lambda x, y: r * (y / W + .5), lambda x, y: r * (y / W + .5) + t)
    _roof_lines(k, L, W, False)
    k.line((0, -W * .3), (0, W * .3), (-W * .06, W * .2))


def roof_vault(k, p, g):
    L, w, r, t, n = p["L"], p["W"] / 2, p["rise"], p["t"], max(6, k.tess // 2)
    need(r <= w, "The rise of a vault cannot be more than half its width.")
    R = (w * w + r * r) / (2 * r)
    a = math.asin(min(1.0, w / R))
    a = math.pi - a if r > R else a
    q = [-a + 2 * a * i / n for i in range(n + 1)]
    inn = [(R * math.sin(v), R * math.cos(v) - R + r) for v in q]
    out = [((R + t) * math.sin(v), (R + t) * math.cos(v) - R + r) for v in q]
    for i in range(n):
        k.end([inn[i], inn[i + 1], out[i + 1], out[i]][::-1], -L / 2, L / 2)
    _roof_lines(k, L, 2 * out[-1][0])


def canopy(k, p, g):
    """Sunshade on posts: solid sheet or louvered slats."""
    L, W, H, t = p["L"], p["W"], p["H"], p["t"]
    if p["cover"] == "louvered":
        m = max(2, round(W / .3))
        for i in range(m):
            y = -W / 2 + W * (i + .5) / m
            k.bar((-L / 2, y, H + t / 2), (L / 2, y, H + t / 2), [(-.1, -t / 2), (.1, t / 2 - .01), (.1, t / 2), (-.1, -t / 2 + .01)],
                  "panel", "porous")
    else:
        k.box(-L / 2, -W / 2, H, L / 2, W / 2, H + t)
    _posts(k, L, W, H, p["posts"], .15)
    _roof_lines(k, L, W, False)


def _posts(k, L, W, H, n, w, beams=True):
    n = max(4, int(n))
    m = max(2, math.ceil(n / 2))
    for i in range(m):
        x = -L / 2 + w / 2 + (L - w) * i / (m - 1)
        for s in (-1, 1):
            y = s * (W / 2 - w / 2)
            k.box(x - w / 2, y - w / 2, 0, x + w / 2, y + w / 2, H, "frame")
            k.line(*rect(x - w / 2, y - w / 2, x + w / 2, y + w / 2), (x - w / 2, y - w / 2))
        if beams:
            k.box(x - w / 2, -W / 2 + w, H - .2, x + w / 2, W / 2 - w, H, "frame")


def ramp(k, p, g):
    L, W, r = p["L"], p["W"], p["rise"]
    k.side([(-L / 2, 0), (L / 2, 0), (L / 2, r)], -W / 2, W / 2)
    _roof_lines(k, L, W, False)
    k.line((-L * .4, 0), (L * .4, 0), (L * .3, W * .15))
    k.s.info = {"slope %": round(100 * r / L, 1)}


def berm(k, p, g):
    L, W, h, s = p["L"], p["W"], p["h"], p["slope"]
    a, b = L / 2 - h * s, W / 2 - h * s
    need(a > .01 and b > .01, "The sides meet before the top: lower the height or the side slope.")
    k.loft([(*q, 0) for q in rect(-L / 2, -W / 2, L / 2, W / 2)], [(*q, h) for q in rect(-a, -b, a, b)])
    k.outline(rect(-L / 2, -W / 2, L / 2, W / 2))
    k.line(*rect(-a, -b, a, b), (-a, -b))
    for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        k.line((u * L / 2, v * W / 2), (u * a, v * b))


def trench(k, p, g):
    """Concrete channel below the ground: floor + two walls, an optional sump at its end and an open cover."""
    P, w, d, t = g["path"], p["w"], p["d"], p["t"]
    k.wall(P, g["closed"], w / 2 + t, w / 2, -d - t, 0)
    k.wall(P, g["closed"], -w / 2, -w / 2 - t, -d - t, 0)
    k.wall(P, g["closed"], w / 2, -w / 2, -d - t, -d)
    k.outline(*k_outline(P, g["closed"], w / 2 + t))
    k.line(*(P + P[:1] if g["closed"] else P))
    if p["cover"] == "grating":
        k.wall(P, g["closed"], w / 2, -w / 2, -.03, 0, (), "panel", "porous")
    if p["sump"] > 0 and not g["closed"]:
        (x, y), u = along(P, False, 1e9)
        q, sd = p["sump"] / 2, d + p["sump_d"]
        c = (x + u[0] * (q + t), y + u[1] * (q + t))
        R = lambda e: [(c[0] + u[0] * i * e - u[1] * j * e, c[1] + u[1] * i * e + u[0] * j * e)  # noqa: E731
                       for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        k.prism([R(q + t), R(q)], -sd, -d - t if d + t < sd else -sd / 2)
        k.prism([R(q + t)], -sd - t, -sd)
        k.line(*R(q), R(q)[0])
    L = line_len(P, g["closed"])
    k.s.info = {"length": round(L, 2), "fall": round(L * p["slope"] / 100, 3)}


def k_outline(P, closed, d):
    from .solids import Kit
    return Kit().wall(P, closed, d, -d, 0, 1)


def stair(k, p, g):
    L, W, H = p["L"], p["W"], p["H"]
    n = max(2, round(H / p["riser"]))
    run, rise = L / n, H / n
    if p["type"] == "concrete":
        q = [(-L / 2, 0)]
        for i in range(n):
            q += [(-L / 2 + i * run, (i + 1) * rise), (-L / 2 + (i + 1) * run, (i + 1) * rise)]
        k.side((q + [(L / 2, 0)])[::-1], -W / 2, W / 2, occ="solid")
    else:
        for s in (-1, 1):
            y = s * (W / 2 - .03)
            k.member((-L / 2, y, .1), (L / 2, y, H - .1), .06, .2)
        for i in range(n):
            k.box(-L / 2 + i * run, -W / 2 + .06, (i + 1) * rise - .04, -L / 2 + (i + 1) * run, W / 2 - .06, (i + 1) * rise, "panel")
    k.outline(rect(-L / 2, -W / 2, L / 2, W / 2))
    for i in range(1, n):
        k.line((-L / 2 + i * run, -W / 2), (-L / 2 + i * run, W / 2))
    k.line((-L * .4, 0), (L * .4, 0), (L * .33, W * .12))
    k.s.info = {"steps": n, "riser": round(rise, 3), "going": round(run, 3)}


def ladder(k, p, g):
    H, W = p["H"], p["W"]
    for s in (-1, 1):
        k.box(-.03, s * W / 2 - .01, 0, .03, s * W / 2 + .01, H + 1.1, "frame")
    for i in range(1, int(H / .3) + 1):
        k.tube((0, -W / 2, i * .3), (0, W / 2, i * .3), .01, "frame")
    if yes(p["cage"]):
        for i in range(max(0, int((H + 1.1 - 2.2) / .9)) + 1):
            z = 2.2 + i * .9
            if z > H + 1.1:
                break
            q = [(.35 * math.sin(a), -.35 * math.cos(a)) for a in (math.pi * j / 6 for j in range(7))]
            k.pipe([(0.03, -W / 2, z)] + [(x + .35, y, z) for x, y in q] + [(.03, W / 2, z)], .012, role="frame")
    k.outline(rect(-.05, -W / 2, .7 if yes(p["cage"]) else .05, W / 2))
    k.line((0, -W / 2), (0, W / 2))


def truss(k, p, g):
    """Open plane truss / bracing: only its members, never a solid sheet."""
    L, H, w, n = p["L"], p["H"], p["w"], max(1, int(p["n"]))
    k.member((-L / 2, 0, w / 2), (L / 2, 0, w / 2), w, w)
    k.member((-L / 2, 0, H - w / 2), (L / 2, 0, H - w / 2), w, w)
    for i in range(n + 1):
        x = -L / 2 + w / 2 + (L - w) * i / n
        k.box(x - w / 2, -w / 2, w, x + w / 2, w / 2, H - w, "frame")
        if i < n:
            x2 = -L / 2 + w / 2 + (L - w) * (i + 1) / n
            z = (w, H - w) if i % 2 == 0 or p["type"] == "x" else (H - w, w)
            k.member((x, 0, z[0]), (x2, 0, z[1]), w * .7, w * .7)
            if p["type"] == "x":
                k.member((x, 0, H - w), (x2, 0, w), w * .7, w * .7)
    k.outline(rect(-L / 2, -w / 2, L / 2, w / 2))
    k.line((-L / 2, 0), (L / 2, 0))


def poly_slope(k, p, g):
    """Any outline with a sloping top (and bottom): e.g. a sloped slab or hopper cover."""
    P = GO.ccw([tuple(q[:2]) for q in SG.simplify(g["pts"])])
    Hs = [[tuple(q[:2]) for q in h] for h in g.get("holes") or []]
    a = math.radians(p["dir"])
    u = (math.cos(a), math.sin(a))
    lo = min(q[0] * u[0] + q[1] * u[1] for q in P)
    f = lambda x, y: (x * u[0] + y * u[1] - lo) * p["slope"] / 100  # noqa: E731
    both = yes(p["both"])
    need(p["h"] > 1e-4, "The height must be above 0.")
    k.prism([P, *Hs], f if both else 0, (lambda x, y: p["h"] + f(x, y)))
    k.outline(P, *Hs)
    c = SG.bbox(P)
    m, s = ((c[0] + c[2]) / 2, (c[1] + c[3]) / 2), min(c[2] - c[0], c[3] - c[1]) * .3
    k.line((m[0] - u[0] * s, m[1] - u[1] * s), (m[0] + u[0] * s, m[1] + u[1] * s),
           (m[0] + u[0] * s * .5 - u[1] * s * .3, m[1] + u[1] * s * .5 + u[0] * s * .3))


# ============================================================================ vessels
def _heads(style, R, z0, z1, top=None):
    a, b = head_profile(style, R), head_profile(top or style, R)
    return [(r, z0 - z) for r, z in a[::-1]] + [(r, z1 + z) for r, z in b]


def _legs(k, n, r, z1, d):
    for x, y in legs_at(n, r):
        k.tube((x, y, 0), (x, y, z1), d / 2, "frame")
        k.ring(x, y, d / 2, 12)


def tank(k, p, g):
    """Vertical storage tank."""
    R, H, c, rh = p["D"] / 2, p["H"], p["clr"], p["rh"]
    roof = p["roof"]
    shell = [(R, c), (R, c + H)]
    if roof == "cone":
        prof = [(0, c), *shell, (0, c + H + rh)]
    elif roof == "dome":
        m = max(3, k.tess // 4)
        q = min(rh, R)
        Rc = (R * R + q * q) / (2 * q)
        a = math.asin(min(1.0, R / Rc))
        prof = [(0, c), *shell] + [(Rc * math.sin(a * (1 - i / m)), c + H + q - Rc + Rc * math.cos(a * (1 - i / m)))
                                   for i in range(1, m)] + [(0, c + H + q)]
    elif roof == "floating":
        z = max(c + .2, c + H - max(rh, .1))                     # roof floats below the rim
        prof = [(0, c), *shell, (R - .02, c + H), (R - .02, z), (0, z)]
        k.ring(0, 0, R * .85)
    else:
        prof = [(0, c), *shell, (0, c + H)]
    k.revolve(prof)
    k.ring(0, 0, R, 48)
    k.line((-R * .15, 0), (R * .15, 0))
    k.line((0, -R * .15), (0, R * .15))
    if c > 0:
        if p["sup"] == "legs":
            _legs(k, p["nl"], R * .85, c + .02, p["dl"])
        else:
            k.tube((0, 0, 0), (0, 0, c), R * .98)
    k.leak(R + .15, 0, c + .4, "flange", "outlet nozzle")
    k.s.info = {"top": round(max(q[1] for q in prof), 3), "volume m3": round(math.pi * R * R * H, 1),
                "clear below": round(c if p["sup"] == "legs" else 0, 3)}


def vessel_v(k, p, g):
    """Vertical pressure vessel on legs, a skirt or lugs."""
    R, hd = p["D"] / 2, head_depth(p["head"], p["D"] / 2)
    zt = p["clr"] + hd
    k.revolve(_heads(p["head"], R, zt, zt + p["H"]))
    if p["sup"] == "legs":
        _legs(k, p["nl"], R - p["dl"] / 4, zt + .1, p["dl"])
    elif p["sup"] == "skirt":
        k.tube((0, 0, 0), (0, 0, zt), R * .98)
    k.ring(0, 0, R, 48)
    k.line((-R * .2, 0), (R * .2, 0))
    k.line((0, -R * .2), (0, R * .2))
    k.leak(R + .15, 0, zt + p["H"] * .2, "flange", "nozzle")
    k.s.info = {"top": round(zt + p["H"] + hd, 3), "tangent line": round(zt, 3),
                "clear below": round(p["clr"] if p["sup"] != "skirt" else 0, 3)}


def drum(k, p, g):
    """Horizontal vessel along x on saddles; the space under it stays open."""
    R, L, hd = p["D"] / 2, p["L"], head_depth(p["head"], p["D"] / 2)
    zc = p["clr"] + R
    k.revolve(_heads(p["head"], R, -L / 2, L / 2), (0, 0, zc), (1, 0, 0))
    n, b = int(p["ns"]), min(.3, L / 6)
    if p["clr"] > 0 and n > 0:
        for i in range(n):
            x = 0 if n == 1 else -L * .3 + L * .6 * i / (n - 1)
            k.box(x - b / 2, -R * .8, 0, x + b / 2, R * .8, zc - R * .5, "frame")
            k.line(*rect(x - b / 2, -R * .8, x + b / 2, R * .8), (x - b / 2, -R * .8))
    q = [(L / 2 + z, r) for r, z in head_profile(p["head"], R)]
    k.outline([(x, -y) for x, y in q] + [(x, y) for x, y in q[::-1]][1:] + [(-x, y) for x, y in q] + [(-x, -y) for x, y in q[::-1]][1:]
              if hd > 0 else rect(-L / 2, -R, L / 2, R))
    k.line((-L / 2 - hd, 0), (L / 2 + hd, 0))
    for s in (-1, 1):
        k.line((s * L / 2, -R), (s * L / 2, R))
    k.leak(L * .35, 0, zc + R + .15, "flange", "top nozzle")
    k.leak(0, 0, max(zc - R - .1, .05), "drain", "drain nozzle")
    k.s.info = {"centre line": round(zc, 3), "bottom": round(p["clr"], 3), "overall length": round(L + 2 * hd, 3)}


def sphere(k, p, g):
    R, c = p["D"] / 2, p["clr"]
    k.sphere((0, 0, c + R), R)
    if c > 0:
        for x, y in legs_at(p["nl"], R):
            k.tube((x, y, 0), (x, y, c + R), p["dl"] / 2, "frame")
            k.ring(x, y, p["dl"] / 2, 12)
    k.ring(0, 0, R, 48)
    k.ring(0, 0, R * .5)
    k.leak(0, 0, max(c - .15, .05), "flange", "bottom nozzle")
    k.s.info = {"centre": round(c + R, 3), "top": round(c + 2 * R, 3), "clear below": round(c, 3)}


def column(k, p, g):
    """Column / tower / reactor: concentric cylinders one above the other, platforms as open rings."""
    T, c = pairs(p["tiers"]), p["clr"]
    prof, z = [], c
    for i, (d, h) in enumerate(T):
        if i and p["cone"] > 0 and d != T[i - 1][0]:
            z += min(p["cone"], h / 2)
        prof += [(d / 2, z), (d / 2, z + h)]
        z += h
    top = head_profile("ellipsoidal", T[-1][0] / 2)
    k.revolve([(0, c)] + prof + [(r, z + q) for r, q in top[1:]])
    if c > 0:
        k.tube((0, 0, 0), (0, 0, c), T[0][0] / 2 * .98)
    for i in range(int(p["np"])):
        zp = c + (z - c) * (i + 1) / int(p["np"])
        r = max(d / 2 for (a, b, d) in _tier_spans(T, c, p["cone"]) if a - 1 <= zp <= b + 1)
        k.ring_plate(0, 0, r + .02, r + p["wp"], zp - .05, zp, "panel", "porous")
        k.ring_plate(0, 0, r + p["wp"], r + p["wp"] + .05, zp - .2, zp, "frame")
        k.ring(0, 0, r + p["wp"])
    for d in {d for d, _ in T}:
        k.ring(0, 0, d / 2, 48)
    k.leak(T[0][0] / 2 + .15, 0, c + min(1.0, T[0][1] / 2), "flange", "bottom nozzle")
    k.s.info = {"top": round(z + top[-1][1], 3), "tiers": len(T)}


def _tier_spans(T, z, cone):
    out = []
    for i, (d, h) in enumerate(T):
        if i and cone > 0 and d != T[i - 1][0]:
            z += min(cone, h / 2)
        out.append((z, z + h, d))
        z += h
    return out


def stack(k, p, g):
    k.revolve([(0, 0), (p["D"] / 2, 0), (p["D2"] / 2, p["H"]), (0, p["H"])])
    k.ring(0, 0, p["D"] / 2, 48)
    k.ring(0, 0, p["D2"] / 2)
    if p.get("tip"):
        k.revolve([(0, p["H"]), (p["tip"] / 2, p["H"]), (p["tip"] / 2, p["H"] + 2 * p["tip"]), (0, p["H"] + 2 * p["tip"])])
        k.line((-.3, 0), (0, .5), (.3, 0))
    if p.get("guy"):
        for a in range(3):
            q = TAU * a / 3
            r = p["H"] * .5
            k.tube((r * math.cos(q), r * math.sin(q), 0), (0, 0, p["H"] * .75), .015, "frame", "pass")


# ============================================================================ equipment
def block(k, p, g):
    """Cabinet, transformer, container ... : one box, optionally raised on supports."""
    L, W, H, c = p["L"], p["W"], p["H"], p.get("clr") or 0
    k.box(-L / 2, -W / 2, c, L / 2, W / 2, c + H)
    if c > 0:
        d = min(.15, L / 6, W / 6)
        for x in (-L / 2 + d / 2, L / 2 - d / 2):
            for y in (-W / 2 + d / 2, W / 2 - d / 2):
                k.box(x - d / 2, y - d / 2, 0, x + d / 2, y + d / 2, c, "frame")
    k.line((-L / 2, -W / 2), (L / 2, W / 2))
    k.line((-L / 2, W / 2), (L / 2, -W / 2))
    k.s.info = {"clear below": round(c, 3)}


def transformer(k, p, g):
    L, W, H = p["L"], p["W"], p["H"]
    b = W * .5
    k.box(-L / 2, -b / 2, .15, L / 2, b / 2, H * .8)
    for s in (-1, 1):
        k.box(-L * .4, s * b / 2, .4, L * .4, s * W / 2, H * .7)
    k.tube((-L * .35, 0, H * .92), (L * .35, 0, H * .92), H * .08)
    for x in (-L * .3, 0, L * .3):
        k.tube((x, b * .3, H * .8), (x, b * .3, H), .05)
    k.box(-L / 2, -b / 2, 0, L / 2, b / 2, .15)
    k.outline(rect(-L / 2, -W / 2, L / 2, W / 2))
    k.ring(-L * .1, 0, b * .3)
    k.ring(L * .1, 0, b * .3)


def skid(k, p, g):
    L, W, b = p["L"], p["W"], p["beam"]
    for y in (-W / 2 + b / 2, W / 2 - b / 2):
        k.box(-L / 2, y - b / 2, 0, L / 2, y + b / 2, b, "frame")
    n = max(2, round(L / 1.5) + 1)
    for i in range(n):
        x = -L / 2 + b / 2 + (L - b) * i / (n - 1)
        k.box(x - b / 2, -W / 2 + b, 0, x + b / 2, W / 2 - b, b, "frame")
    k.box(-L / 2, -W / 2, b, L / 2, W / 2, b + .01)
    if p["H"] > b:
        k.box(-L * .42, -W * .38, b + .01, L * .42, W * .38, p["H"])
    k.outline(rect(-L / 2, -W / 2, L / 2, W / 2))
    k.line(*rect(-L * .42, -W * .38, L * .42, W * .38), (-L * .42, -W * .38))


def exchanger(k, p, g):
    """Shell and tube exchanger: shell, channel with its flanges, saddles; open below."""
    R, L, z = p["D"] / 2, p["L"], p["clr"] + p["D"] / 2 * 1.2
    q = [(0, -L / 2), (R, -L / 2), (R, -L * .3)]
    q += [(R * 1.2, -L * .3), (R * 1.2, -L * .3 + .12), (R, -L * .3 + .12), (R, L / 2 - R * .5)]
    q += [(r, L / 2 - R * .5 + h) for r, h in head_profile("ellipsoidal", R)[1:]]
    k.revolve(q, (0, 0, z), (1, 0, 0))
    if p["clr"] > 0:
        for x in (-L * .15, L * .3):
            k.box(x - .12, -R * .8, 0, x + .12, R * .8, z - R * .5, "frame")
    k.outline(rect(-L / 2, -R, L / 2, R))
    k.line((-L * .3, -R * 1.2), (-L * .3, R * 1.2))
    k.line((-L / 2, 0), (-L * .1, R * .5), (0, -R * .5), (L * .1, R * .5), (L / 2, 0))
    k.leak(-L * .3 + .06, R * 1.2, z, "flange", "channel flange")
    k.s.info = {"centre line": round(z, 3)}


def finfan(k, p, g):
    L, W, z, h = p["L"], p["W"], p["elev"], p["h"]
    k.box(-L / 2, -W / 2, z, L / 2, W / 2, z + h)                 # tube bundle + header boxes
    n = max(1, int(p["nf"]))
    r = min(p["df"], L / n * .95, W * .95) / 2
    ph = min(.8, z * .3)
    m = max(12, k.tess)
    for i in range(n):
        x = -L / 2 + L * (i + .5) / n
        k.ring_plate(x, 0, r * .96, r, z - ph, z)                  # fan ring: open in the middle
        k.box(x - r * .96, -.08, z - ph * .6, x + r * .96, .08, z - ph * .5, "frame")
        k.tube((x, 0, z - ph * .5), (x, 0, z - ph * .2), .2)
        k.ring(x, 0, r, m)
        k.line((x - r * .7, -r * .7), (x + r * .7, r * .7))
        k.line((x - r * .7, r * .7), (x + r * .7, -r * .7))
    _posts(k, L, W, z, max(4, 2 * (math.ceil(L / 6) + 1)), .25, False)
    if yes(p["deck"]) and z - ph > 2.6:
        zd = z - ph - 2.2
        k.box(-L / 2, -W / 2, zd - .04, L / 2, W / 2, zd, "panel", "porous")
        for y in (-W / 2, W / 2):
            k.member((-L / 2, y, zd - .14), (L / 2, y, zd - .14), .12, .2)
    k.outline(rect(-L / 2, -W / 2, L / 2, W / 2))
    k.leak(-L / 2 - .1, 0, z + h / 2, "flange", "header nozzle")
    k.s.info = {"clear below": round(z - ph, 3)}


def rotating(k, p, g):
    """Pump, compressor, turbine, generator: base plate + driver + driven machine, seal between them."""
    L, W, H, kind = p["L"], p["W"], p["H"], g["type"]
    b = min(.25, H * .2)
    zs = b + (H - b) * .5                                            # shaft level
    r = min(W * .45, (H - b) * .45)
    k.outline(rect(-L / 2, -W / 2, L / 2, W / 2))
    k.line((-L / 2, 0), (L / 2, 0))
    if p["style"] == "block":
        k.box(-L / 2, -W / 2, 0, L / 2, W / 2, H)
    else:
        k.box(-L / 2, -W / 2, 0, L / 2, W / 2, b)
        if kind in ("motor", "generator", "turbine"):
            k.tube((-L * .42, 0, zs), (L * .42, 0, zs), r)
            k.box(-L * .35, -r * .8, b, L * .35, r * .8, zs - r * .4)
            k.box(-L * .1, -W * .45, zs, L * .1, -r * .8, zs + r)
            k.ring(0, 0, r * .6)
        else:
            k.tube((-L * .45, 0, zs), (-L * .05, 0, zs), r * .8)     # driver
            k.box(-L * .4, -r * .6, b, -L * .1, r * .6, zs - r * .3)
            k.tube((-L * .05, 0, zs), (L * .12, 0, zs), r * .25)     # coupling guard
            if kind == "pump":
                k.tube((L * .12, 0, zs), (L * .32, 0, zs), r)
                k.box(L * .14, -r * .5, b, L * .3, r * .5, zs - r * .5)
                k.tube((L * .22, 0, zs), (L * .22, 0, H), r * .35)   # discharge nozzle
                k.tube((L * .3, 0, zs), (L * .48, 0, zs), r * .4)    # suction nozzle
                k.leak(L * .22, 0, H, "flange", "discharge flange")
                k.leak(L * .48, 0, zs, "flange", "suction flange")
                k.ring(L * .22, 0, r)
            else:
                k.tube((L * .12, 0, zs), (L * .45, 0, zs), r)
                k.box(L * .15, -r * .8, b, L * .42, r * .8, zs - r * .4)
                for x in (L * .2, L * .37):
                    k.tube((x, 0, zs), (x, 0, H), r * .3)
                    k.leak(x, 0, H, "flange", "nozzle flange")
                k.line((L * .12, -r * .6), (L * .45, -r), (L * .45, r), (L * .12, r * .6), (L * .12, -r * .6))
        k.line(*rect(-L * .45, -r * .8, -L * .05, r * .8), (-L * .45, -r * .8))
    if kind in ("pump", "compressor", "turbine"):
        k.leak(L * .1 if kind != "turbine" else L * .42, 0, zs, "seal", "shaft seal / coupling")
    k.s.info = {"shaft level": round(zs, 3)}


def rack_bent(k, p, g):
    """Portal frame of a pipe rack: two columns and a cross beam per tier; open in between."""
    W, c, b, T = p["W"], p["c"], p["b"], levels(p["tiers"])
    top = T[-1] + max(0.0, p["over"])
    for s in (-1, 1):
        y = s * (W / 2 + c / 2)
        k.box(-c / 2, y - c / 2, 0, c / 2, y + c / 2, top, "frame")
        k.line(*rect(-c / 2, y - c / 2, c / 2, y + c / 2), (-c / 2, y - c / 2))
    for z in T:                                                      # the tier level is the top of its beam
        k.box(-c * .4, -W / 2, z - b, c * .4, W / 2, z, "frame")
    k.outline(rect(-c / 2, -W / 2 - c, c / 2, W / 2 + c))
    k.line((0, -W / 2), (0, W / 2))
    k.s.info = {"clear height": round(T[0] - b, 3), "tiers": len(T)}


def beams(k, p, g):
    """Longitudinal beams of a pipe rack."""
    L, W, T = p["L"], p["W"], levels(p["tiers"])
    for z in T:
        for s in (-1, 1):
            k.box(-L / 2, s * W / 2 - p["b"] * .3, z - p["b"], L / 2, s * W / 2 + p["b"] * .3, z, "frame")
    for s in (-1, 1):
        k.line((-L / 2, s * W / 2), (L / 2, s * W / 2))
    k.outline(rect(-L / 2, -W / 2 - p["b"] * .3, L / 2, W / 2 + p["b"] * .3))


# ============================================================================ piping
def _ro(p, key="dn"):
    """Outside radius: the drawn size when one was measured, else the standard one; plus the insulation."""
    own = p.get({"dn": "od1", "dn2": "od2"}.get(key, ""))
    if own:
        return own / 2 + (p.get("ins") or 0) / 1000
    return PD.od(p[key]) / 2 + (p.get("ins") or 0) / 1000


def bundle(k, p, g):
    r, n = _ro(p), max(1, int(p["n"]))
    pitch = max(p["pitch"], 2 * r)
    P = [tuple(q[:2]) for q in g["path"]]
    for i in range(n):
        d = (i - (n - 1) / 2) * pitch
        q = GO.offset_path(P, d) if abs(d) > 1e-9 else [P]
        need(len(q) == 1, "The bundle is too wide for its bends.")
        k.pipe([(*v, 0) for v in q[0]], r, 1.5 * 2 * r, "frame")
        k.line(*q[0])
    k.outline(SH.run_outline([(*q, 0) for q in P], (n - 1) * pitch + 2 * r))
    k.s.info = {"pipes": n, "width": round((n - 1) * pitch + 2 * r, 3)}


def _dir(k, p):
    k.turn({"left": "left", "right": "right", "down": "down"}.get(p.get("stem"), ""))
    if p.get("ax") == "v":
        k.turn("v")


def elbow(k, p, g):
    r, a = _ro(p), math.radians(p["ang"])
    R = {"long": PD.elbow_r(p["dn"]), "short": PD.elbow_r(p["dn"], "short"), "miter": PD.elbow_r(p["dn"])}.get(
        p["type"], p["R"])
    need(R > r, "The bend radius must be larger than the pipe radius.")
    t = R * math.tan(a / 2)
    m = 2 if p["type"] == "miter" else max(2, math.ceil(math.degrees(a) / (360 / k.tess)))
    if p["type"] == "miter":                                          # two cuts: chords outside the arc
        q = [(-t, 0.0)]
        h = R * math.tan(a / 2 / m)
        x, y, d = -t, 0.0, 0.0
        for i in range(m):
            x, y = x + h * math.cos(d), y + h * math.sin(d)
            q.append((x, y))
            d += a / m
            x, y = x + h * math.cos(d), y + h * math.sin(d)
        q.append((x, y))
    else:
        q = [(-t + R * math.sin(a * i / m), R - R * math.cos(a * i / m)) for i in range(m + 1)]
    k.pipe([(x, y, 0) for x, y in q], r)
    k.line(*q)
    k.turn({"up": "left", "down": "right"}.get(p["to"], ""))
    if p["to"] != "side":
        k.s.symbol = [[(-t, 0), (q[-1][0], 0)]]
        k.s.outline = []
    k.s.info = {"centre to end": round(t, 3), "radius": round(R, 3)}


def tee(k, p, g):
    r, rb, a = _ro(p), _ro(p, "dn2"), math.radians(p["ang"])
    C = PD.tee_c(p["dn"])
    B = max(C, r * 1.3) / max(math.sin(a), .3)
    k.tube((-C, 0, 0), (C, 0, 0), r)
    e = (B * math.cos(a), B * math.sin(a), 0.0)
    k.tube((0, 0, 0), e, rb)
    k.line((-C, 0), (C, 0))
    k.line((0, 0), e)
    k.turn({"up": "left", "down": "right"}.get(p["to"], ""))
    if p["to"] != "side":
        k.s.outline = []
    k.s.info = {"centre to end": round(C, 3)}


def reducer(k, p, g):
    r1, r2, L = _ro(p), _ro(p, "dn2"), p["Lr"] or PD.reducer_l(max(p["dn"], p["dn2"]))
    e, o = {"flat bottom": r2 - r1, "flat top": r1 - r2}.get(p["type"], 0.0), p["off"]
    n = k.n(max(r1, r2))
    ring = lambda x, r, y, z: [(x, y + r * math.cos(TAU * i / n), z + r * math.sin(TAU * i / n)) for i in range(n)]  # noqa: E731
    k.loft(ring(-L / 2, r1, 0, 0), ring(L / 2, r2, o, e))
    k.outline([(-L / 2, -r1), (L / 2, o - r2), (L / 2, o + r2), (-L / 2, r1)])
    k.line((-L / 2, 0), (L / 2, o))
    if p["ax"] == "v":
        k.turn("v")


def _neck(k, x, s, c, t, ro, r):
    """The flange of the pipe with its weld neck, from x in direction s, c long in all."""
    t = min(t, c)
    k.tube(*sorted(((x, 0, 0), (x + s * t, 0, 0))), ro)
    if c - t > .002:
        a, b = (x + s * t, min(r * 1.25, ro * .85)), (x + s * c, r)
        k.revolve([(0, a[0]), (a[1], a[0]), (b[1], b[0]), (0, b[0])] if s > 0 else [(0, b[0]), (b[1], b[0]), (a[1], a[0]), (0, a[0])], (0, 0, 0), (1, 0, 0))


def flange(k, p, g):
    ro, t, r = (p["ODf"] or PD.flange_od(p["dn"], p["cls"])) / 2, p["tk"] or PD.flange_t(p["dn"], p["cls"]), PD.od(p["dn"]) / 2
    r = min(r, ro * .9)
    if p["type"] == "blind":
        k.tube((-t, 0, 0), (0, 0, 0), ro)
        k.tube((0, 0, 0), (t, 0, 0), ro)
        k.tube((-t - r, 0, 0), (-t, 0, 0), r)
        k.line((t, -ro), (t, ro))
    elif p["type"] == "cap":
        k.revolve([(r, 0.0)] + [(a, b + r * .5) for a, b in head_profile("ellipsoidal", r)], (0, 0, 0), (1, 0, 0))
    else:
        k.tube((-t, 0, 0), (-.0015, 0, 0), ro)
        k.tube((.0015, 0, 0), (t, 0, 0), ro)
        k.tube((-.0015, 0, 0), (.0015, 0, 0), ro * .75)              # gasket
        for s in (-1, 1):
            c = p["c1"] if s < 0 else p["c2"]
            if c > .002:                                              # weld neck
                _neck(k, s * t, s, c, 0.0, ro, r)
            elif not p["tk"]:                                         # a drawn flange ends where it is drawn
                a, b = sorted((s * t, s * (t + r)))
                k.tube((a, 0, 0), (b, 0, 0), r)
            k.line((s * t / 2, -ro), (s * t / 2, ro))
    if p["type"] != "cap":
        k.leak(0, 0, 0, "flange", "flange joint")
    if p["ax"] == "v":
        k.turn("v")


def valve(k, p, g):
    """Valves: body with end flanges, bonnet and the operator of the type. Drawn along x, stem up."""
    kind, dn = g["type"][2:], p["dn"]
    r = PD.od(dn) / 2
    LT = p["Lv"] or (max(.05, r * .7) if kind == "butterfly" else PD.valve_l(dn)) + p["c1"] + p["c2"]
    c1, c2 = (0.0, 0.0) if kind == "psv" else (p["c1"], p["c2"])
    f = min(1.0, .7 * LT / (c1 + c2)) if c1 + c2 > 0 else 1.0           # the valve itself keeps at least 30 %
    c1, c2 = c1 * f, c2 * f
    L = LT - c1 - c2
    ro, t = (p["ODf"] or PD.flange_od(dn, p["cls"])) / 2, p["tk"] or PD.flange_t(dn, p["cls"])
    r = min(r, ro * .9)
    t = min(t, L / 4)
    welded = p["ends"] == "welded"
    h = max(L * .32, r * 1.5)
    if kind == "psv":                                                 # angle valve: inlet below, outlet to the side
        k.tube((0, 0, -L * .45), (0, 0, L * .35), r * 1.25)
        k.tube((0, 0, -L * .5), (0, 0, -L * .5 + t), ro)
        k.tube((0, 0, 0), (L * .5, 0, 0), r * 1.2)
        k.tube((L * .5 - t, 0, 0), (L * .5, 0, 0), ro)
        k.tube((0, 0, L * .35), (0, 0, L * 1.3), r)
        k.leak(0, 0, -L * .5, "flange", "inlet flange")
        k.leak(L * .5, 0, 0, "flange", "outlet flange")
        k.leak(0, 0, L * 1.3, "vent", "bonnet vent")
        k.line((0, 0), (-h * .6, -h), (h * .6, -h), (0, 0), (h, h * .6), (h, -h * .6), (0, 0))
        k.line(*[(((-1) ** i) * h * .25 if 0 < i < 6 else 0, i * h * .22) for i in range(7)])
        return
    if kind == "butterfly":
        k.tube((-L / 2, 0, 0), (L / 2, 0, 0), ro * .95)
        k.tube((0, 0, 0), (0, 0, ro * 1.7), max(.02, r * .15))
        k.box(-.1, -.12, ro * 1.6, .1, .12, ro * 1.6 + .2)
    else:
        if kind == "ball":
            k.sphere((0, 0, 0), min(L * .42, r * 1.55))
        elif kind in ("globe", "cv"):
            k.sphere((0, 0, 0), min(L * .4, r * 1.7))
        else:
            k.tube((-L * .3, 0, 0), (L * .3, 0, 0), r * 1.35)
        for s in (-1, 1):
            k.tube(*(((-L / 2, 0, 0), (-L * .2, 0, 0)) if s < 0 else ((L * .2, 0, 0), (L / 2, 0, 0))), r * 1.05)
            if not welded:
                a, b = sorted((s * L / 2, s * (L / 2 - t)))
                k.tube((a, 0, 0), (b, 0, 0), ro)
        z = r * 1.2
        if kind == "check":
            k.tube((0, 0, 0), (0, 0, r * 2), r * .9)
            k.tube((0, 0, r * 2 - t * .5), (0, 0, r * 2), r * 1.3)
        elif kind in ("gate", "globe", "ball"):
            zt = z + max(.15, (2.6 if kind == "gate" else 1.6 if kind == "globe" else .8) * r)
            k.tube((0, 0, 0), (0, 0, z + (zt - z) * .5), r * .7)
            k.tube((0, 0, z), (0, 0, zt), max(.015, r * .15))
            if kind == "ball":
                k.box(0, -.02, zt - .02, max(L * .5, .2), .02, zt, "frame")
            else:
                rw = max(.1, r * 1.3)
                k.ring_plate(0, 0, rw * .86, rw, zt - .025, zt, "frame")
                k.box(-rw * .86, -.012, zt - .02, rw * .86, .012, zt - .005, "frame")
        elif kind == "cv":
            zt = r * 3.6 + .1
            k.tube((0, 0, 0), (0, 0, zt), r * .45)
            k.revolve([(0, zt), (r * 2.2, zt + r * .4), (r * 2.2, zt + r * .7), (r, zt + r * 1.2), (0, zt + r * 1.2)])
        else:                                                         # esdv, sdv, bdv: spring-return actuator
            zt = r * 2.2 + .1
            ra = max(.1, r * 1.1)
            k.tube((0, 0, 0), (0, 0, zt), r * .6)
            k.box(-ra * .8, -ra * .8, zt, ra * .8, ra * .8, zt + ra * 2)
            k.tube((0, -max(L * .9, ra * 3), zt + ra), (0, max(L * .5, ra * 2), zt + ra), ra)
    if not welded:
        for s, nm in ((-1, "inlet"), (1, "outlet")):
            k.leak(s * L / 2, 0, 0, "flange", nm + " flange")
    if kind != "check":
        k.leak(0, 0, r * 2.2, "valve", "stem packing")
    # schematic (ISO / ISA bow-tie with the mark of its type)
    q = max(L / 2, h * .8)
    if kind == "butterfly":
        k.line((-q, -h), (-q, h))
        k.line((q, -h), (q, h))
        k.line((-q, -h), (q, h))
        k.ring(0, 0, h * .15, 12)
    else:
        k.line((-q, -h), (q, h), (q, -h), (-q, h), (-q, -h))
    if kind == "ball":
        k.ring(0, 0, h * .45)
    elif kind == "globe":
        for f in (.28, .18, .08):
            k.ring(0, 0, h * f, 12)
    elif kind == "check":
        k.line((-q, h * 1.35), (q, h * 1.35), (q * .7, h * 1.6))
    elif kind == "cv":
        k.line((0, 0), (0, h * 1.3))
        k.line(*[(h * .8 * math.cos(math.pi * i / 10), h * 1.3 + h * .6 * math.sin(math.pi * i / 10)) for i in range(11)],
               (h * .8, h * 1.3))
    elif kind in ("esdv", "sdv", "bdv"):
        k.line((0, 0), (0, h * 1.2))
        k.line((-h * .5, h * 1.2), (h * .5, h * 1.2), (h * .5, h * 2.2), (-h * .5, h * 2.2), (-h * .5, h * 1.2))
        if kind == "esdv":
            k.line((-h * .5, h * 1.2), (h * .5, h * 2.2))
            k.line((h * .5, h * 1.2), (-h * .5, h * 2.2))
        elif kind == "bdv":
            k.line((-h * .5, h * 1.7), (h * .5, h * 1.7))
    if c1 + c2 > 0:                                                   # the flanges of the pipe on both sides belong to it
        k.shift((c1 - c2) / 2)
        for s, c in ((-1, c1), (1, c2)):
            if c > .002:
                _neck(k, s * (LT / 2 - c), s, c, p["tk"] or t, ro, r)
                k.line((s * (LT / 2 - c), -ro), (s * (LT / 2 - c), ro))
    k.outline(rect(-LT / 2, -ro, LT / 2, ro))
    _dir(k, p)


def manifold(k, p, g):
    n, s = max(1, int(p["n"])), p["sp"]
    L = (n - 1) * s + 2 * max(.4, PD.od(p["dn"]))
    r, rb = _ro(p), _ro(p, "dn2")
    k.tube((-L / 2, 0, 0), (L / 2, 0, 0), r)
    k.line((-L / 2, 0), (L / 2, 0))
    f, t = PD.flange_od(p["dn2"]) / 2, PD.flange_t(p["dn2"])
    for i in range(n):
        x = (i - (n - 1) / 2) * s
        e = p["Lb"]
        k.tube((x, 0, 0), (x, e, 0), rb)
        k.tube((x, e - 2 * t, 0), (x, e, 0), f)
        k.line((x, 0), (x, e))
        k.leak(x, e, 0, "flange", f"branch {i + 1} flange")
    k.outline(rect(-L / 2, -r, L / 2, p["Lb"]))
    if p["ax"] == "up":
        k.turn("left")
        k.s.outline = []


def metering(k, p, g):
    """Metering skid: parallel meter runs with valves on a base frame."""
    L, W, n = p["L"], p["W"], max(1, int(p["n"]))
    r, z = PD.od(p["dn"]) / 2, p["zc"]
    f = PD.flange_od(p["dn"]) / 2
    skid(k, {"L": L, "W": W, "beam": .2, "H": 0}, g)
    k.s.symbol = []
    for i in range(n):
        y = (i - (n - 1) / 2) * W / n
        k.tube((-L * .42, y, z), (L * .42, y, z), r)
        k.sphere((0, y, z), r * 1.8)
        k.ring(0, y, r * 2.2, 16)
        k.line((-L * .42, y), (L * .42, y))
        for x in (-L * .25, L * .25):
            k.tube((x - .15, y, z), (x + .15, y, z), f)
            k.leak(x, y, z, "flange", f"run {i + 1} meter flange")
            k.box(x - .06, y - .06, .21, x + .06, y + .06, z - r, "frame")
    for x in (-L * .42, L * .42):
        k.tube((x, -W / 2 * .95, z), (x, W / 2 * .95, z), r * 1.3)
    k.outline(rect(-L / 2, -W / 2, L / 2, W / 2))


def pig(k, p, g):
    """Pig launcher / receiver: barrel with a quick-opening door, reducer to the line, saddles."""
    R, r, L, z = PD.od(p["dnb"]) / 2, PD.od(p["dn"]) / 2, p["L"], p["zc"]
    need(R > r, "The barrel must be larger than the line.")
    b, c = L * .6, L * .15
    q = [(0, -L / 2), (R * 1.25, -L / 2), (R * 1.25, -L / 2 + .15), (R, -L / 2 + .15), (R, -L / 2 + b),
         (r, -L / 2 + b + c), (r, L / 2), (0, L / 2)]
    k.revolve(q, (0, 0, z), (1, 0, 0))
    for x in (-L * .35, -L * .05):
        k.box(x - .1, -R * .8, 0, x + .1, R * .8, z - R * .5, "frame")
    k.outline([(-L / 2, -R), (-L / 2 + b, -R), (-L / 2 + b + c, -r), (L / 2, -r), (L / 2, r), (-L / 2 + b + c, r), (-L / 2 + b, R),
               (-L / 2, R)])
    k.line((-L / 2 + .15, -R * 1.25), (-L / 2 + .15, R * 1.25))
    k.leak(-L / 2, 0, z, "closure", "quick-opening closure")
    k.leak(L / 2, 0, z, "flange", "line flange")


def hose(k, p, g):
    k.box(-.3, -.15, 0, .3, .15, .1)
    k.box(-.05, -.05, .1, .05, .05, 1.0, "frame")
    k.tube((0, -.15, 1.1), (0, .15, 1.1), .3)
    k.ring(0, 0, .3)
    k.line((-.2, -.2), (.2, .2))
    k.leak(0, .2, .8, "other", "hose coupling")


def loading_arm(k, p, g):
    r, H, a = PD.od(p["dn"]) / 2, p["H"], p["reach"]
    k.box(-.3, -.3, 0, .3, .3, .05)
    k.tube((0, 0, .05), (0, 0, H), r * 1.3)
    k.tube((-a * .25, 0, H), (a * .55, 0, H + a * .25), r)
    k.tube((a * .55, 0, H + a * .25), (a, 0, max(.6, H * .4)), r)
    k.box(-a * .35, -.2, H - .2, -a * .25, .2, H + .2)
    k.line((0, 0), (a * .55, 0), (a, 0))
    k.ring(0, 0, r * 2.5)
    k.ring(a, 0, r * 2, 12)
    k.outline(rect(-a * .35, -.3, a + r, .3))
    k.leak(a, 0, max(.6, H * .4), "flange", "loading coupler")
    k.leak(0, 0, H, "seal", "swivel joint")


def vent(k, p, g):
    r = PD.od(p["dn"]) / 2
    if g["type"] == "vent":
        k.tube((0, 0, 0), (0, 0, p["H"]), r)
        k.revolve([(0, p["H"] + r), (r * 2.2, p["H"] + r), (0, p["H"] + r * 2.4)])
        k.leak(0, 0, p["H"], "vent", "vent outlet")
        k.line((-r * 3, -r * 3), (0, r * 4), (r * 3, -r * 3))
    else:
        k.tube((0, 0, 0), (0, 0, p["H"]), r)
        k.revolve([(0, p["H"]), (r, p["H"]), (r * 2.5, p["H"] + r * 2), (0, p["H"] + r * 2)])
        k.leak(0, 0, p["H"] + r * 2, "drain", "open drain")
        k.line((-r * 3, r * 3), (0, -r * 4), (r * 3, r * 3))
    k.ring(0, 0, r * 3)
