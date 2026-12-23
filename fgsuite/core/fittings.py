"""Flanged fittings read from the lines of a piping drawing: flange joints, valves between flanges and short pipe pieces.

Everything is looked for round an axis: a line drawn across it (a flange face, a weld) has its middle on the axis, the
two edges of a flange, of a pipe or of a weld neck lie at the same distance on both sides. So it does not matter whether
the outlines are closed, cut by a centre line, by bolts or by a hand-wheel, nor at which angle the pipe runs.

* ``on_axis``: all joints and flanged valves along a straight axis.
* ``at``: the one a point lies in, the axis is found.
* ``piece``: a pipe piece too short to be followed as a pipe.
"""
from __future__ import annotations

import math
from functools import cached_property

import numpy as np

from . import pipe_data as PD

NEAR = 0.0015                                # two drawn lines this close are one line (m)
HALF = 0.85                                  # half the widest flange that is looked for (48" and its flange)
SIN = math.sin(math.radians(1.5))


def _std(w, tol):
    d = min(PD.DN, key=lambda k: abs(PD.OD[k][1] - w))
    return PD.OD[d][1] if abs(PD.OD[d][1] - w) <= tol * w + .0015 else 0.0


def _flange_dn(W, tol=.015):
    """Nominal size a drawn flange diameter belongs to (class 150 - 600), 0 = no such flange."""
    v = min((abs(w / 1000 - W), dn) for dn, q in PD._FLANGE.items() for w in q)
    return v[1] if v[0] <= tol * W + .001 else 0


def _flange_of(od, W, tol=.015):
    """Is a flange of width W made for this pipe?"""
    return any(abs(w / 1000 - W) <= tol * W + .001 for w in PD._FLANGE.get(PD.dn_of_od(od) or 0) or ())


def _longest(od):
    """No valve of this pipe size is longer (m)."""
    return max(.25, 2.2 * PD.valve_l(PD.dn_of_od(od) or PD.near(od * 1000)))


def _union(iv, gap=NEAR):
    """Merged intervals."""
    out = []
    for a, b in sorted(iv):
        if out and a <= out[-1][1] + gap:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def _groups(v, tol=NEAR):
    """Indices of equal values: [[i, ...], ...] in rising order."""
    if not len(v):
        return []
    if len(v) == 1:
        return [[0]]
    o = np.argsort(v, kind="stable")
    cut = (np.nonzero(np.diff(v[o]) > tol)[0] + 1).tolist()
    o = o.tolist()
    return [o[a:b] for a, b in zip([0] + cut, cut + [len(o)])]


def _mean(v, q):
    """Mean of v[q], the same figure numpy gives."""
    return v[q[0]] if len(q) == 1 else float(np.mean([v[i] for i in q]))


class _Local:
    """The lines of a window in axis coordinates: s along the axis, k to its left."""

    def __init__(self, g, p, t, lo, hi, half=HALF):
        c = [(p[0] + t[0] * s - t[1] * k, p[1] + t[1] * s + t[0] * k) for s in (lo, hi) for k in (-half, half)]
        i = g._seg_grid.query(min(q[0] for q in c), min(q[1] for q in c), max(q[0] for q in c), max(q[1] for q in c), raw=True)
        S = g.segs[i]
        dx, dy, ex, ey = S[:, 0] - p[0], S[:, 1] - p[1], S[:, 2] - p[0], S[:, 3] - p[1]
        A = np.stack([dx * t[0] + dy * t[1], dy * t[0] - dx * t[1], ex * t[0] + ey * t[1], ey * t[0] - ex * t[1]], 1)
        A = np.where((A[:, 2] < A[:, 0])[:, None], A[:, [2, 3, 0, 1]], A)
        m = (A[:, 2] >= lo) & (A[:, 0] <= hi) & (np.minimum(A[:, 1], A[:, 3]) <= half) & (np.maximum(A[:, 1], A[:, 3]) >= -half)
        A = A[m][np.unique(i[m], return_index=True)[1]]            # the cells give a line more than once
        d = A[:, 2:] - A[:, :2]
        L = np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-12)
        cr, al = np.abs(d[:, 0]) <= SIN * L, np.abs(d[:, 1]) <= SIN * L
        self.cross, self.along, self.slope = A[cr], A[al], A[~cr & ~al]

    def cross_lines(self):
        """[(s, [[k0, k1], ...])] of the lines across the axis."""
        A = self.cross
        if not len(A):
            return []
        s, lo, hi = (A[:, 0] + A[:, 2]) / 2, np.minimum(A[:, 1], A[:, 3]).tolist(), np.maximum(A[:, 1], A[:, 3]).tolist()
        G, s = _groups(s), s.tolist()
        return [(_mean(s, q), _union([(lo[i], hi[i]) for i in q])) for q in G]


