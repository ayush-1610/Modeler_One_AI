"""What only a file's name writes (the calibration of 2026-11-29): the made-up delivery writes its study number and its
dissolution media only in the file names ("EX-01 concentrations.tsv", "Dissolution pH 6.8.tsv"). Claude Opus left both
out of its table descriptions, as the extractor's instructions say ("only as a file writes them"); the room then named
the study "study" and gave no lot a pH, and scored 8 of 60 while holding every value. No model is called here
(`synthetic.seed` writes what the agents would have answered)."""

from __future__ import annotations

from pathlib import Path

import pytest

from modeler_intake.room_specs import Fact, TableDescription
from modeler_project.dataroom import DataRoomStore, room_view
from modeler_project.dataroom.assemble import _named_by_file_name
from modeler_project.dataroom.model import CheckedFact, ReadTable
from modeler_project.dataroom.reading import read_uploads
from modeler_project.dataroom.synthetic import delivery, score_room, seed
from modeler_project.store import FileProjectStore
from modeler_project.workspace import Workspace

pytestmark = pytest.mark.req("T-47")


def _room(root: Path, *, careful: bool) -> DataRoomStore:
    store = DataRoomStore(Workspace(FileProjectStore(root), "t1", "p1"))
    for name, data in delivery().items():
        store.add_upload(name, data, by="user:m")
    read_uploads(store, use_ocr=False, workers=1)
    seed(store, confirmed=True)
    if careful:        # only what the files' contents write: no study a table is about, no medium
        for f in store.files():
            if (got := store.extraction(f.sha256)) is not None:
                answer, agent = got
                tables = [t.model_copy(update={"about": "", "constants": {k: v for k, v in t.constants.items()
                                                                          if k != "medium"}}) for t in answer.tables]
                store.put_extraction(answer.model_copy(update={"tables": tables}), f.sha256, agent=agent)
    return store


def test_the_study_and_the_medium_only_a_file_name_writes_are_taken_from_it_and_said(tmp_path):
    key, careful = room_view(_room(tmp_path / "key", careful=False)), room_view(_room(tmp_path / "c", careful=True))
    assert [s.study_id for s in careful.studies] == ["EX-01"]
    assert sorted((d.batch, d.ph) for d in careful.dissolution) == sorted((d.batch, d.ph) for d in key.dissolution)
    wrong = [(what, got) for status, what, _k, got in score_room(careful, key) if status != "OK"]
    # the seeded card keeps a regulator no file states (A6's stage drops it): the one row this test does not concern
    assert wrong == [("question card: regulator, as a file states it", "Health Canada")]
    said = [p.message for p in careful.problems if p.code == "NAMED_BY_FILE_NAME"]
    assert all(p.severity == "info" for p in careful.problems if p.code == "NAMED_BY_FILE_NAME")
    assert any("EX-01 concentrations.tsv: the study EX-01 taken from the file's name" in m for m in said)
    assert any("Dissolution pH 6.8.tsv: the medium pH 6.8 taken from the file's name" in m for m in said)
    # a description that names them keeps its own, and nothing is said
    assert not [p for p in key.problems if p.code == "NAMED_BY_FILE_NAME"]


def _table(file: str, kind: str = "concentrations", **kw) -> ReadTable:
    return ReadTable(id=file, description=TableDescription(file=file, kind=kind, part="sheet:1", header_lines=[1],
                                                           first_line=2, last_line=3, columns=[], **kw))


def _fact(field: str, subject: str) -> CheckedFact:
    return CheckedFact(fact=Fact(field=field, subject=subject, value="x", quote="x"), ok=True)


def test_a_file_name_gives_only_a_study_the_delivery_names_and_only_when_it_names_one():
    facts = [_fact("study.design", "EX-01"), _fact("study.design", "EX-02"), _fact("study.treatment_code", "A")]
    tables, said = _named_by_file_name([
        _table("d/EX-01 concentrations.tsv"),                     # one named study in the name: taken
        _table("d/EX-01 and EX-02 concentrations.tsv"),           # two: left for the person
        _table("d/EX-03 concentrations.tsv"),                     # a study no file names elsewhere: left
        _table("d/Plasma A.tsv"),                                 # a treatment code is no study
        _table("d/EX-02 demographics.tsv", kind="demographics", about="Study EX-2"),   # its own kept
        _table("d/EX-02 PK.tsv", kind="pk_parameters"),           # the triage's study counts as a named one too
    ], facts, {"d/EX-02 PK.tsv": type("T", (), {"study": "EX-02"})()})
    assert [t.description.about for t in tables] == ["EX-01", "", "", "", "Study EX-2", "EX-02"]
    assert len(said) == 2


def test_a_dissolution_table_takes_a_ph_its_file_name_writes_unless_it_names_a_medium():
    tables, said = _named_by_file_name([
        _table("d/Dissolution pH 6.8.tsv", kind="dissolution"),
        _table("d/Dissolution pH6,8 lot 2.tsv", kind="dissolution"),
        _table("d/Dissolution FaSSIF.tsv", kind="dissolution"),                  # no pH in the name: nothing
        _table("d/Dissolution pH 1.2.tsv", kind="dissolution", constants={"medium": "0.1 N HCl"}),
        _table("d/Solubility pH 6.8.tsv", kind="solubility"),                    # not a dissolution table
    ], [], {})
    assert [t.description.constants.get("medium") for t in tables] == ["pH 6.8", "pH6,8", None, "0.1 N HCl", None]
    assert len(said) == 2


def test_overnight_fast_is_right_for_the_fasting_fact_only(tmp_path):
    # the owner's decision of 2026-12-04: "overnight fast" is another right wording of the fasting fact, and of nothing else
    key = room_view(_room(tmp_path / "key", careful=False))
    study = key.studies[0]

    def worded(**by_field: str):
        facts = tuple(f.model_copy(update={"value": by_field[f.key.split("[", 1)[0]]}) if f.key.split("[", 1)[0] in by_field
                      else f for f in study.facts)
        return key.model_copy(update={"studies": (study.model_copy(update={"facts": facts}),)})

    def status(got, field: str) -> str:
        return next(s for s, what, *_ in score_room(got, key) if what == f"EX-01 {field}[EX-01]")

    assert status(worded(**{"study.fasting": "overnight fast"}), "study.fasting") == "OK"
    assert status(worded(**{"study.fasting": "fasted overnight"}), "study.fasting") == "WRONG"     # words in order, still
    assert status(worded(**{"study.design": "crossover"}), "study.design") == "WRONG"
    assert status(worded(**{"study.design": "overnight fast"}), "study.design") == "WRONG"
