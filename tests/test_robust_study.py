"""What an expert review of the whole suite found: figures that must not depend on the order of the work, on a border line of the
drawing or on how the volume is described to Detect3D."""
import copy
import itertools

import ezdxf
import numpy as np
import pytest

from fgsuite.core import applications as APP
from fgsuite.core import workflow as WF
from fgsuite.core.coverage import build_grid, compute, equipment_boxes, handed_over, handover_parts, part_points, result, zone_detectors_for
from fgsuite.core.d3d_setup import items
from fgsuite.core.model import Detector, Equipment, NullZone, Project, Zone
from fgsuite.core.occlusion import project_solids
from fgsuite.core.ranking import rank_zone
from fgsuite.web.study import Study


def study(tmp_path, key, split=True, toxic=False):
    s = Study(str(tmp_path))
    s.set_project(APP.build(key, {"split": split, "toxic": toxic}))
    j = s.auto_layout({"quality": "fast"})
    s.p.detectors += [Detector(**d) for d in j["new"]]
    return s


def vessel(tag, zone_id, x, y=5.0, fluid="Natural gas", psig=900.0, **kw):
    d = {"length": 3, "width": 2, "height": 2, "nbp_c": -161.0 if fluid == "Natural gas" else 300.0, **kw}
    return Equipment(tag=tag, zone_id=zone_id, x=x, y=y, fluid=fluid, pressure_psig=psig, **d)


def inner(b, e=1e-4):
    """A box as a null-zone; a grid point exactly on its edge still belongs to the equipment beside it."""
    return {**{k: v + e for k, v in zip(("x0", "y0", "z0"), b[:3])}, **{k: v - e for k, v in zip(("x1", "y1", "z1"), b[3:])}}


# ------------------------------------------------------------------ ranking
def test_adding_equipment_never_lowers_a_grade():
    gas, fire = Zone(name="Gas", hazards="gas", x1=20, y1=20), Zone(name="Fire", hazards="fire", x1=40, y1=20)
    a, b, c = vessel("V-1", gas.id, 5), vessel("TK-9", fire.id, 30, fluid="Lube oil", psig=5), vessel("V-2", "", 12)
    for order in itertools.permutations([a, b, c]):
        p, was = Project(zones=[gas, fire]), {}
        for e in order:
            p.equipment.append(e)
            now = {(z.id, h): r.rank if r.grade != "N/A" else -99 for z in p.zones for h, r in rank_zone(p, z).items()}
            assert all(now[k] >= v for k, v in was.items()), [e.tag for e in order]
            was = now
        assert rank_zone(p, fire)["fire"].governing_tag in ("V-1", "V-2")       # it stands there and burns, whoever owns it


def test_items_of_a_zone_for_the_same_hazard_stay_there():
    a, b = Zone(name="A", hazards="gas", x1=20, y1=20), Zone(name="B", hazards="gas", x0=20, x1=40, y1=20)
    p = Project(zones=[a, b], equipment=[vessel("V-1", a.id, 5), vessel("V-2", b.id, 30)])
    assert [e.tag for e in p.zone_equipment(b.id)] == ["V-2"]


# ------------------------------------------------------------------ detectors where they cannot work
def one(kind, **kw):
    z = Zone(x1=20, y1=20, name="Z")
    p = Project(zones=[z], equipment=[Equipment(tag="T-1", zone_id=z.id, x=7, y=7, length=6, width=6, height=6, fluid="Natural gas", nbp_c=-161.0, pressure_psig=900)])
    p.detectors = [Detector(tag="D-1", kind=kind, zone_id=z.id, **kw)]
    return p, z


@pytest.mark.parametrize("kind,hz", [("flame", "fire"), ("point_gas", "gas")])
def test_a_detector_inside_a_solid_sees_nothing(kind, hz):
    p, z = one(kind, x=10, y=10, z=4)
    assert compute(p, z, hz).cov_1oon == 0
    said = [i["en"] for s in WF.guide(p)["steps"] for i in s["items"] if i["lv"] == "todo"]
    assert any("D-1 stands inside T-1" in t for t in said)
    p.detectors[0].x = 3
    assert compute(p, z, hz).cov_1oon > 0


