"""A client file's document type(s), by code (plan 2026-12-11 T74, spec §5.2): the reading checklist is chosen per type.

No AI and no question: A7's triage is not used, because it depends on the question and a file's reading must not.

The first of these that answers names the document's own type:
1. an e-mail, by its extension;
2. a paper, by an abstract and a DOI on its first page;
3. its title: the first line at the top of its first part that begins with a type's title words;
4. the words of the file's name;
5. the role `modeler_intake.source.roles` gave it. A data file: a concentration listing, or the one kind all its tables
   have (several, when every table's kind is known). A text document: only when the role's line is a heading with the role's own words (a role guessed from what the
   document holds, or from a sentence that mentions another document, types nothing).
A text document also takes the type of every appendix a heading names ("Appendix 16.1.1: Clinical Study Protocol"),
after its own. Nothing found: ("other",), and the reader names the type (T77).
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import PurePosixPath
from typing import Literal

from pydantic import BaseModel, ConfigDict

from modeler_intake.fields import DocumentRole, TableKind
from modeler_intake.room import Part, document_parts
from modeler_intake.source_model import SourceDocument

DocType = Literal["csr_synopsis", "csr", "protocol_synopsis", "protocol", "bioanalytical_report",
                  "drug_substance_summary", "drug_product_composition", "certificate_of_analysis", "dissolution_report",
                  "nca_output", "concentration_listing", "demographics_listing", "label", "literature", "proposal",
                  "cover_email", "other"]

TITLE_LINES = 12        # the lines at the top of the first part searched for the title
HEADING_CHARS = 120     # a longer line is running text, not a heading


class DocTypes(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    types: tuple[DocType, ...]      # the document's own type first, then its appendices'
    by_code: bool                   # False: code found nothing, the types are ("other",)
    evidence: str                   # what decided it, for a person


def _patterns(*pairs: tuple[DocType, str]) -> tuple[tuple[DocType, re.Pattern[str]], ...]:
    return tuple((doc_type, re.compile(f"(?i)(?:{pattern})")) for doc_type, pattern in pairs)


# What a title of each type begins with; `\s*` because OCR drops spaces. A synopsis comes before its full document.
_TITLES = _patterns(
    ("csr_synopsis", (r"(?:(?:clinical\s*)?study\s*report|csr)[\s:(–—-]*synopsis|"
                      r"synopsis\s*of\s*(?:the\s*)?(?:clinical\s*)?study\s*report")),
    ("protocol_synopsis", (r"(?:(?:clinical|study|trial)\s*)*protocol[\s:(–—-]*synopsis|"
                           r"synopsis\s*of\s*(?:the\s*)?(?:(?:clinical|study)\s*)*protocol")),
    ("csr", r"clinical\s*study\s*report|(?:final\s*)?study\s*report\b|csr\b"),
    ("protocol", r"clinical\s*(?:(?:study|trial)\s*)?protocol\b|(?:study|trial)\s*protocol\b|protocol\s*and\s*(?:protocol\s*)?amendments"),
    ("bioanalytical_report",
     r"bioanalytical\s*(?:(?:study|method)\s*)?(?:validation\s*)?(?:report|summary)|method\s*validation\s*report"),
    ("drug_substance_summary", r"drug\s*substance\s*(?:(?:and|&)\s*(?:cmc|drug\s*product)\s*)?(?:summary|information)"),
    ("drug_product_composition",
     (r"qualitative\s*and\s*quantitative\s*composition|(?:drug\s*product|formulation|tablet)\s*composition|"
      r"composition\s*of\s*the\s*(?:drug\s*product|tablets?|formulation)")),
    ("certificate_of_analysis", r"certificate\s*of\s*analysis"),
    ("dissolution_report",      # not "dissolution of …": a slide's bullet and a sentence begin so too
     r"comparative\s*(?:in[\s-]*vitro\s*)?dissolution|dissolution\s*(?:(?:study|test(?:ing)?)\s*)?report"),
    ("nca_output", r"(?:phoenix\s*)?nca\s*(?:output|results)"),
    ("concentration_listing",
     (r"listing\s*[\d.]*\s*(?:individual\s*)?(?:(?:plasma|serum|blood|urine)\s*)?concentrations|"
      r"individual\s*(?:plasma|serum|blood|urine)\s*concentrations")),
    ("demographics_listing", r"listing\s*[\d.]*\s*(?:of\s*)?(?:subject\s*)?demograph|(?:subject\s*)?demographics?\s*listing"),
    ("label",
     (r"(?:highlights\s*of\s*)?prescribing\s*information|summary\s*of\s*product\s*characteristics|"
      r"package\s*(?:leaflet|insert)")),
    ("proposal", r"(?:technical|study|project|research|modell?ing)\s*(?:proposal|request)\b|request\s*for\s*proposal"),
    ("cover_email", r"cover\s*(?:e[\s-]*mail|letter)\b"),
)
# Words anywhere in a file's name ("_" and "-" read as spaces); the first that matches names the type.
_NAMES = _patterns(
    ("csr_synopsis", r"\b(?:csr|study report) synopsis\b"),
    ("protocol_synopsis", r"\bprotocol synopsis\b"),
    ("proposal", r"\bproposal\b|\btechnical request\b"),
    ("cover_email", r"\bcover (?:e ?mail|letter)\b"),
    ("bioanalytical_report", r"\bbioanalytical\b|\bmethod validation\b"),
    ("certificate_of_analysis", r"\bcoa\b|\bcertificate of analysis\b"),
    ("dissolution_report", r"\bdissolution\b"),
    ("drug_substance_summary", r"\bdrug substance\b"),
    ("drug_product_composition", r"\bcomposition\b"),
    ("nca_output", r"\bnca\b|\bpk parameters\b"),
    ("demographics_listing", r"\bdemographics?\b"),
    ("concentration_listing", r"\bconcentrations?\b"),
    ("label", r"\bprescribing information\b|\bsmpc\b|\bpackage insert\b"),     # not "label": "open label" is a design
    ("csr", r"\bcsr\b|\bclinical study report\b"),
    ("protocol", r"\bprotocol\b"),
)
_EMAIL_SUFFIXES = (".eml", ".msg")
_FIGURE_NAME = re.compile(r"(?i)^fig(?:ure)?\b")     # a plot is none of these documents, whatever it plots
_STUDY_CODE = re.compile(r"^(?=[A-Z0-9-]*\d)[A-Z0-9]+(?:-[A-Z0-9]+)+\s*[:|–-]?\s*")     # "HGL-MET-101 Clinical Study Report"
_APPENDIX = re.compile(r"(?i)^(?:appendix|annex|attachment)\s+[A-Z0-9][\w.]*\s*[:.–—-]?\s*")
_REFERENCE = re.compile(r"(?i)\s*(?:number\b|no\b\.?|id\b|code\b|#)")   # "Study Protocol Number: X" is no title
_BARE_PROTOCOL = re.compile(r"(?i)protocol\s*")            # an appendix headed so; "Protocol Deviations" is not it
_LEADERS = re.compile(r"\.{4,}|…")              # a table of contents' line
_ABSTRACT = re.compile(r"(?i)^abstract\s*(?:[:.—-]|$)")
_DOI = re.compile(r"(?i)(?:\bdoi\s*:\s*|doi\.org/)10\.\d{4,}/")

_DATA_FORMATS = ("xlsx", "xlsm", "xls", "csv", "tsv", "numbers", "sas")
_TYPE_OF_KIND: dict[TableKind, DocType] = {"pk_individual": "concentration_listing", "pk_parameters": "nca_output",
                                           "demographics": "demographics_listing", "dissolution": "dissolution_report"}
# a text document's role -> its types and the words its deciding line must hold. A "synopsis" that names neither a
# report nor a protocol takes both checklists.
_TYPE_OF_ROLE: dict[DocumentRole, tuple[tuple[DocType, ...], re.Pattern[str]]] = {
    role: (types, re.compile(f"(?i){words}")) for role, types, words in (
        ("study_report", ("csr",), r"study\s*report"),
        ("synopsis", ("csr_synopsis", "protocol_synopsis"), r"synopsis"),
        ("certificate_of_analysis", ("certificate_of_analysis",), r"certificate\s*of\s*analysis"),
        ("bioanalytical_report", ("bioanalytical_report",), r"bioanalytical|method\s*validation"),
        ("dissolution_report", ("dissolution_report",), r"dissolution"),
        ("product_information", ("label",),
         r"product\s*(?:information|characteristics)|prescribing\s*information|package\s*(?:leaflet|insert)"),
    )}


def doc_types(doc: SourceDocument, *, name: str) -> DocTypes:
    """The document's type(s) (see the module docstring). `name` is the file's own name: its extension and words."""
    parts = document_parts(doc)
    own, evidence = _own_types(doc, parts, name)
    appendices = [] if doc.format in _DATA_FORMATS else list(_appendices(parts))
    types = tuple(dict.fromkeys([*own, *(t for t, _line in appendices)]))
    if not types:
        return DocTypes(types=("other",), by_code=False, evidence="no title, file name or role names a type")
    return DocTypes(types=types, by_code=True,
                    evidence="; ".join([*([evidence] if evidence else []), *(f"appendix: {line}" for _t, line in appendices)]))


def _own_types(doc: SourceDocument, parts: list[Part], name: str) -> tuple[tuple[DocType, ...], str]:
    suffix = PurePosixPath(name).suffix.lower()
    if suffix in _EMAIL_SUFFIXES:
        return ("cover_email",), f"an e-mail ({suffix})"
    first = _lines(parts[0]) if parts else []
    if any(_ABSTRACT.match(line) for line in first) and any(_DOI.search(line) for line in first):
        return ("literature",), "an abstract and a DOI on the first page"
    for line, joined in _headings(first[:TITLE_LINES]):
        doc_type = _title_type(joined)
        if doc_type and not (doc.format in _DATA_FORMATS and doc_type in ("csr", "protocol")):    # a column's header
            return (doc_type,), f"title: {line}"
    words = re.sub(r"[_\-\s]+", " ", PurePosixPath(name).stem)
    for doc_type, pattern in () if _FIGURE_NAME.match(words) else _NAMES:
        if found := pattern.search(words):
            return (doc_type,), f"file name: {found.group(0)}"
    return _by_role(doc)


def _by_role(doc: SourceDocument) -> tuple[tuple[DocType, ...], str]:
    if doc.format in _DATA_FORMATS:
        if doc.role == "concentration_listing":
            return ("concentration_listing",), f"role concentration_listing: {doc.role_evidence}"
        kinds = list(dict.fromkeys(r.table_kind for r in doc.regions if r.kind == "table" and r.table_kind != "not_data"))
        if kinds and all(k in _TYPE_OF_KIND for k in kinds):      # one unknown table, and the tables do not say
            return tuple(_TYPE_OF_KIND[k] for k in kinds), f"table kinds: {', '.join(kinds)}"
        return (), ""
    if doc.role not in _TYPE_OF_ROLE:
        return (), ""
    types, words = _TYPE_OF_ROLE[doc.role]
    line = doc.role_evidence.partition(": ")[2]            # the evidence is "<locator>: <the line>"
    if len(line) > HEADING_CHARS or line.endswith(".") or not words.search(line):
        return (), ""
    return types, f"role {doc.role}: {line}"


def _lines(part: Part) -> list[str]:
    return [text for line in part.lines if (text := " ".join(c.text for c in line.cells if c.text).strip())]


def _headings(lines: list[str]) -> Iterator[tuple[str, str]]:
    """(line, the line with the next) of each line short enough to be a heading: a title may break over two lines."""
    for line, after in zip(lines, [*lines[1:], ""], strict=False):
        if len(line) <= HEADING_CHARS and not _LEADERS.search(line):
            yield line, f"{line} {after}"


def _title_type(text: str) -> DocType | None:
    text = _STUDY_CODE.sub("", text, count=1)
    return next((doc_type for doc_type, pattern in _TITLES
                 if (found := pattern.match(text)) and not _REFERENCE.match(text, found.end())), None)


def _appendices(parts: list[Part]) -> Iterator[tuple[DocType, str]]:
    """(type, heading) of each appendix heading that begins, after its number, with a type's title words."""
    for part in parts:
        for line, joined in _headings(_lines(part)):
            if not (label := _APPENDIX.match(joined)):
                continue
            if doc_type := _title_type(joined[label.end():]):
                yield doc_type, line
            elif _BARE_PROTOCOL.fullmatch(line[label.end():]):
                yield "protocol", line
