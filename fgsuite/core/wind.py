"""Release source x wind: does the layout notice the design cloud when the wind has carried it off its source?

ISA-TR84.00.07 B.4.2 and Annex D.3 count release outcomes per wind direction, B.5.2 (items 5, 6, 8, 9, 12) wants the first layout to follow
the prevailing wind and still to hold in low wind; EGPC-PSM-GL-017 8.2.3 lists release location, release direction, wind and hole size. Here
the outcome is a geometric screening and no dispersion model: the cloud keeps the design size of the zone. In calm it stands round its source
(or in front of a directed opening); in wind its upwind edge is at the source, so its centre is half a cloud downwind. The coverage target of
the study stays the volumetric one; this figure stands beside it, or has to reach the target too when the engineer says so."""
from __future__ import annotations

import math

import numpy as np

from .coverage import detector_mask, graded_buffer, release_points, release_wanted, zone_detectors_for
from .design_basis import zone_basis
from .model import Project, Zone
from .occlusion import project_solids

DIRS = ("N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW")
CALM = 10.0        # % of the time without a wind that carries the cloud, when nobody has said it: an assumption, low wind must be in (B.5.2)
USES = ("place", "target", "off")
ITEM_Z = 1.5       # m over the foot of an item: its seals, nozzles and drains


def settings(project: Project) -> dict:
    """{"use", "calm" (share), "north" (deg clockwise from +Y), "rose" (16 shares, the direction the wind comes FROM, sum + calm = 1),
    "given": the engineer entered a direction}. Figures are % of all the time; directions without one share what is left evenly."""
    w = project.philosophy.wind or {}

    def num(v, d=0.0):
        try:
            return float(v) if math.isfinite(float(v)) else d
        except (TypeError, ValueError):
            return d
    calm = min(max(num(w.get("calm"), CALM), 0.0), 100.0) / 100
    said = {k: max(num(v), 0.0) for k, v in (w.get("rose") or {}).items() if k in DIRS and num(v, -1) >= 0}
    tot, free = sum(said.values()), [k for k in DIRS if k not in said]
    if tot <= 0 and (not free or calm >= 1):
        said, tot, free = {}, 0.0, list(DIRS)
    rose = {k: v for k, v in said.items()} | {k: max(100.0 * (1 - calm) - tot, 0.0) / len(free) for k in free}
    s = sum(rose.values()) or 1.0
    return {"use": w.get("use") if w.get("use") in USES else "place", "calm": calm, "north": num(w.get("north")), "given": tot > 0,
            "rose": np.array([rose[k] / s * (1 - calm) for k in DIRS])}


def wanted(project: Project, zone: Zone, hazard: str) -> bool:
    """Wind counts for this hazard: gas looked for at its sources in the open air, and toxic gas once the engineer has entered the wind."""
    s = settings(project)
    if s["use"] == "off" or zone.indoor or not zone.covers(hazard):
        return False
    return release_wanted(project, zone, "gas") if hazard == "gas" else hazard == "toxic" and project.philosophy.toxic_philosophy == "release" and s["given"]


