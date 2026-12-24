"""Matplotlib drawing shared by the UI canvas and the report (plan views)."""
from __future__ import annotations

import math
import os

import numpy as np
from matplotlib.colors import ListedColormap
from matplotlib.patches import PathPatch, Polygon, Rectangle
from matplotlib.path import Path

from .coverage import CoverageResult, graded_buffer
from .design_basis import zone_basis
from .labels import Labels
from .model import Project, Zone
from .occlusion import outline_rings
from .streams import pipe_boxes

# ISA Fig D.4 convention: red = not covered, yellow = 1 detector, green = >= 2 detectors
COV_CMAP = ListedColormap(["#d7263d", "#f6c90e", "#2e933c"])
KIND_COLOR = {"flame": "#e8590c", "point_gas": "#1971c2", "opgd": "#7048e8", "toxic": "#5c940d"}
KIND_MARK = {"flame": "^", "point_gas": "o", "opgd": "s", "toxic": "D"}


def _pt(ax, lim) -> float:
    """Metres per typographic point of an equal-aspect plan with the limits (x0, x1, y0, y1)."""
    w, h = ax.figure.get_size_inches()
    b = ax.get_position()
    return max((lim[1] - lim[0]) / (w * b.width * 72), (lim[3] - lim[2]) / (h * b.height * 72))


def _write(ax, lab: Labels):
    for q in lab.solve():
        if q["leader"]:
            (x, y), (u, v) = q["leader"]
            ax.plot([x, u], [y, v], color=q["kind"], lw=.5, alpha=.8, zorder=7.5)
        ax.text(q["cx"], q["cy"], q["text"], fontsize=q["size"], color=q["kind"], weight="bold", ha="center", va="center", zorder=9, linespacing=1.05,
                bbox=dict(fc="white", ec="none", alpha=.75, pad=.6))


def north_and_scale(ax, lim, k):
    """North arrow (Y of the study = north) and a scale bar of a round length."""
    span = lim[1] - lim[0]
    n = next((v for v in (1, 2, 5, 10, 20, 50, 100, 200, 500) if v >= span / 8), 500)
    x, y = lim[1] - n - 8 * k, lim[2] + 7 * k
    ax.plot([x, x + n], [y, y], color="#212529", lw=2.2, solid_capstyle="butt", zorder=10)
    ax.plot([x, x + n / 2], [y, y], color="white", lw=1.0, solid_capstyle="butt", zorder=10)
    ax.text(x + n / 2, y + 2 * k, f"{n} m", ha="center", va="bottom", fontsize=6.5, zorder=10, bbox=dict(fc="white", ec="none", alpha=.7, pad=.4))
    nx, ny = lim[1] - 12 * k, lim[3] - 32 * k
    ax.annotate("N", xy=(nx, ny + 24 * k), xytext=(nx, ny), ha="center", va="center", fontsize=9, weight="bold", zorder=10,
                arrowprops=dict(arrowstyle="-|>", color="#212529", lw=1.4), bbox=dict(fc="white", ec="none", alpha=.7, pad=.4))


