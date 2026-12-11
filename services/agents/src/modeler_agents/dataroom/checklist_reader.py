"""The checklist reader (spec 2026-12-10 §5.4; plan 2026-12-11 §T77 and §T78): one file read against the checklists of
its document types, so every item ends in a stated outcome in one run, and a fact the model missed or misread once does
not pass unseen.

    read_file(model, doc, sha256, checklists=checklists(), by="agent:reader", log_step=log, ocr=True,
              second=None) -> FileReading

1. **Its types.** By code (`doc_types`); only a file code types `("other",)` is the model's to type (`classify`).
2. **Code first.** The items code may read (`code_readers.read_by_code`, T76) are answered by code, whole or not at all,
   and never asked.
3. **Explicit asks.** Every other item is asked, the items of one `group` in one conversation, with the tools over the
   one file (outline, read lines, search). Each item is answered by its values (value, unit, quote, part), by a table's
   description (a `table` item), or `not_in_file` with the parts searched.
4. **Code checks every answer** (`extract.check_fact`, `extract.read_table`; a searched part must be a part of the file).
   A refused answer is asked once more with its problem; refused again, the item is `unreadable` with the problem as
   its reason. A value found and refused, then said not to be in the file, is `unreadable` too: absence is not taken
   after a value was seen (a set given only as a count, "22 subjects", is never dropped silently). An item is read whole
   or not at all: one refused value leaves none of its values.
5. **Unreadable, never absent.** A file with no part that could be read (a scan no OCR read, or read into noise) is not
   sent to the model: each item is `unreadable`. An item not found in a file some of whose parts were not read well is
   `unreadable` too, never `not_in_file`: it may stand where the reading failed (Review focus 5).
6. **A second reading of the required items** (`second_reading`, T78): every required item the model read or did not
   find is asked again in a conversation of its own, by a second model when one is set, the items in reverse order
   and asked in other words (the checklist's own description is kept: it is owner-approved content). The two must
   agree (`file_readings.same_value`). Agreeing, the first reading's values are kept; both not in the file, it is not
   in the file. Otherwise the item is `readings_disagree` with every value either reading gave and none of them a fact:
   a value one reading found and the other did not is a disagreement, never read and never absent. An item code read
   is not asked again (code reads the same every time), nor an item already unreadable (it is a person's). Code that
   reads two values for one item it cannot tell apart (two analysis sets, "PK population" and "Per-protocol set") is a
   disagreement too.
7. **The open pass** (`open_pass`, T78): A8's task with no question, triage, product or path: every other fact and
   table of the file, told what was read already. Its facts are read "open" and checked by code like any other (a
   refused one asked once more, then not kept). One whose field a checklist item asks, and that the readings of that
   item did not give, makes the item `readings_disagree` (or stays with an unreadable item): the open pass never adds a
   value to an item behind its readings' back.
8. **No context.** The prompts carry no question card, triage, product or path: the file is `this-file`, and the
   instructions and tools are the same for every file and every group. What is sent is pinned to `READ_PROMPT_VERSION`
   (`prompt_sha256`), part of the frozen reading's key.

`check_tables` (plan T79, T80) is A9's check of a reading's tables, made once as the reading is made, before it is
frozen: each table's description as code reads it is shown to A9 (a second opinion: another model than the reader's when
the chain has one), and the tables it finds a problem with are put back to the reader once, with A9's words
(`submit_tables`). What A9 found, and whether the reader described the table again, is recorded in the reading
(`FileReading.check`). A frozen reading is never checked again.

`read_additional` (plan T80, spec §5.3) reads only the items a checklist gained since a reading was frozen, by steps
2-6, and returns that reading with them added.

A model that cannot answer pauses the run (`RunPaused`, as A8's steps do): nothing of the file is returned, so nothing
partial is frozen. An open pass the model ends without any answer in its form raises `NotAnswered` (plan T79): a
reading with no open pass would freeze "nothing else in the file" that nobody found, so the file is left unread and read
again by the next run.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Any, get_args

from pydantic import BaseModel, ConfigDict, Field, ValidationError, create_model

from modeler_agents.dataroom.run import SECOND, unavailable
from modeler_agents.llm import ChatModel, LoopOutcome, Tool, run_tool_loop
from modeler_agents.usage_report import spent_usd
from modeler_intake.room import LINES_VERSION, Part, document_parts, part_quality, readable_parts, searchable_lines, unmarked
from modeler_intake.room_specs import FIELDS, ROLES, Fact, TableDescription
from modeler_intake.source_model import SourceDocument
from modeler_project.dataroom import reading_checklists
from modeler_project.dataroom.clinical import colliding_samples
from modeler_project.dataroom.code_readers import read_by_code
from modeler_project.dataroom.doc_types import DocType, doc_types
from modeler_project.dataroom.extract import check_fact, read_table
from modeler_project.dataroom.file_readings import (
    FileReading,
    ItemState,
    ItemStatus,
    Position,
    ReaderIdentity,
    ReadFact,
    ReadHow,
    ReadingCheck,
    TableFinding,
    reader_version,
    same_value,
)
from modeler_project.dataroom.reading_checklists import ChecklistItem, ChecklistSet

# The version of everything the reader sends a model: its instructions, its tools, how it writes the file's block and
# the items. A change to any of them is a new version (the frozen reading's key holds it); `prompt_sha256` is pinned to
# it by test_dataroom_checklist_reader.py. read-2 (T78): the second reading's asks and the open pass. read-3 (T80): A9's
# check of the tables and the reader's one re-ask.
READ_PROMPT_VERSION = "read-3"

FILE = "this-file"         # what the prompts and tools call the one file: never its path or its name
MAX_LINES = 120            # lines one read returns
SHOWN_CHARS = 14000        # a file whose lines fit is shown whole up front (about 3,500 tokens); else its outline
MAX_TURNS = 14             # one group's conversation
SECOND_TURNS = 28          # the second reading's one conversation, over every required item of the file
CLASSIFY_TURNS = 6
AGENT = "A8"               # the run's extraction agent (`run.RUN_STAGES`), whose model reads: a pause names it
CHECKER = "A9"             # the agent whose model checks the tables as a reading is made (T80): a pause names it

_DOC_TYPES: tuple[DocType, ...] = get_args(DocType)
# what each document type is, said to the model that types a file code could not (`classify`)
_TYPE_WORDS: dict[DocType, str] = {
    "csr_synopsis": "the synopsis of a clinical study report",
    "csr": "a clinical study report",
    "protocol_synopsis": "the synopsis of a clinical study protocol",
    "protocol": "a clinical study protocol",
    "bioanalytical_report": "a bioanalytical report: the validation of a method, or the analysis of a study's samples",
    "drug_substance_summary": "a summary of the drug substance (CMC 3.2.S): its identity and physical-chemical properties",
    "drug_product_composition": "the qualitative and quantitative composition of a drug product (Q1/Q2)",
    "certificate_of_analysis": "a certificate of analysis of a product or substance batch",
    "dissolution_report": "a dissolution study or comparison report",
    "nca_output": "the output of a non-compartmental PK analysis",
    "concentration_listing": "a listing of individual concentrations by subject and time",
    "demographics_listing": "a listing of each subject's demographics",
    "label": "a label: prescribing information, an SmPC or a package leaflet",
    "literature": "a published paper",
    "proposal": "a proposal or technical request for modelling work",
    "cover_email": "a cover e-mail or letter",
    "other": "none of these",
}
if set(_TYPE_WORDS) != set(_DOC_TYPES):
    raise RuntimeError("every document type is described to the model that types a file (_TYPE_WORDS)")
_FORM_WORDS = {"number_unit": "a number and its unit", "subjects": "subject numbers", "text": "words as written",
               "table": "a table"}

_ABOUT_FILE = """The file is called this-file. It has been read for you into numbered parts (p<page> for a PDF page,
sheet:<name> for a sheet or a delimited export, body for Word and text files) of numbered lines; the cells of a line are
separated by " | ". Scanned pages were read by OCR and may hold reading errors; a page that could not be read is not
shown."""

READ_SYSTEM = f"""You read one file of a client's delivery for a PBPK/PBBM modelling team (PK-Sim, the Open Systems
Pharmacology suite). {_ABOUT_FILE}

You are given a list of items. Answer every one of them, each in one of three ways:
- values: every value the file gives for the item, each as written. value: the number or the words exactly as written;
  unit: its unit as written, apart from the value; quote: the verbatim text the value stands in (one to three lines,
  copied exactly); part: where the quote is. subject: what the value is about, as written (a subject number, a
  treatment code, a batch, a study), when the file gives the item for several. note: what the file writes with the
  value that the item asks for (a reason, a form, a period), as written.
