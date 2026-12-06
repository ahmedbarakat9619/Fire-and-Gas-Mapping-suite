"""Technical report content (blocks) generated from the study - used by the company-template report.

"Technical" mode: describes the facility, basis, method, results and their interpretation only. No software
instructions, no tool-related recommendations ("re-run", "import into ..."). Interpretation sentences are derived from
the data (shadowed fraction, single-detector 1ooN coverage, overlap = >=2ooN fraction, target visibility, margins).
"""
from __future__ import annotations

import os
import tempfile

from . import refdata as R
from .coverage import achieved, compute, leak_source_visibility
from .d3d_native import targets_summary
from .design_basis import all_decisions, zone_basis
from .ranking import HAZARD_EN, HAZARDS, rank_zone

KIND_EN = {"flange": "Flanged joint", "small_bore": "Small-bore connection", "closure": "Closure", "seal": "Seal",
           "instrument": "Instrument connection", "other": "Other"}


def _pct(v):
    return "-" if v is None else f"{v * 100:.1f} %"


def _result_for(project, z, hz):
    """(source, >=1ooN, >=2ooN, cov0) preferring Detect3D results over the screening engine."""
    d3 = [x for x in project.d3d_results if x.zone_id == z.id and x.hazard == hz]
    if d3:
        x = d3[-1]
        return "Detect3D", x.one_oo_n(), x.cov_2plus, x.cov_0
    c = compute(project, z, hz)
    return "screening", c.cov_1oon, c.cov_2oon, c.f0


def interpretation(project) -> list[str]:
    ph = project.philosophy
    out = []
    n_flame = sum(1 for d in project.detectors if d.kind == "flame")
    n_op = sum(1 for d in project.detectors if d.kind == "opgd")
    n_pt = sum(1 for d in project.detectors if d.kind in ("point_gas", "toxic"))
    for z in project.zones:
        zr = rank_zone(project, z)
        for hz in HAZARDS:
            r = zr[hz]
            if r.grade == "N/A":
                continue
            src, one, two, c0 = _result_for(project, z, hz)
            val = two if ph.two_oo_n() else one
            vot = ph.target_voting()
            if val is None or r.target is None:
                continue
            margin = (val - r.target) * 100
            what = {"fire": "flame detection", "gas": "flammable gas detection", "toxic": "toxic gas detection"}[hz]
            s = (f"The {what} coverage of {z.name} is {_pct(val)} at >= {vot} against a grade {r.grade} target of "
                 f"{r.target:.0%}")
            if val >= r.target:
                s += f"; the target is met with a margin of {margin:.1f} percentage points."
            elif r.min_acceptable is not None and val >= r.min_acceptable:
                s += f"; this is below the target but above the {r.min_acceptable:.0%} minimum accepted for grade {r.grade}."
            else:
                s += f"; the target is not met (shortfall {abs(margin):.1f} percentage points)."
            out.append(s)
            if c0 and c0 > 0.001:
                out.append(f"The undetected fraction of {z.name} ({_pct(c0)}) corresponds to volumes shadowed by "
                           "equipment and piping or beyond the effective range of the detectors for the design-basis "
                           f"{'fire' if hz == 'fire' else 'cloud'}; these areas are shown in the coverage contours.")
            if hz == "fire" and n_flame == 1:
                out.append("With a single flame detector the coverage is 1ooN only; this is consistent with an alarm "
                           "philosophy in which the operator confirms the event before isolation."
                           if ph.action_mode == "alarm_only" else
                           "With a single flame detector no part of the zone is covered at 2ooN, so confirmed-fire "
                           "voting cannot be achieved with this layout.")
            if hz == "gas" and two is not None and two > 0:
                out.append(f"{_pct(two)} of {z.name} is seen by two or more gas detectors (overlap of the detector "
                           "beams/points), giving redundancy in that part of the zone.")
    if project.d3d_targets:
        seen, tot = targets_summary(project.d3d_targets)
        if seen == tot:
            out.append(f"All {tot} leak-source targets are within the field of view of at least one detector, so a fire "
                       "at any identified release point would be detected.")
        else:
            miss = ", ".join(t.name for t in project.d3d_targets if t.n_seen == 0)
            out.append(f"{seen} of {tot} leak-source targets are seen; the following are not seen by any detector: {miss}.")
    if n_op and not n_pt:
        out.append(f"Gas detection relies on {n_op} open-path detector(s); the beams integrate concentration along "
                   "their path, which suits releases from long linear piping runs.")
    if ph.action_mode == "alarm_only":
        out.append("All detection functions raise alarms only; isolation is initiated by the operator after "
                   "confirmation, so coverage is assessed at >= 1ooN.")
    return out


