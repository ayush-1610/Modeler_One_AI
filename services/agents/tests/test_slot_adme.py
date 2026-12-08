"""The ADME / elimination slot agent (T16; plan 2026-12-05 slot-first Data room, decisions 1, 3, 4): numeric ADME slots
as T14's candidates, and elimination as scenarios: pathways with the fraction of elimination each takes (fm, fe), summing
to 1, each with its quote and reason; a drug stated not to be metabolised stays not metabolised. Scenario rule proposed,
UNVERIFIED until the owner approves it. Scripted answers; no paid model is called; the delivery is synthetic."""

from __future__ import annotations

import json
from typing import Any

import pytest

from modeler_agents.dataroom.stages import _used_files
from modeler_agents.llm import ChatResult, ToolCall
from modeler_agents.slots import adme
from modeler_project.dataroom import DataRoomStore
from modeler_project.dataroom.reading import read_uploads
from modeler_project.store import FileProjectStore
from modeler_project.workspace import Workspace

pytestmark = pytest.mark.req("T-47")

DRUG_X = ("# Clinical pharmacology\n\nExampliprazole is metabolised mainly by CYP3A4 (about 70 % of its clearance).\n"
          "The remainder is excreted unchanged in urine.\nTotal plasma clearance after IV dosing: 5.2 mL/min/kg.\n"
          "Exampliprazole is a substrate of P-gp.\n")
METFORMIN = ("# Pharmacokinetics\n\nMetformin is not metabolised; it is excreted unchanged in the urine.\n"
             "Renal clearance is about 3.5 times creatinine clearance.\n")


class Scripted:
    provider, model = "scripted", "v1"

    def __init__(self, answers: list[dict[str, Any]]):
        self.answers = list(answers)
        self.seen: list[str] = []

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ChatResult:
        last = messages[-1]
        if last["role"] == "tool":
            self.seen.append(last["content"])
            if last["content"] == "saved" or not self.answers:
                return ChatResult(content="DONE", tool_calls=(), finish_reason="stop", usage={}, model=self.model)
        answer = self.answers.pop(0)
        return ChatResult(content="", tool_calls=(ToolCall(id=f"c{len(self.seen)}", name="submit_adme",
                                                           arguments=answer, raw_arguments=json.dumps(answer)),),
                          finish_reason="tool_calls", usage={}, model=self.model)


def _store(tmp_path, name: str, text: str) -> DataRoomStore:
    store = DataRoomStore(Workspace(FileProjectStore(tmp_path), "t1", "p1"))
    store.add_upload(name, text.encode(), by="user:m")
    read_uploads(store, use_ocr=False)
    return store


CYP = {"kind": "metabolism", "enzyme": "CYP3A4", "fraction": 0.7, "file": "x.md",
       "quote": "Exampliprazole is metabolised mainly by CYP3A4 (about 70 % of its clearance).",
       "reason": "the label's share of clearance by CYP3A4"}
RENAL_REST = {"kind": "renal", "remainder": True, "file": "x.md", "quote": "The remainder is excreted unchanged in urine.",
              "reason": "the rest of the clearance is renal, unchanged"}
SCENARIO = {"name": "CYP3A4 and renal", "reason": "the clinical pharmacology section", "pathways": [CYP, RENAL_REST]}
HEPATIC = {"slot_id": "adme.hepatic_plasma_clearance", "value": 5.2, "unit": "mL/min/kg", "file": "x.md",
           "quote": "Total plasma clearance after IV dosing: 5.2 mL/min/kg.", "reason": "stated after IV dosing"}


def test_two_pathways_whose_fractions_sum_to_one(tmp_path):
    store = _store(tmp_path, "x.md", DRUG_X)
    model = Scripted([{"slots": [HEPATIC], "scenarios": [SCENARIO]}])
    got = adme.run_adme(store, model, actor="user:m")

    (sc,) = [c for c in got if c.slot_id == adme.ELIMINATION]
    assert isinstance(sc, adme.ScenarioCandidate) and sc.metabolised is True
    assert [(p.kind, p.enzyme, p.fraction, p.computed) for p in sc.pathways] == [
        ("metabolism", "CYP3A4", 0.7, False), ("renal", "", pytest.approx(0.3), True)]
    assert sum(p.fraction for p in sc.pathways) == pytest.approx(1.0)
    assert "CYP3A4" in sc.value and sc.file == "x.md" and sc.page and "1 − 0.7" in sc.reason
    (cl,) = [c for c in got if c.slot_id == "adme.hepatic_plasma_clearance"]
    assert cl.value == 5.2 and cl.unit == "mL/min/kg"
    stored = store.slot_candidates("adme")
    assert stored["agent"]["prompt"] == adme.PROMPT_VERSION
    assert any(c.get("pathways") for c in stored["candidates"])


