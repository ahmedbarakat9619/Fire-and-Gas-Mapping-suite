"""Ready starting points for every kind of F&G mapping study: a valve room, an offshore module, a tank farm, a hydrogen
unit, a chlorination building ... Each application fills the philosophy, one or more zones, typical equipment and the
points the engineer must not forget, so that the study opens at a sensible place instead of an empty table.

All numbers are typical starting values. ``build`` writes that as an assumption into the study; the workflow check asks
for the project data. Nothing here replaces the ranking of EGPC-PSM-GL-017 Annex C: grades are always calculated.
"""
from __future__ import annotations

from . import fluids as F
from . import refdata as R
from . import zone_rules as ZR
from . import streams as ST
from .model import Equipment, Project, Zone

GROUPS = [("gas", "Gas transmission & processing", "نقل ومعالجة الغاز"), ("oil", "Oil & refining", "البترول والتكرير"),
          ("liquid", "LPG, LNG & storage", "LPG و LNG والتخزين"), ("offshore", "Offshore & marine", "بحري وموانئ"),
          ("power", "Power & utilities", "الطاقة والمرافق"), ("chem", "Toxic, hydrogen & chemicals", "السام والهيدروجين والكيماويات"),
          ("building", "Buildings & rooms", "المباني والغرف")]

# equipment row: tag, type, fx, fy (centre as a fraction of the plot), length, width, height, elevation, {overrides}
_T = "Piping manifold", "Pressure vessel/reactor", "Centrifugal pump", "Compressor/expander"
MAN, VES, PUMP, COMP = _T
HX, AIRC, COL, TANK, HEAT, PIG, SUMP, PIPE, WELL, RECIP, LPT = (
    "Shell & tube heat exchanger", "Air-cooled heat exchanger", "Column/tower/contactor", "Atmospheric storage tank", "Fired heater",
    "Pig launcher/receiver", "Sump/sump pump", "Single welded pipe segment", "Production wellheads", "Reciprocating pump",
    "LP storage tank")

G_ROOF = ("Light gas collects under the roof: put gas detectors just below it, and at the exhaust openings.",
          "الغاز الخفيف بيتجمع تحت السقف: حط كواشف الغاز تحته مباشرة وعند فتحات الخروج.", "EGPC §8.2; ISA B.5.2-12")
G_LOW = ("Heavy gas runs along the ground: check pits, trenches, drains and low walls; detectors 0.3-0.5 m high.",
         "الغاز التقيل بيزحف على الأرض: راجع الحفر والترنشات والمصارف؛ الكواشف على ارتفاع 0.3–0.5 م.", "EGPC §8.2; ISA B.5.2-12")
G_HVAC = ("Put gas (or smoke) detectors at the air intakes; the usual action is to stop the ventilation and close the dampers.",
          "حط كواشف غاز (أو دخان) عند مداخل الهوا؛ الإجراء المعتاد إيقاف التهوية وقفل الـ Dampers.", "EGPC Table A3, B1, B2")
G_SMOKE = ("Heat and smoke detectors are placed prescriptively (not mapped). List them in the report.",
           "كواشف الحرارة والدخان بتتوزع إرشادياً (مش Mapping). اذكرها في التقرير.", "EGPC A.2")
G_WELD = ("Welded joints are not leak sources: mark flanges, small-bore connections, closures and seals only.",
          "اللحامات مش مصدر تسريب: علّم على الفلانشات والتوصيلات الصغيرة والأغطية والـ Seals بس.", "EGPC Annex C-a")
G_UGLD = ("Ultrasonic leak detectors are a useful first line on high-pressure gas outdoors, but they are outside mapping.",
          "كواشف التسريب الصوتية (UGLD) خط أول مفيد للغاز عالي الضغط في المفتوح، لكنها خارج الـ Mapping.", "EGPC A.3-3")
G_PATH = ("Long open runs suit open-path detectors along the walkways and the boundary.",
          "المسافات الطويلة المفتوحة مناسبة لكواشف المسار المفتوح على الممرات والحدود.", "EGPC A.3-2; ISA B.5.2")
G_TOX = ("Cover the escape routes, stairs and entrances as well as the sources.",
         "غطّي طرق الهروب والسلالم والمداخل مع مصادر التسريب.", "EGPC §8.2.2.2, Table B3")
G_HOT = ("Flame detectors must not face the burners, hot surfaces or the flare; use heads with good false-alarm immunity.",
         "كواشف اللهب ما تبصّش على الشعلات أو الأسطح الساخنة أو الـ Flare؛ واختار موديلات مناعتها عالية.", "ISA B.5.1-14")
G_H2 = ("Hydrogen: IR gas detectors are blind; use catalytic or electrochemical heads and hydrogen-type flame detectors.",
        "الهيدروجين: كواشف الغاز IR مش بتشوفه؛ استخدم Catalytic أو Electrochemical وكواشف لهب من نوع الهيدروجين.", "EGPC A.1, A.3")
G_SCEN = ("Forced ventilation makes the airflow predictable: a scenario (CFD) check is justified when the grade is A or A*.",
          "التهوية القسرية بتخلي حركة الهوا متوقعة: دراسة سيناريوهات (CFD) مبررة لو الدرجة A أو A*.", "EGPC §8.2.3; ISA Annex E")

A = {}


def _app(key, group, icon, en, ar, sub_en, sub_ar, size, fluid, barg, temp, eq, notes=(), indoor=False, occ="moderate", ign="average",
         cong="medium", tox=None, manned="manned", loc="onshore", action="auto_action", fire="incipient", gas="accumulation",
         method="volumetric", hazards=("fire", "gas"), actions=None, extra=()):
    A[key] = dict(key=key, group=group, icon=icon, en=en, ar=ar, sub_en=sub_en, sub_ar=sub_ar, size=size, fluid=fluid, barg=barg,
                  temp=temp, eq=eq, notes=list(notes), indoor=indoor, occ=occ, ign=ign, cong=cong, tox=tox, manned=manned, loc=loc,
                  action=action, fire=fire, gas=gas, method=method, hazards=list(hazards), actions=actions or {}, extra=list(extra))


