"""The agents are not sent a page whose reading is not trusted (plan 2026-11-28 R2, phase 1 slice 2), and are told so;
a file with none is sent as before. No model is called; the OCR engine is a stand-in."""

from __future__ import annotations

import pytest

from modeler_agents.dataroom import stages
from modeler_intake import synthetic
from modeler_intake.ocr import OcrReading
from modeler_intake.room import read_file
from modeler_intake.source_model import Word
from modeler_project.dataroom.model import FileView

pytestmark = pytest.mark.req("T-47")


class Engine:
    name, version = "stub-ocr", "1"

    def __init__(self, agree: float) -> None:
        self.agree = agree

    def words(self, data, page):
        return self.read(data, page).words

    def read(self, data, page) -> OcrReading:
        words = tuple(Word(index=k, text=t, box=(56.0 + 40 * k, 100.0, 90.0 + 40 * k, 110.0))
                      for k, t in enumerate(["Lot", "L2301:", "assay", "99.8%", "of", "label", "claim."], 1))
        return OcrReading(words=words, confidence=0.97, agreement=self.agree)


def _file(agree: float):
    scan = synthetic.scanned_pdf()
    room = read_file(scan.name, scan.data, ocr=Engine(agree))
    return FileView(path=scan.name, name=scan.name, sha256=room.sha256, kind=room.kind,
                    pages=room.pages, ocr_pages=room.ocr_pages), room.document


def test_an_unreadable_page_is_left_out_of_what_the_agents_read_and_search_and_they_are_told_why():
    f, doc = _file(0.5)
    assert [p.name for p in stages._parts(doc)] == ["p1"]
    assert stages._withheld(doc) == "; not shown: p2 (the scan could not be read reliably; a person reads it)"
    tools = {t.name: t for t in stages._doc_tools({f.path: (f, doc)})}
    with pytest.raises(KeyError, match=r"p2 of scanned\.pdf could not be read reliably .*a person reads it"):
        tools["read_lines"].handler(file=f.path, part="p2")
    assert tools["search"].handler(text="assay") == "(not found)"
    assert "Certificate of analysis" in tools["read_lines"].handler(file=f.path, part="p1")   # the text page is read


def test_a_file_with_no_such_page_is_sent_as_before():
    f, doc = _file(0.97)
    assert [p.name for p in stages._parts(doc)] == ["p1", "p2"] and stages._withheld(doc) == ""
    tools = {t.name: t for t in stages._doc_tools({f.path: (f, doc)})}
    assert tools["search"].handler(text="assay").startswith("scanned.pdf · p2 L1: ")
