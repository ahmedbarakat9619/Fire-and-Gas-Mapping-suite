"""The automatic pick: one click (or one outline) -> the finished item with its class, size, direction and level.

The answers have the form of ``geo_api`` commands; ``preview`` changes nothing.
"""
from __future__ import annotations

from ..core import asset_library as AL
from ..core import assets as AS
from ..core import cad_convert as K
from ..core import levels as LV
from ..core import pipe_data as PD

from ..core import smart as SM
from ..core import trace_ops as TO
from ..core.type_registry import REGISTRY
from . import lib_api as LA

PRE = {"building": "BLD", "equipment": "EQ", "structure": "ST", "slab": "SL", "pit": "PIT", "roof": "RF", "custom": "CU", "vessel": "VS", "pipe": "P"}


def _r(v):
    return round(float(v), 4)


def _num(d, k):
    v = d.get(k)
    return None if v in (None, "") else float(v)


def _name(s, it, pre):
    used, n = {i.id for i in s.items}, 1
    while f"{pre}{n:03d}" in used:
        n += 1
    it.id = f"{pre}{n:03d}"
    it.name = f"{it.id} {it.nps}".strip() if it.kind == "run" else it.id


def pipe_item(s, r, d):
    """A traced pipe as an item: (item, message). Its level: the drawing, the thing it touches, the typed value."""
    od, nps = K.P._match_od(r["od"])
    od, nps = od or r["od"], nps or f"OD {r['od'] * 1000:.0f} mm"
    path, why = None, ""
    if d.get("levels", True):
        path = LV.of_path(LV.of_session(s), r["path"], r["od"], (float(d["x"]), float(d["y"])), s.items)
        why = "from the drawing"
    if not path:
        z, near, w = _cl(s, r["path"], od, d)
        path, why = [[p[0], p[1], z] for p in r["path"]], f"{w} {near}" if near else "as typed"
    it = K.Item(id="", kind="run", cls="pipe", name="", layer=r.get("layer") or "(traced)", od=_r(od), nps=nps, z=_r(path[0][2]), src="trace",
                path=[[_r(q[0]), _r(q[1]), _r(q[2])] for q in path], note=f"traced: edges {r['od'] * 1000:.0f} mm apart, {len(r['gaps'])} fitting gap(s)")
    b = _num(d, "bend")
    it.bend = _r(b * od) if b else 0.0
    _name(s, it, "P")
    lv = {round(q[2], 2) for q in path}
    return it, f"{it.id}: {nps} pipe · {K.SH.path_length(path):.2f} m · CL {min(lv):.2f}{f' to {max(lv):.2f}' if len(lv) > 1 else ''} m {why}"


def _cl(s, path, od, d):
    """Centre-line level of a pipe: what it touches, unless the engineer typed a level just for it (``cl_fixed``)."""
    cl = _num(d, "cl")
    cl = s.d().pipe_cl_z if cl is None else cl
    return (cl, "", "") if d.get("cl_fixed") else SM.pipe_level(s.items, path, od, cl)


def _area(s, q, d):
    """An outline as an item: (item, message)."""
    pts, circ, layer = q.get("pts") or [], q.get("circle"), q.get("layer") or ""
    c = {"cls": d["cls"], "h": None, "type": "", "why": ""} if d.get("cls") else SM.class_of(s, pts, layer, circ)
    h, z0 = _num(d, "h"), _num(d, "z0")
    height = h if h and h > 0 else c["h"] or SM.default_h(s.d(), c["cls"])
    if c["type"]:
        t = REGISTRY.get(c["type"])
        g = {"circle": circ} if circ else {"pts": pts, "closed": True}
        try:
            at, p = AL._fit(t, g, REGISTRY.clean(c["type"], {**c.get("params", {}), **({"H": h} if h else {})}))
            if at.get("rot") is not None and abs(at["rot"] - 90 * round(at["rot"] / 90)) < .25:
                at["rot"] = 90.0 * round(at["rot"] / 90)
            it = AS.create(c["type"], p, z=z0 or 0.0, **at)[0]
        except ValueError:
            it = None
        if it is not None:
            LA.adopt(s, [it])
            it.layer, it.src = layer or it.layer, "pick"
            if d.get("stack", True) and z0 is None:
                _stand(s, it)
            return it, f"{it.name} · {c['why']}"
    z = z0 if z0 is not None else -height if c["cls"] == "pit" else 0.0
    if circ:
        it = K.Item(id="", kind="vcyl", cls=c["cls"], name="", x=_r(circ[0]), y=_r(circ[1]), r=_r(circ[2]))
    else:
        it = K.Item(id="", kind="prism", cls=c["cls"], name="", pts=[[_r(p[0]), _r(p[1])] for p in pts],
                    holes=[[[_r(p[0]), _r(p[1])] for p in ring] for ring in q.get("holes") or []], closures=q.get("closures") or [], ctrl=d.get("ctrl") or [])
    it.z0, it.z1, it.layer, it.src = _r(z), _r(z + height), layer or "(traced)", d.get("src") or "pick"
    n = len(it.closures or [])
    it.note = (f"{n} gap(s) closed; " if n else "") + it.src
    _name(s, it, PRE.get(it.cls, "SF"))
    if d.get("stack", True):
        _stand(s, it)
    return it, f"{it.id} · {it.cls}{f' ({c_why})' if (c_why := c['why']) else ''}"


