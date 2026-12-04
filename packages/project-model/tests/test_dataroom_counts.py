"""Count facts (plan 2026-12-04, task 1): a count field holds its one whole number and keeps the rest of the phrase as
its note; a count field without one number, and a count where subjects are named, are kept as text and flagged."""

from __future__ import annotations

import pytest

from modeler_intake.room_specs import Extraction, Fact
from modeler_project.dataroom.assemble import Inputs, assemble
from modeler_project.dataroom.clinical import listed_after_count, listed_subjects, subjects_in
from modeler_project.dataroom.extract import check_fact, count_in, parse_number, worded_as_count
from modeler_project.dataroom.layout import build_layout, needs_you

from .test_dataroom import NOTES, _file, room  # noqa: F401

pytestmark = pytest.mark.req("T-47")


@pytest.mark.parametrize(("value", "count", "rest"), [
    ("24", 24, ""), ("24 healthy subjects", 24, "healthy subjects"), ("26 subjects enrolled.", 26, "subjects enrolled"),
    ("24 (twelve per sequence)", 24, "twelve per sequence"),
    ("24 (12 per sequence)", None, ""), ("at least 24 subjects", None, ""), ("twenty-four", None, ""),
    ("24.5", None, ""), ("", None, ""), ("24 subjects", 24, "subjects"),
    # the figures in brackets after the words leave no emptied "( )" in the note
    ("Twenty-four (24)", 24, "Twenty-four"), ("Twenty-four (24) healthy subjects", 24, "Twenty-four healthy subjects")])
def test_a_count_is_its_one_whole_number_and_the_rest_of_the_phrase(value, count, rest):
    assert count_in(value) == (count, rest)


@pytest.mark.parametrize("value", ["24 or more", "no more than 24", "approximately 24", "about 24", "~24", "24 (max)", "24+",
                                   "Subjects: up to 24", "a maximum of 24 subjects", "approx. 24 subjects", "24 or fewer"])
def test_a_bound_or_an_estimate_around_the_number_is_not_a_count(value):
    assert count_in(value) == (None, "")


def test_a_bound_after_the_number_leaves_every_other_value_read_as_before():
    from modeler_project.dataroom.extract import is_bound, number_of

    # the count's own check: `_BOUND` and `number_of` (doses, strengths, every other value) are unchanged
    assert not is_bound("approximately 24") and number_of("about 24 mg") == 24.0 and number_of("24+") == 24.0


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


@pytest.mark.parametrize("value", ["24 (12 per sequence)", "about twenty", "at least 24 subjects", "approximately 24 subjects",
                                   "24 or more"])
def test_a_count_field_without_one_number_keeps_its_text_and_is_flagged(value, room):  # noqa: F811
    view = assemble(_with(room, "study.n_dosed", value, f"Subjects dosed: {value}."))
    ours = [p for p in view.problems if p.code == "COUNT_NOT_ONE_NUMBER"]
    assert len(ours) == 1 and value in ours[0].message and "dosed" in ours[0].message
    assert ours[0].message.endswith(": no single whole number in it: check it, or ask the client")
    assert not [p for p in view.problems if p.code == "FACT_REFUSED" and "dosed" in p.message]
    dosed = [v for st in view.studies for v in st.facts if v.key.startswith("study.n_dosed")]
    assert dosed and all(v.value == value for v in dosed)                   # the text is kept, not a number
    items = needs_you(view, build_layout(view))
    assert any(n.id == "check:COUNT_NOT_ONE_NUMBER:" and n.section == "design"
               and n.title == "A count that is not one number: check it, or ask the client" for n in items)


