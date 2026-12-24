"""Does a stored result still belong to the study as it is now? A coverage figure of Detect3D is only valid for the zone box,
the excluded volumes, the solids, the detectors and the target size it was calculated with. Their fingerprint is stored
with every imported result and compared before the result is used."""
from __future__ import annotations

import hashlib
import json

from .design_basis import zone_basis
from .model import Detect3DResult, Project, Zone


def _r(v):
    return None if v is None else round(float(v), 2) + 0.0      # 25 from the browser and 25.0 from Python are one value


def fingerprint(p: Project, z: Zone, hazard: str) -> str:
    from .coverage import cloud_conc, project_solids, rated_equipment, set_point, source_basis, zone_detectors_for
    from .streams import pipe_boxes
    b, ph = zone_basis(p, z), p.philosophy
    size = {"fire": b.fire_range_factor, "gas": b.gas_cloud_m, "toxic": b.toxic_cloud_m}[hazard]
    dets = []
    for d in zone_detectors_for(p, z, hazard):
        aim = (d.pan_deg % 360, d.tilt_deg, d.range_m, d.hfov, d.vfov) if d.kind == "flame" else (d.x2, d.y2, d.z2) if d.kind == "opgd" else ()
        dets.append([d.kind, *[_r(v) for v in (d.x, d.y, d.z, *aim, d.alarm_low, d.alarm_high)]])
        if d.kind in ("point_gas", "opgd"):            # said only where it differs, so that the results of older studies stay valid
            act, sp = ph.basis() == "action", set_point(p, d)[0]
            raw = d.alarm_high if act else d.alarm_low
            if d.kind == "opgd" and raw is not None and abs(sp - raw) > 1e-9:
                dets[-1].append(_r(sp))
            if d.kind == "point_gas" and sp > 100 * cloud_conc(p) + 1e-9:
                dets[-1].append("blind")
    box = [_r(v) for v in (z.x0, z.y0, z.x1, z.y1, z.floor_z, z.ceiling_z)]
    nulls = sorted([_r(v) for v in (n.x0, n.y0, n.z0, n.x1, n.y1, n.z1)] for n in p.zone_null_zones(z.id))
    eqs = [] if z.graded_mode == "zone" else sorted([_r(v) for v in (e.x, e.y, e.elevation, e.length, e.width, e.height)] for e in p.zone_equipment(z.id) if pipe_boxes(p, e, z) is None) + \
        sorted([_r(v) for v in b] for e in p.zone_equipment(z.id) for b in pipe_boxes(p, e, z) or ())
    limits = {"fire": [], "gas": [_r(ph.opgd_alarm_lelm), _r(ph.opgd_action_lelm)], "toxic": []}[hazard]
    solids = [[type(s).__name__, *[_r(v) for v in (*s.lo, *s.hi)]] for s in project_solids(p).items]
    blob = [box, nulls, z.graded_mode, eqs, _r(ph.graded_buffer_m if z.buffer_m is None else z.buffer_m), _r(size), limits, sorted(dets, key=str), sorted(solids, key=str)]
    if hazard == "gas" and cloud_conc(p) != 1:
        blob.append(_r(cloud_conc(p)))
    if src := source_basis(p, z, hazard):                             # graded round the release sources, not round everything
        blob.append(sorted([_r(v) for v in q[2]] for q in src))
    elif out := rated_equipment(p, z, hazard)[1]:                     # items without a grade of their own are not graded
        blob.append(["out", sorted([_r(v) for v in (e.x, e.y, e.elevation, e.length, e.width, e.height)] for e in out)])
    return hashlib.sha1(json.dumps(blob).encode()).hexdigest()[:16]


def stale(p: Project, r: Detect3DResult) -> bool:
    """True when the study changed after the result was imported (results of older files carry no fingerprint)."""
    z = p.zone(r.zone_id)
    return bool(z and r.sig and r.sig != fingerprint(p, z, r.hazard))


def results_for(p: Project, zone_id: str, hazard: str, current_only: bool = True) -> list:
    out = [x for x in p.d3d_results if x.zone_id == zone_id and x.hazard == hazard]
    return [x for x in out if not stale(p, x)] if current_only and out else out


def store(p: Project, results: list) -> int:
    """One result per zone, hazard and method: a new import replaces the old one."""
    for r in results:
        z = p.zone(r.zone_id)
        if z is None:
            continue
        r.sig = fingerprint(p, z, r.hazard)
        p.d3d_results[:] = [x for x in p.d3d_results if (x.zone_id, x.hazard, x.method) != (r.zone_id, r.hazard, r.method)]
        p.d3d_results.append(r)
    return len(results)