class Axis:
    """What is drawn symmetrically round one axis."""

    def __init__(self, g, p, t, lo, hi, loc=None, k0=0.0):
        L = loc or _Local(g, p, t, lo, hi)
        self.lo, self.hi, self.p, self.t = lo, hi, (p[0] - t[1] * k0, p[1] + t[0] * k0), t
        # lines across: (s, width, drawn right through); the middle may be hidden behind something
        self.faces = []
        self.wide = L.cross_lines()
        self.k0, self._loc = k0, L
        for s, iv in self.wide:
            left, right = [(b - k0, a < k0) for a, b in iv if b > k0], [(k0 - a, b > k0) for a, b in iv if a < k0]
            for w, full in left:
                m = [v for v in right if abs(v[0] - w) <= .012 * w + .0012]
                if m and w > .015:
                    v = min(m, key=lambda v: abs(v[0] - w))
                    self.faces.append((s, w + v[0], full and v[1]))

    @cached_property
    def slant(self):
        """The sloping lines, those of one side too."""
        return self._loc.slope - [0, self.k0, 0, self.k0]

    @cached_property
    def strips(self):
        """Pairs of lines along: [(width, s0, s1)]."""
        A, k0 = self._loc.along, self.k0
        k = (A[:, 1] + A[:, 3]) / 2 - k0
        G, k, a0, a1 = _groups(k), k.tolist(), A[:, 0].tolist(), A[:, 2].tolist()
        G = [(_mean(k, q), _union([(a0[i], a1[i]) for i in q], .002)) for q in G]
        up, dn = [q for q in G if q[0] > .006], [(-q[0], q[1]) for q in G if q[0] < -.006]
        out = []
        for a, ia in up:
            for b, ib in dn:
                if abs(a - b) <= .01 * (a + b) + .0012:
                    for u0, u1 in ia:
                        for v0, v1 in ib:
                            if min(u1, v1) - max(u0, v0) > .002:
                                out.append((a + b, max(u0, v0), min(u1, v1)))
        return sorted(out, key=lambda q: q[1])

    @cached_property
    def slopes(self):
        """Pairs of inclined lines: [(s0, w0, s1, w1)], s0 < s1."""
        A = self.slant
        m = (A[:, 1] * A[:, 3] < 0) & (np.minimum(np.abs(A[:, 1]), np.abs(A[:, 3])) > .005)
        if m.any():                                              # a line of a bow tie drawn from corner to corner: two halves
            X = A[m]
            c = X[:, 0] + (X[:, 2] - X[:, 0]) * X[:, 1] / (X[:, 1] - X[:, 3])
            o = np.zeros(len(X))
            A = np.concatenate([A[~m], np.stack([X[:, 0], X[:, 1], c, o], 1), np.stack([c, o, X[:, 2], X[:, 3]], 1)])
        P, N = A[A[:, 1] + A[:, 3] > 0], A[A[:, 1] + A[:, 3] < 0]
        if len(P) and len(N):
            N = N[np.argsort(N[:, 0])] * np.array([1, -1, 1, -1])
            u, v = np.searchsorted(N[:, 0], P[:, 0] - .0025), np.searchsorted(N[:, 0], P[:, 0] + .0025, "right")
            i = np.repeat(np.arange(len(P)), v - u)
            j = np.arange(len(i)) - np.repeat(np.cumsum(v - u) - (v - u), v - u) + np.repeat(u, v - u)
            i = np.unique(i[np.abs(P[i] - N[j]).max(1) <= .0025])
            return [(q[0], 2 * abs(q[1]), q[2], 2 * abs(q[3])) for q in P[i].tolist()]
        return []

    def cover(self, w, a, b, tol=.012):
        """Share of [a, b] where two edges w apart are drawn."""
        iv = _union([(max(a, q[1]), min(b, q[2])) for q in self.strips if abs(q[0] - w) <= tol * w + .0012 and q[2] > a and q[1] < b])
        return sum(v - u for u, v in iv) / max(b - a, 1e-9)

    def neck(self, s, sg, W):
        """What goes on from a flange face at s in direction sg: (end of the weld neck, pipe diameter), None = nothing."""
        tol = .004
        c, w = s, None
        for _ in range(6):                                       # a neck may be drawn as several chords
            best = None
            for a0, wa, a1, wb in self.slopes:
                if sg < 0:
                    a0, wa, a1, wb = a1, wb, a0, wa
                if abs(a0 - c) <= tol and (a1 - c) * sg > .002 and wb < wa and wa <= (.97 * W if w is None else w + .004) and abs(a1 - a0) > .003:
                    if w is None or abs(wa - w) <= .004:
                        if best is None or wa > best[1]:
                            best = (a1, wa, wb)
            if best is None:
                break
            c, w = best[0], best[2]
            if _std(w, .035) and abs(c - s) > .03 * W and any(abs(f[0] - c) <= tol and abs(f[1] - w) <= .02 * w + .002 for f in self.faces):
                break                                            # the weld to the pipe (or to a reducer)
        if w is not None and _std(w, .035) and abs(c - s) <= .75 * W:
            return c, _std(w, .035)
        got = [q[0] for q in self.strips if q[0] < .9 * W and _std(q[0], .02) and abs((q[1] if sg > 0 else q[2]) - s) <= tol and q[2] - q[1] > .1 * q[0]]
        return (s, _std(max(got), .02)) if got else None

    def plates(self):
        """Flange plates: [(s0, s1, W)]."""
        out = []
        F = sorted(self.faces)
        for i, (a, wa, fa) in enumerate(F):
            if wa < .06:
                continue
            for b, wb, fb in F[i + 1:]:
                if b - a > .4 * wa:
                    break
                if abs(wa - wb) <= .015 * wa + .001:
                    if b - a >= max(.004, .045 * wa) and self.cover(wa, a, b) >= .85:
                        W = (wa + wb) / 2
                        # edges that run on through it: a support under the pipe, not a flange (unless it has the size of one)
                        if not any(w < .9 * W and _std(w, .02) and u < a - .02 * W and v > b + .02 * W for w, u, v in self.strips) or fa and fb and _flange_dn(W):
                            out.append((a, b, W, fa and fb))
                    break
        # the other flange of a pair may touch something wider (a drum, a casing): its last face is then part of a longer line
        for a, b, W, full in list(out):
            for w, u, v in self.strips:
                if abs(w - W) > .015 * W + .001 or not .045 * W <= v - u <= .4 * W or not (-.003 <= u - b <= .03 * W + .003 or -.003 <= a - v <= .03 * W + .003):
                    continue
                e = v if u > a else u
                if not any(u - .003 < q[1] and q[0] < v + .003 and q[:2] != (a, b) for q in out) and any(
                        abs(s - e) <= .003 and i <= self.k0 - W / 2 + .003 and j >= self.k0 + W / 2 - .003 for s, iv in self.wide for i, j in iv):
                    out.append((u, v, W, full))
        return sorted(out)

    def joints(self):
        """Plates that belong together, with their necks: dicts in rising order."""
        J, pl = [], self.plates()
        # a ring, a gasket or an insulating set between two equal flanges is part of the joint, whatever its own width is
        eq = lambda u, v: abs(u[2] - v[2]) <= .06 * u[2] and v[0] - u[1] <= .12 * u[2] + .003  # noqa: E731
        pl = [m for m in pl if not any(eq(u, v) and u[1] - NEAR <= m[0] and m[1] <= v[0] + NEAR and m[2] < .94 * u[2] for u in pl for v in pl if u[0] < v[0])]
        for a, b, W, full in pl:
            if J and a - J[-1]["b"] <= .12 * W + .003 and (abs(W - J[-1]["W"]) <= .06 * W or a - J[-1]["b"] <= .03 * W and abs(W - J[-1]["W"]) <= .15 * W) and len(J[-1]["pl"]) < 3:
                J[-1].update(b=b, W=max(W, J[-1]["W"]), full=full or J[-1]["full"])
                J[-1]["pl"].append((a, b))
            else:
                J.append({"a": a, "b": b, "W": W, "pl": [(a, b)], "full": full})
        out = []
        for j in J:
            j["na"], j["nb"] = self.neck(j["a"], -1, j["W"]), self.neck(j["b"], 1, j["W"])
            pl = j["pl"]
            j["mid"] = (pl[0][1] + pl[1][0]) / 2 if len(pl) == 2 else (j["a"] + j["b"]) / 2
            out.append(j)
        # a collar or a nut next to a flange is part of it, not a small flange
        return [j for j in out if j["na"] or j["nb"] or not any(o["W"] > 1.5 * j["W"] and max(o["a"] - j["b"], j["a"] - o["b"]) < .5 * o["W"] for o in out)]

    def _ball(self, a, b, W, most=.95):
        """Radius of a ball drawn between a and b (its chords have one centre on the axis)."""
        A = self.slant
        m = (A[:, 0] >= a - .02) & (A[:, 2] <= b + .02) & (np.abs(A[:, 1] - A[:, 3]) > 1e-9)
        A = A[m]
        if len(A) < 6:
            return 0.0
        ds, dk = A[:, 2] - A[:, 0], A[:, 3] - A[:, 1]
        sm, km = (A[:, 0] + A[:, 2]) / 2, (A[:, 1] + A[:, 3]) / 2
        # the line square to a chord through its middle meets the axis in the centre
        c = np.where(np.abs(ds) > 1e-6, sm + km * dk / np.where(np.abs(ds) > 1e-6, ds, 1), np.inf)
        r = np.hypot(A[:, 0] - c, A[:, 1])
        ok = (np.hypot(ds, dk) < .7 * r) & (r > .1 * W) & (r < most * W) & (np.abs(c - (a + b) / 2) < .25 * (b - a))
        B = []
        for i in np.nonzero(ok)[0]:
            n = ok & (np.abs(c - c[i]) < .02 * r[i] + .001) & (np.abs(r - r[i]) < .02 * r[i] + .001)
            if n.sum() >= 6 and (km[n] > 0).any() and (km[n] < 0).any() and (sm[n] > c[i] + .3 * r[i]).any() and (sm[n] < c[i] - .3 * r[i]).any():
                B.append((int(n.sum()), float(r[i])))
        return max((q[1] for q in B if q[0] >= .5 * max(B)[0]), default=0.0)

    def _body(self, A, B):
        """Type of the valve between two joints, '' when a pipe runs there or nothing is drawn."""
        a, b, W = A["b"], B["a"], max(A["W"], B["W"])
        L = b - a
        if L < .15 * W or L > min(3.0, 5 * W) or min(A["W"], B["W"]) < .85 * W:
            return ""
        r = self._ball(a, b, W)
        if r:
            return "v_ball"
        for e, sg in ((a, 1), (b, -1)):                          # one cone from a flange down to a point
            for a0, wa, a1, wb in self.slopes:
                u, wu, v, wv = (a0, wa, a1, wb) if sg > 0 else (a1, wb, a0, wa)
                if abs(u - e) < .03 * L + .004 and wu > .5 * W and wv < .08 * W and abs(v - u) > .7 * L:
                    return "v_check"
        for q in self.strips:
            w, u, v = q
            if _std(w, .02) and w < .9 * W and min(v, b) - max(u, a) > .3 * L and L > .8 * w:
                n = [q["nb"] if q is A else q["na"] for q in (A, B)]
                if all(k and abs(k[1] - w) < .05 * w for k in n):
                    return ""                                    # a flanged pipe spool
        for n, s, sg in ((A["nb"], a, 1), (B["na"], b, -1)):     # a weld neck and the pipe behind it: no valve starts like that
            if n and abs(n[0] - s) > .002 and any(abs(q[0] - n[1]) <= .02 * n[1] + .001 and abs((q[1] if sg > 0 else q[2]) - n[0]) <= .004 and q[2] - q[1] >= .3 * n[1] for q in self.strips):
                return ""
        flap = [q for q in self.slant if q[0] > a - .003 and q[2] < b + .003 and q[2] - q[0] > .5 * L and q[1] * q[3] < 0
                and abs(abs(q[1]) - abs(q[3])) < .1 * W and abs(q[1] - q[3]) > .4 * W]
        if flap and all(q[1] * flap[0][1] > 0 for q in flap):    # one line from corner to corner (two of them: a gate valve)
            return "v_check"
        half = [q for q in self.strips if q[2] > a and q[1] < b] + [q for q in self.slopes if q[2] > a + .002 and q[0] < b - .002]
        if not half:
            return ""
        na, nb = A["nb"], B["na"]
        if na and nb and na[0] > a + .002 and nb[0] < b - .002 and abs(na[0] - nb[0]) < .02 and abs(na[1] - nb[1]) < .05 * na[1]:
            return ""                                            # two weld necks back to back
        wafer = L < .8 * W and any(q[0] < .75 * W and q[1] <= a + .003 and q[2] >= b - .003 for q in self.strips)
        return "v_butterfly" if wafer or L < .45 * W else "v_gate"

    def groups(self):
        """Joints and valves along the axis: [{'type', 's0', 's1', 'od', 'W', ...}] in rising order."""
        J = self.joints()
        body = [self._body(a, b) for a, b in zip(J, J[1:])]
        out, used = [], set()
        for i, ty in enumerate(body):
            if not ty:
                continue
            A, B = J[i], J[i + 1]
            pre, post = i > 0 and body[i - 1], i + 1 < len(body) and body[i + 1]
            na, nb = A["na"], B["nb"]
            od = [n[1] for n in (None if pre else na, None if post else nb) if n]
            if not od and _flange_dn(A["W"]) and _flange_dn(B["W"]):
                od = [PD.od(_flange_dn(A["W"]))]                 # the pipe is hidden: the size its flanges are for
            od = [d for d in od if _flange_of(d, A["W"]) or _flange_of(d, B["W"])] or od
            if not od:
                continue
            if B["a"] - A["b"] > _longest(max(od)):
                continue                                         # far longer than any valve of this size
            used |= {i, i + 1}
            fa, fb = A["mid"] if pre or len(A["pl"]) > 1 else A["a"], B["mid"] if post or len(B["pl"]) > 1 else B["b"]
            s0 = fa if pre else na[0] if na else A["a"]
            s1 = fb if post else nb[0] if nb else B["b"]
            out.append({"type": ty, "s0": s0, "s1": s1, "od": max(od), "W": (A["W"] + B["W"]) / 2, "f0": fa, "f1": fb,
                        "tk": min(p[1] - p[0] for p in A["pl"] + B["pl"]), "full": A["full"] or B["full"]})
        for i, j in enumerate(J):
            if i in used:
                continue
            od = [n[1] for n in (j["na"], j["nb"]) if n]
            fit = [d for d in od if _flange_of(d, j["W"])]       # lines behind it may look like another pipe: the size the flange is made for
            od = fit or od
            if not od or not 1.12 * max(od) <= j["W"] <= 4 * max(od):
                continue
            if not fit and _std(j["W"], .012) and max(od) > .08:      # as wide as a pipe and no flange of this size: a weld ring or a reducer end
                continue
            top = max(PD._FLANGE.get(PD.dn_of_od(max(od)) or 0) or (4000 * max(od),)) / 1000
            if j["W"] > 1.45 * top or len(j["pl"]) == 1 and (j["b"] - j["a"] > .2 * j["W"] and not (j["full"] and any(abs(w / 1000 - j["W"]) < .03 * j["W"] for w in PD._FLANGE.get(PD.dn_of_od(max(od)) or 0) or ()))):
                continue                                         # a drum, a bracket or a saddle on the pipe
            out.append({"type": "flange", "s0": j["na"][0] if j["na"] else j["a"], "s1": j["nb"][0] if j["nb"] else j["b"], "od": max(od),
                        "W": j["W"], "f0": j["a"], "f1": j["b"], "tk": (j["b"] - j["a"]) / 2, "full": j["full"]})
        out += [w for w in self.welded() if not any(q["s0"] < w["s1"] - .01 and q["s1"] > w["s0"] + .01 for q in out)]
        return sorted(out, key=lambda q: q["s0"])

    def welded(self):
        """Valves without flanges: the pipe narrows to a ball (or to a point, the bow tie) and widens again."""
        A = np.abs(self.slant[:, [1, 3]])                        # both halves of a bow tie: a line that gets much narrower, or crosses the axis
        if not ((A.min(1) < .85 * A.max(1) + .001) | (self.slant[:, 1] * self.slant[:, 3] < 0)).any():
            return []
        dn = [(a, wa, b, wb) for a, wa, b, wb in self.slopes if wb < .85 * wa and _std(wa, .02)]
        up = [(a, wa, b, wb) for a, wa, b, wb in self.slopes if wa < .85 * wb and _std(wb, .02)]
        out = []
        for a, wa, b, wb in dn:
            for c, wc, d, wd in up:
                od = _std(wa, .02)
                if not (abs(wd - wa) <= .02 * wa + .001 and abs(wc - wb) <= .05 * wa and b - .003 <= c):
                    continue
                if d - a > _longest(od):
                    continue
                r = self._ball(a, d, wa, 1.5)
                spool = any(abs(w - wb) < .1 * wb and u < b + .004 and v > c - .004 for w, u, v in self.strips)
                arrive = [any(abs(w - wa) < .02 * wa + .001 and abs((v if e == a else u) - e) < .005 and v - u > .25 * wa for w, u, v in self.strips) for e in (a, d)]
                ty = "v_ball" if r and any(arrive) else "v_gate" if (all(arrive) or any(arrive) and max(wb, wc) < .1 * wa and c - b < .1 * wa) and not (spool and c - b > .1 * wa) else ""
                if ty:
                    out.append({"type": ty, "s0": a, "s1": d, "od": od, "W": max(wa, 2 * r), "f0": a, "f1": d, "tk": 0.0, "weld": True})
                    break
        return out

    def part(self, q) -> dict:
        """A group as a library part: {'type', 'x', 'y', 'rot', 'params', 'why'}."""
        dn = PD.dn_of_od(q["od"]) or PD.near(q["od"] * 1000)
        rot = round(math.degrees(math.atan2(self.t[1], self.t[0])) % 360, 4)
        s0, s1, f0, f1 = (float(q[k]) for k in ("s0", "s1", "f0", "f1"))
        m = (f0 + f1) / 2 if q["type"] == "flange" else (s0 + s1) / 2
        x, y = float(self.p[0] + self.t[0] * m), float(self.p[1] + self.t[1] * m)
        c1, c2 = max(0.0, round(f0 - s0, 4)), max(0.0, round(s1 - f1, 4))
        p = {"dn": dn, "ODf": round(float(q["W"]), 4), "tk": round(q["tk"], 4), "c1": c1, "c2": c2}
        if q["type"] == "flange":
            p["type"] = "pair"
            why = f"flange joint, {q['W'] * 1000:.0f} mm across, on {PD.nps(dn)} pipe"
        elif q.get("weld"):
            p = {"dn": dn, "Lv": round(s1 - s0, 4), "ends": "welded"}
            why = f"welded into the {PD.nps(dn)} pipe, {s1 - s0:.2f} m long"
        else:
            p["Lv"] = round(s1 - s0, 4)
            why = f"between its flanges in the {PD.nps(dn)} pipe, {f1 - f0:.2f} m face to face"
        return {"type": q["type"], "x": round(x, 4), "y": round(y, 4), "rot": rot, "params": p, "why": why, "L": round(s1 - s0, 4), "W": float(q["W"])}


