"""Native Detect3D export import - public tests on synthetic workbooks (generic, no project data)."""
import pytest

from fgsuite.core import d3d_native as N
from fgsuite.core.detect3d import Transform, detector_rows
from fgsuite.core.model import Detector, Equipment, Project, Zone

from . import d3d_synth as S


def _project():
    p = Project()
    fz = Zone(name="North Fire Zone", x0=0, y0=0, x1=20, y1=20, ceiling_z=3)
    gz = Zone(name="North Gas Zone", x0=0, y0=0, x1=20, y1=20, ceiling_z=1.5)
    p.zones = [fz, gz]
    p.equipment = [Equipment(tag="E1", zone_id=fz.id, eq_type="Pig launcher/receiver", pressure_psig=400,
                             temp_c=30, flash_point_c=-100, nbp_c=-42, x=5, y=5),
                   Equipment(tag="E2", zone_id=gz.id, eq_type="Pig launcher/receiver", pressure_psig=400,
                             temp_c=30, flash_point_c=-100, nbp_c=-42, x=5, y=5)]
    return p


@pytest.mark.parametrize("txt,exp", [("Version 2.54 (64-bit)", (2, 54)), ("2.6", (2, 60)), ("v2.61", (2, 61)),
                                     ("Version 3.0", (3, 0)), ("", None)])
def test_parse_version(txt, exp):
    assert N.parse_version(txt) == exp


def test_azimuth_convention_switches_at_2_60():
    assert N.azimuth_convention("2.54") == "ccw_east"
    assert N.azimuth_convention("2.59") == "ccw_east"
    assert N.azimuth_convention("2.60") == "cw_north"
    assert N.azimuth_convention((2, 61)) == "cw_north"
    # same physical direction (north-east) in both conventions
    assert N.d3d_azimuth_to_pan(45, "2.54") == pytest.approx(45)
    assert N.d3d_azimuth_to_pan(45, "2.61") == pytest.approx(45)
    # looking north: 90 (CCW from East) vs 0 (CW from North)
    assert N.d3d_azimuth_to_pan(90, "2.54") == pytest.approx(90)
    assert N.d3d_azimuth_to_pan(0, "2.61") == pytest.approx(90)
    for pan in (0, 37.5, 200, 359):
        for v in ("2.54", "2.61"):
            assert N.d3d_azimuth_to_pan(N.pan_to_d3d_azimuth(pan, v), v) == pytest.approx(pan % 360)


def test_classify_and_cover(tmp_path):
    f = S.flame_layout(tmp_path / "f.xlsx", [("FD-A", 1, 2, 3, 10, 20)], version="Version 2.61 (64-bit)")
    wb = N.read_workbook(str(f))
    assert wb.kind == "flame_layout" and wb.version == (2, 61) and wb.project == "Synthetic Test Project"
    assert N.read_workbook(str(S.gas_layout(tmp_path / "g.xlsx", opgd=[("OP", 0, 0, 1, 9, 0, 1)]))).kind == "gas_layout"
    assert N.read_workbook(str(S.coverage(tmp_path / "c.xlsx", "gas", {"Z": {"": (0, 1, 0, 0)}}))).kind == "gas_coverage"
    assert N.read_workbook(str(S.targets(tmp_path / "t.xlsx", ["D"], ["T"], [[1]]))).kind == "targets"


@pytest.mark.parametrize("version,az,exp_pan", [("Version 2.54 (64-bit)", 30, 30), ("Version 2.61 (64-bit)", 30, 60)])
def test_flame_layout_version_aware(tmp_path, version, az, exp_pan):
    f = S.flame_layout(tmp_path / "f.xlsx", [("FD-A", 1.5, 2.5, 4.0, az, 20)], version=version)
    d = N.parse_layout(N.read_workbook(str(f)))[0]
    assert d.kind == "flame" and (d.x, d.y, d.z) == (1.5, 2.5, 4.0)
    assert d.pan_deg == pytest.approx(exp_pan)
    assert d.tilt_deg == pytest.approx(-20)  # declination 20 down -> tilt -20


def test_layout_units_mm(tmp_path):
    f = S.flame_layout(tmp_path / "f.xlsx", [("FD-A", 1500, 2500, 4000, 0, 0)], unit="millimeters")
    d = N.parse_layout(N.read_workbook(str(f)))[0]
    assert (d.x, d.y, d.z) == pytest.approx((1.5, 2.5, 4.0))


def test_gas_layout_opgd_and_points(tmp_path):
    f = S.gas_layout(tmp_path / "g.xlsx", opgd=[("OP-X", 1, 2, 0.5, 11, 2, 0.5)],
                     points=[("GD-P", "Combustible", 3, 4, 0.3), ("TD-P", "Toxic H2S", 5, 6, 1.0)])
    ds = {d.tag: d for d in N.parse_layout(N.read_workbook(str(f)))}
    op = ds["OP-X"]
    assert op.kind == "opgd" and (op.x2, op.y2, op.z2) == (11, 2, 0.5)
    assert op.alarm_low == 1 and op.alarm_high == 3 and op.alarm_unit == "LEL.m"
    assert ds["GD-P"].kind == "point_gas" and ds["TD-P"].kind == "toxic"


