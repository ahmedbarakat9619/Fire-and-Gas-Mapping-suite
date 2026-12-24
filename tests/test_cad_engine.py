"""Drawing engine (units, geometry, tracing, selection, editing, doctor) on synthetic drawings - no private files."""
import copy
import math
import time

import ezdxf
import numpy as np
import pytest

from fgsuite.core import cad as C
from fgsuite.core import cad_convert as K
from fgsuite.core import doctor as D
from fgsuite.core import edit_ops as E
from fgsuite.core import geom_ops as G
from fgsuite.core import numbers as N
from fgsuite.core import surface_graph as SG
from fgsuite.core import tolerances as TL
from fgsuite.core import trace_ops as T
from fgsuite.core import type_registry as R
from fgsuite.core.cad_select import Selector
from fgsuite.core.spatial import BoxTree


def sq(x, y, w, h):
    return [[x, y], [x + w, y], [x + w, y + h], [x, y + h]]


def segs(*rings):
    return [[*r[i], *r[(i + 1) % len(r)]] for r in rings for i in range(len(r))]


def prism(i, pts, z0=0.0, z1=3.0, **k):
    return K.Item(id=i, kind="prism", cls="building", name=i, pts=pts, z0=z0, z1=z1, **k)


def ref(i, pts, **k):
    return K.Item(id=i, kind="ref", cls="reference", name=i, path=[[*p, 0.0] for p in pts], **k)


def session(*its, **k):
    return K.Session(items=list(its), **k)


def plan(it):
    return abs(SG.area(it.pts)) - sum(abs(SG.area(h)) for h in it.holes)


def volume(s):
    return sum(plan(i) * (i.z1 - i.z0) for i in s.items if i.kind == "prism")


def mesh_volume(s):
    v = 0.0
    for m in K.surface_mesh(s):
        for f in m["faces"]:
            for k in range(1, len(f) - 1):
                a, b, c = np.array(f[0], float), np.array(f[k], float), np.array(f[k + 1], float)
                v += float(np.dot(a, np.cross(b, c))) / 6
    return v


# ============================================================================ numbers
@pytest.mark.parametrize("text,value", [
    ("2500mm", 2.5), ("2.5m", 2.5), ("8ft", 2.4384), ("12in", 0.3048), ("3.2+0.45", 3.65), ("3,2+0,45", 3.65),
    ("2.5m+300mm", 2.8), ("(1+2)*3", 9), ("2*1500mm", 3), ("12ft/3", 1.2192), ('1-1/2"', 0.0381), ("8'6\"", 2.5908),
    ("-3+1", -2), ("1,250.5", 1250.5), ("٢٫٥+١", 3.5), ("2,5", 2.5)])
def test_length_arithmetic(text, value):
    assert N.parse_length(text) == pytest.approx(value, abs=1e-9)


@pytest.mark.parametrize("text", ["", "abc", "2m*3m", "3/0", "(1", "1//2", "3.2+", "__import__('os')"])
def test_length_refuses_nonsense(text):
    with pytest.raises(ValueError):
        N.parse_length(text)


def test_default_unit_goes_to_plain_numbers_only():
    assert N.parse_length("500+1m", "mm") == pytest.approx(1.5)
    assert N.parse_number("360/8") == 45
    with pytest.raises(ValueError):
        N.parse_number("45m")


def test_tolerances_are_sane():
    assert TL.pick_radius(1) == 6 and TL.pick_radius(99) == 10
    assert TL.WORLD["coincident"] < TL.WORLD["snap"] < TL.WORLD["gap"] < TL.WORLD["gap_search"]


# ============================================================================ spatial index
def test_box_tree_equals_brute_force():
    rng = np.random.default_rng(4)
    a = rng.uniform(0, 100, (5000, 2))
    B = np.hstack([a, a + rng.uniform(0, 3, (5000, 2))])
    t = BoxTree(B)
    for q in rng.uniform(0, 100, (50, 2)):
        w = np.array([*q, *(q + 4)])
        m = (B[:, 0] <= w[2]) & (B[:, 2] >= w[0]) & (B[:, 1] <= w[3]) & (B[:, 3] >= w[1])
        assert t.query(*w).tolist() == np.nonzero(m)[0].tolist()
    assert BoxTree([]).query(0, 0, 1, 1).tolist() == []