def test_a_detector_on_a_wall_does_not_look_through_the_vessel():
    p, z = one("flame", x=7, y=10, z=4, pan_deg=180, tilt_deg=0)       # on the west side, looking west
    s = project_solids(p)
    west, east = np.array([[2.0, 10, 3]]), np.array([[18.0, 10, 3]])
    p0 = np.array([7.0, 10, 4])
    assert not s.blocked(p0, west)[0] and s.blocked(p0, east)[0]
    assert not s.buried(p0) and s.buried(np.array([10.0, 10, 4])) == "T-1"
    # a coarse outline: 10 cm in the box is still "on it"
    assert not s.blocked(np.array([7.1, 10, 4]), west)[0]


def test_solids_inside_is_the_same_as_one_by_one():
    p = APP.build("refinery", {"split": True})
    s = project_solids(p)
    P = np.random.default_rng(1).uniform((-2, -2, -1), (60, 60, 12), (20000, 3))
    each = np.zeros(len(P), bool)
    for q in s.items:
        each |= q.inside(P)
    assert (s.inside(P) == each).all() and each.any()


def test_a_detector_in_a_room_does_not_vote_outside():
    out, room = Zone(name="Yard", hazards="gas", x1=40, y1=40), Zone(name="Room", hazards="gas", x0=10, y0=10, x1=16, y1=16, indoor=True)
    p = Project(zones=[out, room], detectors=[Detector(tag="GD-1", kind="point_gas", zone_id=room.id, x=13, y=13, z=1),
                                              Detector(tag="GD-2", kind="point_gas", zone_id=out.id, x=30, y=30, z=1)])
    assert [d.tag for d in zone_detectors_for(p, out, "gas")] == ["GD-2"]
    assert "GD-1" in [d.tag for d in zone_detectors_for(p, room, "gas")]


# ------------------------------------------------------------------ graded volume
def test_the_ground_under_raised_equipment_is_graded():
    z = Zone(x1=20, y1=20, hazards="gas")
    p = Project(zones=[z], equipment=[vessel("S-1", z.id, 8, 8, elevation=1.5)])
    g = build_grid(p, z)
    low = g.graded & (g.pts[:, 2] < 1)
    assert low.any() and ((g.pts[low, 0] > 8) & (g.pts[low, 0] < 11)).any()
    p.equipment[0].elevation = 5
    assert not (build_grid(p, z).graded & (g.pts[:, 2] < 2.9)).any()          # 2 m below it and no more


def test_a_thin_zone_has_points():
    z = Zone(x1=.4, y1=20)
    assert build_grid(Project(zones=[z]), z).graded.any()


@pytest.mark.parametrize("key,toxic", [("lpg_storage", False), ("refinery", False), ("well_bay", False), ("sour", True)])
def test_the_handover_gives_the_volume_of_the_study(tmp_path, key, toxic):
    s = study(tmp_path, key, toxic=toxic)
    n = 0
    for z in s.p.zones:
        got = handover_parts(s.p, z)
        n += sum(len(q.nulls) for q in got)
        if not equipment_boxes(s.p, z):
            continue
        g, seen = build_grid(s.p, z), 0
        for q in got:
            assert q.nulls and len(q.nulls) <= 20 and q.left < .1 * q.graded + 1
            for i, a in enumerate(q.nulls):                                   # no overlaps, inside the box
                assert all(q.box[k] - 1e-6 <= a[k] < a[k + 3] <= q.box[k + 3] + 1e-6 for k in range(3))
                for b in q.nulls[i + 1:]:
                    assert not all(min(a[k + 3], b[k + 3]) - max(a[k], b[k]) > .02 for k in range(3))
            seen = seen | part_points(g, q)
        assert not (g.graded & ~seen).any() and seen.sum() < 1.12 * g.graded.sum()
        assert all(abs(own - his) < .04 for _h, own, his in handed_over(s.p, z))
    rows = items(s.p)
    assert sum(1 for r in rows if r[1] == "Null-Zone" and "outside" in r[2]) == n
    zones = {r[2] for r in rows if r[1] == "Zone"}
    assert all(r[3][len("Zone = "):] in zones for r in rows if r[1] == "Null-Zone")


