"""Smart pick, automatic levels and resizing (core/smart.py, web/smart_api.py) on a synthetic piping plan."""
import itertools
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


PORT = itertools.count()                # a port stays taken for a minute after its server ends


@pytest.fixture()
def app(dxf, tmp_path):
    """The running program with the drawing open: app(path, **body); app.at(x, y) = place in the plan of make_piping."""
    from fgsuite.web import server
    srv, st, url = server.serve(int(os.environ.get("FGS_TEST_PORT", 8900)) + 45 + next(PORT) % 50, str(tmp_path / "w"), open_browser=False, block=False)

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
    i = one(app.pick(.5 + 1, .05, fits=False))                   # inside the pipe, not on a line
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


def test_one_click_on_a_pipe_brings_its_fittings(app):
    r = app.pick(1.5, .05)
    kinds = [i["asset"] or i["kind"] for i in r["items"]]
    assert sorted(kinds) == ["flange", "reducer", "run", "v_ball", "v_check"], r["message"]
    assert "with 1 flange, 2 valves, 1 reducer" in r["message"] and all(abs(i["z"] - 1.5) < 1e-6 for i in r["items"][1:])
    n = len(app.st.s.items)
    for x, y in ((3.3, 0), (2.04, .28), (6.49, 0), (9.25, 0)):
        assert app.pick(x, y).get("same") and len(app.st.s.items) == n                          # nothing twice
    assert "24" in one(app.pick(12, .1))["nps"]                                                 # its reducer is there already


@pytest.fixture(params=[0, 30, 90])
def flanged(app, tmp_path, request):
    f = tmp_path / "flanged.dxf"
    MP.make_flanged(str(f), request.param)
    app("/api/open", path=str(f))
    tf, a = app.st.s.cad_settings().transform(), math.radians(request.param)

    def at(x, y):
        return tuple(round(v, 4) for v in tf.to_local((x * math.cos(a) - y * math.sin(a) + MP.OX) * 1000, (x * math.sin(a) + y * math.cos(a) + MP.OY) * 1000))
    app.at = at
    return app


def test_flanges_valves_and_short_pieces_at_any_angle(flanged):
    app = flanged

    def what(x, y):
        r = app.pick(x, y, preview=True, fits=False)
        i = r["items"][0]
        P = [app.at(q, 0) for q in (0, 1)]
        t = (P[1][0] - P[0][0], P[1][1] - P[0][1])
        s = (i["x"] - P[0][0]) * t[0] + (i["y"] - P[0][1]) * t[1] if i["kind"] == "asset" else None
        return i.get("asset") or i["kind"], i, s
    for x, y in ((2.02, .02), (2.07, .08), (2.11, -.09), (2.16, .03)):                          # neck, plate, plate, neck
        k, i, s = what(x, y)
        assert k == "flange" and i["params"]["dn"] == 80 and abs(s - 2.09) < .003 and abs(i["params"]["ODf"] - .2096) < .002, (x, y, k)
    for x, y in ((4.02, .02), (4.07, .09), (4.16, .03), (4.27, .06), (4.27, -.03), (4.43, -.08), (4.52, .02)):
        k, i, s = what(x, y)
        assert k == "v_ball" and i["params"]["dn"] == 80 and abs(s - 4.27) < .003 and abs(i["params"]["Lv"] - .54) < .004, (x, y, k)
    k, i, s = what(4.62, .02)
    assert k == "run" and i["nps"] == '3"'                                                      # 16 cm between a flange and a reducer
    k, i, s = what(4.78, .02)
    assert k == "reducer" and {i["params"]["dn"], i["params"]["dn2"]} == {80, 150}
    for x, y in ((7.08, .12), (7.3, .05), (7.5, .12), (7.72, -.1)):
        k, i, s = what(x, y)
        assert k == "v_check" and i["params"]["dn"] == 150 and abs(i["params"]["Lv"] - .8) < .004, (x, y, k)
    for x, y in ((9.05, .03), (9.2, .06), (9.33, -.04)):
        k, i, s = what(x, y)
        assert k == "v_ball" and i["params"]["ends"] == "welded" and abs(i["params"]["Lv"] - .4) < .004, (x, y, k)
    assert what(6.1, .3)[0] != "flange" and what(6.1, .05)[0] == "run"                          # a support is no flange
    assert what(1.01, .02)[1].get("nps") == '3"'                                                # not the valve behind the pipe
    r = app.pick(3, .02)
    assert sorted(i["asset"] or "run" for i in r["items"]) == ["flange", "reducer", "run", "v_ball"], r["message"]
    r = app.pick(8.5, .02)
    assert sorted(i["asset"] or "run" for i in r["items"]) == ["run", "v_ball", "v_check"], r["message"]
    assert not app.st.s.leaks or all("gap" not in k.note for k in app.st.s.leaks)