def outcomes(project: Project, zone: Zone, hazard: str) -> tuple:
    """(centres of the cloud, weights that add up to 1, [(source, wind or "calm")]) of every source of the zone in every wind."""
    if not wanted(project, zone, hazard) or not (src := release_points(project, zone, hazard)):
        return np.zeros((0, 3)), np.zeros(0), []
    s, b = settings(project), zone_basis(project, zone)
    R = (b.toxic_cloud_m if hazard == "toxic" else b.gas_cloud_m) / 2
    lk = {(q.x, q.y, q.z): q for q in project.zone_leak_sources(zone.id)}
    P, W, who = [], [], []
    for name, kind, q in src:
        row = lk.get(q[:3]) if kind == "leak" else None
        rate = max(float(getattr(row, "rate", 1.0) or 0.0), 0.0) if row is not None else 1.0
        mid, half = np.array([(q[0] + q[3]) / 2, (q[1] + q[4]) / 2]), np.array([(q[3] - q[0]) / 2, (q[4] - q[1]) / 2])
        z = (q[2] + q[5]) / 2 if kind != "item" else min((q[2] + q[5]) / 2, q[2] + ITEM_Z)
        z = min(max(z, zone.floor_z), zone.ceiling_z)

        def leave(u):                                 # where a line from the middle leaves the item: a joint is nearly a point
            t = min([h / abs(v) for h, v in zip(half, u) if abs(v) > 1e-9] or [0.0])
            return mid + u * t
        aim = getattr(row, "aim", None)
        if aim is not None:                           # a vent, a drain, a closure: in calm the jet itself carries the cloud
            u = np.array([math.cos(math.radians(aim)), math.sin(math.radians(aim))])
            calm = [leave(u) + R * u]
        elif kind == "item":                          # its seals and nozzles may be on any side
            calm = [leave(np.array(u, float)) for u in ((1, 0), (-1, 0), (0, 1), (0, -1))]
        else:
            calm = [mid]
        for c in calm:
            P.append((*c, z))
            W.append(rate * s["calm"] / len(calm))
            who.append((name, "calm"))
        for i, k in enumerate(DIRS):
            a = math.radians(90 - (22.5 * i + s["north"]) + 180)       # it comes from k and blows the other way
            u = np.array([math.cos(a), math.sin(a)])
            P.append((*(leave(u) + R * u), z))
            W.append(rate * s["rose"][i])
            who.append((name, k))
    w = np.array(W, float)
    return np.array(P, float), w / w.sum() if w.sum() > 0 else np.full(len(w), 1 / len(w)), who


def coverage(project: Project, zone: Zone, hazard: str, dets: list | None = None) -> dict | None:
    """Share of the outcomes that one and two detectors notice, per source and per wind; None where wind does not count."""
    pts, w, who = outcomes(project, zone, hazard)
    if not len(pts):
        return None
    solids, b, cn = project_solids(project), zone_basis(project, zone), np.zeros(len(pts), int)
    for d in zone_detectors_for(project, zone, hazard) if dets is None else dets:
        cn += detector_mask(project, zone, d, hazard, pts, solids, b)
    s, k = settings(project), 2 if project.philosophy.two_oo_n() else 1

    def share(i, need):
        m = np.array([q[i] for q in who], object)
        return {v: float(w[(m == v) & (cn >= need)].sum() / w[m == v].sum()) for v in dict.fromkeys(m) if w[m == v].sum() > 0}
    one, two = float(w[cn >= 1].sum()), float(w[cn >= 2].sum())
    return {"one": one, "two": two, "achieved": two if k == 2 else one, "k": k, "use": s["use"], "given": s["given"], "calm": s["calm"], "n": len(pts), "dirs": list(DIRS), "rose": [float(v) for v in s["rose"]],
            "places": [[round(float(q[0]), 2), round(float(q[1]), 2), int(c), v[0], v[1]] for q, c, v, m in zip(pts, cn, who, w) if m > 0],
            "by_wind": share(1, k), "by_source": share(0, k), "by_source_one": share(0, 1)}


_PIECES: dict = {}     # the last ones: the same places are asked for again and again while a detector is moved


