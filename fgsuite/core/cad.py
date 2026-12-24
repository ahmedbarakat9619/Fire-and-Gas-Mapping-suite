"""2D CAD front-end: read a DXF, infer units, pick the plot window and origin, transform to the study's local frame
(metres, X east, Y north) and write an AutoCAD/Detect3D-safe DXF.

Lessons built in (each one cost time on a real study):
* ``$INSUNITS`` is often wrong (drawing in mm declared as metres) -> units inferred from the extents, user override.
* A file may hold several drawings -> the user picks the plot window; only entities inside it are kept.
* Nested blocks -> INSERTs are exploded recursively before transforming.
* Copying entities between documents carried undefined linetypes / stale references and AutoCAD refused the file
  -> the output is rebuilt from primitives (R2010, only defined linetypes) and must pass ``audit()`` with 0 errors
  and 0 fixes.
* DWG cannot be read without the ODA converter: the user saves as DXF in AutoCAD; Detect3D may need the output saved
  back as DWG (AutoCAD SAVEAS 2013/2010 DWG).
"""
from __future__ import annotations

import contextlib
import gc
import math
import os
import struct
from dataclasses import asdict, dataclass, field

import ezdxf
from ezdxf import bbox
from ezdxf import path as dxfpath

from . import label as LB

UNITS = {  # label: metres per drawing unit
    "mm": 0.001, "cm": 0.01, "m": 1.0, "in": 0.0254, "ft": 0.3048, "dm": 0.1, "yd": 0.9144, "km": 1000.0,
}
INSUNITS_CODE = {4: "mm", 5: "cm", 6: "m", 1: "in", 2: "ft", 14: "dm", 10: "yd", 7: "km", 21: "ft"}
CURVE_TOL = 1e-4        # chord error of curves, as a fraction of the size of the drawing (5 mm on a 50 m plot)
FAR_ORIGIN_M = 10000.0  # a drawing farther than this from 0,0 (UTM / plant grid) gets a local origin at its corner
HATCH_SUFFIX = " (hatch)"  # outlines of hatches: a layer of their own, hidden until the user shows it
UNSUPPORTED = {"3DSOLID", "BODY", "REGION", "SURFACE", "EXTRUDEDSURFACE", "LOFTEDSURFACE", "REVOLVEDSURFACE",
               "SWEPTSURFACE", "PLANESURFACE", "HELIX", "RAY", "XLINE", "ACAD_TABLE", "PDFUNDERLAY", "DWFUNDERLAY",
               "DGNUNDERLAY", "UNDERLAY", "OLE2FRAME", "IMAGE"}
ANNOTATION_TYPES = {"TEXT", "MTEXT", "DIMENSION", "HATCH", "LEADER", "MULTILEADER", "ATTRIB", "ATTDEF", "TOLERANCE",
                    "VIEWPORT", "IMAGE", "WIPEOUT", "OLE2FRAME"}
DEFAULT_SKIP_LAYERS = {"defpoints"}


@dataclass
class CadTransform:
    """local = Rot(rot_deg) . ((p - origin) * scale) ; origin in drawing units, scale = metres per drawing unit."""
    origin_x: float = 0.0
    origin_y: float = 0.0
    scale: float = 1.0
    rot_deg: float = 0.0

    def to_local(self, x, y):
        dx, dy = (x - self.origin_x) * self.scale, (y - self.origin_y) * self.scale
        if not self.rot_deg:
            return dx, dy
        c, s = math.cos(math.radians(self.rot_deg)), math.sin(math.radians(self.rot_deg))
        return c * dx - s * dy, s * dx + c * dy

    def to_drawing(self, X, Y):
        c, s = math.cos(math.radians(-self.rot_deg)), math.sin(math.radians(-self.rot_deg))
        dx, dy = c * X - s * Y, s * X + c * Y
        return self.origin_x + dx / self.scale, self.origin_y + dy / self.scale

    def angle_to_local(self, a_deg):
        return a_deg + self.rot_deg

    def angle_to_drawing(self, a_deg):
        return a_deg - self.rot_deg

    def matrix(self):
        from ezdxf.math import Matrix44
        return (Matrix44.translate(-self.origin_x, -self.origin_y, 0) @ Matrix44.scale(self.scale, self.scale, self.scale)
                @ Matrix44.z_rotate(math.radians(self.rot_deg)))


@dataclass
class CadSettings:
    """Stored in the project (project.cad) so every export can go back to the original drawing."""
    source: str = ""
    units: str = "mm"
    window: list = field(default_factory=list)  # [x0, y0, x1, y1] drawing units ([] = whole drawing)
    origin_x: float = 0.0
    origin_y: float = 0.0
    rot_deg: float = 0.0
    skip_layers: list = field(default_factory=list)
    local_dxf: str = ""

    @classmethod
    def from_dict(cls, d: dict | None) -> "CadSettings":
        s = cls()
        for k, v in (d or {}).items():
            if hasattr(s, k):
                setattr(s, k, v)
        return s

    def to_dict(self) -> dict:
        return asdict(self)

    def transform(self) -> CadTransform:
        return CadTransform(self.origin_x, self.origin_y, UNITS.get(self.units, 1.0), self.rot_deg)


# ----------------------------------------------------------------------------- reading & inspection
@contextlib.contextmanager
def no_gc():
    """No garbage collection while hundreds of thousands of objects are made that all stay: it only walks over them."""
    on = gc.isenabled()
    gc.disable()
    try:
        yield
    finally:
        if on:
            gc.enable()


def read(path: str, say=None):
    """The drawing with its external references inside. ``say``: called with the name of the program that turns a DWG into DXF."""
    with no_gc():
        doc = _read(path, say)
        bring_xrefs(doc, path, say)
        return doc


