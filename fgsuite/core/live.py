"""Coverage while the engineer is moving detectors: what a detector sees is kept, so only the ones that changed are
calculated again. Same rules and the same numbers as ``coverage.compute``."""
from __future__ import annotations

import hashlib
import json
import math
from collections import OrderedDict
from dataclasses import asdict, replace

import numpy as np

from .coverage import build_grid, detector_mask, zone_detectors_for
from .design_basis import zone_basis
from .model import Detector, NullZone, Project
from .occlusion import project_solids

SEEN = ("kind", "x", "y", "z", "pan_deg", "tilt_deg", "range_m", "hfov", "vfov", "edge_factor", "x2", "y2", "z2", "alarm_low", "alarm_high", "alarm_unit")
KEEP = 600      # masks kept


class Live:
    def __init__(self):
        self.key, self.grid, self.solids, self.masks = "", None, None, OrderedDict()

    @staticmethod
    def signature(p: Project, zid: str, hz: str) -> str:
        """Everything but the detectors and the null zones."""
        d = [asdict(z) for z in p.zones if z.id == zid]
        for z in d:
            z.pop("name"), z.pop("description"), z.pop("grade_override")
        rows = [d, [[e.x, e.y, e.length, e.width, e.height, e.elevation, e.solid, e.zone_id, e.fluid, e.h2s_ppm, e.tox_gas, e.eq_type, e.pressure_psig,
                     e.temp_c, e.phase, e.nbp_c, e.flash_point_c] for e in p.equipment],
                [asdict(o) for o in p.obstacles], [asdict(o) for o in p.pipe_runs], [asdict(o) for o in p.fittings], [[q.x, q.y, q.z, q.confirmed, q.zone_id] for q in p.leak_sources], p.d3d_settings.get("piping"), [asdict(o) for o in p.fluids],
                asdict(p.philosophy), p.grid_res_m, p.d3d_settings.get("cloud_conc_lel"), p.d3d_settings.get("ignition_for_gas"), p.info.ambient_c,
                [z.grade_override for z in p.zones if z.id == zid], [[z.id, z.hazards] for z in p.zones], hz]
        return hashlib.sha1(json.dumps(rows, sort_keys=True, default=str).encode()).hexdigest()

    def run(self, p: Project, zid: str, hz: str, dets: list | None = None, nulls: list | None = None, level: int | None = None) -> dict:
        """``dets`` / ``nulls``: the lists of the page while something is dragged (default: those of the project)."""
        z = p.zone(zid)
        if z is None:
            raise ValueError("Choose a zone first.")
        key = self.signature(p, zid, hz)
        w = replace(p, detectors=p.detectors if dets is None else [_make(Detector, d) for d in dets],
                    null_zones=p.null_zones if nulls is None else [_make(NullZone, n) for n in nulls])
        if key != self.key:
            self.solids = project_solids(p)
            self.grid = build_grid(replace(p, null_zones=[]), z, None, self.solids, hz)
            self.key = key
            self.masks.clear()
        g, pts = self.grid, self.grid.pts
        graded = g.graded.copy()
        all_n = int(graded.sum())
        for n in w.zone_null_zones(z.id):
            graded &= ~((pts[:, 0] >= n.x0) & (pts[:, 0] <= n.x1) & (pts[:, 1] >= n.y0) & (pts[:, 1] <= n.y1) & (pts[:, 2] >= n.z0) & (pts[:, 2] <= n.z1))
        k = 2 if p.philosophy.two_oo_n() else 1
        basis = zone_basis(w, z)
        votes, seen, counts = zone_detectors_for(w, z, hz), [], np.zeros(len(pts), np.int16)
        for d in votes:
            sig = tuple(getattr(d, f) for f in SEEN)
            m = self.masks.get(sig)
            if m is None:
                m = self.masks[sig] = detector_mask(w, z, d, hz, pts, self.solids, basis)
                if len(self.masks) > KEEP:
                    self.masks.popitem(last=False)
            else:
                self.masks.move_to_end(sig)
            seen.append(m)
            counts += m
        n = int(graded.sum())
        cg = counts[graded]
        only = (counts == k) & graded
        nz, ny, nx = g.shape
        c3, g3 = counts.reshape(nz, ny, nx), graded.reshape(nz, ny, nx)
        if level is None:
            plan = np.where(g3, c3, 9999).min(axis=0)
            hide = ~g3.any(axis=0)
        else:
            plan, hide = c3[int(level)], ~g3[int(level)]
        cells = [None if h else int(v) for v, h in zip(plan.ravel().tolist(), hide.ravel().tolist())]
        c1, c2 = (float((cg >= 1).mean()), float((cg >= 2).mean())) if n else (0.0, 0.0)
        return {"grid": g, "graded": graded, "counts": counts, "cells": cells, "n": n, "all": all_n, "cov1": c1, "cov2": c2, "k": k,
                "achieved": (c2 if k == 2 else c1) if n else None, "votes": votes,
                "per": {d.tag or d.id: float((m & graded).sum()) / max(n, 1) for d, m in zip(votes, seen)},
                "loss": {d.id: float((only & m).sum()) / max(n, 1) for d, m in zip(votes, seen)}}


def _make(cls, d):
    if not isinstance(d, dict):
        return d
    from .model import _from_dict
    o = _from_dict(cls, d)
    for k, v in list(vars(o).items()):
        if isinstance(v, float) and not math.isfinite(v):
            setattr(o, k, 0.0)
    return o
