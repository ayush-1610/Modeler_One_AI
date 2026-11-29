"""A page whose reading is not trusted, in the room (plan 2026-11-28 R2, phase 1 slice 2): it is for a person ("Needs
you"), no value is taken from it, and the agents are not sent it; a page read with doubts keeps its values, each to be
checked against the page. No model is called; the OCR engine is a stand-in that says how far its two readings agreed."""

from __future__ import annotations

from collections.abc import Sequence

import pytest

from modeler_intake import ocr as ocr_module
from modeler_intake import synthetic
from modeler_intake.ocr import OcrReading
from modeler_intake.room_specs import ColumnSpec, Extraction, Fact, TableDescription
from modeler_intake.source_model import Word
from modeler_project.dataroom import DataRoomStore, room_view
from modeler_project.dataroom.reading import read_uploads
from modeler_project.store import FileProjectStore
from modeler_project.workspace import Workspace

pytestmark = pytest.mark.req("T-47")
QUOTE = "Lot L2301: assay 99.8% of label claim."


def _room(tmp_path, monkeypatch, agree: float) -> tuple[DataRoomStore, str]:
    class Engine:
        name, version = "stub-ocr", "1"

        def words(self, data: bytes, page: int) -> Sequence[Word]:
            return self.read(data, page).words

        def read(self, data: bytes, page: int) -> OcrReading:
            texts = QUOTE.split()
            words = tuple(Word(index=k, text=t, box=(56.0 + 40 * k, 100.0, 90.0 + 40 * k, 110.0))
                          for k, t in enumerate(texts, 1))
            return OcrReading(words=words, confidence=0.97, agreement=agree)

    monkeypatch.setattr(ocr_module, "RapidOcr", Engine)
    store = DataRoomStore(Workspace(FileProjectStore(tmp_path), "t1", "p1"))
    scan = synthetic.scanned_pdf()
    store.add_upload(scan.name, scan.data, by="user:m")
    read_uploads(store, use_ocr=True, workers=1)
    (f,) = store.files()
    fact = Fact(field="batch.assay", subject="L2301", value="99.8", unit="%", quote=QUOTE, file=f.path, part="p2")
    table = TableDescription(file=f.path, kind="other", part="p2", header_lines=[], first_line=1, last_line=1,
                             columns=[ColumnSpec(index=1, role="value")])
    store.put_extraction(Extraction(file=f.path, facts=[fact], tables=[table]), f.sha256,
                         agent={"agent": "A8", "model": "recorded", "prompt": "test"})
    return store, f.path


def test_an_unreadable_page_is_for_a_person_and_no_value_is_taken_from_it(tmp_path, monkeypatch):
    store, path = _room(tmp_path, monkeypatch, agree=0.5)
    view = room_view(store)
    said = [p for p in view.problems if p.code == "PART_UNREADABLE"]
    assert said and all(p.severity == "warning" for p in said)
    assert any(f"p2 of {path} could not be read reliably" in p.message and "only 50%" in p.message for p in said)
    assert any("no value is read from it" in p.message for p in said)                       # the table on it
    refused = [p for p in view.problems if p.code == "FACT_REFUSED"]
    assert refused and "which could not be read reliably" in refused[0].message
    (need,) = [n for n in view.needs_you if n.id.startswith("check:PART_UNREADABLE")]
    assert need.title == "A page that could not be read reliably: read it and enter its values" and need.count == len(said)


def test_a_page_read_with_doubts_keeps_its_value_to_be_checked_against_the_page(tmp_path, monkeypatch):
    store, path = _room(tmp_path, monkeypatch, agree=0.8)
    view = room_view(store)
    assert not [p for p in view.problems if p.code in ("PART_UNREADABLE", "FACT_REFUSED")]
    (doubt,) = [p for p in view.problems if p.code == "PART_PARTIAL"]
    assert f"p2 of {path} was read with doubts" in doubt.message and "check its 1 value against the page" in doubt.message
    assert not [n for n in view.needs_you if "PART_" in n.id]                               # said on the files, not a to-do


def test_a_good_scan_says_nothing(tmp_path, monkeypatch):
    store, _path = _room(tmp_path, monkeypatch, agree=0.97)
    assert not [p for p in room_view(store).problems if p.code.startswith("PART_")]

