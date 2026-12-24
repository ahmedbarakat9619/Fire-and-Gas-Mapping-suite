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
from collections import OrderedDict
from dataclasses import asdict, dataclass, field

import ezdxf

from . import progress as PG
from . import assets as AS
from . import cad as C
from . import geom_ops as GO
from . import label as LB
from . import near as NR
from . import numbers as N
from . import piping as P
from . import shapes as SH
from . import solids as SO
from . import surface_graph as SG
from . import unit_check as UC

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
    ("annotation", ("TEXT", "TXT", "DIM", "ANNO", "HATCH", "HACHURE", "NOTE", "GRID", "AXIS", "CENTER", "CENTRE", "LEADER",
                    "TAG", "BUBBLE", "SYMB", "NORTH", "ARROW", "FENCE", "BOUNDARY", "LIMIT", "ROAD", "MATCH",
                    "CLOUD", "COORD", "LEGEND", "TABLE", "نصوص", "أبعاد", "ابعاد", "محاور", "ملاحظات", "حدود", "منطقة", "مسار",
                    "طريق", "أسوار")),
    ("piping", ("PIP", "PIPE", "VALVE", "VLV", "FLANGE", "FLG", "LINE-", "P_", "INST", "مواسير", "ماسورة", "أنابيب", "انابيب", "صمام", "محبس", "محابس")),
    ("equipment", ("EQUIP", "EQPT", "EQP", "VESSEL", "TANK", "DRUM", "PUMP", "COMP", "SKID", "EXCH", "FILTER",
                   "HEATER", "SEPARATOR", "SCRUB", "COLUMN", "TRAP", "PACKAGE", "MACH", "تانك", "خزان", "معدات", "مضخ", "طلمب", "ضاغط", "وعاء")),
    ("building", ("BUILD", "BLDG", "WALL", "ROOM", "SHELTER", "HOUSE", "CABIN", "KIOSK", "SUBSTATION", "مبنى", "مبني", "مباني", "جدار",
                  "جدران", "حائط", "حوائط", "غرفة", "غرف")),
    ("structure", ("STRUCT", "STEEL", "CONC", "PLATFORM", "RACK", "SUPPORT", "SLEEPER", "FOUND", "PIT", "DYKE",
                   "BUND", "STAIR", "LADDER", "GRATING", "RAIL", "GUARD", "DRAIL", "FENDER", "BOLLARD", "MOORING", "خرسان", "هيكل", "منصة", "سلالم")),
]
LAYER_3D = {"pipe": "D3D_PIPES", "valve": "D3D_VALVES", "equipment": "D3D_EQUIPMENT", "building": "D3D_BUILDINGS",
            "structure": "D3D_STRUCTURES", "vessel": "D3D_VESSELS", "slab": "D3D_SLABS", "pit": "D3D_PITS",
            "roof": "D3D_ROOFS", "custom": "D3D_CUSTOM"}
COLOR_3D = {"D3D_PIPES": 4, "D3D_VALVES": 1, "D3D_EQUIPMENT": 30, "D3D_BUILDINGS": 8, "D3D_STRUCTURES": 9,
            "D3D_VESSELS": 5, "D3D_SLABS": 253, "D3D_PITS": 6, "D3D_ROOFS": 2, "D3D_CUSTOM": 3}
CLS_COLOR = {"pipe": "#1971c2", "valve": "#d7263d", "equipment": "#f08c00", "building": "#495057",
             "structure": "#868e96", "vessel": "#2f9e44", "slab": "#a9a18c", "pit": "#9c36b5", "roof": "#e8590c",
             "custom": "#7048e8", "reference": "#0c8599"}
SURFACE_CLASSES = ("building", "equipment", "structure", "slab", "pit", "roof", "custom")
KINDS = ("prism", "vcyl", "run", "sphere", "pipe", "valve", "asset", "ref", "mark")
UNIT_OUT = {"m": (1.0, 6), "ft": (1 / 0.3048, 2), "mm": (1000.0, 4)}   # output units: (per metre, $INSUNITS)
REF_KINDS = ("ref", "mark")   # construction lines and point markers: help to draw, never exported, never an obstruction
KIND_HELP = {"prism": "any plan outline extruded from Z0 to Z1 (walls, slabs, skids, steps, pits)",
             "vcyl": "vertical cylinder (vessel, column, tank, riser)",
             "run": "pipe / tube along any 3D path: elbows, risers, sloped legs; also horizontal cylinders",
             "sphere": "sphere (spherical vessel, ball)",
             "pipe": "straight pipe (centre line + OD)", "valve": "valve / fitting box",
             "asset": "item of the asset library (type + parameters)",
             "ref": "construction line (reference only: not exported, blocks nothing)",
             "mark": "point marker (reference only)"}


def layer_for(cls: str) -> str:
    """3D layer of a class: the standard D3D_ layers, or D3D_<CLASS> for any user class name."""
    if cls in LAYER_3D:
        return LAYER_3D[cls]
    name = re.sub(r"[^A-Z0-9_]+", "_", (cls or "custom").upper()).strip("_")[:28] or "CUSTOM"
    return "D3D_" + name
MODES = ("solid", "stack", "raise", "hole")
MODE_HELP = {"solid": "stands on its own (Z0 / Z1 as typed)",
             "stack": "sits ON TOP of the parent surface: Z0 = parent top, follows the parent",
             "raise": "part of the parent with its own top (raised / lowered step); the parent is cut out there",
             "hole": "pit / opening in the parent: walls from its bottom Z0 up to the parent top, no lid"}


# layers that hold an area of the study, not a thing that stands on the plot: they never become solids
_NULL_RX = re.compile(r"NULL|EXCLU|مستثن|استبعاد|مستبعد", re.I)
_AREA_RX = re.compile(r"(FIRE|GAS|F&G|FG|TOXIC|RISK|HAZARD)[ _.-]*(ZONE|AREA)|(ZONE|AREA)[ _.-]*(FIRE|GAS|TOXIC)|منطقة[ _]*(حريق|غاز|سام|خطر)", re.I)
# an outline on these layers is a wall that goes round something, never a filled block
_RING_RX = re.compile(r"BUND|DYKE|DIKE|CONTAINMENT|RETAIN|FIRE ?_?WALL|احتواء|سد ترابي|حائط حريق", re.I)


def area_kind(layer: str) -> str:
    """"null" / "zone" for a layer that holds null-zones / fire and gas areas, else ""."""
    return "null" if _NULL_RX.search(layer) else "zone" if _AREA_RX.search(layer) else ""


def guess_role(layer: str) -> str:
    u = layer.upper()
    if area_kind(layer):
        return "annotation"
    if _RING_RX.search(layer):
        return "structure"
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
    trace_snap: float = 0.01     # m: end points closer than this are one node (pick inside / walk edge)
    trace_gap: float = 0.05      # m: gaps up to this are closed (marked) when picking inside an outline
    trace_ignore_piping: float = 1.0  # 1 = pipes do not cut the areas found by "pick inside"
    slab_h: float = 0.2
    pit_depth: float = 1.0
    roof_h: float = 0.3
    custom_h: float = 1.0


@dataclass
class Item:
    id: str
    kind: str            # prism | vcyl | run | sphere | pipe | valve
    cls: str             # pipe | valve | equipment | building | structure | vessel | ... or any name (-> 3D layer)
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
    # traced surfaces (all optional: old sessions load with the defaults)
    parent: str = ""         # id of the surface this one relates to (see mode)
    mode: str = "solid"      # solid | stack (on top of parent) | raise (step of parent) | hole (pit in parent)
    color: str = ""          # display colour override (#rrggbb)
    src: str = ""            # pick | walk | entity | box | poly | suggest | split ...
    candidate: bool = False  # proposal from "Suggest": not exported until accepted
    closures: list = field(default_factory=list)  # gap-closing segments used by "pick inside" [[x1,y1,x2,y2]]
    # runs (pipes / tubes along any path): centre line [[x, y, z], ...], bend radius (m, 0 = sharp corners)
    path: list = field(default_factory=list)
    bend: float = 0.0
    group: str = ""          # items of one configuration move / select / hide together
    outline: list = field(default_factory=list)  # traced outline kept when the shape is changed (to go back)
    occlude: bool = True     # False: open item (grating, fence, open rack) - modelled, but detectors see through it
    # exact outline of a prism / ref with arcs and its openings (see geom_ops: Geometry IR)
    ctrl: list = field(default_factory=list)      # [[x, y, bulge], ...]; pts / path = its flattened form ([] = straight)
    holes: list = field(default_factory=list)     # [[[x, y], ...], ...] openings through the full height of a prism
    closed: bool = False     # ref: the line is a closed loop
    lock: bool = False       # cannot be selected / changed on the canvas until unlocked
    # library assets (see type_registry / asset_library / assets): all optional, older files load with the defaults
    asset: str = ""          # type key; kind "asset" = compiled from params, other kinds keep it as their label
    params: dict = field(default_factory=dict)
    rot: float = 0.0         # plan rotation (deg) of an asset about its insertion point x, y (z = insertion level)
    flip: bool = False       # mirrored (its y axis turned over)
    occ: str = ""            # solid | porous | pass ("" = from occlude, as in older files)
    policy: str = ""         # porous items: simplified | solid | exclude ("" = the setting of the drawing)
    conf: float = 0.0        # candidates: confidence 0..1 and why it was proposed as this type
    reason: str = ""
    rec_type: str = ""       # candidates: the library type the reason speaks about
    stream: str = ""         # fluid of the study inside a pipe / valve / equipment, "" = the main one
    eq_type: str = ""        # equipment type of the study chosen in the drawing, "" = recognised, "none" = no hazard source
    press: float | None = None   # pressure (barg) and temperature (deg C) of this item when they are not those of its stream
    temp: float | None = None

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
        if self.kind in ("vcyl", "sphere"):
            return [(self.x + self.r * math.cos(t / 24 * 2 * math.pi), self.y + self.r * math.sin(t / 24 * 2 * math.pi))
                    for t in range(24)]
        if self.kind == "run":
            return SH.run_outline(self.run_path(), self.od)
        if self.kind == "ref":
            return [(p[0], p[1]) for p in self.path]
        if self.kind == "mark":
            return [(self.x, self.y)]
        if self.kind == "asset":
            s, _ = AS.safe_shape(self)
            return s.outline[0] if s else [(self.x, self.y)]
        return [tuple(p) for p in self.pts]

    def run_path(self):
        """Centre line of a run with its elbows (filleted when a bend radius is set)."""
        P = SH.clean_path([(p[0], p[1], p[2] if len(p) > 2 else self.z) for p in self.path])
        return SH.fillet_path(P, self.bend) if self.bend > 0 else P

    def zrange(self):
        if self.kind == "run":
            zs = [p[2] if len(p) > 2 else self.z for p in self.path] or [0.0]
            return min(zs) - self.od / 2, max(zs) + self.od / 2
        if self.kind == "sphere":
            return self.z - self.r, self.z + self.r
        if self.kind == "ref":
            zs = [p[2] if len(p) > 2 else self.z for p in self.path] or [self.z]
            return min(zs), max(zs)
        if self.kind == "mark":
            return self.z, self.z
        if self.kind in ("pipe",):
            return self.z - self.od / 2, self.z + self.od / 2
        if self.kind == "valve":
            return self.z - self.lz / 2, self.z + self.lz / 2
        return self.z0, self.z1


@dataclass
class Leak:
    tag: str
    x: float
    y: float
    z: float = 1.0
    kind: str = "small_bore"
    confirmed: bool = False
    note: str = ""
    # life cycle: pending (suggested) -> confirmed | rejected; ``confirmed`` is the master flag, see leak_state
    status: str = ""
    fluid: str = ""
    parent: str = ""         # id of the item it belongs to
    anchor: str = ""         # named leak point of the parent asset: the leak follows it
    cone: dict = field(default_factory=dict)   # Detect3D target cone: {r1, r2, h, dir} ({} = the defaults of the study)


def leak_state(lk) -> str:
    return "confirmed" if lk.confirmed else "rejected" if lk.status == "rejected" else "pending"


def set_leak_state(lk, state: str):
    if state not in AS.LEAK_STATES:
        raise ValueError(f"unknown leak state '{state}'")
    lk.status, lk.confirmed = state, state == "confirmed"


SCHEMA = 2                   # 1 = files before the asset library


