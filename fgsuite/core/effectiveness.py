"""FGS effectiveness (ISA-TR84.00.07 §4.6.9-4.6.11, Figure 1/3, Annex C & D).

FGS effectiveness E = detector coverage x FGS safety availability x mitigation effectiveness
Mitigated frequency  = F_unmitigated x (1 - E)
FGS RRF              = 1 / (1 - E)
PFDavg (ISA-TR84.00.02 simplified equations, no common cause / diagnostics).
"""
from __future__ import annotations

from dataclasses import dataclass, field

ARCH = {
    "1oo1": lambda l, t: l * t / 2.0,
    "1oo2": lambda l, t: (l * t) ** 2 / 3.0,
    "2oo2": lambda l, t: l * t,
    "1oo3": lambda l, t: (l * t) ** 3 / 4.0,
    "2oo3": lambda l, t: (l * t) ** 2,
}
MITIGATION = {"1": "isolation / depressurisation", "2": "active suppression or cooling", "3": "evacuation or shelter"}    # ISA Annex C


def pfd(ldu: float, ti_h: float, arch: str = "1oo1") -> float:
    return ARCH.get(arch, ARCH["1oo1"])(ldu, ti_h)


@dataclass
class EffResult:
    pfd_sensor: float
    pfd_logic: float
    pfd_final: float
    pfd_total: float
    availability: float
    coverage: float
    mitigation: float
    effectiveness: float
    rrf: float
    required_rrf: float
    required_eff: float
    mitigated_freq: float
    meets: bool | None   # None: cannot be said, a figure is missing
    branches: list  # (label, probability, outcome)
    notes: list
    result: str = ""     # PASS | FAIL | OPEN (the figures would do, or one is missing, but something they stand on is not given)
    unmitigated: float = 0.0
    coverage_from: str = "mapping"      # mapping | typed | unknown
    needed_cov: float | None = None     # coverage that reaches the tolerable frequency with this availability and action
    response_s: float | None = None
    todo: list = field(default_factory=list)    # [(English, Arabic)] what the case still has to say (ISA 4.6)


def study_arch(project) -> str:
    """Architecture of the sensors: chosen in the study, otherwise from the voting the coverage is measured on.
    A target met by two detectors (2ooN) needs both of them to work: 2oo2."""
    a = project.d3d_settings.get("sensor_arch")
    return a if a in ARCH else "2oo2" if project.philosophy.two_oo_n() else "1oo1"


def case_coverage(project, case, known: dict | None = None) -> float | None:
    """Detector coverage of a case: the last Detect3D result of the zone hazard if there is one that still
    belongs to this layout, otherwise the coverage of
    this suite (``known``: values already calculated, {"zone|hazard": {"achieved": v}}). None: typed by the engineer, or not known."""
    z = project.zone(case.zone_id)
    if z is None or not case.use_mapping_coverage:
        return None
    from .integrity import results_for
    from .isa_check import scenario_result, scenario_state
    sc, two = scenario_result(project, z, case.hazard), project.philosophy.two_oo_n()
    if sc:
        return sc[1] if two else sc[0]
    d3 = results_for(project, z.id, case.hazard)
    if d3:
        return d3[-1].cov_2plus if project.philosophy.two_oo_n() else d3[-1].one_oo_n()
    if scenario_state(project, z, case.hazard):              # judged on scenarios, and there are none that hold
        return None
    if known is not None:
        return (known.get(f"{z.id}|{case.hazard}") or {}).get("achieved")
    from .coverage import achieved, result
    return achieved(project, result(project, z, case.hazard))


def _todo(case, req_rrf: float, came: str) -> tuple[list, list]:
    """(what stops a PASS, what else is missing): [(English, Arabic)]."""
    stop, more = [], []
    if came == "unknown":
        stop.append(("the coverage of this zone for this voting is not known: calculate the layout, or import the Detect3D table with the row of 2 or more detectors",
                     "تغطية المنطقة دي للتصويت ده مش معروفة: احسب التوزيع، أو استورد جدول Detect3D اللي فيه صف كاشفين أو أكتر"))
    if came == "typed" and not case.coverage_ref.strip():
        stop.append(("the coverage is typed and has no source", "التغطية مكتوبة باليد ومفيش مصدر ليها"))
    if case.function_type == "mitigative":
        if case.mitigation_eff >= .9999 and case.mitigation_cat != "2":
            stop.append(("an action that is always enough (100 %) can only be claimed for suppression designed for this fire (ISA Annex C)",
                         "إجراء كفاية في 100% من الحالات ينفع بس لنظام إطفاء متصمم للحريق ده (ISA Annex C)"))
        if case.mitigation_cat not in MITIGATION:
            more.append(("kind of the action (isolation, suppression, evacuation)", "نوع الإجراء (عزل، إطفاء، إخلاء)"))
        if not case.mitigation_ref.strip() and req_rrf <= 10:
            more.append(("what confirms that the action is enough", "إيه اللي بيأكد إن الإجراء كفاية"))
    if case.function_type == "mitigative" and req_rrf > 10 and not case.mitigation_ref.strip():
        stop.append(("above RRF 10 the share in which the action is enough has to be calculated: name the study (ISA Table 4)", "فوق RRF 10 كفاية الإجراء لازم تتحسب بالأرقام: اكتب الدراسة (ISA Table 4)"))
    if not case.availability_ref.strip():
        (stop if req_rrf > 10 else more).append(("what confirms the availability" + (" (a SIL calculation is needed above RRF 10)" if req_rrf > 10 else " (prior use, standard)"),
                     "إيه اللي بيأكد الإتاحة" + (" (فوق RRF 10 محتاج حساب SIL)" if req_rrf > 10 else " (استخدام سابق، كود)")))
    if not case.consequence.strip():
        more.append(("the consequence that is reduced", "النتيجة اللي بنقللها"))
    if not case.freq_basis.strip():
        more.append(("source of the frequencies", "مصدر التكرارات"))
    if not case.response_known():
        some = case.response_s() is not None
        more.append(("response time: not all parts and the time allowed are given" if some else "response time and the time allowed",
                     "زمن الاستجابة: لسه فيه أجزاء ناقصة أو الزمن المسموح" if some else "زمن الاستجابة والزمن المسموح"))
    if case.trip_mode == "energise" and case.support_pfd <= 0:
        stop.append(("PFD of the power and utilities (energise to trip)", "PFD للكهربا والمرافق (Energise to trip)"))
    if not case.shared_with.strip():
        more.append(("equipment shared with the control system or a SIF (common cause)", "المعدات المشتركة مع نظام التحكم أو SIF ‏(Common cause)"))
    return stop, more


