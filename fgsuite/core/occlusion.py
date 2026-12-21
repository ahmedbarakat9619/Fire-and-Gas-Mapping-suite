"""Solids that block the view of the flame detectors, with their real shape (local metres).

box (equipment, valves, plain obstacles) · prism (any plan outline with holes, z0..z1) · tube (pipe / cylinder along
any axis) · sphere. Two questions only: which straight views p0 -> points are blocked, and which points lie inside.
Everything is vectorised over the points; a bounding-box test runs first, so big models stay fast.
"""
from __future__ import annotations

import math

import numpy as np

T_EPS = 1e-6  # part of the view length ignored at both ends (a target ON a surface is not hidden by it)


class Solid:
    def __init__(self, lo, hi):
        self.lo, self.hi = np.asarray(lo, float), np.asarray(hi, float)

    def inside(self, P):
        """Strictly inside (a grid point on the surface still counts as free)."""
        return ((P > self.lo) & (P < self.hi)).all(1)

    def holds(self, p):
        """The detector itself is in / on the solid (mounted on it): the solid does not blind it."""
        return bool(((p >= self.lo) & (p <= self.hi)).all())

    def hits(self, p0, P):
        """Segments p0 -> P that touch the bounding box (slab method)."""
        d = P - p0
        lo, hi = np.zeros(len(P)), np.full(len(P), 1.0 - T_EPS)
        for k in range(3):
            par = np.abs(d[:, k]) < 1e-12
            with np.errstate(divide="ignore", invalid="ignore"):
                a, b = (self.lo[k] - p0[k]) / d[:, k], (self.hi[k] - p0[k]) / d[:, k]
            out = (p0[k] < self.lo[k]) | (p0[k] > self.hi[k])
            lo = np.where(par, np.where(out, np.inf, lo), np.maximum(lo, np.minimum(a, b)))
            hi = np.where(par, hi, np.minimum(hi, np.maximum(a, b)))
        return (hi >= np.maximum(lo, T_EPS))


class Prism(Solid):
    def __init__(self, rings, z0, z1):
        self.rings = [np.asarray(r, float) for r in rings if len(r) >= 3]
        A = np.concatenate(self.rings)
        super().__init__([*A.min(0), z0], [*A.max(0), z1])
        self.A = A
        self.B = np.concatenate([np.roll(r, -1, 0) for r in self.rings])

    def _in_plan(self, x, y):
        c = np.zeros(len(x), bool)  # even-odd over all rings: holes are open
        for (ax, ay), (bx, by) in zip(self.A, self.B):
            if ay == by:
                continue
            c ^= ((ay > y) != (by > y)) & (x < (bx - ax) * (y - ay) / (by - ay) + ax)
        return c

    def inside(self, P):
        m = super().inside(P)
        if m.any():
            m[m] = self._in_plan(P[m, 0], P[m, 1])
        return m

    def holds(self, p):
        if not super().holds(p):
            return False
        if self._in_plan(p[:1], p[1:2])[0]:
            return True
        d = self.B - self.A  # on a wall
        t = np.clip(((p[:2] - self.A) * d).sum(1) / np.maximum((d ** 2).sum(1), 1e-30), 0, 1)
        return bool((np.hypot(*(self.A + t[:, None] * d - p[:2]).T) < 1e-3).any())

    def hits(self, p0, P):
        m = super().hits(p0, P)
        if not m.any():
            return m
        Q = P[m]
        d = Q - p0
        h = np.zeros(len(Q), bool)
        with np.errstate(divide="ignore", invalid="ignore"):
            for a, b in zip(self.A, self.B):  # walls
                ex, ey = b - a
                den = d[:, 0] * ey - d[:, 1] * ex
                wx, wy = a - p0[:2]
                t = (wx * ey - wy * ex) / den
                u = (wx * d[:, 1] - wy * d[:, 0]) / den
                z = p0[2] + t * d[:, 2]
                h |= (np.abs(den) > 1e-14) & (t > T_EPS) & (t < 1 - T_EPS) & (u >= 0) & (u <= 1) & \
                    (z >= self.lo[2]) & (z <= self.hi[2])
            for zc in (self.lo[2], self.hi[2]):  # top and bottom
                t = (zc - p0[2]) / d[:, 2]
                ok = (np.abs(d[:, 2]) > 1e-12) & (t > T_EPS) & (t < 1 - T_EPS) & ~h
                if ok.any():
                    h[ok] = self._in_plan(p0[0] + t[ok] * d[ok, 0], p0[1] + t[ok] * d[ok, 1])
        m[m] = h
        return m


