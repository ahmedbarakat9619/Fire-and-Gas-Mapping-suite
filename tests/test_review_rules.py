"""Rules found by the engineering review: recognition of walls and areas, reach across zones, existing plants, cold liquids."""
import pytest
import os
import sys

import ezdxf

sys.path.insert(0, os.path.dirname(__file__))

from fgsuite.core import applications as APP  # noqa: E402
from fgsuite.core import cad_convert as K  # noqa: E402
from fgsuite.core.coverage import zone_detectors_for  # noqa: E402
from fgsuite.core.design_basis import zone_decisions  # noqa: E402
from fgsuite.core.model import Detector, Equipment, Project, Zone  # noqa: E402
from fgsuite.core.optimizer import improve_existing  # noqa: E402
from fgsuite.core.placement import mount_height  # noqa: E402
from fgsuite.web.study import Study  # noqa: E402


def _plot(path):
    d = ezdxf.new("R2010")
    d.header["$INSUNITS"] = 6
    m = d.modelspace()
    box = lambda x0, y0, x1, y1: [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]  # noqa: E731
    m.add_lwpolyline(box(0, 0, 60, 40), close=True, dxfattribs={"layer": "FIRE_AREA"})
    m.add_text("FIRE AREA 1", dxfattribs={"layer": "FIRE_AREA", "insert": (1, 38), "height": .5})
    m.add_lwpolyline(box(45, 28, 58, 38), close=True, dxfattribs={"layer": "NULL_ZONE"})
    m.add_lwpolyline(box(4, 4, 20, 18), close=True, dxfattribs={"layer": "جدار_احتواء"})
    m.add_circle((12, 11), 3.5, dxfattribs={"layer": "TANKS"})
    m.add_text("CRUDE TANK T-101", dxfattribs={"layer": "TEXT", "insert": (10, 11), "height": .4})
    m.add_lwpolyline(box(30, 20, 34, 22), close=True, dxfattribs={"layer": "EQUIPMENT"})
    m.add_text("FIRE WATER PUMP P-9", dxfattribs={"layer": "TEXT", "insert": (30.5, 21), "height": .3})
    m.add_lwpolyline(box(26, 26, 30, 28), close=True, dxfattribs={"layer": "EQUIPMENT"})
    # control building of single lines with a 1 m door opening, and a hall with a machine in it
    for a, b in (((30, 5), (33, 5)), ((34, 5), (40, 5)), ((40, 5), (40, 11)), ((40, 11), (30, 11)), ((30, 11), (30, 5))):
        m.add_line(a, b, dxfattribs={"layer": "BUILDING"})
    m.add_lwpolyline(box(44, 4, 58, 14), close=True, dxfattribs={"layer": "BUILDING"})
    m.add_lwpolyline(box(48, 7, 53, 10), close=True, dxfattribs={"layer": "EQUIPMENT"})
    d.saveas(path)
    return str(path)


def test_walls_rooms_and_areas_are_not_solid_blocks(tmp_path):
    s = K.open_drawing(_plot(tmp_path / "plot.dxf"))
    K.recognise(s)
    by = {}
    for i in s.items:
        by.setdefault(i.layer, []).append(i)
    assert "NULL_ZONE" not in by and "FIRE_AREA" not in by
    assert [i.asset for i in by["جدار_احتواء"]] == ["bund"]
    kinds = sorted((i.asset or i.kind) for i in by["BUILDING"])
    assert kinds == ["prism", "wall_solid"]                       # the control building closes over its door; the hall is four walls
    assert {a["kind"]: a["name"] for a in K.drawn_areas(s)} == {"zone": "FIRE AREA 1", "null": "NULL ZONE"}


