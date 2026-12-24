"""A group of drawing lines that the engineer selected -> what it is, and its sizes.

The engineer selects the lines of one thing (a loading arm, a vessel, a pump, a pipe with its valves) and says what it is.
``Group`` measures them in the direction they are drawn in, ``suggest`` says what they look like, ``fit`` gives the place
and the parameters of a library type, ``pipes`` reads the pipes among them. Everything is in local metres; nothing is
written to the session here.
"""
from __future__ import annotations

import copy
import math
from collections import Counter

import numpy as np

from . import asset_library as AL
from . import equip as EQ
from . import fittings as FT
from . import geom_ops as GO
from . import label as LB
from . import pipe_data as PD
from . import recognise_map as RM
from . import shapes as SH
from . import smart as SM
from . import surface_graph as SG
from .type_registry import REGISTRY

LINES = ("path", "area")                    # these types follow every line / outline of the group, the others are one item
FITTINGS = ("elbow", "tee", "lateral", "reducer", "flange", "blind", "cap")
BARRELS = ("drum_h", "separator", "bullet", "hex_st", "pig_launcher", "pig_receiver")
MANY = 40000                                # points: more than one item ever has


def one_item(key: str) -> bool:
    """Is a whole group one item of this type (a pump), or is every line of it one (walls)?"""
    t = REGISTRY.get(key)
    return bool(t.category) and t.place in ("point", "axis")


def _turn(P, a):
    c, s = math.cos(a), math.sin(a)
    return P @ np.array([[c, -s], [s, c]])


def _straight(S):
    d = S[:, 2:] - S[:, :2]
    return d, np.hypot(d[:, 0], d[:, 1])


