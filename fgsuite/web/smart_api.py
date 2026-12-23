"""The automatic pick: one click (or one outline) -> the finished item with its class, size, direction and level.

The answers have the form of ``geo_api`` commands; ``preview`` changes nothing.
"""
from __future__ import annotations

import math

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


def _area(st, q, d):
    """An outline as an item: (item, message)."""
    s = st.s
    pts, circ, layer = q.get("pts") or [], q.get("circle"), q.get("layer") or ""
    c = {"cls": d["cls"], "h": None, "type": "", "why": ""} if d.get("cls") else SM.class_of(s, pts, layer, circ)
    h, z0 = _num(d, "h"), _num(d, "z0")
    height = h if h and h > 0 else c["h"] or SM.default_h(s.d(), c["cls"])
    if c["type"] and not d.get("plain"):
        t = REGISTRY.get(c["type"])
        g = {"circle": circ} if circ else {"pts": pts, "closed": True}
        try:
            at, p = AL._fit(t, g, REGISTRY.clean(c["type"], {**c.get("params", {}), **({"H": h} if h else {})}))
            if at.get("rot") is not None and abs(at["rot"] - 90 * round(at["rot"] / 90)) < .25:
                at["rot"] = 90.0 * round(at["rot"] / 90)
            if c["type"] == "loading_arm":
                a = SM.arm_place(s, st.trace_graph(purpose="snap"), pts, layer, circ)
                at, p = {k: a[k] for k in ("x", "y", "rot")}, REGISTRY.clean(c["type"], {**p, **a["params"], **({"H": h} if h else {})})
                c["why"] += f" · {a['why']}"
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


def _read(st, face, x, y, r):
    """``smart.read``; while the cursor stays in one outline of the drawing, the pipe or fitting found there is not read again."""
    g = st.trace_graph(purpose="snap")
    k = (face or {}).get("face"), round((face or {}).get("area", 0), 6)
    P = (face or {}).get("pts") or []
    if len(P) > 200 or 2 * k[1] > 1.3 * sum(math.dist(a[:2], b[:2]) for a, b in zip(P, P[1:] + P[:1])):
        k = (None, 0)                                            # the ground between the pipes: anything may lie there
    M = getattr(g, "_reads", None)
    if M is None:
        M = g._reads = {}
    q = M.get(k) if k[0] is not None else None
    if q and (SM._is_pipe(q, x, y) if q["kind"] == "pipe" else SM.in_part(q, x, y)):
        return q
    q = SM.read(st.s, g, face, x, y, r)
    if k[0] is not None and q["kind"] in ("pipe", "part"):
        if len(M) > 400:
            M.clear()
        M[k] = q
    return q


def _there(s, q):
    """Id of the fitting that is already modelled at this place, '' = none."""
    v = q["type"].startswith("v_")
    tol = max(.05, .3 * float(q["params"].get("Lv") or q["params"].get("Lr") or 0))
    return next((it.id for it in s.items if it.kind == "asset" and not it.candidate and (it.asset == q["type"] or v and it.asset.startswith("v_"))
                 and math.dist((it.x, it.y), (q["x"], q["y"])) < tol), "")


def _part(st, q, z=None, fixed=False, layer=""):
    """A fitting read from the drawing as an item: (item, message)."""
    made, _lk, _z, msg = LA._place(st, {"type": q["type"], "x": q["x"], "y": q["y"], "rot": q["rot"], "params": q["params"], "z": z, "fixed_z": fixed})
    made[0].src, made[0].layer = "pick", layer or made[0].layer
    return made[0], msg


def _with_fittings(st, d, it, q, g=None):
    """The valves, flanges and reducers drawn on a new pipe: ([items], gaps that are still open, words). ``g``: only these lines."""
    s, g = st.s, g or st.trace_graph(purpose="snap")
    key = (tuple(tuple(p) for p in q["path"]), q["od"])
    F = getattr(g, "_fits", None)
    if F is None:
        F = g._fits = {}
    if key not in F:
        F[key] = SM.along_pipe(g, q["path"], q["od"], q["gaps"])
    old, out, n = s.items, [], {}
    try:
        s.items = old + [it]
        for f in F[key]:
            if _there(s, f):
                continue
            m, _ = _part(st, f, LV.z_at(it.path, f["x"], f["y"]), True, q["layer"])
            out.append(m)
            s.items = s.items + [m]
            k = "valve" if m.cls == "valve" else m.asset
            n[k] = n.get(k, 0) + 1
    finally:
        s.items = old
    left = [h for h in q["gaps"] if all(math.dist((h["x"], h["y"]), (f["x"], f["y"])) > .5 * max(h["length"], f["L"]) + .02 for f in F[key])
            and not SM.crossed(g, q["path"], q["od"], h)]
    return out, left, " · with " + ", ".join(f"{v} {k}{'s' if v > 1 else ''}" for k, v in n.items()) if n else ""


