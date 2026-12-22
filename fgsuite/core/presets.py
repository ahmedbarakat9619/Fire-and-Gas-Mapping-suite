"""Preset catalogue: ready sizes of library assets, plus the user's own, kept in ``<work folder>/presets.json``.

A preset is JSON data only: ``{"id", "name", "ar", "asset": type, "params": {...}, "leaks": [categories]}`` or, for a saved
configuration of several items, ``{"id", "name", "items": [...], "leaks": [...]}`` with coordinates around its own centre.
Every preset is checked against the registry when it is read: a file from somewhere else cannot bring in anything the
library does not know.
"""
from __future__ import annotations

import json
import math
import os
import re
from dataclasses import asdict

from . import assets as AS
from . import cad_convert as K
from .type_registry import REGISTRY

FORMAT = "fgsuite-presets"
MAX_ITEMS, MAX_FILE = 500, 20_000_000
_LOOKS = ("fp", "fpx", "conf", "reason", "rec_type", "candidate", "lock", "closures", "outline")


def shipped() -> list:
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "presets.json"), encoding="utf8") as fh:
        return json.load(fh)["presets"]


def path_in(workdir: str) -> str:
    return os.path.join(workdir, "presets.json")


def check(p) -> dict:
    """A clean copy of one preset; ValueError says what is wrong with it."""
    if not isinstance(p, dict) or not str(p.get("name") or "").strip():
        raise ValueError("a preset needs a name")
    nm = str(p["name"]).strip()[:120]
    out = {"id": re.sub(r"[^a-z0-9_]+", "_", str(p.get("id") or nm).lower()).strip("_")[:60] or "preset", "name": nm,
           "ar": str(p.get("ar") or "")[:120], "leaks": [str(c) for c in p.get("leaks") or [] if c in AS.LEAK_KINDS]}
    if p.get("asset"):
        full = REGISTRY.clean(p["asset"], p.get("params") or {})
        out["asset"], out["params"] = str(p["asset"]), {k: full[k] for k in (p.get("params") or {}) if k in full}
        return out
    its = p.get("items")
    if not isinstance(its, list) or not its or len(its) > MAX_ITEMS or not all(isinstance(i, dict) for i in its):
        raise ValueError(f"'{nm}' has no asset type and no items")
    out["items"], ids = [], set()
    for d in its:
        it = K.Item.from_dict({k: v for k, v in d.items() if k not in _LOOKS})
        if it.kind not in K.KINDS or it.kind == "asset" and AS._type(it.asset, None) is None:
            raise ValueError(f"'{nm}': unknown item type '{it.asset or it.kind}'")
        try:
            lo, hi = it.zrange()
            ok = all(math.isfinite(float(v)) for q in it.footprint() for v in q[:2]) and math.isfinite(lo + hi)
        except (TypeError, ValueError, IndexError):
            ok = False
        if not ok or it.id in ids:
            raise ValueError(f"'{nm}': item {it.name or it.id} cannot be read")
        ids.add(it.id)
        out["items"].append(asdict(it))
    lk = [K.Leak(**{k: v for k, v in x.items() if k in K.Leak.__dataclass_fields__}) for x in p.get("points") or [] if isinstance(x, dict)]
    out["points"] = [asdict(x) for x in lk]
    return out


def user(workdir: str) -> list:
    """The user's own presets; entries that cannot be read are left out (the file itself is never touched here)."""
    out = []
    try:
        with open(path_in(workdir), encoding="utf8") as fh:
            rows = json.load(fh).get("presets", [])
    except (OSError, ValueError, AttributeError):
        return out
    for p in rows:
        try:
            out.append({**check(p), "own": True})
        except (ValueError, TypeError, KeyError):
            continue
    return out


def catalog(workdir: str) -> list:
    return shipped() + user(workdir)


def _write(workdir, rows):
    os.makedirs(workdir, exist_ok=True)
    tmp = path_in(workdir) + ".tmp"
    with open(tmp, "w", encoding="utf8") as fh:
        json.dump(pack(rows), fh, ensure_ascii=False, indent=1)
    os.replace(tmp, path_in(workdir))


