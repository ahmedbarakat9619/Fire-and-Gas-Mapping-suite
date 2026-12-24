"""Semi-quantitative hazard ranking & performance target selection.

EGPC-PSM-GL-017 Annex C (Steps 1-8) == ISA-TR84.00.07-2018 Annex A (Tasks 1-8).

Note on a known inconsistency: EGPC Annex C Step 7 text lists the flammable-gas rank
*without* the ignition adjustment, whereas EGPC Figure 2 (and ISA Annex A.3 / Fig A.1)
route the ignition adjustment into the "Fire / Flammable Gas Frequency Factor".
The suite follows the flowchart/ISA by default (``ignition_for_gas=True``) and records
this as a justified decision; the user may switch it off.
"""
from __future__ import annotations

import re

from dataclasses import dataclass, field
from typing import Optional

from . import fluids as FL
from . import refdata as R
from .model import Equipment, Project, Zone

HAZARDS = ("fire", "gas", "toxic")
HAZARD_EN = {"fire": "Fire", "gas": "Flammable gas", "toxic": "Toxic gas"}
HAZARD_AR = {"fire": "الحريق", "gas": "الغاز القابل للاشتعال", "toxic": "الغاز السام"}


def determine_phase(eq: Equipment, ambient_c: float = 25.0) -> tuple[str, str]:
    """ISA Fig A.3 rule. Returns (phase, reason). A liquid that is kept cold boils as soon as it gets out: it is a gas here when the
    ambient temperature is above its boiling point."""
    if eq.phase != "auto":
        return eq.phase, "User-selected phase."
    T, fp, nbp = eq.temp_c, eq.flash_point_c, eq.nbp_c
    if nbp is not None and T > nbp:
        return "gas", f"T={T:g}°C > NBP={nbp:g}°C -> Gas (ISA Fig A.3)."
    if nbp is not None and ambient_c > nbp:
        return "gas", f"T={T:g}°C is not above NBP={nbp:g}°C, but ambient {ambient_c:g}°C is above it: a cold liquid that boils when released -> Gas (ISA Fig A.3)."
    if fp is not None and T < fp:
        return "stable_liquid", f"T={T:g}°C < FP={fp:g}°C -> Stable liquid (ISA Fig A.3)."
    if fp is not None and nbp is not None and fp <= T <= nbp:
        return "volatile_liquid", f"FP={fp:g}°C <= T={T:g}°C <= NBP={nbp:g}°C -> Volatile liquid (ISA Fig A.3)."
    if fp is not None and T >= fp:
        return "volatile_liquid", f"T={T:g}°C >= FP={fp:g}°C (NBP not given) -> Volatile liquid."
    return "gas", "Insufficient FP/NBP data - conservatively taken as Gas (highest consequence)."


def pressure_adjustment(psig: float) -> tuple[float, str]:
    """Band boundaries (e.g. exactly 300 psig) fall in the higher band - conservative reading."""
    for ub, adj, label in R.PRESSURE_BANDS:
        if psig < ub or ub == float("inf"):
            return adj, label
    return 1.5, "> 1,000 psig"


def h2s_adjustment(ppm: float) -> tuple[Optional[float], str]:
    for ub, adj, label in R.H2S_BANDS:
        if ppm < ub:
            return adj, label
    return 3.0, "> 10%"


def h2s_equivalent(ppm: float, gas: str = "H2S") -> tuple[float, str]:
    """EGPC step 6 / ISA Fig A.8 give bands for H2S only. Another toxic gas is read in the same bands at the H2S
    concentration with the same ratio to its IDLH (engineering extension, recorded as a design decision)."""
    idlh = (R.TOXIC_GASES.get(gas) or R.TOXIC_GASES["H2S"])[0]
    if gas in ("H2S", "", None) or gas not in R.TOXIC_GASES:
        return ppm, ""
    eq = min(ppm * R.TOXIC_GASES["H2S"][0] / idlh, 1e6)
    return eq, f"{ppm:g} ppm {gas} / IDLH {idlh:g} ppm = {eq:.4g} ppm H2S equivalent"


def grade_for(hazard: str, rank: float) -> tuple[str, Optional[float]]:
    table = {"fire": R.FIRE_GRADES, "gas": R.FLAM_GRADES, "toxic": R.TOXIC_GRADES}[hazard]
    for lb, grade, cov in table:
        if rank >= lb:
            return grade, cov
    return "N/A", None