def _holds(it, x, y, base=0.0) -> bool:
    """The item lies under the point. A pipe also a little past its end (its round end or elbow was clicked); ``base``: how far beside
    the symbol the click may be, for equipment that is recognised by a part of its base."""
    if it.kind in ("run", "pipe"):
        for i, (a, b) in enumerate(L := SM.legs(it)):
            d = SM._seg_d((x, y), a, b)
            end = i == 0 and math.dist((x, y), a[:2]) <= d + 1e-9 or i == len(L) - 1 and math.dist((x, y), b[:2]) <= d + 1e-9
            if d <= (1.2 if end else .55) * it.od + .015:
                return True
        return not L and math.dist((x, y), (it.path or [(it.x1, it.y1)])[0][:2]) <= it.od
    ring = it.footprint()
    return len(ring) > 2 and (K.SG.pip(x, y, ring) or min(SM._seg_d((x, y), a[:2], b[:2]) for a, b in zip(ring, ring[1:] + ring[:1])) <= .015 + base)


def _found(st, d):
    """What is under the click, see ``_read_at``; whatever does not contain the click is not taken, the shape that is drawn there is."""
    if d.get("pts") or d.get("circle"):
        return _read_at(st, d)
    x, y = float(d["x"]), float(d["y"])
    out = _read_at(st, d)
    made = [i for i in st.s.items if i.id == out[3]] if out[3] else out[0]
    s, g = st.s, st.trace_graph(purpose="snap")
    face = TO.auto_trace(st.trace_graph(), x, y, d.get("policy", "inner"), bool(d.get("holes")), float(d.get("r") or .05), d.get("max_gap"))["face"]
    face = SM.drawn_round(s, g, face, x, y) or face
    P = face["pts"] if face else [(0, 0)]
    size = max(max(p[k] for p in P) - min(p[k] for p in P) for k in (0, 1))
    if not face or not made or any(_holds(i, x, y, 1.0 if i.kind == "asset" and i.cls not in ("pipe", "valve") and size < 3 else 0.0) for i in made):
        return out
    return _read_at(st, {**d, **{k: face.get(k) for k in ("pts", "holes", "closures")}, "circle": SM.circle_of(face["pts"]), "plain": True})


def _read_at(st, d):
    """([items], [leak points], message, id of an item that is already there)"""
    s = st.s
    if d.get("pts") or d.get("circle"):
        q = {"kind": "area", "pts": d.get("pts") or K.SH.circle_pts(*d["circle"], 48), "circle": d.get("circle"), "holes": d.get("holes"),
             "closures": d.get("closures"), "layer": d.get("layer") or SM.layer_of(s, d.get("pts") or K.SH.circle_pts(*d["circle"], 48))}
    else:
        x, y, r = float(d["x"]), float(d["y"]), float(d.get("r") or .05)
        face = TO.auto_trace(st.trace_graph(), x, y, d.get("policy", "inner"), bool(d.get("holes")), r, d.get("max_gap"))["face"]
        q = _read(st, face, x, y, r)
        if q["kind"] in ("", "area"):
            f = SM.drawn_round(s, st.trace_graph(purpose="snap"), face, x, y)
            if f:
                c = SM.circle_of(f["pts"])
                q = {"kind": "area", "pts": f["pts"], "holes": [], "closures": [], "layer": SM.layer_of(s, f["pts"]), **({"circle": c} if c else {})}
    if q["kind"] == "pipe":
        it, msg = pipe_item(s, q, d)
        same = SM.same_pipe(s.items, it.path, it.od)
        if same:
            return [], [], "", same
        more, gaps, words = _with_fittings(st, d, it, q) if d.get("fits", True) else ([], q["gaps"], "")
        return [it, *more], [(g["x"], g["y"], LV.z_at(it.path, g["x"], g["y"]), "fitting", f"fitting gap {g['length']} m on {it.id} (valve / flange?)") for g in gaps], msg + words, ""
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
        same = _there(s, q)
        if same:
            return [], [], "", same
        it, msg = _part(st, q, _num(d, "cl") if _num(d, "cl") is not None else s.d().pipe_cl_z, d.get("cl_fixed"), q["layer"])
        return [it], [], f"{it.name} · {q['why']}{msg[len(it.name):]}", ""
    if q["kind"] == "area":
        it, msg = _area(st, q, d)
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
