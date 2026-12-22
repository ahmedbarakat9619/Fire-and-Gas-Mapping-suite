"""The library routes of the drawing tool (web/lib_api.py)."""
import json

import pytest

from .test_geo_api import web  # noqa: F401  (the same server fixture)


@pytest.fixture()
def post(web):  # noqa: F811
    web("/api/items", {"items": [], "leaks": [], "zones": [], "levels": []})
    return web


def test_place_edit_and_retype(post):
    r = post("/api/asset/create", {"type": "tank", "params": {"D": 4, "H": 5}, "x": 5, "y": 5, "preview": True})
    assert len(r["items"]) == 1 and r["items"][0]["fpx"]["sym"] and not post.st.s.items
    r = post("/api/asset/create", {"type": "tank", "params": {"D": 4, "H": 5}, "x": 5, "y": 5, "leaks": True})
    t = r["items"][0]
    assert t["id"] == "TK001" and t["name"] == "TK001 Vertical storage tank" and r["leaks"] and all(k["status"] == "pending" and k["parent"] == "TK001" for k in r["leaks"])
    r = post("/api/asset/update", {"ids": ["TK001"], "params": {"D": 6, "z0": 1}})
    assert r["items"][0]["params"]["D"] == 6 and r["items"][0]["z0"] == 1 and max(p[0] for p in r["items"][0]["fp"]) == 8
    assert "error" in post("/api/asset/update", {"ids": ["TK001"], "params": {"D": -1}}) and post.st.s.items[0].params["D"] == 6
    r = post("/api/asset/assign", {"ids": ["TK001"], "type": "reactor"})
    assert r["items"][0]["asset"] == "reactor" and r["items"][0]["id"] == "TK001"
    assert "no leak points" in post("/api/asset/leaks", {"ids": ["none"]})["error"]


def test_groups_zones_pipes_and_valves(post):
    r = post("/api/asset/create", {"type": "building", "params": {"L": 8, "W": 5}, "x": 5, "y": 5})
    assert len(r["items"]) == 3 and {i["group"] for i in r["items"]} == {"G01"} and len({i["id"] for i in r["items"]}) == 3
    r = post("/api/asset/create", {"type": "pump", "x": 5, "y": 5, "stack": True})
    assert r["items"][0]["z0"] == 0                        # on the floor slab, whose top is 0
    post("/api/asset/create", {"type": "pipe_run", "params": {"dn": 200, "z0": 2.5}, "path": [[0, 20], [10, 20], [10, 30]]})
    r = post("/api/asset/create", {"type": "v_esdv", "x": 9.8, "y": 25, "on": "P001", "leaks": True})
    v = r["items"][0]
    assert (v["x"], v["y"], v["z"], v["rot"], v["params"]["dn"]) == (10, 25, 2.5, 90, 200) and "DN200" in r["message"]
    r = post("/api/asset/update", {"ids": ["P001"], "params": {"dn": 300}})
    assert r["items"][0]["od"] == pytest.approx(.3239) and r["items"][0]["name"].endswith(r["items"][0]["nps"])
    assert post("/api/asset/info", {"id": "P001"})["info"]["length"] == 20
    r = post("/api/asset/create", {"type": "zone_gas", "params": {"grade": "B"}, "pts": [[0, 0], [10, 0], [10, 9]]})
    assert r["zones"][0]["hazards"] == "gas" and r["zones"][0]["auto_h"] is True and r["zones"][0]["grade"] == "B"
    r = post("/api/asset/create", {"type": "null_zone", "pts": [[50, 50], [55, 50], [55, 55]]})
    s = post.get("/api/state")
    assert "no zone" in s["zone_issues"][0]["text"]
    r = post("/api/asset/create", {"type": "leak", "x": 3, "y": 20.1, "on": "P001"})
    k = r["leaks"][-1]
    assert (k["y"], k["z"], k["status"]) == (20, 2.5, "confirmed")


def test_equipment_stands_on_the_plinth_under_it(post):
    post("/api/asset/create", {"type": "plinth", "params": {"h": .4}, "pts": [[0, 0], [6, 0], [6, 4], [0, 4]]})
    r = post("/api/asset/create", {"type": "pump", "x": 3, "y": 2, "stack": True})
    assert r["items"][0]["mode"] == "stack" and r["items"][0]["z0"] == pytest.approx(.4)
    r = post("/api/asset/create", {"type": "pump", "x": 6, "y": 2, "stack": True})
    assert r["items"][0]["z0"] == 0


def test_presets_and_export_options(post):
    assert len(post("/api/presets")["presets"]) >= 15
    r = post("/api/asset/create", {"preset": next(p["id"] for p in post("/api/presets")["presets"] if p["name"].startswith("Pump Skid")), "x": 3, "y": 3})
    assert len(r["items"]) == 2 and r["leaks"]
    r = post("/api/presets/save", {"ids": [i["id"] for i in r["items"]], "name": "ثلاث قطع"})
    assert r["saved"] == "ثلاث قطع"
    own = [p for p in r["presets"] if p.get("own")]
    n = len(post.st.s.leaks)
    r = post("/api/asset/create", {"preset": own[0]["id"], "x": 30, "y": 3, "rot": 90})
    ids = {i["id"] for i in r["items"]}
    assert len(ids) == 2 and len(r["leaks"]) == 2 * n and {k["parent"] for k in r["leaks"][n:]} <= ids
    data = json.dumps(post("/api/presets/export")["data"])
    assert post("/api/presets/import", {"data": data})["added"] == ["ثلاث قطع (2)"]
    assert "error" in post("/api/presets/import", {"data": "x"}) and "error" in post("/api/presets/delete", {"id": "esdv_valve"})
    assert len([p for p in post("/api/presets/delete", {"id": own[0]["id"]})["presets"] if p.get("own")]) == 1
    assert post("/api/export/options", {"units": "ft", "tess": 48, "porous": "nonsense"})["export"] == {"units": "ft", "tess": 48, "porous": "simplified"}
    post("/api/export/options", {"units": "m", "tess": 24})


def test_stale_exports_are_known_after_a_restart(post, tmp_path):
    post("/api/asset/create", {"type": "tank", "x": 5, "y": 5})
    r = post("/api/export", {})
    assert r["export"]["ok"] and not r["export_stale"]
    src = post.st.s.source
    post("/api/asset/update", {"ids": ["TK001"], "params": {"D": 3}})
    r = post("/api/open", {"path": src})
    assert r["export_stale"] and r["last_export"]["ok"]
    post("/api/asset/update", {"ids": ["TK001"], "params": {"D": 8}})
    assert not post.get("/api/state")["export_stale"]