# ============================================================================ measuring
class Group:
    """Measures of the selected lines. ``geoms``: what ``cad_select.Selector.geometry`` answers for them."""

    def __init__(self, geoms, whole=False, win=None):
        """``whole``: every line counts (pipes), nothing is left out. ``win``: the window the engineer drew."""
        if not geoms:
            raise ValueError("Select the drawing lines first.")
        self.all, self.left_out = geoms, 0
        self.win = win
        self.geoms = geoms if whole else self._without_strays(geoms)
        self._measure()

    # ------------------------------------------------------------------ the lines
    @staticmethod
    def pts(g):
        return SH.circle_pts(*g["circle"], 48) if "circle" in g else [tuple(p[:2]) for p in g["pts"]]

    @classmethod
    def segs(cls, geoms):
        out = []
        for g in geoms:
            p = np.asarray(cls.pts(g), float)
            if "circle" in g or g.get("closed"):
                p = np.vstack([p, p[:1]])
            if len(p) > 1:
                out.append(np.hstack([p[:-1], p[1:]]))
        return np.vstack(out) if out else np.zeros((0, 4))

    @classmethod
    def _boxes(cls, geoms):
        return np.array([[*np.min(p, 0), *np.max(p, 0)] for p in (np.asarray(cls.pts(g), float) for g in geoms)]).reshape(-1, 4)

    def _without_strays(self, geoms):
        """A crossing window also takes the long pipe lines that leave the item: they do not belong to its size."""
        if len(geoms) < 4:
            return geoms
        B = self._boxes(geoms)
        inner = self._in_window(geoms, B)
        if inner is not None:
            self.left_out = len(geoms) - len(inner)
            return inner
        d = np.hypot(B[:, 2] - B[:, 0], B[:, 3] - B[:, 1])
        shut = np.array(["circle" in g or bool(g.get("closed")) for g in geoms])
        loops = [q for q, c in GO.join([self.pts(g) for g, o in zip(geoms, shut) if not o], .02) if c] if len(geoms) < 4000 else []
        K = np.vstack([B[shut], *([[*np.min(np.asarray(q)[:, :2], 0), *np.max(np.asarray(q)[:, :2], 0)]] for q in loops)])     # loose lines round a face too
        k = K[np.hypot(K[:, 2] - K[:, 0], K[:, 3] - K[:, 1]) >= .3]
        if not len(k):
            return geoms
        core = np.array([*k[:, :2].min(0), *k[:, 2:].max(0)])
        size = float(math.hypot(core[2] - core[0], core[3] - core[1]))
        out = ~shut & (d > 1.2 * size) & ((B[:, 0] < core[0] - .02) | (B[:, 1] < core[1] - .02) | (B[:, 2] > core[2] + .02) | (B[:, 3] > core[3] + .02))
        n = int(out.sum())
        if not n or n > max(8, .25 * len(geoms)):
            return geoms
        r = B[~out]
        rest = math.hypot(r[:, 2].max() - r[:, 0].min(), r[:, 3].max() - r[:, 1].min())
        full = math.hypot(B[:, 2].max() - B[:, 0].min(), B[:, 3].max() - B[:, 1].min())
        if rest > .6 * full:
            return geoms
        w = widths(self.segs([g for g, o in zip(geoms, out) if o]))
        if w and float((k[:, 2:] - k[:, :2]).max()) <= 4 * max(q[0] for q in w):         # flanges and valves on a pipe: the pipe is what is meant
            return geoms
        self.left_out = n
        return [g for g, o in zip(geoms, out) if not o]

    def _in_window(self, geoms, B):
        """The window was drawn round an item and a few lines of what lies behind it (platform, walls, long pipes) only cross it: the
        lines inside are the item. None when the window was drawn across the item: then every touched line counts."""
        if not self.win:
            return None
        w = np.asarray(self.win, float)
        m = .25 * np.array([w[2] - w[0], w[3] - w[1]])
        far = (B[:, 0] < w[0] - m[0]) | (B[:, 1] < w[1] - m[1]) | (B[:, 2] > w[2] + m[0]) | (B[:, 3] > w[3] + m[1])
        n = int(far.sum())
        if not n or n > .3 * len(geoms):
            return None
        r = B[~far]
        size = np.array([r[:, 2].max() - r[:, 0].min(), r[:, 3].max() - r[:, 1].min()])
        part = size / np.maximum(w[2:] - w[:2], 1e-9)
        if part.max() < .45 or part.min() < .2:
            return None
        return [g for g, o in zip(geoms, far) if not o]

    def _measure(self):
        S = self.S = self.segs(self.geoms)
        if not len(S) or float(np.ptp(S.reshape(-1, 2), axis=0).max()) < 1e-3:
            raise ValueError("The selected lines have no size.")
        P = S.reshape(-1, 2)
        self.box = tuple(float(v) for v in (*P.min(0), *P.max(0)))
        self.layer = Counter({}) if not self.geoms else Counter(g.get("layer", "") for g in self.geoms)
        self.layer = self.layer.most_common(1)[0][0]
        self.loops = [g for g in self.geoms if "circle" not in g and g.get("closed")]
        self.circles = [tuple(map(float, g["circle"])) for g in self.geoms if "circle" in g]
        self.circles += [c for c in (SM.circle_of(g["pts"]) for g in self.loops) if c]
        self.joined = [(q, c) for q, c in GO.join([self.pts(g) for g in self.geoms if "circle" not in g and not g.get("closed")], .01)] if len(self.geoms) < 4000 else []
        self.circles += [c for c in (SM.circle_of(q) for q, k in self.joined if k) if c]
        self.circles.sort(key=lambda c: -c[2])
        self.ang = self._direction(S, P)
        Q = _turn(P, self.ang)
        lo, hi = Q.min(0), Q.max(0)
        if hi[1] - lo[1] > (hi[0] - lo[0]) * 1.0001:            # x runs along the long side
            self.ang += math.pi / 2
            Q = _turn(P, self.ang)
            lo, hi = Q.min(0), Q.max(0)
        self.ang = (self.ang + math.pi / 2) % math.pi - math.pi / 2
        if abs(self.ang + math.pi / 2) < 1e-9:
            self.ang = math.pi / 2
        Q = _turn(P, self.ang)
        self.lo, self.hi = Q.min(0), Q.max(0)
        self.L, self.W = (float(v) for v in self.hi - self.lo)
        self.c = self.back(*((self.lo + self.hi) / 2))
        self.T = Q.reshape(-1, 4)                               # the lines in the frame of the group
        self.rot = round(math.degrees(self.ang), 4)

    @staticmethod
    def _direction(S, P):
        """The direction most of its straight lines have (within 90 deg)."""
        d, n = _straight(S)
        a = np.degrees(np.arctan2(d[:, 1], d[:, 0])) % 90
        turn = np.zeros(90)
        np.add.at(turn, np.round(a).astype(int) % 90, n)
        k = int(turn.argmax())
        near = turn[[(k - 1) % 90, k, (k + 1) % 90]].sum()
        if near < .2 * n.sum():                                 # round things only
            h = SH.min_area_rect(P.tolist()) if len(P) < MANY else (0, 0, 0.0)
            return 0.0 if abs(math.degrees(h[2]) % 90) < 1e-6 or not len(d) else float(h[2]) % (math.pi / 2)
        off = (a - k + 45) % 90 - 45
        m = np.abs(off) <= 1
        v = float(k + (off[m] * n[m]).sum() / max(n[m].sum(), 1e-9)) % 90
        return 0.0 if min(v, 90 - v) < .25 else math.radians(v)

    def back(self, u, v):
        c, s = math.cos(self.ang), math.sin(self.ang)
        return float(u * c - v * s), float(u * s + v * c)

    # ------------------------------------------------------------------ what is drawn in it
    def shell(self) -> dict | None:
        """The two long sides of a barrel lying along the group: {'lo', 'hi', 'v', 'D', 'a', 'b'} (tangent lines lo/hi, ends a/b)."""
        T = self.T
        flat = np.abs(T[:, 3] - T[:, 1]) <= .025 * np.abs(T[:, 2] - T[:, 0]) + 1e-6
        T = T[flat & (np.abs(T[:, 2] - T[:, 0]) > .02 * self.L)]
        if len(T) < 2:
            return None
        lv = {}
        for x0, y0, x1, y1 in T.tolist():
            lv.setdefault(round((y0 + y1) / 2 / max(.004, .004 * self.W)), []).append((min(x0, x1), max(x0, x1), (y0 + y1) / 2))
        rows = []
        for q in lv.values():
            cov = 0.0
            for a, b in FT._union([(a, b) for a, b, _y in q]):
                cov += b - a
            rows.append((min(a for a, _b, _y in q), max(b for _a, b, _y in q), sum(y for *_x, y in q) / len(q), cov))
        best = None
        for i, p in enumerate(rows):
            for q in rows[i + 1:]:
                lo, hi, D = max(p[0], q[0]), min(p[1], q[1]), abs(p[2] - q[2])
                if hi - lo < .35 * self.L or D < .1 * self.W or min(p[3], q[3]) < .6 * (hi - lo):
                    continue
                if best is None or (hi - lo) * D > best[0]:
                    best = ((hi - lo) * D, {"lo": lo, "hi": hi, "v": (p[2] + q[2]) / 2, "D": D})
        if best is None:
            return None
        s = best[1]
        R, X = s["D"] / 2, self.T.reshape(-1, 2)
        k = (np.abs(X[:, 1] - s["v"]) >= .2 * R) & (np.abs(X[:, 1] - s["v"]) <= .95 * R)
        round_ = np.sqrt(1 - ((X[:, 1] - s["v"]) / R).clip(-.99, .99) ** 2)
        dep = []
        for d in (s["lo"] - X[:, 0], X[:, 0] - s["hi"]):
            m = k & (d > .02 * R) & (d < 1.15 * R)
            dep.append(float(np.median((d / round_)[m])) if m.sum() >= 2 else 0.0)
        s["a"], s["b"] = s["lo"] - dep[0], s["hi"] + dep[1]
        s["head"] = max(dep) / R
        return s

    def widths(self) -> list:
        """``widths`` of this group."""
        if getattr(self, "_w", None) is not None:
            return self._w
        self._w = widths(self.S)
        return self._w

    def graph(self, snap=.01, gap=.05):
        """Only the selected lines, for the engines that read a drawing."""
        if getattr(self, "_g", None) is None:
            self._g = SG.PlanarGraph(self.segs(self.all), snap, gap, False)
        return self._g

    def holds(self, x, y, tol=0.0) -> bool:
        b = self.box
        return b[0] - tol <= x <= b[2] + tol and b[1] - tol <= y <= b[3] + tol


