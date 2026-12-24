"""HTTP face of the headless drawing engine (core/cad_select, trace_ops, edit_ops, type_registry, doctor).

``handle(state, path, body)`` answers the routes of ``ROUTES``; ``FAST`` ones are asked on every mouse move and use only
what is cached already (no lock). Commands that change items answer with a DIFFERENCE - ``items`` (new / changed),
``removed``, ``order``, ``select``, ``message`` - which the page merges into its model as one undoable command. With
``preview`` the session stays as it was.
"""
from __future__ import annotations

from ..core import cad_convert as K
from ..core.assets import OCC, POLICIES
from ..core import doctor as DR
from ..core import edit_ops as EO
from ..core import levels as LV
from ..core import trace_ops as TO
from ..core import walk as WK
from ..core.cad_select import Selector, connected_items, selector_key
from ..core.tolerances import LIMITS, SCREEN, WORLD
from ..core.asset_library import CATS
from ..core import pipe_data as PD
from ..core.type_registry import REGISTRY
from . import lib_api as LA
from . import make_api as MA
from . import smart_api as SA

PREFIX = {"building": "BLD", "equipment": "EQ", "structure": "ST", "slab": "SL", "pit": "PIT", "roof": "RF", "custom": "CU",
          "vessel": "VS", "pipe": "P", "valve": "V", "reference": "CL"}


def selector(st) -> Selector:
    key = selector_key(st.s)
    c = getattr(st, "_selector", None)
    if c is None or c[0] != key:
        st._selector = c = (key, Selector(st.s))
    return c[1]


def _diff(st, r) -> dict:
    return {"items": [st.item_json(i) for i in r["items"]], "removed": r.get("removed", []),
            "select": r.get("select", []), "message": r.get("message", ""), "order": [i.id for i in st.s.items]}


# ============================================================================ routes
def _registry(st, d):
    return {"types": REGISTRY.catalog(), "cats": CATS, "exts": {"occ": OCC, "policies": POLICIES}, "ops": EO.catalog(), "policies": TO.POLICIES,
            "tolerances": {"world": WORLD, "screen": SCREEN, "limits": LIMITS}, "dn": {k: PD.OD[k][1] for k in PD.DN}}


def _select(st, d):
    q = d.get("how")
    if q == "run":      # model items: the whole pipe run the given ones belong to
        return {"ids": connected_items(st.s.items, d.get("ids", []), plan=bool(d.get("plan")))}
    sel = selector(st)
    if q == "pick":
        return {"stack": sel.pick(float(d["x"]), float(d["y"]), float(d["r"]))}
    if q == "box":
        ids = sel.in_box(d["x0"], d["y0"], d["x1"], d["y1"], bool(d.get("crossing")))
    elif q == "polygon":
        ids = sel.in_polygon(d["pts"], bool(d.get("crossing")))
    elif q == "fence":
        ids = sel.fence(d["pts"])
    elif q in ("similar", "by_layer", "block_of", "connected"):
        ids = getattr(sel, q)([int(i) for i in d.get("ids", [])])
    else:
        raise ValueError(f"unknown selection '{q}'")
    return {"ids": ids, "layers": sorted({str(sel.idx.layers[i]) for i in ids})[:20]}


def _convert(st, d):
    s = st.s
    geoms = [dict(g) for g in d.get("geoms", [])]
    made, msg, ids = [], [], [int(i) for i in d.get("ids") or []]
    if ids and d["type"] in LV.PIPE_TYPES and d.get("levels", True):      # lines drawn in 3D bring their own height
        made, ids = LV.pipes_from_lines(LV.of_session(s), ids, d["type"], d.get("params"), REGISTRY)
        if made:
            z = [q[2] for i in made for q in i.path]
            msg.append(f"centre line {min(z):.2f} to {max(z):.2f} m, from the drawing")
    if ids:
        geoms += selector(st).geometry(ids)
    old = [i for i in s.items if i.id in set(d.get("items", [])) and i.kind in ("ref", "prism") and not i.lock]
    for i in old:
        closed = i.kind == "prism" or i.closed
        g = {"pts": [tuple(p[:2]) for p in (i.pts if i.kind == "prism" else i.path)], "closed": closed, "layer": i.layer}
        geoms.append({**g, "ctrl": i.ctrl} if i.ctrl else g)
    if not geoms and not made:
        raise ValueError("Select drawing lines or construction lines first.")
    if geoms:
        more, why = REGISTRY.convert(d["type"], geoms, d.get("params"))
        made, msg = made + more, msg + why
    if not made:
        raise ValueError(" ".join(msg) or "These lines do not make this shape.")
    if len(made) > 5000:
        raise ValueError("That would add more than 5000 items: select fewer lines.")
    used = {i.id for i in s.items}
    lib = bool(REGISTRY.get(d["type"]).category)
    if lib:
        LA.adopt(s, made)
    for it in made if not lib else []:
        pre, n = PREFIX.get(it.cls, "CU"), 1
        while f"{pre}{n:03d}" in used:
            n += 1
        it.id = it.name = f"{pre}{n:03d}"
        if it.nps:
            it.name += " " + it.nps
        used.add(it.id)
    before = s.items
    gone = [] if d.get("keep", True) else [i.id for i in old]
    s.items = [i for i in before if i.id not in gone] + made
    for i in s.items:
        if i.parent in gone:
            i.parent, i.mode = "", "solid"
    label = REGISTRY.get(d["type"]).label.split(" (")[0]
    r = _diff(st, {"items": made, "removed": gone, "select": [i.id for i in made],
                   "message": " ".join([f"{len(made)} x {label}", *msg])})
    if d.get("preview"):
        s.items = before
    return {**r, "made": made} if d.get("raw") else r


