"""Detector layout optimisation (preliminary layout for hand-over to Detect3D).

A greedy start is improved by ruin and recreate (large neighbourhood search): part of the layout is taken out and built again,
what became superfluous is deleted, and the cheaper or better layout is kept.

Greedy maximisation of the monotone submodular objective  sum_p min(count_p, k)
(k = 1 for 1ooN, 2 for 2ooN) is guaranteed to reach >= (1 - 1/e) ~ 63 % of the optimum
value for the same number of detectors (Nemhauser et al., 1978); in practice it is close
to optimal for coverage problems. Existing detectors are kept fixed (EGPC §7.2: prefer
adding detectors over multiple relocations at existing sites). Detect3D's genetic-algorithm
optimiser can be used afterwards for refinement in the full 3D model.
"""
from __future__ import annotations

import math
from time import time as now
from dataclasses import replace

import numpy as np

from . import fluids as F
from . import refdata as R
from . import wind as WIND
from .coverage import beam_blocked, build_grid, detector_mask, release_points, source_basis, zone_detectors_for
from .design_basis import zone_basis
from .occlusion import project_solids
from .model import Detector, Project, Zone


BEAM = "Open path IR (OPGD)"
BEAM_PITCH = 1.0   # m, least distance of parallel beams at one level; the manufacturer's value goes in d3d_settings["beam_pitch_m"]
CROSS_TALK = 3.0   # m, neighbours closer than this get their transmitters at opposite ends
LOW_LAYER = 2.0    # m above the floor where the cold vapour of a spill lies first
BEAM_COST = 2.5  # an open-path pair is worth it when it does the work of this many point detectors
BEAM_COST_CONGESTED = 3.5  # between the machines of a congested area steel, scaffolding and people cut beams (ISA B.5.2)


def beam_cost(project: Project, zone: Zone, z: float) -> float:
    top = max([e.elevation + e.height for e in project.zone_equipment(zone.id)] or [zone.ceiling_z])
    return BEAM_COST_CONGESTED if zone.congestion == "high" and z <= top + 0.5 else BEAM_COST


def _beams(project: Project, zone: Zone, template: Detector, spacing: float, zs: list) -> list:
    """Free lines of sight across the zone, both ways and at every level; where equipment stands in the way, the free
    halves / thirds of the line (at least 6 m)."""
    solids, out = project_solids(project), []
    fl = F.zone_fluids(project, zone)
    if any(not f.ir_detectable for f in fl if F.flammable(f)):
        return out
    mx = R.GAS_DETECTOR_LIBRARY[BEAM]["max_path_m"]
    for along in ("x", "y"):
        a0, a1, b0, b1 = (zone.x0, zone.x1, zone.y0, zone.y1) if along == "x" else (zone.y0, zone.y1, zone.x0, zone.x1)
        for b in np.arange(b0 + spacing / 4, b1, spacing / 2):
            for z in zs:
                for parts in (1, 2, 3):
                    ln, hit = (a1 - a0) / parts, False
                    if ln < 6 or ln > mx:
                        continue
                    for i in range(parts):
                        p, q = a0 + i * ln, a0 + (i + 1) * ln
                        e = [(p, b, z), (q, b, z)] if along == "x" else [(b, p, z), (b, q, z)]
                        (x1, y1, _), (x2, y2, _) = e
                        c = replace(template, kind="opgd", model=BEAM, x=round(float(x1), 2), y=round(float(y1), 2), z=z,
                                    x2=round(float(x2), 2), y2=round(float(y2), 2), z2=z)
                        if beam_blocked(c, solids):
                            continue
                        hit = True
                        out.append(c)
                    if hit:
                        break
    return out


GROUND_M = 4.0      # the part of a tall zone where people, pumps and flanges are
LEVEL_M = 9.0       # flame detectors on tall columns and structures: one level about every this many metres


def _support(project: Project, zone: Zone, z: float, reach: float = 4.0):
    """f(x, y): does something tall enough to carry a detector at height z stand within reach?"""
    tall = [e for e in project.zone_equipment(zone.id) if e.elevation + e.height >= z - 2]
    return lambda x, y: any(math.hypot(max(e.x - x, x - e.x - e.length, 0), max(e.y - y, y - e.y - e.width, 0)) <= reach for e in tall)


def carrier(project: Project, zone: Zone, d: Detector) -> str:
    """Tag of the item beside a detector that is tall enough to carry it, or ""."""
    near = [(math.hypot(max(e.x - d.x, d.x - e.x - e.length, 0), max(e.y - d.y, d.y - e.y - e.width, 0)), e.tag) for e in project.zone_equipment(zone.id)
            if e.elevation + e.height >= d.z - 2]
    return min(near)[1] if near and min(near)[0] <= 4 else ""


def _carried(project: Project, zone: Zone, cands: list, mount) -> list:
    """Without the places above the usual height ``mount`` that nothing can carry (a small move must not leave the platform)."""
    if mount is None:
        return cands
    ok = {z: _support(project, zone, z) for z in {c.z for c in cands} if z > mount + 3}
    return [c for c in cands if c.z not in ok or ok[c.z](c.x, c.y)]


