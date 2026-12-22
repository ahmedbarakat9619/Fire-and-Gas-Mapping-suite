"""Deterministic DXF stress fixtures for the drawing engine, with the answers written down beside them.

    python tests/generate_stress_dxfs.py --out tmp_stress_dxfs [--seed 42] [--include-dense]

Writes the numbered DXF files and ``expected_manifest.json``. Everything is synthetic. The expected numbers come from the
small vector maths in this file (``Affine``, ``ocs``, ``arc_mid``), never from ``fgsuite`` or from ezdxf's own transforms,
so a mistake of the engine cannot hide in the expectation. The same seed gives the same bytes.

Manifest: ``{"schema", "seed", "fixtures": [entry, ...]}``. Coordinates called *world* are drawing units as AutoCAD shows
them; names that end in ``_m`` and the clearance rays are metres (the drawings with rays are drawn in metres). Every entry has
the keys of ``KEYS``; what only one drawing needs is added under its own name.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
from collections import Counter
from pathlib import Path

import ezdxf

KEYS = ("filename", "dxf_version", "insunits", "origin_offset", "entity_counts_by_type", "expected_world_bboxes",
        "known_gaps_m", "expected_clearance_rays", "pasteorig_checkpoints")
UTM = (500000.0, 3200000.0)
FT = 0.3048


# ============================================================================ independent maths
class Affine:
    """p -> M p + t in 3D: what a block reference does to the points of its block."""

    def __init__(self, m=((1, 0, 0), (0, 1, 0), (0, 0, 1)), t=(0, 0, 0)):
        self.m, self.t = m, t

    def __call__(self, p):
        p = (*p, 0.0)[:3]
        return tuple(sum(self.m[i][j] * p[j] for j in range(3)) + self.t[i] for i in range(3))

    def __matmul__(self, o):
        """self after o"""
        return Affine([[sum(self.m[i][k] * o.m[k][j] for k in range(3)) for j in range(3)] for i in range(3)], self(o.t))


def ocs(n):
    """AutoCAD's arbitrary axis algorithm: the columns are the X, Y and Z axis of the object system of normal n."""
    cross = lambda a, b: (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])  # noqa: E731
    unit = lambda a: tuple(v / math.sqrt(sum(q * q for q in a)) for v in a)  # noqa: E731
    n = unit(n)
    x = unit(cross((0, 1, 0) if abs(n[0]) < 1 / 64 and abs(n[1]) < 1 / 64 else (0, 0, 1), n))
    y = unit(cross(n, x))
    return Affine([[x[i], y[i], n[i]] for i in range(3)])


def placed(at, rot=0.0, sx=1.0, sy=1.0, normal=(0, 0, 1)):
    """The transformation of an INSERT (base point 0, 0; ``at`` in the object system of ``normal``)."""
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    return ocs(normal) @ Affine([[c * sx, -s * sy, 0], [s * sx, c * sy, 0], [0, 0, 1]], (*at, 0.0)[:3])


def arc_mid(p, q, b):
    """Middle of the arc a bulge b draws from p to q: b > 0 runs counter-clockwise, so it lies right of the chord."""
    return ((p[0] + q[0]) / 2 + b * (q[1] - p[1]) / 2, (p[1] + q[1]) / 2 - b * (q[0] - p[0]) / 2)


def ring(cx, cy, r, a0=0.0, a1=360.0, n=720):
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)), cy + r * math.sin(math.radians(a0 + (a1 - a0) * i / n)))
            for i in range(n + 1)]


def bbox(pts):
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return [min(xs), min(ys), max(xs), max(ys)]


def rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


# ============================================================================ writing
class Sheet:
    """One drawing and its line of the manifest."""

    def __init__(self, version="R2018", insunits=6, insbase=None):
        self.doc = ezdxf.new(version)
        self.r12 = version == "R12"
        if not self.r12:
            self.doc.header["$INSUNITS"] = insunits
        if insbase:
            self.doc.header["$INSBASE"] = (*insbase, 0.0)
        self.m = self.doc.modelspace()
        self.insunits = insunits
        self.boxes, self.gaps, self.rays, self.back, self.more = {}, [], [], [], {}
        self.origin = [0.0, 0.0]
        if not self.r12:
            self.doc.styles.add("ARABIC", font="arial.ttf")

    def layer(self, name, aci=7, rgb=None):
        lay = self.doc.layers.add(name, color=aci)
        if rgb is not None:
            lay.rgb = rgb
        return name

    def line(self, a, b, lay):
        return self.m.add_line(a, b, dxfattribs={"layer": lay})

    def poly(self, pts, lay, close=True, **kw):
        """A polyline; points may carry a bulge as third value."""
        q = [(p[0], p[1], p[2] if len(p) > 2 else 0.0) for p in pts]
        at = {"layer": lay, **kw}
        if self.r12:
            return self.m.add_polyline2d(q, format="xyb", close=close, dxfattribs=at)
        return self.m.add_lwpolyline(q, format="xyb", close=close, dxfattribs=at)

    def circle(self, c, r, lay):
        return self.m.add_circle(c, r, dxfattribs={"layer": lay})

    def text(self, s, at, h, lay, rot=0.0):
        a = {"layer": lay, "rotation": rot, "insert": at, "height": h}
        if not self.r12:
            a["style"] = "ARABIC"
        return self.m.add_text(s, dxfattribs=a)

    def ray(self, name, p, q, hit, **by_policy):
        """A straight view p -> q (metres, drawing axes). ``hit``: something of the model stands in it with the standard export
        options; ``by_policy`` overrides it for simplified / solid / exclude (what to do with open items)."""
        self.rays.append({"name": name, "p": p, "q": q, "hit": hit,
                          "by_policy": {k: by_policy.get(k, hit) for k in ("simplified", "solid", "exclude")}})

    def checkpoints(self, pts, units_m=1.0):
        """Study points (metres from the local origin) and where they must come back in the drawing."""
        self.back = [{"tag": f"CP-{i + 1}", "local_m": list(p), "world": [self.origin[0] + p[0] / units_m, self.origin[1] + p[1] / units_m]}
                     for i, p in enumerate(pts)]

    def save(self, out: Path, name: str) -> dict:
        path = out / name
        path.parent.mkdir(parents=True, exist_ok=True)
        self.doc.saveas(path)
        e = {"filename": name, "dxf_version": self.doc.dxfversion, "insunits": self.insunits, "origin_offset": self.origin,
             "entity_counts_by_type": dict(sorted(Counter(x.dxftype() for x in self.m).items())),
             "expected_world_bboxes": self.boxes, "known_gaps_m": self.gaps, "expected_clearance_rays": self.rays,
             "pasteorig_checkpoints": self.back}
        assert tuple(e) == KEYS
        return {**e, **self.more}


