"""3D obstruction model for Detect3D: pipes (cylinders of 3DFACEs), valves/fittings/equipment/obstacles (boxes),
an equivalent Box Point 1 / Point 2 table for Detect3D's CAD Creation Tool (whose cylinder is vertical only, so
horizontal pipes become boxes there) and an overlay check image (3D footprint over the 2D drawing).

Also converts a piping recognition into editable project rows (pipe runs, fittings, leak-source proposals).
"""
from __future__ import annotations

import math
from collections import Counter

import ezdxf

from .model import Fitting, LeakSource, PipeRun

LAYER_COLORS = {"D3D_PIPES": 4, "D3D_VALVES": 1, "D3D_FITTINGS": 6, "D3D_EQUIPMENT": 5, "D3D_OBSTRUCTIONS": 8}


# ----------------------------------------------------------------------------- recognition -> project rows
def from_recognition(project, rec, default_z: float | None = None, keep_existing: bool = False, levels=None) -> dict:
    """``levels``: core.levels.Levels of the drawing; pipes drawn in 3D take their height from it."""
    from . import levels as LV
    from .piping import attach_elevations, gap_kind
    el = attach_elevations(rec.runs, rec.elevations)
    zs = [z for z, _ in el.values()]
    z0 = default_z if default_z is not None else (Counter(round(z, 3) for z in zs).most_common(1)[0][0] if zs else 1.0)
    if not keep_existing:
        project.pipe_runs[:] = [r for r in project.pipe_runs if r.source == "user"]
        project.fittings[:] = [f for f in project.fittings if f.kind in ("actuator", "other")]
    for i, r in enumerate(rec.runs):
        (x1, y1), (x2, y2) = r.endpoints()
        z, txt = el.get(i, (z0, "default elevation"))
        p3 = LV.of_path(levels, [(x1, y1), (x2, y2)], r.od)
        z1, z2 = (p3[0][2], p3[-1][2]) if p3 else (z, z)
        if p3:
            txt, el[i] = LV.NOTE, (round((z1 + z2) / 2, 3), LV.NOTE)
        project.pipe_runs.append(PipeRun(name=f"P{i + 1:02d} {r.nps}", x1=round(x1, 3), y1=round(y1, 3), z1=z1,
                                         x2=round(x2, 3), y2=round(y2, 3), z2=z2, od=r.od, nps=r.nps,
                                         source=f"detected; {txt}"))
    for j, g in enumerate(rec.gaps):
        x, y = g.point()
        k = gap_kind(g)
        if k == "tee":
            continue  # junctions are part of the pipe model
        run_z = z0
        for i, r in enumerate(rec.runs):
            if abs(r.angle - g.angle) < 1e-6 and abs(r.cl - g.cl) < 0.01 and r.od == g.od:
                run_z = el.get(i, (z0, ""))[0]
        along = g.angle % 180 < 45 or g.angle % 180 > 135
        L, W = g.length, max(g.od * 1.6, 0.15)
        project.fittings.append(Fitting(name=f"V{j + 1:02d} {g.nps} {k}", kind=k, x=round(x, 3), y=round(y, 3),
                                        z=run_z, lx=round(L if along else W, 3), ly=round(W if along else L, 3),
                                        lz=round(W, 3)))
    from .equip import leak_points
    props = leak_points(rec.runs, rec.circles)
    return {"runs": len(rec.runs), "fittings": len(project.fittings), "elevations": len(el), "default_z": z0,
            "leak_candidates": props}


def add_leak_proposals(project, props: list, z: float = 1.0, fluid: str = "") -> int:
    n = 0
    have = {(round(s.x, 1), round(s.y, 1)) for s in project.leak_sources}
    for i, c in enumerate(props):
        if (round(c["x"], 1), round(c["y"], 1)) in have:
            continue
        pre = {"small_bore": "SB", "flange": "FL", "valve": "VL", "vent": "VT", "drain": "DR", "instrument": "IN", "seal": "SL"}.get(c["kind"], "L")
        project.leak_sources.append(LeakSource(tag=f"{pre}-?{len(project.leak_sources) + 1:02d}", kind=c["kind"],
                                               description=c.get("why", ""), x=c["x"], y=c["y"], z=c.get("z", z), fluid=fluid,
                                               confirmed=False))
        n += 1
    return n


