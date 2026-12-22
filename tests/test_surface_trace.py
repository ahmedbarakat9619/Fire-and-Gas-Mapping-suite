"""Surface tracing (web converter): planar graph, pick inside, snap, stacking, split, 3D export, server API.

Synthetic drawing only. Real drawings are optional: put them in tests/data_private/ (git-ignored) or point
FGS_PRIVATE_DRAWINGS to a folder; the tests that use them skip when they are missing.
"""
import json
import os
import time
import urllib.request
from pathlib import Path

import ezdxf
import numpy as np
import pytest

from fgsuite.core import cad_convert as K
from fgsuite.core import surface_graph as SG

# slab 20 x 12 m of loose LINEs; plinth A 3 x 2 and plinth B 2 x 2 (30 mm gap in its top edge) on it;
# a 2 x 1.5 m pit in the slab; an L-shaped building outside the slab; coordinates in mm, $INSUNITS = m (wrong)
SLAB = [(0, 0), (20000, 0), (20000, 12000), (0, 12000)]
PL_A = [(2000, 2000), (5000, 2000), (5000, 4000), (2000, 4000)]
PL_B = [(8000, 2000), (10000, 2000), (10000, 4000), (8000, 4000)]
PIT = [(14000, 7000), (16000, 7000), (16000, 8500), (14000, 8500)]
L_BLD = [(24000, 0), (32000, 0), (32000, 4000), (28000, 4000), (28000, 9000), (24000, 9000)]


def _lines(m, pts, layer, gap_edge=None, gap=30):
    n = len(pts)
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        if i == gap_edge:  # leave a gap in the middle of this edge
            mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            L = ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5
            ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
            m.add_line(a, (mx - ux * gap / 2, my - uy * gap / 2), dxfattribs={"layer": layer})
            m.add_line((mx + ux * gap / 2, my + uy * gap / 2), b, dxfattribs={"layer": layer})
        else:
            m.add_line(a, b, dxfattribs={"layer": layer})


def _drawing(path):
    doc = ezdxf.new("R2018")
    doc.header["$INSUNITS"] = 6
    m = doc.modelspace()
    for n in ("CONC", "EQUIP", "BUILDING", "TEXT", "GRID"):
        doc.layers.add(n)
    _lines(m, SLAB, "CONC")
    _lines(m, PL_A, "EQUIP")
    _lines(m, PL_B, "EQUIP", gap_edge=2)
    _lines(m, PIT, "CONC")
    _lines(m, L_BLD, "BUILDING")
    m.add_text("TOS 2500", dxfattribs={"layer": "TEXT", "height": 200}).set_placement((2500, 3000))
    m.add_text("EL +0.300", dxfattribs={"layer": "TEXT", "height": 200}).set_placement((8500, 3000))
    m.add_line((-2000, 6000), (34000, 6000), dxfattribs={"layer": "GRID"})  # grid line: annotation, not traced
    m.add_lwpolyline([(26000, 6000), (27000, 6000), (27000, 7000), (26000, 7000)], close=True,
                     dxfattribs={"layer": "EQUIP"})
    m.add_circle((30000, 8000), 600, dxfattribs={"layer": "EQUIP"})
    doc.saveas(path)
    return path


def _area_mm(pts):
    return abs(SG.area([(x / 1000, y / 1000) for x, y in pts]))


@pytest.fixture
def sess(tmp_path):
    s = K.open_drawing(_drawing(str(tmp_path / "trace.dxf")))
    assert s.settings["units"] == "mm"
    assert s.roles["GRID"] == "annotation"
    return s


