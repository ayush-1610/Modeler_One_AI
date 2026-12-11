"""The Data room's run end to end with a scripted model (plan 2026-11-21 v2 §9 "Proof built in"): read, triage,
extract, write; a submission whose quote is not in the file is sent back with the reason and corrected; a stage with
no model is skipped and says so. No paid model is called; the delivery is synthetic (Exampleamide).
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from modeler_agents.dataroom import run_room
from modeler_agents.llm import ChatResult, ToolCall
from modeler_project.dataroom import DataRoomStore, room_view
from modeler_project.store import FileProjectStore
from modeler_project.workspace import Workspace

pytestmark = pytest.mark.req("T-47")

TIMES = (0, 1, 2, 4, 8, 12)
CONC = "SUB\tTRT\tPER\t" + "\t".join(f"{t:g}" for t in TIMES) + "\n" + "".join(
    f"{s}\t{t}\t{p}\t0\t{10 + s}\t{20 + s}\t{15 + s}\t{8 + s}\t{3 + s}\n"
    for s in (1, 2, 3, 4) for t, p in (("A", "1"), ("B", "2")))
SYNOPSIS = "# Study EX-02\n\nTreatments: A = reference product; B = test product.\nEach subject received 50 mg.\n"


class Scripted:
    """A chat model that answers by the submit tool it is offered, from a script, and says DONE after "saved". The reader
    (T79) types these made-up files "other" by code: asked to type one, the model says "other" too (unless scripted),
    and the reader's open pass (`submit_open`) is answered from the script."""

    provider, model = "scripted", "v1"

    def __init__(self, answers: dict[str, list[dict[str, Any]]]):
        self.answers = {k: list(v) for k, v in answers.items()}
        self.seen: list[str] = []

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ChatResult:
        last = messages[-1]
        if last["role"] == "tool" and str(last.get("content", "")).startswith("saved") and "problems" not in last["content"]:
            return ChatResult(content="DONE", tool_calls=(), finish_reason="stop", usage={}, model=self.model)
        if last["role"] == "tool":
            self.seen.append(last["content"])
        submit = next(t["function"]["name"] for t in tools if t["function"]["name"].startswith("submit_"))
        user = messages[1]["content"]
        if submit == "submit_triage":
            answer = _triage(user)
        elif submit == "submit_types" and not self.answers.get(submit):
            answer = {"types": ["other"]}
        elif submit in ("submit_review", "submit_tables") and not self.answers.get(submit):
            answer = {"tables": []}         # A9 (T80) finds nothing, or the reader changes none, unless scripted
        else:
            answer = self.answers[submit].pop(0)
        return ChatResult(content="", tool_calls=(ToolCall(id=f"c{len(self.seen)}", name=submit, arguments=answer,
                                                           raw_arguments=json.dumps(answer)),),
                          finish_reason="tool_calls", usage={}, model=self.model)


def _triage(user: str) -> dict[str, Any]:
    path = user.split("File: ", 1)[1].split(" (", 1)[0]
    return {"path": path, "purpose": "used", "topics": ["clinical_concentrations"], "reason": "the study's data"}


def _store(tmp_path) -> DataRoomStore:
    store = DataRoomStore(Workspace(FileProjectStore(tmp_path), "t1", "p1"))
    store.add_upload("conc.tsv", CONC.encode(), by="user:m")
    store.add_upload("synopsis.md", SYNOPSIS.encode(), by="user:m")
    return store


def _extraction(store: DataRoomStore) -> list[dict[str, Any]]:
    """What the reader's open pass gives for each file, in the order the files are read (both type as "other": no
    checklist, so the open pass reads them; T79): conc.tsv's table, then the synopsis's facts, a misread dose first."""
    from modeler_intake.room import document_parts

    conc = next(f for f in store.files() if f.name == "conc.tsv")
    part = document_parts(store.doc(conc.sha256))[0].name
    table = {"kind": "concentrations", "about": "EX-02", "part": part, "header_lines": [1],
             "first_line": 2, "last_line": 9, "time_unit": "h", "value_unit": "ng/mL", "zero_means_blq": True,
             "columns": [{"index": 1, "role": "subject"}, {"index": 2, "role": "treatment"}, {"index": 3, "role": "period"}]
             + [{"index": 4 + i, "role": "value", "time": t} for i, t in enumerate(TIMES)]}
    wrong = {"field": "study.dose", "subject": "EX-02", "value": "500", "unit": "mg", "quote": "Each subject received 500 mg."}
    right = {"field": "study.dose", "subject": "EX-02", "value": "50", "unit": "mg", "quote": "Each subject received 50 mg."}
    code = {"field": "study.treatment_code", "subject": "A", "value": "reference product",
            "quote": "A = reference product; B = test product."}
    return [{"tables": [table]},                                           # conc.tsv
            {"facts": [wrong, code]},                                      # synopsis: a misread dose, sent back …
            {"facts": [right, code]}]                                      # … and corrected


