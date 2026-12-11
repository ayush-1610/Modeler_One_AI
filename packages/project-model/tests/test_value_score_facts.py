"""T89: the value scorer's quoted facts (`value_score.score_facts`, spec 2026-12-10 §5.8): each fact of a validation
project's `expected.json` `dataroom` section is found with the right value, wrong, flagged for a person, or missing.
Facts here are made up for the test; no model is asked."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from modeler_intake.room_specs import Fact
from modeler_project.dataroom.file_readings import ItemStatus, Position, ReadFact
from modeler_project.dataroom.model import CheckedFact
from modeler_project.value_score import NOT_SCORED, SCORED, FactScore, score_facts

pytestmark = pytest.mark.req("T89")

PROJECTS = Path(__file__).resolve().parents[3] / "validation" / "projects"
PROJECT_IDS = ("01-metformin-vbe", "02-dapagliflozin-food", "03-midazolam-ddi", "04-voriconazole-pgx", "05-digoxin-renal")


def fact(field: str, value: str, unit: str = "", *, subject: str = "", file: str = "a.pdf", quote: str = "",
         number: float | None = None, note: str = "", ok: bool = True) -> CheckedFact:
    return CheckedFact(fact=Fact(field=field, value=value, unit=unit, subject=subject, file=file, note=note,
                                 quote=quote or f"{value} {unit}".strip()), ok=ok, number=number)


def disagreement(field: str, *values: str) -> ItemStatus:
    read = tuple(ReadFact(fact=Fact(field=field, value=v, quote=v), how="reader", position=Position(part="p1"))
                 for v in values)
    return ItemStatus(item=field, field=field, state="readings_disagree", values=read, reason="two values")


SUBSTANCE = {"substance": {"mw_salt": 165.62, "mw_base": 129.16, "fu": 0.09, "logp": 2.67}}


def test_a_value_read_as_written_is_found_whatever_its_form():
    got = score_facts(SUBSTANCE, [
        fact("substance.mw", "165.62", "g/mol", note="hydrochloride"), fact("substance.mw", "129.16", "g/mol"),
        fact("adme.fu", "91 % bound", quote="About 91 % bound"), fact("substance.logp", "2.67")])
    assert got == FactScore(found=4, wrong=(), missing=(), flagged=())


def test_a_wrong_value_is_wrong_and_names_what_was_read():
    got = score_facts({"substance": {"fu": 0.09}}, [fact("adme.fu", "0.0009")])
    assert got.found == 0 and got.missing == () and got.flagged == ()
    assert len(got.wrong) == 1 and "substance.fu" in got.wrong[0] and "0.0009" in got.wrong[0]


def test_a_value_nothing_gives_is_missing():
    got = score_facts({"substance": {"logp": 2.67}}, [fact("substance.mw", "165.62")])
    assert got.missing == ("substance.logp = 2.67",)
    assert got.wrong == ()


def test_a_fact_code_refused_does_not_count():
    got = score_facts({"substance": {"logp": 2.67}}, [fact("substance.logp", "2.67", ok=False)])
    assert got.found == 0 and got.missing == ("substance.logp = 2.67",)


def test_an_item_two_readings_disagree_on_is_flagged_not_missing():
    got = score_facts({"substance": {"fu": 0.09}}, [], items=[disagreement("adme.fu", "0.09", "0.9")])
    assert got.flagged == ("substance.fu = 0.09",)
    assert got.missing == () and got.wrong == ()


def test_an_unreadable_item_is_flagged():
    scan = ItemStatus(item="fu", field="adme.fu", state="unreadable", reason="the scan could not be read")
    assert score_facts({"substance": {"fu": 0.09}}, [], items=[scan]).flagged == ("substance.fu = 0.09",)


def test_a_wrong_value_that_stands_as_read_is_wrong_even_where_another_file_is_flagged():
    got = score_facts({"substance": {"fu": 0.09}}, [fact("adme.fu", "0.9")], items=[disagreement("adme.fu", "0.09")])
    assert got.wrong and not got.flagged


STUDY = {"studies": [{"id": "EX-101", "lloq_ng_ml": 10.0, "analyte": "voriconazole", "matrix": "plasma",
                      "sets": {"dosed": 24, "client_statistical": 22}, "excluded": {"014": "withdrew", "007": "vomited"},
                      "dose_card": {"as_written": "500 mg metformin hydrochloride"}}]}


def test_study_facts_are_found_through_units_counts_and_subject_numbers():
    got = score_facts(STUDY, [
        fact("study.id", "EX-101"),
        fact("study.lloq", "0.010", "µg/mL"),
        fact("study.analyte", "Voriconazole"), fact("study.matrix", "human plasma"),
        fact("study.n_dosed", "24", number=24.0),
        fact("study.statistical_set", "22 subjects with evaluable profiles in both periods."),
        fact("study.withdrawals", "014", quote="Subject 014 withdrew"),
        fact("study.excluded_subjects", "Subject 007", quote="Subject 007 vomited"),
        fact("study.dose", "500", "mg")])
    assert got.wrong == () and got.missing == (), got
    assert got.found == 9


def test_the_other_studys_facts_do_not_answer_this_one():
    expected = {"studies": [{"id": "EX-101", "sets": {"dosed": 16}}, {"id": "EX-202", "sets": {"dosed": 12}}]}
    got = score_facts(expected, [fact("study.n_dosed", "16", number=16.0, file="EX-101 CSR.pdf"),
                                 fact("study.n_dosed", "16", number=16.0, file="EX-101 listing.pdf")])
    assert "studies[EX-101].sets.dosed = 16" not in got.missing
    assert "studies[EX-202].sets.dosed = 12" in got.missing


def test_solubility_matches_by_medium_and_reads_a_bound_as_written():
    expected = {"solubility": [{"medium": "water", "mg_ml": 350.0}, {"medium": "0.1 N HCl", "mg_ml": "> 300"}]}
    got = score_facts(expected, [fact("substance.solubility", "350", "mg/mL", subject="water"),
                                 fact("substance.solubility", "> 300", "mg/mL", subject="0.1 N HCl")])
    assert got.found == 2, got
    swapped = score_facts(expected, [fact("substance.solubility", "35", "mg/mL", subject="water")])
    assert any("solubility[water]" in w for w in swapped.wrong)
    assert any("solubility[0.1 N HCl]" in m for m in swapped.missing)


@pytest.mark.parametrize("project", PROJECT_IDS)
def test_every_entry_of_a_projects_expected_facts_is_scored_or_named_as_not_scored(project: str):
    expected = json.loads((PROJECTS / project / "expected/expected.json").read_text(encoding="utf-8"))["dataroom"]
    unknown = [k for k in expected if k not in SCORED["dataroom"] | NOT_SCORED["dataroom"]]
    for study in expected["studies"]:
        unknown += [f"studies[{study['id']}].{k}" for k in study if k not in SCORED["study"] | NOT_SCORED["study"]]
    for section in ("question", "dissolution", "substance", "substance_more"):
        unknown += [f"{section}.{k}" for k in expected.get(section, {})
                    if k not in SCORED[section] | NOT_SCORED[section]]
    assert not unknown, "say whether the scorer scores these, in value_score.SCORED or NOT_SCORED"


@pytest.mark.parametrize("project", PROJECT_IDS)
def test_every_scored_entry_of_a_project_can_be_listed_with_no_facts(project: str):
    """With nothing read, every scored entry is missing: none is dropped on the way, and none raises."""
    expected = json.loads((PROJECTS / project / "expected/expected.json").read_text(encoding="utf-8"))["dataroom"]
    got = score_facts(expected, [])
    assert got.found == 0 and got.wrong == () and got.flagged == ()
    assert len(got.missing) == len(set(got.missing)) > 10


def test_a_solubility_tables_rows_are_solubility_facts():
    from modeler_intake.room_specs import ColumnSpec, TableDescription
    from modeler_project.dataroom.model import Chip, ReadCell, ReadRow, ReadTable
    from modeler_project.dataroom.scoring import solubility_facts

    chip = Chip(file="s.pdf", part="p1", line=1)
    table = ReadTable(
        id="t1",
        description=TableDescription(file="s.pdf", kind="solubility", part="p1", first_line=2, last_line=3,
                                     columns=[ColumnSpec(index=1, role="medium"), ColumnSpec(index=2, role="ph"),
                                              ColumnSpec(index=3, role="solubility", unit="mg/mL")]),
        rows=tuple(ReadRow(line=n, cells=tuple(ReadCell(role=r, text=t, chip=chip) for r, t in cells)) for n, cells in
                   ((2, (("medium", "Purified water"), ("ph", ""), ("solubility", "350"))),
                    (3, (("medium", "Phosphate buffer"), ("ph", "6.8"), ("solubility", "> 300"))))))
    got = score_facts({"solubility": [{"medium": "water", "mg_ml": 350.0}, {"medium": "pH 6.8", "mg_ml": "> 300"}]},
                      solubility_facts(table))
    assert got.found == 2, got
