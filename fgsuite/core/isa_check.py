"""ISA-TR84.00.07-2018, clause by clause, against the study that is open: what the program can see for itself it judges, what only the
engineer can know it asks for once (``project.isa``: key -> reference or answer). The requirements are given in our own words; the
document is guidance and its text is not part of this program.

States: ok, part (accepted with a remark), open (something is missing), later (belongs to a later phase), na (does not apply). An item may
also answer "fail": calculated and not met, shown as open whatever is written beside it."""
from __future__ import annotations

from .model import Project
from .ranking import HAZARD_AR, HAZARD_EN, HAZARDS, rank_zone

STATE = {"ok": ("Met", "متحقق"), "part": ("Met with a remark", "متحقق بملاحظة"), "open": ("Open", "ناقص"), "later": ("Later phase", "مرحلة بعدين"),
         "na": ("Does not apply", "مش مطلوب هنا")}
ITEMS: list = []


def item(key, clause, en, ar, ask=("", "")):
    """``ask``: what the engineer may write as the answer; the item is met then."""
    def deco(fn):
        ITEMS.append({"key": key, "clause": clause, "en": en, "ar": ar, "ask": ask, "fn": fn})
        return fn
    return deco


class _Study:
    def __init__(self, p: Project, cov):
        from .workflow import governing
        self.p, self.ph = p, p.philosophy
        self.ranks = {z.id: rank_zone(p, z) for z in p.zones}
        self.cov = governing(p, cov)
        self.graded = [(z, h, self.ranks[z.id][h]) for z in p.zones for h in HAZARDS if self.ranks[z.id][h].grade != "N/A"]

    def has(self, h):
        return [z for z, q, _r in self.graded if q == h]

    def rows(self):
        return [(z, h, r, self.cov.get(f"{z.id}|{h}") or {}) for z, h, r in self.graded]


def _names(zs, n=4):
    v = list(dict.fromkeys(z if isinstance(z, str) else z.name for z in zs))
    return ", ".join(v[:n]) + (f" +{len(v) - n}" if len(v) > n else "")


@item("philosophy", "4.1, 4.3-4.5, 5", "The detection philosophy is fixed first: which hazard, at which size, by how many detectors, with which action.",
      "فلسفة الكشف تتحدد الأول: أنهي خطر، بأنهي حجم، بكام كاشف، وإيه الإجراء.",
      ("Document or meeting that fixed the philosophy", "المستند أو الاجتماع اللي حدد الفلسفة"))
def _philosophy(s):
    ph = s.ph
    mode = {"auto_action": "automatic action", "alarm_only": "alarm only", "mixed": "mixed"}.get(ph.action_mode, ph.action_mode)
    from .model import Philosophy
    d = Philosophy()
    own = any(getattr(ph, k) != getattr(d, k) for k in ("action_mode", "alarm_voting", "action_voting", "fire_philosophy", "gas_philosophy", "toxic_philosophy", "coverage_basis"))
    if not own:
        return "part", "as the program sets it: automatic action by two detectors, incipient fire, gas accumulation. Say who confirmed it", "زي ما البرنامج حاططها: إجراء تلقائي بكاشفين، حريق مبكر، تراكم غاز. اكتب مين أكّدها", "@project:philosophy"
    return "ok", f"{mode}; alarm {ph.alarm_voting}, action {ph.action_voting}; coverage measured at {ph.target_voting()}", f"تغطية متقاسة على {ph.target_voting()}", "@project:philosophy"


@item("sources", "4.6.2", "Every area with its equipment, fluid and conditions, and the places a release can start.", "كل منطقة بمعداتها والمائع وظروفه، والأماكن اللي ممكن يبدأ منها التسريب.")
def _sources(s):
    n, wait = sum(1 for q in s.p.leak_sources if q.confirmed), sum(1 for q in s.p.leak_sources if not q.confirmed)
    e = len(s.p.equipment)
    if not e or not s.p.zones:
        return "open", "no equipment or no zone yet", "لسه مفيش معدات أو مناطق", "@plant:equipment"
    if not n or wait:
        return "part", f"{e} equipment items; {n} leak sources confirmed, {wait} proposed", f"{e} معدة؛ {n} مصدر تسريب مؤكد و{wait} مقترح", "@plant:leak_sources"
    return "ok", f"{e} equipment items, {n} confirmed leak sources", f"{e} معدة و{n} مصدر تسريب مؤكد", "@plant:leak_sources"


@item("ranking", "4.6.2-4.6.5, Annex A", "The hazard of every zone is ranked by one stated method; a grade set by hand has its reason.",
      "خطر كل منطقة متصنف بطريقة واحدة مكتوبة، وأي درجة متعدلة يدوي ليها سبب.")
