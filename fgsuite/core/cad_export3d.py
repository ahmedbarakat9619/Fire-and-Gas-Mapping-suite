"""The detector layout as a 3D drawing, in the ORIGINAL drawing units and coordinates: the plant as it was drawn, every detector at its
height with its pan and tilt, the support it stands on, the flame fields of view and the gas coverage volumes. Same geometry as the 3D
view of the layout step (``detector3d``). Each subject has a layer of its own, so a volume can be shown or hidden in AutoCAD.
"""
from __future__ import annotations

import ezdxf
from ezdxf.enums import TextEntityAlignment as TA
from ezdxf.render import MeshBuilder

from . import detector3d as T3
from .cad import UNITS
from .cad_export import INSUNITS, _transform

# layer, colour, transparency
LAYERS = [("FG3D_PIPES", 140, 0), ("FG3D_VALVES", 30, 0), ("FG3D_EQUIPMENT", 9, 0), ("FG3D_STRUCTURE", 8, 0), ("FG3D_FLAME_DETECTOR", 1, 0), ("FG3D_GAS_POINT", 5, 0),
          ("FG3D_GAS_OPEN_PATH", 6, 0), ("FG3D_TOXIC", 94, 0), ("FG3D_SUPPORTS", 252, 0), ("FG3D_FLAME_FOV", 30, .85), ("FG3D_GAS_COVERAGE", 150, .85),
          ("FG3D_TOXIC_COVERAGE", 94, .85), ("FG3D_ZONES", 3, 0), ("FG3D_NULL_ZONES", 8, 0), ("FG3D_LEAK_SOURCES", 230, 0), ("FG3D_TEXT", 7, 0), ("FG3D_BACKGROUND", 253, 0)]
PLANT = {"pipe": "FG3D_PIPES", "valve": "FG3D_VALVES", "equipment": "FG3D_EQUIPMENT", "structure": "FG3D_STRUCTURE"}
OF_KIND = {"flame": ("FG3D_FLAME_DETECTOR", "FG3D_FLAME_FOV"), "point_gas": ("FG3D_GAS_POINT", "FG3D_GAS_COVERAGE"),
           "opgd": ("FG3D_GAS_OPEN_PATH", "FG3D_GAS_COVERAGE"), "toxic": ("FG3D_TOXIC", "FG3D_TOXIC_COVERAGE")}


def export_3d(project, path: str, fov: bool = True, gas: bool = True) -> dict:
    """``fov`` / ``gas``: whether these layers are on when the drawing opens; they are in it either way."""
    tf, units = _transform(project)
    k = 1.0 / UNITS.get(units, 1.0)
    doc = ezdxf.new("R2010", setup=True)
    doc.header["$INSUNITS"] = INSUNITS.get(units, 6)
    doc.styles.add("FG", font="arial.ttf")
    for n, c, t in LAYERS:
        lay = doc.layers.add(n, color=c)
        if t:
            lay.transparency = t
    for n in ("FG3D_FLAME_FOV",) * (not fov) + ("FG3D_GAS_COVERAGE", "FG3D_TOXIC_COVERAGE") * (not gas):
        doc.layers.get(n).off()
    m = doc.modelspace()

    def P(q):
        x, y = tf.to_drawing(q[0], q[1])
        return x, y, (q[2] if len(q) > 2 else 0.0) * k

    def solid(F, layer):
        if not F:
            return 0
        at, mesh, seen = {}, MeshBuilder(), 0
        for f in F:
            ids = []
            for q in f:
                key = tuple(round(v, 4) for v in q)
                if key not in at:
                    at[key] = len(mesh.vertices)
                    mesh.vertices.append(ezdxf.math.Vec3(P(q)))
                if at[key] not in ids:
                    ids.append(at[key])
            if len(ids) > 2:
                mesh.faces.append(ids)
                seen += 1
            if len(mesh.vertices) > 30000:             # the most one polyface can hold
                mesh.render_polyface(m, dxfattribs={"layer": layer})
                at, mesh = {}, MeshBuilder()
        if mesh.faces:
            mesh.render_polyface(m, dxfattribs={"layer": layer})
        return seen

    def text(s, q, h=.3):
        t = m.add_text(str(s), height=h * k, dxfattribs={"layer": "FG3D_TEXT", "style": "FG"})
        t.set_placement(P(q), align=TA.LEFT)

    def cage(o, z0, z1, layer):
        c = [(o.x0, o.y0), (o.x1, o.y0), (o.x1, o.y1), (o.x0, o.y1)]
        for z in (z0, z1):
            m.add_polyline3d([P((*q, z)) for q in c], close=True, dxfattribs={"layer": layer})
        for q in c:
            m.add_line(P((*q, z0)), P((*q, z1)), dxfattribs={"layer": layer})
    faces = sum(solid(q["faces"], PLANT[q["cls"]]) for q in T3.plant(project))
    n = {"flame": 0, "point_gas": 0, "opgd": 0, "toxic": 0}
    for q in T3.scene_detectors(project):
        d = q["d"]
        lay, cover = OF_KIND.get(d.kind, OF_KIND["point_gas"])
        solid(q["body"], lay)
        solid(q["support_faces"], "FG3D_SUPPORTS")
        solid(q["cover"], cover)
        if d.kind == "opgd":
            m.add_line(P((d.x, d.y, d.z)), P((d.x2, d.y2, d.z2)), dxfattribs={"layer": lay})
        text(f"{d.tag}  H={d.z:g} m" + (f"  pan {d.pan_deg:g} tilt {d.tilt_deg:g}" if d.kind == "flame" else ""), (d.x + .2, d.y + .2, d.z + .25))
        n[d.kind] = n.get(d.kind, 0) + 1
    for z in project.zones:
        cage(z, z.floor_z, z.ceiling_z, "FG3D_ZONES")
        text(z.name, (z.x0, z.y1 + .2, z.ceiling_z), .4)
    for z in project.null_zones:
        cage(z, z.z0, z.z1, "FG3D_NULL_ZONES")
    for s in project.leak_sources:
        if s.confirmed:
            r = .15
            for a, b in (((-r, 0, 0), (r, 0, 0)), ((0, -r, 0), (0, r, 0)), ((0, 0, -r), (0, 0, r))):
                m.add_line(P((s.x + a[0], s.y + a[1], s.z + a[2])), P((s.x + b[0], s.y + b[1], s.z + b[2])), dxfattribs={"layer": "FG3D_LEAK_SOURCES"})
            text(s.tag, (s.x + .2, s.y - .3, s.z), .2)
    from .cad import local_segments
    for q in local_segments(project):
        pts = [P((float(a), float(b)))[:2] for a, b in q]
        if len(pts) > 1:
            m.add_lwpolyline(pts, dxfattribs={"layer": "FG3D_BACKGROUND"})
    from ezdxf import zoom
    pts = [P((d.x, d.y)) for d in project.detectors] + [P(q) for z in project.zones for q in ((z.x0, z.y0), (z.x1, z.y1))]
    if pts:
        lo, hi = [min(q[i] for q in pts) for i in (0, 1)], [max(q[i] for q in pts) for i in (0, 1)]
        zoom.window(m, (lo[0] - 3 * k, lo[1] - 3 * k), (hi[0] + 3 * k, hi[1] + 3 * k))
    doc.saveas(path)
    au = ezdxf.readfile(path).audit()
    if au.errors or au.fixes:
        raise RuntimeError(f"3D layout audit not clean: {len(au.errors)} errors, {len(au.fixes)} fixes")
    return {"counts": n, "units": units, "faces": faces, "audit_errors": 0}
