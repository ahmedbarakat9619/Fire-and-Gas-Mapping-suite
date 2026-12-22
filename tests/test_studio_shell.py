"""What the studio interface needs from the engine and the server: connected runs, the Box Point table, life cycle."""
import json
import os
import subprocess
import sys
import time
import urllib.request

from fgsuite.core.cad_convert import Item
from fgsuite.core.cad_select import connected_items

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _run(i, path, od=0.2191, **k):
    return Item(id=i, kind="run", cls="pipe", name=i, od=od, path=[list(p) for p in path], **k)


def _items():
    return [_run("P1", [(0, 0, 1), (10, 0, 1)]), _run("P2", [(10, 0, 1), (10, 8, 1)]),          # end to end
            _run("P3", [(5, 0, 1), (5, -4, 1)], od=0.0603),                                       # a branch
            _run("P4", [(0, 0, 3), (10, 0, 3)]),                                                  # same plan, other level
            _run("P5", [(20, 0, 1), (30, 0, 1)]),                                                 # far away
            Item(id="V1", kind="valve", cls="valve", name="V1", x=10, y=4, z=1, od=0.2191)]


def test_connected_run():
    got = set(connected_items(_items(), ["P1"]))
    assert got == {"P1", "P2", "P3", "V1"}
    assert set(connected_items(_items(), ["P5"])) == {"P5"}
    assert connected_items(_items(), ["none"]) == []


def _call(url, p, d=None):
    r = urllib.request.Request(url + p, data=None if d is None else json.dumps(d).encode(), method="GET" if d is None else "POST")
    return json.loads(urllib.request.urlopen(r, timeout=20).read())


def test_box_table_run_selection_and_port_in_use(tmp_path):
    sys.path.insert(0, os.path.join(ROOT, "tests", "ui"))
    import make_dxf
    from fgsuite.web.server import serve
    dxf = str(tmp_path / "رسم المحطة.dxf")
    make_dxf.make(dxf, 0)
    a, _, u1 = serve(port=8841, workdir=str(tmp_path / "شغل ١"), open_browser=False, block=False)
    b, _, u2 = serve(port=int(u1.rsplit(":", 1)[1].strip("/")), workdir=str(tmp_path / "two"), open_browser=False, block=False)
    try:
        assert u1 != u2  # the port was taken, the next free one is used
        assert _call(u2, "api/version")["version"]
        s = _call(u1, "api/open", {"path": dxf})
        assert s["open"] and s["name"] == "رسم المحطة"
        from dataclasses import asdict
        its = [asdict(i) for i in _items()] + [asdict(Item(id="B1", kind="prism", cls="equipment", name="B1", z0=0, z1=2,
                                                           pts=[[1, 1], [4, 1], [4, 3], [1, 3]]))]
        its.append({**its[-1], "id": "C1", "candidate": True})
        _call(u1, "api/items", {"items": its, "leaks": [], "zones": [], "levels": []})
        rows = _call(u1, "api/box")["rows"]
        ids = {r[0] for r in rows}
        assert "B1" in ids and "P1" in ids and "C1" not in ids  # a proposal has no Box Point rows
        one = _call(u1, "api/box?id=B1")["rows"]
        assert [r[1:] for r in rows if r[0] == "B1"] == one
        r = _call(u1, "api/select", {"how": "run", "ids": ["P1"]})
        assert set(r["ids"]) == {"P1", "P2", "P3", "V1"}
    finally:
        for s in (a, b):
            s.shutdown()
            s.server_close()


def test_start_and_clean_shutdown_in_an_arabic_folder(tmp_path):
    """As on a Windows console with a Western code page: it starts, serves, and leaves no lock and no process."""
    wd = tmp_path / "مجلد العمل"
    env = {**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONUNBUFFERED": "1", "PYTHONPATH": ROOT}
    p = subprocess.Popen([sys.executable, os.path.join(ROOT, "run_fgsuite.py"), "--web", "--port", "8861", "--no-browser", "--workdir", str(wd)],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
    try:
        lock = wd / "_server.json"
        for _ in range(100):
            if lock.exists() or p.poll() is not None:
                break
            time.sleep(0.2)
        assert p.poll() is None, p.stdout.read().decode("cp1252", "replace")
        time.sleep(0.3)
        url = json.loads(lock.read_text(encoding="utf8"))["url"]
        assert b"<canvas" in urllib.request.urlopen(url + "draw", timeout=10).read()
        _call(url, "api/shutdown", {})
        assert p.wait(timeout=15) == 0
        assert not lock.exists()
    finally:
        if p.poll() is None:
            p.kill()
        p.stdout.close()


def test_pages_ask_nothing_from_outside():
    """Offline: no address of another host in the pages, except XML name spaces and links the user clicks."""
    import re
    from fgsuite.web.app_page import APP_PAGE
    from fgsuite.web.page import PAGE
    for page in (PAGE, APP_PAGE):
        assert not re.search(r"""(?:src|href)=["'](?:https?:)?//|@import|url\(["']?https?:""", page)
        assert not [u for u in re.findall(r"""https?://[^\s"'`<)]+""", page) if "w3.org" not in u and "127.0.0.1" not in u]


def test_every_page_module_is_in_the_exe():
    spec = open(os.path.join(ROOT, "fgsuite.spec"), encoding="utf8").read()
    web = os.path.join(ROOT, "fgsuite", "web")
    for f in os.listdir(web):
        if f.endswith(".py") and not f.startswith("__"):
            assert f"fgsuite.web.{f[:-3]}" in spec, f