def _ranking(s):
    if not s.ranks:
        return "open", "nothing ranked yet", "لسه مفيش تصنيف", "@plant:zones"
    bad = [z.name for z, h, r in s.graded if r.overridden and not any(d.topic.startswith("Grade override") and h in d.topic and d.zone in (z.name, "") for d in s.p.decisions)]
    if bad:
        return "open", f"grade set by hand without a reason: {_names(bad)}", f"درجة متعدلة يدوي من غير سبب: {_names(bad)}", "@ranking"
    return "ok", f"{len(s.graded)} zone hazards graded (Annex A = EGPC Annex C)", f"{len(s.graded)} خطر متصنف", "@ranking"


@item("calibration", "4.6, Annex A", "The scores of a semi-quantitative ranking are typical: they are compared with the risk criteria of the company.",
      "أرقام التصنيف نموذجية: لازم تتقارن بمعايير الخطورة بتاعة الشركة.", ("Company procedure or meeting that accepted the ranking table", "إجراء الشركة أو الاجتماع اللي وافق على جدول التصنيف"))
def _calibration(s):
    return ("open", "not said which risk criteria of the company accept the ranking table", "مش مكتوب مين في الشركة وافق على جدول التصنيف", "") if s.graded else ("na", "", "", "")


@item("cold", "Annex A, Fig. A.3", "A liquid kept cold that boils at ambient temperature is ranked as a gas.", "السايل المبرّد اللي بيغلي في حرارة الجو بيتصنف غاز.")
def _cold(s):
    a = s.p.info.ambient_c
    c = [e.tag for e in s.p.equipment if e.nbp_c is not None and e.temp_c <= e.nbp_c < a]
    hand = [e.tag for e in s.p.equipment if e.tag in c and e.phase not in ("auto", "gas")]
    if hand:
        return "fail", f"set to liquid by hand, but it boils at {a:g} °C ambient: {_names(hand)}", f"متحددة سايل باليد، لكنها بتغلي عند {a:g} °م: {_names(hand)}", "@plant:equipment"
    return ("ok", f"ranked as gas at {a:g} °C ambient: {_names(c)}", f"محسوبة غاز عند {a:g} °م: {_names(c)}", "@plant:equipment") if c else ("na", "no liquid is kept below its boiling point", "مفيش سايل محفوظ تحت نقطة غليانه", "")


@item("astar", "Annex A.8, Fig. A.10-A.12", "Grade A* asks for more than 90 %, for a further risk study (QRA) and for a stated availability and mitigation.",
      "درجة A* محتاجة أكتر من 90%، ودراسة خطورة إضافية (QRA)، وإتاحة وتخفيف محددين.", ("Number of the QRA or risk study", "رقم دراسة الـ QRA"))
def _astar(s):
    z = [q for q, _h, r in s.graded if r.grade == "A*"]
    return ("open", f"no risk study named for {_names(z)}", f"مفيش دراسة خطورة مكتوبة لـ {_names(z)}", "@ranking") if z else ("na", "no zone with grade A*", "مفيش منطقة A*", "")


@item("targets", "4.6.6, 4.6.8, Annex A.8", "The coverage of every zone reaches its target: more than 90 %, 90 %, 80 %, 60 % for A*, A, B, C.",
      "تغطية كل منطقة توصل لهدفها: أكتر من 90% و90% و80% و60% لـ A* وA وB وC.")
def _targets(s):
    rows = s.rows()
    if not rows:
        return "na", "no graded hazard", "مفيش خطر متصنف", ""
    miss = [f"{z.name} ({h})" for z, h, _r, c in rows if c.get("achieved") is None]
    bad = [f"{z.name} ({h})" for z, h, _r, c in rows if c.get("verdict") == "FAIL"]
    if bad or miss:
        return "open", (f"below the target: {_names(bad)}" if bad else "") + ("; " if bad and miss else "") + (f"not calculated: {_names(miss)}" if miss else ""), \
            (f"تحت الهدف: {_names(bad)}" if bad else "") + (" · " if bad and miss else "") + (f"لسه ما اتحسبش: {_names(miss)}" if miss else ""), "@layout"
    part = [f"{z.name} ({h})" for z, h, _r, c in rows if c.get("verdict") == "MARGINAL"]
    if part:
        return "part", f"accepted from 80 % under EGPC-PSM-GL-017 §8.5, which is below the ISA target: {_names(part)}", f"مقبول من 80% حسب EGPC §8.5، وده أقل من هدف ISA: {_names(part)}", "@layout"
    return "ok", f"all {len(rows)} zone hazards reach the target", f"كل الـ {len(rows)} وصلوا للهدف", "@layout"