@dataclass
class Session:
    source: str = ""
    name: str = ""
    settings: dict = field(default_factory=dict)      # CadSettings as dict
    roles: dict = field(default_factory=dict)         # layer -> role
    defaults: dict = field(default_factory=lambda: asdict(Defaults()))
    items: list = field(default_factory=list)         # list[Item]
    leaks: list = field(default_factory=list)         # list[Leak]
    # [{id,name,kind: zone|null,x0,y0,x1,y1,z0,z1,hazards, grade, parent, reason, auto_h}]
    zones: list = field(default_factory=list)
    locked: list = field(default_factory=list)        # drawing layers that are shown but never snapped / traced
    bridges: list = field(default_factory=list)       # [[x1, y1, x2, y2], ...] gaps of the drawing closed by the user
    levels: list = field(default_factory=list)        # named work levels [{name, z}]
    info: dict = field(default_factory=dict)
    export: dict = field(default_factory=dict)        # {units: m|ft|mm, porous: simplified|solid|exclude, tess: facets}
    schema: int = SCHEMA

    # ------------------------------------------------------------------ persistence
    def to_json(self) -> dict:
        self.schema = SCHEMA
        for lk in self.leaks:
            lk.status = leak_state(lk)
        return asdict(self)

    @classmethod
    def from_json(cls, d: dict) -> "Session":
        s = cls()
        for k in ("source", "name", "settings", "roles", "defaults", "zones", "levels", "locked", "bridges", "info", "export"):
            if k in d:
                setattr(s, k, d[k])
        s.items = [Item.from_dict(x) for x in d.get("items", [])]
        s.leaks = [Leak(**{k: v for k, v in x.items() if k in Leak.__dataclass_fields__}) for x in d.get("leaks", [])]
        return s

    def save(self, path: str):
        return self.write(path, self.to_json())

    @staticmethod
    def write(path: str, data: dict):
        """Written to a side file first: a crash or a full disk never leaves a half-written session."""
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf8") as fh:
            fh.write(json.dumps(data))
        os.replace(tmp, path)
        return path

    @classmethod
    def load(cls, path: str) -> "Session":
        with open(path, encoding="utf8") as fh:
            return cls.from_json(json.load(fh))

    # ------------------------------------------------------------------ helpers
    def options(self) -> dict:
        """Export options with the defaults filled in; anything unreadable falls back to its default."""
        o = dict(AS.EXPORT_DEFAULTS)
        e = self.export or {}
        if e.get("units") in UNIT_OUT:
            o["units"] = e["units"]
        if e.get("porous") in AS.POLICIES:
            o["porous"] = e["porous"]
        try:
            o["tess"] = int(min(96, max(8, float(e.get("tess") or o["tess"]))))
        except (TypeError, ValueError):
            pass
        return o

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
class Blank(ValueError):
    """A DWG that opens with nothing to see: said, instead of an empty page."""
    def __init__(self, name, idx):
        xr = getattr(idx.doc, "_fgs_xrefs", [])
        paper = sum(len(l) for l in idx.doc.layouts if l.name != "Model")
        if xr:
            en = f"what it shows is in other drawings that were not found beside it ({', '.join(xr[:5])}). Put them in its folder and open it with Browse, or in AutoCAD: XREF, Bind, then save it"
            ar = f"اللي ظاهر فيه موجود في رسومات تانية (XREF) مش جنبه ({'، '.join(xr[:5])}). حطهم معاه في نفس الفولدر وافتحه من زرار الاختيار (مش بالسحب)، أو في AutoCAD: XREF ← Bind واحفظه"
        elif paper:
            en = "it is drawn on a sheet (paper space) and model space is empty. In AutoCAD: EXPORTLAYOUT, then open that file"
            ar = "مرسوم في الـ Layout (paper space) والـ Model فاضي. في AutoCAD: EXPORTLAYOUT، وافتح الملف اللي هيطلع"
        else:
            en, ar = "there is nothing drawn in its model space", "مفيش حاجة مرسومة في الـ Model"
        super().__init__(f"{name}: {en}.")
        self.ar = f"{name}: {ar}."


def open_drawing(path: str, progress=None) -> Session:
    idx = C.get_index(os.path.abspath(path), progress)
    info = idx.info
    if path.lower().endswith(".dwg") and not len(idx.polys) and not idx.texts:
        raise Blank(os.path.basename(path), idx)
    s = Session(source=os.path.abspath(path), name=os.path.splitext(os.path.basename(path))[0])
    s.settings = C.CadSettings(source=s.source, units=info.suggested_units).to_dict()
    count = {}
    for l in idx.layers:
        count[str(l)] = count.get(str(l), 0) + 1
    for t in idx.texts:
        count[t[5]] = count.get(t[5], 0) + 1
    hidden = idx.frozen | idx.off
    names = sorted(set(info.layers) | set(count))
    s.roles = {l: "hide" if l.lower() in hidden or l.endswith(C.HATCH_SUFFIX) else guess_role(l) for l in names}
    warn = idx.warnings()
    s.locked = idx.locked_layers()          # shown but not picked or traced until the user unlocks them
    x0, y0, x1, y1 = *info.extmin, *info.extmax
    a = _turned(idx)
    ask, unit, reason = _unit_question(idx, a), info.suggested_units, info.units_reason
    if ask:
        unit = s.settings["units"] = ask["unit"]
        if ask["why"]:
            reason = f"Read as {UC.NAME[unit]}: " + "; ".join(ask["why"]) + f". The file says {info.insunits}."
            warn = [w for w in warn if w["code"] != "units"] + [{"code": "units", "level": "warn", "names": [], "text": reason}]
    k = C.UNITS[unit]
    if max(abs(x0), abs(y0), abs(x1), abs(y1)) * k > C.FAR_ORIGIN_M + max(x1 - x0, y1 - y0) * k:
        # plant / UTM coordinates: work near 0,0 (3D cards and rounding need it); exports go back exactly
        step = 10 / k
        s.settings["origin_x"], s.settings["origin_y"] = math.floor(x0 / step) * step, math.floor(y0 / step) * step
        warn.append({"code": "origin", "level": "info", "names": [],
                     "text": f"The drawing is far from 0,0 (plant / UTM coordinates): the local origin was put at "
                             f"{s.settings['origin_x']:.3f}, {s.settings['origin_y']:.3f}. Pick another one any time."})
    if a:
        warn.append({"code": "turned", "level": "info", "names": [], "rot": -a,
                     "text": f"The plant is drawn {a:g} degrees off the axes. Zones and equipment are boxes along the axes: turn the drawing straight before "
                             "you recognise it. The exports go back to the angle of the drawing."})
    s.info = {"insunits": info.insunits, "extmin": list(info.extmin), "extmax": list(info.extmax),
              "n_entities": info.n_entities, "layers": count or info.layers, "suggested_units": unit,
              "units_reason": reason, "ask": {**({"units": ask} if ask and ask["open"] else {}), **({"turn": a} if a else {})}, "turn": a, "dxfversion": idx.doc.dxfversion, "warnings": warn}
    return s


def _unit_question(idx, turned: float) -> dict | None:
    """What the drawing itself says about its unit, when that is not simply what the file says. "open": the user has to confirm it."""
    info = idx.info
    size = max(info.extmax[0] - info.extmin[0], info.extmax[1] - info.extmin[1])
    if not len(idx.polys) or size <= 0:
        return None
    doubt = info.insunits == "unitless" or "ignored" in info.units_reason
    r = UC.evidence(idx, info.suggested_units, size, turned)
    against = max((o["score"] for o in r["options"] if o["unit"] != r["unit"]), default=0) >= 3
    if not doubt and not r["against"] and not against:
        return None
    tags = sorted(UC.tagged(idx, turned), key=lambda q: (q[1].key != "pump", q[0]))[:2]
    for o in r["options"]:
        k = C.UNITS[o["unit"]]
        o["site"] = [round((info.extmax[i] - info.extmin[i]) * k, 1) for i in (0, 1)]
        o["items"] = [[t, round(max(w, h) * k, 2), round(min(w, h) * k, 2)] for t, _k, w, h in tags]
    return {**r, "file": info.insunits, "open": r["against"] or against or not r["sure"]}


def _turned(idx) -> float:
    """Angle (-45..45 deg) most of the straight lines have with the axes; 0 when the drawing is square or has no main direction."""
    import numpy as np
    big = [np.asarray(q, float)[:, :2] for q in idx.polylines()[:60000] if len(q) < 12]
    if not big:
        return 0.0
    d = np.concatenate([np.diff(q, axis=0) for q in big])
    L = np.hypot(d[:, 0], d[:, 1])
    if not L.any():
        return 0.0
    # the frame of the sheet and its title block are square whatever the plant is: a long line counts as an ordinary one
    L = np.minimum(L, 3 * np.median(L[L > 0]))
    a = np.degrees(np.arctan2(d[:, 1], d[:, 0])) % 90.0
    h = np.bincount(np.round(a * 2).astype(int) % 180, L, minlength=180)      # half degrees
    k = int(h.argmax())
    near = np.minimum(np.abs(a - k / 2), 90 - np.abs(a - k / 2)) <= 1.0
    if k in (0, 1, 179) or L[near].sum() < max(.4 * L.sum(), 1.4 * h[[0, 1, 179]].sum()):
        return 0.0
    v = float(np.average((a[near] - k / 2 + 45) % 90 - 45, weights=L[near])) + k / 2
    v = round(v, 2)
    return v - 90 if v > 45 else v


# ============================================================================ recognise
def off_axes(s: Session) -> float:
    """Angle (-45..45 deg) the plant still has with the axes of the study."""
    a = s.info["turn"] if "turn" in s.info else _turned(C.get_index(s.source))
    r = (a + float(s.settings.get("rot_deg", 0) or 0)) % 90 if a else 0.0
    r = r - 90 if r > 45 else r
    return r if abs(r) > .3 else 0.0


def recognise(s: Session, graph=None) -> dict:
    """Pipes, equipment, valves and leak sources of the drawing. A plant that is drawn at an angle is read straight and what is found
    is turned back, so that the angle never changes what is found.
    ``graph``: the snap graph of the drawing when it is at hand (flanged joints and closures are read from it)."""
    with C.kept_blocks():
        return _recognise_straight(s, graph)


def _recognise_straight(s, graph):
    a = off_axes(s)
    if not a:
        return _recognise(s, graph)
    rot, old = s.settings.get("rot_deg", 0.0), s.cad_settings().transform()
    s.settings["rot_deg"] = float(rot or 0) - a
    straight = s.cad_settings().transform()
    try:
        res = _recognise(s)
    finally:
        s.settings["rot_deg"] = rot
    f = lambda x, y: old.to_local(*straight.to_drawing(x, y))  # noqa: E731
    for it in s.items:
        transform_item(it, f, 1.0, a)
    for q in s.leaks:
        q.x, q.y = (round(v, 4) for v in f(q.x, q.y))
    s.found = [(v, _bbox([f(x, y) for x in (b[0], b[2]) for y in (b[1], b[3])]), i) for v, b, i in s.found]
    return res


