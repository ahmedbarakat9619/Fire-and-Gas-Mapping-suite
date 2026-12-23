"""Recognition of process equipment and of the places it can leak, for all oil & gas applications.

It is an engine of evidence, not a trained network: every kind of equipment has its words (English and Arabic), its tag
letters, its shape, its usual size and its leak points (``KB``). What the drawing says about a shape - a text in or beside
it, the name of its block or layer, the pipes that end at it, its size - is weighed, and the result is a type with a
confidence and the reasons for it. Nothing becomes equipment because of its shape alone: a pipe that gets wider is a pipe,
a circle on a pipe is a valve and a circle with a letter in it is a grid bubble.

    >= SURE    taken over (the engineer can still change it)
    >= ASK     put to the engineer: "is this ...?"
    below      not mentioned as equipment, only counted
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from . import progress as PG
from . import fittings as FT
from . import label as LB
from .near import Near, Runs, around

SURE, ASK = 0.5, 0.25
_LONG = {"compressor", "pump", "generator", "finfan", "turbine"}      # never drawn as a circle
PV = "Pressure vessel/reactor"


@dataclass(frozen=True)
class Kind:
    key: str                    # type of the drawing library
    eq: str                     # type of the ISA ranking
    en: str
    ar: str
    words: str                  # regular expression, upper case
    tags: str = ""              # tag letters: "P|G" (certain), "V" in ``weak`` when other things have them too
    weak: str = ""
    shape: str = ""             # "round" | "rect" | "" = any
    size: tuple = (0.3, 60.0)   # longest side in plan, m
    leaks: tuple = ()           # (kind, text, where) where: "end" both ends of the long side, "end1" one end, "mid" the centre
    round_key: str = ""         # library type when it is drawn round


_SEAL = lambda en: (("seal", f"{en} shaft seal", "mid"),)  # noqa: E731
KB = (
    Kind("loading_arm", "Piping manifold", "Loading arm", "ذراع تحميل", r"(MARINE |TRUCK |UN)?LOADING ?ARM|\bMLA\b|CHICKSAN|ذراع (ال)?(تحميل|شحن|تفريغ)", "LA|MLA", "",
         size=(.8, 8), leaks=(("flange", "swivel joints and flanged connection of the loading arm", "mid"),)),
    Kind("pig_launcher", "Pig launcher/receiver", "Pig launcher / receiver", "قاذف / مستقبل Pig", r"PIG(GING)?[ -]?(LAUNCHER|RECEIVER|TRAP|SIGNAL ?BARREL)|\b(LAUNCHER|(?<!AIR )RECEIVER(?! ?(TANK|VESSEL|DRUM))|SCRAPER ?TRAP)\b|\bPIG\b|مصيدة|قاذف|كاشط",
         "PL|PR|LR|ST", "", "rect", (1.5, 20), (("closure", "quick-opening closure (door) of the pig trap", "end1"),)),
    Kind("finfan", "Air-cooled heat exchanger", "Air cooler", "مبرد هوائي", r"FIN[ -]?FAN|AIR[ -]?(COOLED( ?HEAT)?( ?EXCHANGER)?|COOLER)|AFTER ?COOLER|مبرد هواء|تبريد هوائي", "AC|EA|AE", "", "rect", (1.5, 30),
         (("flange", "header box plugs and nozzles of the air cooler", "end"),)),
    Kind("hex_st", "Shell & tube heat exchanger", "Heat exchanger", "مبادل حراري", r"EXCHANGER|ECHANGEUR|\bEXCH\b|REBOILER|CONDENSER|\bHEX\b|CHILLER|COLD ?BOX|مبادل|مكثف", "E|HE|EX", "", "", (.8, 14),
         (("flange", "channel and shell flanges of the exchanger", "end"),)),
    Kind("fired_heater", "Fired heater", "Fired heater", "فرن / سخان", r"FIRED ?HEATER|FURNACE|CHAUDIERE|\bBOILER\b|WATER ?BATH|LINE ?HEATER|INDIRECT ?HEATER|\bHEATER\b|INCINERATOR|OXIDI[SZ]ER|سخان|فرن|غلاية", "H|FH|WBH|B", "F", "", (.8, 30),
         (("flange", "burner fuel train of the heater", "end1"),)),
    Kind("compressor", "Compressor/expander", "Compressor", "ضاغط", r"COMPRESS(OR|EUR)|EXPANDER|BLOWER|TURBO|\bCOMP\b|ضاغط|كباس", "K|KT", "C", "", (.6, 30), _SEAL("compressor")),
    Kind("turbine", "Compressor/expander", "Turbine", "توربينة", r"TURBINE|توربين", "GT", "", "rect", (1, 30), (("seal", "fuel gas train of the turbine", "mid"),)),
    Kind("generator", "Compressor/expander", "Engine / generator set", "مولد / محرك", r"\bGENERATOR(?! ?ROOM)|GEN-?SET|GAS ?ENGINE$|مولد", "GE|GEN", "G", "rect", (1, 20), (("seal", "fuel gas train of the engine", "mid"),)),
    Kind("flare", "Fired heater", "Flare / vent stack", "شعلة", r"FLARE ?(STACK|TIP)|VENT ?STACK|COLD ?VENT|^[HL]P ?FLARE$|شعلة", "", "FL", "round", (.2, 6), ()),
    Kind("pump", "Centrifugal pump", "Pump", "مضخة / طلمبة", r"(?<!SUMP )PUMPS?\b|\bPOMPES?\b|مضخ|طلمب", "P|PA|PU", "G", "", (.3, 8), _SEAL("pump")),
    Kind("sump", "Sump/sump pump", "Sump / drain pit", "Sump / حفرة تصريف", r"\bSUMP\b|DRAIN ?(PIT|TANK|DRUM|VESSEL)|SUL(PH|F)UR ?PIT|DEGASSING ?PIT|SLOP|CATCH ?BASIN|بيارة", "", "", "", (.4, 12), (("vent", "vent of the sump", "mid"),)),
    Kind("wellhead", "Production wellheads", "Wellhead / Christmas tree", "رأس بئر", r"WELL ?HEAD|(CHRISTMAS|XMAS|X-MAS) ?TREE|\bWELL ?(NO|#|-)? ?\d+|رأس بئر|رؤوس آبار|بئر", "WH|XT", "W", "", (.4, 8),
         (("flange", "flanges and stuffing box of the wellhead", "mid"),), "vessel_v"),
    Kind("metering", "Piping manifold", "Metering skid / meter", "عداد / Metering", r"METER(ING)?( ?(SKID|RUN|STATION))?\b|ORIFICE|PROVER|عداد|قياس الغاز", "FE|FQ", "", "rect", (.3, 20),
         (("flange", "flanges of the meter run", "end"),)),
    Kind("manifold", "Piping manifold", "Manifold / header", "مانيفولد", r"MANIFOLD|مانيفولد|مجمع خطوط", "MF", "", "rect", (.6, 40), (("flange", "flanged valves of the manifold", "mid"),)),
    Kind("filter", PV, "Filter / strainer", "فلتر", r"FILTER( ?SEPARATOR)?|FILTRE|STRAINER|COALESCER|DUST ?SCRUBBER|CYCLONE|فلتر|مرشح|مصفاة", "FL|FS|FIL|CF", "F", "", (.25, 8), (("closure", "closure of the filter", "end1"),), "vessel_v"),
    Kind("separator", PV, "Separator / scrubber", "فاصل", r"SEPARAT(OR|EUR)|SCRUBBER|(KNOCK ?-?OUT|K\.?O\.?|FLASH) ?(DRUM|POT|VESSEL)|SLUG ?CATCHER|DESALTER|TREATER|فاصل|سكرابر", "KO|SEP", "S", "", (.4, 60),
         (("flange", "manway, nozzles and level connections of the vessel", "end"),), "vessel_v"),
    Kind("column", "Column/tower/contactor", "Column / contactor", "برج", r"COLUMN|\bTOWER\b|CONTACTOR|ABSORBER|STRIPPER|FRACTIONATOR|DE[ -]?(METHAN|ETHAN|PROPAN|BUTAN|ISOBUTAN)I[SZ]ER|DEHYDRATOR|STABILI[SZ]ER|REGENERATOR|\bSTILL\b|SPLITTER|RECTIFIER|برج (?!كهرباء)", "", "C|T", "round", (.4, 12),
         (("flange", "manway and nozzles of the column", "mid"),), "column"),
    Kind("sphere_tank", "LP storage tank", "Sphere", "خزان كروي", r"\bSPHERE\b|SPHERICAL|كروي", "", "", "round", (4, 40), (("flange", "bottom nozzle and valves of the sphere", "mid"),), "sphere_tank"),
    Kind("bullet", PV, "Bullet / LPG tank", "خزان بوتاجاز", r"\bBULLET\b|LPG ?(TANK|VESSEL|STORAGE)|خزان بوتاجاز", "", "", "rect", (2, 80), (("flange", "bottom nozzle and valves of the bullet", "end1"),)),
    Kind("tank", "Atmospheric storage tank", "Storage tank", "خزان", r"\bTANKS?\b|\bTK\b(?![- ]?\d)|\bBAC\b|\bRESERVOIR\b|خزان|تانك", "T|TK", "", "", (.8, 120), (("vent", "vent and gauge hatch of the tank", "mid"), ("flange", "shell nozzle and valve of the tank", "end1")), "tank"),
    Kind("reactor", PV, "Reactor", "مفاعل", r"REACTOR|CONVERTER|مفاعل", "R", "", "", (.4, 15), (("flange", "manway and nozzles of the reactor", "mid"),), "reactor"),
    Kind("regulator", "Piping manifold", "Pressure reduction / regulator", "محطة تخفيض", r"\bPRMS\b|\bPRS\b|REGULATOR|PRESSURE ?REDUC|REDUCING ?STATION|تخفيض", "PRS", "", "rect", (.4, 20), (("flange", "flanged regulators and relief valves", "mid"),)),
    Kind("dispenser", "Piping manifold", "Dispenser", "طلمبة تموين", r"DISPENSER|FUEL(L)?ING ?POINT|موزع", "DSP", "", "", (.3, 4), (("other", "hose and breakaway of the dispenser", "mid"),)),
    Kind("cylinders", PV, "Cylinder rack / cascade", "أسطوانات", r"CASCADE|CYLINDERS?\b|BOTTLE ?RACK|STORAGE ?BANK|اسطوانات|أسطوانات", "", "", "", (.4, 15), (("flange", "manifold valves of the cylinders", "mid"),)),
    Kind("vessel_v", PV, "Vessel", "وعاء ضغط", r"VESSEL|\bDRUM\b|ADSORBER|MOL(E|ECULAR)?[ -]?SIEVE|GUARD ?BED|\bBALLON\b|ACCUMULATOR|SURGE|RECEIVER ?TANK|وعاء", "V|D|VS", "", "", (.25, 60), (("flange", "manway, nozzles and level connections of the vessel", "end"),), "vessel_v"),
    Kind("skid", PV, "Package / skid", "وحدة مجمعة", r"\bSKID\b|PACKAGE|VAPOU?R ?RECOVERY|\bVRU\b|INJECTION ?UNIT|وحدة", "X|PK|PKG|SK|Z", "A", "rect", (.6, 40), (("flange", "flanged connections at the edge of the skid", "end"),)),
)
BY = {k.key: k for k in KB}
# asset types of the library that are not kinds of their own
SAME = {"pig_receiver": "pig_launcher", "drum_h": "vessel_v", "pump_skid": "pump"}
LIB = {"fired_heater": "box", "sump": "box", "wellhead": "box", "filter": "drum_h", "regulator": "metering", "dispenser": "cabinet",
       "cylinders": "skid"}                               # drawn with this library type
_LOOSE = {"skid", "manifold"}
_FIRST = re.compile(r"[\u0600-\u06ff]|\b(BALLON|POMPE|BAC|ECHANGEUR|COMPRESSEUR|SEPARATEUR|FILTRE|RESERVOIR|CHAUDIERE)\b")
_WORDS = [(k, re.compile(k.words, re.I)) for k in KB]
# a word that is only part of a sentence, a place or a destination says nothing about the shape beside it
_NOT = re.compile(r"\b(FROM|TO|SEE|REFER|FOR|DETAIL|SECTION|NOTE|LINE(?! ?HEATER)|(SUCTION|DISCHARGE)(?=\s*(LINE|HEADER|NOZZLE|FLANGE|PIPE|PIPING|HOSE|SIDE|$))|ROOM|HOUSE|SHELTER|AREA|FARM|FOUND\w*|PLINTH|SUPPORT|PIT WALL|CABLE|EARTH\w*|FUTURE|TELECOM\w*|LIGHTING|MAST)\b|TOWER ?\d+ ?M\b|"
                  r"^(من|الى|إلى)\b|غرفة|قاعدة", re.I)
_PART = re.compile(r"^(XV|HV|SV|SDV|ESDV|ESD|BDV|MOV|FCV|PCV|LCV|TCV|FV|LV|TV|PV|PSV|PRV|TSV|RV|GOV|BV|CV|NRV|PT|TT|LT|FT|PG|TG|LG|PI|TI|LI|FI|PIT|TIT|LIT|FIT|GD|FD|MCP|HS|IJ|RO|MS|PS|SP|TP)$")


_OIL = re.compile(r"\b(LUBE|SEAL|CONTROL|HYDRAULIC) ?OIL ?(SKID|CONSOLE|SYSTEM|UNIT|PACKAGE|RESERVOIR|MODULE)\b", re.I)
_BUILDING = re.compile(r"CONTROL ?ROOM|SUB-?STATION|TRANSFORMER|SWITCH ?(GEAR|ROOM|BOARD)|\bMCC\b|GUARD ?(HOUSE|ROOM)|GATE ?HOUSE|\bOFFICES?\b|WORK ?SHOP|WARE ?HOUSE|\bADMIN|"
                       r"MOSQUE|PARKING|BATTERY ?ROOM|غرفة (ال)?(تحكم|كهرباء|حراسة|بطاريات)|محول|مكاتب|مسجد|ورشة", re.I)


def kind_of(key: str) -> Kind | None:
    return BY.get(SAME.get(key, key))


def read_words(text: str) -> list:
    """[(kind, weight, what was read)] a text, a block or a layer name says."""
    u = " ".join(re.sub(r"[_|]+", " ", str(text or "")).upper().split())
    if not u:
        return []
    if len(u) > 60 or _NOT.search(u):
        return []
    if _OIL.search(u):                                    # the oil console of a machine is not the machine
        return [(BY["skid"], .75, _OIL.search(u).group(0))]
    got = [(m.end(), m.start(), i, k, m.group(0).strip()) for i, (k, rx) in enumerate(_WORDS) for m in rx.finditer(u)]
    got = [q for q in got if q[3].key not in _LOOSE] or got    # a skid, a package: only when nothing else is said
    if not got:
        return []
    if _FIRST.search(u):                                  # "BALLON DE GAZ", "طلمبة خزان": the item comes first
        q = min(got, key=lambda q: (q[1], q[2]))
    else:                                                 # "COMPRESSOR SUCTION SCRUBBER", "REGENERATOR REFLUX DRUM": it comes last
        q = max(got, key=lambda q: (q[0], -q[2]))
    return [(q[3], .75, q[4])]


def read_tag(text: str) -> tuple:
    """(tag, [(kind, weight)]) of an equipment tag like P-101A; valves and instruments have tags that are not equipment."""
    u = " ".join(str(text or "").upper().split())
    if len(u) > 40 or re.search(r'"|\bEL\b|[=±]', u) or _NOT.search(u):
        return "", []
    for p, tag in LB.tags(u):
        if _PART.match(p):
            continue
        got = [(k, .5) for k in KB if p in k.tags.split("|")] + [(k, .25) for k in KB if p in k.weak.split("|")]
        if got:
            return tag, got
    return "", []


@dataclass
class Shape:
    """Something drawn that may be equipment."""
    box: tuple                  # x0, y0, x1, y1
    round: bool = False
    layer: str = ""
    block: str = ""
    role: str = "auto"          # role of its layer
    traced: bool = False        # put there by the engineer
    key: str = ""               # library type the engineer gave it
    texts: list = field(default_factory=list)          # [(distance, text)]
    pipes: int = 0              # pipes that end at it
    on_pipe: bool = False       # a pipe runs through its middle, no wider than itself


@dataclass
class Verdict:
    key: str = ""               # key of KB, "" = equipment of a type that cannot be told
    conf: float = 0.0
    tag: str = ""
    why: list = field(default_factory=list)
    harmless: str = ""          # text that says that nothing flammable or toxic is in it
    fluid: str = ""             # what its texts say is in it, "" = nothing said
    said: str = ""              # the text that says so
    label: str = ""             # tag written on it, also of letters the tables do not know
    maybe: list = field(default_factory=list)     # types it can be when only the tag speaks and its letter has several meanings

    round: bool = False

    @property
    def kind(self):
        return kind_of(self.key) or (BY["vessel_v"] if self.maybe else None)

    @property
    def lib(self):
        return LIB.get(self.key, self.key or ("vessel_v" if self.round and self.maybe else "box"))

    @property
    def eq_type(self):
        return self.kind.eq if self.kind else PV


def judge(s: Shape) -> Verdict:
    """Weigh what is known about a shape."""
    v, score, why = Verdict(round=s.round), {}, {}
    W, H = s.box[2] - s.box[0], s.box[3] - s.box[1]
    big = max(W, H)

    def add(key, w, text):
        score[key] = 1 - (1 - score.get(key, 0)) * (1 - w)
        why.setdefault(key, []).append(text)
    if s.key and kind_of(s.key):
        add(kind_of(s.key).key, 1.0, "type given in the drawing")
    said, tagged = False, set()
    for _d, t in sorted(s.texts):
        for k, w, m in read_words(t):
            add(k.key, w, f"text '{str(t)[:40]}'")
            said = True
        tag, got = read_tag(t)
        if tag:
            v.tag = v.tag or tag
            # one letter, several types: the shape leaves out what it cannot be
            got = [q for q in got if not (len(got) > 1 and (q[0].key == "column" and not s.round and big > 1.5 * min(W, H) or q[0].key in _LONG and s.round))]
            tagged = {k.key for k, _w in got}
            for k, w in got:                              # words are plainer than the letter of a tag
                add(k.key, w if not said or k.key in score else .3 * w, f"tag {tag}")
        elif not v.label:
            v.label = next((q for p, q in LB.tags(t) if not _PART.match(p)), "")
    for name, w, what in ((s.block, .7, "block"), (s.layer, .55, "layer")):
        for k, _w, m in read_words(name):
            add(k.key, w * (1 if not said or k.key in score else .4), f"{what} '{name[:40]}'")
    house = next((str(t) for d, t in sorted(s.texts) if d <= 1 and _BUILDING.search(str(t))), "")
    if house and not said and not s.key:
        if not s.traced:
            return Verdict(conf=0.0, why=[f"text '{house[:40]}': a building or an electrical item"])
        v.harmless = house
    if not s.traced and s.on_pipe and not said:
        return Verdict(conf=0.0, why=["round body on a pipe: a valve or a fitting"])
    if s.round and not s.traced and any(re.fullmatch(r"[A-Z]{1,2}|\d{1,2}'?|[A-Z]-?\d", str(t).strip().upper()) and d <= 0 for d, t in s.texts) and not said and big < 2.5:
        return Verdict(conf=0.0, why=["circle with a letter or number in it: a grid or note bubble"])
    if s.role == "structure" and not s.traced and not score:
        return Verdict(conf=0.0, why=[f"outline on the structure layer '{s.layer}'"])
    if s.round and not s.traced and big < 1.2 and any(d <= 0 and read_tag(t)[0] for d, t in s.texts) and not s.pipes:
        for key in score:
            score[key] *= .4
            why[key].append("a small circle round a tag is mostly only its balloon")
    base = []                                             # something of the plant stands here, whatever it is
    if s.role == "equipment":
        base.append((.5, f"outline on the equipment layer '{s.layer}'"))
    if s.pipes and (score or s.traced or s.role == "equipment" or big <= 12):
        base.append((.35 if s.pipes == 1 else .45, f"{s.pipes} pipe{'s' if s.pipes > 1 else ''} end{'' if s.pipes > 1 else 's'} at it"))
    if s.traced:
        base.append((.9, "drawn by the engineer"))
    if s.round and big >= 3:
        base.append((.3, f"circle Ø{big:.1f}m"))
    if score:
        for key in score:
            k = BY[key]
            if not s.traced and (not k.size[0] * .7 <= big <= k.size[1] * 1.3 or k.shape == "round" and not s.round):
                score[key] *= .5
                why[key].append(f"unusual size or shape for a {k.en.lower()}")
        v.key = max(score, key=lambda q: score[q])
        if not s.traced and not s.pipes and len(why[v.key]) == 1 and why[v.key][0].startswith("layer"):
            score[v.key] *= .8
            why[v.key].append("no pipe comes to it")
        rest = sorted((score[q] for q in score if BY[q].eq != BY[v.key].eq), reverse=True)
        v.conf = score[v.key] * (1 - .35 * (rest[0] if rest else 0))
        v.why = why[v.key]
        for w, t in base:
            v.conf = 1 - (1 - v.conf) * (1 - .6 * w)
            v.why.append(t)
    elif base:
        v.conf = 1 - math.prod(1 - w for w, _t in base)
        v.why = [t for _w, t in base]
        if s.round:
            v.key = "tank" if big >= 3 else "vessel_v"
            v.why.append("round: taken as " + BY[v.key].en.lower())
        else:
            v.why.append("nothing tells what it is")
    else:
        v.conf, v.why = (.15 if s.round else .1), ["a plain outline: no name, tag, block, layer or pipe says that it is equipment"]
    v.label = v.tag or v.label
    if v.tag and s.role == "equipment" and score.get(v.key, 0) >= .25:
        v.conf = max(v.conf, SURE + .05)              # tagged and on the equipment layer: it is equipment, only its type may be open
    plainly = any(x.startswith(("text", "block", "type")) for x in why.get(v.key, ()))
    if not plainly and v.key in tagged and len({BY[k].eq for k in tagged}) > 1:
        v.maybe = list(dict.fromkeys([BY[k].eq for k in sorted(tagged, key=lambda k: -score[k])] + [PV]))
        why_ask = f"tag {v.tag}: its letter is used for more than one type"
    elif not plainly and v.key == "tank" and not (v.tag.startswith("TK") or s.layer and any(k.key == "tank" for k, _w, _m in read_words(s.layer))):
        v.maybe, why_ask = [BY[k].eq for k in ("tank", "sphere_tank", "column", "vessel_v")], "round, and nothing says whether it is a tank or a column"
    if v.maybe:                                           # the worst of them until the engineer says which: a vessel at the pressure of the stream
        v.key = ""
        v.why = [x for x in v.why if not x.startswith("round: taken as")] + [why_ask]
    if v.key == "flare" and not s.traced:
        v.conf = min(v.conf, SURE - .01)
        v.why.append("it burns or vents on purpose, so it is mostly left out of the mapping")
    for _d, t in sorted(s.texts):
        f = LB.service(t, v.key)
        if f:
            v.fluid, v.said = f, str(t)
            break
        if f == "" and not v.harmless:
            v.harmless = str(t)
    if v.fluid:
        v.harmless = ""
    v.conf = round(min(v.conf, .98), 2)
    return v


# ============================================================================ reading a drawing
def _ends(p):
    return p.endpoints() if hasattr(p, "endpoints") else ((p.x1, p.y1), (p.x2, p.y2))


def _angle(p):
    a, b = _ends(p)
    return math.atan2(b[1] - a[1], b[0] - a[0])


def _seg(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy or 1e-12)))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def box_dist(x, y, b):
    return math.hypot(max(b[0] - x, x - b[2], 0), max(b[1] - y, y - b[3], 0))


def pipes_at(box, runs, tol=.35) -> int:
    """Pipes with an end at the edge of a box (or in it) that do not go through it."""
    n = 0
    for r in around(runs, box, max(tol, .6 * getattr(runs, "max_od", 0)) + .01):
        d = [box_dist(*e, box) for e in _ends(r)]
        t = max(tol, .6 * r.od)
        n += (d[0] <= t) != (d[1] <= t)
    return n


def on_pipe(x, y, r, runs) -> bool:
    """A circle whose middle is on the axis of a pipe that goes on on both sides: the body of a valve, a branch, a flange."""
    side = set()
    for p in around(runs, (x, y, x, y), 3 * getattr(runs, "max_od", 0) + r + .1):
        a, b = _ends(p)
        L = math.dist(a, b)
        if L < 1e-6 or r > 1.7 * p.od + .05:
            continue
        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        k, t = (x - a[0]) * -uy + (y - a[1]) * ux, (x - a[0]) * ux + (y - a[1]) * uy
        if abs(k) > max(.12 * p.od, .05) or t < -3 * p.od - r or t > L + 3 * p.od + r:
            continue
        an = math.degrees(math.atan2(uy, ux)) % 180
        if t < L - .05:
            side.add((round(an / 4) % 45, 1))
        if t > .05:
            side.add((round(an / 4) % 45, -1))
    return any((a, -s) in side for a, s in side)


def give_texts(shapes, texts, reach=1.5):
    """Every text goes to the smallest shape that holds it, else to the nearest one."""
    near = Near([s.box for s in shapes])
    for t in texts:
        got = near.at(t[1], t[2], reach)
        if not got or not (read_words(t[0]) or read_tag(t[0])[0] or LB.service(t[0]) is not None or next(LB.tags(t[0]), None) or len(str(t[0]).strip()) <= 3):
            continue
        best = None
        for s in (shapes[i] for i in got):
            d = box_dist(t[1], t[2], s.box)
            if d <= reach:
                q = (round(d, 2), (s.box[2] - s.box[0]) * (s.box[3] - s.box[1]))
                if best is None or q < best[0]:
                    best = (q, s, d)
        if best:
            best[1].texts.append((best[2], str(t[0])))


def _near(a, b, gap):
    return a[0] <= b[2] + gap and b[0] <= a[2] + gap and a[1] <= b[3] + gap and b[1] <= a[3] + gap


def _join(boxes, gap):
    """Groups of boxes that touch each other: [[index, ...]]."""
    import numpy as np
    B = np.asarray(boxes, float)
    if not len(B):
        return []
    left, out = np.ones(len(B), bool), []
    for i in range(len(B)):
        if not left[i]:
            continue
        left[i] = False
        g, todo = [i], [i]
        while todo:
            b = B[todo.pop()]
            m = np.nonzero(left & (B[:, 0] <= b[2] + gap) & (B[:, 2] >= b[0] - gap) & (B[:, 1] <= b[3] + gap) & (B[:, 3] >= b[1] - gap))[0]
            left[m] = False
            g += m.tolist()
            todo += m.tolist()
        out.append(g)
    return out


def _hull(boxes):
    return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))


def drawn_groups(lines, layers, blocks, handles, taken, runs, texts=()) -> list:
    """Equipment that has no closed outline: the lines of a block, of a layer that names it, or round a text that names it.
    ``lines``: polylines in local metres."""
    box = [(float(q[:, 0].min()), float(q[:, 1].min()), float(q[:, 0].max()), float(q[:, 1].max())) for q in lines]
    out, by = [], {}
    area = lambda b: max((b[2] - b[0]) * (b[3] - b[1]), 1e-9)  # noqa: E731
    held = lambda b: any(_over(b, t) > .5 and 3 * area(b) > area(t) > .6 * area(b) for t in taken + [s.box for s in out])  # noqa: E731
    for i, (b, h) in enumerate(zip(blocks, handles)):
        if b:
            by.setdefault((b, h), []).append(i)
    for (b, _h), idx in by.items():
        got = read_words(b)
        if got and _fits(_hull([box[i] for i in idx]), got[0][0]):
            q = _hull([box[i] for i in idx])
            if not held(q):
                out.append(Shape(q, block=b, layer=str(layers[idx[0]])))
    lay = {}
    for i, l in enumerate(layers):
        lay.setdefault(str(l), []).append(i)
    for l, idx in lay.items():
        got = read_words(l)
        if not got or len(idx) > 40000:
            continue
        for g in _join([box[i] for i in idx], .08):
            q = _hull([box[idx[i]] for i in g])
            w, h = q[2] - q[0], q[3] - q[1]
            if len(g) >= 4 and _fits(q, got[0][0]) and min(w, h) > .3 * max(w, h) and not held(q):   # a rail or a dimension on that layer is long and thin
                out.append(Shape(q, layer=l))
    edge, near_box, held_by = Runs(runs), Near(box), Near(taken + [s.box for s in out])
    n0 = len(out)
    by_edge = lambda i: any(_along(lines[i], r) for r in edge.around((*box[i][:2], *box[i][:2]), .6 * edge.max_od + .02))  # noqa: E731
    for t in texts:
        got = read_words(t[0]) or [(k, w, "") for k, w in read_tag(t[0])[1] if w >= .5]
        if not got or any(box_dist(t[1], t[2], b) <= .5 for b in [held_by.b[i] for i in held_by.at(t[1], t[2], .5)] + [s.box for s in out[n0:]]):
            continue
        k = got[0][0]
        near = sorted((box_dist(t[1], t[2], b), i) for i, b in ((i, box[i]) for i in near_box.at(t[1], t[2], 1.5)) if box_dist(t[1], t[2], b) <= 1.5 and max(b[2] - b[0], b[3] - b[1]) <= k.size[1])
        for _d, i in near[:6]:
            if by_edge(i):
                continue
            g, grown = box[i], True
            while grown and max(g[2] - g[0], g[3] - g[1]) <= k.size[1]:
                grown = False
                for j in near_box.box(g, .03):
                    b = box[j]
                    if _near(g, b, .03) and not (b[0] >= g[0] and b[1] >= g[1] and b[2] <= g[2] and b[3] <= g[3]) and max(b[2] - b[0], b[3] - b[1]) <= k.size[1] \
                            and not by_edge(j):
                        g, grown = _hull([g, b]), True
            if _fits(g, k) and min(g[2] - g[0], g[3] - g[1]) > .15 and not held(g):
                out.append(Shape(g))
                break
    return out


def _along(q, r):
    """A line that is an edge of a pipe."""
    a, b = _ends(r)
    return all(_seg((float(p[0]), float(p[1])), a, b) <= .6 * r.od + .01 for p in (q[0], q[-1]))


def _fits(b, k):
    m = max(b[2] - b[0], b[3] - b[1])
    return k.size[0] * .7 <= m <= k.size[1] * 1.3


def _over(a, b):
    """Share of the smaller box that lies in the other."""
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    return w * h / max(min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1])), 1e-9)


# ============================================================================ pig traps
def barrels(runs, g=None) -> list:
    """Runs that look like the barrel of a pig trap: wider than the pipe they continue, nothing goes on at the other end, a
    door wider than the barrel is drawn there and a kicker line comes in. The shape alone never makes it certain."""
    out, runs = [], Runs(runs)
    wide = runs.max_od
    for r in runs:
        a, b = _ends(r)
        L = math.dist(a, b)
        if r.od < .16 or not max(1.2, 3 * r.od) <= L <= 20:
            continue
        an = math.atan2(b[1] - a[1], b[0] - a[0])
        for e, f in ((a, b), (b, a)):
            small = [o for o in around(runs, (*e, *e), 2.5 * r.od + .4) if o is not r and .4 * r.od < o.od < .9 * r.od and abs(math.sin(_angle(o) - an)) < .03
                     and min(math.dist(e, q) for q in _ends(o)) < 2.5 * r.od + .3 and _seg(e, *_ends(o)) < 2.5 * r.od + .3]
            if not small or any(o is not r and _seg(f, *_ends(o)) < max(o.od, r.od) + .3 for o in around(runs, (*f, *f), wide + .4)):
                continue
            w, why = .2, [f"{r.nps} barrel behind a reducer from {small[0].nps}, dead end"]
            if g is not None:
                t = ((f[0] - e[0]) / L, (f[1] - e[1]) / L)
                ax = FT.Axis(g, e, t, 0, L + 1.0)
                if any(L - .4 * r.od <= s <= L + r.od and 1.08 * r.od < q < 2.2 * r.od for s, q, _f in ax.faces):
                    w, why = 1 - (1 - w) * .7, why + ["door drawn at its end"]
            side = [o for o in around(runs, _hull([(*a, *a), (*b, *b)]), .5 * r.od + .4) if o is not r and o.od < .6 * r.od and any(.02 < _seg(q, a, b) < .5 * r.od + .3 for q in _ends(o)) and abs(math.sin(_angle(o) - an)) > .5]
            if side:
                w, why = 1 - (1 - w) * .8, why + ["kicker / balance line on it"]
            if len(why) == 3:                             # a wide dead end alone is just a header or a cut pipe
                out.append((r, round(w, 2), why))
            break
    return out


# ============================================================================ leak points
def leak_points(runs, circles, texts=(), g=None, found=()) -> list:
    """Places on the piping where a release can start: [{"kind", "x", "y", "why", "conf"}], the most certain first. Welded
    joints and welded valves are none; where a pipe just stops (edge of the drawing, going underground) there is none either
    unless a blind flange or a closure is drawn or written there. ``found``: [(Verdict, box)] of the equipment."""
    out = []
    add = lambda kind, x, y, conf, why: out.append({"kind": kind, "x": round(x, 3), "y": round(y, 3), "why": why, "conf": round(conf, 2)})  # noqa: E731
    # flanged joints and valves drawn on the pipes
    if g is not None and getattr(g, "_seg_grid", None) is not None:
        for r in PG.steps(list(runs), 60, 97, "joints and valves on the pipes"):
            a, b = _ends(r)
            if math.dist(a, b) < .02:
                continue
            for q in FT.on_axis(g, a, b, r.od, reach=min(1.5, 4 * r.od)):
                if q["params"].get("ends") == "welded":
                    continue
                if q["type"] == "flange":
                    add("flange", q["x"], q["y"], .85, q["why"])
                else:
                    add("valve", q["x"], q["y"], .8, f"flanged {q['type'][2:].replace('_', ' ')} valve: two flange joints and the stem packing; {q['why']}")
    # small-bore connections seen from above: a circle on the pipe
    C = [(x, y, r, lay) for x, y, r, lay in circles if .008 <= r <= .3]
    grid = {}
    for i, c in enumerate(C):
        grid.setdefault((math.floor(c[0]), math.floor(c[1])), []).append(i)
    near = lambda x, y: [C[i] for gx in (-1, 0, 1) for gy in (-1, 0, 1) for i in grid.get((math.floor(x) + gx, math.floor(y) + gy), ())]  # noqa: E731
    words = [(t[1], t[2], str(t[0]).strip()) for t in texts]
    thick = Runs(p for p in runs if p.od > .08 and math.dist(*_ends(p)) > .05)
    said = Near([(q[0], q[1], q[0], q[1]) for q in words])
    for x, y, r, lay in C:
        if r > .11:
            continue                                      # the ball of a valve, a branch pipe
        host = None
        for p in thick.around((x, y, x, y), .5 * thick.max_od + .03):
            (a, b), reach = _ends(p), .5 * p.od + .02
            L = math.dist(a, b)
            if r >= .3 * p.od or host is not None and p.od <= host[0].od:
                continue
            k = _seg((x, y), a, b)
            if k <= reach:
                t = ((x - a[0]) * (b[0] - a[0]) + (y - a[1]) * (b[1] - a[1])) / L
                if .0 < t < L:
                    host = (p, k)
        say = next((t for tx, ty, t in (words[i] for i in said.at(x, y, .8)) if math.hypot(tx - x, ty - y) < .8 and re.search(r"^(D|V)( ?\d.*)?$|\b(DRAIN|VENT|PT|PG|TT|TW|PIT|TIT|SAMPLE)\b|تصريف|تهوية", t.upper())), "")
        N = near(x, y)
        same = [c for c in N if abs(c[2] - r) < .02 * r and .5 * r < math.hypot(c[0] - x, c[1] - y) < 20 * r]
        if len(same) >= 3 and r < .03:
            continue                                      # the bolts of a flange
        ring = any(math.hypot(c[0] - x, c[1] - y) < .1 * r and 1.2 * r < c[2] < 4 * r for c in N)
        if any(math.hypot(c[0] - x, c[1] - y) < .1 * r and r * 1.05 < c[2] for c in N) and not ring or not (host or say):
            continue
        w, why = 0.0, []
        if host and host[1] <= .15 * host[0].od:
            w, why = .45, [f"branch on top of the {host[0].nps} pipe, about {2 * r * 1000:.0f} mm"]
        elif host:
            w, why = .25, [f"small circle on the {host[0].nps} pipe"]
        if ring:
            w, why = 1 - (1 - w) * .75, why + ["with a flange round it"]
        if say:
            w, why = 1 - (1 - w) * .4, why + [f"text '{say[:20]}'"]
        if w < .4:
            continue
        u = say.upper()
        kind = "drain" if re.search(r"^D\b|DRAIN|تصريف", u) else "vent" if re.search(r"^V\b|VENT|تهوية", u) else "instrument" if say else "small_bore"
        add(kind, x, y, w, ", ".join(why))
    # blinds and closures that are written at the end of a pipe
    shut = [w for w in words if re.search(r"BLIND|CLOSURE|\bDOOR\b|\bBF\b|سدة", w[2].upper())]
    for p in runs if shut else ():
        for e in _ends(p):
            t = next((t for tx, ty, t in shut if math.hypot(tx - e[0], ty - e[1]) < 1.2 + p.od), "")
            if t:
                add("closure", *e, .7, f"text '{t[:30]}' at the end of the {p.nps} pipe")
    for v, box in found:
        if v.kind and v.conf >= SURE and not v.harmless:
            out += of_equipment(v.kind.key, box, v.tag, v.conf)
    out.sort(key=lambda c: -c["conf"])
    uniq, cells = [], {}                 # what is within .3 m lies in the cells round it
    for c in out:
        cx, cy = math.floor(c["x"] / .3), math.floor(c["y"] / .3)
        if all(math.hypot(c["x"] - u["x"], c["y"] - u["y"]) > (.3 if c["kind"] != "flange" or u["kind"] not in ("flange", "valve") else .1)
               for i in (-1, 0, 1) for j in (-1, 0, 1) for u in cells.get((cx + i, cy + j), ())):
            uniq.append(c)
            cells.setdefault((cx, cy), []).append(c)
    return uniq


def of_equipment(key, box, tag="", conf=.6) -> list:
    """The usual leak points of a kind of equipment, placed on its outline."""
    k = kind_of(key)
    if k is None:
        return []
    x0, y0, x1, y1 = box
    xm, ym, lx = (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0 >= y1 - y0
    at = {"mid": [(xm, ym)], "end1": [(x1, ym) if lx else (xm, y1)], "end": [(x0, ym), (x1, ym)] if lx else [(xm, y0), (xm, y1)]}
    return [{"kind": kind, "x": round(x, 3), "y": round(y, 3), "why": f"{tag or k.en}: {what}", "conf": round(.8 * conf, 2), "equipment": tag}
            for kind, what, where in k.leaks for x, y in at[where]]


# ============================================================================ the whole drawing
_SHEET = re.compile(r"\b(DWG|DRG|DRAWING|REV(ISION)?|SCALE|TITLE|SHEET|DATE|DRAWN|CHECKED|APPROVED|APP'?D|CHK'?D|CLIENT|PROJECT|CONTRACTOR|LEGEND|NOTES?|DESCRIPTION|ITEM|QTY|رقم اللوحة|مقياس)\b", re.I)


def of_the_sheet(shapes, texts) -> dict:
    """{index: why} of the outlines that belong to the paper: a title block, the rows of a list. ``texts`` must hold every text."""
    at, out = Near([(t[1], t[2], t[1], t[2]) for t in texts]), {}
    rows = {}
    for i, q in enumerate(shapes):
        b = q.box
        held = [str(texts[k][0]) for k in at.box(b) if b[0] <= texts[k][1] <= b[2] and b[1] <= texts[k][2] <= b[3]]
        said = {m.group(1).upper()[:3] for t in held for m in [_SHEET.search(t)] if m}
        if not q.round and len(said) >= 2:
            out[i] = "a title block or a list: it says " + ", ".join(t[:20] for t in held if _SHEET.search(t))[:60]
        elif held and not q.round and b[2] - b[0] >= 6 * (b[3] - b[1]):
            rows.setdefault((round(b[0], 1), round(b[2], 1)), []).append((b[1], b[3], i))
    for l in rows.values():
        l.sort()
        run = [l[0]] if l else []
        for r in l[1:] + [(math.inf, 0, -1)]:
            if abs(r[0] - run[-1][1]) <= .05 * (run[-1][1] - run[-1][0]) + .01:
                run.append(r)
                continue
            if len(run) >= 3:
                out.update({i: "a row of a list: outlines of one width under each other, each with a text" for _a, _b, i in run})
            run = [r]
    return out


def survey(s, items, runs, texts, g=None, all_runs=None) -> list:
    """Judge what was recognised in the drawing and find equipment that has no closed outline. ``s``: cad_convert.Session,
    ``items``: its recognised items (type, confidence, reason and "include" are written into them), ``texts``: [(text, x, y)]
    in local metres. Returns [(Verdict, box, item)]; new items are appended to ``items``."""
    from . import cad as C
    from . import cad_convert as K
    st, idx = s.cad_settings(), C.get_index(s.source)
    role = lambda l: s.roles.get(l, "auto")  # noqa: E731
    shapes = []
    for it in items:
        if it.cls not in ("vessel", "equipment") and not (it.kind == "prism" and role(it.layer) == "auto" and it.cls == "structure") or it.kind in ("pipe", "run", "valve") or it.note.startswith(K.BORDER):
            continue
        P = it.footprint()
        b = _hull([(q[0], q[1], q[0], q[1]) for q in P])
        q = Shape(b, it.kind in ("vcyl", "sphere"), it.layer, "", role(it.layer), False, it.asset if it.kind == "asset" else "")
        q.item = it
        shapes.append(q)
    skip = [l for l, r in s.roles.items() if r in ("hide", "building")]
    m = idx.mask(skip, st.window)
    pick = lambda v: [q for q, k in zip(v, m) if k]  # noqa: E731
    lines = idx.polylines(skip, st.window, st.transform())
    more = drawn_groups(lines, pick(idx.layers), pick(idx.blocks), pick(idx.handles), [q.box for q in shapes if (q.box[2] - q.box[0]) * (q.box[3] - q.box[1]) > .05], all_runs or runs, texts)
    tags = [(read_tag(t[0])[0], t[1], t[2]) for t in texts]
    tags = [t for t in tags if t[0]]
    at, near, runs = Near([(t[1], t[2], t[1], t[2]) for t in tags]), Near([q.box for q in shapes]), Runs(runs)
    own = lambda b: {tags[i][0] for i in at.box(b, .31) if box_dist(tags[i][1], tags[i][2], b) <= .3}  # noqa: E731
    first = len(shapes)
    for q in more:
        # lines that join items with tags of their own (a pipe between two pumps) are no equipment round them
        named = [own(o.box) for o in [shapes[i] for i in near.box(q.box)] + shapes[first:] if o.item is not None and o.item.include and _over(o.box, q.box) > .8]
        if len(set().union(*named)) > 1 and sum(1 for n in named if n) > 1:
            continue
        q.role, q.item = role(q.layer) if q.layer else "auto", None
        shapes.append(q)
    give_texts(shapes, texts)
    judged, sheet = [], of_the_sheet(shapes, texts)
    for k, q in PG.steps(list(enumerate(shapes)), 48, 60, "equipment"):
        if k in sheet:
            judged.append((q, Verdict(conf=0.0, why=[sheet[k]])))
            continue
        q.pipes = pipes_at(q.box, runs)
        x, y = (q.box[0] + q.box[2]) / 2, (q.box[1] + q.box[3]) / 2
        q.on_pipe = q.round and on_pipe(x, y, (q.box[2] - q.box[0]) / 2, runs)
        judged.append((q, judge(q)))
    size = lambda b: (b[2] - b[0]) * (b[3] - b[1])  # noqa: E731
    lost, near = set(), Near([q.box for q, _v in judged])
    for q, v in sorted(judged, key=lambda j: j[0].item is not None):
        if id(q) in lost:
            continue
        inside = [(o, w) for o, w in (judged[i] for i in near.box(q.box)) if o is not q and o.item is not None and _over(o.box, q.box) > .8 and size(o.box) < .9 * size(q.box)]
        if q.item is None:
            # lines round several items with names of their own, or round nothing we know, take nothing away from them
            if v.conf < ASK or len({w.tag for _o, w in inside if w.tag and w.conf >= ASK} - {v.tag}) > (0 if v.tag else 1):
                lost.add(id(q))
                continue
        elif v.conf < SURE or not v.tag or v.key in ("", "skid", "cylinders", "metering", "manifold") and not v.maybe:
            continue
        else:
            inside = [(o, w) for o, w in inside if not w.tag]
        # outlines that are only details of it (the base plate of an arm, the motor of a pump)
        for o, _w in inside:
            if not o.item.note.startswith("part of"):
                o.item.include, o.item.note = False, "part of the equipment round it; " + o.item.note
    out = []
    df = s.d()
    names = {}
    for i in items:
        names[i.name] = names.get(i.name, 0) + 1
    for q, v in judged:
        it = q.item
        if id(q) in lost or it is not None and it.note.startswith("part of"):
            continue
        if it is not None and it.note.startswith("check: several tags"):      # one package or an area: the engineer says which
            v.conf = min(v.conf, SURE - .01)
            v.why.append(it.note.split(" - ")[0][len("check: "):])
        if it is None:
            if v.conf < ASK:
                continue
            n = sum(1 for i in items if i.id.startswith("EQ")) + 1
            while any(i.id == f"EQ{n:03d}" for i in items):
                n += 1
            b = q.box
            it = K.Item(id=f"EQ{n:03d}", kind="prism", cls="equipment", name=f"EQ{n:03d}", layer=q.layer, z0=0.0, z1=round(df.equipment_h, 3),
                        pts=[[round(a, 4), round(c, 4)] for a, c in ((b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3]))],
                        note=f"box round the lines of {'the block ' + q.block if q.block else 'the layer ' + q.layer if q.layer else 'it'}; default height")
            items.append(it)
        elif not it.include and v.conf < SURE:
            continue
        if it.cls == "structure":                          # an outline of a layer without a role: equipment only when something says so
            if v.key == "" or v.conf < ASK:
                continue
            it.cls = "equipment"
        it.rec_type, it.conf, it.reason = v.lib if v.key else it.rec_type or "box", v.conf, "; ".join(v.why)
        it.include = v.conf >= SURE
        if not it.include:
            it.note = f"{'check: is it equipment?' if v.conf >= ASK else 'not taken as equipment'} ({it.reason}) - {it.note}"
        if v.tag and v.conf >= ASK and names.get(v.tag, 0) <= (it.name == v.tag):
            names[it.name] = names.get(it.name, 1) - 1
            it.name = v.tag
            names[v.tag] = names.get(v.tag, 0) + 1
        out.append((v, q.box, it))
    for r, w, why in barrels(runs, g):
        (ax, ay), (bx, by) = _ends(r)
        b = (min(ax, bx) - r.od / 2, min(ay, by) - r.od / 2, max(ax, bx) + r.od / 2, max(ay, by) + r.od / 2)
        if any(_over(b, o[1]) > .5 and o[0].key == "pig_launcher" for o in out):
            continue
        out.append((Verdict("pig_launcher", w, "", why), b, None))
    return out
