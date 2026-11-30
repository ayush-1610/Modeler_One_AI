"""How far a part's reading can be trusted (plan 2026-11-28 R2, phase 1 slice 2): a page read by OCR is read a second
time at another size, and how far the two readings agree grades it good, partial or unreadable. The recogniser's own
confidence was no guide (2026-11-29: 0.93 on a page whose words were 62 % wrong); the agreement fell with what was read.
An unreadable part is never sent to an agent; code still finds a quote in it, to refuse it."""

from __future__ import annotations

from collections.abc import Sequence

import pytest

from modeler_intake import synthetic
from modeler_intake.ocr import OcrReading
from modeler_intake.reading_quality import agreement, char_agreement, reading_agreement
from modeler_intake.room import (
    OCR_GOOD,
    OCR_READABLE,
    document_parts,
    find_quote,
    part_quality,
    read_file,
    readable_parts,
    searchable_lines,
)
from modeler_intake.source_model import Word

pytestmark = pytest.mark.req("T-47")
TEXTS = ("Lot", "L2301:", "assay", "99.8%", "of", "label", "claim.")


def _words() -> tuple[Word, ...]:
    return tuple(Word(index=k, text=t, box=(56.0 + 40 * k, 100.0, 90.0 + 40 * k, 110.0)) for k, t in enumerate(TEXTS, 1))


class TwoReadings:
    """An engine that reads the scan and says how far its two readings agreed."""

    name, version = "stub-ocr", "1"

    def __init__(self, agree: float | None) -> None:
        self.agree = agree

    def words(self, data: bytes, page: int) -> Sequence[Word]:
        return _words()

    def read(self, data: bytes, page: int) -> OcrReading:
        return OcrReading(words=_words(), confidence=0.97, agreement=self.agree)


class OneReading:
    """An engine that only reads (as before 2026-11-29): its page is not graded good."""

    name, version = "stub-ocr", "0"

    def words(self, data: bytes, page: int) -> Sequence[Word]:
        return _words()


def _read(ocr):
    scan = synthetic.scanned_pdf()
    return read_file(scan.name, scan.data, ocr=ocr).document


def test_two_readings_agree_on_the_share_of_words_both_read():
    assert agreement(["Lot", "L2301", "99.8"], ["lot", "L2301", "99.8"]) == 1.0          # case ignored
    assert agreement(["a", "b", "c", "d"], ["a", "b", "x", "y"]) == 0.5
    assert agreement(["7", "7", "7"], ["7"]) == 0.5                                     # a multiset: once is once
    assert agreement([], []) == 0.0 and agreement(["a"], []) == 0.0


def test_two_readings_that_split_words_differently_agree_on_their_characters():
    """The made-up CoA scan (2026-11-29): OCR joined words in one reading and split them in the other; by words the two
    agreed on 56 %, by characters on 93 %. A reading is judged by the better of the two."""
    first = ["Product:MetforminHydrochlorideTabletsUSP5o0mg", "labelclaim(limit95.0-105.0%)", "Conclusion:complieswith",
             "specification"]
    second = ["Product:MetforminHydrochlorideTabletsUSP5o0", "mg", "label", "claim", "(limit95.0-105.0%)",
              "Conclusion:complieswithspecification"]
    assert agreement(first, second) == 0.0 and char_agreement(first, second) > 0.9
    assert reading_agreement(first, second) == char_agreement(first, second)
    garbage = ["Iot", "I23O1:", "asxay", "9q.B%"]
    assert reading_agreement(["Lot", "L2301:", "assay", "99.8%"], garbage) < 0.5        # a misread falls on both
    assert char_agreement(["ab"], ["ab"]) == 0.0 and char_agreement(["abc"], ["ABC"]) == 1.0


def test_an_ocr_page_is_graded_by_how_far_its_two_readings_agree():
    good = _read(TwoReadings(0.97))
    page = good.pages[1]
    assert (page.ocr_confidence, page.ocr_agreement) == (0.97, 0.97)
    assert part_quality(good) == {}                                     # the text page and a good scan: nothing said
    partial = part_quality(_read(TwoReadings((OCR_GOOD + OCR_READABLE) / 2)))
    assert partial["p2"].grade == "partial" and "agree on 82%" in partial["p2"].why
    bad = part_quality(_read(TwoReadings(OCR_READABLE - 0.01)))
    assert bad["p2"].grade == "unreadable" and "only 74%" in bad["p2"].why
    assert "p1" not in bad                                              # a text layer is read as the file writes it


def test_a_page_read_once_is_partial_and_a_scan_with_no_text_is_unreadable():
    once = part_quality(_read(OneReading()))
    assert once["p2"].grade == "partial" and "read the file again" in once["p2"].why
    assert _read(OneReading()).pages[1].ocr_agreement is None
    none = part_quality(_read(None))
    assert none["p2"].grade == "unreadable" and "no text read" in none["p2"].why


def test_an_unreadable_page_is_never_given_to_an_agent_but_code_still_finds_a_quote_in_it():
    doc = _read(TwoReadings(0.5))
    assert [p.name for p in document_parts(doc)] == ["p1", "p2"]
    assert [p.name for p in readable_parts(doc)] == ["p1"]
    assert {part for part, *_ in searchable_lines(doc)} == {"p1"}
    assert find_quote(doc, "assay 99.8% of label claim.") == ("p2", 1)     # so the check can refuse it, saying why
    ok = _read(TwoReadings(0.95))
    assert readable_parts(ok) is document_parts(ok)


def test_the_ocr_engine_reads_a_page_twice_and_says_how_far_the_readings_agree():
    import io
    import os

    font = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    if not os.path.exists(font):
        pytest.skip("no DejaVu font to render a test scan with")
    from PIL import Image, ImageDraw, ImageFont

    from modeler_intake.ocr import RapidOcr

    image = Image.new("RGB", (900, 160), "white")
    draw = ImageDraw.Draw(image)
    for x, header, value in ((40, "Subject", "12"), (240, "Weight (kg)", "70.5"), (520, "Height", "168")):
        draw.text((x, 30), header, fill="black", font=ImageFont.truetype(font, 30))
        draw.text((x, 90), value, fill="black", font=ImageFont.truetype(font, 30))
    png = io.BytesIO()
    image.save(png, format="PNG")
    engine = RapidOcr()
    assert engine.version.endswith("+1.3")                              # the second reading is part of the version
    page = read_file("Part D/demographics.png", png.getvalue(), ocr=engine).document.pages[0]
    assert page.ocr_agreement is not None and page.ocr_agreement >= OCR_GOOD and page.ocr_confidence > 0.8
