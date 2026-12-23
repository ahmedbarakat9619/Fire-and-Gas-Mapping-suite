"""Selected drawing lines -> one item of the library at its real size (core/group_make.py, web/make_api.py)."""
import itertools
import json
import math
import os
import sys
import urllib.error
import urllib.request

import pytest

pytest.importorskip("ezdxf")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui"))
import make_group as MG  # noqa: E402

PORT = itertools.count()


@pytest.fixture()
def app(tmp_path):
    from fgsuite.web import server
    f = str(tmp_path / "g.dxf")
    MG.make(f)
    srv, st, url = server.serve(int(os.environ.get("FGS_TEST_PORT", 8900)) + 60 + next(PORT) % 35, str(tmp_path / "w"), open_browser=False, block=False)

    def post(route, **d):
        r = urllib.request.Request(url.rstrip("/") + route, json.dumps(d).encode(), {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(r, timeout=60) as h:
                return json.load(h)
        except urllib.error.HTTPError as e:
            return json.load(e)
    post("/api/open", path=f)
    post("/api/origin", x=MG.OX, y=MG.OY)

    def select(name, crossing=False):
        a = MG.BOX[name]
        return post("/api/select", how="box", x0=a[0], y0=a[1], x1=a[2], y1=a[3], crossing=crossing)["ids"]

    def make(name, crossing=False, **d):
        return post("/api/make", ids=select(name, crossing), **d)
    post.st, post.select, post.make = st, select, make
    yield post
    srv.shutdown()
    srv.server_close()


def near(a, b, t=.02):
    return all(abs(p - q) <= t for p, q in zip(a, b))


def test_window_takes_what_is_inside_and_crossing_what_is_touched(app):
    a = MG.BOX["pump"]
    inside, touched = set(app.select("pump")), set(app.select("pump", True))
    assert inside < touched and len(touched - inside) == 4                      # its two pipes leave the window
    half = {"how": "box", "x0": a[0], "y0": a[1], "x1": 9.0, "y1": a[3]}
    assert len(app("/api/select", **half, crossing=False)["ids"]) < len(app("/api/select", **half, crossing=True)["ids"])


def test_vessel_with_tag_size_and_place(app):
    r = app.make("vessel", leaks=True)
    i, q = r["items"][0], r["read"]
    assert (q["type"], q["tag"], q["made"]) == ("separator", "V-101", 1) and {"L", "D"} <= set(q["got"])
    assert (i["asset"], i["name"]) == ("separator", "V-101") and near((i["params"]["D"], i["params"]["L"], i["x"], i["y"]), (2, 6, 13, 0))
    assert r["leaks"] and all(x["status"] == "pending" and x.get("parent") == i["id"] for x in r["leaks"]), [(x.get("parent"), x["status"], i["id"]) for x in r["leaks"]]
    assert app.make("vessel", preview=True)["read"]["over"][0]["id"] == i["id"]      # a second one says what it stands on


def test_turned_vessel_column_and_tanks(app):
    i = app.make("turned", type="drum_h")["items"][0]
    assert near((i["params"]["D"], i["params"]["L"], i["x"], i["y"]), (1.2, 4, 25.5, 0)) and abs((i["rot"] - 30) % 180) < .5
    r = app.make("column")
    b = r["items"][0]["fp"]
    assert r["items"][0]["name"] == "C-201" and r["read"]["type"] in ("column", "vessel_v") and max(p[1] for p in b) - min(p[1] for p in b) >= 1.79, r["items"][0]
    r = app.make("tanks", type="tank")
    assert r["read"]["each"] and r["read"]["parts"] == 4 and [round(i["params"]["D"], 2) for i in r["items"]] == [4] * 4
    assert sorted(round(i["x"], 2) for i in r["items"]) == [0, 5, 10, 15]


@pytest.mark.parametrize("crossing", [False, True])
def test_pump_is_measured_without_the_pipes_that_leave_it(app, crossing):
    r = app.make("pump", crossing, type="pump")
    i = r["items"][0]
    assert i["name"] == "P-301A" and near((i["x"], i["y"]), (9.2, 12.3), .05) and r["read"]["out"] == (4 if crossing else 0)
    b = [[f(p[k] for p in i["fp"]) for f in (min, max)] for k in (0, 1)]
    assert near((b[0][1] - b[0][0], b[1][1] - b[1][0]), (2.4, 1.0), .05)


def test_loading_arm_stands_on_its_base_and_points_as_drawn(app):
    r = app.make("arm", type="loading_arm", tag="LA-01")
    i = r["items"][0]
    assert i["name"] == "LA-01" and near((i["x"], i["y"], i["rot"]), (0, 0, 90)) and i["params"]["dn"] == 200 and near((i["params"]["reach"],), (7.15,), .1)


def test_pipe_with_its_valve_and_a_single_line(app):
    r = app.make("pipe", type="pipe_run")
    runs, val = [i for i in r["items"] if i["kind"] == "run"], [i for i in r["items"] if i["cls"] == "valve"]
    assert len(runs) == 1 and len(val) == 1 and abs(runs[0]["od"] - MG.D8) < .001
    pts = runs[0]["path"]
    assert abs(sum(math.dist(a, b) for a, b in zip(pts, pts[1:])) - 15) < .3
    r = app.make("single", type="pipe_run")                                     # its size is in the line number
    assert r["items"][0]["nps"] == '6"' and r["read"]["params"]["dn"] == 150


def test_typed_values_win_and_the_study_gets_them(app):
    r = app.make("vessel", type="drum_h", params={"D": 2.4}, tag="V-900", press=12, temp=80)
    i = r["items"][0]
    assert i["params"]["D"] == 2.4 and i["params"]["L"] == 6 and (i["press"], i["temp"], i["name"]) == (12, 80, "V-900")


def test_errors_are_said_in_words_and_nothing_is_added(app):
    n = len(app.st.s.items)
    assert "Select the drawing lines" in app("/api/make", ids=[], type="tank")["error"]
    assert app.make("vessel", type="zone_fire", preview=True).get("error") and len(app.st.s.items) == n


def test_replace_takes_the_old_one_and_its_leaks_away(app):
    a = app.make("vessel")
    b = app.make("vessel", type="drum_h", replace=True, tag="V-101")
    assert b["removed"] == [a["items"][0]["id"]] and [i.asset for i in app.st.s.items] == ["drum_h"]
    ids = {i.id for i in app.st.s.items}
    assert all(not k.parent or k.parent in ids for k in app.st.s.leaks)


def test_recognition_afterwards_does_not_draw_it_twice(app):
    i = app.make("vessel")["items"][0]
    app("/api/suggest")
    same = [q for q in app.st.s.items if q.id != i["id"] and q.kind not in ("run", "pipe") and q.cls in ("vessel", "equipment")
            and (lambda b: b and abs((min(p[0] for p in b) + max(p[0] for p in b)) / 2 - 13) < 1.5 and max(p[1] for p in b) < 3 and min(p[1] for p in b) > -3)(q.footprint())]
    assert not same


def test_own_pressure_goes_to_the_study_and_back_to_the_fluid(tmp_path):
    from fgsuite.core import streams as ST
    from fgsuite.core.cad_convert import Item, Session
    from fgsuite.web.study import Study
    st = Study(str(tmp_path))
    it = Item("P1", "asset", "equipment", "P-1", x=5, y=5, asset="pump", params={}, press=10.0, temp=80.0)

    class D:
        pass
    D.s = Session(source="a.dxf", settings={"units": "m"}, items=[it])
    D.ready = lambda: D.s
    st.drawing_state = D
    ST.set_main(st.p, ST.of("Methane", st.p, pressure_psig=300.0, temp_c=45.0))
    st.from_drawing(D.s, {"auto": True})
    e = next(q for q in st.p.equipment if q.id == "drw-P1")
    assert (round(e.pressure_psig, 1), e.temp_c, sorted(e.own)) == (145.0, 80.0, ["pressure_psig", "temp_c"])
    ST.main(st.p).pressure_psig = 500.0
    ST.update(st.p)
    assert round(e.pressure_psig, 1) == 145.0
    e.temp_c = 90.0                                             # typed in the study: stays while the drawing says the same
    it.name = "P-2"
    st.from_drawing(D.s, {"auto": True})
    assert e.temp_c == 90.0 and e.tag == "P-2"
    it.press = it.temp = None
    st.from_drawing(D.s, {"auto": True})
    assert (e.pressure_psig, e.temp_c, e.own) == (500.0, 45.0, [])


def test_lines_that_only_pass_the_window_do_not_change_the_size(app):
    from fgsuite.core import group_make as GM
    from fgsuite.web.geo_api import selector
    geoms = selector(app.st).geometry(app.select("vessel"))
    wall = [{"pts": [(-40, y), (60, y)], "closed": False, "layer": "WALL"} for y in (-2.0, .7, 2.2)]
    g = GM.Group(geoms + wall, win=MG.BOX["vessel"])
    assert g.left_out == 3 and abs(g.L - 7) < .05
    across = GM.Group(geoms, win=(12, -.2, 12.6, .2))             # a small window across the vessel: all it touches counts
    assert across.left_out == 0 and abs(across.L - 7) < .05


def test_one_straight_line_is_a_pipe_not_a_box():
    from fgsuite.core import group_make as GM
    from fgsuite.core.cad_convert import Session
    g = GM.Group([{"pts": [(0, 0), (30, 0)], "closed": False, "layer": "0"}])
    assert GM.suggest(Session(source="a.dxf", settings={"units": "m"}), g)["types"][0]["key"] == "pipe_run"
