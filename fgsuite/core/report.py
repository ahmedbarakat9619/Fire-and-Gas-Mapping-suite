"""F&G mapping study report (Word .docx) structured per EGPC-PSM-GL-017 §9.2 deliverables."""
from __future__ import annotations

import datetime as _dt
import os
import tempfile
from dataclasses import replace

from docx import Document
from docx.enum.section import WD_ORIENT, WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from .. import APP_NAME, __version__
from .integrity import results_for, stale
from .isa_check import scenario_result, scenario_state, scenarios_of
from . import refdata as R
from .coverage import achieved, graded_words, result, source_basis
from .design_basis import all_decisions, range_cap, zone_basis
from .effectiveness import MITIGATION, case_coverage, evaluate, study_arch
from .model import Project
from .plotting import save_layout, save_zone_map, save_zones
from .report_content import REQ_HEAD, aim, duty, isa_rows, open_points, recommendations, requirement_rows, set_points, summary_rows
from .ranking import HAZARD_EN, HAZARDS, rank_equipment, rank_zone

NAVY = RGBColor(0x1F, 0x38, 0x64)


def _shade(cell, hex_fill):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_fill)
    tcPr.append(shd)


def _field(par, code: str, shown: str):
    """A Word field (page number, contents); returns the run."""
    run = par.add_run()
    for kind, text in (("begin", None), (None, code), ("separate", None), ("text", shown), ("end", None)):
        if kind == "text":
            e = OxmlElement("w:t")
            e.text = text
        elif kind is None:
            e = OxmlElement("w:instrText")
            e.set(qn("xml:space"), "preserve")
            e.text = f" {text} "
        else:
            e = OxmlElement("w:fldChar")
            e.set(qn("w:fldCharType"), kind)
        run._r.append(e)
    return run


def _fill_contents(doc, run):
    """The headings are listed already; Word adds the page numbers when the field is updated (F9)."""
    t = run._r.find(qn("w:t"))
    lines = [("" if p.style.name.endswith("1") else "      ") + p.text for p in doc.paragraphs if p.style.name in ("Heading 1", "Heading 2")]
    for i, line in enumerate(lines):
        e = OxmlElement("w:t")
        e.set(qn("xml:space"), "preserve")
        e.text = line
        t.addprevious(e)
        if i + 1 < len(lines):
            t.addprevious(OxmlElement("w:br"))
    run._r.remove(t)


def _table(doc, header, rows, widths=None, font=8):
    t = doc.add_table(rows=1, cols=len(header))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(header):
        c = t.rows[0].cells[i]
        c.text = ""
        r = c.paragraphs[0].add_run(str(h))
        r.bold = True
        r.font.size = Pt(font)
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        _shade(c, "1F3864")
    for row in rows:
        cells = t.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = ""
            run = cells[i].paragraphs[0].add_run("" if v is None else str(v))
            run.font.size = Pt(font)
            if isinstance(v, str) and v in ("PASS", "FAIL", "MARGINAL"):
                run.bold = True
                _shade(cells[i], {"PASS": "C6EFCE", "FAIL": "FFC7CE", "MARGINAL": "FFEB9C"}[v])
    for i, tr in enumerate(t.rows):                 # rows stay whole, the header comes again on every page
        pr = tr._tr.get_or_add_trPr()
        for tag in ("w:cantSplit",) + (("w:tblHeader",) if i == 0 else ()):
            pr.append(OxmlElement(tag))
    if not widths:                                  # by content: the longest word fits, the rest by length
        room = (doc.sections[-1].page_width - doc.sections[-1].left_margin - doc.sections[-1].right_margin) / 360000
        em = font * .0353 * .56
        cols = [[str(h)] + [str(r[i]) if i < len(r) and r[i] is not None else "" for r in rows] for i, h in enumerate(header)]
        low = [max(max((len(w) for w in q.split()), default=1) for q in c) * em + .45 for c in cols]
        want = [min(max(len(q) for q in c), 60) * em + .45 for c in cols]
        if sum(low) >= room:
            widths = [v * room / sum(low) for v in low]
        else:
            more = [max(w - v, 0) for w, v in zip(want, low)]
            f = min((room - sum(low)) / sum(more), 1) if sum(more) else 0
            widths = [v + f * m for v, m in zip(low, more)]
            widths = [w * room / sum(widths) for w in widths]
    if widths:
        t.autofit = False
        for i, w in enumerate(widths):
            t.columns[i].width = Cm(w)
        for row in t.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Cm(w)
    doc.add_paragraph()
    return t


def _pct(v):
    return "-" if v is None else f"{v * 100:.1f} %"


def verdict(value, target, min_acc, strict=False):
    """``strict``: more than the target is asked, not the target itself (grade A*)."""
    if value is None or target is None:
        return "-"
    if value >= target - 1e-9 and not (strict and value <= target + 1e-9):
        return "PASS"
    if min_acc is not None and value >= min_acc - 1e-9 and not (strict and min_acc >= target - 1e-9):
        return "MARGINAL"
    return "FAIL"


