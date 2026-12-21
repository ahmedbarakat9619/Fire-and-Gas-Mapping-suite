"""General shapes and piping: runs with elbows / risers, pipe tracing through bends and fittings, centre lines,
shape fitting, move / rotate / convert, 3D mesh and Detect3D rows.

Synthetic drawing only; the real-drawing check skips when the private drawings are missing
(tests/data_private/ or FGS_PRIVATE_DRAWINGS).
"""
import math
import os
from pathlib import Path

import ezdxf
import numpy as np
import pytest

from fgsuite.core import cad_convert as K
from fgsuite.core import shapes as SH

OD = 324.0      # mm (12")
R_CL = 971.0    # elbow centre-line radius, like the real drawings (outer 1133 / inner 809)


def _piping_drawing(path):
    """12" pipe with a centre line: west leg (valve gap) -> ARC elbow -> north leg -> mitred corner -> east leg
    ending on a tee into a header; a 2" single-line drain (LWPOLYLINE with a bulge-free corner) elsewhere."""
    doc = ezdxf.new("R2018")
    doc.header["$INSUNITS"] = 4
    m = doc.modelspace()
    for n in ("PIPING", "PIPE_CL", "DRAIN"):
        doc.layers.add(n)
    r = OD / 2
    a = {"layer": "PIPING"}
    # leg 1 along y = 0 from x = 0 to 6000, valve gap 2500..2900 (valve body drawn wider)
    for y in (-r, r):
        m.add_line((0, y), (2500, y), dxfattribs=a)
        m.add_line((2900, y), (6000, y), dxfattribs=a)
    m.add_lwpolyline([(2500, -300), (2900, -300), (2900, 300), (2500, 300)], close=True, dxfattribs=a)
    m.add_line((0, 0), (6000, 0), dxfattribs={"layer": "PIPE_CL"})
    # ARC elbow: centre (6000, R_CL), turning north
    m.add_arc((6000, R_CL), R_CL + r, 270, 360, dxfattribs=a)
    m.add_arc((6000, R_CL), R_CL - r, 270, 360, dxfattribs=a)
    xL = 6000 + R_CL
    # leg 2 north from y = R_CL to 7000, mitred corner turning west -> no: turning east
    m.add_line((xL - r, R_CL), (xL - r, 7000 + r), dxfattribs=a)
    m.add_line((xL + r, R_CL), (xL + r, 7000 - r), dxfattribs=a)
    # leg 3 east along y = 7000 to x = 12000 where it meets a north-south header (tee)
    m.add_line((xL - r, 7000 + r), (12000 - r, 7000 + r), dxfattribs=a)
    m.add_line((xL + r, 7000 - r), (12000 - r, 7000 - r), dxfattribs=a)
    m.add_line((12000 - r, 4000), (12000 - r, 7000 - r), dxfattribs=a)
    m.add_line((12000 - r, 7000 + r), (12000 - r, 10000), dxfattribs=a)
    m.add_line((12000 + r, 4000), (12000 + r, 10000), dxfattribs=a)
    # single-line drain
    m.add_lwpolyline([(0, -3000), (4000, -3000), (4000, -5000), (7000, -5000)], dxfattribs={"layer": "DRAIN"})
    doc.saveas(path)
    return path


@pytest.fixture
def psess(tmp_path):
    s = K.open_drawing(_piping_drawing(str(tmp_path / "piping.dxf")))
    assert s.settings["units"] == "mm"
    return s


def test_trace_pipe_follows_arc_elbow_mitre_and_valve(psess):
    g = K.build_trace_graph(psess, purpose="snap")
    for click in [(1.0, OD / 2000), (1.0, 0.0), (6.0 + R_CL / 1000 + OD / 2000, 3.0), (9.0, 7.0 - OD / 2000)]:
        r = SH.trace_pipe(g, *click, 0.05)
        assert "error" not in r, (click, r)
        assert abs(r["od"] - OD / 1000) < 0.01, (click, r["od"])
        P = np.array(r["path"])
        # starts at the west end, ends at the tee on the header centre line
        ends = sorted([tuple(P[0]), tuple(P[-1])])
        assert abs(ends[0][0] - 0.0) < 0.05 and abs(ends[0][1]) < 0.05, ends
        assert abs(ends[1][0] - 12.0) < 0.05 and abs(ends[1][1] - 7.0) < 0.05, ends
        L = 6.0 + math.pi / 2 * R_CL / 1000 + (7.0 - R_CL / 1000) + (12.0 - 6.0 - R_CL / 1000)
        assert abs(r["length"] - L) < 0.25, (r["length"], L)
        assert len(r["gaps"]) == 1 and abs(r["gaps"][0]["x"] - 2.7) < 0.15
        assert any(b.get("end_tee") for b in r["branches"])


def test_centreline_chain(psess):
    g = K.build_trace_graph(psess, purpose="snap")
    r = SH.centreline_chain(g, 2.0, -3.0, 0.05)
    assert r["path"] == [[0.0, -3.0], [4.0, -3.0], [4.0, -5.0], [7.0, -5.0]]
    assert abs(r["length"] - 9.0) < 1e-6


