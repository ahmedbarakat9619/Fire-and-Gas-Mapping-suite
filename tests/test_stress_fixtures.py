"""The generated stress drawings (generate_stress_dxfs.py) against their manifest: import, blocks, tracing, solids, exports.

The drawings are made afresh in a temporary folder. The 20 000 item benchmark is marked ``slow``:
    python -m pytest -q -s tests -m slow
"""
import json
import math
import os
import subprocess
import sys
import threading
import time
from collections import Counter
from pathlib import Path

import ezdxf
import numpy as np
import pytest

from fgsuite.core import assets as AS
from fgsuite.core import cad as C
from fgsuite.core import cad_convert as K
from fgsuite.core import cad_export as CX
from fgsuite.core import doctor as D
from fgsuite.core import levels as LV
from fgsuite.core import surface_graph as SG
from fgsuite.core import trace_ops as T
from fgsuite.core.cad_select import Selector
from fgsuite.core.model import Detector, Project, Zone
from fgsuite.core.occlusion import project_solids
from fgsuite.core.solids import mesh_report
from fgsuite.web.study import obstacles_of

from . import generate_stress_dxfs as G
from .test_browser_ui import needs_browser

FAST = ["01_utm_high_coords.dxf", *(f"02_unitless_and_mixed/{u}.dxf" for u in ("unitless", "mm", "cm", "inches", "feet")),
        "03_nested_mirrored_blocks.dxf", "04_micro_gaps_and_tjunctions.dxf", "05_dirty_cad_hell.dxf", "06_arabic_utf8_contrast.dxf",
        "07_bulges_arcs_splines.dxf", "08_sloped_pipes_racks.dxf", "09_vessels_buildings_open.dxf", "11_r12_legacy_ascii.dxf", "12_combined_mini_plant.dxf"]
MODELS = ["08_sloped_pipes_racks.dxf", "09_vessels_buildings_open.dxf", "12_combined_mini_plant.dxf"]
POLICIES = ("simplified", "solid", "exclude")


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    out = tmp_path_factory.mktemp("stress")
    G.generate(out)
    man = json.loads((out / "expected_manifest.json").read_text(encoding="utf8"))
    return out, {e["filename"]: e for e in man["fixtures"]}


class Sheet:
    """One drawing opened by the program, with its line of the manifest. ``to`` uses only numbers of the manifest."""

    def __init__(self, made, name):
        self.e = made[1][name]
        self.path = str(made[0] / name)
        self.s = K.open_drawing(self.path)
        self.idx = C.get_index(self.s.source)
        self.k = self.e.get("metres_per_unit") or C.UNITS[C.INSUNITS_CODE[self.e["insunits"]]]
        self.warn = {w["code"]: w for w in self.s.info["warnings"]}

    def to(self, p):
        return tuple((v - o) * self.k for v, o in zip(p, self.e["origin_offset"]))

    def m(self, name):
        return [q for q in self.e["known_gaps_m"] if q["name"] == name][0]


@pytest.fixture
def sheet(made):
    return lambda name: Sheet(made, next(n for n in made[1] if n.startswith(name) or n.endswith("/" + name)))


def within(seconds, f, *a, **k):
    """f(...) in a thread: a search that never ends fails the test, it does not hang the run."""
    box = {}

    def run():
        try:
            box["r"] = f(*a, **k)
        except BaseException as e:  # noqa: BLE001 - raised again in the test
            box["e"] = e
    t = threading.Thread(target=run, daemon=True)
    t.start()
    t.join(seconds)
    assert not t.is_alive(), f"{getattr(f, '__name__', f)} did not finish within {seconds} s"
    if "e" in box:
        raise box["e"]
    return box["r"]


def to_line(p, q):
    """Distance of a point from a polyline."""
    p, q = np.asarray(p[:2], float), np.asarray(q, float)
    a, d = q[:-1], q[1:] - q[:-1]
    t = np.clip(((p - a) * d).sum(1) / np.maximum((d ** 2).sum(1), 1e-30), 0, 1)
    return float(np.hypot(*(a + t[:, None] * d - p).T).min())


# ================================================================ the generator itself
def test_same_seed_same_bytes_and_complete_manifest(made, tmp_path):
    out, man = made
    G.generate(tmp_path)
    names = sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file())
    assert names == sorted([*FAST, "expected_manifest.json"])                      # the big one only on request
    for n in names:
        assert (out / n).read_bytes() == (tmp_path / n).read_bytes(), n
    for n, e in man.items():
        assert set(G.KEYS) <= set(e), n
        d = ezdxf.readfile(out / n)
        assert d.dxfversion == e["dxf_version"] and d.header.get("$INSUNITS", 0) == e["insunits"]
        assert dict(Counter(x.dxftype() for x in d.modelspace())) == e["entity_counts_by_type"], n
        assert e["expected_world_bboxes"], n


