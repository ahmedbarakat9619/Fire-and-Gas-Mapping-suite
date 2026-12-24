"""v7.6: the flame detector of the study and its range, the FSRU jetty, places in the open air, zones that the engineer resizes, and
everything automatic that stays as the engineer left it."""
import ezdxf
import pytest

from fgsuite.core import applications as A
from fgsuite.core import cad as C
from fgsuite.core import coverage as COV
from fgsuite.core import design_basis as DB
from fgsuite.core import placement as PL
from fgsuite.core import refdata as R
from fgsuite.core import streams as ST
from fgsuite.core.model import Equipment, Project, UserDecision, Zone
from fgsuite.web.study import Study, handle

from .test_drawing_link import st  # noqa: F401 - the study with a drawing


def fire_zone(p):
    return next(z for z in p.zones if z.hazards in ("fire", "all"))


# ---------------------------------------------------------------- the flame detector
def test_the_figures_of_the_data_sheet():
    L = R.FLAME_DETECTOR_LIBRARY
    assert [L[f"Honeywell FS24X Plus ({s})"]["range_m"] for s in ("Low", "Medium", "High", "Very High")] == [15, 30, 45, 60]
    assert all(L[f"Honeywell FS24X Plus ({s})"][k] == v for s in ("Low", "High") for k, v in (("hfov", 120), ("vfov", 120), ("edge_factor", .5)))
    assert R.DEFAULT_FLAME == "Honeywell FS24X Plus (Medium)" in L


def test_it_is_the_automatic_detector_and_another_one_can_be():
    p = A.build("metering", {"split": True})
    z = fire_zone(p)
    assert PL.best_model(p, z, "fire") == R.DEFAULT_FLAME
    p.philosophy.flame_model = "Honeywell FS24X Plus (High)"
    assert PL.best_model(p, z, "fire").endswith("(High)")
    p.philosophy.flame_model = "a model that is gone"
    assert PL.best_model(p, z, "fire") == R.DEFAULT_FLAME


@pytest.mark.parametrize("fluid, want", [("Hydrogen", R.DEFAULT_FLAME), ("Ammonia (NH3)", "Multi-spectrum IR (hydrogen)"), ("Natural gas", R.DEFAULT_FLAME)])
def test_a_flame_the_head_was_not_tested_with_gets_another_head(fluid, want):
    p = Project()
    p.zones = [Zone(name="A", x1=20, y1=20, ceiling_z=6)]
    from fgsuite.core import fluids as F
    name = next((n for n in F.names(p) if n.lower().startswith(fluid.split(" ")[0].lower())), None)
    if name is None:
        pytest.skip("no such fluid")
    p.equipment = [Equipment(tag="V-1", fluid=name, pressure_psig=300, zone_id=p.zones[0].id, x=5, y=5, length=3, width=2, height=2)]
    assert PL.best_model(p, p.zones[0], "fire") == want


def test_the_own_detector_of_the_engineer_starts_every_new_study(tmp_path):
    s = Study(str(tmp_path))
    own = {"name": "Head X", "kind": "flame", "range_m": 25.0, "hfov": 100.0, "vfov": 80.0, "edge_factor": .6, "h2": False}
    s.p.library = {**s.p.library, "detectors": [own]}
    R.use_own(s.p.library)
    handle(s, None, "POST", "/study/default_flame", {"name": "Head X"})
    s2 = Study(str(tmp_path))
    j = handle(s2, None, "POST", "/study/new", {})
    assert j["project"]["philosophy"]["flame_model"] == "Head X" and j["refs"]["flame_lib"]["Head X"]["range_m"] == 25 and j["refs"]["user_flame"] == "Head X"
    assert handle(s2, None, "POST", "/study/application", {"key": "lpg_storage"})["project"]["philosophy"]["flame_model"] == "Head X", "from the gallery too"
    handle(s2, None, "POST", "/study/default_flame", {"name": ""})
    assert handle(s2, None, "POST", "/study/new", {})["project"]["philosophy"]["flame_model"] == ""
    with pytest.raises(ValueError):
        handle(s2, None, "POST", "/study/default_flame", {"name": "nobody"})


def test_the_range_is_not_longer_than_the_tested_one():
    p = A.build("refinery", {"split": True})
    z = fire_zone(p)
    b = DB.zone_basis(p, z)
    assert b.fire_range_factor <= 1 and DB.range_cap(p) == 1
    p.philosophy.flame_range_max = 1.5
    assert DB.range_cap(p) == 1                                  # nobody names the test
    p.philosophy.flame_range_ref = "Test report 12"
    assert DB.range_cap(p) == 1.5
    small = [x for x in (DB.fire_range_factor(25), DB.fire_range_factor(50), DB.fire_range_factor(200))]
    assert small[0] < small[1] <= small[2]                       # a small fire still shortens it


