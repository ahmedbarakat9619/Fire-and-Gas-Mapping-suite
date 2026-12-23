"""What the program makes of the units of a gas plant: types, fluids, names, detectors. All drawings are synthetic (gas_units.py)."""
from __future__ import annotations

import copy
import json

import ezdxf
import pytest

from fgsuite.core import equip as E
from fgsuite.core import fluids as F
from fgsuite.core import label as LB
from fgsuite.core.model import Detector, Equipment, Project
from fgsuite.web import server
from fgsuite.web.study import Study, handle

from . import gas_units as U

PV, COL, FF = U.PV, U.COL, U.FF


def study_of(tmp_path, path, fluid="Natural gas", bar=70, t=40, ppm=0):
    st = server.State(str(tmp_path / "w"))
    st.open(str(path))
    s = st.study
    s.drawing_state, s.p.cad = st, st.s.cad_settings().to_dict()
    s.auto_cad(st.s, {"fluid": fluid, "pressure": bar, "temp_c": t, "h2s_ppm": ppm})
    return s


def unit(tmp_path, u, **k):
    U.make(u, tmp_path / f"{u}.dxf", **k)
    f, bar, t, ppm = U.FL[u]
    return study_of(tmp_path, tmp_path / f"{u}.dxf", f, bar, t, ppm)


def items(tmp_path, rows, **k):
    U.U["x"] = rows
    try:
        U.make("x", tmp_path / "x.dxf", pipes=k.pop("pipes", False), **{q: k.pop(q) for q in ("layers", "name") if q in k})
    finally:
        del U.U["x"]
    return study_of(tmp_path, tmp_path / "x.dxf", **k)


@pytest.mark.parametrize("u", list(U.U))
def test_every_item_of_a_unit_gets_its_type(tmp_path, u):
    s = unit(tmp_path, u)
    got, asked = {e.tag: e for e in s.p.equipment}, {q["tag"] for q in s.p.d3d_settings.get("eq_review", [])}
    left = {q["tag"] for q in s.p.d3d_settings.get("eq_left", [])}
    wrong = []
    for *_xy, tag, name, want in U.U[u]:
        if tag not in got:
            wrong += [] if want is None or tag in asked | left else [(tag, name, "lost")]
        elif want and got[tag].eq_type != want and tag != "E-601":       # a cooler with no more words: exchanger or fan, the same frequency
            wrong.append((tag, name, got[tag].eq_type))
    assert not wrong
    main = round(U.FL[u][1] * 14.5038, 1)
    open_ = (U.SU, U.TK)                                                 # drains and tanks stand at the pressure of the air
    assert all(e.pressure_psig == main for e in got.values() if e.fluid == U.FL[u][0] and e.eq_type not in open_)


@pytest.mark.parametrize("u", ["inlet", "ngl", "amine"])
def test_a_drawing_with_tags_only_invents_nothing(tmp_path, u):
    s = unit(tmp_path, u, name=False)
    want = {q[5]: q[7] for q in U.U[u]}
    known = {e.tag: e.eq_type for e in s.p.equipment if e.tag in want}
    sure = {t: k for t, k in known.items() if "type not known" not in next(e.notes for e in s.p.equipment if e.tag == t)}
    asked = {q["tag"] for q in s.p.d3d_settings.get("eq_review", [])}
    assert set(want) <= set(known) | asked
    assert sum(sure[t] == want[t] for t in sure if want[t]) >= .8 * len(sure)


@pytest.mark.parametrize("name,gas", [("TEG CONTACTOR", True), ("SOUR WATER STRIPPER", True), ("AMINE CONTACTOR", True), ("CONTACTOR", True)])
def test_a_column_that_treats_gas_holds_the_gas(tmp_path, name, gas):
    s = items(tmp_path, [("c", 5, 5, 2.0, 0, "C-401", name, "")], fluid="Sour gas", ppm=20000)
    e, = [q for q in s.p.equipment if q.tag == "C-401"]
    assert (e.eq_type, e.fluid, e.pressure_psig) == (COL, "Sour gas", round(70 * 14.5038, 1))


