"""Count facts (plan 2026-12-04, task 1): a count field holds its one whole number and keeps the rest of the phrase as
its note; a count field without one number, and a count where subjects are named, are kept as text and flagged."""

from __future__ import annotations

import pytest

from modeler_intake.room_specs import Extraction, Fact
from modeler_project.dataroom.assemble import Inputs, assemble
from modeler_project.dataroom.clinical import subjects_in
from modeler_project.dataroom.extract import check_fact, count_in, parse_number, worded_as_count
from modeler_project.dataroom.layout import build_layout, needs_you

from .test_dataroom import NOTES, _file, room  # noqa: F401

pytestmark = pytest.mark.req("T-47")


@pytest.mark.parametrize(("value", "count", "rest"), [
    ("24", 24, ""), ("24 healthy subjects", 24, "healthy subjects"), ("26 subjects enrolled.", 26, "subjects enrolled"),
    ("24 (twelve per sequence)", 24, "twelve per sequence"),
    ("24 (12 per sequence)", None, ""), ("at least 24 subjects", None, ""), ("twenty-four", None, ""),
    ("24.5", None, ""), ("", None, "")])
def test_a_count_is_its_one_whole_number_and_the_rest_of_the_phrase(value, count, rest):
    assert count_in(value) == (count, rest)


def _checked(field, value, quote, note=""):
    from modeler_intake.source import parse_document

    doc = parse_document(quote.encode(), "s.md")
    fact = Fact(field=field, subject="EX-01", value=value, note=note, quote=quote)
    return check_fact(fact, doc, file="D/s.md", sha256=doc.file_sha256)


def test_a_count_field_holds_the_number_with_the_rest_as_its_note_and_its_quote_unchanged():
    quote = "24 healthy subjects were dosed"
    c = _checked("study.n_dosed", "24 healthy subjects", quote)
    assert c.ok and c.number == 24.0 and c.fact.note == "healthy subjects" and c.chip.text == quote
    assert c.fact.value == "24 healthy subjects"


def test_a_note_the_model_gave_is_kept_and_not_repeated():
    c = _checked("study.n_dosed", "24 (twelve per sequence)", "24 (twelve per sequence) were dosed", note="twelve per sequence")
    assert c.ok and c.fact.note == "twelve per sequence"
    c = _checked("study.n_dosed", "24 healthy subjects", "24 healthy subjects were dosed", note="per protocol")
    assert c.fact.note == "healthy subjects; per protocol"


def test_a_field_that_is_not_a_count_keeps_its_note():
    c = _checked("study.dose", "100", "Each subject received 100 mg")
    assert not c.ok                                                    # no unit: refused as before, and not by this change
    c = _checked("study.n_dosed", "24", "24 were dosed", note="all")
    assert c.fact.note == "all"


def _with(delivery, field, value, sentence, note=""):
    """The room, its synopsis now also stating `sentence`, and its fact of `field` replaced by one quoting it."""
    files, docs, question, extractions = delivery
    view, doc = _file("synopsis.md", (NOTES + sentence + "\n").encode())
    ex = extractions[3]
    kept = [f for f in ex.facts if f.field != field]
    kept.append(Fact(field=field, subject="EX-01", value=value, note=note, quote=sentence))
    return Inputs(files=[*files[:3], view], docs={**docs, view.sha256: doc}, question=question,
                  extractions=[*extractions[:3], Extraction(file=ex.file, facts=kept)])


@pytest.mark.parametrize("value", ["24 (12 per sequence)", "about twenty", "at least 24 subjects"])
def test_a_count_field_without_one_number_keeps_its_text_and_is_flagged(value, room):  # noqa: F811
    view = assemble(_with(room, "study.n_dosed", value, f"Subjects dosed: {value}."))
    ours = [p for p in view.problems if p.code == "COUNT_NOT_ONE_NUMBER"]
    assert len(ours) == 1 and value in ours[0].message and "dosed" in ours[0].message
    assert not [p for p in view.problems if p.code == "FACT_REFUSED" and "dosed" in p.message]
    dosed = [v for st in view.studies for v in st.facts if v.key.startswith("study.n_dosed")]
    assert dosed and all(v.value == value for v in dosed)                   # the text is kept, not a number
    items = needs_you(view, build_layout(view))
    assert any(n.id == "check:COUNT_NOT_ONE_NUMBER:" and n.section == "design" for n in items)


@pytest.mark.parametrize("value", ["4 subjects withdrawn (adverse event in period 2)", "two subjects were withdrawn"])
def test_a_count_where_the_subjects_are_named_is_kept_flagged_and_not_read_as_subjects(value, room):  # noqa: F811
    view = assemble(_with(room, "study.excluded_subjects", value, f"Subjects withdrawn: {value}."))
    codes = [p.code for p in view.problems]
    assert codes.count("COUNT_NOT_SUBJECTS") == 1 and "SUBJECTS_NOT_IN_DATA" not in codes
    assert not [p for p in view.problems if p.code == "FACT_REFUSED" and "withdrawn" in p.message]
    (study,) = view.studies
    assert {s.name: s.subjects for s in study.sets}["completed"] == ("1", "2", "3", "5", "6")   # 4 out: sampling stopped early
    assert "client lists it" not in study.excluded["4"]


@pytest.mark.parametrize("value", ["S03", "101, 102", "Subject 12 excluded", "12"])
def test_a_subject_list_is_neither_converted_nor_flagged(value):
    assert not worded_as_count(value)


@pytest.mark.parametrize("value", ["4 subjects withdrawn", "two healthy volunteers", "12 patients"])
def test_a_number_of_subjects_is_worded_as_a_count(value):
    assert worded_as_count(value)


def test_a_subject_with_its_reason_in_brackets_is_that_subject():
    assert subjects_in("4 (adverse event in period 2)", [str(i) for i in range(1, 9)]) == ["4"]
    assert subjects_in("14 (01, 02, 06)", []) == ["1", "2", "6"]       # a count, then the subjects: as before


def test_a_count_field_without_one_number_gets_no_number():
    for value, quote in (("24.5", "24.5 were dosed"), ("2 x 12 subjects", "2 x 12 subjects were dosed"),
                         ("24 ± 2 subjects", "24 ± 2 subjects were dosed")):
        c = _checked("study.n_dosed", value, quote)
        assert c.ok and c.number is None and c.fact.note == ""


def test_a_table_cell_is_read_as_before():
    # the count regex is its own: parse_number's cell pattern is unchanged
    assert [parse_number(t) for t in (".052", ".5", "+5", "-.5")] == [0.052, 0.5, 5.0, -0.5]
    assert parse_number("12.") is None and parse_number("12_000") is None


@pytest.mark.parametrize(("text", "want"), [
    ("1 (Subject 03)", ["3"]), ("2 (subject 3 and subject 7)", ["3", "7"]),
    ("22 (Subjects 01-03, 05-24)", [str(i) for i in (*range(1, 4), *range(5, 25))]),
    ("105 (withdrew), 112 (AE)", ["112 AE"]), ("03 (AE) and 07 (lost to follow-up)", ["07 lost to follow-up"])])
def test_a_bracket_is_a_reason_only_after_one_bare_number(text, want):
    assert subjects_in(text, [str(i) for i in range(1, 25)]) == want
