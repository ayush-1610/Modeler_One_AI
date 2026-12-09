"""T36: the Data room's VBE numbers on validation project 1 (metformin, site change), read from the project's own files
with hand-written correct descriptions and the CSR synopsis's sentences as facts, so each failure here is code's, not
the agent's. The key is validation/projects/01-metformin-vbe/expected/EXPECTED_RESULTS.md: dosed 24, completed 23,
the CSR's statistical set 22; 007 vomited in period 2; the client's NCA reproduced but for one typing error (011,
period 1, AUC0-inf 5037.2 where the data give 4890.5); BE by code (n 22) Cmax 99.56 %, AUC0-t 98.67 %, AUC0-inf
99.16 %, the CSR's reproduced within 0.5 pp. In T3 the room said 1, 22, period 1, 13 not reproduced and 0.9896."""

from __future__ import annotations

from pathlib import Path

import pytest

from modeler_intake.room import read_file
from modeler_intake.room_specs import ColumnSpec, Fact, TableDescription
from modeler_project.dataroom.bestats import be_results
from modeler_project.dataroom.clinical import stated_count, study_view
from modeler_project.dataroom.extract import read_table
from modeler_project.dataroom.flags import vomiting_sentence
from modeler_project.dataroom.model import Arm, CheckedFact
from modeler_project.dataroom.rules import load_rules

pytestmark = pytest.mark.req("T-47")

ROOT = Path(__file__).resolve().parents[3]
CLINICAL = ROOT / "validation/projects/01-metformin-vbe/client-delivery/HGL-MET-101 data package/Clinical"
TIMES = [0, 0.5, 1, 1.5, 2, 2.5, 3, 3.5, 4, 5, 6, 8, 10, 12, 16, 24]
CSR = "HGL-MET-101 CSR synopsis.pdf"
DISPOSITION = ("23 completed both periods. Subject 014 withdrew consent after period 1. Subject 007 vomited 1.2 h after "
               "dosing in period 2 (test) and was excluded from the statistical analysis as pre-specified (vomiting "
               "within twice the median tmax).")
# the CSR synopsis's BE table (n = 22), in percent
CSR_BE = {"cmax": {"ratio": 99.56, "ci_low": 91.90, "ci_high": 107.85},
          "auc_t": {"ratio": 98.67, "ci_low": 94.18, "ci_high": 103.39},
          "auc_inf": {"ratio": 99.28, "ci_low": 94.40, "ci_high": 104.41}}


def c(i: int, role: str, **kw) -> ColumnSpec:
    return ColumnSpec(index=i, role=role, **kw)


def _table(name: str, desc: TableDescription):
    f = read_file(name, (CLINICAL / name).read_bytes())
    got = read_table(desc.model_copy(update={"file": name}), f.document, file=name, sha256=f.sha256)
    assert not [p for p in got.problems if p.severity == "error"], got.problems
    return got


def _fact(field: str, value: str, quote: str, note: str = "") -> CheckedFact:
    return CheckedFact(fact=Fact(field=field, subject="HGL-MET-101", value=value, quote=quote, file=CSR, note=note), ok=True,
                       number=float(value) if value.replace(".", "", 1).isdigit() else None)