def pieces(project: Project, zone: Zone, hazard: str, pts) -> list:
    """The graded volume of a zone in its separate pieces: sources whose graded boxes touch belong together (EGPC 8.2.2.1: divide the volume where the
    release places are not spread evenly). [(names, box, which of ``pts`` lie in it)]; [] when the volume is not graded by its sources."""
    buf = graded_buffer(project, zone)
    lo, hi = np.array([zone.x0, zone.y0, zone.floor_z]), np.array([zone.x1, zone.y1, zone.ceiling_z])
    B = [(n, np.concatenate([np.maximum(np.array(q[:3]) - buf, lo), np.minimum(np.array(q[3:]) + buf, hi)])) for n, _k, q in release_points(project, zone, hazard)] \
        if release_wanted(project, zone, hazard) else []
    B = [q for q in B if (q[1][3:] > q[1][:3]).all()]
    if not B:
        return []
    key = (len(pts), pts[0].tobytes(), pts[-1].tobytes(), float(pts.sum()), tuple((n, b.tobytes()) for n, b in B)) if len(pts) else None
    if key in _PIECES:
        return [(n, b, m.copy()) for n, b, m in _PIECES[key]]
    left, out = list(range(len(B))), []
    while left:
        grp, todo = [], [left.pop(0)]
        while todo:
            i = todo.pop()
            grp.append(i)
            near = [j for j in left if (np.maximum(B[i][1][:3], B[j][1][:3]) < np.minimum(B[i][1][3:], B[j][1][3:])).all()]
            left = [j for j in left if j not in near]
            todo += near
        m = np.zeros(len(pts), bool)
        for i in grp:
            m |= ((pts >= B[i][1][:3] - 1e-9) & (pts <= B[i][1][3:] + 1e-9)).all(axis=1)
        bx = np.array([B[i][1] for i in grp])
        out.append(([B[i][0] for i in sorted(grp)], [*map(float, bx[:, :3].min(0)), *map(float, bx[:, 3:].max(0))], m))
    while len(_PIECES) > 7:
        _PIECES.pop(next(iter(_PIECES)), None)
    if key:
        _PIECES[key] = [(n, b, m.copy()) for n, b, m in out]
    return out


def sub_zones(project: Project, zone: Zone, hazard: str, cr) -> list:
    """[{"names", "box", "n", "one", "two", "achieved"}] of the pieces of a zone: its average cannot hide one with a gap."""
    out, k = [], 2 if project.philosophy.two_oo_n() else 1
    for names, box, m in pieces(project, zone, hazard, cr.grid.pts):
        m &= cr.grid.graded
        if m.any():
            one, two = float((cr.counts[m] >= 1).mean()), float((cr.counts[m] >= 2).mean())
            out.append({"names": names, "box": box, "n": int(m.sum()), "one": one, "two": two, "achieved": two if k == 2 else one})
    return out


def grid_check(project: Project, zone: Zone, hazard: str) -> dict:
    """The step of the calculation against what it has to resolve: four steps across the cloud (not for fire) and two across the graded distance."""
    b, buf = zone_basis(project, zone), graded_buffer(project, zone)
    step = project.grid_res_m if project.grid_res_m and project.grid_res_m > 0 else 1.0
    lim = [] if hazard == "fire" else [(b.toxic_cloud_m if hazard == "toxic" else b.gas_cloud_m) / 4]
    if zone.graded_mode != "zone" and buf > 0:
        lim.append(buf / 2)
    most = min(lim or [1.0])
    return {"step": step, "most": round(max(most, .1), 2), "ok": step <= most + 1e-6}


