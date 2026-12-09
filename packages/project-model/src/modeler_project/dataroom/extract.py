"""Code reads what an agent described (plan 2026-11-21 v2 §9 "Verification"): no number is typed by a model.

- `read_table` applies a `TableDescription` to the lines of one part of a document and returns every cell it names,
  each with its place (`Chip`). A line with fewer cells than the table's columns (an empty cell on a page has no
  words) has its cells placed under the columns by their position on the page; a line that cannot be placed is a
  problem, never guessed.
- `check_fact` finds a fact's quote in the document and the value in the quote; a fact whose quote is not in the file,
  or whose value is not in its quote, is refused with the reason.
"""

from __future__ import annotations

import hashlib
import re
import statistics
import unicodedata
from collections.abc import Iterable, Sequence
from itertools import pairwise

from modeler_intake.room import Line, Part, document_parts, document_stamp, find_quote, numbers_in, part_quality, unmarked
from modeler_intake.room_specs import Fact, TableDescription
from modeler_intake.source_model import SourceDocument
from modeler_project.dataroom.memo import Memo
from modeler_project.dataroom.model import CheckedFact, Chip, Problem, ReadCell, ReadRow, ReadTable

_NUMBER = re.compile(r"^[<>≤≥~]?\s*[-−+]?\d[\d,]*(?:\.\d+)?(?:[eE][-+]?\d+)?$|^[-−+]?\.\d+$")


# a header that writes the time-zero sample in words ("Pre-dose", "predose", "Baseline"): time 0
_PREDOSE = re.compile(r"(?i)\bpre[\s-]?dose\b|\bbaseline\b")
_DECIMAL_COMMA = re.compile(r"^[-+]?\d+,\d+$|^[-+]?\d{1,3}(?:\.\d{3})+,\d+$")
_SURELY_DECIMAL_COMMA = re.compile(r"^[-+]?0,\d+$|^[-+]?\d+,(?:\d{1,2}|\d{4,})$|^[-+]?\d{1,3}(?:\.\d{3})+,\d+$")
_SURELY_DECIMAL_POINT = re.compile(r"^[-+]?\d*\.\d+(?:[eE][-+]?\d+)?$|^[-+]?[1-9]\d{0,2}(?:,\d{3})+\.\d+$")


# a spreadsheet's formula error as a cell writes it: a broken formula in the client's file, not a value or a marker
SPREADSHEET_ERROR = re.compile(r"^\s*#(?:REF!|DIV/0!|N/A|VALUE!|NAME\?|NUM!|NULL!|SPILL!|CALC!)\s*$", re.IGNORECASE)


def unreadable(line: int, text: str, what: str) -> tuple[str, str]:
    """The problem's code and message for a cell code cannot read as `what`: a spreadsheet's formula error is said as
    one (the client's file has a broken formula: ask for the value), anything else as not a `what`."""
    if SPREADSHEET_ERROR.match(text):
        return "SPREADSHEET_ERROR", (f"line {line}: {text.strip()!r} is a spreadsheet formula error, not a {what}: the "
                                     "client's file has a broken formula there; ask for the value")
    return "UNREADABLE_VALUE", f"line {line}: {text!r} is not a {what}"


def parse_number(text: str, *, decimal_comma: bool = False) -> float | None:
    """A cell's number: "12.5", "1,234.5", "−3", "1.2e-3"; None for anything else ("<0.5", "BLQ", ".", "12 (3)").
    With `decimal_comma` (the table writes "0,058" and "1.234,5", `uses_decimal_comma`), the comma is the decimal mark.
    Without it a comma is read only as a thousands separator, and only where it can be nothing else: "0,058" is never
    58 (a new delivery, 2026-11-24: a decimal comma read as thousands made a concentration 1,000 times too high)."""
    raw = unicodedata.normalize("NFKC", text).strip().replace("−", "-")
    if decimal_comma and _DECIMAL_COMMA.match(raw):
        try:
            return float(raw.replace(".", "").replace(",", "."))
        except ValueError:
            return None
    if not raw or not _NUMBER.match(raw) or raw[0] in "<>≤≥~":
        return None
    if "," in raw and not re.fullmatch(r"[-+]?[1-9]\d{0,2}(?:,\d{3})+(?:\.\d+)?", raw):
        return None          # a decimal comma or a list: not guessed
    try:
        return float(raw.replace(",", ""))
    except ValueError:
        return None