def _recognise(s: Session, graph=None) -> dict:
    doc = C.get_index(s.source).doc
    st = s.cad_settings()
    df = s.d()
    roles = s.roles
    role_of = lambda lay: roles.get(lay, "auto")  # noqa: E731
    items, leaks = [], []

    # ---- piping: only on piping + auto layers
    pst = C.CadSettings.from_dict(st.to_dict())
    pst.skip_layers = [l for l, r in roles.items() if r not in ("piping", "auto")]
    PG.tell(2, "pipes")
    rec = P.recognise(doc, pst)
    PG.tell(14, "texts and levels")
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
                    all_texts.append((LB.of(v),
                                      *tf0.to_local(p_.x, p_.y)))
                except Exception:  # noqa: BLE001
                    pass
    rec.elevations = P.parse_elevations(all_texts, C.UNITS.get(st.units, 1.0))
    el = P.attach_elevations(rec.runs, rec.elevations)
    from . import levels as LV
    drawn, sloped = LV.of_session(s), {}
    for i, r in enumerate(rec.runs):
        (x1, y1), (x2, y2) = r.endpoints()
        z, src = el.get(i, (df.pipe_cl_z, "default elevation"))
        p3 = LV.of_path(drawn, [(x1, y1), (x2, y2)], r.od)
        if p3:                                  # drawn in 3D: exact, a text is only the nearest one
            z = (p3[0][2] + p3[-1][2]) / 2
            src = LV.NOTE + (" - below ground: check it" if z < 0 else "") + (f" (nearest text: {src})" if i in el else "")
            if LV.span(p3)["levels"][1] - LV.span(p3)["levels"][0] > .005:
                sloped[f"P{i + 1:03d}"] = p3
        inc, note = True, src
        if role_of(r.layer) == "auto" and r.od >= df.suspect_pipe_od and i not in el:
            inc, note = False, f"suspect: {r.nps} on layer '{r.layer}' without elevation text - wall/fence? (excluded)"
        items.append(Item(id=f"P{i + 1:03d}", kind="pipe", cls="pipe", name=f"P{i + 1:03d} {r.nps}", layer=r.layer,
                          include=inc, note=note, x1=round(x1, 4), y1=round(y1, 4), x2=round(x2, 4), y2=round(y2, 4),
                          z=round(z, 4), od=r.od, nps=r.nps))
    PG.tell(20, "pipes that belong together")
    _network_filter(items, roles, el)
    nv, lines = 0, NR.Runs(it for it in items if it.kind == "pipe")
    for g in rec.gaps:
        k = P.gap_kind(g)
        if k == "tee":
            continue
        x, y = g.point()
        z = df.pipe_cl_z
        for it in lines.around((x, y, x, y), max(g.length, .05)):
            if it.od == g.od and P.dist_point_run(x, y, _as_run(it)) < 0.05:
                z = it.z
                break
        a = math.radians(g.angle)
        along_x = abs(math.cos(a)) >= abs(math.sin(a))
        L, W = g.length, max(g.od * 1.6, 0.15)
        host = [it for it in lines.around((x, y, x, y), g.length) if it.od == g.od and P.dist_point_run(x, y, _as_run(it)) < g.length]
        v_inc = any(it.include for it in host) if host else True
        nv += 1
        items.append(Item(id=f"V{nv:03d}", kind="valve", cls="valve", name=f"V{nv:03d} {g.nps} {k}", include=v_inc,
                          note=f"gap {g.length:.2f} m in a {g.nps} run", x=round(x, 4), y=round(y, 4), z=round(z, 4),
                          lx=round(L if along_x else W, 3), ly=round(W if along_x else L, 3), lz=round(W, 3)))
    # ---- closed outlines and vessels on equipment / building / structure / auto layers
    outline_roles = ("equipment", "building", "structure", "auto")
    tf = st.transform()
    polys, circles, texts = [], [], []
    loose = []  # (layer, (x1,y1), (x2,y2)) straight pieces for loop finding
    for e in PG.steps(list(doc.modelspace()), 24, 32, "outlines", 2000):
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
    ways = [q for q in _wall_lines(loose)]            # walls round something, drawn open
    loose += _door_gaps([q for q in loose if role_of(q[0]) == "building"])
    polys += _loops(loose)
    texts = all_texts

    # drop outlines that are just pipe bodies (two edges + end caps) or valve symbols
    kept = []
    for lay, pts in polys:
        bb = _bbox(pts)
        w, h = bb[2] - bb[0], bb[3] - bb[1]
        if min(w, h) < df.min_outline_m and role_of(lay) == "auto":
            continue
        if min(w, h) < 0.05:
            continue
        if any(_is_pipe_body(pts, it) for it in lines.around((*pts[0][:2], *pts[0][:2]), lines.max_od / 2 + .04)):
            continue
        kept.append((lay, pts))
    # nested outlines of the same class (wall inner face, equipment detail) -> keep the outer one
    said = NR.Near([(t[1], t[2], t[1], t[2]) for t in texts])
    words_in = lambda pts: [texts[i] for i in said.box(_bbox(pts))]  # noqa: E731
    kept.sort(key=lambda t: -abs(_area(t[1])))
    outer = []
    n = {"equipment": 0, "building": 0, "structure": 0, "vessel": 0, "wall": 0}
    big = [c for c in circles if c[3] >= df.min_vessel_r and role_of(c[0]) in ("equipment", "auto")]

    def ring(lay, pts, closed, why, cls="structure"):
        """A thin wall along the outline (bund, or a room with equipment in it) instead of a block that hides what it holds."""
        n["wall"] += 1
        h, src = _height_from_text(words_in(pts), pts, df.structure_h if cls == "structure" else df.building_h, C.UNITS.get(st.units, 1.0)) if len(pts) > 2 else (1.0, "")
        it = AS.create("bund" if cls == "structure" else "wall_solid", {"h": round(h, 3)}, z=0.0, path=pts, closed=closed)[0]
        it.id = it.name = f"WL{n['wall']:03d}"
        it.layer, it.cls, it.note, it.conf, it.rec_type = lay, cls, f"{why}; {src}", .8, it.asset
        items.append(it)

    rest = []
    for lay, pts in kept:
        role = role_of(lay)
        holds = role == "building" and (any(_pip(c[1], c[2], pts) for c in big) or any(
            role_of(ol) == "equipment" and op is not pts and _inside(op, pts) for ol, op in kept))
        if _RING_RX.search(lay) and _solid_share(pts) > .5 and min(_bbox(pts)[2] - _bbox(pts)[0], _bbox(pts)[3] - _bbox(pts)[1]) > 1.0:
            if not any(_RING_RX.search(ol) and op is not pts and _inside(pts, op) for ol, op in kept):  # not the inner face again
                ring(lay, pts, True, f"wall along the closed outline on '{lay}'")
        elif holds:
            ring(lay, pts, True, f"room on '{lay}' with equipment inside: walls, not a block. Roof and doors are not in the plan - add them", "building")
        else:
            rest.append((lay, pts))
    for lay, pts in ways:
        ring(lay, pts, False, f"wall along the line on '{lay}'")
    boxes = NR.Near([_bbox(q[1]) for q in rest])         # only what stands in the box of an outline can stand in the outline
    rings = NR.Near([(c[1], c[2], c[1], c[2]) for c in big])
    borders = []
    for lay, pts in rest:
        if _cls_for(role_of(lay)) == "equipment":
            b = _bbox(pts)
            why = _border(pts, [texts[i] for i in said.box(b)], [rest[i] for i in boxes.box(b) if rest[i][1] is not pts], [big[i] for i in rings.box(b)], role_of)
            if why:
                borders.append((lay, pts, why))
    asked = {id(pts): why[len(ASKED):] for lay, pts, why in borders if why.startswith(ASKED)}
    borders = [q for q in borders if id(q[1]) not in asked]
    for lay, pts, why in borders:       # the edge of a plot, a slab or a skid: it hides nothing and is no equipment
        rest = [q for q in rest if q[1] is not pts]
        n["border"] = n.get("border", 0) + 1
        items.append(Item(id=f"PL{n['border']:03d}", kind="prism", cls="structure", name=f"PL{n['border']:03d}", layer=lay, include=False,
                          note=f"{BORDER} on '{lay}': {why} (excluded)", pts=[[round(x, 4), round(y, 4)] for x, y in pts], z0=0.0, z1=.1))
    around, kept_as = NR.Near([_bbox(q[1]) for q in rest]), {}
    for i, (lay, pts) in enumerate(rest):
        cls = _cls_for(role_of(lay))
        if any(kept_as.get(j) == cls and _inside(pts, rest[j][1]) for j in around.at(*pts[0][:2])):
            continue
        kept_as[i] = cls
        outer.append((lay, pts))
    for lay, pts in outer:
        cls = _cls_for(role_of(lay))
        n[cls] += 1
        h = {"equipment": df.equipment_h, "building": df.building_h, "structure": df.structure_h}[cls]
        h, why = _height_from_text(words_in(pts), pts, h, C.UNITS.get(st.units, 1.0))
        pre = {"equipment": "EQ", "building": "BLD", "structure": "ST"}[cls]
        inc, sus = True, ""
        if id(pts) in asked:
            sus = f"check: {asked[id(pts)]} - "
        bbx = _bbox(pts)
        if role_of(lay) == "auto" and len(pts) > 100:
            inc, sus = False, "suspect: revision cloud / curved symbol? (excluded) - "
        elif role_of(lay) == "auto" and max(bbx[2] - bbx[0], bbx[3] - bbx[1]) < 0.8:
            inc, sus = False, "suspect: small symbol (tag / support / marker)? (excluded) - "
        items.append(Item(id=f"{pre}{n[cls]:03d}", kind="prism", cls=cls, name=f"{pre}{n[cls]:03d}", layer=lay,
                          include=inc, note=f"{sus}closed outline on '{lay}' ({len(pts)} pts); {why}",
                          pts=[[round(x, 4), round(y, 4)] for x, y in pts], z0=0.0, z1=round(h, 3)))
    same = {}                             # circles by their centre, in cells of 1 cm
    for c in circles:
        same.setdefault((math.floor(c[1] * 100), math.floor(c[2] * 100)), []).append(c)
    for lay, x, y, r in circles:
        if r < df.min_vessel_r:
            continue
        gx, gy = math.floor(x * 100), math.floor(y * 100)
        if any(math.hypot(x - c2[1], y - c2[2]) < 1e-3 and c2[3] > r for u in (-1, 0, 1) for v in (-1, 0, 1) for c2 in same.get((gx + u, gy + v), ())):
            continue  # concentric smaller circle (nozzle / shell thickness)
        n["vessel"] += 1
        h, why = _height_from_text(words_in(_circle_pts(x, y, r)), _circle_pts(x, y, r), df.vessel_h, C.UNITS.get(st.units, 1.0))
        items.append(Item(id=f"VS{n['vessel']:03d}", kind="vcyl", cls="vessel", name=f"VS{n['vessel']:03d}",
                          layer=lay, note=f"circle r={r:.2f} m on '{lay}'; {why}", x=round(x, 4), y=round(y, 4),
                          r=round(r, 4), z0=0.0, z1=round(h, 3)))
    from . import equip as EQ
    from . import recognise_map
    PG.tell(36, "equipment")
    recognise_map.tag(s, items)           # proposed library type, confidence and reason
    live = [r for r, it in zip(rec.runs, [i for i in items if i.kind == "pipe"]) if it.include]
    if graph is None and live:
        PG.tell(42, "lines near each other")
        graph = SG.PlanarGraph(trace_segments(s, "snap"), snap=df.trace_snap, gap=df.trace_gap, only_lines=True)
    found = EQ.survey(s, items, live, all_texts, graph, rec.runs)
    s.found = found
    for c in EQ.leak_points(live, rec.circles, all_texts, graph, [(v, b) for v, b, _i in found]):
        z, best = df.pipe_cl_z, None
        for it in () if c.get("equipment") else lines.around((c["x"], c["y"]) * 2, 2.0) or lines:
            if it.include:
                d = P.dist_point_run(c["x"], c["y"], _as_run(it))
                if best is None or d < best[0]:
                    best = (d, it)
        if best:
            z = best[1].z
        pre = {"small_bore": "SB", "flange": "FL", "valve": "VL", "vent": "VT", "drain": "DR", "instrument": "IN", "seal": "SL"}.get(c["kind"], "L")
        leaks.append(Leak(tag=f"{pre}-{len(leaks) + 1:02d}", x=c["x"], y=c["y"], z=round(z, 3), kind=c["kind"],
                          confirmed=False, note=f"{c['why']} ({c['conf']:.0%})"))
    for it in items:                      # pipes that fall or climb keep both ends
        if it.id in sloped:
            it.kind, it.path = "run", sloped[it.id]
            it.z = it.path[0][2]
    falls = [i for i in items if i.id in sloped and i.include]
    by = NR.Near([_bbox(i.path) for i in falls])
    for q in leaks + [i for i in items if i.kind == "valve"] if falls else ():
        host = min((falls[k] for k in by.at(q.x, q.y, .6)), default=None,
                   key=lambda i: math.dist((q.x, q.y), SH.nearest_on_path(i.path, q.x, q.y)[1][:2]))
        if host is not None and math.dist((q.x, q.y), SH.nearest_on_path(host.path, q.x, q.y)[1][:2]) < .6:
            q.z = LV.z_at(host.path, q.x, q.y)
    s.items, s.leaks = items, leaks
    summary = {k: sum(1 for it in items if it.cls == k) for k in ("pipe", "valve", "equipment", "building",
                                                                     "structure", "vessel")}
    summary["excluded"] = sum(1 for it in items if not it.include)
    summary["leak_candidates"] = len(leaks)
    summary["elevation_texts"] = len(rec.elevations)
    return summary


BORDER = "border round several items"
ASKED = "? "


def _base(tag: str) -> str:
    """P-101A and P-101B are one service: P-101."""
    return re.sub(r"(?<=\d)[A-Z](/[A-Z])*$", "", tag.upper().strip())


def _border(pts, texts, others, circles, role_of) -> str:
    """Why an outline is the edge of an area that holds equipment, and not equipment itself ("" = it may be equipment)."""
    from . import equip as EQ
    bb = _bbox(pts)
    A, big = abs(_area(pts)), max(bb[2] - bb[0], bb[3] - bb[1]) > 12
    tags = {}
    for t in texts:
        if bb[0] < t[1] < bb[2] and bb[1] < t[2] < bb[3]:
            tag = EQ.read_tag(t[0])[0]
            if tag and _pip(t[1], t[2], pts):
                tags[tag] = (t[1], t[2])
    held = [(lay, _bbox(p)) for lay, p in others if abs(_area(p)) < .5 * A and _inside(p, pts)]
    held += [(c[0], (c[1] - c[3], c[2] - c[3], c[1] + c[3], c[2] + c[3])) for c in circles if 3.1416 * c[3] ** 2 < .5 * A and _pip(c[1], c[2], pts)]
    if len(tags) > 1:
        own = {min(((EQ.box_dist(x, y, b), i) for i, (_l, b) in enumerate(held)), default=(9, -1)) for x, y in tags.values()}
        if len({i for d, i in own if d <= 1.5}) > 1 or big and len(held) > 1 and len({_base(t) for t in tags}) > 1:
            return "the tags " + ", ".join(sorted(tags)[:4]) + (" ..." if len(tags) > 4 else "") + " stand in it"
        if big and len({_base(t) for t in tags}) > 1:
            return ASKED + "several tags stand in it (" + ", ".join(sorted(tags)[:4]) + ") and nothing is drawn inside: one package, or the edge of an area?"
    rings = [c for c in circles if c[3] >= 2.5 and 3.1416 * c[3] ** 2 > .12 * A and _pip(c[1], c[2], pts)]
    if big and rings and 3.1416 * max(c[3] for c in rings) ** 2 < .6 * A and all(math.dist(c[1:3], rings[0][1:3]) < .5 for c in rings):
        return "the dike or slab round one tank"
    known = [b for lay, b in held if role_of(lay) == "equipment"]
    if big and role_of and len(known) > 1:
        return f"{len(known)} outlines of equipment stand in it"
    return ""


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
    near = NR.Near([_bbox(NR.ends(p)) for p in pipes])
    reach = max(p.od for p in pipes) + 2.6
    for i, a in enumerate(pipes):
        for e in ((a.x1, a.y1), (a.x2, a.y2)):
            for j in near.at(*e, reach):
                b = pipes[j]              # valves, GOVs, IJs and fittings leave gaps up to ~2.5 m in the drawing
                if j != i and find(i) != find(j) and _seg_dist(e, (b.x1, b.y1), (b.x2, b.y2)) <= max(a.od, b.od) + 2.6:
                    parent[find(i)] = find(j)
    groups = {}
    for i, it in enumerate(pipes):
        groups.setdefault(find(i), []).append(i)

    def score(g):
        L = sum(math.hypot(pipes[i].x2 - pipes[i].x1, pipes[i].y2 - pipes[i].y1) for i in g)
        good = any(roles.get(pipes[i].layer, "auto") == "piping" or "default" not in pipes[i].note for i in g)
        return L * (100 if good else 1)
    main = max(groups.values(), key=score)
    # a second train or unit has a network of its own: as large, with the same pipe sizes, and pipes that branch off each other
    size, ods = score(main), {round(pipes[i].od, 3) for i in main}
    for g in list(groups.values()):
        if g is not main and len(g) >= 4 and score(g) >= .4 * size and {round(pipes[i].od, 3) for i in g} <= ods \
                and len({round(math.degrees(math.atan2(pipes[i].y2 - pipes[i].y1, pipes[i].x2 - pipes[i].x1)) % 180 / 5) % 36 for i in g}) > 1:
            main = main + g
    main = set(main)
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


