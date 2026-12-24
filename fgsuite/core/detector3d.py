"""The detector layout in 3D: the detectors at their mounting height, turned to their pan and tilt, on the support they stand on, with
the volume each one covers. One source of geometry for the 3D view of the layout step and for the 3D drawing (DXF), so both show the
volumes the coverage is calculated with: ``coverage.flame_sees`` (range that falls to the edge of the cone, cut by what stands in the
way), ``point_sees`` (centre of the design cloud within half its size, ISA TR84.00.07 B.3.1) and ``opgd_sees``.

Faces are lists of 3 or 4 points in local metres.
"""
from __future__ import annotations

import base64
import hashlib
import json
import math
from collections import OrderedDict
from dataclasses import asdict

import numpy as np

from .coverage import cloud_conc, detector_mask, set_point
from .design_basis import zone_basis
from .model import Detector, Project
from .model3d import _Writer
from .occlusion import obstacle_solids, project_solids

SUPPORTS = {"": "Automatic", "pole": "Pole", "bracket": "Bracket", "ceiling": "Hanger", "none": "None"}
REACH = 1.0          # m, how far a bracket goes
POLE_R = .045        # 3 1/2" pole
AROUND = ((0, 0), (POLE_R, 0), (-POLE_R, 0), (0, POLE_R), (0, -POLE_R))
RINGS, SPOKES = 6, 48
KEEP = 400
_fov: OrderedDict = OrderedDict()
_last: dict = {}


class _Faces(_Writer):
    """The shapes of the 3D model writer, kept as faces instead of written to a file."""

    def __init__(self):
        self.F = []

    def face(self, pts, layer=""):
        q = [tuple(float(v) for v in p) for p in pts]
        self.F.append(q[:3] if len(q) > 3 and q[3] == q[2] else q)


def triangles(F) -> np.ndarray:
    """(n, 9) triangle corners of a list of faces."""
    out = []
    for f in F:
        out += [(*f[0], *f[i], *f[i + 1]) for i in range(1, len(f) - 1)]
    return np.array(out, np.float32).reshape(-1, 9)


# ----------------------------------------------------------------------------- the plant
def plant(project: Project, sides: int = 12) -> list[dict]:
    """[{name, cls, faces, open}] of everything drawn: pipes, valves, equipment, structure."""
    out = []

    def add(name, cls, build, see=False):
        w = _Faces()
        build(w)
        if w.F:
            out.append({"name": name, "cls": cls, "faces": w.F, "open": see})
    for r in project.pipe_runs:
        if r.include and r.od > 0:
            add(r.name, "pipe", lambda w: w.cyl((r.x1, r.y1, r.z1), (r.x2, r.y2, r.z2), r.od / 2, "", sides))
    for f in project.fittings:
        if f.include:
            b = f.body()
            add(f.name, "valve", lambda w: w.obstacle(b, "") if f.shape != "box" else w.box((b.x, b.y, b.z0), (b.x + b.length, b.y + b.width, b.z1), ""), not f.blocks)
    for e in project.equipment:
        if e.solid and min(e.length, e.width, e.height) > 0:
            add(e.tag, "equipment", lambda w: w.box((e.x, e.y, e.elevation), (e.x + e.length, e.y + e.width, e.elevation + e.height), ""))
    for o in project.obstacles:
        cls = next((c for c in ("pipe", "valve", "equipment", "flange") if f"({c})" in o.name), "structure")
        add(o.name, "valve" if cls == "flange" else cls,
            lambda w: w.obstacle(o, "") if o.shape != "box" else w.box((o.x, o.y, o.z0), (o.x + o.length, o.y + o.width, o.z1), ""), not o.blocks)
    return out


# ----------------------------------------------------------------------------- supports
def _hosts(project: Project) -> list:
    """(name, lo, hi, level) of what a bracket can be fixed to or a pole can stand on: structure and equipment, never a pipe or a valve."""
    out = []
    for o in project.obstacles:
        if o.blocks and not any(f"({c})" in o.name for c in ("pipe", "valve", "flange")):
            out += [(o.name, s.lo, s.hi) for s in obstacle_solids(o) if s is not None]
    out += [(e.tag, (e.x, e.y, e.elevation), (e.x + e.length, e.y + e.width, e.elevation + e.height)) for e in project.equipment if e.solid]
    return out


