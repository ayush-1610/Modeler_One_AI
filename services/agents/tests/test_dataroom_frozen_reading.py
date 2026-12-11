"""T79: the room reads through frozen readings (spec 2026-12-10 §5.1, plan 2026-12-11 §T79 and Review focus 1-2). A
file is read once per tenant; another project with the same bytes, under another path and with another question, uses
that reading with no model call and the same facts; another tenant reads again; a project's extraction from before the
switch is kept as it was; a run stopped in the middle of a file freezes nothing of it; `redo` never reads a frozen file
again; the estimate counts a file with a frozen reading as free; the send records the readings it rests on. Scripted
fakes only; no paid model is called."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

from modeler_agents.dataroom import cost, frozen, run_room
from modeler_agents.dataroom.cost import estimate, files_to_do, reader_conversations
from modeler_agents.llm import ChatResult, ToolCall
from modeler_agents.spend import BudgetCapReached
from modeler_intake.room import document_parts
from modeler_intake.room_specs import Extraction, Fact, FileTriage, QuestionCard
from modeler_project.dataroom import DataRoomStore, reading_checklists, room_view
from modeler_project.dataroom.file_readings import ReadingStore, to_extraction
from modeler_project.dataroom.publish import plan_publication, publication_basis, sent_readings
from modeler_project.store import FileProjectStore
from modeler_project.workspace import Workspace

pytestmark = pytest.mark.req("T79")

NOTES = b"# Notes on EX-02\n\nThe study EX-02 was run in 2020.\nEach subject received 50 mg of Exampleamide.\n"
MEMO = b"# Formulation memo\n\nThe tablet strength is 50 mg.\n"
# what the open pass finds in each file (the files are typed "other" by code: no checklist, the open pass reads them)
FOUND = {"Each subject received": {"field": "study.dose", "subject": "EX-02", "value": "50", "unit": "mg",
                                   "quote": "Each subject received 50 mg of Exampleamide."},
         "The tablet strength": {"field": "product.strength", "value": "50", "unit": "mg",
                                 "quote": "The tablet strength is 50 mg."}}
OPUS = {"A8": ("anthropic", "claude-opus-5-5")}


class Reader:
    """A chat model that answers the checklist reader: "other" when asked to type the file, every item not in the file,
    and the open pass from `FOUND` by the file's own words (the reader names no path). It counts every call and the
    conversations by their submit tool; `spent` raises the paid cap's refusal on the open pass (a run stopped mid-file)."""

    provider, model = "scripted", "reader-v1"

    def __init__(self, spent: bool = False):
        self.calls = 0
        self.asked: list[str] = []
        self.texts: list[str] = []
        self.spent = spent

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ChatResult:
        self.calls += 1
        self.texts.append(json.dumps(messages))
        last = messages[-1]
        if last["role"] == "tool" and str(last["content"]).startswith("saved"):
            return ChatResult(content="DONE", tool_calls=(), finish_reason="stop", usage={}, model=self.model)
        submit = next(t["function"]["name"] for t in tools if t["function"]["name"].startswith("submit_"))
        self.asked.append(submit)
        task = messages[1]["content"]
        if submit == "submit_types":
            answer: dict[str, Any] = {"types": ["other"]}
        elif submit == "submit_open":
            if self.spent:
                raise BudgetCapReached("run", 1.0, 1.25)
            answer = {"facts": [f for words, f in FOUND.items() if words in task], "tables": []}
        else:
            answer = {"answers": []}
        return ChatResult(content="", tool_calls=(ToolCall(id=f"c{self.calls}", name=submit, arguments=answer,
                                                           raw_arguments=json.dumps(answer)),),
                          finish_reason="tool_calls", usage={}, model=self.model)


def _room(root: Path, tenant: str, project: str, files: dict[str, bytes]) -> DataRoomStore:
    store = DataRoomStore(Workspace(FileProjectStore(root), tenant, project))
    for name, data in files.items():
        store.add_upload(name, data, by="user:m")
    run_room(store, chat_for=lambda agent: None, actor="user:m", stages=["read"], use_ocr=False, workers=1)
    return store


def _extract(store: DataRoomStore, model: Reader, **kw: Any) -> dict[str, Any]:
    doc = run_room(store, chat_for=lambda agent: model if agent == "A8" else None, actor="user:m", stages=["extract"],
                   use_ocr=False, **kw)
    return doc


def _sha(store: DataRoomStore, path: str) -> str:
    return next(f.sha256 for f in store.files() if f.path == path)


