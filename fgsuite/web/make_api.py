"""A group of selected drawing lines -> an item of the library ("Make"), as one undoable command.

``/api/make`` {ids, type, each, params (what the engineer typed), at, tag, stream, eq_type, press, temp, replace, leaks, preview}
measures the group (core/group_make.py), builds the items and answers the difference like the other commands, with ``read``:
what the group looks like, the type and every parameter, so that the panel can show and change them. The drawing lines stay
as they are.
"""
from __future__ import annotations

import copy
import math

from ..core import asset_library as AL
from ..core import assets as AS
from ..core import cad_convert as K
from ..core import group_make as GM
from ..core import levels as LV
from ..core import pipe_data as PD
from ..core import smart as SM
from ..core.cad_select import selector_key
from ..core.type_registry import REGISTRY
from . import lib_api as LA
from . import smart_api as SA

PIPE = "pipe_run"


def _texts(st):
    """Texts of the drawing in local metres, read once."""
    key = selector_key(st.s)
    c = getattr(st, "_mk_texts", None)
    if c is None or c[0] != key:
        st._mk_texts = c = (key, K.local_texts(st.s, 10 ** 9))
    return c[1]


def _group(st, d):
    """The selection measured once; the panel asks again for every value that is typed."""
    from .geo_api import selector
    ids = sorted({int(i) for i in d.get("ids") or []})
    if not ids:
        raise ValueError("Select the drawing lines first.")
    win = [float(v) for v in d["win"]] if d.get("win") else None
    key = (selector_key(st.s), tuple(ids), tuple(win or ()))
    c = getattr(st, "_mk", None)
    if c is None or c[0] != key:
        sel = selector(st)
        geoms = sel.geometry(ids)
        if not geoms:
            raise ValueError("Select the drawing lines first.")
        big = len(geoms) > 20000
        idx = sel.idx
        g = st.trace_graph(build=False, purpose="snap")
        grp = GM.Group(geoms, win=win)
        parts = GM.clusters(grp.geoms if win else geoms)
        parts = GM.main_parts(parts)
        same = GM.alike(parts)                                   # four tanks: what one of them looks like
        said = GM.suggest(st.s, GM.Group(parts[0]) if same else grp, _texts(st), sorted({str(idx.blocks[i]) for i in ids if idx.blocks[i]})[:6], None if big else g or st.trace_graph(purpose="snap"))
        grp.words = said["words"]
        st._mk = c = (key, {"ids": ids, "grp": grp, "said": said, "parts": parts, "alike": same})
    return c[1]


def _one(st, key, grp, d, typed, at=None):
    """One library item from one group: ([items], [suggested leak points], place, message)."""
    s = st.s
    p0 = {k: v for k, v in typed.items() if k != "z0"}
    q = GM.fit(s, grp, key, p0, st.trace_graph(purpose="snap"))
    p = {**q["params"], **p0}                                    # what the engineer typed counts more than what was measured
    pl = {"x": q["x"], "y": q["y"], "rot": q["rot"]}
    for k in pl:
        if at and at.get(k) not in (None, ""):
            pl[k] = float(at[k])
    t, z0 = REGISTRY.get(key), typed.get("z0")
    z = float(z0) if z0 not in (None, "") else None
    body = {"type": key, **pl, "params": p, "z": z, "stack": z is None, "leaks": bool(d.get("leaks")) and t.make != "group"}
    if z is not None:
        body["fixed_z"] = True
    made, lk, _zones, msg = LA._place(st, body)
    for it in made:
        it.layer, it.src = it.layer or grp.layer or "(picked)", "group"
    q["params"], q["z"] = REGISTRY.clean(key, p), made[0].z if made[0].kind == "asset" else made[0].zrange()[0]
    return made, lk, {**q, **pl}, msg