def _solid_share(pts) -> float:
    """Area of the outline against its box: a wall drawn as two parallel lines is thin."""
    b = _bbox(pts)
    return abs(_area(pts)) / max((b[2] - b[0]) * (b[3] - b[1]), 1e-9)


def _wall_lines(loose, tol=0.01):
    """Chains of the pieces on containment-wall layers that do not close: [(layer, points)]."""
    out, by = [], {}
    for lay, a, b in loose:
        if _RING_RX.search(lay) and math.dist(a, b) > tol:
            by.setdefault(lay, []).append((tuple(a), tuple(b)))
    for lay, seg in by.items():
        while seg:
            a, b = seg.pop(0)
            path, grown = [a, b], True
            while grown:
                grown = False
                for i, (p, q) in enumerate(seg):
                    for u, v in ((p, q), (q, p)):
                        if math.dist(path[-1], u) <= tol:
                            path.append(v)
                        elif math.dist(path[0], u) <= tol:
                            path.insert(0, v)
                        else:
                            continue
                        seg.pop(i)
                        grown = True
                        break
                    if grown:
                        break
            closed = len(path) > 3 and math.dist(path[0], path[-1]) <= tol
            if not closed and sum(math.dist(p, q) for p, q in zip(path, path[1:])) > 1.0:
                out.append((lay, _dedup(path)))
    return out


DOOR_GAP_M = 1.5


def _door_gaps(loose, tol=0.01):
    """Pieces that close the door openings (up to 1.5 m) of a building drawn with lines: free ends, nearest pairs first."""
    key = lambda p: (round(p[0] / tol), round(p[1] / tol))  # noqa: E731
    ends = {}
    for lay, a, b in loose:
        for p in (a, b):
            ends.setdefault((lay, key(p)), []).append(p)
    free = [(k[0], v[0]) for k, v in ends.items() if len(v) == 1]
    pairs = sorted((math.dist(p, q), i, j) for i, (l, p) in enumerate(free) for j, (m, q) in enumerate(free[:i]) if l == m and math.dist(p, q) <= DOOR_GAP_M)
    used, out = set(), []
    for _d, i, j in pairs:
        if i not in used and j not in used:
            used |= {i, j}
            out.append((free[i][0], free[i][1], free[j][1]))
    return out


def drawn_areas(s: Session) -> list:
    """Closed outlines on the zone / null-zone layers of the drawing: [{"kind", "name", "layer", "box"}] in local metres."""
    st, out = s.cad_settings(), []
    tf, doc = st.transform(), C.get_index(s.source).doc
    texts = [(t[0], t[1], t[2], t[5]) for t in local_texts(s, 10 ** 9)]
    for e in doc.modelspace():
        for v in C.flatten(e) if area_kind(e.dxf.get("layer", "0")) and s.roles.get(e.dxf.get("layer", "0")) != "hide" else ():
            if v.dxftype() not in ("LWPOLYLINE", "POLYLINE") or not C.entity_in_window(e, st.window):
                continue
            pts = [tf.to_local(x, y) for x, y in C._flat(v, 0.05)]
            if len(pts) < 3 or not (getattr(v, "closed", False) or getattr(v, "is_closed", False) or math.dist(pts[0], pts[-1]) < .01):
                continue
            lay, b = e.dxf.get("layer", "0"), _bbox(pts)
            name = next((t for t, x, y, tl in texts if tl == lay and _pip(x, y, pts)), lay.replace("_", " "))
            out.append({"kind": area_kind(lay), "name": name[:40], "layer": lay, "box": tuple(round(q, 2) for q in b), "rect": _solid_share(pts) > .97})
    return out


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


_H_RX = [(re.compile(r"\b(?:HEIGHT|HT|H)\s*" + P._VAL, re.I), "height"),
         (re.compile(r"\b(?:T\.?O\.?S\.?|TOP\s*(?:OF\s*\w+\s*)?EL\.?|T\.?O\.?C\.?)\s*" + P._VAL, re.I), "top")]


def _height_from_text(texts, pts, default_h, unit_scale):
    bb = _bbox(pts)
    for txt, x, y in texts:
        if not (bb[0] <= x <= bb[2] and bb[1] <= y <= bb[3]) or not _pip(x, y, pts):
            continue
        t = N.normalise(txt)
        for rx, kind in _H_RX:
            m = rx.search(t)
            if m:
                v = P.level_value(m, unit_scale)
                if 0.1 <= v <= 60:
                    return v, f"height from text '{t}'"
    return default_h, f"default height {default_h} m - CHECK"


# ============================================================================ geometry for the viewer
def viewer_geometry(s: Session, limit: int = 60000, ndp: int = 3, hidden: bool = False) -> dict:
    """Whole drawing in local metres (current units / origin / rotation), grouped by layer, for the web canvas."""
    idx = C.get_index(s.source)
    st = s.cad_settings()
    hide = {l.lower() for l, r in s.roles.items() if r == "hide"}
    import numpy as np
    m = np.ones(len(idx.polys), bool)
    vis = m
    if hide and len(idx.layers):
        vis = np.array([str(l).lower() not in hide for l in idx.layers], bool)
    if not hidden:  # hidden=True: the page keeps the hidden layers and shows / hides them by itself
        m &= vis
    ids = np.nonzero(m)[0]
    if len(ids) > limit:
        size = (idx.bbox[ids, 2] - idx.bbox[ids, 0]) + (idx.bbox[ids, 3] - idx.bbox[ids, 1])
        size = size + np.where(vis[ids], size.max() + 1, 0)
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
        out.append([lid[str(idx.layers[i])], np.round(q, ndp).ravel().tolist()])   # order = "ids"
    win = None
    if st.window:
        x0, y0, x1, y1 = st.window
        corners = [tf.to_local(x, y) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
        win = [[round(a, ndp), round(b, ndp)] for a, b in corners]
    circles = []  # centres / quadrants for the snaps: [cx, cy, r, 1 = full circle | 0 = arc]
    k = tf.scale
    cand = [(*idx.circles[i], 1) for i in ids if idx.circles[i] is not None] + \
           [(a[0], a[1], a[2], 0) for a in idx.arcs if str(a[3]).lower() not in hide]
    for cx, cy, r, full in cand[:20000]:
        lx, ly = tf.to_local(cx, cy)
        circles.append([round(lx, 4), round(ly, 4), round(r * k, 4), full])
    b = np.array([[*idx.info.extmin, *idx.info.extmax]], float)[0]  # core of the drawing (stray items left out)
    co = [tf.to_local(x, y) for x, y in ((b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3]))]
    ext = [min(p[0] for p in co), min(p[1] for p in co), max(p[0] for p in co), max(p[1] for p in co)]
    return {"layers": layers, "polys": out, "ids": [int(i) for i in ids], "window": win, "truncated": int(m.sum()) > limit, "circles": circles,
            "extents": [round(v, 3) for v in ext], "colors": C.layer_colors(idx.doc)}


# ============================================================================ surface tracing
def trace_layers_skipped(s: Session, purpose: str = "faces") -> set:
    """Layers left out of a trace graph.

    faces (pick inside): hidden + annotation (grids, dims...) + piping (pipes would cut every floor) unless the user
    turns that off; snap (walk edge, pipe by edges, chains): only the hidden layers.
    """
    skip_roles = {"hide"}
    if purpose == "faces":
        skip_roles |= {"annotation"}
        if s.d().trace_ignore_piping >= 0.5:
            skip_roles |= {"piping"}
    return {l.lower() for l, r in s.roles.items() if r in skip_roles} | {l.lower() for l in s.locked}


def trace_key(s: Session, snap: float, gap: float, purpose: str = "faces"):
    st = s.cad_settings()
    return (purpose, s.source, os.path.getmtime(s.source) if os.path.exists(s.source) else 0, tuple(st.window or ()),
            st.units, round(st.origin_x, 6), round(st.origin_y, 6), round(st.rot_deg, 6),
            tuple(sorted(trace_layers_skipped(s, purpose))), round(snap, 6), round(gap, 6),
            tuple(tuple(round(v, 5) for v in b) for b in s.bridges))


def trace_segments(s: Session, purpose: str = "faces"):
    """(N,4) local-metre segments of the plot window (bbox overlapping the window) for a trace graph."""
    import numpy as np
    idx = C.get_index(s.source)
    st = s.cad_settings()
    skip = trace_layers_skipped(s, purpose)
    ids = _visible_ids(idx, skip, st.window)
    tf = st.transform()
    c, s_ = math.cos(math.radians(tf.rot_deg)), math.sin(math.radians(tf.rot_deg))
    R_ = np.array([[c, s_], [-s_, c]]) * tf.scale
    o = np.array([tf.origin_x, tf.origin_y])
    S = SG.polylines_to_segments([(idx.polys[i] - o) @ R_ for i in ids])
    return np.concatenate([S, np.asarray(s.bridges, float).reshape(-1, 4)]) if s.bridges else S


def _visible_ids(idx, skip, window, pad_frac=0.0):
    import numpy as np
    m = np.ones(len(idx.polys), bool)
    if skip and len(idx.layers):
        m &= np.array([str(l).lower() not in skip for l in idx.layers], bool)
    if window and len(idx.bbox):
        x0, y0, x1, y1 = window
        x0, x1 = min(x0, x1), max(x0, x1)
        y0, y1 = min(y0, y1), max(y0, y1)
        b = idx.bbox
        m &= (b[:, 2] >= x0) & (b[:, 0] <= x1) & (b[:, 3] >= y0) & (b[:, 1] <= y1)
    return np.nonzero(m)[0]


def build_trace_graph(s: Session, snap: float = 0.01, gap: float = 0.05, purpose: str = "faces") -> SG.PlanarGraph:
    return SG.PlanarGraph(trace_segments(s, purpose), snap=snap, gap=gap, close_gaps=purpose == "faces")


def pick_entity(s: Session, x: float, y: float, r: float):
    """Closed polyline / circle whose outline passes within r of (x, y) -> {'pts'} or {'circle': (x, y, r)}."""
    import numpy as np
    idx = C.get_index(s.source)
    st = s.cad_settings()
    tf = st.transform()
    skip = {l.lower() for l, ro in s.roles.items() if ro == "hide"}
    ids = _visible_ids(idx, skip, st.window)
    ids = ids[idx.closed[ids]] if len(ids) else ids
    if not len(ids):
        return None
    dx, dy = tf.to_drawing(x, y)
    rd = r / tf.scale
    b = idx.bbox[ids]
    ids = ids[(b[:, 0] - rd <= dx) & (b[:, 2] + rd >= dx) & (b[:, 1] - rd <= dy) & (b[:, 3] + rd >= dy)]
    best = None
    for i in ids.tolist():
        q = idx.polys[i]
        A, B = q[:-1], q[1:]
        D = B - A
        L2 = np.maximum((D ** 2).sum(1), 1e-30)
        t = np.clip(((dx - A[:, 0]) * D[:, 0] + (dy - A[:, 1]) * D[:, 1]) / L2, 0, 1)
        d = float(np.min(np.hypot(A[:, 0] + t * D[:, 0] - dx, A[:, 1] + t * D[:, 1] - dy)))
        size = float((idx.bbox[i, 2] - idx.bbox[i, 0]) * (idx.bbox[i, 3] - idx.bbox[i, 1]))
        if d <= rd and (best is None or (d, size) < (best[0], best[1])):
            best = (d, size, i)
    if best is None:
        return None
    i = best[2]
    lay = str(idx.layers[i])
    circ = idx.circles[i] if i < len(idx.circles) else None
    if circ is not None:
        cx, cy = tf.to_local(circ[0], circ[1])
        return {"circle": [round(cx, 4), round(cy, 4), round(circ[2] * tf.scale, 4)], "layer": lay}
    pts = SG.simplify([tf.to_local(float(p[0]), float(p[1])) for p in idx.polys[i]], tol=1e-6)
    return {"pts": [[round(p[0], 4), round(p[1], 4)] for p in pts], "layer": lay}


