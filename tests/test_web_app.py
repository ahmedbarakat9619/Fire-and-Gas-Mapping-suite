"""The unified web app: shell page, study API over HTTP, drawing -> study, save / open, single instance."""
import json
import os
import urllib.error
import urllib.request

import pytest

import sys

sys.path.insert(0, os.path.dirname(__file__))
from test_shapes import _piping_drawing as _piping_dxf  # noqa: E402  synthetic piping drawing (public)


def _client(url):
    def post(p, d=None):
        r = urllib.request.Request(url + p.lstrip("/"), data=json.dumps(d or {}).encode(), method="POST")
        return json.loads(urllib.request.urlopen(r).read())

    def get(p):
        return json.loads(urllib.request.urlopen(url + p.lstrip("/")).read())
    return post, get


def test_study_api_end_to_end(tmp_path):
    from fgsuite.web.server import serve
    srv, st, url = serve(port=8871, workdir=str(tmp_path / "work"), open_browser=False, block=False)
    post, get = _client(url)
    try:
        page = urllib.request.urlopen(url).read().decode()
        assert "WSX.layout" in page and "https://" not in page.split("<script>")[1]
        s = get("/study/state")
        assert s["refs"]["flame_lib"] and s["project"]["zones"] == []
        s = post("/study/demo")
        p = s["project"]
        z = p["zones"][0]
        assert s["derived"]["ranking"][z["id"]]["fire"]["grade"] == "B"
        # edit in the page -> whole project back -> derived data follows
        p["equipment"][0]["pressure_psig"] = 1500
        s = post("/study/project", {"project": p})
        assert s["dirty"] and s["project"]["equipment"][0]["pressure_psig"] == 1500
        c = post("/study/coverage", {"zone": z["id"], "hazard": "fire"})
        assert c["n_points"] > 0 and len(c["cells"]) == c["nx"] * c["ny"] and c["verdict"] in ("PASS", "MARGINAL", "FAIL")
        lv = post("/study/coverage", {"zone": z["id"], "hazard": "fire", "level": 0})
        assert lv["level"] == 0
        o = post("/study/optimise", {"zone": z["id"], "hazard": "fire", "target": 0.99, "k": 1, "n": 2, "spacing": 4})
        assert len(o["history"]) >= 1
        e = post("/study/effectiveness", {"arch": "1oo2"})
        assert "cases" in e
        f = post("/study/d3d/export", {"what": "handover"})["file"]
        assert os.path.isfile(f)
        assert urllib.request.urlopen(url + "api/file?path=" + urllib.parse.quote(f)).status == 200
        assert os.path.isfile(post("/study/report/register")["file"])
        fp = str(tmp_path / "my study.fgs")
        s = post("/study/save", {"path": fp})
        assert s["saved"] == fp and not s["dirty"] and os.path.isfile(fp)
        post("/study/new")
        s = post("/study/open", {"path": fp})
        assert s["path"] == fp and s["project"]["equipment"][0]["pressure_psig"] == 1500
        with pytest.raises(urllib.error.HTTPError) as ei:
            post("/study/nope")
        assert ei.value.code == 404
        with pytest.raises(urllib.error.HTTPError) as ei:
            post("/study/coverage", {"zone": "missing", "hazard": "fire"})
        assert ei.value.code == 400
        assert post("/api/ping")["ok"]
    finally:
        srv.shutdown()
        srv.server_close()


def test_drawing_to_study(tmp_path):
    from fgsuite.web.server import serve
    dxf = _piping_dxf(str(tmp_path / "piping.dxf"))
    srv, st, url = serve(port=8881, workdir=str(tmp_path / "work"), open_browser=False, block=False)
    post, get = _client(url)
    try:
        with pytest.raises(urllib.error.HTTPError):
            post("/study/from_drawing")  # no drawing yet -> clear 400 message
        post("/api/open", {"path": dxf})
        post("/api/trace/build")
        r = post("/api/trace/pipe", {"x": 1.0, "y": 0.0, "r": 0.05})["pipe"]
        assert len(r["path"]) >= 3
        items = [{"id": "P1", "kind": "run", "cls": "pipe", "name": "P1", "path": [[x, y, 1.0] for x, y in r["path"]],
                  "od": r["od"], "nps": r["nps"], "bend": 1.5},
                 {"id": "V1", "kind": "vcyl", "cls": "vessel", "name": "V1", "x": 5, "y": 3, "r": 0.8, "z0": 0, "z1": 3}]
        post("/api/items", {"items": items})
        s = post("/study/from_drawing", {"leaks": True})
        n = s["synced"]
        assert n["runs"] >= 2 and n["obstacles"] == 1
        legs = [x for x in s["project"]["pipe_runs"] if x["source"] == "drawing"]
        assert len(legs) == n["runs"] and all(abs(x["z1"] - 1.0) < 1e-6 for x in legs)
        # again: replaced, not duplicated
        s = post("/study/from_drawing", {"leaks": True})
        assert len([x for x in s["project"]["pipe_runs"] if x["source"] == "drawing"]) == n["runs"]
    finally:
        srv.shutdown()
        srv.server_close()


def test_single_instance(tmp_path):
    from fgsuite.web import server as S
    wd = str(tmp_path / "work")
    srv, st, url = S.serve(port=8891, workdir=wd, open_browser=False, block=False)
    try:
        assert S._running_copy(wd) == (url, S.TOOL_VERSION)
        srv2, st2, url2 = S.serve(port=8895, workdir=wd, open_browser=False, block=False, app_mode=True)
        assert srv2 is None and url2 == url  # the running copy is reused, no second server
    finally:
        srv.shutdown()
        srv.server_close()
        S._release_lock(st)
    assert S._running_copy(wd) is None