def widths(S) -> list:
    """[(pipe OD, length, middle, direction)] of the pairs of parallel lines that are as far apart as a pipe is wide, longest first."""
    S = S[_straight(S)[1] > .04]
    d, n = _straight(S)
    out = []
    if len(S) > 1:
        U = d / n[:, None]
        for i in np.argsort(-n)[:240].tolist():
            u = U[i]
            m = np.abs(U[:, 0] * u[1] - U[:, 1] * u[0]) < .012
            m[i] = False
            k = np.nonzero(m)[0]
            if not len(k):
                continue
            w = (S[k, 0] - S[i, 0]) * -u[1] + (S[k, 1] - S[i, 1]) * u[0]
            a, b = ((S[k, j] - S[i, 0]) * u[0] + (S[k, j + 1] - S[i, 1]) * u[1] for j in (0, 2))
            lo, hi = np.maximum(np.minimum(a, b), 0), np.minimum(np.maximum(a, b), n[i])
            for j in np.argsort(np.abs(w)):
                ov = float(hi[j] - lo[j])
                if abs(w[j]) < .02 or ov < max(.04, .25 * min(n[i], n[k[j]])):
                    continue
                od = SM.std_od(abs(float(w[j])), .012)
                if od:
                    t = float(lo[j] + hi[j]) / 2
                    out.append((od, ov, (S[i, 0] + u[0] * t - u[1] * w[j] / 2, S[i, 1] + u[1] * t + u[0] * w[j] / 2), (float(u[0]), float(u[1]))))
                break                                       # the next line beyond it is not the other side of this pipe
    out.sort(key=lambda q: -q[1])
    return out


