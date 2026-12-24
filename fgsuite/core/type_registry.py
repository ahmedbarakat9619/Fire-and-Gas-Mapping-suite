"""Asset type registry: what picked lines, traced loops and drawn paths can become.

The page builds its "Convert to" list from ``REGISTRY.catalog()`` and never knows the types itself, so a library of
equipment only has to call ``REGISTRY.register(AssetType(...))``: preview, properties, undo and export then work.

Geometry given to ``build`` (see ``cad_select.Selector.geometry``): ``{"pts": [(x, y), ...], "closed": bool}`` or
``{"circle": [x, y, r]}``; loose lines are already joined into loops. ``build(geom, params)`` returns a list of
``cad_convert.Item`` without id / name; the registry fills those.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable

from . import geom_ops as GO
from . import shapes as SH
from . import surface_graph as SG
from .cad_convert import Item
from .tolerances import WORLD


@dataclass
class AssetType:
    key: str
    label: str
    build: Callable                      # (geom, params) -> [Item]
    accepts: tuple = ("closed", "circle")  # "closed" | "open" | "circle"
    group: str = "Basic"
    params: list = field(default_factory=list)   # [{"k", "label", "d", "t": "len" | "int" | "text" | [[value, label]]}]
    help: str = ""
    # ---- library assets (all optional; see asset_library)
    ar: str = ""                         # Arabic label
    category: str = ""                   # card group of the library panel ("" = only in "Convert to")
    place: str = ""                      # point | axis (two clicks) | path | area: how it is drawn
    cls: str = ""                        # class = 3D layer
    occ: str = "solid"                   # solid | porous | pass | null (see OCC)
    make: str = "asset"                  # asset | prism | run | group | zone | leak: what it creates
    solid: Callable | None = None        # (Kit, params, geometry): the closed solids
    items: Callable | None = None        # group: (params, place) -> [Item]
    box: str = "mesh"                    # what the CAD Creation table can hold: box | cylinder | parts | mesh | none
    fit: str = ""                        # sizes taken from picked lines: LW | D | drum | L
    check: Callable | None = None        # (params) -> [warning]


class Registry:
    def __init__(self):
        self._t: dict[str, AssetType] = {}

    def register(self, t: AssetType, replace=False) -> AssetType:
        if t.key in self._t and not replace:
            raise ValueError(f"asset type '{t.key}' exists already")
        self._t[t.key] = t
        return t

    def unregister(self, key):
        self._t.pop(key, None)

    def get(self, key) -> AssetType:
        if key not in self._t:
            raise ValueError(f"unknown asset type '{key}'")
        return self._t[key]

    def catalog(self) -> list:
        """What the page needs to draw the list and the parameter boxes."""
        return [{"key": t.key, "label": t.label, "group": t.group, "accepts": list(t.accepts), "params": t.params,
                 "help": t.help, "ar": t.ar, "category": t.category, "place": t.place, "cls": t.cls, "occ": t.occ,
                 "make": t.make, "box": t.box, "fit": t.fit} for t in self._t.values()]

    def clean(self, key, params=None) -> dict:
        """Every parameter of the type with its right kind, defaults filled in; ValueError names the wrong one."""
        out = {}
        for q in self.get(key).params:
            v, kind = (params or {}).get(q["k"]), q.get("t", "len")
            if v is None or v == "" and kind != "text":
                v = q.get("d")
            if isinstance(kind, list):
                hit = next((o[0] for o in kind if str(o[0]) == str(v) or isinstance(o[0], (int, float)) and _num(v) == o[0]), None)
                if hit is None:
                    raise ValueError(f"{q['label']}: '{v}' is not one of the choices.")
                v = hit
            elif kind == "text":
                v = str(v if v is not None else "")
            elif kind == "openings":
                v = [[*(float(x) for x in o[:4]), str(o[4]) if len(o) > 4 else "opening"] for o in v or []]
            else:
                f = _num(v)
                if f is None or not math.isfinite(f):
                    raise ValueError(f"{q['label']}: '{v}' is not a number.")
                lo, hi = q.get("min"), q.get("max")
                if lo is not None and f < lo or hi is not None and f > hi:
                    raise ValueError(f"{q['label']} must be " + (f"{lo:g} to {hi:g}." if None not in (lo, hi) else
                                                                 f"at least {lo:g}." if lo is not None else f"at most {hi:g}."))
                v = int(round(f)) if kind == "int" else f
            out[q["k"]] = v
        for k in ("kx", "ky"):          # drawn size / size by the parameters, along and across (set by dragging a side)
            f = _num((params or {}).get(k))
            if f is not None and math.isfinite(f) and abs(f - 1) > 1e-6:
                out[k] = round(min(max(f, .02), 50.0), 6)
        return out

    def convert(self, key, geoms, params=None, tol=None) -> tuple:
        """([Item], [message]) - items without ids. Loose lines are welded first when the type wants loops."""
        t = self.get(key)
        p = self.clean(key, params)
        geoms = [{**g, "pts": GO.flatten(g["ctrl"], g.get("closed"))} if g.get("ctrl") else g for g in geoms]
        gs, msg, items = prepare(geoms, tol), [], []
        skipped = 0
        for g in gs:
            kind = "circle" if "circle" in g else "closed" if g["closed"] else "open"
            if kind == "circle" and "circle" not in t.accepts and "closed" in t.accepts:
                g = {"pts": SH.circle_pts(*g["circle"], 48), "closed": True, "layer": g.get("layer", "")}
                kind = "closed"
            if kind not in t.accepts:
                skipped += 1
                continue
            try:
                made = t.build(g, p)
            except ValueError as e:            # one line that cannot become this does not stop the others
                if str(e) not in msg:
                    msg.append(str(e))
                continue
            for it in made:
                it.layer = it.layer or g.get("layer", "") or "(picked)"
                it.src = "convert"
                _keep_arcs(it, g)
                items.append(it)
        if skipped:
            msg.append(f"{skipped} open line(s) left out: '{t.label}' needs a closed outline."
                       if "open" not in t.accepts else f"{skipped} part(s) left out.")
        return items, msg


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def prepare(geoms, tol=None) -> list:
    """Weld loose open lines (per layer) into longer lines and closed loops; closed shapes and circles pass through."""
    tol = WORLD["snap"] if tol is None else tol
    out, loose = [], {}
    for g in geoms:
        if "circle" in g:
            if g["circle"][2] > tol:
                out.append(g)
        elif max(math.dist(g["pts"][0][:2], q[:2]) for q in g["pts"]) <= 1e-6:   # a point: nothing to build from
            continue
        elif g.get("closed"):
            out.append(g)
        else:
            loose.setdefault(g.get("layer", ""), []).append(g["pts"])
    for lay, ps in loose.items():
        for pts, closed in GO.join(ps, tol):
            q = SG.simplify(pts) if closed else pts
            if closed and len(q) < 3:             # a line drawn there and back: keep it as a line
                q, closed = [pts[0], max(pts, key=lambda v: math.dist(v, pts[0]))], False
            out.append({"pts": q, "closed": closed, "layer": lay})
    return out


def _r(v):
    return round(float(v), 4)


def _keep_arcs(it, g):
    """An outline drawn with arcs stays editable as arcs when the shape is that outline."""
    c = g.get("ctrl")
    if not c or not GO.has_arcs(c) or it.kind not in ("prism", "ref") or it.holes or len(GO.flatten(c, g["closed"])) != \
            len(it.pts if it.kind == "prism" else it.path):
        return
    if it.kind == "prism" and SG.area(GO.flatten(c, True)) < 0:
        c = GO.reverse(c, True)
    it.ctrl = [[_r(p[0]), _r(p[1]), round(float(p[2]), 7)] for p in c]


def _pts(P):
    return [[_r(p[0]), _r(p[1])] for p in P]


# ============================================================================ the basic types
def _surface(g, p):
    pts = SH.circle_pts(*g["circle"], 48) if "circle" in g else SG.simplify(g["pts"])
    if len(pts) < 3 or abs(SG.area(pts)) < WORLD["area"]:
        return []
    return [Item(id="", kind="prism", cls=str(p["cls"]), name="", pts=_pts(GO.ccw(pts)), z0=_r(p["z0"]),
                 z1=_r(p["z0"] + p["h"]))]


def _hole(g, p):
    it = _surface(g, {"cls": "pit", "z0": -abs(p["depth"]), "h": abs(p["depth"])})
    for i in it:
        i.mode = "hole"
    return it


def _cylinder(g, p):
    if "circle" in g:
        x, y, r = g["circle"]
        return [Item(id="", kind="vcyl", cls=str(p["cls"]), name="", x=_r(x), y=_r(y), r=_r(r), z0=_r(p["z0"]),
                     z1=_r(p["z0"] + p["h"]))]
    return [_fitted(g["pts"], "vcyl", p)]


def _fitted(pts, shape, p):
    d = SH.fit_shape([tuple(q) for q in pts], shape, p["z0"], p.get("h") or 1.0)
    it = Item(id="", kind=d["kind"], cls=str(p["cls"]), name="")
    for k, v in d.items():
        setattr(it, k, v)
    if it.kind == "run":
        it.z = it.path[0][2]
    return it


def _drum(g, p):
    return [_fitted(g["pts"], "hcyl", p)]


def _sphere(g, p):
    x, y, r = g["circle"] if "circle" in g else (lambda d: (d["x"], d["y"], d["r"]))(
        SH.fit_shape([tuple(q) for q in g["pts"]], "vcyl", 0.0, 1.0))
    return [Item(id="", kind="sphere", cls=str(p["cls"]), name="", x=_r(x), y=_r(y), r=_r(r), z=_r(p["z0"] + r))]


def _pipe(g, p):
    P = g["pts"] + ([g["pts"][0]] if g["closed"] else [])
    P = GO.douglas_peucker(P, WORLD["curve"])
    od = float(p["od"])
    return [Item(id="", kind="run", cls="pipe", name="", path=[[_r(q[0]), _r(q[1]), _r(p["z"])] for q in P], od=_r(od),
                 nps=f"OD {od * 1000:.0f} mm", z=_r(p["z"]))] if len(P) > 1 and od > 0 else []


def wall_region(pts, closed, t, align="centre"):
    """Outline (outer, holes) of a wall of thickness t along a line. align: which side of the walked line the wall is
    on ('left' = the wall lies to the left, the line is its right face). A closed line gives a ring with an opening."""
    a, b = {"centre": (t / 2, -t / 2), "left": (t, 0.0), "right": (0.0, -t)}[align]
    P = GO.clean([q[:2] for q in pts])
    if closed and len(P) > 2:
        R = SG.simplify(P)
        s = 1.0 if SG.area(R) > 0 else -1.0       # left of a counter-clockwise loop is its inside
        lo, hi = sorted((-a * s, -b * s))
        out, inn = GO.offset_region(R, [], hi), GO.offset_region(R, [], lo)
        return [(o, [h[::-1] for h, _ in inn] + hs) for o, hs in out]
    L = GO.offset_path(P, a) if a else [P]
    M = GO.offset_path(P, b) if b else [P]
    if len(L) != 1 or len(M) != 1:
        raise ValueError("The wall is too thick for its bends.")
    ring = list(L[0]) + list(M[0])[::-1]
    return GO._boundary([GO.ccw(ring)], lambda W: W.sum(0) > 0)


def _wall(g, p):
    return [Item(id="", kind="prism", cls=str(p["cls"]), name="", pts=_pts(o), holes=[_pts(h) for h in hs],
                 z0=_r(p["z0"]), z1=_r(p["z0"] + p["h"]))
            for o, hs in wall_region(g["pts"], g["closed"], float(p["t"]), p.get("al") or "centre")]


def _ref(g, p):
    if "circle" in g:
        x, y, r = g["circle"]
        g = {"pts": SH.circle_pts(x, y, r, 48), "closed": True}
    return [Item(id="", kind="ref", cls="reference", name="", path=[[_r(q[0]), _r(q[1]), _r(p["z"])] for q in g["pts"]],
                 closed=bool(g["closed"]), z=_r(p["z"]), occlude=False)]


def _param(k, label, d, t="len"):
    return {"k": k, "label": label, "d": d, "t": t}


Z0, H = _param("z0", "Bottom Z", 0.0), _param("h", "Height", 2.5)
REGISTRY = Registry()
for _t in (
    AssetType("surface", "Surface (extruded outline)", _surface, ("closed", "circle"), "Surfaces",
              [Z0, H, _param("cls", "Class", "equipment", "text")], "Any closed outline with a bottom and a height."),
    AssetType("wall", "Wall (line + thickness)", _wall, ("open", "closed"), "Surfaces",
              [Z0, _param("h", "Height", 3.0), _param("t", "Thickness", 0.2),
               _param("al", "Wall is", "centre", [["centre", "centred on the line"], ["left", "left of the line"],
                                                  ["right", "right of the line"]]),
               _param("cls", "Class", "building", "text")], "The picked lines are the axis or a face of the wall."),
    AssetType("pit", "Pit / opening", _hole, ("closed", "circle"), "Surfaces", [_param("depth", "Depth", 1.0)],
              "Put it on a slab: it cuts the slab around it."),
    AssetType("vcyl", "Vertical cylinder", _cylinder, ("closed", "circle"), "Round shapes",
              [Z0, H, _param("cls", "Class", "vessel", "text")]),
    AssetType("drum", "Horizontal cylinder", _drum, ("closed",), "Round shapes",
              [Z0, _param("cls", "Class", "vessel", "text")], "Length and diameter come from the outline."),
    AssetType("sphere", "Sphere", _sphere, ("closed", "circle"), "Round shapes",
              [Z0, _param("cls", "Class", "vessel", "text")]),
    AssetType("pipe", "Pipe (centre line)", _pipe, ("open", "closed"), "Piping",
              [_param("od", "Outside diameter", 0.1683), _param("z", "CL elevation", 1.0)]),
    AssetType("ref", "Construction line", _ref, ("open", "closed", "circle"), "Reference", [_param("z", "Z", 0.0)],
              "Reference only: snaps work on it, it is not exported and blocks nothing."),
):
    REGISTRY.register(_t)

from . import asset_library as _library  # noqa: E402  (adds the industrial library to REGISTRY)
