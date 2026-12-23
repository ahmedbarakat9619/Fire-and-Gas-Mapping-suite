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


def make_flanged(path, deg=0.0):
    """A line with small flanged fittings, turned by ``deg`` round (0, 0). Along x, y = 0, everything on layer 0:

      3" pipe 0 - 2; flange joint with weld necks 2.00 - 2.18; pipe to 4; ball valve between flange pairs 4.00 - 4.54;
      a short piece 4.54 - 4.70; reducer 4.70 - 4.84 to 6"; pipe to 7 over a support (6.0 - 6.2); check valve (cone between
      flange pairs) 7.00 - 7.80; pipe to 9; welded ball valve with a lever 9.00 - 9.40; pipe to 11.
      2" flanged gate valve that lies behind the 3" pipe at 1.0 - 1.3. A centre line runs through everything."""
    doc = ezdxf.new("R2018", units=4)
    m = doc.modelspace()
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))

    def ln(*pts, close=False):
        q = [((x * c - y * s + OX) * 1000, (x * s + y * c + OY) * 1000) for x, y in pts]
        for a, b in zip(q, q[1:] + (q[:1] if close else [])):
            m.add_line(a, b, dxfattribs={"layer": "0"})

    def both(*pts):
        ln(*pts), ln(*[(x, -y) for x, y in pts])

    def pipe(x0, x1, d):
        both((x0, d / 2), (x1, d / 2))
        for x in (x0, x1):
            ln((x, -d / 2), (x, d / 2))

    def plate(x0, x1, W):
        ln((x0, -W / 2), (x1, -W / 2), (x1, W / 2), (x0, W / 2), close=True)
    d3, d6, W3, W6 = .0889, D6, .2096, .318
    pipe(0, 2, d3)
    both((2, d3 / 2), (2.05, .058)), plate(2.05, 2.088, W3), plate(2.092, 2.13, W3), both((2.13, .058), (2.18, d3 / 2))
    pipe(2.18, 4, d3)
    both((4, d3 / 2), (4.05, .058)), plate(4.05, 4.088, W3), plate(4.092, 4.13, W3)
    n = .052
    both((4.13, W3 / 2), (4.2, n)), both((4.34, n), (4.41, W3 / 2))
    for q in (1, -1):                                            # the ball, cut by its necks
        a0 = math.asin(n / .087)
        ln(*[(4.27 + .087 * math.cos(a0 + (math.pi - 2 * a0) * k / 14), q * .087 * math.sin(a0 + (math.pi - 2 * a0) * k / 14)) for k in range(15)])
    plate(4.41, 4.448, W3), plate(4.452, 4.49, W3), both((4.49, .058), (4.54, d3 / 2))
    pipe(4.54, 4.70, d3)
    both((4.70, d3 / 2), (4.84, d6 / 2))
    pipe(4.84, 7, d6)
    both((6, d6 / 2), (6, .5), (6.2, .5), (6.2, d6 / 2))         # a support under it
    both((7, d6 / 2), (7.06, .1)), plate(7.06, 7.1, W6), plate(7.104, 7.144, W6)
    both((7.144, W6 / 2), (7.656, 0)), ln((7.144, -W6 / 2), (7.144, W6 / 2))
    plate(7.656, 7.696, W6), plate(7.70, 7.74, W6), both((7.74, .1), (7.8, d6 / 2))
    pipe(7.8, 9, d6)
    both((9, d6 / 2), (9.12, .045)), both((9.28, .045), (9.4, d6 / 2))
    ln(*[(9.2 + .1 * math.cos(k * math.pi / 16), .1 * math.sin(k * math.pi / 16)) for k in range(32)], close=True)
    ln((9.18, .02), (9.18, .4), (9.22, .4), (9.22, .02), close=True)
    pipe(9.4, 11, d6)
    for x0, x1 in ((1.0, 1.025), (1.275, 1.3)):                  # behind the pipe: only what sticks out is drawn
        both((x0, d3 / 2), (x0, .0825), (x1, .0825), (x1, d3 / 2))
    ln((-1, 0), (12, 0))
    doc.saveas(path)