def _study(*, completed: str = "23", excluded: str = "014, 007", statistical: str = "22", actual_times: bool = True):
    head = [c(1, "subject"), c(2, "sequence"), c(3, "period"), c(4, "treatment")]
    xlsx = "HGL-MET-101 plasma concentrations.xlsx"
    tables = [_table(xlsx, TableDescription(
        file="", kind="concentrations", part="sheet:Concentrations", header_lines=[2, 3], first_line=4, last_line=50,
        time_unit="h", value_unit="ng/mL", columns=head + [c(5 + i, "value", time=t) for i, t in enumerate(TIMES)]))]
    if actual_times:
        # the "Actual times" sheet, laid out like the concentrations: each cell the actual time of that nominal sample
        tables.append(_table(xlsx, TableDescription(
            file="", kind="concentrations", part="sheet:Actual times", header_lines=[2], first_line=3, last_line=49,
            time_unit="h", columns=head + [c(5 + i, "actual_time", time=t) for i, t in enumerate(TIMES)])))
    pk = _table("HGL-MET-101 Phoenix NCA output.csv", TableDescription(
        file="", kind="pk_parameters", part="sheet:HGL-MET-101 Phoenix NCA output", header_lines=[1, 2], first_line=3,
        last_line=49, columns=[c(1, "subject"), c(2, "period"), c(3, "treatment"), c(4, "cmax"), c(5, "tmax"),
                               c(6, "auc_t"), c(7, "auc_inf"), c(8, "lambda_z"), c(9, "t_half")]))
    facts = [_fact("study.completed_subjects", completed, DISPOSITION),
             _fact("study.excluded_subjects", excluded, DISPOSITION),
             _fact("study.statistical_set", statistical, "PK population 22 subjects with evaluable profiles in both periods."),
             _fact("study.n_dosed", "24", "24 healthy adults randomised and dosed (13 female, 11 male)"),
             _fact("study.lloq", "10.0", "LLOQ 10.0 ng/mL in human K2EDTA plasma.")]
    arms = [Arm(treatment="T", meaning="site B tablet", role="test"), Arm(treatment="R", meaning="site A tablet", role="reference")]
    return study_view("HGL-MET-101", concentrations=tables, pk_tables=[pk], facts=facts, arms=arms,
                      release="immediate release", rules=load_rules())


@pytest.fixture(scope="module")
def study():
    return _study()


def _sizes(view) -> dict[str, int]:
    return {s.name: len(s.subjects) for s in view.sets}


def test_the_analysis_sets_are_the_keys(study):
    sizes = _sizes(study)
    assert (sizes["dosed"], sizes["completed"], sizes["client_statistical"]) == (24, 23, 22)
    sets = {s.name: s for s in study.sets}
    assert "7" in sets["completed"].subjects and "14" not in sets["completed"].subjects   # 007 vomited, and completed
    assert "7" not in sets["modeling"].subjects and "7" not in sets["client_statistical"].subjects
    assert "withdrew consent" not in study.excluded["7"] and "vomited" in study.excluded["7"]
    assert not [p for p in study.problems if p.code in ("COMPLETERS_DIFFER", "SUBJECTS_NOT_IN_DATA", "STATISTICAL_SET_DIFFERS")]


@pytest.mark.parametrize(("completed", "statistical"), [("23", "22"), ("23 subjects", "22 subjects"),
                                                        ("23 subjects completed both periods", "22")])
def test_a_count_is_a_count_never_a_subject(completed, statistical):
    sizes = _sizes(_study(completed=completed, statistical=statistical))
    assert (sizes["completed"], sizes["client_statistical"]) == (23, 22)


def test_a_count_the_data_do_not_give_is_said():
    view = _study(completed="21", statistical="20")
    assert _sizes(view)["completed"] == 23
    assert {p.code for p in view.problems} >= {"COMPLETERS_DIFFER", "STATISTICAL_SET_DIFFERS"}


def test_a_stated_count_and_a_named_subject():
    assert stated_count("22", "22 subjects with evaluable profiles in both periods.") == 22
    assert stated_count("23", "23 completed both periods.") == 23
    assert stated_count("22 subjects", "") == 22
    assert stated_count("23", "Subject 23 completed the study.") is None              # names subject 23
    assert stated_count("2 subjects (03, 07)", "") is None and stated_count("03, 07", "") is None


def test_the_vomiting_is_flagged_on_its_own_period_and_subject(study):
    flags = [p for p in study.problems if p.code == "FLAG_VOMITING"]
    assert flags and all(p.message.startswith("subject 7, period 2:") for p in flags)
    assert vomiting_sentence(DISPOSITION).startswith("Subject 007 vomited 1.2 h after dosing in period 2 (test)")