def evaluate(case, coverage: float | None = None, sensor_arch: str = "1oo1") -> EffResult:
    """``coverage``: of the mapping. Without it a case that takes the coverage of the mapping gets no verdict."""
    came = "typed" if not case.use_mapping_coverage else "unknown" if coverage is None else "mapping"
    cov = case.coverage if came == "typed" else coverage or 0.0
    uf = case.frequency()
    ps = pfd(case.sensor_ldu, case.sensor_ti_h, sensor_arch)
    pl = case.logic_pfd
    pf = pfd(case.final_ldu, case.final_ti_h, "1oo1")
    pt = min(ps + pl + pf + max(case.support_pfd, 0.0), 1.0)
    A = 1.0 - pt
    M = case.mitigation_eff if case.function_type == "mitigative" else 1.0
    E = cov * A * M
    rrf = 1.0 / max(1.0 - E, 1e-12)
    req_rrf = uf / max(case.tolerable_freq, 1e-30)
    req_eff = max(0.0, 1.0 - 1.0 / req_rrf) if req_rrf > 0 else 0.0
    mit = uf * (1.0 - E)
    branches = [
        ("Detected, FGS available, mitigation effective", cov * A * M, "Mitigated"),
        ("Detected, FGS available, mitigation ineffective", cov * A * (1 - M), "Unmitigated"),
        ("Detected, FGS fails on demand", cov * (1 - A), "Unmitigated"),
        ("Not detected (coverage gap)", 1 - cov, "Unmitigated"),
    ]
    notes = []
    stop, more = _todo(case, req_rrf, came)
    if came == "unknown":
        notes.append("Detector coverage is not known: no effectiveness and no verdict.")
    elif cov < 0.90:
        notes.append("Coverage < 90 % limits achievable FGS RRF to < 10 regardless of availability (ISA §4.6.6).")
    if req_rrf > 10:
        notes.append("Required RRF > 10: the hazard grades of this study are meant for a factor up to 10 (ISA Annex A), so the coverage needed here "
                     "follows from the effectiveness and not from the grade; quantify coverage, availability and mitigation effectiveness; implement "
                     "per ANSI/ISA-84.91.01 and IEC 61511 (ISA Foreword, Table 4).")
    else:
        notes.append("Required RRF <= 10: coverage is quantified; availability and mitigation may be confirmed qualitatively "
                     "(ISA Table 4)" + (": confirmed by " + "; ".join(v.strip() for v in (case.availability_ref, case.mitigation_ref) if v.strip())
                                        if case.availability_ref.strip() and (case.mitigation_ref.strip() or case.function_type != "mitigative") else ": still to be confirmed")
                     + "; implement per ANSI/ISA-84.91.01.")
    if case.function_type == "mitigative" and req_rrf > 10:
        notes.append("Mitigative FGS functions with RRF > 10 are difficult to achieve - consider preventive "
                     "measures / inherent safety (ISA §4.6.6, §4.6.10).")
    t = case.response_s()
    late = bool(t is not None and case.t_allowed and t > case.t_allowed)
    if late:
        notes.append(f"The function needs {t:g} s and only {case.t_allowed:g} s are allowed (ISA §4.6.7, §4.6.11).")
    meets = None if came == "unknown" else mit <= case.tolerable_freq * 1.0000001 and not late
    need = req_eff / (A * M) if A * M > 0 else None
    return EffResult(ps, pl, pf, pt, A, cov, M, E, rrf, req_rrf, req_eff, mit, meets, branches, notes,
                     "FAIL" if meets is False else "OPEN" if stop else "PASS", uf, came, need, t, stop + more)
