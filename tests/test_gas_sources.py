"""How many gas detectors and where: the release sources, their form, the wind, the sub-zones and the grid (ISA 4.4, B.4.2, B.5.2; EGPC 8.2.2.1, 8.2.3)."""
import math

import numpy as np
import pytest

from fgsuite.core import coverage as C
from fgsuite.core import streams as S
from fgsuite.core import wind as W
from fgsuite.core.model import Detector, Fitting, LeakSource, NullZone, PipeRun, Project, Stream, Zone
from fgsuite.core.optimizer import optimise
from fgsuite.core.ranking import rank_zone


def line(philosophy="release", leaks=((5, 10), (35, 10)), **zone):
    """A 40 m pipe with a flange near each end; the rest is welded."""
    p = Project()
    p.philosophy.gas_philosophy, p.philosophy.graded_buffer_m = philosophy, 2.0
    p.streams = [Stream(name="Gas", fluid="Methane", pressure_psig=900, temp_c=20)]
    p.zones = [Zone(id="z", name="Gas", hazards="gas", x0=0, y0=0, x1=40, y1=20, ceiling_z=4, **zone)]
    p.pipe_runs = [PipeRun(name="L", x1=0, y1=10, z1=1.5, x2=40, y2=10, z2=1.5, od=.3)]
    p.leak_sources = [LeakSource(tag=f"LS-{i:02d}", x=x, y=y, z=1.5, zone_id="z") for i, (x, y) in enumerate(leaks, 1)]
    S.update(p)
    return p


def place(p, k=2, **kw):
    z = p.zones[0]
    new, _h = optimise(p, z, "gas", Detector(kind="point_gas", z=2.0, alarm_low=25, alarm_high=60, alarm_unit="%LEL"), .8, k, 40, 3.0, **kw)
    p.detectors += new
    return new, C.compute(p, z, "gas")


def test_welded_pipe_is_graded_only_where_accumulation_is_looked_for():
    near, every = (C.build_grid(p, p.zones[0]) for p in (line(), line("accumulation")))
    x = near.pts[near.graded][:, 0]
    assert near.graded.sum() < .4 * every.graded.sum() and not ((x > 8) & (x < 32)).any()
    assert ((every.pts[every.graded][:, 0] > 15) & (every.pts[every.graded][:, 0] < 25)).any()


def test_fewer_detectors_because_less_is_graded_and_no_source_is_left_out():
    a, b = line(), line("accumulation")
    (na, ca), (nb, cb) = place(a), place(b)
    assert ca.cov_2oon >= .8 and cb.cov_2oon >= .8 and len(na) < len(nb)
    assert all(q[2] for q in C.leak_gas_reach(a))


def test_without_a_source_everything_is_graded_as_before():
    a, b = (C.build_grid(p, p.zones[0]) for p in (line(leaks=()), line("accumulation", leaks=())))
    assert (a.graded == b.graded).all()


@pytest.mark.parametrize("zone", [{"indoor": True}, {"graded_mode": "zone"}])
def test_a_room_and_a_whole_zone_stay_whole(zone):
    a, b = (C.build_grid(p, p.zones[0]) for p in (line(**zone), line("accumulation", **zone)))
    assert (a.graded == b.graded).all() and not W.pieces(line(**zone), line(**zone).zones[0], "gas", a.pts)


def test_toxic_and_fire_do_not_follow_the_gas_choice():
    p = line()
    p.philosophy.fire_basis = "all"
    p.zones[0].hazards = "all"
    assert C.source_basis(p, p.zones[0], "gas") and not C.source_basis(p, p.zones[0], "toxic") and not C.source_basis(p, p.zones[0], "fire")


def test_a_flanged_valve_is_a_source_and_a_welded_one_is_none():
    p = line(leaks=())
    p.fittings = [Fitting(name="[drw] V1 Ball valve (valve)", kind="valve", x=20, y=10, z=1.5, lx=1, ly=.5, lz=.5, asset={"params": {"ends": "flanged"}}),
                  Fitting(name="V2", kind="valve", x=30, y=10, z=1.5, lx=1, ly=.5, lz=.5, asset={"params": {"ends": "welded"}})]
    assert [(n, k) for n, k, _b in C.release_points(p, p.zones[0])] == [("V1 Ball valve", "flange")]
    p.leak_sources = [LeakSource(tag="V1", x=20, y=10, z=1.5, zone_id="z", confirmed=False)]      # refused by the engineer
    assert not C.release_points(p, p.zones[0])