def test_pick_inside_areas_and_gap(sess):
    g = K.build_trace_graph(sess)
    slab = g.pick(1.0, 1.0)
    assert abs(slab["area"] - _area_mm(SLAB)) <= 0.01 * _area_mm(SLAB)
    assert not slab["closures"]
    a = g.pick(3.0, 3.0)
    assert abs(a["area"] - _area_mm(PL_A)) <= 0.01 * _area_mm(PL_A) and len(a["pts"]) == 4
    b = g.pick(9.0, 3.0)  # plinth with the 30 mm gap
    assert abs(b["area"] - _area_mm(PL_B)) <= 0.01 * _area_mm(PL_B)
    assert len(b["closures"]) == 1 and abs(np.hypot(b["closures"][0][2] - b["closures"][0][0],
                                                    b["closures"][0][3] - b["closures"][0][1]) - 0.03) < 1e-3
    pit = g.pick(15.0, 8.0)
    assert abs(pit["area"] - 3.0) < 0.03
    lb = g.pick(25.0, 8.0)  # L building: concave outline kept, the annotation grid line does not cut it
    assert abs(lb["area"] - _area_mm(L_BLD)) <= 0.01 * _area_mm(L_BLD) and len(lb["pts"]) == 6
    assert g.pick(-5.0, -5.0) is None


def test_gap_larger_than_tolerance_is_not_closed(sess):
    g = K.build_trace_graph(sess, gap=0.02)
    b = g.pick(9.0, 3.0)
    assert b is None or b["area"] > 5  # the open plinth is not a closed area any more


def test_snap_priority_end_beats_nearest(sess):
    g = K.build_trace_graph(sess, purpose="snap")
    # 4 mm from the edge, 8 mm from the corner (2.000, 2.000) of plinth A
    s = g.snap_point(2.008 - 0.0, 2.004, r=0.012)
    assert s["kind"] == "end" and abs(s["x"] - 2.0) < 1e-6 and abs(s["y"] - 2.0) < 1e-6
    s = g.snap_point(3.0, 2.004, r=0.012)  # nothing but the edge (mid of A's bottom is at 3.5)
    assert s["kind"] == "near" and abs(s["y"] - 2.0) < 1e-6
    s = g.snap_point(3.5, 2.004, r=0.012)
    assert s["kind"] == "mid"
    # grid line (annotation) crosses the slab edge at (0, 6): a true intersection in the snap graph
    s = g.snap_point(0.003, 6.003, r=0.012)
    assert s["kind"] in ("int", "end")


def test_chains_follow_to_the_branch(sess):
    g = K.build_trace_graph(sess, purpose="snap")
    ch = g.chains(2.0, 2.0, 5.0, 2.0)  # along plinth A: 5,2 -> 5,4 -> 2,4 -> back to 2,2
    assert len(ch) == 1 and ch[0][-1] == [2.0, 2.0] and len(ch[0]) == 3


def _surf(i, pts, cls="equipment", z0=0.0, z1=1.0, parent="", mode="solid"):
    return K.Item(id=i, kind="prism", cls=cls, name=i, pts=[[x / 1000, y / 1000] for x, y in pts], z0=z0, z1=z1,
                  parent=parent, mode=mode)


def _stack(s):
    s.items = [_surf("SL", SLAB, "slab", 0, 0.2),
               _surf("PA", PL_A, z0=0, z1=0.5, parent="SL", mode="stack"),
               _surf("EQ", [(2500, 2500), (4500, 2500), (4500, 3500), (2500, 3500)], z0=0, z1=2.0, parent="PA",
                     mode="stack"),
               _surf("PB", PL_B, z0=0, z1=0.3, parent="SL", mode="stack"),
               _surf("PIT", PIT, "pit", z0=-1.2, z1=0, parent="SL", mode="hole"),
               _surf("BLD", L_BLD, "building", 0, 4.0)]
    return s


def test_stacked_heights_propagate(sess):
    s = _stack(sess)
    assert K.resolve_relations(s) == []
    by = {i.id: i for i in s.items}
    assert (by["PA"].z0, by["PA"].z1) == (0.2, 0.7)
    assert (by["EQ"].z0, by["EQ"].z1) == (0.7, 2.7)
    assert by["PIT"].z1 == 0.2 and by["PIT"].z0 == -1.2
    by["SL"].z1 = 0.35  # thicker slab: everything on it moves up, heights are kept
    K.resolve_relations(s)
    assert abs(by["PA"].z0 - 0.35) < 1e-9 and abs(by["PA"].z1 - 0.85) < 1e-9
    assert abs(by["EQ"].z0 - 0.85) < 1e-9 and abs(by["EQ"].z1 - 2.85) < 1e-9
    assert abs(by["PIT"].z1 - 0.35) < 1e-9
    by["SL"].parent, by["SL"].mode = "EQ", "stack"  # circular link is cut, not followed forever
    w = K.resolve_relations(s)
    assert w and any("circular" in x for x in w)


