"""The study as a guided path: the steps of EGPC-PSM-GL-017 §8.5 / Figure 1 and ISA-TR84.00.07 Figure 2, what each step still
misses, and the parts of the report asked for in EGPC §9.2. The pages only show what comes from here.

Check levels: ``ok`` done, ``todo`` the step is not complete without it, ``warn`` allowed but needs a look, ``info`` advice.
"""
from __future__ import annotations

from . import fluids as F
from . import placement as PL
from . import refdata as R
from .integrity import results_for
from .model import Project
from . import streams as ST
from .ranking import HAZARDS, HAZARD_AR, HAZARD_EN, h2s_adjustment, h2s_equivalent, rank_zone

STEPS = [  # id = workspace, title, sub-title, reference
    ("project", "Basis of the study", "أساس الدراسة", "Philosophy, voting, set points, input documents", "الفلسفة والتصويت ونقاط الضبط والمستندات", "EGPC §7.1, §9.1 · ISA Fig 2-1"),
    ("plant", "Areas and equipment", "المناطق والمعدات", "Zones, equipment, leak sources", "المناطق والمعدات ومصادر التسريب", "EGPC §8.5-1,3,4 · ISA Fig 2-1,2"),
    ("ranking", "Risk and targets", "الخطورة والأهداف", "Hazard rank, grade, target coverage", "رتبة الخطر والدرجة وهدف التغطية", "EGPC §8.5-2, Annex C · ISA Fig 2-3…6"),
    ("layout", "Detectors and coverage", "الكواشف والتغطية", "Place, optimise, verify", "وزّع وحسّن وتحقق", "EGPC §8.5-5…8 · ISA Fig 2-7,8"),
    ("d3d", "Detect3D verification", "التحقق في Detect3D", "Hand-over and results", "ملفات التسليم والنتائج", "EGPC §8.1, §8.5-3…7"),
    ("eff", "Effectiveness", "الفعالية", "Coverage × availability × mitigation", "التغطية × الإتاحة × التخفيف", "ISA Fig 2-9…11"),
    ("just", "Justification", "المبررات", "Decisions and assumptions", "القرارات والافتراضات", "EGPC §9.2-3,9"),
    ("report", "Report", "التقرير", "The 11 deliverables", "الـ 11 مخرج", "EGPC §8.5-9, §9.2"),
]


WEIGHT = {"plant": 2, "layout": 3, "d3d": 2}  # share of the work in the progress bar


READ_WITH = "7.5"          # version of the recognition of equipment; a study read by an older one is offered a comparison


