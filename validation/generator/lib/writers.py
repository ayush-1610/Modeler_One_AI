"""File writers for the validation deliveries: each returns the file's bytes as a client's tools would write it.

- Word (python-docx) and PDF (that Word document converted by LibreOffice, so the PDF has the text layer, tables and
  page layout a CRO's PDF has); a scanned PDF (an image of the page, no text layer: the reader's OCR path);
- Excel (openpyxl: merged title rows, units rows, number cells and text cells as a client types them);
- delimited text (comma, semicolon with decimal commas, tab), SAS transport v5 (`.xpt`, the CDISC submission format,
  written here byte by byte), PowerPoint (python-pptx) and a plain e-mail.

Every document carries the validation set's marking in its footer: synthetic data, never a real study.
"""

from __future__ import annotations

import csv
import io
import math
import re
import struct
import subprocess
import tempfile
import zipfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font

MARK = "Modeler One validation set: synthetic data, not from a real study."
STAMP = (2026, 11, 2, 9, 30, 0)                          # every file's date: a rebuild changes only what changed


def stable_zip(data: bytes) -> bytes:
    """An Office file (a zip) with its entries' times and its creation and modification dates set to STAMP."""
    y, mo, d, h, mi, sec = STAMP
    when = f"{y:04d}-{mo:02d}-{d:02d}T{h:02d}:{mi:02d}:{sec:02d}Z"
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as src, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
        for item in src.infolist():
            body = src.read(item.filename)
            if item.filename == "docProps/core.xml":
                body = re.sub(rb"(<dcterms:(?:created|modified)[^>]*>)[^<]*", lambda m: m.group(1) + when.encode(), body)
            info = zipfile.ZipInfo(item.filename, date_time=STAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = item.external_attr
            dst.writestr(info, body)
    return out.getvalue()


def stable_pdf(data: bytes) -> bytes:
    """A PDF with its dates set to STAMP and its file identifier and LibreOffice's checksum zeroed, each to the same
    length (the cross-reference offsets stay right)."""
    fixed = "".join(f"{n:02d}" for n in STAMP)

    def date(m: re.Match) -> bytes:
        tail = m.group(2)
        return m.group(1) + fixed.encode() + re.sub(rb"[0-9]", b"0", tail)

    data = re.sub(rb"(\(D:)[0-9]{14}([^)]*)", date, data)
    data = re.sub(rb"(/DocChecksum\s*/)([0-9A-Fa-f]+)", lambda m: m.group(1) + b"0" * len(m.group(2)), data)
    return re.sub(rb"(/ID\s*\[\s*<)([0-9A-Fa-f]+)(>\s*<)([0-9A-Fa-f]+)(>)",
                  lambda m: m.group(1) + b"0" * len(m.group(2)) + m.group(3) + b"0" * len(m.group(4)) + m.group(5), data)


# --- Word and PDF -----------------------------------------------------------------------------------------------------


class Doc:
    """A Word document built block by block: headings, paragraphs, key-value lines, tables."""

    def __init__(self, title: str, *, header: str = "", footer: str = MARK):
        self.d = Document()
        style = self.d.styles["Normal"]
        style.font.name = "Arial"
        style.font.size = Pt(10)
        section = self.d.sections[0]
        if header:
            section.header.paragraphs[0].text = header
        section.footer.paragraphs[0].text = footer
        section.footer.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        self.d.add_heading(title, level=0)

    def h(self, text: str, level: int = 1) -> Doc:
        self.d.add_heading(text, level=level)
        return self

    def p(self, text: str, *, bold: bool = False) -> Doc:
        para = self.d.add_paragraph()
        run = para.add_run(text)
        run.bold = bold
        return self

    def bullets(self, items: Sequence[str]) -> Doc:
        for item in items:
            self.d.add_paragraph(item, style="List Bullet")
        return self

    def kv(self, rows: Sequence[tuple[str, str]]) -> Doc:
        """A two-column table of label and value, as a protocol synopsis lays out its items."""
        table = self.d.add_table(rows=0, cols=2)
        table.style = "Table Grid"
        for label, value in rows:
            cells = table.add_row().cells
            cells[0].text, cells[1].text = label, value
            for run in cells[0].paragraphs[0].runs:
                run.bold = True
        self.d.add_paragraph()
        return self

    def table(self, header: Sequence[str], rows: Sequence[Sequence[Any]], *, caption: str = "") -> Doc:
        if caption:
            self.p(caption, bold=True)
        table = self.d.add_table(rows=1, cols=len(header))
        table.style = "Table Grid"
        for cell, text in zip(table.rows[0].cells, header, strict=True):
            cell.text = str(text)
            for run in cell.paragraphs[0].runs:
                run.bold = True
        for row in rows:
            cells = table.add_row().cells
            for cell, value in zip(cells, row, strict=True):
                cell.text = "" if value is None else str(value)
        self.d.add_paragraph()
        return self

    def page_break(self) -> Doc:
        self.d.add_page_break()
        return self

    def docx(self) -> bytes:
        buffer = io.BytesIO()
        self.d.core_properties.author = "Synthetic validation set"
        self.d.save(buffer)
        return stable_zip(buffer.getvalue())

    def pdf(self) -> bytes:
        return docx_to_pdf(self.docx())


def docx_to_pdf(data: bytes) -> bytes:
    """A Word document converted to PDF by LibreOffice (headless), as a CRO exports its reports."""
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "doc.docx"
        src.write_bytes(data)
        # a profile of its own: LibreOffice locks its profile, and builds may run side by side
        profile = (Path(tmp) / "profile").as_uri()
        subprocess.run(["soffice", f"-env:UserInstallation={profile}", "--headless", "--convert-to", "pdf", "--outdir",
                        tmp, str(src)], check=True, capture_output=True, timeout=240)
        return stable_pdf((Path(tmp) / "doc.pdf").read_bytes())


def scanned_pdf(lines: Sequence[str], *, title: str = "", seed: int = 0, skew_deg: float = 0.6) -> bytes:
    """A scanned page: the lines drawn on a 150 dpi A4 image, slightly skewed and speckled, saved as an image-only PDF
    (no text layer: only OCR reads it)."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter, ImageFont

    w, h = 1240, 1754
    img = Image.new("L", (w, h), 255)
    draw = ImageDraw.Draw(img)

    def font(size: int):
        for path in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                     "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"):
            if Path(path).exists():
                return ImageFont.truetype(path, size)
        return ImageFont.load_default(size=size)

    y = 110
    if title:
        draw.text((110, y), title, fill=0, font=font(34))
        y += 70
    body = font(24)
    for line in lines:
        draw.text((110, y), line, fill=0, font=body)
        y += 38
    draw.text((110, h - 90), MARK, fill=90, font=font(18))
    img = img.rotate(skew_deg, resample=Image.Resampling.BICUBIC, fillcolor=255)
    rng = np.random.default_rng(seed)
    arr = np.array(img, dtype=np.int16)
    arr = np.clip(arr + rng.normal(0, 6, arr.shape), 0, 255).astype("uint8")
    img = Image.fromarray(arr).filter(ImageFilter.GaussianBlur(0.4))
    buffer = io.BytesIO()
    img.convert("RGB").save(buffer, format="PDF", resolution=150.0)
    return stable_pdf(buffer.getvalue())


# --- Excel ------------------------------------------------------------------------------------------------------------


class Book:
    """An Excel workbook built sheet by sheet; rows are lists of cells (numbers stay numbers, text stays text)."""

    def __init__(self):
        self.wb = Workbook()
        self.wb.remove(self.wb.active)

    def sheet(self, name: str, rows: Sequence[Sequence[Any]], *, merge: Sequence[str] = (), bold_rows: Sequence[int] = (),
              widths: dict[str, float] | None = None, number_format: dict[str, str] | None = None) -> Book:
        ws = self.wb.create_sheet(name)
        for row in rows:
            ws.append(list(row))
        for rng in merge:
            ws.merge_cells(rng)
            ws[rng.split(":")[0]].alignment = Alignment(horizontal="center")
        for r in bold_rows:
            for cell in ws[r]:
                cell.font = Font(bold=True)
        for col, width in (widths or {}).items():
            ws.column_dimensions[col].width = width
        for col, fmt in (number_format or {}).items():
            for cell in ws[col]:
                if isinstance(cell.value, (int, float)):
                    cell.number_format = fmt
        return self

    def xlsx(self) -> bytes:
        buffer = io.BytesIO()
        self.wb.properties.creator = "Synthetic validation set"
        self.wb.save(buffer)
        return stable_zip(buffer.getvalue())


# --- delimited text ---------------------------------------------------------------------------------------------------


def delimited(rows: Sequence[Sequence[Any]], *, sep: str = ",", decimal_comma: bool = False) -> bytes:
    """Rows as delimited text; with `decimal_comma` (a European export) numbers are written 12,3 and `sep` is usually ";"."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=sep, lineterminator="\r\n")
    for row in rows:
        out = []
        for v in row:
            if isinstance(v, float) and decimal_comma:
                out.append(repr_number(v).replace(".", ","))
            elif isinstance(v, float):
                out.append(repr_number(v))
            else:
                out.append("" if v is None else str(v))
        writer.writerow(out)
    return buffer.getvalue().encode("utf-8")


def repr_number(v: float) -> str:
    text = f"{v:.6f}".rstrip("0").rstrip(".")
    return text if text not in ("", "-0") else "0"


# --- SAS transport v5 (.xpt) ------------------------------------------------------------------------------------------


def _ibm(x: float | None) -> bytes:
    """An 8-byte IBM 370 floating-point number (SAS transport's numeric); None is SAS's missing value."""
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return b"." + b"\x00" * 7
    if x == 0:
        return b"\x00" * 8
    sign = 0x80 if x < 0 else 0x00
    x = abs(x)
    exp = math.floor(math.log(x, 16)) + 1
    mant = x / 16 ** exp
    while mant >= 1:
        mant /= 16
        exp += 1
    while mant < 1 / 16:
        mant *= 16
        exp -= 1
    m = round(mant * 2 ** 56)
    if m >= 2 ** 56:
        m >>= 4
        exp += 1
    return bytes([sign | (exp + 64)]) + m.to_bytes(7, "big")


def _rec(text: str) -> bytes:
    data = text.encode("ascii")
    assert len(data) <= 80, text
    return data.ljust(80, b" ")


def xpt(dataset: str, columns: Sequence[tuple[str, str, str]], rows: Sequence[Sequence[Any]], *, label: str = "") -> bytes:
    """A SAS transport (v5) file of one dataset. `columns`: (name, label, "num" or "char"); a char column's length is its
    longest value's. Rows hold numbers (or None, missing) and text."""
    stamp = "01JAN26:09:00:00"
    lengths = []
    for i, (_name, _label, kind) in enumerate(columns):
        lengths.append(8 if kind == "num" else max(1, max((len(str(r[i] or "")) for r in rows), default=1)))
    out = b"".join([
        _rec("HEADER RECORD*******LIBRARY HEADER RECORD!!!!!!!000000000000000000000000000000"),
        _rec(f"{'SAS':<8}{'SAS':<8}{'SASLIB':<8}{'9.4':<8}{'X64_10HO':<8}{'':<24}{stamp}"),
        _rec(f"{stamp}"),
        _rec("HEADER RECORD*******MEMBER  HEADER RECORD!!!!!!!000000000000000001600000000140"),
        _rec("HEADER RECORD*******DSCRPTR HEADER RECORD!!!!!!!000000000000000000000000000000"),
        _rec(f"{'SAS':<8}{dataset.upper():<8}{'SASDATA':<8}{'9.4':<8}{'X64_10HO':<8}{'':<24}{stamp}"),
        _rec(f"{stamp}{'':<16}{label[:40]:<40}{'':<8}"),
        _rec(f"HEADER RECORD*******NAMESTR HEADER RECORD!!!!!!!000000{len(columns):04d}00000000000000000000"),
    ])
    names = b""
    pos = 0
    for i, ((name, lab, kind), length) in enumerate(zip(columns, lengths, strict=True), start=1):
        names += struct.pack(">hhhh8s40s8shhh2s8shhl52s", 1 if kind == "num" else 2, 0, length, i,
                             name.upper().encode().ljust(8), lab[:40].encode().ljust(40), b"".ljust(8), 0, 0, 0, b"  ",
                             b"".ljust(8), 0, 0, pos, b"\x00" * 52)
        pos += length
    names += b" " * (-len(names) % 80)
    obs = b""
    for row in rows:
        for v, (_n, _l, kind), length in zip(row, columns, lengths, strict=True):
            obs += _ibm(None if v is None else float(v)) if kind == "num" else str(v or "").encode("latin-1").ljust(length)
    obs += b" " * (-len(obs) % 80)
    return (out + names + _rec("HEADER RECORD*******OBS     HEADER RECORD!!!!!!!000000000000000000000000000000") + obs)


# --- PowerPoint and e-mail --------------------------------------------------------------------------------------------


def deck(title: str, slides: Sequence[tuple[str, Sequence[str]]]) -> bytes:
    """A short kickoff deck: a title slide, then a slide per (heading, bullet lines)."""
    from pptx import Presentation

    prs = Presentation()
    first = prs.slides.add_slide(prs.slide_layouts[0])
    first.shapes.title.text = title
    first.placeholders[1].text = MARK
    for heading, lines in slides:
        slide = prs.slides.add_slide(prs.slide_layouts[1])
        slide.shapes.title.text = heading
        body = slide.placeholders[1].text_frame
        body.text = lines[0] if lines else ""
        for line in lines[1:]:
            body.add_paragraph().text = line
    buffer = io.BytesIO()
    prs.save(buffer)
    return stable_zip(buffer.getvalue())


def email(sender: str, to: str, subject: str, body: str, date: str) -> bytes:
    """A plain-text e-mail as a client forwards it (.eml)."""
    return (f"From: {sender}\r\nTo: {to}\r\nSubject: {subject}\r\nDate: {date}\r\nMIME-Version: 1.0\r\n"
            f"Content-Type: text/plain; charset=utf-8\r\n\r\n{body}\r\n\r\n-- \r\n{MARK}\r\n").encode()