# ------------------------------------------------------------------ gas
_app("valve_room", "gas", "valve", "Valve room / block-valve station", "غرفة محابس / Block valve",
     "Line valves, traps' by-pass, small-bore vents", "محابس الخط والـ By-pass والـ Vents الصغيرة", (24, 16, 5), "Natural gas", 60, 30,
     [("PIPING", MAN, .5, .5, 18, 5, 1.8, 0, {"solid": False}), ("V-BYP", MAN, .5, .8, 6, 1.5, 1.2, 0, {"solid": False})], [G_WELD, G_PATH, G_UGLD],
     occ="rare", ign="low", cong="low", manned="unmanned", action="alarm_only", gas="release",
     actions={"fire": "Alarm to the control room, CCTV confirmation, remote isolation", "gas": "Alarm to the control room, CCTV confirmation, remote isolation"})
_app("pig_station", "gas", "pig", "Pig launcher / receiver station", "محطة إطلاق/استقبال Pig",
     "Trap door, kicker line, drains", "باب الـ Trap وخط الـ Kicker والـ Drains", (30, 18, 5), "Natural gas", 60, 30,
     [("TRAP-01", PIG, .4, .5, 9, 1.2, 1.2, .7, {}), ("PIPING", MAN, .6, .5, 14, 6, 1.6, 0, {"solid": False}), ("DRAIN", SUMP, .85, .2, 2, 2, 1, 0, {"barg": 2})],
     [G_WELD, ("The trap door is a leak source and people stand in front of it during pigging.", "باب الـ Trap مصدر تسريب والناس بتقف قدامه وقت الـ Pigging.", "EGPC Annex C-a, C-d")],
     occ="rare", ign="low", cong="low", manned="unmanned", gas="release")
_app("metering", "gas", "meter", "Metering / pressure-reduction station", "محطة قياس وتخفيض ضغط",
     "Meter runs, filters, regulators, heater", "خطوط القياس والفلاتر والمنظمات والسخان", (36, 22, 6), "Natural gas", 70, 30,
     [("F-01", VES, .15, .7, 1.2, 1.2, 3, 0, {}), ("F-02", VES, .15, .4, 1.2, 1.2, 3, 0, {}), ("METER", MAN, .5, .55, 14, 6, 1.6, 0, {"solid": False}),
      ("PRV", MAN, .82, .55, 6, 6, 1.6, 0, {"solid": False}), ("H-01", HEAT, .82, .15, 4, 2, 3, 0, {"barg": 5})], [G_WELD, G_HOT, G_UGLD], ign="average", cong="medium", gas="release")
_app("compressor", "gas", "fan", "Gas compressor building", "مبنى ضواغط غاز",
     "Compressor, coolers, scrubbers under a roof", "ضاغط ومبردات و Scrubber تحت سقف", (30, 18, 10), "Natural gas", 70, 60,
     [("K-101", COMP, .35, .5, 7, 3, 3, 1, {}), ("K-102", COMP, .7, .5, 7, 3, 3, 1, {}), ("V-101", VES, .12, .8, 1.5, 1.5, 4, 0, {}), ("E-101", HX, .9, .85, 5, 1.2, 1.5, 1, {})],
     [G_ROOF, G_HVAC, G_SCEN, G_HOT], indoor=True, ign="average", cong="high")
_app("gas_plant", "gas", "column", "Gas treatment / dehydration unit", "وحدة معالجة/تجفيف غاز",
     "Contactor, separators, exchangers, reboiler", "Contactor وفواصل ومبادلات و Reboiler", (45, 30, 14), "Natural gas", 70, 45,
     [("C-201", COL, .2, .6, 2, 2, 12, 0, {}), ("V-201", VES, .4, .7, 6, 2, 2.5, 1, {}), ("E-201", HX, .6, .7, 5, 1.2, 1.5, 1, {}), ("P-201", PUMP, .6, .3, 2, 1, 1.2, 0, {"fluid": "Glycol (TEG)", "barg": 70}),
      ("H-201", HEAT, .88, .3, 5, 2, 4, 0, {"fluid": "Glycol (TEG)", "barg": 0.5, "temp": 200})], [G_HOT, G_UGLD, G_PATH])
_app("sour", "gas", "skull", "Sour gas / amine sweetening", "غاز حامضي / Amine sweetening",
     "H2S: toxic mapping with fire and gas", "وجود H2S: خريطة سام مع الحريق والغاز", (45, 30, 14), "Sour gas", 60, 45,
     [("C-301", COL, .2, .6, 2, 2, 12, 0, {}), ("C-302", COL, .45, .6, 2, 2, 12, 0, {"barg": 1, "temp": 110, "ppm": 200000}), ("V-301", VES, .65, .7, 5, 2, 2.5, 1, {}), ("P-301", PUMP, .65, .3, 2, 1, 1.2, 0, {}),
      ("E-301", HX, .85, .6, 5, 1.2, 1.5, 1, {})], [G_TOX, ("Regenerator overhead and acid-gas lines hold the highest H2S: rank them separately.", "خطوط الـ Acid gas وأعلى الـ Regenerator فيها أعلى H2S: صنّفها لوحدها.", "EGPC Annex C step 6"), G_PATH],
     tox=("H2S", 20000), hazards=("fire", "gas", "toxic"))
_app("wells", "gas", "well", "Onshore well pad", "رؤوس آبار برية", "Wellheads, manifold, test separator", "رؤوس آبار ومانيفولد وفاصل اختبار", (40, 25, 6), "Natural gas", 150, 60,
     [("WH-1", WELL, .15, .6, 1.5, 1.5, 3, 0, {}), ("WH-2", WELL, .3, .6, 1.5, 1.5, 3, 0, {}), ("WH-3", WELL, .45, .6, 1.5, 1.5, 3, 0, {}), ("MAN", MAN, .65, .6, 5, 3, 1.5, 0, {"solid": False}), ("V-TEST", VES, .85, .6, 4, 1.5, 2.5, 0, {"barg": 40})],
     [G_UGLD, G_WELD], occ="rare", ign="low", cong="low", manned="unmanned", fire="developed", gas="release")
