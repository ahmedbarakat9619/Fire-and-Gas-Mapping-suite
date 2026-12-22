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
from .model import Equipment, NullZone, PipeRun, Zone

SUSPECT_LAYERS = re.compile(r"FENCE|ROAD|WALL|BUILD|BLDG|SUPPORT|BOUNDARY|KERB|CURB|DRAIN_CH|DITCH|GRID|BORDER|FRAME",
                            re.I)
PSI_PER_BAR = 14.5038


@dataclass
class ProcessData:
    fluid: str = "Natural gas"
    pressure: float = 10.0
    pressure_unit: str = "barg"  # barg | psig
    temp_c: float = 30.0
    h2s_ppm: float = 0.0  # concentration of the toxic component ``tox_gas``
    tox_gas: str = "H2S"
    occupancy: str = "moderate"
    ignition: str = "average"
    congestion: str = "medium"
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
    assumptions: int = 0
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


def _single_line_runs(project, od: float, nps: str, roles: dict | None = None) -> int:
    """Pipes drawn as single centre lines on piping layers: the role the engineer gave the layer, else its name."""
    from .cad_convert import guess_role
    roles = roles or {}
    st = CadSettings.from_dict(project.cad)
    idx = get_index(st.source)
    lines = idx.polylines(st.skip_layers, st.window, st.transform())
    lays = [l for l, m in zip(idx.layers, idx.mask(st.skip_layers, st.window)) if m]
    n = 0
    for lay, q in zip(lays, lines):
        role = roles.get(lay) or guess_role(str(lay))
        if re.search(r"VALVE|FITTING|SUPPORT", str(lay), re.I) or \
                role != "piping" and not (role == "auto" and re.search(r"PIP|PROCESS|P&ID", str(lay), re.I)):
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


EQ_TYPE = {"tank": "Atmospheric storage tank", "column": "Column/tower/contactor", "pump": "Centrifugal pump",
           "pump_skid": "Centrifugal pump", "compressor": "Compressor/expander", "turbine": "Compressor/expander",
           "hex_st": "Shell & tube heat exchanger", "finfan": "Air-cooled heat exchanger",
           "pig_launcher": "Pig launcher/receiver", "pig_receiver": "Pig launcher/receiver",
           "manifold": "Piping manifold", "metering": "Piping manifold", "loading_arm": "Piping manifold",
           **{k: "Pressure vessel/reactor" for k in ("vessel_v", "drum_h", "separator", "bullet", "sphere_tank",
                                                     "reactor", "skid", "box", "poly_solid")}}


# words of the drawing -> the fluid in the item; "" = nothing hazardous in it
SERVICE = (("FIRE ?WATER|WATER|مياه|ماء", ""), ("NITROGEN|INST(RUMENT)? ?AIR|\\bAIR\\b|هواء", ""), ("CRUDE|خام", "Crude oil"),
           ("CONDENSATE|متكثف", "Condensate"), ("DIESEL|GAS ?OIL|سولار|ديزل", "Diesel"), ("LNG|غاز مسال", "LNG"),
           ("LPG|بوتاجاز", "LPG"), ("PROPANE|بروبان", "Propane"), ("BUTANE|بوتان", "Butane"), ("NAPHTHA|نافتا", "Naphtha"),
           ("GASOLINE|بنزين", "Gasoline vapour"), ("KEROSENE|JET ?A|كيروسين", "Jet fuel / kerosene"), ("FUEL ?OIL|مازوت", "Fuel oil"),
           ("LUBE|زيت", "Lube / thermal oil"), ("GLYCOL|\\bTEG\\b|جليكول", "Glycol (TEG)"), ("METHANOL|ميثانول", "Methanol"),
           ("HYDROGEN|\\bH2\\b|هيدروجين", "Hydrogen"), ("AMMONIA|\\bNH3\\b|أمونيا|امونيا|نشادر", "NH3"), ("CHLORINE|\\bCL2\\b|كلور", "Cl2"),
           ("NATURAL ?GAS|FUEL ?GAS|غاز طبيعي|غاز وقود", "Natural gas"))
