"""The second review round after 7.3. All drawings are synthetic."""
from __future__ import annotations

import copy

import numpy as np
import pytest

from fgsuite.core import coverage as C
from fgsuite.core import equip as E
from fgsuite.core import label as LB
from fgsuite.core import workflow as WF
from fgsuite.core import zone_rules as ZR
from fgsuite.core.model import Detector, Equipment, Project, Zone
from fgsuite.core.optimizer import carrier
from fgsuite.core.ranking import may_be, rank_equipment
from fgsuite.web.study import Study, handle

from . import gas_units as U
from .test_gas_units import study_of, unit


@pytest.mark.parametrize("text, key, want", [
    ("GAS/GLYCOL EXCHANGER", "hex_st", None), ("GAS CONDENSATE SEPARATOR V-1", "separator", None), ("AMINE REFLUX DRUM", "vessel_v", None),
    ("N2 BLANKETED METHANOL TANK", "tank", "Methanol"), ("NITROGEN BLANKETED CONDENSATE TANK", "tank", "Condensate"),
    ("CHLORINE DRUM - POTABLE WATER", "vessel_v", "Cl2"), ("COOLING WATER CHLORINE DOSING SKID", "skid", "Cl2"),
    ("CONDENSATE PUMP", "pump", "Condensate"), ("GAS OIL TANK", "tank", "Diesel"), ("NITROGEN REJECTION UNIT", "", None)])
def test_the_dangerous_fluid_of_a_name_counts(text, key, want):
    got = LB.service(text, key)
    assert (got if got is None else got[0] if isinstance(got, tuple) else got) == want


@pytest.mark.parametrize("text, key", [("DIESEL FIRE PUMP P-9", "pump"), ("STEAM CONDENSATE DRUM", "vessel_v"), ("COOLING TOWER", "column"), ("NITROGEN VESSEL", "vessel_v"),
                                       ("INSTRUMENT AIR COMPRESSOR", "compressor")])
def test_utilities_stay_utilities(text, key):
    assert LB.service(text, key) == ""


def test_the_oil_console_is_not_the_compressor():
    assert [k.key for k, *_ in E.read_words("GAS COMPRESSOR LUBE OIL SKID")] == ["skid"]
    assert [k.key for k, *_ in E.read_words("GAS COMPRESSOR")] == ["compressor"]


def test_an_open_question_about_the_type_is_ranked_with_the_worst_answer():
    z = Zone(name="A")
    e = Equipment(tag="X-1", eq_type="Pressure vessel/reactor", fluid="Natural gas", pressure_psig=700, nbp_c=-160, flash_point_c=-188)
    plain = rank_equipment(e, z)
    e.notes = "auto from CAD: 60%, type not known - check (may be: Pressure vessel/reactor | Compressor/expander)"
    asked = rank_equipment(e, z)
    assert may_be(e) == ["Pressure vessel/reactor", "Compressor/expander"]
    sure = rank_equipment(Equipment(tag="K-1", eq_type="Compressor/expander", fluid="Natural gas", pressure_psig=700, nbp_c=-160, flash_point_c=-188), z)
    assert "may be: Compressor/expander" in repr(asked) and "may be" not in repr(plain) + repr(sure)


def test_flame_detectors_high_up_have_something_to_hang_on(tmp_path):
    s = unit(tmp_path, "ngl")
    for e in s.p.equipment:
        e.height = {"T-501": 40, "T-502": 30, "T-503": 30, "T-504": 25}.get(e.tag, e.height)
    q = next(z for z in s.p.zones if z.hazards == "fire")
    v = ZR.fire_vertical(s.p, q)
    q.floor_z, q.ceiling_z = v.z0, v.z1
    r = s.auto_layout({"fresh": True, "only": [q.id + "|fire"]})
    s.p.detectors += [Detector(**{k: v for k, v in d.items() if k in Detector.__dataclass_fields__}) for d in r["new"]]
    row = next(x for x in r["rows"] if x["hazard"] == "fire")
    z = next(q for q in s.p.zones if q.id == row["zone"])
    assert row["after"] >= row["target"] and row["high"]
    for tag, _z, at in row["high"]:
        assert at and carrier(s.p, z, next(d for d in s.p.detectors if d.tag == tag)) == at


