"""Every application of the library opens as a study that can be walked to the end: ranked, laid out, covered, reported."""
import os

import pytest

from fgsuite.core import applications as A
from fgsuite.core import fluids as F
from fgsuite.core import placement as PL
from fgsuite.core import refdata as R
from fgsuite.core.design_basis import all_decisions
from fgsuite.core.model import Detector, Equipment, Project, Stream, Zone
from fgsuite.core.ranking import rank_equipment, rank_zone
from fgsuite.core.workflow import STEPS, guide
from fgsuite.web.study import Study, handle


@pytest.fixture
def st(tmp_path):
    return Study(str(tmp_path))


def post(st, path, d=None):
    return handle(st, None, "POST", path, d or {})


@pytest.mark.parametrize("key", list(A.A))
def test_every_application_walks_the_whole_study(st, key):
    s = post(st, "/study/application", {"key": key, "options": {"split": True, "name": "T"}})
    p = Project.from_dict(s["project"])
    assert p.zones and p.equipment and p.assumptions and s["dirty"]
    for e in p.equipment:                                   # everything stands inside the plot, on real reference data
        assert -1e-6 <= e.x and e.x + e.length <= p.zones[0].x1 + .02 and e.y >= -1e-6 and e.y + e.width <= p.zones[0].y1 + .02
        assert e.eq_type in R.EQUIPMENT_BASE_FREQUENCY and F.get(p, e.fluid)
    assert all(d.why_en and d.why_ar and d.ref for d in all_decisions(p))
    a = post(st, "/study/auto_layout", {})
    s["project"]["detectors"] += a["new"]
    post(st, "/study/project", {"project": s["project"]})
    g = post(st, "/study/overview")["derived"]
    lay = next(x for x in g["guide"]["steps"] if x["id"] == "layout")
    assert lay["state"] != "todo", [i for i in lay["items"] if i["lv"] == "todo"]        # no wrong technology, no blocked beam, target met
    for r in a["rows"]:
        assert r["after"] >= min(r["target"], r["min_acc"])
    assert all(PL.unsuitable(p, p.zone(d["zone_id"]), Detector(**d)) is None for d in a["new"])


def test_sizes_options_and_errors():
    p = A.build("pump_station", {"length": 60, "width": 20, "fluid": "Diesel", "temp": 40, "x0": 100, "phase": "existing", "action_mode": "alarm_only"})
    assert p.zones[0].x1 - p.zones[0].x0 == 60 and all(e.x >= 100 for e in p.equipment) and p.info.phase == "existing"
    assert not p.philosophy.two_oo_n() and rank_zone(p, p.zones[0])["gas"].grade == "N/A"      # below its flash point
    small = A.build("refinery", {"length": 20, "width": 12})
    assert max(e.x + e.length for e in small.equipment) <= 20.01
    with pytest.raises(ValueError):
        A.build("nothing")
    with pytest.raises(ValueError):
        A.build("wells", {"length": -3})


def test_toxic_gases_other_than_h2s_and_fluids_that_do_not_burn():
    z = Zone(occupancy="moderate")
    p = Project(zones=[z])
    cl = Equipment(zone_id=z.id, eq_type="Pressure vessel/reactor", fluid="Cl2", tox_gas="Cl2", h2s_ppm=1000, pressure_psig=90)
    r = rank_equipment(cl, z, True, p)
    assert not r["fire"].applicable and not r["gas"].applicable and r["toxic"].applicable
    same = rank_equipment(Equipment(zone_id=z.id, eq_type=cl.eq_type, fluid="Methane", h2s_ppm=10000, pressure_psig=90), z)["toxic"]
    assert r["toxic"].rank == same.rank and "IDLH 10 ppm" in " ".join(r["toxic"].trace)
    p.equipment = [cl]
    assert any("IDLH" in d.choice for d in all_decisions(p))
    assert sum(x[2] for x in r["toxic"].parts) == pytest.approx(r["toxic"].rank)