def on_axis(g, a, b, od, reach=1.5) -> list:
    """Every joint and flanged valve on the straight pipe leg from a to b (and up to ``reach`` beyond its ends). A traced
    leg is a few millimetres off: the axis is taken from the edge lines themselves."""
    L = math.dist(a[:2], b[:2])
    if L < 1e-6 or g is None or g._seg_grid is None:
        return []
    t = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
    for _ in range(2):
        loc = _Local(g, a, t, -reach, L + reach)
        if len(loc.cross) < 2 and len(loc.slope) < 2:            # neither the faces of a flange nor the cone of a valve
            return []
        A = np.concatenate([loc.along, loc.slope[np.abs(loc.slope[:, 3] - loc.slope[:, 1]) < .06 * (loc.slope[:, 2] - loc.slope[:, 0])]])
        k, n = (A[:, 1] + A[:, 3]) / 2, A[:, 2] - A[:, 0]
        m = (np.abs(np.abs(k) - od / 2) < .06 * od + .004) & (A[:, 2] > 0) & (A[:, 0] < L)
        A, k, n = A[m], k[m], n[m]
        if not (len(A) and (k > 0).any() and (k < 0).any()):
            break
        q = float(np.average((A[:, 3] - A[:, 1]) / n, weights=n * n))              # slope of the edges against the leg
        k0 = (k[k > 0][np.argmax(n[k > 0])] + k[k < 0][np.argmax(n[k < 0])]) / 2 if abs(q) < 1e-4 else 0.0
        if abs(q) < 1e-4 and abs(k0) < 2e-4:
            break
        a = (a[0] - t[1] * k0, a[1] + t[0] * k0)
        c = math.hypot(1, q)
        t, loc = ((t[0] - t[1] * q) / c, (t[1] + t[0] * q) / c), None
    ax = Axis(g, a, t, -reach, L + reach, loc)
    return [ax.part(q) for q in ax.groups()]


