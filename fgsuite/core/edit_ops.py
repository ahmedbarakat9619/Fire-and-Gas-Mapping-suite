"""Editing commands on the items of a session, headless: ``run(session, op, ids, params, sel=None, preview=False)``.

One call = one undoable command of the page. It is atomic: when anything fails the session is exactly as before
(``ValueError`` carries the text for the user). The DXF is never changed. The result tells what changed:
``{"items": [changed / new items], "removed": [ids], "select": [ids], "message": text}``; with ``preview=True`` the session
is put back afterwards, so the same call draws the live preview.

``OPS`` lists the commands; geometry itself lives in ``geom_ops``.
"""
from __future__ import annotations

import copy
import math

import numpy as np

from . import cad_convert as K
from . import geom_ops as GO
from . import surface_graph as SG
from .tolerances import WORLD

LINES = ("ref", "run", "pipe")
OPS: dict = {}


def op(name, label):
    def deco(f):
        OPS[name] = (label, f)
        return f
    return deco


def _r(v):
    return round(float(v), 4)


# ============================================================================ runner
def run(s, name, ids=(), params=None, sel=None, preview=False) -> dict:
    if name not in OPS:
        raise ValueError(f"unknown command '{name}'")
    before, z_before = list(s.items), {i.id: i for i in s.items}
    s.items = [copy.copy(i) for i in before]     # commands assign new lists, they never change one in place
    ok = False
    try:
        by = {i.id: i for i in s.items}
        its = [by[i] for i in ids if i in by]
        locked = [i.id for i in its if i.lock]
        its = [i for i in its if not i.lock]
        if not its:
            raise ValueError("The selection is locked." if locked else "Select something first.")
        q = OPS[name][1](s, its, dict(params or {}), sel) or {}
        K.resolve_relations(s)
        now = {i.id: i for i in s.items}
        if len(now) != len(s.items):
            raise ValueError("Internal error: two items got the same id.")
        changed = [i for i in s.items if i.id not in z_before or i != z_before[i.id]]
        res = {"items": changed, "removed": [i for i in z_before if i not in now], "message": q.get("message", ""),
               "select": [i for i in q.get("select", [c.id for c in changed]) if i in now]}
        ok = not preview
        return res
    finally:
        if not ok:
            s.items = before


# ============================================================================ helpers: items <-> geometry IR
def ctrl_of(it):
    """Corners with bulges of a prism / ref."""
    if it.ctrl:
        return [[p[0], p[1], p[2] if len(p) > 2 else 0.0] for p in it.ctrl]
    return [[p[0], p[1], 0.0] for p in (it.pts if it.kind == "prism" else it.path)]


def set_ctrl(it, ctrl):
    ctrl = [[_r(p[0]), _r(p[1]), round(float(p[2]), 7) if len(p) > 2 else 0.0] for p in ctrl]
    closed = it.kind == "prism" or it.closed
    P = [[_r(p[0]), _r(p[1])] for p in GO.flatten(ctrl, closed)]
    it.ctrl = ctrl if GO.has_arcs(ctrl) else []
    if it.kind == "prism":
        if len(P) < 3 or abs(SG.area(P)) < WORLD["area"]:
            raise ValueError("The outline would have no area.")
        x = SG.self_crossing(P)
        if x:
            raise ValueError(f"The outline would cross itself near ({P[x[0]][0]:.2f}, {P[x[0]][1]:.2f}).")
        it.pts, it.outline, it.closures = P, [], []
    else:
        it.path = [[*p, _r(it.z)] for p in P]


def line_of(it):
    """(points with z, closed) of a line-like item."""
    if it.kind == "pipe":
        return [(it.x1, it.y1, it.z), (it.x2, it.y2, it.z)], False
    P = [(p[0], p[1], p[2] if len(p) > 2 else it.z) for p in it.path]
    return P, bool(it.kind == "ref" and it.closed)


def set_line(it, P, closed=False):
    P = [[_r(p[0]), _r(p[1]), _r(p[2] if len(p) > 2 else it.z)] for p in P]
    if len(P) < 2 or sum(math.dist(a, b) for a, b in zip(P, P[1:])) < 1e-3:
        raise ValueError("Nothing would be left of the line.")
    if it.kind == "pipe" and len(P) == 2 and P[0][2] == P[1][2]:
        it.x1, it.y1, it.x2, it.y2, it.z = P[0][0], P[0][1], P[1][0], P[1][1], P[0][2]
        return
    if it.kind == "pipe":
        it.kind, it.x1, it.y1, it.x2, it.y2 = "run", 0.0, 0.0, 0.0, 0.0
    it.path, it.ctrl, it.z = P, [], P[0][2]
    if it.kind == "ref":
        it.closed = bool(closed)


