"""Application entry point.

Usage:
  FG_Mapping_Suite.exe                 start the app (one window: study + drawing tool; local, offline)
  FG_Mapping_Suite.exe project.fgs     start the app and open a study
  FG_Mapping_Suite.exe --classic [fgs] the previous desktop (Qt) interface
  FG_Mapping_Suite.exe --web [DXF]     the app in the default browser (server stays until Close)
  FG_Mapping_Suite.exe --selftest DIR  headless check: build demo study, Detect3D hand-over and report in DIR
                                       (exit code 0 = OK); used by CI to validate the frozen EXE.
"""
import os
import sys


def selftest(out_dir: str) -> int:
    os.makedirs(out_dir, exist_ok=True)
    import matplotlib
    matplotlib.use("Agg")
    from .core.coverage import compute, scenario_coverage
    from .core.detect3d import DET_FIELDS, export_handover, guess_mapping, import_detectors, read_table
    from .core.examples import well_bay_demo
    from .core.ranking import rank_zone
    from .core.report import build_report, export_register_xlsx
    p = well_bay_demo()
    assert rank_zone(p, p.zones[0])["fire"].grade == "B"
    assert abs(scenario_coverage(p.scenarios) - 0.359) < 0.01
    c = compute(p, p.zones[0], "fire")
    assert c.n_points > 0
    hp = export_handover(p, os.path.join(out_dir, "handover.xlsx"))
    hdr, rows = read_table(hp, "Detectors")
    assert len(import_detectors(p, rows, guess_mapping(hdr, DET_FIELDS))) == len(p.detectors)
    build_report(p, os.path.join(out_dir, "report.docx"))
    export_register_xlsx(p, os.path.join(out_dir, "register.xlsx"))
    p.save(os.path.join(out_dir, "demo.fgs"))
    _selftest_new_features(out_dir)
    with open(os.path.join(out_dir, "selftest.ok"), "w") as fh:
        fh.write("OK")
    return 0