def test_a_valve_with_its_pipe_flanges_keeps_them_when_it_is_resized():
    it = AS.create("v_ball", {"dn": 80, "Lv": .54, "c1": .09, "c2": .09, "ODf": .21, "tk": .038}, x=0, y=0, z=1, rot=0)[0]
    (u0, u1), (v0, v1) = SM._local(it)
    assert abs(u1 - u0 - .54) < .002 and abs(u0 + .27) < .002 and abs(v1 - v0 - .21) < .003
    m = SM.resize_part(it, (-.27, 0), (.43, 0))
    assert abs(m.params["Lv"] - .7) < .002 and (m.params["c1"], m.params["c2"]) == (.09, .09)
    f = AS.create("flange", {"dn": 80, "tk": .04, "ODf": .21, "c1": .05, "c2": 0}, x=0, y=0, z=1, rot=0)[0]
    (u0, u1), _ = SM._local(f)
    assert abs(u0 + .09) < .002 and abs(u1 - .04) < .002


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
    p = one(app.pick(1.5, .05, cl=2.2, fits=False))
    lv = lambda path, **k: app("/api/smart/level", path=[list(app.at(*q)) for q in path], od=.1143, cl=1.5, **k)  # noqa: E731
    assert (lv([(1, 0), (1, 4)])["z"], lv([(1, 0), (1, 4)])["from"]) == (2.2, p["id"])
    assert lv([(1, 0), (1, 4)], cl_fixed=True)["z"] == 1.5 and lv([(30, 30), (31, 30)])["z"] == 1.5
    big = one(app.pick(12, .1, fits=False))                       # beyond the reducer, in line with the 16"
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


def test_a_pipe_that_only_passes_over_is_no_leak(app, tmp_path):
    """Three gaps in a pipe: another pipe over it, a branch that hides it, and a real open gap."""
    import ezdxf
    doc = ezdxf.new("R2018", units=4)
    m = doc.modelspace()

    def ln(*p):
        m.add_line(*[((x + MP.OX) * 1000, (y + MP.OY) * 1000) for x, y in p])
    for y in (-.0841, .0841):
        for x0, x1 in ((0, 2), (2.32, 5), (5.32, 8), (8.3, 10)):
            ln((x0, y), (x1, y))
    for x in (0, 10, 8, 8.3):
        ln((x, -.0841), (x, .0841))
    for x in (2, 2.32):
        ln((x, -2), (x, 2))
    for x in (5, 5.32):
        ln((x, -2), (x, .0841))
    f = tmp_path / "cross.dxf"
    doc.saveas(f)
    app("/api/open", path=str(f))
    tf = app.st.s.cad_settings().transform()
    x, y = tf.to_local((1 + MP.OX) * 1000, (.02 + MP.OY) * 1000)
    r = app("/api/smart/pick", x=x, y=y, r=.05, cl=1.5, stack=True, levels=True)
    assert r["items"][0]["nps"] == '6"' and len(r["items"][0]["path"]) == 2, r["message"]
    at = [round(tf.to_dxf(k.x, k.y)[0] / 1000 - MP.OX, 1) if hasattr(tf, "to_dxf") else round(k.x - x + 1, 1) for k in app.st.s.leaks]
    assert at == [8.2] or at == [8.1], (at, r["message"])