def build_report(project: Project, path: str, include_builtin_maps: bool = True, extra_images: list | None = None,
                 progress=None) -> str:
    info, ph = project.info, project.philosophy
    ranks = {z.id: rank_zone(project, z) for z in project.zones}
    rows_ = summary_rows(project)
    open_pts = open_points(project, rows_)
    prelim = bool(open_pts)
    no = [0, 0]                                     # running numbers of the sections and figures
    eff_no = 11                                     # number of the effectiveness section, when there is one

    def H1(title):
        no[0] += 1
        no[1] = 0
        doc.add_heading(f"{no[0]}. {title}", 1)

    def H2(title):
        no[1] += 1
        doc.add_heading(f"{no[0]}.{no[1]} {title}", 2)

    figs = [0]

    def figure(path_, caption, wide=16.0):
        figs[0] += 1
        doc.add_picture(path_, width=Cm(wide))
        doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        doc.paragraphs[-1].paragraph_format.keep_with_next = True
        c = doc.add_paragraph(f"Figure {figs[0]}: {caption}")
        c.alignment = WD_ALIGN_PARAGRAPH.CENTER
        c.runs[0].italic = True
        c.runs[0].font.size = Pt(9)

    doc = Document()
    st = doc.styles["Normal"]
    st.font.name = "Calibri"
    st.font.size = Pt(10)
    for s in ("Heading 1", "Heading 2", "Heading 3"):
        doc.styles[s].font.color.rgb = NAVY
    sec = doc.sections[0]
    sec.left_margin = sec.right_margin = Cm(2.0)
    hdr = sec.header.paragraphs[0]
    hdr.text = f"{info.name}  |  Fire & Gas Mapping Study  |  {info.doc_no}  Rev. {info.revision}{'  |  PRELIMINARY' if prelim else ''}"
    hdr.runs[0].font.size = Pt(8)
    foot = sec.footer.paragraphs[0]
    foot.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for txt, code in (("Page ", "PAGE"), (" of ", "NUMPAGES")):
        foot.add_run(txt).font.size = Pt(8)
        _field(foot, code, "1").font.size = Pt(8)

    def turn(wide):
        """The next pages lie on their side (long tables) or stand up again."""
        s = doc.add_section(WD_SECTION.NEW_PAGE)
        s.orientation = WD_ORIENT.LANDSCAPE if wide else WD_ORIENT.PORTRAIT
        a, b = sorted((s.page_width, s.page_height))
        s.page_width, s.page_height = (b, a) if wide else (a, b)

    # ------------------------------------------------------------------ cover
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("\n\nFIRE AND GAS DETECTION MAPPING STUDY\n")
    r.bold, r.font.size, r.font.color.rgb = True, Pt(22), NAVY
    r = p.add_run(f"{info.name}\n" + " - ".join(q for q in dict.fromkeys((info.facility, info.unit)) if q and q.lower() not in info.name.lower()) + "\n\n")
    r.font.size = Pt(14)
    r = p.add_run("Performed in accordance with EGPC-PSM-GL-017 and ISA-TR84.00.07-2018\n\n")
    r.italic = True
    if prelim:
        r = p.add_run(f"PRELIMINARY - {len(open_pts)} open points (see the list in section 1)\n")
        r.bold, r.font.size, r.font.color.rgb = True, Pt(13), RGBColor(0xC0, 0x39, 0x2B)
    _table(doc, ["Item", "Value"], [
        ("Client / Company", info.client), ("Document No.", info.doc_no), ("Revision", info.revision),
        ("Project phase", {"feed": "FEED / Basic engineering", "detailed": "Detailed engineering",
                           "existing": "Existing facility (brownfield)"}[info.phase]),
        ("Location", f"{info.location.title()} / {info.manned.title()}"),
        ("Prepared by", info.prepared_by), ("Checked by", info.checked_by), ("Approved by", info.approved_by),
        ("Date", _dt.date.today().isoformat()),
    ], widths=[5, 11], font=9)
    doc.add_paragraph("Revision history").runs[0].bold = True
    hist = [(q.get("rev", ""), q.get("date", ""), q.get("text", ""), q.get("by", ""), q.get("checked", ""), q.get("approved", ""))
            for q in project.d3d_settings.get("revisions", []) if str(q.get("rev", "")) != str(info.revision)]
    _table(doc, ["Rev.", "Date", "Description", "Prepared", "Checked", "Approved"], hist + [
        (info.revision, _dt.date.today().isoformat(), "Preliminary, for review" if prelim else "For approval", info.prepared_by, info.checked_by, info.approved_by)],
        widths=[1.5, 2.6, 5.4, 2.5, 2.5, 2.5], font=8)
    doc.add_page_break()
    toc = doc.add_paragraph()
    toc.add_run("Contents").bold = True
    toc = _field(doc.add_paragraph(), 'TOC \\o "1-2" \\h \\z \\u', "")
    doc.add_page_break()

    # ------------------------------------------------------------------ 1 summary
    H1("Summary, Conclusions and Recommendations")
    n_det = {k: sum(1 for d in project.detectors if d.kind == k) for k in R.DETECTOR_KINDS}
    met = sum(1 for q in rows_ if q[7] in ("PASS", "MARGINAL"))
    doc.add_paragraph(f"The study covers {len(project.zones)} mapping zone{'s' if len(project.zones) != 1 else ''} and {len(project.equipment)} equipment item{'s' if len(project.equipment) != 1 else ''} of {info.facility or info.name}. "
                      + (f"{len(rows_)} zone hazard{'s are' if len(rows_) != 1 else ' is'} graded; {met} of {len(rows_)} reach{'es' if met == 1 else ''} the target or the accepted minimum with "
                         + (", ".join(f"{v} {R.DETECTOR_KINDS[k].lower()}{'s' if v > 1 else ''}" for k, v in n_det.items() if v) or "no detectors") + "."
                         if rows_ else "Every hazard is tolerable without a fire and gas system (EGPC Table 1), so no detection is required."))
    if rows_:
        _table(doc, ["Zone", "Hazard", "Grade", "Target", f"Coverage {ph.target_voting()}", "Source", "Result"],
               [(z, HAZARD_EN[h], g, _pct(t), _pct(v), src, res) for z, h, g, t, src, v, _m, res in rows_], font=8)
    doc.add_paragraph("Conclusions").runs[0].bold = True
    bad, unknown = [q for q in rows_ if q[7] == "FAIL"], [q for q in rows_ if q[7] not in ("PASS", "MARGINAL", "FAIL")]
    doc.add_paragraph("All graded hazards reach their coverage target or the minimum accepted by EGPC §8.5." if rows_ and not bad and not unknown else
                      "The coverage is not sufficient yet for: " + ", ".join(f"{q[0]} ({HAZARD_EN[q[1]].lower()}, {_pct(q[5])} of {_pct(q[3])})" for q in bad) + "." if bad
                      else "The coverage is not known for every graded hazard yet." if unknown else "No fire and gas detection is required for the risk defined in this study.", style="List Bullet")
    if unknown:
        doc.add_paragraph("There is no valid coverage figure yet for: " + ", ".join(f"{q[0]} ({HAZARD_EN[q[1]].lower()})" for q in unknown) + ".", style="List Bullet")
    srcs = sum(1 for q in rows_ if q[4] == "Scenarios (entered)")
    src3 = sum(1 for q in rows_ if q[4] == "Detect3D")
    if rows_:
        own = sum(1 for q in rows_ if q[4].startswith("Suite"))
        said = [t for n, t in ((src3, "Detect3D"), (srcs, "the scenarios that were modelled and answered by the engineer"), (own, "the preliminary calculation of this suite")) if n]
        if said:
            doc.add_paragraph((f"All coverage figures come from {said[0]}" if len(said) == 1 and not unknown else "The coverage figures come from: "
                               + "; ".join(f"{t} ({n})" for n, t in ((src3, "Detect3D"), (srcs, "the scenarios that were modelled and answered by the engineer"), (own, "the preliminary calculation of this suite")) if n))
                              + ("" if project.d3d_results else "; no Detect3D result has been entered") + ".", style="List Bullet")
    if any(r_.grade == "A*" for q in ranks.values() for r_ in q.values()):
        doc.add_paragraph("At least one hazard is grade A*: detection alone may not be sufficient, a quantitative risk assessment or additional prevention "
                          "should be considered (EGPC Table 1, Annex C).", style="List Bullet")
    doc.add_paragraph("Recommendations").runs[0].bold = True
    for t in recommendations(project, rows_):
        doc.add_paragraph(t, style="List Bullet")
    if open_pts:
        doc.add_paragraph("Open points").runs[0].bold = True
        doc.add_paragraph("The document stays preliminary until these points are closed or accepted in writing.")
        _table(doc, ["#", "Open point"], [(i, q["en"]) for i, q in enumerate(open_pts, 1)], widths=[1, 16], font=8)

    # ------------------------------------------------------------------ 1 intro
    H1("Introduction, Purpose and Scope")
    doc.add_paragraph(
        "Fire and gas (F&G) detection systems minimise the potential for escalation and loss of life due to "
        "flammable or toxic events. F&G mapping identifies the adequate placement of fire and gas detectors "
        "(location, elevation and orientation) to provide the optimum coverage for accidental fires or flammable / "
        "toxic gas releases (EGPC-PSM-GL-017 §1).")
    doc.add_paragraph(
        "This study covers detector coverage for permanently installed optical flame detection, flammable gas "
        "detection and toxic gas detection. Per EGPC §3, FGS safety availability and mitigation effectiveness are "
        "outside the guideline scope; where an FGS risk reduction is claimed they are evaluated "
        "following ISA-TR84.00.07 (FGS effectiveness = coverage x availability x mitigation effectiveness)"
        + (f" - see section {eff_no}." if project.effectiveness else "; no such claim is made in this study."))
    doc.add_paragraph(
        "Workflow (EGPC §6 Figure 1 / §8.5): hazard identification -> F&G philosophy -> hazard ranking and "
        "performance targets (Annex C) -> design basis -> initial layout -> coverage analysis (built-in volumetric "
        "engine for preliminary verification; Detect3D 3D model for detailed verification) -> optimisation -> report.")

    # ------------------------------------------------------------------ 2 inputs
    H1("Input Documents (EGPC §9.1)")
    plot = str((project.d3d_settings.get("drawing") or {}).get("source") or (project.cad or {}).get("source") or "").replace("\\", "/")
    covered = "input document" in " ".join(project.assumptions).lower()
    _table(doc, ["#", "Required input", "Status"],
           [(i + 1, en, ("Available" + (f" - {os.path.basename(plot)}" if k == "plot" and plot else "")) if info.inputs_available.get(k) or k == "plot" and plot else "NOT AVAILABLE - assumption made" if covered else "NOT AVAILABLE - no assumption yet")
            for i, (k, en, _) in enumerate(R.REQUIRED_INPUTS)], widths=[1, 11, 5])

    # ------------------------------------------------------------------ 3 philosophy
    H1("Fire and Gas Detection Philosophy (EGPC §7, Annex B)")
    tox_on = project.toxic_on()
    phil_rows = [
        ("Fire detection", {"incipient": "Detect incipient fire (early detection)",
                            "developed": "Detect fully developed fire"}[ph.fire_philosophy], ph.fire_actions),
        ("Flammable gas", {"accumulation": "Detect hazardous gas accumulations",
                           "release": "Detect credible releases near sources"}[ph.gas_philosophy], ph.gas_actions),
        ("Toxic gas", {"release": "Detect credible releases near sources",
                       "perimeter": "Perimeter / egress-route detection"}[ph.toxic_philosophy], ph.toxic_actions),
    ][:3 if tox_on else 2]
    _table(doc, ["Hazard", "Philosophy", "Successful FGS mitigation (actions)"], phil_rows, widths=[3, 6, 8])
    _table(doc, ["Parameter", "Value", "Reference"], [
        ("Alarm voting", ph.alarm_voting, "EGPC §8.3.1"),
        ("Executive action voting", ph.action_voting, "EGPC §8.3.1, definition 'Confirmed fire'"),
        ("Coverage target evaluated on", f"{ph.target_voting()} coverage", "ISA B.2.1 / B.3.1"),
        ("Point gas set points", f"{ph.point_alarm_pct:g} % LEL / {ph.point_action_pct:g} % LEL", "EGPC Table A2"),
        ("Open path set points", f"{ph.opgd_alarm_lelm:g} / {ph.opgd_action_lelm:g} LEL.m", "EGPC Table A2"),
        *([("Toxic set points", f"{ph.toxic_alarm_ppm:g} / {ph.toxic_action_ppm:g} ppm", "EGPC §8.3.3")] if tox_on else []),
        ("Graded volume", "; ".join([f"Equipment + {ph.graded_buffer_m:g} m"] + [f"{t}: release sources + {ph.graded_buffer_m:g} m" for h, t in (("fire", "fire"), ("gas", "flammable gas in the open air"))
                          if any(source_basis(project, z, h) for z in project.zones if z.covers(h))]), "EGPC §8.2.2.1; ISA B.5.1" + (", 4.4; EGPC Table B2" if ph.gas_philosophy == "release" else "")),
        ("A*/A acceptance", ">= 80 % (EGPC relaxation)" if ph.apply_egpc_relaxation else "Full target", "EGPC §8.5"),
    ], widths=[5, 6, 6])
    if not tox_on:
        doc.add_paragraph("Toxic gas detection is not part of this study: no toxic component was declared for the fluids of the site.")
    if ph.notes:
        doc.add_paragraph(ph.notes)
    if any(s.fluid for s in project.streams):
        H2("Fluids and process conditions")
        _table(doc, ["Fluid", "Used for", "P (psig)", "P (barg)", "T (°C)", "Flash point (°C)", "Boiling point (°C)"] + (["Toxic component (ppm)"] if tox_on else []),
               [(s.fluid, "Whole site, unless stated otherwise" if i == 0 else s.name, f"{s.pressure_psig:g}", f"{s.pressure_psig / 14.5038:.3g}", f"{s.temp_c:g}",
                 "-" if s.flash_point_c is None else f"{s.flash_point_c:g}", "-" if s.nbp_c is None else f"{s.nbp_c:g}")
                + ((f"{s.tox_gas} {s.h2s_ppm:g}" if s.h2s_ppm > 0 else "-",) if tox_on else ()) for i, s in enumerate(project.streams) if s.fluid], font=7)

    # ------------------------------------------------------------------ 4 detection areas
    H1("Detection Areas / Mapping Zones")
    rows = []
    for z in project.zones:
        rows.append((z.name, z.description, f"{z.x1 - z.x0:g} x {z.y1 - z.y0:g} x {z.ceiling_z - z.floor_z:g}",
                     R.OCCUPANCY[z.occupancy][1].split("/")[0], R.IGNITION[z.ignition][1],
                     R.CONGESTION[z.congestion][1], "Indoor" if z.indoor else "Outdoor",
                     len(project.zone_equipment(z.id))))
    _table(doc, ["Zone", "Description", "L x W x H (m)", "Occupancy", "Ignition", "Congestion", "Env.", "# Eq."],
           rows, font=7)
    H2("Equipment register")
    rows = []
    for e in project.equipment:
        z = project.zone(e.zone_id)
        rows.append((e.tag, z.name if z else "-", e.eq_type, e.fluid, f"{e.pressure_psig:g}", f"{e.temp_c:g}",
                     "-" if e.flash_point_c is None else f"{e.flash_point_c:g}",
                     "-" if e.nbp_c is None else f"{e.nbp_c:g}", *([f"{e.tox_gas or 'H2S'} {e.h2s_ppm:g}" if e.h2s_ppm > 0 else "-"] if tox_on else [])))
    _table(doc, ["Tag", "Zone", "Type", "Fluid", "P (psig)", "T (°C)", "FP (°C)", "NBP (°C)"] + (["Toxic component (ppm)"] if tox_on else []), rows,
           font=7)
    if project.leak_sources:
        H2("Leak sources")
        doc.add_paragraph("Potential release points identified on the layout. Only the confirmed ones are used in the study; the proposed ones wait for the "
                          "decision of the engineer. Welded joints are not considered leak sources.")
        kind_en = {"flange": "Flanged joint", "small_bore": "Small-bore connection", "closure": "Closure",
                   "seal": "Seal", "instrument": "Instrument connection", "other": "Other"}
        _table(doc, ["Tag", "Type", "Description", "X (m)", "Y (m)", "Z (m)", "Fluid", "Status"],
               [(x.tag, kind_en.get(x.kind, x.kind), x.description, f"{x.x:g}", f"{x.y:g}", f"{x.z:g}", x.fluid,
                 "Confirmed" if x.confirmed else "Proposed - to be confirmed") for x in project.leak_sources], font=7)
    zrows = [(z.name, {"all": "Fire & gas", "fire": "Fire only", "gas": "Gas only", "toxic": "Toxic only"}[z.hazards],
              f"({z.x0:g}, {z.y0:g}, {z.floor_z:g}) - ({z.x1:g}, {z.y1:g}, {z.ceiling_z:g})",
              "Zone box minus null-zones" if z.graded_mode == "zone" else graded_words(project, z) if z.hazards != "all" else "; ".join(f"{h}: {graded_words(project, z, h)}" for h in ("fire", "gas", "toxic") if ranks[z.id][h].grade != "N/A") or graded_words(project, z))
             for z in project.zones]
    H2("Mapping zone extents")
    _table(doc, ["Zone", "Type", "Extent (m)", "Graded volume"], zrows, font=7)
    tmp = tempfile.mkdtemp(prefix="fgs_")
    if project.zones:
        figure(save_zones(os.path.join(tmp, "zones.png"), project), "Hazard zones, null-zones and equipment (EGPC §9.2 item 6).")
    if project.null_zones:
        H2("Excluded volumes (null-zones)")
        _table(doc, ["Null-zone", "Parent zone", "Extent (m)", "Justification"],
               [(n.name, (project.zone(n.parent_id).name if project.zone(n.parent_id) else "-"),
                 f"({n.x0:g}, {n.y0:g}, {n.z0:g}) - ({n.x1:g}, {n.y1:g}, {n.z1:g})", n.reason)
                for n in project.null_zones], font=7)

    # ------------------------------------------------------------------ 5 methodology
    H1("Mapping Methodology (EGPC §8)")
    method = {"prescriptive": "Prescriptive (rule-based) - initial design only (EGPC §8.2.1)",
              "volumetric": "Volumetric-based (geographic) method (EGPC §8.2.2; ISA B.1-B.3)",
              "scenario": "Scenario-based method (EGPC §8.2.3; ISA B.4)"}[ph.gas_method]
    doc.add_paragraph(f"Flame detection: geometric (cone of vision) method with obstruction - EGPC §8.1, ISA B.2.")
    doc.add_paragraph(f"Gas detection: {method}.")
    doc.add_paragraph(
        "Geographic coverage is calculated by discretising the graded volume of each zone into a 3D grid. A "
        "design-basis hazard (fire of given radiant heat output, or spherical gas cloud of given diameter) is "
        "postulated at every grid location; the number of detectors able to detect it is counted, considering "
        "field of view, range and line-of-sight obstruction for flame detectors, cloud reach for point detectors and "
        "integrated path concentration (LEL.m) for open-path detectors. Locations are flagged 0, 1 or >= 2 detectors "
        "and summed to 1ooN and 2ooN coverage fractions (ISA B.2.1 / B.3.1 steps 1-7).")
    doc.add_paragraph(
        "Flame detector effective range for the design fire is derived from the vendor's 1 ft² n-heptane baseline "
        f"({R.BASELINE_FIRE_KW:g} kW) as EGPC §8.3.1 asks, by the inverse-square law: R = R_baseline x sqrt(RHO/{R.BASELINE_FIRE_KW:g}), "
        f"but never beyond {range_cap(project):g} x the range the manufacturer has tested{' (' + ph.flame_range_ref.strip() + ')' if ph.flame_range_ref.strip() else ''}. It is "
        "reduced linearly towards the edge of the cone of vision to the vendor off-axis factor.")

    # ------------------------------------------------------------------ 6 targets
    H1("Hazard Ranking and Performance Targets (EGPC Annex C)")
    rows = []
    for z in project.zones:
        zr = ranks[z.id]
        b = zone_basis(project, z)
        for hz in HAZARDS:
            r = zr[hz]
            basis = {"fire": f"{b.fire_rho_kw:g} kW", "gas": f"{b.gas_cloud_m:g} m cloud",
                     "toxic": f"{b.toxic_cloud_m:g} m cloud"}[hz] if r.grade != "N/A" else "-"
            rows.append((z.name, HAZARD_EN[hz], f"{r.rank:g}" if r.grade != "N/A" else "-", r.governing_tag or "-",
                         r.grade + (" (override)" if r.overridden else ""), r.target_text, _pct(r.min_acceptable),
                         basis))
    _table(doc, ["Zone", "Hazard", "Rank", "Governing item", "Grade", "Target", "Min. acceptable", "Design basis"],
           rows, font=7)
    H2("Hazard ranking calculation trace")
    ign = project.d3d_settings.get("ignition_for_gas", True)
    groups = {}  # identical calculations are reported once (e.g. 16 identical wellheads)
    for e in project.equipment:
        z = project.zone(e.zone_id)
        if not z:
            continue
        rr = rank_equipment(e, z, ign, project)
        key = (z.id, e.eq_type, tuple(tuple(rr[hz].trace) for hz in HAZARDS))
        groups.setdefault(key, (z, e.eq_type, rr, []))[3].append(e.tag)
    for (z, eq_type, rr, tags) in groups.values():
        tag_txt = tags[0] if len(tags) == 1 else f"{', '.join(tags)} ({len(tags)} identical items)"
        doc.add_paragraph(f"{tag_txt} - {eq_type} - zone {z.name}", style="Heading 3")
        for hz in HAZARDS:
            pp = doc.add_paragraph()
            pp.add_run(HAZARD_EN[hz] + ": ").bold = True
            pp.add_run(" | ".join(rr[hz].trace)).font.size = Pt(8)

    # ------------------------------------------------------------------ 7 justification
    H1("Design Decisions and Justifications")
    doc.add_paragraph("Each design choice below is traceable to the governing clause of the references.")
    _table(doc, ["Zone", "Topic", "Decision", "Justification", "Reference"],
           [(d.zone or "All", d.topic, d.choice, d.why_en, d.ref) for d in all_decisions(project)],
           widths=[1.8, 3, 3, 7.2, 2.5], font=7)

    # ------------------------------------------------------------------ 8 detectors
    turn(True)
    H1("Detector Schedule and Layout (EGPC §9.2 items 7-8)")
    doc.add_paragraph("Coordinates are in metres in the frame of the study. Azimuth is given in both conventions: counter-clockwise from East (Detect3D before "
                      "2.60, AutoCAD) / clockwise from North (Detect3D 2.60 and later). Tilt is negative below the horizontal.")
    rows = []
    for d in project.detectors:
        z = project.zone(d.zone_id)
        orient = (f"{aim(d)}, tilt {d.tilt_deg:.0f}" if d.kind == "flame" else
                  f"receiver at ({d.x2:.1f}, {d.y2:.1f}, {d.z2:.1f})" if d.kind == "opgd" else "-")
        rows.append((d.tag, R.DETECTOR_SYMBOL.get(d.kind, ""), d.model, z.name if z else "-", f"{d.x:.2f}", f"{d.y:.2f}", f"{d.z:.2f}", orient,
                     set_points(project, d), duty(project, d), ("Existing" if d.existing else "New") + (f". {d.comments}" if d.comments else "")))
    _table(doc, ["Tag", "Symbol", "Model", "Zone", "X", "Y", "Elev.", "Azimuth E / N (deg), tilt", "Set points low / high", "Duty", "Status"], rows, font=7)
    turn(False)
    counts = {}
    for d in project.detectors:
        counts[d.kind] = counts.get(d.kind, 0) + 1
    _table(doc, ["Detector type", "Quantity"], [(R.DETECTOR_KINDS[k], v) for k, v in counts.items()], widths=[8, 3])
    for hz, nm in (("fire", "Flame"), ("gas", "Flammable gas"), ("toxic", "Toxic gas")):
        if any(z.covers(hz) for z in project.zones) and any(d.kind in {"fire": ("flame",), "gas": ("point_gas", "opgd"), "toxic": ("toxic",)}[hz] for d in project.detectors):
            figure(save_layout(os.path.join(tmp, f"layout_{hz}.png"), project, f"{nm} detector layout", hz), f"{nm} detector layout"
                   + (" (the sectors show the aim, not the range)." if hz == "fire" else "."))
    if any(d.kind == "flame" for d in project.detectors):
        figure(save_layout(os.path.join(tmp, "range.png"), project, "Flame detector range for the design fire", "fire", "range"),
               "Detection range of the flame detectors for the design-basis fire, without obstructions.")

    # ------------------------------------------------------------------ 9 coverage results
    H1("Coverage Results and Verification against Targets")
    rows = []
    maps = []
    n_tot = sum(1 for z in project.zones for hz in HAZARDS if ranks[z.id][hz].grade != "N/A")
    done = 0
    for z in project.zones:
        for hz in HAZARDS:
            r = ranks[z.id][hz]
            if r.grade == "N/A":
                continue
            done += 1
            if progress:
                progress(int(80 * done / max(n_tot, 1)))
            d3 = results_for(project, z.id, hz, False)
            if include_builtin_maps:
                cr = result(project, z, hz)
                val, for_info = achieved(project, cr), bool(scenario_state(project, z, hz))
                rows.append((z.name, HAZARD_EN[hz], "Suite (preliminary)", _pct(cr.f0), _pct(cr.f1), _pct(cr.f2),
                             _pct(cr.cov_1oon), _pct(cr.cov_2oon), r.target_text,
                             "for information" if for_info else verdict(val, r.target, r.min_acceptable, r.strict)))
                img = save_zone_map(os.path.join(tmp, f"{z.id}_{hz}.png"), project, z, cr, hz,
                                    f"{z.name} - {HAZARD_EN[hz]} coverage (worst level, graded volume)")
                maps.append((img, f"{z.name} - {HAZARD_EN[hz]}: 1ooN {cr.cov_1oon:.0%}, 2ooN {cr.cov_2oon:.0%}"))
            if scenario_state(project, z, hz):
                sr = scenario_result(project, z, hz)
                val = None if sr is None else sr[1] if ph.two_oo_n() else sr[0]
                rows.append((z.name, HAZARD_EN[hz], "Scenarios (entered)" if sr else "Scenarios (missing or out of date)", _pct(sr and 1 - sr[0]), "-", _pct(sr and sr[1]), _pct(sr and sr[0]),
                             _pct(sr and sr[1]), r.target_text, verdict(val, r.target, r.min_acceptable, r.strict)))
            for x in d3:
                one = x.one_oo_n()
                two = x.cov_2plus
                val = two if ph.two_oo_n() else one
                src = (f"Detect3D {x.d3d_version}".strip() + (f" - {x.d3d_zone}" if x.d3d_zone else f" ({x.method})")
                       + (f", grade {x.grade} row" if x.grade else ""))
                rows.append((z.name, HAZARD_EN[hz], src, _pct(x.cov_0), _pct(x.cov_1),
                             _pct(x.cov_2plus), _pct(one), _pct(two), r.target_text,
                             "OUT OF DATE" if stale(project, x) else "for information" if scenario_result(project, z, hz) else verdict(val, r.target, r.min_acceptable, r.strict)))
    _table(doc, ["Zone", "Hazard", "Source", "0 det.", "1 det.", "2+ det.", "1ooN", "2ooN", "Target", "Result"],
           rows, font=7)
    doc.add_paragraph("PASS = target achieved; MARGINAL = below target but >= EGPC §8.5 minimum acceptable 80 % "
                      "(A*/A only); FAIL = layout to be modified (add / re-aim / relocate detectors) and re-verified."
                      + (" OUT OF DATE = the zone, the detectors, the solids or the target size changed after this Detect3D result was "
                         "imported; it does not count until Detect3D is run again." if any(stale(project, x) for x in project.d3d_results) else ""))
    gas_rows = [(z, hz, result(project, z, hz)) for z in project.zones for hz in ("fire", "gas", "toxic") if include_builtin_maps and ranks[z.id][hz].grade != "N/A"]
    if gas_rows:
        from . import wind as WD
        H2("Basis of the number and the places of the detectors")
        doc.add_paragraph("Each factor below enters the calculation. A welded pipe is no release source by itself; where the volume is graded round the sources, it "
                          "follows the flanged joints, valves, seals, equipment and other sources that were confirmed or drawn. The completeness of that list is for the engineer to confirm.")
        for z, hz, cr in gas_rows:
            _table(doc, [f"{z.name} - {HAZARD_EN[hz]}", "Value", "Reference"], [(f["en"], f["value_en"], f["ref"]) for f in WD.factors(project, z, hz)], widths=[4, 9, 4], font=7)
        winds = [(z, hz, w) for z, hz, _cr in gas_rows if (w := WD.coverage(project, z, hz))]
        if winds:
            H2("Release sources in the wind (screening)")
            s_ = WD.settings(project)
            doc.add_paragraph("Every source is taken in 16 wind directions and in calm (ISA B.4.2, B.5.2; EGPC 8.2.3). In wind the design cloud stands half a cloud downwind of its source; in "
                              "calm round it, or in front of an opening that has a direction. This is a geometric screening with the design cloud, not a dispersion calculation; "
                              + ("the coverage in the wind has to reach the target as well. " if s_["use"] == "target" else "it decides between places and is no acceptance figure of its own. ")
                              + (f"Wind data: {str((project.philosophy.wind or {}).get('ref') or '').strip() or 'entered by the engineer, source not stated'}." if s_["given"]
                                 else "The wind direction is not known yet: all directions count alike."))
            _table(doc, ["Zone", "Hazard", "Cases", "1ooN", "2ooN", "Weakest, wind from"],
                   [(z.name, HAZARD_EN[hz], w["n"], _pct(w["one"]), _pct(w["two"]), ", ".join(f"{k} {v:.0%}" for k, v in sorted(w["by_wind"].items(), key=lambda q: q[1])[:3])) for z, hz, w in winds], font=7)
            _table(doc, ["Zone", "Release source", "Seen by 1", f"Seen by {winds[0][2]['k']}"],
                   [(z.name, k, _pct(w["by_source_one"][k]), _pct(v)) for z, hz, w in winds for k, v in w["by_source"].items()], font=7)
        parts = [(z, hz, i, q) for z, hz, cr in gas_rows for i, q in enumerate(WD.sub_zones(project, z, hz, cr), 1)]
        if len(parts) > 1:
            H2("Sub-zones")
            doc.add_paragraph("Sources whose graded volumes touch form one sub-zone (EGPC 8.2.2.1). The coverage of each is given, so that the average of the zone hides no gap.")
            _table(doc, ["Zone", "Sub-zone", "Sources", "1ooN", "2ooN", "Target"],
                   [(z.name, i, ", ".join(q["names"]), _pct(q["one"]), _pct(q["two"]), ranks[z.id][hz].target_text) for z, hz, i, q in parts], font=7)
    if not project.d3d_targets and project.leak_sources and any(d.kind == "flame" for d in project.detectors):
        from .coverage import leak_source_visibility
        vis = leak_source_visibility(project)
        H2("Leak-source visibility (screening)")
        ns = sum(1 for _, v in vis if v)
        doc.add_paragraph(f"Screening check with the built-in engine: {ns} of {len(vis)} leak sources are seen by at "
                          "least one flame detector (point 0.5 m above the source). To be confirmed with Detect3D "
                          "cone targets.")
        _table(doc, ["Leak source", "Seen by", "Result"],
               [(s_.tag, ", ".join(v) or "-", "PASS" if v else "FAIL") for s_, v in vis], widths=[5, 8, 3], font=7)
    if project.d3d_targets:
        from .d3d_native import targets_summary
        H2("Target visibility (Detect3D targets)")
        seen, tot = targets_summary(project.d3d_targets)
        doc.add_paragraph(
            f"Detect3D targets were placed at the identified leak sources. {seen} of {tot} targets are seen by at "
            "least one detector" + (" - every leak source is within the field of view of the detection system."
                                    if seen == tot else "; the remaining targets are not seen by any detector."))
        _table(doc, ["Target", "Detector type", "Seen by", "Not seen by", "Result"],
               [(t.name, "Flame" if t.family == "flame" else "Gas", ", ".join(t.seen_by) or "-",
                 ", ".join(t.not_seen_by) or "-", "PASS" if t.n_seen else "FAIL") for t in project.d3d_targets],
               widths=[4.5, 2.2, 4, 4, 2], font=7)
    if maps:
        H2("Coverage maps")
    for img, cap in maps:
        figure(img, cap, 15)
    shots = [(q.get("path", ""), q.get("caption", "")) if isinstance(q, dict) else q if isinstance(q, (list, tuple)) else (q, "") for q in extra_images or []]
    shots = [q for q in shots if q[0] and os.path.exists(q[0])]
    if shots:
        H2("Detect3D output")
    for img, cap in shots:
        figure(img, cap or os.path.basename(img), 15)

    if project.scenarios:
        from .coverage import scenario_coverage
        H2("Scenario coverage (ISA B.4)")
        for z in project.zones:
          for hz in ("gas", "toxic"):
            sc = scenarios_of(project, z, hz)
            if not sc:
                continue
            _table(doc, ["Scenario", "Frequency (/yr)", "Conditional prob.", "1ooN", "2ooN"],
                   [(s.name, f"{s.frequency:.2e}", f"{s.weight:.3g}", "Yes" if s.detected_1oon else "No",
                     "Yes" if s.detected_2oon else "No") for s in sc], font=7)
            doc.add_paragraph(f"{z.name}, {HAZARD_EN[hz].lower()}: frequency-weighted scenario coverage 1ooN = "
                              f"{_pct(scenario_coverage(sc, '1ooN'))}, 2ooN = {_pct(scenario_coverage(sc, '2ooN'))}.")

    # ------------------------------------------------------------------ 10 effectiveness
    if project.effectiveness:
        H1("FGS Effectiveness (ISA-TR84.00.07 §4.6.9-4.6.11)")
        for c in project.effectiveness:
            z = project.zone(c.zone_id)
            cov = case_coverage(project, c)
            er = evaluate(c, cov, study_arch(project))
            known = er.meets is not None
            doc.add_heading(f"{z.name if z else '-'} - {HAZARD_EN.get(c.hazard, c.hazard)}", 2)
            _table(doc, ["Parameter", "Value"], [
                ("Function type", c.function_type),
                ("Consequence reduced", c.consequence.strip() or "not stated"),
                ("Unmitigated frequency", f"{er.unmitigated:.2e} /yr" + (" = " + " x ".join(f"{v:g}" for v in (c.f_leak, c.f_sources, c.f_ignition, c.f_presence) if v is not None)
                                                                        if c.f_leak else "") + f" - source: {c.freq_basis.strip() or 'not stated'}"),
                ("Tolerable frequency", f"{c.tolerable_freq:.2e} /yr"),
                ("Required RRF / effectiveness", f"{er.required_rrf:.1f} / {er.required_eff:.1%}"),
                ("Detector coverage", "not known" if not known else f"{er.coverage:.1%} - " + (
                    f"typed, source: {c.coverage_ref.strip() or 'not stated'}; the mapping gives {_pct(case_coverage(project, replace(c, use_mapping_coverage=True)))}"
                    if er.coverage_from == "typed" else "from the scenarios of this study" if scenario_state(project, z, c.hazard) else "from the mapping of this study")),
                ("Coverage this risk needs", "-" if er.needed_cov is None else "more than 100 %: not reachable" if er.needed_cov > 1 else f"{er.needed_cov:.1%}"),
                ("PFDavg sensor / logic / final", f"{er.pfd_sensor:.2e} / {er.pfd_logic:.2e} / {er.pfd_final:.2e}"),
                ("FGS safety availability", f"{er.availability:.2%} - confirmed by: {c.availability_ref.strip() or 'not stated'}"),
                ("Mitigation effectiveness", f"{er.mitigation:.0%}" + (f" - {MITIGATION[c.mitigation_cat]}" if c.mitigation_cat in MITIGATION else "")
                 + (f" - {c.mitigation_basis.strip()}" if c.mitigation_basis.strip() else "") + (f" - confirmed by: {c.mitigation_ref.strip() or 'not stated'}" if c.function_type == "mitigative" else "")),
                ("FGS effectiveness", f"{er.effectiveness:.1%}" if known else "not known"),
                ("Achieved RRF", f"{er.rrf:.1f}" if known else "not known"),
                ("Mitigated frequency", f"{er.mitigated_freq:.2e} /yr" if known else "not known"),
                ("Response time", "not stated" if er.response_s is None else f"{er.response_s:g} s" + ("" if c.response_known() or not c.t_allowed else " so far, not all parts are given") + (f", allowed {c.t_allowed:g} s" if c.t_allowed else ", allowed time not stated")),
                ("Result", {"PASS": "PASS", "FAIL": "FAIL"}.get(er.result) or f"OPEN - no verdict: {er.todo[0][0]}"),
            ], widths=[6, 10])
            if known:
                _table(doc, ["Event tree branch", "Probability", "Outcome"],
                       [(b[0], f"{b[1]:.4f}", b[2]) for b in er.branches], widths=[9, 3, 4])
            for n in er.notes:
                doc.add_paragraph(n, style="List Bullet")
            miss = er.todo[1:] if er.result == "OPEN" else er.todo
            if miss:
                doc.add_paragraph("Still to be stated for this function: " + "; ".join(t[0] for t in miss) + ".")
        doc.add_heading("Performance requirements of the functions", 2)
        doc.add_paragraph("Input to the safety requirements specification (ISA-TR84.00.07 §4.6.7, §4.6.11).")
        _table(doc, list(REQ_HEAD), requirement_rows(project), font=7)

    # ------------------------------------------------------------------ 11 assumptions
    H1("Assumptions")
    base_assumptions = [
        "Gas clouds are uniform-concentration spheres (EGPC §8.2.2.1); concentration "
        f"{project.d3d_settings.get('cloud_conc_lel', 1.0):g} LFL used for open-path integration.",
        "Flame detector sensitivity is binary; RHO scaling by inverse-square law from the 1 ft² n-heptane baseline, limited to "
        f"{range_cap(project):g} x the tested range of the manufacturer.",
        "Hazards are not postulated inside solid equipment volumes; equipment and obstructions block line of sight.",
        "Heat and smoke detectors are designed prescriptively and are not mapped (EGPC Annex A.2).",
        "Ultrasonic gas leak detectors are outside the mapping scope (EGPC Annex A.3).",
        "Built-in engine results are preliminary; final verification is performed in Detect3D on the 60 % / 90 % "
        "3D model (ISA §5.2).",
    ]
    for a in base_assumptions + list(project.assumptions):
        doc.add_paragraph(a, style="List Bullet")

    # ------------------------------------------------------------------ ISA check
    H1("ISA-TR84.00.07 Compliance Check")
    doc.add_paragraph("The requirements are given in the words of this program; the clause numbers refer to ISA-TR84.00.07-2018, which is guidance and not a mandatory standard.")
    chk = isa_rows(project, summary_rows(project))
    _table(doc, ["Clause", "Requirement", "State", "How it is met, or what is open"], chk, widths=[3, 6, 2, 6], font=7)

    # ------------------------------------------------------------------ 12 software
    H1("Software and Calculations")
    used = any(True for _ in project.d3d_results) or bool(project.d3d_targets)
    _table(doc, ["Software", "Use"], [
        (f"{APP_NAME} v{__version__}", "Philosophy, hazard ranking (EGPC Annex C), design basis, preliminary "
                                       "volumetric coverage, greedy optimisation, FGS effectiveness, Detect3D data "
                                       "exchange and reporting."),
        ("Detect3D (Insight Numerics)" + (" " + "/".join(sorted({x.d3d_version for x in project.d3d_results if x.d3d_version})) if used else ""),
         "3D flame and gas mapping on the project CAD model: coverage results and targets entered in this study." if used else
         "Planned for the verification of this layout; no Detect3D result is part of this revision."),
    ], widths=[5, 12])
    doc.add_paragraph(f"Computational grid resolution: {project.grid_res_m:g} m.")

    doc.add_paragraph("Values of the program without a clause of the standard behind them. They are typical figures: check them against the MSDS, the "
                      "vendor data sheets and the company specifications.")
    _table(doc, ["Program assumption", "Value", "Check against"], R.program_assumptions(project), widths=[7, 6, 4])

    # ------------------------------------------------------------------ 13 references
    H1("References")
    for i, ref in enumerate(R.REFERENCES, 1):
        doc.add_paragraph(f"[{i}] {ref}")
    _fill_contents(doc, toc)
    doc.save(path)
    if progress:
        progress(100)
    return path