def test_command_line(tmp_path):
    r = subprocess.run([sys.executable, G.__file__, "--out", str(tmp_path / "x"), "--seed", "7"], capture_output=True, text=True, encoding="utf8", timeout=120)
    assert r.returncode == 0, r.stderr
    assert json.loads((tmp_path / "x" / "expected_manifest.json").read_text(encoding="utf8"))["seed"] == 7
    assert all((tmp_path / "x" / n).exists() and Path(n).name in r.stdout for n in FAST)


# ================================================================ import
@pytest.mark.parametrize("name", FAST)
def test_every_drawing_goes_through_the_whole_program(sheet, name, tmp_path):
    d = sheet(name)
    s = d.s
    assert not [w for w in s.info["warnings"] if w["level"] == "error"]
    tf = s.cad_settings().transform()
    assert [tf.origin_x, tf.origin_y] == d.e["origin_offset"] and tf.scale == pytest.approx(d.k)
    # every side of every expected box is really touched by a line, inside the box (curves: within their chord error)
    P = np.concatenate(d.idx.polys)
    tol = 1.5 * C.CURVE_TOL * float(np.ptp(P, 0).max())
    for n, (x0, y0, x1, y1) in d.e["expected_world_bboxes"].items():
        q = P[(P[:, 0] >= x0 - tol) & (P[:, 0] <= x1 + tol) & (P[:, 1] >= y0 - tol) & (P[:, 1] <= y1 + tol)]
        assert len(q) and np.abs(np.array([*q.min(0), *q.max(0)]) - (x0, y0, x1, y1)).max() <= tol, n
    json.dumps(K.viewer_geometry(s))
    g = within(20, K.build_trace_graph, s)
    within(20, D.check, s, g)
    within(30, K.recognise, s)
    if name.startswith("05_"):                                                       # nothing says that the bow-tie is equipment: only the engineer takes it
        bow = next(i for i in s.items if i.layer == "BOWTIE")
        assert not bow.include and not K.all_issues(s)
        bow.include = True
    K.resolve_relations(s)
    bad = K.all_issues(s)                                                            # the bow-tie of drawing 05 and nothing else
    assert [q["code"] for v in bad.values() for q in v] == (["crossing"] if name.startswith("05_") else [])
    r = K.export_all(s, str(tmp_path / "out"))
    assert r["ok"], r["checks"]
    back = K.Session.load(r["files"]["session"])
    assert back.roles == s.roles and back.settings == s.settings and K.signature(back) == r["signature"]


@pytest.mark.parametrize("name", ["unitless", "mm", "cm", "inches", "feet"])
def test_units_and_base_point(sheet, name):
    d = sheet(name + ".dxf")
    assert ezdxf.readfile(d.path).header["$INSBASE"][0] != 0
    room = K.pick_entity(d.s, 0, 3, .05)["pts"]
    w, h = np.ptp(np.array(room), 0)
    assert (w, h) == pytest.approx(d.e["footprint_m"], abs=1e-6)
    assert (w / .3048, h / .3048) == pytest.approx(d.e["footprint_ft"], abs=1e-5)
    assert min(p[0] for p in room) == pytest.approx(0, abs=1e-9)                    # $INSBASE does not move the drawing
    assert ("units" in d.warn) == d.e["units_warning"]
    if name == "unitless":
        w = d.warn["units"]
        assert w["level"] == "warn" and "does not say its units" in w["text"] and "10.0 m in mm" in w["text"]
        K.set_units(d.s, "cm")                                                      # the engineer knows better: the scale follows
        assert np.ptp(np.array(K.pick_entity(d.s, 0, 30, .05)["pts"]), 0) == pytest.approx([100, 60])


def test_r12_without_units(sheet):
    d = sheet("11_")
    raw = Path(d.path).read_text(encoding="cp1256")
    assert "AC1009" in raw and all(f"\n{m}\n" in raw for m in d.e["text_markers"])
    assert d.s.info["dxfversion"] == "AC1009" and "units" in d.warn and d.s.settings["units"] == "mm"
    assert set(d.e["texts"]) <= {t[0] for t in d.idx.texts}
    slot = K.pick_entity(d.s, 6, 3, .05)["pts"]                                     # an old polyline with two bulges
    assert abs(SG.area(slot)) == pytest.approx(6 * 3 + math.pi * 1.5 ** 2, rel=2e-3)
    assert K.pick_entity(d.s, 20, 7, .05)["circle"] == pytest.approx([18, 7, 2])


