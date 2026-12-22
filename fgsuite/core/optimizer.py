"""Greedy detector layout optimisation (preliminary layout for hand-over to Detect3D).

Greedy maximisation of the monotone submodular objective  sum_p min(count_p, k)
(k = 1 for 1ooN, 2 for 2ooN) is guaranteed to reach >= (1 - 1/e) ~ 63 % of the optimum
value for the same number of detectors (Nemhauser et al., 1978); in practice it is close
to optimal for coverage problems. Existing detectors are kept fixed (EGPC §7.2: prefer
adding detectors over multiple relocations at existing sites). Detect3D's genetic-algorithm
optimiser can be used afterwards for refinement in the full 3D model.
"""
from __future__ import annotations

import math
from dataclasses import replace

import numpy as np

from . import fluids as F
from . import refdata as R
from .coverage import build_grid, detector_mask, zone_detectors_for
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
                        if solids.blocked(np.array(e[0], float), np.array([e[1]], float))[0]:
                            continue
                        hit = True
                        (x1, y1, _), (x2, y2, _) = e
                        out.append(replace(template, kind="opgd", model=BEAM, x=round(float(x1), 2), y=round(float(y1), 2), z=z,
                                           x2=round(float(x2), 2), y2=round(float(y2), 2), z2=z))
                    if hit:
                        break
    return out


def _candidates(project: Project, zone: Zone, hazard: str, template: Detector, spacing: float, beams: bool = False) -> list:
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
        for (x, y) in perim:
            base = round(math.degrees(math.atan2(cy - y, cx - x)))
            for dp in (-30, 0, 30):
                for tilt in (-15, -30, -45):
                    cands.append(replace(template, x=round(x, 2), y=round(y, 2), z=z, pan_deg=float((base + dp) % 360), tilt_deg=tilt))
    else:
        from .placement import mount_height
        heavy = "heavier" in mount_height(project, zone, hazard)[1]
        z = min(template.z, zone.floor_z + 0.5) if heavy else template.z  # heavy gas: low (EGPC §8.2)
        xs = np.arange(zone.x0 + spacing / 2, zone.x1, spacing)
        ys = np.arange(zone.y0 + spacing / 2, zone.y1, spacing)
        zs = [z]
        if not heavy:  # a tall gas zone needs more than one level: add levels one cloud apart
            from .design_basis import zone_basis
            b = zone_basis(project, zone)
            step = max((b.toxic_cloud_m if hazard == "toxic" else b.gas_cloud_m) * 0.7, 1.0)
            v = zone.floor_z + step / 2
            while v < zone.ceiling_z:
                if min(abs(v - q) for q in zs) > step / 3:
                    zs.append(round(v, 1))
                v += step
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


def optimise(project: Project, zone: Zone, hazard: str, template: Detector, target: float,
             voting_k: int = 2, max_new: int = 20, spacing: float = 3.0, res: float | None = None,
             progress=None, beams: bool | str = False) -> tuple[list, list]:
    """Return (new_detectors, history[(n_added, coverage)]). ``beams``: open-path pairs next to the points (True) or "only"."""
    grid = build_grid(project, zone, res)
    g = grid.graded
    pts = grid.pts[g]
    n = len(pts)
    if n == 0:
        return [], []
    solids = project_solids(project)
    counts = np.zeros(n, np.int16)
    for d in zone_detectors_for(project, zone, hazard):
        counts += detector_mask(project, zone, d, hazard, pts, solids)
    cands = _candidates(project, zone, hazard, template, spacing, beams)
    cost = np.array([beam_cost(project, zone, c.z) if c.kind == "opgd" else 1.0 for c in cands])
    masks = []
    for i, c in enumerate(cands):
        masks.append(detector_mask(project, zone, c, hazard, pts, solids))
        if progress and i % 25 == 0:
            progress(int(60 * i / max(len(cands), 1)))
    masks = np.array(masks, bool) if masks else np.zeros((0, n), bool)

    def cov(cn):
        return float((cn >= voting_k).sum()) / n

    chosen, history = [], [(0, cov(counts))]
    used = np.zeros(len(cands), bool)
    at = np.array([(c.x, c.y, c.z) for c in cands], float).reshape(-1, 3)
    # two detectors on one spot are blinded by the same obstruction and are no independent vote
    pitch = float(project.d3d_settings.get("beam_pitch_m") or BEAM_PITCH)
    apart = min(3.0, max(zone.x1 - zone.x0, zone.y1 - zone.y0) / 6) if hazard == "fire" else 1.0

    def close(d):  # one flame detector above the other counts as one spot, gas detectors at two heights do not
        near = pitch - .01 if d.kind == "opgd" else apart
        q = np.array([c.kind == d.kind for c in cands]) & (np.hypot(at[:, 0] - d.x, at[:, 1] - d.y) < near)
        if hazard != "fire":
            q &= np.abs(at[:, 2] - d.z) < apart
            if d.kind == "opgd":
                q &= np.array([math.hypot(c.x2 - d.x2, c.y2 - d.y2) < near for c in cands])
        return q

    if len(cands):
        for d in project.detectors:
            used |= close(d)
    # cold vapour (LNG, ammonia): the layer on the floor reaches the target first, with detectors that hang in it
    low = np.zeros(n, bool)
    if hazard != "fire" and any(f.buoyancy == "cold" for f in F.zone_fluids(project, zone)) and zone.ceiling_z - zone.floor_z > LOW_LAYER + 1:
        low = pts[:, 2] <= zone.floor_z + LOW_LAYER
    low_c = at[:, 2] <= zone.floor_z + LOW_LAYER if len(cands) else np.zeros(0, bool)
    for step in range(max_new):
        if cov(counts) >= target or len(cands) == 0:
            break
        need = counts < voting_k  # points that still gain from another detector
        first = bool(low.any()) and float((counts[low] >= voting_k).mean()) < target and bool((low_c & ~used).any())
        if first:
            need = need & low
        gains = (masks & need[None, :]).sum(axis=1).astype(float)
        left = voting_k * n * max(target - cov(counts), 0) + 1  # gain that still counts: near the target a point is enough
        gains = np.minimum(gains, left) / cost
        gains[used] = -1
        if first:
            gains[~low_c] = -1
        best = int(np.argmax(gains))
        if first and gains[best] <= 0:
            low[:] = False                         # nothing more to win on the floor
            continue
        if gains[best] <= 0:
            break
        used[best] = True
        used |= close(cands[best])
        counts = counts + masks[best]
        chosen.append(cands[best])
        history.append((len(chosen), cov(counts)))
        if progress:
            progress(60 + int(40 * (step + 1) / max_new))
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
    return chosen, history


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
    grid = build_grid(project, zone, res)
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