def test_fillet_and_tube_mesh_closed():
    p = SH.fillet_path([(0, 0, 1), (5, 0, 1), (5, 4, 1), (5, 4, 6)], 0.5)
    # each corner replaced by an arc of radius 0.5: length = straight parts + 2 quarter arcs
    L = (5 - 0.5) + (4 - 1.0) + (5 - 0.5) + 2 * math.pi / 2 * 0.5
    assert abs(SH.path_length(p) - L) < 0.01
    F = []
    SH.tube_faces(p, 0.1, F, n=12)
    # every ring vertex lies at distance r from the centre line (mitred rings stretch only along the bisector)
    pts = np.array([v for f in F for v in f])
    assert len(F) == 12 * (len(p) - 1) + 2 * 12
    assert pts[:, 2].min() > 0.89 and pts[:, 2].max() < 6.01


def test_fit_shapes_and_convert():
    sq = [(0, 0), (4, 0), (4, 1), (0, 1)]
    assert SH.fit_shape(sq, "vcyl", 0, 2) == {"kind": "vcyl", "x": 2.0, "y": 0.5, "r": 0.5, "z0": 0, "z1": 2}
    h = SH.fit_shape(sq, "hcyl", 0.2, 1)
    assert h["kind"] == "run" and h["od"] == 1.0 and h["path"] == [[0.0, 0.5, 0.7], [4.0, 0.5, 0.7]]
    sp = SH.fit_shape([(1 + math.cos(t), 1 + math.sin(t)) for t in np.linspace(0, 2 * math.pi, 40)], "sphere", 0, 9)
    assert abs(sp["r"] - 1) < 0.01 and abs(sp["z"] - 1) < 0.01
    # rotated rectangle -> min-area rectangle finds its true size
    a = math.radians(30)
    rot = [(x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)) for x, y in sq]
    cx, cy, ang, L, W = SH.min_area_rect(rot)
    assert abs(L - 4) < 1e-6 and abs(W - 1) < 1e-6 and abs(math.degrees(ang) % 180 - 30) < 1e-6
    it = K.Item(id="A", kind="prism", cls="vessel", name="V-1", pts=[list(p) for p in sq], z0=0.5, z1=1.5)
    K.convert_item(it, "hcyl")
    assert it.kind == "run" and it.od == 1.0 and it.path[0][2] == 1.0 and it.pts == []
    K.convert_item(it, "prism")
    assert it.kind == "prism" and abs(it.z0 - 0.5) < 1e-6 and abs(it.z1 - 1.5) < 1e-6


def test_run_mesh_rows_layers_move_rotate(tmp_path, psess):
    s = psess
    s.items = [
        K.Item(id="R1", kind="run", cls="pipe", name="L-101", od=0.324, bend=0.971,
               path=[[0, 0, 1.0], [6, 0, 1.0], [6, 5, 1.0], [6, 5, 4.0], [8, 7, 5.0]]),
        K.Item(id="S1", kind="sphere", cls="Spheres", name="SPH-1", x=3, y=3, z=2, r=1),
        K.Item(id="P1", kind="prism", cls="my rack", name="RACK", pts=[[0, 0], [2, 0], [2, 1], [0, 1]], z0=0, z1=3),
        K.Item(id="R2", kind="run", cls="pipe", name="on rack", od=0.2, path=[[0.2, 0.5, 0], [1.8, 0.5, 0]],
               parent="P1", mode="stack"),
    ]
    K.resolve_relations(s)
    assert abs(s.items[3].path[0][2] - 3.1) < 1e-6  # rests on the rack top
    mesh = {m["id"]: m for m in K.surface_mesh(s)}
    assert set(mesh) == {"R1", "S1", "P1", "R2"}
    assert mesh["S1"]["layer"] == "D3D_SPHERES" and mesh["P1"]["layer"] == "D3D_MY_RACK"
    rows = K.box_rows(s)
    names = [r[0] for r in rows if r]
    assert "L-101-1" in names and "L-101-3" in names  # horizontal legs
    riser = [r for r in rows if r and r[0] == "L-101-3"][0]
    assert riser[1] == "Cylinder" and riser[9] == 3.0
    assert any(r and r[0] == "L-101-4" and r[1] == "use 3D DXF import" for r in rows)  # sloped leg
    assert any(r and r[0] == "SPH-1" and r[1] == "use 3D DXF import" for r in rows)
    res = K.export_all(s, str(tmp_path / "out"))
    assert res["ok"], res["checks"]
    d = ezdxf.readfile(res["files"]["3d_dxf"])
    assert {"D3D_SPHERES", "D3D_MY_RACK", "D3D_PIPES"} <= {l.dxf.name for l in d.layers}
    # move / rotate
    it = s.items[0]
    K.move_item(it, 1, 2, 0.5)
    assert it.path[0] == [1, 2, 1.5]
    K.rotate_item(it, 90, 1, 2)
    assert it.path[1] == [1.0, 8.0, 1.5]
    fp = it.footprint()
    assert len(fp) > 4
    # session round trip keeps the new fields
    p = s.save(str(tmp_path / "s.json"))
    s2 = K.Session.load(p)
    assert s2.items[0].path == it.path and s2.items[0].bend == 0.971 and s2.items[1].kind == "sphere"


