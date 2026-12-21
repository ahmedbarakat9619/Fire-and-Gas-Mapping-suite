"""Dirty / unusual DXF files, frames and solids. Every drawing is made here (no private data)."""
import math

import ezdxf
import numpy as np
import pytest

from fgsuite.core import cad as C
from fgsuite.core import cad_convert as K
from fgsuite.core import numbers as N
from fgsuite.core import surface_graph as SG
from fgsuite.core.cad_convert import Item


@pytest.fixture
def mk(tmp_path):
    k = [0]

    def f(draw, ver="R2010", ins=6):
        doc = ezdxf.new(ver, setup=True)
        doc.header["$INSUNITS"] = ins
        draw(doc, doc.modelspace())
        k[0] += 1
        p = tmp_path / f"d{k[0]}.dxf"
        doc.saveas(p)
        return str(p)
    return f


def rect(m, w, h, x=0, y=0, **a):
    return m.add_lwpolyline([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], close=True, dxfattribs=a)


# ---------------------------------------------------------------- numbers
@pytest.mark.parametrize("txt,m", [("2500mm", 2.5), ("2.5m", 2.5), ("2,5", 2.5), ("8ft", 2.4384), ("٢٫٥", 2.5),
                                   ("1,200.5mm", 1.2005), ("-0.5", -0.5), ("10in", 0.254)])
def test_lengths(txt, m):
    assert N.parse_length(txt) == pytest.approx(m)


# ---------------------------------------------------------------- units
@pytest.mark.parametrize("w,h,unit", [(30, 20, "m"), (30000, 20000, "mm")])
def test_unitless_drawings(mk, w, h, unit):
    i = C.get_index(mk(lambda d, m: rect(m, w, h), ins=0))
    assert i.info.suggested_units == unit
    assert any(x["code"] == "units" for x in i.warnings())  # a guess is always shown to the user


def test_wrong_declared_unit_is_noticed(mk):
    i = C.get_index(mk(lambda d, m: rect(m, 30000, 20000), ins=6))
    assert i.info.suggested_units == "mm"
    assert any(w["code"] == "units" for w in i.warnings())


def test_one_far_away_item_does_not_break_units_or_zoom(mk):
    def f(d, m):
        for k in range(6):
            rect(m, 30000, 20000, 0, k)
        m.add_line((9e8, 9e8), (9e8 + 1, 9e8))
    i = C.get_index(mk(f, ins=0))
    assert i.info.suggested_units == "mm" and i.stray == 1 and i.info.extmax[0] < 40000


def test_mtext_and_text_heights_do_not_crash(mk):
    def f(d, m):
        rect(m, 30, 20)
        m.add_mtext("NOTE", dxfattribs={"char_height": 0.25})
        m.add_text("T", height=0.25)
    p = mk(f)
    assert C.inspect(C.read(p)).suggested_units == "m" == C.get_index(p).info.suggested_units


# ---------------------------------------------------------------- blocks, layers, curves
def test_nested_mirrored_rotated_blocks(mk):
    def f(d, m):
        d.layers.add("EQUIP")
        a = d.blocks.new("A")
        a.add_lwpolyline([(0, 0), (2, 0), (2, 1), (0, 1)], close=True, dxfattribs={"layer": "0"})
        a.add_circle((1, 0.5), 0.25)
        b = d.blocks.new("B")
        b.add_blockref("A", (1, 0), dxfattribs={"rotation": 90})
        m.add_blockref("B", (10, 10), dxfattribs={"layer": "EQUIP", "xscale": -1})
    i = C.get_index(mk(f))
    assert set(map(str, i.layers)) == {"EQUIP"}  # layer 0 in a block takes the layer of the insert
    q = next(p for p, c in zip(i.polys, i.circles) if c is None)
    # A turned 90 deg at (1,0): x 0..1, y 0..2; mirrored in x and moved to 10,10
    assert (q[:, 0].min(), q[:, 0].max(), q[:, 1].min(), q[:, 1].max()) == pytest.approx((9, 10, 10, 12))
    c = next(c for c in i.circles if c is not None)
    assert c == pytest.approx((9.5, 11, 0.25))