def _basis(p: Project, add):
    i, ph, tox_on = p.info, p.philosophy, p.toxic_on()
    add("ok" if i.name and i.name != "New F&G Mapping Study" else "todo", "Study name", "اسم الدراسة", "name")
    m = ST.main(p)
    if m is None or not m.fluid:
        add("todo", "The fluid of the study with its pressure and temperature", "المائع بتاع الدراسة وضغطه وحرارته", "stream")
    else:
        more = [s.fluid for s in p.streams[1:] if s.fluid]
        add("ok", f"Main fluid: {m.fluid}, {m.pressure_psig / 14.5038:.3g} barg, {m.temp_c:g} °C" + (f" (and {', '.join(more)})" if more else ""),
            f"المائع الأساسي: {m.fluid}، ‏{m.pressure_psig / 14.5038:.3g} barg، ‏{m.temp_c:g} °C" + (f" (وكمان {', '.join(more)})" if more else ""), "stream")
    off = [e.tag for e in p.equipment if h2s_adjustment(h2s_equivalent(e.h2s_ppm, e.tox_gas or "H2S")[0])[0] is not None] if not tox_on else []
    if off:
        add("warn", f"Toxic gas is left out of the study, but these hold a toxic component: {_few(off)}",
            f"الغاز السام مش داخل في الدراسة، لكن دي فيها مكون سام: {_few(off)}", "stream")
    own = sorted({x.fluid for x in p.equipment + p.streams if (F.get(p, x.fluid) or F.get(p, "Methane")).toxic}) if not tox_on and not off else []
    if own:
        add("warn", f"Toxic gas is left out of the study, but {_few(own)} is toxic itself: nothing would warn the people",
            f"الغاز السام مش داخل في الدراسة، لكن {_few(own)} سام في حد ذاته: مفيش حاجة هتنبّه الناس", "stream")
    have = [k for k, _, _ in R.REQUIRED_INPUTS if i.inputs_available.get(k)]
    n = len(R.REQUIRED_INPUTS)
    short, told = n - len(have), "input document" in " ".join(p.assumptions).lower()
    if short:
        add("warn", f"Missing documents: {short}, " + ("covered by an assumption" if told else "no assumption yet"),
            f"مستندات ناقصة: {short}، " + ("متغطية بافتراض" if told else "من غير افتراض"), "inputs", score=len(have) / n)
    else:
        add("ok", f"Input documents: all {n} available", f"المستندات: الـ {n} كلهم متوفرين", "inputs", score=1)
    if ph.point_alarm_pct > 25 or ph.point_action_pct > 60 or ph.opgd_alarm_lelm > 1.25 or ph.opgd_action_lelm > 3:
        add("warn", "A gas set point is above the EGPC limit (25 / 60 %LEL, 1.25 / 3 LEL.m)", "نقطة ضبط غاز أعلى من حد EGPC (25 / 60 %LEL و 1.25 / 3 LEL.m)", "setpoints")
    if ph.flame_range_max > 1 and not ph.flame_range_ref.strip():
        add("todo", "Flame detectors: a range beyond the tested one needs the test report of the manufacturer. Until it is named, the tested range counts",
            "كواشف اللهب: مدى أطول من المختبر محتاج تقرير اختبار المصنّع. لحد ما يتكتب، بيتحسب المدى المختبر بس", "range")
    if p.d3d_settings.get("range_changed"):
        add("warn", "This study was made when the range of flame detectors grew with the fire. It is now limited to the range the manufacturer has tested: look at the fire coverage again",
            "الدراسة دي اتعملت لما كان مدى كواشف اللهب بيزيد مع الحريق. دلوقتي متحدد عند المدى اللي المصنّع اختبره: راجع تغطية الحريق تاني", "range")
    if ph.point_alarm_pct >= ph.point_action_pct or tox_on and ph.toxic_alarm_ppm >= ph.toxic_action_ppm:
        add("todo", "The alarm set point must be below the action set point", "نقطة الإنذار لازم تكون أقل من نقطة الإجراء", "setpoints")
    low = {"Methane": 5, "Natural gas": 5, "Propane": 10, "LPG": 10, "Gasoline vapour": 20}
    bad = sorted({f for f in (e.fluid for e in p.equipment) if low.get(f, 0) > ph.point_alarm_pct})
    if bad:
        add("warn", f"The gas alarm is under the false-alarm limit for {', '.join(bad)}", f"إنذار الغاز أقل من حد الإنذارات الكاذبة لـ {', '.join(bad)}", "setpoints")
    tox = {e.tox_gas for e in p.equipment if tox_on and e.h2s_ppm > 0 and e.tox_gas in R.TOXIC_GASES}
    for g in sorted(tox):
        if ph.toxic_action_ppm > R.TOXIC_GASES[g][0]:
            add("warn", f"The toxic action set point is above the IDLH of {g} ({R.TOXIC_GASES[g][0]:g} ppm)", f"نقطة إجراء السام أعلى من IDLH لغاز {g} ({R.TOXIC_GASES[g][0]:g} ppm)", "setpoints")
    if ph.gas_method == "prescriptive" and i.phase != "feed" and any(z.covers("gas") and not _receptor(p) for z in p.zones):
        add("warn", "Prescriptive gas mapping is for the initial design only (EGPC §8.2.1)", "الطريقة الإرشادية للتصميم المبدئي بس (EGPC §8.2.1)", "method")
    if ph.fire_philosophy == "developed" and i.manned == "manned":
        add("info", "A manned site normally asks for detection of the incipient fire (Table B1)", "الموقع المأهول عادة بيحتاج كشف الحريق المبكر (Table B1)", "philosophy")


def _receptor(p):
    return (p.d3d_settings.get("application") or {}).get("key") == "air_intake"