def outline_of(it):
    if it.kind == "vcyl":
        return [(it.x - it.r, it.y), (it.x + it.r, it.y)], []
    return it.pts, it.holes


def as_prism(it):
    """A vertical cylinder becomes the same round outline as a surface, so it can be cut."""
    if it.kind == "vcyl":
        c, it.kind = [[it.x - it.r, it.y, 1.0], [it.x + it.r, it.y, 1.0]], "prism"
        set_ctrl(it, c)
        it.x = it.y = it.r = 0.0
    if it.kind != "prism":
        raise ValueError("This command needs a surface (an extruded outline).")
    return it


def set_region(it, reg):
    o, hs = reg
    it.pts = [[_r(p[0]), _r(p[1])] for p in o]
    it.holes = [[[_r(p[0]), _r(p[1])] for p in h] for h in hs]
    it.ctrl, it.outline, it.closures = [], [], []


def clone(s, it, suffix="-", after=None):
    """Copy with a new id, placed after its source."""
    n = copy.copy(it)
    n.id = K._next_id({i.id for i in s.items}, it.id.rstrip("0123456789") + suffix if suffix is None else it.id + suffix)
    n.name = n.id if it.name == it.id else f"{it.name} ({n.id})"
    s.items.insert(s.items.index(after or it) + 1, n)
    return n


def new_copy(s, it):
    """Copy with the next free number of the same series (EQ001 -> EQ002 ...)."""
    pre = it.id.rstrip("0123456789") or "CU"
    used = {i.id for i in s.items}
    n = copy.copy(it)
    k = 1
    while f"{pre}{k:03d}" in used:
        k += 1
    n.id = f"{pre}{k:03d}"
    n.name = it.name.replace(it.id, n.id) if it.id in it.name else n.id
    s.items.append(n)
    return n


def next_group(s):
    gs = {i.group for i in s.items}
    n = 1
    while f"G{n:02d}" in gs:
        n += 1
    return f"G{n:02d}"


def cutters(s, it, sel, to="both", reach=0.0):
    """Cutting edges for ``it``: the other items and / or the visible drawing lines, as (N, 4) segments."""
    seg = []
    if to in ("both", "model"):
        for o in s.items:
            if o.id == it.id or o.candidate:
                continue
            if o.kind in LINES:
                P, c = line_of(o)
                seg.append(GO.as_segments([(P, c)]))
            elif o.kind == "prism":
                seg.append(GO.as_segments([(r, True) for r in [o.pts, *o.holes]]))
            elif o.kind != "mark":
                seg.append(GO.as_segments([(o.footprint(), True)]))
    if to in ("both", "drawing") and sel is not None:
        x0, y0, x1, y1 = SG.bbox(it.footprint() if it.kind == "prism" else line_of(it)[0])
        seg.append(sel.segments_near(x0 - reach, y0 - reach, x1 + reach, y1 + reach))
    return np.concatenate(seg) if seg else np.zeros((0, 4))


def one(its, *kinds):
    if len(its) != 1 or kinds and its[0].kind not in kinds:
        raise ValueError("Pick one " + ("line or pipe." if set(kinds) == set(LINES) else "item of the right kind."))
    return its[0]


def at_of(p, k="at"):
    if not p.get(k):
        raise ValueError("Click a point first.")
    return float(p[k][0]), float(p[k][1])


# ============================================================================ trim, extend, break, join
@op("trim", "Trim")
def _trim(s, its, p, sel):
    it = one(its)
    at, cut = at_of(p), cutters(s, it, sel, p.get("to", "both"))
    if it.kind == "prism":  # a surface: the part under the click, up to the cutting lines, is removed
        x0, y0, x1, y1 = SG.bbox(it.pts)
        m = (np.maximum(cut[:, 0], cut[:, 2]) >= x0) & (np.minimum(cut[:, 0], cut[:, 2]) <= x1) & \
            (np.maximum(cut[:, 1], cut[:, 3]) >= y0) & (np.minimum(cut[:, 1], cut[:, 3]) <= y1)
        regs = GO.split_region(it.pts, it.holes, [([c[:2], c[2:]], False) for c in cut[m].tolist()])
        keep = [r for r in regs if not (SG.pip(*at, r[0]) and not any(SG.pip(*at, h) for h in r[1]))]
        if len(keep) == len(regs) or not keep:
            raise ValueError("No line cuts this surface around the click.")
        keep = GO.boolean(keep, [], "union")
        set_region(it, keep[0])
        for r in keep[1:]:
            set_region(clone(s, it), r)
        return {"message": f"{it.id} trimmed"}
    if it.kind not in LINES:
        raise ValueError("Trim works on lines, pipes and surfaces.")
    P, closed = line_of(it)
    parts = GO.trim(P, closed, cut, at)
    set_line(it, parts[0])
    for q in parts[1:]:
        set_line(clone(s, it), q)
    return {"message": f"{it.id} trimmed"}


