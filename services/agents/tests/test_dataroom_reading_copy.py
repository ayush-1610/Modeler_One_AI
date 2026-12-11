"""A file the room reads from a copy it makes (an image as a one-page scan, a `;`-delimited export as CSV, a rotated PDF
turned upright) is still read, and its reading is frozen under the delivered file's own content (found by T89 on
validation project 5's figure: the document named the copy's hash, and the extract stage failed the whole run).
Scripted fake only; no paid model is called."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

import pytest

from modeler_agents.dataroom import run_room
from modeler_agents.llm import ChatResult, ToolCall
from modeler_project.dataroom import DataRoomStore
from modeler_project.dataroom.file_readings import ReadingStore
from modeler_project.store import FileProjectStore
from modeler_project.workspace import Workspace

pytestmark = pytest.mark.req("T89")

ROOT = Path(__file__).resolve().parents[3]
FIGURE = (ROOT / "validation/projects/05-digoxin-renal/client-delivery/NRV-DGX renal programme/Figures"
          / "Figure 1 mean serum digoxin normal vs severe renal impairment.png")
SEMICOLONS = b"Subject;Time (h);Concentration (ng/mL)\n001;0;0\n001;1;12.5\n001;2;20.1\n002;0;0\n002;1;11.9\n002;2;19.4\n"


class NothingThere:
    """A chat model that reads nothing: "other" when asked to type a file, every item not in it, nothing else found."""

    provider, model = "scripted", "nothing-there"

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ChatResult:
        last = messages[-1]
        if last["role"] == "tool" and str(last["content"]).startswith("saved"):
            return ChatResult(content="DONE", tool_calls=(), finish_reason="stop", usage={}, model=self.model)
        submit = next(t["function"]["name"] for t in tools if t["function"]["name"].startswith("submit_"))
        task = messages[1]["content"]
        if submit == "submit_types":
            answer: dict[str, Any] = {"types": ["other"]}
        elif submit == "submit_open":
            answer = {"facts": [], "tables": []}
        else:
            parts = list(dict.fromkeys(re.findall(r"^(\S+) L\d+:", task, re.MULTILINE)
                                       or re.findall(r"^(\S+): \d+ lines", task, re.MULTILINE)))
            answer = {"answers": [{"item": i, "not_in_file": True, "searched": parts}
                                  for i in re.findall(r"^- ([a-z0-9-]+) \(", task, re.MULTILINE)]}
        return ChatResult(content="", finish_reason="tool_calls", usage={}, model=self.model,
                          tool_calls=(ToolCall(id="c", name=submit, arguments=answer, raw_arguments=json.dumps(answer)),))


@pytest.mark.parametrize("name,data", [("figure.png", FIGURE.read_bytes()), ("export.txt", SEMICOLONS)],
                         ids=["image", "semicolon-delimited"])
def test_a_file_read_from_a_copy_is_read_and_frozen_by_its_own_content(tmp_path, name: str, data: bytes):
    store = DataRoomStore(Workspace(FileProjectStore(tmp_path), "t1", "p1"))
    store.add_upload(name, data, by="user:m")
    sha = hashlib.sha256(data).hexdigest()
    run = run_room(store, chat_for=lambda agent: NothingThere() if agent == "A8" else None, actor="user:m",
                   stages=["read", "extract"], workers=1)
    assert run["state"] == "done", run["error"]
    assert store.doc(sha).file_sha256 == sha                              # type: ignore[union-attr]
    (reading,) = ReadingStore(store.ws).readings(sha)
    assert reading.sha256 == sha


def test_a_document_stored_naming_its_copy_is_read_again(tmp_path):
    """A project read before the fix holds a document that names the copy's hash: the next read stage parses it anew."""
    store = DataRoomStore(Workspace(FileProjectStore(tmp_path), "t1", "p1"))
    store.add_upload("export.txt", SEMICOLONS, by="user:m")
    sha = hashlib.sha256(SEMICOLONS).hexdigest()
    run_room(store, chat_for=lambda agent: None, actor="user:m", stages=["read"], use_ocr=False, workers=1)
    store.put_doc(sha, store.doc(sha).model_copy(update={"file_sha256": "0" * 64}))      # type: ignore[union-attr]
    run_room(store, chat_for=lambda agent: None, actor="user:m", stages=["read"], use_ocr=False, workers=1)
    assert store.doc(sha).file_sha256 == sha                              # type: ignore[union-attr]
