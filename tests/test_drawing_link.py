"""What is drawn is part of the study: equipment, pipes, leak sources and zones are not defined a second time."""
import pytest

from fgsuite.core import cad_convert as K
from fgsuite.core import streams as ST
from fgsuite.core.cad_convert import Item, Session
from fgsuite.core.model import Equipment, Stream, Zone
from fgsuite.web.study import Study, handle


def asset(key, iid, x, y, name="", params=None, **kw):
    it = Item(iid, "asset", "equipment", name or iid, x=x, y=y, asset=key, params=params or {}, **kw)
    return it


def drawn():
    return Session(source="a.dxf", settings={"units": "m"}, items=[
        asset("pump", "P1", 5, 5, "P-101A"), asset("tank", "T1", 20, 5, "T-201"), asset("transformer", "X1", 40, 40),
        Item("V1", "vcyl", "vessel", "V-301", x=5, y=12, r=1, z1=4),
        Item("B1", "prism", "equipment", "Skid", pts=[[10, 10], [13, 10], [13, 12], [10, 12]], z1=2),
        Item("W1", "prism", "building", "Wall", pts=[[0, 20], [9, 20], [9, 20.2], [0, 20.2]], z1=3),
        Item("R1", "run", "pipe", "L1", od=.2191, nps='8"', z=1, path=[[5, 5, 1], [20, 5, 1]])],
        leaks=[K.Leak("LS-01", 8, 5, 1, "flange", True), K.Leak("LS-02", 12, 5, 1, "flange"), K.Leak("LS-03", 14, 5, 1, "flange", status="rejected")])


@pytest.fixture
def st(tmp_path):
    s = Study(str(tmp_path))

    class D:
        pass
    D.s = drawn()
    D.ready = lambda: D.s
    s.drawing_state = D
    ST.set_main(s.p, ST.of("Methane", s.p, pressure_psig=300.0, temp_c=45.0))
    return s


def eq(st):
    return {e.id[4:]: e for e in st.p.equipment if e.id.startswith("drw-")}


def test_equipment_of_the_drawing_is_equipment_of_the_study(st):
    n = st.from_drawing(st.drawing_state.s, {"auto": True})
    E = eq(st)
    assert sorted(E) == ["B1", "P1", "T1", "V1"] and n["equipment"] == 4           # no wall, no transformer
    assert (E["P1"].eq_type, E["P1"].tag, E["P1"].fluid, E["P1"].pressure_psig, E["P1"].temp_c) == ("Centrifugal pump", "P-101A", "Methane", 300, 45)
    assert E["T1"].eq_type == "Atmospheric storage tank" and E["T1"].pressure_psig == 0 and E["T1"].own == ["pressure_psig"]
    assert (E["V1"].eq_type, E["V1"].height) == ("Pressure vessel/reactor", 4)
    assert n["ask"] == 1 and "type not known" in E["B1"].notes and "type not known" not in E["P1"].notes
    assert len(st.p.obstacles) == 6                                                 # the solids are there too
    ST.main(st.p).pressure_psig = 500.0                                             # the fluid of the study changes: they follow
    ST.update(st.p)
    assert E["P1"].pressure_psig == 500 and E["T1"].pressure_psig == 0


def test_it_follows_the_drawing_and_keeps_the_edits_of_the_study(st):
    s = st.drawing_state.s
    st.from_drawing(s, {"auto": True})
    E = eq(st)
    E["P1"].eq_type, E["P1"].pressure_psig, E["P1"].own = "Reciprocating pump", 900.0, ["pressure_psig"]
    st.p.equipment.remove(E["V1"])
    s.items[0].x = 8.0
    s.items[4].name = "SK-9"
    s.items.pop(1)
    assert st.drawing_link()["changed"]
    st.from_drawing(s, {"auto": True})
    F = eq(st)
    assert sorted(F) == ["B1", "P1"]                # the tank left the drawing, the vessel was deleted in the study
    assert F["P1"] is E["P1"] and F["P1"].x > 6 and (F["P1"].eq_type, F["P1"].pressure_psig) == ("Reciprocating pump", 900)
    st.from_drawing(s, {})                          # the button brings everything
    assert sorted(eq(st)) == ["B1", "P1", "V1"] and eq(st)["P1"].eq_type == "Reciprocating pump"


