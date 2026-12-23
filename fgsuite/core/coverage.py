"""Built-in 3D geographic (volumetric) coverage engine - preliminary / FEED verification.

Implements ISA-TR84.00.07 Annex B.2.1 (fire) and B.3.1 (gas) procedures:
  1. a design-basis hazard is chosen (fire RHO, spherical cloud diameter)
  2. the graded volume is discretised into a 3D grid of candidate hazard locations
  3. each location is tested against every detector (field of view + obstruction for flame,
     cloud reach for point/open-path gas)
  4. locations are flagged 0 / 1 / >=2 detectors and summed into 1ooN and 2ooN coverage.

The detailed (detailed-engineering, 60 % / 90 % model) verification is performed in Detect3D;
this engine exists so that a defensible layout can be produced, optimised and handed over
to Detect3D, and so that the study can proceed in FEED before a 3D model exists.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from .design_basis import zone_basis
from .model import Detector, Project, Zone
from .occlusion import Solids, project_solids

FIRE_KINDS = ("flame",)
GAS_KINDS = ("point_gas", "opgd")
TOX_KINDS = ("toxic",)
KINDS_FOR = {"fire": FIRE_KINDS, "gas": GAS_KINDS, "toxic": TOX_KINDS}


@dataclass
class Grid:
    xs: np.ndarray
    ys: np.ndarray
    zs: np.ndarray
    pts: np.ndarray  # (N,3) all points of the zone bounding box (z-major order)
    graded: np.ndarray  # (N,) bool - inside graded volume & not inside solids
    shape: tuple  # (nz, ny, nx)
    free: np.ndarray | None = None  # (N,) bool - the whole zone box without null zones and solids


@dataclass
class CoverageResult:
    zone_id: str
    hazard: str
    grid: Grid
    counts: np.ndarray  # (N,) detector count per point
    f0: float = 0.0
    f1: float = 0.0
    f2: float = 0.0
    n_points: int = 0
    per_detector: dict = field(default_factory=dict)  # tag -> fraction of graded points seen

    @property
    def cov_1oon(self) -> float:
        return self.f1 + self.f2

    @property
    def cov_2oon(self) -> float:
        return self.f2

    def whole_box(self, k: int) -> float | None:
        """Share of the whole zone box (without null zones and solids) that k detectors see: what a program gives that does
        not know the graded volume round the equipment."""
        m = self.grid.free
        return None if m is None or not m.any() else float((self.counts[m] >= k).mean())

    def slice_counts(self, level: int) -> np.ndarray:
        nz, ny, nx = self.grid.shape
        c = self.counts.reshape(nz, ny, nx)[level].astype(float)
        g = self.grid.graded.reshape(nz, ny, nx)[level]
        c[~g] = np.nan
        return c

    def worst_plan(self) -> np.ndarray:
        """Minimum count over all graded levels for each plan cell (conservative plan view)."""
        nz, ny, nx = self.grid.shape
        c = self.counts.reshape(nz, ny, nx).astype(float)
        g = self.grid.graded.reshape(nz, ny, nx)
        c = np.where(g, c, np.inf)
        out = c.min(axis=0)
        out[np.isinf(out)] = np.nan
        return out


# ---------------------------------------------------------------------------- geometry
MAX_POINTS = 12e6                                      # about 3 GB of memory and a minute of work


class TooBig(ValueError):
    """A zone nobody can calculate, mostly because millimetres were typed for metres."""


def build_grid(project: Project, zone: Zone, res: float | None = None, solids: Solids | None = None) -> Grid:
    res = res if res and res > 0 else project.grid_res_m if project.grid_res_m and project.grid_res_m > 0 else 1.0
    n = max((zone.x1 - zone.x0) / res, 1) * max((zone.y1 - zone.y0) / res, 1) * max((zone.ceiling_z - zone.floor_z) / res, 1)
    if n > MAX_POINTS:
        raise TooBig(f"Zone '{zone.name}' measures {zone.x1 - zone.x0:,.0f} x {zone.y1 - zone.y0:,.0f} x {zone.ceiling_z - zone.floor_z:,.0f} m, that is {n / 1e6:,.0f} million "
                     "points. Sizes are in metres: correct the zone if it was typed in millimetres, else divide it or use a larger grid step.")

    def axis(a, b):                                   # a strip thinner than the grid still gets two rows of points
        return np.arange(a + res / 2, b, res) if b - a > res / 2 or b <= a else np.array([a + (b - a) / 4, b - (b - a) / 4])
    xs, ys = axis(zone.x0, zone.x1), axis(zone.y0, zone.y1)
    zs = np.arange(zone.floor_z + res / 2, zone.ceiling_z, res)
    if len(zs) == 0:
        zs = np.array([zone.floor_z + 0.5])
    Z, Y, X = np.meshgrid(zs, ys, xs, indexing="ij")
    pts = np.stack([X.ravel(), Y.ravel(), Z.ravel()], axis=1)
    buf = graded_buffer(project, zone)
    eqs = project.zone_equipment(zone.id)
    if zone.graded_mode == "zone":  # Detect3D-style: the whole zone box is graded
        graded = np.ones(len(pts), bool)
    elif eqs:
        graded = np.zeros(len(pts), bool)
        for e in eqs:
            inside = ((pts[:, 0] >= e.x - buf) & (pts[:, 0] <= e.x + e.length + buf) &
                      (pts[:, 1] >= e.y - buf) & (pts[:, 1] <= e.y + e.width + buf) &
                      (pts[:, 2] >= e.elevation - buf) & (pts[:, 2] <= e.elevation + e.height + buf))
            graded |= inside
        if not graded.any():                          # the equipment stands wholly above or below: the zone itself is the volume
            graded[:] = True
    else:
        graded = np.ones(len(pts), bool)
    free = np.ones(len(pts), bool)
    for n in project.zone_null_zones(zone.id):  # excluded volumes
        free &= ~((pts[:, 0] >= n.x0) & (pts[:, 0] <= n.x1) & (pts[:, 1] >= n.y0) & (pts[:, 1] <= n.y1) &
                    (pts[:, 2] >= n.z0) & (pts[:, 2] <= n.z1))
    free &= ~(solids or project_solids(project)).inside(pts)  # a hazard cannot be centred inside steel
    return Grid(xs, ys, zs, pts, graded & free, (len(zs), len(ys), len(xs)), free)


def graded_buffer(project: Project, zone: Zone) -> float:
    """Distance round the equipment that is graded in a zone, in metres."""
    return project.philosophy.graded_buffer_m if zone.buffer_m is None else max(float(zone.buffer_m), 0.0)


def equipment_boxes(project: Project, zone: Zone) -> list:
    """Graded volume of a zone in the "equipment" mode: the box of each item and the buffer round it, cut at the zone."""
    buf, out = graded_buffer(project, zone), []
    lo, hi = np.array([zone.x0, zone.y0, zone.floor_z]), np.array([zone.x1, zone.y1, zone.ceiling_z])
    for e in project.zone_equipment(zone.id) if zone.graded_mode != "zone" else ():
        a = np.maximum(np.array([e.x, e.y, e.elevation]) - buf, lo)
        b = np.minimum(np.array([e.x + e.length, e.y + e.width, e.elevation + e.height]) + buf, hi)
        if (b > a).all():
            out.append((*a.tolist(), *b.tolist()))
    return out


BOXES: dict = {}
LEFT = .03                                            # not graded but still in, as a share of the graded volume: no word about it


@dataclass
class Part:
    """One zone box of the hand-over: the whole zone of the study, or a piece of a crowded one drawn tight round its equipment."""
    name: str
    box: tuple                                        # x0, y0, z0, x1, y1, z1
    nulls: tuple                                      # boxes to cut out of it
    left: float                                       # volume that stays in although it is not graded, m3
    graded: float                                     # graded volume in it, m3


def handover_parts(project: Project, zone: Zone, most: int = 20) -> list:
    """The zone as another program has to get it. Such a program grades the whole box of a zone, so what is not graded is cut out
    with null-zones (``most`` for one box). Where they cannot follow the equipment of a crowded zone, the zone is handed over as
    several smaller ones: together they hold all that is graded. Nothing that is graded is ever cut away."""
    whole = (zone.x0, zone.y0, zone.floor_z, zone.x1, zone.y1, zone.ceiling_z)
    E = equipment_boxes(project, zone)
    if not E:
        return [Part(zone.name, whole, (), 0.0, 0.0)]
    key = (tuple(sorted(E)), whole, most)
    if key not in BOXES:
        while len(BOXES) > 200:
            BOXES.pop(next(iter(BOXES)))
        BOXES[key] = _parts(np.array(sorted(E)), np.array(whole, float), most)
    got = BOXES[key]
    return [Part(zone.name if len(got) == 1 else f"{zone.name} - part {i}", *q) for i, q in enumerate(got, 1)]


def _parts(E, box, most, size=6.0, limit=12):
    """[(box, null boxes, volume left in, graded volume)]: split where the boxes round both halves save the most."""
    vol = lambda b: float(np.prod(b[3:] - b[:3]))  # noqa: E731
    hull = lambda B: np.concatenate([B[:, :3].min(0), B[:, 3:].max(0)])  # noqa: E731

    def measured(B, b):
        nulls, left, graded = _outside(B, b, most, 26 if len(B) <= 14 else 14)
        return [B, b, nulls, left, graded]
    got = [measured(E, box)]
    while len(got) < limit:
        best = (0.0, None)
        for i, (B, b, _n, left, graded) in enumerate(got):
            if left <= LEFT * graded:
                continue
            h = hull(B)
            for ax in (0, 1):
                for v in np.unique(np.round(np.concatenate([B[:, ax], B[:, ax + 3]]), 2)):
                    if v - h[ax] < size or h[ax + 3] - v < size:
                        continue
                    lo, hi = B.copy(), B.copy()
                    lo[:, ax + 3] = np.minimum(lo[:, ax + 3], v)
                    hi[:, ax] = np.maximum(hi[:, ax], v)
                    lo, hi = (q[q[:, ax + 3] - q[:, ax] > 1e-6] for q in (lo, hi))
                    if len(lo) and len(hi):
                        # what the two smaller boxes save, and a little for two halves of the same size: each gets its own null-zones
                        a, c = vol(hull(lo)), vol(hull(hi))
                        s = vol(h) - a - c + .1 * min(a, c)
                        if s > best[0]:
                            best = (s, (i, lo, hi))
        if best[1] is None:
            break
        i, lo, hi = best[1]
        got[i:i + 1] = [measured(q, np.round(hull(q), 2)) for q in (lo, hi)]
    return [(tuple(float(v) for v in b), n, left, graded) for _B, b, n, left, graded in got]


def outside_boxes(project: Project, zone: Zone, most: int = 20) -> tuple[list, float]:
    """All null boxes of the hand-over of a zone, and the volume that stays in although it is not graded (share of the graded one)."""
    got = handover_parts(project, zone, most)
    return [b for q in got for b in q.nulls], sum(q.left for q in got) / max(sum(q.graded for q in got), 1e-9)


def handed_over(project: Project, zone: Zone, sig: str = "") -> list:
    """[(hazard, coverage of the study, coverage of the volume that is handed over)] of the hazards with detectors: what another
    program gives that has the same detectors, zones and null-zones."""
    from .ranking import rank_zone
    got, k, out = handover_parts(project, zone), 2 if project.philosophy.two_oo_n() else 1, []
    for h, r in rank_zone(project, zone).items():
        if r.grade != "N/A" and zone_detectors_for(project, zone, h):
            cr = result(project, zone, h, sig)
            m = np.any([part_points(cr.grid, q) for q in got], axis=0)
            if cr.n_points and m.any():
                out.append((h, achieved(project, cr), float((cr.counts[m] >= k).mean())))
    return out


def part_weights(project: Project, zone: Zone) -> list:
    """Share of each piece of the zone in the volume that is handed over: the results of the pieces are joined with it."""
    g = build_grid(project, zone)
    n = np.array([part_points(g, q).sum() for q in handover_parts(project, zone)], float)
    return (n / n.sum()).tolist() if n.sum() else [1 / len(n)] * len(n)


def part_points(grid: Grid, part: Part) -> np.ndarray:
    """Points of the grid that another program grades in this part. A point exactly on the edge of a null box belongs to the item
    beside it when there is one."""
    def cells(b):                                     # the points are a raster (z, y, x): a box is a slice of it
        return tuple(slice(np.searchsorted(a, b[k] - 1e-6), np.searchsorted(a, b[k + 3] + 1e-6, "right")) for k, a in ((2, grid.zs), (1, grid.ys), (0, grid.xs)))
    free, graded = grid.free.reshape(grid.shape), grid.graded.reshape(grid.shape)
    m, q = np.zeros(grid.shape, bool), cells(part.box)
    m[q] = free[q]
    for b in part.nulls:
        q = cells(b)
        m[q] &= graded[q]
    return m.ravel()


def _outside(E, box, most, cuts=26):
    def empty(C):
        """Cells of the raster C that no item reaches."""
        M = np.ones([len(c) - 1 for c in C], bool)
        for b in E:
            M[np.ix_(*[(c[1:] > b[k] + 1e-3) & (c[:-1] < b[k + 3] - 1e-3) for k, c in enumerate(C)])] = False
        return M
    full = [np.unique(np.concatenate([E[:, k], E[:, k + 3], box[[k, k + 3]]])) for k in range(3)]
    C = []
    for k, c in enumerate(full):                      # crowded: only the cuts that matter most, the others are too close to each other
        c, step = np.unique(np.round(c, 3)), 0.0
        while len(c) > cuts:
            step += .1
            keep = [c[0]]
            for v in c[1:-1]:
                if v - keep[-1] >= step and c[-1] - v >= step:
                    keep.append(v)
            if len(keep) + 1 <= cuts:
                c = np.array([*keep, c[-1]])
        C.append(c)
    M, (dx, dy, dz) = empty(C), (np.diff(c) for c in C)
    cells = lambda m, c: float(np.einsum("ijk,i,j,k", m.astype(float), *(np.diff(q) for q in c)))  # noqa: E731
    F, tot, out = empty(full), float(np.prod(box[3:] - box[:3])), []
    graded = max(tot - cells(F, full), 1e-9)
    while len(out) < most and cells(M, C) > .4 * LEFT * graded:
        best = (.0005 * tot, None)
        for k0 in range(len(dz)):
            Z = np.logical_and.accumulate(M[:, :, k0:], axis=2)
            hz = C[2][k0 + 1:] - C[2][k0]
            if (np.einsum("ijk,i,j->k", Z.astype(float), dx, dy) * hz).max() <= best[0]:
                continue
            for j0 in range(len(dy)):
                Y = np.logical_and.accumulate(Z[:, j0:], axis=1)
                if not Y[:, 0].any():
                    continue
                w = np.where(Y, dx[:, None, None], 0.0).cumsum(axis=0)
                run = w - np.maximum.accumulate(np.where(Y, 0.0, w), axis=0)
                v = run * (C[1][j0 + 1:] - C[1][j0])[None, :, None] * hz[None, None, :]
                q = int(v.argmax())
                if v.flat[q] > best[0]:
                    i, j, k = np.unravel_index(q, v.shape)
                    i0 = int(np.flatnonzero(~Y[:i + 1, j, k])[-1]) + 1 if not Y[:i + 1, j, k].all() else 0
                    best = (float(v.flat[q]), (i0, int(i) + 1, j0, j0 + int(j) + 1, k0, k0 + int(k) + 1))
        if best[1] is None:
            break
        i0, i1, j0, j1, k0, k1 = best[1]
        M[i0:i1, j0:j1, k0:k1] = False
        out.append((*(float(np.ceil(v * 100 - 1e-6) / 100) + 0.0 for v in (C[0][i0], C[1][j0], C[2][k0])),      # to the cm, never into what is graded
                    *(float(np.floor(v * 100 + 1e-6) / 100) + 0.0 for v in (C[0][i1], C[1][j1], C[2][k1]))))
    # what stays in, measured on the true volume
    for b in out:
        F[np.ix_(*[((c[1:] + c[:-1]) / 2 > b[k]) & ((c[1:] + c[:-1]) / 2 < b[k + 3]) for k, c in enumerate(full)])] = False
    return tuple(out), cells(F, full), graded


def flame_sees(det: Detector, pts: np.ndarray, range_factor: float, solids: Solids) -> np.ndarray:
    p0 = np.array([det.x, det.y, det.z], float)
    v = pts - p0
    pan, tilt = np.radians(det.pan_deg), np.radians(det.tilt_deg)
    f = np.array([np.cos(tilt) * np.cos(pan), np.cos(tilt) * np.sin(pan), np.sin(tilt)])
    r = np.array([np.sin(pan), -np.cos(pan), 0.0])
    u = np.cross(r, f)
    vf, vr, vu = v @ f, v @ r, v @ u
    ah = np.degrees(np.arctan2(np.abs(vr), vf))
    av = np.degrees(np.arctan2(np.abs(vu), vf))
    hh, hv = max(det.hfov / 2, 1e-3), max(det.vfov / 2, 1e-3)
    rho = np.sqrt((ah / hh) ** 2 + (av / hv) ** 2)
    in_cone = (vf > 0) & (rho <= 1.0)
    rng = det.range_m * range_factor * (1.0 - (1.0 - det.edge_factor) * np.clip(rho, 0, 1))
    dist = np.linalg.norm(v, axis=1)
    ok = in_cone & (dist <= rng)
    if ok.any():
        idx = np.where(ok)[0]
        ok[idx] = ~solids.blocked(p0, pts[idx])
    return ok


def point_sees(det: Detector, pts: np.ndarray, cloud_d: float, solids: Solids | None = None) -> np.ndarray:
    p0 = np.array([det.x, det.y, det.z], float)
    if solids is not None and solids.buried(p0):
        return np.zeros(len(pts), bool)
    return np.linalg.norm(pts - p0, axis=1) <= cloud_d / 2.0


def opgd_sees(det: Detector, pts: np.ndarray, cloud_d: float, setpoint_lelm: float,
              cloud_conc_lel: float = 1.0) -> np.ndarray:
    """Integrated path concentration through a uniform spherical cloud >= set point (LEL.m)."""
    a = np.array([det.x, det.y, det.z], float)
    b = np.array([det.x2, det.y2, det.z2], float)
    L = np.linalg.norm(b - a)
    if L < 1e-6:
        return np.zeros(len(pts), bool)
    dirv = (b - a) / L
    w = pts - a
    t = w @ dirv
    h2 = np.einsum("ij,ij->i", w, w) - t ** 2
    R2 = (cloud_d / 2.0) ** 2
    half = np.sqrt(np.clip(R2 - h2, 0, None))
    t1 = np.clip(t - half, 0, L)
    t2 = np.clip(t + half, 0, L)
    chord = np.where(h2 < R2, t2 - t1, 0.0)
    return chord * cloud_conc_lel >= setpoint_lelm


END_M = 0.3  # m, what an end of a beam may stand in: its bracket, the wall behind it


def beam_blocked(det: Detector, solids: Solids) -> bool:
    """Something solid stands between the transmitter and the receiver of an open-path pair, or one of them is inside it. The
    same answer whichever end is the transmitter; the wall, post or vessel an end is mounted on (END_M deep) does not count."""
    a, b = np.array([det.x, det.y, det.z], float), np.array([det.x2, det.y2, det.z2], float)
    ln = float(np.linalg.norm(b - a))
    if ln <= 2.5 * END_M:
        return False
    u = (b - a) / ln * END_M
    ends = np.array([a + u, b - u])
    return bool(np.asarray(solids.inside(ends), bool).any() or solids.blocked(ends[0], ends[1:])[0])


def _in_unit(kind: str, v, unit: str) -> float | None:
    """A set point in LEL.m (open path), %LEL (point) or ppm (toxic); None when its unit cannot be read as that."""
    u = "".join(c for c in (unit or "").lower() if c.isalnum() or c == "%").replace("lfl", "lel")
    if v is None or v <= 0:
        return None
    if kind == "opgd":
        return float(v) if u in ("", "lelm", "lelmeter", "lelmeters", "lelmetre", "lelmetres", "lelxm") else v / 100 if u in ("%lelm", "lel%m") else None
    if kind == "point_gas":
        return float(v) if u in ("", "%", "%lel", "lel%") or u == "lel" and v > 1 else v * 100.0 if u == "lel" else None
    return float(v) if u in ("", "ppm", "ppmv") else v / 1000 if u == "ppb" else v * 1e4 if u in ("%", "vol%", "%vol", "%v") else None


def set_point(project: Project, d: Detector) -> tuple:
    """(set point the coverage is measured at, where it comes from): the detector's own one, else that of the study. "unit": it has one
    of its own whose unit does not fit the detector, so the study's counts."""
    ph, act = project.philosophy, project.philosophy.basis() == "action"
    of = {"opgd": (ph.opgd_alarm_lelm, ph.opgd_action_lelm), "toxic": (ph.toxic_alarm_ppm, ph.toxic_action_ppm)}.get(d.kind, (ph.point_alarm_pct, ph.point_action_pct))[act]
    raw = d.alarm_high if act else d.alarm_low
    own = _in_unit(d.kind, raw, d.alarm_unit)
    return (of, "study" if raw is None else "unit") if own is None else (own, "own" if abs(own - of) > 1e-9 else "study")