@pytest.mark.parametrize("value", ["4 subjects withdrawn (adverse event in period 2)", "two subjects were withdrawn"])
def test_a_count_where_the_subjects_are_named_is_kept_flagged_and_not_read_as_subjects(value, room):  # noqa: F811
    view = assemble(_with(room, "study.excluded_subjects", value, f"Subjects withdrawn: {value}."))
    (study,) = view.studies
    assert [p.code for p in view.problems].count("COUNT_NOT_SUBJECTS") == 1
    assert "SUBJECTS_NOT_IN_DATA" not in [p.code for p in study.problems]     # raised on the study, not the room
    (flag,) = [p for p in view.problems if p.code == "COUNT_NOT_SUBJECTS"]
    assert flag.message.endswith(": a count where the subjects are named: ask the client to name them")
    assert any(n.id == "check:COUNT_NOT_SUBJECTS:" and n.section == "design"
               and n.title == "Withdrawn or excluded subjects given as a count: ask the client to name them"
               for n in needs_you(view, build_layout(view)))
    assert not [p for p in view.problems if p.code == "FACT_REFUSED" and "withdrawn" in p.message]
    assert {s.name: s.subjects for s in study.sets}["completed"] == ("1", "2", "3", "5", "6")   # 4 out: sampling stopped early
    assert "client lists it" not in study.excluded["4"]


@pytest.mark.parametrize(("value", "listed", "not_in_data"), [("2 subjects (03, 07)", {"3"}, "subject 7,"),
                                                             ("4 subjects: 3, 5, 7, 9", {"3", "5"}, "subjects 7, 9,")])
def test_a_count_that_also_lists_its_subjects_is_read_for_them_and_not_flagged(value, listed, not_in_data, room):  # noqa: F811
    view = assemble(_with(room, "study.excluded_subjects", value, f"Subjects withdrawn: {value}."))
    assert "COUNT_NOT_SUBJECTS" not in [p.code for p in view.problems]
    (study,) = view.studies
    assert {s for s, why in study.excluded.items() if why.startswith("the client lists it")} == listed
    assert [p.message for p in study.problems if p.code == "SUBJECTS_NOT_IN_DATA"] == [
        f"the client lists {not_in_data} not in the concentration data"]           # the room has subjects 1 to 6


@pytest.mark.parametrize("value", ["4 subjects withdrawn: 2 and 2", "2 subjects withdrawn (1 and 1)",   # a breakdown
                                   "3 subjects withdrawn (Days 2-4)", "2 subjects withdrawn (wk 1-2)",  # not subject ids
                                   "3 subjects (03, 07)"])                                            # another number
def test_a_count_whose_list_is_not_its_subjects_is_flagged_and_not_read(value, room):  # noqa: F811
    # read only when every token is a subject id and they are as many subjects as the count states
    view = assemble(_with(room, "study.excluded_subjects", value, f"Subjects withdrawn: {value}."))
    assert [p.code for p in view.problems].count("COUNT_NOT_SUBJECTS") == 1
    (study,) = view.studies
    assert {s.name: s.subjects for s in study.sets}["completed"] == ("1", "2", "3", "5", "6")   # as with no list
    assert not [s for s, why in study.excluded.items() if why.startswith("the client lists it")]
    assert "SUBJECTS_NOT_IN_DATA" not in [p.code for p in study.problems]


@pytest.mark.parametrize(("field", "value"), [("study.n_dosed", "about twenty"),
                                               ("study.excluded_subjects", "4 subjects withdrawn")])
def test_a_papers_count_is_not_flagged(field, value, room):  # noqa: F811
    # no one is asked about a paper (the owner, 2026-12-04): the same fact in the client's synopsis is flagged (above)
    from modeler_intake.room_specs import FileTriage

    files, docs, question, extractions = room
    sentence = f"In the published study: {value}."
    paper, doc = _file("paper.md", (sentence + "\n").encode())
    paper = paper.model_copy(update={"triage": FileTriage(path=paper.path, purpose="used", topics=["literature"],
                                                          reason="a paper")})
    view = assemble(Inputs(files=[*files, paper], docs={**docs, paper.sha256: doc}, question=question, extractions=[
        *extractions, Extraction(file=paper.path, facts=[Fact(field=field, subject="EX-01", value=value, quote=sentence)])]))
    assert not [p for p in view.problems if p.code == "FACT_REFUSED" and "paper.md" in p.message]
    assert not [p for p in view.problems if p.code.startswith("COUNT_NOT")]


