"""Geometry Doctor: finds what is wrong in the drawing lines and in the traced model, and repairs it on request.

``check(session, graph=None)`` returns findings: ``{key, code, level, text, ids, at, value, fix}`` - ``fix`` is the text of
the one-click repair ("" = information only). ``fix(session, keys)`` repairs them (all in one undoable step) and returns
what was done. Drawing gaps are closed with ``session.bridges``: the DXF itself is never changed.
"""
from __future__ import annotations

import math

from . import cad_convert as K
from . import edit_ops as EO
from . import geom_ops as GO
from . import surface_graph as SG
from . import trace_ops as T
from .tolerances import WORLD


def _find(code, level, text, ids=(), at=None, value=None, fix="", key=None):
    return {"key": key or code + ":" + ",".join(ids), "code": code, "level": level, "text": text, "ids": list(ids),
            "at": at, "value": value, "fix": fix}


def check_model(s, tol=None) -> list:
    """Findings of the items."""
    tol = WORLD["simplify"] if tol is None else tol
    out, seen = [], {}
    by = {i.id for i in s.items}
    fixes = {"delete": "Remove it", "height": "Set the standard height", "untangle": "Untangle"}
    for it in s.items:
        if it.candidate:
            continue
        fp = it.footprint()
        at = list(fp[0]) if fp else None
        for q in K.item_issues(it):
            out.append(_find(q["code"], "error", f"{it.name}: {q['text']}", [it.id], at, fix=fixes.get(q["fix"], "")))
        if it.parent and it.parent not in by:
            out.append(_find("orphan", "error", f"{it.name}: its parent '{it.parent}' does not exist.", [it.id], at,
                             fix="Make it stand alone"))
        if it.kind == "prism" and len(it.pts) >= 3 and not SG.self_crossing(it.pts):
            sh = [i for i in range(len(it.pts)) if math.dist(it.pts[i - 1], it.pts[i]) < WORLD["short_edge"]]
            if sh:
                out.append(_find("short_edge", "warn", f"{it.name}: {len(sh)} side(s) of zero length.", [it.id],
                                 list(it.pts[sh[0]]), len(sh), "Remove them"))
            elif not it.ctrl:
                n = len(it.pts) - len(GO.douglas_peucker(it.pts, tol, True)) + \
                    sum(len(h) - len(GO.douglas_peucker(h, tol, True)) for h in it.holes)
                if n:
                    out.append(_find("redundant", "info", f"{it.name}: {n} corner(s) that change the outline by less than "
                                     f"{tol * 1000:g} mm.", [it.id], at, n, "Simplify"))
            if SG.area(it.pts) < 0 or any(SG.area(h) > 0 for h in it.holes):
                out.append(_find("winding", "info", f"{it.name}: the outline runs clockwise.", [it.id], at,
                                 fix="Reverse it"))
            bad = [h for h in it.holes if not SG.inside_poly(h, it.pts) or SG.self_crossing(h)]
            if bad:
                out.append(_find("hole_outside", "error", f"{it.name}: {len(bad)} opening(s) reach outside the outline.",
                                 [it.id], list(bad[0][0]), len(bad), "Cut them properly"))
        if it.kind in ("run", "ref"):
            z = [p[2] for p in it.path]
            for i in range(1, len(z) - 1):     # one point off its two equal neighbours: a slip, not a riser
                a, b, c = it.path[i - 1], it.path[i], it.path[i + 1]
                if abs(z[i - 1] - z[i + 1]) < 1e-6 < abs(z[i] - z[i - 1]) and math.dist(a[:2], b[:2]) > 1e-3 and \
                        math.dist(b[:2], c[:2]) > 1e-3:
                    out.append(_find("stray_z", "warn", f"{it.name}: one point is at Z {z[i]:g} between points at Z "
                                     f"{z[i - 1]:g}.", [it.id], [b[0], b[1]], z[i], "Level it", f"stray_z:{it.id}"))
                    break
        if it.kind == "ref" and not it.closed and len(it.path) > 3:
            d = math.dist(it.path[0][:2], it.path[-1][:2])
            if d <= WORLD["gap"]:
                out.append(_find("open_loop", "warn", f"{it.name}: the loop is open by {d * 1000:.1f} mm.", [it.id],
                                 list(it.path[-1][:2]), d, "Close it"))
        a, b = it.zrange()
        key = (it.kind, it.cls, round(a, 3), round(b, 3), round(it.od, 3),
               tuple(sorted((round(p[0], 3), round(p[1], 3)) for p in SG.simplify(fp))) if len(fp) > 2 else
               tuple((round(p[0], 3), round(p[1], 3)) for p in fp))
        if key in seen:
            out.append(_find("duplicate", "warn", f"{it.name} lies exactly on {seen[key]}.", [it.id], at,
                             fix="Remove the copy"))
        else:
            seen[key] = it.name
    return out


