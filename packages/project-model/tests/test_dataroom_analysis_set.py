"""T68 (T66's R-09, R-18, R-26): the analysis set fails loud when the CSR's exclusions and statistical set were not read.

Project 1 (metformin VBE) dropped as separate files: the extractor did not quote the CSR synopsis's statistical set (22)
or its excluded subject (007, vomited 1.2 h after the test tablet in period 2), and the room fell back silently to
"Client's PK set" (the 24 subjects of the NCA file) and a modeling set of 23, so the BE by code was on n = 23. Here the
room is assembled from project 1's own files with hand-written extractions (no model is called), once with those two
facts and once without them: without them, the study holds a blocking check that names the report and where to read,
no PK-file set is offered as the client's, and a person settles it by excluding 007 by hand (the CSR's 22 subjects and
its BE: 99.56 / 98.67 / 99.16 %, as the key says) or by saying the report leaves no one out."""

from __future__ import annotations

from pathlib import Path

import pytest

from modeler_intake.room_specs import ColumnSpec, Extraction, Fact, ProductRef, QuestionCard, TableDescription
from modeler_project.dataroom import DataRoomStore, room_inputs
from modeler_project.dataroom.assemble import assemble
from modeler_project.dataroom.publish import plan_publication
from modeler_project.dataroom.reading import read_uploads
from modeler_project.store import FileProjectStore
from modeler_project.workspace import Workspace

pytestmark = pytest.mark.req("T-47")

ROOT = Path(__file__).resolve().parents[3]
CLINICAL = ROOT / "validation/projects/01-metformin-vbe/client-delivery/HGL-MET-101 data package/Clinical"
CSR, XLSX = "HGL-MET-101 CSR synopsis.pdf", "HGL-MET-101 plasma concentrations.xlsx"
NCA, PROTOCOL = "HGL-MET-101 Phoenix NCA output.csv", "HGL-MET-101 protocol synopsis.docx"
STUDY = "HGL-MET-101"
TIMES = [0, 0.5, 1, 1.5, 2, 2.5, 3, 3.5, 4, 5, 6, 8, 10, 12, 16, 24]
DISPOSITION = ("23 completed both periods. Subject 014 withdrew consent after period 1. Subject 007 vomited 1.2 h after "
               "dosing in period 2 (test) and was excluded from the statistical analysis as pre-specified (vomiting "
               "within twice the median tmax).")
TREATMENTS = ("T: Metformin Hydrochloride Tablets USP 500 mg (site B), batch T-2311. R: Metformin Hydrochloride Tablets "
              "USP 500 mg (site A, commercial), batch R-2207.")
CARD = QuestionCard(question="Is the site B tablet bioequivalent to site A's (VBE)?",
                    products=[ProductRef(name="Metformin HCl 500 mg tablet, site B", role="test"),
                              ProductRef(name="Metformin HCl 500 mg tablet, site A (commercial)", role="reference")])
SETS_READ = ("study.statistical_set", "study.excluded_subjects")


def c(i: int, role: str, **kw) -> ColumnSpec:
    return ColumnSpec(index=i, role=role, **kw)


def _fact(field: str, value: str, quote: str) -> Fact:
    return Fact(field=field, subject=STUDY, value=value, quote=quote, file=CSR, part="p1")