@pytest.mark.parametrize("value", ["S03", "101, 102", "Subject 12 excluded", "12", "Subject 4 withdrawn", "4 (AE)", "03, 07",
                                   "3 and subject 7", "5 - subject withdrew consent", "3 or subject 7"])
def test_a_subject_list_is_neither_converted_nor_flagged(value):
    assert not worded_as_count(value)


@pytest.mark.parametrize("value", ["4 subjects withdrawn", "two healthy volunteers", "12 patients", "1 subject withdrawn",
                                   "one subject was excluded", "two healthy male volunteers", "4 pts withdrawn",
                                   "Two (2) subjects withdrew"])
def test_a_number_of_subjects_is_worded_as_a_count(value):
    assert worded_as_count(value)


def test_a_count_written_in_words_and_figures_still_lists_its_subjects():
    assert listed_after_count("Two (2) subjects (03, 07)") == "03, 07"
    assert listed_after_count("1 subject withdrawn (03)") == "03"


def test_a_subject_with_its_reason_in_brackets_is_that_subject():
    assert subjects_in("4 (adverse event in period 2)", [str(i) for i in range(1, 9)], reason_in_brackets=True) == ["4"]
    assert subjects_in("14 (01, 02, 06)", [], reason_in_brackets=True) == ["1", "2", "6"]   # a count, then the subjects


@pytest.mark.parametrize(("value", "listed"), [
    ("4 (adverse event in period 2)", {"4"}), ("4 (Day 1-3)", {"4"}), ("03 (AE) and 05 (lost to follow-up)", {"3", "5"}),
    # a bracket that names a subject is read as before, even with a reason in it ("Subject 6: AE" is base's own reading)
    ("2 (1 and 6, both AE)", {"1", "6"}), ("1 (subject 2, adverse event)", {"2"}), ("2 (Subject 1, Subject 6: AE)", {"1"})])
def test_the_excluded_subjects_are_the_bracket_unless_it_names_no_subject(value, listed, room):  # noqa: F811
    view = assemble(_with(room, "study.excluded_subjects", value, f"Subjects withdrawn: {value}."))
    (study,) = view.studies
    assert {s for s, why in study.excluded.items() if why.startswith("the client lists it")} == listed


@pytest.mark.parametrize("field", ["study.statistical_set", "study.completed_subjects"])
def test_in_a_set_a_number_with_a_bracket_is_read_as_before(field, room):  # noqa: F811
    # the reason reading is the excluded subjects' and vomiting's only: "5 (evaluable)" lists nobody here, as before
    assert subjects_in("5 (evaluable)", [str(i) for i in range(1, 7)]) == []
    view = assemble(_with(room, field, "5 (evaluable)", "Set: 5 (evaluable)."))
    (study,) = view.studies
    if field == "study.statistical_set":
        assert {s.name: s.subjects for s in study.sets}["client_statistical"] == ()
    else:
        assert any(p.message.startswith("subject 5: completed by the data, not on the client") for p in study.problems)


def test_vomiting_reads_a_subject_and_its_reason_and_a_bracket_of_subjects():
    from modeler_project.dataroom.flags import vomiting_events
    from modeler_project.dataroom.model import CheckedFact

    def who(value):
        fact = Fact(field="study.excluded_subjects", subject="EX-01", value=value, quote=f"Withdrawn: {value}")
        return [s for s, _f, _t in vomiting_events([CheckedFact(fact=fact, ok=True)], [str(i) for i in range(1, 9)])]

    assert who("4 (vomited at 1 h)") == ["4"] and who("2 (1 and 6, both vomited)") == ["1", "6"]


