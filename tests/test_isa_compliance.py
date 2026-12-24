"""One test for every requirement of ISA-TR84.00.07-2018 the program answers for. The clause is named in each test; the numbers are of made-up plants."""
import dataclasses

import numpy as np
import pytest

from fgsuite.core import coverage as C
from fgsuite.core import isa_check as IC
from fgsuite.core.design_basis import range_cap, zone_basis
from fgsuite.core.effectiveness import ARCH, case_coverage, evaluate, study_arch
from fgsuite.core.integrity import store
from fgsuite.core.live import Live
from fgsuite.core.model import (Detect3DResult, Detector, EffectivenessCase, Equipment, LeakSource, Project, Scenario, UserDecision, Zone)
from fgsuite.core.ranking import determine_phase, rank_equipment, rank_zone
from fgsuite.core.report import build_report, verdict
from fgsuite.core.report_content import requirement_rows, set_points
from fgsuite.core.workflow import governing, guide


def eq(**k):
    return Equipment(**{**dict(tag="P-1", fluid="Propane", eq_type="Pump", x=8, y=8, length=2, width=2, height=2, temp_c=-45, nbp_c=-42.1, flash_point_c=-104, pressure_psig=200), **k})


def plant(grade=None, hazards="gas", **ph):
    z = Zone(name="Z1", x0=0, y0=0, x1=20, y1=20, floor_z=0, ceiling_z=6, hazards=hazards, graded_mode="zone")
    if grade:
        z.grade_override = {hazards: grade}
    p = Project()
    p.zones, p.equipment = [z], [eq(zone_id=z.id)]
    for k, v in ph.items():
        setattr(p.philosophy, k, v)
    return p, z


def case(**k):
    return EffectivenessCase(**{**dict(unmitigated_freq=1e-3, tolerable_freq=2e-4, mitigation_eff=.95, mitigation_cat="1"), **k})


def item(p, key, cov=None):
    return next(r for r in IC.check(p, cov) if r["key"] == key)


def words(doc):
    from docx import Document
    d = Document(doc)
    return "\n".join([x.text for x in d.paragraphs] + [c.text for t in d.tables for r in t.rows for c in r.cells])


# ------------------------------------------------------------------------------------------------ Annex A: ranking
@pytest.mark.parametrize("t,nbp,fp,amb,want", [(-165, -161.5, -188, 25, "gas"), (-45, -42.1, -104, 25, "gas"), (-110, -103.7, -136, 25, "gas"), (-254, -252.9, None, 25, "gas"),
                                                (20, 69, -22, 25, "volatile_liquid"), (-5, -.5, -60, -10, "volatile_liquid"), (-5, -.5, -60, 25, "gas"), (-21, 60, -20, 25, "stable_liquid"), (61, 60, -20, 25, "gas")])
def test_a1_phase_looks_at_the_ambient_temperature(t, nbp, fp, amb, want):
    assert determine_phase(eq(temp_c=t, nbp_c=nbp, flash_point_c=fp), amb)[0] == want


def test_a1_a_refrigerated_liquid_gets_the_grade_of_a_gas_and_the_study_says_so():
    p, z = plant(hazards="all")
    cold = rank_equipment(p.equipment[0], z, True, p)
    p.info.ambient_c = -50
    assert cold["gas"].rank > rank_equipment(p.equipment[0], z, True, p)["gas"].rank
    p.info.ambient_c = 25
    assert item(p, "cold")["state"] == "ok" and "P-1" in item(p, "cold")["note"]


def test_a2_the_slower_way_out_counts():
    p, z = plant()
    z.occupancy = "rare"
    a = rank_equipment(p.equipment[0], z, True, p)["gas"].rank
    z.escape = "high"
    assert rank_equipment(p.equipment[0], z, True, p)["gas"].rank == a + 2
    z.occupancy, z.escape = "high", "rare"
    assert rank_equipment(p.equipment[0], z, True, p)["gas"].rank == a + 2, "an easy way out does not make a crowd small"