def test_arabic_names_and_texts_survive(sheet, tmp_path):
    d = sheet("06_")
    assert set(d.e["layers"]) <= set(map(str, d.idx.layers)) and set(d.e["layers"]) <= set(d.s.roles)
    assert set(d.e["texts"]) <= {t[0] for t in d.idx.texts}
    assert [d.s.roles[n] for n in G.ARABIC] == ["piping", "equipment", "annotation", "building", "annotation"]
    col = C.layer_colors(d.idx.doc)
    assert {k: col[k] for k in d.e["layer_colors"]} == d.e["layer_colors"]
    K.write_2d(d.s, str(tmp_path / "2d.dxf"))
    lay = {e.dxf.layer for e in ezdxf.readfile(tmp_path / "2d.dxf").modelspace()}
    assert {"SRC_" + n.replace(" ", "_") for n in d.e["layers"]} <= lay
    p = d.s.save(str(tmp_path / "جلسة.json"))
    assert K.Session.load(p).roles == d.s.roles


# ================================================================ far coordinates
def test_utm_drawing_is_worked_on_near_zero(sheet):
    d = sheet("01_")
    tf = d.s.cad_settings().transform()
    for m in d.e["reference_markers"]:
        assert tf.to_local(*m["world"]) == pytest.approx(m["local_m"], abs=1e-6)
        assert math.dist(tf.to_drawing(*m["local_m"]), m["world"]) < 1e-6
    box = Selector(d.s).box
    assert box.min() >= 0 and box.max() < 100 and d.warn["origin"]["level"] == "info"
    assert K.pick_entity(d.s, *np.add(d.to(d.e["reference_markers"][0]["world"]), (18, 6.25)), .05)["circle"][2] == pytest.approx(5.5, abs=1e-6)


@pytest.mark.parametrize("name", ["01_", "unitless.dxf", "mm.dxf", "feet.dxf", "12_"])
@pytest.mark.parametrize("turn", [0, 17.35])
def test_pasteorig_comes_back_to_the_checkpoints(sheet, tmp_path, name, turn):
    d = sheet(name)
    K.set_rotation(d.s, turn)
    tf = d.s.cad_settings().transform()
    p = Project()
    p.cad = d.s.cad_settings().to_dict()
    p.zones = [Zone(x1=60, y1=40)]
    a = math.radians(turn)
    for i, c in enumerate(d.e["pasteorig_checkpoints"]):
        x, y = c["local_m"]
        p.detectors.append(Detector(tag=c["tag"], kind="flame" if i % 2 else "point_gas",      # the study is turned round its origin
                                    x=x * math.cos(a) - y * math.sin(a), y=x * math.sin(a) + y * math.cos(a)))
    CX.export_detectors(p, str(tmp_path / "o.dxf"))
    c = [(e.dxf.center.x, e.dxf.center.y) for e in ezdxf.readfile(tmp_path / "o.dxf").modelspace()
         if e.dxftype() == "CIRCLE" and e.dxf.layer in ("FG_FLAME_DETECTOR", "FG_GAS_POINT")]
    assert len(c) == len(d.e["pasteorig_checkpoints"])
    for q in d.e["pasteorig_checkpoints"]:
        assert min(math.dist(q["world"], v) for v in c) * d.k < 1e-4, q
    assert [tuple(round(v, 6) for v in tf.to_local(*q["world"])) for q in d.e["pasteorig_checkpoints"]] == \
        [(pytest.approx(t.x, abs=1e-5), pytest.approx(t.y, abs=1e-5)) for t in p.detectors]


# ================================================================ blocks and curves
@pytest.mark.parametrize("name", ["03_", "12_"])
def test_nested_blocks_land_where_autocad_puts_them(sheet, name):
    d = sheet(name)
    for r in d.e["block_references"]:
        own = [i for i, h in enumerate(d.idx.handles) if h == r["handle"]]
        assert own, r["name"]
        by = lambda lay: [d.idx.polys[i] for i in own if d.idx.layers[i] == lay]  # noqa: E731
        for lay, pts in r["corners"].items():
            V = np.concatenate(by(lay))
            for p in pts:
                assert np.hypot(*(V - p[:2]).T).min() < 1e-6, (r["name"], lay, p)
        for lay, pts in r["curves"].items():
            q, = by(lay)
            assert max(to_line(p, q) for p in pts) < 2e-2, (r["name"], lay)          # chord error of a 140 m wide drawing
        for lay, b in r["bboxes"].items():
            q = np.concatenate(by(lay))
            assert np.abs(np.array([*q.min(0), *q.max(0)]) - b).max() < 2e-2, (r["name"], lay)