@op("extend", "Extend")
def _extend(s, its, p, sel):
    it = one(its)
    at, cut = at_of(p), cutters(s, it, sel, p.get("to", "both"), float(p.get("reach") or 50.0))
    if it.kind == "prism":
        if it.ctrl:
            raise ValueError("Straight outlines only: this one has arcs.")
        i = GO.nearest(it.pts, True, *at)[2]
        R = GO.extend_side(it.pts, i, cut)
        set_ctrl(it, [[*q, 0.0] for q in R])
        return {"message": f"{it.id} extended"}
    if it.kind not in LINES:
        raise ValueError("Extend works on lines, pipes and the sides of surfaces.")
    P, closed = line_of(it)
    if closed:
        raise ValueError("A closed line has no end to extend.")
    set_line(it, GO.extend(P, cut, at))
    return {"message": f"{it.id} extended"}


@op("break", "Break")
def _break(s, its, p, sel):
    it = one(its, *LINES)
    P, closed = line_of(it)
    parts = GO.split_at(P, closed, at_of(p), at_of(p, "at2") if p.get("at2") else None)
    set_line(it, parts[0])
    for q in parts[1:]:
        set_line(clone(s, it), q)
    return {"message": f"{it.id} broken into {len(parts)}" if len(parts) > 1 else f"{it.id} opened"}


@op("join", "Join / weld")
def _join(s, its, p, sel):
    tol = float(p.get("tol") or WORLD["gap"])
    if all(i.kind == "prism" for i in its):
        K.merge_items(s, {i.id for i in its})
        return {"message": "Surfaces merged", "select": [its[0].id]}
    if any(i.kind not in LINES for i in its) or len({"ref" if i.kind == "ref" else "pipe" for i in its}) > 1:
        raise ValueError("Join lines with lines, pipes with pipes, or surfaces with surfaces.")
    ods = {round(i.od, 4) for i in its if i.kind != "ref"}
    if len(ods) > 1:
        raise ValueError("These pipes have different diameters.")
    src = [line_of(i) for i in its]
    if any(c for _, c in src):
        raise ValueError("One of the lines is closed already.")
    out = GO.join([q for q, _ in src], tol)
    if len(out) == len(its) and not (len(its) == 1 and out[0][1]):
        raise ValueError(f"The ends are more than {tol * 1000:.0f} mm apart.")
    a = its[0]
    for i in its[1:]:
        s.items.remove(i)
    for k, (q, c) in enumerate(out):
        t = a if k == 0 else clone(s, a)
        set_line(t, q + ([q[0]] if c and t.kind != "ref" else []), c)
    return {"message": f"{len(its)} lines joined" + (" and closed" if out[0][1] else "")}


# ============================================================================ corners
def _corners(it, p, f):
    """Apply f(ctrl, closed, i) to one corner or, when no corner is given, to all of them."""
    if it.kind in ("run", "pipe"):
        P, _ = line_of(it)
        i = int(p.get("i", -1))
        if not 0 < i < len(P) - 1 or not P[i - 1][2] == P[i][2] == P[i + 1][2]:
            raise ValueError("Pick a bend between two horizontal legs.")
        c = f([[q[0], q[1], 0.0] for q in P[i - 1:i + 2]], False, 1)
        set_line(it, P[:i] + [(*q, P[i][2]) for q in GO.flatten(c)[1:-1]] + P[i + 1:])
        return 1
    if it.kind not in ("prism", "ref"):
        raise ValueError("Pick a corner of a surface, a line or a pipe.")
    closed = it.kind == "prism" or it.closed
    c = ctrl_of(it)
    if p.get("i") is not None:
        set_ctrl(it, f(c, closed, int(p["i"])))
        return 1
    n, last = 0, None
    for i in range(len(c) - 1, -1, -1):
        try:
            c = f(c, closed, i)
            n += 1
        except ValueError as e:
            last = e
    if not n:
        raise last or ValueError("There is no corner.")
    set_ctrl(it, c)
    return n