def export_register_xlsx(project: Project, path: str) -> str:
    """All study tables in one Excel register (for review / audit)."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "Targets"
    ws.append(["Zone", "Hazard", "Rank", "Governing item", "Grade", "Target", "Min acceptable"])
    for z in project.zones:
        zr = rank_zone(project, z)
        for hz in HAZARDS:
            r = zr[hz]
            ws.append([z.name, HAZARD_EN[hz], r.rank, r.governing_tag, r.grade, r.target, r.min_acceptable])
    ws = wb.create_sheet("Decisions")
    ws.append(["Zone", "Topic", "Decision", "Justification", "Reference"])
    for d in all_decisions(project):
        ws.append([d.zone or "All", d.topic, d.choice, d.why_en, d.ref])
    ws = wb.create_sheet("Detectors")
    ws.append(["Tag", "Kind", "Model", "Zone", "X (m)", "Y (m)", "Elev. (m)", "Azimuth CCW from E", "Azimuth CW from N", "Tilt", "X2", "Y2", "Z2",
               "Set points low / high", "Duty", "Status", "Comments"])
    for d in project.detectors:
        z = project.zone(d.zone_id)
        fl, op = d.kind == "flame", d.kind == "opgd"
        ws.append([d.tag, R.DETECTOR_KINDS.get(d.kind, d.kind), d.model, z.name if z else "", d.x, d.y, d.z, d.pan_deg % 360 if fl else None,
                   (90 - d.pan_deg) % 360 if fl else None, d.tilt_deg if fl else None, *((d.x2, d.y2, d.z2) if op else (None,) * 3),
                   set_points(project, d), duty(project, d), "Existing" if d.existing else "New", d.comments])
    ws = wb.create_sheet("Coverage")
    ws.append(["Zone", "Hazard", "Grade", "Target", "Source", f"Coverage {project.philosophy.target_voting()}", "Min acceptable", "Result"])
    rows = summary_rows(project)
    for q in rows:
        ws.append([q[0], HAZARD_EN[q[1]], *q[2:]])
    ws = wb.create_sheet("Leak sources")
    ws.append(["Tag", "Type", "Description", "X (m)", "Y (m)", "Elev. (m)", "Zone", "Status"])
    for q in project.leak_sources:
        z = project.zone(q.zone_id)
        ws.append([q.tag, q.kind, q.description, q.x, q.y, q.z, z.name if z else "", "Confirmed" if q.confirmed else "Proposed - to be confirmed"])
    ws = wb.create_sheet("Open points")
    ws.append(["#", "Open point"])
    for i, q in enumerate(open_points(project, rows), 1):
        ws.append([i, q["en"]])
    for ws in wb:
        for c in ws[1]:
            c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F3864")
        ws.freeze_panes = "A2"
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = min(60, max(len(str(c.value or "")) for c in col) + 3)
    wb.save(path)
    return path
