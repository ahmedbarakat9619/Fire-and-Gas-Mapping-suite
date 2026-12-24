"""What the texts of a drawing say: their plain wording, the tag of an item and what flows in it. One place for all readers (automatic
study, copy of the traced model, recognition), so that they cannot disagree."""
from __future__ import annotations

import re

# ---------------------------------------------------------------------------- the wording
_CODES = {"%%D": "\u00b0", "%%P": "\u00b1", "%%C": "\u00d8", "%%%": "%"}


def plain(text) -> str:
    """A TEXT without the codes of AutoCAD: %%U underline, %%O overline, %%K strike, %%D degree, %%P plus-minus, %%C diameter, %%nnn."""
    s = str(text or "")
    if "%%" not in s:
        return s
    s = re.sub(r"%%[uUoOkK]", "", s)
    s = re.sub(r"%%[dDpPcC%]", lambda m: _CODES[m.group(0).upper()], s)
    return re.sub(r"%%(\d{3})", lambda m: chr(int(m.group(1))), s)


def of(v) -> str:
    """The wording of a TEXT, MTEXT or ATTRIB of ezdxf."""
    return v.plain_text() if v.dxftype() == "MTEXT" else plain(v.dxf.text)


# ---------------------------------------------------------------------------- the tag
# [area-]LETTERS[-]number[-number][A/B]: P-101A/B, V101, 31-V-101, V-31-101, V-31.101, 100V101
TAG = re.compile(r"(?<![A-Z0-9])(?:(?P<pre>\d{1,4})(?:-|(?<=\d{3})))?(?P<let>[A-Z]{1,4})[- ]?(?P<num>\d{1,5})(?P<sub>[-.]\d{2,5})?(?P<suf>[A-Z](?:/[A-Z])*)?(?![A-Z0-9\"])")
NO_TAG = {"DN", "EL", "NPS", "PN", "TOS", "TOP", "BOP", "REV", "NO", "N", "Q", "SCH", "CLASS", "API", "SHT", "DWG", "TOC", "CL", "SHEET"}


def tags(text: str):
    """[(letters, whole tag)] that a text holds."""
    u = " ".join(str(text or "").upper().split())
    for m in TAG.finditer(u):
        p = m.group("let")
        if p in NO_TAG or (len(m.group("num")) < 2 or p in "RHZ") and "-" not in m.group(0):      # R150, H=3: sizes
            continue
        yield p, m.group(0).strip().replace(" ", "-")


# ---------------------------------------------------------------------------- what is in it
# utilities: nothing that burns or poisons
UTILITY = re.compile(r"\b(FIRE|COOLING|CHILLED|POTABLE|DRINKING|DEMIN\w*|SERVICE|PLANT|UTILITY|SEA|RAW|WELL|IRRIGATION|DOMESTIC|TREATED|HOT|FRESH|BOILER ?FEED)[ -]?WATER\b|\b[CF]W ?(PUMPS?|TANK)\b|"
                     r"\bINST(RUMENT|\.)? ?AIR|\b(PLANT|UTILITY|SERVICE|COMPRESSED|STARTING|COMBUSTION) ?AIR\b|\bAIR ?(RECEIVER|COMPRESSOR|DR[YI]ER|BLOWER|FILTER|VESSEL|TANK|INTAKE)|\bNITROGEN\b(?! ?REJECT)|\bN2 |FIRE ?PUMP|\bSTEAM ?(CONDENSATE|TRAP|HEADER)|\bCOOLING ?(WATER ?)?TOWER|"
                     r"\bJOCKEY\b|\bSEPTIC\b|\bSEWAGE\b|\bSTEAM ?DRUM\b|مطافي|(مياه|ماء) ?(ال)?(حريق|تبريد|شرب|خدمات|ري)|نيتروجين|هواء ?(ال)?(أجهزة|اجهزة|تشغيل|مضغوط)|ضاغط هواء|(مستقبل|خزان) هواء", re.I)
_WATER = re.compile(r"\bWATER\b(?! ?BATH)|مياه|ماء", re.I)
# water that comes out of the process, or a word of the process beside it
_DIRTY = re.compile(r"PRODUCED|SOUR|OILY|WASTE|FORMATION|SEAL|\bOIL\b|\bGAS\b|CRUDE|CONDENSATE|HYDROCARBON|\bHC\b|PHASE|SEPARAT|فصل|فاصل|زيت|غاز", re.I)
# items that always hold the process, whatever cools or treats it
PROCESS = {"finfan", "separator", "column", "fired_heater", "hex_st", "filter", "reactor", "pig_launcher", "wellhead", "metering", "manifold", "loading_arm", "compressor",
           "turbine"}