def uses_decimal_comma(texts: Iterable[str]) -> bool | None:
    """Whether a table's numbers are written with a decimal comma: True when some cell can only be a decimal comma
    ("0,058", "2,9", "1.234,5") and none can only be a decimal point ("2.5", "1,234.5"); False when none is; None when
    the table writes both (its comma cells are then left unread and said)."""
    cells = [unicodedata.normalize("NFKC", t).strip().replace("−", "-") for t in texts]
    comma = any(_SURELY_DECIMAL_COMMA.match(c) for c in cells)
    point = any(_SURELY_DECIMAL_POINT.match(c) for c in cells)
    if comma and point:
        return None
    return comma


def token_sets(desc: TableDescription) -> tuple[set[str], set[str]]:
    """A table's missing-sample and below-LLOQ markers, lower case. A marker the description names as below the LLOQ
    leaves the default missing list ("ND" is "not detected" in many labs: a new delivery, 2026-11-24); one the
    description itself names as both stays both, and is refused (TOKEN_BOTH_MISSING_AND_BLQ)."""
    blq = {t.strip().lower() for t in desc.blq_tokens}
    missing = {t.strip().lower() for t in desc.missing_tokens}
    if "missing_tokens" not in desc.model_fields_set:
        missing -= blq
    return missing, blq


# what a legend says a marker is: below the LLOQ, or no sample at all
_SAYS_BELOW = re.compile(r"(?i)below|<\s*(?:lloq|loq|lod|llq|\d)|not\s+quantif|non[-\s]?quantif|limit\s+of\s+(?:quantif|detect)|"
                         r"\blloq\b|\bblq\b|\bbql\b|not\s+detect|undetect")
_SAYS_NO_SAMPLE = re.compile(r"(?i)not\s+sampled|no\s+sample|sample\s+(?:missing|lost)|not\s+(?:collected|drawn|taken|"
                             r"analy[sz]ed|available|done|reported)|missed|lost|haemoly|hemoly|insufficient")


def _legend_problems(missing: set[str], blq: set[str], part: Part) -> list[Problem]:
    """A marker the description counts as a missing sample that the file's own legend defines as below the LLOQ, or the
    other way round (a new delivery, 2026-11-24: "NQ" was listed as missing although the footnote reads "NQ = not
    quantifiable (< 0.20 ng/mL)"; every terminal sample became missing and the AUC set shrank from 9 subjects to 1)."""
    text = "\n".join(line.text for line in part.lines)
    out: list[Problem] = []
    for token, wanted in [(t, "blq") for t in missing] + [(t, "missing") for t in blq]:
        if not token or not re.search(r"[a-z]", token):
            continue
        for m in re.finditer(r"(?i)(?<![\w<])" + re.escape(token) + r"\s*(?:=|:|–|—|-|means|denotes|indicates)\s*([^\n|;]{3,100})",
                             text):
            said = m.group(1)
            below, none = bool(_SAYS_BELOW.search(said)), bool(_SAYS_NO_SAMPLE.search(said))
            if wanted == "blq" and below and not none:
                out.append(Problem(code="MARKER_IS_BELOW_LLOQ", severity="error", message=(
                    f"{token!r} is listed as a missing sample, but the file defines it as {m.group(0).strip()!r}: list it "
                    "among the below-LLOQ markers (blq_tokens), not the missing ones")))
                break
            if wanted == "missing" and none and not below:
                out.append(Problem(code="MARKER_IS_NO_SAMPLE", severity="error", message=(
                    f"{token!r} is listed as below the LLOQ, but the file defines it as {m.group(0).strip()!r}: list it "
                    "among the missing-sample markers (missing_tokens)")))
                break
    return out


def parts_by_name(doc: SourceDocument) -> dict[str, Part]:
    return {part.name: part for part in document_parts(doc)}


def table_id(sha256: str, desc: TableDescription) -> str:
    return "tb-" + hashlib.sha256(f"{sha256}|{desc.part}|{desc.first_line}|{desc.kind}".encode()).hexdigest()[:12]


def _centre(box: tuple[float, float, float, float]) -> float:
    return (box[0] + box[2]) / 2