def test_split_areas_sum_to_original(sess):
    pts = [[x / 1000, y / 1000] for x, y in L_BLD]
    pcs = SG.split_polygon(pts, (20.0, 6.0), (40.0, 6.0))  # cuts the upright of the L
    assert len(pcs) == 2
    assert abs(sum(abs(SG.area(p)) for p in pcs) - abs(SG.area(pts))) < 1e-6
    pcs = SG.split_polygon(pts, (30.0, -5.0), (30.0, 20.0))  # vertical cut of the foot
    assert len(pcs) == 2 and abs(sum(abs(SG.area(p)) for p in pcs) - abs(SG.area(pts))) < 1e-6
    assert SG.split_polygon(pts, (0.0, 50.0), (1.0, 50.0)) == []  # misses the outline
    s = sess
    s.items = [_surf("BLD", L_BLD, "building", 0, 4.0),
               _surf("RF", [(25000, 5000), (27000, 5000), (27000, 6000), (25000, 6000)], "roof", 0, 0.3, "BLD", "stack")]
    K.split_item(s, s.items[0], SG.split_polygon(s.items[0].pts, (20.0, 3.0), (40.0, 3.0)))
    assert [i.id for i in s.items[:2]] == ["BLD", "BLD-1"]
    assert abs(sum(abs(SG.area(i.pts)) for i in s.items[:2]) - abs(SG.area(pts))) < 1e-6
    roof = s.items[-1]
    assert roof.parent == "BLD-1" and SG.inside_poly(roof.pts, next(i for i in s.items if i.id == roof.parent).pts)


def test_triangulate_with_holes():
    outer = [(0, 0), (10, 0), (10, 6), (0, 6)]
    holes = [[(1, 1), (3, 1), (3, 2), (1, 2)], [(6, 3), (8, 3), (8, 5), (6, 5)]]
    tris = SG.triangulate(outer, holes)
    assert len(tris) == 4 + 8 + 2 * 2 - 2
    assert abs(sum(abs(SG.area(t)) for t in tris) - (60 - 2 - 4)) < 1e-9


def _report(s):
    from fgsuite.core.solids import mesh_report
    return {m["id"]: mesh_report(m["faces"]) for m in K.surface_mesh(s)}


def test_3d_dxf_every_surface_is_a_closed_solid(sess, tmp_path):
    s = _stack(sess)
    res = K.write_3d(s, str(tmp_path / "m3d.dxf"))
    assert res["ok"], res
    mesh = {m["id"]: m["faces"] for m in K.surface_mesh(s)}
    assert res["faces"] == sum(len(f) for f in mesh.values()) and res["items"] == 6
    d = ezdxf.readfile(str(tmp_path / "m3d.dxf"))
    assert len([e for e in d.modelspace() if e.dxftype() == "3DFACE"]) == res["faces"]
    rep = _report(s)
    assert all(r["closed"] and not r["degenerate"] for r in rep.values()), rep
    by = {i.id: i for i in s.items}
    vol = lambda i: abs(SG.area(by[i].pts)) * (by[i].z1 - by[i].z0)  # noqa: E731
    for i in ("PA", "EQ", "PB", "BLD"):       # stacked items have their own bottom
        assert abs(rep[i]["volume"] - vol(i)) < 1e-6
    assert abs(rep["SL"]["volume"] - (240 - 3.0) * 0.2) < 1e-6      # the pit goes through the whole slab
    # the pit is deeper than the slab: a tray with a floor and walls of its own, the pit itself stays open
    assert rep["PIT"]["volume"] > 3.0 * K.PIT_SKIN
    zs = [p[2] for f in mesh["PIT"] for p in f]
    assert abs(min(zs) - (-1.2 - K.PIT_SKIN)) < 1e-9 and abs(max(zs) - 0.0) < 1e-9


