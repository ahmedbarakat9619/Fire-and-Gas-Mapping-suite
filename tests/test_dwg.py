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
            assert (ver, rec, audit) == ("ACAD2018", "0", "1") and os.listdir(a) == [flt]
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
    f = use("console", "oda", broken=["_.DXFOUT", "_.SAVEAS", "_.SAVEAS DXF P N V 2018 16 "])
    assert len(C.read(str(drawing / "Plant 2.dwg")).modelspace()) == 7
    assert [c[0] for c in f.calls] == ["console"] * 3 + ["oda"]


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


# ---------------------------------------------------------------- nothing blank, nothing left open
def test_a_program_that_saves_a_blank_drawing_is_not_believed(drawing, use, monkeypatch):
    f = use("console", "oda")
    inner = f.__call__

    def blank(args, cwd):                              # the console could not open the file and went on with a new drawing
        if args[0] == "console":
            f.calls.append(args)
            out = ([ln.strip('"') for ln in open(args[-1], encoding="ascii").read().split("\n") if ln.startswith('"')] or [os.path.join(cwd, "source.dxf")])[-1]
            doc = ezdxf.new("R2018")
            doc.layout("Layout1").add_viewport((5, 5), (10, 10), (0, 0), 10)
            return doc.saveas(out)
        return inner(args, cwd)
    monkeypatch.setattr(DW, "_run", blank)
    assert len(C.read(str(drawing / "Plant 2.dwg")).modelspace()) == 7 and f.calls[-1][0] == "oda"
    monkeypatch.setattr(DW, "_FOUND", [("console", "console", "AutoCAD 2021")])
    os.utime(drawing / "Plant 2.dwg", (5, 5))
    with pytest.raises(DW.Failed) as e:
        C.read(str(drawing / "Plant 2.dwg"))
    assert "nothing drawn" in str(e.value) and "AutoCAD 2021" in e.value.ar
    log = open(DW.log_file(), encoding="utf8").read()
    assert "blank" in log and "AC1032" in log and "Plant" not in log


def test_a_program_that_is_too_old_is_not_started(drawing, use, monkeypatch):
    f = use("console")
    monkeypatch.setattr(DW, "_FOUND", [("console", "console", "AutoCAD 2016")])
    with pytest.raises(DW.Failed) as e:
        C.read(str(drawing / "Plant 2.dwg"))
    assert not f.calls and "AutoCAD 2018" in str(e.value) and "AutoCAD 2016" in e.value.ar


def test_a_file_that_is_no_dwg_is_said_at_once(drawing, use):
    f = use("console")
    (drawing / "x.dwg").write_bytes(b"PK not a drawing")
    with pytest.raises(DW.Failed) as e:
        C.read(str(drawing / "x.dwg"))
    assert not f.calls and "damaged" in str(e.value)