def _placed(line: Line, centres: list[float] | None, n: int) -> tuple[list[int | None], str]:
    """For each cell of the line, the 1-based column it stands under; a reason when they cannot be placed."""
    cells = line.cells
    on_page = all(c.box is not None for c in cells)
    if len(cells) == n or not on_page:
        # a sheet's or a Word table's cells keep their columns; a short sheet row only lacks its trailing empty cells
        return list(range(1, len(cells) + 1)), "" if len(cells) <= n else f"{len(cells)} cells, {n} expected"
    if centres is None:
        return list(range(1, len(cells) + 1)), (f"{len(cells)} cells, {n} expected, and no line of the table has every "
                                                "cell to place them by")
    if len(cells) > n:
        return list(range(1, len(cells) + 1)), f"{len(cells)} cells, {n} expected"
    placed: list[int | None] = []
    for cell in cells:
        x = _centre(cell.box)  # type: ignore[arg-type]
        placed.append(min(range(n), key=lambda i: abs(centres[i] - x)) + 1)
    if len(set(placed)) != len(placed) or placed != sorted(placed):
        return placed, "two cells fall under one column"
    return placed, ""


def _header_cells(desc: TableDescription, by_number: dict[int, Line], centres: list[float] | None, n: int) -> dict[int, list[str]]:
    """The header texts above each column: by position on a sheet or in a Word table; on a page, each header cell under
    the data column it stands over (a header written on a line of its own, as a lone "5" above a block, still counts)."""
    out: dict[int, list[str]] = {}
    for k in desc.header_lines:
        line = by_number.get(k)
        if line is None:
            continue
        if centres is None or any(c.box is None for c in line.cells):
            for i, cell in enumerate(line.cells, start=1):
                out.setdefault(i, []).append(cell.text)
            continue
        spacing = min((b - a for a, b in pairwise(centres) if b > a), default=50.0)
        for cell in line.cells:
            x = _centre(cell.box)  # type: ignore[arg-type]
            i = min(range(n), key=lambda j: abs(centres[j] - x))
            if abs(centres[i] - x) <= spacing / 2 + 1:
                out.setdefault(i + 1, []).append(cell.text)
    return out


# what a table description read, and what a fact's check gave, by their whole input (the description or the fact, the
# file, and the document's stamp: phase 3, never redo; a room's rebuild read every table and checked every fact again)
_READ, _CHECKED = Memo(128), Memo(4096)        # a read table can be large (every cell with its place): fewer kept


def read_table(desc: TableDescription, doc: SourceDocument, *, file: str, sha256: str) -> ReadTable:
    """Every cell the description names, line by line, each with its place (once per input, `_READ`)."""
    return _READ.get((desc.model_dump_json(), file, sha256, document_stamp(doc)),
                     lambda: _read_table(desc, doc, file=file, sha256=sha256))