def test_a8_grade_a_star_asks_for_more_than_90_percent_and_a_risk_study(tmp_path):
    assert verdict(.9, .9, None, True) == "FAIL" and verdict(.9, .9, .8, True) == "MARGINAL" and verdict(.901, .9, None, True) == "PASS" and verdict(.9, .9, None) == "PASS"
    p, z = plant("A*")
    p.decisions = [UserDecision(zone=z.name, topic="Grade override gas", choice="A*", why="x")]
    assert rank_zone(p, z)["gas"].target_text == "> 90.0 %" and item(p, "astar")["state"] == "open"
    assert any(i["at"] == "@just:isa" and i["lv"] == "warn" for s in guide(p, None)["steps"] for i in s["items"])
    p.isa["astar"] = "QRA-001"
    assert item(p, "astar")["state"] == "ok"
    t = words(build_report(p, str(tmp_path / "r.docx"), include_builtin_maps=False))
    assert "QRA-001" in t and "> 90" in t


def test_a_by_hand_needs_its_reason():
    p, z = plant("B")
    assert item(p, "ranking")["state"] == "open"
    p.decisions = [UserDecision(zone=z.name, topic="Grade override gas", choice="B", why="company standard")]
    assert item(p, "ranking")["state"] == "ok"


# ------------------------------------------------------------------------------------------------ 4.6.8, Annex B: coverage
def _beam(p, z, **k):
    d = Detector(tag="OP-1", kind="opgd", zone_id=z.id, x=1, y=10, z=3, x2=19, y2=10, z2=3, **k)
    p.detectors = [d]
    return C.compute(p, z, "gas").cov_1oon


def test_4_6_8_coverage_uses_the_set_point_of_the_detector_itself():
    p, z = plant()
    v = [_beam(p, z, alarm_high=s, alarm_unit="LEL.m") for s in (1, 3, 6, 12)]
    assert v[0] > v[1] > v[2] > v[3] == 0 and _beam(p, z) == pytest.approx(_beam(p, z, alarm_high=p.philosophy.opgd_action_lelm))
    p.philosophy.coverage_basis = "alarm"
    assert _beam(p, z, alarm_low=6, alarm_high=6) < _beam(p, z)


def test_4_6_8_set_point_units_are_read_and_a_strange_one_is_reported():
    p, z = plant()
    d = Detector(tag="GD-1", kind="point_gas", zone_id=z.id, x=10, y=10, z=3, alarm_high=.4, alarm_low=.2, alarm_unit="LEL")
    p.detectors = [d]
    assert C.set_point(p, d) == (40, "own") and set_points(p, d) == "20 / 40 % LEL"
    d.alarm_unit = "mA"
    assert C.set_point(p, d) == (p.philosophy.point_action_pct, "unit") and item(p, "setpoints")["state"] == "open"


def test_b3_1_a_point_detector_is_blind_in_a_cloud_leaner_than_its_set_point():
    p, z = plant()
    p.detectors = [Detector(tag="GD-1", kind="point_gas", zone_id=z.id, x=10, y=10, z=3)]
    full = C.compute(p, z, "gas").cov_1oon
    p.d3d_settings["cloud_conc_lel"] = .2
    assert full > 0 and C.compute(p, z, "gas").cov_1oon == 0 and item(p, "setpoints")["state"] == "open"
    p.philosophy.point_action_pct = 20
    assert C.compute(p, z, "gas").cov_1oon == pytest.approx(full)


def test_the_live_picture_follows_the_set_points_too():
    p, z = plant()
    lv, d = Live(), dict(id="d", tag="OP-1", kind="opgd", zone_id=z.id, x=1, y=10, z=3, x2=19, y2=10, z2=3)
    a = lv.run(p, z.id, "gas", [d])["cov1"]
    assert lv.run(p, z.id, "gas", [{**d, "alarm_high": 6}])["cov1"] < a


def test_b2_2_optical_loss_shortens_the_range_and_never_lengthens_it():
    p, z = plant("C", "fire")
    full = zone_basis(p, z).fire_range_factor
    z.optical = .7
    assert zone_basis(p, z).fire_range_factor == pytest.approx(.7 * full)
    z.optical = 5
    assert zone_basis(p, z).fire_range_factor <= range_cap(p) == 1


