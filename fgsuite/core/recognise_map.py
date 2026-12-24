"""Recognition -> library types, and turning any item into another type.

``classify`` never decides: it proposes a type with a confidence (0..1) and the reason, and the engineer accepts it,
changes it or rejects it. ``assign`` rebuilds an item as a library type on the same place with the same plan size, bottom
and height.
"""
from __future__ import annotations

import math

from . import asset_library as AL
from . import assets as AS
from . import cad_convert as K
from . import pipe_data as PD
from . import shapes as SH
from . import surface_graph as SG
from .type_registry import REGISTRY

# words in layer names / texts, checked in this order: (words, type for a rectangle, type for a circle)
WORDS = [
    (("LOADING ARM", "LOADINGARM", "UNLOADING ARM"), "loading_arm", ""), (("ESDV", "ESD VALVE"), "v_esdv", "v_esdv"), (("PSV", "PRV"), "v_psv", "v_psv"),
    (("TRANSFORMER", "TRAFO"), "transformer", ""), (("FIN FAN", "FIN-FAN", "FINFAN", "AIR COOLER", "COOLER"), "finfan", ""),
    (("COMPRESSOR",), "compressor", ""), (("TURBINE",), "turbine", ""), (("GENERATOR", "GENSET"), "generator", ""),
    (("PUMP",), "pump", "pump"), (("MOTOR",), "motor", ""), (("EXCHANGER", "EXCH"), "hex_st", ""),
    (("SEPARATOR", "SCRUBBER", "KO DRUM"), "separator", "vessel_v"), (("DRUM", "VESSEL", "ACCUMULATOR"), "drum_h", "vessel_v"),
    (("SPHERE",), "", "sphere_tank"), (("COLUMN", "TOWER"), "", "column"), (("REACTOR",), "", "reactor"), (("FLARE",), "", "flare"),
    (("STACK", "CHIMNEY"), "", "stack"), (("TANK",), "bullet", "tank"), (("SKID", "PACKAGE"), "skid", ""),
    (("CABINET", "PANEL", "MCC", "SWITCHGEAR"), "cabinet", ""), (("SUBSTATION", "E-HOUSE", "EHOUSE"), "ehouse", ""),
    (("CONTROL ROOM", "KIOSK", "CABIN"), "control_shelter", ""), (("SHELTER", "SHED"), "shelter", ""),
    (("STAIR",), "stair", ""), (("LADDER",), "ladder", ""), (("GRATING",), "grating", ""), (("PLATFORM",), "platform", ""),
    (("TRENCH", "CHANNEL"), "trench", ""), (("BUND", "DIKE", "DYKE"), "bund", "bund"), (("FENCE",), "fence", ""), (("HANDRAIL", "RAILING", "GUARDRAIL", "GUARD RAIL"), "handrail", ""),
    (("RAMP",), "ramp", ""), (("RACK", "SLEEPER"), "rack_bent", ""), (("CANOPY", "SUNSHADE"), "canopy", ""),
    (("FOUND", "PLINTH", "PEDESTAL"), "plinth", "plinth"), (("SLAB", "PAVING"), "slab", "slab"), (("WALL",), "wall_solid", ""),
]
ROLE_TYPE = {"equipment": "box", "building": "building", "structure": "plinth"}


def _word(text, circle):
    u = " " + str(text or "").upper().replace("_", " ") + " "
    for words, rect, circ in WORDS:
        hit = next((w for w in words if w in u), None)
        key = circ if circle else rect
        if hit and key:
            return key, hit
    return "", ""


