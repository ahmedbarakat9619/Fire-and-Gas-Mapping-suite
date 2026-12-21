"""DXF -> Detect3D converter (engine of the local web tool, ``python -m fgsuite.web``).

Generic for any drawing / project:
  1. open a DXF (units inferred, layers listed), give every layer a ROLE (piping / equipment / building /
     structure / annotation = 2D only / hide); roles are guessed from the layer names and editable;
  2. pick the plot window and the origin (local frame: metres, X = East, Y = North, optional rotation);
  3. recognise -> editable ITEMS (proposals, the engineer confirms):
       pipe   : two parallel edge lines spaced by an NPS OD, or one wide polyline (piping.recognise)
       valve  : gap in both pipe edges 0.2-1.2 m long
       prism  : any CLOSED outline (closed polyline or a loop of lines/arcs) -> extruded footprint
                (equipment, skids, buildings, walls, platforms...) - rectangles are just 4-point prisms
       vcyl   : circle of r >= 0.25 m -> vertical cylinder (vessel, tank, column, drum)
     plus LEAK-SOURCE candidates (small circles on pipes, open ends of large runs) - never auto-confirmed;
  4. export: AutoCAD/Detect3D-safe 2D DXF (local metres, study overlays), 3D obstruction DXF (3DFACE), Detect3D
     CAD-Creation box table (xlsx), overlay check PNG, items/leaks CSV and a session JSON to continue later.
All DXF outputs are written from primitives into a fresh R2010 document and pass a strict check
(audit 0/0, no foreign XDATA / undefined linetypes / styles / layers).
"""
from __future__ import annotations

import csv
import json
import math
import os
import re
from dataclasses import asdict, dataclass, field

import ezdxf

from . import cad as C
from . import piping as P

ROLES = ("auto", "piping", "equipment", "building", "structure", "annotation", "hide")
ROLE_HELP = {
    "auto": "all recognisers (pipes, closed outlines, vessels)",
    "piping": "pipes, valves, small-bore connections",
    "equipment": "closed outlines -> equipment boxes/prisms, big circles -> vessels",
    "building": "closed outlines -> buildings / rooms / walls",
    "structure": "closed outlines -> platforms, pipe racks, supports, other obstructions",
    "annotation": "kept in the 2D drawing only (texts, dims, fences, grids...)",
    "hide": "removed from the outputs",
}
_KW = [  # (role, keywords) - first match wins; matched against the upper-case layer name
    ("hide", ("DEFPOINTS", "VIEWPORT", "VPORT", "TITLE", "BORDER", "FRAME", "XREF", "LOGO", "REVISION")),
    ("annotation", ("TEXT", "TXT", "DIM", "ANNO", "HATCH", "NOTE", "GRID", "AXIS", "CENTER", "CENTRE", "LEADER",
                    "TAG", "BUBBLE", "SYMB", "NORTH", "ARROW", "FENCE", "BOUNDARY", "LIMIT", "ROAD", "MATCH",
                    "CLOUD", "COORD", "LEGEND", "TABLE")),
    ("piping", ("PIP", "PIPE", "VALVE", "VLV", "FLANGE", "FLG", "LINE-", "P_", "INST")),
    ("equipment", ("EQUIP", "EQPT", "EQP", "VESSEL", "TANK", "DRUM", "PUMP", "COMP", "SKID", "EXCH", "FILTER",
                   "HEATER", "SEPARATOR", "SCRUB", "COLUMN", "TRAP", "PACKAGE", "MACH")),
    ("building", ("BUILD", "BLDG", "WALL", "ROOM", "SHELTER", "HOUSE", "CABIN", "KIOSK", "SUBSTATION")),
    ("structure", ("STRUCT", "STEEL", "CONC", "PLATFORM", "RACK", "SUPPORT", "SLEEPER", "FOUND", "PIT", "DYKE",
                   "BUND", "STAIR", "LADDER", "GRATING")),
]
LAYER_3D = {"pipe": "D3D_PIPES", "valve": "D3D_VALVES", "equipment": "D3D_EQUIPMENT", "building": "D3D_BUILDINGS",
            "structure": "D3D_STRUCTURES", "vessel": "D3D_VESSELS"}
COLOR_3D = {"D3D_PIPES": 4, "D3D_VALVES": 1, "D3D_EQUIPMENT": 30, "D3D_BUILDINGS": 8, "D3D_STRUCTURES": 9,
            "D3D_VESSELS": 5}


def guess_role(layer: str) -> str:
    u = layer.upper()
    for role, kws in _KW:
        if any(k in u for k in kws):
            return role
    return "auto"


@dataclass
class Defaults:
    pipe_cl_z: float = 1.0       # m, used when no CL/BOP/TOP text is near a run
    equipment_h: float = 2.5     # extruded height for equipment outlines
    building_h: float = 3.0
    structure_h: float = 1.0
    vessel_h: float = 3.0
    min_outline_m: float = 0.3   # smaller closed outlines are symbols, not obstructions
    min_vessel_r: float = 0.25   # circles at least this radius -> vertical cylinders
    suspect_pipe_od: float = 0.45  # runs this big on 'auto' layers without an elevation text are probably walls