# ============================================================================ geometry
def test_bulge_arcs():
    half = G.flatten([(0, 0, 1), (2, 0, 0)], tol=1e-5)
    assert min(p[1] for p in half) == pytest.approx(-1, abs=1e-4)       # + = counter-clockwise: below a -> b
    assert G.bulge_3pt((0, 0), (2, 0), (1, -1)) == pytest.approx(1)
    assert G.bulge_3pt((0, 0), (2, 0), (1, 0)) == 0
    assert G.bulge_tangent((0, -1), (0, 0), (2, 0)) == pytest.approx(1)
    assert G.end_direction([(0, 0, 1), (2, 0, 0)]) == pytest.approx((0, 1))
    c = [[0, 0, .5], [1, 0, 0], [1, 1, .2]]
    assert SG.area(G.flatten(G.reverse(c, True), True)) == pytest.approx(-SG.area(G.flatten(c, True)))


def test_boolean():
    A, B = [(sq(0, 0, 10, 10), [])], [(sq(5, 5, 10, 10), [])]
    ar = lambda op, b=B: [round(G.region_area(r), 6) for r in G.boolean(A, b, op)]
    assert (ar("union"), ar("difference"), ar("intersection")) == ([175], [75], [25])
    r = G.boolean(A, [(sq(2, 2, 1, 1), [])], "difference")
    assert len(r) == 1 and len(r[0][1]) == 1 and G.region_area(r[0]) == pytest.approx(99)
    assert ar("difference", [(sq(4, -1, 1, 12), [])]) == [50, 40]
    assert ar("difference", [(sq(-1, -1, 12, 12), [])]) == []
    assert ar("union", [(sq(10, 0, 5, 10), [])]) == [150]


def test_boolean_random_areas_add_up():
    rng = np.random.default_rng(7)
    for _ in range(25):
        def poly():
            n = int(rng.integers(3, 9))
            t = np.sort(rng.uniform(0, 2 * math.pi, n))
            r = rng.uniform(1, 5, n)
            c = rng.uniform(-2, 2, 2)
            return [(c[0] + a * math.cos(b), c[1] + a * math.sin(b)) for a, b in zip(r, t)]
        a, b = poly(), poly()
        if SG.self_crossing(a) or SG.self_crossing(b):
            continue
        s = {o: sum(G.region_area(r) for r in G.boolean([(a, [])], [(b, [])], o))
             for o in ("union", "difference", "intersection")}
        assert s["union"] + s["intersection"] == pytest.approx(abs(SG.area(a)) + abs(SG.area(b)), abs=1e-4)
        assert s["difference"] + s["intersection"] == pytest.approx(abs(SG.area(a)), abs=1e-4)


def test_offset():
    f = lambda o, h, d, j="miter": [round(G.region_area(r), 3) for r in G.offset_region(o, h, d, j)]
    s = sq(0, 0, 10, 10)
    assert f(s, [], 1) == [144] and f(s, [], -1) == [64] and f(s, [], -5.1) == []
    assert f(s, [], 1, "round")[0] == pytest.approx(140 + math.pi, abs=.02)
    assert f(s, [sq(4, 4, 2, 2)], -.5) == [72]
    dumb = [(0, 0), (4, 0), (4, 1.8), (8, 1.8), (8, 0), (12, 0), (12, 4), (8, 4), (8, 2.2), (4, 2.2), (4, 4), (0, 4)]
    assert f(dumb, [], -.5) == [9, 9]          # the thin neck disappears, two clean parts are left
    assert G.offset_path([(0, 0), (5, 0), (5, 5)], 1) == [[(0, 1), (4, 1), (4, 5)]]


def test_fillet_chamfer():
    c = [[p[0], p[1], 0] for p in sq(0, 0, 4, 4)]
    assert SG.area(G.flatten(G.fillet(c, True, 1, 1), True, 1e-5)) == pytest.approx(16 - (1 - math.pi / 4), abs=1e-3)
    assert SG.area(G.flatten(G.chamfer(c, True, 2, 1, .5), True)) == pytest.approx(16 - .25)
    with pytest.raises(ValueError, match="too large"):
        G.fillet(c, True, 1, 9)
    with pytest.raises(ValueError):
        G.fillet([[0, 0, 0], [1, 0, 0], [2, 0, 0]], False, 1, .1)