# ============================================================================ the drawings
def utm_high_coords(out, rng):
    """01: a plant around E 500 000 / N 3 200 000. The local origin is the 10 m grid point at the lower left corner."""
    s = Sheet()
    X, Y = UTM
    for n, c in (("REF_MARKERS", 1), ("WALLS", 7), ("TANKS", 5), ("NOTES", 3)):
        s.layer(n, c)
    s.origin = [X - 50, Y - 40]
    W = rect(X - 42.75, Y - 31.6, X + 41.25, Y + 28.4)
    s.poly(W, "WALLS")
    s.poly(rect(X - 42.5, Y - 31.35, X + 41.0, Y + 28.15), "WALLS")
    s.boxes["outer_wall"] = bbox(W)
    s.circle((X + 12.5, Y + 6.25), 5.5, "TANKS")
    s.boxes["tank"] = [X + 7, Y + .75, X + 18, Y + 11.75]
    room = rect(X - 30, Y - 20, X - 18, Y - 12)
    for a, b in zip(room, room[1:] + room[:1]):
        s.line(a, b, "WALLS")
    s.boxes["control_room"] = bbox(room)
    marks = []
    for i, (dx, dy) in enumerate(((0, 0), (12.3456, -7.6543), (-42.75, 28.4), (33.3333, 20.0001), (-0.0005, 0.0005))):
        p = (X + dx, Y + dy)
        s.m.add_point(p, dxfattribs={"layer": "REF_MARKERS"})
        s.line((p[0] - 1, p[1]), (p[0] + 1, p[1]), "REF_MARKERS"), s.line((p[0], p[1] - 1), (p[0], p[1] + 1), "REF_MARKERS")
        s.text(f"RM-{i + 1}", (p[0] + .3, p[1] + .3), .5, "NOTES")
        marks.append({"tag": f"RM-{i + 1}", "world": list(p), "local_m": [p[0] - s.origin[0], p[1] - s.origin[1]]})
    s.more["reference_markers"] = marks
    s.checkpoints([(0, 0), (12.3456, 7.6543), (62.5, 46.25), (91.2499, .0001), (50.00049, 39.99951)])
    return [s.save(out, "01_utm_high_coords.dxf")]


def unitless_and_mixed(out, rng):
    """02: the same 10 x 6 m room in five units, with a base point that must not move anything."""
    r = []
    for name, code, k in (("unitless", 0, .001), ("mm", 4, .001), ("cm", 5, .01), ("inches", 1, .0254), ("feet", 2, FT)):
        s = Sheet(insunits=code, insbase=(123.4 / k * .001, -56.7 / k * .001))
        s.layer("WALLS"), s.layer("COLUMNS", 3), s.layer("NOTES", 2)
        q = lambda *p: tuple(v / k for v in p)  # noqa: E731
        s.poly([q(*p) for p in rect(0, 0, 10, 6)], "WALLS")
        s.poly([q(*p) for p in rect(4.8, 2.8, 5.2, 3.2)], "COLUMNS")
        s.text("ROOM 10 x 6 m", q(1, 1), .25 / k, "NOTES")
        s.boxes["room"] = [0, 0, *q(10, 6)]
        s.more = {"metres_per_unit": k, "footprint_m": [10.0, 6.0], "footprint_ft": [10 / FT, 6 / FT], "footprint_units": list(q(10, 6)),
                  "units_warning": code == 0}
        s.checkpoints([(0, 0), (9.8765, 5.4321)], k)
        r.append(s.save(out, f"02_unitless_and_mixed/{name}.dxf"))
    return r


def nested_mirrored_blocks(out, rng):
    """03: LEAF in MID (37 deg, sx 2, sy 0.5) in TOP (135 deg, mirrored) in the plan, with ordinary and tilted normals."""
    s = Sheet()
    for n, c in (("B_LINE", 1), ("B_ARC", 2), ("B_CIRCLE", 3), ("B_RECT", 4), ("B_POLY", 5), ("INSERTS", 7)):
        s.layer(n, c)
    leaf, mid, top = (s.doc.blocks.new(n) for n in ("LEAF", "MID", "TOP"))
    leaf.add_line((0, 0), (3, 1), dxfattribs={"layer": "B_LINE"})
    leaf.add_arc((1, 2), .8, 20, 200, dxfattribs={"layer": "B_ARC"})
    leaf.add_circle((4, 1), .6, dxfattribs={"layer": "B_CIRCLE"})
    leaf.add_lwpolyline(rect(0, 0, 2, 1), close=True, dxfattribs={"layer": "B_RECT"})
    leaf.add_lwpolyline([(3, 3, 0), (5, 3, .5), (5, 4, 0), (3, 4.5, 0)], format="xyb", dxfattribs={"layer": "B_POLY"})
    in_mid = ((1, .5), 37, 2.0, .5)
    in_top = ((-2, 1), 135, -1.0, 1.0)
    mid.add_blockref("LEAF", in_mid[0], dxfattribs={"rotation": in_mid[1], "xscale": in_mid[2], "yscale": in_mid[3]})
    mid.add_lwpolyline(rect(0, 0, 1, 1), close=True)                        # layer 0: takes the layer of the reference
    top.add_blockref("MID", in_top[0], dxfattribs={"rotation": in_top[1], "xscale": in_top[2], "yscale": in_top[3]})
    pts = {"B_LINE": [(0, 0), (3, 1)], "B_RECT": rect(0, 0, 2, 1), "B_ARC": ring(1, 2, .8, 20, 200, 90), "B_CIRCLE": ring(4, 1, .6, n=180),
           "B_POLY": [(3, 3), (5, 3), (*arc_mid((5, 3), (5, 4), .5),), (5, 4), (3, 4.5)]}
    refs = []
    tilted = (0, math.sin(math.radians(30)), math.cos(math.radians(30)))
    for name, at, rot, sx, sy, n in (("plain", (20, 0), 0, 1, 1, (0, 0, 1)), ("rotated_37", (40, 0), 37, 1, 1, (0, 0, 1)),
                                     ("mirrored", (60, 0), 0, -1, 1, (0, 0, 1)), ("scaled_mirrored_135", (0, 25), 135, -2, .5, (0, 0, 1)),
                                     ("flipped_normal", (-30, 25), 0, 1, 1, (0, 0, -1)), ("upright_y_normal", (-60, 0, -25), 0, 1, 1, (0, 1, 0)),
                                     ("tilted_30", (-80, 25), 37, 1, 1, tilted)):
        e = s.m.add_blockref("TOP", at, dxfattribs={"layer": "INSERTS", "rotation": rot, "xscale": sx, "yscale": sy, "extrusion": n})
        T = placed(at, rot, sx, sy, n) @ placed(*in_top) @ placed(*in_mid)
        got = {k: [T(p) for p in v] for k, v in pts.items()}
        got["INSERTS"] = [(placed(at, rot, sx, sy, n) @ placed(*in_top))(p) for p in rect(0, 0, 1, 1)]
        refs.append({"name": name, "handle": e.dxf.handle, "rotation": rot, "xscale": sx, "yscale": sy, "extrusion": list(n),
                     "corners": {k: [list(p) for p in got[k]] for k in ("B_LINE", "B_RECT", "B_POLY", "INSERTS")},
                     "curves": {k: [list(p) for p in got[k][::6]] for k in ("B_ARC", "B_CIRCLE")},
                     "bboxes": {k: bbox(got[k]) for k in ("B_LINE", "B_RECT", "B_ARC", "B_CIRCLE", "INSERTS")}})
        s.boxes[name] = bbox([p for k in ("B_LINE", "B_RECT", "B_CIRCLE", "INSERTS") for p in got[k]])
    s.more["block_references"] = refs
    return [s.save(out, "03_nested_mirrored_blocks.dxf")]


