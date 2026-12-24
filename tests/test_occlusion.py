"""Real shapes in the built-in coverage check: the view is blocked by the solid itself, not by its bounding box."""
import math

import numpy as np
import pytest

from fgsuite.core import coverage as CV
from fgsuite.core.cad_convert import Item, Session
from fgsuite.core.model import Detector, Obstacle, PipeRun, Project, Zone
from fgsuite.core.occlusion import Prism, Solid, Sphere, Tube, project_solids
from fgsuite.web.study import Study, obstacles_of


def brute(sd, p0, P, n=4000):
    """Reference answer: walk along the view and test points."""
    t = np.linspace(1e-4, 1 - 1e-4, n)
    return np.array([sd.inside(p0 + t[:, None] * (q - p0)).any() for q in P])


SOLIDS = [Solid((2, 2, 0), (5, 4, 3)), Tube((1, 1, 1), (8, 7, 2.5), 0.4), Tube((5, 5, 0), (5, 5, 4), 1.0),
          Sphere((3, 3, 1), (6, 6, 4)),
          Prism([[(1, 1), (8, 1), (8, 3), (3, 3), (3, 8), (1, 8)]], 0.5, 3),
          Prism([[(1, 1), (9, 1), (9, 9), (1, 9)], [(3, 3), (7, 3), (7, 7), (3, 7)]], 1, 2)]


@pytest.mark.parametrize("sd", SOLIDS)
def test_views_match_a_brute_force_walk(sd):
    rng = np.random.default_rng(3)
    for p0 in (np.array([-1.0, -1.0, 4.5]), np.array([5.0, -2.0, 1.4]), np.array([5.0, 5.1, 6.0])):
        P = rng.uniform((0, 0, 0), (10, 10, 5), (250, 3))
        a, b = sd.hits(p0, P), brute(sd, p0, P)
        assert (a != b).mean() <= 0.012  # grazing views only (the walk has a finite step)


def _p(*obst, pipes=()):
    p = Project()
    p.zones = [Zone(x1=10, y1=10, ceiling_z=4)]
    p.obstacles = list(obst)
    p.pipe_runs = list(pipes)
    return p


def test_l_shape_does_not_block_its_open_corner():
    it = Item("L", "prism", "building", "L", pts=[[0, 0], [10, 0], [10, 2], [2, 2], [2, 10], [0, 10]], z0=0, z1=4)
    p = _p(*obstacles_of(it))
    s = project_solids(p)
    assert not s.blocked(np.array([9.0, 9.0, 2.0]), np.array([[3.0, 3.0, 2.0]]))[0]
    assert s.blocked(np.array([9.0, 9.0, 2.0]), np.array([[1.0, 1.0, 2.0]]))[0]
    assert not s.inside(np.array([[5.0, 5.0, 2.0]]))[0]


def test_diagonal_pipe_blocks_only_its_own_line():
    s = project_solids(_p(pipes=[PipeRun(x1=0, y1=0, z1=1, x2=10, y2=10, z2=1, od=0.4)]))
    assert not s.blocked(np.array([9.0, 1.0, 1.0]), np.array([[6.0, 4.0, 1.0]]))[0]
    assert s.blocked(np.array([9.0, 1.0, 1.0]), np.array([[1.0, 9.0, 1.0]]))[0]


def test_obstacle_outside_the_zone_still_blocks_the_view():
    p = _p(Obstacle(name="wall", x=-3, y=-5, length=1, width=20, z0=0, z1=6))
    d = Detector(tag="F", kind="flame", zone_id=p.zones[0].id, x=-6, y=5, z=3, pan_deg=0, tilt_deg=0, hfov=90, vfov=90)
    p.detectors = [d]
    assert CV.compute(p, p.zones[0], "fire").cov_1oon == 0
    p.obstacles[0].blocks = False  # a fence / grating
    assert CV.compute(p, p.zones[0], "fire").cov_1oon > 0.3


def test_detector_mounted_on_a_solid_is_not_blind():
    p = _p(Obstacle(name="column", x=0, y=4, length=0.5, width=0.5, z0=0, z1=4))
    s = project_solids(p)
    assert not s.blocked(np.array([0.5, 4.25, 3.0]), np.array([[6.0, 4.0, 1.0]]))[0]


def test_pit_and_step_use_the_real_heights():
    floor = Item("S", "prism", "slab", "S", pts=[[0, 0], [10, 0], [10, 10], [0, 10]], z0=-2, z1=0)
    pit = Item("H", "prism", "pit", "H", pts=[[4, 4], [6, 4], [6, 6], [4, 6]], z0=-1, z1=0, parent="S", mode="hole")
    s = project_solids(_p(*[o for i in (floor, pit) for o in obstacles_of(i, {"S": floor, "H": pit}, {"S": [pit]})]))
    P = np.array([[5, 5, -0.5], [5, 5, -1.5], [2, 2, -0.5]], float)
    assert s.inside(P).tolist() == [False, True, True]


def test_boxes_moved_or_resized_in_plant_keep_their_shape():
    o = obstacles_of(Item("T", "prism", "building", "T", pts=[[0, 0], [4, 0], [0, 4]], z1=2))[0]
    o.x, o.length = 10, 8
    s = project_solids(_p(o))
    assert s.inside(np.array([[11.0, 1.0, 1.0], [17.0, 3.0, 1.0]])).tolist() == [True, False]


def test_drawing_to_study_link_and_zones(tmp_path):
    st = Study(str(tmp_path))

    class D:
        s = Session(source="a.dxf", settings={"units": "m"},
                    items=[Item("V", "vcyl", "vessel", "V", x=5, y=5, r=1, z1=3),
                           Item("G", "prism", "structure", "G", pts=[[0, 0], [1, 0], [1, 1], [0, 1]], z1=1, occlude=False)],
                    zones=[{"id": "1", "name": "Pump room", "kind": "zone", "x0": 0, "y0": 0, "x1": 10, "y1": 10,
                            "z0": 0, "z1": 5},
                           {"id": "2", "name": "Tank", "kind": "null", "x0": 4, "y0": 4, "x1": 6, "y1": 6, "z0": 0, "z1": 3}])
    st.drawing_state = D
    st.from_drawing(D.s, {})
    assert (st.p.zones[0].name, st.p.zones[0].ceiling_z, st.p.null_zones[0].parent_id) == ("Pump room", 5, st.p.zones[0].id)
    assert [o.blocks for o in st.p.obstacles] == [True, False]
    assert st.drawing_link() == {"linked": True, "changed": False, "fresh": False, "missing": "", "results_stale": False}
    st.p.zones[0].occupancy = "keep me"
    D.s.items[0].r = 1.5
    assert st.drawing_link()["changed"]
    st.from_drawing(D.s, {})
    assert len(st.p.zones) == 1 and st.p.zones[0].occupancy == "keep me" and not st.drawing_link()["changed"]
    assert math.isclose(st.p.obstacles[0].r, 1.5)