def in_joint(g, p, t) -> bool:
    """Does a point on the axis of a pipe lie in a flange joint (or a flanged valve)?"""
    return any(q["s0"] - .002 <= 0 <= q["s1"] + .002 for q in Axis(g, p, t, -1.5, 1.5).groups())


def body_in(g, a, b, od) -> bool:
    """Something wider than the pipe is drawn round the axis in the gap a - b."""
    L = math.dist(a, b)
    ax = Axis(g, a, ((b[0] - a[0]) / L, (b[1] - a[1]) / L), 0, L)
    e = .02 * L
    return len([1 for s, w, _f in ax.faces if e < s < L - e and w > 1.05 * od]) + len([1 for q in ax.strips + [(max(q[1], q[3]), q[0], q[2]) for q in ax.slopes]
                                                                                       if q[0] > 1.05 * od and q[2] > e and q[1] < L - e]) >= 2


def paired(g, path, od) -> bool:
    """The two edges of a pipe belong together: on one leg at least they begin or end side by side, or a line (a weld, an
    end) goes exactly from the one to the other. Two unrelated lines that are a pipe size apart do neither."""
    P = [p[:2] for p in path]
    for a, b in sorted(zip(P, P[1:]), key=lambda e: -math.dist(*e))[:6]:
        L = math.dist(a, b)
        if L < .3 * od:
            continue
        loc = _Local(g, a, ((b[0] - a[0]) / L, (b[1] - a[1]) / L), -.6 * od, L + .6 * od, .7 * od)
        A = loc.along[loc.along[:, 2] - loc.along[:, 0] > min(.5 * od, .3 * L)]
        k, tol = (A[:, 1] + A[:, 3]) / 2, .025 * od + .002
        E = [np.unique(A[np.abs(k - s * od / 2) <= tol][:, [0, 2]]) for s in (1, -1)]
        if all(len(e) for e in E) and float(np.abs(E[0][:, None] - E[1][None, :]).min()) <= .01 * od + .002:
            return True
        if any(abs(v - u - od) <= .02 * od + .002 and abs(u + v) < .05 * od + .004 for _s, iv in loc.cross_lines() for u, v in iv):
            return True
    return False