def test_b2_1_flame_range_is_never_longer_than_tested():
    p, z = plant("C", "fire")
    z.fire_rho_kw = 1000
    assert zone_basis(p, z).fire_range_factor == 1


def test_b2_2_fuel_and_site_conditions_are_asked_for():
    p, z = plant("B", "fire")
    p.detectors = [Detector(tag="FD-1", kind="flame", zone_id=z.id, x=0, y=0, z=5)]
    assert item(p, "fuel")["state"] == "open" and item(p, "optical")["state"] == "open"
    p.isa.update(fuel="manual, table 3", optical="clean inland site")
    assert item(p, "fuel")["state"] == "ok" and item(p, "optical")["state"] == "ok"


def test_4_4_release_philosophy_is_checked_source_by_source():
    p, z = plant(gas_philosophy="release")
    p.leak_sources = [LeakSource(tag="L1", x=5, y=5, z=1, confirmed=True), LeakSource(tag="L2", x=18, y=18, z=1, confirmed=True)]
    p.detectors = [Detector(tag="GD-1", kind="point_gas", zone_id=z.id, x=5, y=6, z=1)]
    r = item(p, "release")
    assert r["state"] == "open" and "L2" in r["note"] and "L1" not in r["note"]
    p.detectors.append(Detector(tag="GD-2", kind="point_gas", zone_id=z.id, x=18, y=17, z=1))
    assert item(p, "release")["state"] == "ok"


def test_4_4_perimeter_philosophy_is_checked_along_the_edge():
    p, z = plant("A", "toxic", toxic_philosophy="perimeter")
    p.equipment[0].h2s_ppm = 5000
    p.detectors = [Detector(tag="TD-1", kind="toxic", zone_id=z.id, x=10, y=10, z=1.5)]
    assert C.perimeter_cover(p, z, "toxic") == 0 and item(p, "perimeter")["state"] == "open"
    p.detectors = [Detector(tag=f"TD-{i}", kind="toxic", zone_id=z.id, x=x, y=y, z=1.5) for i, (x, y) in enumerate([(x, y) for x in range(0, 21, 4) for y in (0, 20)] + [(x, y) for y in range(0, 21, 4) for x in (0, 20)])]
    assert C.perimeter_cover(p, z, "toxic") == 1 and item(p, "perimeter")["state"] == "ok"


def test_b4_scenario_method_decides_the_verdict_and_goes_out_of_date():
    p, z = plant("A", gas_method="scenario", action_mode="alarm_only")
    p.detectors = [Detector(tag="GD-1", kind="point_gas", zone_id=z.id, x=10, y=10, z=3)]
    assert item(p, "scenario")["state"] == "open"
    old = dataclasses.replace(p, scenarios=[])
    assert governing(p, None)[f"{z.id}|gas"]["verdict"] == "-", "the coverage of the volume does not stand in for scenarios that are missing"
    p.scenarios = [Scenario(zone_id=z.id, name="a", frequency=1e-3, weight=1, detected_1oon=True), Scenario(zone_id=z.id, name="b", frequency=3e-3, weight=1)]
    IC.stamp_scenarios(old, p)
    g = governing(p, None)[f"{z.id}|gas"]
    assert g["achieved"] == pytest.approx(.25) and g["verdict"] == "FAIL" and g["source"] == "Scenarios"
    p.detectors[0].x = 15
    assert IC.scenarios_stale(p, z) and IC.scenario_result(p, z, "gas") is None and "not confirmed" in item(p, "scenario")["note"]
    assert governing(p, None)[f"{z.id}|gas"]["achieved"] is None
    IC.confirm_scenarios(p, z.id)
    assert IC.scenario_result(p, z, "gas")[0] == pytest.approx(.25)