def _selftest_new_features(out_dir: str):
    """Synthetic end-to-end run of the CAD -> 3D -> Detect3D -> template report chain (no project data)."""
    import ezdxf
    from docx import Document
    from openpyxl import Workbook

    from .core import cad as C, cad_export as X, d3d_native as N, d3d_setup, model3d as M3, piping as PP
    from .core import report_content as RC, report_template as RT
    from .core.model import Detector, LeakSource, Project, Zone
    # drawing in mm, declared as metres
    doc = ezdxf.new("R2018")
    doc.header["$INSUNITS"] = 6
    m = doc.modelspace()
    for y in (9000 - 161.95, 9000 + 161.95):
        m.add_line((2000, y), (7700, y))
        m.add_line((8300, y), (14000, y))
    m.add_circle((10500, 9000), 60)
    m.add_text("CL EL 1162").set_placement((3000, 9600))
    dxf = os.path.join(out_dir, "drawing.dxf")
    doc.saveas(dxf)
    p = Project()
    p.cad = C.CadSettings(source=dxf, units=C.inspect(C.read(dxf)).suggested_units, window=[0, 0, 20000, 20000]).to_dict()
    assert p.cad["units"] == "mm"
    C.clean_to_local(C.read(dxf), C.CadSettings.from_dict(p.cad), os.path.join(out_dir, "local.dxf"))
    info = M3.from_recognition(p, PP.recognise_project(p))
    assert p.pipe_runs and info["default_z"] == 1.162
    M3.write_3d_dxf(p, os.path.join(out_dir, "model3d.dxf"))
    p.zones = [Zone(name="Fire Zone", x0=0, y0=0, x1=16, y1=16, ceiling_z=2.5, hazards="fire", graded_mode="zone"),
               Zone(name="Gas Zone", x0=0, y0=0, x1=16, y1=16, ceiling_z=1.5, hazards="gas", graded_mode="zone")]
    p.leak_sources = [LeakSource(tag="SB-01", kind="small_bore", x=10.5, y=9.0, z=1.2, fluid="Propane")]
    p.detectors = [Detector(tag="FD-01", kind="flame", x=0.3, y=0.3, z=3.5, pan_deg=45, tilt_deg=-15)]
    # native Detect3D exports (v2.54 layout)
    def wb(name, title, sheets):
        w = Workbook()
        ws = w.active
        ws.title = "Cover Sheet"
        for r in ([title], ["Project : ", "Selftest"], ["D3D Version :", "Version 2.54 (64-bit)"]):
            ws.append(r)
        for sn, rows in sheets:
            s2 = w.create_sheet(sn)
            for r in rows:
                s2.append(r)
        path = os.path.join(out_dir, name)
        w.save(path)
        return path
    hdr = ["Fire Zone", "Zero (0ooN)", "1 or more (≥ 1ooN)", "2 or more (≥ 2ooN)", "3 or more (≥ 3ooN)"]
    files = [wb("cov.xlsx", "Fire Zone Coverage", [("Flame Coverage by Risk Grade", [[None, *hdr],
                                                                                   [None, "Fire Zone", 0.2, 0.8, 0, 0]])]),
             wb("tgt.xlsx", "Target Data", [("Target Data", [[None, "Flame Detectors", "SB-01"],
                                                             [None, "FD-01", "YES"]])])]
    s = N.scan(files, p)
    N.apply(p, s)
    assert p.d3d_results and N.targets_summary(p.d3d_targets) == (1, 1)
    assert any(r[1] == "Target" for r in d3d_setup.items(p))
    # company template
    t = Document()
    t.add_paragraph("COMPANY NAME")
    t.add_paragraph("OLD TITLE")
    t.add_heading("OLD BODY", 1)
    t.add_paragraph("old body text " * 10)
    tpl = os.path.join(out_dir, "template.docx")
    t.save(tpl)
    RT.build(tpl, RC.blocks(p), os.path.join(out_dir, "template_report.docx"),
             RT.TemplateOptions(mapping=[("OLD TITLE", "FIRE & GAS MAPPING STUDY")], two_pass=False))
    p.cad["origin_x"] = 1000.0
    X.export_detectors(p, os.path.join(out_dir, "detectors.dxf"))
    # DXF -> Detect3D converter (web tool engine) on the same drawing
    from .core import cad_convert as KV
    from .web import server as _web  # noqa: F401 - make sure the web tool is inside the frozen EXE
    _selftest_app(out_dir)
    _selftest_dialog(out_dir)
    _selftest_outside(out_dir)
    sv = KV.open_drawing(dxf)
    KV.recognise(sv)
    assert KV.export_all(sv, os.path.join(out_dir, "converter"))["ok"]
    # surface tracing: loose lines with a 30 mm gap -> pick inside -> stacked surfaces -> 3D DXF
    from .core import surface_graph as SGR
    from .core import numbers as _nm, occlusion as _oc  # noqa: F401
    from .web import page_3d as _p3, page_draw as _pd, page_js as _pj, page_shell as _ps, page_ui as _pu, page_view as _pv, page_ws as _pw  # noqa: F401
    from .core import edit_ops as _eo, geom_ops as _go, spatial as _sp, trace_ops as _to, type_registry as _tr  # noqa: F401
    from .web import geo_api as _ga, page_cad as _pc, page_core as _pk  # noqa: F401
    # asset library: every type builds, the presets file is inside the EXE, an export of library items passes its checks
    from .core import asset_library as _al, assets as _as, presets as _pr, recognise_map as _rm  # noqa: F401
    from .web import lib_api as _la, page_lib as _pl  # noqa: F401
    assert len(_tr.REGISTRY.catalog()) > 90 and len(_pr.catalog(out_dir)) >= 15
    sa = KV.open_drawing(dxf)
    for n, key in enumerate(("tank", "pump", "column", "v_esdv")):
        sa.items += _as.create(key, {}, x=20.0 + 15 * n, y=40.0)
    _la.adopt(sa, sa.items)
    ra = KV.export_all(sa, os.path.join(out_dir, "library"))
    assert ra["ok"], ra.get("checks")
    d2 = ezdxf.new("R2018")
    d2.header["$INSUNITS"] = 4
    m2 = d2.modelspace()
    for a, b in (((0, 0), (10000, 0)), ((10000, 0), (10000, 6000)), ((10000, 6000), (0, 6000)), ((0, 6000), (0, 0)),
                 ((2000, 2000), (4000, 2000)), ((4000, 2000), (4000, 3000)), ((4000, 3000), (3030, 3000)),
                 ((3000, 3000), (2000, 3000)), ((2000, 3000), (2000, 2000))):
        m2.add_line(a, b)
    dxf2 = os.path.join(out_dir, "trace.dxf")
    d2.saveas(dxf2)
    st = KV.open_drawing(dxf2)
    g = KV.build_trace_graph(st)
    slab, plinth = g.pick(1.0, 1.0), g.pick(3.0, 2.5)
    assert abs(slab["area"] - 60.0) < 0.6 and abs(plinth["area"] - 2.0) < 0.02 and plinth["closures"]
    st.items = [KV.Item(id="SL1", kind="prism", cls="slab", name="SL1", pts=slab["pts"], z0=0, z1=0.2),
                KV.Item(id="EQ1", kind="prism", cls="equipment", name="EQ1", pts=plinth["pts"], z0=0, z1=1.0,
                        parent="SL1", mode="stack")]
    KV.resolve_relations(st)
    assert abs(st.items[1].z0 - 0.2) < 1e-9 and abs(st.items[1].z1 - 1.2) < 1e-9
    assert len(SGR.split_polygon(slab["pts"], (5, -1), (5, 7))) == 2
    r3 = KV.write_3d(st, os.path.join(out_dir, "trace_3d.dxf"))
    assert r3["ok"] and r3["faces"] == 6 + 6, r3