def _zone(project: Project, d: Detector):
    return project.zone(d.zone_id) or next((z for z in project.zones if z.x0 <= d.x <= z.x1 and z.y0 <= d.y <= z.y1), None)


def support_of(project: Project, d: Detector, x: float, y: float, z: float, hosts=None, solids=None) -> dict:
    """{kind, to: point where it is fixed, on: name, clash: what a pole would go through} of one mounting point. The choice of the engineer
    (``d.support``) counts; "" takes the nearest thing that can carry a bracket, the roof of a room, else a pole."""
    hosts = _hosts(project) if hosts is None else hosts
    zn, want = _zone(project, d), d.support if d.support in SUPPORTS else ""
    ground = min(0.0, zn.floor_z if zn else 0.0)
    if want == "none":
        return {"kind": "none", "to": None, "on": "", "clash": ""}
    near = None
    for name, lo, hi in hosts:
        if lo[2] - .05 <= z <= hi[2] + .3:
            q = (min(max(x, lo[0]), hi[0]), min(max(y, lo[1]), hi[1]), min(z, hi[2]))
            r = math.dist(q[:2], (x, y))
            if near is None or r < near[0]:
                near = (r, q, name)
    if zn and zn.indoor:
        for q in ((zn.x0, y), (zn.x1, y), (x, zn.y0), (x, zn.y1)):
            r = math.dist(q, (x, y))
            if near is None or r < near[0]:
                near = (r, (*q, z), "wall")
        if want == "ceiling" or not want and not (near and near[0] <= REACH) and zn.ceiling_z - z <= 1.5:
            return {"kind": "ceiling", "to": (x, y, max(zn.ceiling_z, z)), "on": "roof", "clash": ""}
    if near and (want == "bracket" or not want and near[0] <= REACH):
        return {"kind": "bracket", "to": near[1], "on": near[2], "clash": ""}
    best = None
    for px, py in [(x, y)] + [(x + r * math.cos(k * math.pi / 4), y + r * math.sin(k * math.pi / 4)) for r in (.3, .5, .8) for k in range(8)]:
        foot = max(max((h[2] for _n, lo, h in hosts if lo[0] <= px <= h[0] and lo[1] <= py <= h[1] and h[2] <= z - .3), default=ground), ground)
        s = {"kind": "pole", "to": (round(px, 3), round(py, 3), foot), "on": "" if foot == ground else "structure", "clash": _in_the_way(solids, px, py, foot, z)}
        best = best or s
        if not s["clash"]:                             # straight under it, or beside the pipe with a short arm
            return s
    return best


def _in_the_way(solids, x, y, foot, z) -> str:
    """What a pole from ``foot`` up to ``z`` would go through."""
    if solids is None or z - foot <= .3:
        return ""
    zs = np.arange(foot + .1, z - .15, .05)
    P = np.stack([np.concatenate([np.full(len(zs), x + a) for a, _b in AROUND]), np.concatenate([np.full(len(zs), y + b) for _a, b in AROUND]), np.tile(zs, len(AROUND))], 1)
    return next((getattr(s, "name", "") or "a pipe" for s in solids.items
                 if s.lo[0] - POLE_R <= x <= s.hi[0] + POLE_R and s.lo[1] - POLE_R <= y <= s.hi[1] + POLE_R and len(P) and s.inside(P).any()), "")


def _support_faces(s: dict, x, y, z) -> list:
    w = _Faces()
    if s["kind"] == "pole":
        f = s["to"]
        top = max(z - .1, f[2] + .05)
        w.cyl(f, (f[0], f[1], top), POLE_R, "", 10)
        w.box((f[0] - .15, f[1] - .15, f[2]), (f[0] + .15, f[1] + .15, f[2] + .02), "")
        if math.dist(f[:2], (x, y)) > .01:
            w.cyl((f[0], f[1], top - .03), (x, y, top - .03), .025, "", 8)
    elif s["kind"] == "ceiling":
        w.cyl(s["to"], (x, y, z + .08), POLE_R * .7, "", 8)
        w.box((x - .1, y - .1, s["to"][2] - .02), (x + .1, y + .1, s["to"][2]), "")
    elif s["kind"] == "bracket":
        q = s["to"]
        under = (x, y, z - .12)
        w.cyl((q[0], q[1], under[2]), under, .025, "", 8)
        w.cyl(under, (x, y, z - .06), .025, "", 8)
        w.box((q[0] - .06, q[1] - .06, under[2] - .1), (q[0] + .06, q[1] + .06, under[2] + .1), "")
    return w.F