def _raw(store: DataRoomStore, sha: str) -> bytes:
    return (store.ws.store.root / store.ws.tenant_id / "projects" / store.ws.project_id / "dataroom" / "extractions"
            / f"{sha}.json").read_bytes()


def test_second_project_same_bytes_zero_calls(tmp_path):
    a = _room(tmp_path, "t1", "pA", {"notes.md": NOTES})
    first = Reader()
    doc = _extract(a, first)
    assert doc["state"] == "done", doc["error"]
    assert first.calls > 0 and "submit_open" in first.asked
    sha = _sha(a, "notes.md")
    made, agent = a.extraction(sha)                                       # type: ignore[misc]
    (reading,) = ReadingStore(a.ws).readings(sha)
    assert agent["agent"] == "reader" and agent["reading"] == reading.reading_id == "r001"
    assert [(f.field, f.value, f.unit) for f in made.facts] == [("study.dose", "50", "mg")]
    assert "notes.md" not in "".join(first.texts)                         # the reader never names the path

    # project B: the same bytes under another path, another question
    b = _room(tmp_path, "t1", "pB", {"copies/EX-02 notes (2).md": NOTES})
    b.set_question(QuestionCard(question="Does food change Exampleamide's exposure?"), by="user:m", confirmed=True)
    again = Reader()
    doc = _extract(b, again)
    assert doc["state"] == "done", doc["error"]
    assert again.calls == 0                                               # the model is never called
    got, agent_b = b.extraction(sha)                                      # type: ignore[misc]
    assert agent_b["reading"] == reading.reading_id
    assert got.file == "copies/EX-02 notes (2).md"
    assert got.facts == [f.model_copy(update={"file": got.file}) for f in made.facts]     # the same facts, but the file
    assert got.tables == [t.model_copy(update={"file": got.file}) for t in made.tables]
    assert ReadingStore(b.ws).used(sha, "pB") == reading and len(ReadingStore(b.ws).readings(sha)) == 1
    assert "1 from a frozen reading (no model call)" in {s["id"]: s["note"] for s in doc["stages"]}["extract"]


def test_other_tenant_reads_again(tmp_path):
    a = _room(tmp_path, "t1", "p1", {"notes.md": NOTES})
    _extract(a, Reader())
    other = _room(tmp_path, "t2", "p1", {"notes.md": NOTES})
    reader = Reader()
    doc = _extract(other, reader)
    assert doc["state"] == "done", doc["error"]
    assert reader.calls > 0                                               # readings are never shared across tenants
    sha = _sha(other, "notes.md")
    (theirs,) = ReadingStore(other.ws).readings(sha)
    (ours,) = ReadingStore(a.ws).readings(sha)
    assert theirs.kind == ours.kind == "first" and theirs.read_at != ours.read_at


def _before_the_switch(store: DataRoomStore, path: str) -> tuple[str, Extraction]:
    """An A8 extraction stored the way every project before T79 holds one: per question, with its path and the card's
    checklist ids not found."""
    sha = _sha(store, path)
    part = document_parts(store.doc(sha))[0].name                         # type: ignore[arg-type]
    old = Extraction(file=path, not_found=["c3"], facts=[
        Fact(field="study.dose", subject="EX-02", value="50", unit="mg", file=path, part=part, product="test product",
             quote="Each subject received 50 mg of Exampleamide.")])
    store.put_extraction(old, sha, agent={"agent": "A8", "model": "Nemotron Ultra", "identity": "nvidia/nemotron",
                                          "prompt": "dataroom-7"})
    return sha, old


def test_existing_project_keeps_its_facts(tmp_path):
    store = _room(tmp_path, "t1", "p1", {"notes.md": NOTES})
    sha, old = _before_the_switch(store, "notes.md")
    before = _raw(store, sha)
    reader = Reader()
    doc = _extract(store, reader)
    assert doc["state"] == "done", doc["error"]
    assert reader.calls == 0                                              # no model call
    assert _raw(store, sha) == before                                     # its extraction not written again: unchanged
    (imported,) = ReadingStore(store.ws).readings(sha)
    assert imported.kind == "imported" and imported.project == "p1" and imported.calls == 0
    assert ReadingStore(store.ws).used(sha, "p1") == imported
    assert to_extraction(imported, "notes.md") == old                     # the reading holds exactly those facts
    assert imported.reader.models == ("nvidia/nemotron",) and "A8 dataroom-7" in imported.reader.reader_version
    # a second run: still nothing asked, nothing changed
    again = Reader()
    _extract(store, again)
    assert again.calls == 0 and _raw(store, sha) == before and len(ReadingStore(store.ws).readings(sha)) == 1


