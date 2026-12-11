"""The Data room's answer cache and cache-friendly prompt order (plan 2026-11-24 §5 items 2 and 3), with a recording fake
model: no model is ever called. The delivery is the made-up Exampleamide one (`modeler_project.dataroom.synthetic`) and
the fake answers what Nemotron Ultra once submitted for it (the anonymized CI fixture
`packages/project-model/tests/fixtures/dataroom/exampleamide-recorded.json`), the same answer for the same file every
time. Those answers were recorded before code's checks were tightened, so 5 of the 9 extractions hold facts (and one a
table) code now refuses: the fake then does what the submit tool asks, leaves out what code refused and submits again,
which leaves 6 files with a table for the checker.

The measure: a second run of the same delivery in a new project of the same tenant asks the model nothing for triage
(A7), the reading (A8's model) or the check (A9); the question card (A6) and the writing (A10) are asked again. Another
tenant reuses nothing.

Since T79 A8's model reads each file into its frozen reading (the checklist reader) instead of extracting it per
question: a reading is not in the answer cache but in the tenant's readings, keyed by the content and the reader's
version, not by the path, the question or the model. The fake answers the reader from the same recorded submissions:
each checklist item the file's recorded facts (or table) of its field, the rest in the open pass.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any, get_args

import pytest

from modeler_agents.dataroom import run_room
from modeler_agents.dataroom.checklist_reader import READ_PROMPT_VERSION
from modeler_agents.llm import CACHE_PREFIX, ChatResult, ToolCall
from modeler_project.dataroom import DataRoomStore
from modeler_project.dataroom.answer_cache import CACHE_DIR, AnswerCache
from modeler_project.dataroom.doc_types import DocType, doc_types
from modeler_project.dataroom.file_readings import READINGS_DIR, ReadingStore
from modeler_project.dataroom.reading_checklists import checklists
from modeler_project.dataroom.synthetic import delivery
from modeler_project.store import FileProjectStore
from modeler_project.workspace import Workspace

pytestmark = pytest.mark.req("T-47")

RECORDED = json.loads((Path(__file__).resolve().parents[3] / "packages" / "project-model" / "tests" / "fixtures" / "dataroom"
                       / "exampleamide-recorded.json").read_text())
AGENTS = {"submit_question": "A6 question", "submit_triage": "A7 triage", "submit_types": "A8 extract",
          "submit_items": "A8 extract", "submit_open": "A8 extract", "submit_tables": "A8 extract",
          "submit_review": "A9 check", "submit_writing": "A10 write"}
READER = ("submit_types", "submit_items", "submit_open")
_ITEM = re.compile(r"(?m)^- ([a-z0-9-]+) \(")
_ITEMS = {i.id: i for t in get_args(DocType) for i in checklists().for_types((t,))}
_VALUE = ("value", "unit", "quote", "part", "subject", "note")
PER_FILE = ("A7 triage", "A8 extract", "A9 check")
_FILE = re.compile(r"^File: (.+?)(?: \(|$)", re.MULTILINE)


def _left_out(submit: str, answer: dict[str, Any], said: str) -> dict[str, Any]:
    """The answer without what the submit tool's problems name: what a model does when told "fix them and submit again
    (or leave out what cannot be fixed)"."""
    problems = [ln[2:] for ln in said.splitlines() if ln.startswith("- ")]
    if submit == "submit_extraction":
        tables = {int(m.group(1)) for p in problems if (m := re.match(r"table (\d+)\b", p))}
        return {**answer, "tables": [t for i, t in enumerate(answer.get("tables", []), start=1) if i not in tables],
                "facts": [f for f in answer.get("facts", [])
                          if not any(p.startswith(f"fact {f['field']} = {f['value']!r}:") for p in problems)]}
    if submit == "submit_question":
        return {**answer, "quotes": [q for q in answer.get("quotes", [])
                                     if not any(p.startswith(f"quote for {q['field']}:") for p in problems)]}
    if submit == "submit_writing":
        bad = {p.split(": a number", 1)[0] for p in problems}
        return {k: {key: v for key, v in answer[k].items() if key not in bad} for k in ("findings", "requests")}
    return answer