def ground_cover(counts, pts, zone: Zone, k: int) -> float:
    """Share of the first GROUND_M metres of a zone that ``k`` detectors see."""
    q = pts[:, 2] <= zone.floor_z + GROUND_M
    return float((counts[q] >= k).mean()) if q.any() else 1.0


def _candidates(project: Project, zone: Zone, hazard: str, template: Detector, spacing: float, beams: bool = False, levels: bool | str = True) -> list:
    """Places to try. ``levels``: True = above the height of the template only where something tall can carry a detector; "mast" = also on
    masts of their own; False = only the height of the template."""
    cands = []
    cx, cy = (zone.x0 + zone.x1) / 2, (zone.y0 + zone.y1) / 2
    if hazard == "fire":
        z = template.z
        # perimeter positions (columns / handrails) looking inwards and down
        perim = []
        nx = max(2, int((zone.x1 - zone.x0) / spacing) + 1)
        ny = max(2, int((zone.y1 - zone.y0) / spacing) + 1)
        for i in range(nx):
            x = zone.x0 + i * (zone.x1 - zone.x0) / (nx - 1)
            perim += [(x, zone.y0), (x, zone.y1)]
        for j in range(1, ny - 1):
            y = zone.y0 + j * (zone.y1 - zone.y0) / (ny - 1)
            perim += [(zone.x0, y), (zone.x1, y)]
        def look(x, y, z, tilts, at=None):
            base = round(math.degrees(math.atan2((at or (cx, cy))[1] - y, (at or (cx, cy))[0] - x)))
            for dp in (-30, 0, 30):
                for tilt in tilts:
                    cands.append(replace(template, x=round(x, 2), y=round(y, 2), z=round(z, 1), pan_deg=float((base + dp) % 360), tilt_deg=tilt))
        high = levels and zone.ceiling_z - zone.floor_z > 3 * GROUND_M
        for (x, y) in perim:
            look(x, y, z, (0, -15, -30, -45) if high else (-15, -30, -45))       # level: the upper part of a column from a distance
        E = project.zone_equipment(zone.id)
        if high and z - zone.floor_z > 4 and any(e.elevation > zone.floor_z + 1 or e.eq_type == "LP storage tank" for e in E):
            for (x, y) in perim:                          # the shadow under a sphere or a raised drum is seen from below only
                look(x, y, zone.floor_z + 2.5, (0, -15))
        if high:                                          # and from its legs, looking in between them
            for e in E:
                gap = e.elevation - zone.floor_z
                if not .8 <= gap < z - zone.floor_z or min(e.length, e.width) < 1.5:
                    continue
                zu, mid = zone.floor_z + round(min(max(gap - .4, 1.0), 2.5), 1), (e.x + e.length / 2, e.y + e.width / 2)
                along = lambda a, b: np.linspace(a - .8, b + .8, max(3, int((b - a) / max(spacing, 3.0)) + 2))  # noqa: E731
                ring = [(x, y) for x in along(e.x, e.x + e.length) for y in (e.y - .8, e.y + e.width + .8)] + \
                       [(x, y) for y in along(e.y, e.y + e.width)[1:-1] for x in (e.x - .8, e.x + e.length + .8)]
                for x, y in ring:
                    if zone.x0 <= x <= zone.x1 and zone.y0 <= y <= zone.y1:
                        look(x, y, zu, (0, -15), (mid[0] + .5 * (x - mid[0]) * (e.length > 2 * e.width), mid[1] + .5 * (y - mid[1]) * (e.width > 2 * e.length)))
        # columns: a detector near the floor never sees their upper part, so levels go up as far as something tall stands
        up = z + LEVEL_M
        while levels and up < zone.ceiling_z - 2:
            tall = [e for e in project.zone_equipment(zone.id) if e.elevation + e.height >= up - 2]
            if not tall:
                break
            ok = _support(project, zone, up)
            for (x, y) in perim:
                if levels == "mast" or ok(x, y):
                    look(x, y, up, (0, -20, -40))
            for e in tall if len(tall) > 1 else ():       # on the platform of one column, looking at the others
                w, d = e.length / 2 + .8, e.width / 2 + .8
                for x, y in ((e.x - .8, e.y + d - .8), (e.x + 2 * w - .8, e.y + d - .8), (e.x + w - .8, e.y - .8), (e.x + w - .8, e.y + 2 * d - .8)):
                    if zone.x0 <= x <= zone.x1 and zone.y0 <= y <= zone.y1:
                        look(x, y, up, (0, -20, -40))
            up += LEVEL_M
    else:
        from .placement import mount_height
        heavy = "heavier" in mount_height(project, zone, hazard)[1]
        z = min(template.z, zone.floor_z + 0.5) if heavy else template.z  # heavy gas: low (EGPC §8.2)
        xs = np.arange(zone.x0 + spacing / 2, zone.x1, spacing)
        ys = np.arange(zone.y0 + spacing / 2, zone.y1, spacing)
        zs = [z]
        if not heavy:  # a tall gas zone needs more than one level: add levels one cloud apart
            b = zone_basis(project, zone)
            step = max((b.toxic_cloud_m if hazard == "toxic" else b.gas_cloud_m) * 0.7, 1.0)
            v = zone.floor_z + step / 2
            while v < zone.ceiling_z:
                if min(abs(v - q) for q in zs) > step / 3:
                    zs.append(round(v, 1))
                v += step
            # just over the equipment nothing is in the way of a beam or a point
            top = max([t for e in project.zone_equipment(zone.id) if (t := e.elevation + e.height) <= zone.floor_z + 8] or [zone.floor_z]) + .3
            if zone.floor_z + 1 < top < zone.ceiling_z and min(abs(top - q) for q in zs) > .2:
                zs.append(round(top, 1))
        for zz in zs:
            for x in xs:
                for y in ys:
                    cands.append(replace(template, x=float(x), y=float(y), z=zz))
        if hazard == "gas" and beams:
            # points stay low for a heavy gas; a beam may also run at chest height, where it is clear of kerbs and vehicles
            up = [round(min(zone.floor_z + 1.5, zone.ceiling_z), 2)] if heavy and zone.ceiling_z - zone.floor_z > 2 else []
            cands = ([] if beams == "only" else cands) + _beams(project, zone, template, spacing, zs + up)
    return _outside_solids(project, cands)


