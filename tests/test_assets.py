"""Industrial asset library: closed solids, real voids, exact boxes, occlusion, presets, recognition, old files."""
import json
import math

import ezdxf
import numpy as np
import pytest

from fgsuite.core import assets as AS
from fgsuite.core import cad_convert as K
from fgsuite.core import presets as PR
from fgsuite.core import recognise_map as RM
from fgsuite.core.model import Detector, LeakSource, NullZone, Obstacle, Project, Zone
from fgsuite.core.occlusion import project_solids
from fgsuite.core.solids import box_of, mesh_report
from fgsuite.core.type_registry import REGISTRY
from fgsuite.web.study import Study, obstacles_of

PATH = [(0, 0), (6, 0), (6, 4)]
AREA = [(0, 0), (6, 0), (6, 4), (3, 4), (3, 2), (0, 2)]
LIB = [t.key for t in REGISTRY._t.values() if t.category]
SOLID = [k for k in LIB if REGISTRY.get(k).make not in ("zone", "leak")]


def make(key, params=None, **at):
    t = REGISTRY.get(key)
    g = {"path": {"path": PATH}, "area": {"pts": AREA}}.get(t.place, {"x": 10, "y": 5, "rot": 30})
    its = AS.create(key, params, **{**g, **at})
    for n, i in enumerate(its):
        i.id = i.name = f"{key}{n}"
    return its


def sess(*items, **kw):
    return K.Session(items=[i for q in items for i in (q if isinstance(q, list) else [q])], **kw)


def variants(t):
    yield {}
    for q in t.params:
        if isinstance(q["t"], list):
            pick = q["t"] if len(q["t"]) < 8 else []        # sizes are covered by their own test
            for o in pick:
                yield {q["k"]: o[0]}
        if q["k"] == "clr":
            yield {"clr": 0}


# ================================================================ geometry
def crossings(P):
    """Pairs of edges of a ring that cross each other (a bow-tie outline fills and exports wrongly)."""
    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    n, E = len(P), [(P[i], P[(i + 1) % len(P)]) for i in range(len(P))]
    return [(i, j) for i in range(n) for j in range(i + 2, n) if (j + 1) % n != i
            and side(*E[i], E[j][0]) * side(*E[i], E[j][1]) < -1e-9 and side(*E[j], E[i][0]) * side(*E[j], E[i][1]) < -1e-9]


@pytest.mark.parametrize("key", SOLID)
def test_every_type_and_choice_is_made_of_closed_solids(key):
    t = REGISTRY.get(key)
    assert t.label and t.ar and t.cls and t.occ in AS.OCC and t.box in ("box", "parts", "mesh", "none")
    for v in variants(t):
        its = make(key, v)
        assert its
        s = sess(its)
        K.resolve_relations(s)
        for it in its:
            assert not K.item_issues(it), (key, v, K.item_issues(it))
            fp = it.footprint()
            assert len(fp) >= 3 and not crossings(fp), (key, v, "the plan outline crosses itself")
            for faces, part in K.item_shells(s, it):
                r = mesh_report(faces)
                assert r["closed"] and r["volume"] > 0 and not r["degenerate"], (key, v, part and part.prim[0], r)


def test_all_pipe_sizes_and_facets_stay_closed():
    from fgsuite.core.pipe_data import OD
    for key in ("elbow", "tee", "reducer", "flange", "v_ball", "v_esdv", "v_psv"):
        for dn in list(OD)[::3] + [1200]:
            p = {"dn": dn, **({"dn2": 50} if key in ("tee", "reducer") else {})}
            it = make(key, p)[0]
            for tess in (8, 48):
                for q in AS.shape_of(it, tess).parts:
                    r = mesh_report(q.faces)
                    assert r["closed"] and r["volume"] > 0, (key, dn, tess, r)


def test_wrong_parameters_are_refused_with_the_name_of_the_parameter():
    for key, p, word in (("tank", {"D": -1}, "Diameter"), ("tank", {"roof": "x"}, "Roof"), ("tank", {"H": "abc"}, "height"),
                         ("column", {"tiers": "3by4"}, "3by4"), ("wall_solid", {"h": float("nan")}, "Height")):
        with pytest.raises(ValueError, match=word):
            make(key, p)
    with pytest.raises(ValueError, match="fit"):
        make("wall_solid", {"openings": [[0.1, 1, 0, 2, "door"]]})
    with pytest.raises(ValueError, match="overlap"):
        make("wall_solid", {"openings": [[2, 1, 0, 2, "door"], [2.5, 1, 0, 2, "door"]]})


