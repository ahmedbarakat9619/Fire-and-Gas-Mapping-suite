"""The industrial asset library, declared: one ``AssetType`` per surface, vessel, machine, pipe part, valve, leak point and
zone. Geometry is in ``asset_builders`` / ``solids``; this file only says what exists, its parameters with their limits, how
it is drawn, what it blocks and how the CAD Creation table can hold it. Add a type with ``REGISTRY.register(...)``.
"""
from __future__ import annotations

import math

from . import asset_builders as B
from . import geom_ops as GO
from . import pipe_data as PD
from . import shapes as SH
from . import surface_graph as SG
from .cad_convert import Item
from .type_registry import REGISTRY, AssetType


def P(k, label, ar, d, t="len", lo=None, hi=None):
    q = {"k": k, "label": label, "ar": ar, "d": d, "t": t}
    if lo is not None:
        q["min"] = lo
    if hi is not None:
        q["max"] = hi
    return q


YN = [["yes", "yes"], ["no", "no"]]
HEADS = [["ellipsoidal", "Ellipsoidal 2:1"], ["torispherical", "Torispherical"], ["hemispherical", "Hemispherical"], ["flat", "Flat"]]
AL = [["centre", "centred on the line"], ["left", "left of the line"], ["right", "right of the line"]]
STEM = [["up", "up"], ["left", "to the left"], ["right", "to the right"], ["down", "down"]]
AX = [["h", "horizontal"], ["v", "vertical"]]
TO = [["side", "in plan"], ["up", "up"], ["down", "down"]]
CLS = [[150, "Class 150"], [300, "Class 300"], [600, "Class 600"]]


def Z(d=0.0, label="Bottom elevation", ar="منسوب القاع"):
    return P("z0", label, ar, d)


def CL(d=1.0):
    return P("z0", "Centre line elevation", "منسوب محور الماسورة", d)


def L_(d, label="Length", ar="الطول"):
    return P("L", label, ar, d, "len", .02, 1000)


def W_(d, label="Width", ar="العرض"):
    return P("W", label, ar, d, "len", .02, 1000)


def H_(d, k="H", label="Height", ar="الارتفاع"):
    return P(k, label, ar, d, "len", .01, 300)


def D_(d, label="Diameter", ar="القطر"):
    return P("D", label, ar, d, "len", .02, 200)


def DN(d=150, k="dn", label="Size", ar="المقاس"):
    return P(k, label, ar, d, PD.CHOICES)


INS = P("ins", "Insulation (mm)", "العزل (مم)", 0, "num", 0, 500)


# ============================================================================ geometry picked / drawn -> position + sizes
def _fit(t, g, p):
    """Position and sizes of an asset taken from picked lines."""
    if t.place == "path":
        if "circle" in g:
            g = {"pts": SH.circle_pts(*g["circle"], 32), "closed": True}
        return {"path": [q[:2] for q in g["pts"]], "closed": bool(g["closed"])}, p
    if t.place == "area":
        pts = SH.circle_pts(*g["circle"], 48) if "circle" in g else GO.ccw(SG.simplify(g["pts"]))
        return {"pts": pts}, p
    if "circle" in g:
        x, y, r = g["circle"]
        a, L, W = 0.0, 2 * r, 2 * r
    elif g["closed"]:
        x, y, a, L, W = SH.min_area_rect([q[:2] for q in g["pts"]])
    else:
        q0, q1 = g["pts"][0], g["pts"][-1]
        x, y = (q0[0] + q1[0]) / 2, (q0[1] + q1[1]) / 2
        a, L, W = math.atan2(q1[1] - q0[1], q1[0] - q0[0]), math.dist(q0[:2], q1[:2]), None
    p, d = dict(p), math.degrees(a) % 180
    if t.fit == "D":
        p["D"], d = W or L, 0.0
    elif t.fit == "drum0":
        p["D"], p["L"] = min(W, L) if W else p["D"], L
    elif t.fit == "drum":
        p["D"] = min(W, L) if W else p["D"]
        p["L"] = max(L - 2 * B.head_depth(p["head"], p["D"] / 2), .05) if W else L
    elif t.fit in ("LW", "L"):
        p["L"] = L
        if W and t.fit == "LW":
            p["W"] = W
    elif t.fit == "W":                                             # rack bent: the line is its span
        p["W"], d = L, (d + 90) % 180 if L else d
    return {"x": x, "y": y, "rot": d}, p


def _build(key):
    def build(g, p):
        from .assets import create
        t = REGISTRY.get(key)
        at, q = _fit(t, g, p)
        return create(key, q, **at)
    return build


def add(key, label, ar, cat, solid=None, params=(), place="point", cls="equipment", occ="solid", box="mesh", fit="LW", help="", make="asset",
        items=None, check=None):
    acc = {"path": ("open", "closed", "circle"), "area": ("closed", "circle"), "axis": ("open", "closed"),
           "point": ("closed", "circle")}[place]
    if make in ("zone", "leak"):
        acc = ()
    elif fit == "W":
        acc = ("open",)
    REGISTRY.register(AssetType(key, label, _build(key), acc, cat, list(params), help, ar, cat, place, cls, occ, make, solid, items, box,
                                fit if place in ("point", "axis") else "", check))


# ============================================================================ items that keep the plain kinds (edited with all CAD tools)
def _plate(cls):
    def items(p, g):
        it = Item(id="", kind="prism", cls=cls, name="", z0=round(g["z"], 4), z1=round(g["z"] + p["h"], 4),
                  pts=[[round(q[0], 4), round(q[1], 4)] for q in GO.ccw([tuple(v[:2]) for v in SG.simplify(g["pts"])])],
                  holes=[[[round(q[0], 4), round(q[1], 4)] for q in h] for h in g["holes"]])
        it.params = {k: v for k, v in p.items() if k != "h"}
        return [it]
    return items