def test_a_run_reads_sorts_extracts_and_a_refused_fact_is_corrected_by_the_model(tmp_path):
    store = _store(tmp_path)
    run_room(store, chat_for=lambda agent: None, actor="user:m", stages=["read"], use_ocr=False, workers=1)
    model = Scripted({"submit_open": _extraction(store),
                      "submit_writing": [{"findings": {"clinical": "EX-02: 4 subjects in the modeling set."},
                                          "requests": {}}]})
    doc = run_room(store, chat_for=lambda agent: model, actor="user:m", stages=["triage", "extract", "write"], use_ocr=False)
    assert doc["state"] == "done", doc["error"]
    assert {s["id"]: s["state"] for s in doc["stages"]}["extract"] == "done"
    assert any("the quote is not in" in seen for seen in model.seen)        # the misread dose was sent back
    view = room_view(store)
    (study,) = view.studies
    assert {s.name: len(s.subjects) for s in study.sets}["modeling"] == 4
    assert next(v.value for v in study.facts if v.key.startswith("study.dose")) == 50.0
    assert [a.treatment for a in study.arms] == ["A"]
    assert next(s.finding for s in view.sections if s.id == "clinical") == "EX-02: 4 subjects in the modeling set."
    assert doc["agents"] == {"A7": "scripted/v1", "A8": "scripted/v1", "A10": "scripted/v1"}


def test_a_stage_with_no_model_is_skipped_and_says_so(tmp_path):
    store = _store(tmp_path)
    doc = run_room(store, chat_for=lambda agent: None, actor="user:m", use_ocr=False, workers=1)
    states = {s["id"]: (s["state"], s["note"]) for s in doc["stages"]}
    assert doc["state"] == "done" and states["read"][0] == "done" and states["read"][1].startswith("2 files")
    assert states["extract"][0] == "skipped" and "no AI model is set up for A8" in states["extract"][1]
    assert [f.name for f in room_view(store).files] == ["conc.tsv", "synopsis.md"]


def test_the_writer_may_not_bring_a_number_of_its_own(tmp_path):
    store = _store(tmp_path)
    run_room(store, chat_for=lambda agent: None, actor="user:m", stages=["read"], use_ocr=False, workers=1)
    model = Scripted({"submit_writing": [{"findings": {"files": "2 files read; 97 % complete."}, "requests": {}},
                                         {"findings": {"files": "2 files read."}, "requests": {}}]})
    run_room(store, chat_for=lambda agent: model, actor="user:m", stages=["write"], use_ocr=False)
    assert any("a number that is not in the material" in seen for seen in model.seen)
    assert store.writing()["findings"] == {"files": "2 files read."}


def test_one_run_reads_the_files_and_then_sorts_every_one_of_them(tmp_path):
    # the read stage's files once replaced the run's per-file filter, so a run that read and then sorted sorted nothing
    store = _store(tmp_path)
    doc = run_room(store, chat_for=lambda agent: Scripted({}) if agent == "A7" else None, actor="user:m",
                   stages=["read", "triage"], use_ocr=False, workers=1)
    assert doc["state"] == "done", doc["error"]
    assert {s["id"]: s["note"] for s in doc["stages"]}["triage"] == "2 files sorted"
    assert all(f.triage is not None for f in store.files())


def test_a_stage_whose_model_does_not_answer_goes_on_with_the_next_and_says_so(tmp_path):
    # the owner, 2026-11-22: "no question card (LLM_UNAVAILABLE: litellm … no answer within 600 s)"; the stage now goes
    # on with the chain's next model, records who wrote the card, and says what happened
    from modeler_agents.llm import HEALTH, FallbackChat
    from modeler_agents.run import LLMUnavailableError

    class Silent:
        provider, model = "litellm", "qwen-coder"

        def complete(self, messages, tools):
            raise LLMUnavailableError("litellm unavailable: no answer within 600 s")

    card = {"question": "Is EX-02's test product bioequivalent?", "products": [{"name": "test product", "role": "test"}],
            "checklist": [], "quotes": []}
    store = _store(tmp_path)
    run_room(store, chat_for=lambda agent: None, actor="user:m", stages=["read"], use_ocr=False, workers=1)
    HEALTH.reset()
    chain = FallbackChat([Silent(), Scripted({"submit_question": [card]})], labels=["Qwen Coder", "Nemotron Ultra"])
    doc = run_room(store, chat_for=lambda agent: chain, actor="user:m", stages=["question"], use_ocr=False)
    note = {s["id"]: s["note"] for s in doc["stages"]}["question"]
    assert note.startswith("question card drafted") and "Qwen Coder could not answer (no answer in time): went on with Nemotron Ultra" in note
    assert doc["agents"]["A6"] == "Qwen Coder then Nemotron Ultra"
    raw = store._read_json("question.json")
    assert raw["by"] == "agent:A6:Nemotron Ultra"
    steps = store.agent_steps()
    assert any(s["type"] == "model_switch" and s["to"] == "Nemotron Ultra" for s in steps)
    assert any(s["type"] == "model_turn" and s["stage"] == "question" for s in steps)
    HEALTH.reset()