def _room(tmp_path: Path, *, sets_read: bool) -> DataRoomStore:
    """Project 1's clinical files as separate uploads (T66), the protocol synopsis among them (a synopsis, not the
    report), with the extractions T36 wrote by hand; `sets_read`: the CSR's statistical set and excluded subjects quoted."""
    store = DataRoomStore(Workspace(FileProjectStore(tmp_path / "root"), "t1", "p1"))
    for name in (CSR, XLSX, NCA, PROTOCOL):
        store.add_upload(name, (CLINICAL / name).read_bytes(), by="user:m")
    read_uploads(store, use_ocr=False, workers=1)
    store.set_question(CARD, by="user:m", confirmed=True)
    sha = {f.path: f.sha256 for f in store.files()}
    agent = {"agent": "A8", "model": "hand-written (T36)"}
    head = [c(1, "subject"), c(2, "sequence"), c(3, "period"), c(4, "treatment")]
    store.put_extraction(Extraction(file=XLSX, tables=[
        TableDescription(file=XLSX, kind="concentrations", about=STUDY, part="sheet:Concentrations", header_lines=[2, 3],
                         first_line=4, last_line=50, time_unit="h", value_unit="ng/mL",
                         columns=head + [c(5 + i, "value", time=t) for i, t in enumerate(TIMES)]),
        TableDescription(file=XLSX, kind="concentrations", about=STUDY, part="sheet:Actual times", header_lines=[2],
                         first_line=3, last_line=49, time_unit="h",
                         columns=head + [c(5 + i, "actual_time", time=t) for i, t in enumerate(TIMES)])]), sha[XLSX], agent=agent)
    store.put_extraction(Extraction(file=NCA, tables=[TableDescription(
        file=NCA, kind="pk_parameters", about=STUDY, part="sheet:HGL-MET-101 Phoenix NCA output", header_lines=[1, 2],
        first_line=3, last_line=49, columns=[c(1, "subject"), c(2, "period"), c(3, "treatment"), c(4, "cmax"), c(5, "tmax"),
                                             c(6, "auc_t"), c(7, "auc_inf"), c(8, "lambda_z"), c(9, "t_half")])]),
        sha[NCA], agent=agent)
    facts = [_fact("study.treatment_code", TREATMENTS, TREATMENTS),
             _fact("study.completed_subjects", "23", DISPOSITION),
             _fact("study.n_dosed", "24", "24 healthy adults randomised and dosed (13 female, 11 male)"),
             _fact("study.lloq", "10.0", "LLOQ 10.0 ng/mL in human K2EDTA plasma.")]
    if sets_read:
        facts += [_fact("study.excluded_subjects", "014, 007", DISPOSITION),
                  _fact("study.statistical_set", "22", "22 subjects with evaluable profiles in both periods.")]
    store.put_extraction(Extraction(file=CSR, facts=facts, tables=[TableDescription(
        file=CSR, kind="be_statistics", about=STUDY, part="p2", header_lines=[3, 4], first_line=5, last_line=7,
        columns=[c(1, "parameter"), c(2, "ratio"), c(3, "ci_low"), c(4, "ci_high"), c(5, "cv")])]), sha[CSR], agent=agent)
    return store


def _view(store: DataRoomStore):
    view = assemble(room_inputs(store))
    (study,) = view.studies
    return view, study


def _sizes(study) -> dict[str, int]:
    return {s.name: len(s.subjects) for s in study.sets}


def _be(study) -> dict[str, tuple[int, float]]:
    return {b.metric: (b.n, b.gmr_percent) for b in study.be if b.source == "ours"}


KEY_BE = {"cmax": (22, 99.56), "auc_t": (22, 98.67), "auc_inf": (22, 99.16)}


def test_the_reports_sets_read_give_the_keys_numbers_and_no_check(tmp_path):
    # the zip path of T19: both facts quoted, nothing to settle
    view, study = _view(_room(tmp_path, sets_read=True))
    assert (_sizes(study)["client_statistical"], _sizes(study)["modeling"]) == (22, 22)
    assert not any(p.code == "ANALYSIS_SET_NOT_READ" for p in study.problems)
    assert not any(d.id.startswith(("report-exclusions:", "exclusion:")) for d in view.decisions)
    assert _be(study) == KEY_BE


def test_a_report_whose_sets_were_not_read_blocks_the_send_and_offers_no_pk_file_set(tmp_path):
    view, study = _view(_room(tmp_path, sets_read=False))
    (check,) = [p for p in study.problems if p.code == "ANALYSIS_SET_NOT_READ"]
    assert check.severity == "error"
    # which facts are missing, and where to read them: the report's disposition line (not the protocol synopsis)
    assert "statistical set" in check.message and "excluded subjects" in check.message and CSR in check.message
    assert check.where is not None and (check.where.file, check.where.part, check.where.line) == (CSR, "p1", 25)
    assert "exclude" in check.message and "by hand" in check.message and "no one" in check.message
    # no silent fallback: the NCA file's 24 subjects are not offered as the client's statistical set
    assert "client_statistical" not in _sizes(study)
    assert not any("PK set" in s.label for s in study.sets)
    options = next(d for d in view.decisions if d.id == f"analysis-set:{STUDY}").options
    assert "client_statistical" not in {o.id for o in options}
    assert _sizes(study)["modeling"] == 23                    # 007 is still in: the data alone cannot say it is out
    # it blocks the send, as the room's other blocking study problems do, and Needs you names it first
    blocked = plan_publication(view, by="user:m").blocked
    assert any(b.startswith(f"{STUDY}: ") and "excluded subjects" in b for b in blocked), blocked
    need = next(n for n in view.needs_you if n.id == f"check:ANALYSIS_SET_NOT_READ:{STUDY}")
    assert need.severity == "error" and need.section == "design"
    # the person's way to settle it without excluding anyone: the report leaves no one out
    (none,) = [d for d in view.decisions if d.id == f"report-exclusions:{STUDY}"]
    assert [o.id for o in none.options] == ["none"] and none.suggested == "" and none.chosen is None
    assert none.evidence and none.evidence[0].file == CSR