def draw_plan(ax, project: Project, zone: Zone | None, cov: CoverageResult | None = None,
              level: int | None = None, show_cones: bool = True, title: str | None = None,
              hazard: str | None = None, zones_only: bool = False):
    """``show_cones``: True = a short sector that shows the aim, "range" = the full detection range for the design fire."""
    ax.clear()
    from .coverage import zone_detectors_for
    zones = [zone] if zone else [z for z in project.zones if hazard is None or z.covers(hazard)] or project.zones
    pad = 3
    lim = ([min(z.x0 for z in zones) - pad, max(z.x1 for z in zones) + pad, min(z.y0 for z in zones) - pad, max(z.y1 for z in zones) + pad] if zones
           else [0, 10, 0, 10])
    lab = Labels(lim, _pt(ax, lim))
    bg = project.background
    if bg.get("path") and os.path.exists(bg["path"]):
        try:
            import matplotlib.image as mpimg
            img = mpimg.imread(bg["path"])
            ax.imshow(img, extent=(bg.get("x0", 0), bg.get("x1", 100), bg.get("y0", 0), bg.get("y1", 100)),
                      origin="upper", alpha=0.55, zorder=0)
        except Exception:
            pass
    add_cad_background(ax, project)
    if cov is not None:
        g = cov.grid
        data = cov.worst_plan() if level is None else cov.slice_counts(level)
        data = np.clip(data, 0, 2)
        res = (g.xs[1] - g.xs[0]) if len(g.xs) > 1 else 1.0
        ext = (g.xs[0] - res / 2, g.xs[-1] + res / 2, g.ys[0] - res / 2, g.ys[-1] + res / 2)
        ax.imshow(np.ma.masked_invalid(data), extent=ext, origin="lower", cmap=COV_CMAP, vmin=0, vmax=2,
                  alpha=0.72, interpolation="nearest", zorder=1)
    same: dict = {}
    for z in zones:
        same.setdefault((round(z.x0), round(z.y1)), []).append(z)
        ax.add_patch(Rectangle((z.x0, z.y0), z.x1 - z.x0, z.y1 - z.y0, fill=False, lw=1.8, ls="--",
                               ec="#1f3864", zorder=3))
    for zz in same.values():  # zones of several hazards over one plot: every name is written
        ax.text(min(z.x0 for z in zz) + 2 * lab.k, max(z.y1 for z in zz) - 2 * lab.k, "\n".join(z.name for z in zz), va="top", ha="left", fontsize=8,
                color="#1f3864", weight="bold", zorder=6)
        w, h = max(len(z.name) for z in zz) * 5 * lab.k, len(zz) * 10 * lab.k
        lab.boxes.append((zz[0].x0, zz[0].y1 - h, zz[0].x0 + w, zz[0].y1))
    buf = graded_buffer(project, zone) if zone else project.philosophy.graded_buffer_m
    near = lambda x0, y0, x1, y1: not zone or not (x0 > zone.x1 + pad or x1 < zone.x0 - pad or y0 > zone.y1 + pad or y1 < zone.y0 - pad)  # noqa: E731
    for e in project.equipment:
        if not near(e.x, e.y, e.x + e.length, e.y + e.width):
            continue
        legs = pipe_boxes(project, e, zone or project.zone(e.zone_id) or Zone(x0=-1e6, y0=-1e6, x1=1e6, y1=1e6))
        if legs:                              # pipes: the distance round every leg, not the rectangle round all of them
            if cov is None and not zones_only:
                q = [[(b[0] - buf, b[1] - buf), (b[3] + buf, b[1] - buf), (b[3] + buf, b[4] + buf), (b[0] - buf, b[4] + buf), (b[0] - buf, b[1] - buf)] for b in legs]
                ax.add_patch(PathPatch(Path([v for r in q for v in r], ([Path.MOVETO] + [Path.LINETO] * 3 + [Path.CLOSEPOLY]) * len(q)), fc="#ffd8a8", ec="none", alpha=0.35, zorder=1))
            continue
        if cov is None and not zones_only:
            ax.add_patch(Rectangle((e.x - buf, e.y - buf), e.length + 2 * buf, e.width + 2 * buf, fill=True,
                                   fc="#ffd8a8", ec="none", alpha=0.35, zorder=1))
        if getattr(e, "solid", True):
            ax.add_patch(Rectangle((e.x, e.y), e.length, e.width, fc="#868e96", ec="#212529", lw=0.8, zorder=4))
        else:  # footprint only (piping area): outline, not a solid block
            ax.add_patch(Rectangle((e.x, e.y), e.length, e.width, fill=False, ec="#495057", lw=0.8, ls=":", zorder=4))
        if len(e.tag) * 3.6 * lab.k <= max(e.length, 2.5):
            ax.text(e.x + e.length / 2, e.y + e.width / 2, e.tag, ha="center", va="center", fontsize=6,
                    color="white" if getattr(e, "solid", True) else "#495057", zorder=5)
            lab.block(e.x + e.length / 2, e.y + e.width / 2, 5)
        else:
            lab.add(e.x + e.length / 2, e.y + e.width / 2, e.tag, "#495057", 5.5)
    for r in getattr(project, "pipe_runs", []):
        if r.include:
            ax.plot([r.x1, r.x2], [r.y1, r.y2], color="#1971c2", lw=max(0.8, r.od * 8), alpha=0.6,
                    solid_capstyle="butt", zorder=3.5)
    for f in getattr(project, "fittings", []):
        if f.include:
            kw = dict(fc="#d7263d", ec="none", alpha=0.6, zorder=3.6)
            for r in outline_rings(f.body()):
                ax.add_patch(Polygon(r, closed=True, **kw))
            if f.shape == "box":
                ax.add_patch(Rectangle((f.x - f.lx / 2, f.y - f.ly / 2), f.lx, f.ly, **kw))
    for o in project.obstacles:
        if zone and (o.x > zone.x1 or o.x + o.length < zone.x0 or o.y > zone.y1 or o.y + o.width < zone.y0):
            continue
        kw = dict(fc="#495057", ec="black", hatch="///", lw=0.6, alpha=0.8, zorder=4)
        rings = outline_rings(o)
        if rings:
            codes = [c for r in rings for c in [Path.MOVETO] + [Path.LINETO] * (len(r) - 1) + [Path.CLOSEPOLY]]
            ax.add_patch(PathPatch(Path([p for r in rings for p in [*r, r[0]]], codes), **kw))
        else:
            ax.add_patch(Rectangle((o.x, o.y), o.length, o.width, **kw))
    for n in project.null_zones:
        if zone and n.parent_id != zone.id:
            continue
        ax.add_patch(Rectangle((n.x0, n.y0), n.x1 - n.x0, n.y1 - n.y0, fill=True, fc="#adb5bd", ec="#495057",
                               hatch="xx", alpha=0.35, lw=0.8, zorder=3))
        ax.text((n.x0 + n.x1) / 2, (n.y0 + n.y1) / 2, n.name, ha="center", va="center", fontsize=6, color="#343a40",
                zorder=6)
    for s_ in project.leak_sources:
        if not s_.confirmed or (zone and not (zone.x0 <= s_.x <= zone.x1 and zone.y0 <= s_.y <= zone.y1)):
            continue
        ax.plot([s_.x], [s_.y], marker="*", color="#c92a2a", ms=10, mec="white", mew=0.6, zorder=8)
        lab.block(s_.x, s_.y)
        lab.add(s_.x, s_.y, s_.tag, "#c92a2a", 5.5)
    kinds = None
    if hazard == "fire":
        kinds = ("flame",)
    elif hazard == "gas":
        kinds = ("point_gas", "opgd")
    elif hazard == "toxic":
        kinds = ("toxic",)
    if zones_only:
        show = []
    elif zone:
        show = [d for h in ([hazard] if hazard else ["fire", "gas", "toxic"]) for d in zone_detectors_for(project, zone, h)]
    else:
        show = [d for d in project.detectors if not kinds or d.kind in kinds]
    aim = 26 * lab.k  # length of the short sector
    spots: dict = {}
    for d in show:
        col = KIND_COLOR.get(d.kind, "black")
        spots.setdefault((d.kind, round(d.x * 2), round(d.y * 2)), []).append(d)
        lab.block(d.x, d.y)
        if d.kind == "flame" and show_cones:
            z_ = zone or project.zone(d.zone_id)
            rf = zone_basis(project, z_).fire_range_factor if z_ else 1.0
            r = d.range_m * rf * math.cos(math.radians(d.tilt_deg)) if show_cones == "range" else aim
            a0, a1 = d.pan_deg - d.hfov / 2, d.pan_deg + d.hfov / 2
            angs = np.radians(np.linspace(a0, a1, 25))
            rr = [r * (1 - (1 - d.edge_factor) * abs(a - math.radians(d.pan_deg)) / math.radians(d.hfov / 2 + 1e-9)) if show_cones == "range" else r
                  for a in angs]
            pts = [(d.x, d.y)] + [(d.x + q * math.cos(a), d.y + q * math.sin(a)) for q, a in zip(rr, angs)]
            ax.add_patch(Polygon(pts, closed=True, fc=col, ec=col, alpha=0.08 if show_cones == "range" else .28, lw=0.8, zorder=5.5))
        if d.kind == "opgd":
            ax.plot([d.x, d.x2], [d.y, d.y2], color=col, lw=1.6, zorder=6)
            ax.plot([d.x2], [d.y2], marker="s", color="white", ms=4.5, mec=col, zorder=7)
        ax.plot([d.x], [d.y], marker=KIND_MARK.get(d.kind, "o"), color=col, ms=6.5, mec="white", mew=.8, zorder=7)
        if d.kind == "flame":
            ax.annotate("", xy=(d.x + aim * .8 * math.cos(math.radians(d.pan_deg)), d.y + aim * .8 * math.sin(math.radians(d.pan_deg))),
                        xytext=(d.x, d.y), arrowprops=dict(arrowstyle="->", color=col, lw=1.1), zorder=7)
    for ds in spots.values():
        tags = [d.tag for d in ds]
        lab.add(ds[0].x, ds[0].y, "\n".join(", ".join(tags[i:i + 2]) for i in range(0, len(tags), 2)), KIND_COLOR.get(ds[0].kind, "black"), 6)
    _write(ax, lab)
    if zones:
        ax.set_xlim(*lim[:2])
        ax.set_ylim(*lim[2:])
        north_and_scale(ax, lim, lab.k)
    ax.set_aspect("equal")
    ax.set_xlabel("X / East (m)")
    ax.set_ylabel("Y / North (m)")
    ax.grid(True, lw=0.3, alpha=0.5)
    if title:
        ax.set_title(title, fontsize=10)


