"""Detect3D set-up sheet: every item to create in Detect3D, in creation order, using the dialog field names of
Detect3D v2.5x (Add Item -> Zone / Null-Zone / Risk Grade / Flame Detector / Open-Path Gas Detector / Point Gas
Detector / Target / Contour). Values are generic: they come from the study (zones, grades, detectors, leak sources).
"""
from __future__ import annotations

import math

from .coverage import LEFT, equipment_boxes, graded_buffer, handed_over, handover_parts, outside_boxes, signature
from .design_basis import zone_basis
from .detect3d import Transform, num3
from .model import Project
from .ranking import rank_zone

CONE_R1 = round(math.sqrt(0.0929 / math.pi), 2)  # 1 ft2 pool fire -> 0.17 m radius
CONE_H = 1.0

COLUMNS = ["#", "Add Item", "Name", "Type / Parent zone", "Risk Grade", "Point 1 (X, Y, Z)", "Point 2 (X, Y, Z)",
           "Azimuth (deg)", "Declination (deg)", "Low / High Alarm", "Radius 1 / Radius 2 (m)", "Notes"]


def graded_text(project: Project, z) -> str:
    """What the suite graded in this zone, for the sheets that go to Detect3D."""
    if z.graded_mode == "zone" or not equipment_boxes(project, z):
        return "Whole zone box"
    got = handover_parts(project, z)
    how = f"Equipment + {graded_buffer(project, z):g} m; the null-zones 'outside' cut away the rest"
    return how if len(got) == 1 else f"{how}. Crowded: enter it as the {len(got)} zones '{got[0].name}' ... '{got[-1].name}'; the suite joins their results"


