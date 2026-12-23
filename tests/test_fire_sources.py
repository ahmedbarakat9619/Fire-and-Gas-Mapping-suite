"""Where a fire is looked for: at the release sources and the items with a target of their own, not along welded pipe (ISA A.1-A.8, B.5.1, D.2; EGPC Annex C)."""
import math

import numpy as np
import pytest

from fgsuite.core import coverage as C
from fgsuite.core import streams as S
from fgsuite.core import wind as W
from fgsuite.core.integrity import fingerprint
from fgsuite.core.isa_check import check
from fgsuite.core.model import Detector, Equipment, LeakSource, Obstacle, PipeRun, Project, Stream, Zone
from fgsuite.core.occlusion import project_solids
from fgsuite.core.optimizer import optimise
from fgsuite.core.ranking import rank_zone


def line(basis="sources", leaks=((5, 10), (35, 10)), fluid="Methane", temp=20, z=1.5, **zone):
    """A 40 m pipe with a flange near each end; the rest is welded."""
    p = Project()
    p.philosophy.fire_basis = basis
    p.streams = [S.of(fluid, None, pressure_psig=900, temp_c=temp)]
    p.zones = [Zone(id="z", name="Fire", hazards="fire", x0=0, y0=0, x1=40, y1=20, ceiling_z=6, **zone)]
    p.pipe_runs = [PipeRun(name="L", x1=0, y1=10, z1=z, x2=40, y2=10, z2=z, od=.3)]
    p.leak_sources = [LeakSource(tag=f"LS-{i:02d}", x=x, y=y, z=z, zone_id="z") for i, (x, y) in enumerate(leaks, 1)]
    S.update(p)
    return p


def graded(p, hazard="fire"):
    g = C.build_grid(p, p.zones[0], hazard=hazard)
    return g.pts[g.graded]


def test_welded_pipe_is_not_watched_for_fire_but_still_ranks():
    a, b = line(), line("all")
    x = graded(a)[:, 0]
    assert len(x) < .4 * len(graded(b)) and not ((x > 8) & (x < 32)).any()
    assert rank_zone(a, a.zones[0])["fire"].rank == rank_zone(b, b.zones[0])["fire"].rank


def test_without_a_source_the_whole_volume_stays():
    assert len(graded(line(leaks=()))) == len(graded(line("all", leaks=())))


def test_a_whole_zone_stays_whole():
    p = line(graded_mode="zone")
    assert not C.source_basis(p, p.zones[0], "fire") and len(graded(p)) == len(graded(line("all", graded_mode="zone")))


def test_an_old_study_keeps_its_volume_and_a_new_one_starts_at_the_sources():
    d = line().to_dict()
    assert Project.from_dict(d).philosophy.fire_basis == "sources" == Project().philosophy.fire_basis
    d["philosophy"].pop("fire_basis")
    assert Project.from_dict(d).philosophy.fire_basis == "all"


def test_liquid_burns_on_the_ground_under_its_source_and_gas_does_not():
    low = lambda p: graded(p)[:, 2].min()  # noqa: E731
    assert low(line(fluid="Condensate", temp=30, z=5)) == .5 and low(line(z=5)) >= 2.5


@pytest.mark.parametrize("basis", ["sources", "all"])
def test_what_does_not_burn_or_has_no_grade_is_not_watched(basis):
    p = line(basis)
    for tag, y, kw in (("N2", 17, dict(fluid="Nitrogen", pressure_psig=100)), ("DO", 3, dict(fluid="Diesel", eq_type="Atmospheric storage tank", pressure_psig=0, temp_c=20, flash_point_c=60, nbp_c=180))):
        p.equipment.append(Equipment(tag=tag, zone_id="z", x=19, y=y - 1, length=2, width=2, height=2, **{"eq_type": "Pressure vessel/reactor", **kw}))
    z = p.zones[0]
    p.zones[0].occupancy = "rare"
    assert {e.tag for e in C.rated_equipment(p, z, "fire")[1]} == {"N2", "DO"}
    q = graded(p)
    assert not ((abs(q[:, 0] - 20) < 1) & ((q[:, 1] > 15.5) | (q[:, 1] < 4.5))).any()
    z.grade_override = {"fire": "B"}
    p.equipment = [e for e in p.equipment if e.tag in ("N2", "DO")]
    p.leak_sources, p.pipe_runs = [], []
    assert len(C.rated_equipment(p, z, "fire")[0]) == 2             # nothing has a grade: the one the engineer typed is for all


def test_a_source_of_something_that_does_not_burn_is_none():
    p = line()
    p.streams.append(Stream(name="N2", fluid="Nitrogen", pressure_psig=100))
    p.leak_sources[1].stream = "N2"
    assert [q[0] for q in C.release_points(p, p.zones[0], "fire")] == ["LS-01"]


def test_cold_diesel_is_a_fire_source_and_no_gas_source():
    p = line(fluid="Diesel")
    assert len(C.release_points(p, p.zones[0], "fire")) == 2 and not C.release_points(p, p.zones[0], "gas")


def test_every_sub_zone_reaches_the_target():
    p = line()
    z = p.zones[0]
    new, h = optimise(p, z, "fire", Detector(kind="flame", z=4, range_m=30, hfov=90, vfov=90), .8, 2, 20, 4.0)
    p.detectors += new
    parts = W.sub_zones(p, z, "fire", C.compute(p, z, "fire"))
    assert h[-1][1] >= .8 and len(parts) == 2 and min(q["achieved"] for q in parts) >= .8
    assert all(tags for _s, tags in C.leak_source_visibility(p))