def test_auto_study_reads_the_drawing_and_writes_its_guesses(tmp_path):
    s = K.open_drawing(_plot(tmp_path / "plot.dxf"))
    st = Study(str(tmp_path / "w"))
    st.p.cad = dict(s.settings)
    st.auto_cad(s, {"fluid": "Natural gas", "pressure": 50})
    p = st.p
    tank = next(e for e in p.equipment if e.tag == "T-101")
    assert tank.fluid == "Crude oil" and tank.pressure_psig == 0
    assert not any("P-9" in e.tag for e in p.equipment)            # fire water is no hazard source
    z = p.zones[0]
    assert (z.x0, z.y0, z.x1, z.y1) == (0, 0, 60, 40) and z.ignition == "average" and z.congestion == "medium"
    assert {n.parent_id for n in p.null_zones} == {q.id for q in p.zones}
    text = " ".join(p.assumptions)
    assert "T-101" in text and "height" in text and "ignition: average" in text
    n = len(p.assumptions)
    st.auto_cad(s, {"fluid": "Natural gas", "pressure": 50, "replace_zones": True})
    assert len(p.assumptions) == n                                 # written once


def test_a_detector_counts_in_every_open_zone_it_reaches():
    a, b = Zone(name="A", x0=0, y0=0, x1=20, y1=20), Zone(name="B", x0=20, y0=0, x1=40, y1=20)
    p = Project()
    p.zones = [a, b]
    p.detectors = [Detector(tag="FD-1", kind="flame", zone_id=a.id, x=0, y=10, z=5), Detector(tag="GD-1", kind="point_gas", zone_id=a.id, x=19, y=10, z=1),
                   Detector(tag="GD-2", kind="point_gas", zone_id=a.id, x=5, y=10, z=1)]
    tags = lambda z, h: [d.tag for d in zone_detectors_for(p, z, h)]  # noqa: E731
    assert tags(b, "fire") == ["FD-1"] and tags(b, "gas") == ["GD-1"]
    b.indoor = True                                                # its walls may not be in the model
    assert tags(b, "fire") == [] and tags(b, "gas") == []
    b.indoor, p.philosophy.zone_voting = False, "own"
    assert tags(b, "fire") == []


def test_existing_plant_turns_and_moves_before_it_adds():
    p = Project()
    z = Zone(name="U", x0=0, y0=0, x1=30, y1=20, ceiling_z=5)
    p.zones = [z]
    p.equipment = [Equipment(tag="P-1", zone_id=z.id, eq_type="Centrifugal pump", x=12, y=8, length=4, width=2, height=1.5, pressure_psig=600)]
    p.detectors = [Detector(tag=f"FD-{i}", kind="flame", zone_id=z.id, x=x, y=y, z=5, pan_deg=a, tilt_deg=-20, existing=True)
                   for i, (x, y, a) in enumerate(((0, 0, 225), (30, 20, 45)))]
    before = [(d.pan_deg, d.x) for d in p.detectors]
    ch, c0, c1 = improve_existing(p, z, "fire", .8, 2)
    assert [(d.pan_deg, d.x) for d in p.detectors] == before       # a proposal, nothing is changed
    assert c0 == 0 and c1 >= .8 and {c["what"] for c in ch} == {"aim"} and len(ch) == 2


def test_cold_liquid_is_detected_low_and_high():
    p = APP.build("lng", {"split": True})
    st = Study("/tmp")
    st.p = p
    z = next(z for z in p.zones if z.hazards == "gas")
    assert mount_height(p, z, "gas")[0] == z.floor_z + .5
    levels = {round(d["z"], 1) for d in st.auto_layout({})["new"] if d["zone_id"] == z.id}
    assert min(levels) <= 1 and max(levels) >= 2.5


def test_technology_decision_agrees_with_the_layout():
    p = APP.build("compressor", {"split": True})
    st = Study("/tmp")
    st.p = p
    assert [z.name for z in p.zones][:3] == ["Fire zone", "Gas zone - roof", "Gas zone - equipment"]
    z = p.zones[1]
    choice = lambda: next(d for d in zone_decisions(p, z) if d.topic.startswith("Gas detector technology"))  # noqa: E731
    assert "congested" in choice().choice
    p.detectors = [Detector(**d) for d in st.auto_layout({})["new"]]
    kinds = {d.kind for d in zone_detectors_for(p, z, "gas")}
    assert ("Open-path" in choice().choice) == ("opgd" in kinds)
    assert not any(d.topic.startswith("Gas detector technology") for d in zone_decisions(p, p.zones[0]))


