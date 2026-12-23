"""The detectors in 3D: what is drawn is what the calculation sees, every detector stands on something, and the drawing is in the coordinates of the original."""
import math

import ezdxf
import numpy as np
import pytest

from fgsuite.core import coverage as C
from fgsuite.core import detector3d as T3
from fgsuite.core.cad_export3d import export_3d
from fgsuite.core.design_basis import zone_basis
from fgsuite.core.model import Detector, Equipment, LeakSource, Obstacle, PipeRun, Project, Zone
from fgsuite.core.occlusion import project_solids


def plant():
    p = Project()
    p.zones = [Zone(id="f", name="Fire", hazards="fire", x1=30, y1=20, ceiling_z=8), Zone(id="g", name="Gas", hazards="gas", x1=30, y1=20, ceiling_z=5)]
    p.equipment = [Equipment(tag="V-1", eq_type="Pressure vessel/reactor", fluid="Methane", x=12, y=8, length=4, width=4, height=5, zone_id="f")]
    p.obstacles = [Obstacle(name="Wall", x=20, y=2, length=.3, width=8, z0=0, z1=4)]
    p.pipe_runs = [PipeRun(name="L", x1=0, y1=15, z1=1.0, x2=30, y2=15, z2=1.0, od=.4)]
    p.leak_sources = [LeakSource(tag="LS-1", x=5, y=15, z=1)]
    p.detectors = [Detector(tag="FD-1", kind="flame", zone_id="f", x=1, y=1, z=5, pan_deg=40, tilt_deg=-25, range_m=30, hfov=90, vfov=90),
                   Detector(tag="GD-1", kind="point_gas", zone_id="g", x=5, y=16.5, z=2, alarm_high=60, alarm_unit="%LEL"),
                   Detector(tag="OP-1", kind="opgd", zone_id="g", x=3, y=18, z=2, x2=27, y2=18, z2=2),
                   Detector(tag="GD-2", kind="point_gas", zone_id="g", x=16.4, y=10, z=3)]
    return p


def test_the_drawn_field_of_view_is_the_calculated_one():
    p = plant()
    d, so, f = p.detectors[0], project_solids(p), zone_basis(p, p.zones[0]).fire_range_factor
    v, L = T3.flame_rays(d, f, so)
    p0, inner = np.array([d.x, d.y, d.z]), np.arange(1 + (T3.RINGS - 1) * T3.SPOKES)       # without the outermost ring: it lies on the edge itself
    inner = inner[L[inner] > .5]
    out = p0 + v[inner] * (L[inner] * 1.05 + .3)[:, None]
    a, b = C.flame_sees(d, p0 + v[inner] * (L[inner] * .97)[:, None], f, so), C.flame_sees(d, out[out[:, 2] > 0], f, so)      # under the ground nothing is asked
    assert a.mean() > .99 and b.mean() < .02 and (L[inner] < 25).any()                      # some rays end at the vessel, the wall or the ground


def test_the_gas_volumes_are_where_the_cloud_is_noticed():
    p = plant()
    b, so = zone_basis(p, p.zones[1]), project_solids(p)
    for d in p.detectors[1:3]:
        F = T3.gas_surface(p, d, b, ground=None)
        q = np.array([v for f in F for v in f])
        mid = np.array([(d.x + d.x2) / 2, d.y, d.z]) if d.kind == "opgd" else np.array([d.x, d.y, d.z])
        assert C.detector_mask(p, p.zones[1], d, "gas", mid + (q - mid) * .98, so, b).mean() > .99
        assert C.detector_mask(p, p.zones[1], d, "gas", mid + (q - mid) * 1.03, so, b).mean() < .02


@pytest.mark.parametrize("want", ["", "pole", "bracket", "ceiling", "none"])
def test_every_detector_stands_on_what_was_chosen(want):
    p = plant()
    for d in p.detectors:
        d.support = want
    for q in T3.scene_detectors(p):
        s, d = q["support"], q["d"]
        assert want == "" or s["kind"] == want or s["kind"] in T3.SUPPORTS
        assert (s["kind"] == "none") == (not q["support_faces"])
        if s["kind"] == "pole":
            assert min(v[2] for f in q["support_faces"] for v in f) == pytest.approx(0, abs=.05) and math.hypot(s["to"][0] - d.x, s["to"][1] - d.y) < 3
    auto = {q["d"].tag: q["support"]["kind"] for q in T3.scene_detectors(plant())}
    assert auto["FD-1"] == "pole" and auto["GD-2"] == "bracket"                             # in the open, and next to the vessel


def test_only_what_changed_is_sent_again():
    p = plant()
    a = T3.scene(p)
    assert a["plant"] and len(a["dets"]) == 4
    b = T3.scene(p, have=a["sig"], known={q["id"]: q["key"] for q in a["dets"]})
    assert not b.get("plant") and sum(1 for q in b["dets"] if q.get("cover")) == 0
    p.detectors[1].x += 1
    c = T3.scene(p, have=a["sig"], known={q["id"]: q["key"] for q in a["dets"]})
    assert [q["id"] for q in c["dets"] if q.get("cover")] == [p.detectors[1].id]


@pytest.mark.parametrize("cad", [{}, {"source": "x.dxf", "units": "mm", "origin_x": 500000.0, "origin_y": 200000.0, "rot_deg": 30.0}])
def test_the_drawing_is_in_the_original_coordinates(tmp_path, cad):
    p = plant()
    p.cad = cad
    f = str(tmp_path / "a.dxf")
    export_3d(p, f, fov=True, gas=False)
    doc = ezdxf.readfile(f)
    assert not doc.audit().errors
    on = {e.dxf.layer for e in doc.modelspace()}
    assert {"FG3D_PIPES", "FG3D_EQUIPMENT", "FG3D_FLAME_DETECTOR", "FG3D_GAS_POINT", "FG3D_GAS_OPEN_PATH", "FG3D_SUPPORTS", "FG3D_FLAME_FOV", "FG3D_GAS_COVERAGE", "FG3D_LEAK_SOURCES"} <= on
    assert doc.layers.get("FG3D_GAS_COVERAGE").is_off() and not doc.layers.get("FG3D_FLAME_FOV").is_off()
    from fgsuite.core.cad_export import _transform
    tf, units = _transform(p)
    k, d = 1000 if units == "mm" else 1, p.detectors[1]
    x, y = tf.to_drawing(d.x, d.y)
    v = np.array([w.dxf.location for e in doc.modelspace() if e.dxf.layer == "FG3D_GAS_POINT" and e.dxftype() == "POLYLINE" for w in e.vertices])
    v = v[np.any(v != 0, axis=1)]
    near = v[np.abs(v - (x, y, d.z * k)).max(axis=1) < .6 * k]
    assert len(near) > 8 and near.mean(axis=0) == pytest.approx([x, y, d.z * k], abs=.2 * k)


def test_the_study_page_writes_it(tmp_path):
    from fgsuite.web.study import Study, handle
    st = Study(str(tmp_path))
    st.p = plant()
    r = handle(st, None, "POST", "/study/d3d/export", {"what": "model3d", "out_dir": str(tmp_path)})
    assert r["file"].endswith("_FG_3D_layout.dxf") and "FG3D_SUPPORTS" in ezdxf.readfile(r["file"].replace("%2F", "/")).layers


def test_an_empty_study_has_a_scene():
    r = T3.scene(Project())
    assert r["dets"] == []
