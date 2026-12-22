"""Synthetic piping plan (no real project data) in the way many vendor drawings arrive: everything flat, on layer 0, pipes
as two edges, elbows as chords, fittings as symbols. Millimetres in the file; the numbers below are metres.

  16" line: up x = 0 from y = -6, short-radius elbow of 8 chords, east along y = 0 to a check valve (cone symbol, 3.00 - 3.83),
  a flange joint at 2.0, a ball valve in the gap 6.00 - 6.98, a reducer 9.000 - 9.508 to 24", on to x = 14.
  6" line y = 3 from x = 2 to 8 with a round end. 4 x 5 m slab (10,4), tank (18,8) r 2, loading-arm base 2 x 2 (0,8)."""
import math
import sys

import ezdxf

OX, OY = 70.0, 30.0
D16, D24, D6 = .4064, .61, .1683


def make(path):
    doc = ezdxf.new("R2018", units=4)
    m = doc.modelspace()

    def P(p):
        return ((p[0] + OX) * 1000, (p[1] + OY) * 1000)

    def ln(*pts, lay="0", close=False):
        q = list(pts) + ([pts[0]] if close else [])
        for a, b in zip(q, q[1:]):
            m.add_line(P(a), P(b), dxfattribs={"layer": lay})

    def pipe(x0, x1, y, d):
        for s in (-1, 1):
            ln((x0, y + s * d / 2), (x1, y + s * d / 2))
        for x in (x0, x1):
            ln((x, y - d / 2), (x, y + d / 2))
    r, R = D16 / 2, 1.5 * D16
    for s in (-1, 1):
        ln((s * r, -6), (s * r, -R))
        ln(*[(R - (R - s * r) * math.cos(a), -R + (R - s * r) * math.sin(a)) for a in (k * math.pi / 16 for k in range(9))])
    ln((-r, -6), (r, -6)), ln((-r, -R), (r, -R))
    pipe(R, 2.0, 0, D16)
    for x in (2.0, 2.085):
        ln((x, -.343), (x + .085, -.343), (x + .085, .343), (x, .343), close=True)
    pipe(2.17, 3.0, 0, D16)
    ln((3.0, -r), (3.83, 0), (3.0, r), close=True)
    ln((3.83, -r), (3.83, r))
    pipe(3.83, 6.0, 0, D16)
    for s in (0, 1):                                            # ball valve: two half cones and a ball
        x, k = (6.0, 1) if not s else (6.98, -1)
        ln((x, r), (x + k * .25, r * .55)), ln((x, -r), (x + k * .25, -r * .55))
    m.add_circle(P((6.49, 0)), 270, dxfattribs={"layer": "0"})
    pipe(6.98, 9.0, 0, D16)
    ln((9.0, r), (9.508, D24 / 2)), ln((9.0, -r), (9.508, -D24 / 2))
    pipe(9.508, 14, 0, D24)
    pipe(2, 8, 3, D6)
    m.add_arc(P((8, 3)), D6 * 500, 270, 90, dxfattribs={"layer": "0"})
    ln((10, 4), (14, 4), (14, 9), (10, 9), lay="CONCRETE", close=True)
    m.add_circle(P((18, 8)), 2000, dxfattribs={"layer": "0"})
    ln((-1, 7), (1, 7), (1, 9), (-1, 9), lay="MARINE LOADING ARM", close=True)
    doc.saveas(path)


if __name__ == "__main__":
    make(sys.argv[1])