def _edit(st, d):
    op, p = d["op"], d.get("params") or {}
    need = op in ("trim", "extend") and p.get("to", "both") != "model"
    return _diff(st, EO.run(st.s, op, d.get("ids", []), p, selector(st) if need else None, bool(d.get("preview"))))


def _doctor(st, d):
    g = st.trace_graph(purpose="faces") if d.get("drawing", True) else None
    return {"findings": DR.check(st.s, g, d.get("tol"), d.get("max_gap")), "drawing": g is not None}


def _doctor_fix(st, d):
    done = DR.fix(st.s, d.get("keys", []), d.get("tol"))
    return {"done": done, "items": [st.item_json(i) for i in st.s.items], "bridges": st.s.bridges}


def _auto(st, d):
    g = st.trace_graph()
    r = float(d["r"]) if d.get("r") else None
    out = TO.auto_trace(g, float(d["x"]), float(d["y"]), d.get("policy", "inner"), bool(d.get("holes")), r,
                        d.get("max_gap"))
    f = out["face"]
    if f and not d.get("holes") and "face" in f and d.get("count"):
        out["islands"] = len(TO.islands(g, f["face"]))
    return out


def _gaps(st, d):
    return {"gaps": TO.gaps(st.trace_graph(), d.get("max_gap"), d.get("near"), int(d.get("limit", 200)))}


def _path(st, d):
    g = st.trace_graph(build=False, purpose="path") if st.s else None
    if g is None:
        return {"path": None, "ready": False}
    fine, a, b, r, done = st.trace_graph(build=False, purpose="snap"), d["a"][:2], d["b"][:2], float(d["r"]), d.get("avoid") or []
    ways = WK.between(fine, g, a, b, r, done) if fine is not None else []
    out = {"path": ways[0] if ways else None, "options": ways, "ready": True}
    if d.get("first"):                                  # how the outline would be closed from there
        e = ways[0]["pts"] if ways else [a, a]
        c = WK.between(fine, None, e[-1], d["first"][:2], r, done[1:] + [a] + e[1:-1])
        out["close"] = c[0] if c else None
    return out


def _edges(st, d):
    """Pipe between two lines, while the mouse moves: the line under the cursor, then the pipe to the second line."""
    g = st.trace_graph(build=False, purpose="snap") if st.s else None
    if g is None or g._seg_grid is None:
        return {"ready": False}
    if not d.get("p2"):
        return {"edge": WK.edge_at(g, d["p1"], float(d["r"])), "ready": True}
    r = WK.pipe_between(g, d["p1"], d["p2"], float(d["r"]))
    if "od" in r:
        od, nps = K.P._match_od(r["od"])
        r["od_nps"], r["nps"] = od or r["od"], nps or f"OD {r['od'] * 1000:.0f} mm"
    return {"pipe": r, "ready": True}


ROUTES = {"/api/registry": _registry, "/api/select": _select, "/api/convert": _convert, "/api/edit": _edit,
          "/api/doctor": _doctor, "/api/doctor/fix": _doctor_fix, "/api/trace/auto": _auto, "/api/trace/gaps": _gaps,
          "/api/trace/path": _path, "/api/trace/edges": _edges, **LA.ROUTES, **SA.ROUTES, **MA.ROUTES}
FAST = {"/api/trace/path", "/api/trace/edges"}
CHANGES = {"/api/convert", "/api/edit", "/api/doctor/fix"} | LA.CHANGES | SA.CHANGES | MA.CHANGES


def handle(st, path, d) -> dict:
    if path != "/api/registry" and path not in LA.NO_DRAWING and st.s is None:
        raise ValueError("Open a DXF first.")
    if d.get("preview"):        # a tool that cannot do it here is an answer of a live preview, not a failed request
        try:
            return ROUTES[path](st, d)
        except ValueError as e:
            return {"error": str(e)}
    base = st.rev
    out = ROUTES[path](st, d)
    if path in CHANGES and not d.get("preview"):
        st.autosave()
        out.update(base=base, rev=st.rev)      # with ``items`` and ``removed`` the page is up to date again
    return out
