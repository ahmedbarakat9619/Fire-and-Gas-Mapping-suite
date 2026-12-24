"""Technical report content (blocks) generated from the study - used by the company-template report.

"Technical" mode: describes the facility, basis, method, results and their interpretation only. No software
instructions, no tool-related recommendations ("re-run", "import into ..."). Interpretation sentences are derived from
the data (shadowed fraction, single-detector 1ooN coverage, overlap = >=2ooN fraction, target visibility, margins).
"""
from __future__ import annotations

import os
import tempfile

from . import refdata as R
from .coverage import achieved, leak_source_visibility, result
from .d3d_native import targets_summary
from .design_basis import all_decisions, zone_basis
from .ranking import HAZARD_EN, HAZARDS, rank_zone

KIND_EN = {"flange": "Flanged joint", "small_bore": "Small-bore connection", "closure": "Closure", "seal": "Seal",
           "instrument": "Instrument connection", "other": "Other"}


def _pct(v):
    return "-" if v is None else f"{v * 100:.1f} %"


def _result_for(project, z, hz):
    """(source, >=1ooN, >=2ooN, cov0) preferring Detect3D results over the screening engine."""
    from .integrity import results_for
    from .isa_check import scenario_result, scenario_state
    sc = scenario_result(project, z, hz)
    if sc:
        return "scenarios", sc[0], sc[1], 1 - sc[0]
    d3 = results_for(project, z.id, hz)
    if d3:
        x = d3[-1]
        return "Detect3D", x.one_oo_n(), x.cov_2plus, x.cov_0
    if scenario_state(project, z, hz):
        return "scenarios", None, None, None
    c = result(project, z, hz)
    return "screening", c.cov_1oon, c.cov_2oon, c.f0


LEAK_STATE = {"confirmed": "Confirmed", "proposed": "Proposed - to be confirmed"}


def set_points(project, d) -> str:
    """Low / high set point of a detector: its own, else those of the philosophy."""
    ph = project.philosophy
    if d.kind == "flame":
        return "-"
    lo, hi, u = {"opgd": (ph.opgd_alarm_lelm, ph.opgd_action_lelm, "LEL.m"), "toxic": (ph.toxic_alarm_ppm, ph.toxic_action_ppm, "ppm")}.get(
        d.kind, (ph.point_alarm_pct, ph.point_action_pct, "% LEL"))
    from .coverage import _in_unit
    lo, hi = (_in_unit(d.kind, own, d.alarm_unit) or v for own, v in ((d.alarm_low, lo), (d.alarm_high, hi)))      # what the coverage is calculated with
    return f"{lo:g} / {hi:g} {u}"


def duty(project, d) -> str:
    ph = project.philosophy
    return "Alarm" if ph.action_mode == "alarm_only" else f"Alarm {ph.alarm_voting}, action {ph.action_voting.split(' ')[0]}"


def aim(d) -> str:
    """Both conventions, so that the number cannot be read the wrong way round."""
    return f"{d.pan_deg % 360:.0f} / {(90 - d.pan_deg) % 360:.0f}"


def summary_rows(project) -> list:
    """[(zone, hazard, grade, target, source, value, minimum, result)] of every graded hazard; a current Detect3D result comes first."""
    from .report import verdict
    ph, out = project.philosophy, []
    for z in project.zones:
        for hz, r in rank_zone(project, z).items():
            if r.grade == "N/A":
                continue
            src, one, two, _c0 = _result_for(project, z, hz)
            val = two if ph.two_oo_n() else one
            out.append((z.name, hz, r.grade, r.target, {"Detect3D": "Detect3D", "scenarios": ("Scenarios (entered)" if val is not None else "Scenarios (missing or out of date)")}.get(src, "Suite (preliminary)"), val, r.min_acceptable,
                        verdict(val, r.target, r.min_acceptable, r.strict)))
    return out


def _keys(project, rows) -> list:
    """"zone id|hazard" of every row of ``summary_rows``: two zones may have the same name."""
    v = [f"{z.id}|{h}" for z in project.zones for h, r in rank_zone(project, z).items() if r.grade != "N/A"]
    if len(v) == len(rows):
        return v
    ids = {z.name: z.id for z in project.zones}
    return [f"{ids[q[0]]}|{q[1]}" for q in rows]


def open_points(project, rows, d3d_stale: bool = False) -> list[dict]:
    """The points of the workflow guide that keep the study preliminary; ``rows`` from ``summary_rows``."""
    from .coverage import zone_detectors_for
    from .workflow import guide
    cov = {}
    for k, (_n, hz, _g, target, _s, val, _m, res) in zip(_keys(project, rows), rows):
        if zone_detectors_for(project, project.zone(k.split("|")[0]), hz):
            cov[k] = {"achieved": val, "target": target, "verdict": res}
    return guide(project, cov, d3d_stale)["open"]


