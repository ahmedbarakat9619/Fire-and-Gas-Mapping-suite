"""What a step asks for: said once, as something to do, and never more than what is true."""
from fgsuite.core import workflow as WF
from fgsuite.core.model import Project


def _items(p, step):
    return next(s for s in WF.guide(p)["steps"] if s["id"] == step)["items"]


def test_an_empty_study_is_told_what_to_do_not_a_count():
    p = Project()
    assert [i["en"] for i in _items(p, "plant")[:2]] == ["Draw the first zone", "Place the first equipment"]
    assert _items(p, "just")[0]["en"] == "Write the first assumption"
    assert _items(p, "report")[-1]["en"].startswith("Missing in the report: ")


def test_missing_documents_are_asked_once():
    p = Project()
    def docs():
        return [i for i in WF.guide(p)["open"] if "document" in i["en"].lower() and i["at"] in ("inputs", "assume_inputs")]
    assert len(docs()) == 1 and "no assumption yet" in docs()[0]["en"]
    p.assumptions.append("Missing input documents, typical values are assumed.")
    assert len(docs()) == 1 and "covered by an assumption" in docs()[0]["en"] and docs()[0]["lv"] == "warn"  # still open: preliminary


def test_the_cover_is_one_point_that_names_what_is_empty():
    p = Project()
    cover = lambda: [i for i in _items(p, "report") if "over" in i["en"]]  # noqa: E731
    assert len(cover()) == 1 and cover()[0]["at"] == "prepared_by"
    p.info.prepared_by = "E"
    assert cover()[0]["at"] == "doc_no" and "prepared" not in cover()[0]["en"]
    p.info.doc_no, p.info.checked_by = "1", "C"
    assert cover()[0]["lv"] == "ok"