def make_station(path, deg=0.0):
    """A 16" line with heavy flanged fittings that stand close together (class 300, 0.686 wide), turned by ``deg``.
    Along x, y = 0, everything on layer 0:

      pipe 0 - 4; flange pair with an insulating ring between its plates 4.00 - 4.42; a short spool to 5.20; check valve
      between flange pairs 5.20 - 6.53, its last weld neck sits right on a short-radius elbow of 8 chords (centre 6.53, R 0.6096);
      up x = 7.14 to y = 6 with a flange pair on a wide drum at the end. A steel beam (layer STEEL) crosses the first joint,
      two beams a pipe width apart cross behind the check valve; a 2" line passes beside the spool."""
    doc = ezdxf.new("R2018", units=4)
    m = doc.modelspace()
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))

    def ln(*pts, close=False, lay="0"):
        q = [((x * c - y * s + OX) * 1000, (x * s + y * c + OY) * 1000) for x, y in pts]
        for a, b in zip(q, q[1:] + (q[:1] if close else [])):
            m.add_line(a, b, dxfattribs={"layer": lay})
    r, R, W, tk, nk = D16 / 2, 1.5 * D16, .686, .0508, .1165

    def fr(o, t):                                                # a frame: along the pipe, across the pipe
        return lambda u, v: (o[0] + t[0] * u - t[1] * v, o[1] + t[1] * u + t[0] * v)

    def both(F, *pts):
        ln(*[F(*p) for p in pts]), ln(*[F(u, -v) for u, v in pts])

    def box(F, u0, u1, w):
        ln(F(u0, -w / 2), F(u1, -w / 2), F(u1, w / 2), F(u0, w / 2), close=True)

    def pipe(F, u0, u1, d=D16):
        both(F, (u0, d / 2), (u1, d / 2))
        for u in (u0, u1):
            ln(F(u, -d / 2), F(u, d / 2))

    def pair(F, u, ring=.0, necks=(1, 1)):
        """A flange pair from u on; returns where it ends."""
        if necks[0]:
            both(F, (u, r), (u + nk, .2305))
            u += nk
        box(F, u, u + tk, W)
        if ring:
            box(F, u + tk, u + tk + ring, .5)
        box(F, u + tk + ring, u + 2 * tk + ring, W)
        u += 2 * tk + ring
        if necks[1]:
            both(F, (u, .2305), (u + nk, r))
            u += nk
        return u
    X = fr((0, 0), (1, 0))
    pipe(X, 0, 4)
    e = pair(X, 4.0, ring=.03)
    pipe(X, e, 5.2)
    a = pair(X, 5.2, ring=.004, necks=(1, 0))
    b = 6.53 - nk - 2 * tk - .004
    both(X, (a, W / 2), (a + .12, .25)), both(X, (b - .12, .25), (b, W / 2)), both(X, (a + .12, .25), (b - .12, .25))
    ln((a + .12, -.25), (b - .12, .25))                          # the flap
    e = pair(X, b, ring=.004, necks=(0, 1))
    for k in (-1, 1):
        q = R + k * r
        ln(*[(e + q * math.sin(g), R - q * math.cos(g)) for g in (i * math.pi / 16 for i in range(9))])
    ln((e, -r), (e, r)), ln((e + R - r, R), (e + R + r, R))
    Y = fr((e + R, 0), (0, 1))
    pipe(Y, R, 6)
    z = pair(Y, 6.0, ring=.004, necks=(1, 0))
    ln(Y(z, -1.1), Y(z, 1.1), Y(z + 3, 1.1), Y(z + 3, -1.1), close=True)            # the drum: its side is the last face
    for x in (4.13, 4.33):
        ln((x, -3), (x, 3), lay="STEEL")
    for x in (e + .15, e + .15 + D16):
        ln((x, -4), (x, 4), lay="STEEL")
    both(fr((0, -.6), (1, 0)), (3.5, .03015), (6.2, .03015))
    doc.saveas(path)
    return {"joint": 4.21, "valve": (5.2 + e) / 2, "Lv": e - 5.2, "elbow": (e, R), "up": e + R, "top": z}


if __name__ == "__main__":
    make(sys.argv[1])