def test_a_subject_excluded_by_hand_gives_the_reports_22_and_its_bioequivalence(tmp_path):
    store = _room(tmp_path, sets_read=False)
    store.exclude(STUDY, "7", period="2", reason="vomited 1.2 h after the test tablet (pre-specified exclusion)",
                  source=f"{CSR}, page 1, Disposition", by="user:m")
    view, study = _view(store)
    assert not any(p.code == "ANALYSIS_SET_NOT_READ" for p in study.problems)
    assert not any(d.id == f"report-exclusions:{STUDY}" for d in view.decisions)
    sizes = _sizes(study)
    assert (sizes["dosed"], sizes["completed"], sizes["modeling"]) == (24, 23, 22)   # 007 completed; it is out of analysis
    assert "7" not in next(s for s in study.sets if s.name == "modeling").subjects
    assert study.excluded["7"].startswith("excluded by hand: vomited 1.2 h after the test tablet")
    assert "period 2" in study.excluded["7"] and CSR in study.excluded["7"]
    assert _be(study) == KEY_BE
    assert all(b.csr_status == "reproduced" for b in study.be if b.source == "ours")
    # a room decision, chosen, with its reason and source: the record of the send names it; put back with a reason
    (made,) = [d for d in view.decisions if d.id == f"exclusion:{STUDY}:7"]
    assert (made.chosen, made.by, made.suggested) == ("out", "user:m", "out")
    assert "period 2" in made.why and CSR in made.why and "vomited" in made.reason
    assert not any(b.startswith("decisions waiting") and made.title in b for b in plan_publication(view, by="user:m").blocked)
    store.decide(f"exclusion:{STUDY}:7", "in", by="user:m", reason="misread: another subject vomited")
    view, study = _view(store)
    assert _sizes(study)["modeling"] == 23 and any(p.code == "ANALYSIS_SET_NOT_READ" for p in study.problems)
    (back,) = [d for d in view.decisions if d.id == f"exclusion:{STUDY}:7"]
    assert back.chosen == "in" and CSR in back.why               # the source stays on the record once put back


def test_saying_the_report_leaves_no_one_out_settles_the_check(tmp_path):
    store = _room(tmp_path, sets_read=False)
    store.decide(f"report-exclusions:{STUDY}", "none", by="user:m")
    view, study = _view(store)
    assert not any(p.code == "ANALYSIS_SET_NOT_READ" for p in study.problems)
    assert next(d for d in view.decisions if d.id == f"report-exclusions:{STUDY}").chosen == "none"
    assert "client_statistical" not in _sizes(study) and _sizes(study)["modeling"] == 23


def test_a_hand_exclusion_and_its_put_back_are_audited_with_period_and_source(tmp_path):
    store = _room(tmp_path, sets_read=False)
    store.exclude(STUDY, "7", period="2", reason="vomited", source="CSR synopsis p1", by="user:m")
    store.decide(f"exclusion:{STUDY}:7", "in", by="user:n", reason="put back")
    rows = [r.event for r in store.ws.store.audit("t1").records() if r.event.resource_id == f"p1/exclusion:{STUDY}:7"]
    assert [(r.actor, r.action, r.after, r.reason) for r in rows] == [
        ("user:m", "dataroom.decide", {"chosen": "out", "period": "2", "source": "CSR synopsis p1"}, "vomited"),
        ("user:n", "dataroom.decide", {"chosen": "in"}, "put back")]
    with pytest.raises(ValueError):
        store.exclude(STUDY, "7", period="", reason=" ", source="CSR", by="user:m")
    with pytest.raises(ValueError):
        store.exclude(STUDY, "7", period="", reason="vomited", source="", by="user:m")