# ----------------------------------------------------------------------------- detectors
def axes(d: Detector):
    """Forward, right and up of a flame detector, as in ``coverage.flame_sees``."""
    pan, tilt = math.radians(d.pan_deg), math.radians(d.tilt_deg)
    f = np.array([math.cos(tilt) * math.cos(pan), math.cos(tilt) * math.sin(pan), math.sin(tilt)])
    r = np.array([math.sin(pan), -math.cos(pan), 0.0])
    return f, r, np.cross(r, f)


def body(d: Detector) -> list:
    """The detector itself, about its real size."""
    w, p = _Faces(), np.array([d.x, d.y, d.z], float)
    if d.kind == "flame":
        f, _r, _u = axes(d)
        w.cyl(tuple(p - f * .2), tuple(p), .075, "", 14)
        w.cyl(tuple(p), tuple(p + f * .05), .1, "", 14)                # the hood round the window, it shows where it looks
    elif d.kind == "opgd":
        q = np.array([d.x2, d.y2, d.z2], float)
        n = float(np.linalg.norm(q - p))
        u = (q - p) / n if n > 1e-6 else np.array([1.0, 0, 0])
        w.cyl(tuple(p - u * .25), tuple(p), .08, "", 14)
        w.cyl(tuple(q), tuple(q + u * .25), .08, "", 14)
    else:
        w.cyl((d.x, d.y, d.z), (d.x, d.y, d.z + .14), .075, "", 14)
        w.cyl((d.x, d.y, d.z - .1), (d.x, d.y, d.z), .04, "", 12)      # the sensor looks down
    return w.F


def beam(d: Detector) -> list:
    w = _Faces()
    if d.kind == "opgd" and math.dist((d.x, d.y, d.z), (d.x2, d.y2, d.z2)) > .01:
        w.cyl((d.x, d.y, d.z), (d.x2, d.y2, d.z2), .015, "", 6)
    return w.F


# ----------------------------------------------------------------------------- what they cover
def flame_rays(d: Detector, factor: float, solids=None, ground: float | None = 0.0) -> tuple:
    """(directions, reach) of a fan of rays over the field of view: ring 0 is the axis, ring RINGS the edge of the cone."""
    f, r, u = axes(d)
    hh, hv = min(max(d.hfov / 2, .1), 89.0), min(max(d.vfov / 2, .1), 89.0)
    rho = np.repeat(np.arange(1, RINGS + 1) / RINGS, SPOKES)
    phi = np.tile(np.arange(SPOKES) * 2 * math.pi / SPOKES, RINGS)
    rho, phi = np.concatenate([[0.0], rho]), np.concatenate([[0.0], phi])
    ah, av = np.radians(hh * rho * np.cos(phi)), np.radians(hv * rho * np.sin(phi))
    v = f + np.tan(ah)[:, None] * r + np.tan(av)[:, None] * u
    v /= np.linalg.norm(v, axis=1)[:, None]
    L = d.range_m * factor * (1.0 - (1.0 - d.edge_factor) * rho)
    return v, _cut(d, v, L, solids, ground)