def test_wall_openings_are_real_holes():
    a, b = make("wall_solid", {"h": 3, "t": .2})[0], make("wall_solid", {"h": 3, "t": .2, "openings": [[2, 1, 0, 2.1, "door"], [4, 1.2, 1, 2, "window"]]})[0]
    va, vb = (sum(mesh_report(p.faces)["volume"] for p in AS.shape_of(i).parts) for i in (a, b))
    assert va - vb == pytest.approx(.2 * (2.1 + 1.2))
    s = blocked(b, [(2, -1, 1), (2, -1, 2.5), (4, -1, 1.5), (4, -1, .5)], (0, 2, 0))
    assert s == [False, True, False, True]


def blocked(items, starts, d):
    p = Project()
    for it in items if isinstance(items, list) else [items]:
        p.obstacles += obstacles_of(it)
    s = project_solids(p)
    return [bool(s.blocked(np.array(a, float), np.array([np.add(a, d)], float))[0]) for a in starts]


def test_open_air_under_and_between_real_steel():
    tank = make("tank", {"D": 4, "H": 5, "clr": 2, "sup": "legs", "nl": 4}, x=0, y=0, rot=0)[0]
    assert blocked(tank, [(-5, 0, 1), (-5, 0, 3)], (10, 0, 0)) == [False, True]
    drum = make("drum_h", {"D": 2, "L": 6, "clr": 1}, x=0, y=0, rot=0)[0]
    # between the saddles, through a saddle, through the shell
    assert blocked(drum, [(0, -5, .5), (1.8, -5, .5), (0, -5, 2)], (0, 10, 0)) == [False, True, True]
    bent = make("rack_bent", {"W": 6, "tiers": "4.5; 6"}, x=0, y=0, rot=0)[0]
    # along the rack: under the first tier, between the tiers, through a beam
    assert blocked(bent, [(-5, 0, 2), (-5, 0, 5), (-5, 0, 4.4)], (10, 0, 0)) == [False, False, True]
    sphere = make("sphere_tank", {"D": 10, "clr": 2, "nl": 8}, x=0, y=0, rot=0)[0]
    assert blocked(sphere, [(-10, 0, 1), (-10, 0, 7)], (20, 0, 0)) == [False, True]
    stack = make("column", {"tiers": "2x6; 1x6", "clr": 0, "np": 1}, x=0, y=0, rot=0)[0]
    assert blocked(stack, [(.8, -5, 3), (.8, -5, 10)], (0, 10, 0)) == [True, False]


def test_level_inputs_of_pipes():
    a, b, c = (make("pipe_run", {"dn": 200, "ins": 50, "z0": 3, "ref": r})[0] for r in ("cl", "bop", "top"))
    assert a.od == pytest.approx(.2191 + .1)
    assert a.path[0][2] == 3 and b.zrange()[0] == pytest.approx(3, abs=1e-4) and c.zrange()[1] == pytest.approx(3, abs=1e-4)
    from fgsuite.core.asset_library import pipe_info
    s = make("pipe_run", {"dn": 100, "z0": 3, "z2": 2.9}, path=[(0, 0), (10, 0)])[0]
    i = pipe_info(s)
    assert i["slope %"] == pytest.approx(-1) and i["steel OD"] == pytest.approx(.1143) and i["bottom of pipe"] == pytest.approx(2.9 - .1143 / 2, abs=1e-3)


def test_shelter_is_editable_items_with_its_enclosure_data():
    its = make("building", {"L": 8, "W": 5, "H": 3})
    assert {i.asset for i in its} == {"slab", "wall_solid", "roof_flat"} and {i.group for i in its} == {"@"}
    assert its[0].params["enclosure"] == "enclosed" and its[0].params["ach"] == 6
    op = make("shelter")
    assert op[0].params["enclosure"] == "open" and not any(i.asset.startswith("wall") for i in op)


