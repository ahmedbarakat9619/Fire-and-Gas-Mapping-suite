"""Smart pick, automatic levels and resizing (core/smart.py, web/smart_api.py) on a synthetic piping plan."""
import json
import math
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from fgsuite.core import assets as AS
from fgsuite.core import smart as SM
from fgsuite.core.type_registry import REGISTRY

from .test_browser_ui import needs_browser

sys.path.insert(0, str(Path(__file__).parent / "ui"))
import make_piping as MP  # noqa: E402


@pytest.fixture(scope="module")
def dxf(tmp_path_factory):
    f = tmp_path_factory.mktemp("piping") / "piping.dxf"
    MP.make(str(f))
    return str(f)


@pytest.fixture()
def app(dxf, tmp_path):
    """The running program with the drawing open: app(path, **body); app.at(x, y) = place in the plan of make_piping."""
    from fgsuite.web import server
    srv, st, url = server.serve(int(os.environ.get("FGS_TEST_PORT", 8900)) + 40, str(tmp_path / "w"), open_browser=False, block=False)

    def post(route, **d):
        r = urllib.request.Request(url.rstrip("/") + route, json.dumps(d).encode(), {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(r, timeout=60) as h:
                return json.load(h)
        except urllib.error.HTTPError as e:
            return json.load(e)
    post("/api/open", path=dxf)
    tf = st.s.cad_settings().transform()
    post.at = lambda x, y: tuple(round(v, 4) for v in tf.to_local((x + MP.OX) * 1000, (y + MP.OY) * 1000))
    post.st = st

    def pick(x, y, **k):
        a, b = post.at(x, y)
        return post("/api/smart/pick", **{"x": a, "y": b, "r": .05, "policy": "inner", "max_gap": .05, "cl": 1.5, "stack": True, "levels": True, **k})
    post.pick = pick
    yield post
    srv.shutdown()
    srv.server_close()


def one(r):
    assert "items" in r, r
    assert len(r["items"]) == 1, r
    return r["items"][0]


def test_every_symbol_is_what_it_is(app):
    a = app.at
    i = one(app.pick(.5 + 1, .05))                               # inside the pipe, not on a line
    assert (i["kind"], i["cls"], i["nps"]) == ("run", "pipe", '16"')
    p = i["path"]
    assert math.dist(p[0][:2], a(0, -6)) < .02 and math.dist(p[-1][:2], a(9, 0)) < .02        # through elbow, valves and flanges
    assert all(q[2] == 1.5 for q in p)
    bend = [q for q in p if math.dist(q[:2], a(MP.D16 * 1.5, -MP.D16 * 1.5)) < MP.D16 * 1.5 * 1.05]
    assert bend and all(abs(math.dist(q[:2], a(MP.D16 * 1.5, -MP.D16 * 1.5)) - 1.5 * MP.D16) < .03 for q in bend)
    assert app.pick(5, 0)["same"] == i["id"] and len(app.st.s.items) == 1                       # not a second time
    v = one(app.pick(3.3, 0))
    assert v["asset"] == "v_check" and abs(v["params"]["Lv"] - .83) < .01 and abs(v["z"] - 1.5) < 1e-6
    f = one(app.pick(2.04, .28))
    assert f["asset"] == "flange" and f["params"]["dn"] == 400
    b = one(app.pick(6.49, 0))
    assert b["asset"] == "v_ball" and abs(b["params"]["Lv"] - .98) < .02 and math.dist((b["x"], b["y"]), a(6.49, 0)) < .02
    r = one(app.pick(9.25, 0))
    assert r["asset"] == "reducer" and {r["params"]["dn"], r["params"]["dn2"]} == {400, 600} and abs(r["params"]["Lr"] - .508) < .005
    assert math.dist((r["x"], r["y"]), a(9.254, 0)) < .01
    big = one(app.pick(12, .1))
    assert big["nps"] == '24"' and big["path"][0][2] == 1.5
    assert app.pick(8.03, 3)["items"][0]["nps"] == '6"'                                         # in the round end


def test_class_and_height_come_from_what_is_drawn(app):
    s = one(app.pick(12, 6))
    assert s["cls"] in ("slab", "structure") and s["kind"] == "prism" and abs(s["z0"]) < 1e-9
    t = one(app.pick(18, 8))
    assert (t["kind"], t["cls"]) == ("vcyl", "vessel") and abs(t["r"] - 2) < .01
    m = one(app.pick(0, 8))
    assert m["asset"] == "loading_arm" and 11 < m["z1"] < 13
    # an outline drawn on the slab stands on it, a corrected class is followed by its look-alikes
    q = [list(app.at(*c)) for c in ((11, 5), (12, 5), (12, 6), (11, 6))]
    e = one(app("/api/smart/pick", pts=q, stack=True))
    assert e["cls"] == "equipment" and e["parent"] == s["id"] and abs(e["z0"] - s["z1"]) < 1e-6
    it = next(i for i in app.st.s.items if i.id == e["id"])
    it.cls, it.z1 = "custom", it.z0 + 1.25
    e2 = one(app("/api/smart/pick", pts=[[x + 1.5, y] for x, y in q], stack=True))
    assert e2["cls"] == "custom" and abs(e2["z1"] - e2["z0"] - 1.25) < 1e-6
    assert abs(one(app("/api/smart/pick", pts=[[x, y + 20] for x, y in q], h=4.2, z0=.7, cls="roof"))["z1"] - 4.9) < 1e-6


def test_levels_follow_what_the_pipe_touches(app):
    p = one(app.pick(1.5, .05, cl=2.2))
    lv = lambda path, **k: app("/api/smart/level", path=[list(app.at(*q)) for q in path], od=.1143, cl=1.5, **k)  # noqa: E731
    assert (lv([(1, 0), (1, 4)])["z"], lv([(1, 0), (1, 4)])["from"]) == (2.2, p["id"])
    assert lv([(1, 0), (1, 4)], cl_fixed=True)["z"] == 1.5 and lv([(30, 30), (31, 30)])["z"] == 1.5
    big = one(app.pick(12, .1))                                   # beyond the reducer, in line with the 16"
    assert big["path"][0][2] == 2.2
    r = app("/api/smart/pick", x=0, y=0, r=.05, preview=True, pts=[list(app.at(*c)) for c in ((20, 20), (22, 20), (22, 22))])
    n = len(app.st.s.items)
    assert r["items"] and len(app.st.s.items) == n


def test_trace_pipe_on_an_edge_line_takes_the_pipe(app):
    for x, y in ((1.5, MP.D16 / 2), (1.5, -MP.D16 / 2), (12, MP.D24 / 2), (5, 3 + MP.D6 / 2)):
        a, b = app.at(x, y)
        r = app("/api/trace/pipe", x=a, y=b, r=.05)["pipe"]
        assert r["nps"] == {0: '16"', 1: '24"', 2: '6"'}[2 if y > 1 else int(x == 12)], (x, y, r)


def test_library_parts_take_size_and_ends_from_the_drawing(app):
    x, y = app.at(9.3, 0)
    r = one(app("/api/asset/create", type="reducer", params={}, x=x, y=y, fit=True, z=1.5))
    assert abs(r["params"]["Lr"] - .508) < .005
    a, b = app.at(9.0, 0), app.at(9.508, 0)
    for u, v, want in ((a, b, (400, 600)), (b, a, (600, 400))):
        r = one(app("/api/asset/create", type="reducer", params={}, axis=[list(u), list(v)], z=1.5))
        assert (r["params"]["dn"], r["params"]["dn2"]) == want and abs(r["params"]["Lr"] - .508) < .005
    x, y = app.at(6.5, 0)
    v = one(app("/api/asset/create", type="v_gate", params={}, x=x, y=y, fit=True, need=True, z=1.5))
    assert v["params"]["dn"] == 400 and abs(v["params"]["Lv"] - .98) < .02
    x, y = app.at(30, 30)
    assert "No pipe here" in json.dumps(app("/api/asset/create", type="v_gate", params={}, x=x, y=y, fit=True, need=True))


def test_fit_moves_one_end_and_undo_free_preview(app):
    v = one(app("/api/asset/create", type="reducer", params={}, x=20, y=20, rot=0, z=1.5))
    L = v["params"]["Lr"] or .5
    a = [20 - .25, 20.0]
    m = one(app("/api/asset/fit", id=v["id"], a=a, b=[a[0] + .6, a[1] + .6]))
    assert abs(m["rot"] - 45) < .01 and abs(m["params"]["Lr"] - .6 * math.sqrt(2)) < .002 and L
    n = app("/api/asset/fit", id=v["id"], params={"dn2": 80, "od2": 0}, preview=True)
    assert n["items"][0]["params"]["dn2"] == 80 and app.st.s.items[-1].params["dn2"] != 80


POINT = [t.key for t in REGISTRY._t.values() if t.place in ("point", "axis") and t.make == "asset"]


@pytest.mark.parametrize("key", POINT)
def test_every_library_part_can_be_sized_from_its_sides(key):
    """Its other end stays, it reaches the cursor, a third time as long or as wide; the real solid is built for it."""
    it = AS.create(key, {}, x=5, y=7, z=1, rot=30)[0]
    (u0, u1), (v0, v1) = SM._local(it)
    c, s, vm = math.cos(math.pi / 6), math.sin(math.pi / 6), (v0 + v1) / 2
    A, L = (5 + u0 * c - vm * s, 7 + u0 * s + vm * c), 1.37 * (u1 - u0)
    m = SM.resize_part(it, A, (A[0] + L * math.cos(.9), A[1] + L * math.sin(.9)))
    (a0, a1), (b0, b1) = SM._local(m)
    q, bm = math.radians(m.rot), (b0 + b1) / 2
    assert abs(a1 - a0 - L) < .003
    assert math.dist((m.x + a0 * math.cos(q) - bm * math.sin(q), m.y + a0 * math.sin(q) + bm * math.cos(q)), A) < .004
    w = SM.resize_part(it, w=1.37 * (v1 - v0))
    (_, _), (b0, b1) = SM._local(w)
    assert abs(b1 - b0 - 1.37 * (v1 - v0)) < .003
    assert it.params == AS.create(key, {}, x=5, y=7, z=1, rot=30)[0].params                       # the original is untouched


@needs_browser
def test_grips_in_the_page(dxf, tmp_path):
    from fgsuite.web import server
    srv, st, url = server.serve(int(os.environ.get("FGS_TEST_PORT", 8900)) + 41, str(tmp_path / "w"), open_browser=False, block=False)
    try:
        r = subprocess.run(["node", str(Path(__file__).parent / "ui" / "grips.js"), url, dxf, os.environ.get("FGS_SHOTS", "")],
                           capture_output=True, text=True, timeout=240)
        print(r.stdout)
        assert r.returncode == 0, "\n".join(x for x in r.stdout.splitlines() if not x.startswith("OK")) + r.stderr
    finally:
        srv.shutdown()