def test_a_small_move_never_leaves_the_platform():
    from fgsuite.core import optimizer as OP
    z = Zone(name="A", x0=0, y0=0, x1=40, y1=40, floor_z=0, ceiling_z=30, hazards="fire")
    p = Project()
    p.zones = [z]
    p.equipment = [Equipment(tag="T-1", zone_id=z.id, x=10, y=10, length=2, width=2, height=30)]
    c = [Detector(kind="flame", x=15.9, y=11, z=24.0), Detector(kind="flame", x=30, y=30, z=6.0)]
    near = [q for d in c for q in OP._around(d, 1.5, "fire")]
    left = OP._carried(p, z, near, 6.0)
    assert len(left) < len(near) and all(q.z == 6 or OP.carrier(p, z, q) == "T-1" for q in left) and sum(q.z == 6 for q in left) == 8
    assert OP._carried(p, z, near, None) == near, "masts are allowed: anywhere"


def test_part_points_are_the_box_without_its_null_zones():
    p = Project()
    z = Zone(name="A", x0=.3, y0=0, x1=60.7, y1=46, floor_z=0, ceiling_z=8, hazards="fire", graded_mode="equipment")
    p.zones, rng = [z], np.random.default_rng(3)
    p.equipment = [Equipment(tag=f"V-{i}", zone_id=z.id, fluid="Natural gas", pressure_psig=700, x=float(rng.uniform(0, 55)), y=float(rng.uniform(0, 42)),
                             length=float(rng.uniform(1, 5)), width=float(rng.uniform(1, 3)), height=float(rng.uniform(1, 6))) for i in range(40)]
    g, e = C.build_grid(p, z), 1e-6
    P = g.pts
    for part in C.handover_parts(p, z):
        m = g.free & ((P >= np.array(part.box[:3]) - e) & (P <= np.array(part.box[3:]) + e)).all(axis=1)
        for b in part.nulls:
            m &= g.graded | ~((P >= np.array(b[:3]) - e) & (P <= np.array(b[3:]) + e)).all(axis=1)
        assert (C.part_points(g, part) == m).all()


def test_a_study_of_an_older_reading_is_compared_and_not_changed(tmp_path):
    U.make("dehy", tmp_path / "d.dxf")
    f, bar, t, ppm = U.FL["dehy"]
    s = study_of(tmp_path, tmp_path / "d.dxf", f, bar, t, ppm)
    said = lambda: [i for st in WF.guide(s.p)["steps"] for i in st["items"] if i["at"] == "recheck"]  # noqa: E731
    assert not said()
    call = lambda: handle(s, s.drawing_state, "POST", "/study/recheck", {})["rows"]  # noqa: E731
    assert call() == []
    s.p.d3d_settings.pop("read_with")
    assert said()
    gone, other = [e for e in s.p.equipment if e.tag != "PIPING"][:2]
    s.p.equipment.remove(gone)
    other.eq_type = "Sump/sump pump"
    before = copy.deepcopy(s.p.to_dict())
    rows = {r["tag"]: r for r in call()}
    assert rows[gone.tag]["what"] == "new" and rows[other.tag]["was"][0] == "Sump/sump pump" and len(rows) == 2
    assert s.p.to_dict() == before


def test_a_zone_that_cannot_be_calculated_says_so_in_the_steps(tmp_path):
    s = Study(str(tmp_path))
    z = Zone(name="mm", x1=60000, y1=40000, ceiling_z=8, hazards="fire", graded_mode="zone")
    s.p.zones = [z]
    s.p.equipment = [Equipment(tag="V-1", zone_id=z.id, fluid="Natural gas", pressure_psig=700, nbp_c=-160, flash_point_c=-188)]
    s.p.detectors = [Detector(tag="FD-1", kind="flame", zone_id=z.id)]
    s.coverage_all()
    t = [i["en"] for st in s.derived()["guide"]["steps"] for i in st["items"] if i["at"] == z.id + "|fire"]
    assert any("not calculated." in x for x in t) and not any("graded volume is empty" in x for x in t)
