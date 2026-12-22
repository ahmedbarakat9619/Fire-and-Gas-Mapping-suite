"""Findings of the second review: one deciding result, one study in every tool, drawings and layouts that can be built."""
import json
import os

import pytest

from fgsuite.core import applications as APP
from fgsuite.core.model import Detect3DResult, Detector, Project
from fgsuite.core import integrity, workflow
from fgsuite.core.ranking import rank_zone


def _numbers_like_a_browser(v):
    """JSON of a browser has no 25.0, only 25."""
    if isinstance(v, dict):
        return {k: _numbers_like_a_browser(q) for k, q in v.items()}
    if isinstance(v, list):
        return [_numbers_like_a_browser(q) for q in v]
    return int(v) if isinstance(v, float) and v.is_integer() else v


def _result(p, z, h, two):
    integrity.store(p, [Detect3DResult(zone_id=z.id, hazard=h, cov_0=round(1 - two, 3), cov_1=0.0, cov_2plus=two)])


def _graded(p):
    return [(z, h, r) for z in p.zones for h, r in rank_zone(p, z).items() if r.grade != "N/A"]


def test_result_stays_valid_through_the_browser():
    p = APP.build("sour", {"split": True})
    z, h, _r = _graded(p)[1]
    p.detectors.append(Detector(tag="GD-1", kind="point_gas", zone_id=z.id, x=5.0, y=5.0, z=2.0, alarm_low=20.0, alarm_high=50.0))
    _result(p, z, h, .85)
    assert integrity.results_for(p, z.id, h)
    q = Project.from_dict(_numbers_like_a_browser(json.loads(json.dumps(p.to_dict()))))
    assert integrity.results_for(q, z.id, h)
    q.detectors[-1].alarm_low = 25
    assert not integrity.results_for(q, z.id, h)


def test_failed_detect3d_result_decides_everywhere():
    from fgsuite.core.report_content import summary_rows
    p = APP.build("separation", {"split": True})
    z, h, r = _graded(p)[0]
    cov = {f"{a.id}|{b}": {"achieved": .95, "target": c.target, "verdict": "PASS", "n": 4} for a, b, c in _graded(p)}
    p.detectors.append(Detector(tag="FD-1", kind="flame", zone_id=z.id, x=1, y=1, z=5))
    _result(p, z, h, .5)
    assert workflow.governing(p, cov)[f"{z.id}|{h}"]["verdict"] == "FAIL"
    g = workflow.guide(p, cov, [])
    step = next(s for s in g["steps"] if s["id"] == "d3d")
    assert any("50%" in i["en"] and i["lv"] == "todo" for i in step["items"])
    lay = next(s for s in g["steps"] if s["id"] == "layout")
    assert not any(i["lv"] == "todo" and z.name in i["en"] for i in lay["items"])
    assert next(q for q in summary_rows(p) if q[0] == z.name and q[1] == h)[7] == "FAIL"


def test_layout_differences_are_named():
    from fgsuite.core.d3d_native import layout_differences
    p = Project()
    p.detectors = [Detector(tag="FD-1", kind="flame", x=1, y=2, z=5, pan_deg=1, tilt_deg=-20),
                   Detector(tag="OP-1", kind="opgd", x=0, y=0, z=1, x2=10, y2=0, z2=1)]
    same = [Detector(tag="FD-1", kind="flame", x=1.04, y=2, z=5, pan_deg=359.5, tilt_deg=-20),
            Detector(tag="OP-1", kind="opgd", x=10, y=0, z=1, x2=0, y2=0, z2=1)]
    assert layout_differences(p, same) == []
    same[0].pan_deg, same[1].z = 45, 3
    assert len(layout_differences(p, same)) == 2


def test_toxic_zone_is_justified_by_the_toxic_gas():
    from fgsuite.core.design_basis import zone_decisions
    p = APP.build("sour", {"split": True})
    z = next(q for q in p.zones if q.hazards == "toxic")
    d = zone_decisions(p, z)
    tech = [q for q in d if q.topic.startswith("Gas detector technology")]
    assert [q.topic for q in tech] == ["Gas detector technology (H2S)"] and "toxic point" in tech[0].choice
    assert any(q.topic == "Toxic zone vertical extent" and "8.2.2.2" in q.ref for q in d)


def test_cold_spill_is_covered_on_the_floor_first():
    from fgsuite.core.optimizer import LOW_LAYER
    from fgsuite.core.coverage import compute
    from fgsuite.web.study import Study
    st = Study(os.devnull if os.name == "nt" else "/tmp")
    st.p = p = APP.build("lng", {"split": True})
    z = next(q for q in p.zones if q.hazards == "gas")
    r = st.auto_layout({"only": [f"{z.id}|gas"]})
    p.detectors += [Detector(**q) for q in r["new"]]
    cr = compute(p, z, "gas")
    low = cr.grid.pts[:, 2] <= z.floor_z + LOW_LAYER
    assert (cr.counts.ravel()[low & cr.grid.graded.ravel()] >= 2).mean() >= .8


def test_neighbour_beams_are_apart_and_face_each_other():
    import math
    from fgsuite.core.optimizer import _alternate
    a = [Detector(tag=str(i), kind="opgd", x=0, y=2.0 * i, z=2, x2=20, y2=2.0 * i, z2=2) for i in range(4)]
    _alternate(a, [])
    assert [math.copysign(1, d.x2 - d.x) for d in a] == [1, -1, 1, -1]


