"""Piping recognition + 3D model on a small synthetic plan (public): two pipes, one valve gap, elevations."""
import ezdxf
import pytest

from fgsuite.core import cad as C, model3d as M3, piping as PP
from fgsuite.core.model import Project


def _plan(path):
    doc = ezdxf.new("R2018")
    doc.header["$INSUNITS"] = 4
    m = doc.modelspace()
    od12, od4 = 323.9, 114.3
    # 12" header along X at y = 9000 mm, x 2000..14000, valve gap 7700..8300 (both edges), centre line dashed
    for y in (9000 - od12 / 2, 9000 + od12 / 2):
        m.add_line((2000, y), (7700, y))
        m.add_line((8300, y), (14000, y))
    m.add_line((2000, 9000), (14000, 9000), dxfattribs={"layer": "CL"})
    # 4" line along Y at x = 12000, y 9500..17000 (rotated orientation coverage: vertical)
    for x in (12000 - od4 / 2, 12000 + od4 / 2):
        m.add_line((x, 9500), (x, 17000))
    # a support plate drawn as a closed rectangle 500 wide (must not become a 20" pipe)
    m.add_lwpolyline([(5000, 8700), (5500, 8700), (5500, 9300), (5000, 9300)], close=True,
                     dxfattribs={"layer": "PIPE SUPPORTS"})
    # small-bore drain circle on the header and texts
    m.add_circle((10500, 9000), 60)
    m.add_text('12" CL EL 1162').set_placement((3000, 9600))
    m.add_text("B.O.P 3500").set_placement((12300, 14000))
    m.add_text("HPFS EL +150").set_placement((15000, 15000))
    doc.saveas(path)
    return path


def _rec(tmp_path):
    st = C.CadSettings(units="mm", window=[0, 0, 20000, 20000], origin_x=0, origin_y=0)
    return PP.recognise(C.read(_plan(tmp_path / "p.dxf")), st)


def test_runs_gap_and_elevations(tmp_path):
    rec = _rec(tmp_path)
    nps = sorted(r.nps for r in rec.runs)
    assert nps == ['12"', '4"']  # no 20" from the support plate, no run from the centre line
    hdr = next(r for r in rec.runs if r.nps == '12"')
    (x1, y1), (x2, y2) = hdr.endpoints()
    assert (x1, y1, x2, y2) == pytest.approx((2.0, 9.0, 14.0, 9.0), abs=1e-3)
    g = rec.gaps[0]
    assert g.point() == pytest.approx((8.0, 9.0), abs=1e-3) and g.length == pytest.approx(0.6, abs=1e-3)
    assert PP.gap_kind(g) == "valve"
    el = PP.attach_elevations(rec.runs, rec.elevations)
    zs = {rec.runs[i].nps: z for i, (z, _) in el.items()}
    assert zs['12"'] == pytest.approx(1.162)
    assert zs['4"'] == pytest.approx(3.5 + 0.1143 / 2, abs=1e-3)  # BOP + OD/2
    assert any(e.kind == "grade" for e in rec.elevations)


def test_leak_candidates_and_project_rows(tmp_path):
    rec = _rec(tmp_path)
    p = Project()
    info = M3.from_recognition(p, rec)
    assert len(p.pipe_runs) == 2 and any(f.kind == "valve" for f in p.fittings)
    cands = info["leak_candidates"]
    assert any(c["kind"] == "small_bore" and c["x"] == pytest.approx(10.5) for c in cands)
    n = M3.add_leak_proposals(p, cands, z=1.162, fluid="Propane")
    assert n and all(not s.confirmed for s in p.leak_sources)  # the engineer must confirm


