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
from modeler_agents.dataroom.checklist_reader import READ_PROMPT_VERSION, classify, read_file, read_items
from modeler_agents.dataroom.run import RunPaused
from modeler_agents.llm import ChatResult, LLMUnavailableError, ToolCall
from modeler_intake.room import LINES_VERSION
from modeler_intake.room import read_file as parse
from modeler_intake.room_specs import TOPICS, Fact, TableKind
from modeler_intake.source_model import Page, SourceDocument, Word
from modeler_project.dataroom.doc_types import doc_types
from modeler_project.dataroom.extract import check_fact
from modeler_project.dataroom.file_readings import FileReading, ItemStatus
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
    re-ask in the same conversation it answers only the items the tool's answer names. It keeps every request."""

    provider, model = "scripted", "reader-v1"

    def __init__(self, answers: dict[str, list[dict[str, Any]]] | None = None, *, part: str = "body",
                 types: list[str] | None = None):
        self.answers = {k: list(v) for k, v in (answers or {}).items()}
        self.part = part
        self.types = types
        self.requests: list[tuple[list[dict[str, Any]], list[dict[str, Any]]]] = []
        self.asked: Counter[str] = Counter()

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ChatResult:
        self.requests.append((copy.deepcopy(messages), copy.deepcopy(tools)))
        last = messages[-1]
        if last["role"] == "tool" and str(last["content"]).startswith("saved"):
            return ChatResult(content="DONE", tool_calls=(), finish_reason="stop", usage={}, model=self.model)
        names = [t["function"]["name"] for t in tools]
        if "submit_types" in names:
            return _call("submit_types", {"types": self.types})
        ids = re.findall(r"(?m)^- ([a-z0-9-]+) \(", messages[1]["content"])
        if last["role"] == "tool":
            ids = [i for i in ids if f"- {i}:" in last["content"]]
        answers = []
        for i in ids:
            self.asked[i] += 1
            queue = self.answers.get(i)
            answer = (queue.pop(0) if len(queue) > 1 else queue[0]) if queue else {"not_in_file": True,
                                                                                   "searched": [self.part]}
            answers.append({"item": i, **answer})
        return _call("submit_items", {"answers": answers})

    def text(self) -> str:
        """Everything the model was sent: every message and every tool's name, description and schema."""
        return "\n".join(json.dumps(m, ensure_ascii=False) + json.dumps(t, ensure_ascii=False) for m, t in self.requests)


def _call(name: str, arguments: dict[str, Any]) -> ChatResult:
    return ChatResult(content="", tool_calls=(ToolCall(id="c1", name=name, arguments=arguments,
                                                       raw_arguments=json.dumps(arguments)),),
                      finish_reason="tool_calls", usage={}, model=Reader.model)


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
    assert "The question" not in sent and "products" not in sent.lower()
    # a triage topic is not named (those that are also table kinds are the tool schema's vocabulary, not a triage)
    assert not [t for t in TOPICS if "_" in t and t not in get_args(TableKind) and t in sent] and "topics" not in sent
    # nothing to pass them by: the reader takes the file, its content hash and the checklists, nothing of a project
    for fn in (read_file, read_items, classify):
        assert not {"question", "card", "triage", "topics", "products", "path", "project"} & set(inspect.signature(fn).parameters)
    # the instructions are the same for every file and every group of items
    other = Reader()
    _read(other, _text("syn.txt", SYNOPSIS))
    systems = {m[0]["content"] for m, _t in model.requests + other.requests}
    assert len(systems) == 1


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
    the frozen reading. Change both together, and this hash."""
    assert READ_PROMPT_VERSION == "read-1"
    assert checklist_reader.prompt_sha256() == PROMPT_SHA256


PROMPT_SHA256 = "e5361d4bad09400caa87db41de6fa5489855a96531f572c890a80139720e2641"