def test_block_arrays(mk):
    def f(d, m):
        d.blocks.new("C").add_circle((0, 0), 0.5)
        m.add_blockref("C", (0, 0), dxfattribs={"row_count": 2, "column_count": 3, "row_spacing": 5, "column_spacing": 7})
    i = C.get_index(mk(f))
    assert sorted((c[0], c[1]) for c in i.circles) == [(0, 0), (0, 5), (7, 0), (7, 5), (14, 0), (14, 5)]


def test_frozen_and_off_layers_start_hidden(mk):
    def f(d, m):
        for n in "ABC":
            d.layers.add(n)
            m.add_line((0, 0), (10, 5), dxfattribs={"layer": n})
        d.layers.get("A").freeze()
        d.layers.get("B").off()
    s = K.open_drawing(mk(f))
    assert (s.roles["A"], s.roles["B"]) == ("hide", "hide") and s.roles["C"] != "hide"
    assert K.trace_segments(s, "snap").shape[0] == 1
    assert any(w["code"] == "hidden_layers" for w in s.info["warnings"])


@pytest.mark.parametrize("ver", ["R12", "R2000", "R2018"])
def test_arabic_layers_and_texts_in_old_files(mk, ver):
    def f(d, m):
        d.layers.add("حوائط")
        m.add_line((0, 0), (20, 5), dxfattribs={"layer": "حوائط"})
        m.add_text("منسوب 2.50", dxfattribs={"layer": "حوائط", "height": 0.2})
    s = K.open_drawing(mk(f, ver))
    assert "حوائط" in s.roles
    assert K.local_texts(s)[0][0] == "منسوب 2.50"


def test_curves_are_accurate_at_any_size(mk):
    def f(d, m):
        m.add_circle((0, 0), 20)
        m.add_lwpolyline([(0, 0, 0), (199.5, 0, math.tan(math.pi / 8)), (200, 0.5, 0), (200, 100, 0), (0, 100, 0)],
                         format="xyb", close=True)
    i = C.get_index(mk(f))
    assert abs(SG.area(i.polys[0][:-1])) == pytest.approx(math.pi * 400, rel=1e-3)
    assert len(i.polys[1]) > 7  # the small corner radius is still an arc in a 200 m outline


def test_entities_with_flipped_normal(mk):
    def f(d, m):
        m.add_circle((5, 0), 1, dxfattribs={"extrusion": (0, 0, -1)})
        m.add_solid([(5, 0), (6, 0), (5, 1), (6, 1)], dxfattribs={"extrusion": (0, 0, -1)})
        rect(m, 10, 10)
    i = C.get_index(mk(f))
    assert next(c for c in i.circles if c is not None) == pytest.approx((-5, 0, 1))
    assert i.polys[1][:, 0].min() == pytest.approx(-6) and abs(SG.area(i.polys[1][:-1])) == pytest.approx(1)


def test_duplicates_zero_length_and_stray_z(mk):
    def f(d, m):
        for _ in range(3):
            m.add_line((0, 0, 37.5), (10, 0, -4))
        m.add_line((3, 3), (3, 3))
        rect(m, 10, 8)
    i = C.get_index(mk(f))
    assert (len(i.polys), i.duplicates, i.zero_length) == (2, 2, 1)
    assert any(w["code"] == "cleaned" for w in i.warnings())


def test_micro_gap_is_closed_and_reported(mk):
    def f(d, m):
        m.add_line((0, 0), (10, 0))
        m.add_line((10, 0.02), (10, 8))
        m.add_line((10, 8), (0, 8))
        m.add_line((0, 8), (0, 0.004))
    s = K.open_drawing(mk(f))
    r = K.build_trace_graph(s, 0.01, 0.05).pick(5, 4)
    assert r["area"] == pytest.approx(80, abs=0.3) and len(r["closures"]) == 1