def test_each_answer_names_its_author_the_report_says_how_it_was_made_and_each_run_is_kept(tmp_path):
    # the governance review, 2026-11-22: who wrote each file's reading, where it ran, the prompt; a run audited when it
    # starts and kept when it ends
    store = _store(tmp_path)
    run_room(store, chat_for=lambda agent: None, actor="user:m", stages=["read"], use_ocr=False, workers=1)
    model = Scripted({"submit_open": _extraction(store),
                      "submit_writing": [{"findings": {"clinical": "EX-02: 4 subjects in the modeling set."}, "requests": {}}]})
    run_room(store, chat_for=lambda agent: model, actor="user:m", stages=["triage", "extract", "write"], use_ocr=False)
    authors = {(a["stage"], a["file"]): a for a in store.authors()}
    assert ("extract", "conc.tsv") in authors and ("write", "") in authors and ("triage", "synopsis.md") in authors
    assert authors[("extract", "conc.tsv")]["identity"] == "scripted/v1" and authors[("extract", "conc.tsv")]["prompt"]
    view = room_view(store)
    rows = {(m.stage, m.file): m for m in view.made_by}
    assert rows[("extract", "conc.tsv")].model == "scripted/v1" and rows[("extract", "conc.tsv")].service == "scripted"
    assert view.made_summary.startswith("Models: scripted/v1 on scripted for 2 files")
    assert "Code read and checked every value" in view.made_summary
    runs = store.runs()
    assert [r["state"] for r in runs] == ["done", "done"] and runs[-1]["actor"] == "user:m"
    starts = [r.event for r in store.ws.store.audit("t1").records() if r.event.action == "dataroom.run.start"]
    assert len(starts) == 2 and starts[-1].after["stages"] == ["triage", "extract", "write"]


def test_the_checker_starts_on_another_model_than_the_one_that_wrote_the_extraction(tmp_path):
    # plan §9's second opinion (the governance review, 2026-11-22): A9 is not the reader's model when the chain has
    # another; since T80 A9 checks each reading as it is made
    from modeler_agents.llm import HEALTH, FallbackChat

    class Other(Scripted):
        provider, model = "scripted2", "v2"

    review = {"tables": [{"table": 1, "ok": True, "issue": ""}]}
    store = _store(tmp_path)
    run_room(store, chat_for=lambda agent: None, actor="user:m", stages=["read"], use_ocr=False, workers=1)
    writer = Scripted({"submit_open": _extraction(store)})
    HEALTH.reset()
    chain = FallbackChat([Scripted({"submit_review": [review] * 3}), Other({"submit_review": [review] * 3})],
                         labels=["Writer", "Other"])
    run_room(store, chat_for=lambda agent: chain if agent == "A9" else writer, actor="user:m",
             stages=["triage", "extract"], use_ocr=False)
    check = [a for a in store.authors() if a["stage"] == "check"]
    assert check and all(a["identity"] == "scripted2/v2" and a["note"] == "checked when the file was read" for a in check)
    # no other model: said, not hidden
    alone_store = _store(tmp_path / "alone")
    run_room(alone_store, chat_for=lambda agent: None, actor="user:m", stages=["read"], use_ocr=False, workers=1)
    alone = Scripted({"submit_open": _extraction(alone_store), "submit_review": [review] * 3})
    run_room(alone_store, chat_for=lambda agent: alone, actor="user:m", stages=["triage", "extract"], use_ocr=False)
    last = [a for a in alone_store.authors() if a["stage"] == "check"][-1]
    assert last["note"] == "checked when the file was read; not a second opinion: the same model wrote the extraction"
    HEALTH.reset()


