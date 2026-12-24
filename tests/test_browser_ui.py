"""Real-browser audit of the drawing tool (skipped where node / Playwright / Chromium is not installed)."""
import os
import shutil
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "ui"))


def _ready():
    if not shutil.which("node"):
        return False
    r = subprocess.run(["node", "-e", "const p=require('playwright');process.exit(require('fs').existsSync("
                                      "p.chromium.executablePath())?0:1)"], capture_output=True)
    return r.returncode == 0


needs_browser = pytest.mark.skipif(not _ready(), reason="node + playwright + chromium are needed")


def test_page_script_is_valid_javascript(tmp_path):
    if not shutil.which("node"):
        pytest.skip("node is needed")
    import re
    from fgsuite.web.app_page import APP_PAGE
    from fgsuite.web.page import PAGE
    for n, page in (("draw", PAGE), ("app", APP_PAGE)):
        assert "/*JS_" not in page
        for k, js in enumerate(re.findall(r"<script>(.*?)</script>", page, re.S)):
            f = tmp_path / f"{n}{k}.js"
            f.write_text(js, encoding="utf8")
            r = subprocess.run(["node", "--check", str(f)], capture_output=True, text=True)
            assert r.returncode == 0, r.stderr


@needs_browser
@pytest.mark.parametrize("part,scale,size", [("trace", 1, (1440, 860)), ("draw", 1.5, (1440, 860)),
                                             ("edit", 2, (1440, 860)), ("three", 1, (1440, 860)),
                                             ("nogl", 1, (1366, 768)), ("ui", 1, (1366, 768)),
                                             ("ui", 2, (1920, 1080)), ("app", 1, (1440, 860)),
                                             ("cad", 1, (1440, 860)), ("cad", 2, (1920, 1080)),
                                             ("pick", 1.25, (1440, 860)), ("lib", 1, (1440, 860)), ("lib", 2, (1920, 1080)), ("big", 1.75, (1440, 860)),
                                             ("work", 1, (1440, 900)), ("matrix", 1, (1366, 768)), ("matrix", 1.5, (1280, 720)),
                                             ("matrix", 2, (1440, 900)), ("perf", 1, (1440, 900)), ("move", 1, (1440, 900)), ("fuzz", 7, (1300, 800)),
                                             ("hand", 1, (1440, 900)), ("layout", 1, (1440, 900)), ("flow", 1, (1440, 900)), ("link", 1, (1440, 900)), ("simple", 1, (1366, 768)), ("solid", 1, (1440, 900)), ("gallery", 1.5, (1280, 720))])
def test_browser_audit(tmp_path, part, scale, size):
    import make_dxf
    from fgsuite.web import server
    dxf = str(tmp_path / "synthetic.dxf")
    make_dxf.make(dxf, 20500 if part in ("big", "perf") else 0)
    srv, st, url = server.serve(int(os.environ.get("FGS_TEST_PORT", 8900)), str(tmp_path / "work"), open_browser=False, block=False)
    try:
        r = subprocess.run(["node", os.path.join(HERE, "ui", "study.js" if part in ("hand", "layout", "flow", "link", "gallery", "simple", "solid") else "studio.js" if part in ("work", "matrix", "perf", "move") else "fuzz.js" if part == "fuzz" else "audit.js"), url, dxf, "7" if part == "fuzz" else part, str(scale), *map(str, size),
                            os.environ.get("FGS_SHOTS", "")], capture_output=True, text=True, timeout=300)
        print(r.stdout)
        assert r.returncode == 0, "\n".join(x for x in r.stdout.splitlines() if not x.startswith("OK")) + r.stderr
    finally:
        srv.shutdown()
        srv.server_close()


@needs_browser
def test_item_from_selected_drawing_lines(tmp_path):
    """Window left to right / right to left, then vessel, loading arm, tanks and pipe from the selected lines."""
    import make_group
    from fgsuite.web import server
    dxf = str(tmp_path / "group.dxf")
    make_group.make(dxf)
    srv, st, url = server.serve(int(os.environ.get("FGS_TEST_PORT", 8900)) + 1, str(tmp_path / "work"), open_browser=False, block=False)
    try:
        r = subprocess.run(["node", os.path.join(HERE, "ui", "make.js"), url, dxf, os.environ.get("FGS_SHOTS", "")], capture_output=True, text=True, timeout=300)
        print(r.stdout)
        assert r.returncode == 0, "\n".join(x for x in r.stdout.splitlines() if not x.startswith("OK")) + r.stderr
    finally:
        srv.shutdown()
        srv.server_close()


@needs_browser
def test_recognition_of_a_huge_drawing(tmp_path, monkeypatch):
    """It asks for the part on the screen, tells how far it is, and Cancel changes nothing."""
    import time

    import ezdxf
    from fgsuite.web import server
    doc = ezdxf.new("R2018", setup=True)
    doc.header["$INSUNITS"] = 6
    m = doc.modelspace()
    for i in range(900):
        x, y = 14 * (i % 30), 3 * (i // 30)
        for s in (-.11, .11):
            m.add_line((x, y + s), (x + 10, y + s), dxfattribs={"layer": "PIPING"})
    dxf = str(tmp_path / "many.dxf")
    doc.saveas(dxf)
    slow = server.State.report
    monkeypatch.setattr(server.State, "report", lambda self, *a: (time.sleep(.12), slow(self, *a)))     # as slow as a huge one
    srv, st, url = server.serve(int(os.environ.get("FGS_TEST_PORT", 8900)) + 1, str(tmp_path / "work"), open_browser=False, block=False)
    try:
        r = subprocess.run(["node", os.path.join(HERE, "ui", "long.js"), url, dxf, "100", os.environ.get("FGS_SHOTS", "")], capture_output=True, text=True, timeout=300)
        print(r.stdout)
        assert r.returncode == 0, "\n".join(x for x in r.stdout.splitlines() if not x.startswith("OK")) + r.stderr
    finally:
        srv.shutdown()
        srv.server_close()


@needs_browser
def test_the_isa_check_and_the_effectiveness_step(tmp_path):
    from fgsuite.web import server
    srv, _st, url = server.serve(0, str(tmp_path), open_browser=False, block=False)
    try:
        r = subprocess.run(["node", os.path.join(HERE, "ui", "isa.js"), url], capture_output=True, text=True, timeout=180)
        assert r.returncode == 0 and "ALL OK" in r.stdout, r.stdout[-3000:] + r.stderr[-1500:]
    finally:
        srv.shutdown()
        srv.server_close()
