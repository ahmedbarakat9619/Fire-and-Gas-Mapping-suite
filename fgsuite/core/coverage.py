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
def build_grid(project: Project, zone: Zone, res: float | None = None, solids: Solids | None = None) -> Grid:
    res = res or project.grid_res_m or 1.0
    def axis(a, b):                                   # a strip thinner than the grid still gets two rows of points
        return np.arange(a + res / 2, b, res) if b - a > res / 2 or b <= a else np.array([a + (b - a) / 4, b - (b - a) / 4])
    xs, ys = axis(zone.x0, zone.x1), axis(zone.y0, zone.y1)
    zs = np.arange(zone.floor_z + res / 2, zone.ceiling_z, res)
    if len(zs) == 0:
        zs = np.array([zone.floor_z + 0.5])
    Z, Y, X = np.meshgrid(zs, ys, xs, indexing="ij")
    pts = np.stack([X.ravel(), Y.ravel(), Z.ravel()], axis=1)
    buf = project.philosophy.graded_buffer_m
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
    else:
        graded = np.ones(len(pts), bool)
    free = np.ones(len(pts), bool)
    for n in project.zone_null_zones(zone.id):  # excluded volumes
        free &= ~((pts[:, 0] >= n.x0) & (pts[:, 0] <= n.x1) & (pts[:, 1] >= n.y0) & (pts[:, 1] <= n.y1) &
                    (pts[:, 2] >= n.z0) & (pts[:, 2] <= n.z1))
    free &= ~(solids or project_solids(project)).inside(pts)  # a hazard cannot be centred inside steel
    return Grid(xs, ys, zs, pts, graded & free, (len(zs), len(ys), len(xs)), free)


def equipment_boxes(project: Project, zone: Zone) -> list:
    """Graded volume of a zone in the "equipment" mode: the box of each item and the buffer round it, cut at the zone."""
    buf, out = project.philosophy.graded_buffer_m, []
    lo, hi = np.array([zone.x0, zone.y0, zone.floor_z]), np.array([zone.x1, zone.y1, zone.ceiling_z])
    for e in project.zone_equipment(zone.id) if zone.graded_mode != "zone" else ():
        a = np.maximum(np.array([e.x, e.y, e.elevation]) - buf, lo)
        b = np.minimum(np.array([e.x + e.length, e.y + e.width, e.elevation + e.height]) + buf, hi)
        if (b > a).all():
            out.append((*a.tolist(), *b.tolist()))
    return out


