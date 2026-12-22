"""Detect3D hand-over and results through the HTTP handler of the app, as a user does it. Synthetic data only."""
import os
import sys

import pytest
from openpyxl import Workbook, load_workbook

sys.path.insert(0, os.path.dirname(__file__))
import d3d_synth as S  # noqa: E402
from test_web_app import _client  # noqa: E402

from fgsuite.core import detect3d as D3  # noqa: E402
from fgsuite.core.d3d_setup import items  # noqa: E402
from fgsuite.core.integrity import results_for, stale, store  # noqa: E402
from fgsuite.core.model import Detect3DResult, Detector, Equipment, Project, Zone  # noqa: E402


@pytest.fixture
def app(tmp_path):
    from fgsuite.web.server import serve
    srv, st, url = serve(port=8890, workdir=str(tmp_path / "work"), open_browser=False, block=False)
    yield _client(url)
    srv.shutdown()


def _study():
    p = Project()
    a = Zone(name="Hall", x0=0, y0=0, x1=30, y1=18, ceiling_z=6, hazards="fire", graded_mode="zone")
    b = Zone(name="Hall toxic", x0=0, y0=0, x1=30, y1=18, ceiling_z=6, hazards="toxic", graded_mode="zone")
    p.zones = [a, b]
    p.equipment = [Equipment(tag="P-1", zone_id=a.id, eq_type="Centrifugal pump", x=10, y=8, length=3, width=1, height=1, pressure_psig=700, h2s_ppm=20000)]
    p.detectors = [Detector(tag="FD-001", kind="flame", zone_id=a.id, x=0, y=0, z=5, pan_deg=30, tilt_deg=-15),
                   Detector(tag="FD-002", kind="flame", zone_id=a.id, x=30, y=18, z=5, pan_deg=210, tilt_deg=-15)]
    return p


def test_results_come_back_and_grow_old(app, tmp_path):
    post, _get = app
    s = post("/study/project", {"project": _study().to_dict()})
    fire, tox = (z["id"] for z in s["project"]["zones"])
    f = S.coverage(tmp_path / "f.xlsx", "fire", {"Hall": {"": (.05, .95, .9, 0)}, "Something else": {"": (.5, .5, .1, 0)}})
    g = S.coverage(tmp_path / "g.xlsx", "gas", {"Hall toxic": {"": (.1, .9, .7, 0)}})
    c = post("/study/d3d/scan", {"paths": [str(f), str(g)]})
    rows = {q["row"]["zone"]: q for q in c["coverage"]}
    assert rows["Hall"]["zone_id"] == fire and rows["Hall"]["row"]["ge2"] == .9
    assert rows["Hall toxic"]["zone_id"] == tox and rows["Hall toxic"]["row"]["hazard"] == "toxic"
    assert rows["Something else"]["zone_id"] == ""  # no silent guess
    ch = [{"hazard": q["row"]["hazard"], "d3d_zone": n, "zone_id": q["zone_id"], "as": q["row"]["hazard"]} for n, q in rows.items()]
    s = post("/study/d3d/apply", {"zone_choice": ch})
    assert s["counts"]["coverage"] == 2 and s["derived"]["d3d_stale"] == []
    assert {(r["zone_id"], r["hazard"], r["cov_2plus"]) for r in s["project"]["d3d_results"]} == {(fire, "fire", .9), (tox, "toxic", .7)}
    # "do not import" is respected
    post("/study/d3d/scan", {"paths": [str(f)]})
    s = post("/study/d3d/apply", {"zone_choice": [{**ch[0], "zone_id": ""}]})
    assert s["counts"]["coverage"] == 0
    # one detector less: the fire result is out of date, in the guide too
    p = s["project"]
    p["detectors"] = p["detectors"][:1]
    d = post("/study/project", {"project": p})["derived"]
    assert [p["d3d_results"][i]["hazard"] for i in d["d3d_stale"]] == ["fire"]
    st = next(q for q in d["guide"]["steps"] if q["id"] == "d3d")
    assert st["state"] == "todo" and any("out of date" in i["en"] for i in st["items"])