def test_3d_dxf_and_box_table(tmp_path):
    rec = _rec(tmp_path)
    p = Project()
    M3.from_recognition(p, rec)
    r = M3.write_3d_dxf(p, str(tmp_path / "m.dxf"))
    assert r["audit_errors"] == 0 and r["faces"] > 0
    doc = ezdxf.readfile(tmp_path / "m.dxf")
    assert {e.dxftype() for e in doc.modelspace()} == {"3DFACE"}
    ext = ezdxf.bbox.extents(e for e in doc.modelspace() if e.dxf.layer == "D3D_PIPES")
    assert ext.extmin.z == pytest.approx(1.162 - 0.162, abs=0.01)
    assert {e.dxf.layer for e in doc.modelspace()} >= {"D3D_PIPES", "D3D_VALVES"}
    rows = M3.box_table(p)
    hdr = next(r for r in rows[1:] if r[0].endswith('12"'))
    assert hdr[1] == "Box" and hdr[3] == pytest.approx(9.0 - 0.162, abs=1e-3) and hdr[6] == pytest.approx(9.0 + 0.162, abs=1e-3)
    M3.write_box_table(p, str(tmp_path / "b.xlsx"))
    p.pipe_runs[0].x2, p.pipe_runs[0].y2, p.pipe_runs[0].z2 = p.pipe_runs[0].x1, p.pipe_runs[0].y1, 4.0
    assert any(r[1] == "Cylinder" for r in M3.box_table(p))
    M3.overlay_png(p, str(tmp_path / "o.png"))
    assert (tmp_path / "o.png").stat().st_size > 10000


def test_rotated_pipe_detected(tmp_path):
    doc = ezdxf.new()
    m = doc.modelspace()
    import math
    a = math.radians(30)
    for off in (-0.16195, 0.16195):
        nx, ny = -math.sin(a) * off, math.cos(a) * off
        m.add_line((nx, ny), (10 * math.cos(a) + nx, 10 * math.sin(a) + ny))
    doc.saveas(tmp_path / "r.dxf")
    rec = PP.recognise(C.read(str(tmp_path / "r.dxf")), C.CadSettings(units="m"))
    assert len(rec.runs) == 1 and rec.runs[0].nps == '12"' and rec.runs[0].angle == pytest.approx(30)


def test_wide_polyline_pipe(tmp_path):
    doc = ezdxf.new()
    m = doc.modelspace()
    m.add_lwpolyline([(0, 0), (8000, 0), (8000, 5000)], dxfattribs={"const_width": 168.3})  # 6" drawn as width
    doc.saveas(tmp_path / "w.dxf")
    rec = PP.recognise(C.read(str(tmp_path / "w.dxf")), C.CadSettings(units="mm"))
    assert sorted(r.nps for r in rec.runs) == ['6"', '6"']


def test_auto_from_cad_creates_everything(tmp_path):
    from fgsuite.core import cad_study as CS
    from fgsuite.core.ranking import rank_zone
    p = Project()
    p.cad = C.CadSettings(source=str(_plan(tmp_path / "p.dxf")), units="mm", window=[0, 0, 20000, 20000]).to_dict()
    r = CS.auto_from_cad(p, CS.ProcessData(fluid="Propane", pressure=38, temp_c=30))
    assert r.runs == 2 and r.leaks >= 1 and r.equipment >= 1
    assert [z.hazards for z in p.zones] == ["fire", "gas"]
    gz = p.zones[1]
    assert gz.ceiling_z < p.zones[0].ceiling_z  # heavy gas: low gas zone
    assert rank_zone(p, p.zones[0])["fire"].grade != "N/A" and rank_zone(p, gz)["gas"].grade != "N/A"
    assert all(not s.confirmed for s in p.leak_sources)
    # pressure converted from barg
    assert p.equipment[0].pressure_psig == pytest.approx(38 * 14.5038, rel=1e-3)


def test_auto_flags_boundary_lines(tmp_path):
    from fgsuite.core import cad_study as CS
    doc = ezdxf.new()
    m = doc.modelspace()
    for y in (9000 - 161.95, 9000 + 161.95):
        m.add_line((2000, y), (14000, y))
    for y in (100 - 254, 100 + 254):  # 20" "pipe" along the plot boundary = road / fence edge
        m.add_line((0, y), (19000, y))
    doc.saveas(tmp_path / "b.dxf")
    p = Project()
    p.cad = C.CadSettings(source=str(tmp_path / "b.dxf"), units="mm", window=[0, -200, 20000, 20000]).to_dict()
    r = CS.auto_from_cad(p, CS.ProcessData())
    assert r.runs_excluded == 1 and r.runs == 1
