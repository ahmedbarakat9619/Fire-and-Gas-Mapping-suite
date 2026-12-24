"""Recognition of equipment and leak points from what a drawing says (synthetic plans of the usual applications)."""
import math

import ezdxf
import pytest

from fgsuite.core import cad as C
from fgsuite.core import cad_convert as K
from fgsuite.core import cad_study as CS
from fgsuite.core import equip as EQ
from fgsuite.core.model import Project


class Plan:
    def __init__(self):
        self.doc = ezdxf.new()
        self.m = self.doc.modelspace()

    def lay(self, name):
        if name not in self.doc.layers:
            self.doc.layers.add(name)
        return {"layer": name}

    def pipe(self, a, b, od=.2191, layer="PIPING"):
        L = math.dist(a, b)
        n = (-(b[1] - a[1]) / L * od / 2, (b[0] - a[0]) / L * od / 2)
        for s in (1, -1):
            self.m.add_line((a[0] + s * n[0], a[1] + s * n[1]), (b[0] + s * n[0], b[1] + s * n[1]), dxfattribs=self.lay(layer))

    def rect(self, x, y, w, h, layer="0"):
        self.m.add_lwpolyline([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], close=True, dxfattribs=self.lay(layer))

    def circle(self, x, y, r, layer="0"):
        self.m.add_circle((x, y), r, dxfattribs=self.lay(layer))

    def text(self, t, x, y, h=.2, layer="TEXT"):
        self.m.add_text(t, height=h, dxfattribs={**self.lay(layer), "insert": (x, y)})

    def flange(self, x, y, od=.2191, D=.345, t=.03, layer="PIPING"):
        for s in (-t, 0, t):
            self.m.add_line((x + s, y - D / 2), (x + s, y + D / 2), dxfattribs=self.lay(layer))
        for s in (1, -1):
            self.m.add_line((x - t, y + s * D / 2), (x + t, y + s * D / 2), dxfattribs=self.lay(layer))

    def run(self, path, roles=None):
        self.doc.saveas(path)
        s = K.new_session(str(path)) if hasattr(K, "new_session") else K.Session(source=str(path))
        s.settings = C.CadSettings(source=str(path), units="m").to_dict()
        s.roles = {l.dxf.name: K.guess_role(l.dxf.name) for l in self.doc.layers}
        s.roles.update(roles or {})
        K.recognise(s)
        return s

    def study(self, path, **k):
        s = self.run(path)
        p = Project()
        p.cad = s.settings
        r = CS.auto_from_cad(p, CS.ProcessData(**k), [i for i in s.items if i.include], s.roles, texts=K.local_texts(s, 9999), found=s.found, leaks=s.leaks)
        return p, r


def _eq(p):
    return {e.tag: e.eq_type for e in p.equipment if e.tag != "PIPING"}


def test_words_and_tags_of_all_applications():
    want = {"P-101A": "pump", "CRUDE EXPORT PUMP": "pump", "TK-201": "tank", "V-101 SEPARATOR": "separator", "MARINE LOADING ARM": "loading_arm", "PIG LAUNCHER": "pig_launcher",
            "C-301 COMPRESSOR": "compressor", "AIR COOLER": "finfan", "E-101": "hex_st", "WELL-12": "wellhead", "GLYCOL CONTACTOR": "column", "LPG BULLET": "bullet",
            "FILTER SEPARATOR": "filter", "METERING SKID": "metering", "PRMS": "regulator", "CNG DISPENSER": "dispenser", "FIRED HEATER": "fired_heater", "مضخة خام": "pump",
            "فاصل": "separator", "خزان": "tank", "ضاغط": "compressor", "مصيدة": "pig_launcher", "KO DRUM": "separator", "BURNER LINE HEATER": "fired_heater", "SPHERE": "sphere_tank"}
    for t, key in want.items():
        got = [k.key for k, _w, _m in EQ.read_words(t)] or [k.key for k, w in EQ.read_tag(t)[1] if w >= .5]
        assert got and got[0] == key, (t, got)
    for t in ("FROM TANK T-101", "TO PUMP P-101", "PUMP HOUSE", 'P-1001-6"-A1', "PSV-101", "PT-102", "EL 101", "SEE DETAIL V-101", "MS-07", "XV-1001", "TANK FARM AREA"):
        assert not EQ.read_words(t) and not EQ.read_tag(t)[1], t


def test_a_wider_pipe_is_not_a_pig_trap(tmp_path):
    d = Plan()
    d.pipe((0, 0), (10, 0), .2191)          # 8" header with a reducer to 12" that is cut at the edge of the plan
    d.m.add_line((10, .1095), (10.3, .162), dxfattribs=d.lay("PIPING"))
    d.m.add_line((10, -.1095), (10.3, -.162), dxfattribs=d.lay("PIPING"))
    d.pipe((10.3, 0), (16, 0), .3239)
    p, r = d.study(tmp_path / "a.dxf")
    assert not _eq(p) and not any("Pig" in e.eq_type for e in p.equipment)
    assert not [q for q in p.leak_sources if q.kind == "closure"]          # the open ends are just the edge of the plan
    assert not p.d3d_settings["eq_review"]