def check_drawing(s, graph=None, max_gap=None) -> list:
    """Findings of the drawing lines (information, and the gaps that keep areas open)."""
    out = [_find(w["code"], w["level"], w["text"], key="file:" + w["code"]) for w in s.info.get("warnings", [])]
    if graph is None:
        return out
    if graph.overlaps:
        out.append(_find("overlap", "info", f"{graph.overlaps} piece(s) of line lie on top of other lines. Tracing counts "
                         "them once.", value=int(graph.overlaps)))
    if graph.closure.any():
        out.append(_find("closed_gaps", "info", f"{int(graph.closure.sum())} gap(s) up to {graph.gap * 1000:g} mm are closed "
                         "by the tracing (magenta).", value=int(graph.closure.sum())))
    for q in T.gaps(graph, max_gap, limit=100):
        out.append(_find("micro_gap", "warn", f"Open gap of {q['d'] * 1000:.1f} mm.", at=q["a"], value=q["d"], fix="Bridge it",
                         key="gap:" + ",".join(f"{v:.5f}" for v in (*q["a"], *q["b"]))))
    if s.bridges:
        out.append(_find("bridges", "info", f"{len(s.bridges)} gap(s) were bridged by you.", value=len(s.bridges),
                         fix="Remove the bridges"))
    return out


def check(s, graph=None, tol=None, max_gap=None) -> list:
    order = {"error": 0, "warn": 1, "info": 2}
    return sorted(check_model(s, tol) + check_drawing(s, graph, max_gap), key=lambda f: order[f["level"]])


def add_bridges(s, lines) -> int:
    """Close gaps of the drawing with straight lines [[x1, y1, x2, y2]] -> how many are new."""
    have = {tuple(round(v, 4) for v in b) for b in s.bridges}
    new = [[round(float(v), 5) for v in b] for b in lines
           if tuple(round(float(v), 4) for v in b) not in have and math.dist(b[:2], b[2:]) > 1e-9]
    s.bridges = s.bridges + new
    return len(new)


def fix(s, keys, tol=None) -> list:
    """Repair the findings with these keys; '*' = everything that has a repair in the model."""
    done, tol = [], WORLD["simplify"] if tol is None else tol
    want = set(keys)
    gaps = [k for k in want if k.startswith("gap:")]
    if gaps:
        n = add_bridges(s, [[float(v) for v in k[4:].split(",")] for k in gaps])
        done.append(f"{n} gap(s) bridged")
    if "bridges:" in want:
        s.bridges = []
        done.append("Bridges removed")
    for _ in range(4):      # a repair can uncover the next finding of the same item
        todo = [f for f in check_model(s, tol) if f["fix"] and ("*" in want or f["key"] in want)]
        if not todo:
            break
        for f in todo:
            it = next((i for i in s.items if i.id == f["ids"][0]), None)
            if it is None or it.lock:
                continue
            m = _fix_one(s, it, f["code"], tol)
            if m:
                done.append(m)
        if "*" not in want:
            break
    K.resolve_relations(s)
    return done


def _fix_one(s, it, code, tol):
    if code in ("crossing", "mesh", "degenerate", "flat"):
        return K.repair_item(s, it)
    if code == "orphan":
        it.parent, it.mode = "", "solid"
        return f"{it.id}: stands alone now"
    if code in ("redundant", "short_edge"):
        EO._simplify(s, [it], {"tol": tol if code == "redundant" else WORLD["short_edge"]}, None)
        return f"{it.id}: outline simplified"
    if code == "winding":
        if SG.area(it.pts) < 0:
            EO._flip(s, [it], {}, None)
        it.holes = [[list(p) for p in (h if SG.area(h) < 0 else h[::-1])] for h in it.holes]
        return f"{it.id}: direction corrected"
    if code == "hole_outside":
        clean = [h for h in it.holes if len(h) >= 3]
        r = GO.boolean([(it.pts, [])], [(q, []) for h in clean for q in (SG.untangle(h) or [])], "difference")
        if r:
            EO.set_region(it, r[0])
            for q in r[1:]:
                EO.set_region(EO.clone(s, it), q)
        return f"{it.id}: openings cut"
    if code == "stray_z":
        P = [list(p) for p in it.path]
        for i in range(1, len(P) - 1):
            if abs(P[i - 1][2] - P[i + 1][2]) < 1e-6:
                P[i][2] = P[i - 1][2]
        it.path = P
        return f"{it.id}: levelled"
    if code == "open_loop":
        EO._close(s, [it], {}, None)
        return f"{it.id}: loop closed"
    if code == "duplicate":
        for c in s.items:
            if c.parent == it.id:
                c.parent, c.mode = "", "solid"
        s.items.remove(it)
        return f"{it.id}: copy removed"
    return ""