def _pipes(st, info, d, typed):
    """The pipes of the group with the valves, flanges and reducers drawn on them: (items, leak points, params, message)."""
    s, grp, msg = st.s, info["grp"], []
    made, ids = [], info["ids"]
    lv = d.get("levels", True) and typed.get("z0") in (None, "")
    old = s.items
    want = float(typed["od"]) if typed.get("od") else PD.od(typed["dn"]) if typed.get("dn") else 0.0
    base = REGISTRY.clean(PIPE, typed)
    try:
        if lv:                                                   # single lines drawn in 3D
            m, ids = LV.pipes_from_lines(LV.of_session(s), ids, PIPE, typed, REGISTRY)
            LA.adopt(s, m)
            made += m
            s.items = old + made
        read = GM.pipes(grp) if not made else []
        body = {"levels": lv, "bend": base["bend"]}
        if typed.get("z0") not in (None, ""):
            body.update(cl=float(typed["z0"]), cl_fixed=True)
        for q in read:
            r = {**q, "od": want} if want else q
            it, _m = SA.pipe_item(s, r, {**body, "x": q["path"][0][0], "y": q["path"][0][1]})
            s.items = s.items + [it]
            more, _left, _w = SA._with_fittings(st, d, it, q, grp.graph()) if d.get("fits", True) and not want else ([], [], "")
            more = [m for m in more if grp.holds(m.x, m.y, .05)]
            s.items = [i for i in s.items if i.id != it.id] + [it, *more]
            made += [it, *more]
        if not made:                                             # one line = the centre line
            dn = typed.get("dn") or _text_dn(info["said"]["words"]) or base["dn"]
            m, _why = REGISTRY.convert(PIPE, grp.geoms, {**typed, "dn": dn})
            z = [typed.get("z0")] if typed.get("z0") not in (None, "") else [None]
            for it in m:
                if z[0] is None:
                    zc, near, _w = SM.pipe_level(s.items, it.path, it.od, s.d().pipe_cl_z)
                    K.move_item(it, 0, 0, zc - it.path[0][2])
            LA.adopt(s, m)
            made += m
            s.items = old + made
    finally:
        s.items = old
    if not made:
        raise ValueError("No pipe in the selected lines: two parallel lines as far apart as a pipe is wide, or a centre line.")
    runs = [i for i in made if i.kind == "run"]
    for it in made:
        it.src = "group"
    a = max(runs, key=lambda i: K.SH.path_length(i.path))
    p = {**base, "dn": PD.dn_of_od(a.od) or base["dn"], "z0": a.path[0][2], "bend": base["bend"]}
    n = {}
    for i in made:
        if i.kind != "run":
            k = "valve" if i.cls == "valve" else i.asset
            n[k] = n.get(k, 0) + 1
    length = sum(K.SH.path_length(i.path) for i in runs)
    msg = f"{len(runs)} pipe{'s' if len(runs) > 1 else ''} · {a.nps or 'DN' + str(p['dn'])} · {length:.2f} m" + ("".join(f" · {v} {k}{'s' if v > 1 else ''}" for k, v in n.items()))
    lk = []
    if d.get("leaks"):
        for it in made:
            if it.kind == "asset":
                lk += [(it.id, a) for a in AS.leak_points(it)]
    return made, lk, {"params": p, "got": ["dn", "z0"], "why": msg, "x": None, "y": None, "rot": None, "z": p["z0"]}, msg


def _text_dn(words):
    """A pipe size named by a text beside the line (8", DN200)."""
    import re
    for t in words:
        m = re.search(r"\bDN ?(\d{2,4})\b", str(t).upper())
        if m and int(m.group(1)) in PD.DN:
            return int(m.group(1))
        m = re.search(r"(?<![\d./])(\d{1,2}(?:[ -]1/2)?)\s*(?:\"|''|INCH\b)", str(t).upper())
        if m:
            v = m.group(1).replace("-", " ").split()
            inch = float(v[0]) + (.5 if len(v) > 1 else 0)
            return PD.near(inch * 25)
    return 0