def micro_gaps_and_tjunctions(out, rng):
    """04 (mm): loops that miss closing by 0.5 / 5 / 20 / 100 mm, a grid of T-junctions, a room with columns, doubled lines."""
    s = Sheet(insunits=4)
    for n, c in (("GAPS", 1), ("BAY_WALLS", 2), ("ROOM", 7), ("COLUMNS", 3), ("DOUBLES", 6)):
        s.layer(n, c)
    for i, g in enumerate((.5, 5.0, 20.0, 100.0)):
        x = i * 8000.0
        # the ring starts right of the gap in the bottom side and stops left of it
        a, b = (x + 2500, 0.0), (x + 2500 + g, 0.0)
        s.poly([b, (x + 5000, 0), (x + 5000, 4000), (x, 4000), (x, 0), a], "GAPS", close=False)
        s.gaps.append({"name": f"loop_{g:g}mm", "gap_m": g / 1000, "a": list(a), "b": list(b), "inside": [x + 1000, 2000.0], "area_m2": 20.0})
        s.boxes[f"loop_{g:g}mm"] = [x, 0, x + 5000, 4000]
    # 3 x 2 bays of 4 x 3 m: whole outer sides, inner walls that end on them; one more wall sticks out of the grid
    y = 8000.0
    for a, b in (((0, 0), (12000, 0)), ((12000, 0), (12000, 6000)), ((12000, 6000), (0, 6000)), ((0, 6000), (0, 0)),
                 ((0, 3000), (12000, 3000)), ((4000, 0), (4000, 6000)), ((8000, 0), (8000, 6000)), ((12000, 3000), (14000, 3000))):
        s.line((a[0], a[1] + y), (b[0], b[1] + y), "BAY_WALLS")
    s.boxes["grid"] = [0, y, 12000, y + 6000]
    R = [20000.0, y, 28000.0, y + 6000]
    c = rect(*R)
    for a, b in zip(c, c[1:] + c[:1]):
        s.line(a, b, "ROOM")
    col = [[22000.0, y + 2000, 22500.0, y + 2500], [25000.0, y + 3000, 25600.0, y + 3400]]
    for q in col:
        s.poly(rect(*q), "COLUMNS")
    s.boxes["room"], s.boxes["column_1"], s.boxes["column_2"] = R, *col
    y2 = 18000.0
    d = rect(0, y2, 6000, y2 + 4000)
    for a, b in zip(d, d[1:] + d[:1]):
        s.line(a, b, "DOUBLES"), s.line(b, a, "DOUBLES")                     # the same edge once more, the other way round
    s.line((1000, y2), (5000, y2), "DOUBLES"), s.line((0, y2), (3000, y2), "DOUBLES")
    s.poly(d, "DOUBLES")
    s.boxes["doubles"] = [0, y2, 6000, y2 + 4000]
    s.more["trace"] = {
        "grid": {"inside": [2000.0, y + 1500], "line": [4000.0, y + 1500], "inner_m2": 12.0, "outer_m2": 72.0},
        "room": {"inside": [21000.0, y + 1000], "outer_m2": 48.0, "holes_m2": [.25, .24]},
        "doubles": {"inside": [3000.0, y2 + 2000], "area_m2": 24.0, "exact_copies": 4}}
    return [s.save(out, "04_micro_gaps_and_tjunctions.dxf")]


def dirty_cad_hell(out, rng):
    """05: everything a drawing collects over the years."""
    s = Sheet()
    for n, c in (("WALLS", 7), ("DOUBLES", 1), ("RAGGED", 2), ("BOWTIE", 3), ("STRAY_Z", 4), ("OFF_LAYER", 5), ("FROZEN_LAYER", 6),
                 ("LOCKED_LAYER", 8), ("BLOCKS", 7)):
        s.layer(n, c)
    s.doc.layers.get("OFF_LAYER").off()
    s.doc.layers.get("FROZEN_LAYER").freeze()
    s.doc.layers.get("LOCKED_LAYER").lock()
    s.poly(rect(0, 0, 20, 12), "WALLS")
    s.boxes["walls"] = [0, 0, 20, 12]
    s.line((25, 0), (35, 0), "DOUBLES"), s.line((25, 0), (35, 0), "DOUBLES"), s.line((35, 0), (25, 0), "DOUBLES")
    s.line((30, 0), (40, 0), "DOUBLES")                                      # lies half on the first one
    s.line((26, 3), (26, 3), "DOUBLES")
    s.poly([(27, 3), (27, 3), (27, 3)], "DOUBLES", close=False)
    s.poly([(28, 3)], "DOUBLES", close=False)
    # a 10 x 4 m outline: points exactly on the bottom side, points 2 mm off the top side
    ragged = [(0, 20)] + [(i, 20) for i in range(1, 10)] + [(10, 20), (10, 24)] + [(10 - i, 24 + (.002 if i % 2 else 0)) for i in range(1, 10)] + [(0, 24)]
    s.poly(ragged, "RAGGED")
    s.boxes["ragged"] = [0, 20, 10, 24.002]
    s.poly([(15, 20), (21, 24), (21, 20), (15, 24)], "BOWTIE")
    s.boxes["bowtie"] = [15, 20, 21, 24]
    for i, z in enumerate((0.0, 1.45, 12.8)):
        s.line((25 + 4 * i, 20, z), (28 + 4 * i, 20, z), "STRAY_Z")
        s.poly(rect(25 + 4 * i, 21, 28 + 4 * i, 23), "STRAY_Z", elevation=z)
    s.line((37, 20, 0), (37, 23, 12.8), "STRAY_Z")
    for i, n in enumerate(("OFF_LAYER", "FROZEN_LAYER", "LOCKED_LAYER")):
        s.poly(rect(2 + 6 * i, 3, 5 + 6 * i, 6), n)
        s.boxes[n] = [2 + 6 * i, 3, 5 + 6 * i, 6]
    s.doc.add_xref_def("missing/pipe_rack.dwg", "XREF_PIPE_RACK")
    s.m.add_blockref("XREF_PIPE_RACK", (50, 0), dxfattribs={"layer": "BLOCKS"})
    s.m.add_blockref("LOST_BLOCK", (52, 5), dxfattribs={"layer": "BLOCKS"})  # a reference whose block is not in the file
    s.gaps.append({"name": "wall_corner", "gap_m": .012, "a": [30, 10.0], "b": [30, 10.012], "inside": [33, 8.0], "area_m2": 24.0})
    s.poly([(30, 10.012), (30, 11), (36, 11), (36, 7), (30, 7), (30, 10.0)], "WALLS", close=False)
    s.more["dirt"] = {"exact_copies": 2, "zero_length": 3, "stray_z": [1.45, 12.8], "stray_z_items": 5, "xref": "XREF_PIPE_RACK", "lost_block": "LOST_BLOCK",
                      "hidden_layers": ["FROZEN_LAYER", "OFF_LAYER"], "locked_layers": ["LOCKED_LAYER"], "ragged_line": [5, 20], "ragged_corners": 4,
                      "bowtie_line": [21, 22]}
    return [s.save(out, "05_dirty_cad_hell.dxf")]


