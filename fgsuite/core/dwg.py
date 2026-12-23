"""DWG in and out.

DWG is a closed format, so the suite does not read it itself: it hands the file to a program on this computer that does, and
works with DXF inside. Looked for, in this order: the console of an installed AutoCAD, the free ODA File Converter, and AutoCAD
itself (started without a window). Files are copied to a work folder under a plain name first, so spaces and Arabic letters in a
path never matter, and the original drawing is never touched.
"""
from __future__ import annotations

import glob
import hashlib
import os
import re
import shutil
import subprocess
import tempfile

TIMEOUT = 240
_FOUND: list | None = None


class NoConverter(ValueError):
    """No program that knows DWG on this computer."""
    ar = ("ملف DWG محتاج برنامج على الجهاز يعرف يقراه، ومفيش AutoCAD ولا ODA File Converter هنا. الحل: نزّل ODA File Converter (مجاني من موقع "
          "Open Design Alliance)، أو احفظ الرسمة من AutoCAD: SAVEAS ← AutoCAD 2018 DXF.")

    def __init__(self):
        super().__init__("A DWG needs a program on this computer that knows the format, and neither AutoCAD nor the ODA File Converter was "
                         "found. Install the ODA File Converter (free, from the Open Design Alliance), or save the drawing in AutoCAD: "
                         "SAVEAS, AutoCAD 2018 DXF.")


class Failed(ValueError):
    def __init__(self, name, why):
        super().__init__(f"{name} could not be converted ({why}). Open it in AutoCAD and use SAVEAS, AutoCAD 2018 DXF.")
        self.ar = f"مقدرتش أحوّل {name} ({why}). افتحه في AutoCAD واعمل SAVEAS ← AutoCAD 2018 DXF."


# ============================================================================ what is on this computer
def _newest(pattern):
    return sorted(glob.glob(pattern), key=lambda p: [int(n) for n in re.findall(r"\d+", p)], reverse=True)


def converters(again=False) -> list:
    """[(kind, program, name to show)] in the order they are tried."""
    global _FOUND
    if _FOUND is not None and not again:
        return _FOUND
    out = []
    if os.name == "nt":
        roots = {os.environ.get(k) for k in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)")} - {None, ""}
        acad = [p for r in roots for p in _newest(os.path.join(r, "Autodesk", "AutoCAD*", "accoreconsole.exe"))]
        for p in acad[:2]:
            out.append(("console", p, os.path.basename(os.path.dirname(p))))
        oda = [p for r in roots for p in _newest(os.path.join(r, "ODA", "ODAFileConverter*", "ODAFileConverter.exe"))]
        out += [("oda", p, "ODA File Converter") for p in oda[:1]]
        if _registered("AutoCAD.Application"):
            out.append(("com", shutil.which("powershell") or "powershell", "AutoCAD"))
    else:
        p = shutil.which("ODAFileConverter")
        if p:
            out.append(("oda", p, "ODA File Converter"))
    _FOUND = out
    return out


def _registered(prog_id) -> bool:
    try:
        import winreg
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, prog_id))
        return True
    except (ImportError, OSError):
        return False


def available() -> str:
    """Name of the program that will do it, "" = none."""
    c = converters()
    return c[0][2] if c else ""


# ============================================================================ the programs
def _run(args, cwd):
    kw = {"creationflags": 0x08000000} if os.name == "nt" else {}        # no black window
    subprocess.run(args, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=TIMEOUT, check=False, **kw)


def _work() -> str:
    """A new folder whose path has plain letters only (a user name may be Arabic, and scripts are read as ASCII)."""
    base = tempfile.gettempdir()
    if not base.isascii() or "'" in base:
        base = next((p for p in (os.environ.get("PUBLIC"), os.environ.get("ProgramData")) if p and p.isascii() and os.access(p, os.W_OK)), base)
    return tempfile.mkdtemp(prefix="fgs_dwg_", dir=base)


def _console(exe, src, dst, work, nth=0):
    """AutoCAD's console runs a script, the ``nth`` of the ways it can be asked. Every line is one answer; the leading _ makes the commands work in any language."""
    q = '"%s"'
    if dst.endswith(".dxf"):
        tries = [(["/i", src], ["_.DXFOUT", q % dst, "16"]),
                 (["/i", src], ["_.SAVEAS", "_DXF", "16", q % dst])]
    else:
        tries = [([], ["_.DXFIN", q % src, "_.SAVEAS", "2018", q % dst]),
                 (["/i", src], ["_.SAVEAS", "2018", q % dst]),
                 (["/i", src], ["_.SAVEAS", "2013", q % dst])]
    args, lines = tries[nth]
    scr = os.path.join(work, "run.scr")
    with open(scr, "w", encoding="ascii", errors="replace") as fh:
        fh.write("\n".join([*lines, "_.QUIT", "_Y"]) + "\n")
    _run([exe, *args, "/s", scr], work)


def _oda(exe, src, dst, work, nth=0):
    a, b = os.path.join(work, "in"), os.path.join(work, "out")
    os.makedirs(a)
    os.makedirs(b)
    shutil.copyfile(src, os.path.join(a, os.path.basename(src)))
    _run([exe, a, b, "ACAD2018", dst[-3:].upper(), "0", "1", "*" + src[-4:].upper()], work)
    for f in os.listdir(b):
        if f.lower().endswith(dst[-4:]):
            os.replace(os.path.join(b, f), dst)