def _cut(d: Detector, v, L, solids, ground):
    """How far each ray gets: to its range, the ground or the first thing in the way."""
    p0 = np.array([d.x, d.y, d.z], float)
    if ground is not None and d.z > ground:
        down = v[:, 2] < -1e-9
        L = np.where(down, np.minimum(L, (d.z - ground) / np.maximum(-v[:, 2], 1e-9)), L)
    if solids is None or not len(solids) or not len(v):
        return L
    lo, hi, n = np.zeros(len(v)), L.copy(), 28
    hit = np.zeros(len(v), bool)
    for i in range(1, n + 1):                          # the first thing in the way, then its face to the centimetre
        t = L * i / n
        k = np.flatnonzero(~hit)
        if not len(k):
            break
        b = solids.blocked(p0, p0 + v[k] * t[k, None])
        hi[k[b]], hit[k[b]] = t[k[b]], True
        lo[k[~b]] = t[k[~b]]
    k = np.flatnonzero(hit)
    for _ in range(8):
        if not len(k):
            break
        m = (lo[k] + hi[k]) / 2
        b = solids.blocked(p0, p0 + v[k] * m[:, None])
        hi[k[b]], lo[k[~b]] = m[b], m[~b]
    return np.where(hit, lo, L)


def flame_plan(d: Detector, factor: float, solids=None, ground: float | None = 0.0, step: float = 3.0) -> list:
    """The field of view seen from above: the farthest place it reaches in every direction, at whatever height."""
    f, r, u = axes(d)
    az, el = np.arange(-180, 180, step), np.arange(-85, 86, 5.0)
    A, E = (np.radians(q.ravel()) for q in np.meshgrid(az + d.pan_deg, el, indexing="ij"))
    v = np.stack([np.cos(E) * np.cos(A), np.cos(E) * np.sin(A), np.sin(E)], 1)
    vf = v @ f
    rho = np.hypot(np.degrees(np.arctan2(np.abs(v @ r), vf)) / max(d.hfov / 2, .1), np.degrees(np.arctan2(np.abs(v @ u), vf)) / max(d.vfov / 2, .1))
    k = np.flatnonzero((vf > 0) & (rho <= 1))
    if not len(k):
        return []
    L = np.zeros(len(v))
    L[k] = _cut(d, v[k], d.range_m * factor * (1.0 - (1.0 - d.edge_factor) * rho[k]), solids, ground) * np.cos(E[k])
    R = L.reshape(len(az), len(el)).max(1)
    on = np.flatnonzero(R > 0)
    a = np.radians(az + d.pan_deg)
    P = np.stack([d.x + R * np.cos(a), d.y + R * np.sin(a)], 1).round(3)
    if len(on) == len(az):
        return P.tolist()
    return [[round(d.x, 3), round(d.y, 3)], *P[on[0]:on[-1] + 1].tolist()]


def flame_surface(d: Detector, factor: float, solids=None, ground: float | None = 0.0) -> list:
    """Faces round the volume a flame detector sees."""
    v, L = flame_rays(d, factor, solids, ground)
    p0 = np.array([d.x, d.y, d.z], float)
    P = [tuple(q) for q in (p0 + v * L[:, None]).tolist()]
    at = lambda k, j: P[1 + (k - 1) * SPOKES + j % SPOKES]  # noqa: E731
    F = [[P[0], at(1, j), at(1, j + 1)] for j in range(SPOKES)]
    for k in range(1, RINGS):
        F += [[at(k, j), at(k + 1, j), at(k + 1, j + 1), at(k, j + 1)] for j in range(SPOKES)]
    a = tuple(p0.tolist())
    return F + [[a, at(RINGS, j + 1), at(RINGS, j)] for j in range(SPOKES)]


def _lathe(a, u, prof, n=24, ground=None) -> list:
    """Faces of a profile [(along, radius)] turned round the axis a + u*t."""
    ref = np.array([0, 0, 1.0]) if abs(u[2]) < .9 else np.array([1.0, 0, 0])
    e = np.cross(u, ref)
    e /= np.linalg.norm(e)
    w = np.cross(u, e)

    def pt(t, r, j):
        q = a + u * t + r * (math.cos(2 * math.pi * j / n) * e + math.sin(2 * math.pi * j / n) * w)
        if ground is not None:
            q[2] = max(q[2], ground)
        return tuple(q.tolist())
    F = []
    for (t0, r0), (t1, r1) in zip(prof, prof[1:]):
        for j in range(n):
            q = [pt(t0, r0, j), pt(t0, r0, j + 1), pt(t1, r1, j + 1), pt(t1, r1, j)]
            q = q[1:] if r0 < 1e-9 else q[:3] if r1 < 1e-9 else q
            if len({tuple(round(c, 6) for c in p) for p in q}) > 2:
                F.append(q)
    return F