@op("fillet", "Fillet")
def _fillet(s, its, p, sel):
    r = float(p.get("r") or 0)
    if len(its) == 2:      # two separate lines: trimmed / extended to meet, then rounded
        a, b = its
        if {a.kind, b.kind} - set(LINES):
            raise ValueError("Fillet between two items works on lines and pipes.")
        (A, ca), (B, cb) = line_of(a), line_of(b)
        if ca or cb:
            raise ValueError("One of the lines is closed.")
        path, i = GO.corner_of(A, B, at_of(p), at_of(p, "at2"))
        s.items.remove(b)
        if r > 0:
            c = GO.fillet([[q[0], q[1], 0.0] for q in path], False, i, r)
            z = path[i][2] if len(path[i]) > 2 else a.z
            mid = GO.flatten(c[i:i + 2])
            path = path[:i] + [(*q, z) for q in mid] + path[i + 1:]
        set_line(a, GO.clean([q if len(q) > 2 else (*q, a.z) for q in path]))
        return {"message": "Corner made" + (f", R {r:g} m" if r else ""), "select": [a.id]}
    n = sum(_corners(it, p, lambda c, cl, i: GO.fillet(c, cl, i, r)) for it in its)
    return {"message": f"{n} corner(s) rounded, R {r:g} m"}


@op("chamfer", "Chamfer")
def _chamfer(s, its, p, sel):
    d1 = float(p.get("d1") or 0)
    d2 = float(p.get("d2") or d1)
    n = sum(_corners(it, p, lambda c, cl, i: GO.chamfer(c, cl, i, d1, d2)) for it in its)
    return {"message": f"{n} corner(s) cut"}


# ============================================================================ offset, arrays, align
@op("offset", "Offset")
def _offset(s, its, p, sel):
    d, joins, out = float(p.get("d") or 0), p.get("joins") or "miter", []
    if not d:
        raise ValueError("The distance is zero.")
    small = 0
    for it in its:
        if it.kind in ("vcyl", "sphere"):
            if it.r + d <= WORLD["short_edge"]:
                small += 1
                continue
            n = new_copy(s, it)
            n.r = _r(it.r + d)
            if n.kind == "sphere":
                n.z = _r(it.z + d)
            out.append(n)
        elif it.kind == "prism":
            for reg in GO.offset_region(it.pts, it.holes, d, joins):
                n = new_copy(s, it)
                set_region(n, reg)
                out.append(n)
            small += not out
        elif it.kind in LINES:
            P, closed = line_of(it)
            if closed:
                regs = GO.offset_region(P, [], d, joins)
                for o, _ in regs:
                    n = new_copy(s, it)
                    set_line(n, [(*q, it.z) for q in o], True)
                    out.append(n)
                continue
            if len({q[2] for q in P}) > 1:   # pipes with risers: every point keeps its level
                Q = GO.offset_path(P, d, "miter")
                U = GO.clean([q[:2] for q in P])
                if len(Q) != 1 or len(Q[0]) != len(U):
                    raise ValueError("The distance is too large for the bends of this pipe.")
                m = {u: q for u, q in zip(U, Q[0])}
                keys = list(m)
                parts = [[(*m[min(keys, key=lambda u: math.dist(u, q[:2]))], q[2]) for q in P]]
            else:
                parts = [[(*q, P[0][2]) for q in path] for path in GO.offset_path(P, d, joins)]
            for q in parts:
                n = new_copy(s, it)
                set_line(n, q)
                out.append(n)
        else:
            small += 1
    if not out:
        raise ValueError("That distance is larger than the shape." if small else "Nothing to offset.")
    return {"message": f"{len(out)} offset copy(ies)", "select": [i.id for i in out]}


@op("array", "Array")
def _array(s, its, p, sel):
    kind = p.get("kind", "grid")
    steps = []
    if kind == "polar":
        c = at_of(p, "centre")
        for g in GO.polar_steps(p.get("n", 4), float(p.get("angle") or 360)):
            steps.append(("rot", g, c))
    elif kind == "linear":
        n = int(p.get("n", 2))
        steps = [("mov", float(p.get("dx") or 0) * k, float(p.get("dy") or 0) * k, float(p.get("dz") or 0) * k)
                 for k in range(1, n)]
    else:
        nx, ny = int(p.get("nx", 1)), int(p.get("ny", 1))
        steps = [("mov", i * float(p.get("dx") or 0), j * float(p.get("dy") or 0), 0.0)
                 for i in range(nx) for j in range(ny) if i or j]
    if not steps:
        raise ValueError("At least 2 items are needed.")
    if len(steps) * len(its) > 3000:
        raise ValueError("That is more than 3000 copies.")
    if kind != "polar" and all(abs(a) + abs(b) + abs(c) < 1e-6 for _, a, b, c in steps):
        raise ValueError("The spacing is zero.")
    out, src, gmap = [i.id for i in its], {i.id for i in its}, {}
    for k, st in enumerate(steps):
        ids = {}
        new = []
        for it in its:
            n = new_copy(s, it)
            ids[it.id] = n.id
            if it.group:
                if (it.group, k) not in gmap:
                    n.group = next_group(s)
                    gmap[(it.group, k)] = n.group
                n.group = gmap[(it.group, k)]
            if st[0] == "mov":
                K.move_item(n, *st[1:])
            elif p.get("rotate", True) in (True, 1, "1", "yes"):
                K.rotate_item(n, st[1], *st[2])
            else:
                b = SG.bbox(it.footprint())
                cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
                a = math.radians(st[1])
                x, y = cx - st[2][0], cy - st[2][1]
                K.move_item(n, st[2][0] + x * math.cos(a) - y * math.sin(a) - cx,
                            st[2][1] + x * math.sin(a) + y * math.cos(a) - cy)
            new.append(n)
        for n in new:
            if n.parent in ids:
                n.parent = ids[n.parent]
            elif n.parent and n.parent not in src and n.mode != "stack":
                n.parent, n.mode = "", "solid"
            out.append(n.id)
    return {"message": f"{len(steps) * len(its)} copies added", "select": out}