def pack(rows) -> dict:
    return {"format": FORMAT, "version": 1, "presets": [{k: v for k, v in p.items() if k != "own"} for p in rows]}


def add(workdir: str, rows: list) -> list:
    """Check and store presets; a name that exists already gets a number. Returns the stored ones."""
    old = user(workdir)
    ids, names = {p["id"] for p in old} | {p["id"] for p in shipped()}, {p["name"] for p in old}
    new = []
    for p in map(check, rows):
        base, nm, n = p["id"], p["name"], 1
        while p["id"] in ids or p["name"] in names:
            n += 1
            p["id"], p["name"] = f"{base}_{n}", f"{nm} ({n})"
        ids.add(p["id"])
        names.add(p["name"])
        new.append(p)
    _write(workdir, old + new)
    return new


def remove(workdir: str, pid: str) -> bool:
    old = user(workdir)
    left = [p for p in old if p["id"] != pid]
    if len(left) == len(old):
        return False
    _write(workdir, left)
    return True


def read_file(data) -> list:
    """Presets of an export file (its text or the parsed JSON)."""
    if isinstance(data, (str, bytes)):
        if len(data) > MAX_FILE:
            raise ValueError("The preset file is too large.")
        try:
            data = json.loads(data)
        except ValueError:
            raise ValueError("This is not a preset file.") from None
    rows = data.get("presets") if isinstance(data, dict) and data.get("format") == FORMAT else None
    if not isinstance(rows, list) or not rows:
        raise ValueError("This is not a preset file.")
    return [check(p) for p in rows]


def from_selection(s, ids, name: str) -> dict:
    """The selected items as a preset. One library item = its type and sizes; anything else = the items themselves."""
    its = [i for i in s.items if i.id in set(ids) and i.kind not in K.REF_KINDS]
    if not its:
        raise ValueError("Select at least one item of the model first.")
    lk = [k for k in s.leaks if k.parent in {i.id for i in its}]
    if len(its) == 1 and its[0].kind == "asset":
        it = its[0]
        return check({"name": name, "asset": it.asset, "params": {**it.params, "z0": it.z}, "leaks": sorted({k.kind for k in lk})})
    if len(its) == 1 and its[0].kind == "run" and its[0].asset == "pipe_run":
        it = its[0]
        z = [q[2] for q in it.path]
        return check({"name": name, "asset": "pipe_run", "params": {**it.params, "z0": z[0], "z2": z[-1] if abs(z[-1] - z[0]) > 1e-6 else ""}})
    P = [q for i in its for q in i.footprint()]
    cx, cy = [(min(q[k] for q in P) + max(q[k] for q in P)) / 2 for k in (0, 1)]
    keep, rows = {i.id for i in its}, []
    for i in its:
        n = K.Item.from_dict(json.loads(json.dumps(asdict(i))))
        K.move_item(n, -cx, -cy)
        if n.parent not in keep:
            n.parent, n.mode = "", "solid"
        d = asdict(n)
        blank = asdict(K.Item(id="", kind="", cls="", name=""))
        rows.append({k: v for k, v in d.items() if k in ("id", "kind", "cls", "name") or v != blank[k]})
    return check({"name": name, "items": rows, "points": [{**asdict(k), "x": k.x - cx, "y": k.y - cy, "confirmed": False, "status": "pending"} for k in lk]})


def make(p: dict, x=0.0, y=0.0, z=None, rot=0.0, **geo):
    """(items, leaks) of a preset at a place; items of a saved configuration keep temporary ids for their relations."""
    if p.get("asset"):
        made = AS.create(p["asset"], p.get("params"), x=x, y=y, z=z, rot=rot, **geo)
        return made, []
    made = []
    for d in p["items"]:
        n = K.Item.from_dict(json.loads(json.dumps(d)))
        K.rotate_item(n, rot, 0, 0)
        K.move_item(n, x, y, z or 0.0)
        n.group = "@"
        made.append(n)
    c, k = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    pts = [K.Leak(**{**q, "x": x + q["x"] * c - q["y"] * k, "y": y + q["x"] * k + q["y"] * c, "z": q["z"] + (z or 0.0)}) for q in p.get("points", [])]
    return made, pts