# ================================================================ moving
def test_assets_move_rotate_mirror_like_their_mesh():
    for key in ("tank", "separator", "v_esdv", "wall_solid", "poly_slope", "finfan"):
        for how in ("move", "rotate", "mirror"):
            it = make(key, {"al": "left"} if key == "wall_solid" else {"dir": 20} if key == "poly_slope" else None)[0]
            before = np.array([p for q in AS.shape_of(it).parts for f in q.faces for p in f])
            if how == "move":
                K.move_item(it, 3, -2, 1.5)
                want = before + [3, -2, 1.5]
            elif how == "rotate":
                K.rotate_item(it, 40, 1, 2)
                c, s = math.cos(math.radians(40)), math.sin(math.radians(40))
                q = before - [1, 2, 0]
                want = np.c_[1 + q[:, 0] * c - q[:, 1] * s, 2 + q[:, 0] * s + q[:, 1] * c, q[:, 2]]
            else:
                K.transform_item(it, lambda x, y: (-x, y), mirror=True)
                want = before * [-1, 1, 1]
            after = np.array([p for q in AS.shape_of(it).parts for f in q.faces for p in f])
            d = max(np.min(np.linalg.norm(after - w, axis=1)) for w in want[:: max(1, len(want) // 60)])
            assert d < 2e-3, (key, how, d)


# ================================================================ occlusion and exports
def test_occlusion_classes_filter_every_export(tmp_path):
    s = sess(make("tank"), make("grating"), make("handrail"), make("fence"))
    solid = {m["id"] for m in K.surface_mesh(s)}
    assert solid == {"tank0", "grating0", "fence0"}               # simplified: beams and posts of the open ones
    by = {i.id: i for i in s.items}
    full = {m["id"]: len(m["faces"]) for m in K.surface_mesh(s, "all")}
    part = {m["id"]: len(m["faces"]) for m in K.surface_mesh(s)}
    assert part["grating0"] < full["grating0"] and part["tank0"] == full["tank0"]
    assert {m["id"] for m in K.surface_mesh(s, "open")} == {"grating0", "handrail0", "fence0"}
    s.export = {"porous": "exclude"}
    assert {m["id"] for m in K.surface_mesh(s)} == {"tank0"}
    by["fence0"].policy = "solid"
    assert {m["id"] for m in K.surface_mesh(s)} == {"tank0", "fence0"}
    by["tank0"].occ = "pass"
    assert {m["id"] for m in K.surface_mesh(s)} == {"fence0"}
    names = [r[0] for r in K.box_rows(s) if len(r) > 1 and r[1] in ("Box", "Cylinder", "use 3D DXF import")]
    assert names == ["fence0"]


def test_items_of_old_files_marked_see_through_are_no_longer_exported_as_solid():
    s = K.Session.from_json({"items": [{"id": "G", "kind": "prism", "cls": "structure", "name": "G", "pts": [[0, 0], [2, 0], [2, 2], [0, 2]],
                                        "z0": 0, "z1": .1, "occlude": False}]})
    assert K.surface_mesh(s) == [] and len(K.surface_mesh(s, "open")) == 1 and len(K.box_rows(s)) == 4


def test_box_points_are_exact_or_flagged():
    s = sess(make("box", {"L": 3, "W": 2, "H": 2, "z0": .5}, x=5, y=4, rot=90), make("box", None, rot=30), make("tank", {"roof": "flat", "D": 6, "H": 4}, x=1, y=2),
             make("separator"), make("rack_bent", None, x=0, y=0, rot=0))
    for n, i in enumerate(s.items):
        i.name = f"i{n}"
    rows = {r[0]: r for r in K.box_rows(s) if len(r) > 3}
    assert rows["Name"][-1] == "Geometry" and rows["Name"][:12] == ["Name", "Shape", "Point 1 X", "Point 1 Y", "Point 1 Z", "Point 2 X", "Point 2 Y",
                                                                   "Point 2 Z", "Radius", "Height", "Layer", "Note"]
    assert rows["i0"][1:8] == ["Box", 4, 2.5, .5, 6, 5.5, 2.5] and rows["i0"][-1] == K.GEO_BOX
    assert rows["i1"][1] == "use 3D DXF import" and rows["i1"][-1] == K.GEO_MESH
    assert rows["i2"][1:5] == ["Cylinder", 1, 2, 0] and rows["i2"][8:10] == [3, 4] and rows["i2"][-1] == K.GEO_CYL
    assert rows["i3"][-1] == K.GEO_MESH
    assert {r[-1] for n, r in rows.items() if n.startswith("i4-")} == {K.GEO_BOX} and "i4-4" in rows
    # every exact row encloses exactly the faces of its part
    for it in (s.items[0], s.items[4]):
        for p in AS.shape_of(it).parts:
            _, a, b = box_of(p)
            v = np.array([q for f in p.faces for q in f])
            assert np.allclose(v.min(0), a, atol=1e-9) and np.allclose(v.max(0), b, atol=1e-9)


def test_output_units_scale_every_file_the_same(tmp_path):
    src = tmp_path / "d.dxf"
    d = ezdxf.new("R2018")
    d.header["$INSUNITS"] = 4
    d.modelspace().add_lwpolyline([(0, 0), (8000, 0), (8000, 6000), (0, 6000)], close=True)
    d.saveas(src)
    ext = {}
    for u in ("m", "ft"):
        s = K.open_drawing(str(src))
        s.items = make("box", {"L": 2, "W": 2, "H": 2}, x=2, y=2, rot=0)
        s.export = {"units": u}
        r = K.export_all(s, str(tmp_path / u))
        assert r["ok"], r["checks"]
        for f in ("2d_dxf", "3d_dxf"):
            q = ezdxf.readfile(r["files"][f])
            assert q.header["$INSUNITS"] == {"m": 6, "ft": 2}[u]
            from ezdxf import bbox
            ext[u, f] = bbox.extents(q.modelspace()).extmax
        ext[u, "row"] = next(x for x in K.box_rows(s) if x[0] == "box0")[5]
    for f in ("2d_dxf", "3d_dxf"):
        assert ext["ft", f].x * .3048 == pytest.approx(ext["m", f].x, abs=1e-6)
    assert ext["ft", "row"] == pytest.approx(3 / .3048, abs=1e-4) and ext["m", "row"] == 3


def test_export_files_and_signature(tmp_path):
    from openpyxl import load_workbook
    src = tmp_path / "d.dxf"
    d = ezdxf.new("R2018")
    d.header["$INSUNITS"] = 6
    d.modelspace().add_line((0, 0), (20, 20))
    d.saveas(src)
    s = K.open_drawing(str(src))
    s.items = make("tank") + make("grating") + make("pipe_run")
    s.zones = [{"id": "1", "name": "Z", "kind": "zone", "x0": 0, "y0": 0, "x1": 20, "y1": 20, "z0": 0, "z1": 6},
               {"id": "2", "name": "N", "kind": "null", "x0": 1, "y0": 1, "x1": 2, "y1": 2, "z0": 0, "z1": 2}]
    s.leaks = [K.Leak("L1", 1, 1, 1, "flange", True), K.Leak("L2", 2, 1, 1), K.Leak("L3", 3, 1, 1, status="rejected")]
    r = K.export_all(s, str(tmp_path / "o"))
    assert r["ok"] and r["checks"]["3d_open"]["ok"] and r["checks"]["3d"]["audit_errors"] == 0
    lay = {e.dxf.layer for e in ezdxf.readfile(r["files"]["3d_dxf"]).modelspace()}
    assert lay == {"D3D_VESSELS", "D3D_STRUCTURES", "D3D_PIPES"}
    assert all(e.dxf.layer.startswith("REF_") for e in ezdxf.readfile(r["files"]["3d_open_dxf"]).modelspace())
    wb = load_workbook(r["files"]["xlsx"])
    assert wb.sheetnames == ["CAD Creation items", "Leak sources", "Settings"]
    lk = list(wb["Leak sources"].values)
    assert lk[0][:7] == ("Tag", "Kind", "X (m)", "Y (m)", "Z (m)", "Confirmed", "Note") and [q[7] for q in lk[1:]] == ["confirmed", "pending", "rejected"]
    s2 = K.Session.load(r["files"]["session"])
    assert K.signature(s2) == r["signature"] == s2.info["export_sig"]
    # what makes the exports old, and what does not
    def changed(f):
        q = K.Session.from_json(json.loads(json.dumps(s.to_json())))
        f(q)
        return K.signature(q) != r["signature"]
    assert changed(lambda q: q.items[0].params.update(D=9))
    assert changed(lambda q: K.move_item(q.items[2], 0, 0, .5))
    assert changed(lambda q: setattr(q.items[1], "occ", "solid")) and changed(lambda q: setattr(q.items[1], "policy", "exclude"))
    assert changed(lambda q: K.set_leak_state(q.leaks[1], "confirmed")) and changed(lambda q: K.set_leak_state(q.leaks[0], "rejected"))
    assert changed(lambda q: q.export.update(units="ft")) and changed(lambda q: q.zones[1].update(z1=3))
    assert not changed(lambda q: (setattr(q.items[0], "color", "#ff0000"), setattr(q.items[0], "group", "g"), K.set_leak_state(q.leaks[1], "rejected")))


def test_study_uses_the_same_solids(tmp_path):
    st = Study(str(tmp_path))
    s = sess(make("tank", {"clr": 2, "sup": "legs", "D": 4}, x=5, y=5), make("grating"), make("handrail"), make("v_ball", {"z0": 1}, x=9, y=9),
             make("building", x=20, y=20, rot=0))
    s.source = "a.dxf"
    s.leaks = [K.Leak("L1", 5, 5, 1, "flange", True, fluid="Propane", parent="tank0", cone={"r1": .3, "r2": 0, "h": 2})]
    s.zones = [{"id": "1", "name": "Room", "kind": "zone", "x0": 17, "y0": 18, "x1": 23, "y1": 22, "z0": 0, "z1": 3, "hazards": "gas", "grade": "A"},
               {"id": "2", "name": "Yard", "kind": "zone", "x0": 0, "y0": 0, "x1": 10, "y1": 10, "z0": 0, "z1": 6, "hazards": "gas", "auto_h": True}]
    st.from_drawing(s, {})
    by = {o.name.split("] ")[1].split(" (")[0]: o for o in st.p.obstacles}
    assert by["tank0"].shape == "asset" and by["tank0"].blocks and not by["handrail0"].blocks
    p2 = Project.from_dict(json.loads(json.dumps(st.p.to_dict())))           # a .fgs round trip keeps the solids
    for p in (st.p, p2):
        assert project_solids(p).blocked(np.array([-5., 5, 5]), np.array([[15., 5, 5]]))[0]
        assert not project_solids(p).blocked(np.array([-5., 5.1, 1]), np.array([[4., 5.1, 1]]))[0]
    lk = st.p.leak_sources[0]
    assert (lk.fluid, lk.parent, lk.cone["h"]) == ("Propane", "tank0", 2)
    from fgsuite.core.d3d_setup import items
    t = next(r for r in items(st.p) if r[1] == "Target")
    assert t[5] == "5, 5, 1" and t[6] == "5, 5, 3" and t[10] == "0.3 / 0"
    room, yard = st.p.zones
    assert room.indoor and room.grade_override == {"gas": "A"}
    assert yard.floor_z == 0 and yard.ceiling_z == pytest.approx(1.1)        # heavy gas: up to the leak source + margin
    # moved in the study: the solid follows its box
    by["tank0"].x += 10
    assert not project_solids(st.p).blocked(np.array([-5., 5, 5]), np.array([[9., 5, 5]]))[0]


def test_valves_and_flanges_go_to_the_valves_of_the_study(tmp_path):
    from fgsuite.core import detect3d, model3d as M3
    from openpyxl import load_workbook
    st = Study(str(tmp_path))
    s = sess(make("v_ball", {"z0": 1}, x=9, y=9, rot=30), make("flange", x=3, y=3), make("reducer", x=6, y=3), make("tank", x=20, y=20), make("loading_arm", x=30, y=30))
    s.source = "a.dxf"
    s.items[1].occ = "pass"
    n = st.from_drawing(s, {})
    p = st.p
    assert n["fittings"] == len(p.fittings) == 3 and n["obstacles"] == len(p.obstacles) == 2
    assert [f.kind for f in p.fittings] == ["valve", "flange", "reducer"] and [f.blocks for f in p.fittings] == [True, False, True]
    v = p.fittings[0]
    x0, y0, x1, y1 = (f(q[i] for q in s.items[0].footprint()) for f, i in ((min, 0), (min, 1), (max, 0), (max, 1)))
    assert (v.x - v.lx / 2, v.y - v.ly / 2, v.x + v.lx / 2, v.y + v.ly / 2) == pytest.approx((x0, y0, x1, y1), abs=.35)
    # the same solids as an obstacle: also from a saved study, and they follow the valve when it is moved
    ref = Project(obstacles=obstacles_of(s.items[0]))
    eye, to = np.array([9., 9, 8]), np.array([[x, y, 0.] for x in np.arange(8, 10.01, .1) for y in np.arange(8, 10.01, .1)])
    want = project_solids(ref).blocked(eye, to)
    p2 = Project.from_dict(json.loads(json.dumps(p.to_dict())))
    assert want.any() and not want.all()
    for q in (p, p2):
        assert (project_solids(q).blocked(eye, to) == want).all()
    p2.fittings[0].x += 50
    assert not project_solids(p2).blocked(eye, to).any() and (project_solids(p2).blocked(eye + [50, 0, 0], to + [50, 0, 0]) == want).all()
    lay = [r[10] for r in M3.box_table(p)[1:]]
    assert "D3D_VALVES" in lay and "D3D_FITTINGS" in lay and not any("Flange" in r[0] for r in M3.box_table(p))
    assert M3.write_3d_dxf(p, str(tmp_path / "m.dxf"))["audit_errors"] == 0
    # again: the same ids, and what the engineer set stays
    ids = [f.id for f in p.fittings]
    p.fittings[2].include = False
    st.from_drawing(s, {})
    assert [f.id for f in p.fittings] == ids and not p.fittings[2].include and len(p.obstacles) == 2
    old = Project.from_dict({"fittings": [{"name": "V", "x": 1, "y": 1, "z": 1}]})                  # a study from before
    assert old.fittings[0].shape == "box" and len(project_solids(old)) == 1


def test_classic_box_table_flags_and_open_items(tmp_path):
    from fgsuite.core import model3d as M3
    p = Project()
    p.obstacles = [Obstacle(name="B", x=0, y=0, length=1, width=1, z0=0, z1=1), Obstacle(name="G", blocks=False),
                   *obstacles_of(make("separator")[0]), *obstacles_of(make("rack_bent", rot=0)[0])]
    rows = M3.box_table(p)
    assert rows[0][-1] == "Geometry" and rows[1][-1] == "Exact box" and not any(r[0] == "G" for r in rows)
    assert any(r[-1] == "Mesh (3DFACE)" for r in rows) and sum("rack_bent" in r[0] for r in rows) == 4
    assert M3.write_3d_dxf(p, str(tmp_path / "m.dxf"))["audit_errors"] == 0


def test_pasteorig_puts_every_detector_back_exactly(tmp_path):
    from fgsuite.core import cad_export as CX
    p = Project()
    p.cad = {"source": "x.dxf", "units": "mm", "origin_x": 612345678.9, "origin_y": 3398765432.1, "rot_deg": 17.35}
    p.zones = [Zone(x1=40, y1=40)]
    p.detectors = [Detector(tag="F", kind="flame", x=12.3456, y=7.6543), Detector(tag="G", kind="point_gas", x=1.1111, y=39.9),
                   Detector(tag="O", kind="opgd", x=0, y=0, x2=31.25, y2=18.5)]
    p.leak_sources = [LeakSource(tag="L", x=3.3, y=4.4)]
    CX.export_detectors(p, str(tmp_path / "d.dxf"))
    back = {b[0]: b[1:] for b in CX.read_back(p, str(tmp_path / "d.dxf"))}
    for lay, want in (("FG_FLAME_DETECTOR", (12.3456, 7.6543)), ("FG_GAS_POINT", (1.1111, 39.9)), ("FG_GAS_OPEN_PATH", (0, 0, 31.25, 18.5))):
        assert np.abs(np.subtract(back[lay], want)).max() < 1e-6, lay


# ================================================================ zones, leaks
def test_null_zones_belong_to_a_zone():
    z = {"id": "1", "name": "A", "kind": "zone", "x0": 0, "y0": 0, "x1": 10, "y1": 10, "z0": 0, "z1": 6}
    n = lambda **k: {"id": "2", "name": "N", "kind": "null", "x0": 1, "y0": 1, "x1": 2, "y1": 2, "z0": 0, "z1": 2, **k}  # noqa: E731
    s = K.Session(zones=[z, n()])
    assert K.zone_issues(s) == [] and s.zones[1]["parent"] == "1"
    for q, word in ((n(x0=20, x1=22), "no zone"), (n(parent="1", x0=20, x1=22), "outside"), (n(z0=7, z1=8), "outside"), (n(x1=14, parent="1"), "sticks out")):
        assert word in K.zone_issues(K.Session(zones=[z, q]))[0]["text"]
    s.leaks = [K.Leak("L", 1.5, 1.5, 1, confirmed=True)]
    assert "hides" in K.zone_issues(s)[0]["text"]


def test_leak_points_follow_their_asset_and_keep_their_state():
    it = make("pump", None, x=0, y=0, rot=0)[0]
    names = [q[4] for q in AS.leak_points(it)]
    assert "shaft seal / coupling" in names and len(names) >= 3
    x, y, z = AS.anchored(it, "shaft seal / coupling")
    s = sess(it, leaks=[K.Leak("L1", x, y, z, "seal", parent=it.id, anchor="shaft seal / coupling")])
    K.move_item(it, 5, 1, .3)
    K.resolve_relations(s)
    lk = s.leaks[0]
    assert (lk.x, lk.y, lk.z) == pytest.approx((x + 5, y + 1, z + .3), abs=1e-3)
    assert K.leak_state(lk) == "pending"
    K.set_leak_state(lk, "rejected")
    q = K.Session.from_json(json.loads(json.dumps(s.to_json()))).leaks[0]
    assert K.leak_state(q) == "rejected" and not q.confirmed
    s.items = []
    K.resolve_relations(s)
    assert lk.parent == ""


# ================================================================ files, presets, recognition
def test_old_and_unknown_files_load_with_safe_defaults():
    s = K.Session.from_json({"items": [{"id": "A", "kind": "prism", "cls": "equipment", "name": "A", "pts": [[0, 0], [1, 0], [1, 1]], "z1": 1, "future": 5},
                                       {"id": "B", "kind": "asset", "asset": "not_there", "cls": "equipment", "name": "B"}],
                             "leaks": [{"tag": "L", "x": 0, "y": 0, "confirmed": True, "future": 1}], "export": {"units": "furlong", "tess": "x"}})
    assert s.options() == AS.EXPORT_DEFAULTS and K.leak_state(s.leaks[0]) == "confirmed"
    K.resolve_relations(s)
    assert [m["id"] for m in K.surface_mesh(s, "all")] == ["A"] and K.item_issues(s.items[1])[0]["code"] == "asset"
    a = json.loads(json.dumps(s.to_json()))
    assert json.loads(json.dumps(K.Session.from_json(a).to_json())) == a and a["schema"] == 2
    o = Obstacle(name="x", shape="asset", asset={"asset": "not_there"}, x=0, y=0, length=1, width=1, z0=0, z1=1)
    p = Project()
    p.obstacles = [o]
    assert len(project_solids(p)) == 1                                       # an unreadable recipe is still its box


def test_shipped_presets_cover_the_list_and_build():
    want = {"200mm Concrete Blast Wall (H=4m)", "Partition Wall w/ Door", "Steel Grating Deck @ 3m", "DN100 Pipe @ 3.2m", "DN150 Pipe @ 3.2m", "DN200 Pipe @ 3.2m",
            "DN300 Pipe @ 3.2m", "ESDV Valve", "PSV Valve", "Vertical Tank 8m x 10m", "Horizontal Separator 2.5m x 8m", "Fin-Fan Cooler Bay", "Pipe-Rack Bent 6m",
            "Pump Skid + Seal Leak Point", "Open-Sided Compressor Shelter"}
    assert {p["name"] for p in PR.shipped()} == want
    for p in PR.shipped():
        t = REGISTRY.get(PR.check(p)["asset"])
        its, _ = PR.make(p, **{"path": {"path": PATH}, "area": {"pts": AREA}}.get(t.place, {}))
        assert its and all(not K.item_issues(i) for i in its)


def test_custom_presets_store_export_import(tmp_path):
    wd = str(tmp_path)
    s = sess(make("tank", {"D": 5.5}), make("slab"), make("pump", x=3, y=1, rot=20))
    s.leaks = [K.Leak("L", 3, 1, 1, "seal", True, parent="pump0", anchor="shaft seal / coupling")]
    PR.add(wd, [PR.from_selection(s, ["tank0"], "My tank"), PR.from_selection(s, ["slab0", "pump0"], "My set")])
    PR.add(wd, [PR.from_selection(s, ["tank0"], "My tank")])
    u = PR.user(wd)
    assert [p["name"] for p in u] == ["My tank", "My set", "My tank (2)"] and len({p["id"] for p in u}) == 3
    assert u[0]["params"]["D"] == 5.5
    its, lk = PR.make(u[1], x=100, y=50, rot=90, z=2)
    assert len(its) == 2 and its[0].kind == "prism" and its[1].rot == pytest.approx(110)
    assert not lk[0].confirmed and lk[0].parent == "pump0"
    data = json.dumps(PR.pack(u))
    assert len(PR.add(str(tmp_path / "b"), PR.read_file(data))) == 3
    assert PR.remove(wd, u[0]["id"]) and not PR.remove(wd, u[0]["id"]) and len(PR.user(wd)) == 2
    for bad in ("{", "[]", '{"format": "x"}', json.dumps({"format": PR.FORMAT, "presets": [{"name": "a", "asset": "nope"}]}),
                json.dumps({"format": PR.FORMAT, "presets": [{"name": "a", "items": [{"kind": "zzz"}]}]})):
        with pytest.raises(ValueError):
            PR.read_file(bad)
    (tmp_path / "presets.json").write_text("not json")
    assert len(PR.catalog(wd)) == len(PR.shipped())


def test_recognised_items_get_a_type_confidence_and_reason(tmp_path):
    d = ezdxf.new("R2018")
    d.header["$INSUNITS"] = 6
    m = d.modelspace()
    m.add_circle((10, 10), 4, dxfattribs={"layer": "TANKS"})
    m.add_lwpolyline([(20, 0), (28, 0), (28, 2.5), (20, 2.5)], close=True, dxfattribs={"layer": "EQ-SEPARATOR"})
    m.add_lwpolyline([(0, 20), (9, 20), (9, 20.2), (0, 20.2)], close=True, dxfattribs={"layer": "WALLS"})
    for y in (30, 30.1683):
        m.add_line((0, y), (20, y), dxfattribs={"layer": "PIPING"})
    d.saveas(tmp_path / "r.dxf")
    s = K.open_drawing(str(tmp_path / "r.dxf"))
    K.suggest(s)
    got = {i.rec_type: i for i in s.items}
    assert {"tank", "separator", "wall_solid", "pipe_run"} <= set(got), {i.name: (i.rec_type, i.reason) for i in s.items}
    assert "Ø8.0m" in got["tank"].reason and "DN150" in got["pipe_run"].reason and got["tank"].candidate
    assert all(0 < i.conf < 1 for i in s.items)
    t = RM.assign(got["tank"], "tank")[0]
    assert t.params["D"] == 8 and (t.x, t.y) == (10, 10) and t.zrange() == got["tank"].zrange()
    e = RM.assign(got["separator"], "separator")[0]
    assert e.params["D"] == 2.5 and AS.shape_of(e).info["overall length"] == pytest.approx(8, abs=.01)
    w = RM.assign(got["wall_solid"], "wall_solid")[0]
    assert w.params["t"] == pytest.approx(.2) and len(w.path) == 2 and w.zrange() == got["wall_solid"].zrange()
    assert RM.assign(got["pipe_run"], "pipe_run")[0].params["dn"] == 150


def test_items_can_be_picked_from_lines_as_library_types():
    made, _ = REGISTRY.convert("separator", [{"pts": [(0, 0), (8, 0), (8, 2), (0, 2)], "closed": True}])
    assert made[0].asset == "separator" and made[0].params["D"] == 2
    made, _ = REGISTRY.convert("wall_fire", [{"pts": [(0, 0), (8, 0), (8, 2)], "closed": False}], {"h": 5})
    assert made[0].path[-1][:2] == [8, 2] and made[0].z1 == 5


def test_null_zone_rules_of_the_study():
    from fgsuite.core.zone_rules import null_zone_issues
    p = Project()
    p.zones = [Zone(name="A", x1=10, y1=10)]
    p.null_zones = [NullZone(name="orphan"), NullZone(name="far", parent_id=p.zones[0].id, x0=50, x1=60)]
    assert len(null_zone_issues(p)) == 2


@pytest.mark.parametrize("key", [k for k in SOLID if REGISTRY.get(k).place in ("point", "axis")])
def test_the_plan_is_as_large_as_the_solid_seen_from_above(key):
    """The outline is what the 2D DXF and the page show: it must span the same plan as the 3D body."""
    for it in make(key, {}):
        s = sess([it])
        P = [q for faces, _ in K.item_shells(s, it) for f in faces for q in f]
        fp = it.footprint()
        for ax in (0, 1):
            a, b = (min(q[ax] for q in P), max(q[ax] for q in P)), (min(q[ax] for q in fp), max(q[ax] for q in fp))
            size = max(a[1] - a[0], .1)
            assert abs(a[0] - b[0]) < .35 * size + .1 and abs(a[1] - b[1]) < .35 * size + .1, (key, ax, a, b)
