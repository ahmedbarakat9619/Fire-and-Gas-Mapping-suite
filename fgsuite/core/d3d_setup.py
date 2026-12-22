"""Detect3D set-up sheet: every item to create in Detect3D, in creation order, using the dialog field names of
Detect3D v2.5x (Add Item -> Zone / Null-Zone / Risk Grade / Flame Detector / Open-Path Gas Detector / Point Gas
Detector / Target / Contour). Values are generic: they come from the study (zones, grades, detectors, leak sources).
"""
from __future__ import annotations

import math

from . import d3d_native as N
from .design_basis import zone_basis
from .model import Project
from .ranking import rank_zone

CONE_R1 = round(math.sqrt(0.0929 / math.pi), 2)  # 1 ft2 pool fire -> 0.17 m radius
CONE_H = 1.0

COLUMNS = ["#", "Add Item", "Name", "Type / Parent zone", "Risk Grade", "Point 1 (X, Y, Z)", "Point 2 (X, Y, Z)",
           "Azimuth (deg)", "Declination (deg)", "Low / High Alarm", "Radius 1 / Radius 2 (m)", "Notes"]


def _p(x, y, z):
    return f"{x:g}, {y:g}, {z:g}"


def items(project: Project) -> list[list]:
    ph = project.philosophy
    ver = project.d3d_settings.get("d3d_version", "")
    conv = N.azimuth_convention(ver) if ver else project.d3d_settings.get("angle", "ccw_east")
    conv_txt = "CCW from East (+X)" if conv == "ccw_east" else "CW from North"
    rows = []
    # Risk grades used
    grades = {}
    for z in project.zones:
        zr = rank_zone(project, z)
        b = zone_basis(project, z)
        for hz in ("fire", "gas", "toxic"):
            r = zr[hz]
            if r.grade == "N/A":
                continue
            g = grades.setdefault(r.grade, {"fov": None, "cloud": None, "t1": None, "t2": None})
            if hz == "fire":
                g["fov"] = round(b.fire_range_factor, 2)
            else:
                g["cloud"] = b.gas_cloud_m if hz == "gas" else b.toxic_cloud_m
            tgt = r.target
            if ph.two_oo_n():
                g["t2"] = tgt
            else:
                g["t1"] = tgt
    for gname, g in sorted(grades.items()):
        parts = []
        if g["fov"]:
            parts.append(f"FOV multiplier {g['fov']:g} (design fire range factor)")
        if g["cloud"]:
            parts.append(f"gas cloud size {g['cloud']:g} m")
        if g["t1"]:
            parts.append(f"target >=1ooN {g['t1']:.0%}")
        if g["t2"]:
            parts.append(f"target >=2ooN {g['t2']:.0%}")
        rows.append(["Risk Grade", f"Grade {gname}", "", gname, "", "", "", "", "", "", "; ".join(parts)])
    # Zones then null-zones (parent must exist first)
    for z in project.zones:
        zr = rank_zone(project, z)
        if z.hazards == "fire":
            typ, gr = "Fire Mapping Only", zr["fire"].grade
        elif z.hazards in ("gas", "toxic"):
            typ, gr = "Gas Mapping Only", zr[z.hazards].grade
        else:
            typ = "Fire and Gas Mapping"
            gr = "/".join(dict.fromkeys(zr[h].grade for h in ("fire", "gas", "toxic") if zr[h].grade != "N/A")) or "-"
        rows.append(["Zone", z.name, typ, gr, _p(z.x0, z.y0, z.floor_z), _p(z.x1, z.y1, z.ceiling_z),
                     "", "", "", "", z.description])
    for n in project.null_zones:
        parent = project.zone(n.parent_id)
        rows.append(["Null-Zone", n.name, f"Zone = {parent.name if parent else '?'}", "",
                     _p(n.x0, n.y0, n.z0), _p(n.x1, n.y1, n.z1), "", "", "", "",
                     f"{n.reason}. Select the parent zone when adding - Edit Item cannot change it "
                     "(to fix: delete and recreate)."])
    # Detectors
    for d in project.detectors:
        if d.kind == "flame":
            az = N.pan_to_d3d_azimuth(d.pan_deg, ver) if ver else d.pan_deg
            rows.append(["Flame Detector", d.tag, d.model, "", _p(d.x, d.y, d.z), "", round(az, 2),
                         round(-d.tilt_deg, 2), "", "", f"Azimuth {conv_txt}; declination positive = down"])
        elif d.kind == "opgd":
            lo = d.alarm_low if d.alarm_low is not None else ph.opgd_alarm_lelm
            hi = d.alarm_high if d.alarm_high is not None else ph.opgd_action_lelm
            rows.append(["Open-Path Gas Detector", d.tag, "Combustible", "", _p(d.x, d.y, d.z), _p(d.x2, d.y2, d.z2),
                         "", "", f"{lo:g} / {hi:g} LEL.m", "", ""])
        elif d.kind in ("point_gas", "toxic"):
            if d.kind == "toxic":
                lo, hi, u, t = ph.toxic_alarm_ppm, ph.toxic_action_ppm, "ppm", "Toxic"
            else:
                lo, hi, u, t = ph.point_alarm_pct, ph.point_action_pct, "%LEL", "Combustible"
            lo = d.alarm_low if d.alarm_low is not None else lo
            hi = d.alarm_high if d.alarm_high is not None else hi
            rows.append(["Point Gas Detector", d.tag, t, "", _p(d.x, d.y, d.z), "", "", "", f"{lo:g} / {hi:g} {u}",
                         "", ""])
    # Targets at confirmed leak sources (cones: base outside solids, 1 m high)
    for s in project.leak_sources:
        if not s.confirmed:
            continue
        c = s.cone or {}
        r1, r2, h = (float(c.get(k, d)) for k, d in (("r1", CONE_R1), ("r2", 0.0), ("h", CONE_H)))
        what = "Cone = 1 ft2 pool fire, 1 m high." if not c else f"Cone {h:g} m high, set in the drawing."
        rows.append(["Target", f"{s.tag} {s.description}".strip(), "Cone", "", _p(s.x, s.y, s.z),
                     _p(s.x, s.y, round(s.z + h, 3)), "", "", "", f"{r1:g} / {r2:g}",
                     what + " Keep the base outside solids (a point target inside a solid "
                     "or under a pipe returns a false NO)."])
    # Contours
    for z in project.zones:
        zmid = round((z.floor_z + z.ceiling_z) / 2, 2)
        systems = ["Fire"] if z.hazards == "fire" else (["Gas"] if z.hazards in ("gas", "toxic") else ["Fire", "Gas"])
        for sysn in systems:
            rows.append(["Contour", f"{z.name} {sysn} contour", f"Zone = {z.name}", "", f"On Plane Z = {zmid:g}",
                         "", "", "", "", "", f"System = {sysn}; coverage range 0ooN / 1ooN / >=2ooN"])
    return [[i + 1, *r] for i, r in enumerate(rows)]
