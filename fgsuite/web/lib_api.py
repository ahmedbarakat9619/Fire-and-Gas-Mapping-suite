"""HTTP face of the asset library: placing, editing and re-typing assets, leak points, presets, export options.

The answers have the form of ``geo_api`` (changed items / removed / order / select / message) plus the complete ``leaks``
or ``zones`` when a command touched them, so the page makes one undo step of every command. ``preview`` changes nothing.
"""
from __future__ import annotations

import copy
import math

from ..core import asset_library as AL
from ..core import assets as AS
from ..core import cad_convert as K
from ..core import pipe_data as PD
from ..core import presets as PR
from ..core import recognise_map as RM
from ..core import smart as SM
from ..core.type_registry import REGISTRY

# id prefix by library category, then by class
PRE_CAT = {AL.C1: "WL", AL.C2: "RF", AL.C5: "ST", AL.C7: "VS", AL.C8: "EQ", AL.C9: "EQ", AL.C10: "PR", AL.C12: "V", AL.C13: "SP"}
PRE_KEY = {"tank": "TK", "sphere_tank": "TK", "pipe_run": "P", "bundle": "P"}
PRE_CLS = {"building": "BLD", "equipment": "EQ", "structure": "ST", "slab": "SL", "pit": "PIT", "roof": "RF", "custom": "CU",
           "vessel": "VS", "pipe": "PF", "valve": "V"}


def _label(t):
    return t.label.split(" (")[0]


def adopt(s, made, label="") -> dict:
    """Ids, names and one group for new items (their temporary ids become {old: new}). Nothing is added to the session."""
    used, ids = {i.id for i in s.items}, {}
    group = ""
    if any(i.group for i in made) and len(made) > 1:
        taken, n = {i.group for i in s.items}, 1
        while f"G{n:02d}" in taken:
            n += 1
        group = f"G{n:02d}"
    for it in made:
        t = AS._type(it.asset, None)
        pre, n = PRE_KEY.get(it.asset) or PRE_CAT.get(t.category if t else "") or PRE_CLS.get(it.cls, "CU"), 1
        while f"{pre}{n:03d}" in used:
            n += 1
        old, it.id = it.id, f"{pre}{n:03d}"
        used.add(it.id)
        if old:
            ids[old] = it.id
        what = it.nps if it.kind == "run" and it.nps else _label(t) if t else (it.name or label)
        it.name = f"{it.id} {what}".strip()
        it.group = group
    for it in made:
        it.parent = ids.get(it.parent, "")
    return ids


def new_leaks(s, points, parent="", fluid="", confirmed=False) -> list:
    """Leak entities of anchor points [(x, y, z, category, name)] that the model does not have yet."""
    have = {(k.parent, k.anchor) for k in s.leaks if k.parent}
    tags, out, n = {k.tag for k in s.leaks}, [], 1
    for x, y, z, cat, name in points:
        if parent and (parent, name) in have:
            continue
        while f"LS-{n:02d}" in tags:
            n += 1
        tags.add(f"LS-{n:02d}")
        k = K.Leak(tag=f"LS-{n:02d}", x=round(x, 4), y=round(y, 4), z=round(z, 4), kind=cat, note=name, fluid=fluid, parent=parent, anchor=name if parent else "")
        K.set_leak_state(k, "confirmed" if confirmed else "pending")
        out.append(k)
    return out