@item("toxic_cloud", "4.5, 4.6.3, Annex A.8.3", "The toxic cloud follows from the distance to an injury end point (ERPG, IDLH), or is chosen directly with a reason.",
      "سحابة الغاز السام جاية من مسافة حد الإصابة (ERPG أو IDLH)، أو متختارة مباشرة بسبب.", ("Basis of the cloud size: dispersion study, or the direct choice of the company", "أساس حجم السحابة: دراسة تشتت، أو اختيار الشركة"))
def _toxic(s):
    z = s.has("toxic")
    return ("open", f"no basis given for the toxic cloud of {_names(z)}", f"مفيش أساس مكتوب للسحابة السامة في {_names(z)}", "@ranking") if z else ("na", "no toxic zone", "مفيش منطقة سامة", "")


@item("release", "4.4, 4.5, Tables 2 and 3", "Release philosophy: detectors stand close enough to notice the design cloud at every source.",
      "فلسفة كشف التسريب: الكواشف قريبة كفاية إنها تلاحظ السحابة عند كل مصدر.")
def _release(s):
    use = [h for h, on in (("gas", s.ph.gas_philosophy == "release"), ("toxic", s.ph.toxic_philosophy == "release")) if on and s.has(h)]
    if not use:
        return "na", "not the philosophy of this study", "مش فلسفة الدراسة دي", ""
    from .coverage import leak_gas_reach
    lost = [q.tag for q in s.p.leak_sources if q.confirmed and not any(z.x0 <= q.x <= z.x1 and z.y0 <= q.y <= z.y1 for z in s.p.zones)]
    if lost:
        return "open", f"confirmed leak sources outside every zone: {_names(lost)}", f"مصادر تسريب مؤكدة برّه كل المناطق: {_names(lost)}", "@plant:leak_sources"
    v = [q for q in leak_gas_reach(s.p) if q[1] in use]
    if not v:
        return "part", "no confirmed leak source to check it with", "مفيش مصدر تسريب مؤكد نراجع عليه", "@plant:leak_sources"
    bad = [q[0].tag for q in v if not q[2]]
    return ("open", f"no detector notices the design cloud at {_names(bad)}", f"مفيش كاشف بيلاحظ السحابة عند {_names(bad)}", "@layout") if bad else \
        ("ok", f"the design cloud is noticed at every confirmed source ({len(v)})", f"السحابة بتتلاحظ عند كل الـ {len(v)} مصدر", "@layout")


@item("fire_places", "A.1, B.5.1 (3, 4, 7), D.2", "The equipment and the leak sources watched for fire are named, with the boundary round them.",
      "المعدات ومصادر التسريب اللي بنراقبها للحريق متحددة، ومعاها المسافة حواليها.", ("Why the welded pipe is not watched for fire", "ليه الماسورة الملحومة مش متراقبة للحريق"))
def _fire_places(s):
    from .coverage import release_wanted, source_basis
    z = s.has("fire")
    if not z:
        return "na", "no fire zone", "مفيش منطقة حريق", ""
    none = [q for q in z if release_wanted(s.p, q, "fire") and not source_basis(s.p, q, "fire")]
    if none:
        return "part", f"no leak source or equipment known in {_names(none)}: the whole volume is graded", f"مفيش مصدر تسريب أو معدة معروفة في {_names(none)}: الحجم كله محسوب", "@plant:leak_sources"
    use = [q for q in z if source_basis(s.p, q, "fire")]
    if use and any(r.include for r in s.p.pipe_runs):
        return "part", f"graded round the sources, not along the welded pipe: {_names(use)}", f"محسوب حوالين المصادر، مش على طول الماسورة الملحومة: {_names(use)}", "@layout"
    return "ok", "every item with a fire grade is graded" if not use else f"graded round the sources: {_names(use)}", "كل حاجة ليها درجة حريق محسوبة" if not use else f"محسوب حوالين المصادر: {_names(use)}", "@layout"


@item("migration", "4.4 Table 2, B.5.2", "Release philosophy: gas that the wind carries away from the sources is thought of (ignition sources, people, air intakes nearby).",
      "فلسفة كشف التسريب: الغاز اللي الهوا بياخده بعيد عن المصدر محسوب حسابه (مصادر اشتعال، ناس، مآخذ هوا قريبة).",
      ("What lies downwind, and the perimeter detection or why none is needed", "إيه الموجود في اتجاه الهوا، وكواشف الحدود أو ليه مش محتاجينها"))
def _migration(s):
    from .coverage import source_basis
    z = [q for q in s.has("gas") if source_basis(s.p, q, "gas")]
    if not z:
        return "na", "gas is looked for in the whole volume", "الغاز بيتدوّر عليه في الحجم كله", ""
    tight = [q for q in z if q.congestion == "high"]
    if tight:
        return "open", f"high congestion, where gas can collect: grade the whole volume or say why not: {_names(tight)}", f"ازدحام عالي والغاز ممكن يتجمع: احسب الحجم كله أو اكتب السبب: {_names(tight)}", "@project:philosophy"
    return "part", f"the coverage is that round the sources only: {_names(z)}", f"التغطية محسوبة حوالين المصادر بس: {_names(z)}", "@project:philosophy"