def _pipe(p, g):
    """Straight, bent or sloping pipe: outside diameter from the size table (or typed) plus insulation."""
    od = (p["od"] or PD.od(p["dn"])) + 2 * p["ins"] / 1000
    ref = {"cl": 0.0, "bop": od / 2, "top": -od / 2}[p["ref"]]
    pts = [tuple(q[:2]) for q in g["path"]]
    if g["closed"]:
        pts.append(pts[0])
    a = g["z"] + ref
    b = a if p["z2"] in ("", None) else float(p["z2"]) + ref
    n, s, path = B.line_len(pts) or 1.0, 0.0, []
    for i, q in enumerate(pts):
        s += math.dist(q, pts[i - 1]) if i else 0.0
        path.append([round(q[0], 4), round(q[1], 4), round(a + (b - a) * s / n, 4)])
    it = Item(id="", kind="run", cls="pipe", name="", path=path, od=round(od, 4), z=path[0][2],
              nps=f"OD {p['od'] * 1000:.0f} mm" if p["od"] else PD.nps(p["dn"]), bend=round(p["bend"] * od, 4))
    it.params = {k: p[k] for k in ("dn", "ins", "od", "fluid")}
    return [it]


def pipe_info(it) -> dict:
    """Read-outs of a pipe item: steel OD, levels, length, slope."""
    P_ = [(q[0], q[1], q[2] if len(q) > 2 else it.z) for q in it.path] if it.kind == "run" else \
        [(it.x1, it.y1, it.z), (it.x2, it.y2, it.z)]
    L = SH.path_length(P_)
    h = B.line_len([q[:2] for q in P_])
    dz = P_[-1][2] - P_[0][2]
    ins = float((it.params or {}).get("ins") or 0) / 1000
    return {"outside diameter": round(it.od, 4), "steel OD": round(it.od - 2 * ins, 4), "bottom of pipe": round(min(q[2] for q in P_) - it.od / 2, 3),
            "top of pipe": round(max(q[2] for q in P_) + it.od / 2, 3), "length": round(L, 3),
            "slope %": round(100 * dz / h, 2) if h > 1e-6 else 0.0}


# ============================================================================ generators: several editable items in one group
def _at(g, u, v):
    a = math.radians(g["rot"])
    return g["x"] + u * math.cos(a) - v * math.sin(a), g["y"] + u * math.sin(a) + v * math.cos(a)


def _corners(g, x0, y0, x1, y1):
    return [_at(g, *q) for q in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]


def _group(made):
    for i in made:
        i.group = "@"          # the caller gives the group its name
    return made


def _building(p, g):
    """Slab + perimeter wall with its door / louvers + roof: every part stays an editable item."""
    from .assets import create
    L, W, H, t, z = p["L"], p["W"], p["H"], p["t"], g["z"]
    meta = {"enclosure": p["enc"], "ach": p["ach"], "roof": p["roof"], "height": H}
    out = create("slab", {"h": .15}, z=z - .15, pts=_corners(g, -L / 2 - .1, -W / 2 - .1, L / 2 + .1, W / 2 + .1))
    out[0].params.update(meta)
    out[0].note = f"{'enclosed' if p['enc'] == 'enclosed' else 'naturally ventilated'} building, {p['ach']:g} air changes/h"
    ring = _corners(g, -L / 2, -W / 2, L / 2, W / 2)               # outer face, counter-clockwise
    op = []
    if p["door"] > 0:
        op.append([min(L * .25, L / 2), min(p["door"], L * .4), 0, min(2.2, H - .2), "door"])
    if p["enc"] == "louvered":
        for a, n in ((L * .72, L), (L + W / 2, W), (L + W + L / 2, L), (2 * L + W + W / 2, W)):
            op.append([a, min(n * .4, 3.0), H * .55, H * .9, "louver"])
    if p["enc"] != "open":
        out += create("wall_solid", {"h": H, "t": t, "al": "left", "openings": op}, z=z, path=ring, closed=True)
    else:
        out += _columns(g, L, W, H, p["cols"], z)
        if p["dwarf"] > 0:
            out += create("wall_partition", {"h": p["dwarf"], "t": .1, "al": "left", "openings": []}, z=z, path=ring, closed=True)
    out += _roof(p, g, L, W, z + H)
    return _group(out)


def _roof(p, g, L, W, z):
    from .assets import create
    at = dict(x=g["x"], y=g["y"], rot=g["rot"])
    o = .3
    q = {"L": L + 2 * o, "W": W + 2 * o, "t": .1}
    if p["roof"] == "none":
        return []
    if p["roof"] == "gable":
        return create("roof_gable", {**q, "rise": W * .15, "ends": "yes", "in": o}, z=z, **at)
    if p["roof"] == "sloped":
        return create("roof_lean", {**q, "rise": W * .08}, z=z, **at)
    return create("roof_flat", q, z=z, **at)


def _columns(g, L, W, H, n, z):
    out, n = [], max(2, int(n))
    for i in range(n):
        for s in (-1, 1):
            x, y = _at(g, -L / 2 + .15 + (L - .3) * i / (n - 1), s * (W / 2 - .15))
            it = Item(id="", kind="prism", cls="structure", name="", z0=round(z, 4), z1=round(z + H, 4))
            a = math.radians(g["rot"])
            it.pts = [[round(x + u * math.cos(a) - v * math.sin(a), 4), round(y + u * math.sin(a) + v * math.cos(a), 4)]
                      for u, v in ((-.1, -.1), (.1, -.1), (.1, .1), (-.1, .1))]
            it.asset = "plinth"
            out.append(it)
    return out


