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

import math
import os
from dataclasses import asdict, dataclass, field

import ezdxf
from ezdxf import bbox
from ezdxf import path as dxfpath

UNITS = {  # label: metres per drawing unit
    "mm": 0.001, "cm": 0.01, "m": 1.0, "in": 0.0254, "ft": 0.3048,
}
INSUNITS_CODE = {4: "mm", 5: "cm", 6: "m", 1: "in", 2: "ft"}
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
def read(path: str):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".dwg":
        raise ValueError("DWG files cannot be read directly. In AutoCAD use SAVEAS -> 'AutoCAD 2018 DXF' and load "
                         "the DXF.")
    try:
        return ezdxf.readfile(path)
    except ezdxf.DXFStructureError:
        from ezdxf import recover
        doc, _ = recover.readfile(path)
        return doc


def flatten(entity, depth: int = 0):
    """Yield primitive entities, exploding INSERTs recursively (nested blocks)."""
    if entity.dxftype() == "INSERT" and depth < 12:
        try:
            for v in entity.virtual_entities():
                yield from flatten(v, depth + 1)
        except Exception:  # noqa: BLE001 - broken block reference: skip it
            return
    else:
        yield entity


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


def inspect(doc) -> DrawingInfo:
    from collections import Counter
    ents = list(geometry_entities(doc))
    ext = bbox.extents(ents) if ents else None
    lo = (ext.extmin.x, ext.extmin.y) if ext and ext.has_data else (0.0, 0.0)
    hi = (ext.extmax.x, ext.extmax.y) if ext and ext.has_data else (1.0, 1.0)
    layers = Counter(e.dxf.get("layer", "0") for e in doc.modelspace())
    code = doc.header.get("$INSUNITS", 0)
    declared = INSUNITS_CODE.get(code, "")
    sug, why = infer_units(hi[0] - lo[0], hi[1] - lo[1], declared)
    return DrawingInfo(declared or "unitless", lo, hi, len(ents), dict(layers), sug, why)


def infer_units(width: float, height: float, declared: str = "") -> tuple[str, str]:
    """Pick the unit that makes the drawing a plausible plant size (2 m .. 3 km)."""
    size = max(width, height)
    plausible = [u for u, f in UNITS.items() if 2.0 <= size * f <= 3000.0]
    if declared and declared in plausible:
        return declared, f"Declared units ({declared}) give a plausible size ({size * UNITS[declared]:.1f} m)."
    for u in ("mm", "m", "ft", "in", "cm"):
        if u in plausible:
            note = f" Declared $INSUNITS ({declared}) would give {size * UNITS[declared]:.4g} m - ignored." if declared else ""
            return u, f"Extents {size:.4g} units -> {size * UNITS[u]:.1f} m in {u}.{note}"
    return declared or "m", "Could not infer units from the extents; please check."


def entity_in_window(e, window) -> bool:
    if not window:
        return True
    b = bbox.extents([e])
    if not b.has_data:
        return False
    x0, y0, x1, y1 = window
    return b.extmin.x >= min(x0, x1) and b.extmax.x <= max(x0, x1) and b.extmin.y >= min(y0, y1) and \
        b.extmax.y <= max(y0, y1)


# ----------------------------------------------------------------------------- polylines for previews / analysis
def segments(entities, transform: CadTransform | None = None, arc_step_deg: float = 10.0) -> list:
    """Return [(layer, [(x, y), ...]), ...] polylines (local coords if a transform is given)."""
    tf = (lambda x, y: transform.to_local(x, y)) if transform else (lambda x, y: (x, y))
    out = []
    for e in entities:
        t = e.dxftype()
        lay = e.dxf.get("layer", "0")
        try:
            if t == "LINE":
                s, f = e.dxf.start, e.dxf.end
                out.append((lay, [tf(s.x, s.y), tf(f.x, f.y)]))
            elif t in ("LWPOLYLINE", "POLYLINE", "SPLINE", "ELLIPSE", "ARC", "CIRCLE"):
                pts = _flat(e)
                if len(pts) > 1:
                    out.append((lay, [tf(x, y) for x, y in pts]))
            elif t in ("SOLID", "TRACE", "3DFACE"):
                v = [e.dxf.get(k) for k in ("vtx0", "vtx1", "vtx3", "vtx2")]
                v = [p for p in v if p is not None]
                out.append((lay, [tf(p.x, p.y) for p in v + v[:1]]))
        except Exception:  # noqa: BLE001
            continue
    return out