_app("cng", "gas", "car", "CNG fuelling station", "محطة تموين CNG", "Compressor, storage cascade, dispensers", "ضاغط وأسطوانات تخزين وموزعات", (30, 20, 5), "Natural gas", 220, 40,
     [("K-1", COMP, .2, .7, 4, 2.5, 2.5, 0, {}), ("STORE", VES, .45, .75, 4, 2, 2, 0, {}), ("DISP-1", MAN, .35, .25, 1, .6, 2, 0, {}), ("DISP-2", MAN, .65, .25, 1, .6, 2, 0, {})],
     [("Vehicles and the public are ignition sources and occupancy: use a high occupancy at the dispensers.", "العربيات والجمهور مصدر اشتعال وتواجد: خلي التواجد عالي عند الموزعات.", "EGPC Annex C steps 2-3"), G_ROOF], occ="high", ign="moderate", cong="low")
# ------------------------------------------------------------------ oil
_app("pump_station", "oil", "pump", "Hydrocarbon pump station", "محطة طلمبات", "Pump row, strainers, drain sump", "صف طلمبات ومصافي و Sump", (30, 14, 5), "Crude oil", 40, 45,
     [("P-101A", PUMP, .2, .5, 3, 1.2, 1.5, 0, {}), ("P-101B", PUMP, .45, .5, 3, 1.2, 1.5, 0, {}), ("P-101C", PUMP, .7, .5, 3, 1.2, 1.5, 0, {}), ("SUMP", SUMP, .92, .2, 2, 2, 1, 0, {"barg": 0.2}), ("MAN", MAN, .45, .88, 20, 1.2, 1, 0, {"solid": False})],
     [G_LOW, ("Pump seals are the main fire source: every pump should be seen from two sides.", "الـ Seals هي أهم مصدر حريق: كل طلمبة لازم تتشاف من ناحيتين.", "EGPC §8.4.2")])
_app("separation", "oil", "vessel", "Separation / production facility", "وحدة فصل وإنتاج", "Separators, heater treater, transfer pumps", "فواصل و Heater treater وطلمبات", (45, 30, 8), "Crude oil", 20, 60,
     [("V-101", VES, .25, .7, 9, 2.8, 3, 1, {}), ("V-102", VES, .6, .7, 9, 2.8, 3, 1, {"barg": 5}), ("H-101", HEAT, .88, .7, 5, 2.5, 4, 0, {"barg": 3}), ("P-101", PUMP, .35, .25, 3, 1.2, 1.5, 0, {}), ("P-102", PUMP, .55, .25, 3, 1.2, 1.5, 0, {})], [G_LOW, G_HOT, G_PATH])
_app("refinery", "oil", "column", "Refinery process unit", "وحدة تكرير", "Column, exchangers, pumps, fin-fans on a rack", "برج ومبادلات وطلمبات ومبردات على Pipe rack", (60, 35, 20), "Naphtha", 12, 120,
     [("C-101", COL, .2, .65, 3, 3, 18, 0, {}), ("E-101", HX, .4, .75, 6, 1.5, 1.8, 1, {}), ("E-102", HX, .4, .6, 6, 1.5, 1.8, 1, {}), ("P-101A", PUMP, .4, .25, 2.5, 1.2, 1.4, 0, {}), ("P-101B", PUMP, .55, .25, 2.5, 1.2, 1.4, 0, {}), ("A-101", AIRC, .7, .65, 10, 6, 2, 8, {}), ("V-101", VES, .9, .65, 5, 2, 2.5, 1, {})],
     [("Liquids above their flash point are ranked as volatile liquid or gas: enter the real temperature.", "السوائل فوق نقطة الوميض بتتصنف متطايرة أو غاز: دخّل الحرارة الحقيقية.", "ISA Fig A.3"), G_LOW, ("Map every deck of a multi-level structure as its own zone.", "اعمل منطقة لكل دور في المنشآت متعددة الأدوار.", "ISA B.2")], cong="high")
_app("heater", "oil", "flame", "Fired heater / furnace", "فرن / سخان ناري", "Burner floor, fuel gas train", "منطقة الشعلات وخط الـ Fuel gas", (25, 18, 12), "Natural gas", 5, 40,
     [("H-101", HEAT, .5, .55, 8, 5, 10, 1.5, {"barg": 15, "temp": 350, "fluid": "Naphtha"}), ("FG-TRAIN", MAN, .15, .3, 4, 1.5, 1.8, 0, {"solid": False}), ("KO-FG", VES, .15, .8, 1, 1, 2.5, 0, {})], [G_HOT, ("The heater itself is an ignition source: gas detection belongs between the leak sources and the heater.", "الفرن نفسه مصدر اشتعال: كواشف الغاز مكانها بين مصادر التسريب والفرن.", "EGPC Table B2")], ign="high")
_app("tank_farm", "liquid", "tank", "Tank farm (atmospheric tanks)", "مستودع خزانات جوية", "Rim seal, dike, tank-side valves and pumps", "الـ Rim seal والـ Dike ومحابس الخزان والطلمبات", (70, 45, 14), "Crude oil", 1, 35,
     [("T-101", TANK, .27, .55, 22, 22, 12, 0, {"barg": .1}), ("T-102", TANK, .72, .55, 22, 22, 12, 0, {"barg": .1}), ("P-201", PUMP, .45, .06, 3, 1.2, 1.4, 0, {"barg": 8}), ("P-202", PUMP, .55, .06, 3, 1.2, 1.4, 0, {"barg": 8})],
     [("Rim-seal fires are detected with linear heat detection, placed prescriptively.", "حريق الـ Rim seal بيتكشف بكابل حراري (Linear heat) وبيتوزع إرشادياً.", "EGPC A.2"), G_LOW, G_PATH], occ="rare", ign="low", cong="low", manned="manned", gas="release")