def test_pig_trap_by_its_name(tmp_path):
    d = Plan()
    d.pipe((0, 0), (10, 0), .2191)
    d.rect(10.2, -.35, 4, .7)
    d.text("PIG RECEIVER PR-101", 10.6, .5)
    p, r = d.study(tmp_path / "a.dxf", fluid="Natural gas")
    assert _eq(p) == {"PR-101": "Pig launcher/receiver"}
    assert [q.kind for q in p.leak_sources] == ["closure"] and p.leak_sources[0].x == pytest.approx(14.2, abs=.05)
    assert not p.leak_sources[0].confirmed


def test_pump_station_with_open_symbols_and_blocks(tmp_path):
    d = Plan()
    b = d.doc.blocks.new("CENTRIFUGAL_PUMP")
    b.add_line((0, 0), (1.6, 0)), b.add_line((0, .6), (1.6, .6)), b.add_arc((0, .3), .3, 90, 270), b.add_line((1.6, 0), (1.6, .6))
    for k in range(2):
        d.m.add_blockref("CENTRIFUGAL_PUMP", (4, 4 * k), dxfattribs=d.lay("0"))
        d.text(f"P-10{k + 1}", 4.4, 4 * k + .8)
        d.pipe((-3, 4 * k + .3), (3.6, 4 * k + .3))
    # a compressor drawn with loose lines only, named by a text
    for a, c in (((12, 0), (15, 0)), ((15, 0), (15, 1.8)), ((12, 1.8), (15, 1.8)), ((12, 0), (12.6, 1.8)), ((12, 1.8), (12.6, 0))):
        d.m.add_line(a, c, dxfattribs=d.lay("0"))
    d.text("K-201 GAS COMPRESSOR", 12.2, 2.0)
    p, r = d.study(tmp_path / "a.dxf", fluid="Crude oil")
    assert _eq(p) == {"P-101": "Centrifugal pump", "P-102": "Centrifugal pump", "K-201": "Compressor/expander"}
    assert sum(q.kind == "seal" for q in p.leak_sources) == 3


def test_tanks_vessels_and_what_is_none(tmp_path):
    d = Plan()
    d.circle(0, 0, 6), d.text("TK-301", -1, 0), d.pipe((6.1, 0), (20, 0))
    d.circle(30, 0, .8), d.pipe((20.4, 0), (29, 0)), d.text("V-102", 29.6, 1.2)
    d.circle(0, 20, .5), d.text("A", -.1, 19.9)                             # grid bubble
    d.circle(14, 20, .5), d.text("P-9", 13.8, 20)                           # balloon of a tag, nothing drawn there
    d.circle(40, 20, .7)                                                    # a circle and nothing else
    p, r = d.study(tmp_path / "a.dxf", fluid="Condensate")
    assert _eq(p) == {"TK-301": "Atmospheric storage tank", "V-102": "Pressure vessel/reactor"}
    assert next(e for e in p.equipment if e.tag == "TK-301").pressure_psig == 0
    assert not [q for q in p.d3d_settings["eq_review"] if q["conf"] >= .5]


def test_valve_ball_on_a_pipe_is_no_vessel(tmp_path):
    d = Plan()
    d.pipe((0, 0), (5, 0), .4064), d.pipe((6, 0), (12, 0), .4064), d.circle(5.5, 0, .3)
    p, r = d.study(tmp_path / "a.dxf")
    assert not _eq(p) and not p.d3d_settings["eq_review"]


def test_loading_arms_by_layer(tmp_path):
    d = Plan()
    for k, x in enumerate((0, 6)):
        d.rect(x, 0, 2, 2, "LOADING_ARM"), d.circle(x + 1, 1, .4, "LOADING_ARM")
        for a, c in (((x, 0), (x + 2, 2)), ((x, 2), (x + 2, 0))):
            d.m.add_line(a, c, dxfattribs=d.lay("LOADING_ARM"))
        if not k:
            d.pipe((1, 2.1), (1, 9))
    p, r = d.study(tmp_path / "a.dxf", fluid="Diesel")
    assert len(_eq(p)) == 1                                                  # the one a pipe comes to
    assert [q["key"] for q in p.d3d_settings["eq_review"]] == ["loading_arm"]    # the other one is asked


def test_leaks_flanges_yes_welds_and_bolts_no(tmp_path):
    d = Plan()
    d.pipe((0, 0), (5, 0)), d.pipe((5.06, 0), (12, 0)), d.flange(5.03, 0)
    d.circle(8, 0, .025), d.text("D", 8.05, .3), d.circle(8, 0, .05)          # a drain with its flange
    for k in range(8):                                                       # bolts of a flange seen from above
        a = k * math.pi / 4
        d.circle(10 + .07 * math.cos(a), .07 * math.sin(a), .008)
    p, r = d.study(tmp_path / "a.dxf")
    k = sorted((q.kind, round(q.x, 1)) for q in p.leak_sources)
    assert k == [("drain", 8.0), ("flange", 5.0)], [(q.kind, q.x, q.description) for q in p.leak_sources]


def test_traced_equipment_is_kept_whatever_it_is():
    v = EQ.judge(EQ.Shape((0, 0, 1, 1), traced=True))
    assert v.conf >= EQ.SURE and v.key == ""
    v = EQ.judge(EQ.Shape((0, 0, 1, 1), traced=True, key="pump_skid"))
    assert v.key == "pump" and v.eq_type == "Centrifugal pump"


def test_harmless_service_is_told():
    v = EQ.judge(EQ.Shape((0, 0, 8, 8), round=True, texts=[(0, "FIRE WATER TANK")]))
    assert v.harmless and v.key == "tank"
