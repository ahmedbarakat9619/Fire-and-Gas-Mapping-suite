"""Every application of the library opens as a study that can be walked to the end: ranked, laid out, covered, reported."""
import os

import pytest

from fgsuite.core import applications as A
from fgsuite.core import fluids as F
from fgsuite.core import placement as PL
from fgsuite.core import refdata as R
from fgsuite.core.design_basis import all_decisions
from fgsuite.core.model import Detector, Equipment, Project, Zone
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
    assert "hydrogen" in PL.best_model(p, f, "fire") and PL.best_model(p, g, "gas").startswith("Catalytic")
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
    assert guide(p)["next"]["ws"] == "plant"
    p = A.build("pump_station", {"name": "Pumps", "split": True})
    assert guide(p)["next"] == {"ws": "layout", "lv": "todo", "en": "Fire zone / Fire: no detector", "ar": guide(p)["next"]["ar"],
                                "at": p.zones[0].id + "|fire"}
    p.zones[0].grade_override = {"fire": "A"}
    assert guide(p)["next"]["at"] == "override"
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
