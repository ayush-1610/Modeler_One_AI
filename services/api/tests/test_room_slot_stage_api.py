"""T53 (T19-M1): the slot agents run in the room's run, so the review queue has candidates. After the room's run, `GET
/slots` shows a candidate with its quote for MW, log P, pKa, fu, solubility, dose and route on a project-1-like delivery;
the verifier's public check stands beside each; nothing reaches the CPF. A model outage pauses the run at the named stage
with its agent; a file D-15 withholds is never read by the agents; a second run with the same inputs asks no model.
T85: the Compound and Administration agents read the room's frozen facts (here the ones a reading gives, put in place
of the reader's stage); the MW and the dose are code's. Scripted models and a scripted public lookup: no paid model, no
network. The delivery is the made-up Exampleamide."""

from __future__ import annotations

import hashlib
import json
import os
import time
from typing import Any

import pytest

from modeler_agents.llm import ChatResult, ToolCall
from modeler_agents.slots.verify import PublicValue
from modeler_api import agent_jobs
from modeler_intake.room_specs import Extraction, Fact
from modeler_project.dataroom import DataRoomStore
from modeler_project.dataset_register import propose_dataset
from modeler_project.datasets import ObservedDataset, Origin, Series
from modeler_project.evidence import SourceRef
from modeler_project.inputs import current_cpf

from . import test_delivery_api
from .test_delivery_api import Project, _auth

pytestmark = pytest.mark.req("T-41")
project = test_delivery_api.project      # a project of the made-up Exampleamide, agents off unless a test sets a model
H = _auth("t")

CMC = ("# Drug substance\n\nExampleamide. Molecular weight 310.4 g/mol (free base).\n"
       "Partition coefficient: log P 1.20.\n"
       "Ionisation: pKa 8.1 (basic).\n"
       "Plasma protein binding: fraction unbound (fu) 0.62.\n"
       "Aqueous solubility 1.5 mg/mL at pH 6.8.\n")
STUDY = ("# Study EX-01 design\n\nEach subject received a single oral dose of 100 mg Exampleamide free base.\n"
         "Twelve healthy volunteers were enrolled.\n")
# a report blinded for external validation (D-15): its numbers must never reach an agent nor the slot map
BLINDED = ("# Study EX-02 report\n\nExampleamide molecular weight 999.9 g/mol was assumed. Each subject received a single "
           "oral dose of 777 mg Exampleamide free base.\n")

DOSE_LINE = "Each subject received a single oral dose of 100 mg Exampleamide free base."
# the facts each file's frozen reading holds (T85: what the slot agents read)
FACTS: dict[str, list[Fact]] = {
    "cmc.md": [Fact(field="substance.mw", value="310.4", unit="g/mol", quote="Molecular weight 310.4 g/mol (free base).",
                    note="free base"),
               Fact(field="substance.logp", value="1.20", quote="Partition coefficient: log P 1.20."),
               Fact(field="substance.pka", value="8.1", quote="Ionisation: pKa 8.1 (basic).", note="basic"),
               Fact(field="adme.fu", value="0.62", quote="Plasma protein binding: fraction unbound (fu) 0.62."),
               Fact(field="substance.solubility", value="1.5", unit="mg/mL", quote="Aqueous solubility 1.5 mg/mL at pH 6.8.")],
    "study.md": [Fact(field="study.dose", subject="EX-01", value="100", unit="mg", quote=DOSE_LINE),
                 Fact(field="study.route", subject="EX-01", value="oral", quote=DOSE_LINE)],
    "ex02-report.md": [Fact(field="substance.mw", value="999.9", unit="g/mol",
                            quote="Exampleamide molecular weight 999.9 g/mol was assumed."),
                       Fact(field="study.dose", subject="EX-02", value="777", unit="mg",
                            quote="oral dose of 777 mg Exampleamide free base.")],
}
TEXTS = {"cmc.md": CMC, "study.md": STUDY, "ex02-report.md": BLINDED}