# ------------------------------------------------------------------ the wind
def at(p, **wind):
    p.philosophy.wind = wind
    return W.outcomes(p, p.zones[0], "gas")


def test_the_cloud_goes_where_the_wind_blows():
    p = line(leaks=((20, 10),))
    R = W.zone_basis(p, p.zones[0]).gas_cloud_m / 2
    pts, w, who = at(p)
    got = {k: q for q, (_n, k) in zip(pts, who)}
    assert w.sum() == pytest.approx(1) and len(pts) == 17
    assert got["calm"] == pytest.approx([20, 10, 1.5]) and got["N"] == pytest.approx([20, 10 - R, 1.5]) and got["W"] == pytest.approx([20 + R, 10, 1.5])
    pts, w, who = at(p, north=90)                                     # north is to the right on this drawing
    assert {k: q for q, (_n, k) in zip(pts, who)}["N"] == pytest.approx([20 - R, 10, 1.5])


def test_the_figures_of_the_rose_are_shares_of_all_the_time():
    p = line(leaks=((20, 10),))
    _p, w, who = at(p, rose={"NW": 40}, calm=20)
    share = {k: v for v, (_n, k) in zip(w, who)}
    assert share["NW"] == pytest.approx(.4) and share["calm"] == pytest.approx(.2) and share["N"] == pytest.approx(.4 / 15)
    for bad in ({"rose": {"NW": "x"}, "calm": None}, {"rose": {k: 0 for k in W.DIRS}}, {"rose": {"N": 90, "S": 90}, "calm": 50}, {"calm": 100}):
        _p, w, _w = at(p, **bad)
        assert w.sum() == pytest.approx(1) and np.isfinite(w).all()


def test_the_form_of_the_release_counts():
    p = line(leaks=((20, 10),))
    R = W.zone_basis(p, p.zones[0]).gas_cloud_m / 2
    p.leak_sources[0].aim = 90.0                                      # a vent that blows to +Y
    pts, _w, who = at(p)
    assert pts[[k for _n, k in who].index("calm")] == pytest.approx([20, 10 + R, 1.5])
    p.leak_sources.append(LeakSource(tag="B", x=10, y=10, z=1.5, zone_id="z", rate=3.0))
    _p, w, who = at(p)
    assert sum(v for v, (n, _k) in zip(w, who) if n == "B") == pytest.approx(.75)


def test_the_example_of_isa_d3_is_the_same_sum():
    """One source, a wind rose, 1ooN: the coverage is the weight of the directions in which the detector stands in the cloud."""
    p = line(leaks=((20, 10),))
    p.philosophy.wind = {"rose": {"W": 60, "E": 10}, "calm": 0}
    p.detectors = [Detector(tag="G", kind="point_gas", zone_id="z", x=26, y=10, z=2.0, alarm_low=25, alarm_high=25, alarm_unit="%LEL")]
    r = W.coverage(p, p.zones[0], "gas")
    assert r["by_wind"] and r["one"] >= .6 and r["two"] == 0 and r["one"] == pytest.approx(.6 + .3 / 14 * sum(1 for k in ("WNW", "WSW", "NW", "SW") if near(p, k)))


def near(p, k):
    pts, _w, who = W.outcomes(p, p.zones[0], "gas")
    q = pts[[d for _n, d in who].index(k)]
    return math.dist(q, (26, 10, 2.0)) <= W.zone_basis(p, p.zones[0]).gas_cloud_m / 2


def test_the_wind_moves_the_detectors_and_not_their_number():
    off, on = line(), line()
    off.philosophy.wind, on.philosophy.wind = {"use": "off"}, {"rose": {"W": 80}}
    (na, _a), (nb, cb) = place(off), place(on)
    off.philosophy.wind = on.philosophy.wind
    assert len(nb) <= len(na) and cb.cov_2oon >= .8
    assert W.coverage(on, on.zones[0], "gas")["two"] > W.coverage(off, off.zones[0], "gas")["two"]


def test_the_wind_can_be_made_a_target():
    p = line()
    p.philosophy.wind = {"rose": {"W": 80}, "use": "target"}
    _n, cr = place(p)
    assert cr.cov_2oon >= .8 and W.coverage(p, p.zones[0], "gas")["two"] >= .8 - 1e-6


