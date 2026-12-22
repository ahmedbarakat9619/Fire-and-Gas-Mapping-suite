"""Pipes drawn in 3D take their height from the drawing (core/levels.py)."""
import math
import os
import subprocess
from pathlib import Path

import ezdxf
import pytest

from fgsuite.core import cad as C
from fgsuite.core import cad_convert as K
from fgsuite.core import levels as LV
from fgsuite.core.model import Project
from fgsuite.web import geo_api as GA

from .test_browser_ui import needs_browser

OD = .1683          # DN150


def drawing(path, zero=False):
    """Millimetres, away from the origin. zero=True: the same plan with everything at Z = 0."""
    d = ezdxf.new("R2018", units=4)
    m = d.modelspace()

    def ln(lay, *p):
        q = [(1000 * x + 50000, 1000 * y + 20000, 0 if zero else 1000 * z) for x, y, z in p]
        for a, b in zip(q, q[1:]):
            m.add_line(a, b, dxfattribs={"layer": lay})
    ln("P-SLOPE", (0, 0, 3), (30, 0, 2.4))
    ln("P-RISER", (0, 5, 1), (10, 5, 1), (10, 5, 4), (10, 12, 4))                    # up 3 m, then north
    ln("P-CROSS", (5, 4, 6), (5, 5, 6)), ln("P-CROSS", (5, 5, 6), (5, 9, 6))         # ends over P-RISER, 5 m above it
    for z in (3, 4.5, 6):
        ln("P-RACK", (0, 20, z), (18, 20, z))
    ln("P-STEP", (0, 25, 2), (6, 25, 2)), ln("P-STEP", (6, 25, 3.5), (12, 25, 3.5))   # no riser drawn
    ln("P-TEE", (0, 30, 5), (20, 30, 5)), ln("P-TEE", (8, 30, 5), (8, 34, 5))
    for s in (-1, 1):
        ln("P-EDGE", (0, 40 + s * OD / 2, 3), (20, 40 + s * OD / 2, 2.5))
        ln("P-FLAT", (0, 45 + s * OD / 2, 0), (20, 45 + s * OD / 2, 0))
    ln("P-ZERO", (0, 50, 0), (12, 50, 0))
    ln("P-LOST", (0, 55, -6.263), (12, 55, -6.263))
    d.saveas(path)
    return str(path)


def opened(path):
    s = K.open_drawing(path)
    K.set_origin_local(s, *s.cad_settings().transform().to_local(50000, 20000))
    return s


@pytest.fixture
def s(tmp_path):
    return opened(drawing(tmp_path / "p.dxf"))


def go(s, x, y, **k):
    return LV.follow(LV.of_session(s), x, y, .05, **k)


def same(path, want):
    path = path if math.dist(path[0], want[0]) < math.dist(path[-1], want[0]) else path[::-1]
    assert len(path) == len(want), path
    for a, b in zip(path, want):
        assert a == pytest.approx(b, abs=2e-3), path


def test_slope_riser_and_crossing(s):
    same(go(s, 12, 0)["path"], [(0, 0, 3), (30, 0, 2.4)])
    r = go(s, 3, 5)                                     # through the riser, not onto the pipe that ends above it
    same(r["path"], [(0, 5, 1), (10, 5, 1), (10, 5, 4), (10, 12, 4)])
    assert r["length"] == pytest.approx(20) and r["levels"] == [1, 4]
    same(go(s, 10, 9)["path"], [(0, 5, 1), (10, 5, 1), (10, 5, 4), (10, 12, 4)])      # the same from the other end
    same(go(s, 5, 7)["path"], [(5, 4, 6), (5, 9, 6)])


def test_tiers_step_and_tee(s):
    r = go(s, 9, 20)
    assert r["levels"] == [3, 3] and r["more"] == 2
    for z, left in ((4.5, 1), (6, 0)):                  # the next click takes the next tier
        s.items.append(K.Item(id=f"R{z}", kind="run", cls="pipe", name="", path=r["path"], od=OD))
        r = go(s, 9, 20, items=s.items)
        assert r["levels"] == [z, z] and r["more"] == left
    r = go(s, 3, 25)
    same(r["path"], [(0, 25, 2), (6, 25, 2)])
    assert r["steps"] == [{"x": pytest.approx(6), "y": pytest.approx(25), "z": 2, "to": 3.5}]
    same(go(s, 3, 30)["path"], [(0, 30, 5), (20, 30, 5)])
    same(go(s, 8, 32)["path"], [(8, 30, 5), (8, 34, 5)])