def test_only_solids_that_changed_are_made_and_sent_again(monkeypatch):
    from fgsuite.core import cad_convert as K
    sq = [[0, 0], [4, 0], [4, 4], [0, 4]]
    s = K.Session(source="", name="t", settings={}, info={})
    s.items = [K.Item("A", "prism", "slab", "A", pts=sq, z0=0, z1=1), K.Item("B", "vcyl", "vessel", "B", x=9, y=0, r=1, z0=0, z1=3),
               K.Item("H", "prism", "pit", "H", pts=[[1, 1], [2, 1], [2, 2], [1, 2]], z0=.5, z1=1, parent="A", mode="hole")]
    a = K.mesh_json(s)["items"]
    assert [m["id"] for m in a] == ["A", "B", "H"] and all(m["tri"] for m in a)
    have, full = {m["id"]: m["key"] for m in a}, {m["id"]: m for m in a}
    made = []
    f = K.surface_mesh
    monkeypatch.setattr(K, "surface_mesh", lambda s, what="solid", only=None: made.append(sorted(only)) or f(s, what, only))
    assert not any("tri" in m for m in K.mesh_json(s, have)["items"]) and not made
    s.items[1].name, s.items[1].color = "tank", "#ff0000"                                       # looks only
    assert not any("tri" in m for m in K.mesh_json(s, have)["items"]) and not made
    s.items[1].r = 1.5
    assert [m["id"] for m in K.mesh_json(s, have)["items"] if "tri" in m] == ["B"] and made == [["B"]]
    s.items[2].pts = [[1, 1], [3, 1], [3, 3], [1, 3]]                                           # the surface it is cut in changes too
    b = {m["id"]: m for m in K.mesh_json(s, have)["items"]}
    assert "tri" in b["A"] and "tri" in b["H"] and b["A"]["tri"] != full["A"]["tri"]
    s.items[2].include = False
    assert [m["id"] for m in K.mesh_json(s)["items"]] == ["A", "B"]
    f0 = {m["id"]: K._triangles(m) for m in f(s, "all")}
    assert {m["id"]: {"tri": m["tri"], "open": m["open"]} for m in K.mesh_json(s)["items"]} == f0