def bring_xrefs(doc, path: str, say=None, above=()):
    """The drawings that this one only points to (XREF) are read and put in their place. Without them a plant drawing is often blank. Looked for
    where AutoCAD looks: the path that is written, then the folder of the drawing. ``doc._fgs_xrefs``: names of those that were not found or not readable."""
    from ezdxf import xref
    doc._fgs_xrefs, folder = [], os.path.dirname(os.path.abspath(path))
    above = (*above, os.path.normcase(os.path.abspath(path)))
    for blk in list(doc.blocks):
        b = blk.block
        if not getattr(b, "is_xref", False) and not getattr(b, "is_xref_overlay", False) or len(blk):
            continue
        if above[1:] and getattr(b, "is_xref_overlay", False):       # an overlay shows in the drawing it was attached to, not further up
            continue
        try:
            f = _find_xref(str(b.dxf.get("xref_path", "") or ""), folder)
            if f is None or os.path.normcase(f) in above or len(above) > 6:
                raise FileNotFoundError(blk.name)
            sub = _read(f, say)
            bring_xrefs(sub, f, say, above)
            if sub.dxfversion > doc.dxfversion:                      # only a newer mark: the entities are the same to us
                sub.dxfversion = doc.dxfversion
            b.dxf.flags = b.dxf.get("flags", 0) | 4
            b.dxf.xref_path = f
            xref.embed(blk, load_fn=lambda _p, q=sub: q)
            b.dxf.flags = b.dxf.flags & ~(4 | 8 | 16 | 32)
            _xref_layers(doc, blk.name)
            doc._fgs_xrefs += sub._fgs_xrefs
        except Exception:  # noqa: BLE001 - one that cannot be read is named, the rest of the drawing is there
            doc._fgs_xrefs.append(blk.name)


def _find_xref(name: str, folder: str) -> str | None:
    """The file an external reference means. The drawings may have been moved together: the last parts of the path are tried from the folder up."""
    parts = [q for q in name.replace("\\", "/").split("/") if q and q != "."]
    if not parts:
        return None
    tries = [name] if os.path.isabs(name) else [os.path.join(folder, *parts)]
    tail = [q for q in parts if q != ".." and not q.endswith(":")]
    tries += [os.path.join(up, *tail[-k:]) for up in (folder, os.path.dirname(folder)) for k in range(1, min(len(tail), 3) + 1)]
    for t in tries:
        for q in (t, os.path.splitext(t)[0] + (".dxf" if t.lower().endswith(".dwg") else ".dwg")):
            if os.path.isfile(q):
                return os.path.abspath(q)
    return None


def _xref_layers(doc, name: str):
    """What the main drawing says about a layer of a reference ("name|layer": frozen, off) counts for the layer that came in ("name$0$layer")."""
    said = {l.dxf.name.lower(): l for l in doc.layers}
    for n, l in said.items():
        if n.startswith(name.lower() + "$") and n.count("$") >= 2:
            old = said.get(name.lower() + "|" + n.split("$", 2)[2])
            if old is not None:
                l.dxf.flags = l.dxf.get("flags", 0) & ~1 | old.dxf.get("flags", 0) & 1
                c = abs(l.dxf.get("color", 7))
                l.dxf.color = -c if old.is_off() else c


def _read(path: str, say=None):
    from .dwg import as_dxf
    path = as_dxf(path, say)
    try:
        with open(path, "rb") as fh:
            escaped = b"\\U+" in fh.read()
        if escaped:  # files older than AutoCAD 2007 store Arabic names and texts as \U+062D...
            import io

            from ezdxf.filemanagement import dxf_file_info
            with open(path, encoding=dxf_file_info(path).encoding, errors="surrogateescape") as fh:
                return ezdxf.read(io.StringIO(ezdxf.decode_dxf_unicode(fh.read())))
        return ezdxf.readfile(path)
    except ezdxf.DXFStructureError:
        from ezdxf import recover
        doc, _ = recover.readfile(path)
        return doc


def layer_states(doc) -> tuple[set, set]:
    """(frozen, switched off) layer names in lower case. Locked layers are visible in AutoCAD: used as normal."""
    frozen, off = set(), set()
    for l in doc.layers:
        try:
            if l.is_frozen():
                frozen.add(l.dxf.name.lower())
            elif l.is_off():
                off.add(l.dxf.name.lower())
        except Exception:  # noqa: BLE001
            continue
    return frozen, off


def _block_parts(ins, depth, log, frozen) -> list:
    """Entities of a block reference at their place. Blocks inside the block are taken apart first, in the axes of the
    block, and moved afterwards: ezdxf turns a nested INSERT into a new INSERT, which is wrong when it is rotated under
    different X / Y scales and when it is an array under any scale."""
    from ezdxf.entities import Ellipse
    from ezdxf.math import NonUniformScalingError
    blk = ins.block()
    if blk is None or not any(e.dxftype() == "INSERT" for e in blk):
        return list(ins.virtual_entities())
    m, out = ins.matrix44(), []

    def place(e, deep=0):
        try:
            e.transform(m)
            out.append(e)
        except NonUniformScalingError:
            if e.dxftype() in ("ARC", "CIRCLE") and abs(e.dxf.radius) > 1e-12:
                out.append(Ellipse.from_arc(e).transform(m))
            elif hasattr(e, "virtual_entities") and deep < 4:
                for v in e.virtual_entities():
                    place(v, deep + 1)
            elif log is not None:
                log[e.dxftype()] += 1
        except Exception:  # noqa: BLE001 - one entity that cannot be moved: reported, the rest of the block is kept
            if log is not None:
                log[e.dxftype()] += 1
    for e in blk:
        t = e.dxftype()
        if t == "ATTDEF":
            continue
        for v in (list(flatten(e, depth + 1, log, frozen)) if t == "INSERT" else [e]):
            try:
                place(v.copy())
            except Exception:  # noqa: BLE001 - not copyable (proxies)
                if log is not None:
                    log[v.dxftype()] += 1
    return out


_KEPT = None              # id of a block reference -> its entities, while kept_blocks() is on


@contextlib.contextmanager
def kept_blocks():
    """Block references are taken apart once while something reads the drawing several times. The entities are shared: read only."""
    global _KEPT
    old, _KEPT = _KEPT, {} if _KEPT is None else _KEPT
    try:
        with no_gc():
            yield
    finally:
        _KEPT = old


def flatten(entity, depth: int = 0, log=None, frozen=frozenset()):
    """Yield primitive entities, exploding INSERTs recursively (nested blocks, block arrays, attribute texts).

    AutoCAD rules kept: geometry on layer 0 of a block takes the layer of the INSERT; everything of an INSERT on a
    frozen layer is invisible (it is given that layer, so it shows / hides with it). ``log`` (a Counter) collects
    what could not be read: nothing is dropped silently."""
    t = entity.dxftype()
    if t == "INSERT":
        if _KEPT is not None and not depth and log is None and not frozen:
            got = _KEPT.get(id(entity))
            if got is None:                       # kept with the entity itself, so that its id stays its own
                got = _KEPT[id(entity)] = entity, list(_flatten_insert(entity, depth, log, frozen))
            yield from got[1]
            return
        yield from _flatten_insert(entity, depth, log, frozen)
        return
    if t in ("MLINE", "ACAD_PROXY_ENTITY") or t == "POLYLINE" and (entity.is_poly_face_mesh or
                                                                   entity.is_polygon_mesh):
        try:
            for v in entity.virtual_entities():
                if v.dxf.get("layer", "0") == "0":
                    v.dxf.layer = entity.dxf.get("layer", "0")
                yield from flatten(v, depth + 1, log, frozen)
        except Exception:  # noqa: BLE001
            if log is not None:
                log[t] += 1
    else:
        yield entity