def _model(p: Project, add):
    from . import zone_rules as ZR
    add("ok" if p.zones else "todo", f"Mapping zones: {len(p.zones)}" if p.zones else "Draw the first zone", f"مناطق الـ Mapping: {len(p.zones)}" if p.zones else "ارسم أول منطقة", "zones")
    add("ok" if p.equipment else "todo", f"Equipment: {len(p.equipment)}" if p.equipment else "Place the first equipment", f"المعدات: {len(p.equipment)}" if p.equipment else "حط أول معدة", "equipment")
    out = [e for e in p.equipment if not p.zone(e.zone_id)]
    if out and p.zones:
        t = _few([e.tag for e in out])
        add("todo", f"Not in any zone: {t}", f"مش مربوطة بمنطقة: {t}", f"equipment:{out[0].id}")
    void = [z for z in p.zones if not p.zone_equipment(z.id)] if p.equipment else []
    if void:
        t = _few([z.name for z in void])
        add("warn", f"No equipment or pipe in: {t} (it gets no grade)", f"مفيش معدات ولا مواسير في: {t} (مش هتاخد درجة)", f"zones:{void[0].id}")
    for e in p.equipment:
        z = p.zone(e.zone_id)
        cx, cy = e.x + e.length / 2, e.y + e.width / 2
        if z and not (z.x0 <= cx <= z.x1 and z.y0 <= cy <= z.y1):
            add("warn", f"{e.tag} is assigned to {z.name} but stands outside it", f"{e.tag} تابعة لـ {z.name} لكن مكانها بره المنطقة", f"equipment:{e.id}")
    sour = [e for e in p.equipment if e.fluid in F.SOUR and e.h2s_ppm <= 0 and not getattr(F.get(p, e.fluid), "toxic", False)] if p.philosophy.toxic_gas is not False else []
    if sour:
        t = _few([f"{e.tag} ({e.fluid})" for e in sour])
        add("warn", f"This fluid carries H2S, but its content is not given: {t}", f"المائع ده بيبقى فيه H2S ونسبته مش مكتوبة: {t}", f"equipment:{sour[0].id}")
    fixed = getattr(p, "repaired", [])
    if fixed:
        add("warn", f"These fields hold no figure, so the usual value is used: {_few(fixed)}", f"الخانات دي مفيهاش رقم، فالبرنامج بيستخدم القيمة المعتادة: {_few(fixed)}", "repaired")
    for z in p.zones:
        if max(z.x1 - z.x0, z.y1 - z.y0) > 1500 or z.ceiling_z - z.floor_z > 150:
            add("todo", f"{z.name} measures {z.x1 - z.x0:,.0f} x {z.y1 - z.y0:,.0f} x {z.ceiling_z - z.floor_z:,.0f} m: were millimetres typed for metres?",
                f"{z.name} مقاسها {z.x1 - z.x0:,.0f} × {z.y1 - z.y0:,.0f} × {z.ceiling_z - z.floor_z:,.0f} م: هل اتكتبت بالمللي بدل المتر؟", f"zones:{z.id}")
    odd = [e for e in p.equipment if e.eq_type not in R.EQUIPMENT_BASE_FREQUENCY]
    if odd:
        t = _few([f"{e.tag} ({e.eq_type})" for e in odd])
        add("warn", f"This type is not in the table of EGPC Annex C, so its frequency is the lowest: {t}", f"النوع ده مش في جدول EGPC Annex C، فاتحسب بأقل تكرار: {t}", f"equipment:{odd[0].id}")
    twice = [e for e in p.equipment if e.tag.endswith(")") and e.tag[-4:-1].strip("( ").isdigit() and e.notes.startswith("auto from CAD") and any(q.tag == e.tag.rsplit(" (", 1)[0] for q in p.equipment)]
    if twice:
        t = _few([e.tag for e in twice])
        add("warn", f"One tag stands on more than one item of the drawing: {t}. Give each its own", f"نفس التاج مكتوب على أكتر من معدة في الرسمة: {t}. اكتب لكل واحدة تاجها", f"equipment:{twice[0].id}")
    ask = [e for e in p.equipment if ", type not known - check" in e.notes]
    if ask:
        t = _few([e.tag for e in ask])
        add("warn", f"The drawing does not tell the type of: {t}", f"الرسمة مش قايلة نوع: {t}", f"equipment:{ask[0].id}")
    liq = [e for e in p.equipment if e.phase == "auto" and (e.nbp_c is None and e.flash_point_c is None)]
    if liq:
        t = _few([e.tag for e in liq])
        add("warn", f"No flash / boiling point, taken as gas: {t} (MSDS, §9.1-7)", f"من غير نقطة وميض/غليان، فاتحسبت غاز: {t} (MSDS)", f"equipment:{liq[0].id}")
    cold = [e for e in p.equipment if e.phase == "auto" and e.nbp_c is None and e.flash_point_c is not None and e.temp_c < 0]
    if cold:
        t = _few([e.tag for e in cold])
        add("warn", f"Cold liquid without a boiling point: {t}. When it boils at ambient temperature it has to be ranked as gas", f"سايل بارد من غير نقطة غليان: {t}. لو بيغلي في حرارة الجو لازم يتصنف غاز", f"equipment:{cold[0].id}")
    for e in p.equipment:
        fp = F.get(p, e.fluid)
        if fp and fp.toxic and e.h2s_ppm <= 0 and p.philosophy.toxic_gas is not False:
            add("warn", f"{e.tag}: {fp.name} is toxic but its concentration is 0 ppm, so no toxic grade", f"{e.tag}: {fp.name} سام لكن تركيزه 0 ppm، فمفيش درجة سمية", f"equipment:{e.id}")
        if p.toxic_on() and e.h2s_ppm >= 100 and p.zones and not any(z.covers("toxic") for z in p.zones):
            add("todo", f"{e.tag} holds {e.tox_gas} but no zone maps the toxic hazard", f"{e.tag} فيها {e.tox_gas} ومفيش منطقة للغاز السام", "zones")
            break
    if any(e.notes == "typical item of the template: check" for e in p.equipment):
        add("warn", "Equipment data still comes from the template: replace it with project data", "بيانات المعدات لسه من القالب: بدّلها ببيانات المشروع", "equipment", score=0)
    nl = [s for s in p.leak_sources if s.confirmed]
    if p.equipment:
        add("ok" if nl else "info", f"Confirmed leak sources: {len(nl)}" + ("" if nl else " (recommended, Annex C-a)"),
            f"مصادر التسريب المؤكدة: {len(nl)}" + ("" if nl else " (يُنصح بها، Annex C-a)"), "leak_sources")
    wait = len(p.leak_sources) - len(nl)
    if wait:
        add("warn", f"{wait} proposed leak sources wait for your confirmation", f"{wait} مصدر تسريب مقترح مستني تأكيدك", "leak_sources")
    ask = p.d3d_settings.get("eq_review") or []
    if p.d3d_settings.get("read_with", "") != READ_WITH and any(e.id.startswith("drw-") or e.notes.startswith("auto from CAD") for e in p.equipment):
        add("warn", "The equipment was read from the drawing by an older version of the program: compare it with the reading of today",
            "المعدات اتقرت من الرسمة بإصدار أقدم من البرنامج: قارنها بقراية النهارده", "recheck")
    if ask:
        add("warn", f"{len(ask)} shapes of the drawing may be equipment: say yes or no", f"{len(ask)} شكل في الرسمة ممكن يكون معدة: قول أيوه أو لأ", "review")
    for x in ZR.null_zone_issues(p):
        x = x if isinstance(x, (list, tuple)) else (x, x)
        add("warn", x[0], x[1] if len(x) > 1 else x[0], "null_zones")