@dataclass
class Item:
    id: str
    kind: str            # pipe | valve | prism | vcyl
    cls: str             # pipe | valve | equipment | building | structure | vessel  (-> 3D layer)
    name: str
    layer: str = ""
    include: bool = True
    note: str = ""
    # pipe: x1 y1 x2 y2 z (centre line) od nps ; valve: x y z lx ly lz ; prism: pts z0 z1 ; vcyl: x y r z0 z1
    x1: float = 0.0
    y1: float = 0.0
    x2: float = 0.0
    y2: float = 0.0
    z: float = 0.0
    od: float = 0.0
    nps: str = ""
    x: float = 0.0
    y: float = 0.0
    lx: float = 0.0
    ly: float = 0.0
    lz: float = 0.0
    r: float = 0.0
    z0: float = 0.0
    z1: float = 0.0
    pts: list = field(default_factory=list)

    @classmethod
    def from_dict(cls, d):
        it = cls(id=str(d.get("id", "")), kind=d.get("kind", "prism"), cls=d.get("cls", "equipment"),
                 name=d.get("name", ""))
        for k, v in d.items():
            if hasattr(it, k) and k not in ("id",):
                setattr(it, k, v)
        return it

    def footprint(self):
        """Plan polygon (local m) for previews / hit tests."""
        if self.kind == "pipe":
            L = math.hypot(self.x2 - self.x1, self.y2 - self.y1) or 1e-9
            nx, ny = -(self.y2 - self.y1) / L * self.od / 2, (self.x2 - self.x1) / L * self.od / 2
            return [(self.x1 + nx, self.y1 + ny), (self.x2 + nx, self.y2 + ny), (self.x2 - nx, self.y2 - ny),
                    (self.x1 - nx, self.y1 - ny)]
        if self.kind == "valve":
            return [(self.x - self.lx / 2, self.y - self.ly / 2), (self.x + self.lx / 2, self.y - self.ly / 2),
                    (self.x + self.lx / 2, self.y + self.ly / 2), (self.x - self.lx / 2, self.y + self.ly / 2)]
        if self.kind == "vcyl":
            return [(self.x + self.r * math.cos(t / 24 * 2 * math.pi), self.y + self.r * math.sin(t / 24 * 2 * math.pi))
                    for t in range(24)]
        return [tuple(p) for p in self.pts]


@dataclass
class Leak:
    tag: str
    x: float
    y: float
    z: float = 1.0
    kind: str = "small_bore"
    confirmed: bool = False
    note: str = ""


@dataclass
class Session:
    source: str = ""
    name: str = ""
    settings: dict = field(default_factory=dict)      # CadSettings as dict
    roles: dict = field(default_factory=dict)         # layer -> role
    defaults: dict = field(default_factory=lambda: asdict(Defaults()))
    items: list = field(default_factory=list)         # list[Item]
    leaks: list = field(default_factory=list)         # list[Leak]
    zones: list = field(default_factory=list)         # optional [{name,x0,y0,x1,y1}]
    info: dict = field(default_factory=dict)

    # ------------------------------------------------------------------ persistence
    def to_json(self) -> dict:
        d = asdict(self)
        return d

    @classmethod
    def from_json(cls, d: dict) -> "Session":
        s = cls()
        for k in ("source", "name", "settings", "roles", "defaults", "zones", "info"):
            if k in d:
                setattr(s, k, d[k])
        s.items = [Item.from_dict(x) for x in d.get("items", [])]
        s.leaks = [Leak(**{k: v for k, v in x.items() if k in Leak.__dataclass_fields__}) for x in d.get("leaks", [])]
        return s

    def save(self, path: str):
        with open(path, "w", encoding="utf8") as fh:
            json.dump(self.to_json(), fh, indent=1)
        return path

    @classmethod
    def load(cls, path: str) -> "Session":
        with open(path, encoding="utf8") as fh:
            return cls.from_json(json.load(fh))

    # ------------------------------------------------------------------ helpers
    def cad_settings(self) -> C.CadSettings:
        st = C.CadSettings.from_dict(self.settings)
        st.source = self.source
        st.skip_layers = [l for l, r in self.roles.items() if r == "hide"]
        return st

    def d(self) -> Defaults:
        df = Defaults()
        for k, v in (self.defaults or {}).items():
            if hasattr(df, k):
                setattr(df, k, float(v))
        return df


# ============================================================================ open
def open_drawing(path: str) -> Session:
    doc = C.read(path)
    info = C.inspect(doc)
    s = Session(source=os.path.abspath(path), name=os.path.splitext(os.path.basename(path))[0])
    s.settings = C.CadSettings(source=s.source, units=info.suggested_units).to_dict()
    layers = sorted(info.layers)
    s.roles = {l: guess_role(l) for l in layers}
    s.info = {"insunits": info.insunits, "extmin": list(info.extmin), "extmax": list(info.extmax),
              "n_entities": info.n_entities, "layers": info.layers, "suggested_units": info.suggested_units,
              "units_reason": info.units_reason, "dxfversion": doc.dxfversion}
    return s


