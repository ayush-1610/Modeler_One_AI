"""T53: the room's slot stage (`slots.stage.fill_slots`) over a store, with scripted models: a block's candidates kept when
its inputs are unchanged, asked again when they change or when its last answer was cut short by an outage; a resumed
redo keeps the blocks this run already did; a file D-15 withholds leaves the pool, and when none is left what was read
before is no longer shown. T85: the Compound and Administration blocks read the frozen facts (the MW is code's) and are
keyed by them. No paid model is called; the delivery is the made-up Exampleamide."""

from __future__ import annotations

import hashlib
import json
from typing import Any

import pytest

from modeler_agents.llm import ChatResult, ToolCall
from modeler_agents.slots import stage
from modeler_intake.room_specs import Extraction, Fact
from modeler_project.dataroom import DataRoomStore
from modeler_project.dataroom.reading import read_uploads
from modeler_project.store import FileProjectStore
from modeler_project.workspace import Workspace

pytestmark = pytest.mark.req("T-47")

CMC = "# Drug substance\n\nExampleamide. Molecular weight 310.4 g/mol (free base).\nlog P 2.1 (octanol/water).\n"
FACTS = [Fact(field="substance.mw", value="310.4", unit="g/mol", quote="Molecular weight 310.4 g/mol (free base).",
              note="free base"),
         Fact(field="substance.logp", value="2.1", quote="log P 2.1 (octanol/water).")]
MW = {"slot_id": "compound.molecular_weight", "value": 310.4}
LOGP = {"slot_id": "compound.lipophilicity", "value": 2.1, "unit": "dimensionless", "file": "cmc.md",
        "quote": "log P 2.1 (octanol/water).", "reason": "the drug substance section"}


class Scripted:
    """The Compound agent answers log P (the MW is code's); every other block answers nothing. `fail_after`: a 503 after
    that many calls."""

    provider, model = "scripted", "v1"

    def __init__(self, fail_after: int | None = None):
        self.calls, self.fail_after = 0, fail_after
        self.asked: list[str] = []

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ChatResult:
        from modeler_agents.run import LLMUnavailableError

        self.calls += 1
        if self.fail_after is not None and self.calls > self.fail_after:
            raise LLMUnavailableError("scripted unavailable: HTTP 503")
        last = messages[-1]
        if last["role"] == "tool" and str(last["content"]) == "saved":
            return ChatResult(content="DONE", tool_calls=(), finish_reason="stop", usage={}, model=self.model)
        submit = next(t["function"]["name"] for t in tools if t["function"]["name"].startswith("submit_"))
        self.asked.append(submit)
        answer: dict[str, Any] = {"slots": [LOGP] if submit == "submit_compound" else []}
        if submit == "submit_compound" and self.fail_after is not None:
            answer = {"slots": [{**LOGP, "unit": ""}]}        # a problem to fix: the outage comes before the fix
        return ChatResult(content="", tool_calls=(ToolCall(id=f"c{self.calls}", name=submit, arguments=answer,
                                                           raw_arguments=json.dumps(answer)),),
                          finish_reason="tool_calls", usage={}, model=self.model)


def _store(tmp_path) -> DataRoomStore:
    store = DataRoomStore(Workspace(FileProjectStore(tmp_path), "t1", "p1"))
    store.add_upload("cmc.md", CMC.encode(), by="user:m")
    read_uploads(store, use_ocr=False)
    store.put_extraction(Extraction(file="cmc.md", facts=FACTS), store.files()[0].sha256,
                         agent={"agent": "reader", "model": "recorded"})
    return store


def _fill(store: DataRoomStore, model: Scripted, **kw: Any) -> str:
    return stage.fill_slots(store, model, actor="user:m", redo=kw.pop("redo", False), step=lambda *_a, **_k: None, **kw)


def _value(store: DataRoomStore, slot_id: str) -> Any:
    got = store.slot_candidates("compound") or {}
    return next((c["value"] for c in got.get("candidates", []) if c["slot_id"] == slot_id), None)


def _mw(store: DataRoomStore) -> Any:
    return _value(store, MW["slot_id"])


def test_the_same_inputs_keep_the_candidates_and_a_new_file_asks_again(tmp_path):
    store = _store(tmp_path)
    model = Scripted()
    _fill(store, model)
    # the Administration block has no fact of its slots: code's, no model asked (T85)
    assert _mw(store) == pytest.approx(310.4) and _value(store, LOGP["slot_id"]) == 2.1
    assert model.asked == ["submit_compound", "submit_adme", "submit_events", "submit_population"]
    note = _fill(store, model)
    assert len(model.asked) == 4 and "5 of 5 blocks kept" in note
    store.add_upload("study.md", b"# Study\n\nA single oral dose of 100 mg.\n", by="user:m")
    read_uploads(store, use_ocr=False)
    _fill(store, model)
    # the pool changed: the blocks that read files are asked again; the facts did not: Compound and Administration kept
    assert model.asked[4:] == ["submit_adme", "submit_events", "submit_population"]
    sha = next(f.sha256 for f in store.files() if f.path == "study.md")
    store.put_extraction(Extraction(file="study.md", facts=[Fact(field="study.route", value="oral",
                                                                 quote="A single oral dose of 100 mg.")]), sha,
                         agent={"agent": "reader", "model": "recorded"})
    _fill(store, model)
    assert model.asked[7:] == ["submit_administration"]          # a new fact of its slots: asked; nothing else changed


def test_a_block_cut_short_by_an_outage_is_asked_again_next_time(tmp_path):
    store = _store(tmp_path)
    from modeler_agents.dataroom import RunPaused

    with pytest.raises(RunPaused) as caught:
        _fill(store, Scripted(fail_after=1))              # submitted once with a problem, then the provider went down
    assert caught.value.blocker["agent"] == "A8"          # the next block found nothing saved: the run pauses there
    cut = store.slot_candidates("compound")
    assert cut is not None and cut["agent"]["inputs"] == "" and _value(store, LOGP["slot_id"]) is None  # not as finished
    model = Scripted()
    _fill(store, model)
    assert model.asked[0] == "submit_compound" and _value(store, LOGP["slot_id"]) == 2.1


def test_a_resumed_redo_keeps_the_blocks_this_run_already_did(tmp_path):
    store = _store(tmp_path)
    _fill(store, Scripted())
    model = Scripted()
    _fill(store, model, redo=True, already=3)
    assert model.asked == ["submit_events", "submit_population"]


def test_a_withheld_file_leaves_the_pool_and_with_none_left_nothing_read_before_is_shown(tmp_path):
    store = _store(tmp_path)
    _fill(store, Scripted())
    assert _mw(store) == pytest.approx(310.4)
    sha = hashlib.sha256(CMC.encode()).hexdigest()
    model = Scripted()
    note = _fill(store, model, withheld=lambda: {sha})
    assert model.calls == 0 and _mw(store) is None
    assert "no file to read" in note and "1 file withheld until the MAP is signed (D-15) not read" in note