@item("wind", "B.5.2, B.4.2", "Outdoors the layout follows the prevailing wind and still holds in low wind.",
      "في الهوا الطلق: التوزيع ماشي مع الريح السايدة، وبرضه نافع لما الريح تهدى.")
def _wind(s):
    from . import wind as WD
    z = [(q, h) for h in ("gas", "toxic") for q in s.has(h) if WD.release_points(s.p, q, h) and WD.wanted(s.p, q, h)]
    if not z:
        off = WD.settings(s.p)["use"] == "off" and any(not q.indoor for h in ("gas", "toxic") for q in s.has(h))
        return ("open", "the wind is switched off for this study: say why", "الريح مقفولة في الدراسة دي: اكتب ليه", "@layout") if off else \
            ("na", "the volume decides, whatever the wind (EGPC 8.2.2.1)", "الحجم هو اللي بيحكم مهما كانت الريح (EGPC 8.2.2.1)", "")
    st = WD.settings(s.p)
    w = [(q, WD.coverage(s.p, q, h)) for q, h in z]
    txt = ", ".join(f"{q.name} {v['achieved']:.0%}" for q, v in w[:4])
    if not st["given"]:
        return "part", f"wind direction not entered, all directions count alike: {txt}", f"اتجاه الريح مش مكتوب، فكل الاتجاهات زي بعض: {txt}", "@layout"
    lost = [k for _q, v in w for k, c in v["by_source_one"].items() if c <= 0]
    if lost:
        return "open", f"nobody notices these sources in any wind: {_names(lost)}", f"محدش بيلاحظ المصادر دي في أي ريح: {_names(lost)}", "@layout"
    low = [f"{q.name} {v['achieved']:.0%}" for (q, h), (_q, v) in zip(z, w) if st["use"] == "target" and v["achieved"] < s.ranks[q.id][h].target - 1e-6]
    if low:
        return "open", f"the wind was made a target and is below it: {_names(low)}", f"الريح متظبطة تبقى هدف ولسه تحته: {_names(low)}", "@layout"
    return "ok", f"calm {st['calm']:.0%}; share of source x wind that is noticed: {txt}", f"سكون {st['calm']:.0%}؛ المكتشف من كل مصدر × ريح: {txt}", "@layout"


@item("perimeter", "4.4, 4.5, B.5.2", "Perimeter philosophy: gas that leaves the area towards people or intakes is noticed at its edge.",
      "فلسفة الحدود: الغاز اللي خارج من المنطقة ناحية الناس أو المآخذ يتكشف عند الحد.", ("Which sides matter and why (wind, people, intakes)", "أنهي ناحية مهمة وليه (رياح، ناس، مآخذ)"))
def _perimeter(s):
    z = s.has("toxic") if s.ph.toxic_philosophy == "perimeter" else []
    if not z:
        return "na", "not the philosophy of this study", "مش فلسفة الدراسة دي", ""
    from .coverage import perimeter_cover
    v = [(q.name, perimeter_cover(s.p, q, "toxic")) for q in z]
    t, low = "; ".join(f"{n}: {c:.0%}" for n, c in v), min(c for _n, c in v)
    return "ok" if low >= .9 else "open" if low > 0 else "fail", f"share of the edge of the zone that is watched at 1.5 m height: {t}", f"نسبة حدود المنطقة المتغطية على ارتفاع 1.5 م: {t}", "@layout"


@item("developed", "4.3, Tables 1 and 5", "Developed-fire philosophy: the design fire is the larger one, and the plant and people can stand it until then.",
      "فلسفة الحريق المتطور: الحريق التصميمي هو الأكبر، والمكان والناس يستحملوا لحد وقتها.", ("Why a developed fire is accepted, and its size", "ليه الحريق المتطور مقبول، وحجمه"))
def _developed(s):
    if s.ph.fire_philosophy != "developed" or not s.has("fire"):
        return "na", "incipient fire", "حريق مبكر", ""
    z = [q for q in s.has("fire") if q.fire_rho_kw is None]
    return ("open", f"the design fire is still the one of the grade: {_names(z)}", f"الحريق التصميمي لسه بتاع الدرجة: {_names(z)}", "@ranking") if z else ("ok", "own design fire in every fire zone", "كل منطقة ليها حريق تصميمي", "@ranking")


@item("fuel", "B.2.2, B.5.1", "The range of the flame detectors is the tested one for the fuel that burns here.", "مدى كواشف اللهب هو المختبر للوقود اللي هنا.",
      ("Data sheet, manual or certificate with the range for this fuel", "الداتا شيت أو الشهادة اللي فيها المدى للوقود ده"))