# ------------------------------------------------------------------ LPG / LNG
_app("lpg_storage", "liquid", "sphere", "LPG spheres / bullets", "كرات / Bullets للـ LPG", "Bottom valves, drain and sample points", "محابس القاع ونقط الـ Drain والعينات", (55, 30, 14), "LPG", 8, 35,
     [("SPH-1", VES, .25, .55, 13, 13, 12, 1.5, {}), ("SPH-2", VES, .72, .55, 13, 13, 12, 1.5, {}), ("P-1", PUMP, .45, .1, 2.5, 1, 1.2, 0, {"barg": 15}), ("P-2", PUMP, .55, .1, 2.5, 1, 1.2, 0, {"barg": 15})], [G_LOW, ("Bottom valves and drains under the vessel are the credible leaks: look under the sphere.", "محابس القاع والـ Drain تحت الخزان هي التسريب المتوقع: غطّي تحت الكرة.", "EGPC Annex C-a"), G_PATH], occ="rare", ign="low", cong="low", gas="release")
_app("truck_loading", "liquid", "truck", "Truck loading rack", "منصة شحن عربيات", "Loading arms, hoses, pumps, drivers present", "أذرع شحن وخراطيم وطلمبات وسواقين", (30, 16, 6), "LPG", 12, 35,
     [("BAY-1", MAN, .3, .55, 4, 3, 3, 0, {"solid": False}), ("BAY-2", MAN, .65, .55, 4, 3, 3, 0, {"solid": False}), ("P-1", PUMP, .92, .3, 2.5, 1, 1.2, 0, {}), ("P-2", PUMP, .92, .6, 2.5, 1, 1.2, 0, {})], [G_LOW, ("Truck engines are ignition sources and the drivers are always there: high occupancy.", "محركات العربيات مصدر اشتعال والسواقين موجودين دايماً: التواجد عالي.", "EGPC Annex C steps 2-3"), ("Hoses and swivels are leak sources; the trucks also hide them from the flame detectors.", "الخراطيم والـ Swivels مصادر تسريب، والعربيات بتحجبها عن كواشف اللهب.", "EGPC §8.1")], occ="high", ign="moderate")
_app("lng", "liquid", "snow", "LNG vaporiser / peak shaving", "تغييز LNG", "Tank, pumps, vaporisers", "خزان وطلمبات ومبخرات", (50, 30, 10), "LNG", 8, -155,
     [("T-LNG", LPT, .2, .55, 12, 12, 9, 0, {"barg": .2}), ("P-LNG", PUMP, .45, .3, 2, 1, 1.2, 0, {}), ("E-VAP-1", HX, .65, .7, 4, 2, 6, 0, {"temp": 10}), ("E-VAP-2", HX, .8, .7, 4, 2, 6, 0, {"temp": 10})], [("Cold vapour is heavier than air near the spill and rises when it warms: detect low at the sources and high downwind.", "البخار البارد أثقل من الهوا عند الانسكاب وبعدين يطلع لما يدفا: كشف منخفض عند المصدر وعالي بعده.", "ISA B.5.2-12"), G_PATH], cong="low", ign="low")
_app("lpg_bottling", "liquid", "bottle", "LPG bottling hall", "صالة تعبئة أسطوانات", "Filling carousel, semi-open hall", "خط تعبئة في صالة شبه مفتوحة", (40, 20, 7), "LPG", 12, 35,
     [("FILL-1", MAN, .35, .5, 8, 8, 2, 0, {"solid": False}), ("CONV", PIPE, .75, .5, 14, 1.5, 1, 0, {"solid": False, "barg": 6})], [G_LOW, ("Small releases are normal when a cylinder is disconnected: set the alarm above that level or vote.", "تسريب بسيط طبيعي وقت فصل الأسطوانة: ارفع حد الإنذار فوقه أو استخدم التصويت.", "EGPC §8.3.3-3"), G_HVAC], occ="high", ign="moderate", indoor=True)
# ------------------------------------------------------------------ offshore
_app("well_bay", "offshore", "well", "Offshore well bay", "Well bay بحري", "Wellheads in a confined module (EGPC Annex D)", "رؤوس آبار في موديول محصور (EGPC Annex D)", (20, 20, 6), "Natural gas", 103, 38,
     [(f"WH-{i * 4 + j + 1:02d}", WELL, .175 + i * .2, .15 + j * .2, 1, 1, 2.5, 0, {"fp": -23.3, "nbp": 60}) for i in range(4) for j in range(4)], [G_HOT, ("Confirmed fire usually shuts the wells in, depressurises and starts the deluge: use 2ooN.", "الحريق المؤكد عادة بيقفل الآبار وينزل الضغط ويشغّل الـ Deluge: استخدم 2ooN.", "EGPC Annex D, Table A3")],
     loc="offshore", ign="low", actions={"fire": "Alarm, well shut-in, ESD, depressurisation, deluge"})
_app("off_module", "offshore", "module", "Offshore process module", "موديول معالجة بحري", "Congested separator / compressor deck", "دور فواصل وضواغط مزدحم", (28, 18, 7), "Natural gas", 60, 60,
     [("V-100", VES, .3, .7, 7, 2.5, 3, .5, {}), ("K-100", COMP, .3, .3, 6, 2.5, 3, .3, {}), ("E-100", HX, .7, .7, 5, 1.3, 1.5, .5, {}), ("P-100", PUMP, .75, .3, 2.5, 1.2, 1.4, .2, {"fluid": "Condensate"})],
     [("Congestion makes small clouds dangerous: the 5 m cloud of ISA Table 6 applies.", "الازدحام بيخلي السحابة الصغيرة خطيرة: سحابة 5 م من ISA Table 6 هي المستهدفة.", "ISA Table 6; HSE OTO 93 002"), G_HVAC], loc="offshore", cong="high")
_app("jetty", "offshore", "ship", "Marine jetty / loading arms", "رصيف بحري / Loading arms", "Loading arms, manifold, gangway", "أذرع شحن ومانيفولد وسلم", (40, 20, 12), "Crude oil", 10, 35,
     [("LA-1", MAN, .3, .6, 2, 2, 10, 0, {}), ("LA-2", MAN, .5, .6, 2, 2, 10, 0, {}), ("MAN-1", MAN, .5, .25, 14, 3, 1.5, 0, {"solid": False}), ("P-ST", PUMP, .85, .3, 2, 1, 1.2, 0, {})], [G_LOW, ("The coupler and swivels of the arm are the credible leaks; the ship side is outside the study.", "الـ Coupler والـ Swivels هي التسريب المتوقع؛ ناحية المركب خارج الدراسة.", "EGPC Annex C-a"), G_PATH], ign="low", cong="low")