class Recording:
    """A fake model: it answers each agent with the recorded submission for the file its task names (leaving out, and
    submitting again, what code refused; `corrects=False`: says DONE whatever the answer), and records every request it
    is sent (its instructions, tools and task)."""

    provider, model = "recorded", "nemotron-replay"

    def __init__(self, review_issue: str = "", corrects: bool = True):
        self.store: DataRoomStore | None = None          # the room, to tell which file a reader's request shows
        self.calls: Counter[str] = Counter()
        self.files: dict[str, set[str]] = {a: set() for a in AGENTS.values()}
        self.requests: list[dict[str, Any]] = []
        self.review_issue = review_issue
        self.corrects = corrects

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ChatResult:
        submit = next(t["function"]["name"] for t in tools if t["function"]["name"].startswith("submit_"))
        agent, task = AGENTS[submit], messages[1]
        self.calls[agent] += 1
        if submit in READER:
            self.files[agent].add(self.shown(task["content"]))
        elif submit == "submit_review":                  # A9 checks a reading as it is made, and the file is `this-file` (T80)
            self.files[agent].add(task["content"])      # so a file is told by its tables
        elif found := _FILE.search(task["content"]):
            self.files[agent].add(found.group(1))
        self.requests.append({"agent": agent, "system": messages[0]["content"], "tools": json.dumps(tools),
                              "task": task["content"], "shared": task.get(CACHE_PREFIX, 0)})
        said = str(messages[-1].get("content", "")) if messages[-1]["role"] == "tool" else ""
        answer = self.read(submit, task["content"], said) if submit in READER else self.answer(submit, task["content"])
        if said.startswith("saved"):
            before = json.loads(messages[-2]["tool_calls"][0]["function"]["arguments"])
            answer = _left_out(submit, before, said) if self.corrects else before
            if "problems" not in said or answer == before:
                return ChatResult(content="DONE", tool_calls=(), finish_reason="stop", usage={}, model=self.model)
        return ChatResult(content="", tool_calls=(ToolCall(id=f"c{len(self.requests)}", name=submit, arguments=answer,
                                                           raw_arguments=json.dumps(answer)),),
                          finish_reason="tool_calls", usage={}, model=self.model)

    def answer(self, submit: str, task: str) -> dict[str, Any]:
        if submit == "submit_tables":                    # the reader's one re-ask (T80): each table described as it was
            return {"tables": [{"table": int(n), **json.loads(d)}
                               for n, d in re.findall(r"Table (\d+), as you described it:\n(\{.*\})", task)]}
        if submit == "submit_question":
            return RECORDED["question"]
        if submit == "submit_writing":
            return RECORDED["writing"]
        path = _FILE.search(task).group(1)  # type: ignore[union-attr]
        if submit == "submit_triage":
            return RECORDED["triage"][path]
        if submit == "submit_extraction":
            return RECORDED["extractions"][path]
        tables = len(re.findall(r"^Table \d+ \(", task, re.MULTILINE))
        return {"tables": [{"table": i, "ok": not self.review_issue, "issue": self.review_issue}
                           for i in range(1, tables + 1)]}

    def shown(self, task: str) -> str:
        """The file a reader's request shows (it names no path): the one whose lines it holds."""
        from modeler_intake.room import document_parts

        assert self.store is not None, "the reader is asked about a file of a room: give the fake its store"
        scores = []
        for f in self.store.files():
            doc = self.store.doc(f.sha256)
            if doc is None or f.duplicate_of or f.same_content_as:
                continue
            lines = [ln.text for part in document_parts(doc) for ln in part.lines if ln.text.strip()]
            first = [ln.text for part in document_parts(doc) for ln in part.lines[:3] if ln.text.strip()]
            if first and all(x in task for x in first):
                scores.append((sum(x in task for x in lines) / len(lines), f.path))
        assert scores, "no file of the room is shown"
        return max(scores)[1]

    def read(self, submit: str, task: str, said: str) -> dict[str, Any]:
        """The reader's answer from the file's recorded submission: each item asked, the recorded facts of its field (a
        table item, the recorded tables of its kind), else not in the file; the open pass, the recorded facts and tables
        no item of the file asks. An answer code refused is given again as it was (the reader then keeps none of it)."""
        from modeler_intake.room import document_parts

        if submit == "submit_types":
            return {"types": ["other"]}
        path = self.shown(task)
        rec = RECORDED["extractions"].get(path, {})
        facts, tables = rec.get("facts", []), [{k: v for k, v in t.items() if k != "file"} for t in rec.get("tables", [])]
        doc = next(self.store.doc(f.sha256) for f in self.store.files() if f.path == path)       # type: ignore[union-attr]
        items = checklists().for_types(doc_types(doc, name=doc.name).types)
        if submit == "submit_open":
            fields, kinds = {i.field for i in items if i.form != "table"}, {i.table_kind for i in items if i.table_kind}
            return {"facts": [{k: f.get(k, "") for k in ("field", *_VALUE)} for f in facts if f["field"] not in fields],
                    "tables": [t for t in tables if t["kind"] not in kinds]}
        ids = _ITEM.findall(task)
        if said and not said.startswith("saved"):
            ids = [i for i in ids if f"- {i}:" in said]
        answers = []
        for i in ids:
            item = _ITEMS[i]
            mine = ([t for t in tables if t["kind"] == item.table_kind] if item.form == "table"
                    else [{k: f.get(k, "") for k in _VALUE} for f in facts if f["field"] == item.field])
            answers.append({"item": i, ("tables" if item.form == "table" else "values"): mine} if mine
                           else {"item": i, "not_in_file": True, "searched": [document_parts(doc)[0].name]})
        return {"answers": answers}

    def asked(self, agent: str) -> int:
        """Files the agent was asked about."""
        return len(self.files[agent])