def test_bulges_and_curves(sheet):
    d = sheet("07_")
    lines = lambda lay: [d.idx.polys[i] for i in range(len(d.idx.polys)) if d.idx.layers[i] == lay]  # noqa: E731
    for b in d.e["bulges"]:
        q = min(lines(b["layer"]), key=lambda q: to_line(b["mid"], q))
        assert to_line(b["mid"], q) < 5e-3, b                                        # on the right side of the chord
        assert to_line(b["mid"], np.array([b["p"], b["q"]])) == pytest.approx(b["sagitta"], abs=1e-9)
        a, c = np.array(b["p"]), np.array(b["q"])
        n = np.array([c[1] - a[1], a[0] - c[0]]) / math.dist(a, c) * math.copysign(1, b["bulge"])
        t = (q - a) @ (c - a) / ((c - a) @ (c - a))
        off = ((q - a) @ n)[(t > -1e-9) & (t < 1 + 1e-9)]
        assert off[np.abs(off) <= b["sagitta"] + 5e-3].max() == pytest.approx(b["sagitta"], abs=5e-3), b
    for p in d.e["spline_points"]:
        assert to_line(p, lines("SPLINE")[0]) < 5e-3
    for n, at in (("slot", (3, 6)), ("bitten", (12, 6)), ("fillet", (24, 6))):
        assert abs(SG.area(K.pick_entity(d.s, *at, .05)["pts"])) == pytest.approx(d.e["areas"][n], rel=3e-3), n
    assert abs(SG.area(K.pick_entity(d.s, 26, 20, .05)["pts"])) == pytest.approx(d.e["solid_area"])       # no bow-tie
    assert len(lines("HATCH" + C.HATCH_SUFFIX)) == 2 and d.s.roles["HATCH" + C.HATCH_SUFFIX] == "hide"
    assert K.pick_entity(d.s, 12.5, 15, .05)["circle"] == pytest.approx([10, 15, 2.5])


# ================================================================ dirt
def test_dirt_is_cleaned_and_told(sheet):
    d = sheet("05_")
    q = d.e["dirt"]
    assert (d.idx.duplicates, d.idx.zero_length) == (q["exact_copies"], q["zero_length"])
    assert d.warn["hidden_layers"]["names"] == q["hidden_layers"] and d.warn["locked_layers"]["names"] == q["locked_layers"]
    assert d.warn["xref"]["names"] == [q["xref"]] and q["lost_block"] in d.warn["unread"]["text"]
    assert "LWPOLYLINE" not in d.warn["unread"]["text"]                              # a line of one point is dirt, not a loss
    z = d.warn["stray_z"]
    assert z["names"] == ["STRAY_Z"] and "12.8" in z["text"] and len(d.idx.z_stray) == q["stray_z_items"] and d.idx.z_common == 0
    codes = Counter(f["code"] for f in D.check(d.s, K.build_trace_graph(d.s, snap=.001, gap=.005)))
    assert codes["overlap"] == 1 and {"cleaned", "stray_z", "xref", "unread", "hidden_layers", "locked_layers"} <= set(codes)


def test_common_elevation_is_one_the_drawing_has(sheet):
    d = sheet("08_")                      # half at 0, half higher: the middle of the two is a height nothing has
    assert d.idx.z_common == 0 and d.warn["stacked"]["text"].startswith("4 item(s)") and "cleaned" not in d.warn


def test_hidden_and_locked_layers_are_not_picked_or_traced(sheet):
    d = sheet("05_")
    B, sel = d.e["expected_world_bboxes"], Selector(d.s)
    skip = d.e["dirt"]["hidden_layers"] + d.e["dirt"]["locked_layers"]
    for n in skip:
        x0, y0, x1, y1 = B[n]
        assert sel.pick(x0, (y0 + y1) / 2, .05) == [] and sel.in_box(x0 - .1, y0 - .1, x1 + .1, y1 + .1, True) == []
        for what in ("faces", "snap"):
            S = K.trace_segments(d.s, what)
            assert not ((S[:, 0] > x0 - .1) & (S[:, 0] < x1 + .1) & (S[:, 1] > y0 - .1) & (S[:, 1] < y1 + .1)).any(), (n, what)
    room = T.auto_trace(K.build_trace_graph(d.s), 1, 1)["face"]
    assert room["area"] == pytest.approx(240) and not room["holes"]
    assert d.s.locked == d.e["dirt"]["locked_layers"] and "LOCKED_LAYER" in {d.idx.layers[i] for i in range(len(d.idx.layers))}
    d.s.locked = []                                                                 # unlocked in the layer manager
    x0, y0, _, y1 = B["LOCKED_LAYER"]
    assert Selector(d.s).pick(x0, (y0 + y1) / 2, .05)[0]["layer"] == "LOCKED_LAYER"
    assert len(T.auto_trace(K.build_trace_graph(d.s), 1, 1)["face"]["holes"]) == 1


