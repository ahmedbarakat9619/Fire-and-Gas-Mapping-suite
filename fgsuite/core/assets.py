"""Asset items: from the declared type + parameters + position to closed solids, plan outline, leak points and occlusion.

An item with ``kind == "asset"`` holds only its type key, parameters and position; everything else is compiled here on
demand (cached), so changing one number updates the plan, the 3D view, the exports and the study together.

Occlusion (what a flame detector sees):
  solid   blocks the view                               -> in the obstructions DXF and the box table
  porous  grating, mesh, louvers, racks                 -> the engineer's policy: ``simplified`` (only the real steel: posts,
          beams, rims), ``solid`` (all of it), ``exclude`` (nothing)
  pass    context only: handrails, ladders, guides       -> never exported as an obstruction
  null    excluded study volume (null-zone)              -> a zone of the study, never an obstruction
"""
from __future__ import annotations

import json
import math
from collections import OrderedDict

from . import solids as SO

OCC = ("solid", "porous", "pass", "null")
OCC_HELP = {"solid": "blocks the view of the detectors", "porous": "semi-open: see the export policy",
            "pass": "context only, never an obstruction", "null": "excluded study volume"}
POLICIES = ("simplified", "solid", "exclude")
POLICY_HELP = {"simplified": "export only the real steel (posts, beams, rims)", "solid": "export everything as solid",
               "exclude": "leave it out of the obstructions"}
EXPORT_DEFAULTS = {"units": "m", "porous": "simplified", "tess": 24}
_CACHE: OrderedDict = OrderedDict()
_MAX = 4000


def _type(key, *default):
    from .type_registry import REGISTRY
    try:
        return REGISTRY.get(key)
    except (KeyError, ValueError):
        if default:
            return default[0]
        raise


def follows(it) -> bool:
    """Assets drawn along a line or as an outline have no insertion point: their points are the position."""
    t = _type(it.asset, None)
    return t is not None and t.place in ("path", "area")


def shape_of(it, tess: int = 24) -> SO.Shape:
    """The compiled asset at its place (ValueError = the parameters do not make a shape)."""
    from .type_registry import REGISTRY
    t = REGISTRY.get(it.asset)
    if t.solid is None:
        raise ValueError(f"'{t.label}' has no solid.")
    line = t.place in ("path", "area")
    geo = json.dumps([it.path if t.place == "path" else [], it.closed, it.pts if t.place == "area" else [],
                      it.holes if t.place == "area" else [], bool(it.flip) if line else 0])
    key = (it.asset, id(t), json.dumps(it.params, sort_keys=True, default=str), geo, int(tess))
    s = _CACHE.get(key)
    if s is None:
        p = REGISTRY.clean(it.asset, it.params)
        k = SO.Kit(tess)
        g = {"type": it.asset, "path": [tuple(q[:2]) for q in it.path], "closed": bool(it.closed), "pts": it.pts,
             "holes": it.holes, "flip": bool(it.flip)}
        if t.place == "path":
            g["path"] = _tidy(g["path"], g["closed"])
        t.solid(k, p, g)
        s = k.done()
        if "kx" in p or "ky" in p:
            round_x = t.category in ("Piping", "Valves", "Piping specials")
            s = SO.stretch(s, p.get("kx", 1.0), p.get("ky", 1.0), round_x, p.get("ax") == "v")
        if not s.parts:
            raise ValueError(f"'{t.label}' has no volume with these sizes.")
        _CACHE[key] = s
        if len(_CACHE) > _MAX:
            _CACHE.popitem(last=False)
    else:
        _CACHE.move_to_end(key)
    at = (0.0, 0.0, it.z, 0.0, False) if line else (it.x, it.y, it.z, it.rot, bool(it.flip))
    q = _CACHE.get((key, at))
    if q is None:
        q = _CACHE[(key, at)] = SO.place(s, *at)
        if len(_CACHE) > _MAX:
            _CACHE.popitem(last=False)
    else:
        _CACHE.move_to_end((key, at))
    return q


def _tidy(P, closed):
    out = []
    for q in P:
        if not out or math.dist(q, out[-1]) > 1e-4:
            out.append(q)
    if closed and len(out) > 2 and math.dist(out[0], out[-1]) <= 1e-4:
        out.pop()
    if len(out) < 2:
        raise ValueError("The line has no length.")
    return out


def safe_shape(it, tess=24):
    """(shape or None, reason)"""
    try:
        return shape_of(it, tess), ""
    except (ValueError, KeyError, TypeError, ZeroDivisionError, IndexError) as e:
        return None, str(e.args[0]) if e.args else type(e).__name__


