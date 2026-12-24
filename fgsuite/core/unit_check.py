"""In which unit is a drawing drawn? The header of a DXF is often wrong: a plant drawn in feet and saved from a metric template says
"metre". Here the drawing itself is asked: its dimensions against what they measure, notes, feet-inch texts, the distance between the
two lines of a pipe (a standard outside diameter only in the right unit) and the size of what has a tag."""
from __future__ import annotations

import re

import numpy as np

from .cad import UNITS

IMPERIAL, METRIC = ("ft", "in"), ("mm", "m", "cm")
_FT_IN = re.compile(r"(?<![\w.])\d+\s*'\s*-?\s*\d+(\s+\d+/\d+)?\s*(\"|''|\b)")
_NOTE = re.compile(r"\b(?:DIM(?:ENSION)?S?|UNITS?|COORDINATES?|MEASUREMENTS?)\b[^.;]{0,40}?\bIN\s+(MM|MILLI?MET(?:ER|RE)S?|MET(?:ER|RE)S?|FEET|FOOT|FT|INCH(?:ES)?)\b", re.I)
NAME = {"mm": "millimetre", "cm": "centimetre", "m": "metre", "ft": "foot", "in": "inch"}


def evidence(idx, first: str, size: float, turned: float = 0.0) -> dict:
    """``first``: the unit read from the header and the size of the site; ``size``: longer side of the drawing in its own units;
    ``turned``: angle of the plant with the axes, deg.
    -> {"unit", "sure", "why": [...], "options": [{"unit", "score"}]}"""
    fits = [u for u in ("mm", "m", "ft", "in", "cm") if 2.0 <= size * UNITS[u] <= 3000.0] or [first]
    score, why = dict.fromkeys(fits, 0.0), []

    def vote(units, w, text):
        got = [u for u in units if u in score]
        if got:
            for u in got:
                score[u] += w
            why.append({"units": got, "w": w, "text": text})
    texts = [str(t[0]) for t in idx.texts]
    n = sum(1 for t in texts if _FT_IN.search(t))
    if n > 1:
        vote(IMPERIAL, 3, f"{n} texts are written in feet and inches")
    for t in texts:
        m = _NOTE.search(t)
        if m:
            k = m.group(1).upper()
            vote(IMPERIAL if k[0] in "FI" else METRIC, 1.5, f'the note "{t[:60]}"')
            break
    d = _dimensions(idx.doc)
    if d:
        vote([d[0]], 5 if d[1] > 1 else 3, f"{d[1]} dimension(s) of the drawing say so")
    p, t = _pipe_lines(idx, fits, turned), _tagged(idx, fits, turned)
    if p:
        from .cad_convert import guess_role
        # one size alone may be the two edges of a steel section: it counts when pipes are said to be drawn, or the tags agree
        sure = p[3] > 1 or t and p[0] in t[0] or any(guess_role(str(x)) == "piping" for x in set(idx.layers))
        vote([p[0]], 3 if sure else 1, f"the two lines of the pipes are a standard outside diameter apart ({p[1]:.0%} of {p[2]})")
    if t:
        vote(t[0], 2, f"the size of {t[1]} items with a tag")
    if first in score:
        score[first] += 1.0
    order = sorted(score, key=lambda u: -score[u])
    best = order[0] if score[order[0]] > score.get(first, 0) + 1 or first not in score else first
    second = max((score[u] for u in order if u != best), default=0.0)
    return {"unit": best, "sure": score[best] - second >= 2.5 or len(fits) == 1, "against": best != first,
            "why": [w["text"] for w in why if best in w["units"]], "other": [w["text"] for w in why if best not in w["units"]],
            "options": [{"unit": u, "score": round(score[u], 1)} for u in order]}


