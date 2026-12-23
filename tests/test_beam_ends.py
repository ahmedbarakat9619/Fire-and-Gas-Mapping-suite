"""An open-path pair is blocked, or not, whichever end is the transmitter; the automatic layout promises what the coverage shows."""
from dataclasses import replace

import pytest

from fgsuite.core import applications as A
from fgsuite.core.coverage import beam_blocked
from fgsuite.core.model import Detector, Equipment, Project, Zone
from fgsuite.core.occlusion import project_solids
from fgsuite.web.study import Study


def turned(d):
    return replace(d, x=d.x2, y=d.y2, z=d.z2, x2=d.x, y2=d.y, z2=d.z)


@pytest.mark.parametrize("ends,blocked", [
    ((0, 5, 20, 5), True),        # straight through the tank
    ((0, 1, 20, 1), False),       # beside it
    ((10, 5, 10, 15), True),      # one end in the middle of the tank
    ((7.9, 5, 0, 5), False),      # mounted on its shell
    ((8.2, 5, 0, 5), False),      # its bracket in the insulation
    ((9.5, 5, 0, 5), True)])
def test_both_ways(ends, blocked):
    p = Project(zones=[Zone(x1=20, y1=15)], equipment=[Equipment(x=8, y=3, length=4, width=4, height=5)])
    d = Detector(kind="opgd", x=ends[0], y=ends[1], z=1.5, x2=ends[2], y2=ends[3], z2=1.5)
    s = project_solids(p)
    assert beam_blocked(d, s) is blocked and beam_blocked(turned(d), s) is blocked


@pytest.mark.parametrize("key", ["methanol", "separation", "pump_station"])
def test_layout_reaches_what_it_promised(key, tmp_path):
    s = Study(str(tmp_path))
    s.set_project(A.build(key))
    j = s.auto_layout({"quality": "fast"})
    s.p.detectors += [Detector(**d) for d in j["new"]]
    solids, got = project_solids(s.p), s.coverage_all()
    assert not [d.tag for d in s.p.detectors if d.kind == "opgd" and beam_blocked(d, solids)]
    for r in j["rows"]:
        assert got[f"{r['zone']}|{r['hazard']}"]["achieved"] == pytest.approx(r["after"], abs=1e-3)