- tables: for an item answered by a table, its description: kind (the item's), part, header lines, first and last data
  line, the lines inside it that are not data, the client's own summary lines (mean, SD), and for each cell position its
  role (the roles are listed with the item). One description per page a table covers. Concentrations: the time unit
  and the concentration unit as written; zero_means_blq when the file writes values below the LLOQ as 0; a marker is
  either below the LLOQ (BLQ, <LLOQ) or a missing sample (".", NS), never both.
- not_in_file: true, with searched: the parts you looked in, when the file does not give the item.

Rules that always hold:
- Never guess, never compute, never convert. A value is what the file writes; what the file does not write is not in
  the file.
- Code checks every answer: the quote must be in the file and the value in its quote, a table's lines must hold what
  its description says, a searched part must be one of the file's.
- Use the tools to look; answer only by calling submit_items, with every item in one call when you can. If it answers
  with problems, fix those items and submit them again. When it answers "saved", reply with the single word DONE."""

CLASSIFY_SYSTEM = f"""You say what kind of document one file of a client's delivery is, for a PBPK/PBBM modelling team.
{_ABOUT_FILE}

Answer by calling submit_types with its document types: its own type first, then the type of each document it holds as
an appendix. The types:
""" + "\n".join(f"- {t}: {words}" for t, words in _TYPE_WORDS.items()) + """
Say other when no type fits; never guess. Use the tools to look. When submit_types answers "saved", reply with the
single word DONE."""

# The open pass (T78): A8's task (`stages.EXTRACT_SYSTEM`) with no question, triage, product, checklist or path. The
# vocabulary is the room's whole (`stages.extract_vocabulary` with no topic), the same for every file.
_OPEN_VOCABULARY = ("Table kinds (kind: the roles of its columns):\n"
                    + "\n".join(f"   {kind}: {', '.join(roles)}" for kind, roles in ROLES.items())
                    + "\nFact fields:\n" + "\n".join(f"   {name}: {words}" for name, words in FIELDS.items()))

OPEN_SYSTEM = f"""You read one file of a client's delivery for a PBPK/PBBM modelling team (PK-Sim, the Open Systems
Pharmacology suite). {_ABOUT_FILE}

The file has been read already against a list of items; what that reading found is given with the file. Your job: find
everything else in the file of PK or biopharmaceutical relevance, and answer with:
1. table descriptions: kind, part, header lines, first and last data line, summary lines (the client's mean or RSD
   rows), and for each cell position its role. A column whose header is a time gets "time" (as the header writes it);
   side-by-side blocks (a batch, a product) get "group" as written. One description per page a table covers. The
   table kinds and the roles of their columns are listed below.
   Concentrations: each value cell gets role "value" and its time; give the time unit and the concentration unit as
   written; zero_means_blq when the file writes values below the LLOQ as 0. A table of actual sampling times laid out
   like the concentrations (a column per nominal time) is kind concentrations too, each time cell role "actual_time"
   with its nominal time. A marker is either below the LLOQ (BLQ, <LLOQ) or a missing sample (".", NS), never both. A
   table's shared values (medium, pH, volume, rpm, apparatus, study) go in constants only as the file writes them, and
   each is also a fact.
2. facts, each in one of the fact fields listed below (a new dotted name only when none fits). value: the number or the
   words exactly as written; unit: its unit as written, apart from the value; quote: the verbatim text the value stands
   in (one to three lines, copied exactly); part: where the quote is. subject: what the fact is about, as written (a
   study number, a treatment code, a batch). One fact per treatment code (subject = the code; value = what the file
   says it is, e.g. "Refamide 100 mg (reference product)"). Each batch or lot the file links to a product is a fact
   product.batch (value = the batch, subject = the product as written). Subject lists (completed, excluded) hold the
   numbers only; the reason goes in note.
Give nothing the earlier reading found again. When the file holds nothing more, submit an empty answer.

Rules that always hold:
- Never guess, never compute, never convert. A value is what the file writes; what the file does not write is not in
  the file.
- Code checks every answer: the quote must be in the file and the value in its quote, a table's lines must hold what
  its description says.
- Use the tools to look; answer only by calling submit_open, with everything in one call when you can. If it answers
  with problems, fix those and submit them again. When it answers "saved", reply with the single word DONE.

{_OPEN_VOCABULARY}"""

# A9's check (T79, T80): `stages.CHECK_SYSTEM`'s task for one reading's tables, the file named this-file.
CHECK_SYSTEM = """You check how the tables of one file of a client's delivery were described, for a PBPK/PBBM modelling
team (PK-Sim, the Open Systems Pharmacology suite). The file is called this-file.

You get its table descriptions, each with the header lines and the first data lines as code read them. Each data line is
shown as its cells separated by " ; ", each cell as role@time[group]=text: the role the description gave the column, the
time written above it (if any), its side-by-side group (if any), then the cell's text as the file writes it. That is
code's display, not the file's layout: never report the separators or the role names as a fault of the file. Say for each
table whether the roles fit the headers (a time under the right column, the treatment code not taken for the period, a
study day or visit not left as a mere group, a batch block not shifted by one cell, below-LLOQ markers not counted as
missing samples). Answer with submit_review: one item per table, ok true or false, and the issue in one sentence a
correction can act on. When it answers "saved", reply with the single word DONE."""

# The reader's one re-ask: the tables A9 found a problem with, as described, with A9's words.
REASK_SYSTEM = f"""You read one file of a client's delivery for a PBPK/PBBM modelling team (PK-Sim, the Open Systems
Pharmacology suite). {_ABOUT_FILE}

You described some of its tables, and a second reader found a problem with each of the tables below. Look at the file
again (use the tools) and give each table's description as it should be, in the same form, or give it again unchanged
when it is right after all: you do not have to agree. Answer only by calling submit_tables, with every table in one call
when you can; each table by its number. Code checks every description: a table's lines must hold what it says. If it
answers with problems, fix those and submit them again. When it answers "saved", reply with the single word DONE.

Table kinds (kind: the roles of its columns):
""" + "\n".join(f"   {kind}: {', '.join(roles)}" for kind, roles in ROLES.items())

_CHECK_HEAD = "File: {file}\n\n"
_CHECK_TABLE = "Table {n} ({kind}, {part}, lines {first}\u2013{last}):\n{head}\n{rows}"
_REASK_HEAD = "Tables of {file} that a second reader found a problem with:\n"
_REASK_TABLE = "Table {n}, as you described it:\n{description}\nThe second reader: {issue}"
CHECK_TURNS = 4

_FILE_HEAD = "{file}: {parts}{withheld}."
_SHOWN = " Its lines:\n{lines}\n\n"
_OUTLINED = " It is too long to show here; its outline (read its parts with the tools):\n{outline}\n\n"
_ITEMS_HEAD = "Read these items of {file}, and answer every one of them:\n"
_ITEM = "- {id} ({what}): {description}{labels}"
_TABLE_WHAT = "a table of kind {kind}; the roles of its columns: {roles}"
_LABELS = " Often written as: {labels}."
# the second reading's asks (T78): the same items in other words, in reverse order; the checklist's description is kept
SECOND_HEAD = "Find each of these items in {file} and answer every one of them (they are listed in no particular order):\n"
_SECOND_ITEM = "- {id} ({what}): what does {file} write for it? {labels}What is meant: {description}"
_SECOND_LABELS = "A file may call it {labels}. "
# the open pass's task, after the file's block: what was read already
_OPEN_HEAD = "What the earlier reading of {file} found:\n"
_KNOWN_FACT = "- {field}: {value} ({place})"
_KNOWN_TABLE = "- a table of kind {kind}: {part}, lines {first}-{last}"
_NOTHING_KNOWN = "(nothing)"
_OPEN_TASK = "\n\nFind everything else of PK or biopharmaceutical relevance in {file}."


# --- what the reader gives -------------------------------------------------------------------------------------------


class ItemsRead(BaseModel):
    """What the asks gave: the facts of the items read, every asked item's outcome (in the items' order), the tables of
    the `table` items read, and what it took (model calls, their cost, the models that answered)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    facts: tuple[ReadFact, ...]
    statuses: tuple[ItemStatus, ...]
    calls: int = Field(ge=0)
    cost_usd: float = Field(ge=0)
    tables: tuple[TableDescription, ...] = ()
    models: tuple[str, ...] = ()


