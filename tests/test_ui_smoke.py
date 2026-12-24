"""Headless UI smoke test: every page refreshes without error on the demo project (and on a project using the new
CAD / leak-source / null-zone / template features)."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide6.QtWidgets import QApplication, QMessageBox
except Exception:  # noqa: BLE001 - no Qt runtime available
    pytest.skip("Qt not available", allow_module_level=True)


@pytest.fixture(scope="module")
def app():
    import matplotlib
    matplotlib.use("QtAgg")
    a = QApplication.instance() or QApplication([])
    errors = []
    QMessageBox.critical = staticmethod(lambda *x, **k: errors.append(x[2] if len(x) > 2 else x))
    QMessageBox.information = staticmethod(lambda *x, **k: None)
    QMessageBox.warning = staticmethod(lambda *x, **k: None)
    a._errors = errors
    return a


def _visit(app, project):
    from fgsuite.ui.main_window import MainWindow
    w = MainWindow()
    w._set_project(project)
    for i in range(len(w.pages)):
        w.goto(i)
        app.processEvents()
    w.pages[7].calc()
    w._dirty = False
    w.close()
    assert not app._errors, app._errors


def test_all_pages_demo(app):
    from fgsuite.core.examples import well_bay_demo
    _visit(app, well_bay_demo())


def test_all_pages_new_features(app, tmp_path):
    from fgsuite.core.model import Detector, NullZone, TargetResult

    from .test_cad import _drawing
    from .test_report_template import _template
    from .test_zone_rules import _plot
    from fgsuite.core.cad import CadSettings
    p, fz, gz = _plot("Propane")
    p.null_zones.append(NullZone(name="N1", parent_id=gz.id, x0=6, y0=0, z0=0, x1=10, y1=10, z1=1.5))
    p.detectors = [Detector(tag="FD", kind="flame", zone_id=fz.id, x=0.2, y=0.2, z=3, pan_deg=45, tilt_deg=-15),
                   Detector(tag="OP", kind="opgd", x=0.5, y=3, z=0.5, x2=9.5, y2=3, z2=0.5)]
    p.d3d_targets = [TargetResult(name="T1", seen_by=["FD"])]
    p.d3d_settings["d3d_version"] = "2.54"
    p.cad = CadSettings(source=str(_drawing(tmp_path / "d.dxf")), units="mm", window=[99000, 49000, 121000, 81000],
                        origin_x=100000, origin_y=50000).to_dict()
    p.d3d_settings["report_template"] = {"path": _template(tmp_path), "mapping": [], "remove": [], "cover": "",
                                         "offset": 1}
    _visit(app, p)


def test_the_classic_pages_give_no_verdict_the_study_does_not_have(app):
    from fgsuite.core.effectiveness import case_coverage
    from fgsuite.core.examples import well_bay_demo
    from fgsuite.core.integrity import store
    from fgsuite.core.model import Detect3DResult
    from fgsuite.ui.main_window import MainWindow
    w = MainWindow()
    p = well_bay_demo()
    w._set_project(p)
    page, c = w.pages[9], p.effectiveness[0]
    c.use_mapping_coverage = True
    store(p, [Detect3DResult(zone_id=c.zone_id, hazard=c.hazard, cov_0=.01, cov_1=.01, cov_2plus=.98)])
    assert page._cov_for(c) == (.98, "Detect3D")
    p.detectors = [d for d in p.detectors if d.kind != "toxic"]
    assert page._cov_for(c)[0] == case_coverage(p, c) == 0
    w.pages[8]._compare(False)
    assert "✔" not in w.pages[8].advice.text()
    p.philosophy.gas_method = "scenario"
    assert page._cov_for(c)[0] is None
    page.refresh()
    w._dirty = False
    w.close()
