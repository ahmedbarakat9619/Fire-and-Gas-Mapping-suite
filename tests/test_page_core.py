"""The page core (command stack, tool states, polyline, numbers) runs in node, without a browser."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from fgsuite.core import numbers as N
from fgsuite.web.page import PAGE
from fgsuite.web.page_core import JS_CORE

LENGTHS = ["2500mm", "2.5m", "2,5 m", "8ft", "12in", "8'6\"", "8' 6\"", "-3'6\"", "1/2\"", "1-1/2\"", "3.2+0.45", "2500mm+1.2",
           "2*(1.5+0.5)", "10/4", "3 500 mm", "1,234.5", "1.234,5", "٢٫٥", "٢٥٠٠مم", "-2.5", "+.5", "2m-50cm", "2m*3m", "4/2m",
           "", "abc", "2..5..", "1/0", "(2", "2)", "3**2", "2 m 3", "12", "6m/2", "−1.5", "2×3", "9÷3", "1.5 م"]
PLAIN = ["45", "22,5", "360/8", "2*3+1", "2m", "x", "", "-90", "4m/2m"]


def _val(f, t):
    try:
        return f(t)
    except ValueError:
        return None


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_page_core_in_node(tmp_path):
    (tmp_path / "core.js").write_text(JS_CORE, encoding="utf8")
    cases = {"length": [[t, _val(N.parse_length, t)] for t in LENGTHS], "plain": [[t, _val(N.parse_number, t)] for t in PLAIN]}
    (tmp_path / "n.json").write_text(json.dumps(cases), encoding="utf8")
    r = subprocess.run(["node", str(Path(__file__).parent / "ui" / "core_test.js"), str(tmp_path / "core.js"),
                        str(tmp_path / "n.json")], capture_output=True, text=True, encoding="utf8", timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_page_script_parses(tmp_path):
    js = PAGE.split("<script>", 1)[1].rsplit("</script>", 1)[0]
    (tmp_path / "page.js").write_text(js, encoding="utf8")
    r = subprocess.run(["node", "--check", str(tmp_path / "page.js")], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr[-800:]