def _risk(p: Project, add, ranks):
    if not p.zones or not p.equipment:
        return add("todo", "Needs zones and equipment first", "محتاج مناطق ومعدات الأول", "@plant:" + ("equipment" if p.zones else "zones"))
    seen = {}
    for z in p.zones:
        for h in HAZARDS:
            r = ranks[z.id][h]
            if r.grade != "N/A":
                seen[(z.name, h)] = r
            if r.overridden and not any(d.topic.startswith("Grade override") and h in d.topic and d.zone in (z.name, "") for d in p.decisions):
                add("todo", f"{z.name} / {HAZARD_EN[h]}: grade set by hand without a written reason", f"{z.name} / {HAZARD_AR[h]}: الدرجة معدلة يدوي من غير سبب مكتوب", f"{z.id}|{h}")
            if r.grade == "A*":
                qra = (p.isa.get("astar") or "").strip()
                add("info" if qra else "warn", f"{z.name} / {HAZARD_EN[h]}: A* - more than 90 % and a risk study (QRA)" + (f": {qra}" if qra else ", write its number in the ISA check (step Justification)"),
                    f"{z.name} / {HAZARD_AR[h]}: ‏A* — أكتر من 90% ودراسة خطورة (QRA)" + (f": {qra}" if qra else "، اكتب رقمها في مراجعة ISA (خطوة القرارات والافتراضات)"), "@just:isa")
    ask = p.d3d_settings.get("eq_review") or []
    if ask:
        add("warn", f"{len(ask)} shapes of the drawing still wait for yes or no: they may change the grade", f"لسه {len(ask)} شكل في الرسمة مستني أيوه أو لأ: ممكن يغيّر الدرجة", "@plant:review")
    if seen:
        add("ok", f"{len(seen)} zone hazards graded", f"{len(seen)} خطر متصنف في المناطق", "")
    else:
        add("warn", "Every hazard is N/A: tolerable without an F&G system (EGPC Table 1) - set a grade by hand if the company asks for detection",
            "كل المخاطر N/A: الخطر مقبول من غير نظام F&G (EGPC Table 1) — حدد درجة يدوي لو الشركة طالبة كشف", f"{p.zones[0].id}|fire")


