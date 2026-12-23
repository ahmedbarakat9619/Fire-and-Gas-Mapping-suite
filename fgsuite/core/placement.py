"""Detector choice and mounting rules shared by the pages, the optimiser and the checks: which technology answers to the
fluids of a zone, how high it is mounted, and where the biggest uncovered spot of a layout is (EGPC §8.2-8.3, Annex A;
ISA-TR84.00.07 B.5)."""
from __future__ import annotations

import numpy as np

from . import fluids as F
from . import refdata as R
from .model import Detector, Project, Zone

KIND = {"fire": "flame", "gas": "point_gas", "toxic": "toxic"}


def toxic_gases(project: Project, zone: Zone) -> list[str]:
    """Toxic components of the zone, the worst (highest concentration / IDLH) first."""
    best: dict[str, float] = {}
    for e in project.zone_equipment(zone.id):
        g = e.tox_gas or "H2S"
        if e.h2s_ppm > 0 and g in R.TOXIC_GASES:
            best[g] = max(best.get(g, 0.0), e.h2s_ppm / R.TOXIC_GASES[g][0])
    return sorted(best, key=lambda k: -best[k])


def best_model(project: Project, zone: Zone, hazard: str) -> str:
    fl = F.zone_fluids(project, zone)
    if hazard == "fire":
        own = project.philosophy.flame_model
        own = own if own in R.FLAME_DETECTOR_LIBRARY else R.DEFAULT_FLAME
        no_co2 = [f for f in fl if F.hydrogen_like(f)]
        if any(f.name.lower() != "hydrogen" for f in no_co2) or no_co2 and not R.FLAME_DETECTOR_LIBRARY[own].get("h2"):
            return "Multi-spectrum IR (hydrogen)"         # ammonia, H2S: not among the fuels the usual heads were tested with
        return own
    if hazard == "gas":
        burn = [f for f in fl if F.flammable(f)]
        if burn and all(f.name == "Hydrogen" for f in burn):
            return "Catalytic bead (pellistor)"
        return "Point IR (catalytic-free)" if all(f.ir_detectable for f in burn) else "Catalytic bead (pellistor)"
    gas = (toxic_gases(project, zone) or ["H2S"])[0]
    return next((k for k, v in R.GAS_DETECTOR_LIBRARY.items() if v["kind"] == "toxic" and v.get("gas") == gas),
                "Electrochemical H2S")


def unsuitable(project: Project, zone: Zone, d: Detector) -> tuple[str, str] | None:
    """Why this detector cannot do its job on the fluids of the zone (en, ar), None = fine."""
    fl = F.zone_fluids(project, zone)
    if d.kind == "flame":
        h2 = [f.name for f in fl if F.hydrogen_like(f)]
        lib = R.FLAME_DETECTOR_LIBRARY.get(d.model, {})
        if h2 and "IR" in d.model and not lib.get("h2") and not d.model.startswith("UV"):
            return (f"{d.tag}: a hydrocarbon IR flame head does not answer to a {h2[0]} flame - choose a hydrogen model (EGPC A.1)",
                    f"{d.tag}: كاشف اللهب IR للهيدروكربونات مش بيشوف لهب {h2[0]} — اختار موديل الهيدروجين (EGPC A.1)")
    elif d.kind in ("point_gas", "opgd"):
        blind = [f.name for f in fl if F.flammable(f) and not f.ir_detectable]
        if blind and (" IR" in d.model or "laser" in d.model.lower()):
            return (f"{d.tag}: infrared does not detect {', '.join(blind)} - use a catalytic / gas-specific head (EGPC A.1, A.3)",
                    f"{d.tag}: الأشعة تحت الحمراء مش بتكتشف {', '.join(blind)} — استخدم Catalytic أو كاشف مخصص (EGPC A.1, A.3)")
    elif d.kind == "toxic":
        have = R.GAS_DETECTOR_LIBRARY.get(d.model, {}).get("gas")
        need = toxic_gases(project, zone)
        if have and need and have not in need:
            return (f"{d.tag}: sensor for {have}, but the toxic gas of the zone is {', '.join(need)} (EGPC A.4)",
                    f"{d.tag}: الحساس لغاز {have} والغاز السام في المنطقة {', '.join(need)} (EGPC A.4)")
    return None


