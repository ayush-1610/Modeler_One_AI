"""FS-23: the "selection" data role (design §5 decisions 8 and 12).

Held-out studies that break a tie between two model alternatives are labelled "selection": they are never counted as
final validation, they are reported apart from it, and the report says so when no study is left for final validation.
The split itself never assigns the role (a fitting plan or a person does), so every split computed today is unchanged.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pbpk_domain.acceptance import Comparison, evaluate
from pbpk_domain.campaign.evaluate import acceptance_role
from pbpk_domain.campaign.map import stage_coverage
from pbpk_domain.campaign.split import Assignment, SplitResult
from pbpk_domain.m15 import Rating
from pbpk_domain.report.campaign_mar import assemble_campaign_mar
from pbpk_domain.report.mar import check_report, render_markdown

from . import split_corpus
from .test_map import _cpf, _map, _studies

GOLDEN = Path(__file__).parent / "data" / "split_golden_fs23.json"
NO_FINAL_VALIDATION = "No study is left for final validation"


def _with_selection(split: SplitResult, *study_ids: str) -> SplitResult:
    rows = tuple(r.model_copy(update={"assignment": Assignment.SELECTION}) if r.study_id in study_ids else r
                 for r in split.splits)
    return split.model_copy(update={"splits": rows})


def _selection_map(*study_ids: str):
    from pbpk_domain.campaign.split import QuestionOfInterest, split_studies

    base = split_studies(_studies(), QuestionOfInterest(measured_fed_solubility=True))
    return _map(split=_with_selection(base, *study_ids))


@pytest.mark.req("FS-23")
def test_selection_never_counts_as_validation():
    # the MAP's assignment maps to its own acceptance role; only INTERNAL fits, only EXTERNAL validates
    assert acceptance_role("INTERNAL") == "fitting"
    assert acceptance_role("EXTERNAL") == "validation"
    assert acceptance_role("SELECTION") == "selection"
    assert acceptance_role(Assignment.SELECTION) == "selection"

    comparisons = [
        Comparison("fit", "AUC", 1.05, 1.0, "fitting"),
        Comparison("sel", "AUC", 1.0, 1.0, "selection"),
        Comparison("sel", "Cmax", 3.0, 1.0, "selection"),     # a failing selection study
        Comparison("val", "AUC", 1.1, 1.0, "validation"),
    ]
    report = evaluate(comparisons, Rating.MEDIUM, internal_target_pe=10.0)
    roles = {(g.role, g.quantity): g for g in report.groups}
    assert set(roles) == {("fitting", "AUC"), ("selection", "AUC"), ("selection", "Cmax"), ("validation", "AUC")}
    # the validation group holds the validation study only: a selection study never enters it
    assert roles[("validation", "AUC")].n == 1 and roles[("validation", "AUC")].passes
    assert [v.comparison.study for v in report.verdicts if v.comparison.role == "validation"] == ["val"]
    # selection is judged by the tier, like any held-out prediction (never the MAP's internal target)
    sel = next(v for v in report.verdicts if v.comparison.study == "sel" and v.comparison.quantity == "AUC")
    assert "|PE|" not in sel.limit
    assert report.has_final_validation and report.has_selection

    only_selection = evaluate([Comparison("sel", "AUC", 1.0, 1.0, "selection")], Rating.MEDIUM)
    assert only_selection.has_selection and not only_selection.has_final_validation

    # in the MAP a selection study stays SELECTION, is simulated in S5 beside the validation studies, and S5 lists it
    m = _selection_map("fed")
    assert {s.study_id: s.assignment for s in m.studies}["fed"] == "SELECTION"
    assert [s.stage for s in m.scenarios if s.study_id == "fed"] == ["S5"]
    assert "fed" in stage_coverage(m, "S5").studies


@pytest.mark.req("FS-23")
def test_report_says_when_no_final_validation_left():
    evidence = {"S5": {"status": "PASSED", "metrics": {"groups": [
        {"role": "selection", "group": "fasted", "quantity": "AUC", "n": 1, "fraction_within": 1.0,
         "required_fraction": 1.0, "passes": True}]}}}
    externals = [s.study_id for s in _map().studies if s.assignment == "EXTERNAL"]
    assert externals  # the fixture has held-out studies to turn into selection studies

    # every held-out study was spent on the tie-break: the report says no final validation is left
    m = _selection_map(*externals)
    mar = assemble_campaign_mar(map_doc=m, final_cpf=_cpf(), stage_evidence=evidence)
    text = render_markdown(mar)
    assert NO_FINAL_VALIDATION in text
    assert all(sid in text for sid in externals)
    groups = next(t for t in mar.evidence.tables if t.id == "groups_s5")
    assert groups.rows[0][0] == "selection (tie-break, not final validation)"
    assert not check_report(mar)

    # one held-out study still validates: no such statement, and selection is still labelled apart
    m = _selection_map(externals[0])
    text = render_markdown(assemble_campaign_mar(map_doc=m, final_cpf=_cpf(), stage_evidence=evidence))
    assert NO_FINAL_VALIDATION not in text
    assert "not counted as final validation" in text

    # no selection study at all: the report is as before
    text = render_markdown(assemble_campaign_mar(map_doc=_map(), final_cpf=_cpf(), stage_evidence={}))
    assert NO_FINAL_VALIDATION not in text and "not counted as final validation" not in text


@pytest.mark.req("FS-23")
def test_existing_splits_unchanged():
    """Every split of the corpus is identical to the one `origin/main` computed before the role existed (cd56cb6),
    and the split never assigns SELECTION by itself."""
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    now = split_corpus.splits()
    assert len(now) == len(golden) == split_corpus.N_CASES
    changed = [i for i, (a, b) in enumerate(zip(now, golden, strict=True)) if a != b]
    assert not changed, f"{len(changed)} splits changed, first case {changed[:5]}"
    assert all(row["assignment"] != Assignment.SELECTION.value for case in now for row in case["splits"])


@pytest.mark.req("FS-23")
def test_an_s6_study_is_not_final_validation_and_a_flagged_selection_study_is_named():
    from pbpk_domain.campaign.split import QuestionOfInterest, StudyRecord, split_studies

    studies = [*_studies(), StudyRecord(study_id="ddi", n=12, dose_mg=10.0, n_timepoints=15, co_medication="itraconazole")]
    question = QuestionOfInterest(measured_fed_solubility=True, planned_applications=frozenset({"DDI"}))
    base = split_studies(studies, question)
    assert base.assignment_of("ddi") is Assignment.EXTERNAL  # verifies its S6 application, not the base model
    core = [r.study_id for r in base.splits if r.assignment is Assignment.EXTERNAL and r.study_id != "ddi"]
    m = _map(studies=studies, split=_with_selection(base, *core))
    text = render_markdown(assemble_campaign_mar(map_doc=m, final_cpf=_cpf(), stage_evidence={}))
    assert NO_FINAL_VALIDATION in text

    flagged = _map(studies=studies, split=_with_selection(base, "ddi"))
    assert not [s for s in flagged.scenarios if s.study_id == "ddi"]
    assert any(n.startswith("ddi (DDI) is a selection study") for n in stage_coverage(flagged, "S5").notes)