def parse_level_text(text: str, unit_scale: float):
    """'EL +1.200' / 'TOS 2500' / 'H=3000' / 'CL EL 1162' / 'B.O.P' / 'T.O.P' -> {'kind', 'value' (m), 'text'}."""
    t = N.normalise(text)
    for rx, kind in _H_RX:
        m = rx.search(t)
        if m:
            return {"kind": "height" if kind == "height" else "tos", "value": round(P.level_value(m, unit_scale), 4),
                    "text": t}
    el = P.parse_elevations([(t, 0.0, 0.0)], unit_scale)
    if el:
        return {"kind": el[0].kind, "value": el[0].value_m, "text": t}
    m = re.fullmatch(P._VAL, t)
    if m:
        return {"kind": "number", "value": round(P.level_value(m, unit_scale), 4), "text": t}
    return None


def local_texts(s: Session, limit: int = 8000, hidden: bool = False):
    """Texts of the plot window in local metres: [text, x, y, height_m, rot_deg, layer]."""
    idx = C.get_index(s.source)
    st = s.cad_settings()
    tf = st.transform()
    hide = {l.lower() for l, r in s.roles.items() if r == "hide"}
    w = st.window
    out = []
    for txt, x, y, h, rot, lay in getattr(idx, "texts", []):
        if not hidden and str(lay).lower() in hide:
            continue
        if w and not (min(w[0], w[2]) <= x <= max(w[0], w[2]) and min(w[1], w[3]) <= y <= max(w[1], w[3])):
            continue
        lx, ly = tf.to_local(x, y)
        out.append([txt, round(lx, 3), round(ly, 3), round(h * tf.scale, 4),
                    round(tf.angle_to_local(rot), 2), str(lay)])
        if len(out) >= limit:
            break
    return out


def text_at(s: Session, x: float, y: float, r: float):
    best = None
    for t in local_texts(s, limit=10 ** 9):
        txt, tx, ty, h = t[0], t[1], t[2], t[3]
        # distance to the text's rough box (insertion point + length x height)
        rot = math.radians(t[4])
        L = max(len(txt) * h * 0.8, h)
        ux, uy = math.cos(rot), math.sin(rot)
        rx, ry = x - tx, y - ty
        along = rx * ux + ry * uy
        across = -rx * uy + ry * ux
        da = 0 if 0 <= along <= L else min(abs(along), abs(along - L))
        dc = 0 if -0.2 * h <= across <= 1.2 * h else min(abs(across + 0.2 * h), abs(across - 1.2 * h))
        d = math.hypot(da, dc)
        if d <= r and (best is None or d < best[0]):
            best = (d, txt)
    if best is None:
        return None
    lv = parse_level_text(best[1], C.UNITS.get(s.settings.get("units", "m"), 1.0))
    return {"text": best[1], "level": lv}


def merge_items(s: Session, ids) -> list:
    """Join the outlines of several surfaces (they must touch or overlap): the first one keeps its data."""
    its = [i for i in s.items if i.id in ids and i.kind == "prism"]
    if len(its) < 2:
        raise ValueError("Select two or more surfaces (outlines) to merge.")
    rings, holes = SG.union([i.pts for i in its]), []
    if len(rings) != 1:
        raise ValueError("These surfaces do not touch each other: they cannot be merged into one.")
    if any(i.holes for i in its):  # an opening stays open unless another surface covers it
        from . import geom_ops as GO
        holes = [h for _, hs in GO.boolean([(i.pts, i.holes) for i in its], [], "union") for h in hs]
    a, gone = its[0], {i.id for i in its[1:]}
    a.pts, a.outline, a.closures, a.ctrl = rings[0], [], [], []
    a.holes = [[[round(v, 4) for v in p] for p in h] for h in holes]
    a.z0, a.z1 = min(i.z0 for i in its), max(i.z1 for i in its)
    for i in s.items:
        if i.parent in gone:
            i.parent = a.id
    if a.parent in gone | {a.id}:
        a.parent, a.mode = "", "solid"
    s.items = [i for i in s.items if i.id not in gone]
    resolve_relations(s)
    return rings


def split_item(s: Session, it: Item, pieces) -> list:
    """Replace surface ``it`` by its pieces (outlines, or (outline, holes)): same class / heights / relation;
    children follow their piece."""
    from dataclasses import replace
    i = s.items.index(it)
    used = {x.id for x in s.items}
    out = []
    for k, pc in enumerate(pieces):
        pts, holes = pc if isinstance(pc, tuple) and len(pc) == 2 and pc[0] and hasattr(pc[0][0], "__len__") else (pc, [])
        nid = it.id if k == 0 else _next_id(used, it.id + "-")
        used.add(nid)
        out.append(replace(it, id=nid, name=it.name if k == 0 else f"{it.name}-{k + 1}", pts=[[round(v, 4) for v in p] for p in pts],
                           holes=[[[round(v, 4) for v in p] for p in h] for h in holes], ctrl=[], outline=[], src="split",
                           closures=[], note=(it.note + "; " if it.note else "") + f"split piece {k + 1}/{len(pieces)}"))
    s.items[i:i + 1] = out
    for c in s.items:  # re-attach children to the piece that holds them
        if c.parent == it.id and c.kind == "prism":
            for p in out:
                if SG.inside_poly(c.pts, p.pts):
                    c.parent = p.id
                    break
    resolve_relations(s)
    return out


def _next_id(used, pre):
    n = 1
    while f"{pre}{n}" in used:
        n += 1
    return f"{pre}{n}"


def _flat(it) -> tuple:
    q = it.footprint() or [(0, 0)]
    return min(p[0] for p in q), min(p[1] for p in q), max(p[0] for p in q), max(p[1] for p in q)


def _same_place(it, others) -> bool:
    """The same part read twice: most of its outline lies inside another one of its kind."""
    def inside(x, y, P):
        hit = False
        for (x0, y0), (x1, y1) in zip(P, P[1:] + P[:1]):
            if (y0 > y) != (y1 > y) and x < x0 + (y - y0) / (y1 - y0) * (x1 - x0):
                hit = not hit
        return hit
    line, q = ("pipe", "run"), [tuple(v[:2]) for v in it.footprint()]
    if not q:
        return False
    c = sum(v[0] for v in q) / len(q), sum(v[1] for v in q) / len(q)
    q = [(v[0] + .02 * (c[0] - v[0]), v[1] + .02 * (c[1] - v[1])) for v in q]          # a little in: outlines that coincide count
    for o in others:
        if o.kind == it.kind or o.kind in line and it.kind in line:
            P = [tuple(v[:2]) for v in o.footprint()]
            if sum(inside(*v, P) for v in q) >= .6 * len(q):
                return True
    return False


def suggest(s: Session, area=None, graph=None) -> dict:
    """What the program recognises, as CANDIDATES: the user's own items and confirmed leaks are kept.
    ``area`` (x0, y0, x1, y1 in local metres): only what lies in it; the candidates outside it stay."""
    was = s.items, s.leaks, s.settings.get("window"), getattr(s, "found", [])
    out = lambda x, y: area is not None and not (area[0] <= x <= area[2] and area[1] <= y <= area[3])  # noqa: E731
    keep = [it for it in s.items if not it.candidate or any(out(*q[:2]) for q in it.footprint())]      # one that is cut by the edge is not read again: it stays
    cut = [it for it in keep if it.candidate and not all(out(*q[:2]) for q in it.footprint())]
    near = lambda x, y, b: b[0] - .3 <= x <= b[2] + .3 and b[1] - .3 <= y <= b[3] + .3  # noqa: E731
    keep_leaks = [l for l in s.leaks if l.confirmed or l.kind == "user" or l.parent or leak_state(l) == "rejected" or out(l.x, l.y) or any(near(l.x, l.y, _flat(it)) for it in cut)]
    try:
        if area is not None:
            tf, w = s.cad_settings().transform(), was[2]
            q = [tf.to_drawing(x, y) for x in area[::2] for y in area[1::2]]
            b = [min(p[0] for p in q), min(p[1] for p in q), max(p[0] for p in q), max(p[1] for p in q)]
            s.settings["window"] = [max(b[0], min(w[0], w[2])), max(b[1], min(w[1], w[3])), min(b[2], max(w[0], w[2])), min(b[3], max(w[1], w[3]))] if w else b
        res = recognise(s, graph if area is None else None)
    except BaseException:                                       # cancelled or failed: everything is as before
        s.items, s.leaks, s.found = was[0], was[1], was[3]
        raise
    finally:
        s.settings["window"] = was[2]
    used = {it.id for it in keep}
    new = []
    for it in s.items:
        if cut and _same_place(it, cut):
            continue
        it.candidate, it.src = True, "suggest"
        base, k = it.id, 1
        while it.id in used:
            k += 1
            it.id = f"{base}_{k}"
        it.name = it.name if it.name != base else it.id
        used.add(it.id)
        new.append(it)
    tags = {l.tag for l in keep_leaks}
    s.items = keep + new
    s.leaks = keep_leaks + [l for l in s.leaks if l.tag not in tags]
    res["candidates"] = len(new)
    return res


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
    _remap_study(s, old, new)  # keep the study (items, leaks, zones, bridges) on the drawing


def set_rotation(s: Session, rot_deg: float):
    old = s.cad_settings().transform()
    s.settings["rot_deg"] = float(rot_deg)
    new = s.cad_settings().transform()
    _remap_study(s, old, new)


def _shift_study(s, dx, dy):
    _transform_study(s, lambda x, y: (x + dx, y + dy))


def _remap_study(s, old, new):
    """Keep the study on the drawing when units / rotation change."""
    _transform_study(s, lambda x, y: new.to_local(*old.to_drawing(x, y)), new.scale / old.scale,
                     new.rot_deg - old.rot_deg)


def _transform_study(s, f, k=1.0, rot=0.0):
    for it in s.items:
        transform_item(it, f, k, rot)
    for lk in s.leaks:
        lk.x, lk.y = (round(v, 4) for v in f(lk.x, lk.y))
    for z in s.zones:  # zones are axis-aligned: the box around the moved corners
        c = [f(x, y) for x in (z["x0"], z["x1"]) for y in (z["y0"], z["y1"])]
        z["x0"], z["x1"] = min(p[0] for p in c), max(p[0] for p in c)
        z["y0"], z["y1"] = min(p[1] for p in c), max(p[1] for p in c)
    s.bridges = [[round(v, 5) for v in (*f(b[0], b[1]), *f(b[2], b[3]))] for b in s.bridges]


def transform_item(it: Item, f, k: float = 1.0, rot: float = 0.0, mirror: bool = False):
    """Every plan coordinate of an item through ``f(x, y)``; plan sizes x ``k``. Heights are typed metres: kept.
    ``mirror``: f turns left into right (arcs bend the other way).

    The ONE place that knows which fields hold coordinates (frame changes, move, rotate)."""
    def F(x, y):
        p = f(x, y)
        return round(p[0], 4), round(p[1], 4)
    if it.kind == "asset":
        _turn_asset(it, f, k, mirror)
    it.x1, it.y1 = F(it.x1, it.y1)
    it.x2, it.y2 = F(it.x2, it.y2)
    it.x, it.y = F(it.x, it.y)
    it.pts = [list(F(p[0], p[1])) for p in it.pts]
    it.outline = [list(F(p[0], p[1])) for p in it.outline]
    it.path = [[*F(p[0], p[1]), round(p[2] if len(p) > 2 else it.z, 4)] for p in it.path]
    it.closures = [[*F(c[0], c[1]), *F(c[2], c[3])] for c in it.closures]
    it.holes = [[list(F(p[0], p[1])) for p in h] for h in it.holes]
    it.ctrl = [[*F(p[0], p[1]), (-p[2] if mirror else p[2]) if len(p) > 2 else 0.0] for p in it.ctrl]
    if k != 1.0:
        for n in ("od", "r", "lx", "ly", "bend"):
            setattr(it, n, getattr(it, n) * k)
    if it.kind == "valve" and abs(math.sin(math.radians(rot))) > 0.7:
        it.lx, it.ly = it.ly, it.lx
    if it.kind == "asset" and AS.follows(it):
        it.x = it.y = 0.0


def _turn_asset(it, f, k, mirror):
    """Direction, handedness and drawn sizes of a library asset under a plan move."""
    def turned(deg):
        a = math.radians(deg)
        p, q = f(it.x, it.y), f(it.x + math.cos(a), it.y + math.sin(a))
        return round(math.degrees(math.atan2(q[1] - p[1], q[0] - p[0])) % 360, 6) % 360
    if mirror:
        it.flip = not it.flip
    if AS.follows(it):
        if "dir" in it.params:
            it.params = {**it.params, "dir": round((turned(float(it.params["dir"])) + 180) % 360 - 180, 6)}
        return
    it.rot = turned(it.rot)
    if k != 1.0:
        fit = {"LW": ("L", "W"), "D": ("D", "D2"), "drum": ("L", "D"), "drum0": ("L", "D"), "L": ("L",), "W": ("W",)}
        for n in fit.get(AS._type(it.asset).fit, ()):
            if n in it.params:
                it.params = {**it.params, n: round(float(it.params[n]) * k, 4)}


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
        if layer not in self.doc.layers:
            self.doc.layers.add(layer, color=3)
        if len(pts) == 3:
            pts = (*pts, pts[2])
        self.msp.add_3dface(pts, dxfattribs={"layer": layer})
        self.faces += 1