def test_what_the_checker_finds_stays_for_a_person_and_the_frozen_reading_is_not_read_again(tmp_path):
    # T79: a file's extraction is its frozen reading, which a run never reads again. T80: A9 checks a reading once, as
    # it is made, and what it finds is put back to the reader once (here the reader changes nothing) and stays on the
    # room for a person; a frozen reading is not checked again
    from modeler_project.dataroom.file_readings import ReadingStore

    store = _store(tmp_path)
    run_room(store, chat_for=lambda agent: None, actor="user:m", stages=["read"], use_ocr=False, workers=1)
    model = Scripted({"submit_open": _extraction(store), "submit_review": [{"tables": [ISSUE]}]})
    doc = run_room(store, chat_for=lambda agent: model, actor="user:m", stages=["triage", "extract", "check"],
                   use_ocr=False)
    assert doc["state"] == "done", doc["error"]
    assert _notes(doc)["check"] == "1 files checked, 1 issues; 1 checked when they were read (no model call)"
    assert store.reviews() == {"conc.tsv": [ISSUE]}
    sha = next(f.sha256 for f in store.files() if f.path == "conc.tsv")
    assert len(ReadingStore(store.ws).readings(sha)) == 1 and model.answers["submit_open"] == []
    # a later run: nothing is read or checked again, the finding stands
    again = Scripted({"submit_review": [{"tables": [{"table": 1, "ok": True, "issue": ""}]}]})
    doc = run_room(store, chat_for=lambda agent: again, actor="user:m", stages=["extract", "check"], use_ocr=False)
    assert _notes(doc)["extract"] == "2 files read; 2 from a frozen reading (no model call)"
    assert _notes(doc)["check"] == "1 files checked, 1 issues; 1 checked when they were read (no model call)"
    assert len(again.answers["submit_review"]) == 1
    assert store.reviews() == {"conc.tsv": [ISSUE]} and len(ReadingStore(store.ws).readings(sha)) == 1


class Mute:
    """A chat model that answers in words and never calls the submit tool it is offered."""

    provider, model = "mute", "v0"

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ChatResult:
        return ChatResult(content="It looks fine.", tool_calls=(), finish_reason="stop", usage={}, model=self.model)


def _notes(doc: dict[str, Any]) -> dict[str, str]:
    return {s["id"]: s["note"] for s in doc["stages"]}


def test_a_check_that_submitted_nothing_records_no_author(tmp_path):
    """P22 (the audit's DR-10): the checker was recorded as a file's author before it knew it had submitted a review, so
    the report's "How this report was made" named a model that checked nothing. Since T80 A9 checks as the reading is
    made: one that submits nothing is no author and leaves no review, and the reading says its tables were not checked."""
    from modeler_project.dataroom.file_readings import ReadingStore

    store = _store(tmp_path)
    run_room(store, chat_for=lambda agent: None, actor="user:m", stages=["read"], use_ocr=False, workers=1)
    writer = Scripted({"submit_open": _extraction(store)})
    run_room(store, chat_for=lambda agent: Mute() if agent == "A9" else writer, actor="user:m",
             stages=["triage", "extract"], use_ocr=False)
    sha = next(f.sha256 for f in store.files() if f.path == "conc.tsv")
    assert ("check", "conc.tsv") not in {(a["stage"], a["file"]) for a in store.authors()}
    assert not [m for m in room_view(store).made_by if m.stage == "check"] and store.review(sha) is None
    (reading,) = ReadingStore(store.ws).readings(sha)
    assert reading.check is not None and reading.check.identity == "" and "A9 gave no answer" in reading.check.not_checked


def test_stage_notes_count_a_file_with_no_answer_as_failed(tmp_path):
    """P22 (the audit's DR-10): a stage whose model submitted nothing read "2 files sorted" or "1 files checked". The note
    now counts a file with no answer as one, and the stage's notes name it with why. A9's no answer is now met as the
    reading is made (T80): the check stage says which readings were not checked."""
    store = _store(tmp_path)
    run_room(store, chat_for=lambda agent: None, actor="user:m", stages=["read"], use_ocr=False, workers=1)
    doc = run_room(store, chat_for=lambda agent: Mute(), actor="user:m", stages=["triage"], use_ocr=False)
    assert doc["state"] == "done" and _notes(doc)["triage"] == "0 of 2 files sorted; 2 gave no answer"
    assert store.stage_notes("triage") == ["conc.tsv: no answer (COMPLETED)", "synopsis.md: no answer (COMPLETED)"]
    writer = Scripted({"submit_open": _extraction(store)})
    run_room(store, chat_for=lambda agent: Mute() if agent == "A9" else writer, actor="user:m", stages=["extract"],
             use_ocr=False)
    doc = run_room(store, chat_for=lambda agent: Mute(), actor="user:m", stages=["check"], use_ocr=False)
    assert _notes(doc)["check"] == "0 of 1 files checked, 0 issues; 1 gave no answer"
    assert store.stage_notes("check") == ["conc.tsv: A9 gave no answer (COMPLETED): these tables had no second reader"]