class OpenRead(BaseModel):
    """What the open pass gave beyond what was read already: its facts (read "open", no item) and tables, and what it
    took (model calls, their cost, the models that answered)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    facts: tuple[ReadFact, ...]
    tables: tuple[TableDescription, ...]
    calls: int = Field(ge=0)
    cost_usd: float = Field(ge=0)
    models: tuple[str, ...] = ()


# --- the answers' forms ----------------------------------------------------------------------------------------------


class _Form(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _Value(_Form):
    value: str = Field(description="the value exactly as written")
    unit: str = Field(default="", description="its unit as written, apart from the value")
    quote: str = Field(description="the verbatim text the value stands in (one to three lines)")
    part: str = Field(default="", description="where the quote is: p<page>, sheet:<name> or body")
    subject: str = Field(default="", description="what the value is about, as written, when the file gives it for several")
    note: str = Field(default="", description="what the file writes with it that the item asks for, as written")


# a table's description as `TableDescription`, without its file (the reader's tables name none)
_TableAnswer = create_model("TableAnswer", __config__=ConfigDict(extra="forbid"),
                            **{k: (f.annotation, f) for k, f in TableDescription.model_fields.items() if k != "file"})


class _ItemAnswer(_Form):
    item: str = Field(description="the item's id")
    values: list[_Value] = Field(default_factory=list, description="every value the file gives for it")
    tables: list[_TableAnswer] = Field(default_factory=list,          # type: ignore[valid-type]
                                       description="for an item answered by a table: its description")
    not_in_file: bool = Field(default=False, description="true when the file does not give it")
    searched: list[str] = Field(default_factory=list, description="when not_in_file: the parts you looked in")


class _Answers(_Form):
    answers: list[_ItemAnswer]


class _Types(_Form):
    types: list[str] = Field(description="the document's own type first, then its appendices' types")


class _OpenFact(_Value):
    field: str = Field(description="one of the fact fields, or a new dotted name when none fits")


class _OpenAnswer(_Form):
    facts: list[_OpenFact] = Field(default_factory=list, description="the file's other facts, each with its quote")
    tables: list[_TableAnswer] = Field(default_factory=list,          # type: ignore[valid-type]
                                       description="the file's other tables, each by its description")


class _Verdict(_Form):
    table: int = Field(description="the table's number, as shown")
    ok: bool = Field(description="true when the roles fit the headers")
    issue: str = Field(default="", description="when not ok: the issue in one sentence a correction can act on")


class _Verdicts(_Form):
    tables: list[_Verdict]


_Redone = create_model("Redone", __config__=ConfigDict(extra="forbid"),
                       table=(int, Field(description="the table's number, as given")),
                       **{k: (f.annotation, f) for k, f in TableDescription.model_fields.items() if k != "file"})


class _Redoing(_Form):
    tables: list[_Redone]          # type: ignore[valid-type]


# --- the one file's tools --------------------------------------------------------------------------------------------

_STRING = {"type": "string"}
_TOOL_SPECS: dict[str, tuple[str, dict[str, Any]]] = {
    "outline": ("The parts of this-file, each with its number of lines and its first lines.",
                {"type": "object", "properties": {"file": _STRING}}),
    "read_lines": (f"Numbered lines of one part of this-file (at most {MAX_LINES} per call).",
                   {"type": "object", "properties": {"file": _STRING, "part": _STRING, "first": {"type": "integer"},
                                                     "last": {"type": "integer"}}, "required": ["part"]}),
    "search": ("Lines of this-file containing a text (case and spacing ignored).",
               {"type": "object", "properties": {"text": _STRING, "file": _STRING}, "required": ["text"]}),
}
_SUBMITS: dict[str, tuple[str, type[BaseModel]]] = {
    "submit_items": ("Your answer for the items: for each, its values, its table, or not_in_file with the parts searched.",
                     _Answers),
    "submit_types": ("The document types of this-file: its own first, then its appendices'.", _Types),
    "submit_open": ("Your answer: the other facts and tables of this-file, each checked by code.", _OpenAnswer),
    "submit_review": ("Your review: one item per table, ok or not, and the issue.", _Verdicts),
    "submit_tables": ("The description of each table you were asked about, as it should be.", _Redoing),
}


def _outline(parts: Sequence[Part], preview: int = 3) -> str:
    return "\n".join(f"{p.name}: {len(p.lines)} lines · {' / '.join(ln.text[:90] for ln in p.lines[:preview])}"
                     for p in parts) or "(nothing read)"


def _file_tools(doc: SourceDocument) -> list[Tool]:
    """outline, read_lines and search over the one file's readable parts (`stages._doc_tools`' shapes): the file is
    `this-file`, and a `file` argument may name only it."""
    parts = {p.name: p for p in readable_parts(doc)}

    def one(file: str) -> None:
        if file not in ("", FILE):
            raise KeyError(f"there is one file, {FILE}")

    def outline(file: str = FILE) -> str:
        one(file)
        return _outline(list(parts.values()))

    def read_lines(part: str, first: int = 1, last: int = 60, file: str = FILE) -> str:
        one(file)
        if part not in parts:
            if (q := part_quality(doc).get(part)) is not None and q.grade == "unreadable":
                raise KeyError(f"{part} of {FILE} could not be read reliably ({q.why}): a person reads it")
            raise KeyError(f"{FILE} has no part {part!r}; it has {', '.join(list(parts)[:40])}")
        lines = [ln for ln in parts[part].lines if int(first) <= ln.number <= int(last)][:MAX_LINES]
        return "\n".join(f"{part} L{ln.number}: {ln.text}" for ln in lines) or "(no lines there)"

    def search(text: str, file: str = FILE) -> str:
        one(file)
        want = unmarked(text)
        hits = [f"{FILE} · {part} L{number}: {line[:200]}" for part, number, line, normal in searchable_lines(doc)
                if want and want in normal]
        return "\n".join(hits[:40]) + ("\n(first 40 shown)" if len(hits) > 40 else "") if hits else "(not found)"

    handlers: dict[str, Callable[..., str]] = {"outline": outline, "read_lines": read_lines, "search": search}
    return [Tool(name, description, parameters, handlers[name]) for name, (description, parameters) in _TOOL_SPECS.items()]


def _submit(name: str, handler: Callable[..., str]) -> Tool:
    description, form = _SUBMITS[name]
    return Tool(name, description, form.model_json_schema(), handler)


def prompt_sha256() -> str:
    """The hash of everything the reader sends a model but the file and the items themselves: its instructions, its
    tools, and the templates of the file's and the items' blocks. Pinned to `READ_PROMPT_VERSION` by a test."""
    sent = {"read": READ_SYSTEM, "classify": CLASSIFY_SYSTEM, "open": OPEN_SYSTEM, "tools": _TOOL_SPECS,
            "submits": {name: [d, form.model_json_schema()] for name, (d, form) in _SUBMITS.items()},
            "templates": [_FILE_HEAD, _SHOWN, _OUTLINED, _ITEMS_HEAD, _ITEM, _TABLE_WHAT, _LABELS, _FORM_WORDS,
                          FILE, MAX_LINES, SHOWN_CHARS, MAX_TURNS, CLASSIFY_TURNS],
            "second": [SECOND_HEAD, _SECOND_ITEM, _SECOND_LABELS, SECOND_TURNS],
            "open_task": [_OPEN_HEAD, _KNOWN_FACT, _KNOWN_TABLE, _NOTHING_KNOWN, _OPEN_TASK],
            "check": [CHECK_SYSTEM, REASK_SYSTEM, _CHECK_HEAD, _CHECK_TABLE, _REASK_HEAD, _REASK_TABLE, CHECK_TURNS]}
    return hashlib.sha256(json.dumps(sent, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


# --- what the model is shown -----------------------------------------------------------------------------------------


def _file_block(doc: SourceDocument) -> str:
    """The file's block, the same for every conversation about it (the start a provider's prompt cache serves): its
    lines when they fit, else its outline. No path and no name: the file is `this-file`."""
    parts = readable_parts(doc)
    gone = [name for name, q in part_quality(doc).items() if q.grade == "unreadable"]
    withheld = f"; not shown: {', '.join(gone)} (could not be read reliably; a person reads it)" if gone else ""
    head = _FILE_HEAD.format(file=FILE, parts=f"{len(parts)} part{'' if len(parts) == 1 else 's'}", withheld=withheld)
    lines = "\n\n".join("\n".join(f"{p.name} L{ln.number}: {ln.text}" for ln in p.lines) for p in parts)
    if len(lines) <= SHOWN_CHARS:
        return head + _SHOWN.format(lines=lines)
    return head + _OUTLINED.format(outline=_outline(parts))


def _what(item: ChecklistItem) -> str:
    kind = item.table_kind
    return _TABLE_WHAT.format(kind=kind, roles=", ".join(ROLES.get(kind, ()))) if kind else _FORM_WORDS[item.form]


def _items_block(items: Sequence[ChecklistItem]) -> str:
    return _ITEMS_HEAD.format(file=FILE) + "\n".join(
        _ITEM.format(id=i.id, what=_what(i), description=i.description,
                     labels=_LABELS.format(labels=", ".join(i.labels)) if i.labels else "") for i in items)


def _second_block(items: Sequence[ChecklistItem]) -> str:
    """The second reading's asks: each item as a question, its labels first, the checklist's description kept word for
    word (it is owner-approved content; code does not paraphrase it), in the order given (the reverse of the first)."""
    return SECOND_HEAD.format(file=FILE) + "\n".join(
        _SECOND_ITEM.format(id=i.id, what=_what(i), file=FILE, description=i.description,
                            labels=_SECOND_LABELS.format(labels=" or ".join(i.labels)) if i.labels else "") for i in items)


def _place(position: Position) -> str:
    return position.part + (f" L{position.line}" if position.line is not None else "")


def _open_block(known: Sequence[ReadFact], known_tables: Sequence[TableDescription]) -> str:
    """The open pass's task after the file's block: what was read already (each fact by its field, value and place),
    then the ask. No item, question or path."""
    lines = [_KNOWN_FACT.format(field=f.fact.field, value=f"{f.fact.value} {f.fact.unit}".strip(), place=_place(f.position))
             for f in known]
    lines += [_KNOWN_TABLE.format(kind=t.kind, part=t.part, first=t.first_line, last=t.last_line) for t in known_tables]
    return (_OPEN_HEAD.format(file=FILE) + ("\n".join(dict.fromkeys(lines)) or _NOTHING_KNOWN)
            + _OPEN_TASK.format(file=FILE))


class NotAnswered(Exception):
    """The model ended a conversation the reading needs without an answer (the open pass, plan T79): nothing of the file
    is returned, so nothing is frozen; `status` and `error` are the conversation's, for the stage's note."""

    def __init__(self, what: str, status: str, error: str = ""):
        super().__init__(f"{what}: no answer ({status}{': ' + error[:200] if error else ''})")
        self.what, self.status, self.error = what, status, error


def reading_version(doc: SourceDocument, *, checklists: ChecklistSet, ocr: bool) -> str:
    """The `reader_version` a reading of `doc` by this reader has (the frozen reading's key, with the content): the
    checklist set, this reader's prompt version, the line reader, the document's parser and the OCR setting."""
    return reader_version(checklist_version=checklists.version, prompt_version=READ_PROMPT_VERSION,
                          lines_version=LINES_VERSION, parser=f"{doc.parser} {doc.parser_version}", ocr=ocr)


def only_the_checklists_differ(reading: FileReading, doc: SourceDocument, *, checklists: ChecklistSet, ocr: bool) -> bool:
    """Whether this reader reads `doc` as it was read for `reading` but for the checklists: the same prompt, lines,
    parser and OCR setting. Only such a reading can be added to; any other is read again whole, on a person's word."""
    then = reading.reader.checklist_version
    return bool(then) and reading.reader.reader_version == reading_version(
        doc, checklists=checklists.model_copy(update={"version": then}), ocr=ocr)


# --- counting what it took -------------------------------------------------------------------------------------------


class _Count:
    """The caller's step log, counting the model's calls, their cost and the models that answered on the way."""

    def __init__(self, log_step: Callable[[dict[str, Any]], None]):
        self.log_step = log_step
        self.agent = AGENT                 # the agent a pause names: the second reading's own when it has a model (T79)
        self.calls = 0
        self.cost = 0.0
        self.models: list[str] = []

    def __call__(self, step: dict[str, Any]) -> None:
        if step.get("type") == "model_turn":
            self.calls += 1
            self.cost += spent_usd(str(step.get("model") or ""), step.get("usage") or {})
        self.log_step(step)

    def answered(self, outcome: LoopOutcome) -> None:
        if outcome.status == "LLM_UNAVAILABLE":
            # nothing of the file is kept: the run pauses, and the file is read again from its start (Review focus 2)
            raise unavailable(outcome.answered_by, outcome.error, outcome.failure, agent=self.agent, on=outcome.answered_on,
                              tried=outcome.tried_on)
        if outcome.answered_on and outcome.answered_on not in self.models:
            self.models.append(outcome.answered_on)


# --- typing a file code could not ------------------------------------------------------------------------------------


def classify(model: ChatModel, doc: SourceDocument, *, log_step: Callable[[dict[str, Any]], None]) -> tuple[DocType, ...]:
    """The document types the model gives a file code typed `("other",)` (`doc_types`): its own first, then its
    appendices'; `("other",)` when it says so, or gives no type the room knows."""
    return _classify(model, doc, count=_Count(log_step))


def _classify(model: ChatModel, doc: SourceDocument, *, count: _Count) -> tuple[DocType, ...]:
    if not readable_parts(doc):
        return ("other",)
    saved: list[tuple[DocType, ...]] = []

    def submit(**arguments: Any) -> str:
        try:
            types = _Types.model_validate(arguments).types
        except ValidationError as exc:
            return f"not saved: the answer does not fit the form: {exc.errors()[:8]}"
        wrong = [t for t in types if t not in _DOC_TYPES]
        if not types or wrong:
            return f"not saved: {', '.join(wrong) or 'no type'} is not a document type; the types are: {', '.join(_DOC_TYPES)}"
        if "other" in types and len(types) > 1:
            return "not saved: other means no type fits; give it alone, or give the types that fit without it"
        saved[:] = [tuple(dict.fromkeys(types))]          # type: ignore[arg-type]
        return "saved"

    outcome = run_tool_loop(model, system=CLASSIFY_SYSTEM, user="", shared=_file_block(doc),
                            tools=[*_file_tools(doc), _submit("submit_types", submit)], max_turns=CLASSIFY_TURNS,
                            log_step=count, on_restart=saved.clear)
    count.answered(outcome)
    return saved[0] if saved else ("other",)


# --- asking the items ------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class _Outcome:
    """What became of one item. `facts` and `tables` are the item's values: the reading's own when it is read, what the
    readings gave when they disagree (or what an unreadable item was read as elsewhere), never chosen from."""

    state: ItemState
    facts: tuple[ReadFact, ...] = ()
    tables: tuple[TableDescription, ...] = ()
    searched: tuple[str, ...] = ()
    reason: str = ""


def _table_problems(desc: TableDescription, doc: SourceDocument, sha256: str, where: str) -> list[str]:
    """Why code cannot read a table as described ([] when it can): the lines must hold what the description says."""
    problems: list[str] = []
    got = read_table(desc.model_copy(update={"file": FILE}), doc, file=FILE, sha256=sha256)
    problems += [f"{where}: {p.message}" for p in got.problems if p.severity == "error"]
    if not got.rows and not got.problems:
        problems.append(f"{where}: no data lines in {desc.first_line}-{desc.last_line}")
    elif not got.rows:
        problems += [f"{where}: {p.message}" for p in got.problems if p.severity != "error"]
    if desc.kind == "concentrations" and got.rows and (why := colliding_samples(got)):
        problems.append(f"{where}: {why}")
    unknown = {c.role for c in desc.columns} - set(ROLES.get(desc.kind, ())) - {"unit", "value", "time"}
    if unknown and desc.kind in ROLES:
        problems.append(f"{where}: roles not known for {desc.kind}: {', '.join(sorted(unknown))}")
    return problems


@dataclass
class _Asking:
    """One conversation's submit tool: each item's answer checked by code, saved when it passes; a refused answer asked
    once more, then the item unreadable. `how`: the reading the facts are of ("reader", or "second" for T78's)."""

    doc: SourceDocument
    sha256: str
    items: dict[str, ChecklistItem]
    how: ReadHow = "reader"
    done: dict[str, _Outcome] = field(default_factory=dict)
    refused: dict[str, str] = field(default_factory=dict)      # item -> the problem it was asked once more with
    seen: dict[str, str] = field(default_factory=dict)         # item -> the problem of a value or table found and refused

    def clear(self) -> None:
        """The conversation starts again on another model: what the earlier one gave is dropped (`run_tool_loop`)."""
        self.done.clear()
        self.refused.clear()
        self.seen.clear()

    def submit(self, **arguments: Any) -> str:
        try:
            answer = _Answers.model_validate(arguments)
        except ValidationError as exc:
            return f"not saved: the answer does not fit the form: {exc.errors()[:8]}"
        fix: list[str] = []
        given_up: list[str] = []
        for a in answer.answers:
            item = self.items.get(a.item)
            if item is None:
                fix.append(f"- {a.item}: not an item asked here; the items are: {', '.join(self.items)}")
                continue
            if item.id in self.done:
                continue
            got = self._judge(item, a)
            if isinstance(got, _Outcome):
                self.done[item.id] = got
            elif item.id in self.refused:
                self.done[item.id] = _Outcome("unreadable", reason=f"{got} (refused twice)")
                given_up.append(item.id)
            else:
                self.refused[item.id] = got
                fix.append(f"- {item.id}: {got}")
        open_ = [i for i in self.items if i not in self.done and i not in self.refused]
        tail = (f"\nnot answered yet: {', '.join(open_)}: give each its values, its table, or not_in_file with the parts "
                "searched" if open_ else "")
        tail += f"\nrefused twice, so marked unreadable: {', '.join(given_up)}" if given_up else ""
        if fix:
            return ("not saved: fix these items and submit them again (a value the file does not write as asked is left "
                    "out, never changed):\n" + "\n".join(fix) + tail)
        return "saved" + tail

    def _judge(self, item: ChecklistItem, a: _ItemAnswer) -> _Outcome | str:
        """The item's outcome when the answer passes code's checks, else why it does not."""
        ways = [bool(a.values), bool(a.tables), a.not_in_file]
        if sum(ways) != 1:
            return ("give one of: its values, its table, or not_in_file with the parts searched" if not any(ways) else
                    "give only one of: its values, its table, or not_in_file")
        if a.not_in_file:
            parts = {p.name for p in readable_parts(self.doc)}
            if not a.searched or (unknown := [p for p in a.searched if p not in parts]):
                return (f"searched names no part of {FILE}" if not a.searched else
                        f"{FILE} has no part {', '.join(unknown)}; its parts are {', '.join(sorted(parts))}")
            if item.id in self.seen:
                return _Outcome("unreadable", reason=f"{self.seen[item.id]}; asked once more, it was then said not to be "
                                                     "in the file")
            return _Outcome("not_in_file", searched=tuple(dict.fromkeys(a.searched)))
        kind = item.table_kind
        if (kind is None) == bool(a.tables):
            return ("this item is answered by its values, not a table" if kind is None else
                    f"this item is answered by a table's description (kind {kind}), not values")
        got = self._tables(kind, a) if kind else self._values(item, a)
        if isinstance(got, str):
            self.seen[item.id] = got
        return got

    def _values(self, item: ChecklistItem, a: _ItemAnswer) -> _Outcome | str:
        facts: list[ReadFact] = []
        problems: list[str] = []
        for v in a.values:
            fact = Fact(field=item.field, value=v.value, unit=v.unit, quote=v.quote, part=v.part, subject=v.subject,
                        note=v.note)
            checked = check_fact(fact, self.doc, file=FILE, sha256=self.sha256)
            if not checked.ok or checked.chip is None:
                problems.append(f"{v.value!r}: {checked.problem or 'its quote could not be placed'}")
                continue
            place = Position(part=checked.chip.part, line=checked.chip.line)
            facts.append(ReadFact(fact=checked.fact.model_copy(update={"part": place.part, "file": ""}), how=self.how,
                                  item=item.id, position=place))
        if problems:                       # whole or not at all: one refused value leaves none of them
            return "; ".join(problems)
        once = {(f.fact.value, f.fact.unit, f.fact.subject, f.fact.note, f.fact.quote): f for f in facts}
        return _Outcome("read", facts=tuple(once.values()))

    def _tables(self, kind: str, a: _ItemAnswer) -> _Outcome | str:
        tables: list[TableDescription] = []
        problems: list[str] = []
        for n, t in enumerate(a.tables, start=1):
            desc = TableDescription(file="", **t.model_dump())
            if desc.kind != kind:
                problems.append(f"table {n}: kind {desc.kind}, but this item is a table of kind {kind}")
                continue
            problems += _table_problems(desc, self.doc, self.sha256, f"table {n} ({desc.part})")
            tables.append(desc)
        if problems:
            return "; ".join(problems)
        return _Outcome("read", tables=tuple(tables))


def _not_read_well(doc: SourceDocument) -> str:
    """Why an item not found in this file may still be in it: its parts not read well ("" when every part was)."""
    bad = [f"{name} " + ("could not be read reliably" if q.grade == "unreadable" else "was read only in part") + f" ({q.why})"
           for name, q in part_quality(doc).items() if q.grade != "good"]
    if not document_parts(doc):
        return f"{FILE} gave no text to read ({doc.reason or doc.state}): a person reads it"
    return "; ".join(bad) + (": a person reads it" if bad else "")


def _ask(model: ChatModel, doc: SourceDocument, sha256: str, items: Sequence[ChecklistItem], *, count: _Count,
         how: ReadHow = "reader", block: Callable[[Sequence[ChecklistItem]], str] = _items_block,
         together: bool = False, max_turns: int = MAX_TURNS) -> dict[str, _Outcome]:
    """Each item asked of the model, a group's items in one conversation (all of them in one when `together`), in the
    order given; each ending read, not in the file or unreadable (see the module's docstring)."""
    outcomes: dict[str, _Outcome] = {}
    if items and not readable_parts(doc):
        # nothing of the file could be read: no model is asked, and no item is said to be absent
        outcomes = {i.id: _Outcome("unreadable", reason=_not_read_well(doc)) for i in items}
    shown = _file_block(doc) if items and not outcomes else ""
    todo_items = [i for i in items if i.id not in outcomes]
    groups = [todo_items] if together and todo_items else [
        [i for i in todo_items if i.group == group] for group in dict.fromkeys(i.group for i in todo_items)]
    for todo in groups:
        for _round in range(2):            # an item the conversation left unanswered is asked once more, on its own
            asking = _Asking(doc, sha256, {i.id: i for i in todo}, how=how)
            tools = [*_file_tools(doc), _submit("submit_items", asking.submit)]
            outcome = run_tool_loop(model, system=READ_SYSTEM, shared=shown, user=block(todo), tools=tools,
                                    max_turns=max_turns, log_step=count, on_restart=asking.clear)
            count.answered(outcome)
            outcomes.update(asking.done)
            for item_id, problem in asking.refused.items():
                # asked once more with its problem, and not answered again: it stays refused
                outcomes.setdefault(item_id, _Outcome("unreadable", reason=f"{problem} (asked once more, not answered again)"))
            todo = [i for i in todo if i.id not in outcomes]
            if not todo:
                break
        for item in todo:
            outcomes[item.id] = _Outcome("unreadable", reason="the reader gave no answer for it (asked twice)")
    if (why := _not_read_well(doc)) and readable_parts(doc):
        # not found where the file was read, it may stand where the reading failed: never absent
        outcomes = {k: _Outcome("unreadable", searched=o.searched, reason=f"not found in the parts read; {why}")
                    if o.state == "not_in_file" else o for k, o in outcomes.items()}
    return outcomes


def _status(item: ChecklistItem, o: _Outcome) -> ItemStatus:
    """The item's status: a read item's values are the reading's facts; any other keeps what was read for it."""
    kept = o.state != "read"
    return ItemStatus(item=item.id, field=item.field, state=o.state, searched=o.searched, reason=o.reason,
                      values=o.facts if kept else (), tables=o.tables if kept else ())


def _items_read(items: Sequence[ChecklistItem], outcomes: dict[str, _Outcome], count: _Count) -> ItemsRead:
    read = [outcomes[i.id] for i in items if outcomes[i.id].state == "read"]
    return ItemsRead(facts=tuple(f for o in read for f in o.facts),
                     statuses=tuple(_status(i, outcomes[i.id]) for i in items),
                     tables=tuple(t for o in read for t in o.tables),
                     calls=count.calls, cost_usd=count.cost, models=tuple(count.models))


def read_items(model: ChatModel, doc: SourceDocument, sha256: str, items: Sequence[ChecklistItem], *,
               log_step: Callable[[dict[str, Any]], None]) -> ItemsRead:
    """Each item asked of the model, a group's items in one conversation, each ending read, not in the file or
    unreadable (see the module's docstring)."""
    count = _Count(log_step)
    return _items_read(items, _ask(model, doc, sha256, items, count=count), count)


def second_reading(model: ChatModel, doc: SourceDocument, sha256: str, items: Sequence[ChecklistItem], *,
                   log_step: Callable[[dict[str, Any]], None]) -> ItemsRead:
    """The second reading (T78): the required items of `items` asked again, in one conversation of their own, in
    reverse order and in other words; its facts are read "second". The outcomes come in the items' order."""
    required = [i for i in items if i.required]
    count = _Count(log_step)
    return _items_read(required, _second(model, doc, sha256, required, count=count), count)


def _second(model: ChatModel, doc: SourceDocument, sha256: str, items: Sequence[ChecklistItem], *,
            count: _Count) -> dict[str, _Outcome]:
    return _ask(model, doc, sha256, list(reversed(items)), count=count, how="second", block=_second_block, together=True,
                max_turns=SECOND_TURNS)


# --- how two readings of an item end -----------------------------------------------------------------------------------


def _said(facts: Sequence[ReadFact], tables: Sequence[TableDescription] = ()) -> str:
    """What a reading gave, for a person: each value as written with its place, each table by its place."""
    said = [f"{f.fact.value} {f.fact.unit}".strip() + f" ({_place(f.position)})" for f in facts]
    said += [f"a table of kind {t.kind} on {t.part}, lines {t.first_line}-{t.last_line}" for t in tables]
    return "; ".join(said) or "nothing"


def _agree(item: ChecklistItem, a: _Outcome, b: _Outcome) -> bool:
    """Two readings give the same values: each value of one is a value of the other (`same_value`, by the item's form),
    whatever their order and however often each was quoted."""
    x: Sequence[ReadFact | TableDescription] = a.tables if item.form == "table" else a.facts
    y: Sequence[ReadFact | TableDescription] = b.tables if item.form == "table" else b.facts
    return (all(any(same_value(p, q, item.form) for q in y) for p in x)
            and all(any(same_value(p, q, item.form) for p in x) for q in y))


def _read_twice(item: ChecklistItem, first: _Outcome, second: _Outcome) -> _Outcome:
    """A required item read twice. Agreeing, the first reading stands; both not in the file, it is not; a value one
    reading found and the other did not, or two values that differ, is a disagreement with every value kept and none
    chosen. A second reading that found nothing it could make pass after the first said "not in the file" leaves the
    item unreadable (absence is not taken after a value was seen)."""
    f, s = first.state, second.state
    if f == s == "read":
        if _agree(item, first, second):
            return first
        return _Outcome("readings_disagree", facts=first.facts + second.facts, tables=first.tables + second.tables,
                        reason=f"the two readings disagree: the first read {_said(first.facts, first.tables)}; the "
                               f"second read {_said(second.facts, second.tables)}")
    if f == s == "not_in_file":
        return _Outcome("not_in_file", searched=tuple(dict.fromkeys(first.searched + second.searched)))
    if f == "read":
        missed = (f"the second reading did not find it (searched {', '.join(second.searched)})" if s == "not_in_file"
                  else f"the second reading did not read it: {second.reason}")
        return _Outcome("readings_disagree", facts=first.facts, tables=first.tables, searched=second.searched,
                        reason=f"the first reading read {_said(first.facts, first.tables)}; {missed}")
    if s == "read":
        return _Outcome("readings_disagree", facts=second.facts, tables=second.tables, searched=first.searched,
                        reason=f"the first reading did not find it (searched {', '.join(first.searched)}); the second "
                               f"read {_said(second.facts, second.tables)}")
    return _Outcome("unreadable", searched=first.searched,
                    reason=f"the first reading did not find it; the second reading did not read it: {second.reason}")


def _norm(text: str) -> str:
    return " ".join(text.split()).casefold()


# a field of which a file states one value for each thing it is about (whoever reads it): two values that cannot be told
# apart are a choice for a person, never two facts (downstream would take the first)
ONE_VALUE_FIELDS = frozenset({"study.statistical_set"})


def _one_value(item: ChecklistItem, o: _Outcome, who: str) -> _Outcome:
    """A read item that holds values it cannot tell apart, the same subject and the same form words (note), that are not
    the same value: a disagreement for a person. Always for what code read (T76: two analysis sets, "PK population"
    and "Per-protocol set"), and for a `ONE_VALUE_FIELDS` item whoever read it. A molecular weight's salt and base
    differ by their form words, and stay read; a list of withdrawals is several values, and stays read."""
    if o.state != "read":
        return o
    groups: dict[tuple[str, str], list[ReadFact]] = {}
    for f in o.facts:
        groups.setdefault((_norm(f.fact.subject), _norm(f.fact.note)), []).append(f)
    if any(not same_value(a, b, item.form) for group in groups.values() for a in group for b in group):
        return _Outcome("readings_disagree", facts=o.facts,
                        reason=f"{who} read {len(o.facts)} values for it and cannot tell which is meant: {_said(o.facts)}")
    return o


def _with_open(item: ChecklistItem, o: _Outcome, facts: Sequence[ReadFact], tables: Sequence[TableDescription]) -> _Outcome:
    """An item the open pass read values (or tables) for: those its readings gave already are dropped; any other makes
    the item a person's (a read or absent item disagrees; an unreadable one stays so, with what the pass read)."""
    new_facts = tuple(f for f in facts if not any(same_value(f, k, item.form) for k in o.facts))
    new_tables = tuple(t for t in tables if not any(same_value(t, k, "table") for k in o.tables))
    if not new_facts and not new_tables:
        return o
    said = f"the open pass read {_said(new_facts, new_tables)}"
    if o.state == "unreadable":
        return replace(o, facts=o.facts + new_facts, tables=o.tables + new_tables, reason=f"{o.reason}; {said}")
    reason = {"read": f"its reading read {_said(o.facts, o.tables)}; {said}",
              "not_in_file": f"its reading did not find it (searched {', '.join(o.searched)}); {said}"}.get(
                  o.state, f"{o.reason}; {said}")
    return _Outcome("readings_disagree", facts=o.facts + new_facts, tables=o.tables + new_tables, searched=o.searched,
                    reason=reason)


# --- the open pass ---------------------------------------------------------------------------------------------------

_DOTTED = re.compile(r"[a-z][a-z0-9_]*(?:\.[a-z0-9_]+)+")


@dataclass
class _OpenAsking:
    """The open pass's submit tool: each fact and table checked by code, kept when it passes; one refused is asked once
    more, then not kept."""

    doc: SourceDocument
    sha256: str
    facts: dict[tuple[str, ...], ReadFact] = field(default_factory=dict)
    tables: dict[tuple[object, ...], TableDescription] = field(default_factory=dict)
    refused: set[tuple[object, ...]] = field(default_factory=set)
    answered: bool = False                 # a submission in the form came (an empty one: the file holds nothing else)

    def clear(self) -> None:
        self.facts.clear()
        self.tables.clear()
        self.refused.clear()
        self.answered = False

    def submit(self, **arguments: Any) -> str:
        try:
            answer = _OpenAnswer.model_validate(arguments)
        except ValidationError as exc:
            return f"not saved: the answer does not fit the form: {exc.errors()[:8]}"
        self.answered = True               # an answer: what code refused in it is told, and kept only once fixed
        fix: list[str] = []
        given_up: list[str] = []

        def refuse(key: tuple[object, ...], what: str, problem: str) -> None:
            if key in self.refused:
                given_up.append(what)
            else:
                self.refused.add(key)
                fix.append(f"- {what}: {problem}")

        for f in answer.facts:
            key = (f.field, f.value, f.unit, f.subject, f.note, f.quote)
            if key in self.facts:
                continue
            got = self._fact(f)
            if isinstance(got, ReadFact):
                self.facts[key] = got
            else:
                refuse(key, f"fact {f.field} = {f.value!r}", got)
        for n, t in enumerate(answer.tables, start=1):
            desc = TableDescription(file="", **t.model_dump())
            key = (desc.kind, desc.part, desc.first_line, desc.last_line)
            if key in self.tables:
                continue
            if problems := _table_problems(desc, self.doc, self.sha256, f"table {n} ({desc.kind}, {desc.part})"):
                refuse(key, f"table {n} ({desc.kind}, {desc.part})", "; ".join(problems))
            else:
                self.tables[key] = desc
        tail = f"\nrefused twice, so not kept: {', '.join(given_up)}" if given_up else ""
        if fix:
            return ("not saved: fix these and submit them again (a value the file does not write as asked is left out, "
                    "never changed):\n" + "\n".join(fix) + tail)
        return "saved" + tail

    def _fact(self, f: _OpenFact) -> ReadFact | str:
        if not _DOTTED.fullmatch(f.field):
            return "field is a dotted name: one of the fact fields, or a new one when none fits"
        checked = check_fact(Fact(field=f.field, value=f.value, unit=f.unit, quote=f.quote, part=f.part, subject=f.subject,
                                  note=f.note), self.doc, file=FILE, sha256=self.sha256)
        if not checked.ok or checked.chip is None:
            return checked.problem or "its quote could not be placed"
        place = Position(part=checked.chip.part, line=checked.chip.line)
        return ReadFact(fact=checked.fact.model_copy(update={"part": place.part, "file": ""}), how="open", position=place)


def open_pass(model: ChatModel, doc: SourceDocument, sha256: str, *, known: Sequence[ReadFact],
              log_step: Callable[[dict[str, Any]], None], known_tables: Sequence[TableDescription] = ()) -> OpenRead:
    """The open pass (spec §5.4 step 4): every other fact and table of the file of PK or biopharmaceutical relevance,
    the file's `known` facts and tables (what was read already) told to the model and not given again. Its facts are
    read "open", with no item. A file with no readable part is not sent."""
    count = _Count(log_step)
    facts, tables = _open(model, doc, sha256, known=known, known_tables=known_tables, count=count)
    return OpenRead(facts=facts, tables=tables, calls=count.calls, cost_usd=count.cost, models=tuple(count.models))


def _open(model: ChatModel, doc: SourceDocument, sha256: str, *, known: Sequence[ReadFact],
          known_tables: Sequence[TableDescription], count: _Count) -> tuple[tuple[ReadFact, ...], tuple[TableDescription, ...]]:
    if not readable_parts(doc):
        return (), ()
    asking = _OpenAsking(doc, sha256)
    outcome = run_tool_loop(model, system=OPEN_SYSTEM, shared=_file_block(doc), user=_open_block(known, known_tables),
                            tools=[*_file_tools(doc), _submit("submit_open", asking.submit)], max_turns=MAX_TURNS,
                            log_step=count, on_restart=asking.clear)
    count.answered(outcome)
    if not asking.answered:
        raise NotAnswered("the open pass", outcome.status, outcome.error)
    # what was read already is not added twice (the same field, subject and value as written; the items' own forms
    # are applied by read_file)
    facts = tuple(f for f in asking.facts.values() if not any(same_value(f, k, "text") for k in known))
    tables = tuple(t for t in asking.tables.values() if not any(same_value(t, k, "table") for k in known_tables))
    return facts, tables


# --- one file --------------------------------------------------------------------------------------------------------


def _listed(model: ChatModel, doc: SourceDocument, sha256: str, items: Sequence[ChecklistItem], *, count: _Count,
            second: ChatModel | None) -> dict[str, _Outcome]:
    """Each checklist item's outcome: code's where it reads one, else the reader's, a required one read twice."""
    code = read_by_code(doc, items)
    outcomes = {i.id: _one_value(i, _Outcome("read", facts=tuple(f for f in code if f.item == i.id)), "code")
                for i in items if any(f.item == i.id for f in code)}
    asked = [i for i in items if i.id not in outcomes]
    outcomes |= _ask(model, doc, sha256, asked, count=count)
    # code reads the same every time, and an unreadable item is a person's already: neither is read again
    again = [i for i in asked if i.required and outcomes[i.id].state in ("read", "not_in_file")]
    if again:
        # a second model that cannot answer pauses the run naming its own agent, whose model an administrator fixes
        count.agent = SECOND if second is not None else AGENT
        try:
            seconds = _second(second or model, doc, sha256, again, count=count)
        finally:
            count.agent = AGENT
        outcomes |= {i.id: _read_twice(i, outcomes[i.id], seconds[i.id]) for i in again}
    outcomes |= {i.id: _one_value(i, outcomes[i.id], "the reader") for i in asked if i.field in ONE_VALUE_FIELDS}
    return outcomes


def _said_again(fact: ReadFact, known: ReadFact) -> bool:
    """Whether the reading already holds this fact: the same value, about the same thing, with the same form words."""
    return (same_value(fact, known, "text") and _norm(fact.fact.subject) == _norm(known.fact.subject)
            and _norm(fact.fact.note) == _norm(known.fact.note))


def read_additional(model: ChatModel, doc: SourceDocument, reading: FileReading, items: Sequence[ChecklistItem], *,
                    by: str, log_step: Callable[[dict[str, Any]], None], second: ChatModel | None = None,
                    checklists: ChecklistSet | None = None) -> FileReading:
    """The items the checklists gained since `reading`, read on their own (plan T80, spec §5.3): asked as a first
    reading asks them (code first, then the reader, a required one twice; no open pass), and added to everything
    `reading` holds, which is copied unchanged. A value the earlier open pass read for a new item's field (or a table of
    its kind) that the item's own reading does not give makes the item `readings_disagree`; one it gives again is not
    added twice. `reading` must differ from a reading of `doc` made now by the checklists only. The new reading is
    "additive", based on `reading`, and not frozen here."""
    sets = checklists or reading_checklists.checklists()
    ocr = reading.reader.reader_version.endswith("; ocr on")
    if reading.sha256 != doc.file_sha256 or not only_the_checklists_differ(reading, doc, checklists=sets, ocr=ocr):
        raise ValueError(f"reading {reading.reading_id} was not made as this reader reads the file now: it is read "
                         "again whole, not added to")
    if asked := sorted({s.item for s in reading.items} & {i.id for i in items}):
        raise ValueError(f"reading {reading.reading_id} already asked {', '.join(asked)}")
    count = _Count(log_step)
    outcomes = _listed(model, doc, reading.sha256, items, count=count, second=second)
    # what the earlier reading's open pass read where no item asked yet: its facts with no item, and its tables of a
    # kind none of its items is answered by
    by_field = {i.field: i for i in reversed(items) if i.form != "table"}
    by_kind = {i.table_kind: i for i in reversed(items) if i.table_kind}
    listed = {s.field.removeprefix("table:") for s in reading.items if s.field.startswith("table:")}
    listed |= {reading_checklists.TABLE_OF_FIELD[s.field] for s in reading.items
               if s.field in reading_checklists.TABLE_OF_FIELD}
    for item in items:
        facts = [f for f in reading.facts if not f.item and by_field.get(f.fact.field) is item]
        tables = [t for t in reading.tables if t.kind not in listed and by_kind.get(t.kind) is item]
        if facts or tables:
            outcomes[item.id] = _with_open(item, outcomes[item.id], facts, tables)
    read = [outcomes[i.id] for i in items if outcomes[i.id].state == "read"]
    identity = reading.reader.model_copy(update={
        "reader_version": reading_version(doc, checklists=sets, ocr=ocr), "checklist_version": sets.version,
        "models": tuple(dict.fromkeys((*reading.reader.models, *count.models)))})
    return FileReading(
        sha256=reading.sha256, kind="additive", based_on=reading.reading_id, doc_types=reading.doc_types,
        facts=reading.facts + tuple(f for o in read for f in o.facts
                                    if not any(_said_again(f, k) for k in reading.facts)),
        tables=reading.tables + tuple(t for o in read for t in o.tables
                                      if not any(same_value(t, k, "table") for k in reading.tables)),
        items=reading.items + tuple(_status(i, outcomes[i.id]) for i in items),
        reader=identity, read_at=datetime.now(UTC), by=by, calls=count.calls, cost_usd=count.cost, check=reading.check)


# --- A9: the tables checked as a reading is made ---------------------------------------------------------------------


def _shown_table(n: int, table: TableDescription, doc: SourceDocument, sha256: str) -> str:
    """One table as A9 is shown it: its header lines and its first data lines as code reads them (`CHECK_SYSTEM`)."""
    parts = {p.name: p for p in readable_parts(doc)}
    read = read_table(table.model_copy(update={"file": FILE}), doc, file=FILE, sha256=sha256)
    head = "\n".join(f"{table.part} L{ln.number}: {ln.text}" for k in table.header_lines if table.part in parts
                     for ln in parts[table.part].lines if ln.number == k) or "(no header lines)"
    rows = "\n".join(" ; ".join(f"{c.role}{'@' + format(c.time, 'g') if c.time is not None else ''}"
                                f"{'[' + c.group + ']' if c.group else ''}={c.text}" for c in r.cells) for r in read.rows[:3])
    return _CHECK_TABLE.format(n=n, kind=table.kind, part=table.part, first=table.first_line, last=table.last_line,
                               head=head, rows=rows)


@dataclass
class _Redo:
    """The re-ask's submit tool: each flagged table's new description, checked by code, kept when it passes; one code
    refuses is asked once more, then the table stays as it was."""

    doc: SourceDocument
    sha256: str
    flagged: dict[int, TableDescription]
    done: dict[int, TableDescription] = field(default_factory=dict)
    refused: set[int] = field(default_factory=set)
    given_up: set[int] = field(default_factory=set)

    def clear(self) -> None:
        self.done.clear()
        self.refused.clear()
        self.given_up.clear()

    def submit(self, **arguments: Any) -> str:
        try:
            answer = _Redoing.model_validate(arguments)
        except ValidationError as exc:
            return f"not saved: the answer does not fit the form: {exc.errors()[:8]}"
        fix: list[str] = []
        for r in answer.tables:
            n = r.table
            if n not in self.flagged:
                fix.append(f"- table {n}: not one of the tables asked about ({', '.join(map(str, self.flagged))})")
                continue
            if n in self.done or n in self.given_up:
                continue
            desc = TableDescription(file="", **r.model_dump(exclude={"table"}))
            problems = ([f"it is a table of kind {self.flagged[n].kind}, not {desc.kind}"] if desc.kind != self.flagged[n].kind
                        else _table_problems(desc, self.doc, self.sha256, f"table {n}"))
            if not problems:
                self.done[n] = desc
            elif n in self.refused:
                self.given_up.add(n)
            else:
                self.refused.add(n)
                fix.append(f"- table {n}: " + "; ".join(problems))
        if fix:
            return "not saved: fix these tables and submit them again (a table you cannot fix stays as it was):\n" + "\n".join(fix)
        waiting = [str(n) for n in self.flagged if n not in self.done and n not in self.given_up]
        return "saved" + (f"\nnot answered yet: table {', '.join(waiting)}" if waiting else "")


def _merged(prior: ReadingCheck | None, new: ReadingCheck) -> ReadingCheck:
    """A check of more tables (an additive reading's) added to the one the reading carries."""
    if prior is None:
        return new
    return ReadingCheck(by=new.by or prior.by, identity=new.identity or prior.identity,
                        same_model=new.same_model if new.identity else prior.same_model, checked=prior.checked + new.checked,
                        findings=prior.findings + new.findings, not_checked=new.not_checked or prior.not_checked)


def check_tables(checker: ChatModel | None, model: ChatModel, doc: SourceDocument, reading: FileReading, *, first: int = 0,
                 log_step: Callable[[dict[str, Any]], None]) -> FileReading:
    """A9's check of the tables of a reading being made (`reading.tables[first:]`: an additive reading's new ones), once,
    before it is frozen (plan T79, T80): `checker` is shown each table's description as code reads it, on another model
    than the reader's when its chain has one; the tables it finds a problem with are put back to `model`, the reader,
    once, with its words (`submit_tables`), and a description code accepts replaces the table. What A9 found, and whether
    the reader described the table again, is recorded in the reading's `check`; nobody checks the new description (a
    person does). `checker` None (no model set up for A9) or one that gave no answer: the reading says its tables were
    not checked. A checker that cannot be reached pauses the run (`RunPaused`), so nothing partial is frozen."""
    tables = reading.tables[first:]
    if not tables:
        return reading
    prior = reading.check if first else None
    if checker is None:
        none = ReadingCheck(not_checked=f"no AI model is set up for {CHECKER}: these tables had no second reader")
        return reading.model_copy(update={"check": _merged(prior, none)})
    reviewing, redoing = _Count(log_step), _Count(log_step)
    reviewing.agent = CHECKER
    author = reading.reader.models[0] if reading.reader.models else ""
    verdicts: list[_Verdict] = []
    answered = [False]

    def review(**arguments: Any) -> str:
        try:
            got = _Verdicts.model_validate(arguments)
        except ValidationError as exc:
            return f"not saved: the answer does not fit the form: {exc.errors()[:8]}"
        verdicts[:] = got.tables
        answered[0] = True
        return "saved"

    def restart() -> None:
        verdicts.clear()
        answered[0] = False

    task = _CHECK_HEAD.format(file=FILE) + "\n\n".join(
        _shown_table(first + i, t, doc, reading.sha256) for i, t in enumerate(tables, start=1))
    second_opinion = checker.conversation(avoid=author) if hasattr(checker, "conversation") else checker
    outcome = run_tool_loop(second_opinion, system=CHECK_SYSTEM, user=task, tools=[_submit("submit_review", review)],
                            max_turns=CHECK_TURNS, log_step=reviewing, on_restart=restart)
    reviewing.answered(outcome)
    spent = {"calls": reading.calls + reviewing.calls, "cost_usd": reading.cost_usd + reviewing.cost}
    if not answered[0]:
        said = f"{outcome.status}{': ' + outcome.error[:200] if outcome.error else ''}"
        none = ReadingCheck(not_checked=f"{CHECKER} gave no answer ({said}): these tables had no second reader")
        return reading.model_copy(update={"check": _merged(prior, none), **spent})
    issues = {v.table: v.issue.strip() or "no reason given" for v in verdicts if not v.ok and first < v.table <= len(reading.tables)}
    redone: dict[int, TableDescription] = {}
    if issues:
        redo = _Redo(doc, reading.sha256, {n: reading.tables[n - 1] for n in issues})
        block = _REASK_HEAD.format(file=FILE) + "\n\n".join(
            _REASK_TABLE.format(n=n, issue=issue, description=json.dumps(
                reading.tables[n - 1].model_dump(mode="json", exclude={"file"}), ensure_ascii=False))
            for n, issue in issues.items())
        asked = run_tool_loop(model, system=REASK_SYSTEM, shared=_file_block(doc), user=block,
                              tools=[*_file_tools(doc), _submit("submit_tables", redo.submit)], max_turns=MAX_TURNS,
                              log_step=redoing, on_restart=redo.clear)
        redoing.answered(asked)
        redone = dict(redo.done)
        spent = {"calls": spent["calls"] + redoing.calls, "cost_usd": spent["cost_usd"] + redoing.cost}
    findings = tuple(TableFinding(kind=reading.tables[n - 1].kind, part=reading.tables[n - 1].part,
                                  first_line=reading.tables[n - 1].first_line, last_line=reading.tables[n - 1].last_line,
                                  issue=issue, corrected=n in redone and redone[n] != reading.tables[n - 1])
                     for n, issue in issues.items())
    new = ReadingCheck(by=outcome.answered_by, identity=outcome.answered_on, same_model=bool(author) and outcome.answered_on == author,
                       checked=len(tables), findings=findings)
    return reading.model_copy(update={
        "tables": tuple(redone.get(n, t) for n, t in enumerate(reading.tables, start=1)), "check": _merged(prior, new), **spent,
        "reader": reading.reader.model_copy(update={"models": tuple(dict.fromkeys((*reading.reader.models, *redoing.models)))})})


def read_file(model: ChatModel, doc: SourceDocument, sha256: str, *, checklists: ChecklistSet, by: str,
              log_step: Callable[[dict[str, Any]], None], ocr: bool, second: ChatModel | None = None) -> FileReading:
    """The file's first reading: its types (by code, else `classify`), the items code reads, every other item of its
    checklists asked (`read_items`), the required ones asked again (`second_reading`, by `second`, or by `model` in a
    conversation of its own when None) and the open pass (`open_pass`); every item with its outcome, in the checklists'
    order, then the open pass's facts and tables. `ocr`: whether the run reads scans by OCR (part of `reader_version`).
    Not frozen here: the caller puts it in the tenant's `ReadingStore`."""
    if sha256 != doc.file_sha256:
        raise ValueError(f"the document is {doc.file_sha256[:12]}…, not the content {sha256[:12]}… it is read as")
    count = _Count(log_step)
    typed = doc_types(doc, name=doc.name)
    types = _classify(model, doc, count=count) if typed.types == ("other",) else typed.types
    items = checklists.for_types(types)
    outcomes = _listed(model, doc, sha256, items, count=count, second=second)
    open_facts, open_tables = _open(model, doc, sha256, known=[f for i in items for f in outcomes[i.id].facts],
                                    known_tables=[t for i in items for t in outcomes[i.id].tables], count=count)
    # an open fact (or table) of a field (or table kind) a checklist item asks belongs to that item's outcome
    by_field = {i.field: i for i in reversed(items) if i.form != "table"}       # a table item by its kind only
    by_kind = {i.table_kind: i for i in reversed(items) if i.table_kind}
    for item in items:
        mine = [f for f in open_facts if by_field.get(f.fact.field) is item]
        tables = [t for t in open_tables if by_kind.get(t.kind) is item]
        if mine or tables:
            outcomes[item.id] = _with_open(item, outcomes[item.id], mine, tables)
    kept_facts = tuple(f for f in open_facts if f.fact.field not in by_field)
    kept_tables = tuple(t for t in open_tables if t.kind not in by_kind)
    read = [outcomes[i.id] for i in items if outcomes[i.id].state == "read"]
    parser = f"{doc.parser} {doc.parser_version}"
    identity = ReaderIdentity(
        reader_version=reading_version(doc, checklists=checklists, ocr=ocr),
        checklist_version=checklists.version, prompt_version=READ_PROMPT_VERSION, lines_version=LINES_VERSION,
        parser=parser, models=tuple(count.models))
    return FileReading(
        sha256=sha256, kind="first", doc_types=types,
        facts=tuple(f for o in read for f in o.facts) + kept_facts,
        tables=tuple(t for o in read for t in o.tables) + kept_tables,
        items=tuple(_status(i, outcomes[i.id]) for i in items),
        reader=identity, read_at=datetime.now(UTC), by=by, calls=count.calls, cost_usd=count.cost)


__all__ = [
    "CLASSIFY_SYSTEM",
    "FILE",
    "OPEN_SYSTEM",
    "READ_PROMPT_VERSION",
    "READ_SYSTEM",
    "SECOND_HEAD",
    "ItemsRead",
    "NotAnswered",
    "OpenRead",
    "check_tables",
    "classify",
    "only_the_checklists_differ",
    "open_pass",
    "prompt_sha256",
    "read_additional",
    "read_file",
    "read_items",
    "reading_version",
    "second_reading",
]