@dataclass
class RankResult:
    hazard: str
    applicable: bool
    likelihood: float = 0.0
    consequence: float = 0.0
    rank: float = 0.0
    grade: str = "N/A"
    target: Optional[float] = None
    trace: list = field(default_factory=list)
    parts: list = field(default_factory=list)  # [factor, side "L" | "C", value, label] - what the rank is made of


def may_be(eq: Equipment) -> list:
    """The types an item of the drawing may have while the question about it is open (cad_study.TYPE_ASK)."""
    m = re.search(r"type not known - check \(may be: ([^)]*)\)", eq.notes or "")
    return m.group(1).split(" | ") if m else []


def rank_equipment(eq: Equipment, zone: Zone, ignition_for_gas: bool = True, project: Project | None = None) -> dict:
    base_f, as_type = R.EQUIPMENT_BASE_FREQUENCY.get(eq.eq_type, 1.0), ""
    for t in may_be(eq):                                  # not known yet: the worst of what it may be counts until the engineer says which
        if R.EQUIPMENT_BASE_FREQUENCY.get(t, 0) > base_f:
            base_f, as_type = R.EQUIPMENT_BASE_FREQUENCY[t], t
    occ_adj, occ_lbl = R.OCCUPANCY[zone.occupancy]
    if zone.escape in R.ESCAPE and R.ESCAPE[zone.escape][0] > occ_adj:          # the worse of the two counts (ISA A.2)
        occ_adj, occ_lbl = R.ESCAPE[zone.escape][0], f"{occ_lbl}; the way out governs: {R.ESCAPE[zone.escape][1]}"
    ign_adj, ign_lbl = R.IGNITION[zone.ignition]
    phase, phase_reason = determine_phase(eq, project.info.ambient_c if project is not None else 25.0)
    base_c = R.PHASE_CONSEQUENCE[phase]
    p_adj, p_lbl = pressure_adjustment(eq.pressure_psig)
    cong_adj, cong_lbl = R.CONGESTION[zone.congestion]
    tox = getattr(eq, "tox_gas", "H2S") or "H2S"
    ppm, tox_note = h2s_equivalent(eq.h2s_ppm, tox)
    h2s_adj, h2s_lbl = h2s_adjustment(ppm)
    burns = FL.flammable(FL.get(project, eq.fluid))

    out = {}
    common = [
        f"Step 1 base frequency factor ({eq.eq_type}{', own type, taken like ' + R.EQUIPMENT_LIKE[eq.eq_type] if eq.eq_type in R.EQUIPMENT_LIKE else ''}{'; its type is not known yet and it may be: ' + as_type if as_type else ''}) = {base_f:+g}",
        f"Step 2 occupancy adjustment ({occ_lbl}) = {occ_adj:+g}",
    ]
    cons_common = [
        f"Step 4 base consequence ({phase}; {phase_reason}) = {base_c:+g}",
        f"Step 4 pressure adjustment ({eq.pressure_psig:g} psig: {p_lbl}) = {p_adj:+g}",
    ]
    pl = [["equipment", "L", base_f, f"{eq.eq_type} (may be: {as_type})" if as_type else eq.eq_type], ["occupancy", "L", occ_adj, occ_lbl]]
    pc = [["phase", "C", base_c, phase], ["pressure", "C", p_adj, p_lbl]]
    no_burn = [f"{eq.fluid} does not burn (no LEL): no fire / flammable gas hazard -> N/A"]
    # Fire
    lf = base_f + occ_adj + ign_adj
    cf = base_c + p_adj
    r = lf + cf
    g, t = grade_for("fire", r) if burns else ("N/A", None)
    out["fire"] = RankResult("fire", burns, lf, cf, r, g, t, common + [
        f"Step 3 ignition adjustment ({ign_lbl}) = {ign_adj:+g}",
        f"Adjusted fire likelihood = {lf:g}", *cons_common,
        f"Adjusted fire consequence = {cf:g}",
        f"Fire hazard rank = {lf:g} + {cf:g} = {r:g} -> Grade {g}"] if burns else no_burn,
        pl + [["ignition", "L", ign_adj, ign_lbl]] + pc)
    # Flammable gas
    gas_applicable = burns and phase in ("gas", "volatile_liquid")
    lg = base_f + occ_adj + (ign_adj if ignition_for_gas else 0.0)
    cg = base_c + p_adj + cong_adj
    r = lg + cg
    g, t = grade_for("gas", r) if gas_applicable else ("N/A", None)
    trace = list(common)
    trace.append(f"Step 3 ignition adjustment = {ign_adj if ignition_for_gas else 0:+g}"
                 + ("" if ignition_for_gas else " (excluded per EGPC Annex C Step 7 text)"))
    trace += [f"Adjusted gas likelihood = {lg:g}", *cons_common,
              f"Step 5 flammability environment ({cong_lbl}) = {cong_adj:+g}",
              f"Adjusted gas consequence = {cg:g}",
              f"Flammable gas hazard rank = {lg:g} + {cg:g} = {r:g} -> Grade {g}"]
    if not burns:
        trace = no_burn
    elif not gas_applicable:
        trace.append("Stable liquid (below flash point): no flammable vapour cloud credible -> N/A")
    out["gas"] = RankResult("gas", gas_applicable, lg, cg, r, g, t, trace,
                            pl + [["ignition", "L", ign_adj if ignition_for_gas else 0.0, ign_lbl]] + pc
                            + [["congestion", "C", cong_adj, cong_lbl]])
    # Toxic
    if project is not None and project.philosophy.toxic_gas is False:
        out["toxic"] = RankResult("toxic", False, 0, 0, 0, "N/A", None, ["Toxic gas is not part of this study."])
    elif h2s_adj is None:
        out["toxic"] = RankResult("toxic", False, 0, 0, 0, "N/A", None,
                                  [f"{tox} = {eq.h2s_ppm:g} ppm ({h2s_lbl}) -> toxic gas detection not required "
                                   "(EGPC Fig.2 / Annex C Step 6)."])
    else:
        lt = base_f + occ_adj
        ct = base_c + p_adj + h2s_adj
        r = lt + ct
        g, t = grade_for("toxic", r)
        out["toxic"] = RankResult("toxic", True, lt, ct, r, g, t, common + [
            f"Adjusted toxic likelihood (no ignition adj.) = {lt:g}", *cons_common,
            *([tox_note] if tox_note else []),
            f"Step 6 {'H2S concentration' if not tox_note else 'H2S-equivalent concentration'} ({ppm:g} ppm: {h2s_lbl}) = {h2s_adj:+g}",
            f"Adjusted toxic consequence = {ct:g}",
            f"Toxic hazard rank = {lt:g} + {ct:g} = {r:g} -> Grade {g}"],
            pl + pc + [["toxic", "C", h2s_adj, h2s_lbl]])
    return out