def _read_table(desc: TableDescription, doc: SourceDocument, *, file: str, sha256: str) -> ReadTable:
    tid = table_id(sha256, desc)
    part = parts_by_name(doc).get(desc.part)
    if part is None:
        return ReadTable(id=tid, description=desc, sha256=sha256, problems=(
            Problem(code="PART_NOT_FOUND", severity="error", message=f"{file} has no part {desc.part}"),))
    if (quality := part_quality(doc).get(desc.part)) is not None and quality.grade == "unreadable":
        # its reading is not trusted (plan 2026-11-28 R2): no value is read from it; a person reads the page
        return ReadTable(id=tid, description=desc, sha256=sha256, problems=(
            Problem(code="PART_UNREADABLE", severity="warning", message=(
                f"the table on {desc.part} of {file}: the page could not be read reliably ({quality.why}), so no value "
                "is read from it; read it on the page and enter its values")),))
    by_number = {line.number: line for line in part.lines}
    # a line holds as many cells as the widest header line or the furthest column described (a column may be left
    # undescribed: a ratio the client computed, a remark)
    n = max([c.index for c in desc.columns] + [len(by_number[k].cells) for k in desc.header_lines if k in by_number] or [0])
    summary_of = {line: name for name, line in desc.summary_lines.items()}
    wanted = [k for k in range(desc.first_line, desc.last_line + 1) if k not in desc.skip_lines]
    wanted += [k for k in summary_of if k not in wanted]
    problems: list[Problem] = []
    missing_set, blq_set = token_sets(desc)
    both = missing_set & blq_set
    if both:
        # "BLQ" listed as a missing sample too made every value below the LLOQ a missing sample (Nemotron on the
        # synthetic delivery, 2026-11-22): the subject sets and the AUC set changed
        problems.append(Problem(code="TOKEN_BOTH_MISSING_AND_BLQ", severity="error", message=(
            f"{', '.join(sorted(both))}: listed both as a missing sample and as below the LLOQ; a value is one or the "
            "other (below the LLOQ is a measurement, a missing sample is none)")))
    if desc.kind == "concentrations":
        problems += _legend_problems(missing_set, blq_set, part)
    if desc.last_line < desc.first_line or not n:
        problems.append(Problem(code="EMPTY_RANGE", severity="error",
                                message=f"the table on {desc.part} of {file} names no lines or no columns"))
    # where the columns stand on a page: the median centre of each position over the lines with every cell
    full = [by_number[k] for k in wanted if k in by_number and len(by_number[k].cells) == n
            and all(c.box is not None for c in by_number[k].cells)]
    centres = ([statistics.median(_centre(line.cells[i].box) for line in full) for i in range(n)]  # type: ignore[arg-type]
               if full and part.page is not None else None)
    # a column whose header is a time holds the values measured then: it is a value column with that time, never a
    # "time" column (a new delivery, 2026-11-24: twelve concentration columns given role "time" read no concentration).
    # An "actual_time" column with a time is the actual sampling time of the sample taken at that nominal time: a sheet
    # of actual times laid out like the concentrations (T36: project 1's "Actual times" sheet was never read)
    timed = [c.index for c in desc.columns if c.role == "time" and c.time is not None]
    if timed:
        problems.append(Problem(code="TIME_ROLE_WITH_A_TIME", severity="error", message=(
            f"column{'s' if len(timed) > 1 else ''} {', '.join(map(str, timed))}: a time is written above "
            f"{'them' if len(timed) > 1 else 'it'}, so {'they hold' if len(timed) > 1 else 'it holds'} the values measured "
            "then: give role value (with that time). Role time is for a column whose cells are times")))
    if desc.kind in ("concentrations", "dissolution") and not any(
            c.role == "value" or (desc.kind == "concentrations" and c.role == "actual_time" and c.time is not None)
            for c in desc.columns):
        problems.append(Problem(code="NO_VALUE_COLUMN", severity="error", message=(
            f"the {desc.kind} table names no value column: say which columns hold the measured values (role value)")))
    # a time the description gives a column must be written in that column's own header cells (code does not take the
    # agent's word, and a description shifted by one column is caught here)
    above = _header_cells(desc, by_number, centres, n)
    for spec in desc.columns:
        if spec.time is None:
            continue
        if not desc.header_lines:
            problems.append(Problem(code="TIME_NOT_CHECKED", message=(
                f"column {spec.index}: no header lines are named, so its time {spec.time:g} is not checked")))
        elif spec.time not in {x for text in above.get(spec.index, ()) for x in numbers_in(text)} and not (
                spec.time == 0 and any(_PREDOSE.search(text) for text in above.get(spec.index, ()))):
            problems.append(Problem(code="TIME_NOT_IN_HEADER", severity="error", message=(
                f"column {spec.index}: the time {spec.time:g} is not written above it "
                f"(header lines {', '.join(map(str, desc.header_lines))})")))
    rows: list[ReadRow] = []
    for k in sorted(set(wanted)):
        line = by_number.get(k)
        if line is None:
            problems.append(Problem(code="LINE_NOT_FOUND", severity="error", message=f"{desc.part} of {file} has no line {k}"))
            continue
        if not any(c.text.strip() for c in line.cells):
            continue
        placed, why = _placed(line, centres, n)
        chip_base = {"file": file, "sha256": sha256, "part": desc.part, "line": k}
        if why:
            problems.append(Problem(code="LINE_NOT_PLACED", severity="error", message=f"line {k}: {why}; it is left out",
                                    where=Chip(**chip_base, text=line.text)))
            continue
        at = {col: cell for col, cell in zip(placed, line.cells, strict=True) if col is not None}
        cells = []
        for spec in desc.columns:
            cell = at.get(spec.index)
            text = cell.text if cell is not None else ""
            chip = Chip(**chip_base, cell=spec.index, text=text, box=cell.box if cell is not None else None,
                        ref=cell.ref if cell is not None else "")
            # the column's header: the agent's label, else what the file writes above it ("Day" over a period column)
            label = spec.label or " ".join(above.get(spec.index, ())).strip()
            cells.append(ReadCell(role=spec.role, text=text, chip=chip, label=label, unit=spec.unit, time=spec.time,
                                  group=spec.group))
        rows.append(ReadRow(line=k, cells=tuple(cells), summary=summary_of.get(k, "")))
    ids = ("subject", "period", "treatment", "sequence", "batch", "medium", "arm", "group", "visit")
    mark = uses_decimal_comma(c.text for r in rows for c in r.cells if c.role not in ids)
    if mark is None:
        problems.append(Problem(code="DECIMAL_MARK_MIXED", severity="error", message=(
            f"the table on {desc.part} of {file} writes numbers with a decimal point and with a decimal comma: its "
            "comma numbers are left unread")))
    problems += _actual_times_checked(desc, rows, decimal_comma=bool(mark))
    return ReadTable(id=tid, description=desc, sha256=sha256, rows=tuple(rows), problems=tuple(problems),
                     decimal_comma=bool(mark))