def clusters(geoms, gap=.05) -> list:
    """The group as separate things that do not touch each other: [[geom, ...], ...], from left to right."""
    if not 1 < len(geoms) <= 6000:
        return [geoms]
    B = Group._boxes(geoms)
    out = [[geoms[i] for i in g] for g in EQ._join(B, gap)]
    return sorted(out, key=lambda g: tuple(np.round(Group._boxes(g)[:, :2].min(0), 3)))


def main_parts(groups) -> list:
    """The things of a selection without the small pieces beside them (nozzles, bolts, a mark)."""
    size = [max(np.ptp(np.vstack([q[:, :2], q[:, 2:]]), axis=0)) for q in (Group._boxes(g) for g in groups)]
    return [g for g, w in zip(groups, size) if w >= .3 * max(size)]


def alike(groups) -> bool:
    """Several things of the same size (four tanks, three loading arms): then each of them is one item."""
    if len(groups) < 2:
        return False
    s = []
    for g in groups:
        B = Group._boxes(g)
        w = sorted((float(B[:, 2].max() - B[:, 0].min()), float(B[:, 3].max() - B[:, 1].min())))
        s.append(w)
    big = max(q[1] for q in s)
    return big >= .1 and all(q[1] >= .8 * big and q[0] >= .7 * max(r[0] for r in s) - .02 for q in s)


# ============================================================================ what it is
def _lib(k, round_):
    """Library type for a kind of ``equip.KB``."""
    if round_:
        return k.round_key or ("vessel_v" if k.key in ("vessel_v", "skid") else EQ.LIB.get(k.key, k.key))
    return {"vessel_v": "drum_h", "tank": "bullet"}.get(k.key) or EQ.LIB.get(k.key, k.key)


def near_texts(grp, texts, reach=1.5) -> list:
    """[(distance, text)] in and round the group, nearest first."""
    c = ((grp.box[0] + grp.box[2]) / 2, (grp.box[1] + grp.box[3]) / 2)
    r = min(reach, max(.5, .5 * grp.L))
    got = [(round(EQ.box_dist(t[1], t[2], grp.box), 2), math.dist(c, (t[1], t[2])), str(t[0])) for t in texts
           if grp.box[0] - r <= t[1] <= grp.box[2] + r and grp.box[1] - r <= t[2] <= grp.box[3] + r]
    return [(d, t) for d, _c, t in sorted(got)[:40]]


def _layers(grp) -> list:
    """[(layer, weight)]: the one most lines are on, and those whose lines alone are a good part of the group in size (hatches and bolts
    have many lines, the item itself few)."""
    by = {}
    for g in grp.geoms:
        by.setdefault(g.get("layer", ""), []).append(g)
    out = [(grp.layer, .55)]
    for lay, q in by.items() if len(by) < 60 else ():
        B = Group._boxes(q)
        part = max(B[:, 2].max() - B[:, 0].min(), B[:, 3].max() - B[:, 1].min()) / max(grp.L, 1e-9)
        if lay != grp.layer and part >= .2:
            out.append((lay, .55 if part >= .4 else .4))
    return out