def test_b4_the_page_cannot_lose_the_layout_an_answer_belongs_to(tmp_path):
    """The page sends the study without the stamps the server made."""
    p, z = plant("A", gas_method="scenario", action_mode="alarm_only")
    p.detectors = [Detector(tag="GD-1", kind="point_gas", zone_id=z.id, x=10, y=10, z=3)]
    p.scenarios = [Scenario(zone_id=z.id, name="a")]
    page = p.to_dict()
    one = Project.from_dict(page)
    IC.stamp_scenarios(p, one)
    page["scenarios"][0]["detected_1oon"] = True
    two = Project.from_dict(page)
    IC.stamp_scenarios(one, two)
    assert IC.scenario_state(two, two.zones[0], "gas") == "ok"
    page["detectors"] = []
    three = Project.from_dict(page)
    IC.stamp_scenarios(two, three)
    assert IC.scenario_state(three, three.zones[0], "gas") == "old"
    assert IC.scenario_state(Project.from_dict(page), Project.from_dict(page).zones[0], "gas") == "old", "a file without stamps is not confirmed"


def test_b4_gas_and_toxic_scenarios_of_one_zone_are_kept_apart():
    p, z = plant(hazards="all", gas_method="scenario", action_mode="alarm_only")
    p.equipment[0].h2s_ppm = 5000
    p.detectors = [Detector(tag="GD-1", kind="point_gas", zone_id=z.id, x=10, y=10, z=3)]
    p.scenarios = [Scenario(zone_id=z.id, detected_1oon=True), Scenario(zone_id=z.id, hazard="toxic")]
    IC.confirm_scenarios(p, z.id)
    assert IC.scenario_result(p, z, "gas")[0] == 1 and IC.scenario_result(p, z, "toxic")[0] == 0


def test_words_never_hide_a_calculated_failure():
    p, z = plant("A", "toxic", toxic_philosophy="perimeter")
    p.equipment[0].h2s_ppm = 5000
    p.isa = {"perimeter": "north side only", "response": "see data sheet"}
    p.detectors = [Detector(tag="TD-1", kind="toxic", zone_id=z.id, x=10, y=10, z=1.5)]
    assert item(p, "perimeter")["state"] == "open"
    p.detectors[0].y = 20
    assert item(p, "perimeter")["state"] == "part", "one side is enough when the engineer says which"
    p.effectiveness = [case(zone_id=z.id, hazard="toxic", t_detect=500, t_logic=0, t_final=0, t_action=0, t_allowed=60)]
    assert item(p, "response")["state"] == "open" and "500 s of 60 s" in item(p, "response")["note"]


def test_a1_a_cold_liquid_that_is_set_to_liquid_by_hand_is_found():
    p, _z = plant()
    p.equipment[0].phase = "volatile_liquid"
    assert item(p, "cold")["state"] == "open" and "by hand" in item(p, "cold")["note"]


def test_4_4_a_leak_outside_every_zone_is_not_forgotten():
    p, z = plant(gas_philosophy="release")
    p.leak_sources = [LeakSource(tag="L1", x=5, y=5, z=1, confirmed=True), LeakSource(tag="L9", x=90, y=5, z=1, confirmed=True)]
    assert "L9" in item(p, "release")["note"] and item(p, "release")["state"] == "open"


def test_a8_the_automatic_layout_goes_beyond_90_percent_for_a_star(tmp_path):
    from fgsuite.web.study import Study
    p, z = plant("A*", action_mode="alarm_only", apply_egpc_relaxation=False)
    z.x1, z.y1, z.ceiling_z = 5, 5, 4
    s = Study(str(tmp_path))
    s.p = p
    r = s.auto_layout({"fresh": True, "types": "point"})["rows"][0]
    assert r["after"] > .9 and r["after"] >= r["target"] > .9


def test_what_changes_the_coverage_puts_a_result_out_of_date():
    from fgsuite.core.integrity import fingerprint
    p, z = plant("A")
    p.detectors = [Detector(tag="GD-1", kind="point_gas", zone_id=z.id, x=10, y=10, z=3, alarm_high=.9, alarm_unit="%LEL")]
    a = fingerprint(p, z, "gas")
    p.detectors[0].alarm_unit = "LEL"
    p.d3d_settings["cloud_conc_lel"] = .8
    b = fingerprint(p, z, "gas")
    p.d3d_settings["cloud_conc_lel"] = 1
    c = fingerprint(p, z, "gas")
    p.philosophy.point_action_pct, p.detectors[0].alarm_high = 120, None
    assert len({a, b, c, fingerprint(p, z, "gas")}) >= 3 and a != b