def cloud_conc(project: Project) -> float:
    """Concentration of the design cloud, in LEL."""
    try:
        return max(float(project.d3d_settings.get("cloud_conc_lel", 1.0) or 1.0), 0.0)
    except (TypeError, ValueError):
        return 1.0


def detector_mask(project: Project, zone: Zone, det: Detector, hazard: str, pts: np.ndarray,
                  solids: Solids | None = None, basis=None) -> np.ndarray:
    """``basis``: the zone_basis of the zone, when the caller asks for many detectors."""
    b = basis or zone_basis(project, zone)
    if solids is None:
        solids = project_solids(project)
    if hazard == "fire" and det.kind == "flame":
        return flame_sees(det, pts, b.fire_range_factor, solids)
    if hazard == "gas" and det.kind == "point_gas":
        if set_point(project, det)[0] > 100 * cloud_conc(project) + 1e-9:
            return np.zeros(len(pts), bool)  # the cloud never gets as rich as the set point (ISA B.3.1)
        return point_sees(det, pts, b.gas_cloud_m, solids)
    if hazard == "gas" and det.kind == "opgd":
        sp, conc = set_point(project, det)[0], cloud_conc(project)
        if beam_blocked(det, solids):
            return np.zeros(len(pts), bool)  # something solid stands in the beam: the pair is in fault, it detects nothing
        return opgd_sees(det, pts, b.gas_cloud_m, sp, conc)
    if hazard == "toxic" and det.kind == "toxic":
        return point_sees(det, pts, b.toxic_cloud_m, solids)
    return np.zeros(len(pts), bool)