@pytest.mark.parametrize("deg", [0, 30, 90])
def test_bow_ties_branches_and_brackets(app, tmp_path, deg):
    """The usual valve symbol, two triangles point to point, is one valve: drawn corner to corner or as four short lines,
    with or without a circle. The stub of a branch is no reducer and a drum beside the pipe is no flange."""
    import ezdxf
    doc = ezdxf.new("R2018", units=4)
    m = doc.modelspace()
    a = math.radians(deg)

    def ln(*p):
        m.add_line(*[((x * math.cos(a) - y * math.sin(a) + MP.OX) * 1000, (x * math.sin(a) + y * math.cos(a) + MP.OY) * 1000) for x, y in p])
    d, X = .1619, [(2, 2.635), (5, 5.635), (8, 8.635)]                                          # 12" pipe, three valves
    for x0, x1 in ((0, 2), (2.635, 5), (5.635, 8), (8.635, 12)):
        for y in (-d, d):
            if x0 != 8.635 or y < 0:
                ln((x0, y), (x1, y))
        ln((x0, -d), (x0, d)), ln((x1, -d), (x1, d))
    ln((8.635, d), (10, d)), ln((10.51, d), (12, d))
    ln((0, 0), (12, 0))
    for i, (x0, x1) in enumerate(X):
        c = (x0 + x1) / 2
        if i == 1:
            for x in (x0, x1):
                ln((x, -d), (c, 0)), ln((x, d), (c, 0))
        else:
            ln((x0, -d), (x1, d)), ln((x0, d), (x1, -d))
        if i == 2:
            q = [(c + .14 * math.cos(k * math.pi / 12), .14 * math.sin(k * math.pi / 12)) for k in range(25)]
            for e in zip(q, q[1:]):
                ln(*e)
        ln((c, 0), (c, .37)), ln((c - .15, .37), (c + .15, .37))                                 # stem and wheel
    ln((10, 0), (10, .25)), ln((10.51, 0), (10.51, .25)), ln((10, .25), (10.12, .25)), ln((10.39, .25), (10.51, .25))   # branch, stepped
    ln((10.12, .25), (10.12, 3)), ln((10.39, .25), (10.39, 3)), ln((10.12, .4), (10.39, .4)), ln((10.255, 0), (10.255, 3))
    f = tmp_path / "bow.dxf"
    doc.saveas(f)
    app("/api/open", path=str(f))
    tf = app.st.s.cad_settings().transform()
    at = lambda x, y: tf.to_local((x * math.cos(a) - y * math.sin(a) + MP.OX) * 1000, (x * math.sin(a) + y * math.cos(a) + MP.OY) * 1000)  # noqa: E731
    pick = lambda x, y, **k: app("/api/smart/pick", **{"x": at(x, y)[0], "y": at(x, y)[1], "r": .05, "cl": 1.5, "stack": True, "levels": True, **k})  # noqa: E731
    for i, (x0, x1) in enumerate(X):
        for x, y in ((x0 + .06, .02), (x0 + .2, -.03), (x1 - .06, .1), (x1 - .15, -.02)):
            it = pick(x, y, preview=True)["items"][0]
            assert it["asset"] == ("v_ball" if i == 2 else "v_gate") and abs(it["params"]["Lv"] - .635) < .004 and it["params"]["dn"] == 300, (i, x, y, it["asset"], it["params"])
            assert math.dist((it["x"], it["y"]), at((x0 + x1) / 2, 0)) < .004
    r = pick(1, .05)
    assert sorted(i["asset"] or i["kind"] for i in r["items"]) == ["run", "v_ball", "v_gate", "v_gate"], r["message"]
    assert not app.st.s.leaks
    for x, y in ((10.05, .2), (10.45, .2), (10.2, .3)):
        q = pick(x, y, preview=True)
        assert not [i for i in q.get("items", []) if i["asset"] == "reducer"], (x, y, q.get("message"))


def test_lines_that_lead_back_do_not_hold_the_program():
    """A coil: two edges a pipe apart that go round and round. It used to be followed for 600 m."""
    from fgsuite.core import shapes as SH
    from fgsuite.core.surface_graph import PlanarGraph
    S = []
    for r in (.5, .5603):
        P = [(r * math.cos(k * math.pi / 24), r * math.sin(k * math.pi / 24)) for k in range(49)]
        S += [[*p, *q] for p, q in zip(P, P[1:])]
    g = PlanarGraph(S, snap=.002, gap=0.0, close_gaps=False)
    import time
    t = time.perf_counter()
    p = SH.trace_pipe(g, .5, 0.0, .003, od=.0603)
    assert time.perf_counter() - t < 1.0 and p.get("length", 0) < 8, p
    # and a long straight pipe is walked in strides
    n = [0]
    h = SH._Rays.hits
    try:
        SH._Rays.hits = lambda self, *a, **k: n.__setitem__(0, n[0] + 1) or h(self, *a, **k)
        g = PlanarGraph([[0, 0, 200, 0], [0, .0603, 200, .0603]], snap=.002, gap=0.0, close_gaps=False)
        p = SH.trace_pipe(g, 100, 0.0, .003, od=.0603)
    finally:
        SH._Rays.hits = h
    assert abs(p["length"] - 200) < .05 and n[0] < 2000, (p["length"], n[0])