def test_the_company_report_tells_accepted_from_achieved():
    from fgsuite.core.report_content import blocks
    p, z = plant("A*", action_mode="alarm_only")
    p.detectors = [Detector(tag="GD-1", kind="point_gas", zone_id=z.id, x=10, y=10, z=3)]
    store(p, [Detect3DResult(zone_id=z.id, hazard="gas", cov_0=.18, cov_1=.82, cov_2plus=0)])
    t = " ".join(str(b[1]) for b in blocks(p))
    assert "achieves the coverage targets" not in t and "Accepted with the minimum of EGPC" in t
    p.d3d_results = []
    p.philosophy.gas_method = "scenario"
    assert "not known yet for: Z1" in " ".join(str(b[1]) for b in blocks(p))


# ------------------------------------------------------------------------------------------------ 4.6.6 - 4.6.11, Annex C and D: effectiveness
def test_4_6_6_no_verdict_without_a_known_coverage(tmp_path):
    r = evaluate(case(), None)
    assert r.meets is None and r.result == "OPEN" and "not known" in r.todo[0][0]
    p, z = plant("A")
    p.detectors = [Detector(tag="GD-1", kind="point_gas", zone_id=z.id, x=10, y=10, z=3)]
    store(p, [Detect3DResult(zone_id=z.id, hazard="gas", cov_0=.6)])
    p.effectiveness = [case(zone_id=z.id, hazard="gas")]
    assert case_coverage(p, p.effectiveness[0]) is None
    t = words(build_report(p, str(tmp_path / "r.docx"), include_builtin_maps=False))
    assert "OPEN - no verdict" in t and "Event tree branch" not in t
    assert any("no share for 2 or more" in i["en"] for s in guide(p, None)["steps"] for i in s["items"])


def test_4_6_6_a_typed_coverage_needs_its_source_and_is_shown_as_typed(tmp_path):
    c = case(use_mapping_coverage=False, coverage=.95)
    assert evaluate(c).result == "OPEN" and evaluate(dataclasses.replace(c, coverage_ref="CFD-7")).result == "PASS"
    p, z = plant("A")
    p.effectiveness = [dataclasses.replace(c, zone_id=z.id, hazard="gas", coverage_ref="CFD-7")]
    t = words(build_report(p, str(tmp_path / "r.docx"), include_builtin_maps=False))
    assert "typed, source: CFD-7; the mapping gives" in t


def test_table_4_nothing_is_called_confirmed_before_it_is():
    a, b = evaluate(case(), .95), evaluate(case(availability_ref="prior use", mitigation_ref="drill"), .95)
    assert any("still to be confirmed" in n for n in a.notes) and any("confirmed by prior use; drill" in n for n in b.notes)


def test_annex_a_above_rrf_10_the_coverage_follows_from_the_effectiveness():
    r = evaluate(case(tolerable_freq=2e-5), .9)
    assert r.required_rrf == pytest.approx(50) and r.needed_cov == pytest.approx(.98 / r.availability / .95) and any("factor up to 10" in n for n in r.notes)
    r = evaluate(case(tolerable_freq=8e-5, mitigation_cat="2", mitigation_eff=1), .95)
    assert r.result == "OPEN" and r.meets, "Table 4: above 10 the other two factors are calculated as well"


@pytest.mark.parametrize("cat,eff,want", [("1", 1.0, "OPEN"), ("3", 1.0, "OPEN"), ("2", 1.0, "PASS"), ("1", .95, "PASS")])
def test_annex_c_a_sure_action_can_only_be_claimed_for_suppression(cat, eff, want):
    assert evaluate(case(mitigation_cat=cat, mitigation_eff=eff), .95).result == want


def test_d2_frequency_is_built_from_its_parts():
    c = case(f_leak=5e-3, f_sources=9, f_ignition=.3, f_presence=.08, tolerable_freq=1e-4)
    assert c.frequency() == pytest.approx(1.08e-3) and evaluate(c, .9).required_rrf == pytest.approx(10.8)


def test_4_6_11_a_function_that_comes_too_late_fails():
    part = evaluate(case(t_detect=5, t_allowed=60), .95)
    assert any("not all parts" in x[0] for x in part.todo) and evaluate(case(t_detect=70, t_allowed=60), .95).result == "FAIL"
    c = case(t_detect=10, t_logic=2, t_final=30, t_action=60, t_allowed=60)
    assert evaluate(c, .95).result == "FAIL" and evaluate(dataclasses.replace(c, t_allowed=120), .95).result == "PASS"