def _fuel(s):
    f = sorted({e.fluid for z in s.has("fire") for e in s.p.zone_equipment(z.id, "fire") if e.fluid and e.fluid.lower() not in ("n-heptane", "heptane")})
    if not f or not any(d.kind == "flame" for d in s.p.detectors):
        return "na", "", "", ""
    return "open", f"the ranges are for n-heptane; confirm them for {_names(f)}", f"المدى مكتوب لـ n-heptane؛ أكّده لـ {_names(f)}", "@layout"


@item("optical", "B.2.2, B.3.2", "Fog, dust, dirt and sun take away range: the loss is estimated or excluded.", "الضباب والتراب والشمس بيقللوا المدى: لازم يتقدّر النقص أو يتنفي.",
      ("Conditions of the site, or why there is no loss", "ظروف الموقع، أو ليه مفيش نقص"))
def _optical(s):
    if not any(d.kind in ("flame", "opgd") for d in s.p.detectors):
        return "na", "", "", ""
    f = [z for z in s.has("fire") if z.optical < 1]
    if f:
        t = "; ".join(f"{z.name}: {z.optical:.0%}" + (f" ({z.optical_note})" if z.optical_note else "") for z in f)
        return "ok" if all(z.optical_note for z in f) else "open", f"range counted: {t}" + ("" if all(z.optical_note for z in f) else " - write why"), f"المدى المحسوب: {t}", "@ranking"
    return "open", "the full range is counted everywhere: say that the air is clean, or lower the range of the zone", "المدى محسوب كامل: قول إن الجو نضيف، أو قلل مدى المنطقة", "@ranking"


@item("setpoints", "4.6.8, B.3.1, B.5.2", "The coverage is calculated with the set points the detectors will have, and the design cloud is rich enough to reach them.",
      "التغطية محسوبة بنقط الضبط الحقيقية، والسحابة التصميمية تركيزها يوصل لها.")
def _setpoints(s):
    from .coverage import cloud_conc, set_point
    g = [d for d in s.p.detectors if d.kind in ("point_gas", "opgd", "toxic")]
    if not g:
        return "na", "no gas detector", "مفيش كاشف غاز", ""
    w = {d.tag: set_point(s.p, d) for d in g}
    unit, own = [t for t, v in w.items() if v[1] == "unit"], [d.tag for d in g if w[d.tag][1] == "own" and d.kind != "toxic"]
    act = s.ph.basis() == "action"
    high = [d.tag for d in g if d.kind == "toxic" and w[d.tag][0] > (s.ph.toxic_action_ppm if act else s.ph.toxic_alarm_ppm) + 1e-9]
    if high:
        return "open", f"set higher than the study, whose toxic cloud is the one that is mapped, so they would notice less than shown: {_names(high)}", \
            f"نقطة ضبطها أعلى من الدراسة، والسحابة السامة المحسوبة بتاعة الدراسة، يعني هتلاحظ أقل من المكتوب: {_names(high)}", "@layout"
    blind = [d.tag for d in g if d.kind == "point_gas" and w[d.tag][0] > 100 * cloud_conc(s.p)]
    if unit or blind:
        return "open", (f"unit of the set point not understood, the one of the study is used: {_names(unit)}" if unit else "") + ("; " if unit and blind else "") \
            + (f"the design cloud ({cloud_conc(s.p):g} LEL) never reaches the set point of {_names(blind)}" if blind else ""), \
            (f"وحدة نقطة الضبط مش مفهومة: {_names(unit)}" if unit else "") + (f" السحابة ({cloud_conc(s.p):g} LEL) مش بتوصل لنقطة ضبط {_names(blind)}" if blind else ""), "@layout"
    return "ok", f"own set points are used for {_names(own)}" if own else "the set points of the study are used for every detector", \
        f"{len(own)} كاشف بنقطة ضبط خاصة بيه ومحسوبة: {_names(own)}" if own else "نقط ضبط الدراسة لكل الكواشف", "@project:setpoints"


@item("mapping", "4.6.8, Annex B", "Coverage comes from a computer model with the real position, aim, voting and the solids in the way.",
      "التغطية من موديل كمبيوتر بالمكان والاتجاه والتصويت الحقيقي والعوائق.")
def _mapping(s):
    if not s.graded:
        return "na", "", "", ""
    from .integrity import results_for
    n = sum(1 for z, h, _r in s.graded if results_for(s.p, z.id, h))
    solid = len(s.p.obstacles) + len(s.p.pipe_runs) + sum(1 for e in s.p.equipment if e.solid)
    if n == len(s.graded):
        return "ok", f"Detect3D result for every zone hazard; {solid} solids in the model", f"نتيجة Detect3D لكل المناطق؛ {solid} عائق في الموديل", "@d3d"
    return "later" if s.p.info.phase == "feed" else "part", f"calculated by this program ({solid} solids); Detect3D result for {n} of {len(s.graded)}", \
        f"محسوبة بالبرنامج ({solid} عائق)؛ ونتيجة Detect3D لـ {n} من {len(s.graded)}", "@d3d"


