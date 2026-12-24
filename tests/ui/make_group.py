"""Synthetic plan (no real project data) with things drawn as loose lines, as a vendor draws them, everything on layer 0.
Millimetres in the file, metres here. ``BOX`` gives a window round each of them.

  arm      loading arm drawn stretched out to the north: base circle r .35 at (0,0), 8" boom, counterweight, coupler at y = 7.0
  vessel   horizontal vessel D 2.0, 6.0 m between the tangent lines, 2:1 heads, saddles, two nozzles, text V-101 SEPARATOR
  turned   the same without text, D 1.2 x 4.0, turned by 30 deg
  column   circle D 1.8 with a ladder, text C-201
  pump     base plate 2.4 x 1.0 and a casing in loose lines; its two 6" pipes run 12 m away; text P-301A
  tanks    four circles D 4 side by side
  pipe     8" with a mitred elbow and a flanged gate valve
  single   one line with the text of a 6 inch line number"""
import math
import sys

import ezdxf

OX, OY = 300.0, 200.0
BOX = {"arm": (-1.2, -2.6, 1.2, 7.6), "vessel": (8, -2.6, 18.5, 2.6), "turned": (21, -4, 30, 4), "column": (-2, 11, 2.6, 15),
       "pump": (7.5, 11.2, 11.5, 13.4), "tanks": (-3, 20, 20, 26), "pipe": (22, 10, 36, 20), "single": (22, 22, 36, 25)}
D8, D6 = .2191, .1683


def make(path, extra=0):
    doc = ezdxf.new("R2018", units=4)
    m = doc.modelspace()

    def P(p):
        return ((p[0] + OX) * 1000, (p[1] + OY) * 1000)

    def ln(*pts, close=False, f=lambda p: p):
        q = [f(p) for p in pts] + ([f(pts[0])] if close else [])
        for a, b in zip(q, q[1:]):
            m.add_line(P(a), P(b))

    def rect(x0, y0, x1, y1, f=lambda p: p):
        ln((x0, y0), (x1, y0), (x1, y1), (x0, y1), close=True, f=f)

    def text(t, x, y, h=.3):
        m.add_text(t, height=h * 1000).set_placement(P((x, y)))

    def vessel(cx, cy, L, D, deg):
        c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
        f = lambda p: (cx + p[0] * c - p[1] * s, cy + p[0] * s + p[1] * c)  # noqa: E731
        R = D / 2
        for k in (-1, 1):
            ln((-L / 2, k * R), (L / 2, k * R), f=f)
            ln(*[(k * (L / 2 + R / 2 * math.cos(a)), R * math.sin(a)) for a in (math.pi * (i / 16 - .5) for i in range(17))], f=f)
            ln((k * L / 2, -R), (k * L / 2, R), f=f)
            rect(k * L * .3 - .15, -R * .9, k * L * .3 + .15, R * .9, f=f)
        for x in (-L * .1, L * .1):                              # nozzles with their flanges
            ln((x - .08, R), (x - .08, R + .2), f=f), ln((x + .08, R), (x + .08, R + .2), f=f), rect(x - .15, R + .2, x + .15, R + .24, f=f)
    # loading arm
    m.add_circle(P((0, 0)), 350)
    for k in (-1, 1):
        ln((k * D8 / 2, -1.8), (k * D8 / 2, 7.0))
    rect(-.4, -2.4, .4, -1.8), rect(-.2, 7.0, .2, 7.15)
    vessel(13, 0, 6.0, 2.0, 0), text("V-101 SEPARATOR", 11, -.1)
    vessel(25.5, 0, 4.0, 1.2, 30)
    m.add_circle(P((0, 13)), 900), rect(.9, 12.8, 1.5, 13.2), text("C-201", -.4, 13)
    # pump with its long pipes
    rect(8, 11.8, 10.4, 12.8), rect(8.2, 12.0, 9.0, 12.6), m.add_circle(P((9.7, 12.3)), 300), text("P-301A", 8.2, 13)
    for k in (-1, 1):
        ln((9.7 + k * D6 / 2, 12.6), (9.7 + k * D6 / 2, 24.6)), ln((10.0, 12.3 + k * D6 / 2), (22, 12.3 + k * D6 / 2))
    for i in range(4):
        m.add_circle(P((i * 5, 23)), 2000)
    # 8" pipe: east along y = 12 .. valve .. corner at (32, 12), north
    r = D8 / 2
    for k in (-1, 1):
        ln((23, 12 + k * r), (26, 12 + k * r)), ln((26.6, 12 + k * r), (32 - k * r, 12 + k * r)), ln((32 - k * r, 12 + k * r), (32 - k * r, 18))
    ln((23, 12 - r), (23, 12 + r)), ln((32 - r, 18), (32 + r, 18))
    F = .381 / 2
    for x in (26.0, 26.08, 26.44, 26.52):
        rect(x, 12 - F, x + .08, 12 + F)
    ln((26.16, 12 + F * .8), (26.44, 12 - F * .8)), ln((26.16, 12 - F * .8), (26.44, 12 + F * .8))
    ln((23, 23), (30, 23), (30, 24.5)), text("6\"-PG-1001", 25, 23.15, .2)
    for i in range(extra):
        x, y = 60 + (i % 200) * .5, (i // 200) * .5
        ln((x, y), (x + .35, y + .2 * (i % 3)))
    doc.saveas(path)


if __name__ == "__main__":
    make(sys.argv[1])