def _project(root: Path, tenant: str, project: str) -> DataRoomStore:
    store = DataRoomStore(Workspace(FileProjectStore(root), tenant, project))
    for name, data in delivery().items():
        store.add_upload(name, data, by="user:m")
    run_room(store, chat_for=lambda agent: None, actor="user:m", stages=["read"], use_ocr=False, workers=1)
    return store


def _run(store: DataRoomStore, model: Recording, **kw: Any) -> dict[str, Any]:
    model.store = store
    doc = run_room(store, chat_for=lambda agent: model, actor="user:m", use_ocr=False,
                   stages=["question", "triage", "extract", "check", "write"], **kw)
    assert doc["state"] == "done", doc["error"]
    return doc


def test_a_second_run_of_the_same_delivery_in_a_new_project_of_the_tenant_asks_no_model_at_all(tmp_path):
    """Plan 2026-11-28, phase 3 (never redo): its exit, a re-run of an unchanged delivery makes no model call. Triage,
    extraction and the check were reused before; since 2026-11-29 the question card (A6) and the findings' wording
    (A10) are too."""
    first, second, other = Recording(), Recording(), Recording()
    a = _project(tmp_path, "t1", "p1")
    _run(a, first)
    b = _project(tmp_path, "t1", "p2")
    doc = _run(b, second)
    c = _project(tmp_path, "t2", "p1")                 # another tenant: nothing is shared
    _run(c, other)

    table = "\n".join(f"{s:12} first run {first.calls[s]:3} calls, {first.asked(s):2} files   "
                      f"second run, new project {second.calls[s]:3} calls, {second.asked(s):2} files   "
                      f"another tenant {other.calls[s]:3} calls" for s in dict.fromkeys(AGENTS.values()))
    print("\nModel calls per agent on the Exampleamide delivery (10 files, 9 used, 6 with a table code accepts):\n" + table)
    # every file is read, the one the triage sets aside too (T79: the reading does not depend on the question)
    assert (first.asked("A7 triage"), first.asked("A8 extract"), first.asked("A9 check")) == (10, 10, 6), table
    assert [second.calls[s] for s in PER_FILE] == [0, 0, 0], table
    assert first.calls["A6 question"] > 0 and first.calls["A10 write"] > 0, table
    assert sum(second.calls.values()) == 0, table                              # no model call at all
    assert b.question()[0] == a.question()[0] and b.writing() == a.writing()   # the same card and wording
    assert other.calls == first.calls, table                                    # never across tenants

    # the second project's room holds the same answers, each said to be reused, with the model that wrote it
    assert {f.path: f.triage for f in b.files()} == {f.path: f.triage for f in a.files()}
    assert b.extractions() == a.extractions() and b.reviews() == a.reviews()
    notes = {(x["stage"], x["file"]): x for x in b.authors() if x["stage"] in ("triage", "extract", "check")}
    assert len(notes) == 10 + 9 + 6
    assert all(x["model"] == "recorded/nemotron-replay" and x["identity"] == "recorded/nemotron-replay"
               and x["note"].startswith("reused: same file, same question, same model (from project p1, run 20")
               for (stage, _f), x in notes.items() if stage == "triage")
    # A9 checked each reading once, as it was made (p1); p2 uses the reading with its check, asking nothing (T80)
    assert all(x["model"] == x["identity"] == "recorded/nemotron-replay" and x["note"] == (
                   "checked when the file was read; not a second opinion: the same model wrote the extraction")
               for (stage, _f), x in notes.items() if stage == "check")
    # a file's extraction is its frozen reading, made in p1 and used with no model call (T79)
    assert all(x["model"] == x["identity"] == "recorded/nemotron-replay" and x["prompt"] == READ_PROMPT_VERSION
               and x["note"] == "frozen reading r001, made before: no model call"
               for (stage, _f), x in notes.items() if stage == "extract")
    assert any(s["type"] == "answer_reused" and s["from_project"] == "p1" for s in b.agent_steps())
    note = {s["id"]: s["note"] for s in doc["stages"]}
    assert note["triage"] == "10 files sorted; 10 answered from an earlier run (same file, same question, same model: no model call)"
    sha = next(f.sha256 for f in b.files() if f.path.endswith("EX-01 concentrations.tsv"))
    assert b.extraction(sha)[1]["reading"] == a.extraction(sha)[1]["reading"] == "r001"    # type: ignore[index]
    # the cache and the readings sit with the tenant, not with a project; a reading is not in the answer cache
    assert (tmp_path / "t1" / CACHE_DIR / "triage").is_dir() and (tmp_path / "t2" / CACHE_DIR / "triage").is_dir()
    assert (tmp_path / "t1" / READINGS_DIR / sha).is_dir() and (tmp_path / "t2" / READINGS_DIR / sha).is_dir()
    assert not (tmp_path / "t1" / CACHE_DIR / "extract").exists()
    assert not (tmp_path / "t1" / "projects" / "p1" / CACHE_DIR).exists()