def _flatten_insert(entity, depth, log, frozen):
    """The entities of a block reference, see flatten."""
    if depth >= 16:
        if log is not None:
            log["block nested too deep / circular"] += 1
        return
    lay = entity.dxf.get("layer", "0")
    try:
        parts = list(entity.multi_insert()) if entity.mcount > 1 else [entity]
        for ins in parts:
            for v in _block_parts(ins, depth, log, frozen) + list(ins.attribs):
                if lay.lower() in frozen or v.dxf.get("layer", "0") == "0":
                    v.dxf.layer = lay
                yield from flatten(v, depth + 1, log, frozen)
    except Exception:  # noqa: BLE001 - broken block reference: reported, the rest of the drawing is kept
        if log is not None:
            log[f"broken block '{entity.dxf.get('name', '?')}'"] += 1


def geometry_entities(doc, skip_layers=None):
    skip = {s.lower() for s in (skip_layers or [])} | DEFAULT_SKIP_LAYERS
    for e in doc.modelspace():
        if e.dxf.get("layer", "0").lower() in skip:
            continue
        for v in flatten(e):
            if v.dxftype() in ANNOTATION_TYPES:
                continue
            yield v


@dataclass
class DrawingInfo:
    insunits: str
    extmin: tuple
    extmax: tuple
    n_entities: int
    layers: dict  # layer -> count
    suggested_units: str
    units_reason: str


def core_extents(boxes):
    """Extents (x0, y0, x1, y1) of the main drawing and the number of stray items left out.

    A few items very far away (a forgotten point at 1e9, a title at 0,0 of a UTM drawing) must not decide units, zoom
    or origin: the boxes are grouped where an axis has an empty gap larger than 10 x the bigger neighbour group, and
    the group with the most items wins (the larger one on a tie)."""
    import numpy as np
    B = np.asarray(boxes, float).reshape(-1, 4)
    ok = np.isfinite(B).all(1)
    B = B[ok]
    n0 = len(B)
    if not n0:
        return (0.0, 0.0, 1.0, 1.0), 0
    for _ in range(4):
        n = len(B)
        for ax in (0, 1):
            o = np.argsort(B[:, ax], kind="stable")
            lo, hi = B[o, ax], np.maximum.accumulate(B[o, ax + 2])
            gaps = lo[1:] - hi[:-1]
            cuts = np.nonzero(gaps > 0)[0]
            if not len(cuts):
                continue
            span = float(np.hypot(B[:, 2] - B[:, 0], B[:, 3] - B[:, 1]).max())
            groups, start = [], 0
            for c in cuts.tolist() + [len(o) - 1]:
                groups.append([start, c + 1, float(lo[start]), float(hi[c])])
                start = c + 1
            merged = [groups[0]]
            for g in groups[1:]:
                p = merged[-1]
                if g[2] - p[3] > 10 * max(p[3] - p[2], g[3] - g[2], span, 1e-12):
                    merged.append(g)
                else:
                    p[1], p[3] = g[1], g[3]
            if len(merged) > 1:
                g = max(merged, key=lambda g: (g[1] - g[0], g[3] - g[2]))
                B = B[o[g[0]:g[1]]]
        if len(B) == n:
            break
    return (float(B[:, 0].min()), float(B[:, 1].min()), float(B[:, 2].max()), float(B[:, 3].max())), n0 - len(B)


def make_info(doc, boxes, text_heights=()) -> DrawingInfo:
    from collections import Counter
    e, _ = core_extents(boxes)
    declared = INSUNITS_CODE.get(doc.header.get("$INSUNITS", 0), "")
    sug, why = infer_units(e[2] - e[0], e[3] - e[1], declared, text_heights)
    layers = Counter(x.dxf.get("layer", "0") for x in doc.modelspace())
    return DrawingInfo(declared or "unitless", e[:2], e[2:], len(boxes), dict(layers), sug, why)


def inspect(doc) -> DrawingInfo:
    boxes, hs = [], []
    for e in doc.modelspace():
        for v in flatten(e):
            if v.dxftype() in ("TEXT", "MTEXT"):
                hs.append(float(v.dxf.get("char_height" if v.dxftype() == "MTEXT" else "height", 0) or 0))
    for v in geometry_entities(doc):
        b = bbox.extents([v])
        if b.has_data:
            boxes.append((b.extmin.x, b.extmin.y, b.extmax.x, b.extmax.y))
    return make_info(doc, boxes, hs)


