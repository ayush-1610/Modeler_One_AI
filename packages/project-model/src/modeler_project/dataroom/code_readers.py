"""Code readers (spec 2026-12-10 §5.4 step 1, plan 2026-12-11 §T76): what code can read reliably is read by code, so it
repeats exactly. T66's run missed project 1's "PK population | 22 subjects …" and the salt's molecular weight; both are
code-readable.

What code reads:
- **Label | value rows** of PDF and Word tables and sheets, and "Label: value" lines, matched against a checklist
  item's `labels`: the value as written, with the lines a wrapped cell continues on (on a PDF page, a line in the
  value's column just below; in a Word paragraph, its own soft-wrapped lines; in a text file, a bracket left open or a
  word broken by a hyphen).
- **Molecular weights** (`mw_pairs`), in rows labelled as one: each number with its unit as written (g/mol, Da), or
  the unit the label states ("Molecular weight (g/mol)"), and whose weight it is, the salt's or the free base's, by the
  words written with it ("165.62 g/mol (hydrochloride); 129.16 g/mol (free base)", also when the word wraps).
- **Number + unit** for any other `number_unit` item: a value that is one number and its unit, nothing else.

Rules:
- Only items with `code_reads` are answered (`read_by_code`); each fact has `how="code"`.
- **The same checks as the reader's facts.** Every code fact passes `extract.check_fact` unchanged: a fact the check
  refuses (a set that is only a count, "22 subjects") is not given, and its item is the reader's to ask (T77). Code
  facts get no exemption, so a fact means the same whoever read it.
- **Whole or not at all.** Code answers an item only when it reads every statement of it the file makes: a row it
  finds but cannot read whole (two value cells, a label with no value, a value that may go on, a page not read well, a
  molecular weight whose form or unit is not written, one stated elsewhere in running text) leaves the whole item to the
  reader, never a part of it answered.
- Only parts graded good (`part_quality`) are read: an OCR page's digits are the reader's and a person's.
- Context-free, as a frozen reading is (T73): no path, no project; the same document gives the same facts.

`base_salt_pairs` is the slot agents' pairing of molecular weights for a salt's dose (T14), moved here from
`modeler_agents.slots.compound` unchanged, so one rule pairs what the agents read and what code reads (spec §5.6).
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict

from modeler_intake.room import Line, LineCell, Part, document_parts, part_quality
from modeler_intake.room_specs import Fact
from modeler_intake.source_model import SourceDocument
from modeler_project.dataroom.dosecard import SALT_WORDS
from modeler_project.dataroom.extract import check_fact
from modeler_project.dataroom.file_readings import Position, ReadFact
from modeler_project.dataroom.reading_checklists import ChecklistItem
from modeler_project.identity import base_of, counterions_named, salt_mw_of

MW_FIELD = "substance.mw"
# the labels a molecular weight's row is written under when an item names none (set 0.1's, and two more words for it)
MW_LABELS = ("Molecular weight", "Molecular formula and weight", "MW", "Relative molecular mass", "Molecular mass",
             "Molar mass")

# a wrapped PDF cell's lines start where its first line does and follow it closely (project 1: 1.5 points apart, rows
# 2 points apart, a footer 25 points and more below)
_COLUMN_TOLERANCE = 2.0          # points: a continued line starts within this of the value's left edge
_LINE_GAP = 1.0                  # line heights: a continued line starts within this below the line above

_NUMBER = re.compile(r"(?<![\w.,−-])\d+(?:\.\d+)?(?![\w]|[.,]\d)")
_MW_UNIT = re.compile(r"\s*(g\s*/\s*mol\b|g\s*[·.⋅]?\s*mol\s*(?:-1|−1|⁻¹)|(?i:daltons?)\b|Da\b)")
_BRACKET = re.compile(r"\s*\(([^()]*)\)")
_BASE = re.compile(r"(?i)\bfree\s+(?:base|acid)\b|\bbase\b")     # the base's words, as the dose card reads a form
# a molecular weight's words and a number after them in the same sentence ("The molecular weight (hydrochloride):
# 165.62", "M.W. 165.62", "Mol. weight 165.62")
_MW_MENTION = re.compile(r"(?i:molecular\s+weight|molecular\s+mass|molar\s+mass|\bmol(?:ecular|\.)?\s*w(?:eigh)?t\b|"
                         r"\bm\.\s*w\.)[^;]{0,40}?\d|\bMW\b[^;]{0,20}?\d")
_LABEL_LINE = re.compile(r"^\s*[A-Za-z][\w ()/,%.'-]{0,60}:\s")    # a line that starts "Something:"
_FORM_WORDS = 6                  # a form is a few words ("as the hydrochloride salt"); more is a sentence, not read


class MwPair(BaseModel):
    """One molecular weight a file states with its form: the value and unit as written, whose it is (the salt's or the
    free base's), the salt's counterion words as written ("hydrochloride"; "" for the base), the quote and its place.
    A salt's and its base's (`base_salt_pairs`) make the pair the dose's factor is taken from."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    value: float
    unit: str
    form: Literal["salt", "base"]
    salt: str
    quote: str
    position: Position


# --- rows ------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class _Row:
    """A row a label of an item starts: its lines (the label's and those its value continues on), the value as written
    (lines joined by a space), where each line starts in it, and whether code can read it whole (else `why`)."""

    part: str
    lines: tuple[Line, ...]
    label_unit: str
    value: str
    starts: tuple[tuple[int, int], ...]       # (offset in `value`, line number)
    cell: str
    why: str = ""

    @property
    def quote(self) -> str:
        return " ".join(ln.text for ln in self.lines)

    def line_at(self, offset: int) -> int:
        return next(n for at, n in reversed(self.starts) if at <= offset)


def _label_pattern(labels: Sequence[str]) -> str:
    words = sorted({re.sub(r"\s+", " ", w.strip()) for w in labels if w.strip()}, key=len, reverse=True)
    return "|".join(r"\s+".join(re.escape(w) for w in label.split(" ")) for label in words)


def _cells(line: Line) -> list[LineCell]:
    return [c for c in line.cells if c.text.strip()]


def _left(cell: LineCell) -> float | None:
    return cell.box[0] if cell.box else None


def _open(text: str) -> bool:
    """A value that visibly goes on: a bracket left open, or a word broken by a hyphen at its end."""
    return text.count("(") > text.count(")") or bool(re.search(r"[A-Za-z]-$", text.rstrip()))


def _ended(text: str) -> bool:
    """A value that ends a sentence ("22 subjects."): a line after it starts another."""
    return text.rstrip().endswith((".", "!", "?"))


def _page_follows(prev: Line, line: Line, left: float) -> bool:
    """A page line that continues a cell starting at `left`: one cell, flush with it, just below the line above."""
    cells = _cells(line)
    if len(cells) != 1 or cells[0].box is None:
        return False
    above = [c.box for c in prev.cells if c.box]
    if not above:
        return False
    bottom, height = max(b[3] for b in above), max(b[3] - b[1] for b in above)
    return abs(cells[0].box[0] - left) <= _COLUMN_TOLERANCE and cells[0].box[1] - bottom <= _LINE_GAP * height


def _furniture(text: str) -> str:
    """A line as a page's header or footer repeats it on every page ("Page 1 of 3" and "Page 2 of 3" alike)."""
    return re.sub(r"\d+", "#", re.sub(r"\s+", " ", text)).strip()


def _continued(part: Part, at: int, *, value_cell: LineCell, one_cell: bool, plain_text: bool, value: str,
               next_page: bool = False, furniture: frozenset[str] = frozenset()) -> tuple[list[Line], str]:
    """The lines after `part.lines[at]` its value goes on to, and why it cannot be read whole ("" when it can).
    `next_page`: a page follows this one; `furniture`: the lines (`_furniture`) the document's pages repeat."""
    more: list[Line] = []
    prev = part.lines[at]
    left = _left(value_cell)
    for line in part.lines[at + 1:]:
        cells = _cells(line)
        if left is not None:                                    # a PDF page: the cell's column and the lines' spacing
            follows = _page_follows(prev, line, left)
            if one_cell and not _open(value):
                # a "Label: value" line: a line below it in the same block goes on with it, or starts the next label
                if follows and not _ended(value) and not _LABEL_LINE.match(line.text):
                    return more, "the value may go on to the next line"
                break
        elif plain_text:                                        # a text file: each line is its own paragraph
            if not _open(value):
                next_para = len(cells) == 1 and cells[0].ref == f"para{_para(prev) + 1}"
                if next_para and not _ended(value) and not _LABEL_LINE.match(line.text):
                    return more, "the value may go on to the next line"
                break
            follows = len(cells) == 1
        else:                                                   # a Word paragraph's own lines; a table cell is whole
            follows = len(cells) == 1 and bool(value_cell.ref.startswith("para")) and cells[0].ref == value_cell.ref
        if not follows:
            break
        more.append(line)
        value = f"{value} {cells[0].text.strip()}"
        prev = line
    if _open(value):
        return more, "the value's bracket or broken word does not close"
    rest = part.lines[at + 1 + len(more):]
    if left is not None and next_page and not _ended(value) and all(_furniture(ln.text) in furniture for ln in rest):
        # the page's last row: its cell may go on at the top of the next page, which code does not join
        return more, "the value may go on to the next page"
    return more, ""


def _para(line: Line) -> int:
    ref = line.cells[0].ref if line.cells else ""
    return int(ref[4:]) if ref.startswith("para") and ref[4:].isdigit() else -1


def _rows(doc: SourceDocument, labels: Sequence[str]) -> list[_Row]:
    """Every row in the document that one of the labels starts, in the document's order."""
    pattern = _label_pattern(labels)
    if not pattern:
        return []
    whole = re.compile(rf"(?i)^\s*(?:{pattern})\s*(?:\((?P<unit>[^()]*)\))?\s*:?\s*$")
    inline = re.compile(rf"(?i)^\s*(?:{pattern})\s*(?:\((?P<unit>[^()]*)\))?\s*:\s*(?P<value>\S.*)$")
    quality = part_quality(doc)
    plain_text = doc.format in ("text", "markdown")
    parts = document_parts(doc)
    pages = [p for p in parts if p.page is not None]
    seen_on: dict[str, int] = {}
    for p in pages:
        for text in {_furniture(ln.text) for ln in p.lines}:
            seen_on[text] = seen_on.get(text, 0) + 1
    furniture = frozenset(t for t, n in seen_on.items() if n > 1)
    rows: list[_Row] = []
    for part in parts:
        not_good = quality.get(part.name)
        next_page = part.page is not None and any(p.page is not None and p.page > part.page for p in pages)
        for at, line in enumerate(part.lines):
            cells = _cells(line)
            if not cells:
                continue
            if m := whole.match(cells[0].text):
                if len(cells) != 2:
                    why = "the label has no value beside it" if len(cells) == 1 else "the row has more than one value"
                    rows.append(_Row(part.name, (line,), m.group("unit") or "", "", ((0, line.number),), "", why))
                    continue
                cell, value, one_cell = cells[1], cells[1].text.strip(), False
            elif len(cells) == 1 and (m := inline.match(cells[0].text)):
                cell, value, one_cell = cells[0], m.group("value").strip(), True
            else:
                continue
            more, why = _continued(part, at, value_cell=cell, one_cell=one_cell, plain_text=plain_text, value=value,
                                   next_page=next_page, furniture=furniture)
            starts = [(0, line.number)]
            for ln in more:
                starts.append((len(value) + 1, ln.number))
                value = f"{value} {_cells(ln)[0].text.strip()}"
            if not_good is not None and not_good.grade != "good":
                why = f"{part.name} is not read well ({not_good.why})"
            rows.append(_Row(part.name, (line, *more), m.group("unit") or "", value, tuple(starts), cell.ref, why))
    return rows


# --- molecular weights -----------------------------------------------------------------------------------------------


def _form_words(text: str) -> str:
    """A form's words as written: a word broken at a line's end joined again ("hydro- chloride"), brackets and the
    punctuation around them taken off, spaces made single."""
    text = re.sub(r"(?<=[A-Za-z])-\s+(?=[a-z])", "", text)
    return re.sub(r"\s+", " ", re.sub(r"[()\[\]]", " ", text)).strip(" ,;:.")


def _form(words: str) -> Literal["salt", "base"] | None:
    """Whose molecular weight the words say it is: the free base's ("free base", "base", "free acid") or a salt's (a
    counterion, "salt", a hydrate: the dose card's words); None when they say neither or both."""
    base, salt = bool(_BASE.search(words)), bool(SALT_WORDS.search(words))
    return "base" if base and not salt else "salt" if salt and not base else None


def _counterion(words: str) -> str:
    """The salt's counterion words as written ("hydrochloride", "HCl", "hydrochloride monohydrate"), without "salt"."""
    return " ".join(w for w in re.findall(r"[^\s,;:]+", words) if SALT_WORDS.search(w) and w.lower() != "salt")


def _row_mws(row: _Row) -> list[tuple[MwPair, str, str]] | None:
    """Each molecular weight of a row as (pair, the number as written, its form's words), or None when one cannot be
    read whole: a number with no unit, a form not written beside it, words that are more than a form."""
    label_unit = row.label_unit.strip() if _MW_UNIT.fullmatch(row.label_unit.strip()) else ""
    out: list[tuple[MwPair, str, str]] = []
    start = 0
    for segment in re.split(r"(;)", row.value):
        if segment == ";":
            start += 1
            continue
        numbers = list(_NUMBER.finditer(segment))
        if not numbers:
            if segment.strip(" ."):
                return None                     # words with no number between two weights: not read here
            start += len(segment)
            continue
        found = []
        for i, n in enumerate(numbers):
            unit = _MW_UNIT.match(segment, n.end())
            if unit is None and not label_unit:
                return None                     # no unit is written for it, and none is invented
            end = unit.end() if unit else n.end()
            bracket = _BRACKET.match(segment, end)
            found.append((n, unit.group(1) if unit else label_unit, end, bracket))
        if len(found) == 1:
            n, unit, end, _bracket = found[0]
            first = len(segment) - len(segment.lstrip())
            words = (segment[first:n.start()] + " " + segment[end:]).strip()
            span = (first, len(segment.rstrip()))
            spans = [(n, unit, words, span)]
        elif all(b is not None for *_x, b in found):
            # several weights in one segment, each with its form in brackets right after it
            spans = [(n, unit, b.group(1), (n.start(), b.end())) for n, unit, _end, b in found]  # type: ignore[union-attr]
        else:
            return None
        for n, unit, words, (a, b) in spans:
            form_words = _form_words(words)
            form = _form(form_words)
            if form is None or len(form_words.split()) > _FORM_WORDS:
                return None
            pair = MwPair(value=float(n.group()), unit=unit, form=form,
                          salt=_counterion(form_words) if form == "salt" else "",
                          quote=segment[a:b].strip(), position=Position(part=row.part, line=row.line_at(start + n.start()),
                                                                     cell=row.cell))
            out.append((pair, n.group(), form_words))
        start += len(segment)
    return out or None


def _mws(doc: SourceDocument, labels: Sequence[str]) -> list[tuple[MwPair, str, str]]:
    """Every molecular weight the document states, read whole, each distinct one once; [] when one is not read whole."""
    rows = _rows(doc, labels)
    out: list[tuple[MwPair, str, str]] = []
    for row in rows:
        got = None if row.why else _row_mws(row)
        if got is None:
            return []
        out += got
    # a molecular weight stated anywhere else (running text, another table) is one code did not read
    taken = {(row.part, ln.number) for row in rows for ln in row.lines}
    for part in document_parts(doc):
        rest = " ".join(ln.text for ln in part.lines if (part.name, ln.number) not in taken)
        if _MW_MENTION.search(rest) or any(_MW_UNIT.match(rest, n.end()) for n in _NUMBER.finditer(rest)):
            return []
    seen: dict[tuple[float, str, str, str], tuple[MwPair, str, str]] = {}
    for m in out:
        seen.setdefault((m[0].value, m[0].unit, m[0].form, m[0].salt), m)
    return list(seen.values())


def mw_pairs(doc: SourceDocument, *, labels: Sequence[str] = MW_LABELS) -> tuple[MwPair, ...]:
    """The molecular weights the document states in rows under these labels, each with its form, in the document's
    order, each distinct one once; () when code cannot read every one of them whole (the reader reads them)."""
    return tuple(m for m, _written, _words in _mws(doc, labels))


def base_mw(salt_mw: float, salt: str) -> tuple[float, str] | None:
    """The free base's molecular weight from the salt's and its counterion words (`identity.base_of`), rounded to the
    salt's decimals (at least two), with the arithmetic in words; None when code cannot read the counterion (T14)."""
    got = base_of(salt_mw, salt)
    if got is None:
        return None
    return round(got[0], max(2, _decimals(salt_mw))), got[1]


def _decimals(value: float) -> int:
    text = f"{value:g}"
    return len(text.split(".", 1)[1]) if "." in text and "e" not in text else 0


def base_salt_pairs(mws: Sequence[MwPair], salt: str) -> tuple[tuple[float, float], ...]:
    """The (MW base, MW salt) pairs the molecular weights give for the dose's salt: a stated base and a stated salt MW
    (as the dose card pairs them), else a salt MW with its computed base, else a base MW with the dose's counterions
    added (the slot agents' rule, T14)."""
    want = counterions_named(salt)
    salts = [m for m in mws if m.form == "salt" and want is not None and counterions_named(m.salt) == want]
    bases = [m.value for m in mws if m.form == "base"]
    if salts and bases:
        pairs = [(b, m.value) for b in bases for m in salts]
    elif salts:
        pairs = [(got[0], m.value) for m in salts if (got := base_mw(m.value, m.salt)) is not None]
    else:
        pairs = [(b, round(s, max(2, _decimals(b)))) for b in bases if (s := salt_mw_of(b, salt)) is not None]
    return tuple(dict.fromkeys(pairs))


# --- the items -------------------------------------------------------------------------------------------------------


_NUMBER_UNIT = re.compile(r"^\s*([-−]?\d+(?:\.\d+)?)\s*([A-Za-zµμ%°][\w/%·.*^−-]{0,15})?\s*$")   # "6.2 h", "35 %"


def _item_facts(doc: SourceDocument, item: ChecklistItem) -> list[ReadFact]:
    """The item's facts as code reads them, or [] when code does not read the item whole."""
    def fact(value: str, quote: str, position: Position, *, unit: str = "", note: str = "") -> ReadFact:
        return ReadFact(fact=Fact(field=item.field, value=value, unit=unit, quote=quote, part=position.part, note=note),
                        how="code", item=item.id, position=position)

    if item.field == MW_FIELD:
        return [fact(written, m.quote, m.position, unit=m.unit, note=words)
                for m, written, words in _mws(doc, item.labels or MW_LABELS)]
    if item.form == "table":
        return []
    rows = _rows(doc, item.labels)
    if any(row.why or not row.value for row in rows):
        return []
    facts: list[ReadFact] = []
    for row in rows:
        position = Position(part=row.part, line=row.lines[0].number, cell=row.cell)
        if item.form == "number_unit":
            m = _NUMBER_UNIT.match(row.value)
            if m is None:
                return []                       # not one number and its unit: the reader's
            facts.append(fact(m.group(1), row.quote, position, unit=m.group(2) or row.label_unit.strip()))
        elif item.form == "subjects" and not re.search(r"\d", row.value):
            return []                           # no count, no subject number ("Not applicable", a definition): the reader's
        else:
            facts.append(fact(row.value, row.quote, position))
    seen: dict[tuple[str, str, str], ReadFact] = {}
    for f in facts:
        seen.setdefault((f.fact.value, f.fact.unit, f.fact.note), f)
    return list(seen.values())


def read_by_code(doc: SourceDocument, items: Sequence[ChecklistItem]) -> tuple[ReadFact, ...]:
    """The facts code reads for the items it may read (`code_reads`), each `how="code"`, in the items' order: an item
    is answered whole, every one of its facts passing `check_fact`, or not at all (it is the reader's to ask)."""
    out: list[ReadFact] = []
    for item in items:
        if not item.code_reads:
            continue
        facts = _item_facts(doc, item)
        if facts and all(check_fact(f.fact, doc, file=doc.name, sha256=doc.file_sha256).ok for f in facts):
            out += facts
    return tuple(out)
