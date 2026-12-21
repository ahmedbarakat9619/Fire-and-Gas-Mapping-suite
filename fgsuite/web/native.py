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


def pick_folder(title="Choose a folder"):
    if not IS_WIN:
        return None
    try:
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
    except Exception:  # noqa: BLE001
        return None


def open_path(path: str) -> bool:
    """Open a file / folder with its Windows application (Word, Excel, Explorer ...)."""
    try:
        if IS_WIN:
            os.startfile(path)  # noqa: S606
            return True
    except Exception:  # noqa: BLE001
        pass
    return False
