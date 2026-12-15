"""T95: a room run never stops on one file. A file whose reading raises is left unread, named with why, and the run goes
on to the other files and the next stages; a pause and a spent cap still stop it, as before. A stored document that
names other content than the one it is filed under is read again from the file's bytes before it is used, whatever its
format and whichever stage the run starts at (the owner's project, 2026-12-11: one image, stored by an earlier reader,
ended a run of 46 files). Scripted fakes only; no paid model is called."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from modeler_agents.dataroom import run_room
from modeler_agents.dataroom import stages as agent_stages
from modeler_agents.llm import ChatResult, ToolCall
from modeler_agents.spend import BudgetCapReached
from modeler_project.dataroom import DataRoomStore
from modeler_project.dataroom import reading as room_reading
from modeler_project.dataroom.file_readings import ReadingStore
from modeler_project.store import FileProjectStore
from modeler_project.workspace import Workspace

pytestmark = pytest.mark.req("T95")

FILES = {"a first.md": b"# First\n\nThe study EX-02 was run in 2020.\n", "b broken.md": b"# Broken\n\nA memo that breaks the reader.\n",
         "c last.md": b"# Last\n\nThe tablet strength is 50 mg.\n"}
BROKEN = hashlib.sha256(FILES["b broken.md"]).hexdigest()


class Reader:
    """A chat model that finds nothing in a file; `raises` is raised when the open pass is shown the broken memo."""

    provider, model = "scripted", "reader-v1"

    def __init__(self, raises: BaseException | None = None):
        self.raises = raises

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ChatResult:
        last = messages[-1]
        if last["role"] == "tool" and str(last["content"]).startswith("saved"):
            return ChatResult(content="DONE", tool_calls=(), finish_reason="stop", usage={}, model=self.model)
        submit = next(t["function"]["name"] for t in tools if t["function"]["name"].startswith("submit_"))
        if submit == "submit_open" and self.raises is not None and "breaks the reader" in messages[1]["content"]:
            raise self.raises
        answer: dict[str, Any] = ({"types": ["other"]} if submit == "submit_types" else {"facts": [], "tables": []}
                                  if submit == "submit_open" else {"answers": []})
        return ChatResult(content="", finish_reason="tool_calls", usage={}, model=self.model,
                          tool_calls=(ToolCall(id="c", name=submit, arguments=answer, raw_arguments=json.dumps(answer)),))


def _store(root: Path, files: dict[str, bytes] = FILES) -> DataRoomStore:
    store = DataRoomStore(Workspace(FileProjectStore(root), "t1", "p1"))
    for name, data in files.items():
        store.add_upload(name, data, by="user:m")
    return store


def _run(store: DataRoomStore, model: Reader, stages: list[str], **more: Any) -> dict[str, Any]:
    return run_room(store, chat_for=lambda agent: model if agent == "A8" else None, actor="user:m", stages=stages,
                    use_ocr=False, workers=1, **more)


def _stage(run: dict[str, Any], sid: str) -> dict[str, Any]:
    return next(s for s in run["stages"] if s["id"] == sid)


def test_a_file_whose_reading_raises_is_left_unread_and_the_run_goes_on(tmp_path, caplog):
    store = _store(tmp_path)
    run = _run(store, Reader(RuntimeError("the reader broke")), ["read", "extract", "check"])
    assert run["state"] == "done", run["error"]
    extract = _stage(run, "extract")
    assert extract["done"] == 3 and extract["note"].startswith("2 of 3 files read; 1 could not be read: b broken.md (RuntimeError)")
    assert "the reader broke" not in extract["note"]           # the error's words may hold a file's: kept in the notes only
    assert store.stage_notes("extract") == ["b broken.md: could not be read (RuntimeError: the reader broke)"]
    assert BROKEN[:12] in caplog.text and "RuntimeError at" in caplog.text               # the shared log: where, not what
    assert "the reader broke" not in caplog.text and "b broken.md" not in caplog.text
    assert _stage(run, "check")["state"] in ("done", "skipped")                          # the next stage ran its turn
    readings = ReadingStore(store.ws)
    assert not readings.readings(BROKEN) and store.extraction(BROKEN) is None            # nothing of it is frozen
    assert all(readings.readings(hashlib.sha256(d).hexdigest()) for n, d in FILES.items() if n != "b broken.md")
    # the next run reads that file, and only says what it finds now
    again = _run(store, Reader(), ["extract"])
    assert again["state"] == "done" and "could not be read" not in _stage(again, "extract")["note"]
    assert readings.readings(BROKEN) and store.stage_notes("extract") == []


def test_a_spent_cap_still_stops_the_run_at_that_file(tmp_path):
    run = _run(_store(tmp_path), Reader(BudgetCapReached("run", 1.0, 1.25)), ["read", "extract"])
    assert run["state"] == "paused" and run["pause"]["reason"] == "budget_cap"


def test_a_resumed_run_still_says_which_files_broke_before_the_pause(tmp_path):
    class Both(Reader):
        """The broken memo breaks the reader, then the cap is reached on the last file."""

        def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ChatResult:
            if "tablet strength" in messages[1]["content"]:
                raise BudgetCapReached("run", 1.0, 1.25)
            return super().complete(messages, tools)

    store = _store(tmp_path)
    assert _run(store, Both(RuntimeError("the reader broke")), ["read", "extract"])["state"] == "paused"
    run = _run(store, Reader(), ["read", "extract"], resume="now")
    assert run["state"] == "done", run["error"]
    assert "1 file tried before the pause could not be read" in _stage(run, "extract")["note"]
    assert store.stage_notes("extract") == ["b broken.md: could not be read (RuntimeError: the reader broke)"]


def test_a_stored_document_naming_other_content_is_read_again_by_the_stage_that_uses_it(tmp_path):
    """A run that starts after the read stage (a resumed or re-read one) does not pass through `read_uploads`."""
    store = _store(tmp_path)
    _run(store, Reader(), ["read"])
    right = store.doc(BROKEN)
    store.put_doc(BROKEN, right.model_copy(update={"file_sha256": "0" * 64}))                 # type: ignore[union-attr]
    run = _run(store, Reader(), ["extract"])
    assert run["state"] == "done" and "could not be read" not in _stage(run, "extract")["note"]
    assert store.doc(BROKEN) == right and ReadingStore(store.ws).readings(BROKEN)


def test_a_mismatched_document_whose_bytes_are_gone_leaves_only_that_file_unread(tmp_path, monkeypatch):
    store = _store(tmp_path)
    _run(store, Reader(), ["read"])
    store.put_doc(BROKEN, store.doc(BROKEN).model_copy(update={"file_sha256": "0" * 64}))     # type: ignore[union-attr]
    monkeypatch.setattr(DataRoomStore, "file_bytes", lambda self, sha: (_ for _ in ()).throw(KeyError(sha)))
    run = _run(store, Reader(), ["extract"])
    assert run["state"] == "done"
    assert "1 could not be read: b broken.md (KeyError)" in _stage(run, "extract")["note"]


def test_a_file_the_code_reader_cannot_open_does_not_end_the_read_stage(tmp_path, monkeypatch, caplog):
    real = room_reading.read_file

    def read_file(path: str, data: bytes, **more: Any):
        if path == "b broken.md":
            raise RuntimeError("the parser broke")
        return real(path, data, **more)

    monkeypatch.setattr(room_reading, "read_file", read_file)
    store = _store(tmp_path)
    run = _run(store, Reader(), ["read", "extract"])
    assert run["state"] == "done", run["error"]
    (broken,) = [f for f in store.files() if f.path == "b broken.md"]
    assert broken.state == "unreadable" and broken.reason == "the file could not be read (RuntimeError)"
    assert "the parser broke" not in caplog.text
    assert _stage(run, "extract")["note"].startswith("2 files read")


def test_the_names_of_many_unread_files_are_cut_short_in_the_summary():
    failed = [(f"file {i}.pdf", RuntimeError("x")) for i in range(5)]
    assert agent_stages.unread_text(failed) == ("5 could not be read: file 0.pdf (RuntimeError), file 1.pdf (RuntimeError), "
                                                "file 2.pdf (RuntimeError) and 2 more")
    assert agent_stages.unread_text([]) == ""