def suggest(s, grp, texts=(), blocks=(), g=None) -> dict:
    """{'types': [{'key', 'conf', 'why'}], 'tag', 'fluid', 'words'}: the most likely types first."""
    score, why = {}, {}

    def add(key, w, text):
        if key and key in REGISTRY._t:
            score[key] = 1 - (1 - score.get(key, 0)) * (1 - w)
            why.setdefault(key, []).append(text)
    big, sh = max(grp.L, 1e-6), grp.shell()
    C = grp.circles[0] if grp.circles else None
    round_ = bool(C) and 2 * C[2] >= .6 * grp.L and grp.W >= .6 * grp.L
    T = near_texts(grp, texts)
    tag = fluid = ""
    for d, t in T:
        f = 1.0 if d <= .01 else .75
        for k, w, m in EQ.read_words(t):
            add(_lib(k, round_), w * f, f"text '{m}'")
        q, got = EQ.read_tag(t)
        if q and not tag:
            tag = q
            for k, w in got:
                add(_lib(k, round_), w * f, f"tag {q}")
        fluid = fluid or LB.service(t, max(score, key=score.get) if score else "") or ""
    lay = grp.layer
    for name, w, what in [(b, .7, "block") for b in blocks if b] + [(q, c, "layer") for q, c in _layers(grp)]:
        got = EQ.read_words(name)
        for k, _w, m in got:
            add(_lib(k, round_), w, f"{what} '{name[:40]}'")
        key, m = RM._word(name, round_)
        if key and not got:
            add(key, w, f"{what} '{name[:40]}'")
    pairs = grp.widths()
    long_ = sum(q[1] for q in pairs if q[1] > 4 * q[0] or q[1] > .25 * big)
    total = float(_straight(grp.S)[1].sum())
    size = max((abs(SG.area([p[:2] for p in q["pts"]])) for q in grp.loops), default=0.0)
    barrel = sh and not round_ and .15 <= sh["head"] <= 1.1 and sh["D"] >= .4 and 1.2 <= (sh["b"] - sh["a"]) / sh["D"] <= 14
    if pairs and not round_ and not barrel and 2 * long_ > .5 * total and size < 4 * pairs[0][0] * big:
        od = pairs[0][0]
        c = next((c for c in grp.circles if .3 <= 2 * c[2] <= 2.5 and c[2] * 2 > 1.2 * od), None)
        if c and 2.5 <= grp.L <= 25 and 1.6 * grp.W < grp.L and grp.W < 3:                # a round base under a long boom
            add("loading_arm", .3, f"round base Ø{2 * c[2]:.2f} m under a {grp.L:.1f} m boom")
        add("pipe_run", .35 if max(score.values(), default=0) >= .5 else .75, f"two lines {od * 1000:.0f} mm apart = {PD.nps(PD.dn_of_od(od))} pipe")
    elif not grp.loops and not grp.circles and grp.joined and len(grp.joined) <= 3 and all(not c for _q, c in grp.joined):
        role = s.roles.get(lay, "auto")
        add("pipe_run", .6 if grp.W < .002 * grp.L or role == "piping" or "PIP" in lay.upper() or "LINE" in lay.upper() else .35, "single line")
    if big <= 3 and g is not None:
        q = SM.fitting_at(g, *((grp.box[0] + grp.box[2]) / 2, (grp.box[1] + grp.box[3]) / 2))
        if q and grp.holds(q["x"], q["y"]):
            add(q["type"], .8, q["why"])
    if round_:
        D = 2 * C[2]
        said = [k for k in score if REGISTRY.get(k).fit == "D" or k in ("column", "reactor")]
        add(max(said, key=score.get) if said else "tank" if D >= 3 else "vessel_v", .5 if D >= .4 else .25, f"circle Ø{D:.2f} m")
        add("vessel_v" if D >= 3 else "column", .25, f"circle Ø{D:.2f} m")
    elif barrel:
        said = [k for k in score if k in BARRELS]
        add(max(said, key=lambda k: (any(w.startswith("text") for w in why[k]), score[k])) if said else "drum_h", .6 if said or max(score.values(), default=0) < .5 else .3, f"barrel Ø{sh['D']:.2f} m with rounded ends")
        add("hex_st", .3, "barrel")
    elif not score or max(score.values()) < .5:
        thin = grp.W <= .6 and grp.L >= 5 * max(grp.W, 1e-6)
        add("wall_solid" if thin and grp.loops else "box", .3, f"{grp.L:.2f} x {grp.W:.2f} m")
        if not thin:
            add("skid", .2, f"{grp.L:.2f} x {grp.W:.2f} m")
    for key in score:                                            # a pump is not 30 m long
        k = EQ.kind_of(key)
        if k and not k.size[0] * .6 <= big <= k.size[1] * 1.3:
            score[key] *= .5
    top = sorted(score, key=lambda k: -score[k])[:5]
    return {"types": [{"key": k, "conf": round(min(score[k], .98), 2), "why": "; ".join(dict.fromkeys(why[k][:3]))} for k in top],
            "tag": tag, "fluid": fluid, "words": [t for _d, t in T[:6]]}


# ============================================================================ place and sizes
def _r(v):
    return round(float(v), 4)