def gas_surface(project: Project, d: Detector, basis, ground: float | None = 0.0) -> list:
    """Faces round the places the centre of the design cloud can be in while this detector notices it."""
    a = np.array([d.x, d.y, d.z], float)
    if d.kind == "opgd":
        b, R, c = np.array([d.x2, d.y2, d.z2], float), basis.gas_cloud_m / 2, cloud_conc(project)
        n = float(np.linalg.norm(b - a))
        s = set_point(project, d)[0] / c if c > 0 else math.inf          # metres of the cloud that have to lie on the path
        if n < 1e-6 or s > min(2 * R, n):
            return []
        t0 = s - R                                      # the cloud reaches past an end by this much and still counts
        T = sorted({t0, *np.linspace(t0, max(s / 2, t0), 7), n / 2, *(n - np.linspace(t0, max(s / 2, t0), 7))})
        prof = []
        for t in T:
            half = max(s / 2, s - t, s - (n - t))
            prof.append((float(t), math.sqrt(max(R * R - half * half, 0.0))))
        return _lathe(a, (b - a) / n, prof, 20, ground)
    R = (basis.toxic_cloud_m if d.kind == "toxic" else basis.gas_cloud_m) / 2
    prof = [(-R * math.cos(math.pi * i / 12), 0.0 if i in (0, 12) else R * math.sin(math.pi * i / 12)) for i in range(13)]
    return _lathe(a, np.array([0, 0, 1.0]), prof, 24, ground)


def outline(d: Detector, F: list) -> list:
    """The gas volume seen from above, for the plan: [[x, y], ...] round the detector."""
    if not F:
        return []
    if d.kind == "opgd":
        a, b = np.array([d.x, d.y]), np.array([d.x2, d.y2])
        n = float(np.linalg.norm(b - a)) or 1.0
        u = (b - a) / n
        P = np.array([q[:2] for f in F for q in f]) - a
        t, h = P @ u, np.abs(P @ np.array([-u[1], u[0]]))
        E = np.unique(t.round(2))
        E = E[np.unique(np.linspace(0, len(E) - 1, 24).round().astype(int))]
        W = [float(h[np.abs(t - q) <= max(np.ptp(E) / 40, .02)].max(initial=0)) for q in E]
        side = lambda s, it: [(a + u * q + s * w * np.array([-u[1], u[0]])).round(3).tolist() for q, w in it]  # noqa: E731
        return side(1, list(zip(E, W))) + side(-1, list(zip(E, W))[::-1])
    r = float(np.linalg.norm(np.array([q[:2] for f in F for q in f], float) - (d.x, d.y), axis=1).max())
    return [[round(d.x + r * math.cos(2 * math.pi * i / 48), 3), round(d.y + r * math.sin(2 * math.pi * i / 48), 3)] for i in range(48)]


SHAPE = ("kind", "x", "y", "z", "pan_deg", "tilt_deg", "range_m", "hfov", "vfov", "edge_factor", "x2", "y2", "z2", "alarm_low", "alarm_high", "alarm_unit", "support")


