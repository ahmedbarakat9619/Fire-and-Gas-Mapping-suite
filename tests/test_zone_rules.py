"""Generic zone rules, null-zones, alarm-only philosophy and the Detect3D set-up items (any fluid / layout)."""
import pytest

from fgsuite.core import d3d_setup, zone_rules as ZR
from fgsuite.core.coverage import achieved, compute, leak_source_visibility
from fgsuite.core.model import Detector, Equipment, LeakSource, NullZone, Project, Zone
from fgsuite.core.ranking import rank_zone


def _plot(fluid, sources_z=(0.4, 1.2), ceiling=6.0):
    p = Project()
    fz = Zone(name="FZ", x0=0, y0=0, x1=10, y1=10, ceiling_z=ceiling, hazards="fire", graded_mode="zone")
    gz = Zone(name="GZ", x0=0, y0=0, x1=10, y1=10, ceiling_z=ceiling, hazards="gas", graded_mode="zone")
    p.zones = [fz, gz]
    p.equipment = [Equipment(tag="V1", zone_id=fz.id, eq_type="Pressure vessel/reactor", fluid=fluid, temp_c=20,
                             pressure_psig=300, x=4, y=4, length=1, width=1, height=1.5)]
    p.leak_sources = [LeakSource(tag=f"L{i}", x=3 + i, y=3, z=z, fluid=fluid) for i, z in enumerate(sources_z)]
    return p, fz, gz


def test_heavy_gas_zone_is_low():
    p, fz, gz = _plot("Propane")
    vr = ZR.gas_vertical(p, gz)
    assert vr.basis == "heavy" and vr.z0 == 0 and vr.z1 == pytest.approx(1.3)


def test_light_gas_zone_goes_to_roof_indoors_and_disperses_outdoors():
    p, fz, gz = _plot("Methane", sources_z=(2.0, 3.0), ceiling=8)
    gz.indoor = True
    vr = ZR.gas_vertical(p, gz)
    assert vr.basis == "light" and vr.z0 == pytest.approx(2.0) and vr.z1 == 8  # collects under the roof
    gz.indoor = False
    vr = ZR.gas_vertical(p, gz)
    assert vr.z0 == pytest.approx(2.0) and vr.z1 == pytest.approx(5.0)  # highest item 3 m + 2 m


def test_neutral_and_custom_fluid():
    from fgsuite.core.model import Fluid
    p, fz, gz = _plot("Ethane")
    assert ZR.gas_vertical(p, gz).basis == "neutral"
    p.fluids.append(Fluid(name="MyMix", mw=70))
    for e in p.equipment:
        e.fluid = "MyMix"
    for s in p.leak_sources:
        s.fluid = "MyMix"
    assert ZR.gas_vertical(p, gz).basis == "heavy"


def test_fire_zone_top_includes_flame_allowance():
    p, fz, gz = _plot("Propane")
    vr = ZR.fire_vertical(p, fz)
    assert vr.z1 == pytest.approx(2.5)  # 1.5 m vessel + 1 m, rounded up to 0.5 m


def test_zone_typing_and_geometric_equipment():
    p, fz, gz = _plot("Propane")
    assert rank_zone(p, fz)["gas"].grade == "N/A" and rank_zone(p, gz)["fire"].grade == "N/A"
    assert rank_zone(p, gz)["gas"].grade != "N/A"  # equipment found by footprint, not by zone_id


def test_null_zone_reduces_graded_volume_and_checks():
    p, fz, gz = _plot("Propane")
    gz.ceiling_z = 1.5
    n0 = compute(p, gz, "gas").n_points
    p.null_zones.append(NullZone(name="N1", parent_id=gz.id, x0=6, y0=0, z0=0, x1=10, y1=10, z1=1.5))
    assert compute(p, gz, "gas").n_points < n0
    assert ZR.null_zone_issues(p) == []
    p.null_zones.append(NullZone(name="Bad", parent_id=gz.id, x0=2, y0=2, z0=0, x1=6, y1=4, z1=2))
    assert any("contains leak source" in t for t in ZR.null_zone_issues(p))
    p.null_zones.append(NullZone(name="Orphan"))
    assert any("no parent" in t for t in ZR.null_zone_issues(p))


def test_opgd_tagged_to_fire_zone_still_counts_for_gas_zone():
    p, fz, gz = _plot("Propane")
    gz.ceiling_z = 1.5
    p.detectors = [Detector(tag="OP", kind="opgd", zone_id=fz.id, x=0.5, y=3, z=0.5, x2=9.5, y2=3, z2=0.5)]
    assert compute(p, gz, "gas").cov_1oon > 0