def test_every_file_of_a_delivery_starts_its_request_with_the_same_instructions_tools_and_delivery_block(tmp_path):
    model = Recording()
    _run(_project(tmp_path, "t1", "p1"), model)
    for agent in ("A7 triage",):
        files = {_FILE.search(r["task"]).group(1): r for r in model.requests if r["agent"] == agent}  # type: ignore[union-attr]
        assert len(files) >= 6, agent
        (one, a), (two, b) = list(files.items())[:2]
        assert a["system"] == b["system"] and a["tools"] == b["tools"], agent    # byte for byte
        assert one not in a["system"] + a["tools"] and two not in b["system"] + b["tools"], agent
        # the delivery's block first, the same for both (and marked as the shared start); the file's own block last
        assert a["task"][: a["shared"]] == b["task"][: b["shared"]], agent
        assert one in a["task"][a["shared"]:] and two in b["task"][b["shared"]:], agent
    # A9 checks each reading as it is made (T80): the same instructions and tool every time, the file only `this-file`
    checks = [r for r in model.requests if r["agent"] == "A9 check"]
    assert len({r["task"] for r in checks}) >= 6 and len({(r["system"], r["tools"]) for r in checks}) == 1
    assert all(r["task"].startswith("File: this-file\n\n") and "Exampleamide delivery/" not in r["task"]
               and RECORDED["question"]["question"] not in r["task"] for r in checks)
    # A8's model reads each file into its frozen reading (T79): no question and no path reach it, the file is "this-file"
    # (the reader's own prompts are pinned by `test_dataroom_checklist_reader.py`)
    reader = [r for r in model.requests if r["agent"] == "A8 extract"]
    assert reader and not any(RECORDED["question"]["question"] in r["task"] or "Exampleamide delivery/" in r["task"]
                              or "The question: " in r["task"] for r in reader)
    triage = next(r for r in model.requests if r["agent"] == "A7 triage")
    assert triage["task"][: triage["shared"]] == f"The question: {RECORDED['question']['question']}\n"