def test_an_air_cooler_is_no_air_and_a_firewater_tank_is_left_out(tmp_path):
    s = items(tmp_path, [("r", 3, 3, 9, 4, "E-505", "GAS AIR COOLER", ""), ("c", 25, 6, 8, 0, "TK-9", "FIREWATER TANK", ""), ("r", 35, 3, 5, 3, "K-9", "INSTRUMENT AIR COMPRESSOR", "")])
    assert {e.tag: (e.eq_type, e.fluid) for e in s.p.equipment} == {"E-505": (FF, "Natural gas")}
    left = s.p.d3d_settings["eq_left"]
    assert {q["tag"] for q in left} == {"TK-9", "K-9"}                    # said, with the reason, and not silently dropped
    assert any("TK-9" in a for a in s.p.assumptions)


@pytest.mark.parametrize("text,want", [("31-V-101", "31-V-101"), ("V-31-101", "V-31-101"), ("V-31.101", "V-31.101"), ("100V101", "100V101"), ("P-101A", "P-101A"), ("%%UV-101%%U", "V-101")])
def test_the_styles_of_a_tag(text, want):
    assert want in [q[1] for q in LB.tags(LB.plain(text))]


def test_underlined_names_and_codes_are_read(tmp_path):
    assert LB.plain("%%UV-101%%U 40%%DC %%C500 %%P5") == "V-101 40°C Ø500 ±5"
    s = items(tmp_path, [("h", 3, 3, 8, 2.6, "%%UV-105%%U", "%%USEPARATOR%%U", "")])
    assert [(e.tag, e.eq_type) for e in s.p.equipment] == [("V-105", PV)]


@pytest.mark.parametrize("text,want", [("TEG CONTACTOR", None), ("FIRE WATER PUMP", ""), ("INSTRUMENT AIR RECEIVER", ""), ("OIL WATER SEPARATOR", None), ("SOUR WATER STRIPPER", None)])
def test_what_a_name_says_about_the_fluid(text, want):
    assert LB.service(text) == want


def test_an_ambiguous_letter_is_asked_and_not_guessed(tmp_path):
    s = items(tmp_path, [("c", 5, 5, 2.4, 0, "T-301", "", "")], fluid="Sour gas", ppm=20000)
    e, = s.p.equipment
    assert e.eq_type == PV and e.pressure_psig > 900 and "may be" in e.notes and "type not known" in e.notes


def test_the_title_block_and_the_list_are_no_equipment(tmp_path):
    U.make("inlet", tmp_path / "a.dxf")
    d = ezdxf.readfile(tmp_path / "a.dxf")
    m = d.modelspace()
    for k, (*_x, tag, name, _w) in enumerate(U.U["inlet"]):               # an equipment list beside the plan
        y = 40000 - 900 * k
        m.add_lwpolyline([(60000, y), (78000, y), (78000, y + 900), (60000, y + 900)], close=True)
        m.add_text(tag, height=250, dxfattribs={"insert": (60300, y + 300)})
        m.add_text(name, height=250, dxfattribs={"insert": (64000, y + 300)})
    d.saveas(tmp_path / "b.dxf")
    s = study_of(tmp_path, tmp_path / "b.dxf", bar=70)
    assert sorted(e.tag for e in s.p.equipment if e.tag != "PIPING") == sorted(q[5] for q in U.U["inlet"])
    assert all(e.x < 50 for e in s.p.equipment)


def test_the_text_of_an_item_can_name_another_stream(tmp_path):
    from fgsuite.core import streams as ST
    s = unit(tmp_path, "amine")
    by = {e.tag: e for e in s.p.equipment}
    assert by["C-301"].fluid == "Sour gas" and by["C-301"].h2s_ppm == 20000
    assert by["P-301A"].fluid == by["P-301B"].fluid != "Sour gas"
    assert len(s.p.streams) > 1 and ST is not None


