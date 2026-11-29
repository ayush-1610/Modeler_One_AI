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
    """A chat model that answers by the submit tool it is offered, from a script, and says DONE after "saved"."""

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
        answer = _triage(user) if submit == "submit_triage" else self.answers[submit].pop(0)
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
    from modeler_intake.room import document_parts

    conc = next(f for f in store.files() if f.name == "conc.tsv")
    part = document_parts(store.doc(conc.sha256))[0].name
    table = {"file": "conc.tsv", "kind": "concentrations", "about": "EX-02", "part": part, "header_lines": [1],
             "first_line": 2, "last_line": 9, "time_unit": "h", "value_unit": "ng/mL", "zero_means_blq": True,
             "columns": [{"index": 1, "role": "subject"}, {"index": 2, "role": "treatment"}, {"index": 3, "role": "period"}]
             + [{"index": 4 + i, "role": "value", "time": t} for i, t in enumerate(TIMES)]}
    wrong = {"field": "study.dose", "subject": "EX-02", "value": "500", "unit": "mg", "quote": "Each subject received 500 mg."}
    right = {"field": "study.dose", "subject": "EX-02", "value": "50", "unit": "mg", "quote": "Each subject received 50 mg."}
    code = {"field": "study.treatment_code", "subject": "A", "value": "reference product",
            "quote": "A = reference product; B = test product."}
    return [{"file": "conc.tsv", "tables": [table]},                       # conc.tsv
            {"file": "synopsis.md", "facts": [wrong, code]},              # synopsis: a misread dose, sent back …
            {"file": "synopsis.md", "facts": [right, code]}]              # … and corrected