def _stand(s, it):
    """On top of the surface that carries it, at any level the surface has; a pit becomes a hole in it."""
    p = SM.support(s.items, it.footprint(), -1e9 if it.cls != "pit" else it.z0)
    if p is not None and p.z1 > -1e-6 + min(0.0, it.zrange()[0]):
        it.parent, it.mode = p.id, "hole" if it.cls == "pit" and it.kind == "prism" else "stack"


def _found(st, d):
    """([items], [leak points], message, id of an item that is already there)"""
    s = st.s
    if d.get("pts") or d.get("circle"):
        q = {"kind": "area", "pts": d.get("pts") or K.SH.circle_pts(*d["circle"], 48), "circle": d.get("circle"), "holes": d.get("holes"),
             "closures": d.get("closures"), "layer": d.get("layer") or SM.layer_of(s, d.get("pts") or K.SH.circle_pts(*d["circle"], 48))}
    else:
        x, y, r = float(d["x"]), float(d["y"]), float(d.get("r") or .05)
        face = TO.auto_trace(st.trace_graph(), x, y, d.get("policy", "inner"), bool(d.get("holes")), r, d.get("max_gap"))["face"]
        q = SM.read(s, st.trace_graph(purpose="snap"), face, x, y, r)
    if q["kind"] == "pipe":
        it, msg = pipe_item(s, q, d)
        same = SM.same_pipe(s.items, it.path, it.od)
        if same:
            return [], [], "", same
        return [it], [(g["x"], g["y"], LV.z_at(it.path, g["x"], g["y"]), "fitting", f"fitting gap {g['length']} m on {it.id} (valve / flange?)") for g in q["gaps"]], msg, ""
    if q["kind"] == "riser":
        z, near, w = _cl(s, [(q["x"], q["y"])], q["od"], d)
        for it in s.items:
            if it.kind == "run" and len(it.path) == 2 and it.cls == "pipe" and abs(it.path[0][0] - q["x"]) + abs(it.path[0][1] - q["y"]) < .02 and it.path[0][:2] == it.path[1][:2]:
                return [], [], "", it.id
        under = SM.support(s.items, K.SH.circle_pts(q["x"], q["y"], q["od"] / 2, 12), 0.0)
        z0 = under.z1 if under is not None and under.z1 < z else 0.0 if z > .05 else z - 1.0
        it = K.Item(id="", kind="run", cls="pipe", name="", layer=q["layer"], od=_r(q["od"]), nps=PD.nps(PD.dn_of_od(q["od"])), z=_r(z0), src="riser",
                    path=[[_r(q["x"]), _r(q["y"]), _r(z0)], [_r(q["x"]), _r(q["y"]), _r(z)]])
        _name(s, it, "P")
        return [it], [], f"{it.id}: vertical {it.nps} pipe, Z {z0:.2f} to {z:.2f} m" + (f" ({w} {near})" if near else ""), ""
    if q["kind"] == "part":
        for it in s.items:
            if it.asset == q["type"] and not it.candidate and abs(it.x - q["x"]) + abs(it.y - q["y"]) < .05:
                return [], [], "", it.id
        made, lk, _z, msg = LA._place(st, {"type": q["type"], "x": q["x"], "y": q["y"], "rot": q["rot"], "params": q["params"],
                                           "z": _num(d, "cl") if _num(d, "cl") is not None else s.d().pipe_cl_z, "fixed_z": d.get("cl_fixed")})
        made[0].src, made[0].layer = "pick", q["layer"] or made[0].layer
        return made, [], f"{made[0].name} · {q['why']}{msg[len(made[0].name):]}", ""
    if q["kind"] == "area":
        it, msg = _area(s, q, d)
        A = abs(K.SG.area([p[:2] for p in it.footprint()]))
        for o in s.items:
            if o.kind == it.kind and not o.candidate and o.asset == it.asset and A > 0:
                a, b = o.footprint(), it.footprint()
                if abs(abs(K.SG.area([p[:2] for p in a])) - A) <= .002 * A + 1e-6 and abs(min(p[0] for p in a) - min(p[0] for p in b)) < 1e-3 and \
                        abs(min(p[1] for p in a) - min(p[1] for p in b)) < 1e-3:
                    return [], [], "", o.id
        return [it], [], msg, ""
    raise ValueError("No closed area or pipe here.")


def _pick(st, d):
    s = st.s
    made, lk, msg, same = _found(st, d)
    if same:
        if d.get("preview"):
            return {**LA._answer(st, [], message=f"already in the model: {same}"), "same": same}
        return {**LA._answer(st, [], select=[same]), "same": same}
    old = s.items
    s.items = old + made
    K.resolve_relations(s)
    if made[0].cls != "pipe" or made[0].kind != "run":
        z0, z1 = made[0].zrange()
        msg += f" · Z {z0:.2f} to {z1:.2f} m" + (f" on {made[0].parent}" if made[0].parent else "")
    if d.get("preview"):
        try:
            return LA._answer(st, made, message=msg)
        finally:
            s.items = old
    if lk and d.get("gapleaks", True):
        k = LA.new_leaks(s, lk)
        s.leaks = s.leaks + k
        msg += f" · {len(k)} leak proposal(s) at valves / flanges"
    return LA._answer(st, made, message=msg, leaks=bool(lk))


def _level(st, d):
    """Centre-line level for a pipe that starts at / runs along ``path``."""
    z, near, why = _cl(st.s, d["path"], float(d["od"]), d)
    return {"z": z, "from": near, "why": why}


ROUTES = {"/api/smart/pick": _pick, "/api/smart/level": _level}
CHANGES = {"/api/smart/pick"}