_TAG_RX = re.compile(r"\b[A-Z]{1,4}-? ?\d{1,5}(?:[A-Z](?:/[A-Z])*)?\b")


def read_label(texts, box) -> tuple:
    """(tag, fluid or None, "" = not hazardous, words) written in or next to (1.5 m) a drawn item. ``texts``: [(text, x, y, ...)]."""
    x0, y0, x1, y1 = box
    near = []
    for t in texts:
        d = math.hypot(max(x0 - t[1], t[1] - x1, 0), max(y0 - t[2], t[2] - y1, 0))
        if d <= 1.5:
            near.append((d, str(t[0])))
    tag, fluid, said = "", None, ""
    for _d, t in sorted(near):
        m = _TAG_RX.search(t.upper())
        if m and not tag and not re.match(r"(DN|EL|NPS|PN|H|R|Z|TOS|BOP|CL|REV)[- ]?\d", m.group(0)):
            tag = m.group(0).replace(" ", "")
        if fluid is None:
            for rx, f in SERVICE:
                if re.search(rx, t, re.I):
                    fluid, said = f, t
                    break
    return tag, fluid, said


def _equipment_from(items, roles: dict, proc: ProcessData) -> list:
    """[(Equipment, item)] of the drawn / recognised items that hold the process fluid. Buildings, structures and shapes
    on layers without a role are no hazard sources."""
    out = []
    for it in items:
        role, key = roles.get(it.layer, "auto"), it.asset if it.kind == "asset" else ""
        if it.kind in ("pipe", "run", "valve") or not it.include:
            continue
        if it.kind != "asset":
            if not (it.cls in ("vessel", "equipment") and (role == "equipment" or it.cls == "vessel" or not it.layer)):
                continue
            key = it.rec_type or {"sphere": "sphere_tank", "vcyl": "tank" if it.r >= 1.5 else "vessel_v"}.get(it.kind, "box")
        if key not in EQ_TYPE:
            continue
        P = it.footprint()
        xs, ys = [q[0] for q in P], [q[1] for q in P]
        z0, z1 = it.zrange()
        tank = key == "tank"
        out.append((Equipment(
            tag=it.name or it.id, eq_type=EQ_TYPE[key], fluid=proc.fluid, pressure_psig=0.0 if tank else round(proc.psig, 1),
            temp_c=proc.temp_c, h2s_ppm=proc.h2s_ppm, tox_gas=proc.tox_gas, x=round(min(xs), 2), y=round(min(ys), 2),
            length=round(max(xs) - min(xs), 2), width=round(max(ys) - min(ys), 2), elevation=round(z0, 2),
            height=round(z1 - z0, 2), solid=False,
            notes="auto from CAD: outline of the drawing" + (", type not known - check" if key in ("box", "poly_solid") else "")
                  + (", atmospheric pressure assumed" if tank else "")), it))
    box = lambda e: (e.x, e.y, e.x + e.length, e.y + e.width)  # noqa: E731
    inside = lambda a, b: a[0] >= b[0] - .01 and a[1] >= b[1] - .01 and a[2] <= b[2] + .01 and a[3] <= b[3] + .01  # noqa: E731
    return [(e, it) for i, (e, it) in enumerate(out)
            if not any(j != i and inside(box(e), box(o)) and (j < i or not inside(box(o), box(e)))
                       for j, (o, _i) in enumerate(out))]  # a detail inside an outline (motor on its skid) is part of it


