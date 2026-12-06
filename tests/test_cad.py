"""CAD front-end on a synthetic drawing (public): units inference, window, origin, nested blocks, safe writer."""
import ezdxf
import pytest

from fgsuite.core import cad as C


def _drawing(path):
    """Two drawings in one file, coordinates in mm while $INSUNITS says metres (a common real-world error)."""
    doc = ezdxf.new("R2018")
    doc.header["$INSUNITS"] = 6
    msp = doc.modelspace()
    # old drawing far to the left (must be excluded by the window)
    msp.add_line((0, 0), (20000, 0))
    # plot: fence 20 x 30 m with SW corner at (100000, 50000) mm
    ox, oy = 100000, 50000
    msp.add_lwpolyline([(ox, oy), (ox + 20000, oy), (ox + 20000, oy + 30000), (ox, oy + 30000)], close=True,
                       dxfattribs={"layer": "FENCE"})
    msp.add_line((ox + 5000, oy + 9000), (ox + 15000, oy + 9000), dxfattribs={"layer": "PIPE"})
    msp.add_arc((ox + 10000, oy + 15000), 500, 0, 90, dxfattribs={"layer": "PIPE"})
    msp.add_text("CL EL 1162", dxfattribs={"layer": "TXT"}).set_placement((ox + 6000, oy + 9500))
    # nested block: valve block inside a skid block
    v = doc.blocks.new("VALVE")
    v.add_lwpolyline([(-300, -200), (300, -200), (300, 200), (-300, 200)], close=True)
    sk = doc.blocks.new("SKID")
    sk.add_blockref("VALVE", (0, 0))
    sk.add_line((-1000, 0), (1000, 0))
    msp.add_blockref("SKID", (ox + 12000, oy + 20000), dxfattribs={"layer": "EQUP"})
    msp.add_linear_dim(base=(ox, oy - 2000), p1=(ox, oy), p2=(ox + 20000, oy)).render()
    doc.saveas(path)
    return path


def test_infer_units_ignores_wrong_insunits(tmp_path):
    doc = C.read(_drawing(tmp_path / "d.dxf"))
    info = C.inspect(doc)
    assert info.insunits == "m" and info.suggested_units == "mm"
    assert C.infer_units(25, 30, "m")[0] == "m"
    assert C.infer_units(25000, 30000, "")[0] == "mm"


def test_transform_roundtrip_with_rotation():
    tf = C.CadTransform(origin_x=1000, origin_y=-500, scale=0.001, rot_deg=30)
    for x, y in ((1000, -500), (21000, 29500), (-3000, 7000)):
        X, Y = tf.to_local(x, y)
        assert tf.to_drawing(X, Y) == pytest.approx((x, y), abs=1e-6)
    assert tf.to_local(1000, -500) == pytest.approx((0, 0))


def test_clean_to_local_window_origin_blocks(tmp_path):
    src = _drawing(tmp_path / "d.dxf")
    doc = C.read(src)
    st = C.CadSettings(source=str(src), units="mm", window=[99000, 49000, 121000, 81000], origin_x=100000,
                       origin_y=50000)
    out = tmp_path / "local.dxf"
    stats = C.clean_to_local(doc, st, str(out), overlays={"zones": [{"name": "Z1", "x0": 1, "y0": 1, "x1": 5,
                                                                    "y1": 5}],
                                                         "leaks": [{"tag": "L-01", "x": 2, "y": 2}]})
    assert stats["audit_errors"] == 0 and stats["audit_fixes"] == 0
    res = ezdxf.readfile(out)
    assert res.dxfversion == "AC1024" and res.header["$INSUNITS"] == 6
    ext = ezdxf.bbox.extents(e for e in res.modelspace() if e.dxf.layer.startswith("SRC_"))
    assert ext.extmin.x == pytest.approx(0, abs=1e-6) and ext.extmax.y == pytest.approx(30, abs=1e-6)
    types = {e.dxftype() for e in res.modelspace()}
    assert "DIMENSION" not in types and "INSERT" not in types
    lays = {e.dxf.layer for e in res.modelspace()}
    assert {"SRC_FENCE", "SRC_PIPE", "SRC_EQUP", "D3D_ZONE_Z1", "D3D_LEAK_SOURCES"} <= lays
    # nested block exploded: valve box (0.6 m wide) present around (12, 20)
    polys = [e for e in res.modelspace() if e.dxf.layer == "SRC_EQUP" and e.dxftype() == "LWPOLYLINE"]
    assert polys and ezdxf.bbox.extents(polys).size.x == pytest.approx(0.6)
    # the old drawing outside the window is gone
    assert ext.extmin.y >= -1e-6


def test_dwg_rejected_with_advice(tmp_path):
    f = tmp_path / "x.dwg"
    f.write_bytes(b"AC1032")
    with pytest.raises(ValueError, match="SAVEAS"):
        C.read(str(f))


def test_segments_local(tmp_path):
    doc = C.read(_drawing(tmp_path / "d.dxf"))
    st = C.CadSettings(units="mm", window=[99000, 49000, 121000, 81000], origin_x=100000, origin_y=50000)
    ents = [e for e in C.geometry_entities(doc) if C.entity_in_window(e, st.window)]
    segs = C.segments(ents, st.transform())
    xs = [x for _, pts in segs for x, _ in pts]
    assert min(xs) == pytest.approx(0, abs=1e-6) and max(xs) == pytest.approx(20, abs=1e-6)