def test_doctor_finds_and_repairs_bowtie_corners_and_gap(sheet):
    d = sheet("05_")
    q = d.e["dirt"]
    for i, at in (("BOW", q["bowtie_line"]), ("RAG", q["ragged_line"])):
        pts = K.pick_entity(d.s, *at, .05)["pts"]
        d.s.items.append(K.Item(id=i, kind="prism", cls="equipment", name=i, pts=pts, z0=0, z1=2))
    g = K.build_trace_graph(d.s, snap=.001, gap=.005)
    found = D.check(d.s, g)
    f = {(x["code"], *x["ids"]): x for x in found if x["ids"]}
    assert f["crossing", "BOW"]["fix"] and f["redundant", "RAG"]["fix"]
    gap = [x for x in found if x["code"] == "micro_gap" and x["value"] == pytest.approx(d.m("wall_corner")["gap_m"], abs=1e-6)]
    assert len(gap) == 1 and T.auto_trace(g, *d.m("wall_corner")["inside"])["face"] is None
    D.fix(d.s, ["*", gap[0]["key"]])
    left = {x["code"] for x in D.check_model(d.s)}
    assert not left & {"crossing", "redundant"}
    rag = next(i for i in d.s.items if i.id == "RAG")
    assert len(rag.pts) == q["ragged_corners"] and abs(SG.area(rag.pts)) == pytest.approx(40, abs=.02)
    assert sum(abs(SG.area(i.pts)) for i in d.s.items if i.id != "RAG") == pytest.approx(12)      # two triangles of 6 m2
    face = T.auto_trace(K.build_trace_graph(d.s, snap=.001, gap=.005), *d.m("wall_corner")["inside"])["face"]
    assert face["area"] == pytest.approx(d.m("wall_corner")["area_m2"], rel=1e-3)


# ================================================================ tracing
@pytest.mark.parametrize("snap", [.0001, .01])
def test_gap_tolerance_closes_what_it_says(sheet, snap):
    d = sheet("04_")
    tol = .010
    g = within(20, K.build_trace_graph, d.s, snap=snap, gap=tol)
    for q in d.e["known_gaps_m"]:
        r = within(5, T.auto_trace, g, *d.to(q["inside"]))
        if q["gap_m"] <= tol:
            assert r["face"]["area"] == pytest.approx(q["area_m2"], rel=1e-4) and not r["face"]["holes"], q["name"]
            if snap < q["gap_m"]:                                                    # closed by the tool: marked, not hidden
                c, = r["face"]["closures"]
                assert math.dist(c[:2], c[2:]) == pytest.approx(q["gap_m"], abs=2e-5)
        else:
            assert r["face"] is None, q["name"]
            h = r["gaps"][0]
            assert h["d"] == pytest.approx(q["gap_m"], abs=2e-5) and h["kind"] == "end"
            assert sorted([h["a"], h["b"]]) == [pytest.approx(p, abs=2e-5) for p in sorted(map(list, (d.to(q["a"]), d.to(q["b"]))))]
            D.add_bridges(d.s, [[*h["a"], *h["b"]]])
    g = K.build_trace_graph(d.s, snap=snap, gap=tol)                                 # one click on every shown gap
    assert all(T.auto_trace(g, *d.to(q["inside"]))["face"]["area"] == pytest.approx(q["area_m2"], rel=1e-4) for q in d.e["known_gaps_m"])


def test_gaps_shown_by_the_doctor_are_exactly_the_open_ones(sheet):
    d = sheet("04_")
    f = [x["value"] for x in D.check_drawing(d.s, K.build_trace_graph(d.s, snap=.0001, gap=.01)) if x["code"] == "micro_gap"]
    assert sorted(f) == pytest.approx([.02, .1], abs=2e-5)


def test_t_junctions_shortest_loop_against_outer_envelope(sheet):
    d = sheet("04_")
    q = d.e["trace"]["grid"]
    g = K.build_trace_graph(d.s, snap=.001, gap=.01)
    for policy, at, want in (("inner", q["inside"], q["inner_m2"]), ("shortest", q["line"], q["inner_m2"]), ("outer", q["inside"], q["outer_m2"])):
        f = within(5, T.auto_trace, g, *d.to(at), policy, r=.2)["face"]
        assert f["area"] == pytest.approx(want), policy
        assert len(f["pts"]) == 4, policy                                            # no corner left at a junction, no spur


