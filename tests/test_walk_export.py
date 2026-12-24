"""Walking along the lines of an area, the pipe between two lines, and exporting into the folder the engineer chose."""
import json
import math
import os
from pathlib import Path

import ezdxf
import pytest

from .test_smart import app, dxf  # noqa: F401


@pytest.fixture()
def sheet(app, tmp_path):  # noqa: F811
    """A channel frame (two outlines only 30 mm apart, cut by cross lines), and bare pairs of lines."""
    doc = ezdxf.new("R2018", units=4)
    m = doc.modelspace()

    def ln(*pts, close=False):
        q = [(x * 1000 + 50000, y * 1000 + 20000) for x, y in pts]
        for a, b in zip(q, q[1:] + (q[:1] if close else [])):
            m.add_line(a, b)
    ln((0, 0), (4, 0), (4, 2), (2.5, 2), (2.5, 3), (0, 3), close=True)
    d = .03
    ln((d, d), (4 - d, d), (4 - d, 2 - d), (2.5 - d, 2 - d), (2.5 - d, 3 - d), (d, 3 - d), close=True)
    for x in (1, 2, 3):
        ln((x, 0), (x, d))
    h = .1683 / 2
    ln((10, h), (14, h)), ln((10.7, -h), (13.2, -h))             # the two edges of a 6" pipe, one of them hidden in part
    ln((10, 5 + h), (12 + h, 5 + h), (12 + h, 2)), ln((10, 5 - h), (12 - h, 5 - h), (12 - h, 2))      # with a mitred corner
    f = tmp_path / "sheet.dxf"
    doc.saveas(f)
    app("/api/open", path=str(f))
    tf = app.st.s.cad_settings().transform()
    app.at = lambda x, y: [round(v, 4) for v in tf.to_local(x * 1000 + 50000, y * 1000 + 20000)]
    app.st.trace_graph(), app.st.trace_graph(purpose="snap"), app.st.trace_graph(purpose="path")
    return app


def test_walk_stays_on_the_outline_of_a_narrow_part(sheet):
    at = sheet.at
    O = [at(*p) for p in ((0, 0), (4, 0), (4, 2), (2.5, 2), (2.5, 3), (0, 3))]
    for a, b, want in ((O[0], O[2], [O[0], O[1], O[2]]), (at(.5, 0), at(4, 1), [at(.5, 0), O[1], at(4, 1)]), (O[2], O[5], [O[2], O[3], O[4], O[5]])):
        r = sheet("/api/trace/path", a=a, b=b, r=.05)
        assert r["ready"] and r["options"], r
        L = lambda P: sum(math.dist(p[:2], q[:2]) for p, q in zip(P, P[1:]))  # noqa: E731
        got = r["path"]["pts"]
        assert abs(L(got) - L(want)) < .01, (got, want)
        for w in want:
            assert min(math.dist(w, p[:2]) for p in got) < .005, (w, got)
        assert len(r["options"]) > 1                             # Tab: the other way round


def test_walk_offers_to_close_the_outline(sheet):
    at = sheet.at
    r = sheet("/api/trace/path", a=at(4, 0), b=at(4, 2), first=at(0, 0), avoid=[at(0, 0), at(4, 0)], r=.05)
    c = [r["path"]["pts"][-1][:2], *[p[:2] for p in r["close"]["pts"]]]
    assert math.dist(c[-1], at(0, 0)) < .005 and any(math.dist(p, at(2.5, 3)) < .005 for p in c), c


@pytest.mark.parametrize("p1,p2", [((12, .084), (12, -.084)), ((11, .06), (13, -.1)), ((13, -.0841), (10.9, .0841))])
def test_the_pipe_between_two_lines(sheet, p1, p2):
    a, b = sheet.at(*p1), sheet.at(*p2)
    live = sheet("/api/trace/edges", p1=a, r=.05)
    assert live["ready"] and live["edge"]
    live = sheet("/api/trace/edges", p1=a, p2=b, r=.05)["pipe"]
    done = sheet("/api/trace/pipe_edges", p1=a, p2=b, r=.05)["pipe"]
    assert live["nps"] == done["nps"] == '6"' and abs(done["od"] - .1683) < .001
    x = sorted(p[0] for p in done["path"])
    assert [round(v, 2) for v in sorted(p[0] for p in live["path"])] == [round(v, 2) for v in x]     # the preview is the result
    y = sheet.at(0, 0)[1]
    assert all(abs(p[1] - y) < .002 for p in done["path"]) and x[-1] - x[0] > 2.4


def test_the_pipe_between_two_lines_goes_round_the_corner(sheet):
    r = sheet("/api/trace/pipe_edges", p1=sheet.at(11, 5.084), p2=sheet.at(11, 4.916), r=.05)["pipe"]
    assert r["nps"] == '6"' and min(math.dist(p[:2], sheet.at(12, 2)) for p in r["path"]) < .1
    assert min(math.dist(p[:2], sheet.at(10, 5)) for p in r["path"]) < .1


def test_two_lines_that_are_no_pipe_are_refused_with_a_reason(sheet):
    r = sheet("/api/trace/pipe_edges", p1=sheet.at(11, .084), p2=sheet.at(12.084, 3), r=.05)["pipe"]
    assert "od" not in r and r.get("error")


# ---------------------------------------------------------------------------- the folder of the export
def test_browse_gives_the_folder_and_cancel_changes_nothing(app, tmp_path, monkeypatch):  # noqa: F811
    d = tmp_path / "My exports مشروع"
    monkeypatch.setenv("FG_PICK_FOLDER", str(d))
    assert app("/study/pick", kind="folder", title="x") == {"path": str(d), "native": True}
    monkeypatch.setenv("FG_PICK_FOLDER", "")
    assert app("/study/pick", kind="folder", title="x") == {"path": "", "native": True}


def test_export_goes_into_the_chosen_folder_and_the_work_stays_safe(app, tmp_path):  # noqa: F811
    app.pick(1.5, .05)
    d = tmp_path / "Chosen مجلد"
    r = app("/api/export", out_dir=str(d))["export"]
    assert r["ok"], r["checks"]
    files = [Path(f) for f in r["files"].values() if isinstance(f, str) and f]
    assert len([f for f in files if d in f.parents]) >= 4 and all(f.exists() for f in files)
    assert any("3D" in f.name for f in d.iterdir())
    n = len(app.st.s.items)
    assert app("/api/export")["export"]["files"] == r["files"]                                  # remembered for the next time
    app("/api/open", path=app.st.s.source)
    assert len(app.st.s.items) == n                                                             # the drawing comes back from the work folder


def test_a_folder_that_cannot_be_written_is_refused(app, tmp_path):  # noqa: F811
    app.pick(1.5, .05)
    (tmp_path / "file").write_text("x")
    r = app("/api/export", out_dir=str(tmp_path / "file" / "sub"))
    assert "cannot be written" in json.dumps(r) and "Choose another" in json.dumps(r)
    assert app("/api/export")["export"]["ok"] and os.path.isdir(app.st.out_dir)