def test_a_file_whose_reading_gets_no_answer_freezes_nothing_and_is_read_by_the_next_run(tmp_path):
    """T79, after P22 (the audit's DR-10): a file whose open pass the model ended without an answer is said in the stage's
    note and notes; nothing of it is frozen (a reading with no open pass would say the file holds nothing else, which
    nobody found), and the next run reads it from its start and drops its note."""
    from modeler_project.dataroom.file_readings import ReadingStore

    store = _store(tmp_path)
    run_room(store, chat_for=lambda agent: None, actor="user:m", stages=["read"], use_ocr=False, workers=1)

    class Partial(Scripted):
        """Reads conc.tsv; ends synopsis.md's open pass in words."""

        def complete(self, messages, tools):
            if (any(t["function"]["name"] == "submit_open" for t in tools)
                    and "Each subject received" in messages[1]["content"]):
                return Mute().complete(messages, tools)
            return super().complete(messages, tools)

    model = Partial({"submit_open": _extraction(store)[:1]})
    doc = run_room(store, chat_for=lambda agent: model, actor="user:m", stages=["triage", "extract"], use_ocr=False)
    assert doc["state"] == "done", doc["error"]
    assert _notes(doc)["extract"] == "1 of 2 files read; 1 gave no answer; 1 read now"
    assert store.stage_notes("extract") == ["synopsis.md: no answer (COMPLETED)"]
    synopsis = next(f.sha256 for f in store.files() if f.path == "synopsis.md")
    assert ReadingStore(store.ws).readings(synopsis) == () and store.extraction(synopsis) is None
    again = Scripted({"submit_open": _extraction(store)[2:]})
    doc = run_room(store, chat_for=lambda agent: again, actor="user:m", stages=["extract"], use_ocr=False)
    assert _notes(doc)["extract"] == "2 files read; 1 read now; 1 from a frozen reading (no model call)"
    assert store.stage_notes("extract") == []
    assert [f.field for f in store.extraction(synopsis)[0].facts] == ["study.dose", "study.treatment_code"]  # type: ignore[index]


def test_a_resumed_stage_keeps_the_files_that_gave_no_answer_before_the_pause(tmp_path):
    """P22's review: a resumed stage goes on without the files it did before the pause, and wrote its notes in their
    place, so a file that gave no answer before the pause was said by nothing."""
    from modeler_agents.llm import HEALTH
    from modeler_agents.run import LLMUnavailableError

    store = _store(tmp_path)
    store.add_upload("notes.md", b"# Notes\n\nThe study EX-02 was run in 2020.\n", by="user:m")
    run_room(store, chat_for=lambda agent: None, actor="user:m", stages=["read"], use_ocr=False, workers=1)
    seen: list[str] = []

    class MuteThenLost:
        """Answers the first file in words, then no answer in time."""

        provider, model = "lost", "v0"

        def complete(self, messages, tools):
            path = messages[1]["content"].split("File: ", 1)[1].split(" (", 1)[0]
            seen.append(path) if path not in seen else None
            if path == seen[0]:
                return Mute().complete(messages, tools)
            raise LLMUnavailableError("no answer within 600 s", kind="timeout")

    try:
        doc = run_room(store, chat_for=lambda agent: MuteThenLost(), actor="user:m", stages=["triage"], use_ocr=False)
        assert doc["state"] == "paused" and doc["pause"]["stage"] == "triage"
        quiet = f"{seen[0]}: no answer (COMPLETED)"
        assert store.stage_notes("triage") == [quiet]                    # written as it failed, kept through the pause
        HEALTH.reset()
        doc = run_room(store, chat_for=lambda agent: Scripted({}), actor="user:m", resume="now")
        stage = next(s for s in doc["stages"] if s["id"] == "triage")
        assert doc["state"] == "done" and (stage["done"], stage["total"]) == (3, 3)
        assert stage["note"] == "2 files sorted; 1 file tried before the pause gave no answer"
        assert store.stage_notes("triage") == [quiet]
    finally:
        HEALTH.reset()


ISSUE = {"table": 1, "ok": False, "issue": "column 3 is the period"}


def _described(store: DataRoomStore, path: str, **table: Any) -> dict[str, Any]:
    """conc.tsv's table description, for any of the concentration files (`table`: what differs)."""
    from modeler_intake.room import document_parts

    f = next(f for f in store.files() if f.path == path)
    table = _extraction(store)[0]["tables"][0] | {"part": document_parts(store.doc(f.sha256))[0].name} | table
    return {"tables": [table]}


def _lost(*_a: Any) -> None:
    from modeler_agents.run import LLMUnavailableError

    raise LLMUnavailableError("no answer within 600 s", kind="timeout")