def _vomited(value, quote):
    from modeler_project.dataroom.flags import vomiting_events
    from modeler_project.dataroom.model import CheckedFact

    fact = Fact(field="study.excluded_subjects", subject="EX-01", value=value, quote=quote)
    return [s for s, _f, _t in vomiting_events([CheckedFact(fact=fact, ok=True)], [str(i) for i in range(1, 9)])]


def test_vomiting_reads_a_counts_subjects_as_the_completed_set_does():
    # one rule for both: the list after the count wording, and a count with no list of its subjects names nobody
    assert _vomited("2 subjects (03, 07)", "Withdrawn for vomiting: 2 subjects (03, 07)") == ["3", "7"]
    assert _vomited("2 subjects withdrawn (vomiting)", "Withdrawn: 2 subjects withdrawn (vomiting)") == []


QUOTED_COUNTS = ["Two (2) subjects withdrew due to vomiting: 2 (vomiting)", "Vomiting in 2 subjects: 2 (vomiting)",
                 "2 subjects withdrew: 2 (vomiting)"]


@pytest.mark.parametrize("quote", QUOTED_COUNTS)
def test_a_number_its_quote_words_as_a_count_is_not_read_as_that_subject(quote, room):  # noqa: F811
    assert _vomited("2 (vomiting)", quote) == []
    view = assemble(_with(room, "study.excluded_subjects", "2 (vomiting)", quote))
    (study,) = view.studies
    assert [p.code for p in view.problems].count("COUNT_NOT_SUBJECTS") == 1
    assert not [s for s, why in study.excluded.items() if why.startswith("the client lists it")]
    assert not [p for p in (*view.problems, *study.problems) if p.code == "FLAG_VOMITING" and "subject 2" in p.message]
    assert {s.name: s.subjects for s in study.sets}["completed"] == ("1", "2", "3", "5", "6")


def test_a_subject_whose_quote_counts_nobody_is_still_that_subject(room):  # noqa: F811
    view = assemble(_with(room, "study.excluded_subjects", "4 (adverse event in period 2)",
                          "Subjects withdrawn: 4 (adverse event in period 2)."))
    assert "COUNT_NOT_SUBJECTS" not in [p.code for p in view.problems]
    assert view.studies[0].excluded["4"].startswith("the client lists it")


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
])
@pytest.mark.parametrize("reason", [False, True])
def test_a_bracket_is_a_reason_only_after_one_bare_number(text, want, reason):
    assert subjects_in(text, [str(i) for i in range(1, 25)], reason_in_brackets=reason) == want


@pytest.mark.parametrize(("text", "excluded", "in_a_set"), [
    # the excluded subjects and vomiting: several subjects each with its own bracket, each read on its own
    ("105 (withdrew), 112 (AE)", ["105", "112"], ["112 AE"]),
    ("03 (AE) and 07 (lost to follow-up)", ["3", "7"], ["07 lost to follow-up"]),
    ("03 (AE); 07 (lost to follow-up).", ["3", "7"], ["07 lost to follow-up"]),
    # in a set the numbers may be counts per period: these are base's own (wrong) readings, left unchanged there
    ("24 (period 1), 22 (period 2)", ["24", "22"], ["period 1", "22 period 2"])])
def test_several_bracketed_subjects_are_read_one_by_one_only_where_a_bracket_is_a_reason(text, excluded, in_a_set):
    known = [str(i) for i in range(1, 25)]
    assert subjects_in(text, known, reason_in_brackets=True) == excluded
    assert subjects_in(text, known) == in_a_set


def test_a_completed_set_of_counts_per_period_is_not_read_as_those_subjects(room):  # noqa: F811
    view = assemble(_with(room, "study.completed_subjects", "24 (period 1), 22 (period 2)",
                          "Completed: 24 (period 1), 22 (period 2)."))
    (study,) = view.studies
    assert not [p for p in study.problems if p.code == "COMPLETERS_DIFFER" and p.message.startswith(("subject 24:", "subject 22:"))]