def items(project: Project) -> list[list]:
    ph = project.philosophy
    t = Transform.for_handover(project.d3d_settings)  # the same frame and angles as every other sheet
    conv_txt = "CCW from East (+X)" if t.angle == "ccw_east" else "CW from North"
    tilt_txt = "positive = down" if t.tilt == "pos_down" else "negative = down"

    def _p(x, y, z):
        return ", ".join(num3(v) for v in t.fwd_xyz(x, y, z))

    def _box(*b):
        c = [num3(v) for v in t.fwd_box(*b)]
        return ", ".join(c[:3]), ", ".join(c[3:])
    rows = []
    # Risk grades used. One grade of Detect3D holds one FOV multiplier and one cloud size: when zones of the same letter need
    # different sizes, each size gets a row of its own and the zone row says which one it uses.
    sizes = {}
    for z in project.zones:
        zr, b = rank_zone(project, z), zone_basis(project, z)
        for hz in ("fire", "gas", "toxic"):
            r = zr[hz]
            if r.grade != "N/A":
                v = round({"fire": b.fire_range_factor, "gas": b.gas_cloud_m, "toxic": b.toxic_cloud_m}[hz], 2)
                sizes.setdefault(r.grade, {}).setdefault((hz, v, r.target), []).append(z.name)
    name_of = {}
    need = ">=2ooN" if ph.two_oo_n() else ">=1ooN"

    def what(hz, v, tgt):
        return (f"FOV multiplier {v:g} (design fire range factor)" if hz == "fire" else f"gas cloud size {v:g} m") + f"; target {need} {tgt:.0%}"
    for g, d in sorted(sizes.items()):
        fire, gas = {v for h, v, _t in d if h == "fire"}, {v for h, v, _t in d if h != "fire"}
        if len(fire) <= 1 and len(gas) <= 1 and len({q for _h, _v, q in d}) == 1:
            parts = [what(*k).split(";")[0] for k in sorted({("fire" if h == "fire" else "gas", v, q) for h, v, q in d})]
            for k in d:
                name_of[g, k[0], k[1]] = g
            rows.append(["Risk Grade", f"Grade {g}", "", g, "", "", "", "", "", "", "; ".join(parts) + f"; target {need} {next(iter(d))[2]:.0%}"])
            continue
        for (hz, v, q), zs in sorted(d.items()):
            nm = f"{g}-{hz.upper()}-{v:g}"
            name_of[g, hz, v] = nm
            rows.append(["Risk Grade", f"Grade {nm}", "", nm, "", "", "", "", "", "", what(hz, v, q) + f"; for {', '.join(zs)}. Grade {g} needs "
                         "more than one size in this study: run these zones with this setting on their own (change the grade's properties, "
                         "update, export) if your version has one set of properties per grade."])

    def gname(z, hz):
        r, b = rank_zone(project, z)[hz], zone_basis(project, z)
        v = round({"fire": b.fire_range_factor, "gas": b.gas_cloud_m, "toxic": b.toxic_cloud_m}[hz], 2)
        return "N/A" if r.grade == "N/A" else name_of[r.grade, hz, v]
    # Zones then null-zones (parent must exist first)
    for z in project.zones:
        if z.hazards == "fire":
            typ, gr = "Fire Mapping Only", gname(z, "fire")
        elif z.hazards in ("gas", "toxic"):
            typ, gr = "Gas Mapping Only", gname(z, z.hazards)
        else:
            typ = "Fire and Gas Mapping"
            gr = " / ".join(dict.fromkeys(gname(z, h) for h in ("fire", "gas", "toxic") if gname(z, h) != "N/A")) or "-"
        got = handover_parts(project, z)
        note = "; ".join(t for t in (z.description, "Graded volume: " + graded_text(project, z)) if t)
        for q in got:
            rows.append(["Zone", q.name, typ, gr, *_box(*q.box), "", "", "", "", note if q is got[0] else f"Piece of the zone {z.name}"])
    for n in project.null_zones:
        parent = project.zone(n.parent_id)
        note = (f"{n.reason}. Select the parent zone when adding - Edit Item cannot change it "
                "(to fix: delete and recreate).")
        b = (n.x0, n.y0, n.z0, n.x1, n.y1, n.z1)
        got = handover_parts(project, parent) if parent else []
        if len(got) < 2:
            rows.append(["Null-Zone", n.name, f"Zone = {parent.name if parent else '?'}", "", *_box(*b), "", "", "", "", note])
        for q in got if len(got) > 1 else ():          # a piece of it for every piece of the zone it reaches into
            c = [max(b[k], q.box[k]) for k in range(3)] + [min(b[k], q.box[k]) for k in range(3, 6)]
            if all(c[k + 3] - c[k] > .01 for k in range(3)):
                rows.append(["Null-Zone", f"{n.name} ({q.name.rsplit(' - ', 1)[-1]})", f"Zone = {q.name}", "", *_box(*c), "", "", "", "", note])
    # Detect3D grades the whole box of a zone; the study grades the equipment and the buffer round it
    sig = ""
    for z in project.zones:
        _boxes, rest = outside_boxes(project, z)
        for h, own, his in handed_over(project, z, sig := sig or signature(project)) if rest > LEFT else ():
            rows.append(["Check", f"{z.name} - {h}", "Coverage to expect", "", "", "", "", "", "", "",
                         f"The null-zones cannot follow all {len(equipment_boxes(project, z))} items: some volume that is not graded is still in. For exactly the "
                         f"volume of this sheet the suite gives {his:.1%}; round the equipment (the figure of the study) {own:.1%}. "
                         f"Compare Detect3D with {his:.1%}."])
        for q in handover_parts(project, z):
            for i, b in enumerate(q.nulls, 1):
                rows.append(["Null-Zone", f"{q.name} - outside {i}", f"Zone = {q.name}", "", *_box(*b), "", "", "", "",
                             f"Not part of the graded volume (equipment + {graded_buffer(project, z):g} m). Needed for the same coverage figure as in the study: "
                             "without it Detect3D grades the whole box of the zone."])
    # Detectors
    for d in project.detectors:
        if d.kind == "flame":
            rows.append(["Flame Detector", d.tag, d.model, "", _p(d.x, d.y, d.z), "", round(t.fwd_pan(d.pan_deg), 2),
                         round(t.fwd_tilt(d.tilt_deg), 2), "", "", f"Azimuth {conv_txt}; declination {tilt_txt}"])
        elif d.kind == "opgd":
            lo = d.alarm_low if d.alarm_low is not None else ph.opgd_alarm_lelm
            hi = d.alarm_high if d.alarm_high is not None else ph.opgd_action_lelm
            rows.append(["Open-Path Gas Detector", d.tag, "Combustible", "", _p(d.x, d.y, d.z), _p(d.x2, d.y2, d.z2),
                         "", "", f"{lo:g} / {hi:g} LEL.m", "", ""])
        elif d.kind in ("point_gas", "toxic"):
            if d.kind == "toxic":
                lo, hi, u, gas = ph.toxic_alarm_ppm, ph.toxic_action_ppm, "ppm", "Toxic"
            else:
                lo, hi, u, gas = ph.point_alarm_pct, ph.point_action_pct, "%LEL", "Combustible"
            lo = d.alarm_low if d.alarm_low is not None else lo
            hi = d.alarm_high if d.alarm_high is not None else hi
            rows.append(["Point Gas Detector", d.tag, gas, "", _p(d.x, d.y, d.z), "", "", "", f"{lo:g} / {hi:g} {u}",
                         "", ""])
    # Targets at confirmed leak sources (cones: base outside solids, 1 m high)
    for s in project.leak_sources:
        if not s.confirmed:
            continue
        c = s.cone or {}
        r1, r2, h = (float(c.get(k, d)) for k, d in (("r1", CONE_R1), ("r2", 0.0), ("h", CONE_H)))
        what = "Cone = 1 ft2 pool fire, 1 m high." if not c else f"Cone {h:g} m high, set in the drawing."
        rows.append(["Target", f"{s.tag} {s.description}".strip(), "Cone", "", _p(s.x, s.y, s.z),
                     _p(s.x, s.y, s.z + h), "", "", "", f"{num3(r1 * t.scale)} / {num3(r2 * t.scale)}",
                     what + " Keep the base outside solids (a point target inside a solid "
                     "or under a pipe returns a false NO)."])
    # Contours
    for z in project.zones:
        zmid = num3(t.fwd_xyz(0, 0, (z.floor_z + z.ceiling_z) / 2)[2])
        systems = ["Fire"] if z.hazards == "fire" else (["Gas"] if z.hazards in ("gas", "toxic") else ["Fire", "Gas"])
        for sysn in systems:
            rows.append(["Contour", f"{z.name} {sysn} contour", f"Zone = {z.name}", "", f"On Plane Z = {zmid}",
                         "", "", "", "", "", f"System = {sysn}; coverage range 0ooN / 1ooN / >=2ooN"])
    return [[i + 1, *r] for i, r in enumerate(rows)]