_app("jetty_fsru", "offshore", "ship", "Marine jetty - gas from an FSRU", "رصيف بحري - استلام الغاز من سفينة التغييز", "High-pressure gas arms, ESD valves, export line", "أذرع غاز ضغط عالي ومحابس ESD وخط التصدير", (45, 24, 14), "Natural gas", 75, 10,
     [("GLA-01", MAN, .3, .8, 2.5, 2.5, 12, 0, {}), ("GLA-02", MAN, .48, .8, 2.5, 2.5, 12, 0, {}), ("MAN-01", MAN, .4, .5, 18, 3, 2, 0, {"solid": False}), ("ESDV-01", MAN, .68, .5, 3, 1.5, 2.2, 0, {}),
      ("PL-01", PIG, .7, .2, 9, 1.4, 1.5, .7, {}), ("V-VENT", VES, .9, .75, 2, 2, 3, 0, {"barg": 3})],
     [G_WELD, ("The coupler, the swivels and the emergency release of each arm, and the flanges of the ESD valves, are the credible leaks. The ship has its own detection and is outside the study.",
               "الـ Coupler والـ Swivels ووصلة الفصل الطارئ في كل دراع، وفلانشات محابس الـ ESD، هي التسريب المتوقع. السفينة ليها منظومة كشف خاصة وخارج الدراسة.", "EGPC Annex C-a"),
      ("A confirmed detection has to reach the ship as well: agree with the FSRU how the ship/shore link stops the send-out and releases the arms.",
       "الكشف المؤكد لازم يوصل للسفينة كمان: اتفق مع الـ FSRU إزاي الـ Ship/Shore link بيوقف الضخ ويفصل الأذرع.", "EGPC Table A3; terminal / FSRU interface"),
      ("High-pressure gas is lighter than air, but a leak that has just expanded is cold and may stay low at first: detect at the source and above it, not only high up.",
       "الغاز أخف من الهوا، لكن التسريب من ضغط عالي بيبرد وممكن يفضل واطي في الأول: اكشف عند المصدر وفوقه، مش فوق بس.", "ISA B.5.2-12"),
      ("Sun on the water and ship lights cause false alarms: aim flame detectors at the deck and use heads with good immunity.",
       "انعكاس الشمس على الميه وأنوار السفن بيعملوا إنذارات كاذبة: وجّه كواشف اللهب على السطح واختار موديلات مناعتها عالية.", "ISA B.5.1-14"),
      ("Is LNG handled on this jetty too (carrier to FSRU over the jetty)? Then add a zone with LNG: a spill runs over the deck and its cold vapour is heavy.",
       "فيه LNG بيعدّي على الرصيف كمان (من الناقلة للـ FSRU)؟ ضيف منطقة مائعها LNG: الانسكاب بيجري على السطح وبخاره البارد تقيل.", "ISA B.5.2-12"), G_PATH, G_UGLD, G_HVAC],
     ign="low", actions={"fire": "Alarm, close the jetty ESD valves, stop the FSRU send-out (ship/shore link), depressurise, start the fire monitors", "gas": "Alarm, close the jetty ESD valves, stop the FSRU send-out (ship/shore link), stop work on the jetty"})
# ------------------------------------------------------------------ power
_app("turbine", "power", "turbine", "Gas turbine enclosure", "غلاف توربينة غاز", "Fuel gas, hot surfaces, forced ventilation", "وقود غاز وأسطح ساخنة وتهوية قسرية", (12, 5, 4.5), "Natural gas", 25, 40,
     [("GT-1", COMP, .5, .5, 8, 2.4, 2.4, .8, {}), ("FG-SKID", MAN, .12, .5, 1.5, 1.2, 1.5, .3, {})], [("Detect gas in the ventilation outlet as well as at the skid: the air takes the leak there.", "اكشف الغاز في مخرج التهوية مع الـ Skid: الهوا بياخد التسريب هناك.", "ISA B.5.2; EGPC Table A3"), G_SMOKE, G_SCEN, G_HOT], indoor=True, ign="high", cong="high", occ="rare", gas="release")
_app("boiler", "power", "boiler", "Boiler house / burner front", "غلايات / واجهة الشعلات", "Fuel gas train, burners", "خط الوقود والشعلات", (25, 18, 12), "Natural gas", 4, 40,
     [("B-1", HEAT, .35, .55, 6, 6, 9, 0, {}), ("B-2", HEAT, .75, .55, 6, 6, 9, 0, {}), ("FG", MAN, .5, .12, 10, 1.5, 1.8, 0, {"solid": False})], [G_ROOF, G_HOT, G_SMOKE], indoor=True, ign="high")
_app("generator", "power", "gen", "Diesel generator / fire-pump house", "غرفة مولد ديزل / طلمبة حريق", "Diesel engine, day tank", "محرك ديزل وخزان يومي", (12, 8, 5), "Diesel", 4, 40,
     [("G-1", RECIP, .45, .5, 5, 2, 2.2, 0, {}), ("DAY-TK", TANK, .88, .8, 1.5, 1.5, 1.8, .8, {"barg": .1})], [G_SMOKE, ("Diesel below its flash point gives no gas cloud: fire mapping only, plus heat detection.", "الديزل تحت نقطة الوميض مبيعملش سحابة غاز: حريق بس، ومعاه كشف حراري.", "ISA Fig A.3")], indoor=True, ign="moderate", occ="rare", hazards=("fire",))