def test_a_higher_sensitivity_is_shown_when_the_chosen_one_cannot_reach_the_target(tmp_path):
    p = A.build("custom", {"split": True, "length": 45, "width": 26, "indoor": True, "height": 38})
    z = fire_zone(p)
    p.zones, p.detectors, p.leak_sources = [z], [], []
    p.equipment = [Equipment(tag=f"T-{i}", zone_id=z.id, fluid="Natural gas", pressure_psig=700, x=4 + 13 * i, y=9, length=3.5, width=3.5, height=34) for i in range(3)]
    p.philosophy.flame_model = "Honeywell FS24X Plus (Low)"
    s = Study(str(tmp_path))
    s.set_project(p)
    r = s.auto_layout({"fresh": True, "target": .9})
    row = r["rows"][0]
    if row["alts"]:
        assert row["alts"][0]["type"].endswith("(Low)") and row["alts"][1]["type"].endswith("(Medium)")
        assert row["after"] == max(a["after"] for a in row["alts"]) or row["after"] >= .9
    assert row["after"] >= .9 and {d["model"] for d in r["new"]} == ({row["type"]} if row["alts"] else {"Honeywell FS24X Plus (Low)"})


# ---------------------------------------------------------------- applications
def test_the_fsru_jetty_is_an_application(tmp_path):
    p = A.build("jetty_fsru", {"split": True})
    assert {e.fluid for e in p.equipment} >= {"Natural gas"} and all(not z.indoor for z in p.zones)
    s = Study(str(tmp_path))
    s.set_project(p)
    s.auto_layout({"fresh": True})
    r = s.auto_layout({"fresh": True})
    assert r["rows"] and all(x["after"] >= x["min_acc"] for x in r["rows"])


def test_the_open_air_has_no_height_to_type():
    p = A.build("metering", {"split": False})
    top = max(e.elevation + e.height for e in p.equipment)
    assert top <= p.zones[0].ceiling_z <= max(top + 6, 8)
    assert not any("x 0 m" in a for a in p.assumptions)
    q = A.build("metering", {"split": False, "indoor": True, "height": 7})
    assert q.zones[0].ceiling_z == 7


# ---------------------------------------------------------------- the automatic layout
@pytest.mark.parametrize("item", [(6, 6, 14, 4, 4, 3), (5, 4, 20, 12, 3, 1.5)])
def test_the_first_metres_under_raised_equipment_are_seen(tmp_path, item):
    p = A.build("custom", {"split": True, "length": 30, "width": 22, "indoor": True, "height": 16})
    z = fire_zone(p)
    p.zones, p.detectors, p.leak_sources, z.graded_mode = [z], [], [], "zone"
    x, y, dx, dy, h, e = item
    p.equipment = [Equipment(tag="V-1", zone_id=z.id, fluid="Natural gas", pressure_psig=580, x=x, y=y, length=dx, width=dy, height=h, elevation=e)]
    s = Study(str(tmp_path))
    s.set_project(p)
    row = s.auto_layout({"fresh": True})["rows"][0]
    assert row["after"] >= row["target"] and row["ground"] is None


def test_the_layout_does_not_stop_at_sixty(tmp_path):
    p = A.build("custom", {"split": True, "length": 60, "width": 40, "indoor": True, "height": 6})
    z = next(q for q in p.zones if q.hazards == "gas")
    p.zones, p.detectors, p.leak_sources, z.graded_mode = [z], [], [], "zone"
    p.equipment = [Equipment(tag="K-1", zone_id=z.id, eq_type="Compressor/expander", fluid="Natural gas", pressure_psig=900, x=25, y=18, length=8, width=4, height=3)]
    s = Study(str(tmp_path))
    s.set_project(p)
    row = s.auto_layout({"fresh": True, "types": "point", "quality": "fast", "target": .9, "k": 1})["rows"][0]
    assert row["stop"] == "" and row["after"] >= .9 and row["added"] > 60


# ---------------------------------------------------------------- everything automatic can be changed and stays so
def test_the_distance_round_the_equipment_is_set_per_zone():
    p = A.build("metering", {"split": True})
    z = fire_zone(p)
    a = COV.build_grid(p, z).graded.sum()
    z.buffer_m = 4.0
    assert COV.graded_buffer(p, z) == 4 and COV.build_grid(p, z).graded.sum() > a
    z.buffer_m = None
    assert COV.graded_buffer(p, z) == p.philosophy.graded_buffer_m
    assert Project.from_dict(p.to_dict()).zones[0].buffer_m is None