def zone_detectors_for(project: Project, zone: Zone, hazard: str) -> list:
    """Detectors that vote in this zone: its own, and every other one that reaches into it - a detector does not know zone
    borders, and Detect3D counts all of them. A room is closed by walls the model may not hold, so only detectors standing in
    its plan count there. ``philosophy.zone_voting = "own"`` keeps the vote inside the zone."""
    kinds = KINDS_FOR[hazard]
    out, basis, own_only, by_id = [], None, project.philosophy.zone_voting == "own", {z.id: z for z in project.zones}
    for d in project.detectors:
        if d.kind not in kinds:
            continue
        inside = zone.x0 <= d.x <= zone.x1 and zone.y0 <= d.y <= zone.y1
        own = by_id.get(d.zone_id) if d.zone_id else None
        if own is not None and own.indoor and not zone.indoor:      # it hangs in a room: the walls keep the outside from it
            continue
        # a detector votes in its own zone, or in this zone when it is unassigned or assigned to a zone that does
        # not map this hazard (e.g. an open-path detector tagged to the fire zone of the same plot)
        if d.zone_id == zone.id or (inside and (own is None or not own.covers(hazard))):
            out.append(d)
        elif not own_only and not inside and not zone.indoor:
            basis = basis or zone_basis(project, zone)
            reach = d.range_m * basis.fire_range_factor if hazard == "fire" else (basis.gas_cloud_m if hazard == "gas" else basis.toxic_cloud_m) / 2
            if _distance_to(zone, d) < reach:
                out.append(d)
        elif not own_only and inside:
            out.append(d)
    return out


