"""One part of a drawing is one answer: the same flange, valve or pipe from every point of it, from every tool and on every
heading, through to the exported 3D model (synthetic drawing: tests/ui/make_piping.make_station)."""
import json
import math
import os
import subprocess
from pathlib import Path

import ezdxf
import pytest

from .test_browser_ui import needs_browser
from .test_smart import MP, app, dxf, one  # noqa: F401


@pytest.fixture(params=[0, 30, 90, 217])
def station(app, tmp_path, request):  # noqa: F811
    f, d = tmp_path / "station.dxf", request.param
    app.k = MP.make_station(str(f), d)
    app("/api/open", path=str(f))
    tf, a = app.st.s.cad_settings().transform(), math.radians(d)

    def at(x, y=0.0):
        return tuple(round(v, 4) for v in tf.to_local((x * math.cos(a) - y * math.sin(a) + MP.OX) * 1000, (x * math.sin(a) + y * math.cos(a) + MP.OY) * 1000))
    app.at = at
    return app


def parts(r):
    return sorted((i["asset"] or i["kind"], round(i["params"]["dn"]) if i["asset"] else i["nps"]) for i in r["items"])


LINE = [("flange", 400), ("flange", 400), ("run", '16"'), ("v_check", 400)]


def test_the_same_part_from_every_point_of_it(station):
    k = station.k
    for x, y in ((4.03, .1), (4.06, -.21), (4.14, .3), (4.182, .05), (4.182, -.3), (4.21, .3), (4.3, .1), (4.33, -.12)):
        i = one(station.pick(x, y, preview=True, fits=False))
        assert i["asset"] == "flange" and i["params"]["dn"] == 400 and abs(i["params"]["ODf"] - .686) < .004, (x, y, i["asset"] or i["kind"])
        assert math.dist((i["x"], i["y"]), station.at(k["joint"] - .02)) < .04, (x, y)
    ref = None
    for x, y in ((5.25, .1), (5.34, .3), (5.38, -.3), (5.6, .1), (5.8, .21), (6.0, -.2), (6.2, 0.05), (6.34, .3), (6.45, -.1)):
        i = one(station.pick(x, y, preview=True, fits=False))
        assert i["asset"] == "v_check" and i["params"]["dn"] == 400 and i["params"]["ends"] == "flanged", (x, y, i["asset"] or i["kind"])
        assert abs(i["params"]["Lv"] - k["Lv"]) < .01 and math.dist((i["x"], i["y"]), station.at(k["valve"])) < .01, (x, y)
        ref = ref or i["params"]
        assert i["params"] == ref, (x, y)


def test_the_same_line_from_every_piece_of_it(station):
    k = station.k
    for x, y in ((1, .05), (3.7, -.1), (4.8, .02), (5.0, -.1), (k["up"], 1.2), (k["up"] + .1, 3), (k["up"], 5.8)):
        r = station.pick(x, y, preview=True)
        assert parts(r) == LINE, (x, y, r["message"])
        p = next(i for i in r["items"] if i["kind"] == "run")["path"]
        e = sorted([p[0][:2], p[-1][:2]], key=lambda q: math.dist(q, station.at(0)))
        assert math.dist(e[0], station.at(0)) < .02 and math.dist(e[1], station.at(k["up"], 6.0)) < .3, (x, y, e)


def test_every_tool_gives_the_same_part(station):
    k = station.k
    x, y = station.at(1, .05)
    r = station("/api/trace/pipe", x=x, y=y, r=.05, fits=True)["pipe"]
    assert r["nps"] == '16"' and sorted(f["asset"] for f in r["fits"]) == ["flange", "flange", "v_check"]
    x, y = station.at(5.9, .05)
    v = one(station("/api/asset/create", type="v_check", params={}, x=x, y=y, fit=True, need=True, z=1.5))
    assert v["params"]["dn"] == 400 and abs(v["params"]["Lv"] - k["Lv"]) < .02 and math.dist((v["x"], v["y"]), station.at(k["valve"])) < .02
    a, b = station.at(2, MP.D16 / 2), station.at(2, -MP.D16 / 2)
    e = station("/api/trace/pipe_edges", p1=a, p2=b, r=.05)["pipe"]
    assert e["nps"] == '16"' and abs(e["od"] - MP.D16) < .002


def test_unrelated_lines_are_no_pipe(station):
    k = station.k
    for x, y in ((k["elbow"][0] + .35, -2.5), (4.2, 2), (4.23, -2), (k["up"], 8)):               # beams, the drum
        r = station.pick(x, y, preview=True, fits=False)
        assert all(i["kind"] != "run" and not i.get("asset") for i in r.get("items", [])), (x, y, r["message"])
    r = one(station.pick(4.8, -.6, preview=True, fits=False))
    assert r["nps"] == '2"'                                                                     # the thin line beside it


def test_the_line_reaches_the_exported_model(station, tmp_path):
    station.pick(1, .05)
    n = {i.id: i for i in station.st.s.items}
    assert sorted(i.asset for i in n.values() if i.asset) == ["flange", "flange", "v_check"]
    r = station("/api/export", out_dir=str(tmp_path / "out"))["export"]
    assert r["ok"], r["checks"]
    f = next(v for v in r["files"].values() if v.endswith(".dxf") and "3D" in v.upper())
    faces = [e for e in ezdxf.readfile(f).modelspace() if e.dxftype() in ("3DFACE", "MESH", "POLYLINE")]
    tf = station.st.s.cad_settings().transform()
    for i in n.values():
        if i.asset:                                              # the full width of its flanges is there
            P = [tuple(v)[:3] for e in faces if e.dxftype() == "3DFACE" for v in (e.dxf.vtx0, e.dxf.vtx1, e.dxf.vtx2, e.dxf.vtx3)]
            near = [p for p in P if min(math.dist(p[:2], (i.x, i.y)), math.dist(tf.to_local(*p[:2]), (i.x, i.y))) < 1.0]
            assert near and max(p[2] for p in near) - min(p[2] for p in near) > .66


@needs_browser
def test_the_whole_way_of_a_drawing_in_the_page(tmp_path, monkeypatch):
    from fgsuite.web import server
    f, out = tmp_path / "station.dxf", tmp_path / "Chosen folder"
    k = MP.make_station(str(f))
    monkeypatch.setenv("FG_PICK_FOLDER", str(out))
    srv, st, url = server.serve(int(os.environ.get("FGS_TEST_PORT", 8900)) + 47, str(tmp_path / "w"), open_browser=False, block=False)
    try:
        r = subprocess.run(["node", str(Path(__file__).parent / "ui" / "workflow.js"), url, str(f), str(out), json.dumps(k), os.environ.get("FGS_SHOTS", "")],
                           capture_output=True, text=True, timeout=120)
        print(r.stdout)
        assert r.returncode == 0, "\n".join(x for x in r.stdout.splitlines() if not x.startswith("OK")) + r.stderr
    finally:
        srv.shutdown()
        srv.server_close()
