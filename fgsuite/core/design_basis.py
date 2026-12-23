"""Design-basis hazards, mapping-method and technology selection with justifications.

Every recommendation returns a ``Decision`` carrying an English justification (for the
report), an Arabic explanation (for the user interface) and the governing clause.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import refdata as R
from .model import Project, Zone
from .ranking import rank_zone


@dataclass
class Decision:
    topic: str
    choice: str
    why_en: str
    why_ar: str
    ref: str
    zone: str = ""


@dataclass
class ZoneBasis:
    fire_rho_kw: float
    gas_cloud_m: float
    toxic_cloud_m: float
    fire_range_factor: float  # multiplier on vendor baseline range
    fire_range_free: float = 1.0  # the same without the limit of the philosophy


def fire_range_factor(rho_kw: float) -> float:
    """Inverse-square law: received radiant flux ~ RHO / d^2, so for a detector with a fixed
    threshold, detection distance scales with sqrt(RHO / RHO_baseline) (EGPC §8.3.1)."""
    return (max(rho_kw, 1e-6) / R.BASELINE_FIRE_KW) ** 0.5


def range_cap(project: Project) -> float:
    """Longest range that counts, in ranges at the manufacturer's test fire: nothing beyond it is tested, so 1 unless the engineer names
    the test report that shows more."""
    ph = project.philosophy
    return max(ph.flame_range_max, 1.0) if ph.flame_range_ref.strip() else 1.0


def zone_basis(project: Project, zone: Zone) -> ZoneBasis:
    zr = rank_zone(project, zone)
    rho = zone.fire_rho_kw
    if rho is None:
        rho = R.FIRE_RHO_BY_GRADE.get(zr["fire"].grade, 100.0)
    cloud = zone.gas_cloud_m or R.GAS_CLOUD_BY_CONGESTION[zone.congestion]
    tox = zone.toxic_cloud_m or R.TOXIC_CLOUD_DEFAULT
    free = fire_range_factor(rho)
    return ZoneBasis(rho, cloud, tox, min(free, range_cap(project)) * min(max(zone.optical, .05), 1.0), free)


def recommend_method(project: Project) -> Decision:
    info = project.info
    if info.phase == "feed" and not info.inputs_available.get("model3d"):
        choice = "volumetric"
        en = ("FEED stage without a mature 3D model: prescriptive placement is allowed only for the "
              "initial design (EGPC §8.2.1); the volumetric (geographic) method is selected to quantify "
              "coverage early, then re-verified at 60 % / 90 % 3D model (ISA §5.1-5.2).")
        ar = ("مرحلة FEED بدون نموذج ثلاثي الأبعاد مكتمل: الطريقة الإرشادية (Prescriptive) مسموحة فقط للتصميم "
              "المبدئي (EGPC §8.2.1)، لذلك نختار الطريقة الحجمية (Geographic) لقياس التغطية مبكراً ثم نعيد "
              "التحقق عند اكتمال النموذج 60% و90% (ISA §5.1-5.2).")
    elif info.phase == "existing":
        choice = "volumetric"
        en = ("Existing facility: EGPC §7.2 / §8.2.1 recommend selecting the highly hazardous locations "
              "(Annex C ranking) and verifying them with the geographic or scenario-based method; optimisation "
              "order is re-aim -> small moves -> add detectors.")
        ar = ("منشأة قائمة: يوصي EGPC §7.2 و§8.2.1 باختيار المواقع الأعلى خطورة (تصنيف Annex C) والتحقق منها "
              "بالطريقة الحجمية أو المبنية على السيناريو؛ وترتيب التحسين: تعديل زاوية الكاشف ← تحريك بسيط ← إضافة كواشف.")
    elif info.inputs_available.get("studies") and project.philosophy.gas_philosophy == "release" and any(
            z.indoor for z in project.zones):
        choice = "scenario"
        en = ("Dispersion/QRA studies exist, the gas philosophy is release-based and enclosed modules with "
              "predictable (HVAC) airflow are present: scenario-based mapping is justified (EGPC §8.2.3; "
              "ISA Annex E recommends CFD only for such specialised, predictable environments).")
        ar = ("توجد دراسات تشتت/QRA، والفلسفة مبنية على اكتشاف التسريب، ويوجد مناطق مغلقة بتهوية متوقعة (HVAC): "
              "لذلك الطريقة المبنية على السيناريو مبررة (EGPC §8.2.3)، وISA Annex E يوصي باستخدام CFD فقط في هذه البيئات.")
    else:
        choice = "volumetric"
        en = ("Open/semi-confined process areas: gas migrates to all areas of the congested zone, so the "
              "volumetric method that targets the dangerous cloud size is preferred (ISA Annex E; EGPC §8.2.2 "
              "advantages: consistent, auditable, insensitive to minor changes / MOC).")
        ar = ("مناطق تشغيل مفتوحة/شبه محصورة: الغاز قد يصل لأي مكان في المنطقة المزدحمة، لذلك الطريقة الحجمية "
              "التي تستهدف حجم السحابة الخطِر هي المفضلة (ISA Annex E؛ مزايا EGPC §8.2.2: متسقة، سهلة المراجعة، "
              "ولا تتأثر بالتعديلات البسيطة).")
    return Decision("Gas mapping method", choice, en, ar, "EGPC §8.2 / ISA Annex B & E")


def recommend_gas_philosophy(project: Project) -> Decision:
    """Which of the two philosophies of ISA 4.4 Table 2 / EGPC Table B2 suits the place."""
    gas = [z for z in project.zones if z.covers("gas")]
    shut = [z.name for z in gas if z.indoor or z.congestion == "high"]
    if project.info.location == "offshore" or shut:
        en, ar = (f"confined or congested: {', '.join(shut[:3])}", f"مكان مقفول أو مزدحم: {'، '.join(shut[:3])}") if shut else ("offshore facility", "منشأة بحرية")
        return Decision("Flammable gas philosophy", "accumulation", f"Gas can collect here ({en}), so a cloud of the design size has to be noticed wherever it stands.",
                        f"الغاز ممكن يتجمع هنا ({ar})، فالسحابة التصميمية لازم تتكشف في أي مكان تقف فيه.", "ISA 4.4 Table 2; EGPC Table B2")
    return Decision("Flammable gas philosophy", "release", "Onshore, open to the air and not congested: gas does not collect, so detectors belong near the places it can come out of "
                    "(flanges, valves, seals). Welded pipe is not such a place.",
                    "منشأة برية مفتوحة ومش مزدحمة: الغاز مش بيتجمع، فمكان الكواشف جنب الأماكن اللي ممكن يخرج منها (فلانشات، محابس، موانع تسريب). الماسورة الملحومة مش منها.",
                    "ISA 4.4 Table 2; EGPC Table B2")


def settle_gas_philosophy(project: Project, congestion: str = "medium") -> bool:
    """A new study from a drawing starts with the philosophy that suits the place; what an application or the engineer chose stays."""
    if project.zones or project.d3d_settings.get("gas_basis_by"):
        return False
    project.philosophy.gas_philosophy = "accumulation" if congestion == "high" else recommend_gas_philosophy(project).choice
    project.d3d_settings["gas_basis_by"] = "auto"
    return True


def used_method(project: Project) -> Decision:
    """What the engineer chose is what the study does; the advice of the program stays beside it."""
    d, use = recommend_method(project), project.philosophy.gas_method
    if use == d.choice:
        return d
    return Decision(d.topic, use, f"Chosen by the engineer. The program would suggest the {d.choice} method: {d.why_en}",
                    f"اختيار المهندس. البرنامج كان هيقترح طريقة {d.choice}: {d.why_ar}", d.ref)


def zone_decisions(project: Project, zone: Zone) -> list[Decision]:
    zr = rank_zone(project, zone)
    b = zone_basis(project, zone)
    out: list[Decision] = []
    zn = zone.name
    fg = zr["fire"].grade
    if fg != "N/A":
        src = "user override" if zone.fire_rho_kw is not None else R.FIRE_RHO_JUSTIFICATION.get(fg, "")
        opt = min(max(zone.optical, .05), 1.0)
        cut = b.fire_range_free * opt > b.fire_range_factor + 1e-9
        ref = project.philosophy.flame_range_ref.strip()
        out.append(Decision(
            "Design-basis fire", f"{b.fire_rho_kw:g} kW RHO",
            f"Fire grade {fg}: {src} Detector ranges are scaled from the vendor 1 ft² n-heptane baseline "
            f"({R.BASELINE_FIRE_KW:g} kW) by sqrt(RHO/50) = x{b.fire_range_free:.2f} (calculated from the baseline as EGPC §8.3.1 asks; the square root is the inverse-square law)."
            + (f" The range is limited to x{b.fire_range_factor / opt:g} of the range the manufacturer has tested" + (f" ({ref})" if ref else "") + ": a longer one is calculated, not tested." if cut else "")
            + (f" It is then taken x{opt:g} for the loss in fog, dust or sun at this place, so x{b.fire_range_factor:.2f} counts." if opt < 1 else ""),
            f"درجة الحريق {fg}: حجم الحريق التصميمي {b.fire_rho_kw:g} kW (ISA Table 5). مدى الكاشف يُحسب من مدى "
            f"المصنّع لحريق n-Heptane مساحة 1 قدم² (≈{R.BASELINE_FIRE_KW:g} kW) مضروباً في √(RHO/50) = {b.fire_range_free:.2f} "
            "طبقاً لقانون التربيع العكسي للإشعاع (EGPC §8.3.1)." + (f" والمدى متحدد عند ×{b.fire_range_factor / opt:g} من المدى اللي المصنّع اختبره." if cut else "") + (f" وبعدها مضروب في ×{opt:g} عشان الضباب أو التراب أو الشمس." if opt < 1 else ""),
            "ISA Table 5; EGPC §8.3.1", zn))
    gg = zr["gas"].grade
    if gg != "N/A":
        src = "user override" if zone.gas_cloud_m else R.GAS_CLOUD_JUSTIFICATION[zone.congestion]
        out.append(Decision(
            "Design-basis flammable gas cloud", f"{b.gas_cloud_m:g} m spherical cloud",
            f"Gas grade {gg}; {src}",
            f"درجة الغاز {gg}: سحابة كروية قطرها {b.gas_cloud_m:g} م طبقاً لدرجة الحصر/الازدحام "
            f"({R.CONGESTION_AR[zone.congestion]}) — ISA Table 6 و HSE OTO 93 002: هذه أصغر سحابة قادرة على "
            "تسريع جبهة اللهب لإحداث ضغط انفجار ضار.",
            "ISA Table 6; EGPC §8.2.2.1", zn))
    tg = zr["toxic"].grade
    if tg != "N/A":
        from .placement import toxic_gases
        tox = toxic_gases(project, zone) or ["H2S"]
        out.append(Decision(
            "Design-basis toxic cloud", f"{b.toxic_cloud_m:g} m {'/'.join(tox)} cloud",
            f"Toxic grade {tg}; geographic toxic cloud per ISA §4.5 (5 m / 8 m H2S cloud), focusing on walkways, "
            "escape routes and entrances (EGPC §8.2.2.2).",
            f"درجة السمية {tg}: سحابة {'/'.join(tox)} قطرها {b.toxic_cloud_m:g} م (ISA §4.5)، مع التركيز على الممرات وطرق الهروب "
            "والمداخل (EGPC §8.2.2.2).",
            "ISA §4.5; EGPC §8.2.2.2", zn))
        other = [g for g in tox if g != "H2S"]
        if other:
            lim = ", ".join(f"{g} {R.TOXIC_GASES[g][0]:g} ppm" for g in other)
            out.append(Decision(
                "Toxic ranking of " + "/".join(other), "Read in the H2S bands at the same ratio to the IDLH",
                f"EGPC Annex C step 6 and ISA Annex A give concentration bands for H2S only. The concentration of {'/'.join(other)} "
                f"is converted to the H2S concentration with the same multiple of its IDLH ({lim}; H2S 100 ppm). Engineering "
                "extension of the guideline: to be approved with the study.",
                f"جداول EGPC Annex C (Step 6) و ISA Annex A لغاز H2S فقط. تركيز {'/'.join(other)} بيتحول لتركيز H2S مكافئ بنفس نسبته "
                f"إلى الـ IDLH ({lim}؛ H2S = 100 ppm). ده امتداد هندسي للدليل ولازم يتعتمد مع الدراسة.",
                "EGPC Annex C step 6 (extension)", zn))
    # Technology (any fluid: built-in library or project fluids)
    from . import fluids as F
    from .coverage import zone_detectors_for
    need = [h for h in ("gas", "toxic") if zr[h].grade != "N/A"]
    placed = [d for d in project.detectors if d.zone_id == zone.id and d.kind in ("opgd", "point_gas", "toxic")] or \
             [d for h in need for d in zone_detectors_for(project, zone, h)]
    beams, points = sum(d.kind == "opgd" for d in placed), sum(d.kind == "point_gas" for d in placed)
    fluids = F.zone_fluids(project, zone) if need else []
    if need == ["toxic"]:                          # the sensor answers to the toxic component, not to the gas that carries it
        from .placement import mount_height, toxic_gases
        comp = [q for q in (F.get(project, g) for g in toxic_gases(project, zone) or ["H2S"]) if q]
        h, why_en, why_ar = mount_height(project, zone, "toxic")
        for fp in comp:
            out.append(Decision(f"Gas detector technology ({fp.name})", "Electrochemical / gas-specific toxic point detector",
                                f"{fp.name} (IDLH {fp.idlh_ppm:g} ppm) is harmful at ppm level, far below what infrared or catalytic heads can measure: "
                                f"gas-specific point detectors. Mounted at about {h:g} m: {why_en}.",
                                f"{fp.name} (IDLH {fp.idlh_ppm:g} ppm) ضار بتركيزات ppm، أقل بكتير من اللي كواشف IR أو Catalytic تقيسه: كواشف نقطية مخصصة للغاز. "
                                f"الارتفاع حوالي {h:g} م: {why_ar}.", "EGPC Annex A.4, 8.2.2.2; ISA B.5.2", zn))
        fluids = [] if comp else fluids
    for fp in fluids:
        f, rd = fp.name, fp.rel_density
        cold = fp.buoyancy == "cold"
        place_en = ("Cold vapour of a liquid spill is denser than air at first: detectors low and high." if cold else
                    "Heavier than air: detectors mounted low." if fp.buoyancy == "heavy" else
                    "Lighter than air: detectors above the sources / at high points." if fp.buoyancy == "light"
                    else "Near-neutral buoyancy: detectors at source height.")
        place_ar = ("بخار التسريب السائل بارد وأثقل من الهواء في البداية: الكواشف تحت وفوق." if cold else
                    "أثقل من الهواء: تُركّب الكواشف منخفضة." if fp.buoyancy == "heavy" else
                    "أخف من الهواء: تُركّب الكواشف أعلى مصادر التسريب." if fp.buoyancy == "light"
                    else "كثافة قريبة من الهواء: الكواشف على ارتفاع المصادر.")
        if fp.toxic:
            tech = "Electrochemical / MOS toxic point detector"
            en = f"{f} (IDLH {fp.idlh_ppm:g} ppm): toxic hazard - gas-specific point detectors. {place_en} {fp.note}"
            ar = f"{f}: غاز سام (IDLH {fp.idlh_ppm:g} ppm) — كواشف نقطية خاصة بالغاز. {place_ar}"
        elif fp.ir_detectable:
            tight = zone.congestion == "high"
            if beams and points:
                tech = "Point IR + Open-path IR"
            elif beams or points:
                tech = "Open-path IR" if beams else "Point IR"
            else:
                tech = "Point IR (congested area)" if tight else "Point IR + Open-path IR"
            if tight and beams:
                why_en = ("The area is congested, which limits open-path beams (ISA B.5.2-17). They are used here because every path was "
                          f"checked against the 3D model for a free line and one beam does the work of several point detectors ({beams} open-path"
                          f", {points} point). The paths have to be kept free of scaffolding and new steel. ")
                why_ar = ("المنطقة مزدحمة وده بيعيق الشعاع (ISA B.5.2)، لكن كل مسار هنا اتراجع على الموديل إنه فاضي، والشعاع الواحد بيغني عن كذا "
                          f"كاشف نقطي ({beams} مسار مفتوح، {points} نقطي). لازم المسارات تفضل فاضية من السقالات وأي حديد جديد. ")
            elif tight:
                why_en = "Congested area limits open-path beams (ISA B.5.2-17) - point detectors preferred. "
                why_ar = "المنطقة مزدحمة وتعيق مسار الشعاع (ISA B.5.2) لذلك نفضل الكواشف النقطية. "
            else:
                why_en = "Open-path IR gives wider coverage along walkways/perimeter. "
                why_ar = "كاشف المسار المفتوح يعطي تغطية أوسع على الممرات والمحيط. "
            if beams > 1:
                why_en += ("Parallel beams closer than 3 m have their transmitters at opposite ends against cross-talk; the least separation "
                           "given by the manufacturer applies. ")
                why_ar += "الشعاعات المتوازية الأقرب من 3 م مرسلاتها في طرفين متعاكسين عشان ما تأثرش على بعض، مع الالتزام بأقل مسافة من المصنّع. "
            en = f"{f} (MW {fp.mw:g}, RD {rd:.2f}): IR detectable, fails safe in 100 % v/v (EGPC A.3). " + why_en + place_en
            ar = f"{f} (MW {fp.mw:g}): يُكتشف بالأشعة تحت الحمراء ويعمل في تركيز 100% (EGPC A.3). " + why_ar + place_ar
        else:
            tech = "Catalytic / gas-specific point detector"
            en = f"{f}: {fp.note or 'not detected by standard IR'} - use catalytic or gas-specific detectors. {place_en}"
            ar = f"{f}: لا يُكتشف بكواشف IR القياسية (EGPC A.1/A.3) — استخدم كاشف كاتاليتيك أو كاشف مخصص. {place_ar}"
        out.append(Decision(f"Gas detector technology ({f})", tech, en, ar, "EGPC Annex A; ISA B.5.2", zn))
    # Zone extent rules (vertical) and null-zones
    from . import zone_rules as ZR
    if zone.hazards in ("gas", "toxic"):
        vr = ZR.gas_vertical(project, zone)
        if zone.hazards == "toxic":
            out.append(Decision("Toxic zone vertical extent", f"{vr.z0:g} - {vr.z1:g} m (set {zone.floor_z:g} - {zone.ceiling_z:g} m)", vr.why_en, vr.why_ar, "EGPC 8.2.2.2; ISA B.5.2", zn))
        elif vr.basis != "none":
            out.append(Decision("Gas zone vertical extent", f"{vr.z0:g} - {vr.z1:g} m (set {zone.floor_z:g} - "
                                f"{zone.ceiling_z:g} m)", vr.why_en, vr.why_ar, "ISA B.5.2-12; EGPC 8.2.2", zn))
    elif zone.hazards == "fire":
        vr = ZR.fire_vertical(project, zone)
        if vr.basis != "none":
            out.append(Decision("Fire zone vertical extent", f"{vr.z0:g} - {vr.z1:g} m (set {zone.floor_z:g} - "
                                f"{zone.ceiling_z:g} m)", vr.why_en, vr.why_ar, "EGPC 8.1; ISA B.2", zn))
    if zone.hazards != "all":
        typ = {"fire": "Fire Mapping Only", "gas": "Gas Mapping Only", "toxic": "Gas Mapping Only (toxic)"}[zone.hazards]
        out.append(Decision("Zone type", typ,
                            "Separate zones per hazard allow different extents: the fire zone covers the equipment and "
                            "flame height, the gas zone follows the buoyancy of the released gas.",
                            "مناطق منفصلة لكل خطر تسمح بأبعاد مختلفة: منطقة الحريق تغطي المعدات وارتفاع اللهب، "
                            "ومنطقة الغاز تتبع كثافة الغاز المتسرب.", "EGPC 7.1; ISA B.5", zn))
    if zone.graded_mode == "zone":
        out.append(Decision("Graded volume", "Whole zone volume minus null-zones",
                            "The zone box is the graded volume (Detect3D zone definition); parts with no credible "
                            "release are excluded as null-zones.",
                            "الحجم المُصنّف هو صندوق المنطقة كاملاً (كتعريف Detect3D)، مع استبعاد الأجزاء التي لا يوجد بها "
                            "مصدر تسريب كـ Null-zones.", "EGPC 8.2.2.1", zn))
    from .coverage import graded_buffer, rated_equipment, release_wanted, source_basis
    fire = source_basis(project, zone, "fire") if zone.covers("fire") and fg != "N/A" else []
    if fire:
        names = ", ".join(q[0] for q in fire[:12]) + (f" +{len(fire) - 12}" if len(fire) > 12 else "")
        out.append(Decision("Graded volume for fire", f"{len(fire)} release sources + {graded_buffer(project, zone):g} m",
                            f"A fire is looked for where fuel can come out ({names}), not along the welded pipe between them. A single welded pipe segment stands on the equipment list of "
                            "ISA A.1 and EGPC Annex C with the lowest likelihood (1): it still counts in the ranking of the zone, and ISA B.5.1 leaves the choice of the monitored equipment and "
                            "its boundary to the project. To be confirmed by the engineer; where pipe can fail for another reason (corrosion, impact, vibration) mark a leak source there.",
                            f"بندوّر على الحريق عند الأماكن اللي الوقود ممكن يخرج منها ({names})، مش على طول الماسورة الملحومة. الماسورة الملحومة موجودة في جدول ISA A.1 وEGPC Annex C "
                            "بأقل احتمال (1): لسه داخلة في تصنيف المنطقة، وISA B.5.1 سايبة اختيار المعدات المراقبة وحدودها للمشروع. المهندس يأكد ده؛ ولو فيه ماسورة ممكن تتخرم لسبب تاني "
                            "(تآكل، خبطة، اهتزاز) حدد عندها مصدر تسريب.", "ISA A.1, B.5.1 (3, 4, 7), D.2; EGPC Annex C", zn))
    elif zone.covers("fire") and fg != "N/A" and release_wanted(project, zone, "fire"):
        out.append(Decision("Graded volume for fire", "Volume round all equipment and pipes", "No release source is marked in this zone yet, so the whole volume is graded until there is one.",
                            "لسه مفيش مصدر تسريب متحدد في المنطقة دي، فالحجم كله بيتحسب لحد ما يتحدد.", "ISA B.5.1 (3)", zn))
    for hz in ("fire", "gas", "toxic"):
        left = rated_equipment(project, zone, hz)[1] if zone.covers(hz) and zr[hz].grade != "N/A" else []
        if left:
            t = ", ".join(e.tag for e in left[:12]) + (f" +{len(left) - 12}" if len(left) > 12 else "")
            out.append(Decision(f"Items without a {'gas' if hz == 'gas' else 'toxic gas' if hz == 'toxic' else 'fire'} target", t, "Their own rank gives no grade (the content does not carry this hazard, or the rank is "
                                "below 0.5), so no volume is graded round them. They still block the view.", "تصنيفها لوحدها مش بيدي درجة (المحتوى مالوش الخطر ده، أو الرقم أقل من 0.5)، فمفيش حجم محسوب حواليها. "
                                "بس لسه بتحجب الرؤية.", "ISA A.8, D.2; EGPC Annex C step 8", zn))
    src = source_basis(project, zone, "gas") if zone.covers("gas") and zr["gas"].grade != "N/A" else []
    if src:
        names = ", ".join(q[0] for q in src[:12]) + (f" +{len(src) - 12}" if len(src) > 12 else "")
        out.append(Decision("Graded volume for gas", f"{len(src)} release sources + {graded_buffer(project, zone):g} m",
                            f"Release philosophy: the design cloud is looked for round the places gas can come out of ({names}), not along the welded pipe between them. "
                            "Gas that the wind carries away from the sources is not part of this figure (ISA 4.4).",
                            f"فلسفة كشف التسريب: السحابة بندوّر عليها حوالين الأماكن اللي الغاز ممكن يخرج منها ({names})، مش على طول الماسورة الملحومة. "
                            "الغاز اللي الهوا بياخده بعيد عن المصادر مش داخل في الرقم ده (ISA 4.4).", "ISA 4.4 Table 2; EGPC Table B2, 8.2.2.1", zn))
    elif release_wanted(project, zone, "gas") and zr["gas"].grade != "N/A" and zone.covers("gas"):
        out.append(Decision("Graded volume for gas", "Volume round all equipment and pipes", "Release philosophy, but no release source is marked in this zone yet, so the whole volume is graded until there is one.",
                            "فلسفة كشف التسريب، بس لسه مفيش مصدر تسريب متحدد في المنطقة دي، فالحجم كله بيتحسب لحد ما يتحدد.", "ISA 4.4", zn))
    for n in project.zone_null_zones(zone.id):
        en, ar = ZR.null_zone_text(project, n)
        out.append(Decision("Excluded volume (null-zone)", n.name, en, ar, "EGPC 8.2.2.1", zn))
    ls = project.zone_leak_sources(zone.id)
    if ls:
        kinds = {}
        for x in ls:
            kinds[x.kind] = kinds.get(x.kind, 0) + 1
        kt = ", ".join(f"{v} {k.replace('_', '-')}" for k, v in kinds.items())
        out.append(Decision("Leak sources", f"{len(ls)} confirmed ({kt})",
                            "Leak sources were identified on the layout and confirmed by the engineer (flanged joints, "
                            "small-bore connections, closures, seals). Welded joints are not counted as leak sources.",
                            "تم تحديد مصادر التسريب على الرسمة وتأكيدها من المهندس (وصلات فلانشات، توصيلات صغيرة، "
                            "أغطية، موانع تسريب). الوصلات الملحومة لا تُعتبر مصادر تسريب.", "ISA 4.6.2; EGPC Annex C(a)", zn))
    if fg != "N/A":
        h2 = [f.name for f in F.zone_fluids(project, zone) if F.hydrogen_like(f)]
        liquid = [f.name for f in F.zone_fluids(project, zone) if f.name in ("Methanol",)]
        if h2:
            out.append(Decision(
                "Flame detector technology", "Hydrogen-type multi-spectrum IR or UV/IR",
                f"{', '.join(h2)} burns with little or no CO2 emission and a nearly invisible flame: hydrocarbon IR3 heads do not "
                "respond. A head approved on this fuel is needed, with its own range (EGPC A.1: unique fuels).",
                f"لهب {', '.join(h2)} شبه غير مرئي ومفيهوش إشعاع CO2 كفاية، فكواشف IR3 العادية مش بتستجيب له. لازم كاشف معتمد على نفس "
                "الوقود وبمداه الخاص (EGPC A.1).", "EGPC Annex A.1, A.2; ISA B.5.1", zn))
        else:
            from .placement import best_model
            head = best_model(project, zone, "fire")
            lib = R.FLAME_DETECTOR_LIBRARY.get(head) or {}
            out.append(Decision(
                "Flame detector technology", f"Multi-spectrum IR (IR3), {head}",
                "Hydrocarbon fires: IR3 gives the longest range and best false-alarm immunity outdoors (sunlight, "
                "hot work, flare). Indoors UV/IR is acceptable. Heat/smoke detectors are mapped prescriptively "
                "(EGPC Annex A.2)." + (" The range on alcohol fires is shorter than on n-heptane: use the vendor value." if liquid else "") + (f" {head}: {lib['range_m']:g} m on the axis for a "
                f"0.1 m2 n-heptane fire and {lib['hfov']:g} deg cone; for another fuel the range is in the technical manual." if lib else ""),
                "حرائق هيدروكربونية: كاشف IR3 يعطي أطول مدى وأفضل مناعة ضد الإنذارات الكاذبة في الخارج (الشمس، "
                "اللحام، الشعلة). داخل المباني يمكن استخدام UV/IR. كواشف الحرارة والدخان تُصمم بالطريقة الإرشادية (EGPC A.2)."
                + (" مدى الكاشف على حرائق الكحول أقل من n-Heptane: استخدم قيمة المصنّع." if liquid else "") + (f" ‏{head}: {lib['range_m']:g} م على المحور لحريق n-Heptane مساحته 0.1 م² ومخروط "
                   f"{lib['hfov']:g}°. لأي وقود تاني المدى من الـ Technical manual." if lib else ""),
                "EGPC Annex A.2; ISA B.5.1-14", zn))
    return out


def philosophy_decisions(project: Project) -> list[Decision]:
    p = project.philosophy
    info = project.info
    out = []
    if p.fire_philosophy == "incipient":
        out.append(Decision("Fire detection philosophy", "Detect incipient fire",
                            "Detect fire as early as practical to limit escalation and allow personnel protective "
                            "actions - suited to manned onshore plants / high value assets (ISA Table 1, EGPC Table B1).",
                            "اكتشاف الحريق في مراحله الأولى للحد من التصعيد وإتاحة الإخلاء — مناسب للمحطات المأهولة "
                            "والأصول عالية القيمة (ISA Table 1 / EGPC Table B1).", "EGPC Annex B Table B1"))
    else:
        out.append(Decision("Fire detection philosophy", "Detect fully developed fire",
                            "Normally unmanned installation with limited fire-fighting: detect fire with potential "
                            "for major damage, isolate fuel (ISA Table 1).",
                            "منشأة غير مأهولة بإمكانيات إطفاء محدودة: اكتشاف الحريق المتطور وعزل الوقود (ISA Table 1).",
                            "EGPC Annex B Table B1"))
    if p.gas_philosophy == "accumulation":
        out.append(Decision("Flammable gas philosophy", "Detect hazardous accumulations",
                            "Gas dispersion is unpredictable in congested areas; detectors are placed to detect the "
                            "threshold cloud that could produce damaging overpressure (ISA Table 2, EGPC Table B2).",
                            "تشتت الغاز غير متوقع في المناطق المزدحمة؛ توضع الكواشف لاكتشاف حجم السحابة الحرج الذي قد "
                            "يسبب ضغط انفجار ضار (EGPC Table B2).", "EGPC Annex B Table B2"))
    else:
        out.append(Decision("Flammable gas philosophy", "Detect credible releases near sources",
                            "Detectors near identified leak sources give early indication before migration to "
                            "ignition sources, supplemented by perimeter detection (ISA Table 2).",
                            "الكواشف قرب مصادر التسريب تعطي إنذاراً مبكراً قبل انتقال الغاز لمصادر الاشتعال، مع كواشف "
                            "محيطية إضافية (EGPC Table B2).", "EGPC Annex B Table B2"))
    if p.action_mode == "alarm_only":
        out.append(Decision("Control philosophy", "Alarm only - no automatic executive action",
                            "Detection raises alarms only; the operator confirms the event (e.g. CCTV) and initiates "
                            "isolation remotely or locally. Coverage targets are therefore evaluated at >= 1ooN; "
                            "confirmation is by the operator instead of 2ooN voting (ISA 4.4, EGPC Annex B).",
                            "الكشف يعطي إنذاراً فقط، والمشغل يؤكد الحدث (مثلاً بالكاميرات) ويبدأ العزل عن بُعد أو محلياً. "
                            "لذلك تُقاس أهداف التغطية عند ≥ 1ooN، والتأكيد يتم بواسطة المشغل بدلاً من تصويت 2ooN.",
                            "ISA 4.4; EGPC Annex B"))
    out.append(Decision("Voting", f"{p.alarm_voting} alarm / {p.action_voting} executive action",
                        "1ooN for alarm gives sensitivity; 2ooN (confirmed fire/gas) for executive action avoids "
                        "spurious trips but needs more detectors to achieve coverage (ISA B.5.1-15, EGPC §8.3.1, "
                        "definition of 'Confirmed fire').",
                        "التصويت 1ooN للإنذار يعطي حساسية عالية، و2ooN (حريق/غاز مؤكد) للإجراءات التنفيذية يمنع "
                        "الإيقاف الكاذب لكنه يحتاج كواشف أكثر لتحقيق نفس التغطية (EGPC §8.3.1).",
                        "EGPC §8.3; ISA B.5.1"))
    out.append(Decision("Point gas set points", f"{p.point_alarm_pct:g} % LEL alarm / {p.point_action_pct:g} % LEL action",
                        "EGPC Table A2 / API RP 14C: alarm <= 25 % LEL, automatic action <= 60 % LEL; not lower than "
                        "5 % (methane), 10 % (propane), 20 % (gasoline) to avoid false alarms (EGPC §8.3.2).",
                        "طبقاً لجدول EGPC A2: إنذار ≤ 25% LEL وإجراء تلقائي ≤ 60% LEL، وبحد أدنى 5% للميثان و10% للبروبان "
                        "و20% للجازولين لتجنب الإنذارات الكاذبة (EGPC §8.3.2).", "EGPC §8.3.2, Table A2"))
    out.append(Decision("Open-path set points", f"{p.opgd_alarm_lelm:g} / {p.opgd_action_lelm:g} LEL.m",
                        "EGPC Table A2: 1.25 LEL.m alarm and 3.0 LEL.m action are equivalent to 25 % / 60 % LEL "
                        "over a 5 m cloud.",
                        "جدول EGPC A2: ‏1.25 LEL.m للإنذار و3.0 LEL.m للإجراء تكافئ 25%/60% LEL على سحابة 5 م.",
                        "EGPC Table A2"))
    out.append(Decision("Graded volume extent", f"{p.graded_buffer_m:g} m around major equipment",
                        "EGPC §8.2.2.1: there is no clear way to define the graded volume; it is recommended to "
                        "extend at least 2 m around each major equipment item.",
                        "EGPC §8.2.2.1: يوصى بمد الحجم المُصنّف 2 م على الأقل حول كل معدة رئيسية.",
                        "EGPC §8.2.2.1"))
    if p.apply_egpc_relaxation:
        out.append(Decision("Acceptance criterion for A*/A", ">= 80 % coverage",
                            "EGPC §8.5 note and Annex C: although grade calculations may require >= 90 %, achieving it "
                            "is practically and economically difficult; >= 80 % is acceptable for A* and A grades.",
                            "ملاحظة EGPC §8.5: رغم أن الحسابات قد تتطلب 90%، فإن تحقيق ذلك صعب عملياً واقتصادياً؛ لذلك "
                            "يُقبل 80% كحد أدنى لدرجات A* و A.", "EGPC §8.5"))
    out.append(used_method(project))
    ign = project.d3d_settings.get("ignition_for_gas", True)
    out.append(Decision("Ignition adjustment for flammable gas rank", "Applied" if ign else "Not applied",
                        "EGPC Annex C Step 7 text omits the ignition adjustment for flammable gas, whereas EGPC "
                        "Figure 2 and ISA Annex A.3 include it. "
                        + ("The flowchart/ISA interpretation is used." if ign else
                           "The Step 7 text interpretation (more conservative) is used."),
                        "نص EGPC Annex C Step 7 لا يُدخل تعديل الاشتعال في رتبة الغاز، بينما مخطط Figure 2 و ISA A.3 "
                        "يُدخلانه. " + ("تم اتباع المخطط/ISA." if ign else "تم اتباع النص (الأكثر تحفظاً)."),
                        "EGPC Annex C; ISA A.3"))
    if info.phase == "existing":
        out.append(Decision("Existing facility optimisation order", "Re-aim -> small move -> add",
                            "EGPC §7.2: change flame detector angles first, then small moves within cable slack, then "
                            "add new detectors rather than multiple relocations.",
                            "EGPC §7.2: تعديل زوايا كواشف اللهب أولاً، ثم تحريك بسيط في حدود الكابل، ثم إضافة كواشف "
                            "جديدة بدلاً من نقل عدة كواشف.", "EGPC §7.2"))
    return out


def all_decisions(project: Project) -> list[Decision]:
    out = philosophy_decisions(project)
    for z in project.zones:
        out += zone_decisions(project, z)
    mine = {(d.topic, d.zone) for d in project.decisions}        # what the engineer wrote on a topic takes the place of the automatic text
    out = [d for d in out if (d.topic, d.zone) not in mine]
    for d in project.decisions:  # user-recorded
        out.append(Decision(d.topic, d.choice, d.why, d.why, d.ref or "Engineering judgement", d.zone))
    return out
