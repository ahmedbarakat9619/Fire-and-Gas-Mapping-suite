"""Every tolerance of the drawing engine in one place.

``WORLD`` values are metres of the local frame (they never change with the zoom); ``SCREEN`` values are CSS pixels (the
page turns them into metres with the current zoom, so they feel the same at 1 % and at 100 000 %). The page gets
``SCREEN`` as its ``TOL`` constant and ``WORLD`` as ``WTOL`` - change a number here and both sides follow.
"""
from __future__ import annotations

WORLD = {
    "coincident": 1e-4,   # two points of a model outline closer than this are one point
    "area": 1e-6,         # m2: anything smaller is not a surface
    "snap": 0.01,         # trace graph: line ends closer than this meet (session default, editable in the page)
    "gap": 0.05,          # trace graph: gaps up to this are closed silently and marked (editable)
    "gap_search": 1.0,    # larger gaps up to this are shown with their size and can be bridged by one click
    "curve": 0.002,       # chord error when an arc edge is turned into straight sides
    "simplify": 0.005,    # Geometry Doctor: corners that move the outline less than this are redundant
    "short_edge": 0.001,  # Geometry Doctor: shorter sides are zero-length mistakes
    "level": 0.001,       # drawing items further than this from the common elevation carry a stray Z
    "min_hole": 0.0004,   # m2: smaller islands (2 x 2 cm) are symbols, not openings of a flood fill
}
SCREEN = {
    "pick": 8,            # px: how close a click must be to a line, pipe, arc ... (allowed 6-10)
    "snap": 12,           # px: object snap capture
    "snapStay": 16,       # px: a snap found by the server is kept while the cursor stays within
    "grab": 9,            # px: grips, leaks, zone corners
    "close": 10,          # px: click on the first point = close
    "polar": 9,           # px: distance to a polar ray
    "track": 7,           # px: distance to a tracking line
    "click": 4,           # px: less movement than this is a click, more is a drag
    "dwell": 260,         # ms over a snapped point to acquire it for tracking
}
LIMITS = {"path_ms": 250, "path_nodes": 60000, "path_detour": 12.0, "ring_nodes": 100000, "undo": 200}


def pick_radius(px: float) -> float:
    """The configurable pick radius kept in its useful range."""
    return min(10.0, max(6.0, float(px)))
