"""T77: the checklist reader (spec 2026-12-10 §5.4 steps 2 and 5, plan 2026-12-11 §T77). Every checklist item of a file
ends in a stated outcome in one run: read (with its quote and place), not in the file (with the parts searched) or
unreadable (with the reason); an item code read is not asked; a refused fact is asked once more, then unreadable; no
question, triage, product or path reaches a prompt. Scripted fakes only (as `test_dataroom_run.py`'s `Scripted`); no
paid model is called."""

from __future__ import annotations

import copy
import inspect
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any, get_args

import pytest

from modeler_agents.dataroom import checklist_reader
from modeler_agents.dataroom.checklist_reader import (
    READ_PROMPT_VERSION,
    classify,
    open_pass,
    read_file,
    read_items,
    second_reading,
)
from modeler_agents.dataroom.run import RunPaused
from modeler_agents.llm import ChatResult, LLMUnavailableError, ToolCall
from modeler_intake.room import LINES_VERSION
from modeler_intake.room import read_file as parse
from modeler_intake.room_specs import FIELDS, TOPICS, ColumnSpec, Fact, TableDescription, TableKind
from modeler_intake.source_model import Page, SourceDocument, Word
from modeler_project.dataroom.doc_types import doc_types
from modeler_project.dataroom.extract import check_fact
from modeler_project.dataroom.file_readings import FileReading, ItemStatus, Position, ReadFact, same_value, to_extraction
from modeler_project.dataroom.reading_checklists import checklists

pytestmark = pytest.mark.req("T77")

PACKAGE_1 = (Path(__file__).resolve().parents[3]
             / "validation/projects/01-metformin-vbe/client-delivery/HGL-MET-101 data package")
SYNOPSIS_1 = "Clinical/HGL-MET-101 CSR synopsis.pdf"
SCANNED_COA_1 = "CMC/CoA T-2311 scanned.pdf"

COA = ("Certificate of Analysis\nProduct: Exampleamide Tablets 50 mg\nBatch: EX-2401\n"
       "Manufacturer: Example Pharma, Site North\nAssay: 99.1 % of label claim (limit 95.0-105.0 %)\n")
SYNOPSIS = ("Clinical Study Report Synopsis: EX-02\nSubjects: 24 healthy adults randomised and dosed.\n"
            "PK population: 22 subjects\nLLOQ: 1.0 ng/mL\n")
NOTES = "Release results\nProduct: Exampleamide Tablets 50 mg\nBatch: EX-2401\nAssay: 99.1 % of label claim\n"


class Reader:
    """A chat model that answers the reader's submit tools from a script: per item id the answers it gives in turn (the
    last one again when asked more); an item it has no script for it says is not in the file (searched: `part`). On a
    re-ask in the same conversation it answers only the items the tool's answer names. The second reading (T78) is
    answered from `second` when given (else from the same script) and counted apart (`asked_second`, `second_order`);
    the open pass from `open_`, one answer per submission (the last again), an empty one when not given. It keeps every
    request."""

    provider, model = "scripted", "reader-v1"

    def __init__(self, answers: dict[str, list[dict[str, Any]]] | None = None, *, part: str = "body",
                 types: list[str] | None = None, second: dict[str, list[dict[str, Any]]] | None = None,
                 open_: list[dict[str, Any]] | None = None):
        self.answers = {k: list(v) for k, v in (answers or {}).items()}
        self.second = None if second is None else {k: list(v) for k, v in second.items()}
        self.open = list(open_ or [])
        self.part = part
        self.types = types
        self.requests: list[tuple[list[dict[str, Any]], list[dict[str, Any]]]] = []
        self.asked: Counter[str] = Counter()
        self.asked_second: Counter[str] = Counter()
        self.second_order: list[list[str]] = []

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ChatResult:
        self.requests.append((copy.deepcopy(messages), copy.deepcopy(tools)))
        last = messages[-1]
        if last["role"] == "tool" and str(last["content"]).startswith("saved"):
            return ChatResult(content="DONE", tool_calls=(), finish_reason="stop", usage={}, model=self.model)
        names = [t["function"]["name"] for t in tools]
        if "submit_types" in names:
            return _call("submit_types", {"types": self.types}, self.model)
        if "submit_open" in names:
            answer = (self.open.pop(0) if len(self.open) > 1 else self.open[0]) if self.open else {}
            return _call("submit_open", {"facts": [], "tables": [], **answer}, self.model)
        second = checklist_reader.SECOND_HEAD.format(file="this-file") in messages[1]["content"]
        ids = re.findall(r"(?m)^- ([a-z0-9-]+) \(", messages[1]["content"])
        if last["role"] == "tool":
            ids = [i for i in ids if f"- {i}:" in last["content"]]
        elif second:
            self.second_order.append(ids)
        script = self.second if second and self.second is not None else self.answers
        answers = []
        for i in ids:
            (self.asked_second if second else self.asked)[i] += 1
            queue = script.get(i)
            answer = (queue.pop(0) if len(queue) > 1 else queue[0]) if queue else {"not_in_file": True,
                                                                                   "searched": [self.part]}
            answers.append({"item": i, **answer})
        return _call("submit_items", {"answers": answers}, self.model)

    def text(self) -> str:
        """Everything the model was sent: every message and every tool's name, description and schema."""
        return "\n".join(json.dumps(m, ensure_ascii=False) + json.dumps(t, ensure_ascii=False) for m, t in self.requests)