@pytest.mark.parametrize(("text", "want"), [("4 (Day 1-3)", ["4"]), ("4 (wk 1-2)", ["4"]), ("4 (dose 2)", ["4"]),
                                            ("4 (subject 4)", ["4"]), ("2 (S03, S07)", ["3", "7"]), ("2 (pt 3 and pt 7)", ["3", "7"])])
def test_a_bracket_of_days_or_weeks_is_a_reason_not_subjects(text, want):
    # only the subject words name a subject in a bracket (s, sub, subj, subject, pt, patient, id): "Day 1-3" was 1, 2, 3
    assert subjects_in(text, [str(i) for i in range(1, 9)], reason_in_brackets=True) == want


@pytest.mark.parametrize(("text", "known", "want"), [
    ("2 (P03, P07)", [f"P{i:02d}" for i in range(1, 13)], ["P03", "P07"]),
    ("2 (P3 and P7)", ["P3", "P7", "P1"], ["P3", "P7"]), ("2 (R03, R07)", ["R01", "R03", "R07"], ["R03", "R07"]),
    ("2 (V3, V7)", ["V1", "V3", "V7"], ["V3", "V7"]),
    ("2 (P03, P07)", [str(i) for i in range(1, 9)], ["P03", "P07"]),          # letters then digits: an id, not a reason
    ("4 (Day 1-3)", [str(i) for i in range(1, 9)], ["4"])])
def test_a_bracket_of_the_studys_own_ids_or_letter_prefixed_ids_names_subjects(text, known, want):
    assert subjects_in(text, known, reason_in_brackets=True) == want


def test_a_bracket_of_ids_not_in_the_data_is_read_as_ids_and_shown(room):  # noqa: F811
    # "2 (P03, P05)" in a study of subjects 1 to 6: not subject 2 (it stays completed); P03 and P05 are not in the data
    view = assemble(_with(room, "study.excluded_subjects", "2 (P03, P05)", "Subjects withdrawn: 2 (P03, P05)."))
    (study,) = view.studies
    assert {s.name: s.subjects for s in study.sets}["completed"] == ("1", "2", "3", "5", "6")
    assert [p.message for p in study.problems if p.code == "SUBJECTS_NOT_IN_DATA"] == [
        "the client lists subjects P03, P05, not in the concentration data"]


# --- the re-review (2026-12-04): several "N (reason)" items, and vomiting per item ------------------------------------

def _renamed(delivery, names):
    """The room with its concentration data's subjects 1 to 6 renamed to `names`."""
    from modeler_intake.room import document_parts

    from .test_dataroom import ROWS, TIMES, _conc_description

    files, docs, question, extractions = delivery
    rows = [(names[int(sub) - 1], seq, trt, per, values) for sub, seq, trt, per, values in ROWS]
    conc = "SUB\tSEQ\tTRT\tPER\t" + "\t".join(f"{t:g}" for t in TIMES) + "\n" + "".join(
        "\t".join((sub, seq, trt, per, *values)) + "\n" for sub, seq, trt, per, values in rows)
    view, doc = _file("conc.tsv", conc.encode())
    table = Extraction(file="D/conc.tsv", tables=[_conc_description(document_parts(doc)[0].name)])
    return [view, *files[1:]], {**docs, view.sha256: doc}, question, [table, *extractions[1:]]


_WITH_105_112 = ("101", "102", "103", "104", "105", "112")


def _withdrawn_by_client(study):
    return {s for s, why in study.excluded.items() if why.startswith("the client lists it")}


@pytest.mark.parametrize(("value", "quote"), [
    ("2 (AE), 1 (vomiting)", "Two (2) subjects withdrew due to AE and one (1) due to vomiting: 2 (AE), 1 (vomiting)."),
    ("3 (AE); 2 (consent)", "Discontinued: 3 subjects (AE); 2 subjects (consent): 3 (AE); 2 (consent).")])