def test_imported_not_offered_to_new_projects(tmp_path):
    old = _room(tmp_path, "t1", "p1", {"notes.md": NOTES})
    sha, _old = _before_the_switch(old, "notes.md")
    _extract(old, Reader())
    new = _room(tmp_path, "t1", "p2", {"notes.md": NOTES})
    reader = Reader()
    doc = _extract(new, reader)
    assert doc["state"] == "done", doc["error"]
    assert reader.calls > 0                                               # read: the imported reading is p1's alone
    readings = ReadingStore(new.ws)
    used = readings.used(sha, "p2")
    assert used is not None and used.kind == "first" and used.project == ""
    assert [r.kind for r in readings.readings(sha)] == ["imported", "first"]
    with pytest.raises(ValueError, match="imported for project p1"):
        readings.accept(sha, "r001", project_id="p2", by="user:m", reason="test")
    # a third project reuses the first reading, never the imported one
    third = _room(tmp_path, "t1", "p3", {"notes.md": NOTES})
    quiet = Reader()
    _extract(third, quiet)
    assert quiet.calls == 0 and readings.used(sha, "p3") == used


def test_interrupted_run_freezes_nothing(tmp_path):
    store = _room(tmp_path, "t1", "p1", {"notes.md": NOTES})
    sha = _sha(store, "notes.md")
    stopped = Reader(spent=True)
    doc = _extract(store, stopped)
    assert doc["state"] == "paused" and doc["pause"]["reason"] == "budget_cap" and doc["pause"]["stage"] == "extract"
    assert "submit_types" in stopped.asked                                # stopped in the middle of the file
    assert ReadingStore(store.ws).readings(sha) == ()                    # nothing partial frozen
    assert store.extraction(sha) is None
    resumed = Reader()
    doc = run_room(store, chat_for=lambda agent: resumed if agent == "A8" else None, actor="user:m", resume="now")
    assert doc["state"] == "done", doc["error"]
    assert resumed.asked[0] == "submit_types" and "submit_open" in resumed.asked     # read whole, from its start
    (reading,) = ReadingStore(store.ws).readings(sha)
    assert reading.kind == "first" and [f.fact.field for f in reading.facts] == ["study.dose"]


def test_redo_does_not_reread_frozen(tmp_path):
    store = _room(tmp_path, "t1", "p1", {"notes.md": NOTES})
    _extract(store, Reader())
    sha = _sha(store, "notes.md")
    before = _raw(store, sha)
    redo = Reader()
    doc = _extract(store, redo, redo=["extract"])
    assert doc["state"] == "done", doc["error"]
    assert redo.calls == 0 and len(ReadingStore(store.ws).readings(sha)) == 1
    assert _raw(store, sha) == before


def test_estimate_frozen_files_free(tmp_path):
    a = _room(tmp_path, "t1", "pA", {"notes.md": NOTES})
    assert [p for p, _c in files_to_do(a)] == ["notes.md"]                # not read yet: counted
    _extract(a, Reader())
    assert files_to_do(a) == []
    b = _room(tmp_path, "t1", "pB", {"other name.md": NOTES, "memo.md": MEMO})
    todo = files_to_do(b)
    assert [p for p, _c in todo] == ["memo.md"]                           # the frozen one costs nothing
    got = estimate(todo, OPUS, {"anthropic"}, calibration=None)
    alone = estimate([t for t in todo if t[0] == "memo.md"], OPUS, {"anthropic"}, calibration=None)
    assert got["files"] == 1 and got["usd"] == alone["usd"] > 0
    # a second reading on a paid model of its own is priced as such, though A8 is free (a file with required items)
    coa = _room(tmp_path, "t1", "pD", {"coa.txt": b"Certificate of Analysis\nProduct: Exampleamide Tablets 50 mg\n"
                                                    b"Batch: EX-2401\nAssay: 99.1 % of label claim\n"})
    todo = files_to_do(coa)
    conv = reader_conversations(coa, todo)
    assert conv["coa.txt"][0] >= 3
    free = {"A8": ("litellm", "qwen-coder")}
    assert estimate(todo, free, {"anthropic"}, calibration=None, reading=conv)["paid"] is False
    second = estimate(todo, free | {"reader_second": OPUS["A8"]}, {"anthropic"}, calibration=None, reading=conv)
    assert second["paid"] and second["usd"] > 0
    assert [a["agent"] for a in second["agents"] if a["paid"]] == ["reader_second"]
    # the same bytes not read yet in a new project, but frozen in the tenant: free too
    c = DataRoomStore(Workspace(FileProjectStore(tmp_path), "t1", "pC"))
    c.add_upload("again.md", NOTES, by="user:m")
    assert files_to_do(c) == []