def test_half_a_file_is_no_result(tmp_path):
    ezdxf.new("R2018").saveas(tmp_path / "a.dxf")
    t = (tmp_path / "a.dxf").read_bytes()
    (tmp_path / "b.dxf").write_bytes(t[:len(t) // 2])
    assert DW._good(str(tmp_path / "a.dxf")) and not DW._good(str(tmp_path / "b.dxf"))


def test_autocad_itself_is_only_started_when_asked(drawing, use, monkeypatch):
    use()
    ran = []
    monkeypatch.setattr(DW, "_FOUND", [("com", "powershell", "AutoCAD 2021")])
    monkeypatch.setattr(DW, "_run", lambda args, cwd: ran.append(args) or "")
    p = str(drawing / "محطة 1.dxf")
    assert DW.available() == "" and DW.on_request() == "AutoCAD 2021"
    assert DW.beside([p])["errors"] and not ran
    DW.beside([p], asked=True)
    assert len(ran) == 1


STAGE = r"""
$log = '%LOG%'; $script:procs = @(%BEFORE%); $script:busy = 3; $script:open = 1
function Say($t) { Add-Content -LiteralPath $log -Value $t }
function Get-Process { param($Name, $Id, $ErrorAction) if ($Id) { return @($script:procs | Where-Object { $Id -contains $_ }) }; return @($script:procs | ForEach-Object { [pscustomobject]@{ Id = $_ } }) }
function Get-CimInstance { param($ClassName, $Filter, $ErrorAction) return [pscustomobject]@{ CommandLine = 'acad.exe /Automation' } }
function Stop-Process { param($Id, [switch]$Force, $ErrorAction) if ($script:procs -contains $Id) { Say ('killed ' + $Id) } }
function Start-Sleep { param($Milliseconds) }
function New-Object { param($ComObject)
  if (%STARTS%) { $script:procs += 77 }
  $docs = [pscustomobject]@{}
  $docs | Add-Member ScriptProperty Count { $script:open }
  $docs | Add-Member ScriptMethod Item { param($i) $x = [pscustomobject]@{}; $x | Add-Member ScriptMethod Close { param($s) $script:open -= 1; Say 'closed' }; $x }
  $docs | Add-Member ScriptMethod Open { param($p, $ro)
    if ($script:busy -gt 0) { $script:busy -= 1; throw 'turned away (HRESULT: 0x80010001)' }
    $script:open += 1; Say ('open ' + $ro)
    $d = [pscustomobject]@{}; $d | Add-Member ScriptMethod SaveAs { param($q, $f) if ($f -eq 65) { throw 'format' }; Say ('saved ' + $f); if (-not %SAVES%) { throw 'no' }; [IO.File]::Copy('%SRC2%', $q, $true) }; $d }
  $a = [pscustomobject]@{ Documents = $docs; Visible = $true }
  $a | Add-Member ScriptMethod GetAcadState { [pscustomobject]@{ IsQuiescent = $true } }
  $a | Add-Member ScriptMethod Quit { Say 'quit'; if (%QUITS%) { $script:procs = @($script:procs | Where-Object { $_ -ne 77 }) } }
  $a
}
"""


@pytest.mark.parametrize("before,starts,saves,quits,want", [
    ("", 1, 1, 1, ["open True", "saved 61", "closed", "closed", "quit"]),
    ("5", 1, 0, 0, ["open True", "saved 61", "saved 49", "saved 37", "closed", "closed", "quit", "killed 77"]),
    ("5", 0, 1, 1, [])])
def test_the_autocad_that_was_started_is_always_closed(tmp_path, before, starts, saves, quits, want):
    """The script itself, with a stand-in for AutoCAD: it is turned away at first, saves in the next format when one is refused, closes every
    drawing (the blank one too) and its own program, and leaves the one the user works in alone."""
    import shutil
    import subprocess
    exe = shutil.which("powershell") or shutil.which("pwsh")
    if not exe:
        pytest.skip("no PowerShell here")
    src, dst, log = str(tmp_path / "source.dwg"), str(tmp_path / "result.dxf"), tmp_path / "log.txt"
    log.write_text("")
    ezdxf.new("R2018").saveas(tmp_path / "x.dxf")
    b = lambda v: "$true" if v else "$false"  # noqa: E731
    stage = STAGE.replace("%LOG%", str(log)).replace("%BEFORE%", before).replace("%STARTS%", b(starts)).replace("%SAVES%", b(saves)).replace("%QUITS%", b(quits)).replace("%SRC2%", str(tmp_path / "x.dxf"))
    body = DW._script(src, dst, str(tmp_path)).replace("AddSeconds(15)", "AddSeconds(1)")
    f = tmp_path / "t.ps1"
    f.write_text(stage + body)
    r = subprocess.run([exe, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(f)], capture_output=True, text=True, timeout=100)
    assert log.read_text().split("\n")[:-1] == want, r.stdout + r.stderr
    assert os.path.exists(dst) == bool(want and saves)
    if not starts:
        assert "already open" in r.stdout + r.stderr
    assert '"' not in DW._script(src, dst, str(tmp_path)), "it goes through a command line"


# ---------------------------------------------------------------- drawings that point to other drawings
def with_xref(d, name="Site.dxf", ref="Refs/Pipes.dxf", overlay=False):
    sub = ezdxf.new("R2018")
    sub.layers.add("PIPE")
    sub.layers.add("OLD")
    sub.modelspace().add_line((0, 0), (10, 0), dxfattribs={"layer": "PIPE"})
    sub.modelspace().add_line((0, 5), (10, 5), dxfattribs={"layer": "OLD"})
    (d / "Refs").mkdir(exist_ok=True)
    sub.saveas(d / "Refs" / "Pipes.dxf")
    doc = ezdxf.new("R2018")
    doc.add_xref_def(ref, "Pipes", flags=4 | (8 if overlay else 0))
    doc.layers.add("Pipes|OLD").off()
    doc.modelspace().add_blockref("Pipes", (100, 50))
    doc.saveas(d / name)
    return str(d / name)


@pytest.mark.parametrize("ref", ["Refs/Pipes.dxf", ".\\\\Refs\\\\Pipes.dxf", "X:\\\\Old place\\\\Refs\\\\Pipes.dwg"])
def test_an_external_reference_is_brought_in(tmp_path, ref):
    idx = C.DrawingIndex(with_xref(tmp_path, ref=ref.replace("\\\\", "\\")))
    assert len(idx.polys) == 2 and not idx.doc._fgs_xrefs
    assert idx.info.extmin[0] == 100 and idx.info.extmin[1] == 50
    assert {str(x).split("$")[-1] for x in idx.layers} == {"PIPE", "OLD"}
    assert [x.split("$")[-1] for x in idx.off if "$" in x] == ["old"], "what the main drawing switched off stays off"
    assert not [w for w in idx.warnings() if w["code"] == "xref"]


def test_a_dwg_with_nothing_to_see_is_said_and_not_shown_blank(tmp_path, use):
    from fgsuite.core import cad_convert as K
    use("oda")
    p = with_xref(tmp_path)
    os.rename(tmp_path / "Refs", tmp_path / "gone")
    enc(p, p[:-4] + ".dwg")
    with pytest.raises(ValueError) as e:
        K.open_drawing(p[:-4] + ".dwg")
    assert "Pipes" in str(e.value) and "XREF" in e.value.ar
    os.rename(tmp_path / "gone", tmp_path / "Refs")
    C._INDEX.clear()
    assert K.open_drawing(p[:-4] + ".dwg").info["n_entities"]


def test_references_that_point_at_each_other_end(tmp_path):
    a, b = ezdxf.new("R2018"), ezdxf.new("R2018")
    for doc, other in ((a, "b"), (b, "a")):
        doc.modelspace().add_line((0, 0), (1, 1))
        doc.add_xref_def(other + ".dxf", other)
        doc.modelspace().add_blockref(other, (0, 0))
    a.saveas(tmp_path / "a.dxf")
    b.saveas(tmp_path / "b.dxf")
    assert C.read(str(tmp_path / "a.dxf"))._fgs_xrefs == ["a"]


def test_a_program_runs_out_of_sight_and_what_it_says_is_kept(tmp_path):
    import sys
    assert DW._run([sys.executable, "-c", "print('one'); print('two')"], str(tmp_path)) == "one | two"
    (tmp_path / "said.txt").write_bytes("AutoCAD Core\r\nready".encode("utf-16-le"))
    assert DW._said(str(tmp_path)) == "AutoCAD Core | ready"


def test_a_started_program_does_not_get_the_libraries_of_the_exe(tmp_path, monkeypatch):
    import sys

    from fgsuite.core import outside as O
    own = str(tmp_path / "_MEI1")
    j = os.pathsep.join
    env = O.environment({"PATH": j([own, "/usr/bin", os.path.join(own, "PySide6")]), "QT_PLUGIN_PATH": os.path.join(own, "PySide6", "plugins"),
                         "_PYI_ARCHIVE_FILE": "x", "HOME": "/h", "NEAR": own + "2"}, own)
    assert env == {"PATH": "/usr/bin", "HOME": "/h", "NEAR": own + "2"}
    did = []
    monkeypatch.setattr(sys, "_MEIPASS", own, raising=False)
    monkeypatch.setattr(O, "_dll_folder", did.append)
    monkeypatch.setenv("QT_PLUGIN_PATH", own)
    assert DW._run([sys.executable, "-c", "import os; print(os.environ.get('QT_PLUGIN_PATH'))"], str(tmp_path)) == "None"
    assert did == ([None, own] if os.name == "nt" else [])


def test_a_program_that_crashes_is_said_with_its_number(drawing, use, monkeypatch):
    use("console")

    def crash(args, cwd):
        with open(os.path.join(cwd, "code.txt"), "w") as fh:
            fh.write(str(0xC0000005))
        return ""
    monkeypatch.setattr(DW, "_run", crash)
    with pytest.raises(DW.Failed) as e:
        C.read(str(drawing / "Plant 2.dwg"))
    assert "0xC0000005" in str(e.value) and "0xC0000005" in e.value.ar and "0xC0000005" in DW.last_log()


def test_the_third_way_takes_the_file_beside_the_drawing(drawing, use, monkeypatch):
    use("console")
    n = []

    def run(args, cwd):
        n.append(open(args[-1], encoding="ascii").read())
        if len(n) == 3:
            doc = ezdxf.new("R2018")
            doc.modelspace().add_line((0, 0), (1, 1))
            doc.saveas(os.path.join(cwd, "source.dxf"))
        return ""
    monkeypatch.setattr(DW, "_run", run)
    assert len(C.read(str(drawing / "Plant 2.dwg")).modelspace()) == 1
    assert len(n) == 3 and n[2].startswith("_.SAVEAS DXF P N V 2018 16 \ny\n")


def test_copied_details_have_no_user_name(use):
    use()
    DW._log("it said: C:\\Users\\SOMEONE~1\\AppData\\x.dwg | C:\\Users\\Some One\\y")
    t = DW.last_log()
    assert "SOMEONE" not in t and "Some One" not in t and "AppData" in t
