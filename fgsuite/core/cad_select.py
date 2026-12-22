"""Picking and selecting the raw DXF entities (sub-entities of nested blocks included), headless.

``Selector(session)`` holds the visible, unlocked drawing lines in local metres behind an R-tree. Ids are the indexes
of ``cad.DrawingIndex.polys`` (the page draws the same polylines), so they stay valid until the file changes.
Hidden, frozen and locked layers are never returned.
"""
from __future__ import annotations

import math

import numpy as np

from . import cad as C
from . import surface_graph as SG
from .spatial import BoxTree


def selector_key(s):
    st = s.cad_settings()
    return (s.source, st.units, st.origin_x, st.origin_y, st.rot_deg, tuple(st.window or ()),
            tuple(sorted(l for l, r in s.roles.items() if r == "hide")), tuple(sorted(s.locked)))


class Selector:
    def __init__(self, s):
        from . import cad_convert as K
        self.idx = idx = C.get_index(s.source)
        st = s.cad_settings()
        tf = st.transform()
        c, n = math.cos(math.radians(tf.rot_deg)), math.sin(math.radians(tf.rot_deg))
        R_ = np.array([[c, n], [-n, c]]) * tf.scale
        o = np.array([tf.origin_x, tf.origin_y])
        self.scale, self.tf = tf.scale, tf
        skip = {l.lower() for l, r in s.roles.items() if r == "hide"} | {l.lower() for l in s.locked}
        self.ids = K._visible_ids(idx, skip, st.window)          # row -> id
        self.row = {int(i): k for k, i in enumerate(self.ids)}
        self.polys = [(idx.polys[i] - o) @ R_ for i in self.ids]
        self.box = np.array([[*q.min(0), *q.max(0)] for q in self.polys], float).reshape(-1, 4)
        self.tree = BoxTree(self.box)

    # ------------------------------------------------------------------ one entity
    def info(self, k, d=None) -> dict:
        i = int(self.ids[k])
        x = self.idx
        out = {"id": i, "layer": str(x.layers[i]), "type": x.types[i], "handle": x.handles[i], "block": x.blocks[i],
               "closed": bool(x.closed[i]), "length": round(self._length(k), 4)}
        if d is not None:
            out["d"] = round(d, 6)
        return out

    def _length(self, k):
        q = self.polys[k]
        return float(np.hypot(*(q[1:] - q[:-1]).T).sum())

    def _dist(self, k, x, y):
        q = self.polys[k]
        A, D = q[:-1], q[1:] - q[:-1]
        t = np.clip(((x - A[:, 0]) * D[:, 0] + (y - A[:, 1]) * D[:, 1]) / np.maximum((D ** 2).sum(1), 1e-30), 0, 1)
        return float(np.hypot(A[:, 0] + t * D[:, 0] - x, A[:, 1] + t * D[:, 1] - y).min())

    def pick(self, x, y, r, limit=30) -> list:
        """Everything within r of the point, nearest first (then the shorter one): Tab goes through this list."""
        out = []
        for k in self.tree.query(x - r, y - r, x + r, y + r).tolist():
            d = self._dist(k, x, y)
            if d <= r:
                out.append((d, k))
        q = r * 0.1                 # nearly the same distance: the smaller entity first
        out.sort(key=lambda t: (int(t[0] / q) if q > 0 else 0, self._length(t[1])))
        return [self.info(k, d) for d, k in out[:limit]]

    # ------------------------------------------------------------------ areas
    def in_box(self, x0, y0, x1, y1, crossing) -> list:
        x0, x1, y0, y1 = min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)
        k = self.tree.query(x0, y0, x1, y1)
        if not len(k):
            return []
        b = self.box[k]
        inside = (b[:, 0] >= x0) & (b[:, 2] <= x1) & (b[:, 1] >= y0) & (b[:, 3] <= y1)
        if crossing:
            ring = np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]])
            for j in np.nonzero(~inside)[0].tolist():
                q = self.polys[k[j]]
                inside[j] = bool(((q[:, 0] >= x0) & (q[:, 0] <= x1) & (q[:, 1] >= y0) & (q[:, 1] <= y1)).any()) or \
                    _cross(q, np.vstack([ring, ring[:1]]))
        return [int(i) for i in self.ids[k[inside]]]

    def in_polygon(self, ring, crossing) -> list:
        """Lasso / polygon: entities inside the outline (crossing: also the ones it touches)."""
        P = np.asarray([p[:2] for p in ring], float)
        k = self.tree.query(*P.min(0), *P.max(0))
        out = []
        for j in k.tolist():
            q = self.polys[j]
            ins = np.fromiter((SG._pip_np(x, y, P) for x, y in q), bool, len(q))
            cut = _cross(q, np.vstack([P, P[:1]]))
            if ins.all() and not cut or crossing and (ins.any() or cut):
                out.append(int(self.ids[j]))
        return out

    def fence(self, path) -> list:
        """Entities crossed by an open line."""
        P = np.asarray([p[:2] for p in path], float)
        k = self.tree.query(*P.min(0), *P.max(0))
        return [int(self.ids[j]) for j in k.tolist() if _cross(self.polys[j], P)]

    # ------------------------------------------------------------------ more like this
    def similar(self, ids) -> list:
        """Same type, same layer and nearly the same size (2 %) as any of the given entities."""
        x = self.idx
        want = {}
        for i in ids:
            if i in self.row:
                want.setdefault((x.types[i], str(x.layers[i]), bool(x.closed[i])), []).append(self._length(self.row[i]))
        return [int(i) for k, i in enumerate(self.ids.tolist())
                if (ls := want.get((x.types[i], str(x.layers[i]), bool(x.closed[i])))) and
                any(abs(self._length(k) - v) <= 0.02 * v + 1e-6 for v in ls)]

    def by_layer(self, ids) -> list:
        lay = {str(self.idx.layers[i]) for i in ids}
        return [int(i) for i in self.ids if str(self.idx.layers[i]) in lay]

    def block_of(self, ids) -> list:
        """The whole block reference(s) (or the other pieces of the same entity) around the picked pieces."""
        h = {self.idx.handles[i] for i in ids}
        return [int(i) for i in self.ids if self.idx.handles[i] in h]

    def connected(self, ids, tol=0.01, limit=20000) -> list:
        """Everything joined end to end (or end to side) with the given entities."""
        todo = [self.row[i] for i in ids if i in self.row]
        seen = set(todo)
        while todo and len(seen) < limit:
            k = todo.pop()
            q = self.polys[k]
            closed = float(np.hypot(*(q[0] - q[-1]))) <= tol
            b = self.box[k]
            for j in self.tree.query(b[0] - tol, b[1] - tol, b[2] + tol, b[3] + tol).tolist():
                if j in seen:
                    continue
                p = self.polys[j]
                cl2 = float(np.hypot(*(p[0] - p[-1]))) <= tol
                if any(self._dist(j, *e) <= tol for e in ([] if closed else [q[0], q[-1]])) or \
                        any(self._dist(k, *e) <= tol for e in ([] if cl2 else [p[0], p[-1]])):
                    seen.add(j)
                    todo.append(j)
        return sorted(int(self.ids[k]) for k in seen)

    # ------------------------------------------------------------------ geometry for the other engines
    def segments_near(self, x0, y0, x1, y1) -> np.ndarray:
        """(N, 4) drawing segments of the entities touching the box (cutting edges of Trim / Extend)."""
        k = self.tree.query(x0, y0, x1, y1)
        return SG.polylines_to_segments([self.polys[j] for j in k.tolist()])

    def geometry(self, ids) -> list:
        """[{circle: [x, y, r]} | {pts, closed}, layer] of the entities, for the type registry."""
        out = []
        for i in ids:
            if i not in self.row:
                continue
            q = self.polys[self.row[i]]
            c = self.idx.circles[i]
            lay = str(self.idx.layers[i])
            if c is not None:
                x, y = self.tf.to_local(c[0], c[1])
                out.append({"circle": [x, y, c[2] * self.scale], "layer": lay})
            else:
                cl = bool(self.idx.closed[i]) or float(np.hypot(*(q[0] - q[-1]))) < 1e-6
                p = [tuple(map(float, v)) for v in q]
                if cl and len(p) > 1 and math.dist(p[0], p[-1]) < 1e-6:
                    p.pop()
                out.append({"pts": p, "closed": cl and len(p) > 2, "layer": lay})
        return out