def test_the_new_fluids_carry_their_data():
    for n in ("Glycol (MEG)", "Lean amine", "Rich amine", "Acid gas", "NGL", "Molten sulphur"):
        assert n in F.FP_NBP and n in F.names(Project())


def place(s, **d):
    r = s.auto_layout({"fresh": True, **d})
    ok = Detector.__dataclass_fields__
    s.p.detectors = [Detector(**{k: v for k, v in q.items() if k in ok}) for q in r["new"]]
    return r, s.coverage_all()


@pytest.mark.parametrize("u", ["dehy", "comp"])
def test_the_gas_layout_of_a_unit_reaches_its_target(tmp_path, u):
    s = unit(tmp_path, u)
    gas = [f"{z.id}|gas" for z in s.p.zones if z.hazards == "gas"]
    r, cov = place(s, only=gas)
    assert all(cov[k]["verdict"] == "PASS" for k in gas) and len(r["new"]) <= 14


def test_flame_detectors_go_up_a_tall_column(tmp_path):
    from fgsuite.core import zone_rules as ZR
    s = unit(tmp_path, "ngl")
    s.p.philosophy.flame_model = "Multi-spectrum IR (IR3)"
    for e in s.p.equipment:
        e.height = {"T-501": 40, "T-502": 30, "T-503": 30, "T-504": 25}.get(e.tag, e.height)
    z = next(z for z in s.p.zones if z.hazards == "fire")
    v = ZR.fire_vertical(s.p, z)
    z.floor_z, z.ceiling_z = v.z0, v.z1
    r, cov = place(s, only=[z.id + "|fire"])
    assert len({round(q["z"]) for q in r["new"]}) > 1 and len(r["new"]) <= 10 and cov[z.id + "|fire"]["achieved"] > .85


def test_values_that_are_no_figures_are_replaced_and_said(tmp_path):
    U.make("flare", tmp_path / "f.dxf")
    base = study_of(tmp_path, tmp_path / "f.dxf").p.to_dict()
    z = base["zones"][0]["id"]
    for bad in ({"range_m": "abc"}, {"x": None}, {"x": float("nan")}):
        d = copy.deepcopy(base)
        d["detectors"] = [{"kind": "flame", "tag": "F-1", "x": 5, "y": 5, "z": 4, "zone_id": z, **bad}]
        d["zones"][0].update(occupancy="xx")
        d["equipment"][0]["pressure_psig"] = None
        s = Study(str(tmp_path / "s"))
        handle(s, None, "POST", "/study/project", {"project": d})
        out = handle(s, None, "POST", "/study/overview", {})
        assert s.coverage_all() and "F-1" in json.dumps(out) and s.p.zones[0].occupancy == "moderate"


def test_a_zone_in_millimetres_is_refused_with_a_sentence(tmp_path):
    U.make("flare", tmp_path / "f.dxf")
    s = study_of(tmp_path, tmp_path / "f.dxf")
    z = next(z for z in s.p.zones if z.hazards == "fire")
    s.p.detectors = [Detector(kind="flame", tag="F-1", x=5, y=5, z=4, zone_id=z.id)]
    z.x1, z.y1 = 330000, 200000
    row = s.coverage_all()[f"{z.id}|fire"]
    assert row["achieved"] is None and "millimetres" in row["error"]
    from fgsuite.core import workflow as WF
    assert "millimetres" in json.dumps(WF.guide(s.p, s.coverage_all(), False))


def test_the_report_marks_what_the_program_assumed():
    from fgsuite.core import refdata as R
    p = Project()
    p.equipment = [Equipment(tag="V-1", fluid="Natural gas")]
    rows = R.program_assumptions(p)
    assert len(rows) > 4 and all(len(r) == 3 and all(r) for r in rows)


def test_every_usual_leak_has_its_arabic_words():
    from fgsuite.web.app_flow import FLOW_JS
    assert not [w for k in E.KB for _k, w, _a in k.leaks if json.dumps(w) not in FLOW_JS]