def test_shallow_pit_keeps_the_bottom_of_its_slab(sess):
    s = sess
    s.items = [_surf("SL", SLAB, "slab", 0, 1.0), _surf("P", PIT, "pit", z0=0.4, z1=1, parent="SL", mode="hole")]
    K.resolve_relations(s)
    rep = _report(s)
    a, b = abs(SG.area(s.items[0].pts)), abs(SG.area(s.items[1].pts))
    assert rep["SL"]["closed"] and rep["P"]["closed"]
    assert abs(rep["SL"]["volume"] + rep["P"]["volume"] - (a - b * 0.6)) < 1e-6     # exactly the pit is missing


def test_raise_mode_cuts_parent_and_fills_it_with_its_own_solid(sess):
    s = sess
    s.items = [_surf("SL", SLAB, "slab", 0, 0.5),
               _surf("LOW", [(12000, 1000), (18000, 1000), (18000, 4000), (12000, 4000)], "slab", 0, 0.2, "SL", "raise")]
    K.resolve_relations(s)
    mesh = {m["id"]: m["faces"] for m in K.surface_mesh(s)}
    top = sum(abs(SG.area([(p[0], p[1]) for p in f])) for f in mesh["SL"] if all(abs(p[2] - 0.5) < 1e-9 for p in f))
    assert abs(top - (240 - 18)) < 1e-6  # parent lid has the lowered part cut out
    rep = _report(s)
    assert rep["SL"]["closed"] and rep["LOW"]["closed"]
    assert abs(rep["SL"]["volume"] - (240 - 18) * 0.5) < 1e-6 and abs(rep["LOW"]["volume"] - 18 * 0.2) < 1e-6


def test_box_rows_list_non_rect_for_3d_import(sess):
    s = _stack(sess)
    rows = K.box_rows(s)
    flat = [r for r in rows if r]
    hdr = next(i for i, r in enumerate(flat) if str(r[0]).startswith("USE 3D DXF IMPORT"))
    boxes = {r[0] for r in flat[1:hdr]}
    d3 = {r[0]: r for r in flat[hdr + 1:]}
    assert {"PA", "EQ", "PB"} <= boxes
    assert set(d3) == {"SL", "PIT", "BLD"}  # slab has a pit cut out, pit is an opening, L is not a box
    assert all(r[1] == "use 3D DXF import" for r in d3.values())


def test_candidates_not_exported_and_suggest_keeps_traced(sess, tmp_path):
    s = sess
    K.set_window_local(s, -3, -3, 35, 14)
    s.items = [_surf("SL", SLAB, "slab", 0, 0.2)]
    res = K.suggest(s)
    assert res["candidates"] > 0
    assert s.items[0].id == "SL" and not s.items[0].candidate
    assert all(i.candidate for i in s.items[1:])
    out = K.export_all(s, str(tmp_path / "out"))
    assert out["ok"] and out["checks"]["3d"]["items"] == 1


def test_old_session_json_loads(tmp_path):
    old = {"source": "x.dxf", "name": "old", "settings": {"units": "mm"}, "roles": {},
           "defaults": {"pipe_cl_z": 1.0, "equipment_h": 2.5},
           "items": [{"id": "EQ001", "kind": "prism", "cls": "equipment", "name": "EQ001", "layer": "E", "include": True,
                      "note": "", "x1": 0, "y1": 0, "x2": 0, "y2": 0, "z": 0, "od": 0, "nps": "", "x": 0, "y": 0,
                      "lx": 0, "ly": 0, "lz": 0, "r": 0, "z0": 0, "z1": 2.5, "pts": [[0, 0], [2, 0], [2, 1], [0, 1]]},
                     {"id": "P001", "kind": "pipe", "cls": "pipe", "name": "P001", "x1": 0, "y1": 5, "x2": 6, "y2": 5,
                      "z": 1.2, "od": 0.1143, "nps": '4"'}],
           "leaks": [{"tag": "LS-01", "x": 1, "y": 5, "z": 1.2, "kind": "user", "confirmed": True, "note": ""}]}
    p = tmp_path / "old_session.json"
    p.write_text(json.dumps(old))
    s = K.Session.load(str(p))
    it = s.items[0]
    assert it.mode == "solid" and it.parent == "" and it.candidate is False and it.closures == []
    assert s.d().trace_snap == 0.01 and s.d().trace_gap == 0.05
    assert K.resolve_relations(s) == []
    assert len(K.surface_mesh(s)) == 2