ARABIC = ("مواسير_غاز", "تانك_خام", "منطقة_حريق_A", "مبنى_تحكم", "مسار هروب 1")


def arabic_utf8_contrast(out, rng):
    """06: Arabic layer names and texts (UTF-8 in this version) and pure white / black lines for the three themes."""
    s = Sheet()
    for i, n in enumerate(ARABIC):
        s.layer(n, i + 1)
    s.layer("WHITE_ACI7", 7), s.layer("WHITE_RGB", 1, (255, 255, 255)), s.layer("BLACK_RGB", 1, (0, 0, 0)), s.layer("NOTES", 2)
    s.line((0, 0), (20, 0), ARABIC[0])
    s.circle((10, 8), 3, ARABIC[1])
    s.poly(rect(-2, -2, 24, 14), ARABIC[2])
    s.poly(rect(16, 4, 22, 9), ARABIC[3])
    s.poly([(22, 6), (23, 6), (23, 13)], ARABIC[4], close=False)
    texts = ["خط غاز رئيسي ٦ بوصة", "تانك خام رقم ١", "منطقة حريق A", "مبنى التحكم الرئيسي", "مسار هروب 1 ← نقطة التجمع"]
    for i, t in enumerate(texts[:3]):
        s.text(t, (0, 10 + i), .4, ARABIC[i])
    for i, t in enumerate(texts[3:]):
        s.m.add_mtext(t.replace(" ", "\\P", 1), dxfattribs={"layer": ARABIC[3 + i], "insert": (16, 10 + i), "char_height": .4, "style": "ARABIC"})
    for i, n in enumerate(("WHITE_ACI7", "WHITE_RGB", "BLACK_RGB")):
        s.poly(rect(28 + 5 * i, 0, 32 + 5 * i, 4), n)
        s.boxes[n] = [28 + 5 * i, 0, 32 + 5 * i, 4]
    s.boxes["fire_zone"] = [-2, -2, 24, 14]
    s.more.update(layers=list(ARABIC), texts=texts, layer_colors={"WHITE_ACI7": "#ffffff", "WHITE_RGB": "#ffffff", "BLACK_RGB": "#000000"})
    return [s.save(out, "06_arabic_utf8_contrast.dxf")]


