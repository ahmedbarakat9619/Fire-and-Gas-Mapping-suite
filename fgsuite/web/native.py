"""Native Windows file dialogs for the local web app (ctypes, no Qt / Tk needed).

Every function returns None when no dialog can be shown (not Windows, or no desktop): the page then falls back to a
path field / upload. The dialogs are owned by the foreground window so they appear on top of the app window.
"""
from __future__ import annotations

import os
import sys

IS_WIN = sys.platform == "win32"


def available() -> bool:
    return IS_WIN


def has_folders() -> bool:
    return IS_WIN or os.environ.get("FG_PICK_FOLDER") is not None


def _filters(filters):
    """[('Word', '*.docx'), ...] -> 'Word (*.docx)\\0*.docx\\0...\\0\\0'."""
    out = ""
    for name, pat in filters or [("All files", "*.*")]:
        out += f"{name} ({pat})\0{pat}\0"
    return out + "\0"


def _ofn(title, filters, initial, save, default_ext, multi):
    import ctypes
    from ctypes import wintypes

    class OPENFILENAMEW(ctypes.Structure):
        _fields_ = [("lStructSize", wintypes.DWORD), ("hwndOwner", wintypes.HWND), ("hInstance", wintypes.HINSTANCE),
                    ("lpstrFilter", wintypes.LPCWSTR), ("lpstrCustomFilter", wintypes.LPWSTR),
                    ("nMaxCustFilter", wintypes.DWORD), ("nFilterIndex", wintypes.DWORD),
                    ("lpstrFile", wintypes.LPWSTR), ("nMaxFile", wintypes.DWORD), ("lpstrFileTitle", wintypes.LPWSTR),
                    ("nMaxFileTitle", wintypes.DWORD), ("lpstrInitialDir", wintypes.LPCWSTR),
                    ("lpstrTitle", wintypes.LPCWSTR), ("Flags", wintypes.DWORD), ("nFileOffset", wintypes.WORD),
                    ("nFileExtension", wintypes.WORD), ("lpstrDefExt", wintypes.LPCWSTR), ("lCustData", wintypes.LPARAM),
                    ("lpfnHook", ctypes.c_void_p), ("lpTemplateName", wintypes.LPCWSTR), ("pvReserved", ctypes.c_void_p),
                    ("dwReserved", wintypes.DWORD), ("FlagsEx", wintypes.DWORD)]
    n = 65536
    buf = ctypes.create_unicode_buffer(n)
    init_dir = None
    if initial:
        if save or not os.path.isdir(initial):
            buf.value = os.path.basename(initial)
            init_dir = os.path.dirname(initial) or None
        else:
            init_dir = initial
    flt = _filters(filters)
    o = OPENFILENAMEW()
    o.lStructSize = ctypes.sizeof(OPENFILENAMEW)
    o.hwndOwner = ctypes.windll.user32.GetForegroundWindow()
    o.lpstrFilter = flt
    o.nFilterIndex = 1
    o.lpstrFile = ctypes.cast(buf, wintypes.LPWSTR)
    o.nMaxFile = n
    o.lpstrInitialDir = init_dir
    o.lpstrTitle = title
    o.lpstrDefExt = default_ext
    OFN_EXPLORER, OFN_FILEMUSTEXIST, OFN_PATHMUSTEXIST = 0x80000, 0x1000, 0x800
    OFN_OVERWRITEPROMPT, OFN_ALLOWMULTISELECT, OFN_NOCHANGEDIR = 0x2, 0x200, 0x8
    o.Flags = OFN_EXPLORER | OFN_PATHMUSTEXIST | OFN_NOCHANGEDIR
    if save:
        o.Flags |= OFN_OVERWRITEPROMPT
        ok = ctypes.windll.comdlg32.GetSaveFileNameW(ctypes.byref(o))
    else:
        o.Flags |= OFN_FILEMUSTEXIST | (OFN_ALLOWMULTISELECT if multi else 0)
        ok = ctypes.windll.comdlg32.GetOpenFileNameW(ctypes.byref(o))
    if not ok:
        return []
    raw = buf[:]  # multi-select: dir \0 f1 \0 f2 \0\0
    parts = raw.split("\0")
    parts = parts[:parts.index("")] if "" in parts else parts
    if multi and len(parts) > 1:
        return [os.path.join(parts[0], f) for f in parts[1:]]
    return [parts[0]] if parts and parts[0] else []


def open_file(title="Open", filters=None, initial="", multi=False):
    if not IS_WIN:
        return None
    try:
        r = _ofn(title, filters, initial, False, None, multi)
    except Exception:  # noqa: BLE001
        return None
    return r if multi else (r[0] if r else "")


def save_file(title="Save as", filters=None, initial="", default_ext=None):
    if not IS_WIN:
        return None
    try:
        r = _ofn(title, filters, initial, True, default_ext, False)
    except Exception:  # noqa: BLE001
        return None
    return r[0] if r else ""


def pick_folder(title="Choose a folder", initial=""):
    """The folder the user chose, "" = cancelled, None = no dialog here. (FG_PICK_FOLDER answers for the tests.)"""
    if os.environ.get("FG_PICK_FOLDER") is not None:
        return os.environ["FG_PICK_FOLDER"]
    if not IS_WIN:
        return None
    while initial and not os.path.isdir(initial):                # the nearest folder that exists
        up = os.path.dirname(initial)
        initial = up if up != initial else ""
    for f in (_folder_new, _folder_old):
        try:
            return f(title, initial)
        except Exception:  # noqa: BLE001
            continue
    return None


