"""One-click study set-up from the CAD drawing: piping -> leak-source proposals -> equipment -> fire & gas zones.

Everything produced here is a PROPOSAL that the engineer reviews: suspicious runs (fence / road / building edges)
are kept but excluded, leak sources are created unconfirmed (or confirmed if the user asks), zones follow the
piping footprint plus the EGPC graded buffer and the buoyancy rule of the fluid.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from . import fluids as F
from . import zone_rules as ZR
from .cad import CadSettings, get_index
from .model import Equipment, PipeRun, Zone

SUSPECT_LAYERS = re.compile(r"FENCE|ROAD|WALL|BUILD|BLDG|SUPPORT|BOUNDARY|KERB|CURB|DRAIN_CH|DITCH|GRID|BORDER|FRAME",
                            re.I)
PSI_PER_BAR = 14.5038


@dataclass
class ProcessData:
    fluid: str = "Natural gas"
    pressure: float = 10.0
    pressure_unit: str = "barg"  # barg | psig
    temp_c: float = 30.0
    h2s_ppm: float = 0.0
    occupancy: str = "rare"
    ignition: str = "low"
    congestion: str = "low"
    single_line_nps: str = '4"'  # used only when pipes are drawn as single centre lines
    create_zones: bool = True
    replace_zones: bool = False
    confirm_leaks: bool = False

    @property
    def psig(self) -> float:
        return self.pressure * PSI_PER_BAR if self.pressure_unit == "barg" else self.pressure


@dataclass
class AutoResult:
    runs: int = 0
    runs_excluded: int = 0
    fittings: int = 0
    leaks: int = 0
    equipment: int = 0
    zones: list = field(default_factory=list)
    single_line: bool = False
    notes: list = field(default_factory=list)


def _window_local(project) -> tuple | None:
    st = CadSettings.from_dict(project.cad)
    if not st.window:
        return None
    tf = st.transform()
    x0, y0, x1, y1 = st.window
    pts = [tf.to_local(x, y) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def _flag_suspects(project, win, rec_layers: dict):
    """Exclude (not delete) runs that look like fences / roads / building edges."""
    n = 0
    ods = sorted(r.od for r in project.pipe_runs) or [0.3]
    med = ods[len(ods) // 2]
    for r in project.pipe_runs:
        lay = rec_layers.get(r.id, "")
        reason = ""
        if SUSPECT_LAYERS.search(lay or ""):
            reason = f"layer {lay}"
        elif win:
            x0, y0, x1, y1 = win
            near = lambda v, a, b: min(abs(v - a), abs(v - b)) < 0.8  # noqa: E731
            horiz = abs(r.y1 - r.y2) < 1e-6
            vert = abs(r.x1 - r.x2) < 1e-6
            if (horiz and near(r.y1, y0, y1)) or (vert and near(r.x1, x0, x1)):
                reason = "along the plot boundary"
        if not reason and r.od >= 0.5 and r.od > 1.5 * med:
            reason = f"{r.nps} much larger than the typical {med:.3f} m run (wall / road edge?)"
        if reason:
            r.include = False
            r.source = f"EXCLUDED - check: {reason}; {r.source}"
            n += 1
    return n


def _single_line_runs(project, od: float, nps: str) -> int:
    """Pipes drawn as single centre lines on piping layers (layer name contains PIP / LINE / P&ID)."""
    st = CadSettings.from_dict(project.cad)
    idx = get_index(st.source)
    lines = idx.polylines(st.skip_layers, st.window, st.transform())
    lays = [l for l, m in zip(idx.layers, idx.mask(st.skip_layers, st.window)) if m]
    n = 0
    for lay, q in zip(lays, lines):
        if not re.search(r"PIP|PROCESS|P&ID|PIPING", str(lay), re.I):
            continue
        for (xa, ya), (xb, yb) in zip(q[:-1], q[1:]):
            if math.hypot(xb - xa, yb - ya) < 0.5:
                continue
            project.pipe_runs.append(PipeRun(name=f"P{len(project.pipe_runs) + 1:02d} {nps} (single line)",
                                             x1=round(float(xa), 3), y1=round(float(ya), 3), z1=1.0,
                                             x2=round(float(xb), 3), y2=round(float(yb), 3), z2=1.0, od=od, nps=nps,
                                             source=f"single-line on layer {lay}; default elevation"))
            n += 1
    return n


def _seg_dist(p, a, b):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy or 1e-12
    t = max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / L2))
    return math.hypot(p[0] - (ax + t * dx), p[1] - (ay + t * dy))


def main_network(runs: list) -> list:
    """Largest group of connected runs (an end touches another run), by total length - isolated small pieces
    elsewhere on the drawing (details, legends, other units) do not define the zones."""
    n = len(runs)
    if n <= 1:
        return list(runs)
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i, a in enumerate(runs):
        for j in range(i + 1, n):
            b = runs[j]
            tol = max(a.od, b.od) + 0.6  # valves / tees leave gaps up to ~0.6 m in the drawing
            ends_a = ((a.x1, a.y1), (a.x2, a.y2))
            ends_b = ((b.x1, b.y1), (b.x2, b.y2))
            if any(_seg_dist(e, ends_b[0], ends_b[1]) <= tol for e in ends_a) or \
                    any(_seg_dist(e, ends_a[0], ends_a[1]) <= tol for e in ends_b):
                parent[find(i)] = find(j)
    groups = {}
    for i, r in enumerate(runs):
        groups.setdefault(find(i), []).append(r)
    return max(groups.values(), key=lambda g: sum(math.hypot(r.x2 - r.x1, r.y2 - r.y1) for r in g))


def _is_barrel(r, runs) -> bool:
    """Large-bore run continuing a smaller collinear run through a reducer (pig trap barrel, filter body...)."""
    if math.hypot(r.x2 - r.x1, r.y2 - r.y1) < 1.5:
        return False
    ang = math.atan2(r.y2 - r.y1, r.x2 - r.x1) % math.pi
    for o in runs:
        if o is r or o.od >= 0.9 * r.od:
            continue
        ao = math.atan2(o.y2 - o.y1, o.x2 - o.x1) % math.pi
        if abs(ao - ang) > 0.02 and abs(abs(ao - ang) - math.pi) > 0.02:
            continue
        if _seg_dist((o.x1, o.y1), (r.x1, r.y1), (r.x2, r.y2)) > 3 * r.od and \
                _seg_dist((o.x2, o.y2), (r.x1, r.y1), (r.x2, r.y2)) > 3 * r.od:
            continue  # not on the same line
        ends_r = ((r.x1, r.y1), (r.x2, r.y2))
        ends_o = ((o.x1, o.y1), (o.x2, o.y2))
        if min(math.dist(a, b) for a in ends_r for b in ends_o) <= 0.8:
            return True
    return False


def levels_of(idx, st):
    """Heights of the lines of the plot window, None for a drawing that is flat at Z = 0."""
    from .cad_convert import _visible_ids
    from .levels import Levels
    if not idx.has_z:
        return None
    skip = {str(l).lower() for l in st.skip_layers or ()}
    return Levels(idx, st, _visible_ids(idx, skip, st.window), skip)


def auto_from_cad(project, proc: ProcessData) -> AutoResult:
    from . import model3d as M3
    from . import piping as PP
    res = AutoResult()
    st = CadSettings.from_dict(project.cad)
    if not st.source:
        raise ValueError("No CAD drawing loaded.")
    doc = get_index(st.source).doc
    rec = PP.recognise(doc, st)
    M3.from_recognition(project, rec, levels=levels_of(get_index(st.source), st))
    detected = [x for x in project.pipe_runs if x.source.startswith("detected")]  # same order as rec.runs
    layer_of = {pr.id: r.layer for r, pr in zip(rec.runs, detected)}
    win = _window_local(project)
    res.runs_excluded = _flag_suspects(project, win, layer_of)
    if not any(r.include for r in project.pipe_runs):
        od = next((k for k, v in PP.NPS_OD.items() if v == proc.single_line_nps), 0.1143)
        n = _single_line_runs(project, od, proc.single_line_nps)
        if n:
            res.single_line = True
            res.notes.append(f"No double-line pipes found: {n} single-line segments on piping layers were used with "
                             f"{proc.single_line_nps} OD and 1.0 m elevation - check sizes and elevations.")
    res.runs = sum(1 for r in project.pipe_runs if r.include)
    res.fittings = len(project.fittings)
    # leak-source proposals, only from included runs
    inc = [r for r, pr in zip(rec.runs, detected) if pr.include]
    cands = PP.leak_candidates(inc, rec.gaps, rec.circles) if inc else []
    zs = [r.z1 for r in project.pipe_runs if r.include]
    z_leak = round(sum(zs) / len(zs), 3) if zs else 1.0
    before = len(project.leak_sources)
    M3.add_leak_proposals(project, cands, z_leak, proc.fluid)
    for s in project.leak_sources[before:]:
        s.confirmed = proc.confirm_leaks
    res.leaks = len(project.leak_sources) - before
    if not res.leaks:
        res.notes.append("No leak-source candidates were found: add flanges, closures and small-bore connections on "
                         "the map (tab 3).")
    # equipment from the piping (needed for hazard ranking): manifold + large-bore items (traps)
    inc_runs = [r for r in project.pipe_runs if r.include]
    if inc_runs:
        net0 = main_network(inc_runs)
        xs = [v for r in net0 for v in (r.x1, r.x2)]
        ys = [v for r in net0 for v in (r.y1, r.y2)]
        top = max(max(r.z1, r.z2) + r.od / 2 for r in net0)
        project.equipment[:] = [e for e in project.equipment if not e.notes.startswith("auto from CAD")]
        project.equipment.append(Equipment(
            tag="PIPING", eq_type="Piping manifold", fluid=proc.fluid, pressure_psig=round(proc.psig, 1),
            temp_c=proc.temp_c, h2s_ppm=proc.h2s_ppm, x=min(xs), y=min(ys), length=max(xs) - min(xs) or 0.5,
            width=max(ys) - min(ys) or 0.5, height=round(top, 2), solid=False,
            notes="auto from CAD: piping footprint (for hazard ranking; the pipes themselves are the obstructions)"))
        for r in inc_runs:
            if _is_barrel(r, inc_runs):
                project.equipment.append(Equipment(
                    tag=f"TRAP-{len(project.equipment):02d}", eq_type="Pig launcher/receiver", fluid=proc.fluid,
                    pressure_psig=round(proc.psig, 1), temp_c=proc.temp_c, h2s_ppm=proc.h2s_ppm,
                    x=min(r.x1, r.x2) - r.od / 2, y=min(r.y1, r.y2) - r.od / 2,
                    length=abs(r.x2 - r.x1) + r.od, width=abs(r.y2 - r.y1) + r.od,
                    elevation=max(0.0, r.z1 - r.od / 2), height=r.od,
                    notes=f"auto from CAD: large-bore run {r.nps} (pig trap / barrel?) - check type"))
        res.equipment = sum(1 for e in project.equipment if e.notes.startswith("auto from CAD"))
    # zones
    if proc.create_zones and inc_runs and (proc.replace_zones or not project.zones):
        buf = project.philosophy.graded_buffer_m
        net = main_network(inc_runs)
        pts = [(v, w) for r in net for v, w in ((r.x1, r.y1), (r.x2, r.y2))]
        x0 = min(p[0] for p in pts) - buf
        y0 = min(p[1] for p in pts) - buf
        x1 = max(p[0] for p in pts) + buf
        y1 = max(p[1] for p in pts) + buf
        if win:
            x0, y0, x1, y1 = max(x0, win[0]), max(y0, win[1]), min(x1, win[2]), min(y1, win[3])
        r1 = lambda v: round(v, 1)  # noqa: E731
        if proc.replace_zones:
            project.zones.clear()
            project.null_zones.clear()
        fz = Zone(name="Fire Zone", description="auto from CAD", x0=r1(x0), y0=r1(y0), x1=r1(x1), y1=r1(y1),
                  floor_z=0.0, ceiling_z=6.0, occupancy=proc.occupancy, ignition=proc.ignition,
                  congestion=proc.congestion, hazards="fire", graded_mode="zone")
        gz = Zone(name="Gas Zone", description="auto from CAD", x0=fz.x0, y0=fz.y0, x1=fz.x1, y1=fz.y1, floor_z=0.0,
                  ceiling_z=6.0, occupancy=proc.occupancy, ignition=proc.ignition, congestion=proc.congestion,
                  hazards="gas", graded_mode="zone")
        project.zones += [fz, gz]
        vf = ZR.fire_vertical(project, fz)
        fz.floor_z, fz.ceiling_z = vf.z0, vf.z1
        vg = ZR.gas_vertical(project, gz)
        gz.floor_z, gz.ceiling_z = vg.z0, max(vg.z1, vg.z0 + 0.5)
        fp = F.get(project, proc.fluid)
        if fp and fp.toxic or proc.h2s_ppm >= 100:
            tz = Zone(name="Toxic Zone", description="auto from CAD", x0=fz.x0, y0=fz.y0, x1=fz.x1, y1=fz.y1,
                      floor_z=gz.floor_z, ceiling_z=gz.ceiling_z, occupancy=proc.occupancy, ignition=proc.ignition,
                      congestion=proc.congestion, hazards="toxic", graded_mode="zone")
            project.zones.append(tz)
        for e in project.equipment:
            if e.notes.startswith("auto from CAD"):
                e.zone_id = fz.id
        res.zones = [z.name for z in project.zones if z.description == "auto from CAD"]
        res.notes.append(vf.why_en)
        res.notes.append(vg.why_en)
    elif project.zones and proc.create_zones:
        res.notes.append("Zones already exist and were kept (tick 'replace' to rebuild them from the drawing).")
    return res
