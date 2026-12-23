"""Generic zone-definition rules (any fluid, any layout) with justifications.

* Gas zone vertical extent from the buoyancy of the fluids present (ISA B.5.2-12, EGPC 8.2.2.2):
    heavier than air  -> floor .. highest leak source + margin   (heavy gas slumps and spreads at grade)
    lighter than air  -> lowest leak source .. zone ceiling/roof (light gas rises / collects under roofs)
    neutral           -> full height
* Fire zone vertical extent: floor .. highest equipment/leak source + flame allowance.
* Null-zone checks: a null-zone must have a parent zone and must not contain a confirmed leak source.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from . import fluids as F
from .model import Project, Zone

DEFAULT_GAS_MARGIN = 0.1
DEFAULT_FLAME_ALLOWANCE = 1.0


@dataclass
class VerticalRule:
    z0: float
    z1: float
    basis: str  # heavy | light | neutral | fire | none
    why_en: str
    why_ar: str


def _ceil_to(v: float, step: float = 0.1) -> float:
    return round(math.ceil(v / step - 1e-9) * step, 3)


def _source_heights(project: Project, zone: Zone) -> list[float]:
    hs = [s.z for s in project.zone_leak_sources(zone.id)]
    if not hs:  # fall back to equipment tops
        hs = [e.elevation + e.height for e in project.zone_equipment(zone.id)]
    return hs


def gas_vertical(project: Project, zone: Zone, margin: float = DEFAULT_GAS_MARGIN, hazard: str = "") -> VerticalRule:
    if (hazard or zone.hazards) == "toxic":                    # people, not the cloud: where they walk, work and escape
        top = round(zone.floor_z + 2.5, 3)
        return VerticalRule(zone.floor_z, top, "people",
                            f"Toxic gas is mapped where people walk, work and escape: {zone.floor_z:g} m to {top:g} m. Platforms in regular "
                            "use need their own zone (EGPC 8.2.2.2).",
                            f"الغاز السام بيتحسب مكان ما الناس بتمشي وتشتغل وتهرب: من {zone.floor_z:g} م لـ {top:g} م. المنصات المستخدمة باستمرار "
                            "محتاجة منطقة خاصة بيها (EGPC 8.2.2.2).")
    fl = [f for f in F.zone_fluids(project, zone)]
    hs = _source_heights(project, zone)
    if not fl or not hs:
        return VerticalRule(zone.floor_z, zone.ceiling_z, "none",
                            "No fluid / leak-source data: full zone height kept.",
                            "لا توجد بيانات مائع أو مصادر تسريب: تم الإبقاء على الارتفاع الكامل للمنطقة.")
    kinds = {f.buoyancy for f in fl}
    names = ", ".join(f"{f.name} (MW {f.mw:g}, RD {f.rel_density:.2f})" for f in fl)
    if kinds == {"heavy"}:
        if not project.zone_leak_sources(zone.id) and max(hs) > zone.floor_z + 3.0:
            # no leak source marked and tall equipment: the top of a column says nothing about where heavy gas lies
            top = zone.floor_z + 3.0
            return VerticalRule(zone.floor_z, top, "heavy",
                                f"{names}: heavier than air - a release slumps and spreads at grade. No leak source is marked "
                                f"yet, so the gas zone is taken from {zone.floor_z:g} m to {top:g} m; mark the leak sources to "
                                "set it from their height (ISA B.5.2-12).",
                                f"{names}: أثقل من الهواء — التسريب ينزل وينتشر على مستوى الأرض. لسه مفيش مصادر تسريب محددة، "
                                f"فمنطقة الغاز من {zone.floor_z:g} م حتى {top:g} م؛ حدد مصادر التسريب عشان الارتفاع يتحسب منها "
                                "(ISA B.5.2-12).")
        top = _ceil_to(max(hs) + margin)
        return VerticalRule(zone.floor_z, top, "heavy",
                            f"{names}: heavier than air - a release slumps and spreads at grade. Gas zone from "
                            f"{zone.floor_z:g} m to the highest leak source ({max(hs):g} m) + {margin:g} m = {top:g} m; "
                            "detectors are mounted low (ISA B.5.2-12).",
                            f"{names}: أثقل من الهواء — التسريب ينزل وينتشر على مستوى الأرض. منطقة الغاز من "
                            f"{zone.floor_z:g} م حتى أعلى مصدر تسريب ({max(hs):g} م) + {margin:g} م = {top:g} م، "
                            "والكواشف تُركّب منخفضة (ISA B.5.2-12).")
    if "cold" in kinds:
        cold = ", ".join(f.name for f in fl if f.buoyancy == "cold")
        return VerticalRule(zone.floor_z, zone.ceiling_z, "cold",
                            f"{names}: the vapour of a {cold} spill is cold and heavier than air, spreads at grade and rises only when "
                            "it has warmed up. The full zone height is kept, with detectors low and high.",
                            f"{names}: بخار تسريب {cold} السائل بارد وأثقل من الهواء، بينتشر على الأرض الأول وبعدين يصعد لما يدفى. "
                            "الارتفاع كامل، والكواشف تحت وفوق.")
    if kinds == {"light"}:
        low = hs if project.zone_leak_sources(zone.id) else [e.elevation for e in project.zone_equipment(zone.id)]
        bot = max(zone.floor_z, math.floor(min(low) * 10) / 10)
        if not zone.indoor:  # open air: no roof to trap the gas - top of the highest item + 2 m
            tops = [e.elevation + e.height for e in project.zone_equipment(zone.id)] + hs
            top = _ceil_to(max(tops) + 2.0, 0.5)
            return VerticalRule(bot, top, "light",
                                f"{names}: lighter than air - in open air a release rises and disperses. Gas zone "
                                f"from the lowest leak source ({min(hs):g} m) to the highest equipment / source "
                                f"({max(tops):g} m) + 2 m = {top:g} m; detectors above the sources.",
                                f"{names}: أخف من الهواء — في الهواء الطلق التسريب يصعد ويتشتت. منطقة الغاز من أدنى مصدر "
                                f"({min(hs):g} م) حتى أعلى معدة/مصدر ({max(tops):g} م) + 2 م = {top:g} م، والكواشف فوق "
                                "المصادر.")
        return VerticalRule(bot, zone.ceiling_z, "light",
                            f"{names}: lighter than air - a release rises and can accumulate under roofs/structures. "
                            f"Gas zone from the lowest leak source ({min(hs):g} m) to {zone.ceiling_z:g} m; detectors "
                            "mounted above the sources / at high points (ISA B.5.2-12).",
                            f"{names}: أخف من الهواء — التسريب يصعد وقد يتجمع تحت الأسقف. منطقة الغاز من أدنى مصدر "
                            f"تسريب ({min(hs):g} م) حتى {zone.ceiling_z:g} م، والكواشف فوق المصادر وفي النقاط العالية.")
    return VerticalRule(zone.floor_z, zone.ceiling_z, "neutral",
                        f"{names}: near-neutral or mixed buoyancy - the full zone height is kept.",
                        f"{names}: كثافة قريبة من الهواء أو موائع مختلطة — يتم الإبقاء على الارتفاع الكامل.")


def high_hall(project: Project, zone: Zone) -> dict | None:
    """Light gas in a hall of more than 6 m: it collects under the roof and it starts at the equipment, the air in between is not where
    it stays. Two graded volumes instead of the whole hall: the upper 5 m, and the space round the equipment (EGPC 8.2.2.1)."""
    E = [e for e in project.equipment if e.x < zone.x1 and e.x + e.length > zone.x0 and e.y < zone.y1 and e.y + e.width > zone.y0]
    H = zone.ceiling_z - zone.floor_z
    if not zone.indoor or zone.graded_mode != "zone" or H <= 6 or not E or gas_vertical(project, zone, hazard="gas").basis != "light":
        return None
    buf, roof = project.philosophy.graded_buffer_m, round(zone.ceiling_z - 5, 2)
    return {"roof_z0": roof, "low": {
        "graded_mode": "equipment", "floor_z": max(min(e.elevation for e in E), zone.floor_z), "ceiling_z": roof,
        "x0": round(max(zone.x0, min(e.x for e in E) - buf), 2), "x1": round(min(zone.x1, max(e.x + e.length for e in E) + buf), 2),
        "y0": round(max(zone.y0, min(e.y for e in E) - buf), 2), "y1": round(min(zone.y1, max(e.y + e.width for e in E) + buf), 2)},
        "note": f"The gas of the {H:g} m high hall is mapped in two volumes: the 5 m accumulation layer under the roof and {buf:g} m around the "
                "equipment (EGPC 8.2.2.1)."}


def fire_vertical(project: Project, zone: Zone, allowance: float = DEFAULT_FLAME_ALLOWANCE) -> VerticalRule:
    hs = [e.elevation + e.height for e in project.zone_equipment(zone.id)] + _source_heights(project, zone)
    if not hs:
        return VerticalRule(zone.floor_z, zone.ceiling_z, "none", "No equipment data: full height kept.",
                            "لا توجد بيانات معدات: تم الإبقاء على الارتفاع الكامل.")
    top = _ceil_to(max(hs) + allowance, 0.5)
    return VerticalRule(zone.floor_z, top, "fire",
                        f"Fire zone from {zone.floor_z:g} m to the highest equipment / leak source ({max(hs):g} m) "
                        f"+ {allowance:g} m flame allowance = {top:g} m, so that an incipient fire on any item is "
                        "inside the mapped volume.",
                        f"منطقة الحريق من {zone.floor_z:g} م حتى أعلى معدة/مصدر تسريب ({max(hs):g} م) + {allowance:g} م "
                        f"لارتفاع اللهب = {top:g} م، حتى يكون أي حريق مبكر داخل الحجم المحلل.")


def null_zone_issues(project: Project) -> list[str]:
    out = []
    for n in project.null_zones:
        parent = project.zone(n.parent_id)
        if not parent:
            out.append(f"Null-zone '{n.name}' has no parent zone.")
            continue
        inside = [s.tag for s in project.leak_sources if s.confirmed and n.contains(s.x, s.y, s.z)]
        if inside:
            out.append(f"Null-zone '{n.name}' contains leak source(s) {', '.join(inside)} - it would hide them.")
        if n.x1 < parent.x0 or n.x0 > parent.x1 or n.y1 < parent.y0 or n.y0 > parent.y1:
            out.append(f"Null-zone '{n.name}' lies outside its parent zone '{parent.name}'.")
    return out


def null_zone_text(project: Project, n) -> tuple[str, str]:
    parent = project.zone(n.parent_id)
    pn = parent.name if parent else "?"
    en = (f"Null-zone '{n.name}' ({n.x0:g},{n.y0:g},{n.z0:g})-({n.x1:g},{n.y1:g},{n.z1:g}) excluded from zone '{pn}': "
          f"{n.reason}. Coverage is reported for the credible release volume only.")
    ar = (f"تم استبعاد الحجم '{n.name}' من المنطقة '{pn}': {n.reason}. التغطية محسوبة للحجم الذي يمكن أن يحدث "
          "فيه تسريب فقط.")
    return en, ar