def _folder_new(title, initial, show=True):
    """The Explorer dialog of Windows (IFileOpenDialog in "pick folders" mode)."""
    import ctypes
    from ctypes import wintypes
    ole, shell = ctypes.windll.ole32, ctypes.windll.shell32

    class GUID(ctypes.Structure):
        _fields_ = [("b", ctypes.c_ubyte * 16)]

    def guid(t):
        g = GUID()
        if ole.CLSIDFromString(ctypes.c_wchar_p(t), ctypes.byref(g)):
            raise OSError("guid")
        return g

    def call(obj, slot, *args, types=(), ok=(0,)):
        table = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        r = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *types)(table[slot])(obj, *args) & 0xFFFFFFFF
        if ok is not None and r not in ok:
            raise OSError(f"dialog: 0x{r:08X}")
        return r
    P, PP = ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)
    ole.CoInitializeEx.argtypes = [P, wintypes.DWORD]
    started = ole.CoInitializeEx(None, 2) & 0xFFFFFFFF in (0, 1)
    dlg, item = P(), P()
    try:
        ole.CoCreateInstance.argtypes = [ctypes.POINTER(GUID), P, wintypes.DWORD, ctypes.POINTER(GUID), PP]
        if ole.CoCreateInstance(ctypes.byref(guid("{DC1C5A9C-E88A-4DDE-A5A1-60F82A20AEF7}")), None, 1,
                                ctypes.byref(guid("{D57C7288-D4AD-4768-BE02-9D969532D960}")), ctypes.byref(dlg)) or not dlg:
            raise OSError("no dialog")
        opt = wintypes.DWORD()
        call(dlg, 10, ctypes.byref(opt), types=[ctypes.POINTER(wintypes.DWORD)])
        call(dlg, 9, opt.value | 0x20 | 0x40, types=[wintypes.DWORD])               # folders, of the file system only
        call(dlg, 17, title, types=[wintypes.LPCWSTR])
        if initial:
            shell.SHCreateItemFromParsingName.argtypes = [wintypes.LPCWSTR, P, ctypes.POINTER(GUID), PP]
            if not shell.SHCreateItemFromParsingName(os.path.abspath(initial), None,
                                                     ctypes.byref(guid("{43826D1E-E718-42EE-BC55-A1E261C37BFE}")), ctypes.byref(item)) and item:
                call(dlg, 12, item, types=[P])
        if not show:
            return ""
        if call(dlg, 3, ctypes.windll.user32.GetForegroundWindow(), types=[wintypes.HWND], ok=(0, 0x800704C7)):
            return ""                                                                # cancelled
        res, name = P(), wintypes.LPWSTR()
        call(dlg, 20, ctypes.byref(res), types=[PP])
        try:
            call(res, 5, 0x80058000, ctypes.byref(name), types=[wintypes.DWORD, ctypes.POINTER(wintypes.LPWSTR)])
            out = name.value
            ole.CoTaskMemFree(ctypes.cast(name, P))
        finally:
            call(res, 2, ok=None)
        return out or ""
    finally:
        for o in (item, dlg):
            if o:
                call(o, 2, ok=None)
        if started:
            ole.CoUninitialize()


def _folder_old(title, _initial=""):
    """The small folder tree of older Windows versions."""
    import ctypes
    from ctypes import wintypes

    class BROWSEINFOW(ctypes.Structure):
        _fields_ = [("hwndOwner", wintypes.HWND), ("pidlRoot", ctypes.c_void_p), ("pszDisplayName", wintypes.LPWSTR),
                    ("lpszTitle", wintypes.LPCWSTR), ("ulFlags", wintypes.UINT), ("lpfn", ctypes.c_void_p),
                    ("lParam", wintypes.LPARAM), ("iImage", ctypes.c_int)]
    disp = ctypes.create_unicode_buffer(260)
    bi = BROWSEINFOW()
    bi.hwndOwner = ctypes.windll.user32.GetForegroundWindow()
    bi.pszDisplayName = ctypes.cast(disp, wintypes.LPWSTR)
    bi.lpszTitle = title
    bi.ulFlags = 0x0001 | 0x0040  # RETURNONLYFSDIRS | NEWDIALOGSTYLE
    ctypes.windll.ole32.CoInitialize(None)
    shell = ctypes.windll.shell32
    shell.SHBrowseForFolderW.restype = ctypes.c_void_p
    pidl = shell.SHBrowseForFolderW(ctypes.byref(bi))
    if not pidl:
        return ""
    path = ctypes.create_unicode_buffer(1024)
    shell.SHGetPathFromIDListW(ctypes.c_void_p(pidl), path)
    ctypes.windll.ole32.CoTaskMemFree(ctypes.c_void_p(pidl))
    return path.value


def open_path(path: str) -> bool:
    """Open a file / folder with its Windows application (Word, Excel, Explorer ...)."""
    try:
        if IS_WIN:
            from ..core import outside
            with outside.clean():                  # AutoCAD or Word must not get the libraries of this EXE
                os.startfile(path)  # noqa: S606
            return True
    except Exception:  # noqa: BLE001
        pass
    return False