@item("scenario", "4.6.8, B.4", "Scenario mapping: the leaks, their frequencies and the wind are listed, and the share that is found meets the target.",
      "طريقة السيناريوهات: التسريبات وتكرارها والرياح مكتوبين، والنسبة المكتشفة توصل للهدف.")
def _scenario(s):
    if s.ph.gas_method != "scenario" or not (s.has("gas") or s.has("toxic")):
        return "na", "volumetric method", "الطريقة الحجمية", ""
    zs = [(z, h) for z, h, _r in s.graded if h != "fire"]
    none = [f"{z.name} ({h})" for z, h in zs if scenario_state(s.p, z, h) == "none"]
    old = [f"{z.name} ({h})" for z, h in zs if scenario_state(s.p, z, h) == "old"]
    if none or old:
        return "open", (f"no scenario for {_names(none)}" if none else "") + ("; " if none and old else "") + (f"not confirmed for the layout as it is now: {_names(old)}" if old else ""), \
            (f"مفيش سيناريو لـ {_names(none)}" if none else "") + (f" إجابات محتاجة تأكيد على التوزيع الحالي: {_names(old)}" if old else ""), "@eff"
    return "ok", "the scenarios decide the verdict of gas and toxic gas", "السيناريوهات هي اللي بتحكم", "@eff"


@item("cfd", "B.4, Annex E", "Dispersion results can be trusted: validated tool, able people, stated assumptions, enough leaks and winds, ventilation on and off.",
      "نتايج التشتت يتوثق فيها: برنامج مختبر، ناس فاهمة، افتراضات مكتوبة، تسريبات ورياح كفاية، والتهوية شغالة ومقفولة.",
      ("Report of the dispersion study: tool, assumptions, number of cases", "تقرير دراسة التشتت: البرنامج والافتراضات وعدد الحالات"))
def _cfd(s):
    zs = [z for z in s.has("gas") + s.has("toxic") if any(q.zone_id == z.id for q in s.p.scenarios)]
    if s.ph.gas_method != "scenario" or not zs:
        return "na", "", "", ""
    few = [z for z in zs if sum(1 for q in s.p.scenarios if q.zone_id == z.id) < 16]
    return "open", "no dispersion study named" + (f"; fewer than 16 scenarios in {_names(few)}, a percentage from a few runs says little" if few else ""), \
        "مفيش دراسة تشتت مكتوبة" + (f"؛ وأقل من 16 سيناريو في {_names(few)}، والنسبة من حالات قليلة مش معبّرة" if few else ""), "@eff"


@item("intake", "4.3 Table 1, 4.4, B.5.2", "Where people or ignition sources are indoors, the air intakes are watched and the fans that must start or stop are named.",
      "لو فيه ناس أو مصادر اشتعال جوه مبنى: مآخذ الهوا متراقبة، والمراوح اللي لازم تشتغل أو تقف مكتوبة.", ("Detectors at the intakes and the ventilation action, or why none is needed", "الكواشف عند المآخذ وإجراء التهوية، أو ليه مش محتاج"))
def _intake(s):
    z = [q for q, _h, _r in s.graded if q.indoor]
    return ("open", f"indoor zone: {_names(z)}", f"منطقة جوه مبنى: {_names(z)}", "@layout") if z else ("na", "", "", "")


@item("suitable", "B.5.1, B.5.2", "Each detector suits its place: kind, height, ambient conditions, access for testing.", "كل كاشف مناسب لمكانه: النوع والارتفاع والظروف والوصول للاختبار.")
def _suitable(s):
    from .coverage import zone_detectors_for
    from .placement import unsuitable
    if not s.p.detectors:
        return "na" if not s.graded else "open", "no detector yet", "لسه مفيش كواشف", "@layout"
    bad = sorted({d.tag for z, h, _r in s.graded for d in zone_detectors_for(s.p, z, h) if unsuitable(s.p, z, d)})
    return ("open", f"kind or height does not suit: {_names(bad)}", f"النوع أو الارتفاع مش مناسب: {_names(bad)}", "@layout") if bad else \
        ("ok", "kind and height suit the gas and the place; access is checked on site", "النوع والارتفاع مناسبين؛ والوصول بيتراجع في الموقع", "@layout")


def _cases(s):
    from .effectiveness import case_coverage, evaluate, study_arch
    return [(c, evaluate(c, case_coverage(s.p, c, s.cov), study_arch(s.p))) for c in s.p.effectiveness]