def test_several_numbers_the_quote_counts_are_not_read_as_subjects(value, quote, room):  # noqa: F811
    assert listed_subjects(value, quote) == ""
    view = assemble(_with(room, "study.excluded_subjects", value, quote))
    (study,) = view.studies
    assert not _withdrawn_by_client(study)
    assert [p.code for p in (*view.problems, *study.problems)].count("COUNT_NOT_SUBJECTS") == 1
    assert not [p for p in (*view.problems, *study.problems) if p.code == "FLAG_VOMITING"]
    assert {s.name: s.subjects for s in study.sets}["completed"] == ("1", "2", "3", "5", "6")


def test_several_numbers_that_are_not_the_studys_subjects_are_not_read_and_are_flagged(room):  # noqa: F811
    value = "3 (AE); 2 (consent)"
    known = list(_WITH_105_112)
    assert listed_subjects(value, f"Discontinued: {value}.", known) == "" and listed_subjects(value, f"Discontinued: {value}.")
    view = assemble(_with(_renamed(room, _WITH_105_112), "study.excluded_subjects", value, f"Discontinued: {value}."))
    (study,) = view.studies
    assert not _withdrawn_by_client(study)
    assert "COUNT_NOT_SUBJECTS" not in [p.code for p in view.problems]
    (flag,) = [p for p in study.problems if p.code == "COUNT_NOT_SUBJECTS"]
    assert flag.message.endswith(": ask the client to name them") and value in flag.message
    assert any(n.id == "check:COUNT_NOT_SUBJECTS:EX-01" and n.section == "design" for n in needs_you(view, build_layout(view)))
    assert {s.name: s.subjects for s in study.sets}["completed"] == ("101", "102", "103", "105", "112")


def test_several_numbers_that_are_the_studys_subjects_are_read(room):  # noqa: F811
    value = "105 (withdrew), 112 (AE)"
    view = assemble(_with(_renamed(room, _WITH_105_112), "study.excluded_subjects", value, f"Subjects withdrawn: {value}."))
    (study,) = view.studies
    assert _withdrawn_by_client(study) == {"105", "112"}
    assert "COUNT_NOT_SUBJECTS" not in [p.code for p in (*view.problems, *study.problems)]


def _vomit_times(value, quote):
    from modeler_project.dataroom.flags import vomiting_events
    from modeler_project.dataroom.model import CheckedFact

    fact = Fact(field="study.excluded_subjects", subject="EX-01", value=value, quote=quote)
    return [(s, t) for s, _f, t in vomiting_events([CheckedFact(fact=fact, ok=True)], [str(i) for i in range(1, 9)])]


def test_with_several_items_only_the_items_that_vomited_are_flagged_each_at_its_own_time(room):  # noqa: F811
    assert _vomit_times("03 (AE) and 05 (vomiting)", "Subjects withdrawn: 03 (AE) and 05 (vomiting).") == [("5", None)]
    assert _vomit_times("2 (vomited at 1 h), 5 (vomited at 3 h)", "Subjects withdrawn: 2 (vomited at 1 h), 5 (vomited at 3 h).") \
        == [("2", 1.0), ("5", 3.0)]
    assert _vomit_times("2 (AE), 5 (vomiting)", "Withdrawn: 2 (AE), 5 (vomiting); vomiting 2 h after the dose") == [("5", 2.0)]
    for value in ("03 (AE) and 05 (vomiting)", "2 (vomited at 1 h), 5 (vomited at 3 h)"):
        view = assemble(_with(room, "study.excluded_subjects", value, f"Subjects withdrawn: {value}."))
        (study,) = view.studies
        flags = [p.message for p in (*view.problems, *study.problems) if p.code == "FLAG_VOMITING"]
        assert flags and not [m for m in flags if m.startswith("subject 3")]
        if "3 h" in value:
            assert all("vomited 3 h" in m for m in flags if m.startswith("subject 5"))
            assert all("vomited 1 h" in m for m in flags if m.startswith("subject 2"))
