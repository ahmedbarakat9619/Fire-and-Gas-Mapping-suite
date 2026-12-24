"""Own equipment types, detector models and toxic gases of a study: known everywhere, saved with it, gone with the next study."""
import pytest

from fgsuite.core import refdata as R
from fgsuite.core.examples import well_bay_demo
from fgsuite.core.model import Project
from fgsuite.core.ranking import rank_equipment
from fgsuite.web.study import Study

LIB = {"equipment": [{"name": "Mercury bed", "like": "Pressure vessel/reactor"}, {"name": "Odd one", "like": "no such type"}, {"name": "Fired heater", "like": "LP storage tank"}],
       "detectors": [{"name": "X5", "kind": "flame", "range_m": 50, "hfov": 100, "vfov": 80, "edge_factor": 3}, {"name": "", "kind": "flame"},
                     {"name": "Mercaptan cell", "kind": "toxic", "gas": "Mercaptan"}, {"name": "Beam 9", "kind": "opgd", "max_path_m": 60}],
       "toxic": [{"name": "Mercaptan", "idlh": 150, "stel": None, "rd": 1.66}, {"name": "No data", "idlh": 0}]}


@pytest.fixture(autouse=True)
def clean():
    yield
    R.use_own({})


def test_own_entries_are_used_and_builtin_ones_stay(tmp_path):
    before = dict(R.EQUIPMENT_BASE_FREQUENCY), dict(R.FLAME_DETECTOR_LIBRARY), dict(R.GAS_DETECTOR_LIBRARY), dict(R.TOXIC_GASES)
    p = well_bay_demo()
    p.library = LIB
    e = p.equipment[0]
    e.eq_type = "Mercury bed"
    s = Study(str(tmp_path))
    s.set_project(p)
    assert R.EQUIPMENT_BASE_FREQUENCY["Mercury bed"] == 2.0 == R.EQUIPMENT_BASE_FREQUENCY["Odd one"]
    assert R.EQUIPMENT_BASE_FREQUENCY["Fired heater"] == before[0]["Fired heater"]                        # a table value cannot be replaced
    assert R.FLAME_DETECTOR_LIBRARY["X5"] == {"range_m": 50.0, "hfov": 100.0, "vfov": 80.0, "edge_factor": 1.0}
    assert R.GAS_DETECTOR_LIBRARY["Beam 9"]["max_path_m"] == 60 and R.TOXIC_GASES["Mercaptan"] == (150.0, 15.0, 7.5, 1.66) and "No data" not in R.TOXIC_GASES
    r = s.refs()
    assert "Mercury bed" in r["equipment_types"] and r["eq_like"]["Mercury bed"] == "Pressure vessel/reactor"
    t = " ".join(rank_equipment(e, p.zone(e.zone_id))["fire"].trace)
    assert "own type, taken like Pressure vessel/reactor" in t
    q = Project.from_dict(p.to_dict())                          # saved and read again
    assert q.library == LIB
    s.set_project(q)
    assert "X5" in R.FLAME_DETECTOR_LIBRARY
    s.set_project(Project())                                    # another study does not know them
    assert before == (R.EQUIPMENT_BASE_FREQUENCY, R.FLAME_DETECTOR_LIBRARY, R.GAS_DETECTOR_LIBRARY, R.TOXIC_GASES) and not R.EQUIPMENT_LIKE


def test_own_actions_reach_the_report(tmp_path):
    from docx import Document

    from fgsuite.core.report import build_report
    p = well_bay_demo()
    p.philosophy.fire_actions += ", Start the fire water pump"
    f = str(tmp_path / "r.docx")
    build_report(p, f)
    assert any("Start the fire water pump" in c.text for t in Document(f).tables for r in t.rows for c in r.cells)


def test_a_toxic_fluid_with_toxic_gas_switched_off_is_said():
    from fgsuite.core import applications as A
    from fgsuite.core.workflow import guide
    for key, want in (("chlorine", True), ("ammonia", True), ("valve_room", False)):
        t = str(guide(A.build(key, {"toxic": False})))
        assert ("is toxic itself" in t) is want, key
    assert "is toxic itself" not in str(guide(A.build("chlorine", {"toxic": True})))