def test_coverage_grade_row_and_matching(tmp_path):
    p = _project()
    S.coverage(tmp_path / "cf.xlsx", "fire", {"North Fire Zone": {"": (0.3, 0.7, 0.1, 0), "A": (1, 0, 0, 0),
                                                                  "B": (1, 0, 0, 0), "C": (0.3, 0.7, 0.1, 0)}})
    S.coverage(tmp_path / "cg.xlsx", "gas", {"North Gas Zone": {"": (0.02, 0.98, 0.3, 0.05)}})
    s = N.scan([str(tmp_path / "cf.xlsx"), str(tmp_path / "cg.xlsx")], p)
    assert s.version == (2, 54)
    by = {(r.hazard, r.zone): (r, zid) for r, zid, _ in s.coverage}
    r, zid = by[("fire", "North Fire Zone")]
    assert zid == p.zones[0].id
    assert by[("gas", "North Gas Zone")][1] == p.zones[1].id
    N.apply(p, s)
    res = {x.hazard: x for x in p.d3d_results}
    f = res["fire"]
    assert f.one_oo_n() == pytest.approx(0.7) and f.cov_2plus == pytest.approx(0.1)
    assert f.cov_1 == pytest.approx(0.6) and f.cov_0 == pytest.approx(0.3)
    g = res["gas"]
    assert g.one_oo_n() == pytest.approx(0.98) and g.cov_3plus == pytest.approx(0.05)
    assert p.d3d_settings["d3d_version"] == "2.54"


def test_unmatched_zone_warns_and_choice_applies(tmp_path):
    p = _project()
    S.coverage(tmp_path / "c.xlsx", "gas", {"Unrelated Name": {"": (0.1, 0.9, 0.2, 0)}})
    p.zones.append(Zone(name="Third"))
    s = N.scan([str(tmp_path / "c.xlsx")], p)
    assert any("does not match" in w for w in s.warnings)
    N.apply(p, s, zone_choice={("gas", "Unrelated Name"): p.zones[1].id})
    assert p.d3d_results[-1].zone_id == p.zones[1].id
    # the choice is remembered for the next import
    s2 = N.scan([str(tmp_path / "c.xlsx")], p)
    assert s2.coverage[0][1] == p.zones[1].id


def test_targets_matrix(tmp_path):
    p = _project()
    f = S.targets(tmp_path / "t.xlsx", ["FD-A", "FD-B"], ["T1", "T2", "T3"], [[1, 0, 0], [1, 1, 0]])
    s = N.scan([str(f)], p)
    N.apply(p, s)
    t = {x.name: x for x in p.d3d_targets}
    assert t["T1"].seen_by == ["FD-A", "FD-B"] and t["T2"].seen_by == ["FD-B"] and t["T3"].n_seen == 0
    assert N.targets_summary(p.d3d_targets) == (2, 3)


def test_unexpected_detectors_warned(tmp_path):
    p = _project()
    p.detectors = [Detector(tag="OP-1", kind="opgd")]
    f = S.gas_layout(tmp_path / "g.xlsx", opgd=[("OP-1", 0, 0, 1, 9, 0, 1)],
                     points=[("Leftover GD", "Combustible", 3, 4, 0.3)])
    s = N.scan([str(f)], p)
    txt = " ".join(s.warnings)
    assert "Leftover GD" in txt and "point flammable gas detector" in txt


def test_apply_merge_keeps_identity_and_replace(tmp_path):
    p = _project()
    p.detectors = [Detector(tag="FD-A", kind="flame", range_m=40, zone_id=p.zones[0].id),
                   Detector(tag="OP-1", kind="opgd")]
    old_id = p.detectors[0].id
    f = S.flame_layout(tmp_path / "f.xlsx", [("FD-A", 9, 9, 3, 90, 10), ("FD-B", 1, 1, 3, 0, 10)])
    N.apply(p, N.scan([str(f)], p))
    d = {x.tag: x for x in p.detectors}
    assert d["FD-A"].id == old_id and d["FD-A"].x == 9 and d["FD-A"].range_m == 40 and "OP-1" in d
    N.apply(p, N.scan([str(f)], p), layout_mode="replace")
    assert {x.tag for x in p.detectors} == {"FD-A", "FD-B", "OP-1"}  # replace only touches flame family


def test_handover_export_follows_version():
    p = _project()
    p.detectors = [Detector(tag="FD", kind="flame", pan_deg=0, tilt_deg=-15)]  # looking east, 15 deg down
    p.d3d_settings["d3d_version"] = "2.54"
    r = detector_rows(p)[0]
    assert r["azimuth"] == pytest.approx(0) and r["elevation"] == pytest.approx(15)
    p.d3d_settings["d3d_version"] = "2.61"
    r = detector_rows(p)[0]
    assert r["azimuth"] == pytest.approx(90) and r["elevation"] == pytest.approx(15)
    # manual override still possible
    p.d3d_settings.update(angle_manual=True, angle="ccw_east", tilt="neg_down")
    assert Transform.from_settings(p.d3d_settings).angle == "ccw_east"


def test_report_includes_targets_and_version(tmp_path):
    from docx import Document

    from fgsuite.core.report import build_report
    p = _project()
    S.coverage(tmp_path / "c.xlsx", "fire", {"North Fire Zone": {"": (0.2, 0.8, 0.1, 0)}})
    S.targets(tmp_path / "t.xlsx", ["FD-A"], ["Leak 1", "Leak 2"], [[1, 1]])
    N.apply(p, N.scan([str(tmp_path / "c.xlsx"), str(tmp_path / "t.xlsx")], p))
    out = build_report(p, str(tmp_path / "r.docx"), include_builtin_maps=False)
    txt = "\n".join(par.text for par in Document(out).paragraphs)
    cells = " ".join(c.text for t in Document(out).tables for r in t.rows for c in r.cells)
    assert "2 of 2 targets are seen" in txt
    assert "Detect3D 2.54 - North Fire Zone" in cells