def test_doubled_edges_do_not_trap_the_search(sheet):
    d = sheet("04_")
    q = d.e["trace"]["doubles"]
    assert d.idx.duplicates == q["exact_copies"]
    g = K.build_trace_graph(d.s, snap=.001, gap=.01)
    assert g.overlaps > 0
    for policy in T.POLICIES:
        f = within(5, T.auto_trace, g, *d.to(q["inside"]), policy, r=3)["face"]
        assert f["area"] == pytest.approx(q["area_m2"]) and len(f["pts"]) == 4, policy
    p = within(5, T.shortest_path, g, d.to([0, 18000]), d.to([6000, 22000]), .1)
    assert p["length"] == pytest.approx(10)


def test_flood_fill_keeps_the_columns_out(sheet):
    d = sheet("04_")
    q = d.e["trace"]["room"]
    f = within(5, T.auto_trace, K.build_trace_graph(d.s), *d.to(q["inside"]))["face"]
    assert abs(SG.area(f["pts"])) == pytest.approx(q["outer_m2"])
    assert sorted(abs(SG.area(h)) for h in f["holes"]) == pytest.approx(sorted(q["holes_m2"]))
    assert f["area"] == pytest.approx(q["outer_m2"] - sum(q["holes_m2"]))
    it = K.Item(id="R", kind="prism", cls="slab", name="R", pts=f["pts"], holes=f["holes"], z0=0, z1=.2)
    r = mesh_report([x for x, _ in K.item_shells(K.Session(items=[it]), it) for x in x])
    assert r["closed"] and r["volume"] == pytest.approx(f["area"] * .2)


# ================================================================ solids, clearance, occlusion
def build(d):
    """The 3D model a user makes over this drawing: library assets and pipes at the places of the manifest."""
    items = []
    for a in d.e.get("assets", []):
        at = {}
        if "pts" in a:
            at["pts"] = [d.to(p) for p in a["pts"]]
        elif "path" in a:
            at.update(path=[d.to(p) for p in a["path"]], closed=a["closed"])
        else:
            at["x"], at["y"] = d.to((a["x"], a["y"]))
        if "pick" in a:                                                              # centre and size come from the drawing
            c = K.pick_entity(d.s, *d.to(a["pick"]), .05)["circle"]
            assert c == pytest.approx([at["x"], at["y"], a["circle_r"]], abs=1e-4), a["name"]
            at["x"], at["y"] = c[:2]
        items += _named(AS.create(a["type"], a["params"], **at), a["name"])
    for p in d.e.get("pipes", []):
        made = AS.create("pipe_run", {"dn": p["dn"], "z0": p["z"], "z2": str(p["z2"])}, path=[d.to(q) for q in p["path"]])
        items += _named(made, "pipe_" + p["name"])
    d.s.items = items
    K.resolve_relations(d.s)
    return d.s


def _named(items, name):
    for i, it in enumerate(items):
        it.id = it.name = f"{name}_{i}" if len(items) > 1 else name
    return items


def triangles(path):
    """The exported model as any other program reads it: (n, 3, 3) and the layer of every face."""
    T_, L = [], []
    for e in ezdxf.readfile(path).modelspace():
        v = [tuple(e.dxf.get(f"vtx{i}")) for i in range(4)]
        for t in ((v[0], v[1], v[2]), (v[0], v[2], v[3])):
            if len(set(t)) == 3:
                T_.append(t)
                L.append(e.dxf.layer)
    return np.array(T_, float).reshape(-1, 3, 3), L


def cut(tri, p, q):
    """Does the segment p -> q meet one of the triangles? (Moeller-Trumbore, written here on purpose)"""
    if not len(tri):
        return False
    p, d = np.array(p, float), np.subtract(q, p)
    e1, e2 = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    h = np.cross(d, e2)
    det = (e1 * h).sum(1)
    with np.errstate(divide="ignore", invalid="ignore"):
        w = p - tri[:, 0]
        u = (w * h).sum(1) / det
        k = np.cross(w, e1)
        v, t = (k * d).sum(1) / det, (e2 * k).sum(1) / det
        return bool(((np.abs(det) > 1e-12) & (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9) & (t >= 0) & (t <= 1)).any())


@pytest.mark.parametrize("name", MODELS)
def test_every_solid_is_watertight_with_normals_outward(sheet, name):
    s = build(sheet(name))
    n = 0
    for it in s.items:
        assert not K.item_issues(it), (it.name, K.item_issues(it))
        for faces, _ in K.item_shells(s, it):
            r = mesh_report(faces)
            assert r["closed"] and r["volume"] > 0 and not r["degenerate"], (it.name, r)
            n += 1
    assert n >= len(s.items)