# ============================================================================ occlusion
def occ_of(it) -> str:
    """Occlusion class of any item. Items of older files only know ``occlude``: False was an open item."""
    if it.occ in OCC:
        return it.occ
    return "solid" if it.occlude else "porous"


def policy_of(it, opts=None) -> str:
    if it.policy in POLICIES:
        return it.policy
    return (opts or {}).get("porous") or EXPORT_DEFAULTS["porous"]


def blocks(it, part=None, opts=None) -> bool:
    """Is this item (or one part of it) an obstruction in the exports and in the study?"""
    o = (part.occ if part is not None else "") or occ_of(it)
    if occ_of(it) in ("pass", "null"):
        return False
    if o == "solid":
        return True
    if o != "porous":
        return False
    pol = policy_of(it, opts)
    return pol == "solid" or pol == "simplified" and part is not None and part.role != "panel" and it.asset != ""


def split_parts(it, shape, opts=None):
    """(parts that block the view, parts that are only seen)"""
    a = [p for p in shape.parts if blocks(it, p, opts)]
    return a, [p for p in shape.parts if not any(p is q for q in a)]


# ============================================================================ making items
def create(key, params=None, x=0.0, y=0.0, z=None, rot=0.0, path=None, closed=False, pts=None, holes=None, flip=False) -> list:
    """Items (without id / name) of a library type; zones and leak points come from ``create_zone`` / ``create_leak``."""
    from .cad_convert import Item
    from .type_registry import REGISTRY
    t = REGISTRY.get(key)
    p = REGISTRY.clean(key, params)
    z = float(p.pop("z0", 0.0) if z is None else z)
    p.pop("z0", None)
    r = lambda v: round(float(v), 4)  # noqa: E731
    if t.place == "path" and (not path or len(path) < 2):
        raise ValueError(f"'{t.label}' follows a line: draw at least two points.")
    if t.place == "area" and (not pts or len(pts) < 3):
        raise ValueError(f"'{t.label}' needs an outline.")
    pl = {"x": x, "y": y, "z": z, "rot": rot, "path": path, "closed": closed, "pts": pts, "holes": holes or []}
    if t.items is not None:
        made = t.items(p, pl)
    elif t.make in ("zone", "leak"):
        raise ValueError(f"'{t.label}' is not an item.")
    else:
        it = Item(id="", kind="asset", cls=t.cls, name="", x=r(x), y=r(y), z=r(z), rot=round(float(rot) % 360, 6), flip=bool(flip))
        it.params = p
        if t.place == "path":
            it.path = [[r(q[0]), r(q[1]), r(z)] for q in path]
            it.closed = bool(closed)
            it.x = it.y = it.rot = 0.0
        elif t.place == "area":
            it.pts = [[r(q[0]), r(q[1])] for q in pts]
            it.holes = [[[r(q[0]), r(q[1])] for q in h] for h in holes or []]
            it.x = it.y = it.rot = 0.0
        made = [it]
    for it in made:
        it.asset = it.asset or key
        ty = REGISTRY.get(it.asset)
        it.cls = it.cls or ty.cls
        it.occ = it.occ or ty.occ
        it.occlude = it.occ == "solid"
        it.src = it.src or "library"
        it.layer = it.layer or "(library)"
        if it.kind == "asset":
            refresh(it, strict=True)
    return made


def refresh(it, strict=False):
    """Bottom / top of an asset from its solids (kept in z0 / z1 for tables, stacking and the page)."""
    s, why = safe_shape(it)
    if s is None:
        if strict:
            raise ValueError(why)
        return
    lo, hi = s.bounds()
    it.z0, it.z1 = round(lo[2], 4), round(hi[2], 4)


def warnings(it) -> list:
    t = _type(it.asset, None)
    return t.check(t_params(it)) if t is not None and t.check else []


def t_params(it):
    from .type_registry import REGISTRY
    return REGISTRY.clean(it.asset, it.params)


# ============================================================================ leak points
LEAK_STATES = ("pending", "confirmed", "rejected")
LEAK_KINDS = ("flange", "valve", "seal", "vent", "drain", "small_bore", "closure", "instrument", "other")


def leak_points(it) -> list:
    """[(x, y, z, category, name)] of an asset at its place; [] for plain items."""
    if it.kind != "asset":
        return []
    s, _ = safe_shape(it)
    return s.leaks if s else []


def anchored(it, name):
    """Present position of a named leak point of an item, None when it no longer has it."""
    return next((q[:3] for q in leak_points(it) if q[4] == name), None)