def _rack(p, g):
    """Bents at every bay, longitudinal beams and the pipes of every tier."""
    from .assets import create
    L, bay, T = p["L"], p["bay"], B.levels(p["tiers"])
    n = max(1, round(L / bay))
    pp = max(0, int(p["n"]))
    if (n + 1) + pp * len(T) > 400:
        raise ValueError("That would make more than 400 items: fewer bays or pipes.")
    z, W = g["z"], p["W"]
    out = []
    for i in range(n + 1):
        x, y = _at(g, -L / 2 + L * i / n, 0)
        out += create("rack_bent", {"W": W, "tiers": p["tiers"], "c": p["c"], "b": p["b"], "over": 0}, x=x, y=y, z=z, rot=g["rot"])
    out += create("rack_beams", {"L": L, "W": W + p["c"], "tiers": p["tiers"], "b": p["b"]}, x=g["x"], y=g["y"], z=z, rot=g["rot"])
    r = PD.od(p["dn"]) / 2 + p["ins"] / 1000
    pitch = p["pitch"] or min(max(3 * r, .3), W / max(pp, 1))
    if pp and (pp - 1) * pitch + 2 * r > W + 1e-9:
        raise ValueError(f"{pp} pipes at {pitch:g} m do not fit between the columns ({W:g} m).")
    for k in T:
        for i in range(pp):
            v = (i - (pp - 1) / 2) * pitch
            out += create("pipe_run", {"dn": p["dn"], "ins": p["ins"], "ref": "bop"}, z=z + k,
                          path=[_at(g, -L / 2 - .5, v), _at(g, L / 2 + .5, v)])
    return _group(out)


def _pump_skid(p, g):
    from .assets import create
    out = create("skid", {"L": p["L"], "W": p["W"], "beam": .2, "H": 0}, x=g["x"], y=g["y"], z=g["z"], rot=g["rot"])
    n = max(1, int(p["n"]))
    for i in range(n):
        x, y = _at(g, 0, (i - (n - 1) / 2) * p["W"] / n)
        out += create("pump", {"L": p["L"] * .8, "W": p["W"] / n * .7, "H": p["H"]}, x=x, y=y, z=g["z"] + .21, rot=g["rot"])
    return _group(out)


# ============================================================================ the library
C1, C2, C3, C4 = "Walls & barriers", "Roofs & canopies", "Floors & civil", "Containment"
C5, C6, C7, C8 = "Open structures", "Buildings", "Vessels & tanks", "Equipment"
C9, C10, C11, C12, C13, C14 = "Rotating", "Pipe racks", "Piping", "Valves", "Piping specials", "F&G zones & leaks"
CATS = {C1: "حوائط وحواجز", C2: "أسقف ومظلات", C3: "أرضيات ومدني", C4: "احتواء", C5: "منشآت مفتوحة", C6: "مباني",
        C7: "أوعية وخزانات", C8: "معدات", C9: "معدات دوارة", C10: "حوامل مواسير", C11: "مواسير", C12: "محابس",
        C13: "قطع خاصة", C14: "مناطق ومصادر تسريب"}


def _rating(d):
    return P("rating", "Fire / blast rating", "درجة المقاومة", d, "text")


for _k, _n, _a, _t, _h, _r in (("wall_solid", "Solid wall", "حائط مصمت", .2, 3.0, ""), ("wall_fire", "Firewall", "حائط حريق", .25, 4.0, "H-120"),
                               ("wall_blast", "Blast wall", "حائط انفجار", .3, 4.0, "0.3 bar"),
                               ("wall_partition", "Partition", "قاطوع", .1, 3.0, ""),
                               ("wall_acoustic", "Acoustic wall", "حائط عازل للصوت", .15, 4.0, "")):
    add(_k, _n, _a, C1, B.wall, [Z(), P("h", "Height", "الارتفاع", _h, "len", .05, 100), P("t", "Thickness", "السُمك", _t, "len", .005, 5),
                                P("al", "Wall is", "مكان الحائط", "centre", AL), _rating(_r),
                                P("openings", "Doors, windows, louvers", "أبواب وشبابيك", [], "openings")],
        "path", "building", help="Draw its line. Doors and windows are real openings.")

RT = [Z(3.0, "Underside at the eaves", "أسفل السقف"), L_(8.0), W_(5.0), P("t", "Thickness", "السُمك", .1, "len", .01, 2)]
RISE = P("rise", "Rise", "ارتفاع الميل", 1.0, "len", .02, 50)
add("roof_flat", "Flat roof", "سقف مسطح", C2, B.roof_flat, RT, cls="roof", box="box")
add("roof_gable", "Pitched / gable roof", "سقف جمالون", C2, B.roof_gable,
    [*RT, RISE, P("ends", "Gable walls", "إقفال الجوانب", "no", YN), P("in", "Overhang", "البروز", 0.0, "len", 0, 5)], cls="roof")
add("roof_lean", "Sloped / lean-to roof", "سقف مائل", C2, B.roof_lean, [*RT, RISE], cls="roof", help="Rises towards the arrow.")
add("roof_vault", "Vaulted roof", "سقف مقوّس", C2, B.roof_vault, [*RT, RISE], cls="roof")
add("canopy", "Sunshade / canopy", "مظلة", C2, B.canopy,
    [Z(), L_(6.0), W_(4.0), H_(3.0, label="Clear height", ar="الارتفاع الحر"), P("t", "Thickness", "السُمك", .05, "len", .02, 1),
     P("cover", "Cover", "الغطاء", "sheet", [["sheet", "solid sheet"], ["louvered", "louvered (open)"]]),
     P("posts", "Posts", "الأعمدة", 4, "int", 4, 40)], cls="roof", box="parts")

