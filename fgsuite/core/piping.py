"""Piping recognition from a 2D plan (local metres) - proposals for the engineer to confirm.

* Pipes in plan are two parallel edge lines spaced by the pipe OD -> pipe runs (NPS table), any orientation.
* Gaps in both edge lines at the same station -> valve / fitting candidates (welded valves are NOT leak sources).
* TEXT/MTEXT elevations: "CL EL 1162" (centre line), "B.O.P 3500" (bottom of pipe), "T.O.P" (top of pipe),
  "EL +150"; "HPFS / FGL EL" are grade references and are not attached to pipes.
* Leak-source candidates: small circles on/near a run (small-bore branches: drains, vents, instruments) and the open
  end of large-diameter runs (closures). Flange-looking symbols are never auto-classified (on real drawings they were
  pipe supports): the engineer confirms every candidate.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from . import numbers as N
from .cad import ANNOTATION_TYPES, CadSettings, entity_in_window, flatten, read

NPS_OD = {0.0213: '1/2"', 0.0334: '1"', 0.0483: '1-1/2"', 0.0603: '2"', 0.0889: '3"', 0.1143: '4"', 0.1683: '6"',
          0.2191: '8"', 0.2731: '10"', 0.3239: '12"', 0.3556: '14"', 0.4064: '16"', 0.4572: '18"', 0.508: '20"',
          0.6096: '24"', 0.762: '30"', 0.9144: '36"'}
OD_TOL = 0.015  # m


@dataclass
class Seg:
    x1: float
    y1: float
    x2: float
    y2: float
    layer: str
    closed_poly: bool = False

    @property
    def length(self):
        return math.hypot(self.x2 - self.x1, self.y2 - self.y1)

    @property
    def angle(self):  # 0..180
        return math.degrees(math.atan2(self.y2 - self.y1, self.x2 - self.x1)) % 180.0


@dataclass
class Run:
    angle: float  # direction, degrees 0..180
    cl: float  # perpendicular offset of the centre line in the rotated frame
    start: float
    end: float
    od: float
    nps: str
    layer: str = ""

    def endpoints(self):
        a = math.radians(self.angle)
        c, s = math.cos(a), math.sin(a)
        # rotated frame: u along the run, v perpendicular; world = u*(c,s) + v*(-s,c)
        p = lambda u: (u * c - self.cl * s, u * s + self.cl * c)  # noqa: E731
        return p(self.start), p(self.end)


@dataclass
class Gap:
    angle: float
    cl: float
    centre: float
    length: float
    nps: str
    od: float

    def point(self):
        a = math.radians(self.angle)
        return self.centre * math.cos(a) - self.cl * math.sin(a), self.centre * math.sin(a) + self.cl * math.cos(a)


def gap_kind(g: "Gap") -> str:
    """Gap about one OD long at a junction -> tee/branch; 0.2-1.2 m -> valve body; otherwise other fitting."""
    if abs(g.length - g.od) <= max(0.15 * g.od, 0.03):
        return "tee"
    if 0.2 <= g.length <= 1.2:
        return "valve"
    return "fitting"


@dataclass
class Elevation:
    kind: str  # cl | bop | top | el | grade
    value_m: float
    x: float
    y: float
    text: str


@dataclass
class Recognition:
    runs: list = field(default_factory=list)
    gaps: list = field(default_factory=list)
    elevations: list = field(default_factory=list)
    circles: list = field(default_factory=list)  # (x, y, r, layer)


# ----------------------------------------------------------------------------- geometry extraction
def extract(doc, settings: CadSettings, min_len: float = 0.05):
    """Straight segments, circles and texts of the plot window, in local metres."""
    tf = settings.transform()
    skip = {s.lower() for s in settings.skip_layers}
    segs, circles, texts, wide = [], [], [], []
    for e in doc.modelspace():
        lay = e.dxf.get("layer", "0")
        if lay.lower() in skip or not entity_in_window(e, settings.window):
            continue
        for v in flatten(e):
            t = v.dxftype()
            if t in ("TEXT", "MTEXT", "ATTRIB"):
                try:
                    txt = v.plain_text() if t == "MTEXT" else v.dxf.text
                    p = v.dxf.insert
                    texts.append((txt, *tf.to_local(p.x, p.y)))
                except Exception:  # noqa: BLE001
                    pass
                continue
            if t in ANNOTATION_TYPES:
                continue
            if t == "LINE":
                s, f = v.dxf.start, v.dxf.end
                a, b = tf.to_local(s.x, s.y), tf.to_local(f.x, f.y)
                sg = Seg(*a, *b, lay)
                if sg.length >= min_len:
                    segs.append(sg)
            elif t in ("LWPOLYLINE", "POLYLINE"):
                closed = bool(getattr(v, "closed", False) or getattr(v, "is_closed", False))
                try:
                    pts = [tf.to_local(p[0], p[1]) for p in (v.get_points("xy") if t == "LWPOLYLINE"
                                                              else [(q.dxf.location.x, q.dxf.location.y)
                                                                    for q in v.vertices])]
                except Exception:  # noqa: BLE001
                    continue
                if closed and len(pts) > 2:
                    pts = pts + pts[:1]
                # pipe drawn as ONE wide polyline (width = OD): keep it as a pipe directly
                width = 0.0
                if t == "LWPOLYLINE":
                    try:
                        width = float(v.dxf.get("const_width", 0.0) or 0.0)
                        if not width:
                            ws = [max(p[2], p[3]) for p in v.get_points("xyseb")]
                            width = max(ws) if ws and min(ws) == max(ws) else 0.0
                    except Exception:  # noqa: BLE001
                        width = 0.0
                w_m = width * tf.scale
                for p, q in zip(pts, pts[1:]):
                    sg = Seg(*p, *q, lay, closed_poly=closed)
                    if sg.length < min_len:
                        continue
                    if 0.015 <= w_m <= 1.0 and not closed:
                        wide.append((sg, w_m))
                    else:
                        segs.append(sg)
            elif t == "CIRCLE":
                c = v.dxf.center
                if abs(v.dxf.get("extrusion", (0, 0, 1))[2] - 1) > 1e-6:
                    c = v.ocs().to_wcs(c)
                circles.append((*tf.to_local(c[0], c[1]), v.dxf.radius * tf.scale, lay))
    extract.wide = wide  # pipes drawn as wide polylines (segment, width in m)
    return segs, circles, texts


# ----------------------------------------------------------------------------- runs
def _match_od(sp: float):
    best = min(NPS_OD, key=lambda od: abs(od - sp))
    return (best, NPS_OD[best]) if abs(best - sp) < OD_TOL else (None, None)


def _groups(segs, ang_tol=1.0):
    groups = {}
    for s in segs:
        a = round(s.angle / ang_tol) * ang_tol % 180.0
        groups.setdefault(a, []).append(s)
    return groups


def _project(segs, angle, join_tol: float = 0.02):
    """Rotate segments so the group direction is +u; collinear pieces (same v) are merged into one edge line
    (drawings often split pipe edges into many short pieces)."""
    a = math.radians(angle)
    c, s = math.cos(a), math.sin(a)
    raw = []
    for g in segs:
        u1, u2 = g.x1 * c + g.y1 * s, g.x2 * c + g.y2 * s
        v = (-g.x1 * s + g.y1 * c + -g.x2 * s + g.y2 * c) / 2
        raw.append((round(float(v), 3), float(min(u1, u2)), float(max(u1, u2)), g.layer, bool(g.closed_poly)))
    raw.sort()
    out = []
    for r in raw:
        if out and out[-1][0] == r[0] and out[-1][4] == r[4] and r[1] <= out[-1][2] + join_tol:
            v, u0, u1, lay, cp = out[-1]
            out[-1] = (v, u0, max(u1, r[2]), lay, cp)
        else:
            out.append(r)
    return out


def _drop_centrelines(lines):
    """Remove lines lying midway between two overlapping parallel lines (pipe centre lines). Lines are sorted by v;
    neighbours are found by bisection, so the cost is ~n log n instead of n^3 on large drawings."""
    import bisect
    vs = [l[0] for l in lines]
    cl = set()
    for i, c in enumerate(lines):
        lo = bisect.bisect_left(vs, c[0] - 0.5)
        for j in range(lo, i):
            a = lines[j]
            if a[0] >= c[0]:
                break
            target = 2 * c[0] - a[0]
            k0 = bisect.bisect_left(vs, target - 0.004)
            k1 = bisect.bisect_right(vs, target + 0.004)
            for k in range(k0, k1):
                bb = lines[k]
                if bb[0] > c[0] and min(a[2], bb[2], c[2]) - max(a[1], bb[1], c[1]) > 0.2:
                    cl.add(i)
                    break
            if i in cl:
                break
    return [l for i, l in enumerate(lines) if i not in cl]


def _runs_in_group(lines, angle, min_len=0.5):
    import bisect
    out = []
    lines = _drop_centrelines([l for l in lines if not l[4]])  # closed polylines = buildings / supports / symbols
    vs = [l[0] for l in lines]
    max_sp = max(NPS_OD) + OD_TOL
    for i, a in enumerate(lines):
        for j in range(i + 1, len(lines)):
            b = lines[j]
            sp = b[0] - a[0]
            if sp > max_sp:
                break
            od, nps = _match_od(sp)
            if not od:
                continue
            ov0, ov1 = max(a[1], b[1]), min(a[2], b[2])
            if ov1 - ov0 <= min_len:
                continue
            # a real parallel line between the two edges means they are not one pipe (small marks are ignored)
            lim = max(0.5, 0.25 * (ov1 - ov0))
            k0, k1 = bisect.bisect_right(vs, a[0]), bisect.bisect_left(vs, b[0])
            between = any(min(lines[k][2], ov1) - max(lines[k][1], ov0) > lim for k in range(k0, k1))
            if not between:
                out.append(Run(angle, round((a[0] + b[0]) / 2, 4), round(ov0, 4), round(ov1, 4), od, nps, a[3]))
    return out


def _merge(runs, gap_min=0.2, gap_max=2.5):
    runs = sorted(runs, key=lambda r: (r.angle, r.cl, r.od, r.start))
    merged, gaps = [], []
    for r in runs:
        m = merged[-1] if merged else None
        if m and m.angle == r.angle and abs(m.cl - r.cl) < 0.01 and m.od == r.od and r.start - m.end < gap_max:
            if r.start - m.end > gap_min:
                gaps.append(Gap(r.angle, r.cl, round((m.end + r.start) / 2, 4), round(r.start - m.end, 4), r.nps, r.od))
            m.end = max(m.end, r.end)
        else:
            merged.append(Run(**r.__dict__))
    # a run fully contained in a parallel larger-OD run (inner lines of a thick pipe) is dropped
    keep = []
    for r in merged:
        inside = any(o is not r and o.angle == r.angle and o.od > r.od and abs(o.cl - r.cl) < (o.od - r.od) / 2 + 1e-3
                     and o.start - 0.05 <= r.start and r.end <= o.end + 0.05 for o in merged)
        if not inside:
            keep.append(r)
    return keep, gaps


_VAL = r"[=:]?\s*(?:\(?\s*([+\-])\s*\)?)?\s*(" + N.NUM + ")" + N.UNIT
ELEV_PATTERNS = [
    ("grade", re.compile(r"\b(?:HPFS|FGL|HPP|TOG|GRADE)\b[^0-9+\-]*?" + _VAL, re.I)),
    ("cl", re.compile(r"\bC\.?\s?L\.?\s*EL\.?\s*" + _VAL, re.I)),
    ("bop", re.compile(r"\bB\.?\s?O\.?\s?P\.?\s*(?:EL\.?)?\s*" + _VAL, re.I)),
    ("top", re.compile(r"\bT\.?\s?O\.?\s?P\.?\s*(?:EL\.?)?\s*" + _VAL, re.I)),
    ("el", re.compile(r"\bEL\.?\s*" + _VAL, re.I)),
]


def level_value(m, unit_scale: float) -> float:
    """Metres from a match of a pattern built with ``_VAL`` (sign, number, unit)."""
    v = N.level_metres(m.group(2), m.group(3), unit_scale)
    return -v if m.group(1) == "-" else v


def parse_elevations(texts, units_scale: float) -> list[Elevation]:
    """Levels written on the drawing, in metres (unit suffix, decimal comma and Arabic digits understood)."""
    out = []
    for txt, x, y in texts:
        t = N.normalise(txt)
        for kind, rx in ELEV_PATTERNS:
            m = rx.search(t)
            if m:
                out.append(Elevation(kind, round(level_value(m, units_scale), 4), x, y, t))
                break
    return out


def recognise(doc, settings: CadSettings) -> Recognition:
    segs, circles, texts = extract(doc, settings)
    runs = []
    for ang, gsegs in _groups(segs).items():
        runs += _runs_in_group(_project(gsegs, ang), ang)
    for sg, w in getattr(extract, "wide", []):  # wide-polyline pipes
        od, nps = _match_od(w)
        if not od:
            od, nps = round(w, 4), f"OD {w:.3f} m"
        ang = sg.angle
        lines = _project([sg], ang)
        v, u0, u1 = lines[0][0], lines[0][1], lines[0][2]
        runs.append(Run(round(ang, 3), v, round(u0, 4), round(u1, 4), od, nps, sg.layer))
    runs, gaps = _merge(runs)
    from .cad import UNITS
    elev = parse_elevations(texts, UNITS.get(settings.units, 1.0))
    return Recognition(runs, gaps, elev, circles)


def dist_point_run(x, y, r: Run) -> float:
    (x1, y1), (x2, y2) = r.endpoints()
    dx, dy = x2 - x1, y2 - y1
    L2 = dx * dx + dy * dy or 1e-12
    t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / L2))
    return math.hypot(x - (x1 + t * dx), y - (y1 + t * dy))


def attach_elevations(runs, elevations, max_dist: float = 2.0) -> dict:
    """Run index -> (centre-line Z, source text). Nearest run within max_dist; BOP/TOP converted with OD/2."""
    out = {}
    for e in elevations:
        if e.kind == "grade" or not runs:
            continue
        i, r = min(enumerate(runs), key=lambda t: dist_point_run(e.x, e.y, t[1]))
        if dist_point_run(e.x, e.y, r) > max_dist:
            continue
        z = e.value_m + (r.od / 2 if e.kind == "bop" else -r.od / 2 if e.kind == "top" else 0.0)
        prev = out.get(i)
        if prev is None or (e.kind == "cl" and not prev[1].upper().startswith(("CL", "12\"", "C.L"))):
            out[i] = (round(z, 3), e.text)
    return out


# ----------------------------------------------------------------------------- leak-source candidates
def leak_candidates(runs, gaps, circles, max_dist: float = 0.6) -> list[dict]:
    """Proposals only - the engineer confirms. Small circles near a run -> small-bore connection; open ends of runs
    of 6" and larger that do not meet another run -> closure / blind flange candidates."""
    out = []
    for (x, y, r, lay) in circles:
        if not (0.02 <= r <= 0.25) or not runs:
            continue
        d = min(dist_point_run(x, y, rr) for rr in runs)
        if d <= max_dist:
            out.append({"kind": "small_bore", "x": round(x, 3), "y": round(y, 3),
                        "why": f"circle r={r:.2f} m on layer {lay}, {d:.2f} m from a pipe run"})
    for r in runs:
        if r.od < 0.16:
            continue
        for (x, y) in r.endpoints():
            near = any(o is not r and dist_point_run(x, y, o) < max(o.od, r.od) for o in runs)
            if not near:
                out.append({"kind": "closure", "x": round(x, 3), "y": round(y, 3),
                            "why": f"open end of a {r.nps} run (closure / blind / pig trap door?)"})
    # de-duplicate within 0.3 m
    uniq = []
    for c in out:
        if all(math.hypot(c["x"] - u["x"], c["y"] - u["y"]) > 0.3 for u in uniq):
            uniq.append(c)
    return uniq


def recognise_project(project) -> Recognition:
    st = CadSettings.from_dict(project.cad)
    return recognise(read(st.source), st)