# ============================================================================ recognise
def recognise(s: Session) -> dict:
    doc = C.read(s.source)
    st = s.cad_settings()
    df = s.d()
    roles = s.roles
    role_of = lambda lay: roles.get(lay, "auto")  # noqa: E731
    items, leaks = [], []

    # ---- piping: only on piping + auto layers
    pst = C.CadSettings.from_dict(st.to_dict())
    pst.skip_layers = [l for l, r in roles.items() if r not in ("piping", "auto")]
    rec = P.recognise(doc, pst)
    # elevation texts usually sit on text / annotation layers: read them from every layer that is not hidden
    tf0 = st.transform()
    all_texts = []
    for e in doc.modelspace():
        lay = e.dxf.get("layer", "0")
        if role_of(lay) == "hide" or not C.entity_in_window(e, st.window):
            continue
        for v in C.flatten(e):
            if v.dxftype() in ("TEXT", "MTEXT", "ATTRIB"):
                try:
                    p_ = v.dxf.insert
                    all_texts.append(((v.plain_text() if v.dxftype() == "MTEXT" else v.dxf.text),
                                      *tf0.to_local(p_.x, p_.y)))
                except Exception:  # noqa: BLE001
                    pass
    rec.elevations = P.parse_elevations(all_texts, C.UNITS.get(st.units, 1.0))
    el = P.attach_elevations(rec.runs, rec.elevations)
    for i, r in enumerate(rec.runs):
        (x1, y1), (x2, y2) = r.endpoints()
        z, src = el.get(i, (df.pipe_cl_z, "default elevation"))
        inc, note = True, src
        if role_of(r.layer) == "auto" and r.od >= df.suspect_pipe_od and i not in el:
            inc, note = False, f"suspect: {r.nps} on layer '{r.layer}' without elevation text - wall/fence? (excluded)"
        items.append(Item(id=f"P{i + 1:03d}", kind="pipe", cls="pipe", name=f"P{i + 1:03d} {r.nps}", layer=r.layer,
                          include=inc, note=note, x1=round(x1, 4), y1=round(y1, 4), x2=round(x2, 4), y2=round(y2, 4),
                          z=round(z, 4), od=r.od, nps=r.nps))
    _network_filter(items, roles, el)
    nv = 0
    for g in rec.gaps:
        k = P.gap_kind(g)
        if k == "tee":
            continue
        x, y = g.point()
        z = df.pipe_cl_z
        for it in items:
            if it.kind == "pipe" and it.od == g.od and P.dist_point_run(x, y, _as_run(it)) < 0.05:
                z = it.z
                break
        a = math.radians(g.angle)
        along_x = abs(math.cos(a)) >= abs(math.sin(a))
        L, W = g.length, max(g.od * 1.6, 0.15)
        host = [it for it in items if it.kind == "pipe" and it.od == g.od and P.dist_point_run(x, y, _as_run(it)) < g.length]
        v_inc = any(it.include for it in host) if host else True
        nv += 1
        items.append(Item(id=f"V{nv:03d}", kind="valve", cls="valve", name=f"V{nv:03d} {g.nps} {k}", include=v_inc,
                          note=f"gap {g.length:.2f} m in a {g.nps} run", x=round(x, 4), y=round(y, 4), z=round(z, 4),
                          lx=round(L if along_x else W, 3), ly=round(W if along_x else L, 3), lz=round(W, 3)))
    live_runs = [r for r, it in zip(rec.runs, [i for i in items if i.kind == "pipe"]) if it.include]
    for c in P.leak_candidates(live_runs, rec.gaps, rec.circles):
        z = df.pipe_cl_z
        best = None
        for it in items:
            if it.kind == "pipe" and it.include:
                d = P.dist_point_run(c["x"], c["y"], _as_run(it))
                if best is None or d < best[0]:
                    best = (d, it)
        if best:
            z = best[1].z
        pre = "SB" if c["kind"] == "small_bore" else "L"
        leaks.append(Leak(tag=f"{pre}-{len(leaks) + 1:02d}", x=c["x"], y=c["y"], z=round(z, 3), kind=c["kind"],
                          confirmed=False, note=c.get("why", "")))

    # ---- closed outlines and vessels on equipment / building / structure / auto layers
    outline_roles = ("equipment", "building", "structure", "auto")
    tf = st.transform()
    polys, circles, texts = [], [], []
    loose = []  # (layer, (x1,y1), (x2,y2)) straight pieces for loop finding
    for e in doc.modelspace():
        lay = e.dxf.get("layer", "0")
        if role_of(lay) not in outline_roles + ("annotation", "piping"):
            continue
        if not C.entity_in_window(e, st.window):
            continue
        for v in C.flatten(e):
            t = v.dxftype()
            vl = v.dxf.get("layer", lay)
            vl = lay if vl == "0" else vl
            if t in ("TEXT", "MTEXT"):
                continue
            if role_of(vl) not in outline_roles:
                continue
            try:
                if t == "CIRCLE":
                    cw = v.ocs().to_wcs(v.dxf.center)      # mirrored blocks: OCS -> WCS
                    circles.append((vl, *tf.to_local(cw.x, cw.y), v.dxf.radius * tf.scale))
                elif t in ("LWPOLYLINE", "POLYLINE"):
                    closed = bool(getattr(v, "closed", False) or getattr(v, "is_closed", False))
                    pts = [tf.to_local(x, y) for x, y in C._flat(v, 0.002)]
                    if len(pts) > 2 and (closed or math.dist(pts[0], pts[-1]) < 0.01):
                        polys.append((vl, _dedup(pts)))
                    else:
                        for a_, b_ in zip(pts, pts[1:]):
                            loose.append((vl, a_, b_))
                elif t in ("LINE", "ARC"):
                    pts = [tf.to_local(x, y) for x, y in C._flat(v, 0.01)] if t == "ARC" else \
                        [tf.to_local(v.dxf.start.x, v.dxf.start.y), tf.to_local(v.dxf.end.x, v.dxf.end.y)]
                    for a_, b_ in zip(pts, pts[1:]):
                        loose.append((vl, a_, b_))
            except Exception:  # noqa: BLE001
                continue
    polys += _loops(loose)
    texts = all_texts

    # drop outlines that are just pipe bodies (two edges + end caps) or valve symbols
    pipe_items = [it for it in items if it.kind == "pipe"]
    kept = []
    for lay, pts in polys:
        bb = _bbox(pts)
        w, h = bb[2] - bb[0], bb[3] - bb[1]
        if min(w, h) < df.min_outline_m and role_of(lay) == "auto":
            continue
        if min(w, h) < 0.05:
            continue
        if any(_is_pipe_body(pts, it) for it in pipe_items):
            continue
        kept.append((lay, pts))
    # nested outlines of the same class (wall inner face, equipment detail) -> keep the outer one
    kept.sort(key=lambda t: -abs(_area(t[1])))
    outer = []
    for lay, pts in kept:
        cls = _cls_for(role_of(lay))
        if any(_cls_for(role_of(ol)) == cls and _inside(pts, op) for ol, op in outer):
            continue
        outer.append((lay, pts))
    n = {"equipment": 0, "building": 0, "structure": 0, "vessel": 0}
    for lay, pts in outer:
        cls = _cls_for(role_of(lay))
        n[cls] += 1
        h = {"equipment": df.equipment_h, "building": df.building_h, "structure": df.structure_h}[cls]
        h, why = _height_from_text(texts, pts, h, C.UNITS.get(st.units, 1.0))
        pre = {"equipment": "EQ", "building": "BLD", "structure": "ST"}[cls]
        inc, sus = True, ""
        bbx = _bbox(pts)
        if role_of(lay) == "auto" and len(pts) > 100:
            inc, sus = False, "suspect: revision cloud / curved symbol? (excluded) - "
        elif role_of(lay) == "auto" and max(bbx[2] - bbx[0], bbx[3] - bbx[1]) < 0.8:
            inc, sus = False, "suspect: small symbol (tag / support / marker)? (excluded) - "
        items.append(Item(id=f"{pre}{n[cls]:03d}", kind="prism", cls=cls, name=f"{pre}{n[cls]:03d}", layer=lay,
                          include=inc, note=f"{sus}closed outline on '{lay}' ({len(pts)} pts); {why}",
                          pts=[[round(x, 4), round(y, 4)] for x, y in pts], z0=0.0, z1=round(h, 3)))
    for lay, x, y, r in circles:
        if r < df.min_vessel_r:
            continue
        if any(math.hypot(x - c2[1], y - c2[2]) < 1e-3 and c2[3] > r for c2 in circles):
            continue  # concentric smaller circle (nozzle / shell thickness)
        n["vessel"] += 1
        h, why = _height_from_text(texts, _circle_pts(x, y, r), df.vessel_h, C.UNITS.get(st.units, 1.0))
        items.append(Item(id=f"VS{n['vessel']:03d}", kind="vcyl", cls="vessel", name=f"VS{n['vessel']:03d}",
                          layer=lay, note=f"circle r={r:.2f} m on '{lay}'; {why}", x=round(x, 4), y=round(y, 4),
                          r=round(r, 4), z0=0.0, z1=round(h, 3)))
    # remove prisms that coincide with a vessel circle (circle drawn as polyline + circle)
    s.items, s.leaks = items, leaks
    summary = {k: sum(1 for it in items if it.cls == k) for k in ("pipe", "valve", "equipment", "building",
                                                                     "structure", "vessel")}
    summary["excluded"] = sum(1 for it in items if not it.include)
    summary["leak_candidates"] = len(leaks)
    summary["elevation_texts"] = len(rec.elevations)
    return summary