@item("effect", "4.6.5, 4.6.6, 4.6.11", "Where a risk reduction is claimed, coverage x availability x mitigation brings the frequency below the tolerable one.",
      "لو بنحسب تقليل خطورة: التغطية × الإتاحة × التخفيف ينزّلوا التكرار تحت المقبول.")
def _effect(s):
    v = _cases(s)
    if not v:
        return "na", "no risk reduction is claimed for the F&G system", "مفيش تقليل خطورة محسوب لنظام F&G", "@eff"
    n = {k: sum(1 for _c, r in v if r.result == k) for k in ("PASS", "FAIL", "OPEN")}
    return "ok" if n["PASS"] == len(v) else "open", f"{n['PASS']} of {len(v)} cases reach it, {n['FAIL']} do not, {n['OPEN']} cannot be said yet", \
        f"{n['PASS']} من {len(v)} وصلوا، {n['FAIL']} لأ، {n['OPEN']} لسه مش معروف", "@eff"


@item("srs", "4.6.7, 4.6.9, 4.6.10, 4.6.11", "Each function has its requirements written: availability and what confirms it, response time, trip mode, shared equipment, mitigation basis.",
      "كل وظيفة متطلباتها مكتوبة: الإتاحة واللي بيأكدها، زمن الاستجابة، نوع الـ Trip، المعدات المشتركة، أساس التخفيف.")
def _srs(s):
    v = _cases(s)
    if not v:
        return "na", "no risk reduction is claimed", "مفيش تقليل خطورة محسوب", "@eff"
    n = sum(len(r.todo) for _c, r in v)
    return ("open", f"{n} entries are still empty in {sum(1 for _c, r in v if r.todo)} cases", f"{n} خانة لسه فاضية", "@eff") if n else ("ok", "all filled", "كلها مكتوبة", "@eff")


@item("response", "4.6.7, 4.6.11", "The alarm or action comes in time: before the hazard outgrows what the action can handle, and with time for people to leave.",
      "الإنذار أو الإجراء بييجي في وقته: قبل ما الخطر يكبر عن قدرة الإجراء، ووقت كفاية للناس تخرج.", ("Response time and the time available, with source", "زمن الاستجابة والوقت المتاح، والمصدر"))
def _response(s):
    if not s.graded:
        return "na", "", "", ""
    v = _cases(s)
    late = [(c, r) for c, r in v if r.response_s is not None and c.t_allowed and r.response_s > c.t_allowed]
    if late:
        t = "; ".join(f"{r.response_s:g} s of {c.t_allowed:g} s" for c, r in late[:3])
        return "fail", f"too slow: {t}", f"أبطأ من المسموح: \u2066{t}\u2069", "@eff"
    if v and all(c.response_known() for c, r in v):
        return "ok", "; ".join(f"{r.response_s:g} s of {c.t_allowed:g} s" for c, r in v[:3]), "الأزمنة مكتوبة في الحالات", "@eff"
    return "later" if s.p.info.phase == "feed" else "open", "response time not stated, or only in part", "زمن الاستجابة مش مكتوب أو ناقص", "@eff"


@item("asbuilt", "5.3", "After installation: kind, position, height and aim are checked on site and the coverage is calculated again with what was built.",
      "بعد التركيب: النوع والمكان والارتفاع والاتجاه يتراجعوا في الموقع والتغطية تتحسب تاني على المنفّذ.", ("Number of the field check, with its date", "رقم محضر المراجعة وتاريخه"))
def _asbuilt(s):
    if not s.p.detectors:
        return "na", "", "", ""
    return "later" if s.p.info.phase != "existing" else "open", "no field check recorded", "مفيش مراجعة موقع مسجلة", ""


@item("review", "5.4, 5.5", "The mapping is repeated after a change and looked at again at a fixed interval.", "الـ Mapping بيتعاد بعد أي تغيير وبيتراجع كل فترة ثابتة.",
      ("Interval or next date, and who keeps it", "كل قد إيه أو التاريخ الجاي، ومين المسؤول"))
def _review(s):
    return ("na", "", "", "") if not s.p.detectors else ("later" if s.p.info.phase == "feed" else "open", "no interval stated", "الفترة مش مكتوبة", "")


def scenario_hazard(p: Project, z, q) -> str:
    """The hazard a scenario is about: as said, else the one the zone is graded for, flammable gas first."""
    if q.hazard:
        return q.hazard
    if not z.covers("gas"):
        return "toxic"
    if not z.covers("toxic"):
        return "gas"
    r = rank_zone(p, z)
    return "toxic" if r["gas"].grade == "N/A" != r["toxic"].grade else "gas"


def scenarios_of(p: Project, z, hazard: str) -> list:
    return [q for q in p.scenarios if q.zone_id == z.id and scenario_hazard(p, z, q) == hazard]


