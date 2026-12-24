"""Fire and gas layout back to CAD, in the ORIGINAL drawing units and coordinates. Inverse of the CAD import transform stored
in the project.

* ``export_detectors``: only what the study adds, to paste into the original drawing (PASTEORIG, or COPYBASE at the marked
  base point).
* ``export_sheets``: the same model with the original linework behind it and A1 sheets ready to issue: one per hazard with
  frame, title block, legend, results, notes, scale and north, and the detector schedule.

Layers are split by hazard so that a sheet (or the user) can show one of them alone. AutoCAD angles are CCW from +X (the pan
convention of the suite), so azimuths only need the drawing rotation. Text and symbol sizes follow the plot scale.
"""
from __future__ import annotations

import datetime as _dt
import math

import ezdxf
from ezdxf.enums import TextEntityAlignment as TA

from . import refdata as R
from .cad import UNITS, CadSettings, CadTransform
from .labels import Labels
from .ranking import HAZARD_EN


def detector_range_m(project, d) -> float:
    """Effective on-axis range for the zone's design fire (vendor baseline x sqrt(RHO/50))."""
    from .design_basis import zone_basis
    z = project.zone(d.zone_id) or next((z for z in project.zones if z.covers("fire") and
                                         z.x0 <= d.x <= z.x1 and z.y0 <= d.y <= z.y1), None)
    return d.range_m * (zone_basis(project, z).fire_range_factor if z else 1.0)


LAYERS = [("FG_FLAME_DETECTOR", 1), ("FG_FLAME_FOV", 1), ("FG_FLAME_RANGE", 11), ("FG_GAS_OPEN_PATH", 6), ("FG_GAS_POINT", 5),
          ("FG_TOXIC", 94), ("FG_LEAK_SOURCES", 30), ("FG_TEXT", 7), ("FG_TEXT_FIRE", 1), ("FG_TEXT_GAS", 5), ("FG_TEXT_TOXIC", 94),
          ("FG_ZONE", 7), ("FG_ZONE_FIRE", 1), ("FG_ZONE_GAS", 5), ("FG_ZONE_TOXIC", 94), ("FG_NULL_ZONE", 8), ("FG_EQUIPMENT", 8),
          ("FG_DIM", 8), ("FG_DIM_FIRE", 8), ("FG_DIM_GAS", 8), ("FG_DIM_TOXIC", 8), ("FG_BASE_POINT", 3), ("FG_SHEET", 7), ("FG_VIEWPORT", 8)]
WEIGHT = {"FG_FLAME_DETECTOR": 35, "FG_GAS_POINT": 35, "FG_TOXIC": 35, "FG_GAS_OPEN_PATH": 35, "FG_ZONE_FIRE": 50, "FG_ZONE_GAS": 50,
          "FG_ZONE_TOXIC": 50, "FG_ZONE": 50, "FG_SHEET": 35}
HAZ_OF = {"flame": "FIRE", "point_gas": "GAS", "opgd": "GAS", "toxic": "TOXIC"}
OF_HAZARD = {"fire": ("FG_FLAME_DETECTOR", "FG_FLAME_FOV", "FG_FLAME_RANGE", "FG_TEXT_FIRE", "FG_ZONE_FIRE", "FG_DIM_FIRE"),
             "gas": ("FG_GAS_OPEN_PATH", "FG_GAS_POINT", "FG_TEXT_GAS", "FG_ZONE_GAS", "FG_DIM_GAS"),
             "toxic": ("FG_TOXIC", "FG_TEXT_TOXIC", "FG_ZONE_TOXIC", "FG_DIM_TOXIC")}
KINDS = {"fire": ("flame",), "gas": ("point_gas", "opgd"), "toxic": ("toxic",)}
INSUNITS = {"mm": 4, "cm": 5, "m": 6, "in": 1, "ft": 2}
SCALES = (20, 25, 50, 75, 100, 125, 150, 200, 250, 300, 400, 500, 750, 1000, 1500, 2000, 2500, 5000, 10000)
A1 = (841.0, 594.0)
MARGIN, STRIP = 10.0, 188.0                               # frame margin and width of the column with the title block, mm
VIEW = (A1[0] - 2 * MARGIN - STRIP - 4, A1[1] - 2 * MARGIN)  # what is left for the plan, mm