def test_idle_existing_detector_is_reported(tmp_path):
    from fgsuite.web.study import Study
    st = Study(str(tmp_path))
    st.p = p = APP.build("separation", {"split": True})
    z = p.zones[0]
    p.detectors = [Detector(tag="FD-9", kind="flame", zone_id=z.id, x=z.x0, y=z.y0, z=5, pan_deg=225, tilt_deg=-10, existing=True)]
    assert st._idle_existing(p) == ["FD-9"]


def test_new_study_puts_the_drawing_away(tmp_path):
    from fgsuite.web import study as SY
    from fgsuite.web.server import State
    st = State(str(tmp_path))

    class S:                       # a drawing of another study
        source = str(tmp_path / "other.dxf")
    st.s = S()
    SY.handle(st.study, st, "POST", "/study/application", {"key": "separation", "options": {}})
    assert st.s is not None        # opened before there was a study: it belongs to this one
    st.study.p.d3d_settings["drawing"] = {"source": S.source, "sig": "x"}
    SY.handle(st.study, st, "POST", "/study/new", {})
    assert st.s is None


def test_sheets_have_dimensions_per_hazard_and_one_dash(tmp_path):
    import ezdxf
    from fgsuite.core.cad_export import export_sheets
    p = APP.build("sour", {"split": True})
    f = str(tmp_path / "s.dxf")
    export_sheets(p, f)
    doc = ezdxf.readfile(f)
    assert doc.header["$PSLTSCALE"] == 0
    assert {e.dxf.layer for e in doc.modelspace() if e.dxftype() == "DIMENSION"} >= {"FG_DIM_FIRE", "FG_DIM_GAS"}
    for lay in doc.layouts:
        if lay.name != "Model":
            assert not lay.dxf.layout_flags & 1


def test_report_tables_and_pages(tmp_path):
    docx = pytest.importorskip("docx")
    from fgsuite.core.report import build_report
    p = APP.build("separation", {"split": True})
    p.detectors = [Detector(tag=f"FD-{i}", kind="flame", zone_id=p.zones[0].id, x=i, y=1, z=5) for i in range(3)]
    f = str(tmp_path / "r.docx")
    build_report(p, f, include_builtin_maps=False)
    d = docx.Document(f)
    assert {s.orientation for s in d.sections} == {0, 1}
    assert all("w:tblHeader" in t.rows[0]._tr.xml and "w:cantSplit" in t.rows[-1]._tr.xml for t in d.tables)
    x = d.element.xml
    assert "TOC " in x and "PAGE" in d.sections[0].footer._element.xml
    for t in d.tables:
        s = d.sections[0] if len(t.columns) < 11 else d.sections[1]
        assert sum(c.width for c in t.rows[0].cells) <= (s.page_width - s.left_margin - s.right_margin) * 1.03


def test_results_only_needs_the_same_detectors():
    from fgsuite.core.d3d_native import same_layout
    p = APP.build("sour", {"split": True})
    z = next(q for q in p.zones if q.hazards == "toxic")
    a = [Detector(tag=f"TD-{i}", kind="toxic", zone_id=z.id, x=z.x0 + 3 * i, y=z.y0 + 3, z=1) for i in (1, 2)]
    p.detectors = a
    theirs = [Detector(tag=f"D{i}", kind="toxic", x=z.x0 + 3 * i, y=z.y0 + 3, z=1) for i in (1, 2)]
    assert same_layout(p, theirs, z, "toxic")                      # another tag, the same place
    assert not same_layout(p, theirs[:1], z, "toxic")              # one is missing in Detect3D
    p.detectors = a[:1]
    assert not same_layout(p, theirs, z, "toxic")                  # one more in Detect3D
    assert p.detectors[0].zone_id == z.id


def test_toxic_zone_height_follows_people():
    from fgsuite.core import zone_rules as ZR
    p = APP.build("sour", {"split": True})
    z = next(q for q in p.zones if q.hazards == "toxic")
    z.ceiling_z = 14
    v = ZR.gas_vertical(p, z)
    assert (v.z0, v.z1, v.basis) == (z.floor_z, z.floor_z + 2.5, "people")


def test_failed_detect3d_asks_the_layout_for_more(tmp_path):
    from fgsuite.web.study import Study
    st = Study(str(tmp_path))
    st.p = p = APP.build("separation", {"split": True})
    z, h, r = _graded(p)[1]
    only = [f"{z.id}|{h}"]
    p.detectors += [Detector(**q) for q in st.auto_layout({"only": only})["new"]]
    st.cov_cache = {}
    assert st.auto_layout({"only": only})["new"] == []
    _result(p, z, h, .7)
    st.cov_cache = {}
    more = st.auto_layout({"only": only})
    assert more["new"] and more["rows"][0]["target"] > r.target


def test_stacked_beams_share_their_direction():
    from fgsuite.core.optimizer import _alternate
    a = [Detector(tag=f"{i}{z}", kind="opgd", x=0, y=2.0 * i, z=z, x2=20, y2=2.0 * i, z2=z) for i in range(3) for z in (2, 5)]
    _alternate(a, [])
    assert [d.x2 > d.x for d in a] == [True, True, False, False, True, True]


def test_missing_drawing_is_named_and_found_again(tmp_path):
    from fgsuite.web import study as SY
    from fgsuite.web.server import State
    st = State(str(tmp_path))
    p = APP.build("separation", {}).to_dict()
    p["d3d_settings"]["plan"] = str(tmp_path / "gone.dxf")
    SY.handle(st.study, st, "POST", "/study/upload", {"project": p})
    assert st.ready() is None and st.study.drawing_link()["missing"].endswith("gone.dxf")
    assert SY._same_file("/new/Gone.dxf", str(tmp_path / "gone.dxf"))