def _distance_to(z: Zone, d: Detector) -> float:
    """From the detector (or the box around its beam) to the zone box."""
    gap = 0.0                                  # plain numbers: asked for every detector and zone at every change
    for p, q, a, b in ((d.x, d.x2, z.x0, z.x1), (d.y, d.y2, z.y0, z.y1), (d.z, d.z2, z.floor_z, z.ceiling_z)):
        if d.kind != "opgd":
            q = p
        gap += max(0.0, a - max(p, q), min(p, q) - b) ** 2
    return math.sqrt(gap)


def leak_gas_reach(project: Project) -> list[tuple]:
    """Release philosophy (ISA 4.4, Tables 2 and 3): for each confirmed leak source, the gas or toxic detectors that notice the design
    cloud when it stands round it: [(LeakSource, hazard, [detector tags])]."""
    from .ranking import rank_zone
    out, solids = [], project_solids(project)
    for hz in ("gas", "toxic"):
        for s in project.leak_sources:
            z = next((q for q in project.zones if q.covers(hz) and q.x0 <= s.x <= q.x1 and q.y0 <= s.y <= q.y1 and rank_zone(project, q)[hz].grade != "N/A"), None)
            if not s.confirmed or z is None:
                continue
            pt, b = np.array([[s.x, s.y, s.z]], float), zone_basis(project, z)
            out.append((s, hz, [d.tag for d in zone_detectors_for(project, z, hz) if detector_mask(project, z, d, hz, pt, solids, b)[0]]))
    return out