class Tube(Solid):
    def __init__(self, a, b, r):
        self.a, self.b, self.r = np.asarray(a, float), np.asarray(b, float), float(r)
        u = self.b - self.a
        self.L = float(np.linalg.norm(u))
        self.u = u / self.L if self.L > 1e-9 else np.array([0.0, 0.0, 1.0])
        e = self.r * np.sqrt(np.clip(1 - self.u ** 2, 0, 1))  # true half-width on each axis
        super().__init__(np.minimum(self.a, self.b) - e, np.maximum(self.a, self.b) + e)

    def _off(self, P):
        w = P - self.a
        s = w @ self.u
        return s, np.linalg.norm(w - np.outer(s, self.u), axis=1)

    def inside(self, P):
        m = super().inside(P)
        if m.any():
            s, q = self._off(P[m])
            m[m] = (s > 0) & (s < self.L) & (q < self.r)
        return m

    def holds(self, p):
        s, q = self._off(p[None, :])
        return bool(-1e-9 <= s[0] <= self.L + 1e-9 and q[0] <= self.r + 1e-9)

    def hits(self, p0, P):
        m = super().hits(p0, P)
        if not m.any():
            return m
        d = P[m] - p0
        w = p0 - self.a
        ds, ws = d @ self.u, float(w @ self.u)
        dp, wp = d - np.outer(ds, self.u), w - ws * self.u
        A, B, C = (dp ** 2).sum(1), dp @ wp, float(wp @ wp) - self.r ** 2
        D = B ** 2 - A * C
        with np.errstate(divide="ignore", invalid="ignore"):
            q = np.sqrt(np.maximum(D, 0))
            thin = A < 1e-18  # looking along the axis
            t0 = np.where(thin, np.where(C <= 0, -np.inf, np.inf), (-B - q) / A)
            t1 = np.where(thin, np.where(C <= 0, np.inf, -np.inf), (-B + q) / A)
            flat = np.abs(ds) < 1e-12
            s0, s1 = -ws / ds, (self.L - ws) / ds
            inside = 0 <= ws <= self.L
            lo = np.where(flat, -np.inf if inside else np.inf, np.minimum(s0, s1))
            hi = np.where(flat, np.inf if inside else -np.inf, np.maximum(s0, s1))
        a, b = np.maximum(np.maximum(t0, lo), T_EPS), np.minimum(np.minimum(t1, hi), 1 - T_EPS)
        m[m] = (D >= 0) & (a <= b)
        return m


class Sphere(Solid):
    """Ellipsoid that fills its box (a ball when the box is a cube)."""

    def __init__(self, lo, hi):
        super().__init__(lo, hi)
        self.c, self.h = (self.lo + self.hi) / 2, np.maximum((self.hi - self.lo) / 2, 1e-9)

    def inside(self, P):
        return (((P - self.c) / self.h) ** 2).sum(1) < 1

    def holds(self, p):
        return bool((((p - self.c) / self.h) ** 2).sum() <= 1 + 1e-9)

    def hits(self, p0, P):
        a, d = (p0 - self.c) / self.h, (P - p0) / self.h
        t = np.clip(-(d @ a) / np.maximum((d ** 2).sum(1), 1e-30), T_EPS, 1 - T_EPS)
        return ((a + t[:, None] * d) ** 2).sum(1) < 1


def obstacle_solid(o) -> Solid | None:
    """Solid of a project Obstacle (its real shape when it has one, else its box)."""
    size = (o.length, o.width, o.z1 - o.z0)
    if min(size) <= 0:
        return None
    lo = np.array([o.x, o.y, o.z0], float)
    if o.shape == "prism" and o.rings:
        rings = [[(o.x + p[0] * o.length, o.y + p[1] * o.width) for p in r] for r in o.rings]
        return Prism(rings, o.z0, o.z1)
    if o.shape == "sphere":
        return Sphere(lo, lo + size)
    if o.shape == "tube" and len(o.axis) == 2 and o.r > 0:
        return Tube(lo + np.array(o.axis[0]) * size, lo + np.array(o.axis[1]) * size, o.r)
    return Solid(lo, lo + size)


def outline_rings(o) -> list:
    """Plan outline(s) of an obstacle for drawings, [] for a plain box."""
    at = lambda q: (o.x + q[0] * o.length, o.y + q[1] * o.width)  # noqa: E731
    if o.shape == "prism" and o.rings:
        return [[at(p) for p in r] for r in o.rings]
    t = [2 * math.pi * k / 24 for k in range(24)]
    if o.shape == "sphere" or o.shape == "tube" and len(o.axis) == 2 and o.axis[0][:2] == o.axis[1][:2]:
        return [[at((0.5 + 0.5 * math.cos(a), 0.5 + 0.5 * math.sin(a))) for a in t]]
    if o.shape == "tube" and len(o.axis) == 2:
        (ax, ay), (bx, by) = at(o.axis[0]), at(o.axis[1])
        n = math.hypot(bx - ax, by - ay) or 1.0
        nx, ny = -(by - ay) / n * o.r, (bx - ax) / n * o.r
        return [[(ax + nx, ay + ny), (bx + nx, by + ny), (bx - nx, by - ny), (ax - nx, ay - ny)]]
    return []


class Solids:
    """Everything that blocks the view in a project."""

    def __init__(self, items):
        self.items = [s for s in items if s is not None]

    def __len__(self):
        return len(self.items)

    def inside(self, P):
        m = np.zeros(len(P), bool)
        for s in self.items:
            m |= s.inside(P)
        return m

    def blocked(self, p0, P):
        m = np.zeros(len(P), bool)
        if not len(P) or not self.items:
            return m
        lo, hi = np.minimum(P.min(0), p0), np.maximum(P.max(0), p0)
        for s in self.items:
            if (s.hi < lo).any() or (s.lo > hi).any() or s.holds(p0):
                continue
            free = ~m
            m[free] = s.hits(p0, P[free])
            if m.all():
                break
        return m


def project_solids(project) -> Solids:
    """All equipment, pipes, valves and obstacles - not only those of one zone: whatever stands between a detector
    and the hazard hides it."""
    out = []
    for e in project.equipment:
        if getattr(e, "solid", True) and min(e.length, e.width, e.height) > 0:
            out.append(Solid((e.x, e.y, e.elevation), (e.x + e.length, e.y + e.width, e.elevation + e.height)))
    for r in project.pipe_runs:
        if r.include and r.od > 0:
            out.append(Tube((r.x1, r.y1, r.z1), (r.x2, r.y2, r.z2), r.od / 2))
    for f in project.fittings:
        if f.include:
            h = np.array([f.lx, f.ly, f.lz]) / 2
            c = np.array([f.x, f.y, f.z], float)
            out.append(Solid(c - h, c + h))
    for o in project.obstacles:
        if getattr(o, "blocks", True):
            out.append(obstacle_solid(o))
    return Solids(out)