def _dimensions(doc):
    """(unit, how many): the figure written in a dimension against the length it measures."""
    votes = {}
    for k, e in enumerate(doc.modelspace().query("DIMENSION")):
        if k > 400:
            break
        try:
            if e.dimtype & 7 not in (0, 1):
                continue
            a, b, ang = e.dxf.defpoint2, e.dxf.defpoint3, np.radians(e.dxf.get("angle", 0.0))
            v = b - a
            m = abs(v.x * np.cos(ang) + v.y * np.sin(ang)) if e.dimtype & 7 == 0 else float(np.hypot(v.x, v.y))
            st = doc.dimstyles.get(e.dxf.get("dimstyle", "Standard")) if doc.dimstyles.has_entry(e.dxf.get("dimstyle", "Standard")) else None
            txt = (e.dxf.get("text", "") or "").strip()
            get = lambda n, z: e.override().get(n, z) if st is None else e.override().get(n, st.dxf.get(n, z))  # noqa: E731, B023
            if m <= 1e-6:
                continue
            real = None                                # the length in metres that is written there
            f = re.fullmatch(r"\s*(\d+)\s*'\s*-?\s*(\d+)?(?:\s+(\d+)/(\d+))?\s*\"?\s*", txt)
            q = re.fullmatch(r"\s*([\d ,]*\.?\d+)\s*(mm|m|ft|cm|')?\s*", txt, re.I)
            if f:
                real = (int(f[1]) + ((int(f[2]) if f[2] else 0) + (int(f[3]) / int(f[4]) if f[3] else 0)) / 12) * UNITS["ft"]
            elif q and q[2]:
                real = float(re.sub(r"[ ,]", "", q[1])) * UNITS[{"'": "ft"}.get(q[2], q[2].lower())]
            elif q:
                val = float(re.sub(r"[ ,]", "", q[1]))
                real = (val * .001 if val >= 100 else None)         # a bare figure of three digits and more: millimetres
            elif txt in ("", "<>"):
                post, fac = str(get("dimpost", "") or ""), abs(float(get("dimlfac", 1.0) or 1.0))
                unit = "ft" if "'" in post else next((u for u in ("mm", "cm", "m", "ft") if re.search(rf"<?>?\s*{u}\b", post, re.I)), None)
                if int(get("dimlunit", 2) or 2) in (3, 4):
                    unit = "in"                        # engineering and architectural figures count inches
                if unit:
                    real = m * fac * UNITS[unit]
                elif abs(fac - 1000) < 1:
                    real = m
                elif abs(fac - 304.8) < .1:
                    real = m * UNITS["ft"]
            if real:
                for u, k_ in UNITS.items():
                    if abs(real / (m * k_) - 1) < .02:
                        votes[u] = votes.get(u, 0) + 1
        except Exception:  # noqa: BLE001 - a broken dimension says nothing
            continue
    if not votes:
        return None
    u = max(votes, key=votes.get)
    return (u, votes[u]) if votes[u] >= .6 * sum(votes.values()) else None


def _pipe_lines(idx, units, turned=0.0):
    """(unit, share, pairs, how many pipe sizes: one alone may be chance): distances between parallel lines beside each other that are the outside diameter of a pipe."""
    from .piping import NPS_OD
    od = np.array(sorted(o for o in NPS_OD if .05 < o < 1.1))
    seg = []
    for q in idx.polylines()[:80000]:
        q = np.asarray(q, float)[:, :2]
        if 2 <= len(q) <= 12:
            seg.append(np.hstack([q[:-1], q[1:]]))
    if not seg:
        return None
    s = np.vstack(seg)
    if turned:
        c, d = np.cos(np.radians(turned)), np.sin(np.radians(turned))
        s = np.hstack([s[:, :2] @ np.array([[c, -d], [d, c]]), s[:, 2:] @ np.array([[c, -d], [d, c]])])
    gaps = []
    for ax in (0, 1):                                  # along x, along y
        k = np.abs(s[:, 1 - ax] - s[:, 3 - ax]) < 1e-3 * np.abs(s[:, ax] - s[:, 2 + ax])
        q = s[k]
        if len(q) < 4:
            continue
        a, b, c = np.minimum(q[:, ax], q[:, 2 + ax]), np.maximum(q[:, ax], q[:, 2 + ax]), q[:, 1 - ax]
        o = np.argsort(c)
        a, b, c = a[o], b[o], c[o]
        near = np.full(len(c), np.inf)                 # to the nearest line beside it: the other wall of the pipe
        for step in (1, 2, 3):
            d, both = c[step:] - c[:-step], np.minimum(b[step:], b[:-step]) - np.maximum(a[step:], a[:-step])
            long = np.maximum(b[step:] - a[step:], b[:-step] - a[:-step])
            d = np.where((both > .8 * long) & (d > 1e-6 * long) & (both > 5 * d), d, np.inf)       # long, beside each other, the same length
            near[step:] = np.minimum(near[step:], d)
            near[:-step] = np.minimum(near[:-step], d)
        gaps.append(near[np.isfinite(near)])
    d = np.concatenate(gaps) if gaps else np.array([])
    if len(d) < 6:
        return None
    share = {}
    for u in units:
        w = d * UNITS[u]
        w = w[(w > .05) & (w < 1.1)]
        off = np.abs(w[:, None] / od[None] - 1) if len(w) else np.ones((1, len(od)))
        near = off.min(axis=1) < .006
        share[u] = (near.sum() / len(d), int(near.sum()), len(set(off.argmin(axis=1)[near].tolist())))
    o = sorted(share, key=lambda u: -share[u][0])
    best, second = share[o[0]], share[o[1]] if len(o) > 1 else (0, 0)
    return (o[0], best[0], len(d), best[2]) if best[1] >= 8 and best[0] > (.8 if o[0] == "cm" else .55) and best[0] > 2 * second[0] else None