def test_not_metabolised_stays_not_metabolised(tmp_path):
    store = _store(tmp_path, "m.md", METFORMIN)
    renal = {"kind": "renal", "remainder": True, "file": "m.md", "reason": "all of it, unchanged in urine",
             "quote": "Metformin is not metabolised; it is excreted unchanged in the urine."}
    scenario = {"name": "renal only", "reason": "the label", "not_metabolised": True, "basis_file": "m.md",
                "basis_quote": "Metformin is not metabolised", "pathways": [renal]}
    got = adme.run_adme(store, Scripted([{"scenarios": [scenario]}]), actor="user:m")
    (sc,) = [c for c in got if c.slot_id == adme.ELIMINATION]
    assert sc.metabolised is False and "not metabolised" in sc.value
    assert [(p.kind, p.fraction) for p in sc.pathways] == [("renal", 1.0)]
    assert not any(p.kind in ("metabolism", "hepatic") for p in sc.pathways)


def test_a_metabolic_pathway_in_a_not_metabolised_scenario_is_refused(tmp_path):
    store = _store(tmp_path, "m.md", METFORMIN)
    scenario = {"name": "x", "reason": "r", "not_metabolised": True, "basis_file": "m.md",
                "basis_quote": "Metformin is not metabolised",
                "pathways": [{"kind": "metabolism", "enzyme": "CYP2D6", "remainder": True, "reason": "guess"}]}
    model = Scripted([{"scenarios": [scenario]}])
    got = adme.run_adme(store, model, actor="user:m")
    assert "not metabolised" in model.seen[0] and "CYP2D6" in model.seen[0]
    (sc,) = [c for c in got if c.slot_id == adme.ELIMINATION]
    assert sc.value is None and "refused" in sc.reason


def test_fractions_not_summing_to_one_are_sent_back_and_the_fix_kept(tmp_path):
    store = _store(tmp_path, "x.md", DRUG_X)
    short = {**SCENARIO, "pathways": [CYP]}
    model = Scripted([{"scenarios": [short]}, {"scenarios": [SCENARIO]}])
    got = adme.run_adme(store, model, actor="user:m")
    assert "sum to 0.7" in model.seen[0] and model.seen[-1] == "saved"
    (sc,) = [c for c in got if c.slot_id == adme.ELIMINATION]
    assert sum(p.fraction for p in sc.pathways) == pytest.approx(1.0)


def test_a_fraction_not_in_its_quote_and_two_remainders_are_refused(tmp_path):
    store = _store(tmp_path, "x.md", DRUG_X)
    wrong = {**CYP, "fraction": 0.8}
    two = {**SCENARIO, "pathways": [{**CYP, "remainder": True, "fraction": None}, RENAL_REST]}
    answer = adme.AdmeAnswer.model_validate({"scenarios": [{**SCENARIO, "pathways": [wrong, RENAL_REST]}, two]})
    got, problems = adme.candidates(answer, _used_files(store))
    assert any("0.8" in p and "not in its quote" in p for p in problems)
    assert any("one pathway" in p and "remainder" in p for p in problems)
    assert [c.value for c in got if c.slot_id == adme.ELIMINATION] == [None]


def test_every_adme_slot_ends_with_a_candidate(tmp_path):
    store = _store(tmp_path, "x.md", DRUG_X)
    got, _ = adme.candidates(adme.AdmeAnswer(), _used_files(store))
    assert {c.slot_id for c in got} == {s.id for s in adme.adme_slots()}
    assert all(c.value is None and c.reason for c in got)


@pytest.mark.parametrize("words", ["Metformin is not extensively metabolised", "Metformin is not metabolised by CYP3A4",
                                   "Metformin shows no significant CYP2D6 metabolism"])
def test_a_qualified_not_metabolised_is_not_taken_as_none(tmp_path, words):
    store = _store(tmp_path, "m.md", f"{words}.\n")
    scenario = {"name": "x", "reason": "r", "not_metabolised": True, "basis_file": "m.md", "basis_quote": words,
                "pathways": [{"kind": "renal", "remainder": True, "reason": "the rest"}]}
    got, problems = adme.candidates(adme.AdmeAnswer.model_validate({"scenarios": [scenario]}), _used_files(store))
    assert any("does not say plainly" in p for p in problems)
    assert [c.value for c in got if c.slot_id == adme.ELIMINATION] == [None]


def test_one_pathway_twice_in_a_scenario_is_refused(tmp_path):
    store = _store(tmp_path, "x.md", DRUG_X)
    twice = {**SCENARIO, "pathways": [CYP, {**CYP, "enzyme": "CYP 3A4", "fraction": 0.3}]}
    hep = {**SCENARIO, "pathways": [{**RENAL_REST, "kind": "hepatic", "enzyme": "liver"},
                                    {**CYP, "kind": "hepatic", "enzyme": ""}]}
    for scenario in (twice, hep):
        _, problems = adme.candidates(adme.AdmeAnswer.model_validate({"scenarios": [scenario]}), _used_files(store))
        assert any("listed twice" in p for p in problems)
