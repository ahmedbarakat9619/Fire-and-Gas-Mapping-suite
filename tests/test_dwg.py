"""DWG in and out. The programs that know DWG are not on the test machine, so they are played by a stand-in whose "DWG" is a
DXF behind the DWG mark: what is tested is everything around them (scripts, arguments, folders, caching, checks, messages)."""
import os
import re

import ezdxf
import pytest

from fgsuite.core import cad as C
from fgsuite.core import dwg as DW
from fgsuite.web import server as SV

MARK = b"AC1032" + b"\0" * 20


def enc(src, dst):
    with open(src, "rb") as a, open(dst, "wb") as b:
        d = a.read()
        d = d[len(MARK):] if d.startswith(MARK) else d
        b.write(d if dst.lower().endswith(".dxf") else MARK + d)


class Fake:
    """accoreconsole and ODAFileConverter as far as the suite uses them."""

    def __init__(self, broken=()):
        self.calls, self.broken = [], set(broken)

    def __call__(self, args, cwd):
        self.calls.append(args)
        assert all(str(a).isascii() for a in args)
        if args[0] == "oda":
            _e, a, b, ver, kind, rec, audit, flt = args
            assert (ver, rec, audit) == ("ACAD2018", "0", "1") and flt in ("*.DXF", "*.DWG")
            for f in os.listdir(a):
                enc(os.path.join(a, f), os.path.join(b, os.path.splitext(f)[0] + "." + kind.lower()))
            return
        lines = open(args[args.index("/s") + 1], encoding="ascii").read().split("\n")
        assert lines[-3:] == ["_.QUIT", "_Y", ""]
        q = [ln.strip('"') for ln in lines if ln.startswith('"')]
        src = args[args.index("/i") + 1] if "/i" in args else q[0]
        way = lines[0]
        if way in self.broken:
            if way == "_.DXFIN":                     # nothing came in, and the empty drawing was saved without a word
                doc = ezdxf.new("R2018")
                doc.saveas(q[-1] + ".dxf")
                enc(q[-1] + ".dxf", q[-1])
            return
        enc(src, q[-1])


@pytest.fixture()
def drawing(tmp_path):
    d = tmp_path / "رسومات المشروع"
    d.mkdir()
    doc = ezdxf.new("R2018", setup=True)
    doc.header["$INSUNITS"] = 6
    for i in range(6):
        doc.modelspace().add_line((0, i), (20, i), dxfattribs={"layer": "PIPE"})
    doc.modelspace().add_polyline2d([(0, 0), (5, 0), (5, 5)])
    f = d / "محطة 1.dxf"
    doc.saveas(f)
    enc(str(f), str(d / "Plant 2.dwg"))
    return d


@pytest.fixture()
def use(monkeypatch, tmp_path):
    monkeypatch.setattr(DW.tempfile, "tempdir", str(tmp_path / "t"))
    (tmp_path / "t").mkdir()

    def go(*kinds, broken=()):
        f = Fake(broken)
        monkeypatch.setattr(DW, "_FOUND", [(k, k, k.upper()) for k in kinds])
        monkeypatch.setattr(DW, "_run", f)
        return f
    return go


@pytest.mark.parametrize("kind", ["console", "oda"])
def test_a_dwg_is_read_like_its_dxf(drawing, use, kind):
    f = use(kind)
    p = str(drawing / "Plant 2.dwg")
    assert len(C.read(p).modelspace()) == 7
    n = len(f.calls)
    C.read(p)
    assert len(f.calls) == n, "the copy is made once"
    os.utime(p, (1, 1))
    C.read(p)
    assert len(f.calls) == n + 1, "and again after the DWG was saved"
    assert open(p, "rb").read().startswith(MARK), "the drawing itself is not touched"


def test_dwg_beside_every_dxf(drawing, use):
    use("console")
    p = str(drawing / "محطة 1.dxf")
    r = DW.beside([p, p, str(drawing / "none.dxf")])
    assert r["files"] == [p[:-4] + ".dwg"] and not r["errors"]
    assert open(r["files"][0], "rb").read(6) == b"AC1032"


def test_an_empty_dwg_is_never_handed_over(drawing, use):
    f = use("console", broken=["_.DXFIN"])
    out = DW.convert(str(drawing / "محطة 1.dxf"), str(drawing / "a.dwg"))
    assert DW._count(str(drawing / "محطة 1.dxf")) == 7
    assert b"PIPE" in open(out, "rb").read(), "the second way was used"
    assert any("/i" in c and c[c.index("/i") + 1].endswith(".dxf") for c in f.calls)
    use("console", broken=["_.DXFIN", "_.SAVEAS"])
    with pytest.raises(DW.Failed):
        DW.convert(str(drawing / "محطة 1.dxf"), str(drawing / "b.dwg"))
    assert not (drawing / "b.dwg").exists()


def test_the_next_program_is_tried(drawing, use):
    f = use("console", "oda", broken=["_.DXFOUT", "_.SAVEAS"])
    assert len(C.read(str(drawing / "Plant 2.dwg")).modelspace()) == 7
    assert [c[0] for c in f.calls] == ["console", "console", "oda"]


def test_no_program_is_said_in_both_languages(drawing, use):
    use()
    with pytest.raises(DW.NoConverter) as e:
        C.read(str(drawing / "Plant 2.dwg"))
    said = SV._say(e.value)
    assert "ODA File Converter" in said["error"] and "ODA File Converter" in said["error_ar"]
    r = DW.beside([str(drawing / "محطة 1.dxf")])
    assert not r["files"] and re.search("[ء-ي]", r["errors"][0]["ar"]) and r["by"] == ""


def test_the_search_finds_nothing_or_a_program():
    old = DW._FOUND
    try:
        assert all(len(c) == 3 for c in DW.converters(again=True))
    finally:
        DW._FOUND = old


def test_server_opens_a_dwg_and_continues_the_work_of_its_dxf(drawing, use, tmp_path):
    use("oda")
    st = SV.State(str(tmp_path / "w"))
    a = str(drawing / "Hall.dxf")
    os.replace(drawing / "محطة 1.dxf", a)
    st.open(a)
    st.out_dir = st.default_out()
    from fgsuite.core.cad_convert import Item
    st.s.items.append(Item(id="E1", kind="pipe", cls="pipe", name="P1", x1=0, y1=0, x2=5, y2=0, z=1, od=.2))
    st.autosave()
    st.flush()
    enc(a, a[:-4] + ".dwg")
    st.open(a[:-4] + ".dwg")
    assert [i.id for i in st.s.items] == ["E1"] and st.s.source.endswith("Hall.dwg") and st.s.settings["source"] == st.s.source
    r = st.make_dwg([a, "/etc/passwd"])
    assert not r["files"], "only files that the suite wrote"
    st.study.folders.add(str(drawing))
    assert not st.make_dwg([a])["files"], "never over the drawing of the user"
    enc(a, str(drawing / "Hall_2D_local.dxf"))
    assert st.make_dwg([str(drawing / "Hall_2D_local.dxf")])["files"] == [str(drawing / "Hall_2D_local.dwg")]