def factors(project: Project, zone: Zone, hazard: str, cr=None) -> list:
    """What decides the number and the places of the detectors of a zone: [{"en", "ar", "value_en", "value_ar", "ref"}]."""
    from . import refdata as R
    from .coverage import WELDED, graded_words, rated_equipment, set_point
    from .placement import mount_height
    from .ranking import determine_phase, rank_zone
    ph, b, r, fire = project.philosophy, zone_basis(project, zone), rank_zone(project, zone)[hazard], hazard == "fire"
    src = release_points(project, zone, hazard)
    rel = release_wanted(project, zone, hazard) and bool(src)
    cloud, s = b.toxic_cloud_m if hazard == "toxic" else b.gas_cloud_m, settings(project)
    n_dir = sum(1 for q in project.zone_leak_sources(zone.id) if q.aim is not None)
    weld = sum(1 for e in project.zone_equipment(zone.id) if e.eq_type == WELDED)
    legs = sum(1 for q in project.pipe_runs if q.include and max(min(q.x1, q.x2), zone.x0) <= min(max(q.x1, q.x2), zone.x1) and max(min(q.y1, q.y2), zone.y0) <= min(max(q.y1, q.y2), zone.y1))
    nulls, g, left = project.zone_null_zones(zone.id), grid_check(project, zone, hazard), rated_equipment(project, zone, hazard)[1]
    out = []

    def add(en, ar, ven, var, ref):
        out.append({"en": en, "ar": ar, "value_en": ven, "value_ar": var, "ref": ref})
    whole = zone.graded_mode == "zone"
    add("Release sources", "مصادر التسريب", f"{len(src)}: {', '.join(q[0] for q in src[:6])}{' ...' if len(src) > 6 else ''}" if src else "none known: the volume round all equipment is graded",
        f"{len(src)}: {'، '.join(q[0] for q in src[:6])}{' ...' if len(src) > 6 else ''}" if src else "مفيش مصدر معروف: بيتحسب الحجم حوالين كل المعدات", "ISA A.1, B.5.1 (3); EGPC Annex C (a)" if fire else "ISA 4.4, B.5.2; EGPC Table B2")
    add("Graded volume", "الحجم المحسوب", graded_words(project, zone, hazard),
        f"{len(src)} مصدر + {graded_buffer(project, zone):g} م" if rel else "المنطقة كلها" if whole else f"المعدات والمواسير + {graded_buffer(project, zone):g} م", "EGPC 8.2.2.1; ISA B.5.1 (7), D.2" if fire else "EGPC 8.2.2.1")
    if weld or legs:
        ven, var = (f"{legs} leg{'s' if legs > 1 else ''}", f"{legs} وصلة") if legs else (f"{weld} segment{'s' if weld > 1 else ''}", f"{weld} قطعة")
        add("Welded pipe", "المواسير الملحومة", f"{ven}: " + ("ranked, but no source: not graded" if rel else "graded with the zone" if whole else "graded with the rest"),
            f"{var}: " + ("داخلة في تصنيف الخطورة، بس مش مصدر فمش محسوبة في الحجم" if rel else "محسوبة مع المنطقة" if whole else "محسوبة مع الباقي"), "ISA A.1 (lowest likelihood, 1), B.5.1 (3, 4); EGPC Annex C" if fire else "ISA B.5.2; EGPC Annex C")
    if left:
        add("No target of their own", "من غير هدف خاص بيها", f"{len(left)} not graded: {', '.join(e.tag for e in left[:6])}{' ...' if len(left) > 6 else ''}", f"{len(left)} مش محسوبة: {'، '.join(e.tag for e in left[:6])}{' ...' if len(left) > 6 else ''}", "ISA A.8, D.2; EGPC Annex C step 8")
    if fire:
        phases = {determine_phase(e, project.info.ambient_c)[0] for e in rated_equipment(project, zone, "fire")[0]}
        if phases & {"stable_liquid", "volatile_liquid"}:
            add("Fuel", "الوقود", "liquid: the pool under a source is graded down to the floor of the zone" if rel else "liquid", "سايل: البركة تحت المصدر محسوبة لحد أرضية المنطقة" if rel else "سايل", "ISA B.5.1 (5, 9)")
        add("Design fire", "الحريق التصميمي", f"{b.fire_rho_kw:g} kW, grade {r.grade}: range x{b.fire_range_factor:.2f} of the tested one", f"{b.fire_rho_kw:g} kW، درجة {r.grade}: المدى ×{b.fire_range_factor:.2f} من المختبر", "ISA Table 5; EGPC 8.3.1")
        add("Range and view", "المدى ومجال الرؤية", "cone of each detector, shorter towards its edge, cut by what stands in the way", "مخروط كل كاشف، بيقصر ناحية الحرف، وبيتقطع بأي حاجة في السكة", "ISA B.2.2; EGPC 8.1")
        add("Wind", "الريح", "not in the figure: check the places against the prevailing wind (smoke, spray, tilted flame)", "مش داخلة في الرقم: راجع الأماكن مع الريح السايدة (دخان، رذاذ، لهب مايل)", "ISA B.5.1 (13)")
    else:
        if src:
            add("Form of the release", "شكل التسريب", f"{n_dir} with a direction, {len(src) - n_dir} to all sides", f"{n_dir} ليه اتجاه، {len(src) - n_dir} لكل الجهات", "EGPC 8.2.3; ISA B.4.2")
        con = R.CONGESTION[zone.congestion]
        add("Cloud to detect", "السحابة المطلوب كشفها", f"{cloud:g} m" + ("" if zone.gas_cloud_m and hazard == "gas" or hazard == "toxic" else f" ({con[1]})"), f"{cloud:g} م", "ISA Table 6; EGPC 8.2.2.1" if hazard == "gas" else "ISA 4.6.3, A.8.3")
        mh = mount_height(project, zone, hazard)
        add("Gas density and height", "كثافة الغاز والارتفاع", f"{mh[0]:g} m: {mh[1]}", f"{mh[0]:g} م", "ISA B.5.2 (12)")
        if zone.indoor:
            add("Air movement", "حركة الهوا", "Closed room: ventilation decides, not the wind; the whole room is mapped", "مكان مقفول: التهوية هي اللي بتحكم مش الريح، والأوضة كلها محسوبة", "ISA B.5.2 (9)")
        elif wanted(project, zone, hazard):
            top = sorted(range(16), key=lambda i: -s["rose"][i])[:2]
            add("Wind", "الريح", (f"mostly from {DIRS[top[0]]} ({s['rose'][top[0]]:.0%})" if s["given"] else "direction not entered: all directions alike") + f", calm {s['calm']:.0%}; "
                + ("has to reach the target too" if s["use"] == "target" else "decides the places, not the number"),
                (f"أغلبها من {DIRS[top[0]]} ({s['rose'][top[0]]:.0%})" if s["given"] else "الاتجاه مش متدخّل: كل الاتجاهات زي بعض") + f"، سكون {s['calm']:.0%}؛ "
                + ("لازم توصل للهدف هي كمان" if s["use"] == "target" else "بتحدد الأماكن مش العدد"), "ISA B.4.2, B.5.2 (9), D.3; EGPC 8.2.3")
    add("Voting", "التصويت", f"{ph.target_voting()} ({'confirmed, for the action' if ph.two_oo_n() else 'one detector is enough'})", ph.target_voting(), "ISA B.2.1; EGPC 8.3.1" if fire else "ISA B.3.1; EGPC 8.3.1")
    add("Target", "الهدف", f"{r.target_text}, grade {r.grade}", f"{r.target_text}، درجة {r.grade}", "ISA A.8; EGPC Annex C")
    sp = [] if fire else sorted({round(set_point(project, d)[0], 3) for d in zone_detectors_for(project, zone, hazard) if d.kind != "opgd"})
    if sp:
        unit = "ppm" if hazard == "toxic" else "% LEL"
        add("Set point", "حد الإنذار", f"{', '.join(f'{v:g}' for v in sp)} {unit}", f"{', '.join(f'{v:g}' for v in sp)} {unit}", "EGPC Table A2; ISA B.3.1")
    add("Null zones", "المناطق المستثناة", f"{len(nulls)}" + (" cut out" if nulls else ""), f"{len(nulls)}", "EGPC definitions: graded volume")
    add("Grid", "الشبكة", f"{g['step']:g} m" + ("" if g["ok"] else f": too coarse, at most {g['most']:g} m"), f"{g['step']:g} م" + ("" if g["ok"] else f": واسعة، أقصى حاجة {g['most']:g} م"), "Resolution rule of the suite: " + ("" if fire else "a quarter of the cloud, ") + "half the graded distance")
    return out