def test_trim_extend_break_join():
    P = [(0, 0), (10, 0)]
    cut = [([(3, -1), (3, 1)], False), ([(6, -1), (6, 1)], False)]
    assert G.trim(P, False, cut, (4, 0)) == [[(0, 0), (3, 0)], [(6, 0), (10, 0)]]
    assert G.trim(P, False, cut, (1, 0)) == [[(3, 0), (10, 0)]]
    with pytest.raises(ValueError):
        G.trim(P, False, [], (4, 0))
    ring = [tuple(p) for p in sq(0, 0, 10, 10)]
    left = G.trim(ring, True, [([(5, -1), (5, 11)], False)], (0, 5))
    assert left == [[(5, 0), (10, 0), (10, 10), (5, 10)]]
    assert G.extend([(0, 0), (5, 0)], [([(8, -2), (8, 2)], False)], (5, 0))[-1] == (8, 0)
    assert G.extend_side(sq(0, 0, 5, 1), 1, [([(8, -2), (9, 4)], False)])[2] == pytest.approx((8.5, 1))
    assert [len(q) for q in G.split_at(P, False, (4, 0))] == [2, 2]
    assert G.split_at(P, False, (4, 0), (6, 0)) == [[(0, 0), (4, 0)], [(6, 0), (10, 0)]]
    (p, closed), = G.join([[(0, 0), (1, 0)], [(1, 1), (1, 0)], [(0, 1), (1, 1)], [(0, 0), (0, 1)]])
    assert closed and len(p) == 4 and abs(SG.area(p)) == 1


def test_douglas_peucker():
    assert len(G.douglas_peucker([(x / 10, .001 * (x % 2)) for x in range(100)], .005)) == 2
    r = [(x, 0) for x in range(11)] + [(10, 10), (0, 10)]
    assert len(G.douglas_peucker(r, .005, True)) == 4


# ============================================================================ tracing
def _nested():
    return SG.PlanarGraph(segs(sq(0, 0, 10, 10), sq(3, 3, 1, 1), sq(3.2, 3.2, .2, .2)) +
                          [[10, 5, 14, 5], [14, 5, 14, 0], [14, 0, 10, 0]])


def test_auto_trace_policies_and_islands():
    g = _nested()
    f = T.auto_trace(g, 1, 1)["face"]
    assert f["area"] == pytest.approx(99) and len(f["holes"]) == 1       # only the outermost island is a hole
    assert T.auto_trace(g, 1, 1, holes=False)["face"]["area"] == pytest.approx(100)
    assert T.auto_trace(g, 1, 1, "outer")["face"]["area"] == pytest.approx(120)
    assert T.auto_trace(g, 12, 5.05, "shortest", r=.2)["face"]["area"] == pytest.approx(20)   # T-junction at (10, 5)
    with pytest.raises(ValueError):
        T.auto_trace(g, 1, 1, "whatever")


def test_micro_gap_is_measured_and_bridged():
    s = [[0, 0, 4, 0], [4, 0, 4, 3], [4, 3, 0, 3], [0, 3, 0, .12]]
    r = T.auto_trace(SG.PlanarGraph(s), 2, 1)
    assert r["face"] is None and r["gaps"][0]["d"] == pytest.approx(.12) and r["gaps"][0]["kind"] == "end"
    q = r["gaps"][0]
    assert T.auto_trace(SG.PlanarGraph(s + [[*q["a"], *q["b"]]]), 2, 1)["face"]["area"] == pytest.approx(12)
    s[3] = [0, 2.9, 0, 0]                                                # an end against the side of another line
    r = T.auto_trace(SG.PlanarGraph(s), 2, 1)
    assert r["gaps"][0]["d"] == pytest.approx(.1)


def test_shortest_path_follows_the_lines():
    g = _nested()
    p = T.shortest_path(g, (0, 5), (14, 2), .1)
    assert p["pts"] == [[0, 5], [0, 0], [14, 0], [14, 2]] and p["length"] == pytest.approx(21)
    assert T.shortest_path(g, (0, 5), (3.5, 3), .1) is None              # not connected
    assert T.shortest_path(g, (0, 5), (50, 50), .1) is None