def test_the_whole_box_figure_stands_beside_the_one_of_the_study(tmp_path):
    s = study(tmp_path, "lpg_storage")
    row = next(r for r in s.coverage_all().values() if r["hazard"] == "gas")
    z = s.p.zone(row["zone"])
    q = copy.deepcopy(s.p)
    q.zone(z.id).graded_mode = "zone"
    assert abs(row["whole"] - compute(q, q.zone(z.id), "gas").cov_2oon) < 1e-3 and row["whole"] < row["achieved"]


# ------------------------------------------------------------------ one zone for every hazard
def test_a_combined_zone_is_pointed_out(tmp_path):
    s = Study(str(tmp_path))
    s.set_project(APP.build("lpg_storage", {"split": False}))
    at = [i["at"] for st in s.derived()["guide"]["steps"] for i in st["items"]]
    assert f"split:{s.p.zones[0].id}" in at
    s.set_project(APP.build("lpg_storage", {"split": True}))
    assert not any(str(i["at"]).startswith("split:") for st in s.derived()["guide"]["steps"] for i in st["items"])


def test_shared_equipment_is_ranked_with_the_factors_of_each_zone(tmp_path):
    s = Study(str(tmp_path))
    s.set_project(APP.build("refinery", {"split": True}))
    d = s.derived()
    for z in s.p.zones:
        for e in s.p.zone_equipment(z.id):
            q = d["equipment"][e.id]
            assert z.id in q.get("by", {}) or e.zone_id == z.id


# ------------------------------------------------------------------ results that are calculated once
def test_a_kept_result_follows_every_change():
    p, z = one("flame", x=3, y=10, z=4, pan_deg=0)
    a = result(p, z, "fire")
    assert result(p, z, "fire") is a
    p.detectors[0].pan_deg = 90
    b = result(p, z, "fire")
    assert b is not a and b.cov_1oon == compute(p, z, "fire").cov_1oon


# ------------------------------------------------------------------ drawings
def plant(path, border="WALL", eq="EQUIPMENT", names=("V-101", "V-102", "P-101A", "P-101B"), rot=0.0):
    doc = ezdxf.new("R2010", setup=True)
    doc.header["$INSUNITS"] = 6
    m, ents = doc.modelspace(), []
    for (x, y, w, h), t in zip(((5, 16, 8, 2.6), (18, 16, 8, 2.6), (7, 5, 2.4, 1), (14, 5, 2.4, 1)), names):
        ents.append(m.add_lwpolyline([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], close=True, dxfattribs={"layer": eq}))
        ents.append(m.add_text(t, height=.35, dxfattribs={"layer": "TEXT", "insert": (x + .3, y + .3)}))
    ents.append(m.add_lwpolyline([(0, 0), (40, 0), (40, 25), (0, 25)], close=True, dxfattribs={"layer": border}))
    if rot:
        for e in ents:
            e.transform(ezdxf.math.Matrix44.z_rotate(np.radians(rot)))
    doc.saveas(path)
    return str(path)


def read(path):
    from fgsuite.core import cad_convert as K
    s = K.open_drawing(path)
    K.recognise(s)
    return s, sorted(i.name for i in s.items if i.include and i.cls in ("equipment", "vessel"))


@pytest.mark.parametrize("border", ["SLAB", "PAVING", "A-01", "0", "ZONE 1", "EQUIPMENT"])
def test_a_border_round_the_plant_is_not_equipment(tmp_path, border):
    s, got = read(plant(tmp_path / "a.dxf", border))
    assert got == ["P-101A", "P-101B", "V-101", "V-102"]
    assert not [i for i in s.items if i.include and i.kind == "prism" and max(p[0] for p in i.pts) > 39]     # and hides nothing