def _path_in(store: DataRoomStore, task: str) -> str:
    """The file a request is about: named ("File: …") by the per-file agents; for the reader, which names no path (T79),
    the file every line of which the request shows (it shows a small file whole)."""
    from modeler_intake.room import document_parts

    if "File: " in task:
        return task.split("File: ", 1)[1].split(" (", 1)[0].split("\n", 1)[0]
    shown = [f.path for f in store.files() if (doc := store.doc(f.sha256)) is not None
             and all(ln.text in task for part in document_parts(doc) for ln in part.lines if ln.text.strip())]
    assert len(shown) == 1, shown
    return shown[0]


class ByFile:
    """A chat model that answers each file by `rule(submit, path, look, again)`: the submission; `...` for the usual one
    (sorted as used, typed "other", the table described or the synopsis's facts, a review with no issue); None for an
    answer in words with no submission; or it raises. `look`: the conversations on that file with that tool so far (1
    for the first); `again`: always False since T79 (the checker's round that sent a file back is retired)."""

    provider, model = "byfile", "v1"

    def __init__(self, store: DataRoomStore, rule):
        self.store, self.rule, self.looks = store, rule, {}

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ChatResult:
        if messages[-1]["role"] == "tool" and messages[-1]["content"].startswith("saved"):
            return ChatResult(content="DONE", tool_calls=(), finish_reason="stop", usage={}, model=self.model)
        submit = next(t["function"]["name"] for t in tools if t["function"]["name"].startswith("submit_"))
        task = messages[1]["content"]
        path = _path_in(self.store, task)
        if messages[-1]["role"] == "user":
            self.looks[(submit, path)] = self.looks.get((submit, path), 0) + 1
        answer = self.rule(submit, path, self.looks[(submit, path)], False)
        if answer is ...:
            answer = (_triage(task) if submit == "submit_triage" else {"tables": [{"table": 1, "ok": True, "issue": ""}]}
                      if submit == "submit_review" else {"types": ["other"]} if submit == "submit_types"
                      else _extraction(self.store)[2] if path == "synopsis.md" else _described(self.store, path))
        if answer is None:
            return Mute().complete(messages, tools)
        return ChatResult(content="", tool_calls=(ToolCall(id="c", name=submit, arguments=answer,
                                                           raw_arguments=json.dumps(answer)),),
                          finish_reason="tool_calls", usage={}, model=self.model)


class Killed(BaseException):
    """The server stopping in the middle of a run (a deploy, a restart): the run's thread is not unwound."""


def _stopped(store: DataRoomStore) -> dict[str, Any]:
    """What a stop at this moment leaves on disk: the stages' notes and the run's record."""
    return {"notes": {s: store.stage_notes(s) for s in ("triage", "extract", "check")},
            "run": json.loads(json.dumps(store.run()))}


def _recovered(store: DataRoomStore, disk: dict[str, Any]) -> None:
    """The disk as the stop left it (here Python unwound the run, a stopped server does not), then the run recorded as
    paused for `interrupted` at the stage it was in, as the API does when it starts again (`dataroom_runs.recover`)."""
    from modeler_agents.dataroom import WHERE

    for stage, notes in disk["notes"].items():
        store.set_stage_notes(stage, notes)
    doc = disk["run"]
    stage = next(s for s in doc["stages"] if s["state"] == "running")
    stage["state"] = "paused"
    doc.update(state="paused", pause={"reason": "interrupted", "said": "The server stopped during the run.", "detail": "",
                                      "stage": stage["id"], "where": WHERE[stage["id"]], "per_file": True,
                                      "done": stage.get("done", 0), "total": stage.get("total", 0), "at": "",
                                      "resume_at": ""})
    store.set_run(doc)


def test_a_restart_in_a_resumed_stage_loses_none_of_the_notes_from_before_the_pause(tmp_path):
    """P22's second review: a resumed stage emptied its notes as it started and put back those of the files tried before
    the pause only in a `finally`, which a stopped server never runs; resumed again after the restart, the stage said
    nothing of the file that gave no answer before the pause. The notes on disk are now whole at every write."""
    from modeler_agents.llm import HEALTH

    store = _store(tmp_path)
    store.add_upload("notes.md", b"# Notes\n\nThe study EX-02 was run in 2020.\n", by="user:m")
    run_room(store, chat_for=lambda agent: None, actor="user:m", stages=["read"], use_ocr=False, workers=1)
    disk: dict[str, Any] = {}
    quiet = "conc.tsv: no answer (COMPLETED)"

    def stop(*_a: Any) -> None:
        disk.update(_stopped(store))
        raise Killed

    try:
        first = ByFile(store, lambda submit, path, look, again: None if path == "conc.tsv" else _lost())
        doc = run_room(store, chat_for=lambda agent: first, actor="user:m", stages=["triage"], use_ocr=False)
        assert doc["state"] == "paused" and store.stage_notes("triage") == [quiet]
        HEALTH.reset()
        with pytest.raises(Killed):
            run_room(store, chat_for=lambda agent: ByFile(store, stop), actor="user:m", resume="now")
        assert disk["notes"]["triage"] == [quiet]                       # on disk while the resumed stage works
        _recovered(store, disk)
        doc = run_room(store, chat_for=lambda agent: ByFile(store, lambda *_a: ...), actor="user:m", resume="now")
        assert doc["state"] == "done"
        assert _notes(doc)["triage"] == "2 files sorted; 1 file tried before the pause gave no answer"
        assert store.stage_notes("triage") == [quiet]
    finally:
        HEALTH.reset()