_app("lube", "power", "oil", "Lube / thermal oil system", "منظومة زيت تزييت / Thermal oil", "Hot oil pumps, tank, heater", "طلمبات زيت ساخن وخزان وسخان", (18, 12, 6), "Lube / thermal oil", 8, 280,
     [("P-OIL-A", PUMP, .3, .4, 2.2, 1, 1.3, 0, {}), ("P-OIL-B", PUMP, .5, .4, 2.2, 1, 1.3, 0, {}), ("TK-OIL", TANK, .8, .6, 3, 3, 3, 0, {"barg": .1})], [G_HOT, ("Above its flash point hot oil behaves as a volatile liquid; a pressurised leak also makes mist.", "الزيت الساخن فوق نقطة الوميض بيتصرف كسائل متطاير، والتسريب المضغوط بيعمل رذاذ.", "ISA Fig A.3")], ign="moderate")
_app("transformer", "power", "bolt", "Oil-filled transformers", "محولات زيتية", "Transformer bay with fire walls", "محولات بحوائط حريق", (20, 12, 7), "Lube / thermal oil", 0.2, 60,
     [("TR-1", TANK, .27, .5, 5, 3.5, 4.5, .3, {}), ("TR-2", TANK, .73, .5, 5, 3.5, 4.5, .3, {})], [("The EGPC table has no transformer: the factor of an atmospheric tank (1) is used - record it as an assumption.", "جدول EGPC مفيهوش محولات: استخدمنا معامل الخزان الجوي (1) — سجّلها كافتراض.", "EGPC Annex C step 1"), ("The ranking often gives 'no FGS required' here; if the company or the insurer asks for detection, set the grade by hand with that reason.", "التصنيف غالباً بيطلع 'مش محتاج كشف'؛ لو الشركة أو التأمين طالبين كشف، حدد الدرجة يدوي بالسبب ده.", "EGPC Table 1"), G_SMOKE], ign="moderate", occ="rare", hazards=("fire",), cong="low")
# ------------------------------------------------------------------ toxic / hydrogen
_app("hydrogen", "chem", "h2", "Hydrogen compressor / electrolyser", "ضاغط هيدروجين / Electrolyser", "Invisible flame, very light gas", "لهب غير مرئي وغاز خفيف جداً", (20, 12, 6), "Hydrogen", 100, 40,
     [("K-H2", COMP, .35, .5, 4, 2, 2.2, 0, {}), ("V-H2", VES, .75, .6, 1.2, 1.2, 4, 0, {}), ("MAN-H2", MAN, .6, .2, 5, 1, 1.2, 0, {"solid": False})], [G_H2, G_ROOF], ign="moderate", indoor=True)
_app("ammonia", "chem", "nh3", "Ammonia storage / refrigeration", "تخزين / تبريد أمونيا", "Toxic and weakly flammable, lighter than air", "سام وضعيف الاشتعال وأخف من الهوا", (30, 18, 7), "NH3", 12, 35,
     [("V-NH3", VES, .3, .6, 8, 2.4, 2.8, 1, {}), ("K-NH3", COMP, .7, .6, 3, 1.8, 2, 0, {}), ("P-NH3", PUMP, .7, .25, 2, 1, 1.2, 0, {})], [G_TOX, ("Cold ammonia release can stay low as a mist before it rises: add low detectors at the vessel.", "تسريب الأمونيا البارد ممكن يفضل منخفض كضباب قبل ما يطلع: زوّد كواشف منخفضة عند الخزان.", "ISA B.5.2-12")], tox=("NH3", 1_000_000), hazards=("fire", "gas", "toxic"))
_app("chlorine", "chem", "cl2", "Chlorination building", "مبنى كلور", "Drums / cylinders, evaporator; toxic only", "أسطوانات كلور و Evaporator؛ سام فقط", (15, 10, 5), "Cl2", 6, 25,
     [("DRUM-1", VES, .25, .5, 2.2, 1, 1, .3, {}), ("DRUM-2", VES, .5, .5, 2.2, 1, 1, .3, {}), ("EVAP", HX, .8, .5, 1.2, 1.2, 2, 0, {})], [G_TOX, G_LOW, ("Chlorine does not burn: only the toxic hazard is ranked.", "الكلور مبيولعش: التصنيف للسام بس.", "EGPC Annex C step 6")], indoor=True, occ="rare", tox=("Cl2", 1_000_000), hazards=("toxic",))
_app("benzene", "chem", "ring", "Benzene / aromatics unit", "وحدة بنزين عطري (Benzene)", "Not seen by standard IR open path", "مش بيتشاف بكواشف المسار المفتوح IR", (30, 20, 8), "Benzene", 8, 60,
     [("P-BZ-A", PUMP, .3, .3, 2.2, 1, 1.3, 0, {}), ("P-BZ-B", PUMP, .5, .3, 2.2, 1, 1.3, 0, {}), ("V-BZ", VES, .4, .7, 6, 2, 2.4, 1, {}), ("E-BZ", HX, .8, .7, 5, 1.2, 1.5, 1, {})], [("Benzene: use catalytic / PID heads, not infrared.", "البنزين العطري: استخدم Catalytic أو PID مش IR.", "EGPC A.1"), G_LOW, G_TOX], tox=("Benzene", 500_000), hazards=("fire", "gas", "toxic"))
_app("methanol", "chem", "flask", "Methanol / solvent unit", "ميثانول / مذيبات", "Nearly invisible flame", "لهب شبه غير مرئي", (25, 16, 6), "Methanol", 5, 35,
     [("P-ME-A", PUMP, .3, .4, 2, 1, 1.2, 0, {}), ("P-ME-B", PUMP, .5, .4, 2, 1, 1.2, 0, {}), ("TK-ME", TANK, .8, .6, 4, 4, 4, 0, {"barg": .05})], [("Take the flame detector range for alcohol fires from the vendor: it is shorter than for n-heptane.", "خد مدى كاشف اللهب لحرائق الكحول من المصنّع: أقل من n-Heptane.", "EGPC §8.3.1"), G_LOW])
_app("co2_room", "chem", "co2", "CO2 / inert gas store", "غرفة CO2 / غاز خامل", "Asphyxiation of people in a closed room", "خطر اختناق في غرفة مقفولة", (10, 6, 4), "CO2", 57, 25,
     [("CO2-BANK", VES, .5, .6, 5, 1, 2, 0, {})], [G_LOW, ("Alarm outside the door too, so that nobody walks into the gas.", "إنذار بره الباب كمان عشان محدش يدخل على الغاز.", "EGPC Table B3")], indoor=True, occ="rare", tox=("CO2", 1_000_000), hazards=("toxic",), action="alarm_only")