def _actual_times_checked(desc: TableDescription, rows: Sequence[ReadRow], *, decimal_comma: bool) -> list[Problem]:
    """An "actual_time" column with a nominal time holds the actual times of that sample, so most of its cells lie near
    the time (within half of it, or one time unit): concentrations given the role are refused, as twelve concentration
    columns given role "time" were (2026-11-24), and never read as times (T36)."""
    out = []
    for spec in desc.columns:
        if spec.role != "actual_time" or spec.time is None or spec.time <= 0:
            continue
        texts = [c.text.strip() for r in rows if not r.summary for c in r.cells
                 if c.role == "actual_time" and c.time == spec.time and c.text.strip()]
        numbers = [parse_number(t, decimal_comma=decimal_comma) for t in texts]
        far = sum(1 for x in numbers if x is None or abs(x - spec.time) > max(0.5 * spec.time, 1.0))
        if texts and 2 * far > len(texts):
            out.append(Problem(code="ACTUAL_TIME_NOT_A_TIME", severity="error", message=(
                f"column {spec.index}: given role actual_time at {spec.time:g} {desc.time_unit or ''}, but {far} of its "
                f"{len(texts)} cells are not times near {spec.time:g}: a column of measured values gets role value "
                "(with its time)")))
    return out


def _value_in_quote(value: str, quote: str) -> bool:
    """The value is written in its quote: as whole words (so "10" is not found in "100 mg"), or, for a value written
    with other spacing or punctuation, every one of its numbers is one of the quote's numbers."""
    want, text = unmarked(value), unmarked(quote)
    if want and re.search(r"(?<![\w.])" + re.escape(want) + r"(?![\w])", text):
        return True
    numbers = numbers_in(value)
    in_quote = numbers_in(quote)
    return bool(numbers) and all(x in in_quote for x in numbers)


value_in_quote = _value_in_quote    # the slot agents' check of a value against its quote (T14)

_SUBJECT_LISTS = ("study.completed_subjects", "study.statistical_set", "study.excluded_subjects")
COUNT_FIELDS: tuple[str, ...] = ("study.n_planned", "study.n_dosed", "study.n_completed")
_ROLE_WORDS = ("reference", "test", "reformulat", "original", "innovator", "generic", "brand", "rld", "listed drug")


def _treatment_code_problem(fact: Fact) -> str:
    """A treatment code's meaning must say what the code is, and a product named for it must be named in the quote
    (Nemotron on the synthetic delivery, 2026-11-22: code A "meaning" A, its product claimed from a data row)."""
    meaning, code = unmarked(fact.value), unmarked(fact.subject)
    if not re.search(r"[a-z]{3,}", re.sub(r"\b" + re.escape(code) + r"\b", "", meaning) if code else meaning):
        return "a treatment code's value must say what the code is (e.g. 'reference product'), not repeat the code"
    if "|" in fact.value:
        return "a treatment code's value is what the documents say the code is, not a line of a table"
    if fact.product.strip():
        quote = unmarked(fact.quote)
        name = unmarked(fact.product)
        if name not in quote and not any(w in quote for w in _ROLE_WORDS):
            return f"the quote does not name the product {fact.product!r} or its role for this code"
    return ""