def _on_pipe(s, pid, x, y):
    """Nearest place on a pipe: (x, y, centre line z, direction in degrees, DN). Vertical legs have no direction in plan."""
    it = next((i for i in s.items if i.id == pid and i.kind in ("run", "pipe")), None)
    if it is None:
        return None
    P = [(q[0], q[1], q[2] if len(q) > 2 else it.z) for q in it.path] if it.kind == "run" else [(it.x1, it.y1, it.z), (it.x2, it.y2, it.z)]
    best = None
    for a, b in zip(P, P[1:]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        L2 = dx * dx + dy * dy
        if L2 < 1e-9:
            continue
        t = max(0.0, min(1.0, ((x - a[0]) * dx + (y - a[1]) * dy) / L2))
        q = (a[0] + t * dx, a[1] + t * dy, a[2] + t * (b[2] - a[2]))
        d = math.dist(q[:2], (x, y))
        if best is None or d < best[0]:
            best = (d, q, math.degrees(math.atan2(dy, dx)))
    if best is None:
        raise ValueError("This pipe is vertical: place the item on a horizontal leg.")
    steel = it.od - 2 * float((it.params or {}).get("ins") or 0) / 1000
    return (*best[1], best[2] % 360, PD.dn_of_od(steel) or PD.near(steel * 1000))


def _place(st, d):
    """What a request would add: (items, leaks, zones, message)."""
    s = st.s
    pre = None
    if d.get("preset"):
        pre = next((p for p in PR.catalog(st.workdir) if p["id"] == d["preset"]), None)
        if pre is None:
            raise ValueError("This preset does not exist any more.")
    key = pre.get("asset") if pre else d["type"]
    geo = {k: d[k] for k in ("path", "closed", "pts", "holes", "flip") if d.get(k)}
    x, y, z, rot = float(d.get("x") or 0), float(d.get("y") or 0), d.get("z"), float(d.get("rot") or 0)
    p = {**(pre.get("params") or {} if pre else {}), **(d.get("params") or {})}
    t = REGISTRY.get(key) if key else None
    label = pre["name"] if pre else _label(t)
    if t is not None and t.make == "zone":
        q = REGISTRY.clean(key, p)
        pts = geo.get("pts") or []
        if len(pts) < 2:
            raise ValueError("Draw the outline of the zone.")
        X, Y = [a[0] for a in pts], [a[1] for a in pts]
        if max(X) - min(X) < .01 or max(Y) - min(Y) < .01:
            raise ValueError("The zone has no area.")
        ids, n = {str(k.get("id")) for k in s.zones}, 1
        while f"Z{n}" in ids:
            n += 1
        null = key == "null_zone"
        m = 1 + sum((k.get("kind", "zone") == "null") == null for k in s.zones)
        zn = {"id": f"Z{n}", "name": f"{'Null zone' if null else label} {m}", "kind": "null" if null else "zone", "x0": round(min(X), 4), "y0": round(min(Y), 4),
              "x1": round(max(X), 4), "y1": round(max(Y), 4), "z0": q["z0"], "z1": round(q["z0"] + q["H"], 4)}
        zn.update({"reason": q["reason"]} if null else
                  {"hazards": {"zone_fire": "fire", "zone_gas": "gas"}.get(key, "all"), "grade": q.get("grade", ""), "auto_h": q.get("auto_h") == "yes"})
        return [], [], [zn], f"{zn['name']} added"
    if t is not None and t.make == "leak":
        q = REGISTRY.clean(key, p)
        on = _on_pipe(s, d["on"], x, y) if d.get("on") else None
        k = new_leaks(s, [((on or (x,))[0], on[1] if on else y, on[2] if on else q["z0"], q["cat"], "")], fluid=q["fluid"], confirmed=True)
        k[0].note = f"on {d['on']}" if on else "placed from the library"
        return [], k, [], f"{k[0].tag} added"
    msg = ""
    on = _on_pipe(s, d["on"], x, y) if d.get("on") and t is not None else None
    if on:
        x, y, z, rot, dn = on
        rot += float(d.get("rot") or 0) if d.get("turn") else 0
        if any(q["k"] == "dn" for q in t.params):
            p["dn"] = dn
        msg = f" on {d['on']} (DN{dn}, CL {z:.2f} m)"
    if d.get("axis") and t is not None and t.place == "point":      # dragged from one end to the other
        a, b = d["axis"][:2]
        L = math.dist(a[:2], b[:2])
        if L < .02:
            raise ValueError("The two ends are the same point.")
        x, y, rot = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2, math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
        if t.category in ("Piping", "Valves"):
            p = SM.sizes_along(st.trace_graph(purpose="snap"), key, p, a[:2], b[:2], s.items)
        p = SM.fit_length(key, p, L)
        msg += f" · {L:.3f} m long"
    elif d.get("fit") and t is not None and t.category in ("Piping", "Valves") and not d.get("turn"):
        q = SM.fitting_at(st.trace_graph(purpose="snap"), float(d["x"]), float(d["y"]), key, s.items, d.get("on"))
        if q:
            x, y, rot = q["x"], q["y"], q["rot"]
            p.update(q["params"])
            msg += " · fitted to the drawing: " + q["why"]
        elif d.get("need") and not on:
            raise ValueError("No pipe here. Click on a pipe, on the gap a valve leaves in it, or drag from one end to the other.")
    if d.get("axis") and t is not None and t.place == "axis":       # two clicks: the ends of its axis
        a, b = d["axis"][:2]
        if math.dist(a[:2], b[:2]) < .02:
            raise ValueError("The two ends are the same point.")
        at, p = AL._fit(t, {"pts": [tuple(a[:2]), tuple(b[:2])], "closed": False}, REGISTRY.clean(key, p))
        x, y, rot = at["x"], at["y"], at["rot"]
    if pre and not key:
        made, lk = PR.make(pre, x=x, y=y, z=z, rot=rot)
    else:
        made, lk = AS.create(key, p, x=x, y=y, z=z, rot=rot, **geo), []
    if on is None and t is not None and t.category in ("Piping", "Valves") and len(made) == 1 and made[0].kind == "asset" and not d.get("fixed_z"):
        z1, near, why = SM.pipe_level(s.items, [tuple(q[:2]) for q in d["axis"][:2]] if d.get("axis") else [(x, y)], PD.od(p.get("dn") or 100), made[0].z)
        if near:
            K.move_item(made[0], 0, 0, z1 - made[0].z)
            msg += f" · CL {z1:.2f} m ({why} {near})"
    ids = adopt(s, made, label)
    if lk:
        named = new_leaks(s, [(k.x, k.y, k.z, k.kind, k.anchor or k.note) for k in lk])
        for a, b in zip(named, lk):
            a.parent, a.anchor, a.note, a.fluid = ids.get(b.parent, ""), b.anchor if b.parent in ids else "", b.note, b.fluid
        lk = named
    kinds = (pre or {}).get("leaks") or d.get("leaks") or []
    if kinds and key:
        tmp = copy.copy(s)
        tmp.leaks = list(s.leaks) + lk
        for it in made:
            q = [a for a in AS.leak_points(it) if kinds is True or a[3] in kinds]
            k = new_leaks(tmp, q, it.id, str(p.get("fluid") or ""))
            tmp.leaks += k
            lk += k
    if d.get("stack") and len(made) == 1 and made[0].kind == "asset" and t.place in ("point", "axis") and not d.get("on"):
        _stack(s, made[0])
    return made, lk, [], (f"{len(made)} items: {label}" if len(made) > 1 else f"{made[0].name}") + msg


def _stack(s, it):
    """Equipment drawn over a slab, plinth or platform that would bury its base stands on it."""
    P = it.footprint()
    best = None
    for p in s.items:
        if p.candidate or not p.include or p.kind != "prism" or p.mode == "hole":
            continue
        if p.z1 <= it.z0 + 1e-6 or p.z0 > it.z0 + 1e-6:
            continue
        ring = [tuple(q[:2]) for q in p.pts]
        if K.SG.inside_poly([tuple(q[:2]) for q in P], ring, 1e-3):
            a = abs(K.SG.area(ring))
            best = min(best, (a, p.id)) if best else (a, p.id)
    if best:
        it.parent, it.mode = best[1], "stack"


def _answer(st, items=(), removed=(), message="", leaks=False, zones=False, select=None):
    s = st.s
    r = {"items": [st.item_json(i) for i in items], "removed": list(removed), "message": message,
         "select": [i.id for i in items] if select is None else select, "order": [i.id for i in s.items]}
    if leaks:
        r["leaks"] = [st.leak_json(k) for k in s.leaks]
    if zones:
        r["zones"] = s.zones
    return r


def _create(st, d):
    s = st.s
    made, lk, zs, msg = _place(st, d)
    if len(s.items) + len(made) > 50000:
        raise ValueError("The model would become too large.")
    if d.get("preview"):
        old = s.items
        s.items = old + made
        try:
            return {**_answer(st, made, message=msg), "leakn": len(lk)}
        finally:
            s.items = old
    s.items = s.items + made
    s.leaks = s.leaks + lk
    s.zones = s.zones + zs
    K.resolve_relations(s)
    if lk and made:
        msg += f" with {len(lk)} suggested leak point(s) - confirm them in the Zones tab"
    r = _answer(st, made, message=msg, leaks=bool(lk), zones=bool(zs))
    if zs:
        r["zone"] = zs[0]["id"]
    return r


def _swap(s, new):
    """Replace items by id, keeping their place in the list."""
    by = {i.id: i for i in new}
    s.items = [by.get(i.id, i) for i in s.items]


def _update(st, d):
    """New parameter values for the selected library items; a value the type does not have is skipped."""
    s, ids, P = st.s, set(d.get("ids", [])), d.get("params") or {}
    out = []
    for it in s.items:
        if it.id not in ids or it.lock or AS._type(it.asset, None) is None:
            continue
        t = REGISTRY.get(it.asset)
        q = {k: v for k, v in P.items() if any(a["k"] == k for a in t.params)}
        if not q:
            continue
        n = copy.deepcopy(it)
        if it.kind == "asset":
            z = q.pop("z0", None)
            n.params = REGISTRY.clean(it.asset, {**it.params, **q})
            n.params.pop("z0", None)
            if z is not None:
                K.move_item(n, 0, 0, float(z) - n.z)
                n.parent, n.mode = "", "solid"
            AS.refresh(n, strict=True)
        elif it.kind == "run" and it.asset == "pipe_run":
            z = [a[2] for a in it.path]
            base = {**it.params, "ref": "cl", "z0": z[0], "z2": z[-1] if abs(z[-1] - z[0]) > 1e-6 else ""}
            m = AS.create("pipe_run", {**base, **q}, path=[a[:2] for a in it.path])[0]
            n.params, n.od, n.nps = m.params, m.od, m.nps
            if {"z0", "z2", "ref"} & set(q):
                n.path, n.z = m.path, m.z
            if it.nps and n.name.endswith(it.nps):
                n.name = n.name[:-len(it.nps)] + n.nps
        else:
            n.params = {**it.params, **q}
        out.append(n)
    if not out:
        raise ValueError("The selected items do not have this value.")
    old = s.items
    _swap(s, out)
    if d.get("preview"):
        s.items = old
    else:
        K.resolve_relations(s)
    return _answer(st, out, message="", select=[], leaks=not d.get("preview"))


def _fit(st, d):
    """A grip of a library part was dragged: new ends, width or diameters."""
    s = st.s
    it = next((i for i in s.items if i.id == d["id"] and i.kind == "asset"), None)
    if it is None:
        raise ValueError("This item is not a library part.")
    if it.lock:
        raise ValueError(f"{it.name} is locked.")
    n = copy.deepcopy(SM.resize_part(it, d.get("a"), d.get("b"), d.get("w"), d.get("params")))
    AS.refresh(n, strict=True)
    (u0, u1), (v0, v1) = SM._local(n)
    msg = f"{it.name}: {u1 - u0:.3f} x {v1 - v0:.3f} m"
    if d.get("preview"):
        return _answer(st, [n], message=msg, select=[])
    _swap(s, [n])
    K.resolve_relations(s)
    return _answer(st, [n], message=msg, leaks=True)


def _assign(st, d):
    """The items as another library type (also: accept a recognised candidate as what it was recognised as)."""
    s, out, bad = st.s, [], []
    ids = set(d.get("ids", []))
    old = s.items
    extra = []
    for it in s.items:
        if it.id not in ids or it.lock:
            continue
        key = d.get("type") or it.rec_type
        if not key:
            bad.append(f"{it.name}: no type was recognised")
            continue
        try:
            made = RM.assign(it, key, d.get("params"))
        except ValueError as e:
            bad.append(f"{it.name}: {e}")
            continue
        if len(made) == 1:
            n = made[0]
            n.id, n.name, n.group, n.layer, n.note = it.id, it.name, it.group, it.layer, it.note
            n.rec_type, n.conf, n.reason, n.candidate, n.include = it.rec_type, it.conf, it.reason, False, it.include
            n.src = it.src
            if it.parent and it.mode == "stack":
                n.parent, n.mode = it.parent, it.mode
            out.append(n)
        else:
            adopt(s, made)
            extra.append((it.id, made))
    if not out and not extra:
        raise ValueError(bad[0] if bad else "Select items first.")
    _swap(s, out)
    gone = [i for i, _ in extra]
    s.items = [i for i in s.items if i.id not in gone] + [n for _, m in extra for n in m]
    for i in s.items:
        if i.parent in gone:
            i.parent, i.mode = "", "solid"
    new = out + [n for _, m in extra for n in m]
    if not d.get("preview"):
        K.resolve_relations(s)
    lab = _label(REGISTRY.get(d.get("type") or new[0].asset))
    r = _answer(st, new, gone, f"{len(new)} item(s): {lab}" + (f" - {len(bad)} left as they were ({bad[0]})" if bad else ""))
    if d.get("preview"):
        s.items = old
    return r


def _leaks(st, d):
    """Suggested leak points of the selected assets (flanges, seals, vents ...), waiting for the engineer."""
    s, n, had = st.s, 0, 0
    ids, kinds = set(d.get("ids", [])), d.get("kinds")
    for it in s.items:
        if it.id in ids:
            q = [a for a in AS.leak_points(it) if not kinds or a[3] in kinds]
            k = new_leaks(s, q, it.id, str(d.get("fluid") or (it.params or {}).get("fluid") or ""), bool(d.get("confirmed")))
            had += len(q) - len(k)
            n += len(k)
            s.leaks = s.leaks + k
    if not n:
        raise ValueError("Their leak points are in the list already." if had else "The selected items have no leak points: use a pump, valve, flange, vessel ... of the library.")
    return _answer(st, message=f"{n} leak point(s) suggested - confirm or reject them in the Zones tab", leaks=True, select=[])


def _info(st, d):
    """Read-outs and warnings of one item for the properties panel."""
    it = next((i for i in st.s.items if i.id == d.get("id")), None)
    if it is None:
        return {"info": {}}
    return {"info": info_of(it), "warnings": AS.warnings(it) if it.kind == "asset" else [], "points": len(AS.leak_points(it))}


def info_of(it) -> dict:
    if it.kind in ("run", "pipe"):
        return AL.pipe_info(it)
    s = AS.safe_shape(it)[0] if it.kind == "asset" else None
    return dict(s.info) if s else {}


# ============================================================================ presets and options
def _presets(st, d):
    return {"presets": PR.catalog(st.workdir), "path": PR.path_in(st.workdir)}


def _preset_save(st, d):
    if st.s is None:
        raise ValueError("Open a DXF first.")
    p = PR.add(st.workdir, [PR.from_selection(st.s, d.get("ids", []), str(d.get("name") or "").strip() or "My preset")])[0]
    return {**_presets(st, d), "saved": p["name"]}


def _preset_delete(st, d):
    if not PR.remove(st.workdir, str(d.get("id"))):
        raise ValueError("Only your own presets can be deleted.")
    return _presets(st, d)


def _preset_import(st, d):
    new = PR.add(st.workdir, PR.read_file(d.get("data") or ""))
    return {**_presets(st, d), "added": [p["name"] for p in new]}


def _preset_export(st, d):
    own = PR.user(st.workdir)
    if d.get("ids"):
        own = [p for p in PR.catalog(st.workdir) if p["id"] in d["ids"]]
    if not own:
        raise ValueError("You have no presets of your own yet: select items and use 'Save as preset'.")
    return {"data": PR.pack(own)}


def _options(st, d):
    st.s.export = {**st.s.export, **{k: v for k, v in d.items() if k in AS.EXPORT_DEFAULTS}}
    st.s.export = st.s.options()
    return {"export": st.s.options()}


ROUTES = {"/api/asset/create": _create, "/api/asset/fit": _fit, "/api/asset/update": _update, "/api/asset/assign": _assign, "/api/asset/leaks": _leaks,
          "/api/asset/info": _info, "/api/presets": _presets, "/api/presets/save": _preset_save, "/api/presets/delete": _preset_delete,
          "/api/presets/import": _preset_import, "/api/presets/export": _preset_export, "/api/export/options": _options}
CHANGES = {"/api/asset/create", "/api/asset/fit", "/api/asset/update", "/api/asset/assign", "/api/asset/leaks", "/api/export/options"}
NO_DRAWING = {"/api/presets", "/api/presets/save", "/api/presets/delete", "/api/presets/import", "/api/presets/export"}