def _transform(project) -> tuple[CadTransform, str]:
    st = CadSettings.from_dict(getattr(project, "cad", None))
    if not st.source and not project.cad:
        return CadTransform(), "m"
    return st.transform(), st.units


class _Plan:
    """The study drawn in the model space of a new drawing."""

    def __init__(self, project, background: bool = False):
        self.p = project
        self.tf, self.units = _transform(project)
        self.k = 1.0 / UNITS.get(self.units, 1.0)          # drawing units per metre
        self.doc = doc = ezdxf.new("R2010", setup=True)
        doc.header["$INSUNITS"] = INSUNITS.get(self.units, 6)
        doc.styles.add("FG", font="arial.ttf")            # Arabic tags need a TrueType font
        for n, c in LAYERS:
            doc.layers.add(n, color=c, lineweight=WEIGHT.get(n, 18))
        doc.layers.get("FG_FLAME_RANGE").off()
        doc.layers.get("FG_VIEWPORT").dxf.plot = 0
        if "VIEWPORTS" not in doc.layers:                  # the paper viewport of every sheet is on it
            doc.layers.add("VIEWPORTS", color=8)
        doc.layers.get("VIEWPORTS").dxf.plot = 0
        self.m = doc.modelspace()
        self.n = {"flame": 0, "opgd": 0, "point_gas": 0, "toxic": 0}
        pts = [self.P(x, y) for z in project.zones for x, y in ((z.x0, z.y0), (z.x1, z.y0), (z.x1, z.y1), (z.x0, z.y1))]
        pts += [self.P(d.x, d.y) for d in project.detectors] + [self.P(d.x2, d.y2) for d in project.detectors if d.kind == "opgd"]
        pts = pts or [self.P(0, 0), self.P(10, 10)]
        xs, ys = [q[0] for q in pts], [q[1] for q in pts]
        self.box = (min(xs), min(ys), max(xs), max(ys))
        w, h = (max(xs) - min(xs)) / self.k * 1000, (max(ys) - min(ys)) / self.k * 1000     # mm in nature
        self.scale = next((s for s in SCALES if w / s <= VIEW[0] - 40 and h / s <= VIEW[1] - 40), SCALES[-1])
        self.mm = self.scale / 1000 * self.k               # one millimetre on paper, in drawing units
        pad = 20 * self.mm
        self.lab = Labels((self.box[0] - pad, self.box[2] + pad, self.box[1] - pad, self.box[3] + pad), self.mm, steps=(3.5, 7, 12, 20, 30, 42), wide=.85)
        b = self.P(0, 0)                                   # the text of the base point is there already
        for i in range(12):
            self.lab.block(b[0] + (3 + 4 * i) * self.mm, b[1] - 3.5 * self.mm, 2)
        if background:
            self._background()
        self._zones()
        self._equipment()

    # ------------------------------------------------------------------ helpers
    def P(self, x, y):
        return self.tf.to_drawing(x, y)

    def txt(self, s, p, h=2.0, lay="FG_TEXT", align="LEFT", rot=0.0, space=None, mm=None):
        t = (space or self.m).add_text(str(s), height=h * (self.mm if mm is None else mm), dxfattribs={"layer": lay, "style": "FG", "rotation": rot})
        t.set_placement(p, align=getattr(TA, align))
        return t

    def poly(self, pts, lay, close=True, **kw):
        return self.m.add_lwpolyline(pts, close=close, dxfattribs={"layer": lay, **kw})

    def rect(self, x0, y0, x1, y1, lay, **kw):
        return self.poly([self.P(x0, y0), self.P(x1, y0), self.P(x1, y1), self.P(x0, y1)], lay, **kw)

    # ------------------------------------------------------------------ content
    def _background(self):
        from .cad import local_segments
        lines = local_segments(self.p)
        if lines:
            self.doc.layers.add("FG_BACKGROUND", color=253, lineweight=9)
        for q in lines:
            pts = [self.P(float(a), float(b)) for a, b in q]
            if len(pts) > 1:
                self.poly(pts, "FG_BACKGROUND", close=False)

    def _zones(self):
        names, sizes = {}, {}
        for z in self.p.zones:                             # zones of one hazard: each its own size, or the overall size of many
            sizes.setdefault(z.hazards, set()).add(tuple(round(v, 2) for v in (z.x0, z.y0, z.x1, z.y1)))
        for h, boxes in sizes.items():
            lay = "FG_DIM" if h == "all" else f"FG_DIM_{h.upper()}"
            if len(boxes) > 4:
                boxes = {(min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))}
            done = []
            for b in sorted(boxes, key=lambda b: (b[2] - b[0]) * (b[3] - b[1])):
                n = sum(1 for q in done if q[0] < b[2] and b[0] < q[2] and q[1] < b[3] and b[1] < q[3])     # only zones over each other step out
                self._dim((b[0], b[1]), (b[2], b[1]), -(10 + 7 * n), lay)
                self._dim((b[2], b[1]), (b[2], b[3]), -(10 + 7 * n), lay)
                done.append(b)
        for z in self.p.zones:
            lay = "FG_ZONE" if z.hazards == "all" else f"FG_ZONE_{z.hazards.upper()}"
            self.rect(z.x0, z.y0, z.x1, z.y1, lay, linetype="DASHED")
            key = (round(z.x0, 1), round(z.y1, 1))
            n = names[key] = names.get(key, -1) + 1        # zones of several hazards over one plot: names below each other
            c = self.P(z.x0, z.y1)
            r = self.tf.angle_to_drawing(0)
            a = math.radians(r)
            off = lambda u, v: (c[0] + (u * math.cos(a) - v * math.sin(a)) * self.mm, c[1] + (u * math.sin(a) + v * math.cos(a)) * self.mm)  # noqa: E731
            name = f"{z.name}   EL. {z.floor_z:+.2f} / {z.ceiling_z:+.2f} m"
            self.txt(name, off(2, 7 + 4 * n), h=2.5, lay=lay, rot=r)
            for i in range(int(len(name) * 2.1 / 4) + 1):   # tags stay clear of it
                self.lab.block(*off(3 + 4 * i, 8 + 4 * n), 2)
        for q in self.p.null_zones:
            self.rect(q.x0, q.y0, q.x1, q.y1, "FG_NULL_ZONE", linetype="DASHDOT")
            c, e = self.P(q.x0, q.y0), self.P(q.x1, q.y1)
            self.m.add_line(c, e, dxfattribs={"layer": "FG_NULL_ZONE", "linetype": "DASHDOT"})
            self.txt(f"NULL-ZONE {q.name}", ((c[0] + e[0]) / 2, (c[1] + e[1]) / 2), h=1.8, lay="FG_NULL_ZONE", align="MIDDLE_CENTER")

    def _dim(self, a, b, off_mm, lay="FG_DIM"):
        L = math.dist(a, b)
        if L * self.k / self.mm < 12:
            return
        s = {"dimtxt": 2.2 * self.mm, "dimasz": 2.0 * self.mm, "dimexo": 1.5 * self.mm, "dimexe": 1.5 * self.mm, "dimgap": .8 * self.mm,
             "dimtxsty": "FG", "dimclrd": 8, "dimclre": 8, "dimclrt": 7, "dimtad": 1, "dimscale": 1.0, "dimblk": ""}
        self.m.add_aligned_dim(p1=self.P(*a), p2=self.P(*b), distance=off_mm * self.mm, text=f"{L:.2f} m", override=s, dxfattribs={"layer": lay}).render()
        p, q = self.P(*a), self.P(*b)                       # tags stay clear of the dimension text
        ux, uy = (q[0] - p[0]) / (L * self.k), (q[1] - p[1]) / (L * self.k)
        self.lab.block((p[0] + q[0]) / 2 - uy * off_mm * self.mm, (p[1] + q[1]) / 2 + ux * off_mm * self.mm, 7)

    def _equipment(self):
        from .occlusion import outline_rings
        for e in self.p.equipment:
            self.rect(e.x, e.y, e.x + e.length, e.y + e.width, "FG_EQUIPMENT")
            c = self.P(e.x + e.length / 2, e.y + e.width / 2)
            if max(e.length, e.width) * self.k < 60 * self.mm:   # tags do not cover the outline of small equipment
                q = [self.P(a, b) for a in (e.x, e.x + e.length) for b in (e.y, e.y + e.width)]
                self.lab.boxes.append((min(v[0] for v in q), min(v[1] for v in q), max(v[0] for v in q), max(v[1] for v in q)))
            if len(e.tag) * 1.7 * self.mm < e.length * self.k:
                self.txt(e.tag, c, h=1.8, lay="FG_EQUIPMENT", align="MIDDLE_CENTER")
                self.lab.block(*c, 2.5)
            else:
                self.lab.add(*c, e.tag, "FG_EQUIPMENT", 1.6)
        for o in self.p.obstacles:
            rings = outline_rings(o)
            for r in rings or ():
                self.poly([self.P(float(a), float(b)) for a, b, *_ in r], "FG_EQUIPMENT")
            if not rings:
                self.rect(o.x, o.y, o.x + o.length, o.y + o.width, "FG_EQUIPMENT")

    def leaks(self):
        for s in self.p.leak_sources:
            if s.confirmed:
                c = self.P(s.x, s.y)
                self.m.add_circle(c, 1.2 * self.mm, dxfattribs={"layer": "FG_LEAK_SOURCES"})
                self.lab.block(*c, 1.5)
                self.lab.add(*c, s.tag, "FG_LEAK_SOURCES", 1.6)

    def detectors(self):
        u, spots = self.mm, {}
        short = len(self.p.detectors) > 100               # the rest is in the schedule
        for d in self.p.detectors:
            self.n[d.kind] += 1
            c = self.P(d.x, d.y)
            lay = {"flame": "FG_FLAME_DETECTOR", "opgd": "FG_GAS_OPEN_PATH", "toxic": "FG_TOXIC"}.get(d.kind, "FG_GAS_POINT")
            if d.kind == "flame":
                self._flame(d, c, lay)
            elif d.kind == "opgd":
                e = self.P(d.x2, d.y2)
                self.m.add_line(c, e, dxfattribs={"layer": lay, "linetype": "DASHED"})
                a = math.atan2(e[1] - c[1], e[0] - c[0])
                for pt, t in ((c, "Tx"), (e, "Rx")):
                    cs, sn, hw, hh = math.cos(a), math.sin(a), 2.4 * u, 1.5 * u
                    self.poly([(pt[0] + dx * cs - dy * sn, pt[1] + dx * sn + dy * cs) for dx, dy in ((-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh))], lay)
                    turn = math.degrees(a) % 180
                    self.txt(t, pt, h=1.4, lay=lay, align="MIDDLE_CENTER", rot=turn - 180 if turn > 90.01 else turn)
                    self.lab.block(*pt, 2.4)
                L = math.dist(c, e)
                for i in range(1, int(L / (6 * u))):
                    self.lab.block(c[0] + (e[0] - c[0]) * i * 6 * u / L, c[1] + (e[1] - c[1]) * i * 6 * u / L, .8)
            else:
                self.m.add_circle(c, 2.0 * u, dxfattribs={"layer": lay})
                self.txt(R.DETECTOR_SYMBOL.get(d.kind, ""), c, h=1.2, lay=lay, align="MIDDLE_CENTER")
            self.lab.block(*c, 2.2)
            spots.setdefault((HAZ_OF[d.kind], round(c[0] / u / 3), round(c[1] / u / 3)), []).append((d, c))
        for (hz, *_), ds in spots.items():
            rows = []
            for d, _c in ds:                               # detectors above each other share one label
                more = (f" PATH {math.dist((d.x, d.y, d.z), (d.x2, d.y2, d.z2)):.1f} m" if d.kind == "opgd" else
                        f" AZ {d.pan_deg % 360:.0f} TILT {d.tilt_deg:.0f}" if d.kind == "flame" else "")
                rows.append(d.tag if short else f"{d.tag} EL {d.z:+.2f}{more}")
            self.lab.add(*ds[0][1], "\n".join(rows), f"FG_TEXT_{hz}", 1.8)

    def _flame(self, d, c, lay):
        u, az = self.mm, self.tf.angle_to_drawing(d.pan_deg)
        at = lambda r, deg: (c[0] + r * math.cos(math.radians(deg)), c[1] + r * math.sin(math.radians(deg)))  # noqa: E731
        self.m.add_circle(c, 1.8 * u, dxfattribs={"layer": lay})
        tip = at(6 * u, az)
        self.m.add_line(c, tip, dxfattribs={"layer": lay})
        self.poly([tip, *((tip[0] + 2 * u * math.cos(math.radians(az + s)), tip[1] + 2 * u * math.sin(math.radians(az + s))) for s in (160, 200))], lay)
        r, h = 13 * u, d.hfov / 2                          # the symbol shows the aim; the real range is on its own layer
        for s in (-h, h):
            self.m.add_line(c, at(r, az + s), dxfattribs={"layer": "FG_FLAME_FOV"})
        self.m.add_arc(c, r, az - h, az + h, dxfattribs={"layer": "FG_FLAME_FOV"})
        full = detector_range_m(self.p, d) * math.cos(math.radians(d.tilt_deg)) * self.k
        n = 16
        edge = [at(full * (1 - (1 - d.edge_factor) * abs(i - n / 2) / (n / 2)), az - h + 2 * h * i / n) for i in range(n + 1)]
        self.poly([c, *edge], "FG_FLAME_RANGE", linetype="DASHED")

    def write_labels(self):
        for q in self.lab.solve():
            rows, h = q["text"].split("\n"), q["size"]
            if q["leader"]:
                self.m.add_line(*q["leader"], dxfattribs={"layer": q["kind"], "lineweight": 9})
            for i, s in enumerate(rows):
                self.txt(s, (q["box"][0], q["box"][3] - (i + 1) * h * 1.35 * self.mm + .3 * h * self.mm), h=h, lay=q["kind"])

    def base_point(self):
        c, u = self.P(0, 0), self.mm
        self.m.add_circle(c, 2 * u, dxfattribs={"layer": "FG_BASE_POINT"})
        for a, b in (((-4, 0), (4, 0)), ((0, -4), (0, 4))):
            self.m.add_line((c[0] + a[0] * u, c[1] + a[1] * u), (c[0] + b[0] * u, c[1] + b[1] * u), dxfattribs={"layer": "FG_BASE_POINT"})
        self.txt("BASE POINT = STUDY ORIGIN (0, 0)", (c[0] + 3 * u, c[1] - 4.5 * u), h=1.6, lay="FG_BASE_POINT")

    def save(self, path):
        for lay in self.doc.layouts:                       # dash length on paper, whatever LTSCALE the target drawing has
            for e in lay:
                if e.dxf.hasattr("linetype") and e.dxf.linetype not in ("CONTINUOUS", "BYLAYER"):
                    e.dxf.ltscale = 3.5 * (self.mm if lay.name == "Model" else 1.0)
        self.doc.header["$PSLTSCALE"] = 0
        for n in self.doc.layout_names():                   # and the same dash in every viewport
            lay = self.doc.layouts.get(n)
            if n != "Model":
                lay.dxf.layout_flags = lay.dxf.get("layout_flags", 1) & ~1
        self.doc.saveas(path)
        au = ezdxf.readfile(path).audit()
        if au.errors or au.fixes:
            raise RuntimeError(f"DXF audit not clean: {len(au.errors)} errors, {len(au.fixes)} fixes")