def add_lines(ax, polys, color="#868e96", lw=0.35, zorder=0.5):
    """Draw many polylines as ONE LineCollection (thousands of separate ax.plot calls are very slow)."""
    if not polys:
        return None
    from matplotlib.collections import LineCollection
    lc = LineCollection(polys, colors=color, linewidths=lw, zorder=zorder)
    ax.add_collection(lc)
    return lc


def add_cad_background(ax, project, color="#868e96", lw=0.35):
    try:
        from .cad import local_segments
        return add_lines(ax, local_segments(project), color, lw)
    except Exception:  # noqa: BLE001 - background is optional
        return None


def coverage_legend(ax, cov: CoverageResult | None):
    from matplotlib.patches import Patch
    items = [Patch(color="#d7263d", label="0 detectors"), Patch(color="#f6c90e", label="1 detector (1ooN)"),
             Patch(color="#2e933c", label=">= 2 detectors (2ooN)")]
    if cov is not None:
        items = [Patch(color="#d7263d", label=f"0 det.  {cov.f0:.0%}"),
                 Patch(color="#f6c90e", label=f"1 det.  {cov.f1:.0%}"),
                 Patch(color="#2e933c", label=f"2+ det. {cov.f2:.0%}")]
    _legend(ax, items)


def _legend(ax, items):
    """Under the plan, so that it never covers a detector."""
    ax.legend(handles=items, loc="upper center", bbox_to_anchor=(.5, -.09), ncol=len(items), fontsize=7, frameon=False)


