"""Our own OCR engine (plan 2026-11-21 v2 §9): RapidOCR, ONNX models shipped in the wheel, CPU only, nothing sent off the
server. It fills the `OcrEngine` port of the PDF reader (`source_model.OcrEngine`): the words of one page, each with its
box in the page's own coordinates (points, top-left origin, as pdfplumber gives them), so an OCR word is anchored and
located exactly like a word of the text layer.

The page is rendered with pdfium at `SCALE` (2.5 × 72 dpi = 180 dpi, enough for 8 pt table text); RapidOCR returns text
lines with a box per character (`return_word_box`), which are cut at spaces into words. Where the characters' boxes do
not line up with the text (a recogniser quirk), a line's words share its box in proportion to their lengths.

    engine = RapidOcr()                      # loads the models on first use (about 1 s)
    parse_document(data, name, ocr=engine)   # scanned pages read, their words located like any other
"""

from __future__ import annotations

import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
from importlib import metadata
from io import BytesIO
from typing import Any

from modeler_intake.source.regions import round_box
from modeler_intake.source_model import Word

SCALE = 2.5            # render scale (1.0 = 72 dpi): a reading parameter, part of the engine's version
MIN_CONFIDENCE = 0.5   # a recognised line below this is dropped (stamps, smudges, hatching)
SECOND_READING = 1.3   # the second reading of a page, at this many times the size (R2): measured 2026-11-29 on a scan
                       # degraded step by step, it agreed 97 to 100 % with the first where the page was readable and fell
                       # with what was read (79 % where 38 % of the words were right, 62 % at 12 %, 33 to 43 % below);
                       # a smaller one (0.7) lost small print on clean pages. A reading parameter, part of the version


@lru_cache(maxsize=1)
def _recogniser() -> Any:
    from rapidocr_onnxruntime import RapidOCR  # imported here: the models load only when a scan is read

    return RapidOCR()


def _version() -> str:
    try:
        return metadata.version("rapidocr-onnxruntime")
    except metadata.PackageNotFoundError:
        return "missing"


def _line_words(text: str, line_box: Sequence[Sequence[float]], char_boxes: Sequence[Any] | None,
                scale: float) -> list[tuple[str, tuple[float, float, float, float]]]:
    """A recognised line cut into words at spaces, each word with its box in points."""
    def to_box(points: Sequence[Sequence[float]]) -> tuple[float, float, float, float]:
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        return (min(xs) / scale, min(ys) / scale, max(xs) / scale, max(ys) / scale)

    tokens: list[tuple[str, int, int]] = []          # word, first and last index of its characters in `text`
    start = None
    for i, ch in enumerate(text + " "):
        if ch.isspace():
            if start is not None:
                tokens.append((text[start:i], start, i - 1))
                start = None
        elif start is None:
            start = i
    if not tokens:
        return []
    boxes = list(char_boxes or [])
    if len(boxes) == len(text):
        index = {i: i for i in range(len(text))}
    elif len(boxes) == len(text.replace(" ", "")):       # the boxes skip the spaces
        index, k = {}, 0
        for i, ch in enumerate(text):
            if not ch.isspace():
                index[i] = k
                k += 1
    else:
        index = None
    out = []
    if index is not None:
        for word, first, last in tokens:
            points = [p for i in range(first, last + 1) if i in index for p in boxes[index[i]]]
            out.append((word, to_box(points)))
        return out
    x0, top, x1, bottom = to_box(line_box)               # proportional fallback
    total = sum(len(w) for w, _, _ in tokens) + max(len(tokens) - 1, 0)
    cursor = x0
    for word, _, _ in tokens:
        width = (x1 - x0) * len(word) / total
        out.append((word, (cursor, top, cursor + width, bottom)))
        cursor += width + (x1 - x0) / total
    return out


def words_of_image(image: Any, *, scale: float = 1.0) -> list[Word]:
    """The words of an image (a PIL image or an array), boxes in pixels divided by `scale`, in reading order."""
    return _read_image(image, scale)[0]