def outside_boxes(project: Project, zone: Zone, most: int = 20) -> tuple[list, float]:
    """The part of the zone box that is not graded, as boxes (biggest first), and the share of the zone box that is left over
    after ``most`` of them. Programs that grade the whole box of a zone need them as null-zones to grade the same volume."""
    from .cad_study import _clusters
    E = equipment_boxes(project, zone)
    if not E:
        return [], 0.0
    if len(E) > 24:                                   # crowded: the hull of what touches
        zs = (min(b[2] for b in E), max(b[5] for b in E))
        E = [(q[0], q[1], zs[0], q[2], q[3], zs[1]) for q in _clusters([(b[0], b[1], b[3], b[4]) for b in E], 0.0)]
    E, box = np.array(E), np.array([zone.x0, zone.y0, zone.floor_z, zone.x1, zone.y1, zone.ceiling_z], float)
    C = [np.unique(np.round(np.concatenate([E[:, k], E[:, k + 3], box[[k, k + 3]]]), 3)) for k in range(3)]
    mid = [(c[1:] + c[:-1]) / 2 for c in C]
    M = np.ones([len(m) for m in mid], bool)
    for b in E:
        M[np.ix_(*[(m > b[k]) & (m < b[k + 3]) for k, m in enumerate(mid)])] = False
    dx, dy, dz = (np.diff(c) for c in C)
    vol = lambda m: float(np.einsum("ijk,i,j,k", m.astype(float), dx, dy, dz))  # noqa: E731
    tot, out = float(np.prod(box[3:] - box[:3])), []
    while len(out) < most and vol(M) > .005 * tot:
        best = (0.0, None)
        for k0 in range(len(dz)):
            zm = np.ones(M.shape[:2], bool)
            for k1 in range(k0, len(dz)):
                zm = zm & M[:, :, k1]
                h = C[2][k1 + 1] - C[2][k0]
                if not zm.any() or h * float(np.einsum("ij,i,j", zm.astype(float), dx, dy)) <= best[0]:
                    continue
                for j0 in range(len(dy)):
                    col = np.ones(len(dx), bool)
                    for j1 in range(j0, len(dy)):
                        col = col & zm[:, j1]
                        if not col.any():
                            break
                        edge = np.flatnonzero(np.diff(np.concatenate([[False], col, [False]]).astype(int)))
                        run = C[0][edge[1::2]] - C[0][edge[::2]]
                        i = int(run.argmax())
                        v = float(run[i]) * (C[1][j1 + 1] - C[1][j0]) * h
                        if v > best[0]:
                            best = (v, (edge[2 * i], edge[2 * i + 1], j0, j1 + 1, k0, k1 + 1))
        if best[1] is None:
            break
        i0, i1, j0, j1, k0, k1 = best[1]
        M[i0:i1, j0:j1, k0:k1] = False
        out.append(tuple(round(float(v), 2) for v in (C[0][i0], C[1][j0], C[2][k0], C[0][i1], C[1][j1], C[2][k1])))
    return out, vol(M) / max(tot, 1e-9)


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


def detector_mask(project: Project, zone: Zone, det: Detector, hazard: str, pts: np.ndarray,
                  solids: Solids | None = None, basis=None) -> np.ndarray:
    """``basis``: the zone_basis of the zone, when the caller asks for many detectors."""
    b = basis or zone_basis(project, zone)
    if solids is None:
        solids = project_solids(project)
    ph = project.philosophy
    if hazard == "fire" and det.kind == "flame":
        return flame_sees(det, pts, b.fire_range_factor, solids)
    if hazard == "gas" and det.kind == "point_gas":
        return point_sees(det, pts, b.gas_cloud_m, solids)
    if hazard == "gas" and det.kind == "opgd":
        sp = ph.opgd_action_lelm if ph.basis() == "action" else ph.opgd_alarm_lelm
        conc = float(project.d3d_settings.get("cloud_conc_lel", 1.0))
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
    out, basis, own_only = [], None, project.philosophy.zone_voting == "own"
    for d in project.detectors:
        if d.kind not in kinds:
            continue
        inside = zone.x0 <= d.x <= zone.x1 and zone.y0 <= d.y <= zone.y1
        own = project.zone(d.zone_id) if d.zone_id else None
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
    ends = [(d.x, d.y, d.z)] + ([(d.x2, d.y2, d.z2)] if d.kind == "opgd" else [])
    lo, hi = np.min(ends, axis=0), np.max(ends, axis=0)
    a, b = np.array([z.x0, z.y0, z.floor_z]), np.array([z.x1, z.y1, z.ceiling_z])
    return float(np.linalg.norm(np.maximum(0, np.maximum(a - hi, lo - b))))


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
    keep["d"] = {k: project.d3d_settings.get(k) for k in ("ignition_for_gas", "cloud_conc_lel")}
    return hashlib.sha1(json.dumps(keep, sort_keys=True, default=str).encode()).hexdigest()


def result(project: Project, zone: Zone, hazard: str, sig: str = "") -> CoverageResult:
    """``compute`` for a page, a report and a drawing that ask for the same figure one after the other: calculated once."""
    key = (sig or signature(project), zone.id, hazard)
    r = KEPT.pop(key, None) or compute(project, zone, hazard)
    KEPT[key] = r                                     # the last one used stays longest
    while len(KEPT) > 12:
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