CLEAR_M = 0.3  # a detector needs this much free space to be mounted and tested


def _outside_solids(project: Project, cands: list) -> list:
    """Without the positions inside a vessel, a wall or a machine, or closer than CLEAR_M to it. Points on a beam were
    checked as free lines already."""
    solids = project_solids(project)
    single = [c for c in cands if c.kind != "opgd"]
    if not single or not len(solids):
        return cands
    at, bad = np.array([(c.x, c.y, c.z) for c in single], float), np.zeros(len(single), bool)
    for off in ((0, 0, 0), (CLEAR_M, 0, 0), (-CLEAR_M, 0, 0), (0, CLEAR_M, 0), (0, -CLEAR_M, 0), (0, 0, -CLEAR_M)):
        bad |= np.asarray(solids.inside(at + np.array(off)), bool)
    drop = {id(c) for c, b in zip(single, bad) if b}
    return [c for c in cands if id(c) not in drop]


MAX_PTS = 5000      # points the search works on; the result is always checked on the whole grid
ROUNDS = {"fast": 0, "normal": 400, "best": 3000}
ROUND_S = {"fast": 0.0, "normal": 2.5, "best": 14.0}   # and never longer than this per zone


class _Search:
    """Fewest detectors (by cost) for a target, or the most coverage for a number of them: greedy start, then ruin and
    recreate (large neighbourhood search) with reverse deletion. Seeded: the same study gives the same layout."""

    def __init__(self, masks, cost, base, k, target, budget, clash, low, low_c, leak, cost_cap=None, wind=None, wind_goal=0.0, parts=()):
        self.M, self.Mf, self.cost, self.k, self.target = masks, masks.astype(np.float32), cost, k, target
        self.base, self.budget, self.clash, self.low, self.low_c, self.leak = base, budget, clash, low, low_c, leak
        # points of the sample: the graded volume, the leak sources, the cloud of every source in every wind (with its weight)
        self.w = np.zeros(0) if wind is None else np.asarray(wind, float)
        self.n, self.taken0 = masks.shape[1] - len(leak) - len(self.w), clash(None)
        self.e, self.wind_goal = self.n + len(leak), wind_goal
        self.pt = np.ones(masks.shape[1], bool)
        self.pt[self.n:] = False                          # leak sources: extra points at the end, not part of the percentage
        self.leak_max = np.minimum(masks[:, self.n:self.e].any(axis=0) + base[self.n:self.e], 1) if len(leak) else np.zeros(0)
        self.low_goal = target
        # the pieces of the graded volume: each one reaches the target, or what the places allow
        self.parts = [(m, min(target, float((base[:self.n][m] + masks[:, :self.n][:, m].sum(axis=0) >= k).mean()))) for m in parts] if target < 2 else []

    def short(self, cn):
        """The pieces of the graded volume that are still below their goal."""
        return [(m, g) for m, g in self.parts if float((cn[:self.n][m] >= self.k).mean()) < g - 1e-9]

    def cov(self, cn):
        return float((cn[:self.n] >= self.k).mean())

    def blown(self, cn):
        """Share of the outcomes source x wind that enough detectors notice."""
        return float(self.w[cn[self.e:] >= self.k].sum()) if len(self.w) else 0.0

    def partly(self, cn):
        return float(self.w @ np.minimum(cn[self.e:], self.k)) / self.k

    def windy(self, cn):
        return self.wind_goal > 0 and self.blown(cn) < self.wind_goal - 1e-9

    def miss(self, cn):
        """What is still open besides the percentage: the floor layer of a cold spill, leak sources nobody sees."""
        lay = bool(self.low.any()) and float((cn[self.low] >= self.k).mean()) < self.low_goal - 1e-9
        return lay, bool((np.minimum(cn[self.n:self.e], 1) < self.leak_max).any()), bool(self.short(cn))

    def full(self, cn):
        return self.cov(cn) >= self.target - 1e-9 and not any(self.miss(cn)) and not self.windy(cn)

    def counts(self, S):
        return self.base + self.M[S].sum(axis=0, dtype=np.int16) if S else self.base.copy()

    def value(self, S, cn=None):
        """Higher is better: the target first, then cost, then coverage beyond it."""
        cn = self.counts(S) if cn is None else cn
        c, score = float(self.cost[S].sum()), self.cov(cn) + .02 * float(np.minimum(cn[:self.n], self.k).mean()) / self.k + (self.blown(cn) + .1 * self.partly(cn) if len(self.w) else 0)
        return (1, -c, score) if self.full(cn) and self.target < 2 else (0, score, -c)

    def grow(self, S, rng=None, cap=None, ban=None):
        S, cn, used = list(S), self.counts(S), self.taken0.copy() if ban is None else self.taken0 | ban
        for i in S:
            used |= self.clash(i)
        low = self.low.copy()
        while len(S) < self.budget:
            lay, leak, _part = self.miss(cn)
            part = self.short(cn)
            blow = self.windy(cn)
            if self.cov(cn) >= self.target - 1e-9 and not leak and not blow and not part and not (lay and low.any()):
                break
            need = (cn < self.k) & self.pt
            first = bool(low.any()) and lay and bool((self.low_c & ~used).any())
            if first:
                need &= low
            left = self.k * self.n * max(self.target - self.cov(cn), 0) + 1      # near the target a point is enough
            if part and not first and self.cov(cn) >= self.target - 1e-9:        # the whole is there, a piece of it is not
                need[:self.n] &= np.any([m for m, _g in part], axis=0)
                left = self.k * sum(max(g * m.sum() - (cn[:self.n][m] >= self.k).sum(), 0) for m, g in part) + 1
            gains = self.Mf @ need.astype(np.float32)
            gains = np.minimum(gains, left) / self.cost
            if len(self.w) and not first:             # wanted: as heavy as the volume; else it only chooses between places that are equally good
                gains = gains + (self.Mf[:, self.e:] @ (self.w * (cn[self.e:] < self.k)).astype(np.float32)) * self.n * (1.0 if blow else .1) / self.cost
            if leak and not first:
                gains = gains + (self.Mf[:, self.n:self.e] @ (cn[self.n:self.e] < 1).astype(np.float32)) * .1 * self.n
            if rng is not None:
                gains = gains * (1 + .25 * rng.random(len(gains)))
            gains[used] = -1
            if first:
                gains[~self.low_c] = -1
            b = int(np.argmax(gains))
            if gains[b] <= 0:
                if first:
                    low[:] = False                        # nothing more to win on the floor
                    self.low_goal = min(self.low_goal, float((cn[self.low] >= self.k).mean()))
                    continue
                break
            used |= self.clash(b)
            cn = cn + self.M[b]
            S.append(b)
            if cap is not None and self.cost[S].sum() > cap:
                break
        return S, cn

    def prune(self, S, cn):
        """Take out what the others make superfluous, the dearest and least useful first."""
        if not self.full(cn):
            return S, cn
        for i in sorted(S, key=lambda q: (-self.cost[q], float((self.M[q] & (cn == self.k)).sum()))):
            less = cn - self.M[i]
            if self.full(less):
                S, cn = [q for q in S if q != i], less
        return S, cn

    def swap(self, S, out):
        """Take ``out`` away and put the one candidate back that does the most: exact for two against one."""
        T = [q for q in S if q not in out]
        cn, used = self.counts(T), self.taken0.copy()
        for i in T:
            used |= self.clash(i)
        gain = self.Mf[:, :self.n] @ ((cn[:self.n] == self.k - 1).astype(np.float32))
        if len(self.w):
            gain = gain + (self.Mf[:, self.e:] @ (self.w * (cn[self.e:] == self.k - 1)).astype(np.float32)) * self.n * (1.0 if self.wind_goal else .2)
        gain[used] = -1
        b = int(np.argmax(gain))
        return (T + [b], cn + self.M[b]) if gain[b] > 0 else (T, cn)

    def run(self, rounds, until, at, progress=None, starts=(), bans=()):
        best, val = [], self.value([])
        for S, ban in [(s, None) for s in starts] + [([], b) for b in (None, *bans)]:
            S, cn = self.prune(*self.grow(S, ban=ban))
            if self.value(S, cn) > val:
                best, val = S, self.value(S, cn)
        rng, idle = np.random.default_rng(7), 0
        for r in range(rounds):
            if len(best) < 2 or now() > until or idle > rounds // 3:
                break
            if r % 2 and val[0]:
                i = best[int(rng.integers(len(best)))]
                near = [best[j] for j in np.argsort(((at[best] - at[i]) ** 2).sum(1))[1:4]]
                T, ct = self.swap(best, (i, near[int(rng.integers(len(near)))]))
                v = self.value(T, ct)
                idle += 1
                if v > val:
                    best, val, idle = T, v, 0
                continue
            q = int(rng.integers(1, max(min(len(best), 6), 2 + len(best) // 3) + 1))
            if rng.random() < .6:                         # a neighbourhood; otherwise anywhere
                c = at[best[int(rng.integers(len(best)))]]
                out = set(np.argsort(((at[best] - c) ** 2).sum(1))[:q].tolist())
            else:
                out = set(rng.permutation(len(best))[:q].tolist())
            keep = [b for i, b in enumerate(best) if i not in out]
            T, ct = self.prune(*self.grow(keep, rng, float(self.cost[best].sum()) if val[0] else None))
            v = self.value(T, ct)
            idle += 1
            if v > val:
                if v[:2] != val[:2]:
                    idle = 0
                best, val = T, v
            if progress:
                progress(60 + int(35 * r / max(rounds, 1)))
        return self.squeeze(best, rng, rounds, until, at) if rounds and self.target < 2 and self.value(best)[0] else best

    def squeeze(self, S, rng, rounds, until, at):
        """One detector less, then move the others until the target is met again: the way to a smaller number leads through layouts that
        miss the target, which ruin and recreate never keeps. Repeated until a number cannot be reached."""
        def score(cn):
            return self.cov(cn) + .15 * float(np.minimum(cn[:self.n], self.k).mean()) / self.k - .02 * sum(self.miss(cn)) + (min(self.blown(cn), self.wind_goal) + .15 * self.partly(cn) if self.wind_goal else 0)
        while len(S) > self.k:
            cn = self.counts(S)
            T = [q for q in S if q != max(S, key=lambda q: score(cn - self.M[q]) + 1e-3 * self.cost[q])]
            most, cn = float(self.cost[S].sum()) - .5, self.counts(T)
            now_s, idle, found = score(cn), 0, self.full(cn)
            while not found and idle < rounds and now() < until:
                idle += 1
                m = int(rng.integers(1, min(3, len(T)) + 1))
                i = T[int(rng.integers(len(T)))]
                near = np.argsort(((at[T] - at[i]) ** 2).sum(1))[:m + 2]
                out = {T[j] for j in rng.permutation(near)[:m]}
                U = [q for q in T if q not in out]
                cu, used, room = self.counts(U), self.taken0.copy(), most - float(self.cost[U].sum())
                for q in U:
                    used |= self.clash(q)
                while room >= self.cost.min() - 1e-9:
                    w = (cu == self.k - 1) * 1.0 + (cu < self.k - 1) * (.35 + .3 * rng.random())
                    w[self.n:] = (cu[self.n:] < 1) * .03 * self.n
                    g = (self.Mf @ w.astype(np.float32)) / self.cost * (1 + .12 * rng.random(len(self.cost)))
                    g[used | (self.cost > room + 1e-9)] = -1
                    b = int(np.argmax(g))
                    if g[b] <= 0:
                        break
                    U.append(b)
                    cu, room = cu + self.M[b], room - float(self.cost[b])
                    used |= self.clash(b)
                v = score(cu)
                if v > now_s - .004 * rng.random():         # a little worse is allowed, to get out of a dead end
                    idle = idle if v <= now_s + 1e-9 else max(idle - rounds // 8, 0)
                    T, now_s, found = U, v, self.full(cu)
            if not found:
                return S
            S = T
        return S


def optimise(project: Project, zone: Zone, hazard: str, template: Detector, target: float,
             voting_k: int = 2, max_new: int = 20, spacing: float = 3.0, res: float | None = None,
             progress=None, beams: bool | str = False, quality: str = "normal", leaks: bool = False, price: float | None = None,
             exact: bool = False, levels: bool | str = True) -> tuple[list, list]:
    """Return (new_detectors, history[(n_added, coverage)]); what stands in the project already stays and counts.

    ``beams``: open-path pairs next to the points (True) or "only". ``price``: cost of a pair in point detectors.
    ``leaks``: every confirmed leak source of the zone must be seen by one detector. ``exact``: use max_new detectors for the
    most coverage, whatever the target. ``quality``: fast (greedy only) | normal | best. ``levels``: see _candidates."""
    grid = build_grid(project, zone, res, hazard=hazard)
    pts = grid.pts[grid.graded]
    n = len(pts)
    if n == 0:
        return [], []
    from .ranking import rank_zone
    if (rk := rank_zone(project, zone)[hazard]).strict and abs(target - rk.target) < 1e-9:
        target += 1e-4                             # grade A* asks for more than its target
    solids = project_solids(project)
    extra = np.array([(q[0], q[1], q[5] + (.5 if hazard == "fire" else 0)) for _n, k, q in release_points(project, zone, hazard) if k == "leak"], float).reshape(-1, 3) \
        if (leaks or source_basis(project, zone, hazard)) and hazard != "toxic" else np.zeros((0, 3))     # near the sources: none is left out
    pick = np.sort(np.random.default_rng(3).choice(n, MAX_PTS, replace=False)) if n > 1.5 * MAX_PTS else np.arange(n)
    gone, blow_w, _who = WIND.outcomes(project, zone, hazard) if hazard != "fire" else (np.zeros((0, 3)), np.zeros(0), [])     # the cloud of every source in every wind
    split = [m for _n, _b, m in WIND.pieces(project, zone, hazard, pts[pick]) if m.any()]       # sub-zones: none is left behind
    split = split if len(split) > 1 else []
    must_blow = len(gone) > 0 and WIND.settings(project)["use"] == "target"
    some = np.concatenate([pts[pick], extra, gone])
    have = zone_detectors_for(project, zone, hazard)

    basis = zone_basis(project, zone)

    def see(d, p):
        return detector_mask(project, zone, d, hazard, p, solids, basis)

    base_all = np.zeros(n, np.int16)
    base = np.zeros(len(some), np.int16)
    for d in have:
        base_all += see(d, pts)
        base += see(d, some)

    def cov(cn):
        return float((cn >= voting_k).mean())

    cands = _candidates(project, zone, hazard, template, spacing, beams, levels)
    while hazard != "fire" and quality != "fast" and len(cands) < 150 and spacing > 1.6:      # a small place: finer from the start
        spacing /= 2
        cands = _candidates(project, zone, hazard, template, spacing, beams, levels)
    if not cands or max_new < 1 or not exact and cov(base_all) >= target and not len(extra) and not must_blow and all(cov(base_all[pick][m]) >= target for m in split):
        return [], [(0, cov(base_all))]
    pitch = float(project.d3d_settings.get("beam_pitch_m") or BEAM_PITCH)
    # two detectors on one spot are blinded by the same obstruction and are no independent vote
    apart = min(3.0, max(zone.x1 - zone.x0, zone.y1 - zone.y0) / 6) if hazard == "fire" else 1.0
    cold = hazard != "fire" and any(f.buoyancy == "cold" for f in F.zone_fluids(project, zone)) and zone.ceiling_z - zone.floor_z > LOW_LAYER + 1
    tall = hazard == "fire" and zone.ceiling_z - zone.floor_z > 3 * GROUND_M
    pool: list = []        # [(candidate, mask on the sample)]; the keys keep a place from being tried twice
    known: set = set()

    def add(new):
        for i, c in enumerate(new):
            key = (c.kind, round(c.x, 1), round(c.y, 1), round(c.z, 1), round(c.pan_deg), round(c.tilt_deg), round(c.x2, 1), round(c.y2, 1))
            if key not in known:
                known.add(key)
                m = see(c, some)
                if m.any():
                    pool.append((c, m))
            if progress and i % 25 == 0:
                progress(int(60 * i / len(new)))

    def solve(goal, starts=(), share=.5, ground=True):
        """Search over the pool; ``starts``: layouts found so far."""
        cs, masks = [c for c, _m in pool], np.array([m for _c, m in pool], bool)
        at, far = np.array([(c.x, c.y, c.z) for c in cs], float), np.array([(c.x2, c.y2) for c in cs], float)
        opgd = np.array([c.kind == "opgd" for c in cs])
        cost = np.array([(price or beam_cost(project, zone, c.z)) if c.kind == "opgd" else 1.0 for c in cs])
        for z in {c.z for c in cs if c.kind == "flame" and c.z > template.z + 3}:      # up there without a column beside it: a mast of its own
            ok = _support(project, zone, z)
            for i, c in enumerate(cs):
                if c.kind == "flame" and c.z == z and not ok(c.x, c.y):
                    cost[i] = 1.4

        def close(d):  # one flame detector above the other counts as one spot, gas detectors at two heights do not
            beam = d.kind == "opgd"
            near = pitch - .01 if beam else apart
            q = (opgd == beam) & (np.hypot(at[:, 0] - d.x, at[:, 1] - d.y) < near - 1e-6)
            if hazard != "fire":
                q &= np.abs(at[:, 2] - d.z) < apart - 1e-6
                if beam:
                    q &= np.hypot(far[:, 0] - d.x2, far[:, 1] - d.y2) < near
            return q
        memo: dict = {}

        def clash(i):
            if i not in memo:
                memo[i] = close(cs[i]) if i is not None else np.any([close(d) for d in project.detectors], axis=0) \
                    if project.detectors else np.zeros(len(cs), bool)
            return memo[i]
        # cold vapour (LNG, ammonia): the layer on the floor reaches the target first, with detectors that hang in it
        low = np.zeros(len(some), bool)
        if cold:
            low[:len(pick)] = some[:len(pick), 2] <= zone.floor_z + LOW_LAYER
        low_c = at[:, 2] <= zone.floor_z + LOW_LAYER
        # what no place can notice is not asked for (a cloud blown out of the zone): the figure beside the layout says it
        most = float(blow_w[(base + masks.sum(axis=0))[-len(gone):] >= voting_k].sum()) if must_blow else 0.0
        reach = min(target, most)
        if tall and ground and goal <= 1:  # high up there is much volume and little that leaks: the first metres have to reach the target by themselves
            low[:len(pick)] = some[:len(pick), 2] <= zone.floor_z + GROUND_M
            low_c = np.ones(len(cs), bool)
        where, rounds = {id(c): i for i, c in enumerate(cs)}, ROUNDS.get(quality, 400)
        first = [[where[id(c)] for c in t] for t in starts]
        if source_basis(project, zone, hazard) and rounds and masks.size < 4e6:       # few points round a few sources: cheap, so look longer (the time limit stays)
            rounds *= 4
        bans, time = (opgd, ~opgd) if opgd.any() and not opgd.all() else (), max(until - now(), .3) * share
        if len(gone):                                  # the fewest without the wind, then the best places for it: it never makes the number larger by itself
            calm = _Search(masks[:, :-len(gone)], cost, base[:-len(gone)], voting_k, goal, max_new, clash, low[:-len(gone)], low_c, extra, parts=split)
            first.append(calm.run(rounds, now() + time * .6, at, progress, list(first), bans))
            time *= .7
        s = _Search(masks, cost, base, voting_k, goal, max_new, clash, low, low_c, extra, wind=blow_w if len(gone) else None, wind_goal=reach if must_blow else 0.0, parts=split)
        S = s.run(rounds, now() + time, at, progress, first, bans)
        return [cs[i] for i in S], s.value(S)

    add(cands)
    until = now() + ROUND_S.get(quality, 2.5)
    if not pool:
        return [], [(0, cov(base_all))]
    goal = 2.0 if exact else target
    chosen, val = solve(goal)
    step = spacing
    for _ in range({"fast": 0, "normal": 2, "best": 4}.get(quality, 2)):
        if not chosen:
            break
        step /= 2
        if step < .4:
            break
        # better places next to the ones that were chosen; a finer grid everywhere while the target is out of reach
        near = _carried(project, zone, [q for c in chosen for q in _around(c, step, hazard)], template.z if hazard == "fire" and levels is True else None)
        if not val[0] and not exact and len(chosen) < max_new and len(pool) < 4000:
            near += _candidates(project, zone, hazard, template, max(step, .8), beams, levels)
        add([q for q in _outside_solids(project, near) if zone.x0 <= q.x <= zone.x1 and zone.y0 <= q.y <= zone.y1
             and (q.kind != "opgd" or zone.x0 <= q.x2 <= zone.x1 and zone.y0 <= q.y2 <= zone.y1)])
        was = val
        chosen, val = solve(goal, [chosen])
        if val[0] and val[:2] == was[:2] and (quality != "best" or now() > until):
            break
    if tall and not exact and chosen and ground_cover(base_all + np.sum([see(c, pts) for c in chosen], axis=0, dtype=np.int16), pts, zone, voting_k) < target - .005:
        # the first metres stay below the target whatever is tried: no detector is spent on that (auto_layout says it)
        few, v2 = solve(goal, [], ground=False)
        if v2[0] and len(few) < len(chosen):
            chosen, val, tall = few, v2, False
    full, cn = [], base_all
    for _ in range(4):
        full = [see(c, pts) for c in chosen]
        cn = base_all + np.sum(full, axis=0, dtype=np.int16) if full else base_all
        if exact or cov(cn) >= target or cov(cn) < target - .05 or len(chosen) >= max_new:
            break
        goal = min(goal + max(target - cov(cn), 0) + .002, 1.0)     # the sample was kinder than the whole grid
        chosen, val = solve(goal, [chosen])
    # in the order of their gain: the engineer may stop earlier
    full = [see(c, pts) for c in chosen]                 # of the last choice, which may be newer than the last check
    order, cn, history, rest = [], base_all, [(0, cov(base_all))], list(range(len(chosen)))
    while rest:
        b = max(rest, key=lambda i: (float((np.minimum(cn + full[i], voting_k) - np.minimum(cn, voting_k)).sum()) / (2.5 if chosen[i].kind == "opgd" else 1)))
        rest.remove(b)
        cn = cn + full[b]
        order.append(chosen[b])
        history.append((len(order), cov(cn)))
    chosen = order
    _alternate(chosen, [d for d in project.detectors if d.kind == "opgd"])
    prefix = {"fire": "FD", "gas": "GD", "toxic": "TD"}[hazard]
    existing = {d.tag for d in project.detectors}
    for c in chosen:
        k, pre = 1, "OP" if c.kind == "opgd" else prefix
        while f"{pre}-{k:03d}" in existing:
            k += 1
        c.tag = f"{pre}-{k:03d}"
        c.id = Detector().id
        c.zone_id = zone.id
        existing.add(c.tag)
    if progress:
        progress(100)
    return chosen, history


def _around(c: Detector, step: float, hazard: str) -> list:
    """The same detector a little to each side, and turned a little."""
    r = lambda v: round(float(v), 1)  # noqa: E731
    out = []
    if c.kind == "opgd":
        w = math.atan2(c.y2 - c.y, c.x2 - c.x)
        for k in (-1, 1):
            dx, dy = -math.sin(w) * k * step, math.cos(w) * k * step
            out.append(replace(c, x=r(c.x + dx), y=r(c.y + dy), x2=r(c.x2 + dx), y2=r(c.y2 + dy)))
        return out
    for dx, dy in ((step, 0), (-step, 0), (0, step), (0, -step)):
        out.append(replace(c, x=r(c.x + dx), y=r(c.y + dy)))
    if c.kind == "flame":
        out = [q for q in out if abs(q.x - c.x) > .01 or abs(q.y - c.y) > .01]
        out += [replace(c, pan_deg=float((c.pan_deg + p) % 360), tilt_deg=float(min(max(c.tilt_deg + t, -75), -5)))
                for p, t in ((-15, 0), (15, 0), (0, -8), (0, 8))]
    return out


def _alternate(new: list, have: list):
    """A receiver must not look into the transmitter of the beam beside it: turn every second beam round."""
    done = list(have)
    way = lambda d: math.atan2(d.y2 - d.y, d.x2 - d.x)  # noqa: E731
    for d in sorted((q for q in new if q.kind == "opgd"), key=lambda q: (round(q.y + q.x + q.y2 + q.x2, 1), q.z)):
        off = lambda q: abs((q.x - d.x) * math.sin(way(d)) - (q.y - d.y) * math.cos(way(d)))  # noqa: E731
        near = [q for q in done if abs(math.sin(way(q) - way(d))) < .05 and off(q) < CROSS_TALK]
        if near:
            q = min(near, key=off)
            stacked = off(q) < .5                  # over the same line on the plan: transmitters above each other, readable on the drawing
            if (math.cos(way(q) - way(d)) > 0) != stacked:
                d.x, d.y, d.z, d.x2, d.y2, d.z2 = d.x2, d.y2, d.z2, d.x, d.y, d.z
        done.append(d)


AIM_TILTS = (-10.0, -20.0, -30.0, -45.0, -60.0)


def improve_existing(project: Project, zone: Zone, hazard: str, target: float, voting_k: int = 2, slack: float = 3.0,
                     max_moves: int = 2, res: float | None = None) -> tuple[list, float, float]:
    """The order of EGPC 7.2 for an operating plant, before anything is added: (a) turn the flame detectors, (b) one or two
    small moves within the cable slack. The detectors of the project are not touched.

    Returns ([{"id", "tag", "what": "aim" | "move", "old": {...}, "new": {...}}], coverage before, coverage after)."""
    grid = build_grid(project, zone, res, hazard=hazard)
    pts = grid.pts[grid.graded]
    votes = zone_detectors_for(project, zone, hazard)
    flagged = any(d.existing for d in project.detectors)
    mine = [i for i, d in enumerate(votes) if d.existing or not flagged]
    if not len(pts) or not mine:
        return [], 0.0, 0.0
    solids, n = project_solids(project), len(pts)
    now = [replace(d) for d in votes]
    masks = [detector_mask(project, zone, d, hazard, pts, solids) for d in now]
    total = np.sum(masks, axis=0).astype(np.int16)

    def score(cn):  # coverage first, then points on the way to it
        return float((cn >= voting_k).sum()) / n + 0.05 * float(np.minimum(cn, voting_k).sum()) / (n * voting_k)

    def cov(cn):
        return float((cn >= voting_k).sum()) / n

    def aims(d):
        if d.kind != "flame":
            return [d]
        return [replace(d, pan_deg=float(p), tilt_deg=t) for p in range(0, 360, 15) for t in AIM_TILTS]

    cache: dict = {}

    def best_of(i, options, key):
        if key not in cache:
            cache[key] = [(o, detector_mask(project, zone, o, hazard, pts, solids)) for o in options]
        rest = total - masks[i]
        o, m = max(cache[key], key=lambda q: score(rest + q[1]))
        return score(rest + m), o, m

    before = cov(total)

    def improve(make, limit):
        nonlocal total
        for _ in range(limit):
            if cov(total) >= target:
                return
            have = score(total)
            found = max((best_of(i, *make(i)) + (i,) for i in mine), key=lambda q: q[0])
            if found[0] <= have + 1e-3:
                return
            _s, o, m, i = found
            total = total - masks[i] + m
            now[i], masks[i] = o, m

    if hazard == "fire":
        improve(lambda i: (aims(now[i]), ("a", i, now[i].x, now[i].y, now[i].z)), 3 * len(mine))
    moved: set = set()

    def places(i):
        d = votes[i]
        out = []
        if slack > 0 and (i in moved or len(moved) < max_moves):
            for r in (slack / 2, slack):
                for a in range(0, 360, 45):
                    dx, dy = r * math.cos(math.radians(a)), r * math.sin(math.radians(a))
                    x, y = round(d.x + dx, 2), round(d.y + dy, 2)
                    if zone.x0 - 1 <= x <= zone.x1 + 1 and zone.y0 - 1 <= y <= zone.y1 + 1:
                        q = replace(d, x=x, y=y, pan_deg=now[i].pan_deg, tilt_deg=now[i].tilt_deg)
                        if q.kind == "opgd":
                            q = replace(q, x2=round(d.x2 + dx, 2), y2=round(d.y2 + dy, 2))
                        out += [q] if q.kind != "flame" else [replace(q, pan_deg=float((q.pan_deg + p) % 360)) for p in (-30, 0, 30)]
        return _outside_solids(project, out)

    for _ in range(max_moves):
        if cov(total) >= target:
            break
        have, found = score(total), None
        for i in mine:
            opts = places(i)
            if not opts:
                continue
            q = best_of(i, opts, ("m", i, now[i].pan_deg, now[i].tilt_deg)) + (i,)
            if found is None or q[0] > found[0]:
                found = q
        if not found or found[0] <= have + 0.01:  # a move costs a shutdown and a permit: only for a real gain
            break
        _s, o, m, i = found
        total = total - masks[i] + m
        now[i], masks[i] = o, m
        moved.add(i)
    keys = ("x", "y", "z", "pan_deg", "tilt_deg", "x2", "y2", "z2")
    changes = []
    for i in mine:
        a, b = votes[i], now[i]
        old, new = {k: getattr(a, k) for k in keys}, {k: getattr(b, k) for k in keys}
        if old != new:
            changes.append({"id": a.id, "tag": a.tag, "what": "move" if (a.x, a.y, a.z) != (b.x, b.y, b.z) else "aim", "old": old, "new": new})
    return changes, before, cov(total)
