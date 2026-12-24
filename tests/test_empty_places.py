"""The pipes of a zone are graded leg by leg, and what is empty between them is a null zone that the engineer can change."""
import numpy as np
import pytest

from fgsuite.core import streams as S
from fgsuite.core.cad_study import ProcessData, zones_round
from fgsuite.core.coverage import build_grid, empty_boxes, handover_parts
from fgsuite.core.model import LeakSource, PipeRun, Project, Stream


def loop(size=30.0, z=1.0):
    """A square loop of pipe: the middle is empty ground."""
    p, c = Project(), [(0, 0), (size, 0), (size, size), (0, size), (0, 0)]
    p.pipe_runs = [PipeRun(x1=a[0], y1=a[1], z1=z, x2=b[0], y2=b[1], z2=z, od=.3) for a, b in zip(c, c[1:])]
    p.philosophy.graded_buffer_m, p.streams = 2.0, [Stream(name="Gas", fluid="Methane", pressure_psig=900, temp_c=20)]
    zones_round(p, ProcessData(fluid="Methane"))
    S.update(p)
    return p


def zone(p, hazard):
    return next(z for z in p.zones if z.hazards == hazard)


def inside(n, x, y):
    return n.x0 < x < n.x1 and n.y0 < y < n.y1


@pytest.mark.parametrize("hazard", ["fire", "gas"])
def test_the_middle_of_a_pipe_loop_is_not_graded(hazard):
    p = loop()
    z = zone(p, hazard)
    g = build_grid(p, z)
    q = g.pts[g.graded]
    assert len(q) and not ((abs(q[:, 0] - 15) < 10) & (abs(q[:, 1] - 15) < 10)).any(), "empty ground is no target"
    assert (q[:, 0] < 2.2).any() and (q[:, 0] > 27.8).any(), "every leg is"
    nz = p.zone_null_zones(z.id)
    assert any(inside(n, 15, 15) for n in nz) and all(n.reason for n in nz)
    for n in nz:                                      # no null zone reaches what is graded
        assert not ((q[:, 0] > n.x0 + .01) & (q[:, 0] < n.x1 - .01) & (q[:, 1] > n.y0 + .01) & (q[:, 1] < n.y1 - .01)).any()


def test_they_follow_the_zone_until_the_engineer_changes_one():
    p = loop()
    z = zone(p, "gas")
    z.x1 += 12
    S.update(p)
    assert any(inside(n, z.x1 - 1, 15) for n in p.zone_null_zones(z.id)), "the wider zone has a new empty place"
    n = p.zone_null_zones(z.id)[0]
    n.x1 -= 1.0
    S.update(p)
    assert not z.cut_empty and n in p.null_zones
    kept = [(q.id, q.x0, q.x1) for q in p.zone_null_zones(z.id)]
    z.x1 += 5
    S.update(p)
    assert kept == [(q.id, q.x0, q.x1) for q in p.zone_null_zones(z.id)], "theirs now"
    assert zone(p, "fire").cut_empty, "the other zone still follows"


def test_a_deleted_one_does_not_come_back():
    p = loop()
    z = zone(p, "gas")
    p.null_zones.remove(p.zone_null_zones(z.id)[0])
    left = len(p.zone_null_zones(z.id))
    S.update(p)
    S.update(p)
    assert len(p.zone_null_zones(z.id)) == left


def test_an_update_without_a_change_reports_none():
    p = loop()
    assert not S.update(p)


def test_a_leak_source_is_never_inside_a_null_zone():
    p = loop()
    z = zone(p, "gas")
    p.leak_sources.append(LeakSource(tag="L1", x=15, y=15, z=1, fluid="Methane", confirmed=True))
    S.update(p)
    assert not any(inside(n, 15, 15) for n in p.zone_null_zones(z.id))


def test_none_for_gas_in_a_closed_room():
    p = loop()
    z = zone(p, "gas")
    z.indoor = True
    assert empty_boxes(p, z) == []


def test_a_rectangle_that_the_engineer_resized_is_graded_as_it_stands():
    p = loop()
    z = zone(p, "gas")
    e = next(e for e in p.zone_equipment(z.id) if e.notes == S.PIPING)
    assert S.pipe_boxes(p, e, z)
    e.length += 3
    assert S.pipe_boxes(p, e, z) is None


def test_the_hand_over_needs_no_second_null_zone_for_the_same_place():
    p = loop()
    z = zone(p, "gas")
    own = np.array([(n.x0, n.y0, n.x1, n.y1) for n in p.zone_null_zones(z.id)])
    for part in handover_parts(p, z):
        for b in part.nulls:
            m = ((b[0] + b[3]) / 2, (b[1] + b[4]) / 2)
            assert not ((own[:, 0] < m[0]) & (own[:, 2] > m[0]) & (own[:, 1] < m[1]) & (own[:, 3] > m[1])).any()