def _read_image(image: Any, scale: float) -> tuple[list[Word], float | None]:
    """The words of an image and the recogniser's mean confidence over their characters (None: no text kept)."""
    result, _ = _recogniser()(image, return_word_box=True)
    found: list[tuple[str, tuple[float, float, float, float]]] = []
    weighted, chars = 0.0, 0
    for line in result or []:
        line_box, text, confidence = line[0], unicodedata.normalize("NFKC", str(line[1])), float(line[2])
        if confidence < MIN_CONFIDENCE or not text.strip():
            continue
        weighted, chars = weighted + confidence * len(text), chars + len(text)
        char_boxes = line[3] if len(line) > 3 else None
        found.extend(_line_words(text, line_box, char_boxes, scale))
    found.sort(key=lambda w: (round(w[1][1] / 4), w[1][0]))   # top to bottom (4-point bands), then left to right
    words = [Word(index=k, text=text, box=round_box(box)) for k, (text, box) in enumerate(found, start=1)]
    return words, (weighted / chars if chars else None)


def agreement(first: Sequence[str], second: Sequence[str]) -> float:
    """How far two readings of one page agree: twice the words both read (as a multiset, case ignored) over all the words
    they read (1.0: the same words; 0.0: none in common, or nothing read)."""
    count: dict[str, int] = {}
    for w in second:
        count[w.casefold()] = count.get(w.casefold(), 0) + 1
    both = 0
    for w in first:
        if count.get(w.casefold(), 0) > 0:
            both += 1
            count[w.casefold()] -= 1
    total = len(first) + len(second)
    return 2 * both / total if total else 0.0


@dataclass(frozen=True)
class OcrReading:
    """One page read by OCR: its words, the recogniser's confidence and the two readings' agreement (`Page`)."""

    words: tuple[Word, ...]
    confidence: float | None
    agreement: float | None


class RapidOcr:
    """The PDF reader's OCR engine: `words(data, page)` reads one page (1-based) of a PDF's bytes."""

    name = "rapidocr"

    def __init__(self, scale: float = SCALE, second: float = SECOND_READING) -> None:
        self.scale = scale
        self.second = second
        self.version = f"{_version()}@{scale:g}+{second:g}"

    def words(self, data: bytes, page: int) -> Sequence[Word]:
        return words_of_image(self._render(data, page, self.scale), scale=self.scale)

    def read(self, data: bytes, page: int) -> OcrReading:
        """The page's words (as `words`), with the recogniser's confidence and a second reading of the page at
        `second` times the size to say how far the reading can be trusted (plan 2026-11-28 R2: the recogniser's own
        confidence stayed at 0.93 on a page whose words were 62 % wrong; the two readings agreed on 79 % of them)."""
        words, confidence = _read_image(self._render(data, page, self.scale), self.scale)
        if not words:
            return OcrReading(words=(), confidence=None, agreement=None)
        again, _ = _read_image(self._render(data, page, self.scale * self.second), self.scale * self.second)
        return OcrReading(words=tuple(words), confidence=confidence,
                          agreement=round(agreement([w.text for w in words], [w.text for w in again]), 3))

    @staticmethod
    def _render(data: bytes, page: int, scale: float) -> Any:
        import pypdfium2 as pdfium

        document = pdfium.PdfDocument(data)
        try:
            return document[page - 1].render(scale=scale).to_pil()
        finally:
            document.close()


def image_to_pdf(data: bytes) -> bytes:
    """An image (PNG, JPEG, TIFF…) as a one-page PDF at 72 dpi per pixel / 2.5, so the PDF reader and its OCR read it
    like a scanned page (an image file has no text layer of its own)."""
    from PIL import Image

    with Image.open(BytesIO(data)) as image:
        frames = []
        for i in range(getattr(image, "n_frames", 1)):
            image.seek(i)
            frames.append(image.convert("RGB"))
    out = BytesIO()
    frames[0].save(out, format="PDF", save_all=True, append_images=frames[1:], resolution=72 * SCALE)
    return out.getvalue()