def test_a_single_item_keeps_its_outline(tmp_path):
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 6
    m = doc.modelspace()
    m.add_lwpolyline([(0, 0), (9, 0), (9, 4), (0, 4)], close=True, dxfattribs={"layer": "0"})
    m.add_text("COMPRESSOR K-101", height=.3, dxfattribs={"insert": (1, 2)})
    m.add_lwpolyline([(6, 1), (8, 1), (8, 3), (6, 3)], close=True, dxfattribs={"layer": "0"})           # its motor, without a name
    doc.saveas(tmp_path / "k.dxf")
    _s, got = read(str(tmp_path / "k.dxf"))
    assert got == ["K-101"]


def test_words_of_other_languages():
    from fgsuite.core.equip import read_words
    for t, k in (("BALLON B-101", "vessel_v"), ("POMPE P-101A", "pump"), ("BAC R-201", "tank"), ("AIR RECEIVER", None), ("PIG RECEIVER", "pig_launcher")):
        assert [q[0].key for q in read_words(t)][:1] == ([k] if k else []), t


def test_a_turned_plant_is_told(tmp_path):
    from fgsuite.core import cad_convert as K
    warn = {w["code"]: w for w in K.open_drawing(plant(tmp_path / "t.dxf", rot=30)).info["warnings"]}
    assert warn["turned"]["rot"] == pytest.approx(-30, abs=.1)
    s = K.open_drawing(plant(tmp_path / "s.dxf"))
    assert "turned" not in {w["code"] for w in s.info["warnings"]}
    s = K.open_drawing(str(tmp_path / "t.dxf"))
    K.set_rotation(s, warn["turned"]["rot"])
    K.recognise(s)
    v = next(i for i in s.items if i.name == "V-101")
    xs = [p[0] for p in v.pts]
    assert max(xs) - min(xs) == pytest.approx(8, abs=.05)


def test_the_toxic_zone_of_a_drawing_is_where_people_are(tmp_path):
    from fgsuite.core.cad_study import ProcessData, zones_round
    p = Project(equipment=[vessel("V-1", "", 5, height=6)])
    p.philosophy.toxic_gas = True
    zones_round(p, ProcessData(fluid="Natural gas", h2s_ppm=20000))
    t = next(z for z in p.zones if z.hazards == "toxic")
    assert (t.floor_z, t.ceiling_z) == (0, 2.5)


# ------------------------------------------------------------------ second round
def test_zones_over_the_same_ground_share_the_equipment():
    low, roof = Zone(name="low", hazards="gas", x1=20, y1=20, ceiling_z=4), Zone(name="roof", hazards="gas", x1=20, y1=20, floor_z=4, ceiling_z=8)
    p = Project(zones=[low, roof], equipment=[vessel("K-1", low.id, 8)])
    a = {z.name: rank_zone(p, z)["gas"].grade for z in p.zones}
    assert a["low"] == a["roof"] != "N/A" and build_grid(p, roof).graded.any()
    near = Zone(name="near", hazards="gas", x0=6, x1=14, y1=20)
    p.zones[1:] = [near]
    assert rank_zone(p, near)["gas"].governing_tag == "K-1"
    # decks with equipment of their own stay apart
    deck = Zone(name="deck", hazards="gas", x1=20, y1=20, floor_z=10, ceiling_z=14)
    p.zones[1:] = [deck]
    p.equipment.append(vessel("V-9", deck.id, 3, elevation=10))
    assert [e.tag for e in p.zone_equipment(deck.id)] == ["V-9"] and [e.tag for e in p.zone_equipment(low.id)] == ["K-1"]


def crowd(n=30):
    r = np.random.default_rng(3)
    z = Zone(name="Crowd", hazards="gas", x1=60, y1=40, ceiling_z=8)
    p = Project(zones=[z], equipment=[vessel(f"V-{i}", z.id, float(r.uniform(1, 55)), float(r.uniform(1, 35))) for i in range(n)])
    p.detectors = [Detector(tag=f"GD-{i}", kind="point_gas", zone_id=z.id, x=float(r.uniform(1, 59)), y=float(r.uniform(1, 39)), z=1.5) for i in range(40)]
    return p, z


