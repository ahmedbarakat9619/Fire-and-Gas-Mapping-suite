"""DWG in and out.

DWG is a closed format, so the suite does not read it itself: it hands the file to a program on this computer that does, and
works with DXF inside. Looked for, in this order: the console of an installed AutoCAD, the free ODA File Converter, and AutoCAD
itself. All of them work out of sight. AutoCAD itself is only started when the user opens a DWG or asks for one, never by an export,
and the copy that was started is always closed again. Files are copied to a work folder under a plain name first, so spaces and
Arabic letters in a path never matter, and the original drawing is never touched.

A program that cannot read a file may go on with a blank drawing and save that: a result without anything in it is never taken.
"""
from __future__ import annotations

import glob
import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time

from . import outside as O

TIMEOUT = 240
_FOUND: list | None = None
_LOCK = threading.Lock()
# mark at the start of a DWG -> first AutoCAD that reads it
FORMATS = {b"AC1032": 2018, b"AC1027": 2013, b"AC1024": 2010, b"AC1021": 2007, b"AC1018": 2004, b"AC1015": 2000}
RELEASE = {17: 2007, 18: 2010, 19: 2013, 20: 2015, 21: 2017, 22: 2018, 23: 2019, 24: 2021, 25: 2025, 26: 2027}      # inner number -> first year


class NoConverter(ValueError):
    """No program that knows DWG on this computer."""
    ar = ("ملف DWG محتاج برنامج على الجهاز يعرف يقراه، ومفيش AutoCAD ولا ODA File Converter هنا. الحل: نزّل ODA File Converter (مجاني من موقع "
          "Open Design Alliance)، أو احفظ الرسمة من AutoCAD: SAVEAS ← AutoCAD 2018 DXF.")

    def __init__(self):
        super().__init__("A DWG needs a program on this computer that knows the format, and neither AutoCAD nor the ODA File Converter was "
                         "found. Install the ODA File Converter (free, from the Open Design Alliance), or save the drawing in AutoCAD: "
                         "SAVEAS, AutoCAD 2018 DXF.")


class InUse(OSError):
    ar = "AutoCAD مفتوح دلوقتي ومفتحش نسخة لوحده: اقفله وجرّب تاني"

    def __init__(self, label):
        super().__init__(0, f"{label} is open and did not start a copy of its own: close it and try again")


class Failed(ValueError):
    def __init__(self, name, why, why_ar=""):
        super().__init__(f"{name} could not be converted ({why}). Open it in AutoCAD and use SAVEAS, AutoCAD 2018 DXF, then open that DXF here. What was tried is in {log_file()}")
        self.ar = f"مقدرتش أحوّل {name}: {why_ar or why}. افتحه في AutoCAD واعمل SAVEAS ← AutoCAD 2018 DXF، وبعدها افتح الـ DXF هنا. تفاصيل المحاولة في {log_file()}"


# ============================================================================ what is on this computer
def _newest(pattern):
    return sorted(glob.glob(pattern), key=lambda p: [int(n) for n in re.findall(r"\d+", p)], reverse=True)


def _keys(path):
    """(name, {value: data}) of the keys under a registry key, for the computer and for the user, 64 and 32 bit."""
    try:
        import winreg as W
    except ImportError:
        return
    for root in (W.HKEY_LOCAL_MACHINE, W.HKEY_CURRENT_USER):
        for bits in (W.KEY_WOW64_64KEY, W.KEY_WOW64_32KEY):
            try:
                top = W.OpenKey(root, path, 0, W.KEY_READ | bits)
            except OSError:
                continue
            with top:
                for i in range(W.QueryInfoKey(top)[0]):
                    try:
                        name = W.EnumKey(top, i)
                        with W.OpenKey(top, name, 0, W.KEY_READ | bits) as k:
                            yield name, {n: v for n, v, _t in (W.EnumValue(k, m) for m in range(W.QueryInfoKey(k)[1]))}
                    except OSError:
                        continue