def test_send_records_reading_ids(tmp_path):
    store = _room(tmp_path, "t1", "p1", {"notes.md": NOTES, "memo.md": MEMO})
    _extract(store, Reader())
    readings = ReadingStore(store.ws)
    expected = {f.sha256: readings.used(f.sha256, "p1").reading_id for f in store.files()}      # type: ignore[union-attr]
    assert len(expected) == 2 and set(expected.values()) == {"r001"}
    view = room_view(store)
    basis = publication_basis(view, plan_publication(view, by="user:m"), hidden=None, readings=sent_readings(store))
    assert basis["readings"] == expected
    # a file the project does not use has no extraction, so the send does not rest on its reading
    notes = _sha(store, "notes.md")
    store.put_triage(FileTriage(path="notes.md", purpose="not_needed", reason="test"), notes)
    (store.ws.store.root / "t1" / "projects" / "p1" / "dataroom" / "extractions" / f"{notes}.json").unlink()
    assert sent_readings(store) == {k: v for k, v in expected.items() if k != notes}
    # an extraction that rests on no reading (from before the switch, sent before any run since) is said, never left out
    old = _room(tmp_path, "t1", "p2", {"notes.md": NOTES})
    sha, _old = _before_the_switch(old, "notes.md")
    assert sent_readings(old) == {sha: "extraction:A8"}


# --- a checklist that gains items (plan T80) --------------------------------------------------------------------------

COA = (b"Certificate of Analysis\nProduct: Exampleamide Tablets 50 mg\nBatch: EX-2401\n"
       b"Manufacturer: Example Pharma, Site North\nAssay: 99.1 % of label claim (limit 95.0-105.0 %)\n")
# the items the certificate's checklist gains
GAINED = ("product-batch", "assay")
ANSWERS = {"product-name": {"value": "Exampleamide Tablets 50 mg", "quote": "Product: Exampleamide Tablets 50 mg"},
           "product-batch": {"value": "EX-2401", "quote": "Batch: EX-2401"},
           "assay": {"value": "99.1", "unit": "%", "quote": "Assay: 99.1 % of label claim (limit 95.0-105.0 %)"}}


class Items(Reader):
    """The scripted reader answering checklist items by their id (`ANSWERS`; any other: not in the file), keeping the ids
    it was asked."""

    def __init__(self):
        super().__init__()
        self.ids: set[str] = set()

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ChatResult:
        names = [t["function"]["name"] for t in tools]
        last = messages[-1]
        if "submit_items" not in names or (last["role"] == "tool" and str(last["content"]).startswith("saved")):
            return super().complete(messages, tools)
        self.calls += 1
        self.asked.append("submit_items")
        ids = re.findall(r"(?m)^- ([a-z0-9-]+) \(", messages[1]["content"])
        self.ids |= set(ids)
        answers = [{"item": i, "values": [{**ANSWERS[i], "part": "body"}]} if i in ANSWERS
                   else {"item": i, "not_in_file": True, "searched": ["body"]} for i in ids]
        arguments = {"answers": answers}
        return ChatResult(content="", tool_calls=(ToolCall(id=f"c{self.calls}", name="submit_items", arguments=arguments,
                                                           raw_arguments=json.dumps(arguments)),),
                          finish_reason="tool_calls", usage={}, model=self.model)


def _checklists_without(monkeypatch, *ids: str):
    """The packaged checklists as they were before the certificate's gained `ids` (an older version of the set)."""
    now = reading_checklists.load_checklists()
    coa = now.by_type["certificate_of_analysis"]
    older = now.model_copy(update={"version": "0.1-before", "by_type": {**now.by_type, "certificate_of_analysis":
                                   coa.model_copy(update={"items": tuple(i for i in coa.items if i.id not in ids)})}})
    _use_checklists(monkeypatch, older)
    return older


def _use_checklists(monkeypatch, sets) -> None:
    for module in (reading_checklists, frozen, cost):
        monkeypatch.setattr(module, "checklists", lambda: sets)