_DATA_CELL = re.compile(r"^(?:[<>≤≥]?\s*[-+]?\d[\d.,]*\s*%?|\.|-|—|na|n/a|nd|ns|blq|bql|)$", re.IGNORECASE)
_MASS = re.compile(r"(?<![a-z])(mg|g|µg|μg|ug|mcg|ng)(?![a-z])", re.IGNORECASE)


def _data_row(quote: str) -> bool:
    """A quote that is a line of a data table (five cells or more, most of them numbers or blanks), not a statement:
    an agent quoted a subject's concentration row to say the subject was excluded (2026-11-22)."""
    cells = [c.strip() for c in quote.split("|")]
    return len(cells) >= 5 and sum(bool(_DATA_CELL.match(c)) for c in cells) >= 0.6 * len(cells)


def check_fact(fact: Fact, doc: SourceDocument, *, file: str, sha256: str) -> CheckedFact:
    """The fact with its place, when its quote is in the file and its value in the quote; refused otherwise (once per
    input, `_CHECKED`)."""
    return _CHECKED.get((fact.model_dump_json(), file, sha256, document_stamp(doc)),
                        lambda: _check_fact(fact, doc, file=file, sha256=sha256))


def _check_fact(fact: Fact, doc: SourceDocument, *, file: str, sha256: str) -> CheckedFact:
    if not fact.value.strip():
        return CheckedFact(fact=fact, ok=False, problem="the fact has no value")
    if _data_row(fact.quote):
        return CheckedFact(fact=fact, ok=False, problem=(
            "the quote is a line of a data table: a table's values are read from its description (describe the table), "
            "and a fact quotes what a document states"))
    if fact.field == "study.treatment_code" and (why := _treatment_code_problem(fact)):
        return CheckedFact(fact=fact, ok=False, problem=why)
    if fact.field in _SUBJECT_LISTS and re.fullmatch(r"(?i)\s*\d+\s*(?:subjects?|patients?|volunteers?|participants?)\s*\.?\s*",
                                                     fact.value):
        # "18 subjects" as the client's statistical set made an empty set that overrode the PK file's (2026-11-24)
        return CheckedFact(fact=fact, ok=False, problem=(
            "a set lists its subjects (e.g. '101, 102, 105' or '01-003 to 01-012'); a count goes in study.n_completed or "
            "study.n_dosed"))
    if fact.field in ("study.dose", "product.strength") and not _MASS.search(f"{fact.value} {fact.unit}"):
        # "single oral dose of 1 tablet" gave a dose of 1 beside "1 x 90 mg" (Nemotron on the sample delivery)
        return CheckedFact(fact=fact, ok=False, problem=(
            "a dose or strength is a mass (mg): a count of tablets alone is not one; give it with the strength, e.g. "
            "1 x 90 mg"))
    found = find_quote(doc, fact.quote)
    if found is None:
        return CheckedFact(fact=fact, ok=False, problem=f"the quote is not in {file}")
    if not _value_in_quote(fact.value, fact.quote):
        return CheckedFact(fact=fact, ok=False, problem=f"the value {fact.value!r} is not in its quote")
    part, line = found
    if (quality := part_quality(doc).get(part)) is not None and quality.grade == "unreadable":
        return CheckedFact(fact=fact, ok=False, problem=(
            f"the quote is on {part} of {file}, which could not be read reliably ({quality.why}): read it on the page"))
    if fact.field in COUNT_FIELDS and (count := count_in(fact.value))[0] is None:
        # no one whole number: the text is kept and flagged (assemble), and no number is guessed from it
        return CheckedFact(fact=fact, ok=True, number=None,
                           chip=Chip(file=file, sha256=sha256, part=part, line=line, text=fact.quote.strip()))
    if fact.field in COUNT_FIELDS and count[0] is not None:
        # a count is its one whole number; the rest of the phrase is its note (the quote is the source, unchanged)
        rest, given = count[1], fact.note.strip()
        note = given if not rest or rest.lower() in given.lower() else f"{rest}; {given}" if given else rest
        return CheckedFact(fact=fact.model_copy(update={"note": note}), ok=True, number=float(count[0]),
                           chip=Chip(file=file, sha256=sha256, part=part, line=line, text=fact.quote.strip()))
    return CheckedFact(fact=fact, ok=True, number=number_of(fact.value, fact.unit),
                       chip=Chip(file=file, sha256=sha256, part=part, line=line, text=fact.quote.strip()))