def test_an_answer_code_still_refuses_is_frozen_as_said_and_a_redo_asks_only_the_stage_it_names(tmp_path):
    """Before T79 an extraction code refused facts of was never cached, so every project asked the extractor again. A
    first reading now asks a refused value once more and then freezes the item as unreadable, with why, for a person (a
    refused open-pass fact is left out, said to the model): another project of the tenant asks nothing. A redo asks
    the model again for the stage it names, never for a frozen reading (re-reading on purpose is T80's)."""
    class Refused(Recording):            # never corrects: the recorded answers, problems and all
        def __init__(self) -> None:
            super().__init__(corrects=False)

    a = _project(tmp_path, "t1", "p1")
    _run(a, Refused())
    b = _project(tmp_path, "t1", "p2")
    again = Refused()
    _run(b, again)
    assert again.asked("A8 extract") == 0 and again.asked("A7 triage") == 0
    readings = ReadingStore(b.ws)
    used = [r for f in b.files() if (r := readings.used(f.sha256, "p2")) is not None]
    unreadable = [s for r in used for s in r.items if s.state == "unreadable"]
    assert len(used) == 10 and unreadable and all("refused twice" in s.reason for s in unreadable)
    redo = Recording()
    _run(b, redo, redo=["triage", "extract"])
    assert redo.asked("A7 triage") == 10              # asked to redo: the model is asked, not the cache
    assert redo.asked("A8 extract") == 0              # … but a frozen reading is never read again


def test_the_key_holds_the_question_and_the_model(tmp_path):
    a = _project(tmp_path, "t1", "p1")
    _run(a, Recording())

    class Other(Recording):
        provider, model = "recorded", "another-model"

    b = _project(tmp_path, "t1", "p2")
    other = Other()
    _run(b, other)
    # another model: the triage asked again; a frozen reading, with its check, is not keyed by the model (T79, T80)
    assert [other.asked(s) for s in PER_FILE] == [10, 0, 0]

    # another question: a person rewords the card before the run (the card itself is cached since 2026-11-29, so the
    # model would be given the same card again)
    c = _project(tmp_path, "t1", "p3")
    card = a.question()[0]
    c.set_question(card.model_copy(update={"question": card.question + " (reworded)"}), by="user:m", confirmed=True)
    reworded = Recording()
    _run(c, reworded)
    assert [reworded.asked(s) for s in PER_FILE] == [10, 0, 0]       # another question: triage asked again; the
    # reading holds no question (T79), and the check's prompt holds none and is shown the same extraction: reused
    assert reworded.calls["A6 question"] == 0                        # the person's card: not asked
    root = tmp_path / "t1" / "dataroom_cache"
    kept = {d.name: len(list(d.glob("*.json"))) for d in sorted(root.iterdir()) if d.is_dir()}
    # every answer kept: by model and by question; the card once per model, the wording once per room put to a model
    # (the reworded card changes the room the writer is given: written again)
    assert reworded.calls["A10 write"] > 0
    assert kept == {"question": 2, "triage": 10 * 3, "write": 3}, kept     # readings, with their check, are not in it
    cleared = AnswerCache(Workspace(FileProjectStore(tmp_path), "t1", "p1")).clear()
    assert cleared == sum(kept.values())
    again = Recording()
    _run(_project(tmp_path, "t1", "p4"), again)
    assert [again.asked(s) for s in PER_FILE] == [10, 0, 0]          # a cleared cache: asked again (not the readings)


def test_what_the_checker_flags_stays_for_a_person_and_no_project_checks_it_again(tmp_path):
    # T79: a file's extraction is its frozen reading, never read again by a run. T80: A9 checks a reading once, as it is
    # made; what it flags stays on the room (the reader is asked once, and here keeps its description), and the next
    # project that uses the reading takes the check with it, asking nothing
    a = _project(tmp_path, "t1", "p1")
    first = Recording(review_issue="column 3 is the period")
    doc = _run(a, first)
    assert {s["id"]: s["note"] for s in doc["stages"]}["check"] == (
        "6 files checked, 6 issues; 6 checked when they were read (no model call)")
    assert first.calls["A9 check"] == 2 * 6                          # one look at each file (a submission, then DONE)
    b = _project(tmp_path, "t1", "p2")
    second = Recording(review_issue="column 3 is the period")
    _run(b, second)
    assert (second.calls["A8 extract"], second.calls["A9 check"]) == (0, 0)
    assert b.reviews() == a.reviews() and len(b.reviews()) == 6