def tagged(idx, turned: float = 0.0) -> list:
    """[(tag, kind, width, height)] in drawing units: closed outlines and circles with the tag of one item in them."""
    from .equip import read_tag, read_words
    P = [(np.asarray(q, float)[:, :2]) for q, c in zip(idx.polylines(), idx.closed) if c] if len(getattr(idx, "closed", ())) else []
    if not P:
        return []
    B = np.array([[*q.min(0), *q.max(0)] for q in P])
    c, d = np.cos(np.radians(turned)), np.sin(np.radians(turned))
    R = np.array([[c, -d], [d, c]])                    # the size of an item is measured along the plant, not along the sheet
    area, out = np.array([abs(np.dot(q[:, 0] - q[0, 0], np.roll(q[:, 1], -1) - np.roll(q[:, 1], 1))) / 2 for q in P]), {}
    area[area > .1 * np.ptp(B[:, [0, 2]]) * np.ptp(B[:, [1, 3]])] = 0       # the edge of the plot is no equipment
    for t in idx.texts[:20000]:
        tag, kinds = read_tag(t[0])
        k = (read_words(t[0]) or [(k_, w, "") for k_, w in kinds if w >= .5] or [None])[0]
        if not tag or k is None or tag in out:
            continue
        i = np.flatnonzero((B[:, 0] <= t[1]) & (B[:, 1] <= t[2]) & (B[:, 2] >= t[1]) & (B[:, 3] >= t[2]) & (area > 0))
        if len(i):
            j = i[area[i].argmin()]
            w, h = np.ptp(P[j] @ R, axis=0)
            if max(w, h) > 3 * (t[3] or 0):            # not the bubble round the tag
                out[tag] = (tag, k[0], float(w), float(h))
    return list(out.values())


# what such an item measures in a plant (longer side, m): most of them, not all
USUAL = {"pump": (.8, 4.0), "compressor": (2, 14), "hex_st": (2, 9), "filter": (.5, 4), "separator": (1.5, 14), "vessel_v": (1.2, 14), "column": (.8, 6),
         "tank": (3, 60), "reactor": (1, 6), "finfan": (3, 16)}


def _tagged(idx, units, turned=0.0):
    got = [q for q in tagged(idx, turned) if q[1].key in USUAL]
    if len(got) < 3:
        return None
    fit = {u: float(np.mean([_off(max(w, h) * UNITS[u], *USUAL[k.key]) for _t, k, w, h in got])) for u in units}
    best = min(fit.values())
    keep = [u for u in units if fit[u] <= best + .15]
    return (keep, len(got)) if best < .2 and len(keep) < len(units) else None


def _off(v, a, b):
    """0 inside the usual size, growing with the factor outside it."""
    return 0.0 if a <= v <= b else float(np.log(max(a / max(v, 1e-9), v / b)))