def test_path_goes_over_closed_gaps():
    g = SG.PlanarGraph([[0, 0, 8, 0], [8.04, 0, 20, 0], [20, 0, 20, 12]], close_gaps=False)
    assert T.shortest_path(g, (1, 0), (20, 6), .1) is None
    n = len(g.edges)
    p = T.shortest_path(g.with_gaps_closed(), (1, 0), (20, 6), .1)
    assert p["pts"] == [[1, 0], [20, 0], [20, 6]] and len(g.edges) == n


def test_path_search_has_a_time_guard():
    n = 120
    s = [[i, j, i + 1, j] for i in range(n) for j in range(n)] + [[i, j, i, j + 1] for i in range(n) for j in range(n)]
    g = SG.PlanarGraph(s)
    T.nearest_edge(g, 1, 1, .1)
    t = time.perf_counter()
    T.shortest_path(g, (0, 0), (n - 1, n - 1), .1, ms=30)
    assert time.perf_counter() - t < 1.0


# ============================================================================ drawings
@pytest.fixture(scope="module")
def dirty(tmp_path_factory):
    d = ezdxf.new("R2010")
    d.header["$INSUNITS"] = 0                       # no unit written
    m = d.modelspace()
    ox, oy = 500000.0, 3200000.0                    # UTM metres
    for n in ("جدار", "FROZEN", "OFF", "LOCKED", "PIPE"):
        d.layers.add(n)
    d.layers.get("FROZEN").freeze()
    d.layers.get("OFF").off()
    d.layers.get("LOCKED").lock()

    def line(a, b, layer="0", z=0.0):
        m.add_line((ox + a[0], oy + a[1], z), (ox + b[0], oy + b[1], z), dxfattribs={"layer": layer})
    for a, b in ((0, 0), (4, 0)), ((4, 0), (4, 3)), ((4, 3), (0, 3)), ((0, 3), (0, 0)):
        line(a, b, "جدار")
    line((4, 0), (0, 0), "جدار")                    # the same line, drawn the other way
    line((1, 1), (1, 1))                            # zero length
    line((8, 0), (9, 0), "PIPE", 45.0)              # stray Z
    line((8, 1), (9, 1), "FROZEN")
    line((8, 2), (9, 2), "OFF")
    line((8, 3), (9, 3), "LOCKED")
    line((9, 0), (9, 5), "PIPE")
    m.add_lwpolyline([(ox + 10, oy, 0, 0, 1), (ox + 12, oy, 0, 0, 1)], close=True, format="xyseb")   # circle of bulges
    b = d.blocks.new("VALVE")
    b.add_lwpolyline([(0, 0), (1, 0), (1, .5), (0, .5)], close=True)
    n = d.blocks.new("NEST")
    n.add_blockref("VALVE", (0, 0), dxfattribs={"rotation": 90})
    m.add_blockref("NEST", (ox + 20, oy), dxfattribs={"xscale": 2, "yscale": 1})        # non-uniform, nested, rotated
    m.add_blockref("VALVE", (ox + 30, oy), dxfattribs={"xscale": -1})                   # mirrored
    m.add_circle((-(ox + 40), oy, 0), 1, dxfattribs={"extrusion": (0, 0, -1)})          # flipped normal
    p = tmp_path_factory.mktemp("dxf") / "dirty.dxf"
    d.saveas(p)
    return p


@pytest.fixture()
def dsess(dirty):
    return K.open_drawing(str(dirty))


def _box(idx, i):
    q = idx.polys[i] - (500000, 3200000)
    return [round(float(v), 3) for v in (*q.min(0), *q.max(0))]


def test_dirty_drawing_is_cleaned_and_reported(dirty):
    idx = C.get_index(str(dirty))
    w = {q["code"]: q for q in idx.warnings()}
    assert idx.duplicates == 1 and idx.zero_length == 1
    assert "45" in w["stray_z"]["text"] and w["locked_layers"]["names"] == ["LOCKED"]
    assert "جدار" in set(idx.layers)
    by = {(idx.blocks[i], idx.types[i]): _box(idx, i) for i in range(len(idx.polys)) if idx.blocks[i] or idx.types[i] == "CIRCLE"}
    assert by[("NEST", "LWPOLYLINE")] == [19, 0, 20, 1]
    assert by[("VALVE", "LWPOLYLINE")] == [29, 0, 30, .5]
    assert by[("", "CIRCLE")] == [39, -1, 41, 1]
    assert len({h for h in idx.handles}) >= 10 and len(idx.handles) == len(idx.polys) == len(idx.types)