for _k, _n, _a, _h, _z, _c in (("floor", "Floor", "أرضية", .15, -.15, "slab"), ("deck", "Solid deck", "سطح مصمت", .1, 2.9, "structure"),
                               ("platform", "Platform (solid)", "منصة مصمتة", .1, 1.9, "structure"), ("mezzanine", "Mezzanine", "ميزانين", .2, 2.8, "structure"),
                               ("slab", "Concrete slab", "بلاطة خرسانة", .2, -.2, "slab"), ("plinth", "Equipment plinth", "قاعدة معدة", .3, 0, "slab"),
                               ("terrain_pad", "Terrain pad", "ردم / مصطبة", .3, 0, "slab"),
                               ("poly_solid", "Extruded outline", "شكل حر", 1.0, 0, "custom")):
    add(_k, _n, _a, C3, None, [Z(_z), P("h", "Thickness" if _c != "custom" else "Height", "السُمك", _h, "len", .005, 200)], "area", _c, box="box",
        make="prism", items=_plate(_c), help="Any outline, with holes. All drawing tools (cut, trim, corners) work on it.")
add("poly_slope", "Outline with sloping top", "شكل بسطح مائل", C3, B.poly_slope,
    [Z(), P("h", "Height at the low side", "الارتفاع الأدنى", .3, "len", .005, 100), P("slope", "Slope %", "الميل %", 2.0, "num", 0, 400),
     P("dir", "Rises towards (deg)", "اتجاه الصعود", 0.0, "num", -360, 360), P("both", "Bottom slopes too", "القاع مائل أيضاً", "no", YN)],
    "area", "custom")
add("ramp", "Ramp", "منحدر", C3, B.ramp, [Z(), L_(4.0), W_(2.0), P("rise", "Rise", "ارتفاع الميل", .6, "len", .02, 30)], cls="slab")
add("berm", "Earth berm / embankment", "ساتر ترابي", C3, B.berm,
    [Z(), L_(12.0), W_(4.0), P("h", "Height", "الارتفاع", 1.0, "len", .05, 30), P("slope", "Side slope (H per 1 V)", "ميل الجوانب", 1.5, "num", 0, 10)],
    cls="structure")

add("bund", "Bund wall / dike", "حائط احتواء", C4, B.wall,
    [Z(), P("h", "Height", "الارتفاع", 1.0, "len", .05, 20), P("t", "Thickness", "السُمك", .25, "len", .02, 5), P("al", "Wall is", "مكان الحائط", "centre", AL),
     P("openings", "Openings", "فتحات", [], "openings")], "path", "structure")
add("curb", "Curb", "بردورة", C4, B.wall,
    [Z(), P("h", "Height", "الارتفاع", .15, "len", .02, 2), P("t", "Thickness", "السُمك", .15, "len", .02, 2), P("al", "Wall is", "مكان الحائط", "centre", AL),
     P("openings", "Openings", "فتحات", [], "openings")], "path", "structure")
add("trench", "Trench / drainage channel", "ترنش / قناة صرف", C4, B.trench,
    [Z(0.0, "Top level", "منسوب السطح"), P("w", "Clear width", "العرض الصافي", .5, "len", .05, 20), P("d", "Depth", "العمق", .6, "len", .05, 20),
     P("t", "Concrete thickness", "سُمك الخرسانة", .15, "len", .02, 2), P("cover", "Cover", "الغطاء", "open", [["open", "open"], ["grating", "grating"]]),
     P("slope", "Fall %", "الميل %", 1.0, "num", 0, 50), P("sump", "Sump size (0 = none)", "مقاس البيارة", 0.0, "len", 0, 10),
     P("sump_d", "Sump below channel", "عمق البيارة", .5, "len", .05, 10)], "path", "pit")

add("grating", "Steel grating deck", "أرضية جريتنج", C5, B.grating,
    [Z(3.0, "Top elevation", "منسوب السطح"), P("t", "Grating thickness", "سُمك الجريتنج", .03, "len", .01, .2), P("beam", "Beam depth", "عمق الكمرة", .2, "len", .05, 1),
     P("sp", "Joist spacing", "تباعد الكمرات", 1.5, "len", .3, 20), P("z_grade", "Posts down (0 = no posts)", "طول الأعمدة", 0.0, "len", 0, 100),
     P("post_sp", "Post spacing", "تباعد الأعمدة", 4.0, "len", .5, 50)], "area", "structure", "porous",
    help="Beams and posts block the view, the grating follows the policy.")
add("fence", "Wire mesh fence", "سور شبك", C5, B.fence,
    [Z(), P("h", "Height", "الارتفاع", 2.4, "len", .2, 20), P("sp", "Post spacing", "تباعد القوائم", 3.0, "len", .3, 20), P("post", "Post diameter", "قطر القائم", .06, "len", .02, .5)],
    "path", "structure", "porous")
add("handrail", "Handrail / guardrail", "درابزين", C5, B.handrail,
    [Z(), P("h", "Height", "الارتفاع", 1.1, "len", .3, 3), P("sp", "Post spacing", "تباعد القوائم", 1.5, "len", .3, 10)], "path", "structure", "pass")