BREATHING_M = 1.5


def perimeter_cover(project: Project, zone: Zone, hazard: str, step: float = 1.0) -> float:
    """Perimeter philosophy: share of the edge of the zone where one detector notices the design cloud, at breathing height for toxic
    gas and at the height of the detectors for flammable gas."""
    ds = zone_detectors_for(project, zone, hazard)
    if not ds:
        return 0.0
    z = zone.floor_z + BREATHING_M if hazard == "toxic" else sorted(d.z for d in ds)[len(ds) // 2]
    z = min(max(z, zone.floor_z), zone.ceiling_z)
    xs = np.linspace(zone.x0, zone.x1, max(2, int((zone.x1 - zone.x0) / step) + 1))
    ys = np.linspace(zone.y0, zone.y1, max(2, int((zone.y1 - zone.y0) / step) + 1))
    pts = np.array([(x, y, z) for y in (zone.y0, zone.y1) for x in xs] + [(x, y, z) for x in (zone.x0, zone.x1) for y in ys[1:-1]], float)
    solids, b = project_solids(project), zone_basis(project, zone)
    return float(np.any([detector_mask(project, zone, d, hazard, pts, solids, b) for d in ds], axis=0).mean())


def leak_source_visibility(project: Project) -> list[tuple]:
    """Screening equivalent of Detect3D cone targets: for each confirmed leak source, the flame detectors that see a
    point 0.5 m above it (mid-height of a 1 m pool-fire cone) - returns [(LeakSource, [detector tags])]."""
    out = []
    solids = project_solids(project)
    for s in project.leak_sources:
        if not s.confirmed:
            continue
        z = next((zz for zz in project.zones if zz.covers("fire") and zz.x0 <= s.x <= zz.x1 and zz.y0 <= s.y <= zz.y1),
                 None)
        if z is None:
            out.append((s, []))
            continue
        rf = zone_basis(project, z).fire_range_factor
        pt = np.array([[s.x, s.y, s.z + 0.5]], float)
        seen = [d.tag for d in project.detectors if d.kind == "flame" and flame_sees(d, pt, rf, solids)[0]]
        out.append((s, seen))
    return out


def compute(project: Project, zone: Zone, hazard: str, res: float | None = None,
            grid: Grid | None = None) -> CoverageResult:
    solids = project_solids(project)
    grid = grid or build_grid(project, zone, res, solids)
    counts = np.zeros(len(grid.pts), np.int16)
    per = {}
    g, basis = grid.graded, zone_basis(project, zone)
    ng = max(int(g.sum()), 1)
    for d in zone_detectors_for(project, zone, hazard):
        m = detector_mask(project, zone, d, hazard, grid.pts, solids, basis)
        counts += m.astype(np.int16)
        per[d.tag or d.id] = float((m & g).sum()) / ng
    cg = counts[g]
    n = len(cg)
    res_ = CoverageResult(zone.id, hazard, grid, counts, n_points=n, per_detector=per)
    if n:
        res_.f0 = float((cg == 0).sum()) / n
        res_.f1 = float((cg == 1).sum()) / n
        res_.f2 = float((cg >= 2).sum()) / n
    return res_


KEPT: dict = {}


def signature(project: Project) -> str:
    """Everything the built-in coverage depends on; names, notes and results do not count."""
    import hashlib
    import json
    d = project.to_dict()
    keep = {k: d[k] for k in ("zones", "equipment", "detectors", "obstacles", "null_zones", "pipe_runs", "fittings", "fluids", "philosophy",
                              "library", "grid_res_m")}
    keep["leaks"] = [[s.x, s.y, s.z, s.confirmed] for s in project.leak_sources]
    keep["d"] = {k: project.d3d_settings.get(k) for k in ("ignition_for_gas", "cloud_conc_lel")} | {"ambient": project.info.ambient_c}
    return hashlib.sha1(json.dumps(keep, sort_keys=True, default=str).encode()).hexdigest()


def result(project: Project, zone: Zone, hazard: str, sig: str = "") -> CoverageResult:
    """``compute`` for a page, a report and a drawing that ask for the same figure one after the other: calculated once."""
    key = (sig or signature(project), zone.id, hazard)
    r = KEPT.pop(key, None) or compute(project, zone, hazard)
    KEPT[key] = r                                     # the last one used stays longest
    size = lambda q: len(q.counts) * 30               # bytes of the points and the counts  # noqa: E731
    while len(KEPT) > 12 and (len(KEPT) > 3 * len(project.zones) + 6 or sum(map(size, KEPT.values())) > 3e8):
        KEPT.pop(next(iter(KEPT)), None)
    return r


def achieved(project: Project, cr: CoverageResult) -> float:
    """Coverage measured against the philosophy's coverage basis (alarm=1ooN, action=2ooN)."""
    ph = project.philosophy
    voting = ph.target_voting()
    return cr.cov_2oon if voting.startswith("2") else cr.cov_1oon


def scenario_coverage(scenarios: list, voting: str = "1ooN") -> float | None:
    """ISA B.4 / Annex D.3: frequency-weighted fraction of scenario outcomes detected."""
    tot = sum(s.frequency * s.weight for s in scenarios)
    if tot <= 0:
        return None
    key = "detected_2oon" if voting.startswith("2") else "detected_1oon"
    return sum(s.frequency * s.weight for s in scenarios if getattr(s, key)) / tot