def isa_rows(project, rows) -> list:
    """The ISA check as rows of a table; ``rows`` from ``summary_rows``."""
    from .isa_check import STATE, check
    cov = {k: {"achieved": v, "target": t, "verdict": res} for k, (_n, _h, _g, t, _s, v, _m, res) in zip(_keys(project, rows), rows) if v is not None}
    return [(r["clause"], r["en"], STATE[r["state"]][0], "; ".join(x for x in (f"Reference: {r['answer']}" if r["answer"] else "", r["note"]) if x) or "-") for r in check(project, cov)]


REQ_HEAD = ("Zone / hazard", "Set points and voting", "Coverage", "PFD sensor / logic / final (architecture, test interval)", "Action", "Response / allowed, s", "Trip mode", "Shared equipment")


def requirement_rows(project) -> list:
    from .effectiveness import case_coverage, evaluate, study_arch
    ph, arch, out = project.philosophy, study_arch(project), []
    sp = {"fire": "-", "gas": f"point {ph.point_alarm_pct:g} / {ph.point_action_pct:g} %LEL, open path {ph.opgd_alarm_lelm:g} / {ph.opgd_action_lelm:g} LEL.m",
          "toxic": f"{ph.toxic_alarm_ppm:g} / {ph.toxic_action_ppm:g} ppm"}
    for c in project.effectiveness:
        z, r = project.zone(c.zone_id), evaluate(c, case_coverage(project, c), arch)
        need = "-" if r.needed_cov is None else "> 100 %" if r.needed_cov > 1 else f"{r.needed_cov:.0%}"
        out.append((f"{z.name if z else '-'} / {HAZARD_EN.get(c.hazard, c.hazard)}", f"{sp.get(c.hazard, '-')}; alarm {ph.alarm_voting}, action {ph.action_voting}",
                    f"{'not known' if r.meets is None else format(r.coverage, '.0%')}, needed {need}",
                    f"{r.pfd_sensor:.1e} ({arch}, {c.sensor_ldu:.1e} /h, {c.sensor_ti_h / 730:.0f} months) / {r.pfd_logic:.1e} / {r.pfd_final:.1e} ({c.final_ldu:.1e} /h, {c.final_ti_h / 730:.0f} months)",
                    {"fire": ph.fire_actions, "gas": ph.gas_actions, "toxic": ph.toxic_actions}.get(c.hazard, "-"),
                    f"{'not stated' if r.response_s is None else format(r.response_s, 'g') + ('' if None not in (c.t_detect, c.t_logic, c.t_final, c.t_action) else ' so far')} / {'not stated' if not c.t_allowed else format(c.t_allowed, 'g')}",
                    "energise to trip" if c.trip_mode == "energise" else "de-energise to trip", c.shared_with.strip() or "not stated"))
    return out


def recommendations(project, rows) -> list[str]:
    """What still has to be done or watched, from the state of the study."""
    from .integrity import results_for
    from .coverage import zone_detectors_for
    from .placement import unsuitable
    out, ph = [], project.philosophy
    bad = [f"{z} ({HAZARD_EN[h].lower()})" for z, h, *_r, v in rows if v == "FAIL"]
    if bad:
        out.append(f"Improve the layout of {', '.join(bad)}: re-aim or add detectors, or justify a different design basis, until the minimum acceptable coverage is reached.")
    if any(r[7] == "MARGINAL" for r in rows):
        out.append("The coverage of the zones marked MARGINAL is accepted under EGPC §8.5 (80 %), which is below the target of ISA-TR84.00.07 for the grade; record the acceptance of the company for them.")
    top = sorted({r[0] for r in rows if r[2] == "A*"})
    if top:
        qra = (project.isa.get("astar") or "").strip()
        out.append(f"Grade A* ({', '.join(top)}) asks for a coverage above 90 % and for a further risk study (QRA) that also sets the availability and the mitigation (ISA Annex A.8). "
                   + (f"Reference: {qra}." if qra else "No such study is named in this revision."))
    if project.detectors:
        done, per = (project.isa.get("asbuilt") or "").strip(), (project.isa.get("review") or "").strip()
        out.append("After installation, check the kind, position, height and aim of every detector on site and calculate the coverage again with what was built (ISA §5.3)." + (f" Record: {done}." if done else ""))
        out.append("Repeat the mapping when equipment, enclosures, process conditions or occupancy change (management of change), and review it at a fixed interval (ISA §5.4, §5.5)"
                   + (f": {per}." if per else "; the interval is not stated yet."))
    sc = [r for r in rows if r[4].startswith("Scenarios")]
    if sc:
        out.append(f"The verdict of {', '.join(dict.fromkeys(f'{r[0]} ({HAZARD_EN[r[1]].lower()})' for r in sc))} rests on the scenarios: keep the dispersion study with this document, and answer the scenarios again after any change of the detectors, set points or process conditions.")
    if any(r[4].startswith("Suite") for r in rows):
        out.append("Verify the layout in Detect3D on the 60 % / 90 % 3D model before the detectors are purchased (ISA §5.2); the coverage in this revision is a preliminary calculation"
                   + ("." if all(r[4].startswith("Suite") for r in rows) else " where no other source is named."))
    heads = sorted({d.model for d in project.detectors if d.kind == "flame" and R.FLAME_DETECTOR_LIBRARY.get(d.model, {}).get("sens")})
    if heads:
        out.append(f"Set the sensitivity of the flame detectors as in this study ({', '.join(heads)}) and record it at commissioning. The data sheet gives the range for "
                   "n-heptane only: confirm the range for the fuels of the plant with the technical manual or the manufacturer.")
    for z in project.zones:
        for h in HAZARDS:
            for d in zone_detectors_for(project, z, h) if rank_zone(project, z)[h].grade != "N/A" else ():
                u = unsuitable(project, z, d)
                if u and u[0] not in out:
                    out.append(u[0] + ".")
    if any(d.kind == "opgd" for d in project.detectors):
        out.append("Keep the open-path beams free: supports must be rigid, and scaffolding or new steel in a beam needs a management of change.")
    if any(d.existing for d in project.detectors):
        out.append("Re-aimed or moved existing detectors: check the cable slack, the hazardous-area certificate and repeat the functional test after the change.")
    out.append("Confirm detector positions on site: access for testing, vibration, water deluge, sun and hot surfaces in the field of view.")
    if not project.detectors:
        out.append("Repeat the mapping when equipment, enclosures, process conditions or occupancy change (management of change).")
    if any(not s.confirmed for s in project.leak_sources):
        out.append("Confirm or remove the leak sources that are still proposed.")
    return out