def looks_real(g, a, b, od) -> bool:
    """False for two lines that merely lie a pipe diameter apart: another pipe runs inside them, to one side, and nothing
    (a weld, an end) is drawn from the one to the other."""
    L = math.dist(a[:2], b[:2])
    if L < 1e-6:
        return True
    loc = _Local(g, a, ((b[0] - a[0]) / L, (b[1] - a[1]) / L), -.1, L + .1, .6 * od)
    A = loc.along
    k = (A[:, 1] + A[:, 3]) / 2
    ins = [float(k[q].mean()) for q in _groups(k, .004) if .01 * od + .0008 < abs(k[q].mean()) < .44 * od
           and sum(v - u for u, v in _union([(max(A[i, 0], 0), min(A[i, 2], L)) for i in q])) > .5 * L]
    odd = [v for v in ins if not any(abs(v + w) < .03 * od for w in ins)]
    if any(_std(od / 2 - s * v, .01) for v in odd for s in (1, -1)):
        return False                                             # that line and one of the edges are a pipe of their own
    return len(odd) < 1 or any(abs(b - a - od) < .02 * od + .002 and abs(a + b) < .05 * od + .004 for _s, iv in loc.cross_lines() for a, b in iv)


def _axes(loc, half=HALF):
    """Offsets of the axes the lines across a direction are centred on, the most used first."""
    n = {}
    for s, iv in loc.cross_lines():
        E = [(a, b) for a, b in iv if .03 < b - a <= 2 * half]
        if 1 < len(iv) <= 6:                                     # its middle is hidden
            E.append((iv[0][0], iv[-1][1]))
        for a, b in E:
            c = (a + b) / 2
            if abs(c) <= (b - a) / 2 * 1.02 and abs(s) < 1.6:
                n.setdefault(round(c / .002), []).append((c, abs(s)))
    out = []
    for k, v in sorted(n.items(), key=lambda q: (-len(q[1]), min(e[1] for e in q[1]))):
        c = float(np.median([e[0] for e in v]))
        if len(v) + len(n.get(k - 1, ())) + len(n.get(k + 1, ())) >= 2 and all(abs(c - o) > .004 for o in out):
            out.append(c)
    return out[:4]