def _coverage(p: Project, add, ranks, cov):
    graded = [(z, h) for z in p.zones for h in HAZARDS if ranks[z.id][h].grade != "N/A"]
    if not graded:
        ready = p.zones and p.equipment
        return add("info" if ready else "todo", "No graded hazard, so no coverage target" if ready else "Needs zones and equipment first",
                   "مفيش خطر متصنف، فمفيش هدف تغطية" if ready else "محتاج مناطق ومعدات الأول", "@ranking" if ready else "@plant:" + ("equipment" if p.zones else "zones"))
    from . import zone_rules as ZR
    from .coverage import release_wanted, zone_detectors_for
    from .isa_check import scenario_state
    from .occlusion import project_solids
    k2 = p.philosophy.two_oo_n()
    for z in p.zones:                                      # one height for every hazard: the gas is graded where it never goes
        hz = [h for q, h in graded if q is z]
        if z.hazards == "all" and "gas" in hz and ZR.high_hall(p, z):
            add("warn", f"{z.name} grades the gas in the whole height of a high hall: make one zone per hazard, with the gas under the roof and at the equipment",
                f"{z.name} بتحسب الغاز في كل ارتفاع المبنى: اعمل منطقة لكل خطر، والغاز يتحسب تحت السقف وحوالين المعدات", f"split:{z.id}")
        elif z.hazards == "all" and len(hz) > 1 and any(v.z1 - v.z0 < .75 * (z.ceiling_z - z.floor_z) for h in hz if h != "fire" for v in [ZR.gas_vertical(p, z, hazard=h)]):
            add("warn", f"{z.name} maps every hazard in one height, so gas is graded where it does not go: make one zone per hazard",
                f"{z.name} بتحسب كل الأخطار في ارتفاع واحد، فالغاز بيتحسب في أماكن مش بيوصلها: اعمل منطقة لكل خطر", f"split:{z.id}")
        elif z.hazards == "all" and len(hz) > 1 and any(r.include for r in p.pipe_runs) and len({release_wanted(p, z, h) for h in hz}) > 1:
            add("warn", f"{z.name} looks for its hazards in different volumes, but Detect3D knows one volume per zone: make one zone per hazard",
                f"{z.name} بتدوّر على كل خطر في حجم مختلف، وDetect3D بيعرف حجم واحد للمنطقة: اعمل منطقة لكل خطر", f"split:{z.id}")
    solids = project_solids(p)
    for d in p.detectors:
        inside = [n for n in (solids.buried(q) for q in [(d.x, d.y, d.z)] + ([(d.x2, d.y2, d.z2)] if d.kind == "opgd" else [])) if n]
        if inside:
            ref = next((f"{z.id}|{h}" for z, h in graded if z.id == d.zone_id and d.kind in {"fire": ("flame",), "gas": ("point_gas", "opgd"), "toxic": ("toxic",)}[h]), "")
            add("todo", f"{d.tag} stands inside {inside[0]} and detects nothing: move it out", f"{d.tag} جوه {inside[0]} ومش بيكشف حاجة: حرّكه بره", ref)
    if p.philosophy.gas_method == "prescriptive":
        add("info", "Gas detectors are placed by rule (EGPC §8.2.1): the coverage figure is for information", "كواشف الغاز بتتوزع بقاعدة (EGPC §8.2.1): نسبة التغطية للعلم", "")
    for z, h in graded:
        ds = zone_detectors_for(p, z, h)
        nm_e, nm_a = f"{z.name} / {HAZARD_EN[h]}", f"{z.name} / {HAZARD_AR[h]}"
        ref = f"{z.id}|{h}"
        if not ds:
            add("todo", f"{nm_e}: no detector", f"{nm_a}: مفيش كاشف", ref)
            continue
        c = (cov or {}).get(ref)
        if h != "fire" and p.philosophy.gas_method == "prescriptive":
            add("ok", f"{nm_e}: {len(ds)} detectors by rule", f"{nm_a}: {len(ds)} كاشف بالقاعدة", ref)
        elif scenario_state(p, z, h) in ("none", "old") and (c or {}).get("source") != "Detect3D":
            old = scenario_state(p, z, h) == "old"
            add("todo", f"{nm_e}: " + ("the scenario answers are not confirmed for the layout as it is now: look at them again (step Effectiveness)" if old else "the scenario method is chosen but no scenario is entered (step Effectiveness)"),
                f"{nm_a}: " + ("إجابات السيناريوهات مش متأكدة على التوزيع الحالي: راجعها (خطوة الفعالية)" if old else "الطريقة سيناريوهات ومفيش سيناريو مكتوب (خطوة الفعالية)"), "@eff")
        elif c is None:
            add("todo", f"{nm_e}: coverage not calculated", f"{nm_a}: التغطية لسه ما اتحسبتش", ref)
        elif c.get("error"):
            add("todo", f"{nm_e}: not calculated. {c['error']}", f"{nm_a}: ما اتحسبتش. المنطقة أكبر من اللي ينفع يتحسب: راجع لو المقاسات اتكتبت بالمللي بدل المتر، أو قسّمها", ref)
        elif c.get("achieved") is None:
            add("warn", *((f"{nm_e}: Detect3D gave no share for 2 or more detectors - import the whole coverage table", f"{nm_a}: ‏Detect3D ما ادّاش نسبة كاشفين أو أكتر — استورد جدول التغطية كله")
                          if c.get("source") == "Detect3D" else (f"{nm_e}: the graded volume is empty", f"{nm_a}: الحجم المصنّف فاضي")), ref)
        elif c.get("source") == "Detect3D" and c["verdict"] == "FAIL":
            add("warn", f"{nm_e}: Detect3D gives only {c['achieved']:.0%} - \"Complete to the target\" adds the margin that is missing",
                f"{nm_a}: ‏Detect3D طلّع {c['achieved']:.0%} بس — \"كمّل لحد الهدف\" بيزود الفرق الناقص", ref)      # the "todo" is at the Detect3D step
        else:
            part = c["verdict"] == "MARGINAL"
            add("ok" if part or c["verdict"] == "PASS" else "todo", f"{nm_e}: {c['achieved']:.0%} of {c['target']:.0%}" + (" - accepted, EGPC §8.5" if part else "") + (" (Detect3D)" if c.get("source") == "Detect3D" else ""),
                f"{nm_a}: ‏{c['achieved']:.0%} من {c['target']:.0%}" + (" — مقبول، EGPC §8.5" if part else ""), ref)
        if h == "toxic" and p.philosophy.toxic_philosophy == "perimeter" and not (p.isa.get("perimeter") or "").strip():
            from .coverage import perimeter_cover
            edge = perimeter_cover(p, z, h)
            if edge < .9:
                add("warn", f"{nm_e}: only {edge:.0%} of the edge of the zone is watched, and the philosophy is the perimeter. The automatic layout fills the volume: place detectors along the edge, or write in the ISA check which sides matter",
                    f"{nm_a}: متغطي {edge:.0%} بس من حدود المنطقة، والفلسفة هي الحدود. التوزيع التلقائي بيملى الحجم: حط كواشف على الحد، أو اكتب في مراجعة ISA أنهي ناحية مهمة", ref)
        for t in (c or {}).get("blocked") or []:
            add("todo", f"{t}: something solid stands in the beam - move it or raise it", f"{t}: فيه جسم صلب في مسار الشعاع — حرّكه أو ارفعه", ref)
        if k2 and len(ds) == 1:
            add("warn", f"{nm_e}: 2ooN needs at least two detectors", f"{nm_a}: التصويت 2ooN محتاج كاشفين على الأقل", ref)
        for d in ds:
            u = PL.unsuitable(p, z, d)
            if u:
                add("todo", u[0], u[1], ref)
            if d.kind == "opgd":
                ln = ((d.x2 - d.x) ** 2 + (d.y2 - d.y) ** 2 + (d.z2 - d.z) ** 2) ** .5
                mx = R.GAS_DETECTOR_LIBRARY.get(d.model, {}).get("max_path_m", 120)
                if ln > mx or ln < .5:
                    add("warn", f"{d.tag}: path {ln:.0f} m (allowed 0.5 - {mx:g} m)", f"{d.tag}: طول المسار {ln:.0f} م (المسموح 0.5–{mx:g} م)", ref)
    lost = [d.tag for d in p.detectors if not p.zone(d.zone_id) and not any(z.x0 <= d.x <= z.x1 and z.y0 <= d.y <= z.y1 for z in p.zones)]
    if lost:
        add("warn", f"Outside every zone: {_few(lost)}", f"بره كل المناطق: {_few(lost)}", "lost")