# ---------------------------------------------------------------- frame
def test_utm_drawing_gets_a_local_origin_and_exports_go_back_exactly(mk, tmp_path):
    E, Nn = 451234.567, 3278901.234
    s = K.open_drawing(mk(lambda d, m: rect(m, 40, 30, E, Nn)))
    tf = s.cad_settings().transform()
    x, y = tf.to_local(E, Nn)
    assert 0 <= x < 20 and 0 <= y < 20
    K.set_rotation(s, 17.3)
    from fgsuite.core import cad_export as X
    from fgsuite.core.model import Detector, Project, Zone
    p = Project()
    p.zones = [Zone(x1=40, y1=30)]
    p.cad = dict(s.settings)
    tf = s.cad_settings().transform()
    lx, ly = tf.to_local(E + 12.345, Nn + 6.789)
    p.detectors = [Detector(tag="G1", kind="point_gas", x=lx, y=ly, z=1)]
    out = tmp_path / "back.dxf"
    X.export_detectors(p, str(out))
    pts = [e.dxf.center if e.dxftype() == "CIRCLE" else e.dxf.insert for e in ezdxf.readfile(out).modelspace()
           if e.dxftype() in ("CIRCLE", "INSERT")]
    assert min(math.hypot(q.x - E - 12.345, q.y - Nn - 6.789) for q in pts) < 1e-6


def test_changing_the_frame_moves_every_kind_of_item_with_the_drawing(mk):
    s = K.open_drawing(mk(lambda d, m: rect(m, 40, 30)))
    s.items = [Item("A", "prism", "equipment", "A", pts=[[1, 1], [3, 1], [3, 2]], z1=1, outline=[[1, 1], [3, 1], [3, 2]]),
               Item("P", "run", "pipe", "P", path=[[1, 1, 1], [5, 1, 1], [5, 4, 2]], od=0.2),
               Item("V", "vcyl", "vessel", "V", x=4, y=4, r=1, z1=2)]
    s.zones = [{"id": "z", "x0": 0, "y0": 0, "x1": 5, "y1": 5}]
    before = [s.cad_settings().transform().to_drawing(*p) for i in s.items
              for p in (i.footprint() if i.kind != "vcyl" else [(i.x, i.y)])]
    K.set_origin_local(s, 7, 3)
    K.set_rotation(s, 30)
    after = [s.cad_settings().transform().to_drawing(*p) for i in s.items
              for p in (i.footprint() if i.kind != "vcyl" else [(i.x, i.y)])]
    assert np.allclose(before, after, atol=1e-3)
    assert s.items[0].outline[0] == pytest.approx(s.items[0].pts[0])


# ---------------------------------------------------------------- solids
def volume_and_edges(faces):
    v, edges = 0.0, {}
    for f in faces:
        f = [f[i] for i in range(len(f)) if i == 0 or f[i] != f[i - 1]]
        for k in range(1, len(f) - 1):
            v += float(np.dot(f[0], np.cross(f[k], f[k + 1]))) / 6
        for a, b in zip(f, f[1:] + f[:1]):
            a, b = tuple(np.round(a, 6)), tuple(np.round(b, 6))
            edges[a, b] = edges.get((a, b), 0) + 1
    return v, sum(1 for (a, b), n in edges.items() if edges.get((b, a), 0) != n)


L_SHAPE = [[0, 0], [10, 0], [10, 2], [2, 2], [2, 8], [0, 8]]


@pytest.mark.parametrize("it,vol", [
    (Item("a", "prism", "equipment", "a", pts=L_SHAPE, z0=1, z1=3), 64),
    (Item("b", "prism", "equipment", "b", pts=L_SHAPE[::-1], z0=1, z1=3), 64),
    (Item("c", "vcyl", "vessel", "c", x=1, y=1, r=1, z0=0, z1=2), 6.2),
    (Item("d", "sphere", "vessel", "d", x=1, y=1, z=5, r=1), 4.1),
    (Item("e", "run", "pipe", "e", path=[[0, 0, 1], [4, 0, 1], [4, 3, 1], [4, 3, 4]], od=0.4), 1.2),
    (Item("f", "pipe", "pipe", "f", x1=0, y1=0, x2=3, y2=4, z=1, od=0.4), 0.62),
    (Item("g", "valve", "valve", "g", x=0, y=0, z=1, lx=1, ly=2, lz=0.5), 1),
    (Item("h", "prism", "equipment", "h", pts=[[0, 0], [4, 4], [4, 0], [0, 4]], z0=0, z1=2), 16)])
def test_solids_are_closed_and_face_outwards(it, vol):
    s = K.Session(items=[it])
    v, bad = volume_and_edges(K.surface_mesh(s)[0]["faces"])
    assert v == pytest.approx(vol, rel=0.08) and v > 0
    assert it.kind == "prism" or bad == 0  # lids are triangulated with their own diagonals, walls match them


