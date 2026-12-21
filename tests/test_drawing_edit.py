"""Drawing edits on the server side: merge, locked layers, atomic save, Box Points, drawing -> study copy."""
import json
import urllib.request

import pytest

from fgsuite.core import cad_convert as K, surface_graph as SG
from fgsuite.web import server
from fgsuite.web.study import Study

SQ = lambda x, y, w=2.0, h=2.0: [[x, y], [x + w, y], [x + w, y + h], [x, y + h]]  # noqa: E731


def area(p):
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(p, p[1:] + p[:1]))) / 2


def item(i, **kw):
    return K.Item(**{"id": i, "name": i, "kind": "prism", "cls": "equipment", "z0": 0.0, "z1": 2.0, **kw})


def session(*items):
    s = K.Session(source="x.dxf", name="x")
    s.items = list(items)
    K.resolve_relations(s)
    return s


def test_union_shared_edge_overlap_and_apart():
    r = SG.union([SQ(0, 0), SQ(2, 0)])
    assert len(r) == 1 and area(r[0]) == pytest.approx(8, abs=1e-6)
    r = SG.union([SQ(0, 0), SQ(1, 1)])
    assert len(r) == 1 and area(r[0]) == pytest.approx(7, abs=1e-6)
    assert len(SG.union([SQ(0, 0), SQ(5, 5)])) == 2


def test_merge_keeps_first_and_moves_children():
    s = session(item("A", pts=SQ(0, 0)), item("B", pts=SQ(2, 0), z1=3.0), item("C", pts=SQ(2.5, .5, .5, .5), parent="B", mode="stack"))
    K.merge_items(s, {"A", "B"})
    a = s.items[0]
    assert [i.id for i in s.items] == ["A", "C"] and area(a.pts) == pytest.approx(8, abs=1e-6) and a.z1 == 3.0
    assert s.items[1].parent == "A" and s.items[1].z0 == pytest.approx(3.0)
    with pytest.raises(ValueError):
        K.merge_items(session(item("A", pts=SQ(0, 0)), item("B", pts=SQ(9, 9))), {"A", "B"})


def test_item_rows_are_the_exported_rows():
    s = session(item("A", pts=SQ(0, 0)), item("V", kind="vcyl", x=5, y=5, r=1), item("L", pts=[[0, 5], [3, 5], [3, 6], [1, 6], [1, 8], [0, 8]]),
                item("P", kind="run", cls="pipe", od=.2, z=1, path=[[0, 9, 1], [4, 9, 1], [4, 12, 1]]))
    rows = [r for r in K.box_rows(s)[1:] if len(r) > 1]
    one = [K.item_rows(s, i) for i in s.items]
    assert [r for a, _ in one for r in a] + [r for _, b in one for r in b] == rows


@pytest.fixture()
def web(tmp_path):
    import os
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "ui"))
    import make_dxf
    dxf = str(tmp_path / "s.dxf")
    make_dxf.make(dxf)
    srv, st, url = server.serve(8960, str(tmp_path / "w"), open_browser=False, block=False)

    def call(path, body=None):
        r = urllib.request.Request(url + path, None if body is None else json.dumps(body).encode())
        return json.loads(urllib.request.urlopen(r, timeout=60).read())
    call("api/open", {"path": dxf})
    yield call, st
    srv.shutdown()
    srv.server_close()


def test_atomic_save_and_locked_layers(web):
    call, st = web
    call("api/items", {"items": [{"id": "A", "kind": "prism", "cls": "slab", "name": "A", "pts": SQ(0, 0), "z0": 0, "z1": 1}],
                       "leaks": [{"x": 1, "y": 1, "z": 1, "tag": "L1", "kind": "flange", "confirmed": True}],
                       "zones": [{"id": "z", "name": "Z", "x0": 0, "y0": 0, "x1": 5, "y1": 5}], "levels": []})
    s = call("api/state")
    assert [len(s[k]) for k in ("items", "leaks", "zones")] == [1, 1, 1]
    r = call("api/box?id=A")["rows"]
    assert r
    call("api/settings", {"locked": ["WALLS"]})
    assert call("api/state")["locked"] == ["WALLS"]


def test_study_copy_keeps_ids_and_engineer_edits(tmp_path):
    class D:
        s = session(item("A", pts=SQ(0, 0)), item("P", kind="run", cls="pipe", od=.2, z=1, path=[[0, 9, 1], [4, 9, 1]]))
    D.s.leaks = [K.Leak(x=1, y=1, z=1, tag="L1", kind="flange", confirmed=True), K.Leak(x=2, y=1, z=1, tag="L2", kind="flange", confirmed=True)]
    D.s.zones = [{"id": "z", "name": "Z", "x0": 0, "y0": 0, "x1": 5, "y1": 5}]
    st = Study(str(tmp_path))
    st.drawing_state = D
    st.from_drawing(D.s, {})
    p = st.p
    ids = [p.obstacles[0].id, p.pipe_runs[0].id, p.leak_sources[0].id]
    p.leak_sources[0].fluid, p.pipe_runs[0].include, p.zones[0].name = "Methane", False, "Mine"
    del p.leak_sources[1]
    assert not st.drawing_link()["changed"]
    D.s.items[0].z1 = 7.0
    D.s.zones[0]["x1"] = 8.0
    assert st.drawing_link()["changed"]
    st.from_drawing(D.s, {"auto": True})
    st.from_drawing(D.s, {"auto": True})
    assert ids == [p.obstacles[0].id, p.pipe_runs[0].id, p.leak_sources[0].id]
    assert p.obstacles[0].z1 == 7.0 and p.zones[0].x1 == 8.0 and p.zones[0].name == "Mine"
    assert p.leak_sources[0].fluid == "Methane" and not p.pipe_runs[0].include
    assert len(p.leak_sources) == 1  # deleted in the study: an automatic copy does not bring it back
    assert not st.drawing_link()["changed"]
    st.from_drawing(D.s, {})  # the button brings everything
    assert len(p.leak_sources) == 2


def test_selftest_of_the_exe_passes_from_source(tmp_path):
    from fgsuite.app import selftest
    assert not selftest(str(tmp_path))