def test_a_run_reads_sorts_extracts_and_a_refused_fact_is_corrected_by_the_model(tmp_path):
    store = _store(tmp_path)
    run_room(store, chat_for=lambda agent: None, actor="user:m", stages=["read"], use_ocr=False, workers=1)
    model = Scripted({"submit_extraction": _extraction(store),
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
    model = Scripted({"submit_extraction": _extraction(store),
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
    # plan §9's second opinion (the governance review, 2026-11-22): A9 is not A8's model when the chain has another
    from modeler_agents.llm import HEALTH, FallbackChat

    store = _store(tmp_path)
    run_room(store, chat_for=lambda agent: None, actor="user:m", stages=["read"], use_ocr=False, workers=1)
    writer = Scripted({"submit_extraction": _extraction(store)})
    run_room(store, chat_for=lambda agent: writer, actor="user:m", stages=["triage", "extract"], use_ocr=False)

    class Other(Scripted):
        provider, model = "scripted2", "v2"

    review = {"tables": [{"table": 1, "ok": True, "issue": ""}]}
    HEALTH.reset()
    chain = FallbackChat([Scripted({"submit_review": [review] * 3}), Other({"submit_review": [review] * 3})],
                         labels=["Writer", "Other"])
    run_room(store, chat_for=lambda agent: chain, actor="user:m", stages=["check"], use_ocr=False)
    check = [a for a in store.authors() if a["stage"] == "check"]
    assert check and all(a["identity"] == "scripted2/v2" and a["note"] == "" for a in check)
    alone = Scripted({"submit_review": [review] * 3})                 # no other model: said, not hidden
    run_room(store, chat_for=lambda agent: alone, actor="user:m", stages=["check"], use_ocr=False, redo=["check"])
    last = [a for a in store.authors() if a["stage"] == "check"][-1]
    assert last["note"] == "not a second opinion: the same model wrote the extraction"
    HEALTH.reset()


def test_what_the_checker_finds_goes_back_to_the_extractor_once(tmp_path):
    # a new delivery, 2026-11-24: A9 saw a column described wrongly, but A8 never heard of it. Now each file A9 flags is
    # extracted again with the issue in its prompt, then checked again; one round only.
    store = _store(tmp_path)
    run_room(store, chat_for=lambda agent: None, actor="user:m", stages=["read"], use_ocr=False, workers=1)
    first = _extraction(store)
    model = Scripted({"submit_extraction": first + [first[0]],       # conc.tsv again, on the checker's word
                      "submit_review": [{"tables": [{"table": 1, "ok": False, "issue": "column 3 is the period"}]},
                                        {"tables": [{"table": 1, "ok": True, "issue": ""}]}]})
    prompts: list[str] = []
    complete = model.complete

    def recording(messages, tools):
        prompts.append(messages[1]["content"])
        return complete(messages, tools)

    model.complete = recording  # type: ignore[method-assign]
    doc = run_room(store, chat_for=lambda agent: model, actor="user:m", stages=["triage", "extract", "check"],
                   use_ocr=False)
    note = next(s["note"] for s in doc["stages"] if s["id"] == "check")
    assert "1 flagged file extracted again with the checker's issues; 0 still have issues" in note
    again = sorted({p for p in prompts if "A checker read your earlier description" in p})   # one conversation, two calls
    assert len(again) == 1 and "column 3 is the period" in again[0] and "File: conc.tsv" in again[0]
    assert store.reviews() == {}


class Mute:
    """A chat model that answers in words and never calls the submit tool it is offered."""

    provider, model = "mute", "v0"

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ChatResult:
        return ChatResult(content="It looks fine.", tool_calls=(), finish_reason="stop", usage={}, model=self.model)


def _notes(doc: dict[str, Any]) -> dict[str, str]:
    return {s["id"]: s["note"] for s in doc["stages"]}


def test_a_check_that_submitted_nothing_records_no_author(tmp_path):
    """P22 (the audit's DR-10): the checker was recorded as a file's author before it knew it had submitted a review, so
    the report's "How this report was made" named a model that checked nothing, and after a redo the model that did not
    answer in place of the one whose review stands."""
    store = _store(tmp_path)
    run_room(store, chat_for=lambda agent: None, actor="user:m", stages=["read"], use_ocr=False, workers=1)
    writer = Scripted({"submit_extraction": _extraction(store)})
    run_room(store, chat_for=lambda agent: writer, actor="user:m", stages=["triage", "extract"], use_ocr=False)
    sha = next(f.sha256 for f in store.files() if f.path == "conc.tsv")

    run_room(store, chat_for=lambda agent: Mute(), actor="user:m", stages=["check"], use_ocr=False)
    assert ("check", "conc.tsv") not in {(a["stage"], a["file"]) for a in store.authors()}
    assert not [m for m in room_view(store).made_by if m.stage == "check"] and store.review(sha) is None

    class Other(Scripted):
        provider, model = "scripted2", "v2"

    other = Other({"submit_review": [{"tables": [{"table": 1, "ok": True, "issue": ""}]}]})
    run_room(store, chat_for=lambda agent: other, actor="user:m", stages=["check"], use_ocr=False)
    run_room(store, chat_for=lambda agent: Mute(), actor="user:m", stages=["check"], use_ocr=False, redo=["check"])
    (row,) = [m for m in room_view(store).made_by if m.stage == "check"]
    assert row.model == store.review(sha)["agent"] == "scripted2/v2"           # type: ignore[index]
    assert [a["identity"] for a in store.authors() if a["stage"] == "check"] == ["scripted2/v2"]


def test_stage_notes_count_a_file_with_no_answer_as_failed(tmp_path):
    """P22 (the audit's DR-10): a stage whose model submitted nothing read "2 files sorted" or "1 files checked". The note
    now counts a file with no answer as one, and the stage's notes name it with why."""
    store = _store(tmp_path)
    run_room(store, chat_for=lambda agent: None, actor="user:m", stages=["read"], use_ocr=False, workers=1)
    doc = run_room(store, chat_for=lambda agent: Mute(), actor="user:m", stages=["triage"], use_ocr=False)
    assert doc["state"] == "done" and _notes(doc)["triage"] == "0 of 2 files sorted; 2 gave no answer"
    assert store.stage_notes("triage") == ["conc.tsv: no answer (COMPLETED)", "synopsis.md: no answer (COMPLETED)"]
    writer = Scripted({"submit_extraction": _extraction(store)})
    run_room(store, chat_for=lambda agent: writer, actor="user:m", stages=["extract"], use_ocr=False)
    doc = run_room(store, chat_for=lambda agent: Mute(), actor="user:m", stages=["check"], use_ocr=False)
    assert _notes(doc)["check"] == "0 of 1 files checked, 0 issues; 1 gave no answer"
    assert store.stage_notes("check") == ["conc.tsv: no answer (COMPLETED)"]


def test_a_round_whose_extractor_gives_no_answer_does_not_say_it_extracted_again(tmp_path):
    """P22 (the audit's DR-10): the checker's round said "1 flagged file extracted again with the checker's issues" when
    the extractor gave no new answer, and its notes replaced the main pass's files with no answer."""
    store = _store(tmp_path)
    run_room(store, chat_for=lambda agent: None, actor="user:m", stages=["read"], use_ocr=False, workers=1)

    class Partial(Scripted):
        """Describes conc.tsv once; no answer for synopsis.md, nor for conc.tsv sent back with the checker's issues."""

        def complete(self, messages, tools):
            task = messages[1]["content"]
            if (any(t["function"]["name"] == "submit_extraction" for t in tools)
                    and ("File: synopsis.md" in task or "A checker read your earlier description" in task)):
                return Mute().complete(messages, tools)
            return super().complete(messages, tools)

    issue = {"table": 1, "ok": False, "issue": "column 3 is the period"}
    model = Partial({"submit_extraction": _extraction(store)[:1], "submit_review": [{"tables": [issue]}]})
    doc = run_room(store, chat_for=lambda agent: model, actor="user:m", stages=["triage", "extract", "check"],
                   use_ocr=False)
    assert _notes(doc)["extract"] == "1 of 2 files extracted; 1 gave no answer"
    note = _notes(doc)["check"]
    assert "extracted again" not in note and "1 flagged file gave no new answer and keeps the checker's issues" in note
    assert store.reviews() == {"conc.tsv": [issue]}                       # its review stands, issues and all
    assert store.stage_notes("extract") == ["synopsis.md: no answer (COMPLETED)", "conc.tsv: no answer (COMPLETED)"]
    # P22's review: a later round that sends conc.tsv back again and gets an answer does not keep its note
    again = Scripted({"submit_extraction": _extraction(store)[:1], "submit_review": [{"tables": [{"table": 1, "ok": True,
                                                                                                    "issue": ""}]}]})
    doc = run_room(store, chat_for=lambda agent: again, actor="user:m", stages=["check"], use_ocr=False)
    assert "1 flagged file extracted again with the checker's issues; 0 still have issues" in _notes(doc)["check"]
    assert store.stage_notes("extract") == ["synopsis.md: no answer (COMPLETED)"]


def test_a_flagged_file_whose_check_again_gives_no_answer_is_not_said_to_still_have_issues(tmp_path):
    """P22's review: the round counted a redone file as still having issues from the review of its earlier extraction,
    when the look at the new one gave no answer: nobody checked the new extraction."""
    store = _store(tmp_path)
    run_room(store, chat_for=lambda agent: None, actor="user:m", stages=["read"], use_ocr=False, workers=1)

    class FlagsThenMute(Scripted):
        """Flags conc.tsv on its first look; answers in words on every look after."""

        looks = 0

        def complete(self, messages, tools):
            if any(t["function"]["name"] == "submit_review" for t in tools) and messages[-1]["role"] == "user":
                self.looks += 1
                if self.looks > 1:
                    return Mute().complete(messages, tools)
            return super().complete(messages, tools)

    first = _extraction(store)
    issue = {"table": 1, "ok": False, "issue": "column 3 is the period"}
    model = FlagsThenMute({"submit_extraction": first + [first[0]], "submit_review": [{"tables": [issue]}]})
    doc = run_room(store, chat_for=lambda agent: model, actor="user:m", stages=["triage", "extract", "check"],
                   use_ocr=False)
    sha = next(f.sha256 for f in store.files() if f.path == "conc.tsv")
    assert (store.extraction(sha) or (None, {}))[1].get("checker_issues") == "1" and not store.review_current(sha)
    assert _notes(doc)["check"] == ("1 files checked, 1 issues; 1 flagged file extracted again with the checker's issues; "
                                    "1 gave no answer when checked again")
    assert store.stage_notes("check") == ["conc.tsv: no answer (COMPLETED)"]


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


def test_a_pause_in_the_checkers_round_keeps_the_main_pass_notes_through_the_resume(tmp_path):
    """P22's review: the round's extraction wrote its notes in place of the main pass's, and a pause in the round's look
    skipped putting them back; after the resume, the check stage (no file left) wrote its notes in place of the main
    pass's. Each stage's notes keep the main pass's files with no answer."""
    from modeler_agents.llm import HEALTH
    from modeler_agents.run import LLMUnavailableError
    from modeler_intake.room import document_parts

    store = _store(tmp_path)
    store.add_upload("conc2.tsv", CONC.replace("\t10", "\t11").encode(), by="user:m")
    run_room(store, chat_for=lambda agent: None, actor="user:m", stages=["read"], use_ocr=False, workers=1)
    issue = {"table": 1, "ok": False, "issue": "column 3 is the period"}

    def described(path: str) -> dict[str, Any]:
        f = next(f for f in store.files() if f.path == path)
        table = _extraction(store)[0]["tables"][0] | {"file": path, "part": document_parts(store.doc(f.sha256))[0].name}
        return {"file": path, "tables": [table]}

    class ByFile:
        """synopsis.md: no description; conc.tsv: no review; conc2.tsv flagged, then its look again `again`."""

        provider, model = "byfile", "v1"

        def __init__(self, again: str):
            self.again, self.looks = again, 0

        def complete(self, messages, tools):
            if messages[-1]["role"] == "tool" and messages[-1]["content"].startswith("saved"):
                return ChatResult(content="DONE", tool_calls=(), finish_reason="stop", usage={}, model=self.model)
            submit = next(t["function"]["name"] for t in tools if t["function"]["name"].startswith("submit_"))
            task = messages[1]["content"]
            path = task.split("File: ", 1)[1].split(" (", 1)[0].split("\n", 1)[0]
            if submit == "submit_triage":
                answer = _triage(task)
            elif submit == "submit_extraction":
                if path == "synopsis.md":
                    return Mute().complete(messages, tools)
                answer = described(path)
            elif path == "conc.tsv":
                return Mute().complete(messages, tools)
            else:
                self.looks += 1
                if self.looks > 1 and self.again == "lost":
                    raise LLMUnavailableError("no answer within 600 s", kind="timeout")
                answer = {"tables": [issue if self.looks == 1 and self.again != "ok" else {"table": 1, "ok": True}]}
            return ChatResult(content="", tool_calls=(ToolCall(id="c", name=submit, arguments=answer,
                                                               raw_arguments=json.dumps(answer)),),
                              finish_reason="tool_calls", usage={}, model=self.model)

    lost, ok = ByFile("lost"), ByFile("ok")
    try:
        doc = run_room(store, chat_for=lambda agent: lost, actor="user:m", stages=["triage", "extract", "check"],
                       use_ocr=False)
        assert doc["state"] == "paused" and doc["pause"]["stage"] == "check"
        assert store.stage_notes("extract") == ["synopsis.md: no answer (COMPLETED)"]
        assert store.stage_notes("check") == ["conc.tsv: no answer (COMPLETED)"]
        HEALTH.reset()
        doc = run_room(store, chat_for=lambda agent: ok, actor="user:m", resume="now")
        assert doc["state"] == "done"
        assert _notes(doc)["check"] == ("0 files checked, 0 issues; 1 file tried before the pause gave no answer; 1 file "
                                        "extracted again before the pause checked again")
        assert store.stage_notes("extract") == ["synopsis.md: no answer (COMPLETED)"]
        assert store.stage_notes("check") == ["conc.tsv: no answer (COMPLETED)"]
        assert store.reviews() == {}                                    # conc2.tsv's new extraction checked: no issue
    finally:
        HEALTH.reset()


ISSUE = {"table": 1, "ok": False, "issue": "column 3 is the period"}


def _described(store: DataRoomStore, path: str, **table: Any) -> dict[str, Any]:
    """conc.tsv's table description, for any of the concentration files (`table`: what differs)."""
    from modeler_intake.room import document_parts

    f = next(f for f in store.files() if f.path == path)
    table = _extraction(store)[0]["tables"][0] | {"file": path, "part": document_parts(store.doc(f.sha256))[0].name} | table
    return {"file": path, "tables": [table]}


def _lost(*_a: Any) -> None:
    from modeler_agents.run import LLMUnavailableError

    raise LLMUnavailableError("no answer within 600 s", kind="timeout")


class ByFile:
    """A chat model that answers each file by `rule(submit, path, look, again)`: the submission; `...` for the usual one
    (sorted as used, the table described or the synopsis's facts, a review with no issue); None for an answer in words
    with no submission; or it raises. `look`: the conversations on that file with that tool so far (1 for the first);
    `again`: the extractor's pass on the checker's issues."""

    provider, model = "byfile", "v1"

    def __init__(self, store: DataRoomStore, rule):
        self.store, self.rule, self.looks = store, rule, {}

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ChatResult:
        if messages[-1]["role"] == "tool" and messages[-1]["content"].startswith("saved"):
            return ChatResult(content="DONE", tool_calls=(), finish_reason="stop", usage={}, model=self.model)
        submit = next(t["function"]["name"] for t in tools if t["function"]["name"].startswith("submit_"))
        task = messages[1]["content"]
        path = task.split("File: ", 1)[1].split(" (", 1)[0].split("\n", 1)[0]
        if messages[-1]["role"] == "user":
            self.looks[(submit, path)] = self.looks.get((submit, path), 0) + 1
        answer = self.rule(submit, path, self.looks[(submit, path)], "A checker read your earlier description" in task)
        if answer is ...:
            answer = (_triage(task) if submit == "submit_triage" else {"tables": [{"table": 1, "ok": True, "issue": ""}]}
                      if submit == "submit_review" else _extraction(self.store)[2] if path == "synopsis.md"
                      else _described(self.store, path))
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


def test_a_restart_in_the_checkers_round_loses_none_of_the_main_pass_notes(tmp_path):
    """P22's second review: the round's extraction emptied the extract stage's notes as it started and put back the main
    pass's only in a `finally`; after a restart in the round, the extract stage (done, never run again) kept no note of
    the file that gave no answer, while its note still counted it."""
    from modeler_agents.llm import HEALTH

    store = _store(tmp_path)
    run_room(store, chat_for=lambda agent: None, actor="user:m", stages=["read"], use_ocr=False, workers=1)
    disk: dict[str, Any] = {}

    def first(submit: str, path: str, look: int, again: bool) -> Any:
        if submit == "submit_extraction" and again:                  # the server stops while A8 works on the issues
            disk.update(_stopped(store))
            raise Killed
        if submit == "submit_extraction" and path == "synopsis.md":
            return None
        return {"tables": [ISSUE]} if submit == "submit_review" else ...

    try:
        with pytest.raises(Killed):
            run_room(store, chat_for=lambda agent: ByFile(store, first), actor="user:m",
                     stages=["triage", "extract", "check"], use_ocr=False)
        assert disk["notes"]["extract"] == ["synopsis.md: no answer (COMPLETED)"]
        _recovered(store, disk)
        doc = run_room(store, chat_for=lambda agent: ByFile(store, lambda *_a: ...), actor="user:m", resume="now")
        assert doc["state"] == "done" and _notes(doc)["extract"] == "1 of 2 files extracted; 1 gave no answer"
        assert store.stage_notes("extract") == ["synopsis.md: no answer (COMPLETED)"]
        assert "1 flagged file extracted again with the checker's issues; 0 still have issues" in _notes(doc)["check"]
    finally:
        HEALTH.reset()


def test_a_flagged_file_extracted_again_with_no_table_is_not_said_to_have_given_no_answer(tmp_path):
    """P22's second review: a file whose extraction made again on the checker's issues has no table is never put to the
    checker (it checks tables), yet the round said it "gave no answer when checked again", and every later check run said
    it was "extracted again before the pause checked again (1 gave no answer)", with no pause and no checker asked."""
    store = _store(tmp_path)
    run_room(store, chat_for=lambda agent: None, actor="user:m", stages=["read"], use_ocr=False, workers=1)

    def rule(submit: str, path: str, look: int, again: bool) -> Any:
        if submit == "submit_extraction" and again:
            return {"file": path, "tables": []}                       # what could not be fixed, left out
        return {"tables": [ISSUE]} if submit == "submit_review" else ...

    model = ByFile(store, rule)
    doc = run_room(store, chat_for=lambda agent: model, actor="user:m", stages=["triage", "extract", "check"],
                   use_ocr=False)
    assert doc["state"] == "done" and model.looks[("submit_review", "conc.tsv")] == 1     # the main pass's look only
    assert _notes(doc)["check"] == ("1 files checked, 1 issues; 1 flagged file extracted again with the checker's "
                                    "issues; 1 has no table left to check")
    assert store.stage_notes("check") == []
    later = ByFile(store, rule)
    doc = run_room(store, chat_for=lambda agent: later, actor="user:m", stages=["check"], use_ocr=False)
    assert _notes(doc)["check"] == "0 files checked, 0 issues" and later.looks == {}


@pytest.mark.parametrize("resumed", ["answers", "answers in words"])
def test_a_file_the_round_checks_again_after_a_pause_is_not_counted_as_tried_before_it(tmp_path, resumed):
    """P22's second review: "F files tried before the pause gave no answer" was counted before the checker's round went
    on, from notes that held the round's own; the round then checked those files again, so the stage note counted a file
    as unanswered that had its review, or counted one file twice."""
    from modeler_agents.llm import HEALTH

    store = _store(tmp_path)
    store.add_upload("conc2.tsv", CONC.replace("\t10", "\t11").encode(), by="user:m")
    store.add_upload("conc3.tsv", CONC.replace("\t10", "\t12").encode(), by="user:m")
    run_room(store, chat_for=lambda agent: None, actor="user:m", stages=["read"], use_ocr=False, workers=1)

    def first(submit: str, path: str, look: int, again: bool) -> Any:
        if submit != "submit_review" or path == "conc.tsv":
            return ...
        if look == 1:
            return {"tables": [ISSUE]}
        return None if path == "conc2.tsv" else _lost()               # the round: conc2 in words, conc3 pauses the run

    def then(submit: str, path: str, look: int, again: bool) -> Any:
        return None if submit == "submit_review" and path == "conc2.tsv" and resumed == "answers in words" else ...

    one, two = ByFile(store, first), ByFile(store, then)
    try:
        doc = run_room(store, chat_for=lambda agent: one, actor="user:m", stages=["triage", "extract", "check"],
                       use_ocr=False)
        assert doc["state"] == "paused" and doc["pause"]["stage"] == "check"
        assert store.stage_notes("check") == ["conc2.tsv: no answer (COMPLETED)"]
        HEALTH.reset()
        doc = run_room(store, chat_for=lambda agent: two, actor="user:m", resume="now")
        assert doc["state"] == "done"
        if resumed == "answers":
            assert _notes(doc)["check"] == "0 files checked, 0 issues; 2 files extracted again before the pause checked again"
            assert store.stage_notes("check") == [] and store.reviews() == {}
        else:
            assert _notes(doc)["check"] == ("0 files checked, 0 issues; 2 files extracted again before the pause checked "
                                            "again (1 gave no answer)")
            assert store.stage_notes("check") == ["conc2.tsv: no answer (COMPLETED)"]
    finally:
        HEALTH.reset()


class _Other(ByFile):
    """`ByFile` as another model, so the answer cache does not answer for it."""

    provider, model = "other", "v9"


def _sent_back_and_unchecked(store: DataRoomStore) -> None:
    """Run 1: conc.tsv flagged, extracted again with the checker's issues, and its look again an answer in words."""
    flags = ByFile(store, lambda submit, path, look, again: ({"tables": [ISSUE]} if look == 1 else None)
                   if submit == "submit_review" else ...)
    doc = run_room(store, chat_for=lambda agent: flags, actor="user:m", stages=["triage", "extract", "check"],
                   use_ocr=False)
    sha = next(f.sha256 for f in store.files() if f.path == "conc.tsv")
    assert doc["state"] == "done" and doc["pause"] is None
    assert (store.extraction(sha) or (None, {}))[1].get("checker_issues") and not store.review_current(sha)


def test_a_file_the_main_pass_just_checked_is_not_checked_again_by_the_round(tmp_path):
    """P22's third review: a file sent back in an earlier run whose look again gave no answer was taken by every later
    check run as sent back before a pause: its main pass asked it, then the round asked it again, so the stage note
    counted the one silent file twice ("0 of 1 files checked, 0 issues; 1 gave no answer; 1 file extracted again before
    the pause checked again (1 gave no answer)"), of a run that never paused, while its notes held the file once."""
    store = _store(tmp_path)
    run_room(store, chat_for=lambda agent: None, actor="user:m", stages=["read"], use_ocr=False, workers=1)
    _sent_back_and_unchecked(store)
    for _later in range(2):                                           # each later run alike
        quiet = _Other(store, lambda *_a: None)                       # the checker answers in words every time
        doc = run_room(store, chat_for=lambda agent, model=quiet: model, actor="user:m", stages=["check"], use_ocr=False)
        assert doc["state"] == "done" and doc["resumes"] == []
        assert quiet.looks == {("submit_review", "conc.tsv"): 1}      # the main pass's look only
        assert _notes(doc)["check"] == "0 of 1 files checked, 0 issues; 1 gave no answer"
        assert store.stage_notes("check") == ["conc.tsv: no answer (COMPLETED)"]


def test_a_resumed_check_stage_does_not_ask_twice_a_file_its_main_pass_asked(tmp_path):
    """P22's third review: the round paused in its look at files the main pass had not checked (their reviews were
    current); resumed, the main pass asked them, then the round asked the silent one again, so the note counted its one
    failure in this call twice ("1 of 2 files checked, 0 issues; 1 gave no answer; 1 file extracted again before the
    pause checked again (1 gave no answer)") and left out the other file it had also sent back."""
    from modeler_agents.llm import HEALTH

    store = _store(tmp_path)
    store.add_upload("conc2.tsv", CONC.replace("\t10", "\t11").encode(), by="user:m")
    run_room(store, chat_for=lambda agent: None, actor="user:m", stages=["read"], use_ocr=False, workers=1)
    # both concentration files flagged; the round's extractor gives no answer, so their reviews stay current
    flags = ByFile(store, lambda submit, path, look, again: None if again
                   else {"tables": [ISSUE]} if submit == "submit_review" else ...)
    run_room(store, chat_for=lambda agent: flags, actor="user:m", stages=["triage", "extract", "check"], use_ocr=False)
    assert set(store.reviews()) == {"conc.tsv", "conc2.tsv"}
    # a check run: no file for its main pass; the round sends both back, then conc.tsv answers in words and conc2 pauses
    pausing = _Other(store, lambda submit, path, look, again: (None if path == "conc.tsv" else _lost())
                     if submit == "submit_review" else ...)
    try:
        doc = run_room(store, chat_for=lambda agent: pausing, actor="user:m", stages=["check"], use_ocr=False)
        assert doc["state"] == "paused" and doc["pause"]["stage"] == "check"
        assert not next(s for s in doc["stages"] if s["id"] == "check").get("attempted")
        HEALTH.reset()

        class Third(ByFile):
            provider, model = "third", "v3"

        resumed = Third(store, lambda submit, path, look, again: None if submit == "submit_review" and path == "conc.tsv"
                        else ...)
        doc = run_room(store, chat_for=lambda agent: resumed, actor="user:m", resume="now")
        assert doc["state"] == "done"
        assert resumed.looks == {("submit_review", "conc.tsv"): 1, ("submit_review", "conc2.tsv"): 1}
        assert _notes(doc)["check"] == "1 of 2 files checked, 0 issues; 1 gave no answer"
        assert store.stage_notes("check") == ["conc.tsv: no answer (COMPLETED)"]
    finally:
        HEALTH.reset()


@pytest.mark.parametrize("resumed", [True, False])
def test_the_round_says_before_the_pause_only_of_a_resumed_check_stage(tmp_path, resumed):
    """P22's third review: the round said a file sent back and not checked since was "extracted again before the pause"
    whether or not the check stage had paused. It says so only when the stage went on after a pause in this call."""
    from modeler_agents.dataroom import stages
    from modeler_agents.dataroom.run import _check_again

    store = _store(tmp_path)
    run_room(store, chat_for=lambda agent: None, actor="user:m", stages=["read"], use_ocr=False, workers=1)
    _sent_back_and_unchecked(store)
    said, asked = _check_again(store, lambda agent: Mute(), "user:m", None, None, stages, resumed=resumed)
    when = "before the pause" if resumed else "in an earlier run"
    assert (said, asked) == (f"1 file extracted again {when} checked again (1 gave no answer)", {"conc.tsv"})
    # a file the main pass was done with in the same call is left to that pass's note
    assert _check_again(store, lambda agent: Mute(), "user:m", None, None, stages, checked={"conc.tsv"},
                        resumed=resumed) == ("", set())


def test_a_stage_that_fails_before_its_first_file_notes_no_file_twice(tmp_path, monkeypatch):
    """P22's second review: the notes kept from before were merged with the file as it stood, which still held them when
    the stage failed before writing its own, so a resumed stage, or the checker's round, noted one failure twice."""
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
    # the checker's round, whose extraction fails before its first file
    calls.clear()
    store = _store(tmp_path / "round")
    run_room(store, chat_for=lambda agent: None, actor="user:m", stages=["read"], use_ocr=False, workers=1)
    model = ByFile(store, lambda submit, path, look, again: None if submit == "submit_extraction" and path == "synopsis.md"
                   else {"tables": [ISSUE]} if submit == "submit_review" else ...)
    doc = run_room(store, chat_for=lambda agent: model, actor="user:m", stages=["triage", "extract", "check"],
                   use_ocr=False)
    assert doc["state"] == "failed" and len(calls) == 2
    assert store.stage_notes("extract") == ["synopsis.md: no answer (COMPLETED)"]


def test_the_round_keeps_the_main_pass_note_of_a_file_its_check_did_not_ask(tmp_path):
    """P22's second review: the round dropped the main pass's note of every flagged file, even one its check never asked
    (a file that got no new extraction keeps its review), so a check that gave no answer was noted by nothing."""
    store = _store(tmp_path)
    run_room(store, chat_for=lambda agent: None, actor="user:m", stages=["read"], use_ocr=False, workers=1)
    flags = ByFile(store, lambda submit, path, look, again: None if again
                   else {"tables": [ISSUE]} if submit == "submit_review" else ...)
    run_room(store, chat_for=lambda agent: flags, actor="user:m", stages=["triage", "extract", "check"], use_ocr=False)
    assert store.reviews() == {"conc.tsv": [ISSUE]}                   # A8 gave no new answer: the review stands
    doc = run_room(store, chat_for=lambda agent: Mute(), actor="user:m", stages=["check"], use_ocr=False, redo=["check"])
    assert _notes(doc)["check"] == ("0 of 1 files checked, 0 issues; 1 gave no answer; 1 flagged file gave no new answer "
                                    "and keeps the checker's issues")
    assert store.stage_notes("check") == ["conc.tsv: no answer (COMPLETED)"]


def test_a_pause_in_the_round_keeps_the_note_of_a_flagged_file_it_did_not_reach(tmp_path):
    """P22's second review: a pause in the round's extraction dropped the main pass's note of every flagged file, even
    one the round had not reached, so the paused run's notes left out a failure that happened. A file the round reaches
    after the resume is said as the round found it."""
    from modeler_agents.llm import HEALTH

    store = _store(tmp_path)                                          # conc.tsv, synopsis.md, then conc2.tsv
    store.add_upload("conc2.tsv", CONC.replace("\t10", "\t11").encode(), by="user:m")
    run_room(store, chat_for=lambda agent: None, actor="user:m", stages=["read"], use_ocr=False, workers=1)
    # conc2.tsv flagged, and no new answer in the round: it keeps its extraction and its review with the issue
    one = ByFile(store, lambda submit, path, look, again: None if again
                 else {"tables": [ISSUE]} if submit == "submit_review" and path == "conc2.tsv" else ...)
    run_room(store, chat_for=lambda agent: one, actor="user:m", stages=["triage", "extract", "check"], use_ocr=False)

    def two(submit: str, path: str, look: int, again: bool) -> Any:
        if submit == "submit_extraction" and again:
            return _lost()                                            # the round pauses on conc.tsv, before conc2.tsv
        if submit == "submit_extraction" and path != "synopsis.md":
            # conc2.tsv: no answer, so it keeps its extraction and review; conc.tsv: a new description, flagged
            return None if path == "conc2.tsv" else _described(store, path, about="EX-02 (again)")
        return {"tables": [ISSUE]} if submit == "submit_review" else ...

    try:
        model = ByFile(store, two)
        doc = run_room(store, chat_for=lambda agent: model, actor="user:m", stages=["extract", "check"], redo=["extract"],
                       use_ocr=False)
        assert doc["state"] == "paused" and doc["pause"]["stage"] == "check"
        assert model.looks[("submit_extraction", "conc2.tsv")] == 1     # the main pass only: the round never reached it
        assert _notes(doc)["extract"] == "2 of 3 files extracted; 1 gave no answer"
        assert store.stage_notes("extract") == ["conc2.tsv: no answer (COMPLETED)"]
        HEALTH.reset()
        doc = run_room(store, chat_for=lambda agent: ByFile(store, lambda *_a: ...), actor="user:m", resume="now")
        assert doc["state"] == "done"
        assert "2 flagged files extracted again with the checker's issues; 0 still have issues" in _notes(doc)["check"]
        assert store.stage_notes("extract") == []                       # answered in the round: said as it found it
    finally:
        HEALTH.reset()


def test_an_extractor_that_fails_in_the_checkers_round_pauses_the_run_naming_a8_not_the_checker(tmp_path):
    """P21: a pause names its blocker (agent, provider, model), so an administrator's change resumes only the runs it
    unblocks. The checker's round sends a flagged file back to the extractor during the check stage: when the extractor
    fails there, the pause names A8, whose model must be fixed, not A9 (the stage's own agent)."""
    from modeler_agents.run import LLMUnavailableError

    class Refused(Scripted):
        provider, model = "anthropic", "claude-opus-5-5"

        def complete(self, messages, tools):
            if "A checker read your earlier description" in messages[1]["content"]:
                raise LLMUnavailableError("The Claude API refused the key (401): invalid x-api-key", kind="key")
            return super().complete(messages, tools)

    store = _store(tmp_path)
    run_room(store, chat_for=lambda agent: None, actor="user:m", stages=["read"], use_ocr=False, workers=1)
    extractor = Refused({"submit_extraction": _extraction(store)})
    checker = Scripted({"submit_review": [{"tables": [{"table": 1, "ok": False, "issue": "column 3 is the period"}]}]})
    sorter = Scripted({})
    models = {"A7": sorter, "A8": extractor, "A9": checker}
    doc = run_room(store, chat_for=lambda agent: models[agent], actor="user:m", stages=["triage", "extract", "check"],
                   use_ocr=False)
    pause = doc["pause"]
    assert doc["state"] == "paused" and (pause["reason"], pause["stage"], pause["resume_at"]) == ("no_model", "check", None)
    assert pause["blocker"] == {"agent": "A8", "provider": "anthropic", "model": "claude-opus-5-5", "providers": ["anthropic"]}
    assert pause["said"] == "anthropic/claude-opus-5-5 cannot be used (its key was refused)."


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