def _com(exe, src, dst, work, nth=0):
    new, old = (65, 61) if dst.endswith(".dxf") else (64, 60)            # AutoCAD 2018 and 2013 formats
    ps = (f"$had=Get-Process acad -ErrorAction SilentlyContinue; $a=New-Object -ComObject AutoCAD.Application; try{{ $d=$a.Documents.Open('{src}',$true); "
          f"try{{ $d.SaveAs('{dst}',{new}) }}catch{{ $d.SaveAs('{dst}',{old}) }}; $d.Close($false) }} "
          f"finally{{ if(-not $had -and $a.Documents.Count -eq 0){{ $a.Quit() }} }}")
    _run([exe, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps], work)


HOW = {"console": _console, "oda": _oda, "com": _com}
WAYS = {("console", ".dxf"): 2, ("console", ".dwg"): 3}


def _good(path) -> bool:
    try:
        with open(path, "rb") as fh:
            head = fh.read(4096)
    except OSError:
        return False
    return head[:4] == b"AC10" if path.lower().endswith(".dwg") else b"SECTION" in head or head[:22] == b"AutoCAD Binary DXF\r\n\x1a\x00"


def _count(path) -> int:
    """How many things are drawn in a DXF (the corners of old polylines are not counted)."""
    with open(path, "rb") as fh:
        t = fh.read()
    if t[:18] == b"AutoCAD Binary DXF":
        return -1
    a = re.search(rb"\n[ \t]*2\r?\n[ \t]*ENTITIES[ \t]*\r?\n", t)
    if not a:
        return 0
    b = t.find(b"ENDSEC", a.end())
    part = b"\n" + t[a.end():b if b > 0 else len(t)]
    return sum(m not in (b"VERTEX", b"SEQEND", b"ENDSEC") for m in re.findall(rb"\n[ \t]*0\r?\n[ \t]*([A-Z][A-Z0-9_]*)", part))


def _complete(kind, exe, dxf, dwg, work) -> bool:
    """A program can write an empty DWG and say nothing, so every DWG is read back once and compared with its DXF."""
    n = _count(dxf)
    if n <= 0:
        return True
    back, w = os.path.join(work, "back.dxf"), os.path.join(work, "check")
    os.makedirs(w)
    HOW[kind](exe, dwg, back, w)
    if not _good(back):
        return False
    m = _count(back)
    return m < 0 or m >= .9 * n


def convert(src: str, dst: str) -> str:
    """One file into the other format (told by the endings). ``dst`` is replaced only by a file that is right."""
    if not converters() and not converters(again=True):        # it may have been installed since the suite was started
        raise NoConverter()
    name, why, hung = os.path.basename(src), "", set()
    ways = [(*c, i) for c in converters() for i in range(WAYS.get((c[0], os.path.splitext(dst)[1].lower()), 1))]
    for kind, exe, label, nth in ways:
        if exe in hung:
            continue
        work = _work()
        try:
            a = os.path.join(work, "source" + os.path.splitext(src)[1].lower())
            b = os.path.join(work, "result" + os.path.splitext(dst)[1].lower())
            shutil.copyfile(src, a)
            HOW[kind](exe, a, b, work, nth)
            if _good(b) and (b.endswith(".dxf") or _complete(kind, exe, a, b, work)):
                os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
                shutil.copyfile(b, dst + ".tmp")
                os.replace(dst + ".tmp", dst)
                return dst
            why = f"{label} gave no complete file"
        except subprocess.TimeoutExpired:
            hung.add(exe)
            why = f"{label} did not answer in {TIMEOUT} s"
        except PermissionError:
            raise
        except OSError as e:
            why = f"{label}: {e.strerror or e}"
        finally:
            shutil.rmtree(work, ignore_errors=True)
    raise Failed(name, why)


def as_dxf(path: str) -> str:
    """The DXF of a drawing: the file itself, or for a DWG its copy, made once and again whenever the DWG was saved."""
    path = os.fspath(path)
    if not path.lower().endswith(".dwg"):
        return path
    st = os.stat(path)
    key = hashlib.sha1(f"{os.path.abspath(path)}|{st.st_mtime_ns}|{st.st_size}".encode("utf8", "replace")).hexdigest()[:16]
    d = os.path.join(tempfile.gettempdir(), "fgs_dwg_cache")
    out = os.path.join(d, key + ".dxf")
    if not _good(out):
        os.makedirs(d, exist_ok=True)
        for f in sorted(glob.glob(os.path.join(d, "*.dxf")), key=os.path.getmtime)[:-12]:      # the last ones are enough
            try:
                os.remove(f)
            except OSError:
                pass
        convert(path, out)
    return out


def beside(paths) -> dict:
    """A DWG next to every DXF: {'files': [...], 'errors': [...]}. The DXF files are there in any case."""
    from concurrent.futures import ThreadPoolExecutor
    paths = [p for p in dict.fromkeys(paths) if p.lower().endswith(".dxf") and os.path.isfile(p)]

    def one(p):
        try:
            return convert(p, p[:-4] + ".dwg"), None
        except Exception as e:  # noqa: BLE001 - said to the user, the others go on
            if isinstance(e, PermissionError):
                e = Failed(os.path.basename(p), "the DWG is open in another program")
            return None, e
    n = 1 if any(c[0] == "com" for c in converters()[:1]) else 3
    with ThreadPoolExecutor(n) as ex:
        r = list(ex.map(one, paths))
    return {"files": [f for f, _e in r if f], "errors": [{"en": str(e), "ar": getattr(e, "ar", str(e))} for _f, e in r if e], "by": available()}