def test_technology_and_height_follow_the_fluid():
    p = A.build("hydrogen", {"split": True})
    f, g = p.zones[0], p.zones[1]
    assert R.FLAME_DETECTOR_LIBRARY[PL.best_model(p, f, "fire")].get("h2") and PL.best_model(p, g, "gas").startswith("Catalytic")
    assert PL.unsuitable(p, f, Detector(tag="X", kind="flame", model="Multi-spectrum IR (IR3)"))
    assert PL.unsuitable(p, g, Detector(tag="X", kind="point_gas", model="Point IR (catalytic-free)"))
    assert PL.mount_height(p, g, "gas")[0] > 5
    q = A.build("lpg_storage", {"split": True})
    assert PL.mount_height(q, q.zones[1], "gas")[0] == .5 and q.zones[1].ceiling_z == 3        # heavy gas stays low


def test_the_guide_leads_to_the_next_missing_thing():
    p = Project()
    g = guide(p)
    assert [s["id"] for s in g["steps"]] == [s[0] for s in STEPS] and g["next"]["ws"] == "project" and len(g["deliverables"]) == 11
    p.info.name = "Pumps"
    assert (guide(p)["next"]["ws"], guide(p)["next"]["at"]) == ("project", "stream")           # the fluid and its conditions first
    p.streams.append(Stream(fluid="Crude oil", pressure_psig=100, temp_c=40))
    assert guide(p)["next"]["ws"] == "plant"
    p = A.build("pump_station", {"name": "Pumps", "split": True})
    assert guide(p)["next"] == {"ws": "layout", "lv": "todo", "en": "Fire zone / Fire: no detector", "ar": guide(p)["next"]["ar"],
                                "at": p.zones[0].id + "|fire"}
    p.zones[0].grade_override = {"fire": "A"}
    assert guide(p)["next"]["at"] == p.zones[0].id + "|fire"
    p.philosophy.point_alarm_pct = 70
    assert guide(p)["next"]["at"] == "setpoints"


def test_coverage_of_all_zones_is_kept_until_the_model_changes(st):
    s = post(st, "/study/application", {"key": "custom", "options": {"split": True}})
    assert s["derived"]["coverage"] is None
    c = post(st, "/study/overview")["derived"]["coverage"]
    assert set(c) == {f"{z['id']}|{h}" for z, h in zip(s["project"]["zones"], ("fire", "gas"))} and all(v["n"] == 0 for v in c.values())
    s["project"]["info"]["name"] = "renamed"                # a name does not change the coverage
    assert post(st, "/study/project", {"project": s["project"]})["derived"]["coverage"] == c
    s["project"]["detectors"] = post(st, "/study/auto_layout")["new"][:1]
    assert post(st, "/study/project", {"project": s["project"]})["derived"]["coverage"] is None
    v = post(st, "/study/overview")["derived"]["coverage"]
    gap = next(x for x in v.values() if x["n"])["gap"]
    z = s["project"]["zones"][0]
    assert z["x0"] <= gap["x"] <= z["x1"] and 0 < gap["share"] <= 1


@pytest.mark.parametrize("key", ["ammonia", "co2_room", "compressor"])
def test_report_of_the_new_kinds_of_study(st, key):
    s = post(st, "/study/application", {"key": key, "options": {"split": True}})
    s["project"]["detectors"] = post(st, "/study/auto_layout")["new"]
    post(st, "/study/project", {"project": s["project"]})
    assert os.path.getsize(post(st, "/study/report/word", {"maps": True})["file"]) > 20000
    assert os.path.isfile(post(st, "/study/d3d/export", {"what": "handover"})["file"])