def _call(name: str, arguments: dict[str, Any], model: str = Reader.model) -> ChatResult:
    return ChatResult(content="", tool_calls=(ToolCall(id="c1", name=name, arguments=arguments,
                                                       raw_arguments=json.dumps(arguments)),),
                      finish_reason="tool_calls", usage={}, model=model)


def _text(path: str, text: str) -> SourceDocument:
    doc = parse(path, text.encode()).document
    assert doc is not None
    return doc


def _real(path: str) -> SourceDocument:
    file = PACKAGE_1 / path
    doc = parse(file.name, file.read_bytes()).document          # no OCR engine: a scanned page reads no words
    assert doc is not None
    return doc


def _read(model: Reader, doc: SourceDocument, **kw: Any) -> FileReading:
    return read_file(model, doc, doc.file_sha256, checklists=checklists(), by="agent:reader", log_step=lambda s: None,
                     ocr=False, **kw)


def _status(reading: FileReading, item: str) -> ItemStatus:
    return next(s for s in reading.items if s.item == item)


def _ocr_page(agreement: float) -> SourceDocument:
    """A scanned CoA page read by OCR into noise: words, but none a person could read a value from."""
    noise = "Cer7if|cate 0f Ana1ys!s Pr0duct: Mctf0rm!n H(l Tab1ets U5P 5o0mg Batc#: T-23l1 Assav: 9g.4% 0f 1abe1"
    words, x = [], 40.0
    for i, w in enumerate(noise.split()):
        words.append(Word(index=i, text=w, box=(x, 100.0 + 14 * (i // 6), x + 5.0 * len(w), 110.0 + 14 * (i // 6))))
        x = 40.0 if (i + 1) % 6 == 0 else x + 5.0 * len(w) + 4
    page = Page(number=1, width=595, height=842, needs_ocr=True, n_chars=len(noise), words=tuple(words), tables=(),
                ocr_confidence=0.41, ocr_agreement=agreement)
    return SourceDocument(file_sha256="c" * 64, name="CoA T-2311 scanned.pdf", size_bytes=1, format="pdf", parser="test",
                          parser_version="1", state="read", pages=(page,))


# --- the plan's seven (T77 "Done when") ------------------------------------------------------------------------------


def test_item_read_with_quote():
    doc = _text("release certificate.txt", COA)
    model = Reader({"product-batch": [{"values": [{"value": "EX-2401", "quote": "Batch: EX-2401", "part": "body"}]}]})
    reading = _read(model, doc)
    status = _status(reading, "product-batch")
    assert status.state == "read" and status.reason == ""
    [fact] = [f for f in reading.facts if f.item == "product-batch"]
    assert fact.how == "reader" and fact.fact.field == "product.batch" and fact.fact.value == "EX-2401"
    assert fact.fact.quote == "Batch: EX-2401" and fact.fact.file == ""
    assert fact.position.part == "body" and fact.position.line == 3 and fact.fact.part == "body"
    # every item of the file's checklist has its outcome, each once, in the checklist's order; code typed the file, so
    # the reader was not asked its type
    asked = [i.id for i in checklists().for_types(("certificate_of_analysis",))]
    assert [s.item for s in reading.items] == asked
    assert reading.kind == "first" and reading.doc_types == ("certificate_of_analysis",)
    assert reading.reader.prompt_version == READ_PROMPT_VERSION and reading.reader.lines_version == LINES_VERSION
    assert reading.reader.checklist_version == checklists().version and reading.reader.models == ("scripted/reader-v1",)
    assert reading.calls == len(model.requests) and reading.cost_usd == 0.0
    assert not any(t["function"]["name"] == "submit_types" for _m, tools in model.requests for t in tools)


def test_not_in_file_with_searched_parts():
    doc = _text("release certificate.txt", COA)
    # a part the file does not have is refused and asked once more
    model = Reader({"api-batch": [{"not_in_file": True, "searched": ["p9"]}, {"not_in_file": True, "searched": ["body"]}]})
    got = read_items(model, doc, doc.file_sha256, checklists().for_types(("certificate_of_analysis",)),
                     log_step=lambda s: None)
    status = next(s for s in got.statuses if s.item == "api-batch")
    assert status.state == "not_in_file" and status.searched == ("body",)
    assert model.asked["api-batch"] == 2
    assert not [f for f in got.facts if f.item == "api-batch"]
    assert got.calls == len(model.requests)


def test_code_filled_items_are_not_asked():
    doc = _real(SYNOPSIS_1)
    model = Reader(part="p1")
    reading = _read(model, doc)
    item = next(i for i in checklists().for_types(("csr_synopsis",)) if i.id == "statistical-set")
    # code read project 1's PK population (T76); the model was never asked it, by id or by its description
    status = _status(reading, "statistical-set")
    assert status.state == "read"
    [fact] = [f for f in reading.facts if f.item == "statistical-set"]
    assert fact.how == "code" and fact.fact.value == "22 subjects with evaluable profiles in both periods."
    assert "statistical-set" not in model.asked
    sent = model.text()
    assert "statistical-set" not in sent and item.description not in sent
    # every other item was asked, and each has its outcome
    assert {s.item for s in reading.items} == {i.id for i in checklists().for_types(("csr_synopsis",))}
    assert set(model.asked) == {s.item for s in reading.items} - {"statistical-set"}


def test_prompt_has_no_context():
    path = "Clients/Zeta-Pharma/question-7/CMC/release certificate.txt"
    doc = _text(path, COA)
    model = Reader()
    _read(model, doc)
    sent = model.text()
    # no path, no file name, no question card or triage in anything the model was sent; the file is "this-file"
    for word in (path, "Zeta-Pharma", "question-7", "release certificate", doc.name):
        assert word not in sent
    assert "this-file" in sent
    # the open pass (T78) is sent the room's own fact fields, the same for every file; one of them speaks of "products"
    # (product.composition_change), which is the vocabulary, not the question card's products
    for words in FIELDS.values():
        sent = sent.replace(json.dumps(words, ensure_ascii=False)[1:-1], "")
    assert "The question" not in sent and "products" not in sent.lower()
    # a triage topic is not named (those that are also table kinds are the tool schema's vocabulary, not a triage)
    assert not [t for t in TOPICS if "_" in t and t not in get_args(TableKind) and t in sent] and "topics" not in sent
    # nothing to pass them by: the reader takes the file, its content hash and the checklists, nothing of a project
    for fn in (read_file, read_items, classify, second_reading, open_pass):
        assert not {"question", "card", "triage", "topics", "products", "path", "project"} & set(inspect.signature(fn).parameters)
    # the instructions are the same for every file and every group of items: one for the items (both readings), one for
    # the open pass
    other = Reader()
    _read(other, _text("syn.txt", SYNOPSIS))
    systems = {m[0]["content"] for m, _t in model.requests + other.requests}
    assert systems == {checklist_reader.READ_SYSTEM, checklist_reader.OPEN_SYSTEM}


@pytest.mark.parametrize("again", [
    {"values": [{"value": "22 subjects", "quote": "PK population: 22 subjects", "part": "body"}]},
    {"not_in_file": True, "searched": ["body"]},          # a value was found and refused: absence is not taken after it
])
def test_refused_fact_reasked_once_then_unreadable(again):
    doc = _text("syn.txt", SYNOPSIS)
    count = {"values": [{"value": "22 subjects", "quote": "PK population: 22 subjects", "part": "body"}]}
    model = Reader({"statistical-set": [count, again]})
    reading = _read(model, doc)
    # code did not read it (a bare count is refused for code as for the model, T76), so the reader asked it
    problem = check_fact(Fact(field="study.statistical_set", value="22 subjects", quote="PK population: 22 subjects"), doc,
                         file="this-file", sha256=doc.file_sha256).problem
    assert problem
    assert model.asked["statistical-set"] == 2
    told = [m["content"] for msgs, _t in model.requests for m in msgs if m["role"] == "tool"]
    assert any(problem in t for t in told)                # the re-ask names the problem
    status = _status(reading, "statistical-set")
    assert status.state == "unreadable" and problem in status.reason and "22 subjects" in status.reason
    assert not [f for f in reading.facts if f.item == "statistical-set"]


def test_scanned_coa_is_unreadable_not_absent():
    # project 1's scanned CoA as the room reads it with no OCR engine: a page with no words; nothing is asked
    doc = _real(SCANNED_COA_1)
    model = Reader(part="p1")
    reading = _read(model, doc)
    items = checklists().for_types(("certificate_of_analysis",))
    assert reading.doc_types == ("certificate_of_analysis",)
    assert [s.item for s in reading.items] == [i.id for i in items]
    assert all(s.state == "unreadable" and "p1" in s.reason and "could not be read reliably" in s.reason
               for s in reading.items)
    assert {i.id for i in items if i.required} <= {s.item for s in reading.items}
    assert model.requests == [] and reading.calls == 0 and reading.facts == ()
    # read by OCR into noise the readings of which disagree: not sent to the model either
    model = Reader(part="p1")
    reading = _read(model, _ocr_page(0.5))
    assert model.requests == [] and {s.state for s in reading.items} == {"unreadable"}
    # read by OCR into noise graded partial: the model is asked; what it does not find there is unreadable, never absent
    model = Reader(part="p1")
    reading = _read(model, _ocr_page(0.8))
    assert model.requests
    assert {s.state for s in reading.items} == {"unreadable"}
    assert all("p1" in s.reason and s.searched == ("p1",) for s in reading.items)


def test_other_type_is_classified_by_the_reader():
    doc = _text("notes.txt", NOTES)
    assert doc_types(doc, name=doc.name).types == ("other",)
    model = Reader({"product-batch": [{"values": [{"value": "EX-2401", "quote": "Batch: EX-2401", "part": "body"}]}]},
                   types=["certificate_of_analysis"])
    reading = _read(model, doc)
    assert reading.doc_types == ("certificate_of_analysis",)
    assert [s.item for s in reading.items] == [i.id for i in checklists().for_types(("certificate_of_analysis",))]
    assert _status(reading, "product-batch").state == "read"
    assert "notes.txt" not in model.text()
    # an answer that is not a document type is refused; the reader's answer alone is never mixed with "other"
    assert classify(Reader(types=["other"]), doc, log_step=lambda s: None) == ("other",)
    assert classify(Reader(types=["csr", "other"]), doc, log_step=lambda s: None) == ("other",)


# --- around them -----------------------------------------------------------------------------------------------------


def test_a_model_that_cannot_answer_stops_the_reading():
    """A reading the model could not finish is never returned in part (Review focus 2: nothing partial is frozen)."""
    class Down(Reader):
        def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ChatResult:
            raise LLMUnavailableError("503 the service is down")

    with pytest.raises(RunPaused):
        _read(Down(), _text("release certificate.txt", COA))


def test_an_item_is_read_whole_or_not_at_all():
    doc = _text("release certificate.txt", COA)
    good = {"value": "EX-2401", "quote": "Batch: EX-2401", "part": "body"}
    made_up = {"value": "EX-2402", "quote": "Batch: EX-2402", "part": "body"}
    model = Reader({"product-batch": [{"values": [good, made_up]}]})
    reading = _read(model, doc)
    status = _status(reading, "product-batch")
    assert status.state == "unreadable" and "EX-2402" in status.reason
    assert not [f for f in reading.facts if f.item == "product-batch"]


def test_a_table_item_is_read_by_its_description():
    times = (0, 1, 2, 4, 8, 12)
    conc = "SUB\tTRT\tPER\t" + "\t".join(f"{t:g}" for t in times) + "\n" + "".join(
        f"{s}\t{t}\t{p}\t0\t{10 + s}\t{20 + s}\t{15 + s}\t{8 + s}\t{3 + s}\n"
        for s in (1, 2, 3, 4) for t, p in (("A", "1"), ("B", "2")))
    doc = _text("conc.tsv", conc)
    table = {"kind": "concentrations", "part": "sheet:conc", "header_lines": [1], "first_line": 2, "last_line": 9,
             "time_unit": "h", "value_unit": "ng/mL", "columns": [{"index": 1, "role": "subject"},
                                                                  {"index": 2, "role": "treatment"},
                                                                  {"index": 3, "role": "period"}]
             + [{"index": 4 + i, "role": "value", "time": t} for i, t in enumerate(times)]}
    short = {**table, "last_line": 30}                       # lines the sheet does not have: refused, asked once more
    item = next(i for i in checklists().for_types(("concentration_listing",)) if i.id == "concentrations-table")
    model = Reader({item.id: [{"tables": [short]}, {"tables": [table]}]}, part="sheet:conc")
    got = read_items(model, doc, doc.file_sha256, [item], log_step=lambda s: None)
    assert [s.state for s in got.statuses] == ["read"] and model.asked[item.id] == 2
    [desc] = got.tables
    assert desc.kind == "concentrations" and desc.file == "" and desc.last_line == 9 and got.facts == ()


def test_the_prompt_is_pinned_to_its_version():
    """A change to what the reader sends (its instructions or its tools) is a new READ_PROMPT_VERSION: the version keys
    the frozen reading. Change both together, and this hash. read-2 (T78): the second reading's asks and the open
    pass. read-3 (T80): A9's check of the tables and the reader's one re-ask."""
    assert READ_PROMPT_VERSION == "read-3"
    assert checklist_reader.prompt_sha256() == PROMPT_SHA256


PROMPT_SHA256 = "9806f90d928d00f13cba0b4d2c9e724f314cbc658b6100180f33ad6e7f394839"


# --- T78: the second agreeing reading of the required items, and the open pass ------------------------------------------

# a synopsis that writes the LLOQ twice, with two values, and a half-life its checklist does not ask
SYNOPSIS_2 = SYNOPSIS + "Lower limit of quantification (method validation): 0.5 ng/mL\nElimination half-life: 6.2 h\n"
LLOQ_1 = {"value": "1.0", "unit": "ng/mL", "quote": "LLOQ: 1.0 ng/mL", "part": "body"}
LLOQ_1_AGAIN = {"value": "1.0 ng/mL", "quote": "LLOQ: 1.0 ng/mL", "part": "body"}       # the same value, written otherwise
LLOQ_05 = {"value": "0.5", "unit": "ng/mL", "quote": "Lower limit of quantification (method validation): 0.5 ng/mL",
           "part": "body"}
HALF_LIFE = {"field": "adme.half_life", "value": "6.2", "unit": "h", "quote": "Elimination half-life: 6.2 h",
             "part": "body"}
TIMES = (0, 1, 2, 4, 8, 12)
CONC = "SUB\tTRT\tPER\t" + "\t".join(f"{t:g}" for t in TIMES) + "\n" + "".join(
    f"{s}\t{t}\t{p}\t0\t{10 + s}\t{20 + s}\t{15 + s}\t{8 + s}\t{3 + s}\n" for s in (1, 2, 3, 4) for t, p in (("A", "1"), ("B", "2")))
CONC_TABLE = {"kind": "concentrations", "part": "sheet:conc", "header_lines": [1], "first_line": 2, "last_line": 9,
              "time_unit": "h", "value_unit": "ng/mL",
              "columns": [{"index": 1, "role": "subject"}, {"index": 2, "role": "treatment"}, {"index": 3, "role": "period"}]
              + [{"index": 4 + i, "role": "value", "time": t} for i, t in enumerate(TIMES)]}


class Second(Reader):
    provider, model = "scripted", "second-v1"


def _required(types: tuple[str, ...] = ("csr_synopsis",)) -> list[str]:
    return [i.id for i in checklists().for_types(types) if i.required]  # type: ignore[arg-type]


def _second_requests(model: Reader) -> list[list[dict[str, Any]]]:
    head = checklist_reader.SECOND_HEAD.format(file="this-file")
    return [m for m, _t in model.requests if head in m[1]["content"]]


@pytest.mark.req("T78")
def test_agreeing_second_reading_keeps_read():
    doc = _text("syn.txt", SYNOPSIS_2)
    model = Reader({"lloq": [{"values": [LLOQ_1]}]}, second={"lloq": [{"values": [LLOQ_1_AGAIN]}]})
    reading = _read(model, doc)
    status = _status(reading, "lloq")
    assert status.state == "read" and status.reason == "" and status.values == ()
    # the first reading's fact is kept as written; the second reading only confirmed it
    [fact] = [f for f in reading.facts if f.item == "lloq"]
    assert fact.how == "reader" and (fact.fact.value, fact.fact.unit) == ("1.0", "ng/mL")
    assert model.asked["lloq"] == 1 and model.asked_second["lloq"] == 1
    # an independent conversation: it starts anew (no turn of the first reading in it), the items in reverse order, each
    # asked in other words; the checklist's own description (owner-approved) is kept word for word
    [start, *_] = _second_requests(model)
    assert [m["role"] for m in start] == ["system", "user"]
    assert model.second_order == [list(reversed(_required()))]
    item = next(i for i in checklists().for_types(("csr_synopsis",)) if i.id == "lloq")
    first_line = next(ln for ln in model.requests[0][0][1]["content"].splitlines() if ln.startswith("- "))
    assert first_line not in start[1]["content"] and item.description in start[1]["content"]
    # an item both readings say is not in the file stays so, with the parts they searched
    assert _status(reading, "dose").state == "not_in_file" and _status(reading, "dose").searched == ("body",)
    assert reading.calls == len(model.requests)


@pytest.mark.req("T78")
def test_disagreeing_second_reading_keeps_both():
    doc = _text("syn.txt", SYNOPSIS_2)
    model = Reader({"lloq": [{"values": [LLOQ_1]}]}, second={"lloq": [{"values": [LLOQ_05]}]})
    reading = _read(model, doc)
    status = _status(reading, "lloq")
    assert status.state == "readings_disagree" and len(status.values) == 2
    assert [(v.how, v.fact.value) for v in status.values] == [("reader", "1.0"), ("second", "0.5")]
    assert all(v.fact.quote and v.position.part == "body" and v.position.line and v.fact.file == "" for v in status.values)
    assert "1.0" in status.reason and "0.5" in status.reason
    # no value is chosen: neither is a fact of the reading, so neither reaches a project's extraction
    assert not [f for f in reading.facts if f.item == "lloq" or f.fact.field == "study.lloq"]
    extraction = to_extraction(reading, "Clinical/syn.txt")
    assert not [f for f in extraction.facts if f.field == "study.lloq"] and "study.lloq" not in extraction.not_found


@pytest.mark.req("T78")
def test_second_reading_only_required():
    doc = _text("syn.txt", SYNOPSIS_2)
    items = checklists().for_types(("csr_synopsis",))
    model = Reader()
    _read(model, doc)
    required = set(_required())
    assert set(model.asked_second) == required and set(model.asked_second.values()) == {1}
    assert {i.id for i in items if not i.required} <= set(model.asked) - set(model.asked_second)
    # second_reading itself, given every item, asks only the required ones, each answer read "second"
    direct = Reader({"lloq": [{"values": [LLOQ_1]}]})
    got = second_reading(direct, doc, doc.file_sha256, items, log_step=lambda s: None)
    assert [s.item for s in got.statuses] == [i.id for i in items if i.required]
    assert set(direct.asked_second) == required and not direct.asked and [f.how for f in got.facts] == ["second"]
    assert got.calls == len(direct.requests)
    # an item code read is read once, by code; an item already unreadable is a person's: neither is asked again
    real = Reader(part="p1")
    _read(real, _real(SYNOPSIS_1))
    assert "statistical-set" not in real.asked_second and real.asked_second
    count = {"values": [{"value": "22 subjects", "quote": "PK population: 22 subjects", "part": "body"}]}
    refused = Reader({"statistical-set": [count]})
    reading = _read(refused, doc)
    assert _status(reading, "statistical-set").state == "unreadable" and "statistical-set" not in refused.asked_second


@pytest.mark.req("T78")
def test_open_pass_adds_unlisted_facts_and_tables():
    doc = _text("syn.txt", SYNOPSIS_2)
    made_up = {"field": "adme.fu", "value": "0.97", "quote": "Fraction unbound: 0.97", "part": "body"}
    model = Reader({"lloq": [{"values": [LLOQ_1]}]},
                   open_=[{"facts": [HALF_LIFE, {**LLOQ_1, "field": "study.lloq"}, made_up]}, {"facts": [made_up]}])
    reading = _read(model, doc)
    # a fact the checklist does not ask is added, read "open", with its place and no item; the LLOQ already read is not
    # added twice; a fact code refuses is asked once more, then not kept
    [half_life] = [f for f in reading.facts if f.how == "open"]
    assert half_life.item == "" and half_life.fact.field == "adme.half_life" and half_life.fact.value == "6.2"
    assert half_life.position == Position(part="body", line=6) and half_life.fact.file == ""
    assert [f.how for f in reading.facts if f.fact.field == "study.lloq"] == ["reader"]
    assert not [f for f in reading.facts if f.fact.field == "adme.fu"]
    assert _status(reading, "lloq").state == "read"
    # the open pass is context-free: the file is this-file, and it is told what was read already
    opened = [m for m, t in model.requests if any(x["function"]["name"] == "submit_open" for x in t)]
    assert opened and opened[0][0]["content"] == checklist_reader.OPEN_SYSTEM
    assert "- study.lloq: 1.0 ng/mL (body L4)" in opened[0][1]["content"] and "syn.txt" not in json.dumps(opened)
    # a file of no listed type is read by the open pass alone: its tables, each with no path
    conc = _text("conc.tsv", CONC)
    model = Reader(types=["other"], open_=[{"tables": [CONC_TABLE]}])
    reading = _read(model, conc)
    assert reading.doc_types == ("other",) and reading.items == () and not model.asked
    [table] = reading.tables
    assert table.kind == "concentrations" and table.file == "" and (table.first_line, table.last_line) == (2, 9)
    got = open_pass(Reader(open_=[{"tables": [CONC_TABLE]}]), conc, conc.file_sha256, known=(), log_step=lambda s: None)
    assert got.tables == reading.tables and got.facts == () and got.calls == 2


def _fact(field: str, value: str, unit: str = "", subject: str = "", line: int = 1) -> ReadFact:
    return ReadFact(fact=Fact(field=field, value=value, unit=unit, subject=subject, quote=f"{value} {unit}".strip()),
                    how="reader", position=Position(part="body", line=line))


def _table(**change: Any) -> TableDescription:
    base = {"file": "", "kind": "concentrations", "part": "sheet:conc", "first_line": 2, "last_line": 9,
            "columns": [ColumnSpec(index=1, role="subject"), ColumnSpec(index=4, role="value", time=0.5)]}
    return TableDescription(**{**base, **change})


@pytest.mark.req("T78")
def test_same_value_rules():
    # a count with or without its word; a subject set in any order; a number with its unit in the value or apart
    assert same_value(_fact("study.n_dosed", "22 subjects"), _fact("study.n_dosed", "22"), "number_unit")
    assert same_value(_fact("study.statistical_set", "22 subjects"), _fact("study.statistical_set", "22"), "subjects")
    assert same_value(_fact("study.excluded_subjects", "001, 002"), _fact("study.excluded_subjects", "002 and 001"),
                      "subjects")
    assert same_value(_fact("substance.mw", "165.62 g/mol"), _fact("substance.mw", "165.620", "g/mol"), "number_unit")
    # units as code knows them: spelled otherwise, or converted exactly within time and concentration
    assert same_value(_fact("study.washout", "7", "days"), _fact("study.washout", "7 d"), "number_unit")
    assert same_value(_fact("study.lloq", "1", "µg/mL"), _fact("study.lloq", "1000", "ng/mL"), "number_unit")
    assert same_value(_fact("study.meal_times", "0.5", "h"), _fact("study.meal_times", "30", "min"), "number_unit")
    # text after case and spacing
    assert same_value(_fact("study.design", "Randomised,  open-label crossover"),
                      _fact("study.design", "randomised, open-label CROSSOVER"), "text")
    # and what is not the same
    assert not same_value(_fact("study.n_dosed", "22"), _fact("study.n_dosed", "24 subjects"), "number_unit")
    assert not same_value(_fact("study.excluded_subjects", "001, 002"), _fact("study.excluded_subjects", "001, 003"),
                          "subjects")
    assert not same_value(_fact("study.excluded_subjects", "7"), _fact("study.excluded_subjects", "007"), "subjects")
    assert not same_value(_fact("substance.mw", "165.62 g/mol"), _fact("substance.mw", "165.6 g/mol"), "number_unit")
    assert not same_value(_fact("study.dose", "500", "mg"), _fact("study.dose", "500", "g"), "number_unit")
    assert not same_value(_fact("study.lloq", "1", "ng/mL"), _fact("study.lloq", "1", "nmol/L"), "number_unit")
    assert not same_value(_fact("study.dose", "2 x 50 mg"), _fact("study.dose", "2 x 100 mg"), "number_unit")
    assert not same_value(_fact("study.fasting", "fasted"), _fact("study.fasting", "not fasted"), "text")
    assert not same_value(_fact("study.dose", "500 mg", subject="A"), _fact("study.dose", "500 mg", subject="B"),
                          "number_unit")
    assert same_value(_fact("study.dose", "500 mg", subject="A"), _fact("study.dose", "500 mg"), "number_unit")
    assert not same_value(_fact("study.lloq", "1.0 ng/mL"), _fact("study.analyte", "1.0 ng/mL"), "number_unit")
    # a unit only one reading gives: no difference in the same place, a person's from two places (another unit?)
    assert same_value(_fact("substance.mw", "165.62"), _fact("substance.mw", "165.62", "g/mol"), "number_unit")
    assert not same_value(_fact("study.lloq", "1.0"), _fact("study.lloq", "1.0", "µg/mL", line=5), "number_unit")
    # a bound however it is spaced
    assert same_value(_fact("substance.solubility", "> 20 mg/mL"), _fact("substance.solubility", ">20", "mg/mL"),
                      "number_unit")
    # a table by its kind, its place and lines, and each column's role (and time)
    assert same_value(_table(), _table(columns=[ColumnSpec(index=4, role="value", time=0.50, label="0.5 h"),
                                                ColumnSpec(index=1, role="subject")]), "table")
    assert not same_value(_table(), _table(last_line=10), "table")
    assert not same_value(_table(), _table(part="sheet:other"), "table")
    assert not same_value(_table(), _table(columns=[ColumnSpec(index=1, role="treatment"),
                                                    ColumnSpec(index=4, role="value", time=0.5)]), "table")
    assert not same_value(_table(), _table(columns=[ColumnSpec(index=1, role="subject"),
                                                    ColumnSpec(index=4, role="value", time=1.0)]), "table")
    assert not same_value(_table(), _fact("study.lloq", "1"), "table")


# --- around them (T78) -------------------------------------------------------------------------------------------------


@pytest.mark.req("T78")
def test_a_value_missed_once_is_not_passed():
    """A value one reading found and the other did not is a person's: never taken as read, never as absent."""
    doc = _text("syn.txt", SYNOPSIS_2)
    missed_first = Reader(second={"lloq": [{"values": [LLOQ_1]}]})
    status = _status(_read(missed_first, doc), "lloq")
    assert status.state == "readings_disagree" and [v.how for v in status.values] == ["second"]
    assert status.searched == ("body",) and "first reading did not find it" in status.reason
    missed_second = Reader({"lloq": [{"values": [LLOQ_1]}]}, second={})
    reading = _read(missed_second, doc)
    status = _status(reading, "lloq")
    assert status.state == "readings_disagree" and [v.how for v in status.values] == ["reader"]
    assert "second reading did not find it" in status.reason
    assert not [f for f in reading.facts if f.fact.field == "study.lloq"]


@pytest.mark.req("T78")
def test_two_code_values_for_one_item_disagree():
    """Code reads two analysis sets for one item (T76's warning): a person chooses, code picks neither. A molecular
    weight's salt and base, two values code tells apart by their form, stay read."""
    doc = _text("sets.txt", "Clinical Study Report Synopsis: EX-02\n"
                            "PK population: 22 subjects with evaluable profiles in both periods.\n"
                            "Per-protocol set: 20 subjects with no major protocol deviation.\n")
    model = Reader()
    reading = _read(model, doc)
    status = _status(reading, "statistical-set")
    assert status.state == "readings_disagree" and [v.how for v in status.values] == ["code", "code"]
    assert {v.fact.value[:2] for v in status.values} == {"22", "20"}
    assert not [f for f in reading.facts if f.item == "statistical-set"] and "statistical-set" not in model.asked
    # the same two sets read by the model (code reads no labelled row here), in both readings, are not two facts either
    pk = "The PK analysis included 22 subjects with evaluable profiles in both periods."
    pp = "The per-protocol analysis included 20 subjects with no major protocol deviation."
    words = _text("sets.txt", f"Clinical Study Report Synopsis: EX-02\n{pk}\n{pp}\n")
    model = Reader({"statistical-set": [{"values": [{"value": pk[25:-1], "quote": pk, "part": "body"},
                                                    {"value": pp[35:-1], "quote": pp, "part": "body"}]}]})
    reading = _read(model, words)
    status = _status(reading, "statistical-set")
    assert model.asked["statistical-set"] == 1 and model.asked_second["statistical-set"] == 1
    assert status.state == "readings_disagree" and "the reader read 2 values" in status.reason
    assert not [f for f in reading.facts if f.item == "statistical-set"]
    mw = _read(Reader(part="p1"), _real("CMC/Drug substance summary metformin hydrochloride.pdf"))
    assert _status(mw, "substance-mw").state == "read"
    assert [(f.fact.value, f.fact.note) for f in mw.facts if f.item == "substance-mw"] == [("165.62", "hydrochloride"),
                                                                                         ("129.16", "free base")]


@pytest.mark.req("T78")
def test_an_open_fact_that_differs_from_a_listed_item_goes_to_a_person():
    doc = _text("syn.txt", SYNOPSIS_2)
    model = Reader({"lloq": [{"values": [LLOQ_1]}]}, open_=[{"facts": [{**LLOQ_05, "field": "study.lloq"}]}])
    reading = _read(model, doc)
    status = _status(reading, "lloq")
    assert status.state == "readings_disagree" and [(v.how, v.fact.value) for v in status.values] == [("reader", "1.0"),
                                                                                                       ("open", "0.5")]
    assert "open pass" in status.reason
    assert not [f for f in reading.facts if f.fact.field == "study.lloq"]
    # a fact on the field of an item answered by a table is no value of that table: it stays an open fact
    be = {"field": "study.be_result", "value": "6.2", "unit": "h", "quote": "Elimination half-life: 6.2 h", "part": "body"}
    reading = _read(Reader(open_=[{"facts": [be]}]), doc)
    assert _status(reading, "be-results").state == "not_in_file"
    assert [f.how for f in reading.facts if f.fact.field == "study.be_result"] == ["open"]


@pytest.mark.req("T78")
def test_a_second_model_reads_the_second_time():
    doc = _text("syn.txt", SYNOPSIS_2)
    model, second = Reader({"lloq": [{"values": [LLOQ_1]}]}), Second({"lloq": [{"values": [LLOQ_1_AGAIN]}]})
    reading = _read(model, doc, second=second)
    assert _status(reading, "lloq").state == "read"
    assert not _second_requests(model) and _second_requests(second) and set(second.asked_second) == set(_required())
    assert reading.reader.models == ("scripted/reader-v1", "scripted/second-v1")
    assert reading.calls == len(model.requests) + len(second.requests)