def test_a_stage_that_fails_before_its_first_file_notes_no_file_twice(tmp_path, monkeypatch):
    """P22's second review: the notes kept from before were merged with the file as it stood, which still held them when
    the stage failed before writing its own, so a resumed stage noted one failure twice."""
    from modeler_agents.dataroom import stages
    from modeler_agents.llm import HEALTH

    real, calls = stages.describe_room, []

    def describe(*args: Any, **kw: Any) -> Any:
        calls.append(1)
        if len(calls) > 1:
            raise ValueError("a malformed dataset")
        return real(*args, **kw)

    monkeypatch.setattr(stages, "describe_room", describe)
    # a resumed extraction that fails before its first file
    store = _store(tmp_path / "resumed")
    run_room(store, chat_for=lambda agent: None, actor="user:m", stages=["read"], use_ocr=False, workers=1)
    try:
        first = ByFile(store, lambda submit, path, look, again: ... if submit == "submit_triage"
                       else None if path == "conc.tsv" else _lost())
        doc = run_room(store, chat_for=lambda agent: first, actor="user:m", stages=["triage", "extract"], use_ocr=False)
        assert doc["state"] == "paused" and store.stage_notes("extract") == ["conc.tsv: no answer (COMPLETED)"]
        HEALTH.reset()
        doc = run_room(store, chat_for=lambda agent: ByFile(store, lambda *_a: ...), actor="user:m", resume="now")
        assert doc["state"] == "failed" and "a malformed dataset" in doc["error"]
        assert store.stage_notes("extract") == ["conc.tsv: no answer (COMPLETED)"]
    finally:
        HEALTH.reset()


COA = "Certificate of Analysis\nProduct: Exampleamide Tablets 50 mg\nBatch: EX-2401\nAssay: 99.1 % of label claim\n"


def test_a_second_reader_that_cannot_answer_pauses_the_run_naming_its_own_agent(tmp_path):
    """P21 with T79: a pause names its blocker, so an administrator's change resumes only the runs it unblocks. The
    second reading of a file's required items runs on the `reader_second` agent's model when one is set: when that
    model fails, the pause names reader_second, whose model must be fixed, not A8; nothing of the file is frozen. A
    `reader_second` set to a model that cannot be used pauses the run before the stage reads anything."""
    import re

    from modeler_agents.run import LLMUnavailableError
    from modeler_project.dataroom.file_readings import ReadingStore

    class Items(Scripted):
        """Says every checklist item it is asked is not in the file; its open pass finds nothing else."""

        def complete(self, messages, tools):
            names = [t["function"]["name"] for t in tools]
            if "submit_items" in names and messages[-1]["role"] == "user":
                ids = re.findall(r"(?m)^- ([a-z0-9-]+) \(", messages[1]["content"])
                answer = {"answers": [{"item": i, "not_in_file": True, "searched": ["body"]} for i in ids]}
                return ChatResult(content="", tool_calls=(ToolCall(id="c", name="submit_items", arguments=answer,
                                                                   raw_arguments=json.dumps(answer)),),
                                  finish_reason="tool_calls", usage={}, model=self.model)
            return super().complete(messages, tools)

    class Refused(Scripted):
        provider, model = "anthropic", "claude-sonnet-5-5"

        def complete(self, messages, tools):
            raise LLMUnavailableError("The Claude API refused the key (401): invalid x-api-key", kind="key")

    store = DataRoomStore(Workspace(FileProjectStore(tmp_path), "t1", "p1"))
    store.add_upload("coa.txt", COA.encode(), by="user:m")
    run_room(store, chat_for=lambda agent: None, actor="user:m", stages=["read"], use_ocr=False, workers=1)
    models = {"A8": Items({"submit_open": [{}]}), "reader_second": Refused({})}
    doc = run_room(store, chat_for=lambda agent: models.get(agent), actor="user:m", stages=["extract"], use_ocr=False)
    pause = doc["pause"]
    assert doc["state"] == "paused" and (pause["reason"], pause["stage"]) == ("no_model", "extract")
    assert pause["blocker"] == {"agent": "reader_second", "provider": "anthropic", "model": "claude-sonnet-5-5",
                                "providers": ["anthropic"]}
    sha = store.files()[0].sha256
    assert ReadingStore(store.ws).readings(sha) == () and store.extraction(sha) is None
    # one the console chose that cannot be used: said before anything is read
    unusable = {"A8": Items({"submit_open": [{}]}), "reader_second": "no active key for the Claude API"}
    doc = run_room(store, chat_for=lambda agent: unusable.get(agent), actor="user:m", stages=["extract"], use_ocr=False)
    assert doc["state"] == "paused" and doc["pause"]["blocker"]["agent"] == "reader_second"
    assert doc["pause"]["said"] == "reader_second's model cannot be used: no active key for the Claude API."


