"""Detector layout back to CAD, in the ORIGINAL drawing units and coordinates (paste with PASTEORIG, or COPYBASE
at the marked base point). Inverse of the CAD import transform stored in the project.

Layers: FG_FLAME_DETECTOR, FG_FLAME_FOV, FG_GAS_OPEN_PATH, FG_GAS_POINT, FG_TOXIC, FG_LEAK_SOURCES, FG_TEXT,
FG_BASE_POINT. AutoCAD angles are CCW from +X (the suite's pan convention), so azimuths only need the drawing rotation.
"""
from __future__ import annotations

import math

import ezdxf

from . import refdata as R
from .cad import UNITS, CadSettings, CadTransform


def detector_range_m(project, d) -> float:
    """Effective on-axis range for the zone's design fire (vendor baseline x sqrt(RHO/50))."""
    from .design_basis import zone_basis
    z = project.zone(d.zone_id) or next((z for z in project.zones if z.covers("fire") and
                                         z.x0 <= d.x <= z.x1 and z.y0 <= d.y <= z.y1), None)
    return d.range_m * (zone_basis(project, z).fire_range_factor if z else 1.0)

LAYERS = [("FG_FLAME_DETECTOR", 1), ("FG_FLAME_FOV", 1), ("FG_GAS_OPEN_PATH", 4), ("FG_GAS_POINT", 5),
          ("FG_TOXIC", 3), ("FG_LEAK_SOURCES", 6), ("FG_TEXT", 7), ("FG_BASE_POINT", 3)]
INSUNITS = {"mm": 4, "cm": 5, "m": 6, "in": 1, "ft": 2}


def _transform(project) -> tuple[CadTransform, str]:
    st = CadSettings.from_dict(getattr(project, "cad", None))
    if not st.source and not project.cad:
        return CadTransform(), "m"
    return st.transform(), st.units