# ------------------------------------------------------------------ buildings
_app("air_intake", "building", "wind", "Air intakes of an occupied building", "مداخل هوا مبنى مأهول", "Control room / quarters: prescriptive, 2oo3 at the duct", "غرفة تحكم / سكن: إرشادي 2oo3 عند المجرى", (4, 4, 3), "Natural gas", 0.1, 25,
     [("INTAKE", PIPE, .5, .5, 1.5, 1.5, 1.5, .8, {"solid": False})], [G_HVAC, ("This is a receptor, not a source: placement is rule based and does not need a coverage figure.", "ده مكان بيتأثر مش مصدر: التوزيع بقاعدة ومش محتاج نسبة تغطية.", "EGPC §8.2.1, Table B2")], occ="high", ign="moderate", method="prescriptive", hazards=("gas",),
     actions={"gas": "Alarm, stop ventilation, close dampers, isolate power"})
_app("analyser", "building", "lab", "Analyser house / laboratory", "Analyser house / معمل", "Sample lines in a small closed room", "خطوط عينات في غرفة صغيرة", (6, 4, 3), "Natural gas", 3, 25,
     [("AN-1", PIPE, .3, .8, 2, .6, 1.8, .2, {}), ("AN-2", PIPE, .7, .8, 2, .6, 1.8, .2, {})], [G_ROOF, G_HVAC, ("Check oxygen deficiency from nitrogen or carrier gas.", "راجع نقص الأكسجين بسبب النيتروجين أو غاز الحمل.", "EGPC Table B3")], indoor=True, ign="moderate", hazards=("gas",))
_app("battery", "building", "battery", "Battery room (hydrogen off-gas)", "غرفة بطاريات (هيدروجين)", "Hydrogen under the ceiling during charging", "هيدروجين تحت السقف وقت الشحن", (8, 5, 3.5), "Hydrogen", 0.05, 25,
     [("BAT-1", PIPE, .5, .3, 6, .8, 1.2, .3, {}), ("BAT-2", PIPE, .5, .75, 6, .8, 1.2, .3, {})], [G_H2, G_ROOF, ("The EGPC table has no battery bank: base factor 1 is used - record it as an assumption.", "جدول EGPC مفيهوش بطاريات: استخدمنا معامل 1 — سجّلها كافتراض.", "EGPC Annex C step 1"), G_SMOKE], indoor=True, occ="rare", ign="moderate", hazards=("gas",))
_app("store", "building", "boxes", "Flammable-liquid store / warehouse", "مخزن سوائل قابلة للاشتعال", "Drums on racks, closed building", "براميل على أرفف في مبنى مقفول", (24, 14, 7), "Methanol", 0.05, 30,
     [("RACK-1", TANK, .5, .3, 18, 1.5, 4, 0, {}), ("RACK-2", TANK, .5, .7, 18, 1.5, 4, 0, {})], [G_LOW, G_SMOKE, ("Racks hide the fire: check the view into every aisle.", "الأرفف بتحجب الحريق: راجع الرؤية في كل ممر.", "EGPC §8.1")], indoor=True, ign="average")
_app("custom", "building", "plus", "Other area or room", "مكان تاني أو غرفة أخرى", "Your own size, fluid and equipment", "مقاسك والمائع والمعدات اللي تختارها", (20, 15, 6), "Natural gas", 10, 30, [("EQ-001", VES, .5, .5, 4, 2, 2.5, 0, {})], [G_WELD, G_SMOKE])


def catalogue() -> dict:
    """What the start page needs (no equipment rows)."""
    keep = ("key", "group", "icon", "en", "ar", "sub_en", "sub_ar", "size", "fluid", "barg", "temp", "indoor", "occ", "ign", "cong",
            "tox", "manned", "loc", "action", "hazards", "notes")
    return {"groups": GROUPS, "apps": [{**{k: a[k] for k in keep}, "n_eq": len(a["eq"])} for a in A.values()]}