HEAD = ["TAG", "TYPE", "MODEL", "ZONE", "X (m)", "Y (m)", "EL. (m)", "AZ. E / N", "TILT", "RECEIVER X, Y, EL.", "LOW / HIGH", "DUTY", "STATUS"]
WIDE = [24, 36, 74, 62, 20, 20, 20, 26, 14, 56, 36, 62, 40]


def schedule(project) -> list[list[str]]:
    from .report_content import aim, duty, set_points
    out = []
    for d in project.detectors:
        z = project.zone(d.zone_id)
        fl, op = d.kind == "flame", d.kind == "opgd"
        out.append([d.tag, R.DETECTOR_KINDS.get(d.kind, d.kind), d.model, z.name if z else "-", f"{d.x:.2f}", f"{d.y:.2f}", f"{d.z:+.2f}",
                    aim(d) if fl else "-", f"{d.tilt_deg:.0f}" if fl else "-", f"{d.x2:.2f}, {d.y2:.2f}, {d.z2:+.2f}" if op else "-",
                    set_points(project, d), duty(project, d), "Existing" if d.existing else "New"])
    return out


def _table(pl, space, x, y, head, rows, wide, mm, row=6.0, h=2.2, lay="FG_TEXT") -> float:
    """A ruled table with its top left corner at (x, y); returns the y under it."""
    W, H = sum(wide) * mm, (len(rows) + 1) * row * mm
    for i in range(len(rows) + 2):
        space.add_line((x, y - i * row * mm), (x + W, y - i * row * mm), dxfattribs={"layer": lay})
    xx = x
    for j, w in enumerate(wide):
        space.add_line((xx, y), (xx, y - H), dxfattribs={"layer": lay})
        for i, r in enumerate([head, *rows]):
            s = str(r[j])
            fit = max(int((w - 2) / (h * .8)), 3)
            pl.txt(s if len(s) <= fit else s[:fit - 1] + ".", (xx + 1.2 * mm, y - (i + 1) * row * mm + (row - h) / 2 * mm), h=h, lay=lay, space=space, mm=mm)
        xx += w * mm
    space.add_line((xx, y), (xx, y - H), dxfattribs={"layer": lay})
    return y - H