def _network_filter(items, roles, el):
    """Pipe runs on 'auto' layers that are not connected to the main piping network are excluded (walls, fences,
    details, legends drawn as parallel lines). The main network = connected group with runs on piping layers or with
    elevation texts, else the longest group."""
    from .cad_study import _seg_dist
    pipes = [it for it in items if it.kind == "pipe" and it.include]   # suspects do not bridge networks
    n = len(pipes)
    if n < 2:
        return
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i, a in enumerate(pipes):
        for j in range(i + 1, n):
            b = pipes[j]
            tol = max(a.od, b.od) + 2.6   # valves, GOVs, IJs and fittings leave gaps up to ~2.5 m in the drawing
            ea, eb = ((a.x1, a.y1), (a.x2, a.y2)), ((b.x1, b.y1), (b.x2, b.y2))
            if any(_seg_dist(e, *eb) <= tol for e in ea) or any(_seg_dist(e, *ea) <= tol for e in eb):
                parent[find(i)] = find(j)
    groups = {}
    for i, it in enumerate(pipes):
        groups.setdefault(find(i), []).append(i)

    def score(g):
        L = sum(math.hypot(pipes[i].x2 - pipes[i].x1, pipes[i].y2 - pipes[i].y1) for i in g)
        good = any(roles.get(pipes[i].layer, "auto") == "piping" or "default" not in pipes[i].note for i in g)
        return L * (100 if good else 1)
    main = max(groups.values(), key=score)
    for i, it in enumerate(pipes):
        if i not in main and roles.get(it.layer, "auto") == "auto" and it.include:
            it.include = False
            it.note = f"not connected to the main piping network (excluded) - {it.note}"


