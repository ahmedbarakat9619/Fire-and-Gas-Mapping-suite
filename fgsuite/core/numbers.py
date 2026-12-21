"""Locale-safe numbers, lengths and levels (one place for the whole suite; the page has the same rules in JS).

* Decimal comma or point, thousands separators, Arabic-Indic digits, the Unicode minus sign.
* Unit suffixes: mm, cm, dm, m, in / ", ft / ', yd (Arabic: مم سم م).
* Levels read from drawing texts: a number written with a unit uses that unit; a number with 2+ decimals is a level
  in metres ("EL 100.500"); a whole number above ``RAW_UNITS_ABOVE`` is in drawing units ("H=2500" on a mm drawing).
"""
from __future__ import annotations

import re

LENGTH_UNITS = {"mm": 0.001, "cm": 0.01, "dm": 0.1, "m": 1.0, "in": 0.0254, '"': 0.0254, "ft": 0.3048, "'": 0.3048,
                "yd": 0.9144, "مم": 0.001, "سم": 0.01, "م": 1.0}
RAW_UNITS_ABOVE = 50.0   # a level text above this without unit / decimals is read in drawing units
_TR = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫−–", "01234567890123456789.--")
# a number: groups of 3 digits split by spaces / commas / points, or plain digits with one decimal separator
NUM = r"[+\-]?\s?(?:\d{1,3}(?:[ \u00a0]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)*|[.,]\d+)"
UNIT = r"(?:\s*(mm|cm|dm|ft|in|yd|m|مم|سم|م|\"|')(?![A-Za-z\u0600-\u06ff]))?"


def normalise(text) -> str:
    """Western digits, '.' for the Arabic decimal mark, no Arabic thousands mark, single spaces."""
    return " ".join(str(text).translate(_TR).replace("٬", "").split())


def to_float(token: str) -> float:
    """'1,5' 1.5 · '1,234.5' 1234.5 · '1.234,5' 1234.5 · '1,234,567' 1234567 · '3 500' 3500 (ValueError if not)."""
    t = normalise(token).replace(" ", "")
    c, d = t.count(","), t.count(".")
    if c and d:  # the last one is the decimal mark
        t = t.replace(",", "") if t.rfind(".") > t.rfind(",") else t.replace(".", "").replace(",", ".")
    elif c > 1:
        t = t.replace(",", "")
    elif d > 1:
        t = t.replace(".", "")
    else:
        t = t.replace(",", ".")
    return float(t)


def parse_length(text, default: str = "m") -> float:
    """'2500mm', '2,5 m', '8ft', "8'6\\"", '2.5' -> metres. ValueError when it is not a length."""
    t = normalise(text).lower()
    m = re.fullmatch(r"([+\-]?\d+(?:[.,]\d+)?)\s*(?:'|ft)\s*[- ]?\s*(\d+(?:[.,]\d+)?)\s*(?:\"|in)?", t)
    if m:  # feet and inches
        f = to_float(m.group(1))
        return (abs(f) * 0.3048 + to_float(m.group(2)) * 0.0254) * (-1 if m.group(1).startswith("-") else 1)
    m = re.fullmatch(rf"({NUM}){UNIT}", t)
    if not m:
        raise ValueError(f"'{text}' is not a length")
    return to_float(m.group(1)) * LENGTH_UNITS[m.group(2) or default]


def level_metres(number: str, unit: str | None, unit_scale: float) -> float:
    """Metres of a level / height written on a drawing (see the module text for the rules)."""
    v = to_float(number)
    if unit:
        return v * LENGTH_UNITS[unit.lower()]
    t = normalise(number)
    dec = re.search(r"[.,](\d+)$", t.replace(" ", ""))
    if dec and len(dec.group(1)) >= 2:
        return v
    return v * unit_scale if abs(v) > RAW_UNITS_ABOVE else v