def test_small_parts_on_the_loading_arm_layer_are_not_arms(app):
    arm = one(app.pick(0, 8))
    assert arm["asset"] == "loading_arm"
    s = app.st.s
    x, y = arm["x"], arm["y"]
    sq = lambda x, y, a: [[x, y], [x + a, y], [x + a, y + a], [x, y + a]]  # noqa: E731
    lay = arm["layer"]
    assert SM.class_of(s, sq(x + 40, y, .25), lay)["cls"] == "structure"                        # a bracket of a rail
    assert SM.class_of(s, sq(x + 40, y, .6), lay)["type"] == "loading_arm"                      # the next arm
    assert SM.class_of(s, sq(x + .5, y, .6), lay)["type"] == ""                                 # the plinth of the one that is there
    from fgsuite.core.cad_convert import Item
    s.items = [Item("ST9", "prism", "structure", "ST9", layer=lay, pts=sq(x + 40, y, .25), z0=0, z1=1)]
    assert SM.class_of(s, sq(x + 44, y, .6), lay)["type"] == "loading_arm"                      # a bracket modelled before changes nothing
    assert SM.class_of(s, sq(x + 44, y, .25), lay)["like"] == "ST9"


def _arms(path, deg, boom=0.0):
    """Two loading arms (a square base with a round riser, lines and bolts) fed by 16" pipes from +y; the second pipe ends in
    a reducer. ``boom`` = the first arm is drawn stretched out that far to -x."""
    import ezdxf
    doc = ezdxf.new("R2018", units=4)
    m, a = doc.modelspace(), math.radians(deg)
    P = lambda x, y: ((x * math.cos(a) - y * math.sin(a) + MP.OX) * 1000, (x * math.sin(a) + y * math.cos(a) + MP.OY) * 1000)  # noqa: E731

    def ln(*pts, lay="0"):
        for u, v in zip(pts, pts[1:]):
            m.add_line(P(*u), P(*v), dxfattribs={"layer": lay})
    A, r = "MARINE LOADING ARM", .2032
    for cx in (0, 6):
        ln((cx - 1, -1), (cx + 1, -1), (cx + 1, 1), (cx - 1, 1), (cx - 1, -1), lay=A)
        for sx, sy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):                                       # four stiffeners
            ln((cx + .3 * sx, .25 * sy), (cx + .9 * sx, .85 * sy), (cx + .9 * sx, .95 * sy), (cx + .25 * sx, .3 * sy), lay=A)
        m.add_circle(P(cx, 0), 350, dxfattribs={"layer": A})
        y = 1.6 if cx == 0 else 3.4
        for s in (-r, r):
            ln((cx + s, y), (cx + s, 12))
        ln((cx - r, y), (cx + r, y)), ln((cx - r, 12), (cx + r, 12)), ln((cx + 1.1, .16), (cx + 2.4, .16)), ln((cx + 1.1, -.16), (cx + 2.4, -.16))   # a short piece of the arm
    ln((6 - r, 3.4), (6 - .1, 2.9), (6 + .1, 2.9), (6 + r, 3.4))
    if boom:
        ln((-.35, .1), (-boom, .1), (-boom, -.1), (-.35, -.1), lay=A)
    doc.saveas(path)
    return lambda s, x, y: s.cad_settings().transform().to_local(*P(x, y))


@pytest.mark.parametrize("deg", [0, 30, 90])
def test_a_loading_arm_stands_on_its_riser_and_points_away_from_its_pipe(app, tmp_path, deg):
    f = tmp_path / "arms.dxf"
    to = _arms(f, deg)
    app("/api/open", path=str(f))
    s = app.st.s

    def pick(x, y, **k):
        q = to(s, x, y)
        return app("/api/smart/pick", x=q[0], y=q[1], r=.05, cl=1.5, stack=True, levels=True, **k)

    def is_at(it, x, y, rot):
        assert it["asset"] == "loading_arm" and math.dist((it["x"], it["y"]), to(s, x, y)) < .01, it
        assert abs((it["rot"] - rot + 180) % 360 - 180) < .3, (it["rot"], rot)
    for cx in (0, 6):                                            # any part of the base, before a pipe is modelled
        for q in ((cx - .8, 0), (cx, .8), (cx, 0)):
            is_at(one(pick(*q, preview=True)), cx, 0, 270 + deg)
    assert [i["asset"] or i["kind"] for i in pick(0, 6)["items"]][0] == "run"
    r = pick(-.8, 0)
    is_at(one(r), 0, 0, 270 + deg)
    assert "points away from its 16\" pipe" in r["message"]
    is_at(one(pick(5.2, 0, preview=True)), 6, 0, 270 + deg)
    arm = next(i for i in s.items if i.asset == "loading_arm")   # the engineer turns and lengthens the first one
    arm.rot, arm.params["reach"] = (250 + deg) % 360, 9.0
    q = pick(5.2, 0)
    is_at(one(q), 6, 0, 250 + deg)
    assert one(q)["params"]["reach"] == 9 and f"turned like {arm.id}" in q["message"]