ANSWERS: dict[str, dict[str, Any]] = {
    "submit_compound": {"slots": [
        {"slot_id": "compound.lipophilicity", "value": 1.2, "unit": "dimensionless", "file": "cmc.md",
         "quote": "Partition coefficient: log P 1.20.", "reason": "the drug substance section states log P"},
        {"slot_id": "compound.pka", "value": 8.1, "unit": "", "file": "cmc.md", "quote": "Ionisation: pKa 8.1 (basic).",
         "reason": "a basic pKa"},
        {"slot_id": "compound.fraction_unbound", "value": 0.62, "unit": "fraction", "file": "cmc.md",
         "quote": "Plasma protein binding: fraction unbound (fu) 0.62.", "reason": "the plasma protein binding"},
        {"slot_id": "compound.solubility", "value": 1.5, "unit": "mg/mL", "file": "cmc.md",
         "quote": "Aqueous solubility 1.5 mg/mL at pH 6.8.", "reason": "the aqueous solubility"}]},
    "submit_adme": {"slots": [], "scenarios": []},
    "submit_administration": {"slots": [
        {"slot_id": "administration.route", "value": "oral", "file": "study.md",
         "quote": "Each subject received a single oral dose of 100 mg Exampleamide free base.", "reason": "an oral dose"}]},
    "submit_events": {"slots": []},
    "submit_population": {"slots": []},
}
WANTED = ("compound.molecular_weight", "compound.lipophilicity", "compound.pka", "compound.fraction_unbound",
          "compound.solubility", "administration.dose", "administration.route")


class Scripted:
    """Answers each slot agent's submit tool from `ANSWERS` and keeps every message it was sent."""

    provider, model = "scripted", "v1"

    def __init__(self, down: bool = False):
        self.down = down
        self.sent: list[str] = []
        self.calls = 0

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ChatResult:
        from modeler_agents.run import LLMUnavailableError

        self.calls += 1
        if self.down:
            raise LLMUnavailableError("scripted unavailable: HTTP 503", kind="unavailable")
        self.sent += [str(m.get("content", "")) for m in messages]
        last = messages[-1]
        if last["role"] == "tool" and str(last["content"]).startswith("saved"):
            return ChatResult(content="DONE", tool_calls=(), finish_reason="stop", usage={}, model=self.model)
        submit = next(t["function"]["name"] for t in tools if t["function"]["name"].startswith("submit_"))
        answer = ANSWERS[submit]
        return ChatResult(content="", tool_calls=(ToolCall(id=f"c{self.calls}", name=submit, arguments=answer,
                                                           raw_arguments=json.dumps(answer)),),
                          finish_reason="tool_calls", usage={}, model=self.model)


def _lookup(slot, compound):
    if slot.id == "compound.molecular_weight":
        return [PublicValue(value=310.4, unit="g/mol", source="PubChem CID 999", url="https://pubchem.example/999",
                            quote="Molecular Weight 310.4 g/mol")]
    return []


def _models(monkeypatch, model: Scripted) -> None:
    """The slot stage's agent (A8) on `model`; every other agent off; the public lookup scripted."""
    monkeypatch.setattr(agent_jobs, "project_model", lambda agent, ws: (model, None) if agent == "A8" else (None, None))
    monkeypatch.setattr(agent_jobs, "slot_lookup", lambda ws, budget=None: _lookup)


def _run(p: Project, body: dict[str, Any]) -> dict[str, Any]:
    started = p.client.post(f"{p.api}/dataroom/run", headers=H, json=body)
    assert started.status_code == 202, started.text
    for _ in range(600):
        run = p.client.get(f"{p.api}/dataroom/run", headers=H).json()["data"]
        if run["state"] != "running":
            return run
        time.sleep(0.05)
    raise AssertionError("the room's run did not finish")


def _upload(p: Project, *files: tuple[str, str]) -> None:
    """The files uploaded, each with the facts its frozen reading holds (`FACTS`), as the reader's stage leaves them."""
    up = p.client.post(f"{p.api}/dataroom/uploads", headers=H,
                       files=[("files", (n, d.encode(), "application/octet-stream")) for n, d in files])
    assert up.status_code == 201, up.text
    store = DataRoomStore(p.ws)
    for name, text in files:
        store.put_extraction(Extraction(file=name, facts=FACTS[name]), hashlib.sha256(text.encode()).hexdigest(),
                             agent={"agent": "reader", "model": "recorded"})


def _slots(p: Project) -> dict[str, dict[str, Any]]:
    got = p.get("slots")
    assert got.status_code == 200, got.text
    return {r["slot_id"]: r for r in got.json()["data"]["slots"]}