def classify(it, role: str = "auto", text: str = "") -> tuple:
    """(type key, confidence 0..1, reason) of an item found in the drawing."""
    lay = it.layer or ""
    if it.kind in ("pipe", "run"):
        dn = PD.dn_of_od(it.od)
        size = f"DN{dn} ({PD.nps(dn)})" if dn else "no standard size"
        c = (0.6 if dn else 0.35) + (0.2 if role == "piping" else 0) + (0.12 if "text" in it.note and "default" not in it.note else 0)
        c = 0.25 if not it.include else c
        return "pipe_run", round(min(c, .95), 2), f"Matched two parallel lines {it.od * 1000:.0f} mm apart = {size} -> Pipe candidate"
    if it.kind == "valve":
        key, w = _word(it.name + " " + lay + " " + text, False)
        key = key if key.startswith("v_") else "v_gate"
        why = f"Matched {max(it.lx, it.ly):.2f} m gap in both pipe edges" + (f" and the word '{w}'" if key != "v_gate" else "")
        return key, .75 if key != "v_gate" else .55, f"{why} -> {REGISTRY.get(key).label} candidate"
    word, w = _word(lay + " " + text, it.kind == "vcyl")
    if it.kind == "vcyl":
        D = 2 * it.r
        key = word or ("tank" if D >= 3 else "vessel_v")
        c = .85 if word else .7 if role == "equipment" else .5
        return key, c, f"Matched circular closed line Ø{D:.1f}m" + (f" on a layer with '{w}'" if word else "") + f" -> {REGISTRY.get(key).label} candidate"
    pts = SG.simplify(it.pts)
    if len(pts) < 3:
        return "", 0.0, "The outline has no area"
    *_, L, W = SH.min_area_rect([tuple(p[:2]) for p in pts])
    full = abs(SG.area(pts)) / max(L * W, 1e-9)
    what = f"closed outline {L:.1f} x {W:.1f} m"
    if full > .97 and W <= .6 and L / max(W, 1e-6) >= 5:
        return "wall_solid", .8 if word == "wall_solid" or role == "building" else .6, f"Matched long thin {what} -> Wall candidate"
    if word and (full > .9 or REGISTRY.get(word).place == "area"):
        return word, .85 if full > .97 else .7, f"Matched {what} on a layer with '{w}' -> {REGISTRY.get(word).label} candidate"
    if full <= .9:
        key = "poly_solid" if role != "structure" else "plinth"
        return key, .5, f"Matched {what} that is not a rectangle ({len(pts)} corners) -> {REGISTRY.get(key).label}"
    key = ROLE_TYPE.get(role, "box")
    return key, {"equipment": .7, "building": .75, "structure": .6}.get(role, .4), f"Matched rectangular {what} -> {REGISTRY.get(key).label} candidate"


def tag(s, items):
    """Write type, confidence and reason into recognised items."""
    for it in items:
        if it.kind == "asset":  # already made as a library type
            it.reason = it.reason or f"{it.note} -> {REGISTRY.get(it.asset).label}"
            continue
        try:
            it.rec_type, it.conf, it.reason = classify(it, s.roles.get(it.layer, "auto"), it.note)
        except (ValueError, ZeroDivisionError):
            it.rec_type, it.conf, it.reason = "", 0.0, ""
        if not it.include:
            it.conf = round(min(it.conf, .3), 2)


# ============================================================================ changing the type
def _shape_in(it) -> dict:
    """The plan geometry of an item in the terms of ``asset_library._fit``."""
    if it.kind == "vcyl" or it.kind == "sphere":
        return {"circle": (it.x, it.y, it.r)}
    if it.kind == "run":
        return {"pts": [tuple(q[:2]) for q in it.path], "closed": False}
    if it.kind == "pipe":
        return {"pts": [(it.x1, it.y1), (it.x2, it.y2)], "closed": False}
    if it.kind == "asset" and it.path:
        return {"pts": [tuple(q[:2]) for q in it.path], "closed": it.closed}
    if it.kind == "asset" and not it.pts:
        lo, hi = AS.shape_of(it).bounds()
        t = AS._type(it.asset)
        p = AS.t_params(it)
        if "D" in p and t.place == "point":
            return {"circle": (it.x, it.y, p["D"] / 2)}
        a = math.radians(it.rot)
        L, W = p.get("L", hi[0] - lo[0]), p.get("W", p.get("D", hi[1] - lo[1]))
        return {"pts": [(it.x + u * L / 2 * math.cos(a) - v * W / 2 * math.sin(a), it.y + u * L / 2 * math.sin(a) + v * W / 2 * math.cos(a))
                        for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1))], "closed": True}
    return {"pts": [tuple(q[:2]) for q in (it.pts or it.footprint())], "closed": True}