# ----------------------------------------------------------------------------- 3D DXF
class _Writer:
    def __init__(self):
        self.doc = ezdxf.new("R2010", setup=True)
        self.doc.header["$INSUNITS"] = 6
        self.msp = self.doc.modelspace()
        for k, v in LAYER_COLORS.items():
            self.doc.layers.add(k, color=v)
        self.faces = 0

    def face(self, pts, layer):
        self.msp.add_3dface(pts, dxfattribs={"layer": layer})
        self.faces += 1

    def box(self, lo, hi, layer):
        X, Y, Z = (lo[0], hi[0]), (lo[1], hi[1]), (lo[2], hi[2])
        v = lambda i, j, k: (X[i], Y[j], Z[k])  # noqa: E731
        for q in ((v(0, 0, 0), v(0, 1, 0), v(1, 1, 0), v(1, 0, 0)), (v(0, 0, 1), v(1, 0, 1), v(1, 1, 1), v(0, 1, 1)),
                  (v(0, 0, 0), v(1, 0, 0), v(1, 0, 1), v(0, 0, 1)), (v(0, 1, 0), v(0, 1, 1), v(1, 1, 1), v(1, 1, 0)),
                  (v(0, 0, 0), v(0, 0, 1), v(0, 1, 1), v(0, 1, 0)), (v(1, 0, 0), v(1, 1, 0), v(1, 1, 1), v(1, 0, 1))):
            self.face(q, layer)

    def cyl(self, p1, p2, r, layer, n=16):
        a = [p2[i] - p1[i] for i in range(3)]
        L = math.sqrt(sum(t * t for t in a))
        if L < 1e-6:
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
            self.face((tuple(p1), ring(p1, t1), ring(p1, t0), ring(p1, t0)), layer)
            self.face((tuple(p2), ring(p2, t0), ring(p2, t1), ring(p2, t1)), layer)


    def obstacle(self, o, layer):
        """Real shape of an obstacle that came from the drawing (the CAD-tool box table keeps its bounding box)."""
        from . import shapes as SH
        from . import solids as SO
        from .occlusion import Prism, Tube, asset_parts, obstacle_solid
        for p in asset_parts(o) if o.shape == "asset" else ():
            for f in p.faces:
                self.face(f if len(f) == 4 else (*f, f[-1]), layer)
        if o.shape == "asset":
            return
        sd, F = obstacle_solid(o), []
        if isinstance(sd, Tube):
            return self.cyl(tuple(map(float, sd.a)), tuple(map(float, sd.b)), sd.r, layer)
        if o.shape == "sphere":
            SH.sphere_faces(tuple(map(float, sd.c)), float(min(sd.h)), F)
        elif isinstance(sd, Prism):
            rings = [[(float(x), float(y)) for x, y in r] for r in sd.rings]
            F = SO._extrude(rings, o.z0, o.z1)
        else:
            return self.box((o.x, o.y, o.z0), (o.x + o.length, o.y + o.width, o.z1), layer)
        for f in F:
            self.face(f if len(f) == 4 else (*f, f[-1]), layer)