add("louver", "Louver bank", "شيش تهوية", C5, B.louver,
    [Z(), P("h", "Height", "الارتفاع", 2.0, "len", .3, 30), P("t", "Depth", "العمق", .15, "len", .03, 1), P("pitch", "Blade pitch", "خطوة الريش", .15, "len", .03, 1)],
    "path", "building", "porous")
add("stair", "Staircase", "سلم", C5, B.stair,
    [Z(), L_(4.0, "Going (plan length)", "الطول في المسقط"), W_(1.0), H_(3.0, label="Total rise", ar="الارتفاع الكلي"), P("riser", "Riser", "ارتفاع الدرجة", .18, "len", .1, .4),
     P("type", "Type", "النوع", "steel", [["steel", "steel, open"], ["concrete", "concrete, solid"]])], cls="structure", occ="porous")
add("ladder", "Ladder", "سلم بحاري", C5, B.ladder,
    [Z(), H_(4.0), W_(.45), P("cage", "Cage", "قفص", "yes", YN)], cls="structure", occ="pass", fit="")
add("truss", "Open truss / bracing", "جمالون / تكتيف مفتوح", C5, B.truss,
    [Z(), L_(6.0), H_(1.5), P("w", "Member size", "مقاس القطاع", .12, "len", .02, 1), P("n", "Bays", "عدد البواكي", 4, "int", 1, 60),
     P("type", "Type", "النوع", "n", [["n", "single diagonals"], ["x", "crossed"]])], "axis", "structure", "porous", fit="L")

ENC = P("enc", "Enclosure", "نوع الغلق", "enclosed", [["enclosed", "enclosed room"], ["louvered", "louvered module"], ["open", "open sided"]])
ROOF = P("roof", "Roof", "السقف", "flat", [["flat", "flat"], ["gable", "pitched"], ["sloped", "sloped"], ["none", "no roof"]])


def _bld(enc, L, W, H, ach, roof):
    return [Z(), L_(L), W_(W), H_(H, label="Eaves height", ar="ارتفاع الحائط"), {**ENC, "d": enc}, {**ROOF, "d": roof},
            P("t", "Wall thickness", "سُمك الحائط", .2, "len", .01, 2), P("door", "Door width (0 = none)", "عرض الباب", 1.2, "len", 0, 10),
            P("cols", "Columns per side (open)", "أعمدة لكل جانب", 3, "int", 2, 40), P("dwarf", "Dwarf wall (open)", "حائط قصير", 0.0, "len", 0, 5),
            P("ach", "Air changes per hour", "تغيير الهواء / ساعة", ach, "num", 0, 1000)]


GH = "Slab, walls and roof become separate items in one group, so each can be edited."
add("building", "Closed building / room", "مبنى / غرفة مغلقة", C6, None, _bld("enclosed", 8.0, 5.0, 3.0, 6, "flat"), cls="building", make="group",
    items=_building, help=GH)
add("shelter", "Open-sided shelter / compressor house", "مظلة ضواغط مفتوحة", C6, None, _bld("open", 12.0, 8.0, 5.0, 100, "gable"), cls="building", make="group",
    items=_building, help=GH)
add("module", "Louvered module", "موديول بشيش تهوية", C6, None, _bld("louvered", 10.0, 6.0, 4.0, 12, "flat"), cls="building", make="group",
    items=_building, help=GH)

LEG = [P("nl", "Legs", "عدد الأرجل", 4, "int", 3, 24), P("dl", "Leg diameter", "قطر الرجل", .2, "len", .02, 2)]


def _clr(d, label="Clear below", ar="الارتفاع الحر تحته"):
    return P("clr", label, ar, d, "len", 0, 60)


add("tank", "Vertical storage tank", "خزان رأسي", C7, B.tank,
    [Z(), D_(8.0), H_(10.0, label="Shell height", ar="ارتفاع البدن"), P("roof", "Roof", "السقف", "cone", [["cone", "cone"], ["dome", "dome"], ["flat", "flat"], ["floating", "floating"]]),
     P("rh", "Roof height (floating: depth)", "ارتفاع السقف", .8, "len", .01, 30), _clr(0.0), P("sup", "Support", "الارتكاز", "base", [["base", "on its base"], ["legs", "legs"]]),
     *LEG], cls="vessel", fit="D", help="Clear below > 0 with legs leaves real open air under the tank.")
add("vessel_v", "Vertical vessel", "وعاء رأسي", C7, B.vessel_v,
    [Z(), D_(2.0), H_(5.0, label="Tan-tan height", ar="الارتفاع بين خطي التماس"), P("head", "Heads", "الرؤوس", "ellipsoidal", HEADS), _clr(1.0),
     P("sup", "Support", "الارتكاز", "legs", [["legs", "legs"], ["skirt", "skirt"], ["none", "none (lugs)"]]), *LEG], cls="vessel", fit="D")
_DR = lambda D, L, c, n=2: [Z(), L_(L, "Tan-tan length", "الطول بين خطي التماس"), D_(D), P("head", "Heads", "الرؤوس", "ellipsoidal", HEADS),  # noqa: E731
                            _clr(c), P("ns", "Saddles", "عدد السروج", n, "int", 0, 12)]
add("drum_h", "Horizontal vessel / drum", "وعاء أفقي", C7, B.drum, _DR(2.0, 6.0, 1.0), "axis", "vessel", fit="drum",
    help="Two clicks: its axis. Open below, between the saddles.")
add("separator", "Horizontal separator", "فاصل أفقي", C7, B.drum, _DR(2.5, 8.0, 1.2), "axis", "vessel", fit="drum")
add("bullet", "Bullet tank", "خزان LPG أفقي", C7, B.drum, [{**q, "d": "hemispherical"} if q["k"] == "head" else q for q in _DR(3.4, 20.0, 1.5)], "axis", "vessel",
    fit="drum")