@pytest.mark.parametrize("policy", POLICIES)
@pytest.mark.parametrize("name", MODELS)
def test_clearance_rays_in_the_study_and_in_the_exported_file(sheet, tmp_path, name, policy):
    d = sheet(name)
    s = build(d)
    s.export = {"porous": policy}
    assert K.write_3d(s, str(tmp_path / "3d.dxf"))["ok"]
    tri, _ = triangles(tmp_path / "3d.dxf")
    p = Project()
    for it in s.items:
        p.obstacles += obstacles_of(it, opts=s.options())
    solids = project_solids(p)
    assert len(d.e["expected_clearance_rays"]) >= 8
    for r in d.e["expected_clearance_rays"]:
        a, b = (np.array([*d.to(q[:2]), q[2]]) for q in (r["p"], r["q"]))
        want = r["by_policy"][policy]
        assert cut(tri, a, b) == want, ("exported 3DFACE", r["name"])
        assert bool(solids.blocked(a, b[None])[0]) == want, ("study", r["name"])


def test_pass_through_items_follow_the_export_policy(sheet, tmp_path):
    s = build(sheet("09_"))
    ids = lambda: {m["id"] for m in K.surface_mesh(s)}  # noqa: E731
    faces = {}
    for p in POLICIES:
        s.export = {"porous": p}
        faces[p] = {m["id"]: len(m["faces"]) for m in K.surface_mesh(s)}
        assert "handrail" not in ids() and {"tank_on_legs", "separator", "sphere", "walls", "canopy"} <= ids() | {"canopy"}
    assert "grating" not in faces["exclude"] and "fence" not in faces["exclude"]
    assert 0 < faces["simplified"]["grating"] < faces["solid"]["grating"]            # beams and posts, without the bars
    s.export = {"porous": "exclude"}
    r = K.export_all(s, str(tmp_path))
    tri, lay = triangles(r["files"]["3d_open_dxf"])
    assert r["ok"] and set(lay) and all(q.startswith("REF_") for q in lay)
    assert cut(tri, (37.27, 27.29, 1), (37.27, 27.29, 5)) and cut(tri, (54, 33, 1.08), (54, 37, 1.08))    # still there to look at


def test_sloped_pipes_keep_their_ends(sheet):
    d = sheet("08_")
    s = build(d)
    for p in d.e["pipes"]:
        it = next(i for i in s.items if i.id == "pipe_" + p["name"])
        path = it.path
        assert (path[0][2], path[-1][2]) == pytest.approx((p["z"], p["z2"]), abs=1e-4)
        L = [math.dist(a[:2], b[:2]) for a, b in zip(path, path[1:])]
        run = np.cumsum([0, *L]) / sum(L)
        assert [q[2] for q in path] == pytest.approx([p["z"] + t * (p["z2"] - p["z"]) for t in run], abs=1e-3)      # one slope over the corner
        assert Selector(d.s).pick(*d.to(p["at"]), .05)[0]["layer"] == p["layer"]
        r = LV.follow(LV.of_session(d.s), *d.to(p["at"]), .05)                         # the same heights straight from the drawing
        assert r["levels"] == pytest.approx(sorted((p["z"], p["z2"])), abs=1e-4) and r["more"] == 0
        elbow = math.pi / 2 * .2286 if p["name"] == "falls" else 0                     # its end meets the 90 deg elbow symbol
        assert r["length"] == pytest.approx(sum(math.dist(a, b) for a, b in zip(path, path[1:])) + elbow, abs=2e-3)
    blocks = {d.idx.blocks[i] for i in range(len(d.idx.blocks))}
    assert {"ESDV", "PSV", "GATE", "BALL", "CV"} <= blocks and set(d.e["valve_tags"]) <= {t[0] for t in d.idx.texts}