@pytest.mark.req("T80")
def test_additive_reads_only_new_items(tmp_path, monkeypatch):
    _checklists_without(monkeypatch, *GAINED)
    store = _room(tmp_path, "t1", "p1", {"coa.txt": COA})
    first = Items()
    doc = _extract(store, first)
    assert doc["state"] == "done", doc["error"]
    assert "product-name" in first.ids and not first.ids & set(GAINED)
    sha, readings = _sha(store, "coa.txt"), ReadingStore(store.ws)
    base = readings.used(sha, "p1")
    assert base is not None and base.kind == "first"
    before = _raw(store, sha)

    # the set gains two items: the next run asks for those two and nothing else
    _use_checklists(monkeypatch, reading_checklists.load_checklists())
    assert [p for p, _c in files_to_do(store)] == ["coa.txt"]                  # the estimate counts it
    assert reader_conversations(store, files_to_do(store))["coa.txt"] == (3, 3)  # two groups and the second reading
    later = Items()
    doc = _extract(store, later)
    assert doc["state"] == "done", doc["error"]
    assert later.ids == set(GAINED) and "submit_open" not in later.asked and "submit_types" not in later.asked
    assert "1 gained the checklists' new items" in {s["id"]: s["note"] for s in doc["stages"]}["extract"]
    _first, added = readings.readings(sha)
    assert added.kind == "additive" and added.based_on == base.reading_id
    assert added.reader.checklist_version == reading_checklists.load_checklists().version != base.reader.checklist_version
    # the earlier facts, tables and item outcomes are copied unchanged; only the new items are added
    assert added.facts[:len(base.facts)] == base.facts and added.tables[:len(base.tables)] == base.tables
    assert added.items[:len(base.items)] == base.items
    assert {s.item for s in added.items[len(base.items):]} == set(GAINED)
    assert {(f.item, f.fact.value) for f in added.facts[len(base.facts):]} == {("product-batch", "EX-2401"), ("assay", "99.1")}
    # it waits: the project's reading and extraction are as they were
    assert readings.used(sha, "p1") == base and _raw(store, sha) == before
    assert readings.waiting_additive(sha, "p1") == added
    # a further run asks nothing more
    assert files_to_do(store) == []
    again = Items()
    _extract(store, again)
    assert again.calls == 0 and len(readings.readings(sha)) == 2


# --- A9 checks a reading as it is made, once (plan T79 / T80) ---------------------------------------------------------

TSV = b"SUB\tTRT\tPER\t0\t1\t2\n" + b"".join(f"{s}\t{t}\t{p}\t0\t{10 + s}\t{20 + s}\n".encode()
                                              for s in (1, 2) for t, p in (("A", "1"), ("B", "2")))
ISSUE = "column 3 is the period"


def _described(part: str, *, swapped: bool) -> dict[str, Any]:
    """conc.tsv's table: with the treatment and period columns swapped (what A9 finds) or as it should be."""
    roles = ("period", "treatment") if swapped else ("treatment", "period")
    return {"kind": "concentrations", "about": "EX-02", "part": part, "header_lines": [1], "first_line": 2, "last_line": 5,
            "time_unit": "h", "value_unit": "ng/mL",
            "columns": [{"index": 1, "role": "subject"}, {"index": 2, "role": roles[0]}, {"index": 3, "role": roles[1]}]
            + [{"index": 4 + i, "role": "value", "time": t} for i, t in enumerate((0, 1, 2))]}


def _scripted(name: str, submit: str, answer: dict[str, Any], model: str) -> ChatResult:
    return ChatResult(content="", tool_calls=(ToolCall(id=name, name=submit, arguments=answer, raw_arguments=json.dumps(answer)),),
                      finish_reason="tool_calls", usage={}, model=model)


class TableReader:
    """A8's model: types the file "other", gives the open pass's table with two columns swapped, and describes the table
    again when it is sent A9's finding (`submit_tables`, the one re-ask)."""

    provider, model = "scripted", "reader-v1"

    def __init__(self, part: str, fixes: bool = True):
        self.part, self.fixes = part, fixes
        self.asked: list[str] = []
        self.texts: list[str] = []

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ChatResult:
        if messages[-1]["role"] == "tool" and str(messages[-1]["content"]).startswith("saved"):
            return ChatResult(content="DONE", tool_calls=(), finish_reason="stop", usage={}, model=self.model)
        submit = next(t["function"]["name"] for t in tools if t["function"]["name"].startswith("submit_"))
        self.asked.append(submit)
        self.texts.append(messages[1]["content"])
        answer = {"submit_types": {"types": ["other"]},
                  "submit_open": {"facts": [], "tables": [_described(self.part, swapped=True)]},
                  "submit_tables": {"tables": [{"table": 1, **_described(self.part, swapped=not self.fixes)}]}}[submit]
        return _scripted(f"r{len(self.asked)}", submit, answer, self.model)