def build_items(project, include_equipment: bool = True) -> list[dict]:
    """All 3D items: {name, shape: cyl|box, layer, p1, p2, r} (local metres)."""
    items = []
    for r in project.pipe_runs:
        if r.include:
            items.append({"name": r.name, "shape": "cyl", "layer": "D3D_PIPES", "p1": (r.x1, r.y1, r.z1),
                          "p2": (r.x2, r.y2, r.z2), "r": r.od / 2})
    for f in project.fittings:
        if f.include and f.blocks:
            lay = "D3D_VALVES" if f.kind == "valve" else "D3D_FITTINGS"
            items.append({"name": f.name, "shape": "box", "layer": lay,
                          "p1": (f.x - f.lx / 2, f.y - f.ly / 2, f.z - f.lz / 2),
                          "p2": (f.x + f.lx / 2, f.y + f.ly / 2, f.z + f.lz / 2), "real": f.body() if f.shape != "box" else None})
    if include_equipment:
        for e in project.equipment:
            if not getattr(e, "solid", True):
                continue
            items.append({"name": e.tag, "shape": "box", "layer": "D3D_EQUIPMENT", "p1": (e.x, e.y, e.elevation),
                          "p2": (e.x + e.length, e.y + e.width, e.elevation + e.height)})
        for o in project.obstacles:
            if not getattr(o, "blocks", True):       # gratings, fences ...: the detectors see through them
                continue
            items.append({"name": o.name, "shape": "box", "layer": "D3D_OBSTRUCTIONS", "p1": (o.x, o.y, o.z0),
                          "p2": (o.x + o.length, o.y + o.width, o.z1), "real": o if o.shape != "box" else None})
    return items


def write_3d_dxf(project, path: str, include_equipment: bool = True) -> dict:
    w = _Writer()
    items = build_items(project, include_equipment)
    for it in items:
        if it.get("real") is not None:
            w.obstacle(it["real"], it["layer"])
        elif it["shape"] == "cyl":
            w.cyl(it["p1"], it["p2"], it["r"], it["layer"])
        else:
            w.box(it["p1"], it["p2"], it["layer"])
    w.doc.saveas(path)
    au = ezdxf.readfile(path).audit()
    if au.errors or au.fixes:
        raise RuntimeError(f"3D DXF audit not clean: {len(au.errors)} errors, {len(au.fixes)} fixes")
    return {"items": len(items), "faces": w.faces, "audit_errors": 0}


def box_table(project, include_equipment: bool = True) -> list[list]:
    """Rows for Detect3D CAD Creation Tool: vertical pipes as Cylinder (base, height, radius), all else as Box."""
    rows = [["Name", "Shape", "Point 1 X", "Point 1 Y", "Point 1 Z", "Point 2 X", "Point 2 Y", "Point 2 Z",
             "Radius", "Height", "Layer", "Geometry"]]
    from .solids import box_of
    for it in build_items(project, include_equipment):
        if it["shape"] == "cyl":
            (x1, y1, z1), (x2, y2, z2), r = it["p1"], it["p2"], it["r"]
            if abs(x1 - x2) < 1e-6 and abs(y1 - y2) < 1e-6:  # vertical: true cylinder in Detect3D
                rows.append([it["name"], "Cylinder", x1, y1, min(z1, z2), "", "", "", round(r, 4),
                             round(abs(z2 - z1), 4), it["layer"], "Exact cylinder"])
                continue
            # axis-aligned bounding box of the cylinder
            dx, dy, dz = abs(x2 - x1), abs(y2 - y1), abs(z2 - z1)
            L = math.sqrt(dx * dx + dy * dy + dz * dz) or 1.0
            ex = r * math.sqrt(max(0.0, 1 - (dx / L) ** 2))
            ey = r * math.sqrt(max(0.0, 1 - (dy / L) ** 2))
            ez = r * math.sqrt(max(0.0, 1 - (dz / L) ** 2))
            lo = (min(x1, x2) - ex, min(y1, y2) - ey, min(z1, z2) - ez)
            hi = (max(x1, x2) + ex, max(y1, y2) + ey, max(z1, z2) + ez)
            rows.append([it["name"], "Box", *[round(v, 4) for v in lo], *[round(v, 4) for v in hi], "", "", it["layer"],
                         "AABB fallback"])
        elif it.get("real") is not None:
            _real_rows(rows, it, box_of)
        else:
            rows.append([it["name"], "Box", *[round(v, 4) for v in it["p1"]], *[round(v, 4) for v in it["p2"]], "", "",
                         it["layer"], "Exact box"])
    return rows


