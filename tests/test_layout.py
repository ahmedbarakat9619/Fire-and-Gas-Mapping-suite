"""Automatic layout with the engineer's options, and the coverage that follows every drag."""
import time

import pytest

from fgsuite.core import applications as A
from fgsuite.core.coverage import achieved, compute
from fgsuite.core.model import NullZone
from fgsuite.web.study import Study


@pytest.fixture(scope="module")
def gas(tmp_path_factory):
    s = Study(str(tmp_path_factory.mktemp("w")))
    s.p = A.build("separation", {"split": True, "toxic": False})
    return s


def _gz(s):
    return next(z for z in s.p.zones if z.hazards == "gas")


def test_the_engineer_chooses_the_kind_of_gas_detector(gas):
    k = _gz(gas).id + "|gas"
    a = gas.auto_layout({"only": [k], "types": "point"})
    assert a["new"] and all(d["kind"] == "point_gas" for d in a["new"]) and a["rows"][0]["type"] == "point"
    b = gas.auto_layout({"only": [k], "types": "beam"})
    assert b["new"] and all(d["kind"] == "opgd" for d in b["new"])
    c = gas.auto_layout({"only": [k], "types": "compare"})["rows"][0]
    assert [x["type"] for x in c["alts"]] == ["point", "beam", "both"]
    ok = [x for x in c["alts"] if x["after"] >= c["target"]]
    if ok:
        assert next(x for x in c["alts"] if x["type"] == c["type"])["cost"] == min(x["cost"] for x in ok)


def test_exact_number_and_start_again_with_a_locked_one(gas):
    z = _gz(gas)
    k = z.id + "|gas"
    a = gas.auto_layout({"only": [k], "types": "point", "n": 3, "exact": True})
    assert len(a["new"]) == 3
    from fgsuite.core.model import _from_dict, Detector
    gas.p.detectors = [_from_dict(Detector, d) for d in a["new"]]
    gas.p.detectors[0].locked = True
    b = gas.auto_layout({"only": [k], "types": "point", "fresh": True})
    assert set(b["removed"]) == {d.id for d in gas.p.detectors[1:]} and b["rows"][0]["added"] == len(b["new"])
    gas.p.detectors = []


def test_live_coverage_is_the_same_as_the_full_one_and_fast(gas):
    z = _gz(gas)
    got = gas.auto_layout({"only": [z.id + "|gas"], "types": "both"})["new"]
    from fgsuite.core.model import _from_dict, Detector
    gas.p.detectors = [_from_dict(Detector, d) for d in got]
    c, full = gas.coverage(z.id, "gas"), compute(gas.p, z, "gas")
    assert c["achieved"] == pytest.approx(achieved(gas.p, full), abs=1e-4) and c["n_points"] == full.n_points
    # one of them is dragged on the page: nothing is stored, the number is the one of the new place
    import copy
    page = copy.deepcopy(got)
    page[0]["x"] += 3
    t = time.time()
    m = gas.coverage(z.id, "gas", detectors=page)
    assert time.time() - t < 1.0
    gas.p.detectors[0].x += 3
    assert m["achieved"] == pytest.approx(achieved(gas.p, compute(gas.p, z, "gas")), abs=1e-4)
    # what is lost when one is taken away is what the coverage without it says
    q = gas.p.detectors[1]
    loss = gas.coverage(z.id, "gas")["loss"][q.id]
    a0 = achieved(gas.p, compute(gas.p, z, "gas"))
    gas.p.detectors.remove(q)
    assert loss == pytest.approx(a0 - achieved(gas.p, compute(gas.p, z, "gas")), abs=2e-4)


def test_null_zone_counts_at_once(gas):
    z = _gz(gas)
    n = dict(vars(NullZone(name="dead corner", parent_id=z.id, x0=z.x0, y0=z.y0, z0=z.floor_z, x1=(z.x0 + z.x1) / 2, y1=z.y1, z1=z.ceiling_z)))
    a, b = gas.coverage(z.id, "gas"), gas.coverage(z.id, "gas", nulls=[n])
    assert b["n_points"] < a["n_points"] and a["excluded"] == 0 < b["excluded"] < 1
    gas.p.null_zones.append(NullZone(**n))
    c = compute(gas.p, z, "gas")
    assert c.n_points == b["n_points"] and b["achieved"] == pytest.approx(achieved(gas.p, c), abs=1e-4)