class Checker:
    """A9's model: finds `ISSUE` with table 1, and notes how many readings were frozen when it was asked."""

    provider, model = "scripted", "checker-v1"

    def __init__(self, root: Path):
        self.root, self.reviews, self.frozen_at_review = root, 0, []

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ChatResult:
        if messages[-1]["role"] == "tool" and str(messages[-1]["content"]).startswith("saved"):
            return ChatResult(content="DONE", tool_calls=(), finish_reason="stop", usage={}, model=self.model)
        self.reviews += 1
        self.frozen_at_review.append(len(list(self.root.glob("*/readings/*/r*.json"))))
        return _scripted("c1", "submit_review", {"tables": [{"table": 1, "ok": False, "issue": ISSUE}]}, self.model)


def _checked_run(store: DataRoomStore, reader: Any, checker: Any, *stages: str) -> dict[str, Any]:
    models = {"A8": reader, "A9": checker}
    return run_room(store, chat_for=lambda agent: models.get(agent), actor="user:m", stages=list(stages), use_ocr=False)


@pytest.mark.req("T80")
def test_a9_checks_a_fresh_reading_once_before_put_and_a_frozen_one_never(tmp_path):
    a = _room(tmp_path, "t1", "pA", {"conc.tsv": TSV})
    sha = _sha(a, "conc.tsv")
    part = document_parts(a.doc(sha))[0].name                              # type: ignore[arg-type]
    reader, checker = TableReader(part), Checker(tmp_path)
    doc = _checked_run(a, reader, checker, "extract", "check")
    assert doc["state"] == "done", doc["error"]
    # asked once, before the reading was frozen, and its finding was the reader's one re-ask
    assert checker.reviews == 1 and checker.frozen_at_review == [0]
    assert reader.asked.count("submit_tables") == 1 and ISSUE in reader.texts[-1]
    (reading,) = ReadingStore(a.ws).readings(sha)
    assert reading.check is not None and reading.check.identity == "scripted/checker-v1" and not reading.check.same_model
    (finding,) = reading.check.findings
    assert (finding.kind, finding.issue, finding.corrected) == ("concentrations", ISSUE, True)
    assert [c.role for c in reading.tables[0].columns[1:3]] == ["treatment", "period"]       # described again
    assert reading.calls >= 4                                               # the checker's and the re-ask's calls count
    # what A9 found stays on the room for a person, with its author
    (issue,) = a.reviews()["conc.tsv"]
    assert issue["ok"] is False and issue["issue"].startswith(ISSUE) and "described the table again" in issue["issue"]
    assert [x["identity"] for x in a.authors() if x["stage"] == "check"] == ["scripted/checker-v1"]
    assert "1 files checked, 1 issues" in {s["id"]: s["note"] for s in doc["stages"]}["check"]

    # a frozen reading is never checked again: not by a later run, not by the check stage, not for another project
    quiet_reader, quiet = TableReader(part), Checker(tmp_path)
    _checked_run(a, quiet_reader, quiet, "extract", "check")
    b = _room(tmp_path, "t1", "pB", {"copy/conc.tsv": TSV})
    other = _checked_run(b, quiet_reader, quiet, "extract", "check")
    assert other["state"] == "done" and quiet.reviews == 0 and quiet_reader.asked == []
    assert b.reviews() == {"copy/conc.tsv": a.reviews()["conc.tsv"]}
    assert len(ReadingStore(b.ws).readings(sha)) == 1

    # no checker set up: the reading says its tables were not checked, never that they were
    c = _room(tmp_path, "t2", "pC", {"conc.tsv": TSV})
    _checked_run(c, TableReader(part), None, "extract")
    (unchecked,) = ReadingStore(c.ws).readings(sha)
    assert unchecked.check is not None and unchecked.check.identity == "" and "A9" in unchecked.check.not_checked
    assert unchecked.tables[0].columns[1].role == "period"                    # nothing was corrected