def _deg(v):
    v = float(v) % 360
    return 90.0 * round(v / 90) % 360 if abs(v - 90 * round(v / 90)) < .25 else round(v, 3)


def _dn(od):
    return PD.dn_of_od(od) or PD.near(od * 1000)


class _Seen(dict):
    """Parameters that remember which of them were measured."""

    def __init__(self, *a):
        super().__init__(*a)
        self.seen = set()

    def __setitem__(self, k, v):
        self.seen.add(k)
        super().__setitem__(k, v)


def _round(grp):
    """(x, y, D) of a thing that is round in plan."""
    if grp.circles:
        x, y, r = grp.circles[0]
        if 2 * r >= .3 * grp.W:
            return x, y, 2 * r
    return (*grp.c, grp.W)


def _arm(s, grp, g, p) -> dict:
    """A loading arm: where its riser stands, which way it points, how far it reaches and the size of its pipe."""
    if grp.circles:
        near = [c for c in grp.circles if .05 < c[2] < 1.0] or grp.circles
        x, y = near[0][:2]
    else:
        x, y = grp.c
    S = grp.S - (x, y, x, y)
    ax, ay = math.cos(grp.ang), math.sin(grp.ang)
    d, n = _straight(S)                                          # centre lines through the riser are no part of the arm
    off = np.abs(S[:, 0] * d[:, 1] - S[:, 1] * d[:, 0]) / np.maximum(n, 1e-9)
    axis = (off < .02) & (n > .3)
    P = S[~axis].reshape(-1, 2)
    if not len(P) or np.hypot(P[:, 0], P[:, 1]).max() < 1.5:
        P = S.reshape(-1, 2)
    u, v = P[:, 0] * ax + P[:, 1] * ay, -P[:, 0] * ay + P[:, 1] * ax
    L, W = (float(np.ptp(q)) for q in (u, v))
    L, W = max(L, W), min(L, W)
    ext = {0: u.max(), 90: v.max(), 180: -u.min(), 270: -v.min()}
    out, why = dict(p), ""
    pipe = [q for q in grp.widths() if q[0] <= .65]
    feed = SM._arm_feed(g, s.items, x, y, math.degrees(grp.ang) % 90) if g is not None else None
    a = max(ext, key=ext.get)
    old = next((i for i in reversed(s.items) if i.asset == "loading_arm" and not i.candidate), None)
    if ext[a] > 2 and L > 1.6 * W:                      # drawn stretched out
        if not grp.circles:                                     # no riser drawn: it stands a quarter from its back, the side of the feed pipe
            back = a if feed and abs((feed[0] - math.degrees(grp.ang) - a + 180) % 360 - 180) < 90 else (a + 180) % 360
            a = (back + 180) % 360
            k = math.radians(math.degrees(grp.ang) + back)
            x, y = x + math.cos(k) * L * .24, y + math.sin(k) * L * .24
            ext[a] = L * .74
        rot, out["reach"], why = math.degrees(grp.ang) + a, _r(min(max(ext[a], .5), 20)), "points where it is drawn"
    elif feed:
        rot, why = feed[0] + 180, f"points away from its {PD.nps(_dn(feed[1]))} pipe"
    elif old is not None:                                       # the arms of one jetty look alike
        rot, why = old.rot, f"turned like {old.id}"
        out.update({k: old.params[k] for k in ("H", "reach", "dn") if k in old.params and p.get(k) == REGISTRY.clean("loading_arm")[k]})
    else:
        rot, why = math.degrees(grp.ang) + (a if ext[a] > 1.3 * ext[(a + 180) % 360] else 0), "check the direction"
    od = feed[1] if feed else next((q[0] for q in pipe if q[0] >= .08 and q[1] > .3 * grp.L), 0)
    if od:
        out["dn"] = _dn(od)
    if "MARINE" in f"{grp.layer} {' '.join(getattr(grp, 'words', ()))}".upper() and out.get("H") == 3.0:
        out["H"] = 10.5
        if not od and out.get("dn") == 100:
            out["dn"] = 250
        if "reach" not in out or out["reach"] == p.get("reach"):
            out["reach"] = 6.0
    return {"x": x, "y": y, "rot": rot, "params": out, "why": why, "got": [k for k in out if out[k] != p.get(k)] + (["dn"] if od else [])}