def _selftest_outside(out_dir):
    """A program started from the EXE must not load the libraries of the EXE. What Windows does without and with ``outside.clean`` goes into a file."""
    import subprocess

    from .core import dwg, outside
    if os.name != "nt" or not outside.own_folder():
        return
    dll = next(f for f in sorted(os.listdir(outside.own_folder())) if f.lower().startswith("python3") and len(f) > 11 and f.lower().endswith(".dll"))
    ps = ("$t = Add-Type -PassThru -Name K -Namespace W -MemberDefinition '[DllImport(\"kernel32\", CharSet=CharSet.Unicode)] public static extern IntPtr LoadLibraryW(string n);"
          " [DllImport(\"kernel32\", CharSet=CharSet.Unicode)] public static extern int GetModuleFileNameW(IntPtr h, System.Text.StringBuilder b, int n);';"
          f" $h = $t::LoadLibraryW('{dll}'); $b = New-Object Text.StringBuilder 600; if ($h -ne 0) {{ [void]$t::GetModuleFileNameW($h, $b, 600) }}; 'loaded from [' + $b + ']'")
    f = os.path.join(out_dir, "outside.ps1")
    with open(f, "w", encoding="ascii") as fh:
        fh.write(ps)
    args = ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", f]
    raw = subprocess.run(args, capture_output=True, text=True, stdin=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW, timeout=120, check=False)
    w = os.path.join(out_dir, "outside")
    os.makedirs(w, exist_ok=True)
    own = dwg._run(args, w)
    with open(os.path.join(out_dir, "outside.txt"), "w", encoding="utf8") as fh:
        fh.write(f"own folder: {outside.own_folder()}\nbefore: {raw.stdout.strip()} {raw.stderr.strip()[:300]}\nnow: {own}\n")
    assert "loaded from" in own and "_MEI" not in own, own


def _selftest_dialog(out_dir):
    """The Windows folder dialog up to the moment it would appear."""
    from fgsuite.web import native
    if native.IS_WIN:
        assert native._folder_new("Folder", out_dir, show=False) == ""


def _selftest_app(out_dir):
    """The unified web app: pages render, the study API answers (demo -> coverage -> exports -> report)."""
    from .web import study as SY
    from .web.app_page import APP_PAGE
    from .web.page import PAGE
    assert "WSX.layout" in APP_PAGE and "surface" in PAGE.lower()
    st = SY.Study(os.path.join(out_dir, "app"))
    SY.handle(st, None, "POST", "/study/demo", {})
    p = st.p
    s = SY.handle(st, None, "POST", "/study/project", {"project": p.to_dict()})
    assert s["derived"]["ranking"][p.zones[0].id]["fire"]["grade"] == "B"
    c = SY.handle(st, None, "POST", "/study/coverage", {"zone": p.zones[0].id, "hazard": "fire"})
    assert c["n_points"] > 0 and len(c["cells"]) == c["nx"] * c["ny"]
    assert os.path.isfile(SY.handle(st, None, "POST", "/study/d3d/export", {"what": "handover"})["file"])
    assert os.path.isfile(SY.handle(st, None, "POST", "/study/report/register", {})["file"])


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--web":
        from .web.server import main as web_main
        return web_main(sys.argv[2:])
    if len(sys.argv) == 1 or (sys.argv[1] != "--classic" and not sys.argv[1].startswith("--selftest")):
        from .web.server import main as web_main
        args = ["--app"]
        if len(sys.argv) > 1 and sys.argv[1].lower().endswith((".fgs", ".json")):
            args += ["--project", sys.argv[1]]
        elif len(sys.argv) > 1 and sys.argv[1].lower().endswith((".dxf", ".dwg")):
            args += [sys.argv[1]]
        return web_main(args)
    if sys.argv[1] == "--classic":
        del sys.argv[1]
    if len(sys.argv) > 2 and sys.argv[1] == "--selftest":
        try:
            sys.exit(selftest(sys.argv[2]))
        except Exception:
            import traceback
            with open(os.path.join(sys.argv[2], "selftest.err"), "w", encoding="utf8") as fh:
                fh.write(traceback.format_exc())
            sys.exit(1)

    import matplotlib
    matplotlib.use("QtAgg")
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QFont, QIcon
    from PySide6.QtWidgets import QApplication

    from .ui.main_window import MainWindow
    from .ui.theme import QSS

    app = QApplication(sys.argv)
    app.setApplicationName("F&G Mapping Suite")
    app.setLayoutDirection(Qt.RightToLeft)
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    icon = os.path.join(base, "assets", "icon.png")
    if os.path.exists(icon):
        app.setWindowIcon(QIcon(icon))
    f = QFont("Segoe UI")
    f.setPointSizeF(10)
    app.setFont(f)
    app.setStyleSheet(QSS)
    w = MainWindow()
    w.show()
    if len(sys.argv) > 1 and sys.argv[1].lower().endswith((".fgs", ".json")):
        from .core.model import Project
        try:
            w._set_project(Project.load(sys.argv[1]), sys.argv[1])
        except Exception:
            pass
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