def _figure(project: Project, zones, wide=8.0):
    """A figure in the proportions of the plot, with room for the legend."""
    from matplotlib.figure import Figure
    zones = zones or project.zones
    w, h = (max(z.x1 for z in zones) - min(z.x0 for z in zones) + 6, max(z.y1 for z in zones) - min(z.y0 for z in zones) + 6) if zones else (1, 1)
    fig = Figure(figsize=(wide, min(max(wide * h / w * .9 + 1.2, 3.6), 9.6)), dpi=170)
    return fig, fig.add_axes((.08, .16, .89, .77))


def save_zone_map(path: str, project: Project, zone: Zone, cov: CoverageResult, hazard: str, title: str):
    fig, ax = _figure(project, [zone])
    draw_plan(ax, project, zone, cov, None, True, title, hazard)
    coverage_legend(ax, cov)
    fig.savefig(path, bbox_inches="tight")
    return path


KIND_NAME = {"flame": "Flame (USH)", "point_gas": "Point gas (ASH)", "opgd": "Open path (ASH), filled = transmitter", "toxic": "Toxic (OSH)"}


def save_layout(path: str, project: Project, title: str = "Fire & gas detector layout", hazard: str | None = None, cones=True):
    from matplotlib.lines import Line2D
    fig, ax = _figure(project, [z for z in project.zones if hazard is None or z.covers(hazard)])
    draw_plan(ax, project, None, None, None, cones, title, hazard)
    kinds = {None: tuple(KIND_NAME), "fire": ("flame",), "gas": ("point_gas", "opgd"), "toxic": ("toxic",)}[hazard]
    items = [Line2D([], [], marker=KIND_MARK[k], color=KIND_COLOR[k], ls="", label=KIND_NAME[k]) for k in kinds if any(d.kind == k for d in project.detectors)]
    if any(s.confirmed for s in project.leak_sources):
        items.append(Line2D([], [], marker="*", color="#c92a2a", ls="", ms=9, label="Leak source"))
    if items:
        _legend(ax, items)
    fig.savefig(path, bbox_inches="tight")
    return path


def save_zones(path: str, project: Project, title: str = "Hazard zone layout"):
    """Only the zones, null-zones and equipment (EGPC 9.2 item 6)."""
    fig, ax = _figure(project, None)
    draw_plan(ax, project, None, None, None, False, title, zones_only=True)
    fig.savefig(path, bbox_inches="tight")
    return path