def blocks(project, images: list | None = None, include_screening_maps: bool = False) -> list:
    """Build the technical report as a list of blocks for report_template.build()."""
    info, ph = project.info, project.philosophy
    tmp = tempfile.mkdtemp(prefix="fgs_rc_")
    B = []
    B.append(("h1", "INTRODUCTION"))
    B.append(("p", f"This report presents the fire and gas (F&G) detection mapping study of {info.name}"
                   + (f", {info.facility}" if info.facility else "") + (f" ({info.unit})" if info.unit else "") + ". "
                   "The study determines the type, number, location, elevation and orientation of fire and gas "
                   "detectors required to achieve the detection performance targets of the facility."))
    B.append(("p", "The study follows EGPC-PSM-GL-017 (Fire and Gas Mapping Guideline) and ISA-TR84.00.07-2018 "
                   "(Guidance on the Evaluation of Fire, Combustible Gas and Toxic Gas System Effectiveness)."))
    B.append(("h2", "Objectives"))
    for t in ("Identify the leak sources and the areas requiring fire and gas detection.",
              "Define the detection philosophy, hazard grades and coverage targets.",
              "Verify the detector layout against the targets by three-dimensional geographic coverage mapping.",
              "Provide the detector schedule and layout."):
        B.append(("bul", t))

    B.append(("h1", "FACILITY DESCRIPTION"))
    loc = f"{info.location} / {'normally unmanned' if info.manned == 'unmanned' else 'manned'}"
    B.append(("p", f"The facility is {loc}. The mapping zones and the equipment considered are listed below."))
    zrows = []
    for z in project.zones:
        typ = {"all": "Fire & gas", "fire": "Fire", "gas": "Gas", "toxic": "Toxic"}[z.hazards]
        zrows.append([z.name, typ, f"({z.x0:g}, {z.y0:g}, {z.floor_z:g}) - ({z.x1:g}, {z.y1:g}, {z.ceiling_z:g})",
                      R.OCCUPANCY[z.occupancy][1].split("(")[0].strip(), R.CONGESTION[z.congestion][1].split("(")[0].strip()])
    B.append(("table", "Mapping zones", ["Zone", "Type", "Extent (m)", "Occupancy", "Confinement / congestion"], zrows,
              [1500, 1100, 3200, 2000, 2200]))
    if project.leak_sources:
        B.append(("h2", "Leak sources"))
        B.append(("p", "Potential release points were identified on the layout: flanged joints, closures and small-bore "
                       "connections (drains, vents, instrument tappings). Welded joints and welded valves are not "
                       "considered leak sources."))
        rows = [[s.tag, KIND_EN.get(s.kind, s.kind), s.description, f"{s.x:g}", f"{s.y:g}", f"{s.z:g}"]
                for s in project.leak_sources if s.confirmed]
        B.append(("table", "Leak sources", ["Tag", "Type", "Description", "X (m)", "Y (m)", "Z (m)"], rows,
                  [1000, 1800, 3400, 1100, 1100, 1100]))

    B.append(("h1", "FIRE AND GAS DETECTION PHILOSOPHY"))
    for d in all_decisions(project):
        if d.zone:
            continue
        if d.topic in ("Gas mapping method", "Ignition adjustment for flammable gas rank"):
            continue
        B.append(("bul", [(True, f"{d.topic}: "), f"{d.choice}. {d.why_en}"]))

    B.append(("h1", "METHODOLOGY"))
    B.append(("p", "Detector coverage is assessed with the geographic (volumetric) method: the design-basis hazard is "
                   "postulated at every location of the graded volume of each zone, and each location is classified "
                   "by the number of detectors able to detect it (0, 1, 2 or more). Flame detectors are assessed with "
                   "their cone of vision, effective range for the design fire and line-of-sight obstruction by "
                   "equipment and piping; open-path gas detectors by the integrated concentration along the beam "
                   "through the design gas cloud; point gas detectors by their position inside the cloud."))
    if project.null_zones:
        B.append(("p", "Parts of the zones where no release can occur are excluded from the graded volume (null-zones)."))
    if project.leak_sources:
        B.append(("p", "In addition, targets representing a 1 ft² pool fire (cone 1 m high) are placed at the leak "
                       "sources to confirm that each release point is seen by at least one detector."))

    B.append(("h1", "HAZARD GRADING AND PERFORMANCE TARGETS"))
    rows = []
    for z in project.zones:
        zr = rank_zone(project, z)
        b = zone_basis(project, z)
        for hz in HAZARDS:
            r = zr[hz]
            if r.grade == "N/A":
                continue
            basis = {"fire": f"{b.fire_rho_kw:g} kW fire", "gas": f"{b.gas_cloud_m:g} m cloud",
                     "toxic": f"{b.toxic_cloud_m:g} m cloud"}[hz]
            rows.append([z.name, HAZARD_EN[hz], f"{r.rank:g}" if not r.overridden else "-", r.grade,
                         f"{r.target:.0%} at >= {ph.target_voting()}", basis])
    B.append(("table", "Hazard grades and coverage targets", ["Zone", "Hazard", "Rank", "Grade", "Target",
                                                              "Design basis"], rows,
              [1500, 1800, 900, 900, 2200, 2200]))
    for d in all_decisions(project):
        if d.zone and d.topic.startswith(("Design-basis", "Gas zone vertical", "Fire zone vertical", "Excluded volume")):
            B.append(("bul", [(True, f"{d.zone} - {d.topic}: "), f"{d.choice}. {d.why_en}"]))

    B.append(("h1", "DETECTOR LAYOUT"))
    rows = []
    for d in project.detectors:
        if d.kind == "flame":
            set_ = f"pan {d.pan_deg:.0f}° (CCW from E), tilt {abs(d.tilt_deg):.0f}° {'down' if d.tilt_deg <= 0 else 'up'}"
            loc_ = f"({d.x:.2f}, {d.y:.2f})"
        elif d.kind == "opgd":
            set_ = (f"{d.alarm_low:g} / {d.alarm_high:g} {d.alarm_unit}" if d.alarm_high is not None else
                    f"{ph.opgd_alarm_lelm:g} / {ph.opgd_action_lelm:g} LEL.m")
            loc_ = f"({d.x:.2f}, {d.y:.2f}) - ({d.x2:.2f}, {d.y2:.2f})"
        else:
            set_ = ""
            loc_ = f"({d.x:.2f}, {d.y:.2f})"
        rows.append([d.tag, R.DETECTOR_KINDS.get(d.kind, d.kind), d.model, loc_, f"{d.z:+.2f}", set_])
    B.append(("table", "Detector schedule", ["Tag", "Type", "Model", "Location X, Y (m)", "Elev. (m)", "Settings"],
              rows, [1500, 1700, 1700, 2300, 900, 1900]))
    try:
        from .plotting import save_layout
        lp = save_layout(os.path.join(tmp, "layout.png"), project, "Fire and gas detector layout")
        B.append(("fig", lp, "Fire and gas detector layout", 6.2))
    except Exception:  # noqa: BLE001
        pass

    B.append(("h1", "RESULTS AND INTERPRETATION"))
    rows = []
    for z in project.zones:
        zr = rank_zone(project, z)
        for hz in HAZARDS:
            r = zr[hz]
            if r.grade == "N/A":
                continue
            src, one, two, c0 = _result_for(project, z, hz)
            val = two if ph.two_oo_n() else one
            res = "-" if val is None else ("Met" if val >= r.target else (
                "Accepted (>= minimum)" if r.min_acceptable and val >= r.min_acceptable else "Not met"))
            rows.append([z.name, HAZARD_EN[hz], _pct(c0), _pct(one), _pct(two), f"{r.target:.0%}", res])
    B.append(("table", "Detector coverage results", ["Zone", "Hazard", "0ooN", ">= 1ooN", ">= 2ooN", "Target",
                                                     "Result"], rows, [1500, 1700, 1100, 1200, 1200, 1100, 1800]))
    for s in interpretation(project):
        B.append(("p", s))
    for img in images or []:
        if isinstance(img, (list, tuple)):
            path, cap = img
        else:
            path, cap = img, os.path.splitext(os.path.basename(img))[0].replace("_", " ")
        B.append(("fig", path, cap, 6.0))
    if include_screening_maps:
        from .plotting import save_zone_map
        for z in project.zones:
            for hz in HAZARDS:
                if rank_zone(project, z)[hz].grade == "N/A":
                    continue
                c = compute(project, z, hz)
                pth = save_zone_map(os.path.join(tmp, f"{z.id}_{hz}.png"), project, z, c, hz,
                                    f"{z.name} - {HAZARD_EN[hz]}")
                B.append(("fig", pth, f"{z.name} - {HAZARD_EN[hz]} coverage", 5.5))
    if project.d3d_targets:
        B.append(("h2", "Leak-source target visibility"))
        rows = [[t.name, ", ".join(t.seen_by) or "-", "Seen" if t.n_seen else "Not seen"] for t in project.d3d_targets]
        B.append(("table", "Target visibility", ["Target", "Seen by", "Result"], rows, [3800, 3800, 1800]))
    elif project.leak_sources and any(d.kind == "flame" for d in project.detectors):
        vis = leak_source_visibility(project)
        B.append(("h2", "Leak-source visibility"))
        rows = [[s.tag, ", ".join(v) or "-", "Seen" if v else "Not seen"] for s, v in vis]
        B.append(("table", "Leak-source visibility", ["Leak source", "Seen by", "Result"], rows, [3000, 4600, 1800]))

    B.append(("h1", "CONCLUSIONS"))
    allz = []
    for z in project.zones:
        zr = rank_zone(project, z)
        for hz in HAZARDS:
            r = zr[hz]
            if r.grade == "N/A":
                continue
            src, one, two, c0 = _result_for(project, z, hz)
            val = two if ph.two_oo_n() else one
            if val is not None:
                allz.append((z.name, hz, val, r.target, r.min_acceptable))
    ok = all(v >= t or (m is not None and v >= m) for _, _, v, t, m in allz) if allz else False
    n = {k: sum(1 for d in project.detectors if d.kind == k) for k in ("flame", "opgd", "point_gas", "toxic")}
    parts = [f"{v} {R.DETECTOR_KINDS[k].lower()}{'s' if v > 1 else ''}" for k, v in n.items() if v]
    B.append(("p", f"The proposed layout comprises {', '.join(parts) if parts else 'no detectors'}."))
    B.append(("p", "The layout achieves the coverage targets of all graded zones." if ok else
                   "The layout does not achieve all coverage targets; the zones concerned are identified in the "
                   "results table."))
    for name, hz, v, t, m in allz:
        B.append(("bul", f"{name} - {HAZARD_EN[hz]}: {_pct(v)} (target {t:.0%})."))
    for a in project.assumptions:
        B.append(("bul", a))

    B.append(("h1", "REFERENCES"))
    for i, ref in enumerate(R.REFERENCES, 1):
        B.append(("p", f"[{i}] {ref}"))
    return B