def test_the_rooms_run_fills_the_review_queue_with_candidates_and_their_quotes(project, monkeypatch):
    p = project()
    model = Scripted()
    _models(monkeypatch, model)
    _upload(p, ("cmc.md", CMC), ("study.md", STUDY))
    run = _run(p, {"stages": ["read", "slots"]})
    assert run["state"] == "done", run
    stage = next(s for s in run["stages"] if s["id"] == "slots")
    assert stage["state"] == "done" and stage["agent"] == "A8" and "for a person to review" in stage["note"]
    assert "checked against public sources" in stage["note"]
    rows = _slots(p)
    for slot_id in WANTED:
        review = rows[slot_id]["review"]
        assert review is not None, slot_id
        file = next((o for o in review["options"] if o["id"] == "file"), None)
        assert file is not None, (slot_id, review)
        assert file["quote"] and file["value"] not in (None, ""), slot_id
    assert rows["compound.molecular_weight"]["review"]["outcome"] == "matched"      # the verifier ran in the stage
    assert rows["administration.route"]["review"]["options"][0]["value"] == "oral"
    assert current_cpf(p.ws) is None                                    # candidates only: no CPF was written

    # the same inputs again: the stored candidates stand, no model is asked
    calls = model.calls
    again = _run(p, {"stages": ["read", "slots"]})
    assert again["state"] == "done" and model.calls == calls
    assert "5 of 5 blocks kept" in next(s for s in again["stages"] if s["id"] == "slots")["note"]
    assert {k: v["review"] for k, v in _slots(p).items() if k in WANTED} == {k: rows[k]["review"] for k in WANTED}


def test_a_model_outage_pauses_the_run_at_the_slot_stage_naming_its_agent(project, monkeypatch):
    p = project()
    _models(monkeypatch, Scripted(down=True))
    _upload(p, ("cmc.md", CMC), ("study.md", STUDY))
    run = _run(p, {"stages": ["read", "slots"]})
    assert run["state"] == "paused", run
    pause = run["pause"]
    assert pause["stage"] == "slots" and pause["where"] == "the model's inputs"
    blocker = DataRoomStore(p.ws).run()["pause"]["blocker"]               # what an admin's change resumes it on
    assert blocker["agent"] == "A8"
    assert all(r["review"] is None for r in _slots(p).values())


@pytest.mark.req("T-47", "F-402")
def test_a_file_d15_withholds_is_never_read_by_the_slot_agents(project, monkeypatch):
    p = project(blinding=True)
    model = Scripted()
    _models(monkeypatch, model)
    _upload(p, ("cmc.md", CMC), ("study.md", STUDY), ("ex02-report.md", BLINDED))
    sha = hashlib.sha256(BLINDED.encode()).hexdigest()
    # EX-02 kept for external validation: its report is withheld until the MAP is signed
    propose_dataset(p.ws, ObservedDataset(
        id="ds-ex02", kind="profile", origin=Origin.CLIENT, extraction="TABLE", purpose="external_validation",
        source=SourceRef(title="ex02-report.md", doc_sha256=sha),
        study={"study_id": "EX-02", "n": 6, "route": "oral", "dose_mg": 777.0, "formulation": "ir_tablet",
               "food_state": "fasted", "n_timepoints": 2},
        series=(Series(times=(1.0, 2.0), values=(9.8, 16.9), n=6),)), actor="u1")
    run = _run(p, {"stages": ["read", "slots"]})
    assert run["state"] == "done", run
    assert sha in agent_jobs.withheld_files(DataRoomStore(p.ws))          # the room's D-15 rule withholds it
    assert "1 file withheld until the MAP is signed (D-15) not read" in next(
        s for s in run["stages"] if s["id"] == "slots")["note"]
    sent = "\n".join(model.sent)
    assert "ex02-report.md" not in sent and "999.9" not in sent and "777 mg" not in sent
    page = json.dumps(p.get("slots").json()["data"])          # the data only: the envelope's ids are random
    assert "999.9" not in page and "777 mg" not in page and "ex02-report" not in page
    assert _slots(p)["compound.molecular_weight"]["review"]["options"][0]["value"] == 310.4


@pytest.mark.skipif(not os.environ.get("MODELER_T53_LIVE_PROVIDER"), reason="live smoke test: needs a model and its key")
def test_live_smoke_the_slot_stage_on_a_real_model(project, monkeypatch):
    """On a real model (the server environment's provider, named in MODELER_T53_LIVE_PROVIDER, its key in the environment):
    the stage proposes the MW from the drug substance file. Skipped without one."""
    p = project()
    monkeypatch.setenv("MODELER_LLM_PROVIDER", os.environ["MODELER_T53_LIVE_PROVIDER"])
    _upload(p, ("cmc.md", CMC), ("study.md", STUDY))
    run = _run(p, {"stages": ["read", "slots"]})
    assert run["state"] == "done", run
    assert _slots(p)["compound.molecular_weight"]["review"] is not None