def _cross(q, P) -> bool:
    """Does the polyline q cross or touch the polyline P?"""
    A, B, C_, D = q[:-1, None], q[1:, None], P[None, :-1], P[None, 1:]

    def o(a, b, c):
        return (b[..., 0] - a[..., 0]) * (c[..., 1] - a[..., 1]) - (b[..., 1] - a[..., 1]) * (c[..., 0] - a[..., 0])
    m = (np.maximum(A, B) >= np.minimum(C_, D)).all(-1) & (np.maximum(C_, D) >= np.minimum(A, B)).all(-1)
    return bool((m & (o(A, B, C_) * o(A, B, D) <= 0) & (o(C_, D, A) * o(C_, D, B) <= 0)).any())


def connected_items(items, ids, tol=0.02, plan=False) -> list:
    """Ids of the pipes, valves and in-line parts that make one connected run with the given items: an end (or the centre
    of an in-line part) lies on the axis of the next one within its radius. Members of one group belong together too.
    ``plan``: seen from above, whatever the levels are (to find the parts that should get the level of a pipe)."""
    def axis(it):
        return [(p[0], p[1], 0.0) for p in line(it)] if plan else line(it)

    def line(it):
        if it.kind == "run" or (it.kind == "asset" and it.path):
            return [tuple(map(float, (*p, it.z)[:3] if len(p) < 3 else p[:3])) for p in it.path]
        if it.kind == "pipe":
            return [(it.x1, it.y1, it.z), (it.x2, it.y2, it.z)]
        if it.kind == "asset" and it.cls in ("pipe", "valve"):          # a fitting reaches from end to end
            c, s = math.cos(math.radians(it.rot)), math.sin(math.radians(it.rot))
            u = [(p[0] - it.x) * c + (p[1] - it.y) * s for p in it.footprint()]
            if u and max(u) - min(u) > 1e-6:
                return [(it.x + k * c, it.y + k * s, it.z) for k in (min(u), max(u))]
        return [(it.x, it.y, it.z)] if it.kind in ("valve", "asset") else []

    def dist(p, A):
        if len(A) == 1:
            return math.dist(p, A[0])
        best = math.inf
        for a, b in zip(A, A[1:]):
            d = [b[i] - a[i] for i in range(3)]
            n = sum(v * v for v in d)
            t = 0.0 if n < 1e-18 else max(0.0, min(1.0, sum((p[i] - a[i]) * d[i] for i in range(3)) / n))
            best = min(best, math.dist(p, [a[i] + t * d[i] for i in range(3)]))
        return best

    ax = {it.id: A for it in items if (A := axis(it))}
    by = {it.id: it for it in items}
    seen, todo = {i for i in ids if i in by}, [i for i in ids if i in by]
    while todo:
        a = by[todo.pop()]
        A = ax.get(a.id, [])
        for b in items:
            if b.id in seen:
                continue
            ok = bool(a.group) and a.group == b.group
            if not ok and A and b.id in ax and (len(A) > 1 or len(ax[b.id]) > 1):
                B, r = ax[b.id], max(float(getattr(a, "od", 0) or 0), float(getattr(b, "od", 0) or 0)) / 2 + tol
                ok = any(dist(p, B) <= r for p in (A[0], A[-1])) or any(dist(p, A) <= r for p in (B[0], B[-1]))
            if ok:
                seen.add(b.id)
                todo.append(b.id)
    return [it.id for it in items if it.id in seen]