def at(g, x, y, dirs) -> dict | None:
    """The joint or flanged valve a point lies in. ``dirs``: directions drawn round the point (either along or across)."""
    if g is None or g._seg_grid is None:
        return None
    T = []
    for d in dirs:
        for t in (d, (-d[1], d[0])):
            if all(abs(t[0] * u[1] - t[1] * u[0]) > .01 for u in T):
                T.append(t)
    best = None
    for t in T[:8]:
        loc = _Local(g, (x, y), t, -2.6, 2.6)
        for k0 in _axes(loc):
            ax = Axis(g, (x, y), t, -2.6, 2.6, loc, k0)
            for q in ax.groups():
                if q["s0"] - .002 <= 0 <= q["s1"] + .002 and abs(k0) <= q["W"] / 2 + .002:
                    # a fitting behind the pipe that was clicked: its flange lines stop at the edges of that pipe
                    if not q.get("full", True) and any(a < 0 < b and abs(k0) < w / 2 and w < .9 * q["W"] and b - a > .5 * w and _std(w, .012) for w, a, b in ax.strips):
                        continue
                    r = (q["type"] == "flange", q["W"])
                    if best is None or r < best[0]:
                        best = (r, ax.part(q))
    return best[1] if best else None


def piece(g, x, y, dirs) -> dict | None:
    """A pipe piece between two fittings (shorter than what can be followed as a pipe): {'path', 'od', ...}."""
    T = []
    for d in dirs:
        for t in (d, (-d[1], d[0])):
            if all(abs(t[0] * u[1] - t[1] * u[0]) > .01 for u in T):
                T.append(t)
    for t in T[:6]:
        loc = _Local(g, (x, y), t, -2.0, 2.0)
        for k0 in _axes(loc):
            ax = Axis(g, (x, y), t, -2.0, 2.0, loc, k0)
            for w, a, b in ax.strips:
                od = _std(w, .02)
                if not od or not a < 0 < b or abs(k0) > w / 2 or b - a > 6 * w or b - a < max(.02, .25 * w) or w > 1.25:
                    continue
                def goes_on(s, sg):
                    for u0, wu, u1, wv in ax.slopes:             # a reducer, a weld neck or the neck of a valve starts here
                        e, we = (u0, wu) if sg > 0 else (u1, wv)
                        if abs(e - s) <= .004 and abs(we - w) <= .02 * w + .002:
                            return True
                    return any(abs((q[1] if sg > 0 else q[2]) - s) <= .004 and q[0] > 1.1 * w and q[2] - q[1] <= .4 * q[0] for q in ax.strips)
                e = goes_on(a, -1), goes_on(b, 1)
                if all(e) or any(e) and w < .5:                   # wide "pipes" are nearly always something else
                    if w >= .5 and b - a < w:
                        continue
                    P = [(ax.p[0] + t[0] * s, ax.p[1] + t[1] * s) for s in (a, b)]
                    return {"path": [[round(float(v), 4) for v in p] for p in P], "od": round(float(w), 4), "length": round(float(b - a), 3), "gaps": [], "branches": [],
                            "quality": 1.0, "standard_od": True}
    return None