def _real_rows(rows, it, box_of):
    """An obstacle with its own shape: exact rows when CAD Creation can draw it, else the box around it, flagged."""
    from .occlusion import Tube, asset_parts, obstacle_solid
    o, ex = it["real"], []
    if o.shape == "asset":
        parts = asset_parts(o)
        ex = [box_of(p) for p in parts]
        ex = ex if ex and all(ex) and len(ex) <= 40 else []
    else:
        s = obstacle_solid(o)
        if isinstance(s, Tube) and abs(s.u[2]) > 1 - 1e-9:
            ex = [("Cylinder", (float(s.a[0]), float(s.a[1]), o.z0), (s.r, o.z1 - o.z0))]
    f = lambda q: [round(float(v), 4) for v in q]  # noqa: E731
    for n, (kind, a, b) in enumerate(ex):
        nm = f"{it['name']}-{n + 1}" if len(ex) > 1 else it["name"]
        rows.append([nm, "Box", *f(a), *f(b), "", "", it["layer"], "Exact box"] if kind == "Box" else
                    [nm, "Cylinder", *f(a), "", "", "", *f(b), it["layer"], "Exact cylinder"])
    if not ex:
        rows.append([it["name"], "Box", *f(it["p1"]), *f(it["p2"]), "", "", it["layer"], "Mesh (3DFACE)"])


def write_box_table(project, path: str, include_equipment: bool = True) -> str:
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "CAD Creation items"
    for r in box_table(project, include_equipment):
        ws.append(r)
    ws.freeze_panes = "A2"
    wb.save(path)
    return path


def overlay_png(project, path: str, title: str = "3D model footprint over the 2D drawing") -> str:
    """Check image: drawing (grey) + 3D items footprint (coloured) + leak sources."""
    from matplotlib.figure import Figure
    from matplotlib.patches import Polygon, Rectangle

    from .plotting import add_cad_background
    fig = Figure(figsize=(9, 10), dpi=120)
    ax = fig.add_subplot(111)
    add_cad_background(ax, project)
    col = {"D3D_PIPES": "#1971c2", "D3D_VALVES": "#d7263d", "D3D_FITTINGS": "#ae3ec9", "D3D_EQUIPMENT": "#f08c00",
           "D3D_OBSTRUCTIONS": "#495057"}
    for it in build_items(project):
        c = col.get(it["layer"], "k")
        if it["shape"] == "cyl":
            (x1, y1, _), (x2, y2, _), r = it["p1"], it["p2"], it["r"]
            L = math.hypot(x2 - x1, y2 - y1)
            if L < 1e-9:
                ax.add_patch(plt_circle(x1, y1, r, c))
                continue
            nx, ny = -(y2 - y1) / L * r, (x2 - x1) / L * r
            ax.add_patch(Polygon([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny), (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)],
                                 closed=True, fc=c, ec=c, alpha=0.45, lw=0.6))
        else:
            (a, b, _), (cx, d, _) = it["p1"], it["p2"]
            ax.add_patch(Rectangle((a, b), cx - a, d - b, fc=c, ec=c, alpha=0.5, lw=0.6))
    for s in project.leak_sources:
        mk, cl = ("*", "#c92a2a") if s.confirmed else ("o", "#f08c00")
        ax.plot([s.x], [s.y], marker=mk, color=cl, ms=9 if s.confirmed else 7, mfc=cl if s.confirmed else "none")
        ax.annotate(s.tag, (s.x, s.y), (s.x + 0.4, s.y + 0.3), fontsize=7, color=cl)
    ax.set_aspect("equal")
    ax.grid(True, lw=0.3, alpha=0.5)
    ax.set_xlabel("X (m) - East")
    ax.set_ylabel("Y (m) - North")
    ax.set_title(title, fontsize=10)
    fig.tight_layout()
    fig.savefig(path)
    return path


def plt_circle(x, y, r, c):
    from matplotlib.patches import Circle
    return Circle((x, y), r, fc=c, ec=c, alpha=0.5)
