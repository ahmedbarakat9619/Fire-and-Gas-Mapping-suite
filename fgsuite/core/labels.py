"""Placing the tags of a plan next to their points without covering each other; a tag that has to go further gets a leader.
Shared by the report figures (sizes in points) and the DXF drawings (sizes in millimetres on paper)."""
from __future__ import annotations

import math

_DIRS = [(i, math.cos(math.radians(a)), math.sin(math.radians(a))) for i, a in enumerate((45, -45, 135, -135, 0, 180, 90, -90))]
_side = lambda v: 1 if v > .1 else -1 if v < -.1 else 0  # noqa: E731


class Labels:
    """``lim`` = (x0, x1, y0, y1) of the plan, ``k`` = plan units per size unit, ``steps`` = distances tried, in size units."""

    def __init__(self, lim, k, steps=(6, 14, 26, 42, 62), wide=.6):
        self.lim, self.k, self.steps, self.wide, self.boxes, self.todo = lim, k, steps, wide, [], []

    def block(self, x, y, r=4.0):  # a symbol the tags should not cover
        r *= self.k
        self.boxes.append((x - r, y - r, x + r, y + r))

    def add(self, x, y, text, kind, size=6.5):
        self.todo.append((x, y, text, kind, size))

    def solve(self) -> list:
        """[{x, y, text, kind, size, cx, cy, box, leader}] with (cx, cy) the middle of the text and ``leader`` its line or None."""
        out = []
        for x, y, text, kind, size in sorted(self.todo, key=lambda q: (q[0], q[1])):
            rows = text.split("\n")
            w, h = max(len(q) for q in rows) * size * self.wide * self.k, len(rows) * size * 1.35 * self.k
            best, first = None, self.steps[0]
            near = [q for q in self.boxes if abs((q[0] + q[2]) / 2 - x) < w + self.steps[-1] * self.k + q[2] - q[0]]
            for d in self.steps:
                for i, c, s in _DIRS:
                    cx, cy = x + d * self.k * c + (w / 2) * _side(c), y + d * self.k * s + (h / 2) * _side(s)
                    b = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
                    over = sum(max(0, min(b[2], q[2]) - max(b[0], q[0])) * max(0, min(b[3], q[3]) - max(b[1], q[1])) for q in near) / (w * h)
                    outside = b[0] < self.lim[0] or b[2] > self.lim[1] or b[1] < self.lim[2] or b[3] > self.lim[3]
                    cost = over * 20 + outside * 10 + d / first / 5 + i * .01
                    if best is None or cost < best[0]:
                        best = (cost, b, cx, cy, d)
                if best[0] < .3 + d / first / 5:
                    break
            _c, b, cx, cy, d = best
            self.boxes.append(b)
            end = (min(max(x, b[0]), b[2]), min(max(y, b[1]), b[3]))
            out.append({"x": x, "y": y, "text": text, "kind": kind, "size": size, "cx": cx, "cy": cy, "box": b,
                        "leader": ((x, y), end) if d > first else None})
        self.todo = []
        return out