# ================================================================ a whole study
def test_mini_plant_from_drawing_to_hand_over(sheet, tmp_path):
    d = sheet("12_")
    assert set(d.e["layers"]) <= set(map(str, d.idx.layers))
    g = K.build_trace_graph(d.s, snap=.001, gap=.01)
    b, door = d.m("bund"), d.m("door")
    f = T.auto_trace(g, *d.to(b["inside"]))["face"]
    assert len(f["holes"]) == b["holes"] and abs(SG.area(f["pts"])) == pytest.approx(b["area_m2"], rel=1e-4)
    assert len(f["closures"]) == 1 and math.dist(f["closures"][0][:2], f["closures"][0][2:]) == pytest.approx(b["gap_m"], abs=2e-5)
    D.add_bridges(d.s, [[*d.to(door["a"]), *d.to(door["b"])]])
    room = T.auto_trace(K.build_trace_graph(d.s, snap=.001, gap=.01), *d.to(door["inside"]))["face"]
    assert room["area"] == pytest.approx(door["area_m2"])
    s = build(d)
    for z in d.e["zones"]:
        (x0, y0), (x1, y1) = d.to(z["box"][:2]), d.to(z["box"][2:])
        s.zones.append({**{k: z[k] for k in ("id", "name", "kind", "z0", "z1")}, "hazards": "gas fire", "x0": x0, "y0": y0, "x1": x1, "y1": y1})
    v = d.to((d.e["assets"][-1]["x"], d.e["assets"][-1]["y"]))
    s.leaks = [K.Leak("LK-1", *v, 2.7, "valve", True)]
    assert K.zone_issues(s) == [] and s.zones[1]["parent"] == "1"
    r = K.export_all(s, str(tmp_path / "تسليم"))
    assert r["ok"], r["checks"]
    tri, lay = triangles(r["files"]["3d_dxf"])
    assert np.abs(tri).max() < 100 and {"D3D_VESSELS", "D3D_PIPES"} <= set(lay)
    assert any(e.dxf.layer == "D3D_ZONE_منطقة_حريق_A" for e in ezdxf.readfile(r["files"]["2d_dxf"]).modelspace())
    s.leaks.append(K.Leak("LK-2", 50, 35, 1, "flange", True))                         # inside the null-zone: must be refused
    assert "hides" in K.zone_issues(s)[0]["text"]


# ================================================================ the page
@needs_browser
def test_page_opens_every_drawing_in_every_theme(made, tmp_path):
    from fgsuite.web import server
    out, man = made
    srv, st, url = server.serve(int(os.environ.get("FGS_TEST_PORT", 8900)), str(tmp_path / "work"), open_browser=False, block=False)
    (tmp_path / "l.json").write_text(json.dumps([[str(out / n), e["filename"], e.get("layer_colors", {}), e["expected_world_bboxes"], e.get("layers", [])]
                                                 for n, e in man.items()]), encoding="utf8")
    try:
        r = subprocess.run(["node", str(Path(__file__).parent / "ui" / "stress.js"), url, str(tmp_path / "l.json"), os.environ.get("FGS_SHOTS", "")],
                           capture_output=True, text=True, encoding="utf8", timeout=240)
        print(r.stdout)
        assert r.returncode == 0, "\n".join(x for x in r.stdout.splitlines() if not x.startswith("OK")) + r.stderr
    finally:
        srv.shutdown()
        srv.server_close()


# ================================================================ 20 000 items
@pytest.mark.slow
def test_dense_plant_benchmark(tmp_path):
    e = next(x for x in G.generate(tmp_path, include_dense=True)["fixtures"] if "min_entities" in x)
    path = tmp_path / e["filename"]
    n = sum(e["entity_counts_by_type"].values())
    assert n >= e["min_entities"] and len(e["layers"]) == 15
    ms = lambda f: (lambda t, r: ((time.perf_counter() - t) * 1000, r))(time.perf_counter(), f())  # noqa: E731
    t_read, _ = ms(lambda: ezdxf.readfile(path))
    t_open, s = ms(lambda: K.open_drawing(str(path)))
    t_sel, sel = ms(lambda: Selector(s))
    t_graph, g = ms(lambda: K.build_trace_graph(s, purpose="snap"))
    P = [(x / 1000, y / 1000) for x, y in e["probes"]]
    pick = [ms(lambda p=p: sel.pick(*p, .05)) for p in P]
    snap = [ms(lambda p=p: T.nearest_edge(g, *p, .05)) for p in P]
    box = [ms(lambda p=p: sel.in_box(p[0], p[1], p[0] + 10, p[1] + 10, True))[0] for p in P[:100]]
    assert all(r for _, r in pick) and all(r for _, r in snap)
    med = lambda v: float(np.median(v))  # noqa: E731
    a, b = [t for t, _ in pick], [t for t, _ in snap]
    print(f"\n[dense] {n} entities, {path.stat().st_size:,} bytes, {len(s.info['layers'])} layers, {len(sel.ids)} lines in the index"
          f"\n[dense] load {t_open:.0f} ms (of it reading the file with ezdxf about {t_read:.0f} ms), spatial index {t_sel:.0f} ms, trace graph {t_graph:.0f} ms"
          f"\n[dense] pick median {med(a):.3f} ms (95% {np.percentile(a, 95):.3f}), snap median {med(b):.3f} ms (95% {np.percentile(b, 95):.3f}), "
          f"10 x 10 m crossing window median {med(box):.3f} ms, {len(P)} probes")
    assert set(e["layers"]) <= set(s.info["layers"])
    assert t_open < 60000 and med(a) < 10 and med(b) < 10 and med(box) < 60          # generous: slow CI machines
