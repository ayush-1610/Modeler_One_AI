"""The checklist reader (spec 2026-12-10 §5.4 steps 1, 2 and 5; plan 2026-12-11 §T77): one file read against the
checklists of its document types, so every item ends in a stated outcome in one run.

    read_file(model, doc, sha256, checklists=checklists(), by="agent:reader", log_step=log, ocr=True) -> FileReading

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
6. **No context.** The prompts carry no question card, triage, product or path: the file is `this-file`, and the
   instructions and tools are the same for every file and every group. What is sent is pinned to `READ_PROMPT_VERSION`
   (`prompt_sha256`), part of the frozen reading's key.

A model that cannot answer pauses the run (`RunPaused`, as A8's steps do): nothing of the file is returned, so nothing
partial is frozen. T78 adds the second reading of the required items and the open pass.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, ValidationError, create_model

from modeler_agents.dataroom.run import unavailable
from modeler_agents.llm import ChatModel, LoopOutcome, Tool, run_tool_loop
from modeler_agents.usage_report import spent_usd
from modeler_intake.room import LINES_VERSION, Part, document_parts, part_quality, readable_parts, searchable_lines, unmarked
from modeler_intake.room_specs import ROLES, Fact, TableDescription
from modeler_intake.source_model import SourceDocument
from modeler_project.dataroom.clinical import colliding_samples
from modeler_project.dataroom.code_readers import read_by_code
from modeler_project.dataroom.doc_types import DocType, doc_types
from modeler_project.dataroom.extract import check_fact, read_table
from modeler_project.dataroom.file_readings import (
    FileReading,
    ItemStatus,
    Position,
    ReaderIdentity,
    ReadFact,
    reader_version,
)
from modeler_project.dataroom.reading_checklists import ChecklistItem, ChecklistSet

# The version of everything the reader sends a model: its instructions, its tools, how it writes the file's block and
# the items. A change to any of them is a new version (the frozen reading's key holds it); `prompt_sha256` is pinned to
# it by test_dataroom_checklist_reader.py.
READ_PROMPT_VERSION = "read-1"

FILE = "this-file"         # what the prompts and tools call the one file: never its path or its name
MAX_LINES = 120            # lines one read returns
SHOWN_CHARS = 14000        # a file whose lines fit is shown whole up front (about 3,500 tokens); else its outline
MAX_TURNS = 14             # one group's conversation
CLASSIFY_TURNS = 6
AGENT = "A8"               # the run's extraction agent (`run.RUN_STAGES`), whose model reads: a pause names it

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

_FILE_HEAD = "{file}: {parts}{withheld}."
_SHOWN = " Its lines:\n{lines}\n\n"
_OUTLINED = " It is too long to show here; its outline (read its parts with the tools):\n{outline}\n\n"
_ITEMS_HEAD = "Read these items of {file}, and answer every one of them:\n"
_ITEM = "- {id} ({what}): {description}{labels}"
_TABLE_WHAT = "a table of kind {kind}; the roles of its columns: {roles}"
_LABELS = " Often written as: {labels}."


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
    sent = {"read": READ_SYSTEM, "classify": CLASSIFY_SYSTEM, "tools": _TOOL_SPECS,
            "submits": {name: [d, form.model_json_schema()] for name, (d, form) in _SUBMITS.items()},
            "templates": [_FILE_HEAD, _SHOWN, _OUTLINED, _ITEMS_HEAD, _ITEM, _TABLE_WHAT, _LABELS, _FORM_WORDS,
                          FILE, MAX_LINES, SHOWN_CHARS, MAX_TURNS, CLASSIFY_TURNS]}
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


def _items_block(items: Sequence[ChecklistItem]) -> str:
    def what(item: ChecklistItem) -> str:
        kind = item.table_kind
        return _TABLE_WHAT.format(kind=kind, roles=", ".join(ROLES.get(kind, ()))) if kind else _FORM_WORDS[item.form]

    return _ITEMS_HEAD.format(file=FILE) + "\n".join(
        _ITEM.format(id=i.id, what=what(i), description=i.description,
                     labels=_LABELS.format(labels=", ".join(i.labels)) if i.labels else "") for i in items)


# --- counting what it took -------------------------------------------------------------------------------------------


class _Count:
    """The caller's step log, counting the model's calls, their cost and the models that answered on the way."""

    def __init__(self, log_step: Callable[[dict[str, Any]], None]):
        self.log_step = log_step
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
            raise unavailable(outcome.answered_by, outcome.error, outcome.failure, agent=AGENT, on=outcome.answered_on,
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
    state: Literal["read", "not_in_file", "unreadable"]
    facts: tuple[ReadFact, ...] = ()
    tables: tuple[TableDescription, ...] = ()
    searched: tuple[str, ...] = ()
    reason: str = ""


@dataclass
class _Asking:
    """One conversation's submit tool: each item's answer checked by code, saved when it passes; a refused answer asked
    once more, then the item unreadable."""

    doc: SourceDocument
    sha256: str
    items: dict[str, ChecklistItem]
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
            facts.append(ReadFact(fact=checked.fact.model_copy(update={"part": place.part, "file": ""}), how="reader",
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
            got = read_table(desc.model_copy(update={"file": FILE}), self.doc, file=FILE, sha256=self.sha256)
            where = f"table {n} ({desc.part})"
            problems += [f"{where}: {p.message}" for p in got.problems if p.severity == "error"]
            if not got.rows and not got.problems:
                problems.append(f"{where}: no data lines in {desc.first_line}-{desc.last_line}")
            elif not got.rows:
                problems += [f"{where}: {p.message}" for p in got.problems if p.severity != "error"]
            if kind == "concentrations" and got.rows and (why := colliding_samples(got)):
                problems.append(f"{where}: {why}")
            unknown = {c.role for c in desc.columns} - set(ROLES.get(kind, ())) - {"unit", "value", "time"}
            if unknown and kind in ROLES:
                problems.append(f"{where}: roles not known for {kind}: {', '.join(sorted(unknown))}")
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


def read_items(model: ChatModel, doc: SourceDocument, sha256: str, items: Sequence[ChecklistItem], *,
               log_step: Callable[[dict[str, Any]], None]) -> ItemsRead:
    """Each item asked of the model, a group's items in one conversation, each ending read, not in the file or
    unreadable (see the module's docstring)."""
    return _read_items(model, doc, sha256, items, count=_Count(log_step))


def _read_items(model: ChatModel, doc: SourceDocument, sha256: str, items: Sequence[ChecklistItem], *,
                count: _Count) -> ItemsRead:
    calls, cost, models = count.calls, count.cost, len(count.models)
    outcomes: dict[str, _Outcome] = {}
    if items and not readable_parts(doc):
        # nothing of the file could be read: no model is asked, and no item is said to be absent
        outcomes = {i.id: _Outcome("unreadable", reason=_not_read_well(doc)) for i in items}
    shown = _file_block(doc) if items and not outcomes else ""
    for group in dict.fromkeys(i.group for i in items if i.id not in outcomes):
        todo = [i for i in items if i.group == group]
        for _ask in range(2):              # an item the conversation left unanswered is asked once more, on its own
            asking = _Asking(doc, sha256, {i.id: i for i in todo})
            tools = [*_file_tools(doc), _submit("submit_items", asking.submit)]
            outcome = run_tool_loop(model, system=READ_SYSTEM, shared=shown, user=_items_block(todo), tools=tools,
                                    max_turns=MAX_TURNS, log_step=count, on_restart=asking.clear)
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
    statuses = tuple(ItemStatus(item=i.id, field=i.field, state=outcomes[i.id].state, searched=outcomes[i.id].searched,
                                reason=outcomes[i.id].reason) for i in items)
    return ItemsRead(facts=tuple(f for i in items for f in outcomes[i.id].facts),
                     statuses=statuses,
                     tables=tuple(t for i in items for t in outcomes[i.id].tables),
                     calls=count.calls - calls, cost_usd=count.cost - cost, models=tuple(count.models[models:]))


# --- one file --------------------------------------------------------------------------------------------------------


def read_file(model: ChatModel, doc: SourceDocument, sha256: str, *, checklists: ChecklistSet, by: str,
              log_step: Callable[[dict[str, Any]], None], ocr: bool, second: ChatModel | None = None) -> FileReading:
    """The file's first reading: its types (by code, else `classify`), the items code reads, then every other item of
    its checklists asked (`read_items`), every item with its outcome in the checklists' order. `ocr`: whether the run
    reads scans by OCR (part of `reader_version`). Not frozen here: the caller puts it in the tenant's `ReadingStore`.
    `second` is T78's (the second reading of the required items); it is refused until T78 builds it."""
    if second is not None:
        raise ValueError("the second reading is not built yet (T78): read_file takes no second model")
    if sha256 != doc.file_sha256:
        raise ValueError(f"the document is {doc.file_sha256[:12]}…, not the content {sha256[:12]}… it is read as")
    count = _Count(log_step)
    typed = doc_types(doc, name=doc.name)
    types = _classify(model, doc, count=count) if typed.types == ("other",) else typed.types
    items = checklists.for_types(types)
    code = read_by_code(doc, items)
    by_code = {f.item for f in code}
    got = _read_items(model, doc, sha256, [i for i in items if i.id not in by_code], count=count)
    asked = {s.item: s for s in got.statuses}
    parser = f"{doc.parser} {doc.parser_version}"
    identity = ReaderIdentity(
        reader_version=reader_version(checklist_version=checklists.version, prompt_version=READ_PROMPT_VERSION,
                                      lines_version=LINES_VERSION, parser=parser, ocr=ocr),
        checklist_version=checklists.version, prompt_version=READ_PROMPT_VERSION, lines_version=LINES_VERSION,
        parser=parser, models=tuple(count.models))
    return FileReading(
        sha256=sha256, kind="first", doc_types=types,
        facts=tuple(f for i in items for f in (code if i.id in by_code else got.facts) if f.item == i.id),
        tables=got.tables,
        items=tuple(ItemStatus(item=i.id, field=i.field, state="read") if i.id in by_code else asked[i.id] for i in items),
        reader=identity, read_at=datetime.now(UTC), by=by, calls=count.calls, cost_usd=count.cost)


__all__ = ["CLASSIFY_SYSTEM", "FILE", "READ_PROMPT_VERSION", "READ_SYSTEM", "ItemsRead", "classify", "prompt_sha256",
           "read_file", "read_items"]