add("sphere_tank", "Sphere / Hortonsphere", "خزان كروي", C7, B.sphere, [Z(), D_(12.0), _clr(1.5), {**LEG[0], "d": 8}, {**LEG[1], "d": .5}], cls="vessel", fit="D")


def _col(tiers, npl):
    return [Z(), P("tiers", "Tiers, bottom to top (D x H)", "الأجزاء من تحت (قطر × ارتفاع)", tiers, "text"), P("cone", "Cone between tiers", "مخروط الانتقال", .5, "len", 0, 10),
            _clr(1.5, "Skirt height", "ارتفاع التنورة"), P("np", "Platforms", "عدد المنصات", npl, "int", 0, 20), P("wp", "Platform width", "عرض المنصة", 1.0, "len", .3, 5)]


add("column", "Column / tower", "برج", C7, B.column, _col("2.4x8; 1.8x10", 2), cls="vessel", fit="", help="Type tiers like 3x10; 2x8.")
add("reactor", "Reactor", "مفاعل", C7, B.column, _col("3x8", 1), cls="vessel", fit="")
add("stack", "Stack", "مدخنة", C7, B.stack, [Z(), D_(1.5, "Bottom diameter", "القطر من تحت"), P("D2", "Top diameter", "القطر من فوق", 1.2, "len", .02, 50), H_(25.0)], cls="vessel", fit="D")
add("flare", "Flare stack", "شعلة", C7, B.stack,
    [Z(), D_(.8, "Bottom diameter", "القطر من تحت"), P("D2", "Top diameter", "القطر من فوق", .6, "len", .02, 50), H_(40.0), P("tip", "Tip diameter", "قطر الطرف", .9, "len", .05, 10),
     P("guy", "Guy wires", "شدادات", 1, "int", 0, 1)], cls="vessel", fit="D")

for _k, _n, _a, _d in (("box", "Box / package", "صندوق / وحدة", (3, 2, 2, 0)), ("cabinet", "Cabinet / panel", "كابينة / لوحة", (.8, .6, 2.1, 0)),
                       ("control_shelter", "Control shelter", "كشك تحكم", (6, 3, 3, .5)), ("ehouse", "E-house", "غرفة كهرباء جاهزة", (12, 4, 3.5, 1.2))):
    add(_k, _n, _a, C8, B.block, [Z(), L_(float(_d[0])), W_(float(_d[1])), H_(float(_d[2])), _clr(float(_d[3]))], box="box" if not _d[3] else "parts",
        cls="building" if _k in ("control_shelter", "ehouse") else "equipment")
add("transformer", "Transformer", "محول كهرباء", C8, B.transformer, [Z(), L_(3.0), W_(2.4), H_(2.8)])
add("skid", "Equipment skid", "سكيد معدات", C8, B.skid, [Z(), L_(5.0), W_(2.2), P("beam", "Frame depth", "عمق الإطار", .2, "len", .05, 1),
                                                       P("H", "Block height (0 = frame only)", "ارتفاع الكتلة", 2.0, "len", 0, 30)], box="parts")
add("hex_st", "Shell & tube exchanger", "مبادل حراري", C8, B.exchanger, [Z(), L_(6.0), D_(1.0, "Shell diameter", "قطر البدن"), _clr(.8)], "axis", "vessel", fit="drum0")
add("finfan", "Air cooler (fin-fan)", "مبرد هوائي", C8, B.finfan,
    [Z(), L_(9.0), W_(4.0), P("elev", "Bundle underside", "أسفل الحزمة", 4.0, "len", 1, 60), P("h", "Bundle height", "ارتفاع الحزمة", .8, "len", .1, 5),
     P("nf", "Fans", "عدد المراوح", 2, "int", 1, 12), P("df", "Fan diameter", "قطر المروحة", 3.0, "len", .3, 10), P("deck", "Fan deck", "منصة المراوح", "no", YN)])
for _k, _n, _a, _d in (("pump", "Pump", "مضخة", (2.2, .8, 1.1)), ("compressor", "Compressor", "ضاغط", (7, 3, 3)), ("turbine", "Turbine", "توربينة", (6, 2.5, 3)),
                       ("motor", "Motor", "موتور", (1.4, .8, 1.0)), ("generator", "Generator", "مولد", (5, 2, 2.4))):
    add(_k, _n, _a, C9, B.rotating, [Z(), L_(float(_d[0])), W_(float(_d[1])), H_(float(_d[2])),
                                    P("style", "Detail", "التفاصيل", "parts", [["parts", "base + driver + casing"], ["block", "one block"]])],
        help="Has leak points at the shaft seal and the nozzles." if _k in ("pump", "compressor") else "")
add("pump_skid", "Pump skid", "سكيد مضخات", C9, None, [Z(), L_(3.2), W_(2.4), H_(1.2, label="Pump height", ar="ارتفاع المضخة"), P("n", "Pumps", "عدد المضخات", 2, "int", 1, 8)],
    make="group", items=_pump_skid, help=GH.replace("Slab, walls and roof", "Skid and pumps"))

TIERS = P("tiers", "Tier levels (top of beam)", "مناسيب الأدوار", "4.5; 6", "text")
SEC = [P("c", "Column size", "مقاس العمود", .3, "len", .05, 2), P("b", "Beam depth", "عمق الكمرة", .3, "len", .05, 2)]
add("rack_bent", "Pipe-rack bent (portal frame)", "فريم حامل مواسير", C10, B.rack_bent, [Z(), W_(6.0, "Clear span", "البحر الصافي"), TIERS, *SEC,
                                                                                    P("over", "Columns above last tier", "زيادة العمود", 0.0, "len", 0, 10)],
    "axis", "structure", box="parts", fit="W", help="Two columns and one beam per tier; everything between them is open.")