def _units(s, its):
    """Groups move as one body: [(box, [items])]."""
    g = {}
    for i in its:
        g.setdefault(i.group or i.id, []).append(i)
    return [(SG.bbox([q for i in v for q in i.footprint()]), v) for v in g.values()]


def _shift(units, moves):
    for (_, v), (dx, dy) in zip(units, moves):
        for i in v:
            K.move_item(i, dx, dy)


@op("align", "Align")
def _align(s, its, p, sel):
    u = _units(s, its)
    if len(u) < 2:
        raise ValueError("Select two or more items to align.")
    _shift(u, GO.align_moves([b for b, _ in u], p.get("how", "left")))
    return {"message": f"{len(u)} items aligned", "select": [i.id for i in its]}


@op("distribute", "Distribute")
def _distribute(s, its, p, sel):
    u = _units(s, its)
    _shift(u, GO.distribute_moves([b for b, _ in u], p.get("axis", "x")))
    return {"message": f"{len(u)} items spaced evenly", "select": [i.id for i in its]}


# ============================================================================ boolean cuts
def cut_item(s, it, regs, z0=None, z1=None) -> list:
    """Subtract a solid (plan regions, z0..z1; None = through) from an item. Full height -> openings / smaller
    outline; part of the height (door, window, louver) -> the remaining pieces above and below, in one group."""
    if it.mode == "hole":
        raise ValueError("This is an opening itself.")
    as_prism(it)
    a, b = it.zrange()
    lo, hi = max(a, a if z0 is None else z0), min(b, b if z1 is None else z1)
    A = [(it.pts, it.holes)]
    inter = GO.boolean(A, regs, "intersection") if hi - lo > 1e-6 else []
    if not inter:
        return []
    out = [(r, a, b) for r in GO.boolean(A, regs, "difference")]
    if lo - a > K.MIN_SIZE_M:
        out += [(r, a, lo) for r in inter]
    if b - hi > K.MIN_SIZE_M:
        out += [(r, hi, b) for r in inter]
    if not out:
        s.items.remove(it)
        return [None]
    made, last = [], it
    group = it.group or (next_group(s) if len(out) > 1 else "")
    base = copy.copy(it)
    for k, (r, p, q) in enumerate(out):
        n = it if k == 0 else copy.copy(base)
        if k:
            n.id = K._next_id({i.id for i in s.items}, it.id + "-")
            n.name = f"{base.name}-{k + 1}"
            s.items.insert(s.items.index(last) + 1, n)
        set_region(n, r)
        n.group = group
        if p > a + 1e-9 and n.mode != "solid":
            n.parent, n.mode = "", "solid"
        n.z0, n.z1 = _r(p), _r(q)
        made.append(n)
        last = n
    return made


def _z(p, k):
    return None if p.get(k) in (None, "") else float(p[k])


@op("cut", "Cut an opening")
def _cut(s, its, p, sel):
    ring = GO.flatten(p["ctrl"], True) if p.get("ctrl") else p.get("ring")
    if not ring or len(ring) < 3:
        raise ValueError("Draw the shape of the opening first.")
    regs = [(GO.ccw(ring), [])]
    made = [n for it in its if it.kind in ("prism", "vcyl") for n in cut_item(s, it, regs, _z(p, "z0"), _z(p, "z1"))]
    if not made:
        raise ValueError("The opening does not touch the selected surface at that height.")
    return {"message": "Opening cut"}


@op("subtract", "Subtract (use items as cutters)")
def _subtract(s, its, p, sel):
    """The items named in ``tools`` are cut out of the others and removed (keep=1 keeps them)."""
    tid = set(p.get("tools") or [its[-1].id])
    tools = [i for i in s.items if i.id in tid]
    base = [i for i in its if i.id not in tid]
    if not base or not tools:
        raise ValueError("Select the surface to cut first, then the item that cuts it.")
    n = 0
    for t in tools:
        rg = [(t.pts, t.holes)] if t.kind == "prism" else [(t.footprint(), [])]
        a, b = t.zrange()
        full = p.get("through") in (True, 1, "1")
        for it in [i for i in s.items if i.id in {q.id for q in base}]:
            n += bool(cut_item(s, it, rg, None if full else a, None if full else b))
        if not p.get("keep"):
            s.items.remove(t)
    if not n:
        raise ValueError("The items do not overlap.")
    return {"message": f"{len(tools)} item(s) subtracted"}