@dataclass
class ZoneRank:
    zone_id: str
    hazard: str
    grade: str
    target: Optional[float]
    min_acceptable: Optional[float]
    rank: float
    governing_tag: str
    overridden: bool = False

    @property
    def strict(self) -> bool:
        """A* asks for more than 90 %, A for 90 % (ISA Fig. A.10-A.12)."""
        return self.grade == "A*"

    @property
    def target_text(self) -> str:
        return "-" if self.target is None else f"{'> ' if self.strict else ''}{self.target * 100:.1f} %"


def rank_zone(project: Project, zone: Zone, ign_gas: bool | None = None) -> dict:
    """Zone hazard rank = highest equipment rank in the zone (ISA A.7)."""
    if ign_gas is None:
        ign_gas = project.d3d_settings.get("ignition_for_gas", True)
    res = {}
    for hz in HAZARDS:
        if not zone.covers(hz) or hz == "toxic" and not project.toxic_on():  # zone typed for another hazard (Detect3D "Fire/Gas Mapping Only")
            res[hz] = ZoneRank(zone.id, hz, "N/A", None, None, 0.0, "")
            continue
        best, tag = None, ""
        for eq in project.zone_equipment(zone.id, hz):
            rr = rank_equipment(eq, zone, ign_gas, project)[hz]
            if rr.applicable and (best is None or rr.rank > best.rank):
                best, tag = rr, eq.tag
        if best is None:
            grade, target, rank = "N/A", None, 0.0
        else:
            grade, target, rank = best.grade, best.target, best.rank
        overridden = False
        ov = zone.grade_override.get(hz)
        if ov:
            overridden = True
            grade = ov
            target = {"A*": 0.90, "A": 0.90, "B": 0.80, "C": 0.60}.get(ov)
        min_acc = target
        if target is not None and grade in ("A*", "A") and project.philosophy.apply_egpc_relaxation:
            min_acc = R.EGPC_MIN_ACCEPTABLE_A
        res[hz] = ZoneRank(zone.id, hz, grade, target, min_acc, rank, tag, overridden)
    return res


def rank_all(project: Project) -> dict:
    return {z.id: rank_zone(project, z) for z in project.zones}