def test_flame_view_against_a_calculation_of_its_own():
    """Cone, range towards the edge and line of sight, calculated a second time by turning the points and walking along the ray."""
    p = line("all")
    p.obstacles = [Obstacle(name="wall", x=18, y=4, length=.5, width=9, z0=0, z1=4)]
    d, pts, so = Detector(kind="flame", x=2, y=1, z=5, pan_deg=25, tilt_deg=-12, range_m=30, hfov=90, vfov=80, edge_factor=.6), graded(p), project_solids(p)
    a, t, o = math.radians(25), math.radians(-12), np.array([2, 1, 5.0])
    want = []
    for q in pts:
        v = q - o
        x, y = v[0] * math.cos(a) + v[1] * math.sin(a), -v[0] * math.sin(a) + v[1] * math.cos(a)
        X, Z = x * math.cos(t) + v[2] * math.sin(t), -x * math.sin(t) + v[2] * math.cos(t)
        r, e = np.linalg.norm(v), math.hypot(math.degrees(math.atan2(abs(y), X)) / 45, math.degrees(math.atan2(abs(Z), X)) / 40)
        ok = X > 0 and e <= 1 and r <= 30 * (1 - .4 * e)
        want.append(ok and not so.inside(o + np.linspace(0, 1, int(r / .03) + 2)[1:-1, None] * v).any())
    got = C.flame_sees(d, pts, 1.0, so)
    assert 50 < got.sum() < len(pts) and (got == np.array(want)).all()


def test_the_basis_is_said_and_a_change_of_it_ages_the_detect3d_result():
    a, b = line(), line("all")
    f = {q["en"]: q for q in W.factors(a, a.zones[0], "fire")}
    assert "not graded" in f["Welded pipe"]["value_en"] and "A.1" in f["Welded pipe"]["ref"] and "Design fire" in f
    assert "Cloud to detect" not in f and all(q["ref"] and q["value_ar"] for q in f.values())
    from fgsuite.core.design_basis import all_decisions
    assert any(d.topic == "Graded volume for fire" and "lowest likelihood" in d.why_en for d in all_decisions(a))
    assert {q["key"]: q["state"] for q in check(a, {})}["fire_places"] == "part"
    assert {q["key"]: q["state"] for q in check(b, {})}["fire_places"] == "ok"
    assert fingerprint(a, a.zones[0], "fire") != fingerprint(b, b.zones[0], "fire")


@pytest.mark.parametrize("hazard", ["fire", "gas"])
def test_a_typed_welded_segment_is_no_source_either(hazard):
    p = line(leaks=((5, 10),))
    p.philosophy.gas_philosophy = "release"
    p.zones[0].hazards = "all"
    p.equipment.append(Equipment(tag="W1", zone_id="z", eq_type=C.WELDED, x=20, y=2, length=10, width=.3, height=.3, elevation=1, fluid="Methane", pressure_psig=900, temp_c=20))
    assert [q[0] for q in C.release_points(p, p.zones[0], hazard)] == ["LS-01"]
    p.leak_sources, p.pipe_runs = [], []
    S.update(p)
    assert not C.source_basis(p, p.zones[0], hazard) and len(graded(p, hazard))        # nothing else is known: round it, as before


def test_a_sub_zone_with_a_gap_is_not_hidden_by_the_average(tmp_path):
    """No marked leak, only two pumps far apart: one large and watched, one small and not."""
    p = line(leaks=())
    p.pipe_runs = []
    kw = dict(zone_id="z", eq_type="Pressure vessel/reactor", fluid="Methane", pressure_psig=900, temp_c=20, y=8, elevation=0)
    p.equipment = [Equipment(tag="BIG", x=2, length=20, width=6, height=2, **kw), Equipment(tag="SMALL", x=36, length=.5, width=.5, height=.5, **kw)]
    z = p.zones[0]
    p.detectors = [Detector(kind="flame", zone_id="z", x=0, y=y, z=5.5, pan_deg=a, tilt_deg=-20, range_m=26, hfov=100, vfov=90) for y, a in ((0, 30), (20, -30), (0, 45), (20, -45))]
    before = C.compute(p, z, "fire")
    small = [q["achieved"] for q in W.sub_zones(p, z, "fire", before) if q["names"] == ["SMALL"]][0]
    goal = .6
    assert before.cov_2oon >= goal > small
    new, _h = optimise(p, z, "fire", Detector(kind="flame", z=4, range_m=30, hfov=90, vfov=90), goal, 2, 6, 4.0)
    p.detectors += new
    assert new and min(q["achieved"] for q in W.sub_zones(p, z, "fire", C.compute(p, z, "fire"))) >= goal
    from fgsuite.web.study import Study
    p.detectors = p.detectors[:4]
    S.update(p)
    s = Study(str(tmp_path))
    p.zones[0].grade_override = {"fire": "C"}
    s.p = p
    row = s.coverage_all()["z|fire"]
    assert row["achieved"] >= row["target"] and row["low_parts"] == [["SMALL"]]
    assert s.auto_layout({})["new"]                                 # the button does something about it