def _installed() -> tuple[list, list]:
    """[(program, name)] of the AutoCAD consoles and of the ODA converters that were installed somewhere else than in the usual folder."""
    acad, oda = [], []
    base = r"SOFTWARE\Autodesk\AutoCAD"
    for rel, _v in _keys(base):
        for _n, v in _keys(base + "\\" + rel):
            d = str(v.get("AcadLocation") or "")
            if d:
                acad.append((os.path.join(d, "accoreconsole.exe"), str(v.get("ProductName") or os.path.basename(d.rstrip("\\")))))
    for _n, v in _keys(r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"):
        if str(v.get("DisplayName") or "").startswith("ODA File Converter") and v.get("InstallLocation"):
            oda.append((os.path.join(str(v["InstallLocation"]), "ODAFileConverter.exe"), "ODA File Converter"))
    return acad, oda


def _year(label: str) -> int:
    """The AutoCAD release behind a name, 0 = not known."""
    m = re.search(r"\b(20\d\d)\b", label)
    return int(m.group(1)) if m else 0


def converters(again=False) -> list:
    """[(kind, program, name to show)] in the order they are tried."""
    global _FOUND
    if _FOUND is not None and not again:
        return _FOUND
    out = []
    if os.name == "nt":
        roots = sorted({os.environ.get(k) for k in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)", "LOCALAPPDATA")} - {None, ""})
        more, oda2 = _installed()
        acad = [(p, os.path.basename(os.path.dirname(p))) for r in roots for p in _newest(os.path.join(r, "Autodesk", "AutoCAD*", "accoreconsole.exe"))]
        seen: set = set()
        for p, name in sorted(acad + more, key=lambda q: -_year(q[1])):
            k = os.path.normcase(os.path.normpath(p))
            if k not in seen and os.path.isfile(p):
                seen.add(k)
                out.append(("console", p, name))
        out = out[:2]
        oda = [(p, "ODA File Converter") for r in roots for p in _newest(os.path.join(r, "ODA", "ODAFileConverter*", "ODAFileConverter.exe"))]
        out += [("oda", p, n) for p, n in (oda + oda2) if os.path.isfile(p)][:1]
        rel = _registered("AutoCAD.Application")
        if rel is not None:
            out.append(("com", shutil.which("powershell") or "powershell", f"AutoCAD {RELEASE.get(rel, '')}".strip()))
    else:
        p = shutil.which("ODAFileConverter")
        if p:
            out.append(("oda", p, "ODA File Converter"))
    _FOUND = out
    return out


def _registered(prog_id) -> int | None:
    """Inner number of the release that answers to this name, 0 = not known, None = there is none."""
    try:
        import winreg
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, prog_id))
    except (ImportError, OSError):
        return None
    try:
        m = re.search(r"(\d+)(\.\d+)?$", winreg.QueryValue(winreg.HKEY_CLASSES_ROOT, prog_id + r"\CurVer"))
        return int(m.group(1)) if m else 0
    except OSError:
        return 0


def available() -> str:
    """Name of the program that makes a DWG out of sight, "" = none."""
    return next((c[2] for c in converters() if c[0] != "com"), "")


def on_request() -> str:
    """Name of the full AutoCAD, where it is the only one: it is started when the user asks for it, not by itself."""
    c = converters()
    return c[0][2] if c and c[0][0] == "com" else ""


# ============================================================================ the programs
def _run(args, cwd) -> str:
    """Runs a program out of sight and gives back what it wrote."""
    kw = {}
    if os.name == "nt":                                # no black window, and no window of its own either (the ODA converter opens one)
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = subprocess.SW_HIDE
        kw = {"creationflags": subprocess.CREATE_NO_WINDOW, "startupinfo": si}
    with open(os.path.join(cwd, "said.txt"), "wb") as fh:
        with O.clean() as env:                         # without the libraries of this EXE: AutoCAD would load them in place of its own
            p = subprocess.Popen(args, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=fh, stderr=subprocess.STDOUT, **kw)
        try:
            code = p.wait(TIMEOUT)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
            raise
    with open(os.path.join(cwd, "code.txt"), "w", encoding="ascii") as fh:
        fh.write(str(code & 0xFFFFFFFF))
    return _said(cwd)