def test_a_stretched_loading_arm_points_where_it_is_drawn(app, tmp_path):
    f = tmp_path / "arms.dxf"
    to = _arms(f, 0, boom=8.0)
    app("/api/open", path=str(f))
    q = to(app.st.s, 0, .8)
    it = one(app("/api/smart/pick", x=q[0], y=q[1], r=.05, cl=1.5, stack=True, levels=True))
    assert it["rot"] == 180 and it["params"]["reach"] == pytest.approx(8, abs=.02)


def test_pick_takes_what_is_under_the_cursor(app):
    """Wherever the click is: what comes back lies under it, never the thing beside it."""
    from fgsuite.web import smart_api as SA
    s, bad, n = app.st.s, [], 0
    ext = s.window if getattr(s, "window", None) else None
    g = app.st.trace_graph(purpose="snap")
    lo, hi = g.nodes.min(0) if hasattr(g, "nodes") else g.N.min(0), g.nodes.max(0) if hasattr(g, "nodes") else g.N.max(0)
    del ext
    for i in range(14):
        for j in range(9):
            x, y = lo[0] + (hi[0] - lo[0]) * (i + .37) / 14, lo[1] + (hi[1] - lo[1]) * (j + .41) / 9
            d = {"x": float(x), "y": float(y), "r": .05, "policy": "inner", "max_gap": .05, "cl": 1.5, "stack": True, "levels": True}
            try:
                items, _l, _m, _same = SA._found(app.st, d)
            except ValueError:
                continue
            n += bool(items)
            if items and not any(SA._holds(k, x, y, 1.0 if k.kind == "asset" else 0.0) for k in items):
                bad.append((round(x, 2), round(y, 2), [k.cls for k in items]))
    assert n >= 5 and not bad, (n, bad)


def test_a_closed_shape_on_the_piping_layer_is_picked_itself(tmp_path):
    import ezdxf

    from fgsuite.web import server
    from fgsuite.web import smart_api as SA
    doc = ezdxf.new("R2018", setup=True)
    doc.header["$INSUNITS"] = 6
    m = doc.modelspace()
    for y in (0, .3239, 1.0, 1.3239):                                         # two pipes side by side ...
        m.add_line((0, y), (20, y), dxfattribs={"layer": "PIPING"})
    m.add_lwpolyline([(5, 2), (7, 2), (7, 3.2), (5, 3.2)], close=True, dxfattribs={"layer": "PIPING"})        # ... and a pump base drawn on their layer
    doc.saveas(tmp_path / "p.dxf")
    st = server.State(str(tmp_path / "w"))
    st.open(str(tmp_path / "p.dxf"))
    tf = st.s.cad_settings().transform()
    k = {"r": .05, "policy": "inner", "max_gap": .05, "cl": 1.5, "stack": True, "levels": True}

    def pick(x, y):
        a, b = tf.to_local(x, y)
        return a, b, SA._found(st, {"x": a, "y": b, **k})[0]
    a, b, box = pick(6, 2.6)
    assert len(box) == 1 and box[0].kind != "run" and SA._holds(box[0], a, b), box
    for y, od in ((.15, .3239), (1.15, .3239)):
        a, b, p = pick(10, y)
        assert p[0].kind == "run" and SA._holds(p[0], a, b) and abs(p[0].od - od) < .06, p
    try:
        a, b, gap = pick(10, .66)                                       # between the two: neither of them
    except ValueError:
        gap = []
    assert all(SA._holds(i, a, b) for i in gap), gap
    st.flush()