def test_pick_inside_30k_segments_under_1s():
    rng = np.random.default_rng(7)
    segs = []
    for i in range(75):            # 75 x 100 small rooms = 7500 rectangles = 30 000 segments
        for j in range(100):
            x, y = i * 1.0, j * 1.0
            w, h = 0.6 + 0.3 * rng.random(), 0.6 + 0.3 * rng.random()
            segs += [[x, y, x + w, y], [x + w, y, x + w, y + h], [x + w, y + h, x, y + h], [x, y + h, x, y]]
    t = time.time()
    g = SG.PlanarGraph(segs, snap=0.01, gap=0.05)
    build = time.time() - t
    assert g.n_input == 30000
    worst = 0.0
    for _ in range(25):
        x, y = rng.uniform(0, 75), rng.uniform(0, 100)
        t = time.time()
        g.pick(x, y)
        worst = max(worst, time.time() - t)
    assert worst < 1.0, worst
    assert build < 30, build  # informative ceiling only (CI machines vary)


def test_level_text_and_entity_pick(sess):
    s = sess
    hit = K.text_at(s, 2.6, 3.08, 0.3)
    assert hit["level"]["kind"] == "tos" and abs(hit["level"]["value"] - 2.5) < 1e-9
    hit = K.text_at(s, 8.6, 3.08, 0.3)
    assert hit["level"]["kind"] == "el" and abs(hit["level"]["value"] - 0.3) < 1e-9
    e = K.pick_entity(s, 26.0, 6.5, 0.05)
    assert e and len(e["pts"]) == 4 and abs(abs(SG.area(e["pts"])) - 1.0) < 1e-6
    c = K.pick_entity(s, 30.6, 8.0, 0.05)
    assert c and abs(c["circle"][2] - 0.6) < 1e-6
    assert K.pick_entity(s, 15.0, 15.0, 0.05) is None


def test_pipe_from_edges():
    segs = [[0, 0.0, 10, 0.0], [0, 0.1143, 4, 0.1143], [4, 0.1143, 10, 0.1143], [12, 0, 12, 5]]
    g = SG.PlanarGraph(segs)
    r = SG.pipe_from_edges(g, (3.0, 0.001), (7.0, 0.113), 0.02)
    assert abs(r["od"] - 0.1143) < 1e-6 and abs(r["y1"] - 0.05715) < 1e-4 and r["length"] == 10.0
    assert "error" in SG.pipe_from_edges(g, (3.0, 0.001), (12.0, 2.0), 0.02)  # not parallel