def test_4_6_9_utilities_count_when_the_function_is_energised_to_trip():
    a, b = evaluate(case(), .95), evaluate(case(trip_mode="energise", support_pfd=.05), .95)
    assert evaluate(case(trip_mode="energise"), .95).result == "OPEN"
    assert b.pfd_total == pytest.approx(a.pfd_total + .05) and any("utilities" in t[0] for t in evaluate(case(trip_mode="energise"), .95).todo)


def test_4_6_10_pfd_of_the_architectures():
    x = 2e-6 * 8760
    assert [ARCH[k](2e-6, 8760) for k in ("1oo1", "1oo2", "1oo3", "2oo2", "2oo3")] == pytest.approx([x / 2, x * x / 3, x ** 3 / 4, x, x * x])
    p, _z = plant()
    p.d3d_settings["sensor_arch"] = "1oo3"
    assert study_arch(p) == "1oo3"


def test_fig_3_event_tree_adds_up():
    r = evaluate(case(use_mapping_coverage=False, coverage=.85, mitigation_eff=.9), None)
    assert sum(b[1] for b in r.branches) == pytest.approx(1) and r.effectiveness == pytest.approx(.85 * r.availability * .9)


def test_4_6_7_performance_requirements_are_one_row_per_function():
    p, z = plant("A")
    p.effectiveness = [case(zone_id=z.id, hazard="gas", shared_with="none", t_detect=5, t_allowed=60)]
    r = requirement_rows(p)[0]
    assert r[0].startswith("Z1") and "2.0e-06 /h, 12 months" in r[3] and r[5] == "5 so far / 60" and r[6] == "de-energise to trip" and r[7] == "none"


# ------------------------------------------------------------------------------------------------ clause 5: life cycle
def test_5_the_check_after_installation_and_the_review_are_in_the_report(tmp_path):
    p, z = plant("B")
    p.info.phase = "existing"
    p.detectors = [Detector(tag="GD-1", kind="point_gas", zone_id=z.id, x=10, y=10, z=3)]
    assert item(p, "asbuilt")["state"] == "open" and item(p, "review")["state"] == "open"
    p.isa["review"] = "every 5 years"
    t = words(build_report(p, str(tmp_path / "r.docx"), include_builtin_maps=False))
    assert "ISA §5.3" in t and "every 5 years" in t and "ISA-TR84.00.07 Compliance Check" in t.replace("COMPLIANCE CHECK", "Compliance Check")


def test_a_new_layout_puts_an_old_result_out_of_date():
    p, z = plant("A", action_mode="alarm_only")
    p.detectors = [Detector(tag="GD-1", kind="point_gas", zone_id=z.id, x=10, y=10, z=3)]
    store(p, [Detect3DResult(zone_id=z.id, hazard="gas", cov_0=.05, cov_1=.95)])
    assert governing(p, None)[f"{z.id}|gas"]["verdict"] == "PASS"
    p.detectors[0].x += 1
    assert not governing(p, None)


# ------------------------------------------------------------------------------------------------ the check itself
def test_every_item_has_both_languages_and_survives_an_empty_study():
    rows = IC.check(Project())
    assert len({r["key"] for r in rows}) == len(rows) == len(IC.ITEMS) and all(r["en"] and r["ar"] and r["clause"] and r["state"] in IC.STATE for r in rows)


def test_answers_are_saved_with_the_study(tmp_path):
    p, z = plant("A*")
    p.isa, z.escape, z.optical, p.info.ambient_c = {"astar": "Q1"}, "high", .8, 40
    p.save(str(tmp_path / "a.fgs"))
    q = Project.load(str(tmp_path / "a.fgs"))
    assert q.isa == {"astar": "Q1"} and (q.zones[0].escape, q.zones[0].optical, q.info.ambient_c) == ("high", .8, 40)