def test_no_detector_is_proposed_inside_a_machine():
    st = Study("/tmp")
    for key in ("sour", "compressor", "chlorine"):
        st.p = p = APP.build(key, {"split": True})
        new = st.auto_layout({})["new"]
        assert new
        for d in new:
            for e in p.equipment if d["kind"] != "opgd" else ():
                assert not (e.solid and e.x < d["x"] < e.x + e.length and e.y < d["y"] < e.y + e.width and e.elevation < d["z"] < e.elevation + e.height), (key, d["tag"], e.tag)


def test_the_layout_drawing_has_sheets_ready_to_issue(tmp_path):
    import ezdxf
    from fgsuite.core import applications as APP, cad_export as CX
    from fgsuite.core.model import Detector
    p = APP.build("sour", {"split": True})
    z = {h: next(q for q in p.zones if q.covers(h)) for h in ("fire", "gas", "toxic")}
    p.detectors = [Detector(tag="FD-1", kind="flame", zone_id=z["fire"].id, x=0, y=0, z=5, pan_deg=45),
                   Detector(tag="GD-1", kind="point_gas", zone_id=z["gas"].id, x=5, y=5, z=1),
                   Detector(tag="TD-1", kind="toxic", zone_id=z["toxic"].id, x=9, y=5, z=1)]
    p.cad = {"source": "x.dxf", "units": "mm", "origin_x": 1e6, "origin_y": 2e6, "rot_deg": 0}
    r = CX.export_sheets(p, str(tmp_path / "s.dxf"))
    d = ezdxf.readfile(tmp_path / "s.dxf")
    assert r["sheets"] == 4 and d.layout_names_in_taborder() == ["Model", "01 FLAME", "02 GAS", "03 TOXIC", "04 SCHEDULE"]
    for name, own, other in (("01 FLAME", "FG_FLAME_DETECTOR", "FG_GAS_POINT"), ("02 GAS", "FG_GAS_POINT", "FG_TOXIC")):
        vp = next(v for v in d.layouts.get(name).query("VIEWPORT") if v.dxf.layer == "FG_VIEWPORT")
        assert other in vp.frozen_layers and own not in vp.frozen_layers
        assert vp.dxf.view_height / vp.dxf.height == pytest.approx(r["scale"])          # drawing in mm: true plot scale
        txt = " ".join(t.dxf.text for t in d.layouts.get(name).query("TEXT"))
        assert "PRELIMINARY" in txt and f"1:{r['scale']} (A1)" in txt
    assert ("FG_FLAME_DETECTOR", 0.0, 0.0) in [(a, round(b, 6), round(c, 6)) for a, b, c in CX.read_back(p, str(tmp_path / "s.dxf"))]


def test_the_report_opens_with_results_and_open_points(tmp_path):
    import docx
    from fgsuite.core import applications as APP
    from fgsuite.core.report import build_report
    p = APP.build("separation", {"split": True})
    build_report(p, str(tmp_path / "r.docx"), include_builtin_maps=False)
    d = docx.Document(tmp_path / "r.docx")
    heads = [q.text for q in d.paragraphs if q.style.name == "Heading 1"]
    assert heads[0].startswith("1. Summary") and [int(h.split(".")[0]) for h in heads] == list(range(1, len(heads) + 1))
    body = "\n".join(q.text for q in d.paragraphs)
    assert "PRELIMINARY" in body and "Recommendations" in body and "Section 10" not in body
    assert "no such claim is made" in body


def test_internal_errors_are_said_in_plain_words():
    from fgsuite.web.server import _say
    assert _say(ValueError("Units?"))["error"] == "Units?"
    m = _say(PermissionError(13, "Permission denied", "C:/x/r.docx"))
    assert "r.docx" in m["error"] and "Errno" not in m["error"] and m["error_ar"]
    assert "nothing was changed" in _say(IndexError("list index out of range"))["error"]