def _code(work) -> int:
    """How the program ended: 0 = as it should."""
    try:
        with open(os.path.join(work, "code.txt"), encoding="ascii") as fh:
            return int(fh.read())
    except (OSError, ValueError):
        return 0


def _said(work) -> str:
    """The last lines a program wrote; the console of AutoCAD writes two bytes for a letter."""
    try:
        with open(os.path.join(work, "said.txt"), "rb") as fh:
            b = fh.read()
    except OSError:
        return ""
    t = b.decode("utf-16-le" if b[:400].count(0) > len(b[:400]) // 4 else "utf-8", "replace").replace("\b", "")
    return " | ".join([ln.strip() for ln in t.splitlines() if ln.strip()][-14:])[-1400:]


def _long(path) -> str:
    """The full spelling of a Windows path. The TEMP folder may be given in the old short one (NAME~1), and ~ has a meaning of its own in AutoCAD."""
    if os.name == "nt" and "~" in path:
        import ctypes
        b = ctypes.create_unicode_buffer(1024)
        if 0 < ctypes.windll.kernel32.GetLongPathNameW(path, b, 1024) < 1024:
            return b.value
    return path


def _work() -> str:
    """A new folder whose path has plain letters only (a user name may be Arabic, and scripts are read as ASCII)."""
    base = _long(tempfile.gettempdir())
    if not base.isascii() or "'" in base or "~" in base:
        base = next((p for p in (os.environ.get("PUBLIC"), os.environ.get("ProgramData")) if p and p.isascii() and os.access(p, os.W_OK)), base)
    return tempfile.mkdtemp(prefix="fgs_dwg_", dir=base)


def _console(exe, src, dst, work, nth=0):
    """AutoCAD's console runs a script, the ``nth`` of the ways it can be asked. Every line is one answer; the leading _ makes the commands work in any language."""
    q = '"%s"'
    if dst.endswith(".dxf"):
        tries = [(["/i", src], ["_.DXFOUT", q % dst, "16"]),
                 (["/i", src], ["_.SAVEAS", "_DXF", "16", q % dst]),
                 (["/i", src], ["_.SAVEAS DXF P N V 2018 16 ", "y"])]      # beside the drawing, under its own name
    else:
        tries = [([], ["_.DXFIN", q % src, "_.SAVEAS", "2018", q % dst]),
                 (["/i", src], ["_.SAVEAS", "2018", q % dst]),
                 (["/i", src], ["_.SAVEAS", "2013", q % dst])]
    args, lines = tries[nth]
    scr = os.path.join(work, "run.scr")
    with open(scr, "w", encoding="ascii", errors="replace") as fh:
        fh.write("\n".join([*lines, "_.QUIT", "_Y"]) + "\n")
    beside_it = src[:-4] + ".dxf"
    if nth == 2 and dst.endswith(".dxf"):
        open(beside_it, "wb").close()                  # so the answer "y" always has its question
    _run([exe, *args, "/s", scr], work)
    if nth == 2 and dst.endswith(".dxf") and os.path.getsize(beside_it):
        os.replace(beside_it, dst)


def _oda(exe, src, dst, work, nth=0):
    a, b = os.path.join(work, "in"), os.path.join(work, "out")
    os.makedirs(a)
    os.makedirs(b)
    shutil.copyfile(src, os.path.join(a, os.path.basename(src)))
    _run([exe, a, b, "ACAD2018", dst[-3:].upper(), "0", "1", os.path.basename(src)], work)
    for f in os.listdir(b):
        if f.lower().endswith(dst[-4:]):
            os.replace(os.path.join(b, f), dst)


# AutoCAD itself. A program that was just started turns calls away until it is ready, so every call is made again until it is taken. Only the
# copy that was started here is used and closed: never the one the user works in. No double quotes: this is one argument of a command line.
PS = r"""
$ErrorActionPreference = 'Stop'
$work = '%WORK%'; $src = '%SRC%'; $dst = '%DST%'; $formats = @(%FORMATS%)
function Again([scriptblock]$what, [int]$seconds, [bool]$any) {
  $end = [DateTime]::Now.AddSeconds($seconds)
  while ($true) {
    try { return (& $what) } catch {
      if ([DateTime]::Now -gt $end -or -not ($any -or $_.Exception.ToString() -match '80010001|8001010A')) { throw }
      Start-Sleep -Milliseconds 400
    }
  }
}
$before = @(Get-Process acad -ErrorAction SilentlyContinue | ForEach-Object { $_.Id })
$a = New-Object -ComObject AutoCAD.Application
$new = @(Get-Process acad -ErrorAction SilentlyContinue | Where-Object { $before -notcontains $_.Id } | ForEach-Object { $_.Id })
if ($new.Count -eq 0) { throw 'AutoCAD is already open and did not start a copy of its own: close it and try again' }
$mine = @($new | Where-Object { (Get-CimInstance Win32_Process -Filter ('ProcessId=' + $_) -ErrorAction SilentlyContinue).CommandLine -match 'automation|embedding' })
[IO.File]::WriteAllText((Join-Path $work 'started.txt'), ($mine -join ' '))
try {
  Again { if (-not $a.GetAcadState().IsQuiescent) { throw 'busy' } } 150 $true
  try { $a.Visible = $false } catch { }
  $d = Again { $a.Documents.Open($src, $true) } 90 $false
  $ok = $false; $why = $null
  foreach ($f in $formats) {
    try { Again { $d.SaveAs($dst, $f) } 60 $false; $ok = $true; break } catch { $why = $_ }
  }
  if (-not $ok) { throw $why }
} finally {
  try { Again { while ($a.Documents.Count -gt 0) { $a.Documents.Item(0).Close($false) } } 20 $false } catch { }
  try { Again { $a.Quit() } 20 $false } catch { }
  try { [void][Runtime.InteropServices.Marshal]::ReleaseComObject($a) } catch { }
  $end = [DateTime]::Now.AddSeconds(15)
  while ($mine.Count -and [DateTime]::Now -lt $end -and @(Get-Process -Id $mine -ErrorAction SilentlyContinue).Count) { Start-Sleep -Milliseconds 300 }
  foreach ($p in $mine) { Stop-Process -Id $p -Force -ErrorAction SilentlyContinue }
}
"""


def _script(src, dst, work) -> str:
    formats = "65,61,49,37" if dst.endswith(".dxf") else "64,60,48,36"            # AutoCAD 2018, 2013, 2010 and 2007 formats
    return PS.replace("%WORK%", work).replace("%SRC%", src).replace("%DST%", dst).replace("%FORMATS%", formats)


def _com(exe, src, dst, work, nth=0):
    try:
        said = _run([exe, "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-ExecutionPolicy", "Bypass", "-Command", _script(src, dst, work)], work)
    except subprocess.TimeoutExpired:
        _close_started(work)
        raise
    if "already open" in (said or "") and not os.path.exists(dst):
        raise InUse(label="AutoCAD")


def _close_started(work):
    """The AutoCAD that the script above started and could not close any more."""
    try:
        with open(os.path.join(work, "started.txt"), encoding="ascii", errors="ignore") as fh:
            ids = [n for n in fh.read().split() if n.isdigit()]
    except OSError:
        return
    for n in ids:
        try:
            subprocess.run(["taskkill", "/F", "/FI", f"PID eq {n}", "/FI", "IMAGENAME eq acad.exe"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=20, check=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.SubprocessError):
            pass


HOW = {"console": _console, "oda": _oda, "com": _com}
WAYS = {("console", ".dxf"): 3, ("console", ".dwg"): 3}


def _good(path) -> bool:
    try:
        with open(path, "rb") as fh:
            head = fh.read(4096)
    except OSError:
        return False
    if path.lower().endswith(".dwg"):
        return head[:4] == b"AC10"
    if head[:22] == b"AutoCAD Binary DXF\r\n\x1a\x00":
        return True
    with open(path, "rb") as fh:                       # a program that stopped half way leaves a file without its end
        fh.seek(max(os.path.getsize(path) - 200, 0))
        return b"SECTION" in head and b"EOF" in fh.read()


def _count(path) -> int:
    """How many things are drawn in a DXF (the corners of old polylines and the windows of a sheet are not counted)."""
    with open(path, "rb") as fh:
        t = fh.read()
    if t[:18] == b"AutoCAD Binary DXF":
        return -1
    a = re.search(rb"\n[ \t]*2\r?\n[ \t]*ENTITIES[ \t]*\r?\n", t)
    if not a:
        return 0
    b = t.find(b"ENDSEC", a.end())
    part = b"\n" + t[a.end():b if b > 0 else len(t)]
    return sum(m not in (b"VERTEX", b"SEQEND", b"ENDSEC", b"VIEWPORT") for m in re.findall(rb"\n[ \t]*0\r?\n[ \t]*([A-Z][A-Z0-9_]*)", part))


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


def log_file() -> str:
    return os.path.join(tempfile.gettempdir(), "fgs_dwg_log.txt")


def last_log(n=4000) -> str:
    """The end of the log, for the details a user copies; without the name of the user in the paths."""
    try:
        with open(log_file(), encoding="utf8", errors="replace") as fh:
            t = fh.read()[-n:]
    except OSError:
        return ""
    return re.sub(r"(?i)([\\/](?:users|home)[\\/])[^\\/|\n]+", r"\1...", t)


def _log(line):
    """What was tried, for the day it does not work on a computer we cannot see. No drawing data and no names of files."""
    try:
        p = log_file()
        with open(p, "a" if os.path.exists(p) and os.path.getsize(p) < 200_000 else "w", encoding="utf8") as fh:
            fh.write(time.strftime("%Y-%m-%d %H:%M:%S  ") + line + "\n")
    except OSError:
        pass


def convert(src: str, dst: str, auto: bool = False, say=None) -> str:
    """One file into the other format (told by the endings). ``dst`` is replaced only by a file that is right. ``auto``: nobody asked for it,
    so AutoCAD itself is not started. ``say``: called with the name of the program that is at work."""
    if not converters() and not converters(again=True):        # it may have been installed since the suite was started
        raise NoConverter()
    name, why, why_ar, hung = os.path.basename(src), "", "", set()
    from_dwg, need = src.lower().endswith(".dwg"), 0
    if from_dwg:
        try:
            with open(src, "rb") as fh:
                mark = fh.read(6)
        except PermissionError as e:
            raise Failed(name, "it is locked by another program", "مقفول من برنامج تاني") from e
        if mark[:2] != b"AC":
            raise Failed(name, "it is not a DWG file, or it is damaged", "الملف مش DWG أو تالف")
        need = FORMATS.get(mark, 0)
    _log(f"{'DWG ' + mark.decode('ascii', 'replace') if from_dwg else 'DXF'} {os.path.getsize(src)} bytes to {dst[-3:].upper()}; here: " + (", ".join(f"{c[0]} = {c[2]}" for c in converters())))
    ways = [(*c, i) for c in converters() if not (auto and c[0] == "com") for i in range(WAYS.get((c[0], os.path.splitext(dst)[1].lower()), 1))]
    for kind, exe, label, nth in ways:
        if exe in hung:
            continue
        if need and kind != "oda" and 0 < _year(label) < need:       # it would go on with a blank drawing
            why, why_ar = f"it was saved in the DWG format of AutoCAD {need}, which {label} cannot read", f"محفوظ بصيغة AutoCAD {need}، و{label} مش بيقراها"
            hung.add(exe)
            _log(f"  {label}: too old for this file")
            continue
        if say:
            say(label)
        work, t0 = _work(), time.time()
        try:
            a = os.path.join(work, "source" + os.path.splitext(src)[1].lower())
            b = os.path.join(work, "result" + os.path.splitext(dst)[1].lower())
            shutil.copyfile(src, a)
            HOW[kind](exe, a, b, work, nth)
            good = _good(b)
            blank = good and from_dwg and _count(b) == 0
            if good and not blank and (from_dwg or _complete(kind, exe, a, b, work)):
                os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
                shutil.copyfile(b, dst + ".tmp")
                os.replace(dst + ".tmp", dst)
                _log(f"  {label}, way {nth + 1}: done in {time.time() - t0:.0f} s")
                return dst
            if blank:
                why, why_ar = f"{label} found nothing drawn in it", f"{label} ملقاش فيه حاجة مرسومة"
            elif _code(work) >= 0xC0000000:            # Windows stopped it
                why, why_ar = f"{label} stopped by itself (0x{_code(work):08X})", f"{label} وقف لوحده (0x{_code(work):08X})"
            else:
                why, why_ar = f"{label} gave no complete file", f"{label} ماطلّعش ملف كامل"
            _log(f"  {label}, way {nth + 1}: {'blank' if blank else 'no file' if not good else 'not complete'} after {time.time() - t0:.0f} s, ended with 0x{_code(work):X}; it said: {_said(work)}")
        except subprocess.TimeoutExpired:
            hung.add(exe)
            why, why_ar = f"{label} did not answer in {TIMEOUT} s", f"{label} مردّش خلال {TIMEOUT} ثانية"
            _log(f"  {label}, way {nth + 1}: no answer in {TIMEOUT} s; it said: {_said(work)}")
        except PermissionError:
            raise
        except OSError as e:
            why, why_ar = f"{label}: {e.strerror or e}", getattr(e, "ar", f"{label}: {e.strerror or e}")
            _log(f"  {label}, way {nth + 1}: {e.strerror or type(e).__name__}")
        finally:
            shutil.rmtree(work, ignore_errors=True)
    if not ways:
        raise NoConverter()
    raise Failed(name, why, why_ar)


def as_dxf(path: str, say=None) -> str:
    """The DXF of a drawing: the file itself, or for a DWG its copy, made once and again whenever the DWG was saved."""
    path = os.fspath(path)
    if not path.lower().endswith(".dwg"):
        return path
    st = os.stat(path)
    key = hashlib.sha1(f"{os.path.abspath(path)}|{st.st_mtime_ns}|{st.st_size}".encode("utf8", "replace")).hexdigest()[:16]
    d = os.path.join(tempfile.gettempdir(), "fgs_dwg_cache2")     # the first one could hold blank drawings
    out = os.path.join(d, key + ".dxf")
    with _LOCK:                                        # two readers of one drawing: it is converted once
        if not _good(out):
            os.makedirs(d, exist_ok=True)
            for f in sorted(glob.glob(os.path.join(d, "*.dxf")), key=os.path.getmtime)[:-12]:      # the last ones are enough
                try:
                    os.remove(f)
                except OSError:
                    pass
            convert(path, out, say=say)
    return out


def beside(paths, asked: bool = False) -> dict:
    """A DWG next to every DXF: {'files': [...], 'errors': [...]}. The DXF files are there in any case. ``asked``: the user pressed for it, so AutoCAD
    itself may be started."""
    from concurrent.futures import ThreadPoolExecutor
    paths = [p for p in dict.fromkeys(paths) if p.lower().endswith(".dxf") and os.path.isfile(p)]

    def one(p):
        try:
            return convert(p, p[:-4] + ".dwg", auto=not asked), None
        except Exception as e:  # noqa: BLE001 - said to the user, the others go on
            if isinstance(e, PermissionError):
                e = Failed(os.path.basename(p), "the DWG is open in another program", "ملف الـ DWG مفتوح في برنامج تاني")
            return None, e
    n = 1 if on_request() else 3
    with ThreadPoolExecutor(n) as ex:
        r = list(ex.map(one, paths))
    return {"files": [f for f, _e in r if f], "errors": [{"en": str(e), "ar": getattr(e, "ar", str(e))} for _f, e in r if e], "by": available() or asked and on_request() or ""}