def test_nested_array_in_a_scaled_block():
    d = ezdxf.new()
    v = d.blocks.new("V")
    v.add_line((0, 0), (1, 0))
    n = d.blocks.new("N")
    n.add_blockref("V", (0, 0), dxfattribs={"column_count": 3, "column_spacing": 5, "row_count": 2, "row_spacing": 2})
    n.add_circle((0, 0), 1)
    e = d.modelspace().add_blockref("N", (100, 0), dxfattribs={"xscale": 2, "yscale": 3, "rotation": 90})
    L = [q for q in C.flatten(e) if q.dxftype() == "LINE"]
    s = sorted((round(q.dxf.start.x, 6), round(q.dxf.start.y, 6)) for q in L)
    assert s == [(94, 0), (94, 10), (94, 20), (100, 0), (100, 10), (100, 20)]
    assert [q.dxftype() for q in C.flatten(e)].count("ELLIPSE") == 1


def test_utm_round_trip_is_exact(dsess):
    tf = dsess.cad_settings().transform()
    for x, y in ((500000, 3200000), (500012.3456, 3200099.8765)):
        a = tf.to_drawing(*tf.to_local(x, y))
        assert math.dist(a, (x, y)) < 1e-6
    assert max(abs(v) for q in Selector(dsess).box for v in q) < 1000    # rebased: no precision is lost in the page


def test_selector(dsess):
    s = Selector(dsess)
    names = {s.info(k)["layer"] for k in range(len(s.ids))}
    assert "FROZEN" not in names and "OFF" not in names
    tf = dsess.cad_settings().transform()
    at = lambda x, y: tf.to_local(500000 + x, 3200000 + y)
    top = s.pick(*at(2, .005), .02)
    assert [t["layer"] for t in top] == ["جدار"] and top[0]["d"] == pytest.approx(.005, abs=1e-6)
    corner = s.pick(*at(9, 0), .02)                                      # two lines meet: Tab goes through both
    assert len(corner) == 2 and len({c["id"] for c in corner}) == 2
    a, b = at(-1, -1), at(2, 4)
    inside, touch = s.in_box(*a, *b, False), s.in_box(*a, *b, True)
    assert len(inside) == 1 and len(touch) == 3
    assert set(s.in_box(*b, *a, True)) == set(touch)
    ring = [at(-1, -1), at(2, -1), at(2, 4), at(-1, 4)]
    assert set(s.in_polygon(ring, False)) == set(inside) and set(s.in_polygon(ring, True)) == set(touch)
    assert set(s.fence([at(2, -1), at(2, 4)])) == set(touch) - set(inside)
    assert len(s.connected([touch[0]])) == 4
    assert set(s.by_layer([touch[0]])) == set(s.connected([touch[0]]))
    assert len(s.similar([touch[0]])) == 2                               # opposite walls have the same length
    dsess.locked = ["جدار"]
    assert Selector(dsess).pick(*at(2, 0), .02) == []


def test_select_inside_nested_block(dsess):
    s = Selector(dsess)
    tf = dsess.cad_settings().transform()
    q = s.pick(*tf.to_local(500019.5, 3200000), .02)
    assert q and q[0]["block"] == "NEST" and q[0]["closed"]
    assert s.block_of([q[0]["id"]]) == [q[0]["id"]]


def test_frame_change_moves_everything(dsess):
    s = dsess
    s.zones = [{"name": "Z", "x0": 0, "y0": 0, "x1": 2, "y1": 1, "z0": 0, "z1": 1}]
    s.bridges = [[0, 0, 1, 0]]
    s.items = []
    w = copy.deepcopy(s.zones[0])
    K.set_units(s, "mm" if s.settings.get("units", "m") != "mm" else "m")
    assert s.zones[0]["x1"] - s.zones[0]["x0"] != pytest.approx(w["x1"] - w["x0"])       # zones alone follow too
    r = K.Session.from_json(s.to_json())
    assert r.bridges == s.bridges and r.bridges[0][2] != 1