def mount_height(project: Project, zone: Zone, hazard: str) -> tuple[float, str, str]:
    """Starting height of a new detector (z in plant metres) and why."""
    z0, z1 = zone.floor_z, max(zone.ceiling_z, zone.floor_z + 0.5)
    eqs = project.zone_equipment(zone.id)
    src = [s.z for s in project.zone_leak_sources(zone.id)] or [e.elevation + e.height / 2 for e in eqs]
    r = lambda v: round(min(max(v, z0 + 0.3), max(z1, z0 + 0.3)), 1)  # noqa: E731
    if hazard == "fire":
        top = max([e.elevation + e.height for e in eqs] or [z0 + 2.0])
        h = round(min(max(top + 1.0, z0 + 3.0), z0 + 6.0), 1)
        if zone.indoor:
            h = round(min(h, z1 - 0.3), 1)
        return h, "above the equipment, looking down at it (EGPC §8.1)", "أعلى من المعدات وباصص عليها لتحت (EGPC §8.1)"
    fl = [f for f in F.zone_fluids(project, zone) if hazard != "toxic" or not F.flammable(f) or f.toxic]
    if hazard == "toxic":
        g = (toxic_gases(project, zone) or ["H2S"])[0]
        fp = F.get(project, g)
        fl = [fp] if fp else fl
    kinds = {f.buoyancy for f in fl}
    if kinds == {"heavy"}:
        return r(z0 + 0.5), "gas heavier than air: low, 0.3-0.5 m above the floor", "الغاز أثقل من الهوا: منخفض 0.3–0.5 م من الأرض"
    if "cold" in kinds and not (hazard == "toxic" and z1 - z0 <= 2.6):
        return (r(z0 + 0.5), "cold vapour of a liquid spill: low first, and a second level higher up",
                "بخار بارد من تسريب سائل: منخفض الأول، ومستوى تاني أعلى")
    if hazard == "toxic" and z1 - z0 <= 2.6:
        return (r(z0 + 1.5), "zone of people at walking level: breathing height (EGPC 8.2.2.2)",
                "منطقة تواجد أفراد على مستوى المشي: ارتفاع التنفس (EGPC 8.2.2.2)")
    if kinds == {"light"}:
        if zone.indoor:
            return r(z1 - 0.3), "gas lighter than air in a room: just under the roof", "الغاز أخف من الهوا في مكان مقفول: تحت السقف مباشرة"
        return r(max(src or [z0 + 1.5]) + 0.5), "gas lighter than air outdoors: above the leak sources", "الغاز أخف من الهوا في المفتوح: أعلى من مصادر التسريب"
    return r(sum(src) / len(src) if src else z0 + 1.5), "near-neutral or mixed gas: at the height of the leak sources", "كثافة قريبة من الهوا أو خليط: على ارتفاع مصادر التسريب"


def gap(cr, need: int) -> dict | None:
    """The middle of the biggest part of the graded volume that has fewer than ``need`` detectors, and its share."""
    miss = cr.grid.graded & (cr.counts < need)
    if not miss.any():
        return None
    pts = cr.grid.pts[miss]
    if len(pts) > 4000:
        pts = pts[:: len(pts) // 4000 + 1]
    span = float(np.ptp(cr.grid.pts[:, :2], axis=0).max())
    rad = max(2.5, span / 8)
    plan = pts[:, :2]
    probe = plan if len(plan) <= 400 else plan[:: len(plan) // 400 + 1]
    n = (((plan[None, :, :] - probe[:, None, :]) ** 2).sum(2) <= rad * rad).sum(1)
    c = probe[int(n.argmax())]
    near = pts[((plan - c) ** 2).sum(1) <= rad * rad].mean(0)
    return {"x": round(float(near[0]), 2), "y": round(float(near[1]), 2), "z": round(float(near[2]), 2),
            "share": round(float(miss.sum()) / max(int(cr.grid.graded.sum()), 1), 4)}