def test_a_new_version_of_one_agent_asks_only_that_agent_again(tmp_path, monkeypatch):
    """One prompt version per agent (plan 2026-11-26 §4, decision 4): a new version of the reader's prompt (a new
    `reader_version`, the frozen reading's key with the content; T79) makes A8's model read every file again, and A9
    check each new reading as it is made (T80), while the triage stays reused."""
    from modeler_agents.dataroom import checklist_reader

    _run(_project(tmp_path, "t1", "p1"), Recording())
    monkeypatch.setattr(checklist_reader, "READ_PROMPT_VERSION", "read-2-test")
    again = Recording()
    b = _project(tmp_path, "t1", "p2")
    _run(b, again)
    assert [again.calls[s] for s in PER_FILE] == [0, again.calls["A8 extract"], 12] and again.asked("A8 extract") == 10
    assert again.asked("A9 check") == 6
    assert {x["prompt"] for x in b.authors() if x["stage"] == "extract"} == {"read-2-test"}
    assert {x["prompt"] for x in b.authors() if x["stage"] == "triage"} == {"dataroom-6"}


def test_every_run_stage_has_its_agent_and_only_the_extractor_moved_past_the_shared_version():
    """The split kept the one version all five agents shared, so no answer cached before it is lost; since then only
    the extractor's prompt changed (dataroom-7, phase 2b: an analyte column in a PK parameter table)."""
    from modeler_agents.dataroom import RUN_STAGES, stages

    # the slot stage (T53) is not in the answer cache: its blocks are versioned by their own prompts and inputs key
    cached = [(stage, agent) for stage, _label, agent in RUN_STAGES if agent and stage != "slots"]
    agents = {agent for _stage, agent in cached}
    assert agents == set(stages.PROMPT_VERSIONS) == set(stages.STAGE_AGENTS.values())
    assert {stage: stages.STAGE_AGENTS[stage] for stage, _agent in cached} == dict(cached)
    assert stages.PROMPT_VERSIONS == {"A6": "dataroom-6", "A7": "dataroom-6", "A8": "dataroom-7", "A9": "dataroom-6",
                                      "A10": "dataroom-6"}


class _WithDataset(Recording):
    """The recorded delivery plus a CRO's SDTM PC dataset: its triage says it is used; nothing else is recorded for it,
    so an extractor or a checker asked about it would fail the run."""

    DATASET = "Exampleamide delivery/Clinical/pc.csv"

    def answer(self, submit: str, task: str) -> dict[str, Any]:
        path = (_FILE.search(task) or [None, ""])[1] if submit not in ("submit_question", "submit_writing") else ""
        if path == self.DATASET:
            assert submit == "submit_triage", f"{AGENTS[submit]} was asked about a dataset code described"
            return {"path": path, "purpose": "used", "topics": ["clinical_concentrations"],
                    "reason": "the CRO's SDTM PC dataset: every concentration of studies EX-02 and EX-03"}
        return super().answer(submit, task)


def test_a_dataset_code_describes_asks_no_extractor_and_no_checker(tmp_path):
    """Plan 2026-11-26 §7 phase 2b: a CDISC dataset whose standard variables say everything is described by code; the
    triage still sorts it, the extractor and the checker are not asked about it, and its author is code."""
    from modeler_project.dataroom.cdisc import DESCRIBER
    from modeler_project.dataroom.synthetic import dataset_csv, pc_dataset_rows

    store = DataRoomStore(Workspace(FileProjectStore(tmp_path), "t1", "p1"))
    for name, data in {**delivery(), _WithDataset.DATASET: dataset_csv(pc_dataset_rows())}.items():
        store.add_upload(name, data, by="user:m")
    run_room(store, chat_for=lambda agent: None, actor="user:m", stages=["read"], use_ocr=False, workers=1)
    model = _WithDataset()
    _run(store, model)
    assert _WithDataset.DATASET in model.files["A7 triage"]
    assert _WithDataset.DATASET not in model.files["A8 extract"] | model.files["A9 check"]
    dataset = next(f for f in store.files() if f.path == _WithDataset.DATASET)
    assert store.extraction(dataset.sha256)[1] == {"agent": "code", "describer": DESCRIBER}
    assert [(a["model"], a["identity"]) for a in store.authors() if a["file"] == _WithDataset.DATASET
            and a["stage"] == "extract"] == [("code", DESCRIBER)]
    assert model.asked("A8 extract") == len(delivery()) == 10        # the delivery's own files only, each read (T79)