add("rack_beams", "Rack longitudinal beams", "كمرات طولية", C10, B.beams, [Z(), L_(6.0), W_(6.3, "Distance between beams", "المسافة"), TIERS, SEC[1]], "axis", "structure", box="parts",
    fit="L")
add("rack", "Pipe rack with pipes", "حامل مواسير كامل", C10, None,
    [Z(), L_(18.0), W_(6.0, "Clear span", "البحر الصافي"), P("bay", "Bay spacing", "المسافة بين الفريمات", 6.0, "len", 1, 30), TIERS, *SEC,
     P("n", "Pipes per tier", "مواسير لكل دور", 4, "int", 0, 60), DN(150), INS, P("pitch", "Pipe spacing (0 = auto)", "تباعد المواسير", 0.0, "len", 0, 10)],
    "axis", "structure", make="group", items=_rack, fit="L", help="Bents, beams and pipes become separate items in one group.")
add("bundle", "Pipe bundle", "حزمة مواسير", C10, B.bundle, [CL(3.2), DN(100), INS, P("n", "Pipes", "عدد المواسير", 4, "int", 1, 60), P("pitch", "Spacing", "التباعد", .3, "len", .02, 5)],
    "path", "pipe", "porous", help="The pipes themselves block the view, the gaps stay open.")

add("pipe_run", "Pipe", "ماسورة", C11, None,
    [P("z0", "Elevation (start)", "المنسوب عند البداية", 3.2), P("z2", "Elevation at the end (empty = level)", "المنسوب عند النهاية", "", "text"),
     P("ref", "Elevation is", "المنسوب هو", "cl", [["cl", "centre line"], ["bop", "bottom of pipe"], ["top", "top of pipe"]]), DN(150),
     P("od", "Own outside diameter (0 = by size)", "قطر خارجي خاص", 0.0, "len", 0, 5), INS, P("bend", "Elbow radius (x OD, 0 = sharp)", "نصف قطر الكوع", 1.5, "num", 0, 20),
     P("fluid", "Fluid / line tag", "المائع / الخط", "", "text")], "path", "pipe", make="run", items=_pipe, box="parts",
    help="Straight, bent or sloping. Size table: ASME B36.10M.")
add("elbow", "Elbow", "كوع", C11, B.elbow, [CL(), DN(), P("ang", "Angle", "الزاوية", 90.0, "num", 5, 175),
                                          P("type", "Type", "النوع", "long", [["long", "long radius"], ["short", "short radius"], ["miter", "mitred"], ["custom", "own radius"]]),
                                          P("R", "Own radius", "نصف القطر الخاص", .3, "len", .01, 20), P("to", "Turns", "الاتجاه", "side", TO), INS], cls="pipe", fit="")
add("tee", "Tee / branch", "تي", C11, B.tee, [CL(), DN(), DN(100, "dn2", "Branch size", "مقاس الفرع"), P("ang", "Branch angle", "زاوية الفرع", 90.0, "num", 30, 90),
                                             P("to", "Branch goes", "اتجاه الفرع", "side", TO), INS], cls="pipe", fit="")
add("lateral", "Lateral 45°", "فرع 45°", C11, B.tee, [CL(), DN(), DN(100, "dn2", "Branch size", "مقاس الفرع"), P("ang", "Branch angle", "زاوية الفرع", 45.0, "num", 30, 90),
                                                   P("to", "Branch goes", "اتجاه الفرع", "side", TO), INS], cls="pipe", fit="")
add("reducer", "Reducer", "مسلوب", C11, B.reducer, [CL(), DN(200), DN(150, "dn2", "Second size", "المقاس الثاني"),
                                                  P("type", "Type", "النوع", "concentric", [["concentric", "concentric"], ["flat bottom", "eccentric, flat bottom"], ["flat top", "eccentric, flat top"]]),
                                                  P("Lr", "Length (0 = standard)", "الطول", 0.0, "len", 0, 10), P("ax", "Axis", "المحور", "h", AX), INS,
                                                  P("od1", "Drawn OD 1 (0 = by size)", "القطر المرسوم ١", 0.0, "len", 0, 5), P("od2", "Drawn OD 2 (0 = by size)", "القطر المرسوم ٢", 0.0, "len", 0, 5),
                                                  P("off", "End 2 sideways", "إزاحة الطرف الثاني", 0.0, "len", -5, 5)], cls="pipe", fit="",
    help="Click inside the reducer drawn in the plan: it takes its two ends, length and angle. Or drag from one end to the other.")
NECK = [P("c1", "Pipe flange and neck at end 1", "الفلانشة المقابلة ورقبتها ١", 0.0, "len", 0, 3), P("c2", "Pipe flange and neck at end 2", "الفلانشة المقابلة ورقبتها ٢", 0.0, "len", 0, 3)]
for _k, _n, _a, _d in (("flange", "Flange joint", "فلانشة", "pair"), ("blind", "Blind flange", "فلانشة عمياء", "blind"), ("cap", "End cap", "طبة", "cap")):
    add(_k, _n, _a, C11, B.flange, [CL(), DN(), P("type", "Type", "النوع", _d, [["pair", "flange pair"], ["blind", "blind flange"], ["cap", "end cap"]]), P("cls", "Class", "الفئة", 300, CLS),
                                   P("ax", "Axis", "المحور", "h", AX), P("ODf", "Drawn flange OD (0 = by class)", "قطر الفلانشة المرسوم", 0.0, "len", 0, 6),
                                   P("tk", "Drawn thickness (0 = by class)", "السُمك المرسوم", 0.0, "len", 0, 2), *NECK], cls="pipe", fit="")

