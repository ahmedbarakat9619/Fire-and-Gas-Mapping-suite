"""The fluids of the study and their process data, chosen once at the start and used everywhere.

``Project.streams[0]`` is the main one. Every equipment item, pipe, valve and leak source follows it on its own; another
stream of the same site (fuel gas, condensate, flare ...) is chosen only where it is different. An equipment item keeps the
values that were typed on it (``Equipment.own``) and takes the rest from its stream.
"""
from __future__ import annotations

from collections import Counter

from . import fluids as F
from .model import Equipment, Project, Stream

FIELDS = ("fluid", "pressure_psig", "temp_c", "flash_point_c", "nbp_c", "h2s_ppm", "tox_gas")
PIPING = "auto: pipes of the zone"        # notes of the equipment rows made here


def main(p: Project) -> Stream | None:
    return p.streams[0] if p.streams else None


def get(p: Project, key: str | None) -> Stream | None:
    """The stream with this id or name; the main one for "" and for a stream that is gone."""
    return next((s for s in p.streams if key and key in (s.id, s.name)), main(p))


def of(fluid: str, project: Project | None = None, **kw) -> Stream:
    """A stream of this fluid with its typical flash and boiling points."""
    fp, nbp = F.FP_NBP.get(fluid, (None, None))
    return Stream(**{"name": fluid, "fluid": fluid, "flash_point_c": fp, "nbp_c": nbp, **kw})


def set_main(p: Project, s: Stream) -> Stream:
    if p.streams:
        s.id = p.streams[0].id
        p.streams[0] = s
    else:
        p.streams.append(s)
    return s


def follow(e: Equipment, s: Stream | None, key: str = ""):
    """The item follows the stream from now on; what it holds that is different stays its own."""
    e.stream = key
    e.own = [f for f in FIELDS if s is not None and getattr(e, f) != getattr(s, f) and
             not (f in ("flash_point_c", "nbp_c") and getattr(e, f) is None and e.fluid == s.fluid)
             and not (f == "tox_gas" and not e.h2s_ppm)]


def split(p: Project, items) -> list:
    """Items whose own text names another fluid (lean amine, condensate ...) get a stream of that fluid, so that its pressure, temperature
    and H2S are typed once. One made before is used again. Returns the new streams."""
    s0, new = main(p), []
    todo = [e for e in items if e.stream == "" and "fluid" in e.own]
    for fluid in dict.fromkeys(e.fluid for e in todo):
        mine = [e for e in todo if e.fluid == fluid]
        s = next((q for q in p.streams[1:] if q.fluid == fluid), None)
        if s is None:
            if len(mine) < 2 and fluid not in F.SOUR:
                continue
            e = next((e for e in mine if "pressure_psig" not in e.own), mine[0])
            s = of(fluid, p, **{f: getattr(e, f) for f in ("temp_c", "h2s_ppm", "tox_gas")}, pressure_psig=s0.pressure_psig if s0 is not None else 0.0)
            p.streams.append(s)
            new.append(s)
        for e in mine:
            follow(e, s, s.id)
    return new


def infer(p: Project):
    """A study from before the streams: the most common process data become the main stream."""
    if p.streams or not p.equipment:
        return
    n = Counter(tuple(getattr(e, f) for f in FIELDS) for e in p.equipment)
    best = n.most_common(1)[0][0]
    p.streams = [Stream(name=best[0], **dict(zip(FIELDS, best)))]
    for e in p.equipment:
        if e.stream is None and tuple(getattr(e, f) for f in FIELDS) == best:
            e.stream = ""


def apply(p: Project) -> bool:
    """Write the values of the streams into everything that follows them. True when something changed."""
    ch = False
    for e in p.equipment:
        s = get(p, e.stream) if e.stream is not None else None
        if s is None or not s.fluid:
            continue
        for f in FIELDS:
            v = getattr(s, f)
            if f not in e.own and getattr(e, f) != v:
                setattr(e, f, v)
                ch = True
    for q in p.fittings + p.leak_sources:         # a joint on a pipe with another fluid holds that fluid ("auto:...")
        if not q.stream or q.stream.startswith("auto:"):
            k = _host(p, q)
            new = "auto:" + k if k else ""
            if new != q.stream:
                if hasattr(q, "fluid") and (q.stream or not q.fluid):
                    q.fluid = get(p, k).fluid if k else ""
                q.stream, ch = new, True
        s = get(p, q.stream.split(":")[-1]) if q.stream and hasattr(q, "fluid") else None
        if s is not None and s.fluid and q.fluid != s.fluid:
            q.fluid, ch = s.fluid, True
    return ch


def _host(p: Project, q) -> str:
    """Stream of the pipe (or, for a leak, the valve) the item sits on, "" = the main one."""
    if hasattr(q, "confirmed"):
        for f in p.fittings:
            if f.include and f.stream and abs(f.x - q.x) <= f.lx / 2 + .05 and abs(f.y - q.y) <= f.ly / 2 + .05:
                return f.stream.split(":")[-1]
    best, bd = "", None
    for r in p.pipe_runs:
        if not r.include:
            continue
        dx, dy = r.x2 - r.x1, r.y2 - r.y1
        t = min(max(((q.x - r.x1) * dx + (q.y - r.y1) * dy) / (dx * dx + dy * dy or 1e-9), 0), 1)
        d = ((r.x1 + t * dx - q.x) ** 2 + (r.y1 + t * dy - q.y) ** 2) ** .5
        if d <= r.od / 2 + .1 and (bd is None or d < bd):
            best, bd = r.stream, d
    return best if any(s.id == best for s in p.streams[1:]) else ""