def _exported(it: Item) -> bool:
    return it.include and not it.candidate and it.kind not in REF_KINDS


def resolve_relations(s: Session) -> list:
    """Apply parent / child rules in dependency order; returns warnings. Cycles and missing parents are cut."""
    by = {it.id: it for it in s.items}
    warn = []
    state = {}

    def visit(it, depth=0):
        if state.get(it.id) == 2:
            return
        if state.get(it.id) == 1 or depth > 200:
            warn.append(f"{it.id}: circular parent link removed")
            it.parent, it.mode = "", "solid"
            return
        state[it.id] = 1
        p = by.get(it.parent) if it.parent else None
        if it.parent and (p is None or p is it or p.kind not in ("prism", "vcyl", "asset")):
            warn.append(f"{it.id}: parent '{it.parent}' not found - relation removed")
            it.parent, p = "", None
        if p is not None:
            visit(p, depth + 1)
            if it.parent:  # may have been cleared by the cycle guard
                h = it.z1 - it.z0
                if it.kind in ("run", "sphere", "pipe", "valve", "asset") or p.kind == "asset":
                    if it.mode == "stack":  # resting on the parent's top
                        dz = p.z1 - it.zrange()[0]
                        if abs(dz) > 1e-6:
                            move_item(it, 0, 0, dz)
                    elif it.mode != "solid":
                        it.mode = "stack"
                        dz = p.z1 - it.zrange()[0]
                        move_item(it, 0, 0, dz)
                elif it.mode == "stack":
                    it.z0 = round(p.z1, 4)
                    it.z1 = round(it.z0 + max(h, 0.0), 4)
                elif it.mode == "raise":
                    it.z0 = round(p.z0, 4)
                elif it.mode == "hole":
                    it.z1 = round(p.z1, 4)
        if it.mode not in MODES:
            it.mode = "solid"
        if not it.parent and it.mode != "solid":
            it.mode = "solid"
        state[it.id] = 2
    for it in s.items:
        if it.kind == "asset" and AS._type(it.asset, None) is not None:
            AS.refresh(it)
        visit(it)
    for lk in s.leaks:                    # leak points of an asset follow it
        if lk.parent and lk.parent not in by:
            lk.parent = lk.anchor = ""
        elif lk.parent and lk.anchor:
            q = AS.anchored(by[lk.parent], lk.anchor)
            if q is None:
                lk.anchor = ""
            else:
                lk.x, lk.y, lk.z = (round(v, 4) for v in q)
    return warn


PIT_SKIN = 0.15   # m: floor and walls of a pit that goes below (or through) the surface it is cut in


def _rings(it):
    """(outline, holes) of a prism, straight runs merged; None when it has no area."""
    pts = [tuple(p[:2]) for p in SG.simplify(it.pts)]
    if len(pts) < 3 or abs(SG.area(pts)) < 1e-9 and not SG.self_crossing(pts):
        return None
    hs = [[tuple(p[:2]) for p in SG.simplify(h)] for h in it.holes if len(h) >= 3]
    return pts, [h for h in hs if len(h) >= 3 and abs(SG.area(h)) > 1e-9]


def _regions(it, cut):
    """Plan regions of a prism: its outline minus its openings minus the steps / pits cut into it."""
    r = _rings(it)
    if r is None:
        return []
    pts, holes = r
    if SG.self_crossing(pts):             # reported by item_issues; still valid solids meanwhile
        regs = [([tuple(p) for p in q], []) for q in SG.untangle(pts)]
    else:
        regs = [(pts, [])]
        if not cut and (not holes or len(holes) == 1 and all(SG.pip(*p, pts) for p in holes[0])):
            return [(pts, holes)]
    for h in [*holes, *[c[0] for c in map(_rings, cut) if c]]:
        regs = GO.boolean(regs, [(h, [])], "difference") if regs else []
    return regs


def _solid_span(it, by, depth=0):
    """(z0, z1) of the solid material of a surface: a pit is the block / tray under its floor."""
    if it.mode != "hole":
        return it.z0, it.z1
    p = by.get(it.parent)
    lo = _solid_span(p, by, depth + 1)[0] if p is not None and p.kind == "prism" and depth < 50 else it.z1
    return (lo if lo < it.z0 - MIN_SIZE_M else it.z0 - PIT_SKIN), it.z0


def prism_bodies(it, by=None, kids=None) -> list:
    """[(rings, z0, z1), ...] the solid material of a surface: its body, or for a pit what is left under and around it."""
    by, kids = by or {}, kids or {}
    regs = _regions(it, kids.get(it.id, []))
    lo, hi = _solid_span(it, by)
    if hi - lo <= 1e-9:
        return []
    out = [([o, *hs], lo, hi) for o, hs in regs]
    if it.mode == "hole":
        p = by.get(it.parent)
        top = _solid_span(p, by)[0] if p is not None else it.z1
        r = _rings(it)
        if r and top > it.z0 + MIN_SIZE_M:            # the pit sticks out below its surface: walls around it
            for o, hs in GO.boolean(GO.offset_region(r[0], [], PIT_SKIN), [(r[0], [])], "difference"):
                out.append(([o, *hs], lo, top))
    return out