def _as_run(it: Item):
    ang = math.degrees(math.atan2(it.y2 - it.y1, it.x2 - it.x1)) % 180.0
    a = math.radians(ang)
    c, s_ = math.cos(a), math.sin(a)
    u1, u2 = it.x1 * c + it.y1 * s_, it.x2 * c + it.y2 * s_
    v = -it.x1 * s_ + it.y1 * c
    return P.Run(ang, v, min(u1, u2), max(u1, u2), it.od, it.nps, it.layer)


def _cls_for(role: str) -> str:
    return {"building": "building", "structure": "structure"}.get(role, "equipment")


def _dedup(pts, tol=1e-4):
    out = []
    for p in pts:
        if not out or math.dist(out[-1], p) > tol:
            out.append(tuple(p))
    if len(out) > 2 and math.dist(out[0], out[-1]) <= tol:
        out.pop()
    return out


def _bbox(pts):
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def _area(pts):
    return 0.5 * sum(pts[i - 1][0] * pts[i][1] - pts[i][0] * pts[i - 1][1] for i in range(len(pts)))  # >0 = CCW


def _pip(x, y, pts):
    inside = False
    j = len(pts) - 1
    for i in range(len(pts)):
        xi, yi = pts[i]
        xj, yj = pts[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi:
            inside = not inside
        j = i
    return inside


def _inside(inner, outer):
    return all(_pip(x, y, outer) for x, y in inner)


def _circle_pts(x, y, r, n=24):
    return [(x + r * math.cos(t / n * 2 * math.pi), y + r * math.sin(t / n * 2 * math.pi)) for t in range(n)]


def _is_pipe_body(pts, it: Item) -> bool:
    """Outline whose points all lie within OD/2 (+tol) of a pipe centre line = the pipe itself or a symbol on it."""
    run = _as_run(it)
    tol = it.od / 2 + 0.03
    return all(P.dist_point_run(x, y, run) <= tol for x, y in pts)


def _loops(loose, tol=0.01, max_len=40):
    """Closed loops formed by separate LINE/ARC pieces (rectangles drawn with 4 lines, rooms, skids...)."""
    from collections import defaultdict
    key = lambda p: (round(p[0] / tol), round(p[1] / tol))  # noqa: E731
    adj = defaultdict(list)
    for idx, (lay, a, b) in enumerate(loose):
        if math.dist(a, b) < 1e-6:
            continue
        adj[key(a)].append((idx, key(b), b))
        adj[key(b)].append((idx, key(a), a))
    used, loops = set(), []
    for start, edges in list(adj.items()):
        if len(edges) != 2:
            continue
        for e0 in edges:
            if e0[0] in used:
                continue
            path_e, path_p = [e0[0]], [loose[e0[0]][1] if key(loose[e0[0]][1]) == start else loose[e0[0]][2]]
            cur, prev_e = e0[1], e0[0]
            path_p.append(e0[2])
            ok = False
            while len(path_e) <= max_len:
                if cur == start:
                    ok = True
                    break
                nxt = [e for e in adj[cur] if e[0] != prev_e]
                if len(adj[cur]) != 2 or not nxt:
                    break
                e = nxt[0]
                path_e.append(e[0])
                path_p.append(e[2])
                prev_e, cur = e[0], e[1]
            if ok and len(path_e) >= 3:
                used.update(path_e)
                lay = loose[path_e[0]][0]
                pts = _dedup(path_p)
                if len(pts) >= 3 and abs(_area(pts)) > 1e-4:
                    loops.append((lay, pts))
    return loops


_H_RX = [(re.compile(r"\b(?:H|HT|HEIGHT)\s*[=:]?\s*([+]?\d+(?:\.\d+)?)", re.I), "height"),
         (re.compile(r"\b(?:T\.?O\.?S\.?|TOP\s*(?:OF\s*\w+\s*)?EL\.?|T\.?O\.?C\.?)\s*[=:+]?\s*([+]?\d+(?:\.\d+)?)", re.I),
          "top")]


def _height_from_text(texts, pts, default_h, unit_scale):
    bb = _bbox(pts)
    for txt, x, y in texts:
        if not (bb[0] <= x <= bb[2] and bb[1] <= y <= bb[3]) or not _pip(x, y, pts):
            continue
        t = " ".join(str(txt).split())
        for rx, kind in _H_RX:
            m = rx.search(t)
            if m:
                v = float(m.group(1))
                v = v * unit_scale if v > 50 else v
                if 0.1 <= v <= 60:
                    return v, f"height from text '{t}'"
    return default_h, f"default height {default_h} m - CHECK"


# ============================================================================ geometry for the viewer
def viewer_geometry(s: Session, limit: int = 60000, ndp: int = 3) -> dict:
    """Whole drawing in local metres (current units / origin / rotation), grouped by layer, for the web canvas."""
    idx = C.get_index(s.source)
    st = s.cad_settings()
    hide = {l.lower() for l, r in s.roles.items() if r == "hide"}
    import numpy as np
    m = np.ones(len(idx.polys), bool)
    if hide and len(idx.layers):
        m &= np.array([str(l).lower() not in hide for l in idx.layers], bool)
    ids = np.nonzero(m)[0]
    if len(ids) > limit:
        size = (idx.bbox[ids, 2] - idx.bbox[ids, 0]) + (idx.bbox[ids, 3] - idx.bbox[ids, 1])
        ids = ids[np.argsort(-size)[:limit]]
    tf = st.transform()
    c, s_ = math.cos(math.radians(tf.rot_deg)), math.sin(math.radians(tf.rot_deg))
    R_ = np.array([[c, s_], [-s_, c]]) * tf.scale
    o = np.array([tf.origin_x, tf.origin_y])
    layers = sorted(set(str(l) for l in idx.layers))
    lid = {l: i for i, l in enumerate(layers)}
    out = []
    for i in ids:
        q = (idx.polys[i] - o) @ R_
        out.append([lid[str(idx.layers[i])], np.round(q, ndp).ravel().tolist()])
    win = None
    if st.window:
        x0, y0, x1, y1 = st.window
        corners = [tf.to_local(x, y) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
        win = [[round(a, ndp), round(b, ndp)] for a, b in corners]
    return {"layers": layers, "polys": out, "window": win, "truncated": int(m.sum()) > limit}


def set_window_local(s: Session, x0, y0, x1, y1):
    """Window given in local metres (as drawn on the canvas) -> stored in drawing units."""
    tf = s.cad_settings().transform()
    pts = [tf.to_drawing(x, y) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    s.settings["window"] = [min(xs), min(ys), max(xs), max(ys)]


def set_origin_local(s: Session, x, y):
    """New origin at a point picked on the canvas (local metres of the current frame)."""
    tf = s.cad_settings().transform()
    ox, oy = tf.to_drawing(x, y)
    _shift_study(s, -x, -y)
    s.settings["origin_x"], s.settings["origin_y"] = ox, oy


def set_units(s: Session, units: str):
    old = s.cad_settings().transform()
    s.settings["units"] = units
    new = s.cad_settings().transform()
    if s.items or s.leaks:  # keep study items on the drawing
        _remap_study(s, old, new)


def set_rotation(s: Session, rot_deg: float):
    old = s.cad_settings().transform()
    s.settings["rot_deg"] = float(rot_deg)
    new = s.cad_settings().transform()
    if s.items or s.leaks:
        _remap_study(s, old, new)


def _shift_study(s, dx, dy):
    for it in s.items:
        it.x1 += dx; it.x2 += dx; it.x += dx; it.y1 += dy; it.y2 += dy; it.y += dy  # noqa: E702
        it.pts = [[p[0] + dx, p[1] + dy] for p in it.pts]
    for lk in s.leaks:
        lk.x += dx; lk.y += dy  # noqa: E702
    for z in s.zones:
        z["x0"] += dx; z["x1"] += dx; z["y0"] += dy; z["y1"] += dy  # noqa: E702


def _remap_study(s, old, new):
    f = lambda x, y: new.to_local(*old.to_drawing(x, y))  # noqa: E731
    k = new.scale / old.scale
    for it in s.items:
        it.x1, it.y1 = f(it.x1, it.y1); it.x2, it.y2 = f(it.x2, it.y2); it.x, it.y = f(it.x, it.y)  # noqa: E702
        it.pts = [list(f(*p)) for p in it.pts]
        it.od *= k; it.r *= k; it.lx *= k; it.ly *= k  # noqa: E702
    for lk in s.leaks:
        lk.x, lk.y = f(lk.x, lk.y)


# ============================================================================ export
def _triangulate(pts):
    """Ear clipping (simple polygon, any orientation) -> list of index triples."""
    n = len(pts)
    if n < 3:
        return []
    idx = list(range(n))
    if _area(pts) < 0:
        idx.reverse()
    tris, guard = [], 0
    while len(idx) > 3 and guard < 10 * n:
        guard += 1
        for k in range(len(idx)):
            i0, i1, i2 = idx[k - 1], idx[k], idx[(k + 1) % len(idx)]
            a, b, c = pts[i0], pts[i1], pts[i2]
            if (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]) <= 1e-12:
                continue
            if any(_in_tri_strict(pts[j], a, b, c) for j in idx if j not in (i0, i1, i2)):
                continue
            tris.append((i0, i1, i2))
            idx.pop(k)
            break
        else:
            break
    if len(idx) == 3:
        tris.append(tuple(idx))
    return tris


def _in_tri_strict(p, a, b, c, eps=1e-9):
    def cr(o, u, v):
        return (u[0] - o[0]) * (v[1] - o[1]) - (u[1] - o[1]) * (v[0] - o[0])
    d1, d2, d3 = cr(a, b, p), cr(b, c, p), cr(c, a, p)
    return (d1 > eps and d2 > eps and d3 > eps) or (d1 < -eps and d2 < -eps and d3 < -eps)


class _W3D:
    def __init__(self):
        self.doc = ezdxf.new("R2010", setup=True)
        self.doc.header["$INSUNITS"] = 6
        self.msp = self.doc.modelspace()
        for k, v in COLOR_3D.items():
            self.doc.layers.add(k, color=v)
        self.faces = 0

    def face(self, pts, layer):
        if len(pts) == 3:
            pts = (*pts, pts[2])
        self.msp.add_3dface(pts, dxfattribs={"layer": layer})
        self.faces += 1

    def prism(self, pts, z0, z1, layer):
        n = len(pts)
        for i in range(n):
            a, b = pts[i], pts[(i + 1) % n]
            self.face(((a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], z1), (a[0], a[1], z1)), layer)
        for t in _triangulate(pts):
            for z in (z0, z1):
                self.face(tuple((pts[i][0], pts[i][1], z) for i in t), layer)

    def cyl(self, p1, p2, r, layer, n=16):
        a = [p2[i] - p1[i] for i in range(3)]
        L = math.sqrt(sum(t * t for t in a))
        if L < 1e-6 or r <= 0:
            return
        a = [t / L for t in a]
        ref = (0, 0, 1) if abs(a[2]) < 0.9 else (1, 0, 0)
        u = [a[1] * ref[2] - a[2] * ref[1], a[2] * ref[0] - a[0] * ref[2], a[0] * ref[1] - a[1] * ref[0]]
        nu = math.sqrt(sum(t * t for t in u))
        u = [t / nu for t in u]
        w = [a[1] * u[2] - a[2] * u[1], a[2] * u[0] - a[0] * u[2], a[0] * u[1] - a[1] * u[0]]
        ring = lambda p, t: tuple(p[i] + r * (math.cos(t) * u[i] + math.sin(t) * w[i]) for i in range(3))  # noqa
        for k in range(n):
            t0, t1 = 2 * math.pi * k / n, 2 * math.pi * (k + 1) / n
            self.face((ring(p1, t0), ring(p1, t1), ring(p2, t1), ring(p2, t0)), layer)
            self.face((tuple(p1), ring(p1, t0), ring(p1, t1)), layer)
            self.face((tuple(p2), ring(p2, t0), ring(p2, t1)), layer)


def write_3d(s: Session, path: str) -> dict:
    w = _W3D()
    n = 0
    for it in s.items:
        if not it.include:
            continue
        lay = LAYER_3D[it.cls]
        if it.kind == "pipe":
            w.cyl((it.x1, it.y1, it.z), (it.x2, it.y2, it.z), it.od / 2, lay)
        elif it.kind == "valve":
            w.prism([(it.x - it.lx / 2, it.y - it.ly / 2), (it.x + it.lx / 2, it.y - it.ly / 2),
                     (it.x + it.lx / 2, it.y + it.ly / 2), (it.x - it.lx / 2, it.y + it.ly / 2)],
                    it.z - it.lz / 2, it.z + it.lz / 2, lay)
        elif it.kind == "vcyl":
            w.cyl((it.x, it.y, it.z0), (it.x, it.y, it.z1), it.r, lay, n=24)
        elif it.kind == "prism" and len(it.pts) >= 3 and it.z1 > it.z0:
            w.prism([tuple(p) for p in it.pts], it.z0, it.z1, lay)
        else:
            continue
        n += 1
    w.doc.saveas(path)
    chk = strict_check(path)
    return {"items": n, "faces": w.faces, **chk}


def write_2d(s: Session, path: str) -> dict:
    doc = C.read(s.source)
    st = s.cad_settings()
    ov = {"zones": s.zones, "null_zones": [],
          "leaks": [{"tag": l.tag, "x": l.x, "y": l.y} for l in s.leaks if l.confirmed]}
    stats = C.clean_to_local(doc, st, path, overlays=ov)
    return {**stats, **strict_check(path)}


def box_rows(s: Session) -> list:
    rows = [["Name", "Shape", "Point 1 X", "Point 1 Y", "Point 1 Z", "Point 2 X", "Point 2 Y", "Point 2 Z", "Radius",
             "Height", "Layer", "Note"]]
    for it in s.items:
        if not it.include:
            continue
        lay = LAYER_3D[it.cls]
        if it.kind == "vcyl":
            rows.append([it.name, "Cylinder", it.x, it.y, it.z0, "", "", "", it.r, round(it.z1 - it.z0, 3), lay, ""])
        elif it.kind == "pipe":
            dx, dy = abs(it.x2 - it.x1), abs(it.y2 - it.y1)
            L = math.hypot(dx, dy) or 1.0
            r = it.od / 2
            ex, ey = r * math.sqrt(max(0, 1 - (dx / L) ** 2)), r * math.sqrt(max(0, 1 - (dy / L) ** 2))
            rows.append([it.name, "Box", round(min(it.x1, it.x2) - ex, 4), round(min(it.y1, it.y2) - ey, 4),
                         round(it.z - r, 4), round(max(it.x1, it.x2) + ex, 4), round(max(it.y1, it.y2) + ey, 4),
                         round(it.z + r, 4), "", "", lay, "horizontal pipe as box (CAD Creation cylinder is vertical)"])
        elif it.kind == "valve":
            rows.append([it.name, "Box", it.x - it.lx / 2, it.y - it.ly / 2, it.z - it.lz / 2, it.x + it.lx / 2,
                         it.y + it.ly / 2, it.z + it.lz / 2, "", "", lay, ""])
        else:
            bb = _bbox(it.pts)
            rect = len(it.pts) == 4 and abs(abs(_area(it.pts)) - (bb[2] - bb[0]) * (bb[3] - bb[1])) < 1e-3
            rows.append([it.name, "Box", round(bb[0], 4), round(bb[1], 4), it.z0, round(bb[2], 4), round(bb[3], 4),
                         it.z1, "", "", lay, "" if rect else "non-rectangular outline: bounding box (use the 3D DXF)"])
    return rows


def overlay_png(s: Session, path: str, title: str = "") -> str:
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib.figure import Figure
    from matplotlib.patches import Polygon
    g = viewer_geometry(s, limit=40000)
    fig = Figure(figsize=(12, 9), dpi=110)
    ax = fig.add_subplot(111)
    for _, flat in g["polys"]:
        ax.plot(flat[0::2], flat[1::2], color="#adb5bd", lw=0.4)
    col = {"pipe": "#1971c2", "valve": "#d7263d", "equipment": "#f08c00", "building": "#495057", "structure": "#868e96",
           "vessel": "#2f9e44"}
    for it in s.items:
        if not it.include:
            continue
        ax.add_patch(Polygon(it.footprint(), closed=True, fc=col[it.cls], ec=col[it.cls], alpha=0.45, lw=0.6))
    for lk in s.leaks:
        c = "#c92a2a" if lk.confirmed else "#f08c00"
        ax.plot([lk.x], [lk.y], marker="*" if lk.confirmed else "o", color=c, ms=8, mfc=c if lk.confirmed else "none")
        ax.annotate(lk.tag, (lk.x, lk.y), (lk.x + 0.3, lk.y + 0.25), fontsize=7, color=c)
    if g["window"]:
        w = g["window"] + g["window"][:1]
        ax.plot([p[0] for p in w], [p[1] for p in w], "g--", lw=0.8)
        xs, ys = [p[0] for p in g["window"]], [p[1] for p in g["window"]]
        ax.set_xlim(min(xs), max(xs)); ax.set_ylim(min(ys), max(ys))  # noqa: E702
    ax.set_aspect("equal")
    ax.grid(True, lw=0.3, alpha=0.5)
    ax.set_xlabel("X (m) - East")
    ax.set_ylabel("Y (m) - North")
    ax.set_title(title or f"{s.name} - 3D model footprint over the 2D drawing", fontsize=10)
    fig.tight_layout()
    fig.savefig(path)
    return path


def export_all(s: Session, out_dir: str) -> dict:
    os.makedirs(out_dir, exist_ok=True)
    base = re.sub(r"[^\w\-. ]+", "_", s.name or "drawing")
    f = lambda suf: os.path.join(out_dir, f"{base}_{suf}")  # noqa: E731
    res = {"files": {}, "checks": {}}
    res["checks"]["2d"] = write_2d(s, f("2D_local.dxf"))
    res["files"]["2d_dxf"] = f("2D_local.dxf")
    res["checks"]["3d"] = write_3d(s, f("3D_obstructions.dxf"))
    res["files"]["3d_dxf"] = f("3D_obstructions.dxf")
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "CAD Creation items"
    for r in box_rows(s):
        ws.append(r)
    ws2 = wb.create_sheet("Leak sources")
    ws2.append(["Tag", "Kind", "X (m)", "Y (m)", "Z (m)", "Confirmed", "Note"])
    for lk in s.leaks:
        ws2.append([lk.tag, lk.kind, lk.x, lk.y, lk.z, "YES" if lk.confirmed else "proposal", lk.note])
    ws3 = wb.create_sheet("Settings")
    for k, v in s.settings.items():
        ws3.append([k, json.dumps(v) if isinstance(v, (list, dict)) else v])
    wb.save(f("Detect3D_items.xlsx"))
    res["files"]["xlsx"] = f("Detect3D_items.xlsx")
    with open(f("items.csv"), "w", newline="", encoding="utf8") as fh:
        wr = csv.writer(fh)
        wr.writerow(["id", "kind", "class", "name", "layer", "include", "x1", "y1", "x2", "y2", "z", "od", "x", "y",
                     "r", "z0", "z1", "note"])
        for it in s.items:
            wr.writerow([it.id, it.kind, it.cls, it.name, it.layer, it.include, it.x1, it.y1, it.x2, it.y2, it.z,
                         it.od, it.x, it.y, it.r, it.z0, it.z1, it.note])
    res["files"]["csv"] = f("items.csv")
    res["files"]["png"] = overlay_png(s, f("overlay_check.png"))
    res["files"]["session"] = s.save(f("session.json"))
    res["ok"] = all(c.get("ok") for c in res["checks"].values())
    return res


# ============================================================================ strict DXF check
def strict_check(path: str) -> dict:
    """Everything AutoCAD trips on ("press ENTER" + empty drawing) - all counts must be 0."""
    d = ezdxf.readfile(path)
    au = d.audit()
    apps = {a.dxf.name for a in d.appids}
    lts = {l.dxf.name.upper() for l in d.linetypes} | {"BYLAYER", "BYBLOCK"}
    sts = {x.dxf.name.upper() for x in d.styles}
    lays = {l.dxf.name for l in d.layers}
    ents = [e for L in d.layouts for e in L]
    chk = {"audit_errors": len(au.errors), "audit_fixes": len(au.fixes),
           "undef_appid": sum(1 for e in ents if e.xdata for a in e.xdata.data if a not in apps),
           "undef_linetype": sum(1 for e in ents if e.dxf.get("linetype", "BYLAYER").upper() not in lts),
           "undef_style": sum(1 for e in ents if e.dxftype() in ("TEXT", "MTEXT")
                              and (e.dxf.get("style", "Standard") or "Standard").upper() not in sts),
           "undef_layer": sum(1 for e in ents if e.dxf.layer not in lays)}
    chk["ok"] = not any(chk.values())
    chk["entities"] = len(ents)
    return chk