def test_bridge_closes_the_drawing(tmp_path):
    d = ezdxf.new()
    d.header["$INSUNITS"] = 6
    m = d.modelspace()
    for a, b in ((0, 0), (4, 0)), ((4, 0), (4, 3)), ((4, 3), (0, 3)), ((0, 3), (0, .12)):
        m.add_line(a, b)
    d.saveas(tmp_path / "g.dxf")
    s = K.open_drawing(str(tmp_path / "g.dxf"))
    before = K.trace_key(s, .01, .05)
    g = K.build_trace_graph(s)
    f = [q for q in D.check(s, g) if q["code"] == "micro_gap"]
    assert len(f) == 1 and f[0]["value"] == pytest.approx(.12)
    assert D.fix(s, [f[0]["key"]]) == ["1 gap(s) bridged"]
    assert K.trace_key(s, .01, .05) != before
    g = K.build_trace_graph(s)
    assert g.n_faces and not [q for q in D.check(s, g) if q["code"] == "micro_gap"]
    assert D.fix(s, ["bridges:"]) and s.bridges == []


# ============================================================================ editing
def test_door_window_and_hole_volumes():
    s = session(prism("W1", sq(0, 0, 5, .2)))
    E.run(s, "opening", ["W1"], {"at": [2, .1], "w": 1, "sill": 0, "head": 2.1})
    assert volume(s) == pytest.approx(3 - .2 * 2.1) and mesh_volume(s) == pytest.approx(volume(s))
    assert len({i.group for i in s.items}) == 1 and s.items[0].group
    s = session(prism("W1", sq(0, 0, .2, 5)))
    E.run(s, "opening", ["W1"], {"at": [.2, .4], "w": .6, "sill": .9, "head": 2.1})      # click near the end, on a face
    assert len(s.items) == 4 and volume(s) == pytest.approx(3 - .2 * .6 * 1.2)
    s = session(prism("B", sq(0, 0, 10, 10)))
    E.run(s, "cut", ["B"], {"ring": sq(4, 4, 2, 2)})
    assert len(s.items) == 1 and len(s.items[0].holes) == 1
    assert volume(s) == pytest.approx(288) and mesh_volume(s) == pytest.approx(288)
    E.run(s, "fill", ["B"])
    assert volume(s) == 300


def test_failed_command_and_preview_change_nothing():
    s = session(prism("B", sq(0, 0, 10, 10)), ref("L", [[20, 0], [30, 0]]))
    before = s.to_json()
    assert E.run(s, "cut", ["B"], {"ring": sq(4, 4, 2, 2)}, preview=True)["items"][0].holes
    for op, ids, p in (("trim", ["L"], {"at": [25, 0]}), ("fillet", ["B"], {"i": 0, "r": 99}), ("nope", ["B"], {}),
                       ("cut", ["B"], {"ring": sq(50, 50, 1, 1)}), ("extend", ["L"], {"at": [30, 0]}), ("join", ["L"], {}),
                       ("array", ["B"], {"kind": "grid", "nx": 1, "ny": 1}), ("vertex_set", ["B"], {"i": 0, "x": 20, "y": 5}),
                       ("split", ["B"], {"path": [[0, 20], [1, 20]]}), ("trim", [], {})):
        with pytest.raises(ValueError):
            E.run(s, op, ids, p)
        assert s.to_json() == before
    s.items[0].lock = True
    with pytest.raises(ValueError, match="locked"):
        E.run(s, "fillet", ["B"], {"r": 1})


def test_line_commands_on_items():
    s = session(ref("L1", [[0, 0], [10, 0]]), ref("L2", [[3, -1], [3, 1]]), ref("L3", [[6, -1], [6, 1]]))
    E.run(s, "trim", ["L1"], {"at": [4, 0]})
    assert [i.id for i in s.items] == ["L1", "L1-1", "L2", "L3"]
    E.run(s, "extend", ["L1"], {"at": [3, 0]})
    assert s.items[0].path[-1][0] == 6
    s = session(ref("A", [[0, 0], [5, 0]]), ref("B", [[8, 3], [8, 9]]))
    E.run(s, "fillet", ["A", "B"], {"at": [4, 0], "at2": [8, 5], "r": 1})
    assert len(s.items) == 1 and s.items[0].path[0][:2] == [0, 0] and s.items[0].path[-1][:2] == [8, 9]
    s = session(prism("W1", sq(0, 0, 5, .2)), prism("W2", sq(8, -3, .2, 6)))
    E.run(s, "extend", ["W1"], {"at": [5, .1]})
    assert max(p[0] for p in s.items[0].pts) == 8
    s = session(*[ref(f"L{k}", p) for k, p in enumerate([[[0, 0], [1, 0]], [[1, 1], [1, 0]], [[0, 1], [1, 1]], [[0, 0], [0, 1]]])])
    E.run(s, "join", [i.id for i in s.items])
    assert len(s.items) == 1 and s.items[0].closed
    E.run(s, "explode", ["L0"])
    assert len(s.items) == 4 and all(not i.closed for i in s.items)