def test_a_crowded_zone_is_handed_over_in_pieces_that_follow_the_equipment():
    import time
    p, z = crowd()
    p.null_zones = [NullZone(name="pit", parent_id=z.id, x0=10, y0=10, z0=0, x1=50, y1=14, z1=1, reason="pit")]
    t = time.time()
    rows = items(p)
    assert time.time() - t < 8
    got = handover_parts(p, z)
    assert 1 < len(got) <= 12 and len({q.name for q in got}) == len(got)
    (_h, own, his), = handed_over(p, z)
    assert abs(own - his) < .025
    pit = [r for r in rows if r[1] == "Null-Zone" and r[2].startswith("pit")]
    assert len(pit) > 1 and all(r[3].startswith("Zone = Crowd - part") for r in pit)


def test_the_results_of_the_pieces_come_back_as_one(tmp_path):
    from openpyxl import Workbook

    from fgsuite.core import d3d_native as N
    from fgsuite.core.detect3d import import_coverage
    p, z = crowd()
    got, g, cr = handover_parts(p, z), build_grid(p, z), compute(p, z, "gas")

    def book(parts, name):
        wb = Workbook()
        wb.active.title = "Cover Sheet"
        wb.active.append(["Gas Detector Coverage"])
        ws = wb.create_sheet("Gas Coverage by Risk Grade")
        ws.append(["Zone", "Zero (0ooN)", "1 or more (≥1ooN)", "2 or more (≥2ooN)", "3 or more (≥3ooN)"])
        for q in parts:
            c = cr.counts[part_points(g, q)]
            ws.append([q.name, *[float(v) for v in ((c == 0).mean(), (c >= 1).mean(), (c >= 2).mean(), (c >= 3).mean())]])
        f = str(tmp_path / name)
        wb.save(f)
        return f
    s = N.scan([book(got, "Gas_Detector_Coverage.xlsx")], p)
    assert [(r.zone, zid) for r, zid, _f in s.coverage] == [("Crowd", z.id)], s.warnings
    N.apply(p, s)
    his = handed_over(p, z)[0][2]
    assert p.d3d_results[-1].cov_2plus == pytest.approx(his, abs=.01)         # two pieces share the points of their common edge
    s = N.scan([book(got[:-1], "Gas_Detector_Coverage.xlsx")], p)
    assert not s.coverage and "missing" in " ".join(s.warnings)
    # the same from a table
    rows = [[q.name, *[float(v) for v in ((c == 0).mean(), (c == 1).mean(), (c >= 2).mean())]] for q in got for c in [cr.counts[part_points(g, q)]]]
    res = import_coverage(p, rows, {"zone": 0, "cov_0": 1, "cov_1": 2, "cov_2plus": 3}, "gas")
    assert len(res) == 1 and res[0].cov_2plus == pytest.approx(his, abs=.01)