def export_detectors(project, path: str, include_leaks: bool = True, title: str | None = None) -> dict:
    """Only what the study adds, in model space, to paste into the original drawing."""
    pl = _Plan(project)
    if include_leaks:
        pl.leaks()
    pl.detectors()
    pl.write_labels()
    pl.base_point()
    x, y = pl.box[2] + 30 * pl.mm, pl.box[3]
    pl.txt(title or "F&G DETECTOR SCHEDULE", (x, y + 3 * pl.mm), h=3.5)
    _table(pl, pl.m, x, y, HEAD, schedule(project), WIDE, pl.mm)
    pl.save(path)
    return {"counts": pl.n, "units": pl.units, "audit_errors": 0, "scale": pl.scale}


# ============================================================================ sheets
NOTES = ["Dimensions and coordinates are in metres; X, Y from the base point of the study, elevations from its zero level.",
         "Azimuth: E = counter-clockwise from East (Detect3D before 2.60, AutoCAD); N = clockwise from North (Detect3D 2.60 and later).",
         "Flame detector sectors show the aim only. The effective range for the design fire is on layer FG_FLAME_RANGE (off).",
         "Final positions are confirmed on site: access for testing, vibration, free field of view and free beams.",
         "Read with the F&G mapping study report."]


def _once(*parts) -> str:
    """The names of the project without the ones another name already holds."""
    out = []
    for q in parts:
        if q and not any(q.lower() in o.lower() for o in out):
            out.append(q)
    return " - ".join(out)


