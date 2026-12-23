"""A step that takes minutes tells how far it is, ends when Cancel is pressed without changing anything, and can be asked for one area."""
import copy

import ezdxf
import pytest

from fgsuite.core import cad_convert as K
from fgsuite.core import progress as PG
from fgsuite.core import surface_graph as SG
from fgsuite.web import server as SV


def _pipe(m, x0, y, x1, od):
    for s in (-od / 2, od / 2):
        m.add_line((x0, y + s), (x1, y + s), dxfattribs={"layer": "PIPING"})
    for x in (x0, x1):
        m.add_line((x, y - od / 2), (x, y + od / 2), dxfattribs={"layer": "PIPING"})


@pytest.fixture()
def st(tmp_path):
    doc = ezdxf.new("R2018", setup=True)
    doc.header["$INSUNITS"] = 6
    m = doc.modelspace()
    for i in range(12):
        _pipe(m, 40 * (i // 6), 2 * (i % 6), 40 * (i // 6) + 12, .2191)
        m.add_circle((40 * (i // 6) + 20, 2.5 * (i % 6)), .8, dxfattribs={"layer": "EQUIPMENT"})
    doc.saveas(tmp_path / "two_blocks.dxf")
    s = SV.State(str(tmp_path / "w"))
    s.open(str(tmp_path / "two_blocks.dxf"))
    yield s
    s.flush()


def test_the_way_is_told_and_only_goes_up(st):
    said = []
    with PG.to(lambda p, m: said.append((p, m))):
        K.suggest(st.s)
    p = [q[0] for q in said]
    assert len(p) > 6 and p == sorted(p) and 0 <= p[0] and p[-1] <= 100
    assert len({q[1] for q in said}) >= 5


def test_cancel_leaves_everything_as_it_was(st):
    K.suggest(st.s)
    before = copy.deepcopy((st.s.items, st.s.leaks, st.s.settings))

    def stop(p, m):
        if p > 30:
            raise PG.Stopped
    with pytest.raises(PG.Stopped), PG.to(stop):
        K.suggest(st.s)
    assert (st.s.items, st.s.leaks, st.s.settings) == before
    PG.tell(50, "nobody listens any more")


def test_the_button_ends_the_step_at_its_next_report(st):
    def work():
        st.stop = True                       # what /api/cancel does while the step runs
        K.suggest(st.s)
        return "finished"
    assert st.long(work) is None and st.progress["pct"] == 100 and not st.stop
    assert st.long(lambda: "finished") == "finished"


def test_only_one_area_is_read_and_the_rest_stays(st):
    s, side = st.s, lambda it: sum(p[0] for p in it.footprint()) / len(it.footprint()) > 30
    K.suggest(s, [-2, -2, 30, 20])
    first = list(s.items)
    assert first and not any(side(i) for i in first) and not s.settings.get("window")
    K.suggest(s, [30, -2, 70, 20])
    assert [i for i in s.items if not side(i)] == first          # the candidates of the other area
    n = len(s.items)
    assert len({i.id for i in s.items}) == n
    K.suggest(s, [30, -2, 70, 20])                               # again: none is there twice
    assert len(s.items) == n
    K.suggest(s)
    assert len(s.items) == n


def test_a_part_cut_by_the_edge_of_the_area_stays_once(st):
    s = st.s
    K.suggest(s)
    n = len(s.items)
    K.suggest(s, [3, -2, 70, 20])                                # its lines are not wholly inside, so it would not be read again
    assert len(s.items) == n


def test_an_area_never_goes_beyond_the_window_of_the_study(st):
    K.set_window_local(st.s, -2, -2, 30, 20)
    w = list(st.s.settings["window"])
    K.suggest(st.s, [-100, -100, 100, 100])
    assert st.s.settings["window"] == w
    assert all(i.footprint()[0][0] < 30 for i in st.s.items)


def test_the_quick_line_index_finds_what_the_whole_graph_finds(st):
    seg = K.trace_segments(st.s, "snap")
    a, b = SG.PlanarGraph(seg), SG.PlanarGraph(seg, only_lines=True)
    for box in ((0, 0, 5, 5), (38, -1, 60, 12), (-9, -9, -8, -8)):
        assert list(a._seg_grid.query(*box)) == list(b._seg_grid.query(*box))
    assert (a.segs == b.segs).all()