def test_any_table_is_stored_in_percent_and_twice_is_not_double(app, tmp_path):
    post, _get = app
    post("/study/project", {"project": _study().to_dict()})
    wb = Workbook()
    for r in (["Zone", "0 detectors", "1 detector", "2+ detectors"], ["Hall", 1, 2, 97], ["Nowhere", 1, 2, 97], ["Hall toxic", 50, 40, 40]):
        wb.active.append(r)
    wb.save(tmp_path / "c.xlsx")
    t = post("/study/table/read", {"what": "coverage", "path": str(tmp_path / "c.xlsx")})
    s = post("/study/table/import", {"what": "coverage", "path": t["path"], "mapping": t["guess"], "hazard": "fire"})
    r, = s["project"]["d3d_results"]
    assert (r["cov_0"], r["cov_1"], r["cov_2plus"]) == pytest.approx((.01, .02, .97)) and len(s["skipped"]) == 2
    f = post("/study/d3d/export", {"what": "csv"})["file"]
    t = post("/study/table/read", {"what": "detectors", "path": f})
    for _ in range(2):
        s = post("/study/table/import", {"what": "detectors", "path": f, "mapping": t["guess"]})
    dets = s["project"]["detectors"]
    assert [d["tag"] for d in dets] == ["FD-001", "FD-002"]
    assert (dets[0]["pan_deg"], dets[0]["tilt_deg"], dets[1]["x"]) == pytest.approx((30, -15, 30))


@pytest.mark.parametrize("setting,az", [({}, 30), ({"d3d_version": "2.61"}, 60), ({"angle": "cw_north"}, 60)])
def test_every_sheet_gives_the_same_position_and_angle(tmp_path, setting, az):
    p = _study()
    p.d3d_settings.update(dx=524000.125, dy=3312013.65, **setting)
    wb = load_workbook(D3.export_handover(p, str(tmp_path / "h.xlsx")))
    a = [c.value for c in wb["Detectors"][2]]
    b = next([c.value for c in r] for r in wb["Detect3D items"] if r[1].value == "Flame Detector")
    assert b[5] == "524000.125, 3312013.65, 5" and a[3:6] == [524000.125, 3312013.65, 5]
    assert a[6] == b[7] == pytest.approx(az) and a[7] == b[8]
    z = next([c.value for c in r] for r in wb["Detect3D items"] if r[1].value == "Zone")
    assert z[5:7] == ["524000.125, 3312013.65, 0", "524030.125, 3312031.65, 6"]


def test_boxes_of_a_turned_grid():
    p = _study()
    p.d3d_settings.update(rot_deg=90, dx=100)
    z = next(r for r in items(p) if r[1] == "Zone")
    assert z[5:7] == ["82, 0, 0", "100, 30, 6"]
    p.d3d_settings["rot_deg"] = 30  # boxes cannot be turned: everything stays in the frame of the study, and says so
    assert next(r for r in items(p) if r[1] == "Zone")[5:7] == ["0, 0, 0", "30, 18, 6"]
    assert D3.detector_rows(p)[1]["x"] == 30 and any("NOT applied" in s[1] for s in D3.setup_checklist(p))


def test_layout_import_takes_the_offset_back(tmp_path):
    from fgsuite.core import d3d_native as N
    p = _study()
    p.d3d_settings.update(rot_deg=90, dx=1000, dy=2000)
    rows = [(r["tag"], r["x"], r["y"], r["z"], r["azimuth"], r["elevation"]) for r in D3.detector_rows(p)]
    N.apply(p, N.scan([str(S.flame_layout(tmp_path / "l.xlsx", rows))], p))
    assert [(d.x, d.y, d.z, d.pan_deg % 360, d.tilt_deg) for d in p.detectors] == [pytest.approx(v) for v in ((0, 0, 5, 30, -15), (30, 18, 5, 210, -15))]


def test_one_grade_with_two_sizes_gets_two_rows():
    p = _study()
    p.zones[0].hazards = "gas"
    p.zones[0].gas_cloud_m, p.zones[1].toxic_cloud_m = 7.5, 5.0
    for z in p.zones:
        z.grade_override = {"gas": "A", "toxic": "A"}
    R = items(p)
    grades = {r[4]: r[11] for r in R if r[1] == "Risk Grade"}
    assert set(grades) == {"A-GAS-7.5", "A-TOXIC-5"} and "7.5 m" in grades["A-GAS-7.5"]
    assert [r[4] for r in R if r[1] == "Zone"] == ["A-GAS-7.5", "A-TOXIC-5"]


def test_an_old_result_is_not_used_or_passed():
    p = _study()
    z = p.zones[0]
    store(p, [Detect3DResult(zone_id=z.id, hazard="fire", cov_0=0, cov_1=.05, cov_2plus=.95)])
    assert results_for(p, z.id, "fire")
    p.detectors.pop()
    assert stale(p, p.d3d_results[0]) and not results_for(p, z.id, "fire") and results_for(p, z.id, "fire", False)
    p.detectors.append(_study().detectors[1])  # put back: the result is valid again
    assert results_for(p, z.id, "fire")