def _fitting(s, grp, g, key, p) -> dict:
    """A valve or another part of a pipe: read from the drawing round it, else measured from the group itself."""
    spots = [((grp.box[0] + grp.box[2]) / 2, (grp.box[1] + grp.box[3]) / 2)] + [c[:2] for c in grp.circles[:3]]
    spots += [tuple(np.mean([q[:2] for q in l["pts"]], 0)) for l in grp.loops[:6]]
    if g is not None:
        for x, y in spots:
            q = SM.fitting_at(g, float(x), float(y), key, s.items)
            if q and grp.holds(q["x"], q["y"], .02):
                return {"x": q["x"], "y": q["y"], "rot": q["rot"], "params": {**p, **q["params"]}, "why": q["why"], "got": list(q["params"])}
    x, y = grp.c
    on = SM.on_pipe(s.items, x, y, max(.3, grp.W))
    rot, L, W = math.degrees(grp.ang), grp.L, grp.W
    if on:
        (x, y), t = on[1][:2], on[2]
        rot = math.degrees(math.atan2(t[1], t[0]))
        if abs((rot - math.degrees(grp.ang) + 45) % 180 - 45) > 45:                 # the pipe crosses the long side of the symbol
            L, W = W, L
    od = on[0].od if on else grp.widths()[0][0] if grp.widths() else 0
    dn = _dn(od) if od else FT._flange_dn(W, .06) or PD.near(W * 1000 / 1.8)
    q = {**p, "dn": dn}
    has = {a["k"] for a in REGISTRY.get(key).params}
    for k, v in (("Lv", L), ("Lr", L), ("ODf", W if W > 1.15 * PD.od(dn) else 0)):
        if k in has and v and v <= 6:
            q[k] = _r(v)
    return {"x": x, "y": y, "rot": rot, "params": q, "why": "measured from the selected lines", "got": ["dn"] + [k for k in ("Lv", "Lr", "ODf") if q.get(k) != p.get(k)]}


def fit(s, grp, key: str, params=None, g=None) -> dict:
    """Where the group stands as a library type and its parameters: {'x', 'y', 'rot', 'params', 'got' (what was measured), 'why'}."""
    t = REGISTRY.get(key)
    base = REGISTRY.clean(key, params)
    p, (x, y), rot, why, got = _Seen(base), grp.c, grp.rot, "", ()
    if key == "loading_arm":
        q = _arm(s, grp, g, p)
        x, y, rot, p, why = q["x"], q["y"], q["rot"], q["params"], q["why"]
        got = q["got"]
    elif t.category == AL.C12 or key in FITTINGS:
        q = _fitting(s, grp, g, key, p)
        x, y, rot, p, why = q["x"], q["y"], q["rot"], q["params"], q["why"]
        got = q["got"]
    elif t.fit == "D" or key in ("column", "reactor"):
        x, y, D = _round(grp)
        rot = 0.0
        if t.fit == "D":
            if "D2" in p and p["D"]:
                p["D2"] = _r(D * p["D2"] / p["D"])
            p["D"] = _r(D)
        else:                                                    # its own height, the diameter of the plan
            H = sum(float(q.lower().split("x")[1]) for q in str(p["tiers"]).split(";") if "x" in q.lower())
            p["tiers"] = f"{D:.3g}x{H:g}"
        why = f"Ø{D:.2f} m"
    elif t.fit in ("drum", "drum0") or key in ("pig_launcher", "pig_receiver"):
        b = grp.shell()
        if b:
            D, a, e = b["D"], b["a"], b["b"]
            x, y = grp.back((a + e) / 2, b["v"])
        else:
            D, a, e = grp.W, 0.0, grp.L
        if t.fit == "drum0":
            p["L"], p["D"] = _r(e - a), _r(D)
        elif t.fit == "drum":
            p["D"] = _r(D)
            if b and b["head"] > .08:                            # the heads are drawn: the straight part is the length
                h = b["head"]
                p["head"] = "hemispherical" if h > .8 else "ellipsoidal" if h > .44 else "torispherical"
                p["L"] = _r(max(b["hi"] - b["lo"], .05))
                x, y = grp.back((b["lo"] + b["hi"]) / 2, b["v"])
            else:
                p["L"] = _r(max(e - a - 2 * AL.B.head_depth(p["head"], D / 2), .05))
        else:
            p["L"], p["dnb"] = _r(grp.L), PD.near(D * 1000)
            x, y = grp.back((grp.lo[0] + grp.hi[0]) / 2, b["v"]) if b else grp.c
            thin = [q for q in grp.widths() if q[0] < .92 * D]
            p["dn"] = _dn(thin[0][0]) if thin else max((d for d in PD.DN if d < p["dnb"]), default=p["dn"])
            if b and (b["lo"] + b["hi"]) / 2 > (grp.lo[0] + grp.hi[0]) / 2 + .02 * grp.L:    # the barrel is at the other end
                rot += 180
        why = f"Ø{D:.2f} x {e - a:.2f} m"
    elif t.fit == "W":                                           # one frame of a pipe rack: the line is its span
        p["W"], rot = _r(grp.L), rot + 90
    else:
        names = {a["k"] for a in t.params}
        if "L" in names and t.place in ("point", "axis"):
            p["L"] = _r(grp.L)
        if "W" in names and t.fit != "":
            p["W"] = _r(grp.W) if grp.W > .02 else p["W"]
        if key == "manifold":
            p["sp"] = _r(max(grp.L / max(int(p["n"]), 1), .05))
            if grp.widths():
                p["dn"] = _dn(max(q[0] for q in grp.widths()))
            if grp.W > .2:
                p["Lb"] = _r(min(grp.W, 20))
        elif "dn" in names and grp.widths():
            p["dn"] = _dn(grp.widths()[0][0])
        why = f"{grp.L:.2f} x {grp.W:.2f} m"
    seen = getattr(p, "seen", ())
    p = REGISTRY.clean(key, p)
    return {"x": _r(x), "y": _r(y), "rot": _deg(rot), "params": p, "got": [k for k in p if p[k] != base[k] or k in got or k in seen], "why": why}


