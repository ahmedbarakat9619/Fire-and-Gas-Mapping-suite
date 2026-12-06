"""Regression against a real, company-internal study. Skipped unless the private fixtures are present
(FGS_PRIVATE_FIXTURES=<folder with expected.json, detect3d_exports/ ...>). No study data lives in this file."""
import json

import pytest

from fgsuite.core import d3d_native as N
from fgsuite.core.model import Equipment, Project, Zone


def _project(exp):
    p = Project()
    for z in exp["zones"]:
        p.zones.append(Zone(**z))
    for z in p.zones:  # one gas-phase leak item per zone so the grades exist
        p.equipment.append(Equipment(tag=f"LS-{z.name}", zone_id=z.id, eq_type="Pig launcher/receiver",
                                     temp_c=30, flash_point_c=-100, nbp_c=-42, pressure_psig=500,
                                     x=z.x0 + 1, y=z.y0 + 1, length=0.5, width=0.5, height=1.0))
    return p


def test_detect3d_exports_regression(private):
    exp = json.loads((private / "expected.json").read_text(encoding="utf-8"))
    d3 = exp["detect3d"]
    files = sorted(str(f) for f in (private / "detect3d_exports").glob("*.xlsx"))
    assert files
    p = _project(exp)
    s = N.scan(files, p)
    assert N.version_str(s.version) == d3["version"]
    assert all(k != "unknown" for _, k, _ in s.files)
    zid = {z.name: z.id for z in p.zones}
    N.apply(p, s, zone_choice={(c["hazard"], c["d3d_zone"]): zid[c["zone"]] for c in d3["coverage"]})
    for c in d3["coverage"]:
        r = next(x for x in p.d3d_results if x.hazard == c["hazard"] and x.zone_id == zid[c["zone"]])
        assert r.one_oo_n() == pytest.approx(c["ge1"], abs=1e-3)
        assert r.cov_2plus == pytest.approx(c["ge2"], abs=1e-3)
    assert N.targets_summary(p.d3d_targets) == (d3["targets_seen"], d3["targets_total"])
    dets = {d.tag: d for d in p.detectors}
    for e in d3["detectors"]:
        d = dets[e["tag"]]
        assert d.kind == e["kind"]
        assert (d.x, d.y, d.z) == pytest.approx((e["x"], e["y"], e["z"]))
        if "pan" in e:
            assert d.pan_deg == pytest.approx(e["pan"]) and d.tilt_deg == pytest.approx(e["tilt"])
        if "x2" in e:
            assert (d.x2, d.y2, d.z2) == pytest.approx((e["x2"], e["y2"], e["z2"]))


def test_cad_clean_regression(private, tmp_path):
    import ezdxf

    from fgsuite.core import cad as C
    exp = json.loads((private / "expected.json").read_text(encoding="utf-8"))
    c = exp.get("cad")
    if not c:
        pytest.skip("no cad expectations")
    doc = C.read(str(private / c["file"]))
    assert C.inspect(doc).suggested_units == c["units"]
    st = C.CadSettings(source=str(private / c["file"]), units=c["units"], window=c["window"],
                       origin_x=c["origin_x"], origin_y=c["origin_y"])
    out = tmp_path / "local.dxf"
    stats = C.clean_to_local(doc, st, str(out))
    assert stats["audit_errors"] == 0 and stats["audit_fixes"] == 0 and stats["kept"] >= c["min_kept"]
    ext = ezdxf.bbox.extents(ezdxf.readfile(out).modelspace())
    assert -2 < ext.extmin.x and ext.extmax.x < 26 and -2 < ext.extmin.y and ext.extmax.y < 32


