"""Locale-safe numbers, lengths and levels (one place for the whole suite; the page has the same rules in JS).

* Decimal comma or point, thousands separators, Arabic-Indic digits, the Unicode minus sign.
* Unit suffixes: mm, cm, dm, m, in / ", ft / ', yd (Arabic: مم سم م).
* Simple arithmetic in every length box: ``3.2+0.45``, ``2.5m+300mm``, ``(1.2+0.3)*2``, ``12ft/3``, ``1-1/2"``.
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
    if m:
        return to_float(m.group(1)) * LENGTH_UNITS[m.group(2) or default]
    m = re.fullmatch(r"([+\-]?)(?:(\d+)[- ])?(\d+)/(\d+)\s*(?:\"|in)", t)
    if m and int(m.group(4)):  # 1/2" and 1-1/2"
        v = (int(m.group(2) or 0) + int(m.group(3)) / int(m.group(4))) * 0.0254
        return -v if m.group(1) == "-" else v
    v, dim = _evaluate(t, text, default)
    return v if dim else v * LENGTH_UNITS[default]


def parse_number(text) -> float:
    """A plain number or simple arithmetic without units (angles, counts, factors)."""
    v, dim = _evaluate(normalise(text).lower(), text, "m")
    if dim:
        raise ValueError(f"'{text}' is not a plain number")
    return v


_TOKEN = re.compile(rf"\s*(?:(\d{{1,3}}(?:[ \u00a0]\d{{3}})+(?:[.,]\d+)?|\d+(?:[.,]\d+)*|[.,]\d+){UNIT}|([-+*/×÷()]))")


def _evaluate(t: str, shown, default: str):
    """(value, 1 = metres / 0 = plain number) of a small expression: + - * / and brackets, units on any number.
    A plain number added to a length is in the ``default`` unit; a length times a length is refused."""
    bad = ValueError(f"'{shown}' is not a length")
    toks, i = [], 0
    while i < len(t):
        m = _TOKEN.match(t, i)
        if not m or m.end() == i:
            raise bad
        if m.group(3):
            toks.append({"×": "*", "÷": "/"}.get(m.group(3), m.group(3)))
        else:
            u = m.group(2)
            toks.append((to_float(m.group(1)) * (LENGTH_UNITS[u] if u else 1.0), 1 if u else 0))
        i = m.end()
    if not toks or len(toks) > 60:
        raise bad
    k = 0

    def peek():
        return toks[k] if k < len(toks) else None

    def factor():
        nonlocal k
        q = peek()
        k += 1
        if isinstance(q, tuple):
            return q
        if q in ("+", "-"):
            v, d = factor()
            return (-v if q == "-" else v), d
        if q == "(":
            r = total()
            if peek() != ")":
                raise bad
            k += 1
            return r
        raise bad

    def term():
        nonlocal k
        v, d = factor()
        while peek() in ("*", "/"):
            op = peek()
            k += 1
            w, e = factor()
            if op == "*":
                if d and e:
                    raise bad
                v, d = v * w, d or e
            else:
                if w == 0 or e and not d:
                    raise bad
                v, d = v / w, d - e
        return v, d

    def total():
        nonlocal k
        v, d = term()
        while peek() in ("+", "-"):
            op = peek()
            k += 1
            w, e = term()
            if d != e:  # one side has a unit: the other is in the default unit
                v, w = (v, w * LENGTH_UNITS[default]) if d else (v * LENGTH_UNITS[default], w)
                d = 1
            v = v + w if op == "+" else v - w
        return v, d
    r = total()
    if k != len(toks):
        raise bad
    return r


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