def test_corners_arcs_and_vertices():
    s = session(prism("B", sq(0, 0, 4, 4)))
    E.run(s, "fillet", ["B"], {"r": 1})
    assert plan(s.items[0]) == pytest.approx(16 - 4 + math.pi, abs=.02) and len(s.items[0].ctrl) == 8
    s = session(prism("B", sq(0, 0, 4, 4)))
    E.run(s, "edge_arc", ["B"], {"i": 1, "through": [6, 2]})
    assert plan(s.items[0]) == pytest.approx(16 + 2 * math.pi, abs=.02)
    E.run(s, "vertex_add", ["B"], {"i": 1, "at": [6, 2]})
    assert len(s.items[0].ctrl) == 5 and plan(s.items[0]) == pytest.approx(16 + 2 * math.pi, abs=.02)
    E.run(s, "vertex_del", ["B"], {"i": 2})
    E.run(s, "edge_line", ["B"], {"i": 1}) if s.items[0].ctrl else None
    assert plan(s.items[0]) == pytest.approx(16)
    E.run(s, "vertex_set", ["B"], {"i": 0, "x": -1, "y": 0})
    assert s.items[0].pts[0] == [-1, 0]


def test_arrays_align_distribute():
    s = session(prism("B001", sq(0, 0, 1, 1), group="G01"))
    E.run(s, "array", ["B001"], {"kind": "polar", "n": 4, "centre": [5, .5]})
    assert [i.id for i in s.items] == ["B001", "B002", "B003", "B004"] and len({i.group for i in s.items}) == 4
    c = [(sum(p[0] for p in i.pts) / 4, sum(p[1] for p in i.pts) / 4) for i in s.items]
    assert c[2] == pytest.approx((9.5, .5))
    s = session(prism("A", sq(0, 0, 1, 1)), prism("B", sq(3, 1, 2, 1)), prism("C", sq(9, 2, 1, 1)))
    E.run(s, "align", ["A", "B", "C"], {"how": "top"})
    assert {i.pts[2][1] for i in s.items} == {3}
    E.run(s, "distribute", ["A", "B", "C"], {"axis": "x"})
    assert [i.pts[0][0] for i in s.items] == [0, 4, 9]
    E.run(s, "array", ["A"], {"kind": "grid", "nx": 3, "ny": 2, "dx": 2, "dy": 5})
    assert len(s.items) == 8 and len({i.id for i in s.items}) == 8


def test_split_offset_with_holes():
    s = session(prism("B", sq(0, 0, 10, 10), holes=[sq(1, 1, 2, 2)]))
    E.run(s, "offset", ["B"], {"d": -.5})
    assert [round(plan(i), 6) for i in s.items] == [96, 72]
    E.run(s, "split", ["B"], {"path": [[-1, 5], [11, 5]]})
    assert sorted(round(plan(i), 6) for i in s.items) == [46, 50, 72]


def test_reference_items_never_reach_the_study():
    s = session(prism("B", sq(0, 0, 2, 2), holes=[sq(.5, .5, 1, 1)]), ref("L", [[0, 0], [5, 0]]),
                K.Item(id="M", kind="mark", cls="reference", name="M", x=1, y=1))
    assert {i.id for i in s.items if K._exported(i)} == {"B"}
    sig = K.signature(s)
    s.items[1].path[1][0] = 9
    assert K.signature(s) == sig
    rows, d3 = K.item_rows(s, s.items[0])
    assert not rows and "openings" in str(d3)
    r = K.Session.from_json(s.to_json())
    assert r.items[0].holes == s.items[0].holes and r.items[1].kind == "ref"