def test_flat_lines_keep_the_typed_height(s, tmp_path):
    lv = LV.of_session(s)
    assert go(s, 6, 50) is None and go(s, 6, 60) is None
    assert LV.of_path(lv, [(0, 45), (20, 45)], OD) is None
    flat = opened(drawing(tmp_path / "f.dxf", zero=True))
    assert LV.of_session(flat) is None and not C.get_index(flat.source).has_z
    assert LV.follow(None, 1, 1, 1) is None and LV.of_path(None, [(0, 0), (1, 0)], OD) is None


def test_edges_of_a_double_line_pipe(s):
    same(LV.of_path(LV.of_session(s), [(0, 40), (20, 40)], OD, (3, 40)), [(0, 40, 3), (20, 40, 2.5)])


def test_hidden_layer_window_and_rotation(s):
    K.set_rotation(s, 90)
    a = s.cad_settings().transform().to_local(50000 + 12000, 20000)
    r = go(s, *a)
    assert r["levels"] == pytest.approx([2.4, 3]) and r["length"] == pytest.approx(math.hypot(30, .6), abs=1e-3)
    K.set_rotation(s, 0)
    s.roles["P-SLOPE"] = "hide"
    assert go(s, 12, 0) is None


class St:
    def __init__(self, s):
        self.s = s

    def item_json(self, i):
        return i


def ids(s, layer):
    x = C.get_index(s.source)
    return [i for i in range(len(x.polys)) if x.layers[i] == layer]


def test_convert_lines(s):
    def conv(layer, type="pipe_run", **k):
        return GA._convert(St(s), {"type": type, "ids": ids(s, layer), "preview": True, "params": k.pop("params", {}), **k})
    r = conv("P-RISER")
    assert len(r["items"]) == 1 and "1.00 to 4.00 m" in r["message"]
    same(r["items"][0].path, [(0, 5, 1), (10, 5, 1), (10, 5, 4), (10, 12, 4)])        # with the riser the plan cannot show
    assert sorted(i.path[0][2] for i in conv("P-RACK", "pipe")["items"]) == [3, 4.5, 6]
    assert len(conv("P-STEP")["items"]) == 2
    it = conv("P-SLOPE", params={"dn": 150, "ref": "bop"})["items"][0]
    assert sorted((it.path[0][2], it.path[-1][2])) == pytest.approx([2.4 + OD / 2, 3 + OD / 2], abs=1e-3)
    assert {q[2] for i in conv("P-SLOPE", levels=False, params={"z0": 7})["items"] for q in i.path} == {7}
    assert {q[2] for i in conv("P-ZERO", params={"z0": 7})["items"] for q in i.path} == {7}
    assert conv("P-SLOPE", "wall")["items"][0].kind != "run"


def test_recognition(s, tmp_path):
    K.recognise(s)
    it = next(i for i in s.items if i.cls == "pipe" and i.layer == "P-EDGE")
    assert it.kind == "run" and sorted((it.path[0][2], it.path[-1][2])) == pytest.approx([2.5, 3], abs=2e-3)
    flat = next(i for i in s.items if i.cls == "pipe" and i.layer == "P-FLAT")
    assert flat.kind == "pipe" and flat.z == s.d().pipe_cl_z
    from fgsuite.core.cad_study import ProcessData, auto_from_cad
    p = Project()
    p.cad = s.cad_settings().to_dict()
    auto_from_cad(p, ProcessData())
    z = [sorted((r.z1, r.z2)) for r in p.pipe_runs if abs(r.y1 - 40) < .01]
    assert z and z[0] == pytest.approx([2.5, 3], abs=2e-3)


def test_vertical_line_is_not_lost_as_zero_length(tmp_path):
    d = ezdxf.new("R2018", units=6)
    m = d.modelspace()
    m.add_line((0, 0, 0), (5, 0, 0)), m.add_line((5, 0, 0), (5, 0, 3)), m.add_line((2, 2, 1), (2, 2, 1))
    m.add_line((0, 4, 1), (3, 4, 2)), m.add_line((3, 4, 2), (0, 4, 1)), m.add_line((0, 4, 2), (3, 4, 1))      # copy drawn back; crossing slope
    d.saveas(tmp_path / "v.dxf")
    x = C.get_index(str(tmp_path / "v.dxf"))
    assert (len(x.vertical), x.zero_length, x.duplicates, x.stacked) == (1, 1, 1, 1)


@needs_browser
def test_in_the_page(tmp_path):
    from fgsuite.web import server
    srv, _, url = server.serve(int(os.environ.get("FGS_TEST_PORT", 8900)), str(tmp_path / "work"), open_browser=False, block=False)
    try:
        r = subprocess.run(["node", str(Path(__file__).parent / "ui" / "levels.js"), url, drawing(tmp_path / "p.dxf"), os.environ.get("FGS_SHOTS", "")],
                           capture_output=True, text=True, encoding="utf8", timeout=120)
        print(r.stdout)
        assert r.returncode == 0, r.stdout + r.stderr
    finally:
        srv.shutdown()
        srv.server_close()