# ============================================================================ the pipes of the group
def pipes(grp, limit=80) -> list:
    """Every pipe that the selected lines draw with two edges, as ``smart.pipe_body`` answers, longest first."""
    grp = Group(grp.all, True) if grp.left_out else grp
    g, out = grp.graph(), []
    if g._seg_grid is None:
        return []
    inside = lambda q, x, y, w: abs(q["od"] - w) < .03 * w and min(SM._seg_d((x, y), a, b) for a, b in zip(q["path"], q["path"][1:])) < .3 * w  # noqa: E731
    tried = 0
    for od, n, (x, y), _t in grp.widths():
        if n < max(.08, .6 * od) or any(inside(q, x, y, od) for q in out):
            continue
        tried += 1
        if tried > limit:
            break
        r = SM.pipe_body(g, x, y)
        if not r or abs(r["od"] - od) > .05 * od:
            q = SH.trace_pipe(g, x, y, .55 * od, od=od)
            r = q if "od" in q and q["quality"] >= .55 else r
        if r and SH.path_length([(*p[:2], 0) for p in r["path"]]) >= max(.15, 1.2 * r["od"]) and not any(inside(q, *r["path"][len(r["path"]) // 2][:2], r["od"]) and
                                                                                                    inside(q, *r["path"][0][:2], r["od"]) for q in out):
            out.append({**r, "layer": r.get("layer") or grp.layer})
    return out


# ============================================================================ what stands there already
def _bb(it):
    P = it.footprint()
    return min(p[0] for p in P), min(p[1] for p in P), max(p[0] for p in P), max(p[1] for p in P)


HOLDS = ("skid", "pump_skid", "building", "shelter", "module", "rack", "ehouse", "control_shelter")          # other items stand in these


def there(items, new, box=None) -> list:
    """Items of the model that are the same thing as the new one: what the program or the engineer made here before.
    ``box``: the window round the selected lines."""
    area = lambda q: max((q[2] - q[0]) * (q[3] - q[1]), 1e-9)  # noqa: E731
    boxes, out = [_bb(new)] + ([box] if box else []), []
    pipe, small = new.kind == "run", new.cls in ("valve", "pipe")
    for it in items:
        if it.id == new.id or it.lock or it.kind in ("ref", "mark") or pipe != (it.kind in ("run", "pipe")):
            continue
        if pipe:
            if SM.same_pipe([_sure(it)], new.path, new.od):
                out.append(it.id)
            continue
        if (it.cls in ("valve", "pipe")) != small or not it.candidate and it.cls not in ("equipment", "vessel", "valve", "custom", "pipe") or not it.footprint():
            continue
        b = _bb(it)
        for a in boxes:
            w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
            if w <= 0 or h <= 0:
                continue
            same = w * h / (area(a) + area(b) - w * h) >= .4
            part = w * h > .8 * area(b) and area(b) < 1.1 * area(a) and new.asset not in HOLDS and it.cls in ("equipment", "vessel", "custom", "valve", "pipe")
            if same or part and (it.candidate or it.asset == new.asset):
                out.append(it.id)
                break
    return out


def _sure(it):
    q = copy.copy(it)
    q.candidate = False
    return q