def scene_detectors(project: Project, dets=None, solids=None, sig: str = "", hosts=None) -> list[dict]:
    """[{d, body, beam, support, support_faces, cover, plan, cloud, range}] of the detectors. ``sig``: names the plant, so that the volume of a
    detector that did not change is not worked out again."""
    dets = project.detectors if dets is None else dets
    solids = project_solids(project) if solids is None else solids
    hosts, out, basis = _hosts(project) if hosts is None else hosts, [], {}
    for d in dets:
        z = _zone(project, d)
        b = basis.setdefault(z.id, zone_basis(project, z)) if z else None
        ground = min(0.0, z.floor_z if z else 0.0)
        factor = b.fire_range_factor if b else 1.0
        size = 0.0 if not b else factor if d.kind == "flame" else b.toxic_cloud_m if d.kind == "toxic" else b.gas_cloud_m
        key = (sig, z.id if z else "", ground, round(size, 6), cloud_conc(project), set_point(project, d)[0], *(getattr(d, f) for f in SHAPE)) if sig else None
        got = _fov.get(key) if key else None
        if got is None:
            blind = z is not None and d.kind != "flame" and not detector_mask(project, z, d, "toxic" if d.kind == "toxic" else "gas", np.array([[(d.x + d.x2) / 2, (d.y + d.y2) / 2, (d.z + d.z2) / 2] if d.kind == "opgd" else [d.x, d.y, d.z]]), solids, b)[0]
            F = flame_surface(d, factor, solids, ground) if d.kind == "flame" and d.range_m > 0 else gas_surface(project, d, b, ground) if b and d.kind != "flame" and not blind else []
            sup = support_of(project, d, d.x, d.y, d.z, hosts, solids)
            S = _support_faces(sup, d.x, d.y, d.z)
            if d.kind == "opgd":
                s2 = support_of(project, d, d.x2, d.y2, d.z2, hosts, solids)
                S = S + _support_faces(s2, d.x2, d.y2, d.z2)
                sup = {**sup, "clash": sup["clash"] or s2["clash"]}
            got = {"body": body(d), "beam": beam(d), "support": sup, "support_faces": S, "cover": F, "plan": outline(d, F) if d.kind != "flame" else flame_plan(d, factor, solids, ground) if F else []}
            if key:
                _fov[key] = got
                while len(_fov) > KEEP:
                    _fov.popitem(last=False)
        out.append({"d": d, **got, "range": round(d.range_m * factor, 2) if d.kind == "flame" else None, "cloud": size if d.kind != "flame" and b else None})
    return out


# ----------------------------------------------------------------------------- for the page
def plant_signature(project: Project) -> str:
    rows = [[asdict(o) for o in L] for L in (project.obstacles, project.pipe_runs, project.fittings)]
    rows += [[[e.tag, e.x, e.y, e.elevation, e.length, e.width, e.height, e.solid] for e in project.equipment]]
    return hashlib.sha1(json.dumps(rows, default=str).encode()).hexdigest()[:16]


def _b64(F) -> str:
    return base64.b64encode(triangles(F).astype("<f4").tobytes()).decode()


def plant_mesh(project: Project) -> list[dict]:
    """One mesh per class (and one for what is seen through), for the 3D view."""
    n = len(project.pipe_runs) + len(project.fittings) + len(project.obstacles)
    by = {}
    for q in plant(project, 16 if n < 400 else 10 if n < 3000 else 6):
        by.setdefault((q["cls"], q["open"]), []).extend(q["faces"])
    return [{"cls": c, "open": o, "tri": _b64(F)} for (c, o), F in by.items()]


def scene(project: Project, dets=None, have: str = "", known: dict | None = None, with_plant: bool = True) -> dict:
    """What the 3D view of the layout step draws. ``have``: signature of the plant the page has already; ``known``: {id: key} of the
    detectors it has, those that are still the same come back without their faces."""
    sig = plant_signature(project)
    if _last.get("sig") != sig:                        # the same plant again and again while a detector is moved
        _last.update(sig=sig, solids=project_solids(project), hosts=_hosts(project))
    rows = []
    for q in scene_detectors(project, dets, _last["solids"], sig, _last["hosts"]):
        d = q["d"]
        key = hashlib.sha1(json.dumps([sig, q["range"], q["cloud"], cloud_conc(project), set_point(project, d)[0], len(q["cover"]), [getattr(d, f) for f in SHAPE]], default=str).encode()).hexdigest()[:12]
        row = {"id": d.id, "key": key}
        if (known or {}).get(d.id) != key:
            row.update(kind=d.kind, body=_b64(q["body"] + q["beam"]), sup=_b64(q["support_faces"]), cover=_b64(q["cover"]), plan=q["plan"], support=q["support"]["kind"],
                       on=q["support"]["on"], clash=q["support"]["clash"], range=q["range"], cloud=q["cloud"])
        rows.append(row)
    return {"sig": sig, "plant": None if have == sig or not with_plant else plant_mesh(project), "dets": rows}