def test_the_question_stage_reads_a_digest_of_every_file_first():
    """A6 took 2 to 9 minutes (2026-11-24): it spent its 14 turns opening files one by one and guessing part names. Code
    now gives it every file's parts and the lines that may state the question, products and design, quotable as
    written; a table's rows are left to its description."""
    from modeler_agents.dataroom.stages import question_digest
    from modeler_intake.room import read_file
    from modeler_project.dataroom.model import FileView

    letter = read_file("Cover letter.txt", (b"Dear team,\nWe ask for a PBPK model that supports the switch from the "
                                            b"clinical formulation (reference) to the commercial formulation (test).\n"
                                            b"Kind regards\n"))
    conc = read_file("conc.csv", b"Subject,Day,Time,Conc,Unit\n301,1,0.5,12.5,nmol/L\n301,1,1,30.1,nmol/L\n")
    docs = {f.path: (FileView(path=f.path, name=f.path, sha256=f.sha256, kind=f.kind, state=f.state), f.document)
            for f in (letter, conc)}
    digest = question_digest(docs, ["Cover letter.txt"])
    assert digest.index("=== Cover letter.txt") < digest.index("=== conc.csv")
    assert "We ask for a PBPK model that supports the switch" in digest         # the request, as written
    assert "parts: sheet:conc (3 lines)" in digest                              # a part named, never guessed
    assert "301 | 1 | 0.5" not in digest                                         # a table's row is not a quote
    assert len(question_digest(docs, budget=60)) < 200                          # past the budget, a file is named only


def test_a_regulator_no_file_names_is_refused_and_left_for_the_person(tmp_path):
    # the free calibration run, 2026-11-24: the made-up delivery names no agency and the model wrote "EMA"; Start would
    # have drafted it as the project's agency. Code asks for the quote, then leaves the regulator empty if none comes
    guess = {"question": "Is EX-02's test product bioequivalent?", "regulator": "EMA",
             "products": [{"name": "test product", "role": "test"}], "checklist": [], "quotes": []}
    store = _store(tmp_path)
    run_room(store, chat_for=lambda agent: None, actor="user:m", stages=["read"], use_ocr=False, workers=1)
    model = Scripted({"submit_question": [guess, guess, guess]})
    doc = run_room(store, chat_for=lambda agent: model, actor="user:m", stages=["question"], use_ocr=False)
    assert any("question.regulator: no quote names the agency" in said for said in model.seen)
    card, confirmed = store.question()
    assert card is not None and card.regulator == "" and not confirmed
    assert card.question == guess["question"]                        # the rest of the card is kept
    note = {s["id"]: s["note"] for s in doc["stages"]}["question"]
    assert note.endswith("no file names the regulator: give it on the card")


def test_a_regulator_a_file_names_is_kept_with_codes_quote_when_the_agent_gave_none(tmp_path):
    # the validation run of 2026-11-28 (project 1): the technical request says "submitted to the FDA", the agent wrote
    # "FDA" with no quote, and the regulator was cleared. Code now finds the line and quotes it
    card = {"question": "Is EX-02's test product bioequivalent?", "regulator": "FDA",
            "products": [{"name": "test product", "role": "test"}], "checklist": [], "quotes": []}
    store = _store(tmp_path)
    store.add_upload("request.md", b"# Technical request\n\nThe change is submitted to the FDA as a post-approval change.\n",
                     by="user:m")
    run_room(store, chat_for=lambda agent: None, actor="user:m", stages=["read"], use_ocr=False, workers=1)
    model = Scripted({"submit_question": [card, card, card]})
    doc = run_room(store, chat_for=lambda agent: model, actor="user:m", stages=["question"], use_ocr=False)
    saved, _confirmed = store.question()
    assert saved is not None and saved.regulator == "FDA"
    (quote,) = [q for q in saved.quotes if q.field == "question.regulator"]
    assert quote.file == "request.md" and "submitted to the FDA" in quote.quote and quote.value == "FDA"
    note = {s["id"]: s["note"] for s in doc["stages"]}["question"]
    assert "no file names the regulator" not in note