def _clusters(boxes: list, gap: float) -> list:
    """Bounding boxes of the groups of boxes that are closer to each other than ``gap``."""
    g = [tuple(b) for b in boxes]
    again = True
    while again:
        again = False
        for i in range(len(g)):
            for j in range(i + 1, len(g)):
                a, b = g[i], g[j]
                if math.hypot(max(0, a[0] - b[2], b[0] - a[2]), max(0, a[1] - b[3], b[1] - a[3])) <= gap:
                    g[i] = (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))
                    del g[j]
                    again = True
                    break
            if again:
                break
    return g


def levels_of(idx, st):
    """Heights of the lines of the plot window, None for a drawing that is flat at Z = 0."""
    from .cad_convert import _visible_ids
    from .levels import Levels
    if not idx.has_z:
        return None
    skip = {str(l).lower() for l in st.skip_layers or ()}
    return Levels(idx, st, _visible_ids(idx, skip, st.window), skip)


def auto_from_cad(project, proc: ProcessData, items=(), roles: dict | None = None, keep_pipes: bool = False,
                  texts=(), areas=()) -> AutoResult:
    """``items``: what was traced in the drawing or recognised in it (cad_convert.Item); ``roles``: layer -> role;
    ``keep_pipes``: the pipe runs of the study came from the traced model, do not look for them again; ``texts``: [(text, x, y,
    ...)] and ``areas``: cad_convert.drawn_areas, both in local metres. Every guess is written down as an assumption."""
    from . import model3d as M3
    from . import piping as PP
    res = AutoResult()
    said, areas = [t for t in texts], [a for a in areas]
    st = CadSettings.from_dict(project.cad)
    if not st.source:
        raise ValueError("No CAD drawing loaded.")
    doc = get_index(st.source).doc
    if keep_pipes:
        rec = PP.recognise(doc, st) if not project.leak_sources else None
    else:
        rec = PP.recognise(doc, st)
        M3.from_recognition(project, rec, levels=levels_of(get_index(st.source), st))
    detected = [x for x in project.pipe_runs if x.source.startswith("detected")]  # same order as rec.runs
    layer_of = {pr.id: r.layer for r, pr in zip(rec.runs if rec else [], detected)}
    win = _window_local(project)
    res.runs_excluded = 0 if keep_pipes else _flag_suspects(project, win, layer_of)
    if not any(r.include for r in project.pipe_runs):
        od = next((k for k, v in PP.NPS_OD.items() if v == proc.single_line_nps), 0.1143)
        n = _single_line_runs(project, od, proc.single_line_nps, roles)
        if n:
            res.single_line = True
            res.notes.append(f"No double-line pipes found: {n} single-line segments on piping layers were used with "
                             f"{proc.single_line_nps} OD and 1.0 m elevation - check sizes and elevations.")
    res.runs = sum(1 for r in project.pipe_runs if r.include)
    res.fittings = len(project.fittings)
    # leak-source proposals, only from included runs
    inc = (rec.runs if keep_pipes else [r for r, pr in zip(rec.runs, detected) if pr.include]) if rec else []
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
    boxes = []
    drawn = _equipment_from(items, roles or {}, proc)
    if inc_runs or drawn:
        project.equipment[:] = [e for e in project.equipment if not e.notes.startswith("auto from CAD")]
    if inc_runs:
        net0 = main_network(inc_runs)
        xs = [v for r in net0 for v in (r.x1, r.x2)]
        ys = [v for r in net0 for v in (r.y1, r.y2)]
        boxes.append((min(xs), min(ys), max(xs), max(ys)))
        top = max(max(r.z1, r.z2) + r.od / 2 for r in net0)
        project.equipment.append(Equipment(
            tag="PIPING", eq_type="Piping manifold", fluid=proc.fluid, pressure_psig=round(proc.psig, 1),
            temp_c=proc.temp_c, h2s_ppm=proc.h2s_ppm, tox_gas=proc.tox_gas, x=min(xs), y=min(ys),
            length=max(xs) - min(xs) or 0.5, width=max(ys) - min(ys) or 0.5, height=round(top, 2), solid=False,
            notes="auto from CAD: piping footprint (for hazard ranking; the pipes themselves are the obstructions)"))
        for r in inc_runs:
            if _is_barrel(r, inc_runs):
                project.equipment.append(Equipment(
                    tag=f"TRAP-{len(project.equipment):02d}", eq_type="Pig launcher/receiver", fluid=proc.fluid,
                    pressure_psig=round(proc.psig, 1), temp_c=proc.temp_c, h2s_ppm=proc.h2s_ppm, tox_gas=proc.tox_gas,
                    x=min(r.x1, r.x2) - r.od / 2, y=min(r.y1, r.y2) - r.od / 2,
                    length=abs(r.x2 - r.x1) + r.od, width=abs(r.y2 - r.y1) + r.od,
                    elevation=max(0.0, r.z1 - r.od / 2), height=r.od,
                    notes=f"auto from CAD: large-bore run {r.nps} (pig trap / barrel?) - check type"))
    guess: list = []
    for e, it in drawn:
        tag, fluid, words = read_label(said, (e.x, e.y, e.x + e.length, e.y + e.width))
        if fluid == "":
            res.notes.append(f"{tag or e.tag}: '{words}' on the drawing - no flammable or toxic content, kept as an obstruction only.")
            continue
        if tag and not any(q.tag == tag for q in project.equipment):
            e.tag = tag
        if fluid and fluid != proc.fluid and (fp := F.get(project, fluid)):
            e.fluid, (e.flash_point_c, e.nbp_c) = fluid, F.FP_NBP.get(fluid, (None, None))
            if not F.FP_NBP.get(proc.fluid) or not fp.toxic:
                e.h2s_ppm = proc.h2s_ppm if proc.tox_gas == "H2S" else 0.0
            guess.append(f"{e.tag}: service '{fluid}' read from the text '{words}'; its pressure and temperature are still the common values.")
        if "type not known" in e.notes:
            guess.append(f"{e.tag}: type taken as '{e.eq_type}' from a plain outline.")
        if "atmospheric" in e.notes:
            guess.append(f"{e.tag}: round outline taken as an atmospheric storage tank (0 barg).")
        if "default" in (it.note or "") or not it.note:
            guess.append(f"{e.tag}: height {e.height:g} m is a default, the drawing gives none.")
        project.equipment.append(e)
        boxes.append((e.x, e.y, e.x + e.length, e.y + e.width))
    res.equipment = sum(1 for e in project.equipment if e.notes.startswith("auto from CAD"))
    # zones: one set per group of equipment (units further than 10 m apart are different zones)
    if proc.create_zones and boxes and (proc.replace_zones or not project.zones):
        if proc.replace_zones:
            project.zones.clear()
            project.null_zones.clear()
        buf = project.philosophy.graded_buffer_m
        fp = F.get(project, proc.fluid)
        toxic = bool(fp and fp.toxic or proc.h2s_ppm >= 100)
        mid = lambda b: ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)  # noqa: E731
        for a in (a for a in areas if a["kind"] == "zone"):  # the areas the drawing itself defines come first
            b = a["box"]
            held = [q for q in boxes if b[0] <= mid(q)[0] <= b[2] and b[1] <= mid(q)[1] <= b[3]]
            if held:
                _zones_around(project, proc, b, None, f" - {a['name']}", toxic, res, "equipment")
                boxes = [q for q in boxes if q not in held]
                res.notes.append(f"Zone '{a['name']}' taken from layer '{a['layer']}'" + ("." if a["rect"] else ": its box, the outline is not a rectangle."))
        for k, (x0, y0, x1, y1) in enumerate(_clusters(boxes, 10.0)):
            full = sum((b[2] - b[0] + 2 * buf) * (b[3] - b[1] + 2 * buf) for b in boxes if x0 <= b[0] and b[2] <= x1 and y0 <= b[1] and b[3] <= y1)
            mode = "zone" if full >= 0.5 * (x1 - x0 + 2 * buf) * (y1 - y0 + 2 * buf) else "equipment"  # EGPC 8.2.2.1
            _zones_around(project, proc, (x0 - buf, y0 - buf, x1 + buf, y1 + buf), win, f" {k + 1}" if k else "", toxic, res, mode)
        for a in (a for a in areas if a["kind"] == "null"):
            b = a["box"]
            for z in [z for z in project.zones if z.description == "auto from CAD"]:
                x0, y0, x1, y1 = max(b[0], z.x0), max(b[1], z.y0), min(b[2], z.x1), min(b[3], z.y1)
                if x1 - x0 > .1 and y1 - y0 > .1:
                    project.null_zones.append(NullZone(name=a["name"], parent_id=z.id, x0=x0, y0=y0, z0=z.floor_z, x1=x1, y1=y1, z1=z.ceiling_z,
                                                       reason=f"excluded on the drawing (layer '{a['layer']}')"))
                    guess.append(f"Null-zone '{a['name']}' in {z.name} comes from the drawing: confirm that no release can start in it.")
        res.zones = [z.name for z in project.zones if z.description == "auto from CAD"]
    elif project.zones and proc.create_zones:
        res.notes.append("Zones already exist and were kept (tick 'replace' to rebuild them from the drawing).")
    if res.equipment or res.runs:
        guess.insert(0, f"All items have {proc.fluid} at {proc.pressure:g} {proc.pressure_unit}, {proc.temp_c:g} degC unless their text says "
                        f"otherwise. People: {proc.occupancy}, ignition: {proc.ignition}, congestion: {proc.congestion} in every zone.")
        if not any(s.confirmed for s in project.leak_sources):
            guess.append("No confirmed leak source: flanges, seals and small-bore connections have to be marked on the plan.")
        elif res.leaks and proc.confirm_leaks:
            guess.append(f"{res.leaks} leak sources found by the program were accepted together, not one by one.")
    pre = "From the drawing - "
    project.assumptions = [a for a in project.assumptions if not a.startswith(pre)] + [pre + g for g in guess]
    res.assumptions = len(guess)
    return res