def export_detectors(project, path: str, include_leaks: bool = True, title: str | None = None) -> dict:
    tf, units = _transform(project)
    k = 1.0 / UNITS.get(units, 1.0)  # drawing units per metre
    doc = ezdxf.new("R2010", setup=True)
    doc.header["$INSUNITS"] = INSUNITS.get(units, 6)
    doc.header["$LTSCALE"] = 0.5 * k
    for n, c in LAYERS:
        doc.layers.add(n, color=c)
    m = doc.modelspace()
    TH = 0.2 * k  # text height = 0.2 m on paper

    def P(x, y):
        return tf.to_drawing(x, y)

    def txt(s, p, h=TH, lay="FG_TEXT", align="LEFT", rot=0.0):
        t = m.add_text(s, height=h, dxfattribs={"layer": lay, "style": "Standard", "rotation": rot})
        t.set_placement(p, align=getattr(ezdxf.enums.TextEntityAlignment, align))
        return t

    n = {"flame": 0, "opgd": 0, "point_gas": 0, "toxic": 0}
    for d in project.detectors:
        if d.kind == "flame":
            n["flame"] += 1
            c = P(d.x, d.y)
            az = tf.angle_to_drawing(d.pan_deg)
            a = math.radians(az)
            m.add_circle(c, 0.25 * k, dxfattribs={"layer": "FG_FLAME_DETECTOR"})
            tip = (c[0] + 0.7 * k * math.cos(a), c[1] + 0.7 * k * math.sin(a))
            m.add_line(c, tip, dxfattribs={"layer": "FG_FLAME_DETECTOR"})
            l_, r_ = math.radians(az + 150), math.radians(az - 150)
            m.add_lwpolyline([tip, (tip[0] + 0.3 * k * math.cos(l_), tip[1] + 0.3 * k * math.sin(l_)),
                              (tip[0] + 0.3 * k * math.cos(r_), tip[1] + 0.3 * k * math.sin(r_))], close=True,
                             dxfattribs={"layer": "FG_FLAME_DETECTOR"})
            R_ = detector_range_m(project, d) * math.cos(math.radians(d.tilt_deg)) * k
            for side in (-d.hfov / 2, d.hfov / 2):
                aa = math.radians(az + side)
                m.add_line(c, (c[0] + R_ * math.cos(aa), c[1] + R_ * math.sin(aa)),
                           dxfattribs={"layer": "FG_FLAME_FOV", "linetype": "DASHED"})
            m.add_arc(c, R_, az - d.hfov / 2, az + d.hfov / 2, dxfattribs={"layer": "FG_FLAME_FOV", "linetype": "DASHED"})
            for i, s in enumerate([f"{d.tag}  {d.model}", f"EL. {d.z:+.2f} m",
                                   f"PAN {d.pan_deg:.0f} deg (CCW from E) / TILT {abs(d.tilt_deg):.0f} deg "
                                   f"{'DOWN' if d.tilt_deg <= 0 else 'UP'}"]):
                txt(s, (c[0] + 0.4 * k, c[1] - 0.45 * k - i * 0.3 * k), h=0.17 * k)
        elif d.kind == "opgd":
            n["opgd"] += 1
            a_, b_ = P(d.x, d.y), P(d.x2, d.y2)
            m.add_line(a_, b_, dxfattribs={"layer": "FG_GAS_OPEN_PATH", "linetype": "DASHED"})
            ang = math.atan2(b_[1] - a_[1], b_[0] - a_[0])
            for pt, lab in ((a_, "Tx"), (b_, "Rx")):
                cs, sn = math.cos(ang), math.sin(ang)
                hw, hh = 0.2 * k, 0.125 * k
                pts = [(pt[0] + dx * cs - dy * sn, pt[1] + dx * sn + dy * cs)
                       for dx, dy in ((-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh))]
                m.add_lwpolyline(pts, close=True, dxfattribs={"layer": "FG_GAS_OPEN_PATH"})
                txt(lab, pt, h=0.11 * k, lay="FG_GAS_OPEN_PATH", align="MIDDLE_CENTER", rot=math.degrees(ang))
            L = math.dist((d.x, d.y, d.z), (d.x2, d.y2, d.z2))
            alarm = (f"{d.alarm_low:g} / {d.alarm_high:g} {d.alarm_unit or 'LEL.m'}" if d.alarm_high is not None else
                     f"{project.philosophy.opgd_alarm_lelm:g} / {project.philosophy.opgd_action_lelm:g} LEL.m")
            mid = ((a_[0] + b_[0]) / 2, (a_[1] + b_[1]) / 2)
            off = (-math.sin(ang) * 0.4 * k, math.cos(ang) * 0.4 * k)
            for i, s in enumerate([f"{d.tag}  OPEN-PATH GAS DETECTOR", f"BEAM EL. {d.z:+.2f} m / PATH {L:.1f} m / {alarm}"]):
                txt(s, (mid[0] + off[0], mid[1] + off[1] - i * 0.28 * k), h=0.15 * k)
        elif d.kind in ("point_gas", "toxic"):
            n[d.kind] += 1
            lay = "FG_GAS_POINT" if d.kind == "point_gas" else "FG_TOXIC"
            c = P(d.x, d.y)
            m.add_circle(c, 0.2 * k, dxfattribs={"layer": lay})
            sym = R.DETECTOR_SYMBOL.get(d.kind, "")
            txt(sym, c, h=0.12 * k, lay=lay, align="MIDDLE_CENTER")
            txt(f"{d.tag}  EL. {d.z:+.2f} m", (c[0] + 0.3 * k, c[1] + 0.25 * k), h=0.15 * k)
    if include_leaks:
        for s in project.leak_sources:
            if not s.confirmed:
                continue
            c = P(s.x, s.y)
            m.add_circle(c, 0.15 * k, dxfattribs={"layer": "FG_LEAK_SOURCES"})
            txt(s.tag, (c[0] + 0.2 * k, c[1] + 0.15 * k), h=0.12 * k, lay="FG_LEAK_SOURCES")
    # base point (local 0,0)
    bp = P(0, 0)
    m.add_circle(bp, 0.3 * k, dxfattribs={"layer": "FG_BASE_POINT"})
    m.add_line((bp[0] - 0.5 * k, bp[1]), (bp[0] + 0.5 * k, bp[1]), dxfattribs={"layer": "FG_BASE_POINT"})
    m.add_line((bp[0], bp[1] - 0.5 * k), (bp[0], bp[1] + 0.5 * k), dxfattribs={"layer": "FG_BASE_POINT"})
    txt("BASE POINT = STUDY ORIGIN (0, 0)", (bp[0] + 0.4 * k, bp[1] - 0.45 * k), h=0.15 * k, lay="FG_BASE_POINT")
    # schedule table to the right of the study extents
    xs = [z.x1 for z in project.zones] + [d.x for d in project.detectors] + [0]
    ys = [z.y1 for z in project.zones] + [d.y for d in project.detectors] + [0]
    x0, y0 = P(max(xs) + 3, max(ys))
    rows = [["TAG", "TYPE", "LOCATION (X, Y from base pt, m)", "ELEV.", "SETTINGS"]]
    for d in project.detectors:
        if d.kind == "flame":
            rows.append([d.tag, "Flame detector", f"({d.x:.2f}, {d.y:.2f})", f"{d.z:+.2f} m",
                         f"Pan {d.pan_deg:.0f} / tilt {abs(d.tilt_deg):.0f} {'down' if d.tilt_deg <= 0 else 'up'}"])
        elif d.kind == "opgd":
            rows.append([f"{d.tag} Tx/Rx", "Open-path gas", f"({d.x:.2f}, {d.y:.2f}) / ({d.x2:.2f}, {d.y2:.2f})",
                         f"{d.z:+.2f} m", f"{d.alarm_low:g} / {d.alarm_high:g} {d.alarm_unit}" if d.alarm_high is not None
                         else "per philosophy"])
        else:
            rows.append([d.tag, R.DETECTOR_KINDS.get(d.kind, d.kind), f"({d.x:.2f}, {d.y:.2f})", f"{d.z:+.2f} m", ""])
    cw = [k * w for w in (1.8, 2.3, 4.3, 1.2, 3.0)]
    rh = 0.38 * k
    txt(title or "F&G DETECTOR SCHEDULE", (x0, y0 + 0.25 * k), h=0.25 * k)
    for ri, row in enumerate(rows):
        xx = x0
        for ci, val in enumerate(row):
            m.add_lwpolyline([(xx, y0 - ri * rh), (xx + cw[ci], y0 - ri * rh), (xx + cw[ci], y0 - (ri + 1) * rh),
                              (xx, y0 - (ri + 1) * rh)], close=True, dxfattribs={"layer": "FG_TEXT"})
            txt(str(val), (xx + 0.08 * k, y0 - ri * rh - 0.25 * k), h=0.12 * k)
            xx += cw[ci]
    doc.saveas(path)
    au = ezdxf.readfile(path).audit()
    if au.errors or au.fixes:
        raise RuntimeError(f"DXF audit not clean: {len(au.errors)} errors, {len(au.fixes)} fixes")
    return {"counts": n, "units": units, "audit_errors": 0}


def read_back(project, path: str) -> list[tuple]:
    """Detector symbol centres read from an exported file, converted back to local metres (round-trip check)."""
    tf, _ = _transform(project)
    doc = ezdxf.readfile(path)
    out = []
    for e in doc.modelspace():
        if e.dxftype() == "CIRCLE" and e.dxf.layer in ("FG_FLAME_DETECTOR", "FG_GAS_POINT", "FG_TOXIC"):
            out.append((e.dxf.layer, *tf.to_local(e.dxf.center.x, e.dxf.center.y)))
        elif e.dxftype() == "LINE" and e.dxf.layer == "FG_GAS_OPEN_PATH":
            out.append((e.dxf.layer, *tf.to_local(e.dxf.start.x, e.dxf.start.y), *tf.to_local(e.dxf.end.x, e.dxf.end.y)))
    return out