@op("opening", "Door / window / louver")
def _opening(s, its, p, sel):
    """Opening in a wall at the click: width w along the wall, from ``sill`` to ``head`` above its bottom."""
    it = as_prism(one(its, "prism"))
    x, y = at_of(p)
    w, sill = float(p.get("w") or 1.0), float(p.get("sill") or 0)
    a, b = it.zrange()
    head = _z(p, "head")
    head = b - a if head is None else head
    if not w > 0 or not head > sill:
        raise ValueError("Width and height of the opening must be above 0.")
    P = it.pts
    d, _, i, foot = GO.nearest(P, True, x, y)
    # the wall face: the longest side near the click, so a click close to an end still follows the wall
    sides = [(math.dist(P[k], P[(k + 1) % len(P)]), k) for k in range(len(P))
             if SG._seg_dist(x, y, *P[k], *P[(k + 1) % len(P)])[0] <= d + 0.6 * w]
    k = max(sides)[1] if sides else i
    ang = math.atan2(P[(k + 1) % len(P)][1] - P[k][1], P[(k + 1) % len(P)][0] - P[k][0])
    q = (x, y) if SG.pip(x, y, P) else foot
    # across the wall through the click, measured at the middle of the thickness
    t = GO.thickness_at(P, q[0], q[1], ang + math.pi / 2)
    if not t:
        raise ValueError("Click on the wall.")
    ux, uy, e = math.cos(ang), math.sin(ang), 0.002
    n0, n1 = t[0] - e, t[1] + e
    if t[1] - t[0] < 1e-4:     # exactly on the face: look inwards
        t = GO.thickness_at(P, q[0] - uy * 1e-3, q[1] + ux * 1e-3, ang + math.pi / 2) or (0, 0)
        if t[1] - t[0] < 1e-3:
            t = GO.thickness_at(P, q[0] + uy * 1e-3, q[1] - ux * 1e-3, ang + math.pi / 2) or (0, 0)
            n0, n1 = t[0] - 1e-3 - e, t[1] - 1e-3 + e
        else:
            n0, n1 = t[0] + 1e-3 - e, t[1] + 1e-3 + e
    ring = [(q[0] + ux * u - uy * v, q[1] + uy * u + ux * v) for u, v in
            ((-w / 2, n0), (w / 2, n0), (w / 2, n1), (-w / 2, n1))]
    if not cut_item(s, it, [(GO.ccw(ring), [])], a + sill, a + head):
        raise ValueError("The opening does not touch the wall.")
    return {"message": f"Opening {w:g} x {min(head, b - a) - sill:g} m in {it.id}, {n1 - n0 - 2 * e:.2f} m wall"}


@op("fill", "Close openings")
def _fill(s, its, p, sel):
    n = 0
    for it in its:
        h = p.get("hole")
        n += len(it.holes) if h is None else 1
        it.holes = [] if h is None else [q for k, q in enumerate(it.holes) if k != int(h)]
    if not n:
        raise ValueError("There is no opening to close.")
    return {"message": f"{n} opening(s) closed"}


@op("split", "Split by a line")
def _split(s, its, p, sel):
    it = as_prism(one(its, "prism", "vcyl"))
    path = [tuple(map(float, q)) for q in p.get("path") or []]
    if len(path) < 2:
        raise ValueError("Click the points of the cut line.")
    x0, y0, x1, y1 = SG.bbox(it.pts)
    far = (math.hypot(x1 - x0, y1 - y0) + max(math.dist(q, (x0, y0)) for q in path)) * 2 + 1
    for a, b in ((1, 0), (-2, -1)):     # the ends run on across the surface
        u, v = path[a], path[b]
        L = math.dist(u, v)
        if L < 1e-9:
            raise ValueError("The cut line has no length.")
        path[b] = (v[0] + (v[0] - u[0]) / L * far, v[1] + (v[1] - u[1]) / L * far)
    regs = GO.split_region(it.pts, it.holes, [(path, False)])
    if len(regs) < 2:
        raise ValueError("The cut line does not cross this surface.")
    return {"message": f"Split into {len(regs)}", "select": [q.id for q in K.split_item(s, it, regs)]}