def test_the_own_decision_replaces_the_automatic_one():
    p = A.build("metering", {"split": True})
    d = next(x for x in DB.all_decisions(p) if x.zone)
    p.decisions = [UserDecision(topic=d.topic, zone=d.zone, choice="mine", why="because")]
    same = [x for x in DB.all_decisions(p) if (x.topic, x.zone) == (d.topic, d.zone)]
    assert [x.choice for x in same] == ["mine"]


def test_a_changed_shape_survives_the_drawing_until_it_is_given_back(st):  # noqa: F811
    s = st.drawing_state.s
    st.from_drawing(s, {"auto": True})
    ob = next(o for o in st.p.obstacles if "Skid" in o.name)
    ob.z1 = 5.5
    n = st.from_drawing(s, {"auto": True})
    assert next(o for o in st.p.obstacles if "Skid" in o.name).z1 == 5.5 and any("Skid" in x for x in n["edited"])
    st.from_drawing(s, {"force": True})
    assert next(o for o in st.p.obstacles if "Skid" in o.name).z1 != 5.5


def test_a_zone_of_the_drawing_keeps_the_size_given_here(st):  # noqa: F811
    s = st.drawing_state.s
    s.zones = [{"id": "z1", "kind": "zone", "name": "Area 1", "x0": 0, "y0": 0, "z0": 0, "x1": 30, "y1": 25, "z1": 6, "hazards": "all"}]
    st.from_drawing(s, {"auto": True})
    z = next(q for q in st.p.zones if q.name.startswith("Area 1"))
    z.x1 = 24.0
    n = st.from_drawing(s, {"auto": True})
    assert next(q for q in st.p.zones if q.id == z.id).x1 == 24 and n["edited"]
    st.from_drawing(s, {"force": True})
    assert next(q for q in st.p.zones if q.id == z.id).x1 == 30


def test_the_box_made_round_the_pipes_can_be_resized(st):  # noqa: F811
    st.p.zones = [Zone(name="A", x0=0, y0=0, x1=30, y1=30, ceiling_z=6)]
    st.from_drawing(st.drawing_state.s, {"auto": True})
    ST.update(st.p)
    e = next((q for q in st.p.equipment if q.notes.startswith("auto: pipes")), None)
    assert e is not None
    e.width = 7.0
    ST.update(st.p)
    assert next(q for q in st.p.equipment if q.id == e.id).width == 7


# ---------------------------------------------------------------- reading big drawings
def test_a_block_is_taken_apart_once_with_the_same_result(monkeypatch):
    doc = ezdxf.new("R2018")
    b = doc.blocks.new("PUMP")
    b.add_circle((0, 0), 1)
    b.add_line((0, 0), (2, 0))
    m = doc.modelspace()
    for i in range(5):
        m.add_blockref("PUMP", (10 * i, 0), dxfattribs={"rotation": 30 * i})
    key = lambda: [(e.dxftype(), tuple(e.dxf.center) if e.dxftype() == "CIRCLE" else tuple(e.dxf.end)) for q in m for e in C.flatten(q)]  # noqa: E731
    plain, calls, real = key(), [], C._flatten_insert
    monkeypatch.setattr(C, "_flatten_insert", lambda *a: calls.append(1) or real(*a))
    with C.kept_blocks():
        assert key() == plain == key()
    assert len(calls) == 5 and C._KEPT is None


def test_the_gas_of_a_high_hall_is_offered_two_volumes():
    """Under the roof and at the equipment: about half the detectors of the whole height, for the same target."""
    from fgsuite.core import applications as APP, workflow as WF, zone_rules as ZR
    p = APP.build("compressor", {})
    z = p.zones[0]
    hall = ZR.high_hall(p, z)
    assert hall["roof_z0"] == z.ceiling_z - 5 and hall["low"]["ceiling_z"] == hall["roof_z0"] and hall["low"]["graded_mode"] == "equipment"
    assert any(i["at"] == f"split:{z.id}" for s in WF.guide(p, None, False)["steps"] for i in s["items"])
    q = APP.build("compressor", {"split": True})
    assert [(v.floor_z, v.ceiling_z) for v in q.zones if v.hazards == "gas"] == [(5, 10), (0, 5)] and any("high hall" in a for a in q.assumptions)
    z.ceiling_z = 6
    assert ZR.high_hall(p, z) is None
    assert ZR.high_hall(APP.build("lpg_storage", {}), APP.build("lpg_storage", {}).zones[0]) is None