def infer_units(width: float, height: float, declared: str = "", text_heights=()) -> tuple[str, str]:
    """Pick the unit that makes the drawing a plausible plant size (2 m .. 3 km); when several do, units
    that would make the texts taller than 3 m are left out."""
    size = max(width, height)
    plausible = [u for u, f in UNITS.items() if 2.0 <= size * f <= 3000.0]
    if declared and declared in plausible:
        return declared, f"Declared units ({declared}) give a plausible size ({size * UNITS[declared]:.1f} m)."
    order = [u for u in ("mm", "m", "ft", "in", "cm") if u in plausible]
    note = ""
    hs = sorted(h for h in text_heights if h > 0)
    if len(order) > 1 and hs:
        h = hs[len(hs) // 2]
        fit = [u for u in order if h * UNITS[u] <= 3.0]  # small texts prove nothing (style height left at 2.5)
        if fit and len(fit) < len(order):
            order, note = fit, f" Text height {h:.4g} units agrees."
    if order:
        u = order[0]
        if declared:
            note += f" Declared $INSUNITS ({declared}) would give {size * UNITS[declared]:.4g} m - ignored."
        elif len(order) > 1:
            note += " The file does not say its units: also possible " + ", ".join(
                f"{k} ({size * UNITS[k]:.1f} m)" for k in order[1:]) + " - check one known dimension."
        return u, f"Extents {size:.4g} units -> {size * UNITS[u]:.1f} m in {u}.{note}"
    return declared or "m", "Could not infer units from the extents; please check."


def entity_in_window(e, window) -> bool:
    if not window:
        return True
    x0, y0, x1, y1 = window
    idx, h = getattr(e.doc, "_fgs_index", None), e.dxf.get("handle", "")
    if idx is not None and h:                    # measured when the drawing was opened: a line of it outside settles the question
        r = idx.reach().get(h)
        tol = 1e-6 * (1 + max(abs(v) for v in window))
        if r is not None and (r[0] < min(x0, x1) - tol or r[2] > max(x0, x1) + tol or r[1] < min(y0, y1) - tol or r[3] > max(y0, y1) + tol):
            return False
        b = idx.extents.get(h)
        if b is None:
            b = idx.extents[h] = bbox.extents([e])
    else:
        b = bbox.extents([e])
    if not b.has_data:
        return False
    return b.extmin.x >= min(x0, x1) and b.extmax.x <= max(x0, x1) and b.extmin.y >= min(y0, y1) and \
        b.extmax.y <= max(y0, y1)


# ----------------------------------------------------------------------------- polylines for previews / analysis
def segments(entities, transform: CadTransform | None = None, cap: float | None = None, z: bool = False) -> list:
    """Return [(layer, [(x, y), ...]), ...] polylines (local coords if a transform is given).
    ``cap``: largest chord error of curves in drawing units. ``z``: (x, y, z) points, drawing coordinates only."""
    tf = (lambda x, y, *h: transform.to_local(x, y)) if transform else (lambda x, y, *h: (x, y, *h) if z else (x, y))
    out = []
    for e in entities:
        t = e.dxftype()
        lay = e.dxf.get("layer", "0")
        try:
            if t == "LINE":
                s, f = e.dxf.start, e.dxf.end
                out.append((lay, [tf(s.x, s.y, s.z), tf(f.x, f.y, f.z)]))
            elif t in ("LWPOLYLINE", "POLYLINE", "SPLINE", "ELLIPSE", "ARC", "CIRCLE"):
                pts = _flat(e, cap=cap, z=z)
                if len(pts) > 1:
                    out.append((lay, [tf(*q) for q in pts]))
            elif t in ("SOLID", "TRACE", "3DFACE"):
                v = [e.dxf.get(k) for k in ("vtx0", "vtx1", "vtx3", "vtx2")]
                v = [p if t == "3DFACE" else e.ocs().to_wcs(p) for p in v if p is not None]
                out.append((lay, [tf(p.x, p.y, p.z) for p in v + v[:1]]))
        except Exception:  # noqa: BLE001
            continue
    return out


def _flat(e, rel: float = 0.01, cap: float | None = None, z: bool = False) -> list:
    """WCS points of a curve entity (handles OCS / mirrored extrusion, bulges, splines, ellipses). The chord error
    is ``rel`` x the size of the entity, never more than ``cap`` (so big arcs stay round)."""
    v = e.lwpoints.values if e.dxftype() == "LWPOLYLINE" else None         # rows of x, y, start width, end width, bulge
    if v is not None and len(v) and not v[:, 4].any() and _standard_extrusion(e):      # straight sides: its own points
        h, pts = float(e.dxf.get("elevation", 0) or 0), [tuple(q) for q in v[:, :2].tolist()]
        if e.closed and len(pts) > 1:
            pts.append(pts[0])
        one = pts[:2]
        pts = [p for i, p in enumerate(pts) if not i or abs(p[0] - pts[i - 1][0]) + abs(p[1] - pts[i - 1][1]) > 1e-12]
        pts = pts if len(pts) > 1 else one                       # all its points in one place: counted as zero length
        return [(x, y, h) for x, y in pts] if z else pts
    tol = rel * _size(e)
    if cap:
        tol = min(tol, cap)
    p = dxfpath.make_path(e)
    return [(v.x, v.y, v.z) if z else (v.x, v.y) for v in p.flattening(max(tol, 1e-9))]


def _plan_circle(e):
    """(x, y, r) of a CIRCLE that is a circle in plan too (mirrored blocks included), else None."""
    ex = e.dxf.get("extrusion", None)
    if ex is not None and (abs(ex[0]) > 1e-9 or abs(ex[1]) > 1e-9):
        return None
    c = e.ocs().to_wcs(e.dxf.center)
    return float(c.x), float(c.y), float(e.dxf.radius)


def _text_place(v):
    """Insertion point (WCS) and rotation (deg) of a text, mirrored blocks included."""
    if v.dxftype() == "MTEXT":
        return v.dxf.insert, float(v.get_rotation())
    a = math.radians(float(v.dxf.get("rotation", 0) or 0))
    d = v.ocs().to_wcs((math.cos(a), math.sin(a), 0))
    return v.ocs().to_wcs(v.dxf.insert), math.degrees(math.atan2(d[1], d[0]))


def _hatch_outlines(h):
    """Boundary paths of a HATCH as plan polylines."""
    for p in dxfpath.from_hatch(h):
        pts = [(v.x, v.y) for v in p.flattening(max(0.002 * _size(h), 1e-9))]
        if len(pts) > 2:
            yield pts + [pts[0]] if pts[0] != pts[-1] else pts


def _elevation(v):
    """(lowest, highest) Z of an entity in drawing units, nan when it has none."""
    try:
        t = v.dxftype()
        if t == "LINE":
            z = (v.dxf.start.z, v.dxf.end.z)
        elif t in ("CIRCLE", "ARC"):
            z = (v.ocs().to_wcs(v.dxf.center).z,)
        elif t == "ELLIPSE":
            z = (v.dxf.center.z,)
        elif t == "LWPOLYLINE":
            z = (v.ocs().to_wcs((0, 0, v.dxf.get("elevation", 0))).z,)
        elif t == "POLYLINE":
            z = [p.dxf.location.z for p in v.vertices] or (0.0,)
        elif t == "SPLINE":
            z = [p[2] for p in (v.control_points if len(v.control_points) else v.fit_points)] or (0.0,)
        else:
            z = [v.dxf.get(k)[2] for k in ("vtx0", "vtx1", "vtx2") if v.dxf.get(k) is not None] or (0.0,)
        return float(min(z)), float(max(z))
    except Exception:  # noqa: BLE001 - only information
        return math.nan, math.nan


def _same_z(a, b) -> bool:
    """Two lines at the same height all along (None = at Z = 0)."""
    a, b = (0.0 if v is None else v for v in (a, b))
    return bool((abs(a - b) <= 1e-6 * (1 + abs(a))).all()) if hasattr(a - b, "all") else a == b


def _far_end(z):
    """The end of an elevation range that is further from zero (a line that climbs away counts as stray)."""
    if isinstance(z, float):
        return z
    return z[0] if abs(z[0]) > abs(z[1]) else z[1]


def _standard_extrusion(e) -> bool:
    ex = e.dxf.get("extrusion", None)
    return ex is None or (abs(ex[0]) < 1e-9 and abs(ex[1]) < 1e-9 and ex[2] > 0)


def _size(e) -> float:
    try:
        if e.dxftype() in ("CIRCLE", "ARC") and _standard_extrusion(e):          # known without drawing the curve
            r = abs(float(e.dxf.radius))
            if e.dxftype() == "CIRCLE":
                return 2 * r or 1.0
            a, b = float(e.dxf.start_angle) % 360, float(e.dxf.end_angle) % 360
            b += 360 if b <= a else 0
            P = [a, b] + [q for q in range(0, 721, 90) if a < q < b]
            X, Y = [math.cos(math.radians(q)) for q in P], [math.sin(math.radians(q)) for q in P]
            return r * max(max(X) - min(X), max(Y) - min(Y)) or 1.0
        b = bbox.extents([e])
        return max(b.size.x, b.size.y) if b.has_data else 1.0
    except Exception:  # noqa: BLE001
        return 1.0


# ----------------------------------------------------------------------------- safe writer
def _safe_layer(name: str) -> str:
    return "".join(c if (c.isalnum() or c in "_-") else "_" for c in name) or "0"


class SafeDxf:
    """Builds a fresh R2010 document from primitives only, in metres."""

    def __init__(self, units_code: int = 6):
        self.doc = ezdxf.new("R2010", setup=True)
        self.doc.header["$INSUNITS"] = units_code
        self.doc.header["$MEASUREMENT"] = 1
        self.msp = self.doc.modelspace()

    def layer(self, name: str, color: int = 7) -> str:
        n = _safe_layer(name)
        if n not in self.doc.layers:
            self.doc.layers.add(n, color=color)
        return n

    def add_primitive(self, e, tf: CadTransform, layer: str) -> bool:
        a = {"layer": layer}
        t = e.dxftype()
        P = tf.to_local
        if t in ("CIRCLE", "ARC", "LWPOLYLINE", "SOLID", "TRACE") and not _standard_extrusion(e):
            # entity defined in a mirrored / rotated OCS (common inside mirrored blocks): go through WCS points
            return self._poly(e, tf, a)
        try:
            if t == "LINE":
                s, f = e.dxf.start, e.dxf.end
                self.msp.add_line(P(s.x, s.y), P(f.x, f.y), dxfattribs=a)
            elif t == "CIRCLE":
                c = e.dxf.center
                self.msp.add_circle(P(c.x, c.y), e.dxf.radius * tf.scale, dxfattribs=a)
            elif t == "ARC":
                c = e.dxf.center
                self.msp.add_arc(P(c.x, c.y), e.dxf.radius * tf.scale, tf.angle_to_local(e.dxf.start_angle),
                                 tf.angle_to_local(e.dxf.end_angle), dxfattribs=a)
            elif t == "LWPOLYLINE":
                pts = [(*P(p[0], p[1]), 0, 0, p[4]) for p in e.lwpoints]
                if len(pts) > 1:
                    self.msp.add_lwpolyline(pts, format="xyseb", close=e.closed, dxfattribs=a)
            elif t in ("POLYLINE", "SPLINE", "ELLIPSE"):
                return self._poly(e, tf, a)
            elif t in ("SOLID", "TRACE"):
                v = [e.dxf.get(k) for k in ("vtx0", "vtx1", "vtx2", "vtx3")]
                self.msp.add_solid([P(p.x, p.y) for p in v if p is not None], dxfattribs=a)
            elif t == "POINT":
                p = e.dxf.location
                self.msp.add_point(P(p.x, p.y), dxfattribs=a)
            else:
                return False
            return True
        except Exception:  # noqa: BLE001
            return False

    def _poly(self, e, tf, a) -> bool:
        try:
            if e.dxftype() in ("SOLID", "TRACE"):
                ocs = e.ocs()
                v = [e.dxf.get(k) for k in ("vtx0", "vtx1", "vtx3", "vtx2")]
                pts = [tf.to_local(*ocs.to_wcs(p)[:2]) for p in v if p is not None]
                closed = True
            else:
                pts = [tf.to_local(x, y) for x, y in _flat(e, 0.002)]
                closed = e.dxftype() == "CIRCLE" or bool(getattr(e, "is_closed", False)) or \
                    bool(getattr(e, "closed", False))
        except Exception:  # noqa: BLE001
            return False
        if len(pts) < 2:
            return False
        self.msp.add_lwpolyline(pts, close=closed, dxfattribs=a)
        return True

    def save(self, path: str) -> tuple[int, int]:
        """Save, re-read and audit. Raises if the file is not clean. ``checked`` keeps what was read back."""
        with no_gc():
            self.doc.saveas(path)
            chk = self.checked = ezdxf.readfile(path)
        au = chk.audit()
        if au.errors or au.fixes:
            raise RuntimeError(f"DXF audit not clean: {len(au.errors)} errors, {len(au.fixes)} fixes")
        return len(au.errors), len(au.fixes)


def clean_to_local(doc, settings: CadSettings, out_path: str, overlays: dict | None = None, unit=(1.0, 6), check=None) -> dict:
    """Write the plot window, transformed to local metres, as an AutoCAD-safe DXF. Returns statistics.
    ``unit``: (factor, $INSUNITS) of the file; ``check``: gets the document as it was read back, returns more statistics."""
    tf = settings.transform()
    w = SafeDxf()
    kept = skipped = 0
    drop = {s.lower() for s in settings.skip_layers} | DEFAULT_SKIP_LAYERS
    for e in doc.modelspace():
        lay = e.dxf.get("layer", "0")
        if lay.lower() in drop:
            continue
        if e.dxftype() in ANNOTATION_TYPES or not entity_in_window(e, settings.window):
            continue
        for v in flatten(e):
            if v.dxftype() in ANNOTATION_TYPES:
                continue
            if w.add_primitive(v, tf, w.layer("SRC_" + lay)):
                kept += 1
            else:
                skipped += 1
    if overlays:
        add_overlays(w, overlays)
    more = {}
    if unit[0] != 1.0:
        from ezdxf import transform
        from ezdxf.math import Matrix44
        log = transform.inplace(w.msp, Matrix44.scale(unit[0], unit[0], unit[0]))
        more["not_scaled"] = len(list(log.messages())) if hasattr(log, "messages") else 0
        w.doc.header["$INSUNITS"] = unit[1]
    errs, fixes = w.save(out_path)
    return {"kept": kept, "skipped": skipped, "audit_errors": errs, "audit_fixes": fixes, **more, **(check(w.checked) if check else {})}


def add_overlays(w: SafeDxf, ov: dict):
    """Optional study layers drawn in local metres: zones, null-zones, leak sources."""
    for z in ov.get("zones", []):
        lay = w.layer("D3D_ZONE_" + z["name"], 3)
        w.msp.add_lwpolyline([(z["x0"], z["y0"]), (z["x1"], z["y0"]), (z["x1"], z["y1"]), (z["x0"], z["y1"])],
                             close=True, dxfattribs={"layer": lay})
    for n in ov.get("null_zones", []):
        lay = w.layer("D3D_NULL_ZONES", 8)
        w.msp.add_lwpolyline([(n["x0"], n["y0"]), (n["x1"], n["y0"]), (n["x1"], n["y1"]), (n["x0"], n["y1"])],
                             close=True, dxfattribs={"layer": lay})
    for s in ov.get("leaks", []):
        lay = w.layer("D3D_LEAK_SOURCES", 1)
        w.msp.add_circle((s["x"], s["y"]), 0.3, dxfattribs={"layer": lay})
        w.msp.add_text(s["tag"], height=0.3, dxfattribs={"layer": lay}).set_placement((s["x"] + 0.35, s["y"] + 0.2))


def project_overlays(project) -> dict:
    return {
        "zones": [{"name": z.name, "x0": z.x0, "y0": z.y0, "x1": z.x1, "y1": z.y1} for z in project.zones],
        "null_zones": [{"x0": n.x0, "y0": n.y0, "x1": n.x1, "y1": n.y1} for n in project.null_zones],
        "leaks": [{"tag": s.tag, "x": s.x, "y": s.y} for s in project.leak_sources if s.confirmed],
    }


# ----------------------------------------------------------------------------- background cache for plan views
# ----------------------------------------------------------------------------- fast drawing index (performance)
class DrawingIndex:
    """The drawing flattened ONCE into numpy polylines (drawing units) with their layer and bounding box.

    Every preview / plan view / window change works on these arrays (vectorised filter + transform) instead of
    re-reading and re-flattening the DXF entities, which made large drawings unusably slow.
    """

    def __init__(self, path: str, progress=None):
        import numpy as np
        from collections import Counter
        prog = progress or (lambda pct, msg="": None)
        self.path = path
        self.extents, self._reach = {}, None      # handle -> size of the whole entity, when it was asked for
        with no_gc():
            self._build(prog, np, Counter)
        self.doc._fgs_index = self

    def reach(self) -> dict:
        """Handle of every entity with lines -> the box round these lines (a little less than the entity may cover)."""
        if self._reach is None:
            out = {}
            for h, (x0, y0, x1, y1) in zip(self.handles, self.bbox.tolist()):
                q = out.get(h)
                out[h] = (x0, y0, x1, y1) if q is None else (min(q[0], x0), min(q[1], y0), max(q[2], x1), max(q[3], y1))
            self._reach = out
        return self._reach

    def _build(self, prog, np, Counter):
        path = self.path
        prog(2, "reading the file")
        self.doc = read(path, lambda who: prog(5, f"reading the DWG with {who}"))
        self.frozen, self.off = layer_states(self.doc)
        self.log = Counter()       # what could not be read
        msp = list(self.doc.modelspace())
        prog(30, "reading the blocks")
        flat, texts, n = [], [], max(len(msp), 1)
        root = []                  # per flat entity: (handle, block name) of the model space entity it comes from
        for k, e in enumerate(msp):
            if k % 500 == 0:
                prog(30 + int(35 * k / n), "reading the entities")
            if e.dxf.get("layer", "0").lower() in DEFAULT_SKIP_LAYERS or e.dxf.get("invisible", 0):
                continue
            for v in flatten(e, log=self.log, frozen=self.frozen):
                t = v.dxftype()
                if v.dxf.get("invisible", 0) or v.dxf.get("layer", "0").lower() in DEFAULT_SKIP_LAYERS:
                    continue
                if t in ("TEXT", "MTEXT", "ATTRIB"):
                    try:
                        txt = LB.of(v)
                        if txt and str(txt).strip():
                            ins, rot = _text_place(v)
                            h = float(v.dxf.get("char_height" if t == "MTEXT" else "height", 0) or 0)
                            texts.append((" ".join(str(txt).split()), float(ins.x), float(ins.y), h, rot,
                                          v.dxf.get("layer", "0")))
                    except Exception:  # noqa: BLE001
                        self.log["unreadable text"] += 1
                    continue
                if t in UNSUPPORTED:
                    self.log[t] += 1
                elif t == "HATCH" or t not in ANNOTATION_TYPES:
                    flat.append(v)
                    root.append((str(e.dxf.get("handle", "") or f"#{k}"),
                                 str(e.dxf.get("name", "")) if e.dxftype() == "INSERT" else ""))
        # size of the drawing first (from the defining points, no curves needed) -> chord error of the curves
        rough = []
        for v in flat:
            try:
                if v.dxftype() == "LINE":
                    a, b = v.dxf.start, v.dxf.end
                    rough.append((min(a.x, b.x), min(a.y, b.y), max(a.x, b.x), max(a.y, b.y)))
                elif v.dxftype() == "LWPOLYLINE" and len(v):
                    q = v.lwpoints.values[:, :2]
                    rough.append((*q.min(0), *q.max(0)))
                elif v.dxftype() in ("CIRCLE", "ARC"):
                    c, r = v.dxf.center, v.dxf.radius
                    rough.append((c.x - r, c.y - r, c.x + r, c.y + r))
            except Exception:  # noqa: BLE001
                continue
        x = core_extents(rough)[0]
        cap = CURVE_TOL * max(x[2] - x[0], x[3] - x[1]) if rough else None
        polys, layers, closed, circles = [], [], [], []
        self.types, self.handles, self.blocks, elev = [], [], [], []   # of every polyline
        self.zs = []               # height of every point of a polyline, None = all at Z = 0
        self.over = {}             # polyline -> heights of the lines lying exactly over it (tiers)
        self.vertical = []         # (layer, [[x, y, z], ...]): risers, a point in the plan
        seen, n = {}, max(len(flat), 1)
        self.duplicates = self.zero_length = self.hatches = self.stacked = 0
        for k, v in enumerate(flat):
            if k % 2000 == 0:
                prog(65 + int(30 * k / n), "building the geometry")
            t = v.dxftype()
            if t == "HATCH":
                try:
                    for pts in _hatch_outlines(v):
                        polys.append(np.asarray(pts, float))
                        layers.append(v.dxf.get("layer", "0") + HATCH_SUFFIX)
                        closed.append(True)
                        circles.append(None)
                        self.types.append(t)
                        self.handles.append(root[k][0])
                        self.blocks.append(root[k][1])
                        elev.append(np.nan)
                        self.zs.append(None)
                        self.hatches += 1
                except Exception:  # noqa: BLE001
                    self.log["HATCH"] += 1
                continue
            segs = segments([v], cap=cap, z=True)
            if not segs and t in ("LWPOLYLINE", "POLYLINE") and len(v) < 2:
                self.zero_length += 1          # a polyline of one point: nothing is lost
            elif not segs and t != "POINT":
                self.log[t] += 1
            for lay, pts in segs:
                if len(pts) < 2:
                    continue
                if t == "LINE":                        # two points: no need for arrays to look at them
                    (x0, y0, z0), (x1, y1, z1) = pts
                    big = max(abs(x0), abs(y0), abs(x1), abs(y1))
                    if big < 1e300 and abs(z0) <= 1e-9 and abs(z1) <= 1e-9 and max(abs(x1 - x0), abs(y1 - y0)) > 1e-12 * (1 + big):
                        fwd = (x0, y0) <= (x1, y1)
                        key = (lay, struct.pack("4d", x0, y0, x1, y1) if fwd else struct.pack("4d", x1, y1, x0, y0))
                        if key not in seen:
                            seen[key] = len(polys), fwd
                            self.zs.append(None)
                            polys.append(np.array(((x0, y0), (x1, y1)), float))
                            layers.append(lay)
                            self.types.append(t)
                            self.handles.append(root[k][0])
                            self.blocks.append(root[k][1])
                            elev.append((min(z0, z1), max(z0, z1)))
                            closed.append(False)
                            circles.append(None)
                            continue
                q3 = np.asarray(pts, float)
                q, h = q3[:, :2].copy(), q3[:, 2]
                if not np.isfinite(q).all():
                    self.log["bad coordinates"] += 1
                    continue
                h = h.copy() if np.isfinite(h).all() and np.abs(h).max() > 1e-9 else None
                if float(np.ptp(q, 0).max()) <= 1e-12 * (1 + float(np.abs(q).max())):
                    if h is not None and float(np.ptp(h)) > 1e-9 * (1 + float(np.abs(h).max())):
                        self.vertical.append((lay, q3))
                    else:
                        self.zero_length += 1
                    continue
                fwd = (q[0, 0], q[0, 1]) <= (q[-1, 0], q[-1, 1])
                key = (lay, q.tobytes() if fwd else q[::-1].tobytes())
                if key in seen:   # drawn twice, also when the second one runs the other way
                    i, f0 = seen[key]
                    if h is not None and fwd != f0:
                        h = h[::-1]
                    if any(_same_z(h, o) for o in (self.zs[i], *self.over.get(i, ()))):
                        self.duplicates += 1
                    else:
                        self.stacked += 1      # tiers of a rack: the plan needs the line once
                        self.over.setdefault(i, []).append(h)
                    continue
                seen[key] = len(polys), fwd
                self.zs.append(h)
                polys.append(q)
                layers.append(lay)
                self.types.append(t)
                self.handles.append(root[k][0])
                self.blocks.append(root[k][1])
                elev.append(_elevation(v))
                closed.append(t in ("CIRCLE", "SOLID", "TRACE", "3DFACE") or bool(getattr(v, "closed", False))
                              or bool(getattr(v, "is_closed", False)) or
                              (len(q) > 3 and abs(q[0, 0] - q[-1, 0]) + abs(q[0, 1] - q[-1, 1]) < 1e-9 * (1 + abs(q).max())))
                circles.append(_plan_circle(v) if t == "CIRCLE" else None)
        self.polys = polys
        self.layers = np.array(layers, dtype=object)
        self.closed = np.array(closed, bool)
        self.circles = circles
        self.arcs = []  # (cx, cy, r, layer): centres of arcs, for the centre snap
        for v in flat:
            if v.dxftype() == "ARC":
                c = _plan_circle(v)
                if c is not None:
                    self.arcs.append((c[0], c[1], c[2], v.dxf.get("layer", "0")))
        self._stray_z(np.array([_far_end(z) for z in elev], float) if elev else np.zeros(0))
        self.texts = texts  # (text, x, y, height, rotation, layer) in drawing units
        if polys:
            self.bbox = np.array([[q[:, 0].min(), q[:, 1].min(), q[:, 0].max(), q[:, 1].max()] for q in polys])
        else:
            self.bbox = np.zeros((0, 4))
        real = np.array([not str(l).endswith(HATCH_SUFFIX) for l in layers], bool)
        bb = self.bbox[real] if len(polys) else self.bbox
        self.info = make_info(self.doc, bb, [t[3] for t in texts])
        self.stray = core_extents(bb)[1]
        self._cache = {}
        prog(100, "done")

    @property
    def has_z(self) -> bool:
        return bool(self.vertical or self.over) or any(z is not None for z in self.zs)

    def heights(self, i) -> list:
        """The heights (one array per tier, drawing units) of the points of polyline i; [] for a hatch."""
        import numpy as np
        if self.types[i] == "HATCH":
            return []
        return [np.zeros(len(self.polys[i])) if z is None else z for z in (self.zs[i], *self.over.get(i, ()))]

    def _stray_z(self, z):
        """Items away from the common elevation of the drawing: they are flattened to the plan (DXF units)."""
        import numpy as np
        ok = np.isfinite(z)
        self.z_common = 0.0
        if ok.any():      # the elevation most items have (the one nearest to 0 on a tie), never a value between two of them
            v, n = np.unique(np.round(z[ok], 6), return_counts=True)
            self.z_common = float(min(v[n == n.max()], key=abs)) + 0.0        # no "-0"
        tol = 1e-6 * (1 + abs(self.z_common))
        self.z_stray = np.nonzero(ok & (np.abs(z - self.z_common) > tol))[0]
        self.z_range = (float(z[ok].min()), float(z[ok].max())) if ok.any() else (0.0, 0.0)

    def locked_layers(self) -> list:
        """Names (as the lines carry them) of the layers that are locked in the file and hold something."""
        used = {str(l).lower(): str(l) for l in self.layers}
        return sorted(used[l.dxf.name.lower()] for l in self.doc.layers if l.is_locked() and l.dxf.name.lower() in used)

    def warnings(self) -> list:
        """What the user should know about this file: [{code, level, text, names}]."""
        out = []

        def add(code, level, text, names=()):
            out.append({"code": code, "level": level, "text": text, "names": sorted(set(names))[:30]})
        inf = self.info
        if not len(self.polys):
            paper = sum(len(l) for l in self.doc.layouts if l.name != "Model")
            add("empty", "error", "No geometry in model space." + (
                f" There are {paper} items in paper space: in AutoCAD use EXPORTLAYOUT and open that file." if paper
                else ""))
        if inf.insunits == "unitless" or "ignored" in inf.units_reason:
            add("units", "warn", inf.units_reason)
        used = {str(l).lower(): str(l) for l in self.layers}
        hid = [used[l] for l in self.frozen | self.off if l in used]
        if hid:
            add("hidden_layers", "info", f"{len(hid)} layer(s) are frozen / off in the file and start hidden here.", hid)
        xr = getattr(self.doc, "_fgs_xrefs", [])
        if xr:
            add("xref", "warn", f"{len(xr)} external reference(s) were not found beside this drawing. Put their files in its folder and open it from there "
                "with Browse, or in AutoCAD: XREF -> Bind, then save the drawing again.", xr)
        if self.stray:
            add("stray", "info", f"{self.stray} item(s) lie very far from the drawing; they are ignored for units, "
                "zoom and origin.")
        if self.duplicates or self.zero_length:
            add("cleaned", "info", f"Cleaned on reading: {self.duplicates} duplicate and {self.zero_length} zero-length "
                "item(s).")
        if self.stacked:
            add("stacked", "info", f"{self.stacked} item(s) lie exactly over another one at a different height (tiers of a rack ...). "
                "The plan holds that line once.")
        if len(self.z_stray):
            add("stray_z", "info", f"{len(self.z_stray)} item(s) are not on the common elevation Z = {self.z_common:g} "
                f"(Z from {self.z_range[0]:g} to {self.z_range[1]:g} in drawing units). The plan shows them flat, so their "
                "ends still meet; pipes made from them take their height.", [str(self.layers[i]) for i in self.z_stray[:2000]])
        lk = self.locked_layers()
        if lk:
            add("locked_layers", "info", f"{len(lk)} layer(s) are locked in AutoCAD: shown, but not picked or traced. "
                "Unlock them in the layer manager when you need them.", lk)
        if self.log:
            add("unread", "warn", "Not read: " + ", ".join(f"{k} x{v}" for k, v in self.log.most_common(12)) +
                ". Explode them in AutoCAD if they matter.")
        if self.hatches:
            add("hatch", "info", f"{self.hatches} hatch outline(s) are available on layers named '...{HATCH_SUFFIX}' "
                "(hidden; show them to trace a filled area).",
                [str(l) for l in self.layers if str(l).endswith(HATCH_SUFFIX)])
        return out

    def mask(self, skip_layers=(), window=None):
        import numpy as np
        m = np.ones(len(self.polys), bool)
        skip = {str(x).lower() for x in skip_layers or ()} | DEFAULT_SKIP_LAYERS
        if skip and len(self.layers):
            m &= np.array([str(l).lower() not in skip for l in self.layers], bool)
        if window:
            x0, y0, x1, y1 = window
            x0, x1 = min(x0, x1), max(x0, x1)
            y0, y1 = min(y0, y1), max(y0, y1)
            b = self.bbox
            m &= (b[:, 0] >= x0) & (b[:, 2] <= x1) & (b[:, 1] >= y0) & (b[:, 3] <= y1)
        return m

    def polylines(self, skip_layers=(), window=None, transform: CadTransform | None = None, limit: int | None = None):
        import numpy as np
        key = (tuple(sorted(skip_layers or ())), tuple(window or ()), None if transform is None else
               (transform.origin_x, transform.origin_y, transform.scale, transform.rot_deg), limit)
        if key in self._cache:
            return self._cache[key]
        idx = np.nonzero(self.mask(skip_layers, window))[0]
        if limit and len(idx) > limit:  # very large drawings: keep the longest items for the preview
            size = (self.bbox[idx, 2] - self.bbox[idx, 0]) + (self.bbox[idx, 3] - self.bbox[idx, 1])
            idx = idx[np.argsort(-size)[:limit]]
        out = [self.polys[i] for i in idx]
        if transform is not None:
            c, s_ = math.cos(math.radians(transform.rot_deg)), math.sin(math.radians(transform.rot_deg))
            R_ = np.array([[c, s_], [-s_, c]]) * transform.scale
            o = np.array([transform.origin_x, transform.origin_y])
            out = [(q - o) @ R_ for q in out]
        if len(self._cache) > 12:
            self._cache.clear()
        self._cache[key] = out
        return out


_INDEX: dict = {}


def layer_colors(doc) -> dict:
    """{layer: '#rrggbb'} as in the CAD file (true colour first, else the ACI index)."""
    from ezdxf import colors
    out = {}
    for la in doc.layers:
        try:
            rgb = la.rgb if la.rgb is not None else colors.aci2rgb(abs(la.color) if 1 <= abs(la.color) <= 255 else 7)
            out[la.dxf.name] = "#%02x%02x%02x" % tuple(rgb)
        except Exception:  # noqa: BLE001
            continue
    return out


def get_index(path: str, progress=None) -> DrawingIndex:
    """Cached DrawingIndex per file (re-built only when the file changes)."""
    key = (path, os.path.getmtime(path))
    if key not in _INDEX:
        if len(_INDEX) >= 2:
            _INDEX.clear()
        _INDEX[key] = DrawingIndex(path, progress)
    return _INDEX[key]


def local_segments(project) -> list:
    """Plot-window geometry in local metres (list of (N,2) arrays) for drawing under the study plan views."""
    st = CadSettings.from_dict(getattr(project, "cad", None))
    if not st.source or not os.path.exists(st.source):
        return []
    try:
        return get_index(st.source).polylines(st.skip_layers, st.window, st.transform())
    except Exception:  # noqa: BLE001 - background only
        return []