def item_shells(s: Session, it: Item, by=None, kids=None, tess=None) -> list:
    """[(faces, part or None), ...]: closed solids of one item (every face counter-clockwise seen from outside)."""
    n = tess or s.options()["tess"]
    F = []
    if it.kind == "asset":
        sh, _ = AS.safe_shape(it, n)
        return [(p.faces, p) for p in sh.parts] if sh else []
    if it.kind == "prism":
        if by is None:
            by, kids = _family(s)
        return [(SO._extrude(*b), None) for b in prism_bodies(it, by, kids)]
    small = max(8, round(n * 2 / 3))
    if it.kind == "pipe":
        _cyl_faces((it.x1, it.y1, it.z), (it.x2, it.y2, it.z), it.od / 2, F, small)
    elif it.kind == "run":
        SH.tube_faces(it.run_path(), it.od / 2, F, n=small if it.od < 0.6 else n)
    elif it.kind == "sphere":
        SH.sphere_faces((it.x, it.y, it.z), it.r, F, max(6, n // 2))
    elif it.kind == "valve":
        if min(it.lx, it.ly, it.lz) > 1e-9:
            F = SO._extrude([SO.rect(it.x - it.lx / 2, it.y - it.ly / 2, it.x + it.lx / 2, it.y + it.ly / 2)],
                            it.z - it.lz / 2, it.z + it.lz / 2)
    elif it.kind == "vcyl" and it.z1 - it.z0 > 1e-9:
        _cyl_faces((it.x, it.y, it.z0), (it.x, it.y, it.z1), it.r, F, n=n)
    return [(F, None)] if F else []


def _family(s):
    items = [it for it in s.items if _exported(it)]
    kids = {}
    for it in items:
        if it.parent and it.mode in ("raise", "hole") and it.kind == "prism":
            kids.setdefault(it.parent, []).append(it)
    return {it.id: it for it in items}, kids


def surface_mesh(s: Session, what: str = "solid", only=None) -> list:
    """Closed solids of the items: [{id, cls, layer, faces:[[(x,y,z) x3|4], ...], open}].

    what: "solid" = only what blocks the view of the detectors (the obstructions DXF, the study), "open" = only the
    rest (reference DXF: gratings, mesh, handrails...), "all" = both, the open faces last (``open`` = index of the first).
    Every surface is its own watertight body: a 'raise' / 'hole' child is cut out of its parent through the full height
    and fills the space with its own body, a pit deeper than its slab gets a floor and walls of ``PIT_SKIN``.
    only: ids to make (default all).
    """
    out, o = [], s.options()
    by, kids = _family(s)
    for it in by.values():
        if it.kind == "prism" and it.mode != "hole" and it.z1 <= it.z0 or only is not None and it.id not in only:
            continue
        a, b = [], []
        for faces, part in item_shells(s, it, by, kids, o["tess"]):
            (a if AS.blocks(it, part, o) else b).extend(faces)
        F = a if what == "solid" else b if what == "open" else a + b
        if F:
            out.append({"id": it.id, "cls": it.cls, "layer": layer_for(it.cls), "faces": F,
                        "open": len(a) if what == "all" else 0 if what == "open" else len(F)})
    return out


MIN_SIZE_M = 0.001  # anything thinner than 1 mm is a mistake, not an obstruction


def item_issues(it: Item) -> list:
    """Why this item would be missing or wrong in the 3D model: [{code, text, fix}] (fix: one-click repair or '')."""
    if it.kind != "prism":
        return _issues(it)
    k = ("issues", repr(it.pts), it.z0, it.z1)               # an outline is checked once, not after every change of the model
    return [dict(q) for q in _kept(k, lambda: _issues(it))]


_KEEP, _KEEP_MAX = OrderedDict(), 3000


def _kept(key, make):
    """``make()``, remembered by content: only what changed is worked out again."""
    try:
        v = _KEEP[key]
        _KEEP.move_to_end(key)
        return v
    except KeyError:
        v = _KEEP[key] = make()
        while len(_KEEP) > _KEEP_MAX:
            _KEEP.popitem(last=False)
        return v


def _issues(it: Item) -> list:
    out = []

    def add(code, text, fix=""):
        out.append({"code": code, "text": text, "fix": fix})
    if it.kind == "ref":
        if len(it.path) < 2:
            add("degenerate", "The construction line has no length.", "delete")
    elif it.kind == "prism":
        pts = SG.simplify(it.pts) if len(it.pts) >= 3 else []
        if len(pts) < 3 or not SG.self_crossing(pts) and abs(SG.area(pts)) < MIN_SIZE_M ** 2:
            add("degenerate", "The outline has no area.", "delete")
        elif SG.self_crossing(pts):
            add("crossing", "The outline crosses itself.", "untangle")
        elif abs(sum(abs(SG.area(t)) for t in SG.triangulate(pts)) / abs(SG.area(pts)) - 1) > 0.001:
            add("mesh", "The outline touches itself: the top cannot be filled completely.", "untangle")
        if it.z1 - it.z0 < MIN_SIZE_M:
            add("flat", "The height is zero or negative.", "height")
    elif it.kind == "vcyl":
        if it.z1 - it.z0 < MIN_SIZE_M:
            add("flat", "The height is zero or negative.", "height")
        if it.r < MIN_SIZE_M:
            add("degenerate", "The radius is zero.", "delete")
    elif it.kind == "sphere" and it.r < MIN_SIZE_M:
        add("degenerate", "The radius is zero.", "delete")
    elif it.kind in ("run", "pipe"):
        P_ = it.run_path() if it.kind == "run" else [(it.x1, it.y1, it.z), (it.x2, it.y2, it.z)]
        if len(P_) < 2 or SH.path_length(P_) < MIN_SIZE_M:
            add("degenerate", "The pipe has no length.", "delete")
        elif it.od < MIN_SIZE_M:
            add("degenerate", "The pipe has no diameter.")
    elif it.kind == "valve" and min(it.lx, it.ly, it.lz) < MIN_SIZE_M:
        add("degenerate", "The valve body has a zero side.")
    elif it.kind == "asset":
        why = AS.safe_shape(it)[1]
        if why:
            add("asset", why)
        else:
            for w in AS.warnings(it):
                add("asset", w)
    return out


def all_issues(s: Session) -> dict:
    return {it.id: q for it in s.items if not it.candidate and it.include for q in [item_issues(it)] if q}


_NEW_FIELDS = ("params", "rot", "flip", "occ", "policy", "stream", "eq_type")   # only counted when used: files of older versions keep their stamp


def signature(s: Session) -> str:
    """Changes whenever anything that goes into the exports / the study changes (geometry, frame, occlusion, leaks, zones)."""
    import hashlib
    d = {"items": [asdict(i) for i in s.items if i.include and not i.candidate],
         "leaks": [asdict(k) for k in s.leaks if k.confirmed], "zones": s.zones,
         "frame": [s.settings.get(k) for k in ("units", "origin_x", "origin_y", "rot_deg", "window")]}
    d["items"] = [i for i in d["items"] if i["kind"] not in REF_KINDS]
    for i in d["items"]:  # looks only
        for k in ("ctrl", "closed", "color", "lock", "note", "outline", "closures", "group", "src", "conf", "reason", "rec_type"):
            if not (k == "closed" and i["kind"] == "asset"):
                i.pop(k, None)
        for k in _NEW_FIELDS + (() if i["kind"] == "asset" else ("asset",)):
            if k == "asset" or not i[k] or k == "params" and i["kind"] != "asset":
                i.pop(k)
        for k in ("press", "temp"):
            if i[k] is None:
                i.pop(k)
    for k in d["leaks"]:
        k.pop("status")
        for n in ("fluid", "parent", "anchor", "cone"):
            if not k[n] or n == "anchor":
                k.pop(n)
    if s.options() != AS.EXPORT_DEFAULTS:
        d["export"] = s.options()
    return hashlib.sha1(json.dumps(d, sort_keys=True, default=str).encode("utf8")).hexdigest()[:16]


def repair_item(s: Session, it: Item) -> str:
    """One-click repair of the first issue; returns what was done ('' = nothing to repair)."""
    q = item_issues(it)
    if not q:
        return ""
    fix = q[0]["fix"]
    if fix == "delete":
        s.items.remove(it)
        resolve_relations(s)
        return f"{it.id} removed (it had no size)"
    if fix == "height":
        d = s.d()
        h = {"building": d.building_h, "structure": d.structure_h, "slab": d.slab_h, "pit": d.pit_depth,
             "roof": d.roof_h, "vessel": d.vessel_h, "custom": d.custom_h}.get(it.cls, d.equipment_h)
        if it.z1 < it.z0 - MIN_SIZE_M:
            it.z0, it.z1 = it.z1, it.z0
        else:
            it.z1 = round(it.z0 + h, 4)
        resolve_relations(s)
        return f"{it.id}: height is now {it.z1 - it.z0:.2f} m"
    if fix == "untangle":
        pieces = SG.untangle(it.pts)
        if not pieces:
            return ""
        if len(pieces) == 1:
            it.pts, it.outline, it.ctrl = pieces[0], [], []
            return f"{it.id}: outline repaired"
        return f"{it.id}: split into {len(split_item(s, it, pieces))} clean surfaces"
    return ""


def _cyl_faces(p1, p2, r, F, n=16):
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
        F.append((ring(p1, t0), ring(p1, t1), ring(p2, t1), ring(p2, t0)))
        F.append((tuple(p1), ring(p1, t1), ring(p1, t0)))
        F.append((tuple(p2), ring(p2, t0), ring(p2, t1)))


def write_3d(s: Session, path: str, what: str = "solid") -> dict:
    """3DFACE model: "solid" = the obstructions, "open" = the reference model of what the detectors see through."""
    resolve_relations(s)
    k, code = UNIT_OUT[s.options()["units"]]
    w = _W3D()
    w.doc.header["$INSUNITS"] = code
    mesh = surface_mesh(s, what)
    for m in mesh:
        lay = m["layer"] if what == "solid" else m["layer"].replace("D3D_", "REF_", 1)
        for f in m["faces"]:
            w.face(f if k == 1.0 else [tuple(v * k for v in p) for p in f], lay)
    w.doc.saveas(path)
    chk = strict_check(path)
    return {"items": len(mesh), "faces": w.faces, **chk}


def zone_issues(s: Session) -> list:
    """Null-zones must lie in a zone of the drawing: [{level, text}]. A null-zone without a parent takes the zone around it."""
    out, zs = [], {str(z.get("id")): z for z in s.zones if z.get("kind", "zone") != "null"}
    ov = lambda a, b: a["x0"] < b["x1"] and b["x0"] < a["x1"] and a["y0"] < b["y1"] and b["y0"] < a["y1"]  # noqa: E731
    for n in s.zones:
        if n.get("kind") != "null":
            if min(n["x1"] - n["x0"], n["y1"] - n["y0"], float(n.get("z1", 6)) - float(n.get("z0", 0))) <= 0:
                out.append({"level": "error", "zone": n.get("id"), "text": f"Zone {n.get('name')} has no volume."})
            continue
        nm, p = n.get("name") or "null-zone", zs.get(str(n.get("parent") or ""))
        if p is None:
            cx, cy = (n["x0"] + n["x1"]) / 2, (n["y0"] + n["y1"]) / 2
            hit = [z for z in zs.values() if z["x0"] <= cx <= z["x1"] and z["y0"] <= cy <= z["y1"]]
            p = min(hit, key=lambda z: (z["x1"] - z["x0"]) * (z["y1"] - z["y0"]), default=None)
            n["parent"] = str(p.get("id")) if p else ""
        if p is None:
            out.append({"level": "error", "zone": n.get("id"), "text": f"Null-zone {nm} belongs to no zone: draw it inside a zone or choose its zone."})
        elif not ov(n, p) or float(n.get("z0", 0)) >= float(p.get("z1", 6)) or float(n.get("z1", 3)) <= float(p.get("z0", 0)):
            out.append({"level": "error", "zone": n.get("id"), "text": f"Null-zone {nm} lies outside its zone {p.get('name')}: it excludes nothing."})
        elif n["x0"] < p["x0"] - 1e-6 or n["y0"] < p["y0"] - 1e-6 or n["x1"] > p["x1"] + 1e-6 or n["y1"] > p["y1"] + 1e-6:
            out.append({"level": "warn", "zone": n.get("id"), "text": f"Null-zone {nm} sticks out of its zone {p.get('name')}."})
        z0, z1 = float(n.get("z0", 0)), float(n.get("z1", 3))
        hid = [k.tag for k in s.leaks if k.confirmed and n["x0"] <= k.x <= n["x1"] and n["y0"] <= k.y <= n["y1"] and z0 <= k.z <= z1]
        if hid:
            out.append({"level": "error", "zone": n.get("id"), "text": f"Null-zone {nm} hides confirmed leak source(s) {', '.join(hid)}."})
    return out


_GEO = ("kind", "x1", "y1", "x2", "y2", "z", "od", "x", "y", "lx", "ly", "lz", "r", "z0", "z1", "pts", "mode", "path", "bend", "occlude",
        "holes", "closed", "asset", "params", "rot", "flip", "occ", "policy")


_SOLIDS = {}   # key -> triangles


def _mesh_keys(s: Session) -> dict:
    """id -> short text that changes whenever the solid of the item changes: its own geometry, that of the surfaces it is
    cut into and of those cut into it, and the export settings."""
    import hashlib
    by, kids = _family(s)
    opt, own = repr(sorted(s.options().items())), {}
    for i, it in by.items():
        own[i] = repr([getattr(it, k) for k in _GEO] + ([id(AS._type(it.asset, None))] if it.asset else []))

    def one(it):
        q, p, n = [opt, own[it.id]], by.get(it.parent) if it.mode == "hole" else None, 0
        while p is not None and n < 60:
            q.append(own[p.id])
            p, n = by.get(p.parent) if p.mode == "hole" else None, n + 1
        q += [own[c.id] for c in kids.get(it.id, [])]
        return hashlib.sha1("|".join(q).encode("utf8", "replace")).hexdigest()[:16]
    return {i: one(it) for i, it in by.items()}


def mesh_json(s: Session, have: dict | None = None) -> dict:
    """Triangles for the WebGL preview: per item flat xyz list (z up) + its class; ``open`` = first number of the part the
    detectors see through. ``key`` names the solid: for items whose key is in ``have`` (id -> key) the triangles are left
    out, the page still has them."""
    resolve_relations(s)
    keys, have = _mesh_keys(s), have or {}
    by, out = {it.id: it for it in s.items}, []
    new = {i for i, k in keys.items() if k not in _SOLIDS}
    if new:
        if len(_SOLIDS) > 2 * len(keys) + 500:                   # what undo may bring back stays, within reason
            now = set(keys.values())
            for k in [k for k in _SOLIDS if k not in now]:
                del _SOLIDS[k]
        made = {m["id"]: _triangles(m) for m in surface_mesh(s, "all", new)}
        _SOLIDS.update({keys[i]: made.get(i) for i in new})
    for i, k in keys.items():
        if _SOLIDS[k]:
            out.append({"id": i, "cls": by[i].cls, "key": k, **({} if have.get(i) == k else _SOLIDS[k])})
    return {"items": out, "issues": all_issues(s)}


def _triangles(m: dict) -> dict:
    tri, cut = [], 0
    for i, f in enumerate(m["faces"]):
        if i == m["open"]:
            cut = len(tri)
        for t in [f] if len(f) == 3 else [(f[0], f[1], f[2]), (f[0], f[2], f[3])]:
            for p in t:
                tri += [round(p[0], 4), round(p[1], 4), round(p[2], 4)]
    return {"tri": tri, "open": cut if m["open"] < len(m["faces"]) else len(tri)}


_WROTE_2D: dict = {}


def write_2d(s: Session, path: str) -> dict:
    """The cleaned 2D plan. The same plan is not written twice: surfaces and pipes are not part of it, so after an edit of the
    model the file of the last export is still right (as long as nobody touched it)."""
    sig = json.dumps([os.path.abspath(s.source), os.path.getmtime(s.source), asdict(s.cad_settings()), s.options()["units"], s.zones,
                      [(l.tag, l.x, l.y) for l in s.leaks if l.confirmed]], sort_keys=True, default=str)
    at = lambda: (os.path.getmtime(path), os.path.getsize(path)) if os.path.exists(path) else None  # noqa: E731
    was = _WROTE_2D.get(os.path.abspath(path))
    if was and was[0] == sig and was[1] == at():
        return dict(was[2])
    out = _write_2d(s, path)
    _WROTE_2D[os.path.abspath(path)] = sig, at(), dict(out)
    return out


def _write_2d(s: Session, path: str) -> dict:
    doc = C.get_index(s.source).doc
    st = s.cad_settings()
    ov = {"zones": [z for z in s.zones if z.get("kind", "zone") == "zone"],
          "null_zones": [z for z in s.zones if z.get("kind") == "null"],
          "leaks": [{"tag": l.tag, "x": l.x, "y": l.y} for l in s.leaks if l.confirmed]}
    # same units as the 3D model, so both land on each other in Detect3D; the file is read back once, for the audit and the check
    with C.no_gc():
        return C.clean_to_local(doc, st, path, overlays=ov, unit=UNIT_OUT[s.options()["units"]], check=strict_check)


GEO_BOX, GEO_CYL, GEO_MESH, GEO_AABB = "Exact box", "Exact cylinder", "Mesh (3DFACE)", "AABB fallback"
DIAGONAL = "diagonal in plan: a box would block a whole rectangle; modelled in the 3D obstructions DXF"


def box_rows(s: Session) -> list:
    """The CAD Creation table. Geometry (last column) says how far a row can be trusted: exact box / cylinder, AABB
    fallback (the box around a round or bent body: slightly too big) or mesh (only the 3D DXF has its shape)."""
    rows = [["Name", "Shape", "Point 1 X", "Point 1 Y", "Point 1 Z", "Point 2 X", "Point 2 Y", "Point 2 Z", "Radius",
             "Height", "Layer", "Note", "Geometry"]]
    resolve_relations(s)
    o = s.options()
    k = UNIT_OUT[o["units"]][0]
    d3, seen = [], []
    for it in s.items:
        if not _exported(it):
            continue
        a, b = item_rows(s, it)
        if a or b:
            rows += a
            d3 += b
        else:
            seen.append([it.name, "not exported", *[""] * 8, layer_for(it.cls),
                         {"pass": "reference only", "null": "null-zone"}.get(AS.occ_of(it), "open item: detectors see through it"), ""])
    if d3:
        rows.append([])
        rows.append(["USE 3D DXF IMPORT - these surfaces are not boxes; import the 3D obstructions DXF for them"])
        rows += d3
    if seen:
        rows.append([])
        rows.append(["OPEN / REFERENCE ITEMS - left out of the obstructions (see the open items DXF)"])
        rows += seen
    if k != 1.0:
        rows = [[round(v * k, 4) if 2 <= i <= 9 and isinstance(v, (int, float)) else v for i, v in enumerate(r)] for r in rows]
    return rows


def _asset_rows(s, it, lay, o):
    """An asset whose blocking parts are all boxes / upright cylinders becomes exact rows, anything else one mesh row."""
    sh, _ = AS.safe_shape(it, o["tess"])
    parts = AS.split_parts(it, sh, o)[0] if sh else []
    if not parts:
        return [], []
    ex = [SO.box_of(p) for p in parts]
    if all(ex) and len(ex) <= 40:
        rows = []
        for n, (kind, a, b) in enumerate(ex):
            nm = f"{it.name}-{n + 1}" if len(ex) > 1 else it.name
            a = [round(v, 4) for v in a]
            rows.append([nm, "Box", *a, *(round(v, 4) for v in b), "", "", lay, "", GEO_BOX] if kind == "Box" else
                        [nm, "Cylinder", *a, "", "", "", round(b[0], 4), round(b[1], 4), lay, "", GEO_CYL])
        return rows, []
    lo, hi = SO.Shape(parts).bounds()
    what = AS._type(it.asset).label
    return [], [[it.name, "use 3D DXF import", *(round(v, 4) for v in lo), *(round(v, 4) for v in hi), "", round(hi[2] - lo[2], 3), lay,
                 f"{what}: modelled in the 3D obstructions DXF; the two points are only the box around it", GEO_MESH]]


def item_rows(s: Session, it: Item):
    """(CAD Creation rows, "use 3D DXF import" rows) of one item; both empty when it is not an obstruction."""
    lay, rows, d3, o = layer_for(it.cls), [], [], s.options()
    if it.kind == "asset":
        return _asset_rows(s, it, lay, o)
    if not AS.blocks(it, None, o):
        return rows, d3
    if it.kind == "run":
        return _run_rows(it, lay)
    if it.kind == "sphere":
        d3.append([it.name, "use 3D DXF import", round(it.x, 4), round(it.y, 4), round(it.z - it.r, 4), "", "",
                   round(it.z + it.r, 4), it.r, round(2 * it.r, 3), lay, "sphere: modelled in the 3D obstructions DXF", GEO_MESH])
        return rows, d3
    if it.kind == "vcyl":
        rows.append([it.name, "Cylinder", it.x, it.y, it.z0, "", "", "", it.r, round(it.z1 - it.z0, 3), lay, "", GEO_CYL])
    elif it.kind == "pipe":
        dx, dy = abs(it.x2 - it.x1), abs(it.y2 - it.y1)
        L = math.hypot(dx, dy) or 1.0
        r = it.od / 2
        if min(dx, dy) > r:
            d3.append([it.name, "use 3D DXF import", "", "", round(it.z - r, 4), "", "", round(it.z + r, 4), round(r, 4),
                       "", lay, DIAGONAL, GEO_MESH])
            return rows, d3
        ex, ey = r * math.sqrt(max(0, 1 - (dx / L) ** 2)), r * math.sqrt(max(0, 1 - (dy / L) ** 2))
        rows.append([it.name, "Box", round(min(it.x1, it.x2) - ex, 4), round(min(it.y1, it.y2) - ey, 4),
                     round(it.z - r, 4), round(max(it.x1, it.x2) + ex, 4), round(max(it.y1, it.y2) + ey, 4),
                     round(it.z + r, 4), "", "", lay, "horizontal pipe as box (CAD Creation cylinder is vertical)", GEO_AABB])
    elif it.kind == "valve":
        rows.append([it.name, "Box", it.x - it.lx / 2, it.y - it.ly / 2, it.z - it.lz / 2, it.x + it.lx / 2,
                     it.y + it.ly / 2, it.z + it.lz / 2, "", "", lay, "", GEO_BOX])
    else:
        cut = any(c.parent == it.id and c.mode in ("raise", "hole") and _exported(c) for c in s.items)
        if it.mode == "hole" or cut or it.holes or not SG.is_axis_rect(it.pts):
            why = ("pit / opening" if it.mode == "hole" else "has openings" if it.holes else
                   "has cut-outs (steps / pits)" if cut else
                   "not an axis-aligned rectangle")
            d3.append([it.name, "use 3D DXF import", "", "", it.z0, "", "", it.z1, "", round(it.z1 - it.z0, 3),
                       lay, f"{why}: modelled in the 3D obstructions DXF ({len(it.pts)} vertices)", GEO_MESH])
            return rows, d3
        bb = _bbox(it.pts)
        rows.append([it.name, "Box", round(bb[0], 4), round(bb[1], 4), it.z0, round(bb[2], 4), round(bb[3], 4),
                     it.z1, "", "", lay, "", GEO_BOX])
    return rows, d3


def _run_rows(it: Item, lay: str):
    """CAD Creation rows for a run: vertical legs -> Cylinder, horizontal legs -> Box; sloped legs and the elbows
    are only in the 3D obstructions DXF (the boxes overlap at the corners, so the obstruction is still covered)."""
    rows, d3 = [], []
    r = it.od / 2
    P = SH.clean_path([(p[0], p[1], p[2] if len(p) > 2 else it.z) for p in it.path])
    for k, (a, b) in enumerate(zip(P[:-1], P[1:])):
        nm = f"{it.name}-{k + 1}" if len(P) > 2 else it.name
        h = math.hypot(b[0] - a[0], b[1] - a[1])
        dz = b[2] - a[2]
        if h < 1e-6:
            rows.append([nm, "Cylinder", round(a[0], 4), round(a[1], 4), round(min(a[2], b[2]), 4), "", "", "",
                         round(r, 4), round(abs(dz), 3), lay, "vertical leg (riser)", GEO_CYL])
        elif abs(dz) < 1e-6:
            dx, dy = abs(b[0] - a[0]), abs(b[1] - a[1])
            if min(dx, dy) > r:
                d3.append([nm, "use 3D DXF import", "", "", round(a[2] - r, 4), "", "", round(a[2] + r, 4), round(r, 4),
                           "", lay, DIAGONAL, GEO_MESH])
                continue
            ex, ey = r * math.sqrt(max(0, 1 - (dx / h) ** 2)), r * math.sqrt(max(0, 1 - (dy / h) ** 2))
            rows.append([nm, "Box", round(min(a[0], b[0]) - ex, 4), round(min(a[1], b[1]) - ey, 4), round(a[2] - r, 4),
                         round(max(a[0], b[0]) + ex, 4), round(max(a[1], b[1]) + ey, 4), round(a[2] + r, 4), "", "",
                         lay, "horizontal leg as box", GEO_AABB])
        else:
            d3.append([nm, "use 3D DXF import", "", "", round(min(a[2], b[2]) - r, 4), "", "", round(max(a[2], b[2]) + r, 4),
                       round(r, 4), "", lay, "sloped leg: modelled in the 3D obstructions DXF", GEO_MESH])
    return rows, d3


def move_item(it: Item, dx: float, dy: float, dz: float = 0.0):
    """Translate any item in place."""
    transform_item(it, lambda x, y: (x + dx, y + dy))
    for n in ("z", "z0", "z1"):
        setattr(it, n, round(getattr(it, n) + dz, 4))
    it.path = [[p[0], p[1], round(p[2] + dz, 4)] for p in it.path]


def rotate_item(it: Item, deg: float, cx: float, cy: float):
    """Rotate any item in plan about (cx, cy)."""
    c, s_ = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    transform_item(it, lambda x, y: (cx + (x - cx) * c - (y - cy) * s_, cy + (x - cx) * s_ + (y - cy) * c), 1.0, deg)


def convert_item(it: Item, shape: str) -> Item:
    """Change the shape of an item keeping its plan size and heights (prism / vcyl / hcyl / sphere).

    The traced outline is kept, so a surface changed to a cylinder and back is its original outline again."""
    if it.kind == "prism" and it.pts:
        it.outline = [list(p) for p in it.pts]
    it.ctrl = []
    pts = it.outline if it.outline else it.footprint()
    z0, z1 = it.zrange()
    if shape == "prism" and it.outline:
        d = {"kind": "prism", "pts": [list(p) for p in it.outline], "z0": z0, "z1": z1}
    else:
        d = SH.fit_shape(pts, shape, z0, max(z1 - z0, 0.01))
    for k in ("pts", "path"):
        setattr(it, k, [])
    for k, v in d.items():
        setattr(it, k, v)
    if d["kind"] == "run":
        it.z = d["path"][0][2]
    if d["kind"] != "prism":
        it.parent, it.mode = (it.parent, it.mode) if it.mode == "stack" else ("", "solid")
    return it


def overlay_png(s: Session, path: str, title: str = "") -> str:
    """Review picture. Colour = class; filled = blocks the view, hatched = open (seen through), dashed line = reference
    only; leak points: star = confirmed, ring = waiting for the engineer, cross = rejected."""
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib.collections import LineCollection
    from matplotlib.figure import Figure
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch, PathPatch, Rectangle
    from matplotlib.path import Path as MPath
    g = viewer_geometry(s, limit=40000)
    fig = Figure(figsize=(12, 9), dpi=110)
    ax = fig.add_subplot(111)
    # one collection for the whole drawing: tens of thousands of separate lines take most of the export time
    ax.add_collection(LineCollection([list(zip(flat[0::2], flat[1::2])) for _, flat in g["polys"]],
                                     colors="#adb5bd", linewidths=0.4, zorder=2, capstyle="projecting"))
    used, how, o = {}, set(), s.options()
    for it in s.items:
        if not _exported(it):
            continue
        c = it.color or CLS_COLOR.get(it.cls, "#7048e8")
        sh = AS.safe_shape(it)[0] if it.kind == "asset" else None
        rings = sh.outline if sh else [it.footprint()] + (it.holes if it.kind == "prism" else [])
        rings = [r for r in rings if len(r) > 1]
        if not rings:
            continue
        V = [tuple(p[:2]) for r in rings for p in [*r, r[0]]]
        K_ = [k for r in rings for k in [MPath.MOVETO] + [MPath.LINETO] * (len(r) - 1) + [MPath.CLOSEPOLY]]
        occ = AS.occ_of(it)
        if occ == "solid" or occ == "porous" and AS.policy_of(it, o) == "solid":
            look = {"fc": c, "alpha": 0.45, "ls": "--" if it.mode == "hole" else "-"}
        elif occ == "porous":
            look = {"fc": "none", "hatch": "////", "alpha": 0.8}
        else:
            look = {"fc": "none", "ls": ":"}
        how.add("solid" if look.get("fc") == c else "open" if "hatch" in look else "ref")
        used[it.cls] = c if not it.color else used.get(it.cls, c)
        ax.add_patch(PathPatch(MPath(V, K_), ec=c, lw=0.6, **look))
        for q in sh.symbol if sh else ():
            ax.plot([p[0] for p in q], [p[1] for p in q], color=c, lw=0.5)
    for z in s.zones:
        nul = z.get("kind") == "null"
        ax.add_patch(Rectangle((z["x0"], z["y0"]), z["x1"] - z["x0"], z["y1"] - z["y0"], fc="none", lw=1.0, ls="-.",
                               ec="#c2255c" if nul else "#2b8a3e", hatch="xx" if nul else None, alpha=0.5))
        ax.annotate(z.get("name", ""), (z["x0"], z["y1"]), (2, -8), textcoords="offset points", fontsize=7,
                    color="#c2255c" if nul else "#2b8a3e")
    st = {"confirmed": ("*", "#c92a2a"), "pending": ("o", "#f08c00"), "rejected": ("x", "#868e96")}
    states = set()
    for lk in s.leaks:
        q = leak_state(lk)
        states.add(q)
        m, c = st[q]
        ax.plot([lk.x], [lk.y], marker=m, color=c, ms=8, mfc=c if lk.confirmed else "none")
        ax.annotate(lk.tag, (lk.x, lk.y), (lk.x + 0.3, lk.y + 0.25), fontsize=7, color=c)
    if g["window"]:
        w = g["window"] + g["window"][:1]
        ax.plot([p[0] for p in w], [p[1] for p in w], "g--", lw=0.8)
        xs, ys = [p[0] for p in g["window"]], [p[1] for p in g["window"]]
        ax.set_xlim(min(xs), max(xs)); ax.set_ylim(min(ys), max(ys))  # noqa: E702
    ax.autoscale_view()                       # only where no window fixed the limits
    key = [Patch(fc=c, ec=c, alpha=0.45, label=n) for n, c in used.items()]
    key += [Patch(fc="none", ec="#495057", hatch="////", label="open: seen through")] if "open" in how else []
    key += [Line2D([], [], color="#495057", ls=":", label="reference only")] if "ref" in how else []
    key += [Line2D([], [], color=st[q][1], marker=st[q][0], ls="", mfc=st[q][1] if q == "confirmed" else "none", label=f"leak: {q}")
            for q in st if q in states]
    if key:
        ax.legend(handles=key, loc="upper left", bbox_to_anchor=(1.01, 1), fontsize=7, frameon=False)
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
    if surface_mesh(s, "open"):
        res["checks"]["3d_open"] = write_3d(s, f("3D_open_items.dxf"), "open")
        res["files"]["3d_open_dxf"] = f("3D_open_items.dxf")
    elif os.path.exists(f("3D_open_items.dxf")):
        os.remove(f("3D_open_items.dxf"))          # from an earlier export: it no longer belongs to the model
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "CAD Creation items"
    for r in box_rows(s):
        ws.append(r)
    ws2 = wb.create_sheet("Leak sources")
    ws2.append(["Tag", "Kind", "X (m)", "Y (m)", "Z (m)", "Confirmed", "Note", "Status", "Fluid", "Belongs to", "Leak point"])
    for lk in s.leaks:
        ws2.append([lk.tag, lk.kind, lk.x, lk.y, lk.z, "YES" if lk.confirmed else "proposal", lk.note,
                    leak_state(lk), lk.fluid, lk.parent, lk.anchor])
    ws3 = wb.create_sheet("Settings")
    for q, v in s.settings.items():
        ws3.append([q, json.dumps(v) if isinstance(v, (list, dict)) else v])
    for q, v in s.options().items():
        ws3.append(["export " + q, v])
    wb.save(f("Detect3D_items.xlsx"))
    res["files"]["xlsx"] = f("Detect3D_items.xlsx")
    with open(f("items.csv"), "w", newline="", encoding="utf8") as fh:
        wr = csv.writer(fh)
        wr.writerow(["id", "kind", "class", "name", "layer", "include", "x1", "y1", "x2", "y2", "z", "od", "x", "y",
                     "r", "z0", "z1", "parent", "mode", "group", "candidate", "path", "bend", "note", "asset", "params", "rot", "occlusion"])
        for it in s.items:
            wr.writerow([it.id, it.kind, it.cls, it.name, it.layer, it.include, it.x1, it.y1, it.x2, it.y2, it.z,
                         it.od, it.x, it.y, it.r, it.z0, it.z1, it.parent, it.mode, it.group, it.candidate,
                         json.dumps(it.path) if it.path else "", it.bend, it.note, it.asset,
                         json.dumps(it.params) if it.params else "", it.rot, AS.occ_of(it)])
    res["files"]["csv"] = f("items.csv")
    res["files"]["png"] = overlay_png(s, f("overlay_check.png"))
    res["signature"] = s.info["export_sig"] = signature(s)
    res["files"]["session"] = s.save(f("session.json"))
    res["ok"] = all(c.get("ok") for c in res["checks"].values())
    return res


# ============================================================================ strict DXF check
def strict_check(path) -> dict:
    """Everything AutoCAD trips on ("press ENTER" + empty drawing) - all counts must be 0. A path, or the document read from it."""
    if isinstance(path, (str, os.PathLike)):
        with C.no_gc():
            path = ezdxf.readfile(path)
    d = path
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