# ---------------------------------------------------------------------------- real drawing (optional, private)
def _private_drawing(name):
    d = Path(os.environ.get("FGS_PRIVATE_DRAWINGS", Path(__file__).parent / "data_private"))
    for cand in (d / f"{name}.dxf", d / f"{name.replace('VR', 'Valve_Room_')}.dxf"):
        if cand.exists():
            return str(cand)
    pytest.skip(f"private drawing {name} not available")


def test_real_drawing_pipe_trace_through_elbows():
    s = K.open_drawing(_private_drawing("VR2"))
    K.set_window_local(s, 4.724, 1.602, 40.295, 32.798)
    K.set_origin_local(s, 11.377, 4.560)
    g = K.build_trace_graph(s, purpose="snap")
    doc = ezdxf.readfile(s.source)
    tf = s.cad_settings().transform()
    arcs = [e for e in doc.modelspace().query("ARC") if abs(e.dxf.radius - 1133) < 5]
    assert arcs
    for a in arcs:
        c, sa, ea = a.dxf.center, a.dxf.start_angle, a.dxf.end_angle
        ea = ea + 360 if ea < sa else ea
        m = math.radians((sa + ea) / 2)
        x, y = tf.to_local(c.x + a.dxf.radius * math.cos(m), c.y + a.dxf.radius * math.sin(m))
        r = SH.trace_pipe(g, x, y, 0.05)
        assert "error" not in r
        assert abs(r["od"] - 0.3238) < 0.01
        assert r["length"] > 20  # the whole header, through its elbows and valves


# ---------------------------------------------------------------------------- robustness of the drawing tools
def _walls_and_symbols(path):
    """A room with 2.0 m thick double-line walls, a valve diamond and a hand-wheel circle next to a 6" pipe."""
    doc = ezdxf.new("R2018")
    doc.header["$INSUNITS"] = 4
    m = doc.modelspace()
    for y in (0, 2000):                       # wall: two long lines 2 m apart (not a pipe)
        m.add_line((0, y), (20000, y))
    r = 168.3 / 2                             # 6" pipe with a centre line
    for y in (6000 - r, 6000 + r):
        m.add_line((0, y), (8000, y))
    m.add_line((0, 6000), (8000, 6000))
    m.add_lwpolyline([(10000, 6000), (10300, 6300), (10600, 6000), (10300, 5700)], close=True)  # diamond
    m.add_circle((12000, 6000), 400)
    doc.saveas(path)
    return path


def test_trace_pipe_refuses_walls_and_symbols(tmp_path):
    s = K.open_drawing(_walls_and_symbols(str(tmp_path / "w.dxf")))
    g = K.build_trace_graph(s, purpose="snap")
    assert "error" in SH.trace_pipe(g, 10.0, 0.0, 0.05)        # wall line: 2 m "pipe" is refused
    assert "error" in SH.trace_pipe(g, 10.15, 6.15, 0.05)      # valve diamond edge
    r = SH.trace_pipe(g, 4.0, 6.0 + 0.1683 / 2, 0.05)          # the real pipe still traces
    assert "error" not in r and abs(r["od"] - 0.1683) < 0.005 and abs(r["length"] - 8.0) < 0.1
    assert SH.standard_od(0.3239) == 0.3239 and SH.standard_od(0.3048) and SH.standard_od(1.9) is None


def test_walk_chains_never_go_back():
    from fgsuite.core import surface_graph as SG
    # a straight line split by a cross line in the middle: walking from (0,0) to the far corner (10,0) must not
    # offer the way back along the same line, and a chain stops on a point already walked
    segs = np.array([[0, 0, 10, 0], [5, -1, 5, 1], [10, 0, 10, 5], [10, 5, 0, 5], [0, 5, 0, 0]], float)
    g = SG.PlanarGraph(segs, snap=0.01, gap=0.0, close_gaps=False)
    ch = g.chains(0, 0, 10, 0)
    assert ch and all(not (abs(c[0][0] - 5) < 1e-6 and abs(c[0][1]) < 1e-6) for c in ch)
    ch = g.chains(0, 0, 10, 0, avoid=[[0, 0], [10, 0]])
    assert ch[0][-1] == [0.0, 0.0] or ch[0][-1] == [0, 0]


def test_convert_keeps_traced_outline():
    s = K.Session(source="x.dxf")
    L = [[0, 0], [4, 0], [4, 1], [3, 1], [3, 3], [0, 3]]
    it = K.Item(id="A", kind="prism", cls="equipment", name="A", pts=[list(p) for p in L], z0=0.5, z1=2.5)
    K.convert_item(it, "vcyl")
    assert it.kind == "vcyl" and it.outline == L
    K.move_item(it, 1, 2)
    K.convert_item(it, "prism")
    assert it.kind == "prism" and it.pts == [[p[0] + 1, p[1] + 2] for p in L]
    assert abs(it.z0 - 0.5) < 1e-9 and abs(it.z1 - 2.5) < 1e-9