def _wrap(s, n):
    out, line = [], ""
    for w in s.split():
        if len(line) + len(w) + 1 > n and line:
            out.append(line)
            line = w
        else:
            line = f"{line} {w}".strip()
    return out + [line] if line else out


def _strip(pl, lay, no, total, title, hazard, results, status):
    """Frame, legend, results, notes and title block of one sheet (paper space, mm)."""
    p, S = pl.p, "FG_SHEET"
    W, H, x0 = A1[0], A1[1], A1[0] - MARGIN - STRIP
    box = lambda a, b, c, d: lay.add_lwpolyline([(a, b), (c, b), (c, d), (a, d)], close=True, dxfattribs={"layer": S})  # noqa: E731
    line = lambda a, b: lay.add_line(a, b, dxfattribs={"layer": S, "lineweight": 18})  # noqa: E731
    t = lambda s, x, y, h=2.5, al="LEFT", ly=S: pl.txt(s, (x, y), h=h, lay=ly, align=al, space=lay, mm=1.0)  # noqa: E731
    box(MARGIN, MARGIN, W - MARGIN, H - MARGIN)
    line((x0, MARGIN), (x0, H - MARGIN))
    x, y = x0 + 6, H - MARGIN - 10
    if hazard:
        t("LEGEND", x, y, 3.5)
        y -= 9
        L = {"fire": [("FG_FLAME_DETECTOR", "flame", "Flame detector, aim and field of view")],
             "gas": [("FG_GAS_POINT", "point_gas", "Point gas detector"), ("FG_GAS_OPEN_PATH", "opgd", "Open-path gas detector, Tx / Rx")],
             "toxic": [("FG_TOXIC", "toxic", "Toxic gas detector")]}[hazard]
        for ly, kind, name in L:
            if not any(d.kind == kind for d in p.detectors):
                continue
            c = (x + 8, y)
            if kind == "opgd":
                lay.add_line((x, y), (x + 16, y), dxfattribs={"layer": ly, "linetype": "DASHED"})
                for q in (x, x + 16):
                    lay.add_lwpolyline([(q - 2, y - 1.3), (q + 2, y - 1.3), (q + 2, y + 1.3), (q - 2, y + 1.3)], close=True, dxfattribs={"layer": ly})
            else:
                lay.add_circle(c, 2, dxfattribs={"layer": ly})
                if kind == "flame":
                    lay.add_line(c, (c[0] + 6, y), dxfattribs={"layer": ly})
                else:
                    t(R.DETECTOR_SYMBOL.get(kind, ""), *c, 1.2, "MIDDLE_CENTER", ly)
            t(name, x + 24, y - 1.2)
            y -= 8
        for ly, lt, name in ((f"FG_ZONE_{hazard.upper()}", "DASHED", "Mapping zone"), ("FG_NULL_ZONE", "DASHDOT", "Null-zone (no release possible)"),
                             ("FG_EQUIPMENT", "CONTINUOUS", "Equipment / obstruction")):
            if ly == "FG_NULL_ZONE" and not p.null_zones:
                continue
            lay.add_lwpolyline([(x, y - 2), (x + 16, y - 2), (x + 16, y + 2), (x, y + 2)], close=True, dxfattribs={"layer": ly, "linetype": lt})
            t(name, x + 24, y - 1.2)
            y -= 8
        if any(s.confirmed for s in p.leak_sources):
            lay.add_circle((x + 8, y), 1.2, dxfattribs={"layer": "FG_LEAK_SOURCES"})
            t("Leak source", x + 24, y - 1.2)
            y -= 8
        rows = [[z, g, f"{tg:.0%}", "-" if v is None else f"{v:.1%}", res] for z, hz, g, tg, _s, v, _m, res in results if hz == hazard]
        if rows:
            src = {s for _z, hz, _g, _t, s, *_ in results if hz == hazard}
            t(f"COVERAGE {p.philosophy.target_voting()}", x, y - 6, 3.5)
            y = _table(pl, lay, x, y - 9, ["ZONE", "GRADE", "TARGET", "RESULT", "STATUS"], rows, [74, 20, 24, 24, 34], 1.0, lay=S)
            t("Source: " + ", ".join(sorted(src)), x, y - 4.5, 2)
            y -= 10
        # north arrow of the study frame
        a, c = math.radians(pl.tf.angle_to_drawing(90)), (W - MARGIN - 24, H - MARGIN - 26)
        q = lambda r, o: (c[0] + r * math.cos(a + o), c[1] + r * math.sin(a + o))  # noqa: E731
        lay.add_circle(c, 9, dxfattribs={"layer": S})
        lay.add_lwpolyline([q(9, 0), q(9, math.radians(140)), q(2.5, math.pi), q(9, math.radians(-140))], close=True, dxfattribs={"layer": S})
        t("N", *q(13, 0), 4, "MIDDLE_CENTER")
    t("NOTES", x, y - 6, 3.5)
    y -= 12
    for i, s in enumerate(NOTES, 1):
        for j, ln in enumerate(_wrap(s, 82)):
            t(f"{i}. {ln}" if j == 0 else f"    {ln}", x, y, 2.1)
            y -= 3.8
    # title block from the bottom up
    i, b, X1 = p.info, MARGIN, W - MARGIN
    cells = [[("DOCUMENT NO.", i.doc_no or "-", .5), ("SHEET", f"{no} / {total}", .25), ("REV.", i.revision or "-", .25)],
             [("SCALE", f"1:{pl.scale} (A1)" if hazard else "-", .34), ("DATE", _dt.date.today().isoformat(), .33), ("UNITS", "m", .33)],
             [("PREPARED", i.prepared_by or "-", .34), ("CHECKED", i.checked_by or "-", .33), ("APPROVED", i.approved_by or "-", .33)]]
    for r in cells:
        xx = x0
        for name, val, share in r:
            w = STRIP * share
            line((xx, b), (xx, b + 13))
            t(name, xx + 1.5, b + 9.8, 1.7)
            t(str(val)[:int((w - 3) / 2.2)], xx + 1.5, b + 3, 2.8)
            xx += w
        b += 13
        line((x0, b), (X1, b))
    for name, val, h in (("DRAWING TITLE", title, 4.0), ("PROJECT", _once(i.name, i.facility, i.unit), 3.0), ("CLIENT", i.client or "-", 3.0)):
        rows = _wrap(str(val), int((STRIP - 6) / (h * .85))) or ["-"]
        hh = 6 + len(rows[:3]) * h * 1.7
        t(name, x0 + 1.5, b + hh - 3.2, 1.7)
        for j, ln in enumerate(rows[:3]):
            t(ln, x0 + 3, b + hh - 4.5 - (j + 1) * h * 1.6, h)
        b += hh
        line((x0, b), (X1, b))
    t(status, (x0 + X1) / 2, b + 6, 5, "MIDDLE_CENTER")
    line((x0, b + 12), (X1, b + 12))


