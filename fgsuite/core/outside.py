"""Starting other programs from the single-file EXE.

The EXE unpacks its own Python, C++ and Qt libraries into a folder and tells Windows to look for libraries there first. A program started
from it inherits that: AutoCAD would then load the libraries of the suite in place of its own and stop at once. Whatever is started goes
through ``clean()``, which gives the new program the surroundings it has when it is started from the desktop.
"""
from __future__ import annotations

import contextlib
import os
import sys
import threading

_LOCK = threading.RLock()


def own_folder() -> str:
    """Where the EXE unpacked itself, "" when the suite runs from source."""
    return str(getattr(sys, "_MEIPASS", "") or "")


def environment(env=None, own=None) -> dict:
    """The environment without anything that points into the unpacked EXE."""
    env = dict(os.environ if env is None else env)
    own = own_folder() if own is None else own
    if not own:
        return env
    norm = lambda p: os.path.normcase(os.path.normpath(p.strip().strip('"'))) if p.strip() else ""  # noqa: E731
    base = norm(own)
    inside = lambda p: norm(p) == base or norm(p).startswith(base + os.sep)  # noqa: E731
    out = {}
    for k, v in env.items():
        if k.startswith(("_PYI", "_MEIPASS")):
            continue
        parts = v.split(os.pathsep)
        keep = [p for p in parts if not inside(p)]
        if len(keep) == len(parts):
            out[k] = v
        elif any(p.strip() for p in keep):
            out[k] = os.pathsep.join(keep)
    return out


def _dll_folder(path):
    import ctypes
    ctypes.windll.kernel32.SetDllDirectoryW(ctypes.c_wchar_p(path))


@contextlib.contextmanager
def clean():
    """For the moment in which a program is started: Windows hands over the library folder then. Gives the environment to start it with."""
    own = own_folder()
    if not own:
        yield environment()
        return
    with _LOCK:
        if os.name == "nt":
            _dll_folder(None)
        try:
            yield environment()
        finally:
            if os.name == "nt":
                _dll_folder(own)