_BOUND = re.compile(r"^\s*(?:[<>≤≥]|(?:more|greater|less|fewer)\s+than\b|above\b|below\b|up\s+to\b|at\s+least\b|"
                    r"at\s+most\b|not\s+less\s+than\b|not\s+more\s+than\b|nlt\b|nmt\b)", re.IGNORECASE)


def is_bound(value: str) -> bool:
    """A value written as a bound ("> 20 mg/mL", "less than 0.1", "NLT 85 %"): a limit, not the value."""
    return bool(_BOUND.match(unicodedata.normalize("NFKC", value)))


def number_of(value: str, unit: str = "") -> float | None:
    """The one number a value holds: "90" -> 90; "2 x 50 mg" -> 100; "240±2 mL" -> 240; "0.00 / 0.50 / …", "18-44",
    "2,5" and "0,058 mg/mL" -> None (several numbers, or a decimal comma, which is not guessed: "0,058" was read as 58,
    a thousands group, on a new delivery, 2026-11-24); "> 20 mg/mL" -> None (a bound, not the value: `is_bound`)."""
    if is_bound(value):
        return None
    text = unicodedata.normalize("NFKC", value)
    if re.search(r"(?<![\d,.])(?:0,\d+|\d+,(?:\d{1,2}|\d{4,}))(?![\d,.])", text):
        return None   # a decimal comma ("2,5 mg", "0,058 mg/mL") is not guessed
    # a tolerance or spread written after the value ("240±2 mL", "30 +/- 6") is not the value
    text = re.sub(r"\s*(?:±|\+/-|\+-)\s*\d+(?:\.\d+)?", "", text)
    times = re.fullmatch(r"\s*(\d+)\s*[x×]\s*(\d+(?:\.\d+)?)\s*(\S+)?\s*", text)
    if times:   # "2 x 50 mg": two units of 50 mg
        return float(times.group(1)) * float(times.group(2))
    numbers = numbers_in(text)
    if len(numbers) == 1:
        return numbers[0]
    if unit.strip():
        hits = re.findall(r"(\d+(?:\.\d+)?)\s*" + re.escape(unit.strip()) + r"\b", text)
        if len(hits) == 1:
            return float(hits[0])
    return None



_COUNT_NUMBER = re.compile(r"(?<![\w.])[-−]?\d{1,3}(?:,\d{3})+(?:\.\d+)?|(?<![\w.])[-−]?\d+(?:\.\d+)?")


# a count's number written as a bound or an estimate, the words before it ("no more than 24", "approximately 24",
# "~24", "a maximum of 24") or after it ("24 or more", "24 (max)", "24+"). The count's own check: `_BOUND`, which every
# other value's `number_of` reads, is left as it is
_ROUGH_BEFORE = re.compile(r"(?i)(?:[~≈]|\b(?:approx(?:imately|\.)?|about|around|roughly|nearly|almost|circa|ca\.|some|"
                           r"up\s+to|no\s+(?:more|fewer|less)\s+than|(?:more|fewer|less|greater)\s+than|at\s+(?:least|most)|"
                           r"max(?:imum)?|min(?:imum)?|over|under|above|below)(?:\s+of)?)\s*[:=]?\s*$")
_ROUGH_AFTER = re.compile(r"(?i)\s*(?:\+|or\s+(?:more|fewer|less|so|greater|above|below|over|under)\b|"
                          r"\(?\s*(?:max(?:imum)?|min(?:imum)?|approx(?:imately|\.)?|at\s+(?:most|least))(?:\b|\.))")