def _flat(e, rel: float = 0.01) -> list:
    """WCS points of a curve entity (handles OCS / mirrored extrusion, bulges, splines, ellipses)."""
    p = dxfpath.make_path(e)
    return [(v.x, v.y) for v in p.flattening(max(rel * _size(e), 1e-9))]


def _standard_extrusion(e) -> bool:
    ex = e.dxf.get("extrusion", None)
    return ex is None or (abs(ex[0]) < 1e-9 and abs(ex[1]) < 1e-9 and ex[2] > 0)


def _size(e) -> float:
    try:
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
                pts = [(*P(p[0], p[1]), 0, 0, p[4]) for p in e.get_points("xyseb")]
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
        """Save, re-read and audit. Raises if the file is not clean."""
        self.doc.saveas(path)
        chk = ezdxf.readfile(path)
        au = chk.audit()
        if au.errors or au.fixes:
            raise RuntimeError(f"DXF audit not clean: {len(au.errors)} errors, {len(au.fixes)} fixes")
        return len(au.errors), len(au.fixes)


def clean_to_local(doc, settings: CadSettings, out_path: str, overlays: dict | None = None) -> dict:
    """Write the plot window, transformed to local metres, as an AutoCAD-safe DXF. Returns statistics."""
    tf = settings.transform()
    w = SafeDxf()
    kept = skipped = 0
    for e in doc.modelspace():
        lay = e.dxf.get("layer", "0")
        if lay.lower() in {s.lower() for s in settings.skip_layers} | DEFAULT_SKIP_LAYERS:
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
    errs, fixes = w.save(out_path)
    return {"kept": kept, "skipped": skipped, "audit_errors": errs, "audit_fixes": fixes}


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

    def __init__(self, path: str):
        import numpy as np
        self.path = path
        self.doc = read(path)
        self.info = inspect(self.doc)
        polys, layers, closed, circles, texts = [], [], [], [], []
        for e in self.doc.modelspace():
            if e.dxf.get("layer", "0").lower() in DEFAULT_SKIP_LAYERS:
                continue
            for v in flatten(e):
                t = v.dxftype()
                if t in ("TEXT", "MTEXT", "ATTRIB"):
                    try:
                        txt = v.plain_text() if t == "MTEXT" else v.dxf.text
                        ins = v.dxf.insert
                        h = float(v.dxf.get("char_height" if t == "MTEXT" else "height", 0) or 0)
                        rot = float(v.dxf.get("rotation", 0) or 0)
                        if txt and str(txt).strip():
                            texts.append((" ".join(str(txt).split()), float(ins.x), float(ins.y), h, rot,
                                          v.dxf.get("layer", "0")))
                    except Exception:  # noqa: BLE001
                        pass
                    continue
                if t in ANNOTATION_TYPES:
                    continue
                for lay, pts in segments([v]):
                    if len(pts) > 1:
                        q = np.asarray(pts, float)
                        polys.append(q)
                        layers.append(lay)
                        cl = t in ("CIRCLE", "SOLID", "TRACE", "3DFACE") or bool(getattr(v, "closed", False)) \
                            or bool(getattr(v, "is_closed", False)) or \
                            (len(q) > 3 and abs(q[0, 0] - q[-1, 0]) + abs(q[0, 1] - q[-1, 1]) < 1e-9 * (1 + abs(q).max()))
                        closed.append(cl)
                        if t == "CIRCLE":
                            c = v.dxf.center
                            circles.append((float(c.x), float(c.y), float(v.dxf.radius)) if _standard_extrusion(v)
                                           else None)
                        else:
                            circles.append(None)
        self.polys = polys
        self.layers = np.array(layers, dtype=object)
        self.closed = np.array(closed, bool)
        self.circles = circles
        self.texts = texts  # (text, x, y, height, rotation, layer) in drawing units
        if polys:
            self.bbox = np.array([[q[:, 0].min(), q[:, 1].min(), q[:, 0].max(), q[:, 1].max()] for q in polys])
        else:
            self.bbox = np.zeros((0, 4))
        self._cache = {}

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


def get_index(path: str) -> DrawingIndex:
    """Cached DrawingIndex per file (re-built only when the file changes)."""
    key = (path, os.path.getmtime(path))
    if key not in _INDEX:
        if len(_INDEX) >= 2:
            _INDEX.clear()
        _INDEX[key] = DrawingIndex(path)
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