def test_the_check_is_quick_enough_for_every_change():
    import time
    from fgsuite.core.examples import well_bay_demo
    p = well_bay_demo()
    t = time.time()
    IC.check(p)
    assert time.time() - t < 1.0


def test_coverage_is_one_number_for_the_two_kinds_of_voting():
    p, z = plant("A")
    p.detectors = [Detector(tag=f"GD-{i}", kind="point_gas", zone_id=z.id, x=x, y=10, z=3) for i, x in enumerate((8, 12))]
    r = C.compute(p, z, "gas")
    assert r.f0 + r.f1 + r.f2 == pytest.approx(1) and r.cov_2oon <= r.cov_1oon and np.isfinite(r.cov_1oon)


def _answered(n, **ph):
    p, z = plant("A", gas_method="scenario", **ph)
    p.detectors = [Detector(tag=f"GD-{i}", kind="point_gas", zone_id=z.id, x=5 + 5 * i, y=10, z=3) for i in range(n)]
    p.scenarios = [Scenario(zone_id=z.id, detected_1oon=True, detected_2oon=True)]
    IC.confirm_scenarios(p, z.id)
    return p, z


def test_b4_answers_do_not_make_detectors_that_are_not_there():
    assert [IC.scenario_result(*_answered(n), "gas") for n in (0, 1, 2)] == [(0, 0), (1, 0), (1, 1)]


@pytest.mark.parametrize("change", [
    lambda p: setattr(p.philosophy, "point_action_pct", 80), lambda p: setattr(p.detectors[0], "alarm_high", 90), lambda p: setattr(p.philosophy, "coverage_basis", "alarm"),
    lambda p: setattr(p.equipment[0], "pressure_psig", 99), lambda p: setattr(p.detectors[0], "x", 1)])
def test_b4_an_answer_ends_with_what_it_rests_on(change):
    p, z = _answered(2, coverage_basis="action")
    assert IC.scenario_state(p, z, "gas") == "ok"
    change(p)
    assert IC.scenario_state(p, z, "gas") == "old"


def test_b4_undo_does_not_make_an_old_answer_new():
    import copy
    p, z = _answered(2)
    seen, moved = {}, copy.deepcopy(p)
    moved.detectors[0].x = 1
    IC.stamp_scenarios(p, moved, seen)
    no = copy.deepcopy(moved)
    no.scenarios[0].detected_2oon = False
    IC.stamp_scenarios(moved, no, seen)
    assert IC.scenario_state(no, z, "gas") == "ok", "a new answer belongs to the layout of now"
    back = copy.deepcopy(moved)
    back.scenarios[0].sig = ""
    IC.stamp_scenarios(no, back, seen, undone=True)
    assert IC.scenario_state(back, z, "gas") == "old"
    gone = copy.deepcopy(moved)
    gone.scenarios = []
    IC.stamp_scenarios(moved, gone, seen)
    IC.stamp_scenarios(gone, back, seen, undone=True)
    assert IC.scenario_state(back, z, "gas") == "old"


def test_two_zones_with_one_name_are_both_in_the_isa_table():
    from fgsuite.core.report_content import isa_rows, summary_rows
    p, z = plant("C")
    p.zones.append(type(z)(**{**vars(z), "id": "other"}))
    assert not any("not calculated" in r[3] for r in isa_rows(p, summary_rows(p)))


def test_the_report_names_the_source_of_its_figures(tmp_path):
    import docx
    from fgsuite.core.report import build_report
    p, z = _answered(2)
    said = lambda: "\n".join(q.text for q in docx.Document(build_report(p, str(tmp_path / "r.docx"), False)).paragraphs)  # noqa: E731
    t = said()
    assert "scenarios that were modelled" in t and "preliminary calculation" not in t.split("Recommendations")[0]
    p.detectors[0].x = 1
    t = said()
    assert "no valid coverage figure yet for: Z1" in t and "not sufficient yet" not in t


def test_the_decision_table_shows_the_method_that_is_used():
    from fgsuite.core.design_basis import recommend_method, used_method
    p, _z = plant(gas_method="scenario")
    d = used_method(p)
    assert recommend_method(p).choice == "volumetric", "the advice itself does not change"
    assert d.choice == "scenario" and "Chosen by the engineer" in d.why_en