def count_in(value: str) -> tuple[int | None, str]:
    """A count and the rest of its phrase, when the value holds exactly one number, that number is whole and it is not
    a bound: "24 healthy subjects" -> (24, "healthy subjects"); "24 (twelve per sequence)" -> (24, "twelve per
    sequence"); "Twenty-four (24)" -> (24, "Twenty-four"). "24 (12 per sequence)", "at least 24", "approximately 24",
    "24 or more", "24 (max)", "twenty-four" and "24.5" -> (None, ""): a person reads them."""
    text = unicodedata.normalize("NFKC", value)
    if is_bound(text) or len(numbers_in(text)) != 1:
        return None, ""
    hit = _COUNT_NUMBER.search(text)
    number = float(hit.group(0).replace("−", "-").replace(",", ""))                       # type: ignore[union-attr]
    if number != int(number) or number < 0:
        return None, ""
    if _ROUGH_BEFORE.search(text[:hit.start()]) or _ROUGH_AFTER.match(text[hit.end():]):   # type: ignore[union-attr]
        return None, ""
    # the number's own brackets, emptied, are not left in the note ("Twenty-four (24)" -> "Twenty-four")
    rest = re.sub(r"\(\s*\)|\[\s*\]", " ", f"{text[:hit.start()]} {text[hit.end():]}")    # type: ignore[union-attr]
    rest = " ".join(rest.split()).strip(" .,;:=-–—")
    if len(rest) > 1 and rest[0] in "([" and rest[-1] == {"(": ")", "[": "]"}[rest[0]] and not re.search(r"[()\[\]]", rest[1:-1]):
        rest = rest[1:-1].strip(" .,;:=-–—")
    return int(number), rest


_SPELLED = "one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty"
# a number of subjects: "4 subjects", "1 subject", "two healthy male volunteers", "4 pts", "Two (2) subjects"; the words
# between are not "and", "or" or "-" ("3 and subject 7" is two subjects)
_WORDED_COUNT = re.compile(rf"(?i)\s*(\d+|{_SPELLED})(?:\s*\(\s*\d+\s*\))?\s+(?:(?!(?:and|or)\b)[a-z][a-z-]*\s+){{0,2}}"
                           r"(?:subjects?|volunteers?|patients?|participants?|pts?)\b")


# the end of a sentence or clause: "." or ";" before a new sentence or the end, never after an abbreviation ("Subject no.
# 7", "Subj. 7", "approx. 2 h"), so the sentence of an event keeps its subject (T36)
SENTENCE_END = re.compile(r"(?<!\bno)(?<!\bNo)(?<!\bsubj)(?<!\bSubj)(?<!\bpt)(?<!\bPt)(?<!approx)(?<!\bca)(?<!\bvs)"
                          r"(?<!\be\.g)(?<!\bi\.e)[.;](?=\s+[A-Z(\d]|\s*$)")


def worded_as_count(value: str) -> bool:
    """The value states a number of subjects instead of naming them: "4 subjects withdrawn", "1 subject withdrawn",
    "two healthy male volunteers", "4 pts withdrawn", "Two (2) subjects"; "Subject 4 withdrawn" and "4 (AE)" name one."""
    return bool(_WORDED_COUNT.match(unicodedata.normalize("NFKC", value)))


def worded_count(value: str) -> int | None:
    """The number of subjects a value worded as a count states: "4 subjects withdrawn" -> 4, "two healthy volunteers"
    -> 2, "Two (2) subjects" -> 2; None when it is not worded as a count (`worded_as_count`)."""
    m = _WORDED_COUNT.match(unicodedata.normalize("NFKC", value))
    if not m:
        return None
    word = m.group(1).lower()
    return int(word) if word.isdigit() else _SPELLED.split("|").index(word) + 1


def counts_subjects(text: str, n: int) -> bool:
    """The text words the number `n` as a number of subjects somewhere ("Two (2) subjects withdrew", "vomiting in 2
    subjects"), not only as a subject ("Subject 2 withdrew", "Subjects withdrawn: 2 (vomiting)")."""
    words = _SPELLED.split("|")
    spelled = rf"|\b{words[n - 1]}\b" if 1 <= n <= len(words) else ""
    text = unicodedata.normalize("NFKC", text)
    return any(worded_count(text[hit.start():]) == n
               for hit in re.finditer(rf"(?i)(?<![\w.])0*{n}(?!\w|\.\d){spelled}", text))