def test_the_clients_nca_is_reproduced_but_for_its_one_typing_error(study):
    differs = [p for p in study.problems if p.code == "NCA_DIFFERS"]
    assert len(differs) == 1, [p.message for p in differs]
    message = differs[0].message
    assert message.startswith("subject 11, period 1: AUC0–inf ours 4890 vs the client's 5037")
    (row,) = [r for r in study.nca if r.subject == "11" and r.period == "1"]
    assert row.as_client["auc_inf"] == pytest.approx(4890.5, abs=0.06) and row.client["auc_inf"] == 5037.2
    # found as the CSR states it: linear-up/log-down on actual times
    settings = study.nca_reproduction.settings
    assert (settings.integration, settings.time_basis) == ("linear-up/log-down", "actual times")
    assert any(p.code == "ACTUAL_TIMES_JOINED" for p in study.problems)


def test_without_the_actual_times_the_tmax_differences_stay():
    # the room before T36 read nominal times only: 12 Tmax and the one AUC0-inf were "not reproduced" (13, as in T3)
    view = _study(actual_times=False)
    assert len([p for p in view.problems if p.code == "NCA_DIFFERS"]) == 13


def test_the_be_is_the_keys(study):
    rules = load_rules()
    for set_name in ("client_statistical", "modeling"):
        results, problems = be_results(study, set_name=set_name, csr=CSR_BE, rules=rules)
        ours = {r.metric: r for r in results if r.source == "ours"}
        assert {m: (r.n, r.gmr_percent) for m, r in ours.items()} == {
            "cmax": (22, 99.56), "auc_t": (22, 98.67), "auc_inf": (22, 99.16)}
        assert (ours["auc_inf"].ci_low_percent, ours["auc_inf"].ci_high_percent) == pytest.approx((94.24, 104.33), abs=0.01)
        assert all(r.csr_status == "reproduced" for r in results) and not problems
        assert ours["auc_inf"].rule.startswith("our NCA under the settings that reproduce the client's (linear-up/log-down, "
                                               "actual times")


def _csv(text: str, columns: list[ColumnSpec], **kw):
    f = read_file("c.csv", text.encode())
    desc = TableDescription(file="c.csv", kind="concentrations", part="sheet:c", header_lines=[1], first_line=2,
                            last_line=text.count("\n"), time_unit="h", columns=columns, **kw)
    return read_table(desc, f.document, file="c.csv", sha256=f.sha256)


def test_a_sample_takes_its_own_actual_time_in_a_table_of_both():
    from modeler_project.dataroom.clinical import samples_from

    t = _csv("Subject,Period,C 1,A 1,C 2,A 2\n1,1,10,1.1,20,2.2\n",
             [c(1, "subject"), c(2, "period"), c(3, "value", time=1.0), c(4, "actual_time", time=1.0),
              c(5, "value", time=2.0), c(6, "actual_time", time=2.0)], value_unit="ng/mL")
    assert not t.problems
    samples, _problems, _unit = samples_from(t)
    assert [(s.time_h, s.actual_h) for s in samples] == [(1.0, 1.1), (2.0, 2.2)]


def test_concentrations_given_the_actual_time_role_are_refused():
    t = _csv("Subject,Period,1,2\n1,1,339,889\n2,1,189,415\n",
             [c(1, "subject"), c(2, "period"), c(3, "actual_time", time=1.0), c(4, "actual_time", time=2.0)])
    assert [p.code for p in t.problems] == ["ACTUAL_TIME_NOT_A_TIME", "ACTUAL_TIME_NOT_A_TIME"]


def test_each_subjects_reason_is_its_own_words():
    view = _study(excluded="007, 014", completed="23")
    assert _sizes(view)["completed"] == 23
    quote = "Subjects 007 and 014 were excluded: 014 withdrew consent; 007 vomited 1.2 h after the dose in period 2."
    from modeler_project.dataroom.clinical import _reason_for

    fact = _fact("study.excluded_subjects", "007, 014", quote)
    assert "withdrew" not in _reason_for("7", fact, ["7", "14"]) and "vomited" in _reason_for("7", fact, ["7", "14"])
    assert "withdrew" in _reason_for("14", fact, ["7", "14"])


def test_an_abbreviation_does_not_end_the_vomiting_sentence():
    quote = "Subject 014 withdrew after period 1. Subject no. 007 vomited approx. 1.2 h after dosing in period 2. All else fine."
    assert vomiting_sentence(quote) == "Subject no. 007 vomited approx. 1.2 h after dosing in period 2."