def _d3d(p: Project, add, ranks, stale, cov=None):
    graded = [(z, h) for z in p.zones for h in HAZARDS if ranks[z.id][h].grade != "N/A"]
    have = [(z, h) for z, h in graded if results_for(p, z.id, h)]
    old = [(z, h) for z, h in graded if (z, h) not in have and results_for(p, z.id, h, False)]
    for z, h in have:
        c = cov[f"{z.id}|{h}"]
        if c["verdict"] == "FAIL" and c.get("source") == "Detect3D":
            add("todo", f"{z.name} / {HAZARD_EN[h]}: Detect3D gives {c['achieved']:.0%} of {c['target']:.0%} - improve the layout and run it again",
                f"{z.name} / {HAZARD_AR[h]}: ‏Detect3D طلّع {c['achieved']:.0%} من {c['target']:.0%} — حسّن التوزيع وشغّله تاني", "import")
            w, own, his = c.get("whole"), c.get("suite"), c.get("hand")
            if his is not None and own is not None and own - his > .05 and abs(c["achieved"] - his) < min(abs(c["achieved"] - own), abs(c["achieved"] - w) if w is not None else 9):
                add("warn", f"{z.name} / {HAZARD_EN[h]}: crowded zone - the null-zones of the hand-over leave ground in that is not graded (the suite gives {his:.0%} for that "
                    f"volume, {own:.0%} round the equipment). Compare with that figure before adding detectors",
                    f"{z.name} / {HAZARD_AR[h]}: منطقة زحمة، والـ Null-zones بتاعة التسليم سايبة مساحة مش مطلوبة (البرنامج بيطلّع لنفس الحجم {his:.0%}، وحوالين المعدات {own:.0%}). "
                    "قارن بالرقم ده قبل ما تزوّد كواشف", "handover")
            elif w is not None and own is not None and own - w > .05 and abs(c["achieved"] - w) < abs(c["achieved"] - own):
                add("warn", f"{z.name} / {HAZARD_EN[h]}: Detect3D seems to have graded the whole zone box (the suite gives {w:.0%} for it, {own:.0%} round the equipment). "
                    "Add the null-zones 'outside' of the hand-over workbook and run it again",
                    f"{z.name} / {HAZARD_AR[h]}: شكل Detect3D حسب صندوق المنطقة كله (البرنامج بيطلّع له {w:.0%}، وحوالين المعدات {own:.0%}). "
                    "ضيف الـ Null-zones اللي اسمها outside من ملف التسليم وشغّله تاني", "handover")
    for z, h in old:
        add("todo", f"{z.name} / {HAZARD_EN[h]}: the Detect3D result is out of date (zone, detectors, solids or target size changed since)",
            f"{z.name} / {HAZARD_AR[h]}: نتيجة Detect3D قديمة (المنطقة أو الكواشف أو العوائق أو حجم الهدف اتغيروا بعدها)", "import")
    if (rot := float(p.d3d_settings.get("rot_deg") or 0)) and abs(rot / 90 - round(rot / 90)) > 1e-6:
        add("warn", f"A grid rotation of {rot:g} deg cannot be given to Detect3D boxes: the hand-over is written in the frame of the study",
            f"دوران الشبكة {rot:g}° ماينفعش لصناديق Detect3D: ملف التسليم مكتوب بإحداثيات الدراسة", "handover")
    if stale:
        add("todo", "The 3D model changed after the results were imported: run Detect3D again", "الموديل 3D اتغير بعد استيراد النتائج: شغّل Detect3D تاني", "handover")
    if not have and not old:
        lv = "info" if p.info.phase == "feed" else "warn"
        return add(lv, "No Detect3D results yet: the built-in engine is a preliminary check", "لسه مفيش نتائج Detect3D: المحرك الداخلي تحقق مبدئي", "import", score=0)
    add("ok" if len(have) == len(graded) else "warn", f"Detect3D results for {len(have)} of {len(graded)} zone hazards",
        f"نتائج Detect3D لـ {len(have)} من {len(graded)} خطر", "import")


