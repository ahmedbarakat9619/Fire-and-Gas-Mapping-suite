"""Synthetic drawing for the browser audit (no real project data): mm, far from the origin like a UTM plan.

Local metres after the origin (500000, 3300000) m is taken off:
  building 0,0 - 20,12 (wall line with a 40 mm gap at 8..8.04 on the south side), plinth 3,3 - 6,5 (closed polyline),
  vessel circle at 12,8 r 1.0, a pipe drawn as two edges 168.3 mm apart from (2,16) east to (14,16) then north to
  (14,22), a single-line pipe (0,26)-(10,26), texts."""
import sys

import ezdxf

OX, OY = 500000.0, 3300000.0


def make(path, extra=0):
    doc = ezdxf.new("R2018")
    doc.header["$INSUNITS"] = 4
    m = doc.modelspace()
    for n, c in (("WALLS", 7), ("EQUIP", 2), ("PIPING", 4), ("NOTES", 7), ("JUNK", 1)):
        doc.layers.add(n, color=c)
    P = lambda x, y: ((x + OX) * 1000, (y + OY) * 1000)  # noqa: E731
    L = lambda a, b, lay: m.add_line(P(*a), P(*b), dxfattribs={"layer": lay})  # noqa: E731
    L((0, 0), (8, 0), "WALLS"), L((8.04, 0), (20, 0), "WALLS"), L((20, 0), (20, 12), "WALLS")
    L((20, 12), (0, 12), "WALLS"), L((0, 12), (0, 0), "WALLS")
    m.add_lwpolyline([P(3, 3), P(6, 3), P(6, 5), P(3, 5)], close=True, dxfattribs={"layer": "EQUIP"})
    m.add_circle(P(12, 8), 1000, dxfattribs={"layer": "EQUIP"})
    r = 0.08415
    L((2, 16 + r), (14 - r, 16 + r), "PIPING"), L((2, 16 - r), (14 + r, 16 - r), "PIPING")
    L((14 - r, 16 + r), (14 - r, 22), "PIPING"), L((14 + r, 16 - r), (14 + r, 22), "PIPING")
    L((2, 16 - r), (2, 16 + r), "PIPING"), L((14 - r, 22), (14 + r, 22), "PIPING")
    L((0, 26), (10, 26), "PIPING")
    L((25, -3), (30, 28), "JUNK")
    m.add_text("TOS EL +3.50", height=300, dxfattribs={"layer": "NOTES"}).set_placement(P(3.2, 5.5))
    m.add_text("UNIT 100", height=500, dxfattribs={"layer": "NOTES"}).set_placement(P(15, 10))
    for i in range(extra):      # a dense field of short lines east of the building, for the speed checks
        x, y = 40 + (i % 200) * 0.5, (i // 200) * 0.5
        L((x, y), (x + 0.35, y + 0.2 * (i % 3)), "JUNK")
    doc.saveas(path)


if __name__ == "__main__":
    make(sys.argv[1])