for _k, _n, _a in (("gate", "Gate valve", "محبس بوابة"), ("globe", "Globe valve", "محبس جلوب"), ("ball", "Ball valve", "محبس كروي"), ("butterfly", "Butterfly valve", "محبس فراشة"),
                   ("check", "Check valve", "محبس عدم رجوع"), ("cv", "Control valve (CV)", "محبس تحكم"), ("esdv", "ESDV", "محبس طوارئ ESDV"), ("sdv", "SDV", "محبس إغلاق SDV"),
                   ("bdv", "BDV", "محبس تفريغ BDV"), ("psv", "PSV / PRV", "صمام أمان PSV")):
    add("v_" + _k, _n, _a, C12, B.valve, [CL(), DN(), P("cls", "Class", "الفئة", 300, CLS), P("ends", "Ends", "الأطراف", "flanged", [["flanged", "flanged"], ["welded", "welded"]]),
                                         P("Lv", "Length, end to end (0 = standard)", "الطول", 0.0, "len", 0, 10), P("stem", "Stem", "اتجاه الساق", "up", STEM), P("ax", "Pipe is", "الماسورة", "h", AX),
                                         P("fluid", "Fluid", "المائع", "", "text"), P("ODf", "Drawn flange OD (0 = by class)", "قطر الفلانشة المرسوم", 0.0, "len", 0, 6),
                                         P("tk", "Drawn flange thickness (0 = by class)", "سُمك الفلانشة المرسوم", 0.0, "len", 0, 2), *NECK], cls="valve", fit="", help="Click a pipe: it takes its direction, size and elevation.")

add("manifold", "Manifold", "مانيفولد", C13, B.manifold, [CL(), DN(200, label="Header size", ar="مقاس الهيدر"), DN(100, "dn2", "Branch size", "مقاس الفرع"), P("n", "Branches", "عدد الفروع", 4, "int", 1, 40),
                                                       P("sp", "Branch spacing", "تباعد الفروع", .6, "len", .05, 10), P("Lb", "Branch length", "طول الفرع", .6, "len", .1, 20),
                                                       P("ax", "Branches go", "اتجاه الفروع", "side", [["side", "in plan"], ["up", "up"]]), INS], cls="pipe", fit="")
add("metering", "Metering skid", "سكيد عدادات", C13, B.metering, [Z(), L_(6.0), W_(2.4), P("n", "Meter runs", "عدد الخطوط", 2, "int", 1, 8), DN(150), P("zc", "Centre line above base", "ارتفاع المحور", .9, "len", .3, 5)])
for _k, _n, _a in (("pig_launcher", "Pig launcher", "قاذف بيج"), ("pig_receiver", "Pig receiver", "مستقبل بيج")):
    add(_k, _n, _a, C13, B.pig, [Z(), L_(6.0), DN(300, label="Line size", ar="مقاس الخط"), DN(400, "dnb", "Barrel size", "مقاس البرميل"), P("zc", "Centre line height", "ارتفاع المحور", 1.1, "len", .3, 10)],
        "axis", "vessel", fit="L")
add("hose_station", "Hose station", "محطة خرطوم", C13, B.hose, [Z()], fit="")
add("loading_arm", "Loading arm", "ذراع تحميل", C13, B.loading_arm, [Z(), DN(100), H_(3.0, label="Riser height", ar="ارتفاع العمود"), P("reach", "Reach", "المدى", 4.0, "len", .5, 20)], fit="")
add("vent", "Vent", "فنت", C13, B.vent, [Z(), DN(50), H_(3.0)], cls="pipe", fit="")
add("drain", "Open drain", "درين", C13, B.vent, [Z(), DN(80), H_(.3)], cls="pipe", fit="")

HAZ = [["all", "fire and gas"], ["fire", "fire only"], ["gas", "gas only"]]
ZP = [Z(0.0, "Floor", "الأرضية"), H_(6.0), P("grade", "Risk grade (empty = ranked)", "درجة الخطورة", "", "text")]
add("zone_fire", "Fire zone", "منطقة حريق", C14, None, ZP, "area", "zone", "pass", "none", make="zone")
add("zone_gas", "Gas zone", "منطقة غاز", C14, None, [*ZP, P("auto_h", "Height follows the gas buoyancy", "الارتفاع حسب كثافة الغاز", "yes", YN)], "area", "zone", "pass", "none", make="zone")
add("zone_all", "Fire and gas zone", "منطقة حريق وغاز", C14, None, ZP, "area", "zone", "pass", "none", make="zone")
add("null_zone", "Null-zone (excluded volume)", "منطقة مستبعدة", C14, None, [Z(0.0, "Floor", "الأرضية"), H_(3.0), P("reason", "Reason", "السبب", "No leak sources inside this volume", "text")],
    "area", "zone", "null", "none", make="zone", help="Belongs to the zone it lies in.")
add("leak", "Leak source", "مصدر تسريب", C14, None,
    [P("z0", "Elevation", "المنسوب", 1.0), P("cat", "Category", "النوع", "flange", [[c, c.replace("_", " ")] for c in ("flange", "valve", "seal", "vent", "drain", "small_bore", "closure", "instrument", "other")]),
     P("fluid", "Fluid", "المائع", "", "text")], "point", "leak", "pass", "none", make="leak", fit="")
