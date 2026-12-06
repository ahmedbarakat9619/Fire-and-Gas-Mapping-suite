"""Company-template report on a synthetic template (public): cover kept, body replaced, header logo removed,
texts mapped, template formats reused, fields present, package valid."""
import re
import zipfile

import pytest
from docx import Document
from docx.shared import Inches

from fgsuite.core import report_content as RC, report_template as RT

from .test_zone_rules import _plot


def _png(path, color):
    from PIL import Image
    Image.new("RGB", (60, 30), color).save(path)
    return str(path)


def _template(tmp_path):
    d = Document()
    sec = d.sections[0]
    hp = sec.header.paragraphs[0]
    hp.add_run().add_picture(_png(tmp_path / "ours.png", "blue"), width=Inches(0.8))
    hp.add_run().add_picture(_png(tmp_path / "other.png", "red"), width=Inches(0.8))
    hp.add_run(" OLD PROJECT TITLE - Rev. 0")
    d.add_paragraph("ACME OPERATING COMPANY")
    d.add_paragraph("OLD STUDY TITLE")
    d.add_picture(_png(tmp_path / "cover.png", "green"), width=Inches(2))
    d.add_paragraph("March 2020")
    d.add_page_break()
    d.add_heading("OLD INTRODUCTION", 1)
    d.add_paragraph("Old body text that is long enough to be detected as the template body paragraph style. " * 2)
    d.add_paragraph("An old bullet item in the template body", style="List Bullet")
    d.add_heading("Old sub heading", 2)
    cap = d.add_paragraph("Table 1 Old caption", style="Caption")  # noqa: F841
    t = d.add_table(rows=2, cols=2)
    t.style = "Table Grid"
    d.add_paragraph("OLD CONTENT TO BE REMOVED")
    p = tmp_path / "tpl.docx"
    d.save(p)
    return str(p)


def test_inspect_lists_texts_and_header_images(tmp_path):
    info = RT.inspect(_template(tmp_path))
    assert "OLD STUDY TITLE" in info.texts and any("OLD PROJECT TITLE" in t for t in info.texts)
    assert len(info.header_images) == 2 and info.cover_images
    assert info.styles["h1"] and info.styles["bullet"] and info.styles["table_style"]


def test_build_with_template(tmp_path):
    tpl = _template(tmp_path)
    p, fz, gz = _plot("Propane")
    from fgsuite.core.model import Detector
    p.info.name = "Example Valve Station"
    p.detectors = [Detector(tag="FD-1", kind="flame", zone_id=fz.id, x=0.2, y=0.2, z=3, pan_deg=45, tilt_deg=-15)]
    info = RT.inspect(tpl)
    opt = RT.TemplateOptions(mapping=[("OLD STUDY TITLE", "FIRE & GAS MAPPING STUDY"), ("March 2020", "December 2026"),
                                      ("OLD PROJECT TITLE", "F&G Mapping")],
                             remove_header_images=[(info.header_images[1].part, info.header_images[1].index)],
                             cover_image=_png(tmp_path / "newcover.png", "yellow"), two_pass=False)
    out = tmp_path / "out.docx"
    r = RT.build(tpl, RC.blocks(p), str(out), opt)
    assert r["headings"] >= 8 and r["tables"] >= 3 and r["figures"] >= 1
    doc = Document(out)  # opens -> valid package
    txt = "\n".join(x.text for x in doc.paragraphs)
    assert "FIRE & GAS MAPPING STUDY" in txt and "December 2026" in txt and "ACME OPERATING COMPANY" in txt
    assert "OLD CONTENT TO BE REMOVED" not in txt and "OLD INTRODUCTION" not in txt
    assert "RESULTS AND INTERPRETATION" in txt and "Example Valve Station" in txt
    assert "re-run" not in txt.lower() and "detect3d" not in txt.lower().replace("detect3d results", "")
    hdr = doc.sections[0].header
    assert "F&G Mapping" in "".join(pp.text for pp in hdr.paragraphs)
    with zipfile.ZipFile(out) as z:
        names = z.namelist()
        hx = z.read([n for n in names if re.match(r"word/header\d+\.xml", n)][0]).decode()
        assert hx.count("<wp:docPr") == 1  # the other company's logo is gone
        dx = z.read("word/document.xml").decode()
        assert 'TOC \\o "1-3"' in dx and "SEQ Figure" in dx and "SEQ Table" in dx
        assert 'w:pStyle w:val="ListBullet"' in dx or "ListBullet" in dx  # template bullet style reused
        assert "fg_cover.png" in z.read("word/_rels/document.xml.rels").decode()
        assert "updateFields" in z.read("word/settings.xml").decode()


def test_interpretation_sentences():
    p, fz, gz = _plot("Propane")
    from fgsuite.core.model import Detect3DResult, Detector, TargetResult
    p.philosophy.action_mode = "alarm_only"
    p.detectors = [Detector(tag="FD-1", kind="flame", zone_id=fz.id, x=0.2, y=0.2, z=3, pan_deg=45, tilt_deg=-15),
                   Detector(tag="OP-1", kind="opgd", x=0.5, y=3, z=0.5, x2=9.5, y2=3, z2=0.5)]
    p.d3d_results = [Detect3DResult(zone_id=fz.id, hazard="fire", cov_0=0.2, cov_1=0.8, cov_2plus=0.0),
                     Detect3DResult(zone_id=gz.id, hazard="gas", cov_0=0.001, cov_1=0.957, cov_2plus=0.042)]
    p.d3d_targets = [TargetResult(name=f"T{i}", seen_by=["FD-1"]) for i in range(3)]
    s = " ".join(RC.interpretation(p))
    assert "80.0 %" in s and "margin" in s and "single flame detector" in s and "operator" in s
    assert "4.2 %" in s and "All 3 leak-source targets" in s


@pytest.mark.skipif(RT.soffice() is None, reason="LibreOffice not installed")
def test_two_pass_page_numbers(tmp_path):
    tpl = _template(tmp_path)
    p, fz, gz = _plot("Propane")
    out = tmp_path / "out.docx"
    r = RT.build(tpl, RC.blocks(p), str(out), RT.TemplateOptions(two_pass=True))
    assert r["pages_resolved"]