_FLUIDS = [(re.compile(rx, re.I), f) for rx, f in (
    (r"HYDROGEN ?SUL(PH|F)IDE|\bH2S\b|كبريتيد", None), (r"ACID ?GAS|غاز حمضي", "Acid gas"), (r"SUL(PH|F)UR\b|كبريت", "Molten sulphur"), (r"CRUDE|خام", "Crude oil"),
    (r"CONDENSATE|متكثف", "Condensate"), (r"DIESEL|GAS ?OIL\b(?! ?[/-])|سولار|ديزل", "Diesel"), (r"\bLNG\b|غاز مسال", "LNG"), (r"\bLPG\b|بوتاجاز", "LPG"), (r"\bNGL\b", "NGL"),
    (r"PROPANE|بروبان", "Propane"), (r"BUTANE|بوتان", "Butane"), (r"NAPHTHA|نافتا", "Naphtha"), (r"NATURAL ?GASOLINE|GASOLINE|بنزين", "Gasoline vapour"),
    (r"KEROSENE|JET ?A|كيروسين", "Jet fuel / kerosene"), (r"FUEL ?OIL|مازوت", "Fuel oil"), (r"\bLUBE\b|HOT ?OIL|THERMAL ?OIL|زيت (تزييت|حراري)", "Lube / thermal oil"),
    (r"RICH ?(AMINE|MDEA|DEA|MEA)", "Rich amine"), (r"\bAMINE|\bM?DEA\b|\bMEA\b|أمين", "Lean amine"), (r"\bMEG\b|MONO ?-?ETHYLENE", "Glycol (MEG)"), (r"GLYCOL|\bTEG\b|جليكول", "Glycol (TEG)"),
    (r"METHANOL|ميثانول", "Methanol"), (r"HYDROGEN|\bH2\b|هيدروجين", "Hydrogen"), (r"AMMONIA|\bNH3\b|أمونيا|امونيا|نشادر", "NH3"), (r"CHLORINE|\bCL2\b|كلور", "Cl2"),
    (r"NATURAL ?GAS|FUEL ?GAS|SALES ?GAS|غاز طبيعي|غاز وقود", "Natural gas"))]
# never the process, whatever the item is called: "AIR COMPRESSOR", "COOLING TOWER"
_NEVER = re.compile(r"AIR ?(COMPRESSOR|FILTER|BLOWER|DR[YI]ER)|INST\w*\.? ?AIR|ضاغط هواء|COOLING ?(WATER ?)?TOWER|STEAM ?(CONDENSATE|TRAP|HEADER)", re.I)
_DRIVE = re.compile(r"FIRE[ -]?(WATER)? ?PUMP|\bJOCKEY\b|\bFW\b|مطافي|حريق", re.I)          # a diesel fire pump is a fire pump
# the word gas beside a liquid: both are in the item, and the gas is the worse of the two
_GAS = re.compile(r"\bGAS(ES)?\b(?! ?(OIL|ENGINE|TURBINE|FIRED|DRIVEN|LINE))|\bغاز\b(?! ?(مسال|حمضي))", re.I)
_LIQUID = {"Condensate", "Crude oil"}
_HOLDS_LIQUID = {"pump", "tank", "sump"}
_TREATS = {"Lean amine", "Rich amine", "Glycol (MEG)", "Glycol (TEG)"}
# where a treating liquid meets the gas, the gas is what can get out; what holds or heats the liquid alone keeps it
_CONTACT = re.compile(r"CONTACTOR|ABSORBER|DEHYDRAT|SCRUBBER|\bK\.?O\.?\b|KNOCK|SWEETEN|TREATER|\bUNIT\b|REGENERAT|OVERHEAD|REFLUX(?! ?PUMP)|\bSTILL\b|STRIPPER|\bFLASH\b", re.I)


def service(text: str, key: str = "") -> str | None:
    """The fluid a text names for an item of the kind ``key`` (equip.KB); "" = a utility without anything flammable or toxic; None = it
    does not say, so the fluid of the process is in it."""
    t = plain(text)
    if UTILITY.search(t):
        # "N2 BLANKETED METHANOL TANK", "CHLORINE DRUM - POTABLE WATER": what burns or poisons counts, not the utility beside it
        t2 = UTILITY.sub(" ", t)
        if _DRIVE.search(t) or not any(rx.search(t2) for rx, _f in _FLUIDS):
            # "GAS COOLER (COOLING WATER)": the process is on the other side. An air compressor is one all the same
            return "" if _NEVER.search(t) or key not in PROCESS else None
        t = t2
    if _WATER.search(t):
        if not _DIRTY.search(t) and key not in PROCESS:
            return ""
        t = _WATER.sub(" ", t)
    for rx, f in _FLUIDS:
        if rx.search(t):
            if (f in _TREATS or f in _LIQUID) and key not in _HOLDS_LIQUID and _GAS.search(t):
                return None
            if f in _TREATS and _CONTACT.search(t) or f == "Molten sulphur" and key not in ("sump", "tank", "pump"):
                return None
            return f
    return None
