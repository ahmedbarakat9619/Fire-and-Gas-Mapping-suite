"""Static R-tree over boxes (Sort-Tile-Recursive packing, numpy): the spatial index of the picks and selections.

``BoxTree(boxes)`` takes (N, 4) x0 y0 x1 y1; ``query(x0, y0, x1, y1)`` returns the ids of the touching boxes. A query
visits only the branches it needs, so its time depends on the hits, not on the size of the drawing."""
from __future__ import annotations

import numpy as np

FANOUT = 16


class BoxTree:
    def __init__(self, boxes):
        B = np.asarray(boxes, float).reshape(-1, 4)
        self.n = n = len(B)
        self.levels = []   # from the leaves up: boxes of each level; children of node k are k*FANOUT .. +FANOUT
        self.order = np.zeros(0, np.int64)
        if not n:
            return
        cx, cy = (B[:, 0] + B[:, 2]) / 2, (B[:, 1] + B[:, 3]) / 2
        slabs = max(1, int(np.ceil(np.sqrt(np.ceil(n / FANOUT)))))
        o = np.argsort(cx, kind="stable")
        rank = np.empty(n, np.int64)
        rank[o] = np.arange(n) // (slabs * FANOUT)
        self.order = np.lexsort((cy, rank))
        lev = B[self.order]
        self.levels.append(lev)
        while len(lev) > FANOUT:
            m = (len(lev) + FANOUT - 1) // FANOUT
            st = np.arange(m) * FANOUT
            lev = np.stack([np.minimum.reduceat(lev[:, 0], st), np.minimum.reduceat(lev[:, 1], st),
                            np.maximum.reduceat(lev[:, 2], st), np.maximum.reduceat(lev[:, 3], st)], 1)
            self.levels.append(lev)

    def query(self, x0, y0, x1, y1) -> np.ndarray:
        if not self.n:
            return self.order
        k = np.arange(len(self.levels[-1]))
        for d in range(len(self.levels) - 1, -1, -1):
            b = self.levels[d][k]
            k = k[(b[:, 0] <= x1) & (b[:, 2] >= x0) & (b[:, 1] <= y1) & (b[:, 3] >= y0)]
            if not len(k):
                return k
            if d:
                k = (k[:, None] * FANOUT + np.arange(FANOUT)).ravel()
                k = k[k < len(self.levels[d - 1])]
        return np.sort(self.order[k])