def build(key: str, o: dict | None = None) -> Project:
    """A new study for the application. ``o``: name, length, width, height, fluid, barg, temp, indoor, occupancy, ignition,
    congestion, tox_gas, tox_ppm, phase, location, manned, action_mode, split (one zone per hazard), x0, y0."""
    a = A.get(key)
    if a is None:
        raise ValueError(f"Unknown application: {key}")
    o = {k: v for k, v in (o or {}).items() if v not in (None, "")}
    p = Project()
    L, W, H = (float(o.get(k, v)) for k, v in zip(("length", "width", "height"), a["size"]))
    if min(L, W, H) <= 0:
        raise ValueError("Length, width and height must be more than zero.")
    x0, y0 = float(o.get("x0", 0)), float(o.get("y0", 0))
    sx, sy = min(L / a["size"][0], 1), min(W / a["size"][1], 1)      # a smaller plot shrinks the items, a larger one spreads them
    fluid, barg, temp = o.get("fluid", a["fluid"]), float(o.get("barg", a["barg"])), float(o.get("temp", a["temp"]))
    tox, ppm = (o.get("tox_gas") or (a["tox"] or ("H2S", 0))[0]), float(o.get("tox_ppm", (a["tox"] or ("", 0))[1]))
    indoor = bool(o.get("indoor", a["indoor"]))
    auto_h = not indoor and "height" not in o                  # in the open air nothing ends the place: the equipment says how high to look
    if auto_h:
        H = max(ez + eh for *_x, eh, ez, _ov in a["eq"]) + 2
    i = p.info
    i.name = o.get("name") or f"F&G Mapping Study - {a['en']}"
    i.unit, i.phase, i.location = o.get("unit") or a["en"], o.get("phase", "feed"), o.get("location", a["loc"])
    i.manned = o.get("manned", a["manned"])
    ph = p.philosophy
    ph.fire_philosophy, ph.gas_philosophy, ph.gas_method = a["fire"], a["gas"], a["method"]
    ph.action_mode = o.get("action_mode", a["action"])
    ph.fire_actions, ph.gas_actions = a["actions"].get("fire", ph.fire_actions), a["actions"].get("gas", ph.gas_actions)
    if ph.action_mode == "alarm_only" and "fire" not in a["actions"]:
        ph.fire_actions = ph.gas_actions = ph.toxic_actions = "Alarm; the operator confirms and isolates"
    if o.get("toxic") is False:                                 # the engineer: no toxic gas in this study
        ppm = 0.0
    lim = R.TOXIC_GASES.get(tox)
    if ppm > 0 and lim and tox != "H2S":                       # the same rule as the H2S defaults 10 / 50 ppm: TWA and half of the IDLH
        ph.toxic_alarm_ppm, ph.toxic_action_ppm = lim[2], round(lim[0] / 2, 2)
    base = dict(x0=x0, y0=y0, x1=round(x0 + L, 3), y1=round(y0 + W, 3), floor_z=0.0, ceiling_z=H, indoor=indoor,
                occupancy=o.get("occupancy", a["occ"]), ignition=o.get("ignition", a["ign"]), congestion=o.get("congestion", a["cong"]),
                graded_mode="zone" if indoor else "equipment", description=a["en"])
    main = Zone(name="Z-01", **base)
    p.zones = [main]
    for tag, typ, fx, fy, el, ew, eh, ez, ov in a["eq"]:
        l, w, h = el * sx, ew * sy, min(eh, max(H - ez - .1, .3))
        fl = ov.get("fluid", fluid) if fluid == a["fluid"] else fluid
        fp, nbp = F.FP_NBP.get(fl, (None, None))
        b = ov["barg"] * barg / a["barg"] if "barg" in ov and a["barg"] else ov.get("barg", barg)
        p.equipment.append(Equipment(
            tag=tag, zone_id=main.id, eq_type=typ, fluid=fl, pressure_psig=round(max(b, 0) * 14.5038, 1), temp_c=ov.get("temp", temp) if temp == a["temp"] else temp,
            flash_point_c=ov.get("fp", fp), nbp_c=ov.get("nbp", nbp), h2s_ppm=max(ov.get("ppm", 0), ppm) if ppm else 0, tox_gas=tox,
            x=round(x0 + min(max(fx * L - l / 2, 0), L - l), 2), y=round(y0 + min(max(fy * W - w / 2, 0), W - w), 2), length=round(l, 2),
            width=round(w, 2), height=round(h, 2), elevation=ez, solid=ov.get("solid", True), notes="typical item of the template: check"))
    notes: list = []
    want = [h for h in ("fire", "gas", "toxic") if h in a["hazards"] and (h != "toxic" or o.get("toxic") is not False) or h == "toxic" and ppm > 0] or ["fire", "gas"]
    ph.toxic_gas = "toxic" in want
    s = ST.set_main(p, ST.of(fluid, p, pressure_psig=round(max(barg, 0) * 14.5038, 1), temp_c=temp, h2s_ppm=ppm, tox_gas=tox))
    for e in p.equipment:
        ST.follow(e, s)
    if auto_h:
        main.hazards, vs = "all", [ZR.fire_vertical(p, main)] + [ZR.gas_vertical(p, main, hazard="gas")]
        main.ceiling_z = max(v.z1 for v, h in zip(vs, ("fire", "gas")) if h in want or len(want) == 1)
        base["ceiling_z"] = main.ceiling_z
    if o.get("split") or len(want) == 1:
        p.zones = [Zone(name={"fire": "Fire zone", "gas": "Gas zone", "toxic": "Toxic zone"}[h], hazards=h, **base) for h in want]
        for z in list(p.zones):
            v = ZR.fire_vertical(p, z) if z.hazards == "fire" else ZR.gas_vertical(p, z)
            if z.hazards == "toxic":                             # where people are: walkways, escape routes, entrances
                z.ceiling_z = min(H, 2.5)
                notes.append(f"{z.name}: the graded volume is the level where people walk (0 - {z.ceiling_z:g} m), EGPC 8.2.2.2; "
                             "add a zone for every raised platform that is used.")
            elif indoor and v.basis == "light" and H > 6:      # a high hall: where the gas collects, and where it starts
                z.floor_z, z.name, roof = round(H - 5, 2), "Gas zone - roof", z
                buf, E = ph.graded_buffer_m, p.equipment
                low = Zone(name="Gas zone - equipment", hazards="gas", **{
                    **base, "graded_mode": "equipment", "ceiling_z": roof.floor_z, "floor_z": max(min(e.elevation for e in E), 0.0),
                    "x0": round(max(x0, min(e.x for e in E) - buf), 2), "x1": round(min(x0 + L, max(e.x + e.length for e in E) + buf), 2),
                    "y0": round(max(y0, min(e.y for e in E) - buf), 2), "y1": round(min(y0 + W, max(e.y + e.width for e in E) + buf), 2)})
                p.zones.insert(p.zones.index(z) + 1, low)
                notes.append(f"The gas of the {H:g} m high hall is mapped in two volumes: the 5 m accumulation layer under the roof "
                             f"({roof.name}) and {buf:g} m around the equipment ({low.name}, EGPC 8.2.2.1).")
            elif v.basis != "none" and v.z1 - v.z0 >= .3 and not (indoor and v.basis == "fire"):
                z.floor_z, z.ceiling_z = max(v.z0, 0.0), min(v.z1, H) if indoor else v.z1
            if indoor and z.hazards == "fire" and max(L, W) > 15:
                z.graded_mode = "equipment"
        for e in p.equipment:
            e.zone_id = p.zones[0].id
    p.assumptions = [f"Zone size {L:g} x {W:g}{'' if auto_h else f' x {H:g}'} m, equipment positions and process data are typical values of the application "
                     f"'{a['en']}' until they are replaced by project data."] + notes
    p.d3d_settings["application"] = {"key": key}
    p.grid_res_m = 0.5 if max(L, W) <= 12 else 1.0
    return p