def test_where_the_wind_has_no_say():
    assert W.coverage(line("accumulation"), line("accumulation").zones[0], "gas") is None
    p = line(indoor=True)
    assert W.coverage(p, p.zones[0], "gas") is None
    p = line()
    p.zones[0].hazards = "toxic"
    assert not W.wanted(p, p.zones[0], "toxic")                       # until the engineer enters the wind
    p.philosophy.wind = {"rose": {"N": 30}}
    assert W.wanted(p, p.zones[0], "toxic")


# ------------------------------------------------------------------ sub-zones, null zones, grid
def test_every_sub_zone_reaches_the_target():
    p = line(leaks=((4, 4), (8, 4), (6, 7), (35, 15)))
    _n, cr = place(p)
    q = W.sub_zones(p, p.zones[0], "gas", cr)
    assert [len(v["names"]) for v in q] == [3, 1] and sum(v["n"] for v in q) == cr.n_points
    assert all(v["two"] >= .8 - 1e-9 for v in q)


def test_a_null_zone_takes_its_points_out_of_the_sub_zone():
    p = line()
    n = W.sub_zones(p, p.zones[0], "gas", C.compute(p, p.zones[0], "gas"))[0]["n"]
    p.null_zones = [NullZone(name="N", parent_id="z", x0=0, y0=0, z0=0, x1=5, y1=20, z1=4)]
    assert W.sub_zones(p, p.zones[0], "gas", C.compute(p, p.zones[0], "gas"))[0]["n"] < n


def test_a_grid_that_is_too_coarse_is_said():
    p = line()
    assert W.grid_check(p, p.zones[0], "gas")["ok"]
    p.grid_res_m = 3.0
    assert not W.grid_check(p, p.zones[0], "gas")["ok"]
    assert "too coarse" in [f["value_en"] for f in W.factors(p, p.zones[0], "gas") if f["en"] == "Grid"][0]


def test_the_list_of_factors_is_complete_and_bilingual():
    p = line()
    f = W.factors(p, p.zones[0], "gas")
    assert {"Release sources", "Graded volume", "Form of the release", "Cloud to detect", "Gas density and height", "Wind", "Voting", "Target", "Null zones", "Grid"} <= {q["en"] for q in f}
    assert all(q["ar"] and q["value_ar"] and q["ref"] for q in f)


def test_report_and_isa_check_say_it(tmp_path):
    from docx import Document

    from fgsuite.core.isa_check import check
    from fgsuite.core.report import build_report
    p = line()
    place(p)
    f = str(tmp_path / "r.docx")
    build_report(p, f)
    d = Document(f)
    txt = "\n".join([q.text for q in d.paragraphs] + [c.text for t in d.tables for r in t.rows for c in r.cells])
    assert "not a dispersion calculation" in txt and "Sub-zones" in txt and "LS-01" in txt and "Release sources in the wind" in txt
    assert "[drw]" not in txt
    row = {q["key"]: q for q in check(p, {})}["wind"]
    assert row["state"] == "part"
    p.philosophy.wind = {"rose": {"NW": 40}}
    assert {q["key"]: q for q in check(p, {})}["wind"]["state"] == "ok"
    p.philosophy.wind["use"], p.detectors[1:] = "target", []
    assert {q["key"]: q for q in check(p, {})}["wind"]["state"] == "open"


def test_old_files_open_and_the_wind_is_kept(tmp_path):
    p = line()
    p.philosophy.wind = {"rose": {"NW": 40}, "calm": 5}
    p.leak_sources[0].aim = 45.0
    f = str(tmp_path / "a.fgs")
    p.save(f)
    q = Project.load(f)
    assert q.philosophy.wind == p.philosophy.wind and q.leak_sources[0].aim == 45.0 and q.leak_sources[1].aim is None
    assert C.signature(p) == C.signature(q)
    d = p.to_dict()
    d["philosophy"].pop("wind")
    [s.pop("aim") for s in d["leak_sources"]]
    assert Project.from_dict(d).philosophy.wind == {}


def test_the_page_gets_the_same_figures(tmp_path):
    from fgsuite.web.study import Study
    st = Study(str(tmp_path))
    st.p = p = line()
    place(p)
    r = st.coverage("z", "gas")
    assert r["wind"]["two"] == pytest.approx(W.coverage(p, p.zones[0], "gas")["two"]) and len(r["parts"]) == 2 and r["why"]
    assert st.coverage("z", "gas", detectors=[])["wind"]["one"] == 0


def test_rank_is_untouched_by_the_choice():
    a, b = line(), line("accumulation")
    assert rank_zone(a, a.zones[0])["gas"].grade == rank_zone(b, b.zones[0])["gas"].grade