def test_type_and_fluid_are_chosen_in_the_drawing(st):
    s = st.drawing_state.s
    st.p.streams.append(Stream(id="fg", name="Fuel gas", fluid="Propane", pressure_psig=60.0, temp_c=20.0))
    st.from_drawing(s, {"auto": True})
    by = {i.id: i for i in s.items}
    by["B1"].eq_type, by["B1"].stream, by["X1"].eq_type, by["V1"].eq_type = "Fired heater", "fg", "Pressure vessel/reactor", "none"
    assert st.drawing_link()["changed"]
    n = st.from_drawing(s, {"auto": True})
    E = eq(st)
    assert sorted(E) == ["B1", "P1", "T1", "X1"] and n["ask"] == 0
    assert (E["B1"].eq_type, E["B1"].fluid, E["B1"].pressure_psig) == ("Fired heater", "Propane", 60)


def test_equipment_typed_by_hand_is_not_doubled(st):
    st.p.equipment.append(Equipment(tag="MINE", eq_type="Compressor/expander", x=3.9, y=10.9, length=2.2, width=2.2, pressure_psig=77))
    st.from_drawing(st.drawing_state.s, {"auto": True})
    st.from_drawing(st.drawing_state.s, {"auto": True})
    v = eq(st)["V1"]
    assert (v.tag, v.eq_type, v.pressure_psig) == ("MINE", "Compressor/expander", 77) and len(st.p.equipment) == 4


def test_no_fluid_yet(st):
    st.p.streams.clear()
    st.from_drawing(st.drawing_state.s, {"auto": True})
    assert len(eq(st)) == 4 and not eq(st)["P1"].fluid
    st.derived()
    ST.set_main(st.p, ST.of("Propane", st.p, pressure_psig=100.0))
    ST.update(st.p)
    assert (eq(st)["P1"].fluid, eq(st)["P1"].pressure_psig, eq(st)["T1"].pressure_psig) == ("Propane", 100, 0)


def test_suggested_leaks_wait_for_a_yes(st):
    s = st.drawing_state.s
    st.from_drawing(s, {"auto": True})
    assert [(k.tag, k.confirmed) for k in st.p.leak_sources] == [("LS-01", True), ("LS-02", False)]
    st.p.leak_sources[1].confirmed = True
    st.from_drawing(s, {"auto": True})
    assert st.p.leak_sources[1].confirmed and not st.drawing_link()["changed"]
    s.leaks.append(K.Leak("LS-04", 16, 5, 1, "flange"))
    assert st.drawing_link()["changed"]


def test_zones_round_what_was_drawn(st):
    n = st.from_drawing(st.drawing_state.s, {"auto": True})
    assert n["loose"] == [4, 1]
    r = handle(st, st.drawing_state, "POST", "/study/zones_round", {})
    p = st.p
    assert r["made"] == len(p.zones) == 2 and {z.hazards for z in p.zones} == {"fire", "gas"}
    assert all(p.zone(e.zone_id) for e in p.equipment) and any(e.notes == ST.PIPING for e in p.equipment)
    ranks = st.derived()["ranking"]
    assert all(ranks[z.id][z.hazards]["grade"] in "ABC" for z in p.zones)
    with pytest.raises(ValueError):
        st.zones_round()


def test_a_zone_drawn_later_takes_its_equipment(st):
    st.from_drawing(st.drawing_state.s, {"auto": True})
    st.p.zones.append(Zone(id="z", x0=0, y0=0, x1=9, y1=9))
    ST.update(st.p)
    assert {e.tag for e in st.p.equipment if e.zone_id == "z"} == {"P-101A", "PIPING"}


def test_auto_study_does_not_double_it(st, monkeypatch, tmp_path):
    ezdxf = pytest.importorskip("ezdxf")
    d = ezdxf.new("R2010")
    d.header["$INSUNITS"] = 6
    d.modelspace().add_line((0, 0), (30, 0))
    d.saveas(tmp_path / "a.dxf")
    s = K.open_drawing(str(tmp_path / "a.dxf"))
    s.items = drawn().items
    st.drawing_state.s, st.drawing_state.trace_graph = s, staticmethod(lambda purpose: None)
    st.p.equipment.append(Equipment(tag="MINE", x=3.9, y=10.9, length=2.2, width=2.2))
    st.from_drawing(s, {"auto": True})
    st.auto_cad(s, {"fluid": "Propane", "pressure": 5.0, "create_zones": True, "replace_zones": True})
    ids = [e.id for e in st.p.equipment]
    assert len(ids) == len(set(ids)) and sorted(eq(st)) == ["B1", "P1", "T1", "V1"] and eq(st)["P1"].fluid == "Propane"
    s.items[0].x = 8.0
    st.from_drawing(s, {"auto": True})
    assert eq(st)["P1"].x > 6 and len(eq(st)) == 4