def _eff(p: Project, add, cov=None):
    if not p.effectiveness:
        return add("info", "Optional: needed only when a risk reduction is claimed for the F&G system (EGPC §3 leaves it out)",
                   "اختياري: مطلوب بس لو هتحسب تقليل خطورة لنظام F&G (خارج نطاق EGPC §3)", "")
    from .effectiveness import case_coverage, evaluate, study_arch
    for c in p.effectiveness:
        z = p.zone(c.zone_id)
        en, ar = f"{z.name if z else '-'} / {HAZARD_EN.get(c.hazard, c.hazard)}", f"{z.name if z else '-'} / {HAZARD_AR.get(c.hazard, c.hazard)}"
        cv = case_coverage(p, c, cov or {})
        rrf = c.frequency() / max(c.tolerable_freq, 1e-30)
        r = evaluate(c, cv, study_arch(p))
        if r.meets is None:
            add("info" if cov is None else "warn", f"{en}: needed RRF {rrf:.3g}, no verdict - {r.todo[0][0]}", f"{ar}: ‏RRF المطلوب {rrf:.3g}، ومفيش حكم — {r.todo[0][1]}", c.id)
        elif r.result == "OPEN":
            add("warn", f"{en}: no verdict - {r.todo[0][0]}", f"{ar}: مفيش حكم — {r.todo[0][1]}", c.id)
        else:
            slow = r.meets is False and r.mitigated_freq <= c.tolerable_freq
            add("ok" if r.meets else "warn", f"{en}: risk reduction {r.rrf:.3g} of {rrf:.3g}" + ("" if r.meets else f" - too slow: {r.response_s:g} s, allowed {c.t_allowed:g} s" if slow
                                                                                                else " - not enough: raise the coverage, the availability or the action, or add another layer"),
                f"{ar}: تقليل الخطورة {r.rrf:.3g} من {rrf:.3g}" + ("" if r.meets else f" — بطيء: {r.response_s:g} ث والمسموح {c.t_allowed:g} ث" if slow
                                                                  else " — مش كفاية: زوّد التغطية أو الإتاحة أو الإجراء، أو ضيف طبقة حماية تانية"), c.id)
        more = [t for t in r.todo if r.result != "OPEN" or t != r.todo[0]]
        if more:
            add("warn", f"{en}: {len(more)} entries still empty, e.g. {more[0][0]}", f"{ar}: {len(more)} خانة لسه فاضية، زي {more[0][1]}", c.id)
        if rrf > 10:
            much = bool(r.needed_cov and r.needed_cov > 1)
            need = "" if not r.needed_cov else " No coverage reaches it with this availability and action" if much else f" The coverage it needs is {r.needed_cov:.1%}, whatever the grade says"
            add("warn", f"{en}: needed RRF above 10 - IEC 61511 applies, and the grades of Annex A are not meant for it.{need}",
                f"{ar}: ‏RRF المطلوب أعلى من 10 — يطبق IEC 61511، ودرجات Annex A مش معمولة له." + ("" if not r.needed_cov else " مفيش تغطية توصّله بالإتاحة والإجراء دول" if much else f" التغطية المطلوبة {r.needed_cov:.1%} مهما كانت الدرجة"), c.id)


def _just(p: Project, add, cov=None):
    add("ok" if p.assumptions else "todo", f"Assumptions: {len(p.assumptions)}" if p.assumptions else "Write the first assumption",
        f"الافتراضات: {len(p.assumptions)}" if p.assumptions else "اكتب أول افتراض", "assumptions")
    blank = [d.topic or "?" for d in p.decisions if not d.why]
    if blank:
        add("todo", f"Decision without a reason: {_few(blank)}", f"قرار من غير سبب: {_few(blank)}", "decisions")
    if p.zones and p.equipment:
        from . import isa_check as IC
        rows = IC.check(p, cov)
        ask = IC.asks(rows)
        add("warn" if ask else "ok", f"ISA-TR84.00.07 check: {len(ask)} points only you can confirm" if ask else "ISA-TR84.00.07 check: every point is confirmed",
            f"مراجعة ISA-TR84.00.07: {_points_ar(len(ask))} محتاجة تأكيدك" if ask else "مراجعة ISA-TR84.00.07: كل النقط متأكدة", "isa", score=1 - len(ask) / max(len(rows), 1))


def _report(p: Project, add, cov=None):
    i = p.info
    cover = (("prepared_by", "prepared by", "المُعد"), ("doc_no", "document number", "رقم المستند"), ("checked_by", "checked by", "المراجع"))
    empty = [c for c in cover if not getattr(i, c[0])]
    add("warn" if empty else "ok", "Cover, still empty: " + ", ".join(c[1] for c in empty) if empty else "The cover is filled in",
        "الغلاف ناقص: " + "، ".join(c[2] for c in empty) if empty else "بيانات الغلاف كاملة", empty[0][0] if empty else "doc_no", score=1 - len(empty) / len(cover))
    parts = deliverables(p, cov)
    done, gap = sum(1 for d in parts if d["ok"]), next((d for d in parts if not d["ok"]), None)
    add("ok" if done == len(R.DELIVERABLES) else "todo", f"Missing in the report: {gap['en']}" if gap else f"Report parts: all {done} ready",
        f"ناقص في التقرير: {gap['ar']}" if gap else f"أجزاء التقرير: الـ {done} كلهم جاهزين", f"@{gap['ws']}" if gap else "write", score=done / len(R.DELIVERABLES))