def scenario_stamp(p: Project, z, hazard: str) -> str:
    """What an answer "the detectors see this leak" depends on: the layout, the set points and the conditions of the source."""
    import hashlib
    from .coverage import set_point, zone_detectors_for
    from .integrity import fingerprint
    sp = sorted([d.kind, *(round(float(v), 4) + 0.0 for v in (d.x, d.y, d.z, set_point(p, d)[0]))] for d in zone_detectors_for(p, z, hazard))
    src = sorted([str(e.fluid), *(round(float(v or 0), 2) + 0.0 for v in (e.pressure_psig, e.temp_c, e.h2s_ppm))] for e in p.zone_equipment(z.id))
    return hashlib.sha1(repr((fingerprint(p, z, hazard), p.philosophy.basis(), sp, src)).encode()).hexdigest()[:16]


def scenario_state(p: Project, z, hazard: str) -> str:
    """How far the scenarios can judge a hazard of a zone: "" (the study does not use them) | none | old | ok."""
    if p.philosophy.gas_method != "scenario" or hazard == "fire":
        return ""
    v = scenarios_of(p, z, hazard)
    if not v or sum(q.frequency * q.weight for q in v) <= 0:
        return "none"
    now = scenario_stamp(p, z, hazard)
    return "old" if any(q.sig != now for q in v) else "ok"         # without a stamp nobody said which layout was looked at


def scenarios_stale(p: Project, z) -> bool:
    """The detectors or the zone changed after the scenarios of this zone were answered."""
    return any(scenario_state(p, z, h) == "old" for h in ("gas", "toxic") if z.covers(h))


def scenario_result(p: Project, z, hazard: str) -> tuple | None:
    """(>= 1 detector, >= 2 detectors) of the scenarios of a zone, when the study is judged on them; None: nothing valid. No answer
    makes more detectors than there are."""
    if scenario_state(p, z, hazard) != "ok":
        return None
    from .coverage import scenario_coverage, zone_detectors_for
    v, n = scenarios_of(p, z, hazard), len(zone_detectors_for(p, z, hazard))
    return scenario_coverage(v, "1ooN") if n else 0.0, scenario_coverage(v, "2ooN") if n > 1 else 0.0


def confirm_scenarios(p: Project, zone_id: str) -> None:
    """The engineer looked at the answers of a zone again and they hold for the layout as it is now."""
    z = p.zone(zone_id)
    for q in p.scenarios if z else []:
        if q.zone_id == zone_id:
            q.sig = scenario_stamp(p, z, scenario_hazard(p, z, q))


def stamp_scenarios(old: Project, new: Project, seen: dict | None = None, undone: bool = False) -> None:
    """Remembers the layout an answer about a scenario was given for, at the moment the answer changes. The page does not hold the
    stamps: those of ``old`` stay. ``seen`` keeps the stamps of earlier answers: one that comes back by undo is not a new answer."""
    seen = {} if seen is None else seen
    key = lambda q: (q.id, q.detected_1oon, q.detected_2oon, q.zone_id, q.hazard)  # noqa: E731
    was = {q.id: q for q in old.scenarios}
    seen.update((key(q), q.sig) for q in old.scenarios)
    for q in new.scenarios:
        w, z = was.get(q.id), new.zone(q.zone_id)
        if w is not None and key(w) == key(q):
            q.sig = w.sig
        elif undone:
            q.sig = seen.get(key(q), "")
        elif z is not None and (w is not None or not q.sig):
            q.sig = scenario_stamp(new, z, scenario_hazard(new, z, q))


def check(p: Project, cov: dict | None = None) -> list[dict]:
    """[{key, clause, en, ar, state, note, note_ar, at, ask, ask_ar, answer}] in the order of the document."""
    s, out = _Study(p, cov), []
    for i in ITEMS:
        st, note, note_ar, at = i["fn"](s)
        ans = (p.isa.get(i["key"]) or "").strip() if i["ask"][0] else ""
        if st == "fail":                           # calculated, and not met: words do not change that
            st = "open"
        elif ans and st in ("open", "later", "part"):
            st = "part" if i["key"] == "perimeter" else "ok"
            if note.startswith("no "):             # "no interval stated" is not true beside the answer that states it
                note = note_ar = ""
        out.append({"key": i["key"], "clause": i["clause"], "en": i["en"], "ar": i["ar"], "state": st, "note": note, "note_ar": note_ar, "at": at,
                    "ask": i["ask"][0], "ask_ar": i["ask"][1], "answer": ans})
    return out


def asks(rows: list) -> list:
    """What only the engineer can answer and has not answered yet."""
    return [r for r in rows if r["ask"] and r["state"] == "open"]


__all__ = ["ITEMS", "STATE", "asks", "check", "scenarios_stale", "HAZARD_AR", "HAZARD_EN"]
