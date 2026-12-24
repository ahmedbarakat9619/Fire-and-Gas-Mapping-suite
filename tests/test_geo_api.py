"""The HTTP routes of the drawing engine (web/geo_api.py) on the synthetic drawing."""
import json
import os
import sys
import urllib.error
import urllib.request

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui"))
from fgsuite.web import server  # noqa: E402


@pytest.fixture(scope="module")
def web(tmp_path_factory):
    import make_dxf
    d = tmp_path_factory.mktemp("geo")
    f = str(d / "synthetic.dxf")
    make_dxf.make(f)
    srv, st, url = server.serve(8950, str(d / "work"), open_browser=False, block=False)

    def post(path, body=None):
        r = urllib.request.Request(url.rstrip("/") + path, json.dumps(body or {}).encode(), {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(r, timeout=60) as h:
                return json.load(h)
        except urllib.error.HTTPError as e:
            return {"status": e.code, **json.load(e)}
    post.get = lambda path: json.load(urllib.request.urlopen(url.rstrip("/") + path, timeout=60))
    post.st = st
    assert post("/api/select", {"how": "pick", "x": 0, "y": 0, "r": 1})["status"] == 400      # nothing open yet
    post("/api/open", {"path": f})
    post("/api/origin", {"x": 0, "y": 10})         # the local origin was put at 500000, 3299990 m by itself
    yield post
    srv.shutdown()
    srv.server_close()


@pytest.fixture
def post(web):
    web("/api/items", {"items": [], "bridges": []})
    web("/api/settings", {"defaults": {"trace_gap": .05}})
    return web


def ref(a, b, **k):
    return {"kind": "ref", "cls": "reference", "path": [[*a, 0], [*b, 0]], **k}


def test_registry(web):
    j = web.get("/api/registry")
    assert {"surface", "wall", "vcyl", "pipe", "ref"} <= {t["key"] for t in j["types"]}
    assert {"trim", "extend", "offset", "fillet", "cut", "array"} <= {o["op"] for o in j["ops"]}
    assert j["tolerances"]["screen"]["pick"] == 8


def test_select_and_convert_is_a_diff(post):
    p = post("/api/select", {"how": "pick", "x": 3, "y": 4, "r": .1})["stack"]
    assert p and p[0]["layer"] == "EQUIP"
    i = p[0]["id"]
    cr = post("/api/select", {"how": "box", "x0": 2, "y0": 2, "x1": 4, "y1": 6, "crossing": True})["ids"]
    win = post("/api/select", {"how": "box", "x0": 2, "y0": 2, "x1": 4, "y1": 6, "crossing": False})["ids"]
    assert i in cr and i not in win
    q = {"type": "surface", "ids": [i], "params": {"z0": 1, "h": 2}}
    pre = post("/api/convert", {**q, "preview": True})
    assert len(pre["items"]) == 1 and not web_items(post)
    j = post("/api/convert", q)
    it = j["items"][0]
    assert (it["z0"], it["z1"]) == (1, 3) and j["order"] == [it["id"]] and j["select"] == [it["id"]]
    assert [x["id"] for x in web_items(post)] == [it["id"]]


def web_items(post):
    return post.get("/api/state")["items"]


def test_edit_returns_only_what_changed(post):
    post("/api/items", {"items": [ref((22, 30), (34, 30), id="A"), ref((26, 28), (26, 33), id="B"), ref((40, 0), (41, 0), id="C")]})
    j = post("/api/edit", {"op": "trim", "ids": ["A"], "params": {"at": [23, 30], "to": "model"}})
    assert [i["id"] for i in j["items"]] == ["A"] and not j["removed"] and set(j["order"]) == {"A", "B", "C"}
    xs = sorted(p[0] for p in j["items"][0]["path"])
    assert xs == pytest.approx([26, 34])
    bad = {"op": "fillet", "ids": ["B"], "params": {"r": -5, "i": 0}}
    assert "error" in post("/api/edit", {**bad, "preview": True}) and post("/api/edit", bad)["status"] == 400
    assert len(web_items(post)) == 3                                    # a refused command leaves the model alone


def test_auto_trace_gaps_and_bridge(post):
    q = {"x": 17, "y": 3, "policy": "inner", "holes": True, "r": .2}
    f = post("/api/trace/auto", q)["face"]
    assert len(f["holes"]) == 2 and len(f["closures"]) == 1
    post("/api/settings", {"defaults": {"trace_gap": .01}})
    j = post("/api/trace/auto", q)
    assert j["face"] is None and j["gaps"][0]["d"] == pytest.approx(.04, abs=1e-4)
    fs = [x for x in post("/api/doctor")["findings"] if x["code"] == "micro_gap"]
    r = post("/api/doctor/fix", {"keys": [fs[0]["key"]]})
    assert len(r["bridges"]) == 1 and post("/api/trace/auto", q)["face"]["area"] == pytest.approx(230.86, abs=.02)
    post("/api/items", {"items": [], "bridges": []})
    assert post("/api/trace/auto", q)["face"] is None


def test_magnetic_path(post):
    post("/api/trace/auto", {"x": 17, "y": 3, "r": .2})
    post.st.graph_info()
    p = post("/api/trace/path", {"a": [0, 12], "b": [20, 0], "r": .3, "avoid": [[20, 12]]})["path"]     # over the 40 mm gap
    assert p["pts"] == [[0, 12], [0, 0], [20, 0]]


def test_doctor_repairs_the_model(post):
    bow = {"id": "X", "kind": "prism", "cls": "building", "z0": 0, "z1": 3, "pts": [[24, 2], [28, 6], [28, 2], [24, 6]]}
    post("/api/items", {"items": [bow]})
    assert any(f["ids"] == ["X"] and f["level"] == "error" for f in post("/api/doctor")["findings"])
    j = post("/api/doctor/fix", {"keys": ["*"]})
    assert j["done"] and not any(f["level"] == "error" for f in post("/api/doctor")["findings"])