# ============================================================================ outline editing
@op("flip", "Reverse direction")
def _flip(s, its, p, sel):
    n = 0
    for it in its:
        if it.kind == "prism" or it.kind == "ref":
            c = GO.reverse(ctrl_of(it), it.kind == "prism" or it.closed)
            if it.kind == "prism":
                it.pts = [list(q) for q in it.pts][::-1]
                it.ctrl = c if it.ctrl else []
            elif it.ctrl:
                set_ctrl(it, c)
            else:
                it.path = it.path[::-1]
        elif it.kind == "run":
            it.path = it.path[::-1]
        elif it.kind == "pipe":
            it.x1, it.y1, it.x2, it.y2 = it.x2, it.y2, it.x1, it.y1
        else:
            continue
        n += 1
    if not n:
        raise ValueError("Nothing here has a direction.")
    return {"message": f"{n} item(s) reversed", "select": [i.id for i in its]}


@op("close", "Close the line")
def _close(s, its, p, sel):
    for it in its:
        if it.kind == "ref" and not it.closed and len(it.path) > 2:
            P = [tuple(q) for q in it.path]
            set_line(it, P[:-1] if math.dist(P[0][:2], P[-1][:2]) < WORLD["coincident"] else P, True)
        elif it.kind == "run" and len(it.path) > 2 and math.dist(it.path[0], it.path[-1]) > WORLD["coincident"]:
            it.path = [list(q) for q in it.path] + [list(it.path[0])]
        else:
            raise ValueError("Only an open line or pipe with three or more points can be closed.")
    return {"message": "Closed"}


@op("open", "Open the line")
def _open(s, its, p, sel):
    for it in its:
        if it.kind != "ref" or not it.closed:
            raise ValueError("Only a closed construction line can be opened. A surface: use Explode.")
        P = [tuple(q) for q in it.path]
        i = GO.nearest(P, True, *at_of(p))[2] if p.get("at") else len(P) - 1
        set_line(it, P[i + 1:] + P[:i + 1], False)      # the side under the click is taken out
    return {"message": "Opened"}


@op("explode", "Explode")
def _explode(s, its, p, sel):
    """Group -> its members; surface -> its outlines as lines; pipe / line -> its single legs."""
    if any(i.group for i in its):
        g = {i.group for i in its if i.group}
        for i in s.items:
            if i.group in g:
                i.group = ""
        return {"message": f"{len(g)} group(s) taken apart", "select": [i.id for i in its]}
    out = []
    for it in its:
        if it.kind == "prism":
            z, rings, ctrl = it.z0, [it.pts, *it.holes], it.ctrl
            for c in s.items:
                if c.parent == it.id:
                    c.parent, c.mode = "", "solid"
            for k, r in enumerate(rings):
                n = it if k == 0 else clone(s, it)
                n.kind, n.cls, n.pts, n.holes, n.outline, n.closures, n.ctrl = "ref", "reference", [], [], [], [], []
                n.parent, n.mode, n.occlude, n.closed, n.z = "", "solid", False, True, z
                n.path = [[q[0], q[1], z] for q in r]
                if k == 0 and ctrl:
                    n.ctrl = ctrl
                out.append(n)
        elif it.kind in ("run", "ref"):
            P, closed = line_of(it)
            if closed:
                P = P + [P[0]]
            if len(P) < 3:
                out.append(it)
                continue
            for k, (a, b) in enumerate(zip(P, P[1:])):
                n = it if k == 0 else clone(s, it, after=out[-1])
                n.closed = False
                set_line(n, [a, b])
                out.append(n)
    if not out:
        raise ValueError("There is nothing to take apart.")
    return {"message": f"{len(out)} parts", "select": [i.id for i in out]}


def _ring(it, p):
    """(ctrl, setter) of the outline, or of one opening when params has 'hole'."""
    if p.get("hole") is not None:
        h = int(p["hole"])

        def put(c):
            P = [[_r(q[0]), _r(q[1])] for q in GO.flatten(c, True)]
            if len(P) < 3 or SG.self_crossing(P) or not SG.inside_poly(P, it.pts):
                raise ValueError("The opening must stay a clean shape inside the outline.")
            it.holes = [P if k == h else q for k, q in enumerate(it.holes)]
        return [[*q, 0.0] for q in it.holes[h]], put
    if it.kind in ("run",):
        def put(c):
            raise ValueError("Pipes have straight legs here; use Fillet for a bend.")
        return [[q[0], q[1], 0.0] for q in it.path], put
    if it.kind not in ("prism", "ref"):
        raise ValueError("This item has no corners to edit.")
    return ctrl_of(it), lambda c: set_ctrl(it, c)