def test_box_model_and_writer_boxes_face_outwards(tmp_path):
    from fgsuite.core import model3d as M
    from fgsuite.core.model import Equipment, Obstacle, PipeRun, Project
    p = Project()
    p.equipment = [Equipment(tag="E", x=1, y=1, length=2, width=3, height=4)]
    p.pipe_runs = [PipeRun(x1=0, y1=0, z1=1, x2=5, y2=5, z2=1, od=0.5)]
    p.obstacles = [Obstacle(name="L", x=0, y=0, length=10, width=8, z0=1, z1=3, shape="prism",
                            rings=[[[q[0] / 10, q[1] / 8] for q in L_SHAPE]]),
                   Obstacle(name="S", x=0, y=0, length=2, width=2, z0=0, z1=2, shape="sphere")]
    M.write_3d_dxf(p, str(tmp_path / "m.dxf"))
    by = {}
    for e in ezdxf.readfile(tmp_path / "m.dxf").modelspace():
        by.setdefault(e.dxf.layer, []).append([tuple(v) for v in e.wcs_vertices()])
    assert volume_and_edges(by["D3D_EQUIPMENT"])[0] == pytest.approx(24)
    assert volume_and_edges(by["D3D_PIPES"])[0] == pytest.approx(math.pi * 0.0625 * math.sqrt(50), rel=0.05)
    assert volume_and_edges(by["D3D_OBSTRUCTIONS"])[0] == pytest.approx(64 + 4.1, rel=0.02)


def test_problem_items_are_found_and_repaired_in_one_click():
    s = K.Session(items=[Item("X", "prism", "equipment", "X", pts=[[0, 0], [4, 4], [4, 0], [0, 4]], z0=0, z1=2),
                         Item("F", "prism", "slab", "F", pts=[[0, 0], [4, 0], [4, 4]], z0=1, z1=1),
                         Item("N", "run", "pipe", "N", path=[[1, 1, 1], [1, 1, 1]], od=0.1),
                         Item("G", "vcyl", "vessel", "G", x=1, y=1, r=1, z1=2)])
    assert set(K.all_issues(s)) == {"X", "F", "N"}
    for i in list(s.items):
        K.repair_item(s, i)
    assert K.all_issues(s) == {}
    assert sum(abs(SG.area(i.pts)) for i in s.items if i.id.startswith("X")) == pytest.approx(8)


def test_box_points_match_the_mesh_and_diagonals_are_not_boxes():
    s = K.Session(items=[Item("B", "prism", "equipment", "B", pts=[[1, 2], [4, 2], [4, 7], [1, 7]], z0=0.5, z1=3),
                         Item("P", "run", "pipe", "P", path=[[0, 0, 1], [6, 0, 1]], od=0.4),
                         Item("D", "run", "pipe", "D", path=[[0, 0, 1], [6, 6, 1]], od=0.4),
                         Item("D2", "pipe", "pipe", "D2", x1=0, y1=0, x2=6, y2=6, z=1, od=0.4)])
    rows = {r[0]: r for r in K.box_rows(s) if r}
    mesh = {m["id"]: np.array([p for f in m["faces"] for p in f]) for m in K.surface_mesh(s)}
    for k in "BP":
        assert rows[k][1] == "Box"
        assert np.allclose(rows[k][2:5], mesh[k].min(0), atol=0.01) and np.allclose(rows[k][5:8], mesh[k].max(0), atol=0.01)
    assert rows["D"][1] == rows["D2"][1] == "use 3D DXF import"


def test_signature_follows_geometry_not_looks():
    s = K.Session(items=[Item("B", "prism", "equipment", "B", pts=[[1, 2], [4, 2], [4, 7]], z1=3)])
    a = K.signature(s)
    s.items[0].color = "#ff0000"
    assert K.signature(s) == a
    s.items[0].z1 = 4
    assert K.signature(s) != a


def test_old_sessions_still_load(tmp_path):
    s = K.Session.from_json({"name": "old", "items": [{"id": "A", "kind": "prism", "cls": "equipment", "name": "A",
                                                       "pts": [[0, 0], [1, 0], [1, 1]], "z1": 1}]})
    assert s.items[0].occlude and not s.items[0].lock and s.levels == []
    s.save(str(tmp_path / "s.json"))
    assert K.Session.load(str(tmp_path / "s.json")).items[0] == s.items[0]
