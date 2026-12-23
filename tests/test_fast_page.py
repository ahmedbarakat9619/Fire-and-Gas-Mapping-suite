"""The quick ways between page and server: edits travel alone, the session is written beside the work, connections stay open, and
the vectorised trace graph gives the same graph for the same drawing."""
import http.client
import json
import os
import threading

import ezdxf
import numpy as np
import pytest

from fgsuite.core import cad_convert as K
from fgsuite.core import surface_graph as SG
from fgsuite.web import server as SV


@pytest.fixture()
def st(tmp_path):
    doc = ezdxf.new("R2018", setup=True)
    doc.header["$INSUNITS"] = 6
    m = doc.modelspace()
    m.add_lwpolyline([(0, 0), (10, 0), (10, 8), (0, 8)], close=True, dxfattribs={"layer": "EQUIP"})
    m.add_circle((20, 4), 2, dxfattribs={"layer": "EQUIP"})
    doc.saveas(tmp_path / "a.dxf")
    s = SV.State(str(tmp_path / "w"))
    s.open(str(tmp_path / "a.dxf"))
    s.s.items = [K.Item.from_dict({"id": f"E{i}", "kind": "prism", "cls": "building", "name": f"B{i}", "pts": [[0, i], [1, i], [1, i + 1], [0, i + 1]], "z0": 0, "z1": 2}) for i in range(5)]
    s.autosave()
    yield s
    s.flush()


def part(st, ids, order=None, base=None, **kw):
    src = {i.id: K.asdict(i) for i in st.s.items}
    return {"delta": True, "base": st.rev if base is None else base, "order": order or [i.id for i in st.s.items],
            "items": [{**src[i], **kw} for i in ids], "leaks": [], "zones": []}


def test_one_edit_sends_and_returns_one_item(st):
    r = st.take_edits(part(st, ["E2"], z1=5.0))
    assert r["delta"] and [i["id"] for i in r["items"]] == ["E2"] and st.s.items[2].z1 == 5 and r["rev"] == st.rev
    r = st.take_edits(part(st, [], order=["E4", "E2", "E0"]))
    assert [i.id for i in st.s.items] == ["E4", "E2", "E0"] and not r["items"], "removed and in the order of the page"


def test_what_follows_from_an_edit_comes_back_too(st):
    st.s.items[1].parent, st.s.items[1].mode = "E0", "stack"
    K.resolve_relations(st.s)
    before = st.s.items[1].z0
    r = st.take_edits(part(st, ["E0"], z1=3.5))
    assert st.s.items[1].z0 == 3.5 != before and {i["id"] for i in r["items"]} == {"E0", "E1"}


def test_a_page_that_is_behind_sends_all(st):
    for d in (part(st, ["E1"], base=st.rev - 1, z1=9), part(st, ["E1"], order=["E1", "E1"], z1=9), part(st, ["E1"], order=["E1", "E77"], z1=9)):
        assert st.take_edits(d) == {"resend": True}
    assert st.s.items[1].z1 == 2


def test_the_session_is_written_beside_the_work_and_never_half(st, monkeypatch):
    real, gate, seen = K.Session.write, threading.Event(), []

    def slow(path, data):
        gate.wait(5)
        seen.append(len(data["items"]))
        return real(path, data)
    monkeypatch.setattr(K.Session, "write", staticmethod(slow))
    for n in (4, 3, 2):
        st.take_edits(part(st, [], order=[f"E{i}" for i in range(n)]))       # returns while the disk is still busy
    gate.set()
    st.flush()
    assert seen[-1] == 2 and len(seen) < 4, "the last state is written, those in between need not be"
    f = os.path.join(st.out_dir, "a_session.json")
    assert len(K.Session.load(f).items) == 2 and not [x for x in os.listdir(st.out_dir) if x.endswith(".tmp")]


def test_a_full_disk_is_said(st, monkeypatch):
    def full(path, data):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(K.Session, "write", staticmethod(full))
    st.autosave()
    st.flush()
    with pytest.raises(OSError):
        st.autosave()


def test_one_connection_serves_many_requests(st, tmp_path):
    srv = SV.serve(18000 + os.getpid() % 900, str(tmp_path / "w2"), open_browser=False, block=False)[0]
    try:
        c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=10)
        for _ in range(3):
            c.request("GET", "/api/version")
            a = c.getresponse()
            assert a.status == 200 and a.read() and not a.will_close
            sock = c.sock
        c.request("GET", "/api/version")
        c.getresponse().read()
        assert c.sock is sock
        c.request("POST", "/api/nothing", body=json.dumps({"x": "y" * 5000}))        # its body is not read by the answer
        a = c.getresponse()
        a.read()
        c.request("GET", "/api/version")
        a = c.getresponse()
        assert a.status == 200 and b"{" in a.read()
    finally:
        srv.shutdown()
        srv.server_close()


def test_nearest_pairs_are_all_found():
    rng = np.random.default_rng(3)
    a = rng.uniform(0, 5, (400, 2))
    i, j = SG._point_grid(a, .3, -1.0, -1.0).near(a[:50], .3)
    d = np.linalg.norm(a[:50, None] - a[None], axis=2)
    want = {(p, q) for p, q in zip(*np.nonzero(d <= .3))}
    assert want <= set(zip(i.tolist(), j.tolist()))