@op("vertex_set", "Exact corner position")
def _vset(s, its, p, sel):
    it, i = one(its), int(p["i"])
    x, y = float(p["x"]), float(p["y"])
    if it.kind == "run":
        P = [list(q) for q in it.path]
        z = P[i][2] if p.get("z") in (None, "") else float(p["z"])
        old = P[i][:2]
        for q in P:         # the ends of a riser move together
            if math.dist(q[:2], old) < 1e-6:
                q[0], q[1] = _r(x), _r(y)
        P[i][2] = _r(z)
        it.path = P
        return {}
    c, put = _ring(it, p)
    c[i][0], c[i][1] = x, y
    put(c)
    return {}


@op("vertex_add", "Add a corner")
def _vadd(s, its, p, sel):
    it, i = one(its), int(p["i"])
    x, y = at_of(p)
    if it.kind == "run":
        P = [tuple(q) for q in it.path]
        t = SG._seg_dist(x, y, *P[i][:2], *P[i + 1][:2])[2]
        it.path = [list(q) for q in P[:i + 1]] + [[_r(x), _r(y), _r(P[i][2] + t * (P[i + 1][2] - P[i][2]))]] + \
            [list(q) for q in P[i + 1:]]
        return {}
    c, put = _ring(it, p)
    a, b = c[i], c[(i + 1) % len(c)]
    if a[2]:       # on an arc: the two halves stay on it
        cx, cy, r, t0, sw = GO.arc_of(a, b, a[2])
        t = math.atan2(y - cy, x - cx) - t0
        t = (t % (2 * math.pi)) if sw > 0 else -((-t) % (2 * math.pi))
        f = min(0.98, max(0.02, t / sw)) if 0 < t / sw < 1 else 0.5
        n = [cx + r * math.cos(t0 + sw * f), cy + r * math.sin(t0 + sw * f), math.tan(sw * (1 - f) / 4)]
        c = c[:i] + [[a[0], a[1], math.tan(sw * f / 4)], n] + c[i + 1:]
    else:
        c = c[:i + 1] + [[x, y, 0.0]] + c[i + 1:]
    put(c)
    return {}


@op("vertex_del", "Delete a corner")
def _vdel(s, its, p, sel):
    it, i = one(its), int(p["i"])
    if it.kind == "run":
        if len(it.path) < 3:
            raise ValueError("A pipe needs two points.")
        it.path = [list(q) for k, q in enumerate(it.path) if k != i]
        return {}
    c, put = _ring(it, p)
    if len(c) <= (2 if it.kind == "ref" and not it.closed else 3) and not GO.has_arcs(c):
        raise ValueError("Too few corners are left.")
    c[i - 1][2] = 0.0
    put(c[:i] + c[i + 1:])
    return {}


@op("edge_arc", "Side to arc")
def _earc(s, its, p, sel):
    """Side i becomes an arc: through a point, or with a given radius / bulge (default: a half circle outwards)."""
    it, i = one(its), int(p["i"])
    c, put = _ring(it, p)
    a, b = c[i], c[(i + 1) % len(c)]
    if p.get("through"):
        c[i][2] = GO.bulge_3pt(a, b, at_of(p, "through"))
    elif p.get("r"):
        r, L = float(p["r"]), math.dist(a[:2], b[:2])
        if abs(r) < L / 2 - 1e-9:
            raise ValueError(f"The radius must be at least {L / 2:.3f} m.")
        c[i][2] = math.copysign(math.tan(math.asin(min(1.0, L / 2 / abs(r))) / 2), r)
    else:
        c[i][2] = float(p.get("bulge") or 0.5)
    put(c)
    return {}


@op("edge_line", "Arc to straight side")
def _eline(s, its, p, sel):
    it = one(its)
    c, put = _ring(it, p)
    c[int(p["i"])][2] = 0.0
    put(c)
    return {}


@op("simplify", "Simplify the outline")
def _simplify(s, its, p, sel):
    tol, n = float(p.get("tol") or WORLD["simplify"]), 0
    for it in its:
        if it.ctrl:
            continue
        if it.kind == "prism":
            Q = GO.douglas_peucker(it.pts, tol, True)
            n += len(it.pts) - len(Q)
            H = [GO.douglas_peucker(h, tol, True) for h in it.holes]
            n += sum(len(a) - len(b) for a, b in zip(it.holes, H))
            if Q != [tuple(q) for q in it.pts]:
                set_ctrl(it, [[*q, 0.0] for q in Q])
            it.holes = [[list(q) for q in h] for h in H]
        elif it.kind in ("ref", "run") and len({q[2] for q in it.path}) == 1:
            P, closed = line_of(it)
            Q = GO.douglas_peucker(P, tol, closed)
            n += len(P) - len(Q)
            set_line(it, Q, closed)
    return {"message": f"{n} redundant point(s) removed", "select": [i.id for i in its]}


def catalog() -> list:
    return [{"op": k, "label": v[0]} for k, v in OPS.items()]
