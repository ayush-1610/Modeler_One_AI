"""R2's second way to read a page (plan 2026-11-28, phase 1): a PDF page's text layer is read by OCR beside it where the
layer cannot say its characters or lies over a page-sized scan (a scanner's own OCR); the better reading is kept and
both are recorded. A page with a logo is not read twice."""

from __future__ import annotations

import pytest

from modeler_intake.ocr import OcrReading
from modeler_intake.reading_quality import garbled_share
from modeler_intake.room import part_quality, read_file
from modeler_intake.source import pdf as pdf_module
from modeler_intake.source_model import Word

pytestmark = pytest.mark.req("T-47")
LAYER = "Lot L2301: assay 99.8% of label claim."


def _pdf(image_box: tuple[int, int, int, int]) -> bytes:
    """One page: an 8 x 8 grey image drawn over `image_box` (x, y, width, height in points) and a line of Helvetica."""
    x, y, w, h = image_box
    pixels = bytes((i * 7) % 256 for i in range(64))
    content = (f"q {w} 0 0 {h} {x} {y} cm /Im1 Do Q BT /F1 12 Tf 56 700 Td ({LAYER}) Tj ET").encode()
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               (b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /XObject << /Im1 5 0 R >> "
                b"/Font << /F1 6 0 R >> >> /Contents 4 0 R >>"),
               b"<< /Length %d >> stream\n" % len(content) + content + b"\nendstream",
               b"<< /Type /XObject /Subtype /Image /Width 8 /Height 8 /ColorSpace /DeviceGray /BitsPerComponent 8 "
               b"/Length 64 >> stream\n" + pixels + b"\nendstream",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    body, offsets = b"%PDF-1.4\n", []
    for number, obj in enumerate(objects, start=1):
        offsets.append(len(body))
        body += b"%d 0 obj " % number + obj + b" endobj\n"
    xref = len(body)
    body += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1) + b"".join(b"%010d 00000 n \n" % o for o in offsets)
    return body + b"trailer << /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)


SCAN = (0, 0, 612, 792)        # a page-sized image under the text: a searchable scan
LOGO = (480, 720, 100, 50)     # a logo


class Engine:
    """OCR that reads `text` and says how far its own two readings agreed."""

    name, version = "stub-ocr", "1"

    def __init__(self, text: str, agree: float | None) -> None:
        self.text, self.agree, self.calls = text, agree, 0

    def words(self, data, page):
        return self.read(data, page).words

    def read(self, data, page) -> OcrReading:
        self.calls += 1
        words = tuple(Word(index=k, text=t, box=(56.0 + 50 * k, 80.0, 100.0 + 50 * k, 92.0))
                      for k, t in enumerate(self.text.split(), 1))
        return OcrReading(words=words, confidence=0.95, agreement=self.agree)


def _page(image_box, engine):
    doc = read_file("coa.pdf", _pdf(image_box), ocr=engine).document
    return doc, doc.pages[0]


def test_a_text_layer_over_a_scan_that_our_ocr_agrees_with_is_kept():
    engine = Engine(LAYER, 0.97)
    doc, page = _page(SCAN, engine)
    assert engine.calls == 1 and not page.needs_ocr and not page.text_layer_replaced
    assert page.text_layer_agreement == 1.0 and [w.text for w in page.words][:2] == ["Lot", "L2301:"]
    assert part_quality(doc) == {}


def test_a_text_layer_over_a_scan_that_disagrees_with_a_stable_ocr_reading_is_replaced_and_both_are_recorded():
    ours = "Lot L2301: assay 98.9% of label claim, batch released."
    doc, page = _page(SCAN, Engine(ours, 0.97))
    assert page.text_layer_replaced and page.text_layer_agreement < 0.75
    assert " ".join(w.text for w in page.words) == ours and page.ocr_agreement == 0.97
    assert part_quality(doc) == {}                                   # OCR's reading holds: good


def test_when_neither_reading_can_be_trusted_the_text_layer_is_kept_and_the_page_is_partial():
    doc, page = _page(SCAN, Engine("Iot I23O1 asxay", 0.6))
    assert not page.text_layer_replaced and page.text_layer_agreement < 0.75
    quality = part_quality(doc)["p1"]
    assert quality.grade == "partial" and "text layer and OCR agree on only" in quality.why


def test_a_page_with_a_logo_or_with_no_ocr_engine_is_read_from_its_text_layer_alone():
    engine = Engine("anything", 0.97)
    doc, page = _page(LOGO, engine)
    assert engine.calls == 0 and page.text_layer_agreement is None and part_quality(doc) == {}
    doc, page = _page(SCAN, None)
    assert page.text_layer_agreement is None and not page.text_layer_replaced and part_quality(doc) == {}


def test_a_garbled_text_layer_is_replaced_by_ocr_and_with_no_ocr_it_is_graded_by_how_garbled(monkeypatch):
    assert garbled_share(["(cid:12)", "a", "�", "b"]) == 0.5 and garbled_share(["a", " ", "\n"]) == 0.0
    assert garbled_share(["", "x"]) == 0.5 and garbled_share([]) == 0.0
    monkeypatch.setattr(pdf_module, "garbled_share", lambda chars: 0.4)         # as a font with no Unicode map reads
    doc, page = _page(LOGO, Engine(LAYER, 0.95))                              # a logo, but the layer is garbled
    assert page.text_layer_replaced and page.text_layer_garbled == 0.4 and part_quality(doc) == {}   # OCR holds: good
    doc, page = _page(LOGO, Engine(LAYER, 0.8))                               # replaced by a doubtful reading
    assert page.text_layer_replaced and part_quality(doc)["p1"].grade == "partial"
    doc, page = _page(LOGO, None)                                             # no OCR to read it instead
    assert (page.text_layer_garbled, page.text_layer_replaced) == (0.4, False)
    assert part_quality(doc)["p1"].grade == "unreadable" and "cannot say 40%" in part_quality(doc)["p1"].why
    monkeypatch.setattr(pdf_module, "garbled_share", lambda chars: 0.1)
    doc = _page(LOGO, None)[0]
    assert part_quality(doc)["p1"].grade == "partial"