def test_alarm_only_measures_1oon():
    p, fz, gz = _plot("Propane")
    p.philosophy.action_mode = "alarm_only"
    p.philosophy.coverage_basis = "action"
    assert p.philosophy.target_voting() == "1ooN" and not p.philosophy.two_oo_n()
    p.detectors = [Detector(tag="FD", kind="flame", zone_id=fz.id, x=0.2, y=0.2, z=3, pan_deg=45, tilt_deg=-20)]
    c = compute(p, fz, "fire")
    assert achieved(p, c) == pytest.approx(c.cov_1oon)


def test_leak_source_visibility():
    p, fz, gz = _plot("Propane")
    p.detectors = [Detector(tag="FD", kind="flame", zone_id=fz.id, x=0.2, y=0.2, z=3, pan_deg=45, tilt_deg=-15)]
    vis = leak_source_visibility(p)
    assert len(vis) == 2 and all(seen == ["FD"] for _, seen in vis)
    p.detectors[0].pan_deg = 225  # looking away
    assert all(seen == [] for _, seen in leak_source_visibility(p))


def test_setup_items_order_and_fields():
    p, fz, gz = _plot("Propane")
    p.null_zones.append(NullZone(name="N1", parent_id=gz.id, x0=6, y0=0, z0=0, x1=10, y1=10, z1=1.5))
    p.detectors = [Detector(tag="FD", kind="flame", x=1, y=1, z=3, pan_deg=0, tilt_deg=-15),
                   Detector(tag="OP", kind="opgd", x=0, y=3, z=0.5, x2=9, y2=3, z2=0.5)]
    p.d3d_settings["d3d_version"] = "2.61"
    rows = d3d_setup.items(p)
    kinds = [r[1] for r in rows]
    assert kinds.index("Zone") < kinds.index("Null-Zone") < kinds.index("Flame Detector") < kinds.index("Target")
    nz = rows[kinds.index("Null-Zone")]
    assert nz[3] == "Zone = GZ" and "Edit Item cannot change" in nz[11]
    fd = rows[kinds.index("Flame Detector")]
    assert fd[7] == pytest.approx(90) and fd[8] == pytest.approx(15)  # east in CW-from-North; 15 deg down
    tg = rows[kinds.index("Target")]
    assert tg[3] == "Cone" and tg[10] == "0.17 / 0"
    assert [r[3] for r in rows if r[1] == "Zone"] == ["Fire Mapping Only", "Gas Mapping Only"]


def test_handover_contains_items_sheet(tmp_path):
    from openpyxl import load_workbook

    from fgsuite.core.detect3d import export_handover
    p, fz, gz = _plot("Propane")
    f = export_handover(p, str(tmp_path / "h.xlsx"))
    assert "Detect3D items" in load_workbook(f).sheetnames


def test_project_roundtrip_new_fields(tmp_path):
    p, fz, gz = _plot("Propane")
    p.null_zones.append(NullZone(name="N1", parent_id=gz.id))
    p.philosophy.action_mode = "alarm_only"
    p.save(str(tmp_path / "x.fgs"))
    q = Project.load(str(tmp_path / "x.fgs"))
    assert q.zones[1].hazards == "gas" and q.null_zones[0].parent_id == gz.id and len(q.leak_sources) == 2
    assert q.philosophy.action_mode == "alarm_only"


def test_non_solid_footprint_and_pipes_as_obstructions():
    from fgsuite.core.model import PipeRun
    p, fz, gz = _plot("Propane")
    p.detectors = [Detector(tag="FD", kind="flame", zone_id=fz.id, x=0.2, y=0.2, z=3, pan_deg=45, tilt_deg=-15)]
    c_solid = compute(p, fz, "fire")
    p.equipment[0].solid = False  # e.g. piping-area footprint: must not block views nor remove graded volume
    c_open = compute(p, fz, "fire")
    assert c_open.n_points > c_solid.n_points and c_open.cov_1oon >= c_solid.cov_1oon
    # a 1 m high wall of pipe across the zone now shadows part of it
    p.pipe_runs = [PipeRun(x1=0, y1=5, z1=0.8, x2=10, y2=5, z2=0.8, od=1.6)]
    assert compute(p, fz, "fire").cov_1oon < c_open.cov_1oon