def test_convert_registry():
    walls = [{"pts": p, "closed": False, "layer": "W"} for p in
             ([(0, 0), (5, 0)], [(5, 0), (5, 5)], [(5, 5), (0, 5)], [(0, 5), (0, 0)])]
    its, _ = R.REGISTRY.convert("wall", walls, {"t": .2})
    assert len(its) == 1 and plan(its[0]) == pytest.approx(5.2 ** 2 - 4.8 ** 2) and its[0].layer == "W"
    its, _ = R.REGISTRY.convert("surface", walls, {"h": 4})
    assert plan(its[0]) == 25 and its[0].z1 == 4
    its, msg = R.REGISTRY.convert("surface", walls[:2])
    assert not its and "closed outline" in msg[0]
    its, _ = R.REGISTRY.convert("sphere", [{"circle": [1, 2, 3]}], {"z0": 1})
    assert (its[0].r, its[0].z) == (3, 4)
    its, _ = R.REGISTRY.convert("pipe", walls[:2], {"od": .2, "z": 2})
    assert its[0].kind == "run" and len(its[0].path) == 3
    with pytest.raises(ValueError):
        R.REGISTRY.get("teapot")
    t = R.AssetType("test_box", "Box", lambda g, p: [], ("closed",))
    R.REGISTRY.register(t)
    try:
        assert "test_box" in [q["key"] for q in R.REGISTRY.catalog()]
        with pytest.raises(ValueError):
            R.REGISTRY.register(t)
    finally:
        R.REGISTRY.unregister("test_box")


# ============================================================================ doctor
def test_doctor_finds_and_repairs():
    s = session(prism("X", [[0, 0], [2, 2], [2, 0], [0, 2]]), prism("D1", sq(5, 5, 1, 1)), prism("D2", sq(5, 5, 1, 1)),
                prism("R", [[0, 10], [3, 10], [3, 9], [2, 9.001], [1, 9], [0, 9]]),
                K.Item(id="P", kind="run", cls="pipe", name="P", od=.1, z=1, path=[[0, 20, 1], [1, 20, 45], [2, 20, 1]]),
                ref("O", [[30, 0], [31, 0], [31, 1], [30, .01]]),
                prism("H", sq(40, 0, 4, 4), holes=[sq(43, 1, 2, 1)]))
    codes = {f["code"] for f in D.check(s)}
    assert {"crossing", "duplicate", "redundant", "winding", "stray_z", "open_loop", "hole_outside"} <= codes
    assert D.fix(s, ["*"])
    left = [f for f in D.check(s) if f["fix"]]
    assert left == [] and "D2" not in [i.id for i in s.items]


# ============================================================================ benchmark
def test_twenty_thousand_entities_stay_fast(tmp_path):
    rng = np.random.default_rng(1)
    d = ezdxf.new()
    d.header["$INSUNITS"] = 6
    m = d.modelspace()
    a = rng.uniform(0, 400, (20500, 2))
    b = a + rng.normal(0, 1.5, (20500, 2))
    for p, q in zip(a.tolist(), b.tolist()):
        m.add_line(p, q)
    d.saveas(tmp_path / "big.dxf")
    s = K.open_drawing(str(tmp_path / "big.dxf"))
    sel = Selector(s)
    assert len(sel.ids) >= 20000
    c = np.array([(q[0] + q[-1]) / 2 for q in sel.polys[:400]])
    t = time.perf_counter()
    assert all(sel.pick(x, y, .05) for x, y in c)
    pick = (time.perf_counter() - t) / len(c) * 1000
    t = time.perf_counter()
    for x, y in c[:100]:
        sel.in_box(x, y, x + 10, y + 10, True)
    box = (time.perf_counter() - t) / 100 * 1000
    print(f"\n20 500 entities: pick {pick:.2f} ms, crossing window {box:.2f} ms")
    assert pick < 20 and box < 60          # generous for slow CI machines


def test_convert_survives_degenerate_lines():
    from fgsuite.core.type_registry import REGISTRY
    geo = [{"pts": [(1, 1), (1, 1)], "closed": False}, {"pts": [(0, 0), (3, 0), (0, 0)], "closed": False},
           {"pts": [(5, 5)] * 4, "closed": True}, {"circle": [8, 8, 0.0]}, {"circle": [8, 8, 1.0]}]
    for t in REGISTRY.catalog():
        REGISTRY.convert(t["key"], geo)
    made, _ = REGISTRY.convert("surface", [geo[-1]])
    assert len(made) == 1 and len(made[0].pts) == 48                     # a circle is a surface too
    made, _ = REGISTRY.convert("ref", [geo[1]])
    assert [list(p[:2]) for p in made[0].path][:2] == [[0, 0], [3, 0]]