def test_a_save_that_fails_keeps_the_last_good_study(tmp_path):
    f = tmp_path / "a.fgs"
    p = Project(zones=[Zone(name="A")])
    p.save(str(f))
    good = f.read_bytes()
    p.zones[0].name = "\ud800"
    with pytest.raises(UnicodeError):
        p.save(str(f))
    assert f.read_bytes() == good and [q.name for q in tmp_path.iterdir()] == ["a.fgs"]
    f.write_bytes(good[:len(good) // 2])
    with pytest.raises(ValueError, match="damaged"):
        Project.load(str(f))


def test_save_does_not_replace_another_study_without_asking(tmp_path):
    from fgsuite.web.study import handle
    s = Study(str(tmp_path))
    s.p.info.name = "One"
    first = handle(s, None, "POST", "/study/save", {"path": str(tmp_path / "One.fgs")})
    assert first["saved"] and handle(s, None, "POST", "/study/save", {}).get("saved")
    t = Study(str(tmp_path))
    assert "exists" in handle(t, None, "POST", "/study/save", {"path": first["saved"]})
    assert handle(t, None, "POST", "/study/save", {"path": first["saved"], "overwrite": True})["saved"]


def shapes_dxf(path, rects=(), circles=(), texts=(), lines=()):
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 6
    m = doc.modelspace()
    for x, y, w, h in rects:
        m.add_lwpolyline([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], close=True, dxfattribs={"layer": "EQUIPMENT"})
    for x, y, r in circles:
        m.add_circle((x, y), r, dxfattribs={"layer": "EQUIPMENT"})
    for t, x, y in texts:
        m.add_text(t, height=.4, dxfattribs={"layer": "TEXT", "insert": (x, y)})
    for a, b in lines:
        m.add_line(a, b, dxfattribs={"layer": "PIPING"})
    doc.saveas(path)
    return str(path)


def test_two_pumps_joined_by_a_pipe_stay_two_pumps(tmp_path):
    f = shapes_dxf(tmp_path / "p.dxf", [(0, 0, 2.4, 1), (6, 0, 2.4, 1)], texts=[("P-101A", .3, .3), ("P-101B", 6.3, .3)],
                   lines=[((2.4, .4), (6, .4)), ((2.4, .6), (6, .6))])
    assert read(f)[1] == ["P-101A", "P-101B"]


def test_a_bank_of_coolers_and_a_package_do_not_vanish(tmp_path):
    f = shapes_dxf(tmp_path / "c.dxf", [(0, 0, 20, 8)], texts=[("E-401A", 2, 4), ("E-401B", 9, 4), ("E-401C", 16, 4)])
    assert len(read(f)[1]) == 1
    s, got = read(shapes_dxf(tmp_path / "k.dxf", [(0, 0, 14, 5)], texts=[("K-201", 2, 2), ("E-201", 11, 2)]))
    assert not got and [i for i in s.items if not i.include and "check" in i.note]


def test_the_tank_is_the_item_and_not_its_dike(tmp_path):
    s, got = read(shapes_dxf(tmp_path / "t.dxf", [(0, 0, 30, 30)], [(15, 15, 8)], [("T-501", 14, 15)]))
    t = next(i for i in s.items if i.name == "T-501")
    assert got == ["T-501"] and t.kind == "vcyl"


def piped(path, unit=1.0, header=6, rot=0.0, texts=(), dim=None, sheet=False):
    """Two pumps on a common line, vessels, 6" pipes of two lines; ``unit``: drawing units in a metre."""
    doc = ezdxf.new("R2010", setup=True)
    doc.header["$INSUNITS"] = header
    m, ents = doc.modelspace(), []
    rect = lambda x, y, w, h: [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]  # noqa: E731
    pump = doc.blocks.new("PUMP_X")
    pump.add_lwpolyline(rect(-1.2, -.5, 2.4, 1), close=True)
    pump.add_circle((-.6, 0), .4)
    E, T = {"layer": "EQUIPMENT"}, {"layer": "TEXT"}
    for x, t in ((8, "P-101A"), (13, "P-101B")):
        ents += [m.add_blockref("PUMP_X", (x, 5), dxfattribs=E), m.add_text(t, height=.35, dxfattribs={**T, "insert": (x - 1, 3.6)})]
    for x, t in ((5, "V-101"), (18, "V-102")):
        ents += [m.add_lwpolyline(rect(x, 16, 8, 2.6), close=True, dxfattribs=E), m.add_text(t, height=.35, dxfattribs={**T, "insert": (x + 2, 17)})]
    for y in (9, 10, 11, 12):
        ents += [m.add_line((3, y + d), (28, y + d), dxfattribs={"layer": "PIPING"}) for d in (-.08415, .08415)]
    for x in (8, 13, 22):
        ents += [m.add_line((x + d, 5.5), (x + d, 8.9), dxfattribs={"layer": "PIPING"}) for d in (-.08415, .08415)]
    ents += [m.add_text(t, height=.35, dxfattribs={**T, "insert": (1, 22 - i)}) for i, t in enumerate(texts)]
    M = ezdxf.math.Matrix44.scale(unit) @ ezdxf.math.Matrix44.z_rotate(np.radians(rot))
    for e in ents:
        e.transform(M)
    if dim:
        for x in (0, 10):
            m.add_linear_dim(base=(0, -2 * unit), p1=(x * unit, 0), p2=((x + 9) * unit, 0), text=dim(9)).render()
    if sheet:
        a, b, c, d = -25 * unit, -8 * unit, 45 * unit, 42 * unit
        m.add_lwpolyline([(a, b), (c, b), (c, d), (a, d)], close=True)
        for k in range(6):
            m.add_line((c - 15 * unit, b + 2 * k * unit), (c, b + 2 * k * unit))
    doc.saveas(path)
    return str(path)


@pytest.mark.parametrize("unit,header,want,ask", [(1, 6, "m", False), (1000, 4, "mm", False), (1 / .3048, 2, "ft", False), (1 / .3048, 6, "ft", True),
                                                  (1 / .3048, 0, "ft", True), (1, 2, "m", True), (1, 0, "m", False), (1000, 0, "mm", False)])
@pytest.mark.parametrize("rot", [0, 30])
def test_the_unit_is_read_from_the_drawing_itself(tmp_path, unit, header, want, ask, rot):
    from fgsuite.core import cad_convert as K
    s = K.open_drawing(piped(tmp_path / "u.dxf", unit, header, rot))
    assert s.settings["units"] == want, s.info["units_reason"]
    q = s.info["ask"].get("units")
    assert bool(q) == ask or not ask and q["unit"] == want
    if ask:
        o = {x["unit"]: x for x in q["options"]}[want]
        assert ["V-101", 8.0, 2.6] in [[t, round(a, 1), round(b, 1)] for t, a, b in o["items"]] and q["why"]
    assert ("turn" in s.info["ask"]) == bool(rot)


def test_other_evidence_of_the_unit(tmp_path):
    from fgsuite.core import cad_convert as K
    from fgsuite.core.unit_check import evidence
    for i, (kw, want) in enumerate(((dict(texts=("8'-6\"", "EL 12'-0\"", "24' - 3 1/2\"")), ("ft", "in")), (dict(texts=("ALL DIMENSIONS ARE IN FEET",)), ("ft", "in")),
                                    (dict(dim=lambda v: f"{v * 1000:.0f}"), ("m",)), (dict(dim=lambda v: f"{v:.2f} ft"), ("ft",)))):
        s = K.open_drawing(piped(tmp_path / f"{i}.dxf", 1, 6, **kw))
        from fgsuite.core.cad import get_index
        r = evidence(get_index(s.source), "m", 40)
        said = {o["unit"]: o["score"] for o in r["options"]}
        plain = {o["unit"]: o["score"] for o in evidence(get_index(piped(tmp_path / f"{i}p.dxf")), "m", 40)["options"]}
        assert all(said[u] > plain[u] for u in want if u in said) and any(u in said for u in want), (kw, r)


@pytest.mark.parametrize("rot,sheet", [(0, False), (30, False), (-17.5, False), (45, False), (25, True)])
def test_the_angle_of_the_drawing_changes_nothing(tmp_path, rot, sheet):
    from fgsuite.core import cad_convert as K
    s, got = read(piped(tmp_path / "r.dxf", rot=rot, sheet=sheet))
    assert got == ["P-101A", "P-101B", "V-101", "V-102"]
    runs = [i for i in s.items if i.kind == "pipe" and i.include]
    assert len(runs) >= 7 and all(abs(r.od - .1683) < 1e-3 for r in runs)
    a = next(i for i in s.items if i.name == "P-101A").footprint()
    c, d = np.cos(np.radians(rot)), np.sin(np.radians(rot))
    assert np.mean([p[0] for p in a]) == pytest.approx(8 * c - 5 * d, abs=.02) and np.mean([p[1] for p in a]) == pytest.approx(8 * d + 5 * c, abs=.02)
    assert abs(abs(s.info["turn"]) - abs(rot)) < .1
    if rot:                                                                  # turned straight by the engineer: the same items
        K.set_rotation(s, -s.info["turn"])
        K.recognise(s)
        assert sorted(i.name for i in s.items if i.include and i.cls in ("equipment", "vessel")) == got