def interpretation(project) -> list[str]:
    from .report import verdict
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
                 f"{'more than ' if r.strict else ''}{r.target:.0%}")
            vd = verdict(val, r.target, r.min_acceptable, r.strict)
            if vd == "PASS":
                s += f"; the target is met with a margin of {margin:.1f} percentage points."
            elif vd == "MARGINAL":
                s += f"; this does not reach the target of ISA-TR84.00.07 but the {r.min_acceptable:.0%} that EGPC §8.5 accepts for grade {r.grade}."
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
    if project.philosophy.gas_method == "scenario":
        B.append(("p", "Flammable and toxic gas are judged on scenarios: releases that were modelled outside this program (dispersion or CFD), each weighted with its "
                       "frequency; the coverage is the share of them noticed by the detectors. The figures on the volume are given for information. Fire is assessed on the volume."))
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
            set_ = f"azimuth {d.pan_deg:.0f}° (CCW from E), tilt {abs(d.tilt_deg):.0f}° {'down' if d.tilt_deg <= 0 else 'up'}"
            loc_ = f"({d.x:.2f}, {d.y:.2f})"
        elif d.kind == "opgd":
            set_ = set_points(project, d)
            loc_ = f"({d.x:.2f}, {d.y:.2f}) - ({d.x2:.2f}, {d.y2:.2f})"
        else:
            set_ = set_points(project, d)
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

    from .report import verdict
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
            res = "-" if val is None else ("Met" if verdict(val, r.target, r.min_acceptable, r.strict) == "PASS" else (
                "Accepted (>= minimum)" if r.min_acceptable and val >= r.min_acceptable else "Not met"))
            rows.append([z.name, HAZARD_EN[hz], _pct(c0), _pct(one), _pct(two), ("> " if r.strict else "") + f"{r.target:.0%}", res])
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
                c = result(project, z, hz)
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
                allz.append((z.name, hz, val, r))
    res = {k: [f"{x[0]} ({HAZARD_EN[x[1]].lower()})" for x in summary_rows(project) if x[7] == k] for k in ("PASS", "MARGINAL", "FAIL", "-")}
    n = {k: sum(1 for d in project.detectors if d.kind == k) for k in ("flame", "opgd", "point_gas", "toxic")}
    parts = [f"{v} {R.DETECTOR_KINDS[k].lower()}{'s' if v > 1 else ''}" for k, v in n.items() if v]
    B.append(("p", f"The proposed layout comprises {', '.join(parts) if parts else 'no detectors'}."))
    said = [("The layout does not achieve all coverage targets. Not sufficient yet: " + ", ".join(res["FAIL"]) + ".") if res["FAIL"] else "",
            ("Accepted with the minimum of EGPC §8.5, which is below the target of ISA-TR84.00.07: " + ", ".join(res["MARGINAL"]) + ".") if res["MARGINAL"] else "",
            ("The coverage is not known yet for: " + ", ".join(res["-"]) + ".") if res["-"] else ""]
    B.append(("p", " ".join(t for t in said if t) or ("The layout achieves the coverage targets of all graded zones." if allz else "No zone hazard is graded, so there is no coverage target.")))
    for name, hz, v, r in allz:
        B.append(("bul", f"{name} - {HAZARD_EN[hz]}: {_pct(v)} (target {'> ' if r.strict else ''}{r.target:.0%})."))
    for a in project.assumptions:
        B.append(("bul", a))

    B.append(("h1", "REFERENCES"))
    for i, ref in enumerate(R.REFERENCES, 1):
        B.append(("p", f"[{i}] {ref}"))
    return B
