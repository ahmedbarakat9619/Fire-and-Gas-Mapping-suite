"""Detector layout back to the original drawing coordinates (public, synthetic)."""
import ezdxf
import pytest

from fgsuite.core import cad_export as X
from fgsuite.core.cad import CadSettings
from fgsuite.core.model import Detector, LeakSource, Project, Zone


def _proj(units="mm", rot=0.0):
    p = Project()
    p.zones = [Zone(name="Z", x0=0, y0=0, x1=20, y1=30, ceiling_z=3, hazards="fire")]
    p.cad = CadSettings(source="drawing.dxf", units=units, origin_x=100000, origin_y=50000, rot_deg=rot).to_dict()
    p.detectors = [Detector(tag="FD-1", kind="flame", zone_id=p.zones[0].id, x=5.8, y=6.8, z=3.5, pan_deg=44,
                            tilt_deg=-15),
                   Detector(tag="OP-1", kind="opgd", x=5.8, y=8.3, z=0.5, x2=13.7, y2=8.3, z2=0.5, alarm_low=1,
                            alarm_high=3, alarm_unit="LEL.m"),
                   Detector(tag="GD-1", kind="point_gas", x=2, y=2, z=0.3)]
    p.leak_sources = [LeakSource(tag="L-01", x=4, y=4, z=1)]
    return p


@pytest.mark.parametrize("units,rot", [("mm", 0.0), ("m", 0.0), ("mm", 12.5)])
def test_roundtrip_within_1mm(tmp_path, units, rot):
    p = _proj(units, rot)
    out = tmp_path / "det.dxf"
    r = X.export_detectors(p, str(out))
    assert r["audit_errors"] == 0 and r["counts"]["flame"] == 1 and r["counts"]["opgd"] == 1
    back = X.read_back(p, str(out))
    fd = next(b for b in back if b[0] == "FG_FLAME_DETECTOR")
    assert fd[1:] == pytest.approx((5.8, 6.8), abs=1e-3)
    op = next(b for b in back if b[0] == "FG_GAS_OPEN_PATH")
    assert op[1:] == pytest.approx((5.8, 8.3, 13.7, 8.3), abs=1e-3)


def test_original_units_and_layers(tmp_path):
    p = _proj("mm")
    out = tmp_path / "det.dxf"
    X.export_detectors(p, str(out))
    doc = ezdxf.readfile(out)
    assert doc.header["$INSUNITS"] == 4 and doc.dxfversion == "AC1024"
    c = next(e for e in doc.modelspace() if e.dxftype() == "CIRCLE" and e.dxf.layer == "FG_FLAME_DETECTOR")
    assert (c.dxf.center.x, c.dxf.center.y) == pytest.approx((105800, 56800))  # original drawing mm
    lays = {e.dxf.layer for e in doc.modelspace()}
    assert {"FG_FLAME_DETECTOR", "FG_FLAME_FOV", "FG_GAS_OPEN_PATH", "FG_GAS_POINT", "FG_LEAK_SOURCES", "FG_TEXT",
            "FG_BASE_POINT"} <= lays
    arc = next(e for e in doc.modelspace() if e.dxftype() == "ARC" and e.dxf.layer == "FG_FLAME_FOV")
    assert (arc.dxf.start_angle + arc.dxf.end_angle) / 2 == pytest.approx(44)  # FOV centred on the azimuth


def test_no_cad_settings_exports_in_metres(tmp_path):
    p = _proj()
    p.cad = {}
    out = tmp_path / "det.dxf"
    X.export_detectors(p, str(out))
    doc = ezdxf.readfile(out)
    c = next(e for e in doc.modelspace() if e.dxftype() == "CIRCLE" and e.dxf.layer == "FG_FLAME_DETECTOR")
    assert (c.dxf.center.x, c.dxf.center.y) == pytest.approx((5.8, 6.8)) and doc.header["$INSUNITS"] == 6
