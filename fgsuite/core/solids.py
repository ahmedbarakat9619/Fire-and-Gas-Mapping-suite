"""Closed solids for the asset library: every part is one watertight shell with outward faces (counter-clockwise seen
from outside), plus - where it exists - the exact primitive behind it for the sight-line tests.

``Kit`` is the workbench a builder draws on, in the asset's own frame (origin = insertion point, x = its length, z = 0 at
the insertion level). ``place`` moves the finished asset to its position in the plan. Nothing here knows about sessions.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

from . import shapes as SH
from . import surface_graph as SG


@dataclass
class Part:
    faces: list                       # [(p, p, p) | (p, p, p, p), ...] outward
    prim: tuple = ("mesh",)           # ("box", lo, hi) | ("prism", rings, z0, z1) | ("tube", a, b, r) | ("sphere", c, r)
    role: str = "body"                # body | frame (posts, beams, rims) | panel (grating, mesh, slats)
    occ: str = ""                     # overrides the occlusion of the asset ("" = as the asset)


@dataclass
class Shape:
    """What an asset compiles to."""
    parts: list = field(default_factory=list)
    outline: list = field(default_factory=list)    # plan rings [outer, hole, ...]
    symbol: list = field(default_factory=list)     # 2D schematic: polylines [[(x, y), ...], ...]
    leaks: list = field(default_factory=list)      # [(x, y, z, category, name)] leak points in the asset
    info: dict = field(default_factory=dict)       # read-outs (centre-line level, bottom of pipe, length ...)

    def bounds(self):
        P = [p for q in self.parts for f in q.faces for p in f]
        if not P:
            return (0, 0, 0), (0, 0, 0)
        return tuple(min(p[i] for p in P) for i in range(3)), tuple(max(p[i] for p in P) for i in range(3))


# ============================================================================ check
def mesh_report(faces, tol=1e-6) -> dict:
    """{closed, volume, degenerate, open_edges}: every edge must be used once in each direction by its two faces."""
    key, ids, edges, vol, bad = {}, [], {}, 0.0, 0
    for f in faces:
        q = []
        for p in f:
            k = (round(p[0] / tol), round(p[1] / tol), round(p[2] / tol))
            i = key.get(k)
            if i is None:      # the same corner can round to the next cell: look around
                i = next((key[n] for n in ((k[0] + a, k[1] + b, k[2] + c) for a in (-1, 0, 1) for b in (-1, 0, 1)
                                           for c in (-1, 0, 1)) if n in key), len(ids))
                if i == len(ids):
                    ids.append(p)
                key[k] = i
            if not q or q[-1] != i:
                q.append(i)
        if len(q) > 1 and q[0] == q[-1]:
            q.pop()
        if len(q) < 3:
            bad += 1
            continue
        a = ids[q[0]]
        ar = [0.0, 0.0, 0.0]
        for j in range(1, len(q) - 1):
            b, c = ids[q[j]], ids[q[j + 1]]
            n = SH._cross(SH._sub(b, a), SH._sub(c, a))
            ar = [ar[t] + n[t] for t in range(3)]
            vol += SH._dot(a, SH._cross(b, c)) / 6
        if SH._norm(ar) < 1e-10:
            bad += 1
        for u, v in zip(q, q[1:] + q[:1]):
            edges[(u, v)] = edges.get((u, v), 0) + 1
    odd = sum(1 for (u, v), n in edges.items() if edges.get((v, u), 0) != n)
    return {"closed": odd == 0 and bool(faces), "volume": vol, "degenerate": bad, "open_edges": odd}


# ============================================================================ helpers
def circle(x, y, r, n=32, a0=0.0):
    return [(x + r * math.cos(a0 + 2 * math.pi * k / n), y + r * math.sin(a0 + 2 * math.pi * k / n)) for k in range(n)]


def rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def head_profile(style: str, R: float, steps: int = 6):
    """(r, height) from the tangent line (R, 0) to the pole (0, depth) of a vessel head."""
    if style == "flat":
        return [(R, 0.0), (0.0, 0.0)]
    if style in ("ellipsoidal", "hemispherical"):
        h = R if style == "hemispherical" else R / 2           # 2:1 semi-ellipsoidal
        out = [(R * math.cos(k * math.pi / 2 / steps), h * math.sin(k * math.pi / 2 / steps)) for k in range(steps)]
        return out + [(0.0, h)]
    if style == "torispherical":                               # crown radius = D, knuckle = 6 % of D
        C, k = 2 * R, 0.12 * R
        zc = -math.sqrt((C - k) ** 2 - (R - k) ** 2)           # centre of the crown below the tangent line
        phi = math.atan2(R - k, -zc)
        out = [(R - k + k * math.cos(e), k * math.sin(e)) for e in ((math.pi / 2 - phi) * j / 3 for j in range(4))]
        out += [(C * math.sin(p), zc + C * math.cos(p)) for p in (phi * (1 - j / steps) for j in range(1, steps))]
        return out + [(0.0, zc + C)]
    raise ValueError(f"unknown head '{style}'")


def head_depth(style, R):
    return head_profile(style, R)[-1][1]


# ============================================================================ the workbench
class Kit:
    def __init__(self, tess: int = 24):
        self.tess = max(8, int(tess))
        self.s = Shape()

    def n(self, r):
        """Facets of a circle: small tubes stay light."""
        t = self.tess
        return t if r >= 0.3 else max(8, min(16, t)) if r >= 0.06 else 8

    def add(self, faces, prim=("mesh",), role="body", occ=""):
        self.s.parts.append(Part(faces, prim, role, occ))

    # ------------------------------------------------------------ blocks
    def box(self, x0, y0, z0, x1, y1, z1, role="body", occ=""):
        x0, x1, y0, y1, z0, z1 = min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1), min(z0, z1), max(z0, z1)
        if min(x1 - x0, y1 - y0, z1 - z0) < 1e-6:
            return
        self.add(_extrude([rect(x0, y0, x1, y1)], z0, z1), ("box", (x0, y0, z0), (x1, y1, z1)), role, occ)

    def prism(self, rings, z0, z1, role="body", occ=""):
        """Any outline with holes, z0..z1. z0 / z1 may be functions (x, y) -> z that are planes (sloped roof)."""
        rings = [r for r in ([tuple(p[:2]) for p in SG.simplify(q)] for q in rings) if len(r) >= 3]
        if not rings:
            return
        flat = not callable(z0) and not callable(z1)
        self.add(_extrude(rings, z0, z1), ("prism", rings, z0, z1) if flat else ("mesh",), role, occ)

    def tube(self, a, b, r, role="body", occ=""):
        F = []
        SH.tube_faces([a, b], r, F, self.n(r))
        if F:
            self.add(F, ("tube", tuple(a), tuple(b), r), role, occ)

    def pipe(self, path, r, bend=0.0, role="body", occ=""):
        """Tube along a path, with elbows."""
        P = SH.fillet_path(path, bend, 90 / max(4, self.tess // 4)) if bend > 0 else SH.clean_path(path)
        if len(P) == 2:
            return self.tube(P[0], P[1], r, role, occ)
        F = []
        SH.tube_faces(P, r, F, self.n(r))
        if F:
            self.add(F, ("mesh",), role, occ)

    def sphere(self, c, r, role="body", occ=""):
        F = []
        SH.sphere_faces(c, r, F, max(6, self.tess // 2))
        self.add(F, ("sphere", tuple(c), r), role, occ)

    def member(self, a, b, w, h, role="frame", occ=""):
        """Straight steel member between two points: w wide (in plan), h deep."""
        d = SH._sub(b, a)
        L = SH._norm(d)
        if L < 1e-6:
            return
        if abs(d[0]) + abs(d[1]) < 1e-9:                       # post
            return self.box(a[0] - w / 2, a[1] - h / 2, a[2], b[0] + w / 2, b[1] + h / 2, b[2], role, occ)
        if abs(d[2]) < 1e-9 and min(abs(d[0]), abs(d[1])) < 1e-9:
            ex, ey = (0, w / 2) if abs(d[0]) > abs(d[1]) else (w / 2, 0)
            return self.box(min(a[0], b[0]) - ex, min(a[1], b[1]) - ey, a[2] - h / 2, max(a[0], b[0]) + ex,
                            max(a[1], b[1]) + ey, a[2] + h / 2, role, occ)
        k = SH._mul(d, 1 / L)
        u = SH._unit((-k[1], k[0], 0.0))
        v = SH._cross(k, u)
        q = [SH._add(SH._mul(u, s * w / 2), SH._mul(v, t * h / 2)) for s, t in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        self.add(_loft([SH._add(a, o) for o in q], [SH._add(b, o) for o in q]), ("mesh",), role, occ)

    def loft(self, A, B, role="body", occ=""):
        """Closed skin between two rings with the same number of points (counter-clockwise seen from B's side)."""
        self.add(_loft(A, B), ("mesh",), role, occ)

    def revolve(self, prof, o=(0, 0, 0), axis=(0, 0, 1), role="body", occ=""):
        """Body of revolution: profile [(r, z)] from the lower pole over the outside to the upper one. Ends that do not
        reach the axis are closed with a disc."""
        P = [p for i, p in enumerate(prof) if i == 0 or math.dist(p, prof[i - 1]) > 1e-9]
        P = ([(0.0, P[0][1])] if P[0][0] > 1e-9 else []) + P + ([(0.0, P[-1][1])] if P[-1][0] > 1e-9 else [])
        R = max(p[0] for p in P)
        if len(P) == 4 and P[1][0] == P[2][0]:                 # a plain cylinder: keep it exact
            k = SH._unit(axis)
            return self.tube(SH._add(o, SH._mul(k, P[0][1])), SH._add(o, SH._mul(k, P[3][1])), R, role, occ)
        n, w = self.n(R), SH._unit(axis)
        u = SH._unit(SH._cross((0, 0, 1) if abs(w[2]) < 0.9 else (0, 1, 0), w))
        v = SH._cross(w, u)
        cs = [(math.cos(2 * math.pi * k / n), math.sin(2 * math.pi * k / n)) for k in range(n)]

        def ring(r, z):
            c = SH._add(o, SH._mul(w, z))
            return [c] if r < 1e-9 else [SH._add(c, SH._add(SH._mul(u, r * a), SH._mul(v, r * b))) for a, b in cs]
        F, A = [], ring(*P[0])
        for q in P[1:]:
            B = ring(*q)
            for k in range(n):
                j = (k + 1) % n
                if len(A) == 1 and len(B) > 1:
                    F.append((A[0], B[j], B[k]))
                elif len(B) == 1 and len(A) > 1:
                    F.append((A[k], A[j], B[0]))
                elif len(A) > 1:
                    F.append((A[k], A[j], B[j], B[k]))
            A = B
        self.add(F, ("mesh",), role, occ)

    def wall(self, path, closed, left, right, z0, z1, openings=(), role="body", occ=""):
        """Wall along a line with doors / windows, as ONE closed shell. left / right: distance of the two faces from
        the line (left positive); openings: [(s_centre, width, sill, head)] along the line, heights above z0.
        Returns the plan rings."""
        P = [tuple(p[:2]) for p in SH.clean_path([(p[0], p[1], 0) for p in path])]
        if closed and len(P) > 2 and math.dist(P[0], P[-1]) < 1e-6:
            P.pop()
        n = len(P)
        if n < 2 or closed and n < 3:
            raise ValueError("The wall has no length.")
        if left - right < 1e-4 or z1 - z0 < 1e-4:
            raise ValueError("Thickness and height of the wall must be above 0.")
        segs = [(P[i], P[(i + 1) % n]) for i in range(n if closed else n - 1)]
        D = [SH._unit((b[0] - a[0], b[1] - a[1], 0)) for a, b in segs]
        Ls = [math.dist(a, b) for a, b in segs]

        def corner(i):
            """Offset points at vertex i (mitred)."""
            before = D[i - 1] if i > 0 or closed else None
            after = D[i % len(D)] if i < len(D) or closed else None
            a, b = before or after, after or before
            m = (-(a[1] + b[1]), a[0] + b[0])
            q = 1 + a[0] * b[0] + a[1] * b[1]
            if q < 0.03:
                raise ValueError("The wall turns back on itself.")
            return [(P[i % n][0] + m[0] / q * d, P[i % n][1] + m[1] / q * d) for d in (left, right)]
        C = [corner(i) for i in range(n if closed else n)]
        St, cells, s0 = [], [], 0.0                            # stations: (left point, right point); cells between them
        cuts = []
        for c, w, lo, hi in sorted(openings or ()):
            if w <= 0 or hi <= lo:
                raise ValueError("Width and height of an opening must be above 0.")
            cuts.append((c - w / 2, c + w / 2, z0 + max(lo, 0.0), min(z0 + hi, z1)))
        for (a0, a1, *_), (b0, *_) in zip(cuts, cuts[1:]):
            if b0 < a1 - 1e-6:
                raise ValueError("Two openings overlap.")
        total, done = sum(Ls), 0
        zs = sorted({z0, z1, *(z for c in cuts for z in c[2:] if z0 < z < z1)})
        zs = [z for i, z in enumerate(zs) if i == 0 or z - zs[i - 1] > 1e-6]
        for i, ((a, b), d, L) in enumerate(zip(segs, D, Ls)):
            nx, ny = -d[1], d[0]
            c0, c1 = C[i], C[(i + 1) % n]
            along = lambda p: (p[0] - a[0]) * d[0] + (p[1] - a[1]) * d[1]  # noqa: E731, B023
            free = (max(along(q) for q in c0), min(along(q) for q in c1))
            if free[1] - free[0] < 1e-6:
                raise ValueError("The wall is too thick for its bends.")
            if not St or closed and i == 0:
                St.append(c0)
            for u0, u1, lo, hi in cuts:
                m = (u0 + u1) / 2 - s0
                if not 0 <= m < L and not (i == len(segs) - 1 and abs(m - L) < 1e-9):
                    continue
                e0, e1 = u0 - s0, u1 - s0
                if e0 < free[0] + 1e-4 or e1 > free[1] - 1e-4:
                    raise ValueError(f"The opening at {(u0 + u1) / 2:.2f} m does not fit between the corners of the wall.")
                for e in (e0, e1):
                    St.append([(a[0] + d[0] * e + nx * t, a[1] + d[1] * e + ny * t) for t in (left, right)])
                cells += [None, (lo, hi)]
                done += 1
            cells.append(None)
            St.append(c1)
            s0 += L
        if done < len(cuts):
            raise ValueError(f"An opening lies outside the wall ({total:.2f} m long).")
        if closed:
            St.pop()
        m, nz = len(cells), len(zs) - 1

        def full(i, j):
            if closed:
                i %= m
            if not (0 <= i < m and 0 <= j < nz):
                return False
            c = cells[i]
            return c is None or not (c[0] - 1e-7 <= zs[j] and zs[j + 1] <= c[1] + 1e-7)
        F = []
        for i in range(m):
            A, B = St[i], St[(i + 1) % len(St)]
            for j in range(nz):
                if not full(i, j):
                    continue
                lo, hi = zs[j], zs[j + 1]
                al0, ar0, bl0, br0 = (*A[0], lo), (*A[1], lo), (*B[0], lo), (*B[1], lo)
                al1, ar1, bl1, br1 = (*A[0], hi), (*A[1], hi), (*B[0], hi), (*B[1], hi)
                F += [(ar0, br0, br1, ar1), (bl0, al0, al1, bl1)]
                if not full(i, j - 1):
                    F.append((ar0, al0, bl0, br0))
                if not full(i, j + 1):
                    F.append((ar1, br1, bl1, al1))
                if not full(i - 1, j):
                    F.append((ar0, ar1, al1, al0))
                if not full(i + 1, j):
                    F.append((br0, bl0, bl1, br1))
        lring, rring = [c[0] for c in C], [c[1] for c in C]
        if closed:
            ro = [lring, rring] if abs(SG.area(lring)) > abs(SG.area(rring)) else [rring, lring]
            if SG.self_crossing(ro[0]) or SG.self_crossing(ro[1]):
                raise ValueError("The wall is too thick for its bends.")
        else:
            ro = [lring + rring[::-1]]
        prim = ("mesh",) if cuts else ("prism", ro, z0, z1)
        self.add(F, prim, role, occ)
        return ro

    def bar(self, a, b, section, role="body", occ=""):
        """Straight bar a -> b with any convex section [(to the left, up), ...] counter-clockwise."""
        k = SH._unit(SH._sub(b, a))
        u = SH._unit((-k[1], k[0], 0.0)) if abs(k[2]) < 0.999 else (0.0, 1.0, 0.0)
        v = SH._cross(k, u)
        q = [SH._add(SH._mul(u, s), SH._mul(v, t)) for s, t in section]
        self.add(_loft([SH._add(a, o) for o in q], [SH._add(b, o) for o in q]), ("mesh",), role, occ)

    def side(self, poly, y0, y1, role="body", occ=""):
        """Outline drawn in elevation [(x, z)], extruded across from y0 to y1."""
        F = _extrude([[tuple(p) for p in SG.simplify(poly)]], -max(y0, y1), -min(y0, y1))
        self.add([tuple((p[0], -p[2], p[1]) for p in f) for f in F], ("mesh",), role, occ)

    def end(self, poly, x0, x1, role="body", occ=""):
        """Outline drawn as a cross-section [(y, z)], extruded along x."""
        F = _extrude([[tuple(p) for p in SG.simplify(poly)]], min(x0, x1), max(x0, x1))
        self.add([tuple((p[2], p[0], p[1]) for p in f) for f in F], ("mesh",), role, occ)

    def ring_plate(self, x, y, r0, r1, z0, z1, role="body", occ=""):
        n = self.n(r1)
        self.prism([circle(x, y, r1, n), circle(x, y, r0, n)], z0, z1, role, occ)

    def turn(self, how):
        """Whole asset turned by quarter turns: 'v' = its x axis points up; roll of the stem 'left', 'right', 'down'."""
        f = {"v": lambda p: (-p[2], p[1], p[0]), "left": lambda p: (p[0], -p[2], p[1]),
             "right": lambda p: (p[0], p[2], -p[1]), "down": lambda p: (p[0], -p[1], -p[2])}.get(how)
        if f is None:
            return
        for q in self.s.parts:
            q.faces = [tuple(f(p) for p in g) for g in q.faces]
            t = q.prim
            if t[0] == "box":
                a, b = f(t[1]), f(t[2])
                q.prim = ("box", tuple(map(min, a, b)), tuple(map(max, a, b)))
            elif t[0] == "tube":
                q.prim = ("tube", f(t[1]), f(t[2]), t[3])
            elif t[0] == "sphere":
                q.prim = ("sphere", f(t[1]), t[2])
            elif t[0] == "prism":
                q.prim = ("mesh",)
        self.s.leaks = [(*f(q), q[3], q[4]) for q in self.s.leaks]
        if how == "v":
            self.s.outline = []

    def shift(self, dx):
        """What was drawn so far moved along the x axis."""
        def f(p):
            return (p[0] + dx, *p[1:])
        for q in self.s.parts:
            q.faces = [tuple(f(p) for p in g) for g in q.faces]
            t = q.prim
            n = {"box": 3, "tube": 3, "sphere": 2}.get(t[0], 0)
            q.prim = (t[0], *(f(v) for v in t[1:n]), *t[n:]) if n else ("mesh",) if t[0] == "prism" else t
        self.s.leaks = [f(q) for q in self.s.leaks]
        self.s.symbol = [[f(p) for p in q] for q in self.s.symbol]

    # ------------------------------------------------------------ 2D
    def line(self, *pts):
        self.s.symbol.append([tuple(p[:2]) for p in pts])

    def ring(self, x, y, r, n=32):
        c = circle(x, y, r, n)
        self.s.symbol.append(c + c[:1])

    def outline(self, *rings):
        self.s.outline = [[tuple(p[:2]) for p in r] for r in rings]

    def leak(self, x, y, z, cat, name):
        self.s.leaks.append((x, y, z, cat, name))

    def done(self) -> Shape:
        if not self.s.outline:
            self.s.outline = [SH._hull([p for q in self.s.parts for f in q.faces for p in f])]
        return self.s


def _extrude(rings, z0, z1):
    f0 = z0 if callable(z0) else lambda x, y: z0
    f1 = z1 if callable(z1) else lambda x, y: z1
    O = [tuple(p[:2]) for p in rings[0]]
    O = O if SG.area(O) > 0 else O[::-1]
    Hs = [[tuple(p[:2]) for p in h] for h in rings[1:]]
    Hs = [h if SG.area(h) < 0 else h[::-1] for h in Hs]
    F = []
    for r in [O, *Hs]:
        for a, b in zip(r, r[1:] + r[:1]):
            F.append(((*a, f0(*a)), (*b, f0(*b)), (*b, f1(*b)), (*a, f1(*a))))
    if len(O) == 4 and not Hs and _convex(O):
        F.append(tuple((*p, f1(*p)) for p in O))
        F.append(tuple((*p, f0(*p)) for p in O[::-1]))
        return F
    for t in SG.triangulate(O, Hs):
        F.append(tuple((p[0], p[1], f1(p[0], p[1])) for p in t))
        F.append(tuple((p[0], p[1], f0(p[0], p[1])) for p in t[::-1]))
    return F


def _convex(P):
    n = len(P)
    return all((P[(i + 1) % n][0] - P[i][0]) * (P[(i + 2) % n][1] - P[(i + 1) % n][1]) -
               (P[(i + 1) % n][1] - P[i][1]) * (P[(i + 2) % n][0] - P[(i + 1) % n][0]) > 0 for i in range(n))


def _loft(A, B):
    n = len(A)
    F = [(A[k], A[(k + 1) % n], B[(k + 1) % n], B[k]) for k in range(n)]
    ca = tuple(sum(p[i] for p in A) / n for i in range(3))
    cb = tuple(sum(p[i] for p in B) / n for i in range(3))
    if n == 4:
        return F + [tuple(A[::-1]), tuple(B)]
    return F + [(ca, A[(k + 1) % n], A[k]) for k in range(n)] + [(cb, B[k], B[(k + 1) % n]) for k in range(n)]


# ============================================================================ placing
def place(s: Shape, x, y, z, rot_deg=0.0, flip=False) -> Shape:
    """The asset at its insertion point: mirrored (flip: y -> -y), turned about its origin, moved."""
    q = rot_deg % 360.0
    c, k = {0.0: (1.0, 0.0), 90.0: (0.0, 1.0), 180.0: (-1.0, 0.0), 270.0: (0.0, -1.0)}.get(
        round(q, 9), (math.cos(math.radians(q)), math.sin(math.radians(q))))
    m = -1.0 if flip else 1.0

    def f2(p):
        return (x + p[0] * c - m * p[1] * k, y + p[0] * k + m * p[1] * c)

    def f3(p):
        return (*f2(p), z + p[2])
    square = abs(c * k) < 1e-12

    def prim(p):
        t = p[0]
        if t == "box":
            lo, hi = p[1], p[2]
            if square:
                a, b = f3(lo), f3(hi)
                return ("box", tuple(map(min, a, b)), tuple(map(max, a, b)))
            return ("prism", [[f2(v) for v in rect(lo[0], lo[1], hi[0], hi[1])]], z + lo[2], z + hi[2])
        if t == "prism":
            return ("prism", [[f2(v) for v in r] for r in p[1]], z + p[2], z + p[3])
        if t == "tube":
            return ("tube", f3(p[1]), f3(p[2]), p[3])
        if t == "sphere":
            return ("sphere", f3(p[1]), p[2])
        return p
    parts = [replace(q, faces=[tuple(f3(p) for p in (f[::-1] if flip else f)) for f in q.faces], prim=prim(q.prim))
             for q in s.parts]
    return Shape(parts, [[f2(p) for p in r] for r in s.outline], [[f2(p) for p in r] for r in s.symbol],
                 [(*f3(q), q[3], q[4]) for q in s.leaks], dict(s.info))


def stretch(s: Shape, kx, ky, tube=False, up=False) -> Shape:
    """The shape made longer (kx) and wider (ky) about its origin, to fit what is drawn. ``tube``: a pipe part grows
    round its axis, so ky counts for its height too; ``up`` = that axis is vertical."""
    f = (ky, ky, kx) if tube and up else (kx, ky, ky if tube else 1.0)
    f3 = lambda p: (p[0] * f[0], p[1] * f[1], p[2] * f[2])  # noqa: E731
    f2 = lambda p: (p[0] * f[0], p[1] * f[1])  # noqa: E731

    def prim(t):
        if t[0] == "box":
            return ("box", f3(t[1]), f3(t[2]))
        if t[0] == "prism":
            return ("prism", [[f2(v) for v in r] for r in t[1]], t[2] * f[2], t[3] * f[2])
        if t[0] == "tube":
            ax = [i for i in range(3) if abs(t[1][i] - t[2][i]) > 1e-9]
            o = [f[i] for i in range(3) if i not in ax]
            if len(ax) == 1 and abs(o[0] - o[1]) < 1e-9:
                return ("tube", f3(t[1]), f3(t[2]), t[3] * o[0])
        if t[0] == "sphere" and max(f) - min(f) < 1e-9:
            return ("sphere", f3(t[1]), t[2] * f[0])
        return ("mesh",)
    return Shape([replace(q, faces=[tuple(f3(p) for p in g) for g in q.faces], prim=prim(q.prim)) for q in s.parts],
                 [[f2(p) for p in r] for r in s.outline], [[f2(p) for p in r] for r in s.symbol], [(*f3(q), q[3], q[4]) for q in s.leaks], dict(s.info))


def box_of(part: Part):
    """(kind, numbers) of a part that Detect3D's CAD Creation tool can draw EXACTLY, else None: an axis-aligned box
    (two opposite corners) or a vertical cylinder (base, radius, height)."""
    p = part.prim
    if p[0] == "box":
        return "Box", p[1], p[2]
    if p[0] == "prism" and len(p[1]) == 1 and SG.is_axis_rect(p[1][0]):
        xs, ys = [q[0] for q in p[1][0]], [q[1] for q in p[1][0]]
        return "Box", (min(xs), min(ys), p[2]), (max(xs), max(ys), p[3])
    if p[0] == "tube" and math.dist(p[1][:2], p[2][:2]) < 1e-9:
        return "Cylinder", (p[1][0], p[1][1], min(p[1][2], p[2][2])), (p[3], abs(p[2][2] - p[1][2]))
    return None