def export_sheets(project, path: str, status: str | None = None, results: list | None = None) -> dict:
    """The layout drawing with A1 sheets: one for every hazard that has a zone or a detector, then the schedule."""
    from .report_content import open_points, summary_rows
    results = summary_rows(project) if results is None else results
    status = status or ("PRELIMINARY" if open_points(project, results) else "FOR APPROVAL")
    pl = _Plan(project, background=True)
    pl.leaks()
    pl.detectors()
    pl.write_labels()
    pl.base_point()
    hz = [h for h in ("fire", "gas", "toxic") if any(d.kind in KINDS[h] for d in project.detectors) or any(r[1] == h for r in results)] or ["fire"]
    rows, per = schedule(project), int((A1[1] - 2 * MARGIN - 24) / 6) - 1
    pages = [rows[i:i + per] for i in range(0, len(rows), per)]
    total, no = len(hz) + len(pages), 0
    cx, cy = (pl.box[0] + pl.box[2]) / 2, (pl.box[1] + pl.box[3]) / 2

    def sheet(name):
        nonlocal no
        no += 1
        if no == 1:
            pl.doc.layouts.rename("Layout1", name)
            lay = pl.doc.layouts.get(name)
        else:
            lay = pl.doc.layouts.new(name)
        lay.page_setup(size=A1, margins=(0, 0, 0, 0), units="mm")
        return lay
    for h in hz:
        nm = {"fire": "FLAME", "gas": "GAS", "toxic": "TOXIC"}[h]
        lay = sheet(f"{no + 1:02d} {nm}")
        vp = lay.add_viewport(center=(MARGIN + 2 + VIEW[0] / 2, A1[1] / 2), size=(VIEW[0] - 2, VIEW[1] - 4), view_center_point=(cx, cy),
                              view_height=(VIEW[1] - 4) * pl.mm, status=2)
        vp.dxf.layer = "FG_VIEWPORT"
        vp.frozen_layers = [ly for o in OF_HAZARD if o != h for ly in OF_HAZARD[o]]
        _strip(pl, lay, no, total, f"{HAZARD_EN[h].upper()} DETECTOR LAYOUT" if h != "fire" else "FLAME DETECTOR LAYOUT", h, results, status)
    for i, r in enumerate(pages):
        lay = sheet(f"{no + 1:02d} SCHEDULE" + (f" {i + 1}" if len(pages) > 1 else ""))
        pl.txt("F&G DETECTOR SCHEDULE", (MARGIN + 6, A1[1] - MARGIN - 10), h=5, space=lay, mm=1.0, lay="FG_SHEET")
        f = (VIEW[0] - 12) / sum(WIDE)
        _table(pl, lay, MARGIN + 6, A1[1] - MARGIN - 15, HEAD, r, [w * f for w in WIDE], 1.0, h=2.3, lay="FG_SHEET")
        _strip(pl, lay, no, total, "F&G DETECTOR SCHEDULE", None, results, status)
    pl.save(path)
    return {"counts": pl.n, "units": pl.units, "audit_errors": 0, "scale": pl.scale, "sheets": total}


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