def assign(it, key: str, params=None) -> list:
    """The item as another library type: same place, plan size, bottom and height as far as the type has them."""
    t = REGISTRY.get(key)
    if t.make in ("zone", "leak") or not t.category:
        raise ValueError(f"An item cannot become '{t.label}'.")
    z0, z1 = it.zrange()
    given = dict(params or {})
    base = {q["k"] for q in t.params}
    p = {k: v for k, v in (it.params or {}).items() if k in base} if it.kind == "asset" else {}
    if key == "pipe_run" and it.kind in ("run", "pipe"):
        path = it.path if it.kind == "run" else [[it.x1, it.y1, it.z], [it.x2, it.y2, it.z]]
        n = K.Item(id=it.id, kind="run", cls="pipe", name=it.name, path=[list(q) for q in path], od=it.od, nps=it.nps, bend=it.bend, z=path[0][2])
        dn = PD.dn_of_od(it.od)
        n.asset, n.params = key, {"dn": dn or PD.near(it.od * 1000), "ins": 0.0, "od": 0.0 if dn else it.od, "fluid": ""}
        n.occ = "solid"
        return [n]
    if it.kind == "valve" and key.startswith("v_"):
        dn = PD.dn_of_od(it.lz / 1.6, .03) or PD.near(it.lz / 1.6 * 1000)
        p.update({"dn": dn, "Lv": max(it.lx, it.ly)}, **given)
        return AS.create(key, p, x=it.x, y=it.y, z=it.z, rot=0 if it.lx >= it.ly else 90)
    if any(q["k"] == "z0" for q in t.params) and "z0" not in given:
        p["z0"] = it.z if it.kind in ("run", "pipe", "valve") else z1 if key in ("grating", "trench") else z0
    g = _shape_in(it)
    if t.place == "path" and g.get("closed"):
        *c, a, L, W = SH.min_area_rect([tuple(q) for q in SG.simplify(g["pts"])])
        full = abs(SG.area(g["pts"])) / max(L * W, 1e-9)
        if full > .95 and L / max(W, 1e-9) >= 4:                    # a long thin outline: its centre line and its width
            u = (math.cos(a) * L / 2, math.sin(a) * L / 2)
            g = {"pts": [(c[0] - u[0], c[1] - u[1]), (c[0] + u[0], c[1] + u[1])], "closed": False}
            p.update({k: W for k in ("t", "w") if k in base})
        else:
            g = {"pts": [tuple(q) for q in (g["pts"] if SG.area(g["pts"]) > 0 else g["pts"][::-1])], "closed": True}
            if "al" in base:
                p["al"] = "left"                                    # the outline is the outer face
    if t.place in ("point", "axis") and "circle" not in g and not g["closed"] and t.place == "point":
        q0, q1 = g["pts"][0], g["pts"][-1]
        r = max(math.dist(q0, q1) / 2, .05)
        g = {"circle": ((q0[0] + q1[0]) / 2, (q0[1] + q1[1]) / 2, r)}
    at, fitted = AL._fit(t, g, {**{q["k"]: q["d"] for q in t.params}, **p})
    p = {**p, **{k: fitted[k] for k in ("L", "W", "D") if k in base and fitted.get(k) is not None}, **given}
    made = AS.create(key, p, **at)
    hk = next((k for k in ("H", "h") if k in base and k not in given), None)
    if hk and it.kind in ("prism", "vcyl", "asset") and len(made) == 1 and z1 - z0 > .01 and z0 == made[0].zrange()[0]:
        v = REGISTRY.clean(key, p)[hk] + (z1 - made[0].zrange()[1])
        if v > .02:
            try:
                made = AS.create(key, {**p, hk: round(v, 4)}, **at)
            except ValueError:
                pass
    return made