def _clip(r, z):
    """Part of the pipe leg inside the zone (plan): [x1, y1, x2, y2] or None."""
    t0, t1, dx, dy = 0.0, 1.0, r.x2 - r.x1, r.y2 - r.y1
    for d, lo, hi in ((dx, z.x0 - r.x1, z.x1 - r.x1), (dy, z.y0 - r.y1, z.y1 - r.y1)):
        if abs(d) < 1e-9:
            if lo > 0 or hi < 0:
                return None
            continue
        a, b = sorted((lo / d, hi / d))
        t0, t1 = max(t0, a), min(t1, b)
    if t1 < t0 or (t1 - t0) * (dx * dx + dy * dy) ** .5 < .05 and (dx or dy):
        return None
    return r.x1 + t0 * dx, r.y1 + t0 * dy, r.x1 + t1 * dx, r.y1 + t1 * dy


def piping(p: Project) -> bool:
    """One equipment row per zone and stream for the pipes that run in the zone, so that a zone with pipes is ranked without
    typing anything. The rows follow the pipes; one that the engineer deletes stays deleted. True when something changed."""
    st = p.d3d_settings
    if st.get("auto_piping") is False or any(e.notes.startswith("auto from CAD: piping footprint") for e in p.equipment):
        return False
    s0 = main(p)
    known, ch, want = dict(st.get("piping") or {}), False, {}
    if s0 is not None and s0.fluid:
        for r in p.pipe_runs:
            if not r.include:
                continue
            s = get(p, r.stream)
            done = []
            for z in p.zones:
                rect = (z.x0, z.y0, z.x1, z.y1)
                if any(max(rect[0], q[0]) < min(rect[2], q[2]) and max(rect[1], q[1]) < min(rect[3], q[3]) for q in done):
                    continue            # zones of the other hazards over the same plot find the row by its place
                c = _clip(r, z)
                if c is None:
                    continue
                done.append(rect)
                o, w = r.od / 2, want.setdefault(f"{z.id}|{'' if s is s0 else s.id}", [z, s, 1e9, 1e9, -1e9, -1e9, 1e9, -1e9])
                w[2], w[3] = min(w[2], c[0] - o, c[2] - o), min(w[3], c[1] - o, c[3] - o)
                w[4], w[5] = max(w[4], c[0] + o, c[2] + o), max(w[5], c[1] + o, c[3] + o)
                w[6], w[7] = min(w[6], r.z1 - o, r.z2 - o), max(w[7], r.z1 + o, r.z2 + o)
    rows = {e.id: e for e in p.equipment if e.notes == PIPING}
    for k, (z, s, x0, y0, x1, y1, z0, z1) in want.items():
        was = known.get(k)
        e = rows.pop(was["id"], None) if was else None
        if was and e is None:
            continue                    # deleted by the engineer
        joint = any(f.include and x0 - .2 <= f.x <= x1 + .2 and y0 - .2 <= f.y <= y1 + .2 for f in p.fittings) or \
            any(q.confirmed and x0 - .2 <= q.x <= x1 + .2 and y0 - .2 <= q.y <= y1 + .2 for q in p.leak_sources)
        typ = "Piping manifold" if joint else "Single welded pipe segment"
        if e is None:
            n, tags = 1, {q.tag for q in p.equipment}
            while (tag := "PIPING" + (f"-{n}" if n > 1 else "")) in tags:
                n += 1
            e = Equipment(tag=tag, zone_id=z.id, eq_type=typ, solid=False, notes=PIPING, stream="" if s is s0 else s.id, own=[])
            for f in FIELDS:
                setattr(e, f, getattr(s, f))
            p.equipment.append(e)
            ch = True
        x0, x1 = max(x0, z.x0), max(min(x1, z.x1), max(x0, z.x0) + .1)
        y0, y1 = max(y0, z.y0), max(min(y1, z.y1), max(y0, z.y0) + .1)
        vals = {"x": round(x0, 2), "y": round(y0, 2), "length": round(x1 - x0, 2), "width": round(y1 - y0, 2), "elevation": round(z0, 2),
                "height": round(z1 - z0, 2)}
        box, had = list(vals.values()), (was or {}).get("box")
        # a size that the engineer changed stays: it is no longer the one written here the last time
        vals = {f: v for i, (f, v) in enumerate(vals.items()) if had is None or getattr(e, f) == had[i]}
        if was is None or e.eq_type == was["type"]:
            vals["eq_type"] = typ
        for f, v in vals.items():
            if getattr(e, f) != v:
                setattr(e, f, v)
                ch = True
        known[k] = {"id": e.id, "type": typ if "eq_type" in vals else was["type"], "box": box}
    for e in rows.values():             # no pipe of that stream in the zone any more
        p.equipment.remove(e)
        ch = True
        known = {k: v for k, v in known.items() if v["id"] != e.id}
    if known != (st.get("piping") or {}):
        st["piping"], ch = known, True
    return ch


def home(p: Project) -> bool:
    """Equipment without a zone belongs to the zone it stands in. True when something changed."""
    ch, ids = False, {z.id for z in p.zones}
    for e in p.equipment:
        if e.zone_id not in ids:
            x, y = e.x + e.length / 2, e.y + e.width / 2
            z = next((z for z in p.zones if z.x0 <= x <= z.x1 and z.y0 <= y <= z.y1), None)
            if z is not None:
                e.zone_id, ch = z.id, True
    return ch


def loose(p: Project) -> tuple:
    """(equipment, pipe legs) that no zone holds: the study does not see them."""
    ids = {z.id for z in p.zones}
    return [e for e in p.equipment if e.zone_id not in ids], [r for r in p.pipe_runs if r.include and not any(_clip(r, z) for z in p.zones)]


def update(p: Project) -> bool:
    a = apply(p)
    b = home(p)
    return piping(p) or a or b