def test_a_blocked_beam_detects_nothing_and_no_two_detectors_share_a_spot():
    from fgsuite.core.coverage import compute
    from fgsuite.core.model import Detector, Equipment, Project, Zone
    from fgsuite.core.optimizer import optimise
    p = Project()
    z = Zone(name="Z", x0=0, y0=0, x1=30, y1=20, floor_z=0, ceiling_z=6, hazards="gas")
    p.zones, p.equipment = [z], [Equipment(tag="E", zone_id=z.id, x=12, y=8, length=6, width=4, height=3, pressure_psig=500)]
    p.detectors = [Detector(tag="OP", kind="opgd", zone_id=z.id, x=0, y=10, z=1.5, x2=30, y2=10, z2=1.5)]
    assert compute(p, z, "gas").f1 + compute(p, z, "gas").f2 == 0
    p.detectors[0].z = p.detectors[0].z2 = 4.0
    assert compute(p, z, "gas").f1 > 0
    p.detectors = []
    for _ in range(3):  # one at a time, as "best next detector" does
        new, _h = optimise(p, z, "gas", Detector(kind="point_gas", z=1.5), 1.0, 2, 1, 2.5)
        p.detectors += new
    at = [(d.x, d.y, d.z) for d in p.detectors]
    assert len(at) == 3 and len(set(at)) == 3
    new, _h = optimise(p, z, "gas", Detector(kind="point_gas", z=1.5), 1.0, 2, 1, 2.5, beams="only")
    assert new[0].kind == "opgd"


def test_effectiveness_case_that_misses_its_risk_reduction_is_a_finding():
    from fgsuite.core import applications as APP
    from fgsuite.core.model import EffectivenessCase
    from fgsuite.core.workflow import guide
    p = APP.build("compressor", {})
    z = p.zones[0]
    p.effectiveness = [EffectivenessCase(zone_id=z.id, hazard="fire", function_type="mitigative", unmitigated_freq=1e-3, tolerable_freq=2e-4)]
    st = next(s for s in guide(p, {f"{z.id}|fire": {"achieved": .8, "verdict": "PASS", "target": .8}})["steps"] if s["id"] == "eff")
    assert st["state"] == "warn" and "not enough" in st["items"][0]["en"]
    st = next(s for s in guide(p, {f"{z.id}|fire": {"achieved": .97, "verdict": "PASS", "target": .9}})["steps"] if s["id"] == "eff")
    assert st["items"][0]["lv"] == "ok" and "still empty" in st["items"][1]["en"], "the figures do, the rest of ISA 4.6 is still to be written"


def test_auto_study_from_a_drawing_with_single_line_pipe_tank_and_pump(tmp_path):
    import ezdxf

    from fgsuite.core import cad_convert as K
    from fgsuite.core.ranking import rank_zone
    from fgsuite.web.study import Study
    doc = ezdxf.new()
    doc.header["$INSUNITS"] = 6
    m = doc.modelspace()
    m.add_line((10, 12), (30, 12), dxfattribs={"layer": "GAS_PIPING"})
    m.add_circle((14, 4), 2.5, dxfattribs={"layer": "TANKS_EQUIPMENT"})
    m.add_lwpolyline([(20, 3), (24, 3), (24, 5), (20, 5)], close=True, dxfattribs={"layer": "TANKS_EQUIPMENT"})
    m.add_lwpolyline([(90, 3), (94, 3), (94, 5), (90, 5)], close=True, dxfattribs={"layer": "TANKS_EQUIPMENT"})
    doc.saveas(tmp_path / "p.dxf")
    s, st = K.open_drawing(str(tmp_path / "p.dxf")), Study(str(tmp_path))
    st.p.cad = dict(s.settings)
    r = st.auto_cad(s, {"fluid": "Ammonia", "pressure": 10, "tox_gas": "NH3", "h2s_ppm": 1e6, "create_zones": True, "replace_zones": True})
    p = st.p
    assert r["equipment"] == 4 and r["runs"] == 1 and len(p.obstacles) == 3
    assert [z.hazards for z in p.zones] == ["fire", "gas", "toxic"] * 2  # the far unit is a zone of its own
    assert {e.eq_type for e in p.equipment} >= {"Atmospheric storage tank", "Piping manifold"}
    assert all(e.tox_gas == "NH3" and e.zone_id for e in p.equipment)
    assert rank_zone(p, p.zones[2])["toxic"].grade != "N/A"
    n = len(p.equipment), len(p.obstacles)
    st.auto_cad(s, {"fluid": "Ammonia", "create_zones": True, "replace_zones": True})
    assert (len(p.equipment), len(p.obstacles)) == n  # a second run replaces, it does not add