def bulges_arcs_splines(out, rng):
    """07: every curve of a plan."""
    s = Sheet()
    for i, n in enumerate(("BULGE_OPEN", "BULGE_CLOSED", "FILLET", "ARC", "CIRCLE", "ELLIPSE", "SPLINE", "HATCH", "SOLID")):
        s.layer(n, i + 1)
    b = []

    def bulged(name, pts, lay, close):
        s.poly(pts, lay, close)
        n = len(pts)
        for i in range(n if close else n - 1):
            p, q = pts[i], pts[(i + 1) % n]
            if p[2]:
                b.append({"name": name, "layer": lay, "p": list(p[:2]), "q": list(q[:2]), "bulge": p[2], "mid": list(arc_mid(p, q, p[2])),
                          "sagitta": abs(p[2]) * math.dist(p[:2], q[:2]) / 2})
    f = math.tan(math.radians(90 / 4))
    bulged("semicircle_plus", [(0, 0, 1.0), (4, 0, 0)], "BULGE_OPEN", False)
    bulged("semicircle_minus", [(6, 0, -1.0), (10, 0, 0)], "BULGE_OPEN", False)
    bulged("wave", [(12, 0, .4), (15, 0, -.4), (18, 0, 0), (20, 1, 0)], "BULGE_OPEN", False)
    bulged("slot", [(0, 6, 0), (6, 6, 1.0), (6, 8, 0), (0, 8, 1.0)], "BULGE_CLOSED", True)
    bulged("bitten", [(10, 6, 0), (16, 6, -.5), (16, 10, 0), (10, 10, 0)], "BULGE_CLOSED", True)
    bulged("fillet", [(21, 6, 0), (27, 6, f), (28, 7, 0), (28, 9, f), (27, 10, 0), (21, 10, f), (20, 9, 0), (20, 7, f)], "FILLET", True)
    s.boxes["slot"], s.boxes["fillet"] = [-1, 6, 7, 8], [20, 6, 28, 10]
    s.m.add_arc((3, 15), 2, 30, 210, dxfattribs={"layer": "ARC"})
    s.boxes["ARC"] = bbox(ring(3, 15, 2, 30, 210) + [(3, 17)])
    s.circle((10, 15), 2.5, "CIRCLE")
    s.boxes["CIRCLE"] = [7.5, 12.5, 12.5, 17.5]
    s.m.add_ellipse((18, 15), major_axis=(4, 0), ratio=.5, dxfattribs={"layer": "ELLIPSE"})
    s.boxes["ELLIPSE"] = [14, 13, 22, 17]
    B = [(0, 20), (2, 26), (6, 14), (9, 21)]
    s.m.add_open_spline(B, degree=3, dxfattribs={"layer": "SPLINE"})
    spline = [[sum(c * p[k] for c, p in zip(((1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3), B)) for k in (0, 1)]
              for t in (0, .25, .5, .75, 1)]
    h = s.m.add_hatch(color=2, dxfattribs={"layer": "HATCH"})
    h.paths.add_polyline_path(rect(14, 20, 20, 24), is_closed=True)
    h.paths.add_edge_path().add_arc((17, 22), 1, 0, 360)
    s.boxes["HATCH"] = [14, 20, 20, 24]
    s.m.add_solid([(24, 20), (28, 20), (24, 23), (28, 23)], dxfattribs={"layer": "SOLID"})   # corners in Z order, as AutoCAD does
    s.boxes["SOLID"] = [24, 20, 28, 23]
    s.more.update(bulges=b, spline_points=spline, solid_area=12.0, areas={
        "slot": 12 + math.pi, "bitten": 24 - _segment(4, .5), "fillet": 32 - (4 - math.pi)})
    return [s.save(out, "07_bulges_arcs_splines.dxf")]


def _segment(chord, b):
    """Area between a chord and its bulge arc."""
    a = 4 * math.atan(abs(b))
    r = chord / 2 / math.sin(a / 2)
    return r * r * (a - math.sin(a)) / 2


def _valve_block(s, name):
    b = s.doc.blocks.new(name)
    b.add_lwpolyline([(-.4, -.25), (-.4, .25), (.4, -.25), (.4, .25)], close=True)
    b.add_circle((0, .5), .15) if name in ("ESDV", "CV") else b.add_line((0, 0), (0, .5))
    b.add_attdef("TAG", (-.3, .8), dxfattribs={"height": .2})


def _valve(s, name, tag, at, rot, lay):
    e = s.m.add_blockref(name, at, dxfattribs={"layer": lay, "rotation": rot})
    e.add_auto_attribs({"TAG": tag})


def sloped_pipes_racks(out, rng):
    """08: 3D centre lines that fall and climb, a rack of three tiers, fittings and valve symbols."""
    s = Sheet()
    for n, c in (("P-DN50", 4), ("P-DN150", 5), ("P-DN300", 6), ("RACK", 8), ("FITTINGS", 3), ("VALVES", 1), ("NOTES", 2)):
        s.layer(n, c)
    s.line((0, 20, 3.0), (30, 20, 2.4), "P-DN150")
    s.m.add_polyline3d([(0, 24, 4.2), (18, 24, 4.74), (18, 36, 5.1)], dxfattribs={"layer": "P-DN50"})
    od300 = .3239
    s.line((0, 28, 3.0 + od300 / 2), (12, 28, 3.0 + od300 / 2), "P-DN300")
    pipes = [{"name": "falls", "layer": "P-DN150", "dn": 150, "path": [[0, 20], [30, 20]], "z": 3.0, "z2": 2.4, "at": [10, 20]},
             {"name": "climbs", "layer": "P-DN50", "dn": 50, "path": [[0, 24], [18, 24], [18, 36]], "z": 4.2, "z2": 5.1, "at": [10, 24]},
             {"name": "level", "layer": "P-DN300", "dn": 300, "path": [[0, 28], [12, 28]], "z": 3.0 + od300 / 2, "z2": 3.0 + od300 / 2, "at": [5, 28]}]
    # rack: four bents at x = 6, 12, 18, 24, columns at y = 3 and 9; top of steel 3.0, 4.5 and 6.0 m
    for x in (6, 12, 18, 24):
        for y in (3, 9):
            s.poly(rect(x - .15, y - .15, x + .15, y + .15), "RACK")
        s.line((x, 3, 3), (x, 9, 3), "RACK")
    for i, z in enumerate((3.0, 4.5, 6.0)):
        s.line((6, 3, z), (24, 3, z), "RACK"), s.line((6, 9, z), (24, 9, z), "RACK")
        s.text(f"TIER {i + 1} TOS EL +{z:.3f}", (25, 4 + i), .3, "NOTES")
    s.boxes["rack"] = [5.85, 2.85, 24.15, 9.15]
    R = .2286                                                                # long radius, DN150
    s.m.add_arc((30, 20 + R, 2.4), R, 270, 360, dxfattribs={"layer": "FITTINGS"})
    s.m.add_arc((36, 20 + R, 2.4), R, 270, 315, dxfattribs={"layer": "FITTINGS"})
    s.line((40, 20), (41, 20), "FITTINGS"), s.line((40.5, 20), (40.5, 20.5), "FITTINGS")
    s.poly([(44, 19.838), (44.33, 19.916), (44.33, 20.084), (44, 20.162)], "FITTINGS")
    s.poly([(47, 19.838), (47.33, 19.838), (47.33, 20.006), (47, 20.162)], "FITTINGS")
    assets = [{"name": "rack", "type": "rack", "params": {"L": 18, "W": 6, "bay": 6, "tiers": "3; 4.5; 6", "n": 4, "dn": 150}, "x": 15, "y": 6},
              {"name": "elbow_90", "type": "elbow", "params": {"dn": 150, "ang": 90, "z0": 2.4}, "x": 30, "y": 20},
              {"name": "elbow_45", "type": "elbow", "params": {"dn": 150, "ang": 45, "z0": 2.4}, "x": 36, "y": 20},
              {"name": "tee", "type": "tee", "params": {"dn": 150, "dn2": 100, "z0": 2.4}, "x": 40.5, "y": 20},
              {"name": "reducer_concentric", "type": "reducer", "params": {"dn": 300, "dn2": 150, "type": "concentric", "z0": 2.4}, "x": 44, "y": 20},
              {"name": "reducer_eccentric", "type": "reducer", "params": {"dn": 300, "dn2": 150, "type": "flat bottom", "z0": 2.4}, "x": 47, "y": 20}]
    for n in ("ESDV", "PSV", "GATE", "BALL", "CV"):
        _valve_block(s, n)
    for i, n in enumerate(("ESDV", "PSV", "GATE", "BALL", "CV")):
        x = 4 + 5 * i
        z = 3.0 - .6 * x / 30
        _valve(s, n, f"{n}-10{i + 1}", (x, 20, z), 0, "VALVES")
        assets.append({"name": n, "type": "v_" + n.lower(), "params": {"dn": 150, "z0": z}, "x": x, "y": 20})
    s.ray("along the rack under tier 1", [0, 6, 1.5], [30, 6, 1.5], False)
    s.ray("along the rack between tier 1 and 2", [0, 6, 3.9], [30, 6, 3.9], False)
    s.ray("along the rack between tier 2 and 3", [0, 6, 5.3], [30, 6, 5.3], False)
    s.ray("across the rack in the middle of a bay", [9, 0, 1.0], [9, 12, 1.0], False)
    s.ray("through the cross beam of tier 1", [0, 6, 2.85], [30, 6, 2.85], True)
    s.ray("through a column", [12, 0, 1.0], [12, 12, 1.0], True)
    s.ray("under the falling pipe at its high end", [2, 18, 2.75], [2, 22, 2.75], False)
    s.ray("the same height hits it at its low end", [27, 18, 2.45], [27, 22, 2.45], True)
    s.more.update(pipes=pipes, assets=assets, valve_tags=[f"{n}-10{i + 1}" for i, n in enumerate(("ESDV", "PSV", "GATE", "BALL", "CV"))])
    return [s.save(out, "08_sloped_pipes_racks.dxf")]


def vessels_buildings_open(out, rng):
    """09: what stands on legs, what is open and what is only seen through."""
    s = Sheet()
    for n, c in (("TANKS", 5), ("VESSELS", 4), ("BUILDING", 7), ("CANOPY", 3), ("GRATING_DECK", 8), ("FENCE", 6), ("HANDRAIL", 2), ("NOTES", 1)):
        s.layer(n, c)
    A = []
    s.circle((10, 10), 3, "TANKS")
    s.text("T-101 VERTICAL TANK D=6.0 H=8.0 CLEAR UNDER=1.5 (4 LEGS)", (6, 5.5), .3, "NOTES")
    A.append({"name": "tank_on_legs", "type": "tank", "params": {"D": 6, "H": 8, "clr": 1.5, "sup": "legs", "nl": 4}, "x": 10, "y": 10, "circle_r": 3.0, "pick": [13, 10]})
    s.ray("under the tank between its legs", [0, 10, .75], [20, 10, .75], False)
    s.ray("through the tank", [0, 10, 4], [20, 10, 4], True)
    s.ray("through two legs", [4, 4, .75], [16, 16, .75], True)
    s.poly(rect(21, 8.75, 29, 11.25), "VESSELS")
    for x in (22.6, 27.4):
        s.poly(rect(x - .1, 8.9, x + .1, 11.1), "VESSELS")
    s.text("V-201 HORIZONTAL SEPARATOR L=8.0 D=2.5 CLEAR UNDER=1.2 (2 SADDLES)", (21, 7.5), .3, "NOTES")
    A.append({"name": "separator", "type": "separator", "params": {"L": 8, "D": 2.5, "clr": 1.2, "ns": 2}, "x": 25, "y": 10})
    s.ray("under the separator between its saddles", [25, 5, .6], [25, 15, .6], False)
    s.ray("through the separator", [25, 5, 2.4], [25, 15, 2.4], True)
    s.ray("through a saddle", [27.4, 5, .6], [27.4, 15, .6], True)
    s.circle((42, 12), 5, "TANKS")
    s.text("S-301 SPHERE D=10.0 CLEAR UNDER=2.0 (8 LEGS)", (37, 6), .3, "NOTES")
    A.append({"name": "sphere", "type": "sphere_tank", "params": {"D": 10, "clr": 2, "nl": 8}, "x": 42, "y": 12, "circle_r": 5.0, "pick": [47, 12]})
    s.ray("under the sphere", [32, 12, 1], [52, 12, 1], False)
    s.ray("through the sphere", [32, 12, 7], [52, 12, 7], True)
    # closed building 8 x 6 m: door 1.0 x 2.1 and window 1.5 x 1.2 (sill 1.0) in the south wall
    B = rect(5, 25, 13, 31)
    for a, b in (((5, 25), (6.5, 25)), ((7.5, 25), (13, 25)), ((13, 25), (13, 31)), ((13, 31), (5, 31)), ((5, 31), (5, 25))):
        s.line(a, b, "BUILDING")
    s.m.add_arc((6.5, 25), 1, 0, 90, dxfattribs={"layer": "BUILDING"})
    s.poly(rect(9.75, 24.95, 11.25, 25.2), "BUILDING")
    s.boxes["building"] = bbox(B)
    s.gaps.append({"name": "door", "gap_m": 1.0, "a": [6.5, 25], "b": [7.5, 25], "inside": [9, 28], "area_m2": 48.0})
    A.append({"name": "walls", "type": "wall_solid", "params": {"h": 3, "t": .2, "al": "left", "openings": [[2, 1.0, 0, 2.1, "door"], [5.5, 1.5, 1.0, 2.2, "window"]]},
              "path": [list(p) for p in B], "closed": True})
    A.append({"name": "roof", "type": "roof_flat", "params": {"L": 8.6, "W": 6.6, "t": .1, "z0": 3}, "x": 9, "y": 28})
    s.ray("in through the door", [7, 20, 1], [7, 28, 1], False)
    s.ray("in through the window", [10.5, 20, 1.6], [10.5, 28, 1.6], False)
    s.ray("against the wall under the window", [10.5, 20, .5], [10.5, 28, .5], True)
    s.ray("against the wall", [9, 20, 1], [9, 28, 1], True)
    s.ray("against the wall over the door", [7, 20, 2.5], [7, 28, 2.5], True)
    s.poly(rect(21, 25.5, 29, 30.5), "CANOPY")
    s.text("OPEN SIDED CANOPY H=3.5", (21, 24.5), .3, "NOTES")
    A.append({"name": "canopy", "type": "canopy", "params": {"L": 8, "W": 5, "H": 3.5, "posts": 4}, "x": 25, "y": 28})
    s.ray("through the canopy from side to side", [18, 28, 1.7], [32, 28, 1.7], False)
    s.ray("down through the canopy roof", [25, 28, 8], [25, 28, 1], True)
    s.poly(rect(35, 25, 43, 31), "GRATING_DECK")
    s.text("Grating Deck (porous) EL +3.000", (35, 24.3), .3, "NOTES")
    A.append({"name": "grating", "type": "grating", "params": {"z0": 3}, "pts": [list(p) for p in rect(35, 25, 43, 31)]})
    s.ray("up through the grating", [37.27, 27.29, 1], [37.27, 27.29, 5], False, solid=True)
    s.ray("under the grating", [37.27, 20, 1.5], [37.27, 35, 1.5], False)
    F = [(50, 25), (62, 25), (62, 31)]
    s.poly(F, "FENCE", close=False)
    s.text("FENCE H=2.4 (PASS_THROUGH)", (50, 24.3), .3, "NOTES")
    A.append({"name": "fence", "type": "fence", "params": {"h": 2.4, "sp": 3}, "path": [list(p) for p in F], "closed": False})
    s.ray("through the fence between two posts", [54.5, 20, 1.2], [54.5, 28, 1.2], False, solid=True)
    H = [(50, 35), (60, 35)]
    s.poly(H, "HANDRAIL", close=False)
    s.text("HANDRAIL H=1.1 (PASS_THROUGH)", (50, 35.5), .3, "NOTES")
    A.append({"name": "handrail", "type": "handrail", "params": {"h": 1.1}, "path": [list(p) for p in H], "closed": False})
    s.ray("through the handrail", [54, 33, 1.08], [54, 37, 1.08], False)
    s.more["assets"] = A
    return [s.save(out, "09_vessels_buildings_open.dxf")]


def dense_20k_benchmark(out, rng):
    """10 (mm): 20 000+ items on 15 layers, laid out like a plant: areas of racks, pipes, valves, steel and notes."""
    s = Sheet(insunits=4)
    names = ("GRID", "STEEL", "COLUMNS", "P-GAS", "P-OIL", "P-WATER", "P-FLARE", "P-INSTR", "VALVES", "SUPPORTS", "EQUIPMENT", "BUILDINGS", "ROADS", "CABLES", "NOTES")
    for i, n in enumerate(names):
        s.layer(n, i % 7 + 1)
    for n in ("GATE", "BALL"):
        _valve_block(s, n)
    v = lambda *p: tuple(round(q * 1000, 1) for q in p)  # noqa: E731
    probes = []
    for ax in range(8):
        for ay in range(5):
            X, Y = ax * 70.0, ay * 60.0
            s.poly([v(X - 4, Y - 4), v(X + 64, Y - 4), v(X + 64, Y + 54), v(X - 4, Y + 54)], "ROADS")
            for i in range(11):
                s.line(v(X + i * 6, Y - 2), v(X + i * 6, Y + 52), "GRID")
            for j in range(9):
                s.line(v(X - 2, Y + j * 6), v(X + 62, Y + j * 6), "GRID")
            for i in range(11):
                for j in range(9):
                    s.poly([v(*p) for p in rect(X + i * 6 - .15, Y + j * 6 - .15, X + i * 6 + .15, Y + j * 6 + .15)], "COLUMNS")
                    if i < 10 and j % 2 == 0:
                        s.line(v(X + i * 6 + .15, Y + j * 6 + .1), v(X + i * 6 + 5.85, Y + j * 6 + .1), "STEEL")
                        s.line(v(X + i * 6 + .15, Y + j * 6 - .1), v(X + i * 6 + 5.85, Y + j * 6 - .1), "STEEL")
            for k in range(24):                                              # pipe runs with a jog, both edges
                lay = names[3 + k % 5]
                y, r = Y + 1.0 + k * 1.05, rng.choice((.0302, .0572, .0842, .1096))
                x1, dy = X + rng.uniform(15, 25), 24.0
                for e in (-r, r):
                    s.line(v(X, y + e), v(x1 + e, y + e), lay)
                    s.line(v(x1 + e, y + e), v(x1 + e, y + dy + e), lay)
                    s.line(v(x1 + e, y + dy + e), v(X + 60, y + dy + e), lay)
                for q in range(5):
                    x = X + 1.5 + q * 2.6
                    s.poly([v(*p) for p in rect(x - .1, y - r - .1, x + .1, y + r + .1)], "SUPPORTS")
                    probes.append([round((x) * 1000, 1), round((y + r + .1) * 1000, 1)])
                x = round((X + 14) * 1000, 1)
                s.m.add_blockref(rng.choice(("GATE", "BALL")), (x, round(y * 1000, 1)), dxfattribs={"layer": "VALVES", "xscale": 600, "yscale": 600})
                s.text(f"{lay[2:]}-{ax}{ay}{k:02d}", v(X + 3, y + r + .15), 250, "NOTES")
            for k in range(6):
                cx, cy, r = X + 30 + k * 5, Y + 3 + rng.uniform(0, 6), rng.uniform(.6, 1.6)
                s.circle(v(cx, cy), round(r * 1000, 1), "EQUIPMENT")
                s.poly([v(*p) for p in rect(cx - r - .3, cy - r - .3, cx + r + .3, cy + r + .3)], "EQUIPMENT")
            s.poly([v(*p) for p in rect(X + 45, Y + 40, X + 58, Y + 50)], "BUILDINGS")
            for k in range(20):
                s.line(v(X + k * 3, Y + 50.5), v(X + k * 3 + 2.5, Y + 50.5 + rng.uniform(-.2, .2)), "CABLES")
    n = len(s.m)
    assert n > 20000, n
    s.boxes["roads"] = [-4000, -4000, 554000, 294000]
    s.more.update(layers=list(names), probes=probes[:: max(1, len(probes) // 400)], min_entities=20000)
    return [s.save(out, "10_dense_20k_benchmark.dxf")]


def r12_legacy_ascii(out, rng):
    """11 (mm, not declared): AutoCAD R12 with the old polylines and Arabic texts in the Windows code page 1256."""
    s = Sheet("R12", insunits=0)
    s.doc.encoding = "cp1256"
    s.doc.header["$DWGCODEPAGE"] = "ANSI_1256"
    for n, c in (("WALLS", 7), ("TANKS", 5), ("PIPES", 4), ("NOTES", 2)):
        s.layer(n, c)
    s.poly(rect(0, 0, 24000, 15000), "WALLS")
    s.poly([(3000, 3000, 0), (9000, 3000, 1.0), (9000, 6000, 0), (3000, 6000, 1.0)], "TANKS")
    s.m.add_polyline3d([(2000, 10000, 3000), (12000, 10000, 2800), (12000, 14000, 2720)], dxfattribs={"layer": "PIPES"})
    s.circle((18000, 7000), 2000, "TANKS")
    s.m.add_arc((18000, 7000), 3000, 0, 90, dxfattribs={"layer": "TANKS"})
    s.line((0, 7500), (3000, 7500), "PIPES")
    s.text("غرفة الصمامات", (12500, 1000), 300, "NOTES"), s.text("VALVE ROOM", (12500, 500), 300, "NOTES")
    s.boxes.update(walls=[0, 0, 24000, 15000], slot=[1500, 3000, 10500, 6000], tank=[16000, 5000, 20000, 9000])
    s.more.update(metres_per_unit=.001, units_warning=True, texts=["غرفة الصمامات", "VALVE ROOM"], text_markers=["POLYLINE", "VERTEX", "SEQEND"])
    return [s.save(out, "11_r12_legacy_ascii.dxf")]


def combined_mini_plant(out, rng):
    """12: a small site with a bit of everything, ready for a whole study."""
    s = Sheet()
    X, Y = UTM
    PIPE, TANK, ZONE, BLD, ESC = ARABIC
    for n, c in ((PIPE, 4), (TANK, 5), (ZONE, 1), (BLD, 7), (ESC, 3), ("جدار_احتواء", 6), ("NULL_ZONE", 8), ("GRATING", 9), ("VALVES", 2), ("EQUIPMENT", 30)):
        s.layer(n, c)
    s.origin = [X, Y]
    P = lambda x, y: (X + x, Y + y)  # noqa: E731
    s.poly([P(*p) for p in rect(2, 2, 62, 42)], ZONE)
    s.poly([P(*p) for p in rect(48, 30, 60, 40)], "NULL_ZONE")
    # bund wall 16 x 14 m with an 8 mm gap in its east side
    s.poly([P(22, 14.008), P(22, 20), P(6, 20), P(6, 6), P(22, 6), P(22, 14)], "جدار_احتواء", close=False)
    s.gaps.append({"name": "bund", "gap_m": .008, "a": [X + 22, Y + 14], "b": [X + 22, Y + 14.008], "inside": [X + 8, Y + 8], "area_m2": 224.0, "holes": 1})
    s.circle(P(14, 13), 3.5, TANK)
    s.line((*P(22.5, 24), 3.0), (*P(46.5, 24), 2.4), PIPE)
    for n in ("ESDV", "GATE"):
        _valve_block(s, n)
    _valve(s, "ESDV", "ESDV-001", (*P(34.5, 24), 2.7), 0, "VALVES")
    for a, b in (((30, 6), (31.5, 6)), ((32.5, 6), (40, 6)), ((40, 6), (40, 12)), ((40, 12), (30, 12)), ((30, 12), (30, 6))):
        s.line(P(*a), P(*b), BLD)
    s.gaps.append({"name": "door", "gap_m": 1.0, "a": [X + 31.5, Y + 6], "b": [X + 32.5, Y + 6], "inside": [X + 36, Y + 9], "area_m2": 60.0, "holes": 0})
    s.poly([P(*p) for p in rect(46, 8, 54, 14)], "GRATING")
    s.poly([P(30, 14), P(27, 14), P(27, 41)], ESC, close=False)
    inner, skid = s.doc.blocks.new("NOZZLE"), s.doc.blocks.new("SKID")
    inner.add_circle((0, 0), .2)
    inner.add_lwpolyline(rect(0, 0, 1, .5), close=True)
    skid.add_lwpolyline(rect(0, 0, 4, 2), close=True)
    skid.add_blockref("NOZZLE", (1, 1), dxfattribs={"rotation": 90, "xscale": -1})
    e = s.m.add_blockref("SKID", P(14, 34), dxfattribs={"layer": "EQUIPMENT", "rotation": 37, "xscale": -1})
    T = placed(P(14, 34), 37, -1, 1)
    s.more["block_references"] = [{"name": "skid", "handle": e.dxf.handle, "corners": {"EQUIPMENT": [list(T(p)) for p in rect(0, 0, 4, 2)] + [
        list((T @ placed((1, 1), 90, -1, 1))(p)) for p in rect(0, 0, 1, .5)]}, "curves": {}, "bboxes": {}}]
    for t, at, lay in (("منطقة حريق A", (3, 40.5), ZONE), ("تانك خام T-1", (11.5, 13), TANK), ("مبنى التحكم", (33, 9), BLD), ("مسار هروب 1", (27.3, 38), ESC)):
        s.text(t, P(*at), .5, lay)
    s.boxes = {"fire_zone": [X + 2, Y + 2, X + 62, Y + 42], "tank": [X + 10.5, Y + 9.5, X + 17.5, Y + 16.5], "building": [X + 30, Y + 6, X + 40, Y + 12]}
    w = lambda pts: [list(P(*p)) for p in pts]  # noqa: E731
    s.more["assets"] = [
        {"name": "tank", "type": "tank", "params": {"D": 7, "H": 9, "clr": 1.5, "sup": "legs", "nl": 4}, "x": X + 14, "y": Y + 13, "circle_r": 3.5, "pick": [X + 17.5, Y + 13]},
        {"name": "bund", "type": "bund", "params": {"h": 1.2, "t": .25}, "path": w(rect(6, 6, 22, 20)), "closed": True},
        {"name": "building", "type": "wall_solid", "params": {"h": 3, "t": .2, "al": "left", "openings": [[2, 1.0, 0, 2.1, "door"]]}, "path": w(rect(30, 6, 40, 12)), "closed": True},
        {"name": "roof", "type": "roof_flat", "params": {"L": 10.6, "W": 6.6, "z0": 3}, "x": X + 35, "y": Y + 9},
        {"name": "grating", "type": "grating", "params": {"z0": 3}, "pts": w(rect(46, 8, 54, 14))},
        {"name": "esdv", "type": "v_esdv", "params": {"dn": 150, "z0": 2.7}, "x": X + 34.5, "y": Y + 24}]
    s.more["pipes"] = [{"name": "gas", "layer": PIPE, "dn": 150, "path": w([(22.5, 24), (46.5, 24)]), "z": 3.0, "z2": 2.4, "at": list(P(28, 24))}]
    s.more["zones"] = [{"id": "1", "name": ZONE, "kind": "zone", "box": s.boxes["fire_zone"], "z0": 0, "z1": 12},
                       {"id": "2", "name": "NULL", "kind": "null", "box": [X + 48, Y + 30, X + 60, Y + 40], "z0": 0, "z1": 3}]
    s.more["layers"] = [*ARABIC, "جدار_احتواء"]
    q = lambda x, y, z: [X + x, Y + y, z]  # noqa: E731
    s.ray("under the tank, over nothing but air", q(8, 13, 1.35), q(20, 13, 1.35), False)
    s.ray("through the tank", q(8, 13, 4), q(20, 13, 4), True)
    s.ray("against the bund wall", q(0, 13, .6), q(8, 13, .6), True)
    s.ray("in through the door", q(32, 3, 1), q(32, 9, 1), False)
    s.ray("against the wall beside the door", q(36, 3, 1), q(36, 9, 1), True)
    s.ray("under the pipe", q(28, 22, 2.5), q(28, 26, 2.5), False)
    s.ray("through the pipe", q(42, 22, 2.51), q(42, 26, 2.51), True)
    s.ray("up through the grating", q(48.27, 10.29, 1), q(48.27, 10.29, 5), False, solid=True)
    s.checkpoints([(0, 0), (14, 13), (34.5, 24), (61.9999, 41.9999), (12.3456, 7.6543)])
    return [s.save(out, "12_combined_mini_plant.dxf")]


FIXTURES = (utm_high_coords, unitless_and_mixed, nested_mirrored_blocks, micro_gaps_and_tjunctions, dirty_cad_hell, arabic_utf8_contrast,
            bulges_arcs_splines, sloped_pipes_racks, vessels_buildings_open, dense_20k_benchmark, r12_legacy_ascii, combined_mini_plant)


def _plain(v):
    """Numbers without floating-point dust, so the manifest reads well and compares byte for byte."""
    if isinstance(v, float):
        return round(v, 9) + 0.0
    if isinstance(v, dict):
        return {k: _plain(q) for k, q in v.items()}
    return [_plain(q) for q in v] if isinstance(v, (list, tuple)) else v


def generate(out, seed=42, include_dense=False) -> dict:
    """Write the fixtures and the manifest into ``out`` -> the manifest."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    entries = []
    old, ezdxf.options.write_fixed_meta_data_for_testing = ezdxf.options.write_fixed_meta_data_for_testing, True   # no dates, no new GUIDs
    try:
        for f in FIXTURES:
            if f is not dense_20k_benchmark or include_dense:
                entries += f(out, random.Random(f"{seed}:{f.__name__}"))
    finally:
        ezdxf.options.write_fixed_meta_data_for_testing = old
    man = _plain({"schema": 1, "seed": seed, "fixtures": entries})
    with open(out / "expected_manifest.json", "w", encoding="utf8", newline="\n") as fh:
        json.dump(man, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    return man


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Write the synthetic DXF stress fixtures and expected_manifest.json.")
    ap.add_argument("--out", required=True, help="folder to write into (created when missing)")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--include-dense", action="store_true", help="also write 10_dense_20k_benchmark.dxf (20 000+ items)")
    a = ap.parse_args(argv)
    out = Path(a.out)
    man = generate(out, a.seed, a.include_dense)
    for e in man["fixtures"]:
        print(f"{(out / e['filename']).stat().st_size:>10,} bytes  {sum(e['entity_counts_by_type'].values()):>6} entities  {e['dxf_version']}  {e['filename']}")
    print(f"{(out / 'expected_manifest.json').stat().st_size:>10,} bytes  {len(man['fixtures'])} drawings, seed {a.seed}: {out.resolve() / 'expected_manifest.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