def _points_ar(n: int) -> str:
    return "نقطة" if n == 1 else "نقطتين" if n == 2 else f"{n} نقط" if n < 11 else f"{n} نقطة"


def _few(tags, n=4):
    return ", ".join(tags[:n]) + (f" +{len(tags) - n}" if len(tags) > n else "")


def deliverables(p: Project, cov: dict | None = None) -> list[dict]:
    """The report parts of EGPC §9.2 and whether the study already has the content for them."""
    z, d = bool(p.zones), bool(p.detectors)
    if z and p.equipment and not d:  # every hazard tolerable without an F&G system: "no detection needed" is the result
        d = not any(r.grade != "N/A" for q in p.zones for r in rank_zone(p, q).values())
    maps = z and d
    for q in p.zones if maps and p.detectors else ():
        from .coverage import zone_detectors_for
        for h, r in rank_zone(p, q).items():
            c = (cov or {}).get(f"{q.id}|{h}")
            if r.grade != "N/A" and (not zone_detectors_for(p, q, h) or c and c.get("verdict") in ("FAIL", "-")):
                maps = False
    ok = {"philosophy": True, "areas": z, "method": True, "targets": z and bool(p.equipment), "maps": maps, "zones": z, "layout": d, "table": d,
          "assumptions": bool(p.assumptions), "software": True, "references": True}
    return [{"key": k, "en": en, "ar": ar, "ws": ws, "ok": ok[k]} for k, en, ar, ws in R.DELIVERABLES]


def governing(p: Project, cov: dict | None) -> dict:
    """The coverage that decides, for every graded hazard: the valid Detect3D result where there is one (it comes from the full
    3D model), else the calculation of the suite. Screen, report, register and drawing all read this."""
    from .report import verdict
    from .isa_check import scenario_state
    from .report_content import _result_for
    out = dict(cov or {})
    k2 = p.philosophy.two_oo_n()
    for z in p.zones:
        for h, r in rank_zone(p, z).items():
            if r.grade == "N/A" or not (results_for(p, z.id, h) or scenario_state(p, z, h)):
                continue
            src, one, two, _c0 = _result_for(p, z, h)
            v = two if k2 else one
            out[f"{z.id}|{h}"] = {**out.get(f"{z.id}|{h}", {}), "suite": out.get(f"{z.id}|{h}", {}).get("achieved"), "achieved": v, "target": r.target, "verdict": verdict(v, r.target, r.min_acceptable, r.strict), "source": "Detect3D" if src == "Detect3D" else "Scenarios"}
    return out


def guide(p: Project, cov: dict | None = None, stale: bool = False) -> dict:
    """Every step with its checks, and the next thing to do. ``cov``: {"zone|hazard": {"achieved", "target", "verdict"}}."""
    ranks = {z.id: rank_zone(p, z) for z in p.zones}
    cov = governing(p, cov)
    steps, nxt = [], None
    run = {"project": lambda a: _basis(p, a), "plant": lambda a: _model(p, a), "ranking": lambda a: _risk(p, a, ranks),
           "layout": lambda a: _coverage(p, a, ranks, cov), "d3d": lambda a: _d3d(p, a, ranks, stale, cov), "eff": lambda a: _eff(p, a, cov),
           "just": lambda a: _just(p, a, cov), "report": lambda a: _report(p, a, cov)}
    for sid, en, ar, sen, sar, ref in STEPS:
        items: list = []
        run[sid](lambda lv, e, a, at="", score=None: items.append({"lv": lv, "en": e, "ar": a, "at": at, "score": score}))
        lv = [i["lv"] for i in items]
        st = "todo" if "todo" in lv else "warn" if "warn" in lv else "ok" if "ok" in lv else "info"
        real = [i["score"] if i["score"] is not None else {"ok": 1.0, "warn": .6}.get(i["lv"], 0.0) for i in items if i["lv"] != "info"]
        for i in items:
            i.pop("score")
        steps.append({"id": sid, "en": en, "ar": ar, "sub_en": sen, "sub_ar": sar, "ref": ref, "state": st, "items": items,
                      "done": round(sum(real) / len(real), 3) if real else None})
        if nxt is None and "todo" in lv:
            it = next(i for i in items if i["lv"] == "todo")
            nxt = {"ws": sid, **it}
    if nxt is None:
        for s in steps:
            it = next((i for i in s["items"] if i["lv"] == "warn"), None)
            if it:
                nxt = {"ws": s["id"], **it}
                break
    part = [(s["done"], WEIGHT.get(s["id"], 1)) for s in steps if s["done"] is not None]
    left = [{"ws": s["id"], **i} for s in steps for i in s["items"] if i["lv"] in ("todo", "warn")]
    return {"read_with": READ_WITH, "steps": steps, "next": nxt, "open": left, "status": "preliminary" if left else "complete", "deliverables": deliverables(p, cov),
            "progress": 0.0 if not (p.zones or p.equipment) else round(sum(d * w for d, w in part) / max(sum(w for _d, w in part), 1), 3)}
