"""Which lines, boxes or points are near a place: a grid, so that a drawing with thousands of pipes is not searched from end to end for
every one of them. The callers keep their own exact test; this only leaves out what cannot pass it, in the same order."""
from __future__ import annotations

import math


class Near:
    """Boxes [(x0, y0, x1, y1)] in cells of ``cell`` metres."""

    def __init__(self, boxes, cell: float = 4.0):
        self.c, self.cells, self.big, self.b = cell, {}, [], [tuple(float(v) for v in b) for b in boxes]
        for i, b in enumerate(self.b):
            g = [math.floor(v / cell) for v in b]
            if (g[2] - g[0] + 1) * (g[3] - g[1] + 1) > 3000:
                self.big.append(i)
                continue
            for x in range(g[0], g[2] + 1):
                for y in range(g[1], g[3] + 1):
                    self.cells.setdefault((x, y), []).append(i)

    def box(self, b, pad: float = 0.0) -> list:
        """Indices (ascending) of the boxes that touch the box ``b`` made wider by ``pad``."""
        x0, y0, x1, y1 = b[0] - pad, b[1] - pad, b[2] + pad, b[3] + pad
        g = [math.floor(v / self.c) for v in (x0, y0, x1, y1)]
        if (g[2] - g[0] + 1) * (g[3] - g[1] + 1) > len(self.cells):
            got = range(len(self.b))
        else:
            got = set(self.big)
            for x in range(g[0], g[2] + 1):
                for y in range(g[1], g[3] + 1):
                    got.update(self.cells.get((x, y), ()))
            got = sorted(got)
        B = self.b
        return [i for i in got if B[i][0] <= x1 and B[i][2] >= x0 and B[i][1] <= y1 and B[i][3] >= y0]

    def at(self, x: float, y: float, pad: float = 0.0) -> list:
        return self.box((x, y, x, y), pad)


def ends(p):
    return p.endpoints() if hasattr(p, "endpoints") else ((p.x1, p.y1), (p.x2, p.y2))


def of_points(pts) -> tuple:
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


class Runs(list):
    """A list of pipes that also knows which of them are near a place."""

    def __init__(self, runs=()):
        super().__init__(runs)
        self._near, self.max_od = None, max((float(r.od or 0) for r in self), default=0.0)

    def around(self, b, pad: float = 0.0) -> list:
        """The pipes whose centre line can be within ``pad`` of the box ``b`` (x0, y0, x1, y1), in the order of the list."""
        if self._near is None:
            self._near = Near([of_points(ends(r)) for r in self])
        return [self[i] for i in self._near.box(b, pad)]


def around(runs, b, pad: float = 0.0):
    return runs.around(b, pad) if isinstance(runs, Runs) else runs