def test_detector_dxf_original_coordinates(private, tmp_path):
    """Detectors imported from the real Detect3D exports, written back to the original drawing (mm) and read back."""
    from fgsuite.core import cad_export as X
    from fgsuite.core.cad import CadSettings
    exp = json.loads((private / "expected.json").read_text(encoding="utf-8"))
    c = exp.get("cad")
    if not c:
        pytest.skip("no cad expectations")
    p = _project(exp)
    N.apply(p, N.scan(sorted(str(f) for f in (private / "detect3d_exports").glob("*.xlsx")), p))
    p.cad = CadSettings(source="x.dxf", units=c["units"], origin_x=c["origin_x"], origin_y=c["origin_y"]).to_dict()
    out = tmp_path / "det.dxf"
    X.export_detectors(p, str(out))
    back = X.read_back(p, str(out))
    for e in exp["detect3d"]["detectors"]:
        if e["kind"] == "flame":
            assert any(b[0] == "FG_FLAME_DETECTOR" and b[1:] == pytest.approx((e["x"], e["y"]), abs=1e-3) for b in back)
        if e["kind"] == "opgd":
            assert any(b[0] == "FG_GAS_OPEN_PATH" and b[1:] == pytest.approx((e["x"], e["y"], e["x2"], e["y2"]), abs=1e-3)
                       for b in back)


def test_piping_and_3d_regression(private, tmp_path):
    from fgsuite.core import cad as C, model3d as M3, piping as PP
    exp = json.loads((private / "expected.json").read_text(encoding="utf-8"))
    c, pe = exp.get("cad"), exp.get("piping")
    if not (c and pe):
        pytest.skip("no piping expectations")
    st = C.CadSettings(source=str(private / c["file"]), units=c["units"], window=c["window"], origin_x=c["origin_x"],
                       origin_y=c["origin_y"], skip_layers=c.get("skip_layers", []))
    rec = PP.recognise(C.read(st.source), st)
    for want in pe["runs"]:
        def ok(r):
            (x1, y1), (x2, y2) = r.endpoints()
            on_axis = abs(y1 - y2) < 1e-3 if want["axis"] == "x" else abs(x1 - x2) < 1e-3
            cl = y1 if want["axis"] == "x" else x1
            size = (r.nps == want["nps"]) if "nps" in want else abs(r.od - want["od"]) <= want.get("od_tol", 0.01)
            return on_axis and abs(cl - want["cl"]) < 0.01 and size
        assert any(ok(r) for r in rec.runs), want
    p = Project()
    info = M3.from_recognition(p, rec)
    assert info["default_z"] == pytest.approx(pe["z_header"], abs=1e-3)
    r = M3.write_3d_dxf(p, str(tmp_path / "m.dxf"))
    assert r["audit_errors"] == 0


def test_company_template_report(private, tmp_path):
    import zipfile

    from docx import Document

    from fgsuite.core import report_content as RC, report_template as RT
    exp = json.loads((private / "expected.json").read_text(encoding="utf-8"))
    if not exp.get("report_template") or not (private / exp["report_template"]).exists():
        pytest.skip("no template")
    tpl = private / exp["report_template"]
    p = _project(exp)
    p.philosophy.action_mode = "alarm_only"
    zid = {z.name: z.id for z in p.zones}
    N.apply(p, N.scan(sorted(str(f) for f in (private / "detect3d_exports").glob("*.xlsx")), p),
            {(c["hazard"], c["d3d_zone"]): zid[c["zone"]] for c in exp["detect3d"]["coverage"]})
    info = RT.inspect(str(tpl))
    assert info.has_toc and info.styles["h1"] and info.styles["bullet"] and info.header_images
    keep_first_logo = {(h.part, h.index) for h in info.header_images if h.target}
    out = tmp_path / "r.docx"
    r = RT.build(str(tpl), RC.blocks(p), str(out),
                 RT.TemplateOptions(mapping=RT.suggest_mapping(info, p), two_pass=False,
                                    remove_header_images=sorted(keep_first_logo)[1:]))
    assert r["headings"] >= 8 and r["tables"] >= 4
    d = Document(out)
    txt = "\n".join(x.text for x in d.paragraphs)
    assert "RESULTS AND INTERPRETATION" in txt and "80.0 %" in txt and "All 7 leak-source targets" in txt
    assert out.stat().st_size < tpl.stat().st_size / 2  # unused media pruned
    with zipfile.ZipFile(out) as z:
        assert z.testzip() is None