def _zones_around(project, proc, box, win, suffix, toxic, res, mode):
    x0, y0, x1, y1 = box
    if win:
        x0, y0, x1, y1 = max(x0, win[0]), max(y0, win[1]), min(x1, win[2]), min(y1, win[3])
    if x1 - x0 < 0.5 or y1 - y0 < 0.5:
        return
    r1 = lambda v: round(v, 1)  # noqa: E731

    def zone(name, hazard):
        return Zone(name=name + suffix, description="auto from CAD", x0=r1(x0), y0=r1(y0), x1=r1(x1), y1=r1(y1), floor_z=0.0,
                    ceiling_z=6.0, occupancy=proc.occupancy, ignition=proc.ignition, congestion=proc.congestion,
                    hazards=hazard, graded_mode=mode)
    fz, gz = zone("Fire Zone", "fire"), zone("Gas Zone", "gas")
    for e in project.equipment:
        if e.notes.startswith("auto from CAD") and x0 <= e.x + e.length / 2 <= x1 and y0 <= e.y + e.width / 2 <= y1:
            e.zone_id = fz.id
    project.zones += [fz, gz]
    vf, vg = ZR.fire_vertical(project, fz), ZR.gas_vertical(project, gz)
    fz.floor_z, fz.ceiling_z = vf.z0, vf.z1
    gz.floor_z, gz.ceiling_z = vg.z0, max(vg.z1, vg.z0 + 0.5)
    if toxic:
        tz = zone("Toxic Zone", "toxic")
        tz.floor_z, tz.ceiling_z = gz.floor_z, gz.ceiling_z
        project.zones.append(tz)
    for why in (vf.why_en, vg.why_en):
        if why not in res.notes:
            res.notes.append(why)