def _make(st, d):
    s, info = st.s, _group(st, d)
    said, grp, parts = info["said"], info["grp"], info["parts"]
    key = d.get("type") or (said["types"][0]["key"] if said["types"] else "box")
    t = REGISTRY.get(key)
    if t.make in ("zone", "leak"):
        raise ValueError("Draw zones and leak sources with their own tools.")
    typed = {k: v for k, v in (d.get("params") or {}).items() if v is not None}
    single = GM.one_item(key)
    each = single and len(parts) > 1 and (info["alike"] if d.get("each") is None else bool(d["each"]))
    tag = str(d["tag"] or "").strip() if "tag" in d else "" if each else said["tag"]
    lk, places, box, msg = [], [], {}, ""
    if key == PIPE:
        made, pts, q, msg = _pipes(st, info, d, typed)
        places.append(q)
        tmp = copy.copy(s)
        tmp.leaks = list(s.leaks)
        for pid, a in pts:
            k = LA.new_leaks(tmp, [a], pid, "")
            tmp.leaks += k
            lk += k
    elif not single:
        from .geo_api import _convert
        r = _convert(st, {"ids": info["ids"], "type": key, "params": typed, "levels": d.get("levels", True), "preview": True, "raw": True})
        made, msg = r["made"], r["message"]
        for it in made:
            it.src = "group"
        q = {"params": REGISTRY.clean(key, typed), "got": [], "why": "", "x": None, "y": None, "rot": None, "z": None}
        places.append(q)
    else:
        made, old, gs = [], (s.items, s.leaks), [GM.Group(g) for g in parts[:300]] if each else [grp]
        try:
            for g in gs:
                g.words = said["words"]
                m, k, q, w = _one(st, key, g, d, typed, d.get("at") if len(gs) == 1 else None)
                made += m
                box.update({i.id: g.box for i in m} if t.make != "group" else {})
                lk += k
                places.append(q)
                s.items, s.leaks = s.items + m, s.leaks + k
                msg = msg or w
        finally:
            s.items, s.leaks = old
        msg = f"{len(gs)} x {LA._label(t)}" if len(gs) > 1 else f"{LA._label(t)} · {places[0]['why']}"
    if len(made) > 5000:
        raise ValueError("That would add more than 5000 items: select fewer lines.")
    heads = [i for i in made if i.cls not in ("pipe",)] if key != PIPE else [i for i in made if i.kind == "run"]
    names = {i.name for i in s.items}
    for n, it in enumerate(heads if tag and not (t.make == "group" and single) else []):
        it.name = tag if len(heads) == 1 and tag not in names else f"{tag}-{n + 1}"
        while it.name in names:
            it.name += "'"
        names.add(it.name)
    for it in made:
        if d.get("stream") and (it.cls in ("pipe", "valve", "vessel", "equipment")):
            it.stream = str(d["stream"])
        if it.cls in ("vessel", "equipment") and it.kind != "run":
            it.eq_type = str(d.get("eq_type") or "")
            it.press, it.temp = SA._num(d, "press"), SA._num(d, "temp")
    over = sorted({i for it in made for i in GM.there(s.items, it, box.get(it.id))})
    gone = over if d.get("replace", True) else [i for i in over if any(q.id == i and q.candidate for q in s.items)]
    before = (s.items, s.leaks)
    s.items = [i for i in s.items if i.id not in gone] + made
    s.leaks = [k for k in s.leaks if not k.parent or k.parent not in gone] + lk
    for i in s.items:
        if i.parent in gone:
            if d.get("preview"):                                 # nothing may change yet
                continue
            i.parent, i.mode = "", "solid"
    try:
        if not d.get("preview"):
            K.resolve_relations(s)
        by = {i.id: i for i in before[0]}
        q = places[0]
        r = LA._answer(st, made, gone, msg + (f" · {len(lk)} leak point(s) to confirm" if lk and not d.get("preview") else ""), leaks=not d.get("preview"))
        r["read"] = {"n": len(info["ids"]), "type": key, "types": said["types"], "tag": said["tag"], "fluid": said["fluid"], "params": q["params"], "got": q["got"], "why": q["why"],
                     "at": {"x": q["x"], "y": q["y"], "rot": q["rot"]} if len(places) == 1 and single else None, "z": q["z"], "size": [round(grp.L, 3), round(grp.W, 3)],
                     "parts": len(parts), "each": each, "single": single, "out": grp.left_out, "leaks": len(lk), "made": len(made),
                     "over": [{"id": i, "name": by[i].name, "cand": by[i].candidate} for i in over if i in by]}
        return r
    finally:
        if d.get("preview"):
            s.items, s.leaks = before


ROUTES = {"/api/make": _make}
CHANGES = {"/api/make"}
