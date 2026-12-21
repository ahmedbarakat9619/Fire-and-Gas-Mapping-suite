"""DXF -> Detect3D converter (core engine + local web server), synthetic drawing only."""
import json
import os
import urllib.error
import urllib.parse
import urllib.request

import ezdxf
import pytest

from fgsuite.core import cad_convert as K


def _drawing(path):
    doc = ezdxf.new("R2018")
    doc.header["$INSUNITS"] = 6  # wrong on purpose: coordinates are mm
    m = doc.modelspace()
    for n in ("PIPING", "EQUIPMENT", "BUILDING", "TANKS", "TEXT", "TITLE"):
        doc.layers.add(n)
    # 12" pipe, two edges, with a 0.6 m valve gap
    for y in (9000 - 161.95, 9000 + 161.95):
        m.add_line((2000, y), (7700, y), dxfattribs={"layer": "PIPING"})
        m.add_line((8300, y), (14000, y), dxfattribs={"layer": "PIPING"})
    m.add_circle((10500, 9000), 30, dxfattribs={"layer": "PIPING"})  # small-bore connection
    m.add_text("CL EL 1200", dxfattribs={"layer": "TEXT"}).set_placement((3000, 9600))
    # equipment: closed polyline with a height text inside
    m.add_lwpolyline([(3000, 2000), (6000, 2000), (6000, 4000), (3000, 4000)], close=True, dxfattribs={"layer": "EQUIPMENT"})
    m.add_text("H=2200", dxfattribs={"layer": "TEXT"}).set_placement((3500, 3000))
    # L-shaped building made of separate LINEs (concave outline)
    pts = [(9000, 1000), (15000, 1000), (15000, 5000), (12000, 5000), (12000, 3000), (9000, 3000)]
    for a, b in zip(pts, pts[1:] + pts[:1]):
        m.add_line(a, b, dxfattribs={"layer": "BUILDING"})
    m.add_circle((18000, 9000), 1500, dxfattribs={"layer": "TANKS"})  # vessel
    m.add_lwpolyline([(0, 0), (20000, 0), (20000, 15000), (0, 15000)], close=True, dxfattribs={"layer": "TITLE"})
    doc.saveas(path)
    return path


def test_engine_end_to_end(tmp_path):
    s = K.open_drawing(_drawing(str(tmp_path / "plant.dxf")))
    assert s.settings["units"] == "mm"
    assert s.roles["PIPING"] == "piping" and s.roles["EQUIPMENT"] == "equipment" and s.roles["BUILDING"] == "building"
    assert s.roles["TANKS"] == "equipment" and s.roles["TEXT"] == "annotation" and s.roles["TITLE"] == "hide"
    K.set_window_local(s, -1, -1, 21, 16)
    K.set_origin_local(s, 1.0, 0.5)
    assert abs(s.settings["origin_x"] - 1000) < 1e-6
    summ = K.recognise(s)
    assert summ["pipe"] >= 1 and summ["valve"] == 1 and summ["vessel"] == 1
    pipe = next(i for i in s.items if i.kind == "pipe" and i.include)
    assert pipe.nps == '12"' and abs(pipe.z - 1.2) < 1e-6        # elevation text applied
    eq = next(i for i in s.items if i.cls == "equipment" and i.kind == "prism")
    assert abs(eq.z1 - 2.2) < 1e-6                                # H=2200 inside the outline
    bld = next(i for i in s.items if i.cls == "building")
    assert len(bld.pts) == 6                                       # loop of lines found, concave kept
    ves = next(i for i in s.items if i.kind == "vcyl")
    assert abs(ves.r - 1.5) < 1e-3 and abs(ves.x - 17.0) < 1e-3
    assert any(l.kind == "small_bore" for l in s.leaks)
    s.leaks[0].confirmed = True
    res = K.export_all(s, str(tmp_path / "out"))
    assert res["ok"], res["checks"]
    assert res["checks"]["3d"]["items"] == sum(1 for i in s.items if i.include)
    for f in res["files"].values():
        assert os.path.exists(f)
    s2 = K.Session.load(res["files"]["session"])
    assert len(s2.items) == len(s.items) and s2.settings == s.settings


def test_units_change_keeps_items_on_drawing(tmp_path):
    s = K.open_drawing(_drawing(str(tmp_path / "plant.dxf")))
    K.recognise(s)
    ves = next(i for i in s.items if i.kind == "vcyl")
    K.set_units(s, "m")              # 1000x bigger frame: the item must follow the drawing
    assert abs(ves.r - 1500) < 1e-6
    K.set_units(s, "mm")
    assert abs(ves.r - 1.5) < 1e-6


def test_triangulate_concave():
    pts = [(0, 0), (6, 0), (6, 4), (3, 4), (3, 2), (0, 2)]
    tris = K._triangulate(pts)
    assert len(tris) == 4
    area = sum(abs(K._area([pts[a], pts[b], pts[c]])) for a, b, c in tris)
    assert abs(area - abs(K._area(pts))) < 1e-9


def test_strict_check_flags_foreign_xdata(tmp_path):
    doc = ezdxf.new("R2018")
    ln = doc.modelspace().add_line((0, 0), (1, 1))
    ln.set_xdata("ACAD", [(1000, "ok")])
    p = str(tmp_path / "x.dxf")
    doc.saveas(p)
    assert K.strict_check(p)["ok"]
    txt = open(p, encoding="utf8").read().replace("1001\nACAD\n1000\nok", "1001\nAcDbBlockRepETag\n1000\nok")
    open(p, "w", encoding="utf8").write(txt)
    assert K.strict_check(p)["undef_appid"] == 1


def test_web_server_api(tmp_path):
    from fgsuite.web.server import serve
    dxf = _drawing(str(tmp_path / "plant.dxf"))
    srv, st, url = serve(port=8811, workdir=str(tmp_path / "work"), open_browser=False, block=False)
    try:
        def post(p, d):
            r = urllib.request.Request(url + p.lstrip("/"), data=json.dumps(d).encode(), method="POST")
            return json.loads(urllib.request.urlopen(r).read())
        assert b"DXF" in urllib.request.urlopen(url + "draw").read()
        assert b"WSX.layout" in urllib.request.urlopen(url).read()
        s = post("/api/open", {"path": dxf})
        assert s["open"] and s["settings"]["units"] == "mm"
        g = json.loads(urllib.request.urlopen(url + "api/geometry").read())
        assert g["polys"] and "PIPING" in g["layers"]
        s = post("/api/recognise", {})
        assert s["recognition"]["vessel"] == 1
        items = s["items"]
        items[0]["include"] = False
        s = post("/api/items", {"items": items})
        assert s["items"][0]["include"] is False
        s = post("/api/export", {})
        assert s["export"]["ok"]
        png = s["export"]["files"]["png"]
        assert urllib.request.urlopen(url + "api/file?path=" + urllib.parse.quote(png)).status == 200
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(url + "api/file?path=" + urllib.parse.quote(dxf))  # outside the work folder
    finally:
        srv.shutdown()
        srv.server_close()