def test_server_trace_api(tmp_path):
    from fgsuite.web.server import serve
    dxf = _drawing(str(tmp_path / "trace.dxf"))
    srv, st, url = serve(port=8831, workdir=str(tmp_path / "work"), open_browser=False, block=False)

    def post(p, d):
        r = urllib.request.Request(url + p.lstrip("/"), data=json.dumps(d).encode(), method="POST")
        return json.loads(urllib.request.urlopen(r).read())
    try:
        page = urllib.request.urlopen(url + "draw").read().decode()
        assert "Pick inside" in page and "webgl" in page and "/api/shutdown" in page
        assert "https://" not in page.split("<script>")[1]  # no CDN / external script
        post("/api/open", {"path": dxf})
        post("/api/window", {"x0": -3, "y0": -3, "x1": 35, "y1": 14})
        g = post("/api/trace/build", {})
        assert g["stats"]["faces"] >= 5 and g["stats"]["closures"] >= 1
        f = post("/api/trace/pick", {"x": 9.0, "y": 3.0})["face"]
        assert abs(f["area"] - 4.0) < 0.04 and f["closures"]
        sn = post("/api/trace/snap", {"x": 2.006, "y": 2.003, "r": 0.012})
        assert sn["snap"]["kind"] == "end"
        assert post("/api/trace/chains", {"a": [2, 2], "b": [5, 2]})["chains"]
        assert post("/api/trace/entity", {"x": 26.0, "y": 6.5, "r": 0.05})["entity"]["pts"]
        assert post("/api/text_at", {"x": 2.6, "y": 3.08, "r": 0.3})["hit"]["level"]["value"] == 2.5
        slab = post("/api/trace/pick", {"x": 1.0, "y": 1.0})["face"]
        items = [{"id": "SL001", "kind": "prism", "cls": "slab", "name": "SL001", "pts": slab["pts"], "z0": 0, "z1": 0.2},
                 {"id": "EQ001", "kind": "prism", "cls": "equipment", "name": "EQ001", "pts": f["pts"], "z0": 0,
                  "z1": 1.0, "parent": "SL001", "mode": "stack", "closures": f["closures"]}]
        s = post("/api/items", {"items": items})
        eq = next(i for i in s["items"] if i["id"] == "EQ001")
        assert eq["z0"] == 0.2 and eq["z1"] == 1.2 and s["warnings"] == []
        m = json.loads(urllib.request.urlopen(url + "api/mesh").read())
        assert len(m["items"]) == 2 and all(len(x["tri"]) % 9 == 0 for x in m["items"])
        s = post("/api/trace/split", {"id": "SL001", "a": [11, -1], "b": [11, 13]})
        assert sum(1 for i in s["items"] if i["cls"] == "slab") == 2
        pe = post("/api/trace/pipe_edges", {"p1": [3, 2.001], "p2": [3, 3.999], "r": 0.02})["pipe"]
        assert "error" in pe or pe["od"] > 0  # two plinth edges 2 m apart: measured, no NPS match
        s = post("/api/suggest", {})
        assert any(i["id"] == "EQ001" and not i["candidate"] for i in s["items"])
        s = post("/api/export", {})
        assert s["export"]["ok"]
        r = post("/api/shutdown", {})
        assert r["ok"]
        time.sleep(0.5)
        with pytest.raises(Exception):
            urllib.request.urlopen(url + "api/state", timeout=2)
        assert os.path.exists(os.path.join(st.out_dir, "trace_session.json"))
    finally:
        srv.server_close()


# ---------------------------------------------------------------------------- real drawings (optional, private)
def _private_drawing(name):
    d = Path(os.environ.get("FGS_PRIVATE_DRAWINGS", Path(__file__).parent / "data_private"))
    for cand in (d / f"{name}.dxf", d / f"{name.replace('VR', 'Valve_Room_')}.dxf"):
        if cand.exists():
            return str(cand)
    pytest.skip(f"private drawing {name} not available")


@pytest.mark.parametrize("name,window,origin", [
    ("VR2", [4724, 1602, 40295, 32798], (11377, 4560)),
    ("VR3", [2727, -2777, 29575, 16612], (5108, 1548)),
])
def test_real_drawing_trace(name, window, origin, tmp_path):
    s = K.open_drawing(_private_drawing(name))
    assert s.settings["units"] == "mm"
    sc = 0.001
    K.set_window_local(s, window[0] * sc, window[1] * sc, window[2] * sc, window[3] * sc)
    K.set_origin_local(s, origin[0] * sc, origin[1] * sc)
    t = time.time()
    g = K.build_trace_graph(s)
    assert time.time() - t < 10
    assert g.stats()["faces"] > 20
    found = []
    rng = np.random.default_rng(3)
    for _ in range(40):
        f = g.pick(rng.uniform(0, 25), rng.uniform(0, 15))
        if f and f["area"] > 0.5:
            found.append(f)
    assert found
    s.items = [K.Item(id=f"S{k}", kind="prism", cls="custom", name=f"S{k}", pts=f["pts"], z0=0, z1=1.0)
               for k, f in enumerate(found[:10])]
    res = K.export_all(s, str(tmp_path / "out"))
    assert res["ok"], res["checks"]


def test_second_copy_never_shares_a_busy_port(tmp_path):
    """An older copy still listening on the port must not answer for the new one (Windows SO_REUSEADDR trap)."""
    from fgsuite.web.server import serve
    a, _, url_a = serve(port=8851, workdir=str(tmp_path / "a"), open_browser=False, block=False)
    try:
        b, _, url_b = serve(port=8851, workdir=str(tmp_path / "b"), open_browser=False, block=False)
        try:
            assert url_a != url_b
            assert a.server_address[1] != b.server_address[1]
        finally:
            b.shutdown(); b.server_close()
    finally:
        a.shutdown(); a.server_close()
