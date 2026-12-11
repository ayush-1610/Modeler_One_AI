"""Misreadings refused before a slot candidate is offered (T16; owner, 2026-12-08, from T3's run): an exponent or decimal
lost (T3-S9), a table header read as the value (T3-S11), one value read twice (T3-P2), and a value the model already
holds asked again (T3-P4). Scripted answers; no paid model is called."""

from __future__ import annotations

import json
from typing import Any

import pytest

from modeler_agents.dataroom.stages import _used_files
from modeler_agents.llm import ChatResult, ToolCall
from modeler_agents.slots import compound, misread, stage
from modeler_intake.room_specs import Extraction, Fact
from modeler_project.dataroom import DataRoomStore
from modeler_project.dataroom.reading import read_uploads
from modeler_project.store import FileProjectStore
from modeler_project.workspace import Workspace
from pbpk_domain import slots as slot_catalog

pytestmark = pytest.mark.req("T-47")

DELIVERY = ("# Drug substance\n\nCaco-2 permeability (A to B): 0.6 x 10^-6 cm/s.\n\n"
            "| 37 C in Medium | Solubility (mg/mL) |\n|---|---|\n| Water | 350 |\n| 0.1 N HCl | > 300 |\n\n"
            "# Solubility summary\n\nWater | 350\n\npKa 12.4 (basic).\n")


class Scripted:
    """Answers the submit tool from a script; says DONE after a clean "saved" or when the script is spent."""

    provider, model = "scripted", "v1"

    def __init__(self, tool: str, answers: list[dict[str, Any]]):
        self.tool, self.answers = tool, list(answers)
        self.seen: list[str] = []

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ChatResult:
        last = messages[-1]
        if last["role"] == "tool":
            self.seen.append(last["content"])
            if last["content"] == "saved" or not self.answers:
                return ChatResult(content="DONE", tool_calls=(), finish_reason="stop", usage={}, model=self.model)
        answer = self.answers.pop(0)
        return ChatResult(content="", tool_calls=(ToolCall(id=f"c{len(self.seen)}", name=self.tool, arguments=answer,
                                                           raw_arguments=json.dumps(answer)),),
                          finish_reason="tool_calls", usage={}, model=self.model)


@pytest.fixture
def store(tmp_path) -> DataRoomStore:
    s = DataRoomStore(Workspace(FileProjectStore(tmp_path), "t1", "p1"))
    s.add_upload("cmc.md", DELIVERY.encode(), by="user:m")
    read_uploads(s, use_ocr=False)
    return s


def _answer(slot_id: str, value: Any, unit: str, quote: str) -> dict[str, Any]:
    return {"slot_id": slot_id, "value": value, "unit": unit, "quote": quote, "file": "cmc.md", "reason": "stated"}


PERM = "compound.intestinal_permeability"
SOL = "compound.solubility"


def _got(store, answer: dict[str, Any], known=None) -> tuple[tuple[compound.SlotCandidate, ...], list[str]]:
    return compound.candidates(compound.CompoundAnswer.model_validate(answer), _used_files(store), known=known)


def _slot(got, slot_id):
    return [c for c in got if c.slot_id == slot_id]


def test_an_exponent_or_decimal_lost_is_refused_and_the_written_power_of_ten_accepted(store):
    quote = "Caco-2 permeability (A to B): 0.6 x 10^-6 cm/s."
    for lost in (6, 0.6):
        got, problems = _got(store, {"slots": [_answer(PERM, lost, "cm/s", quote)]})
        (c,) = _slot(got, PERM)
        assert c.value is None and "lost its exponent or decimal" in c.reason and "6e-07" in c.reason
        assert any("0.6 x 10^-6" in p for p in problems)
    got, problems = _got(store, {"slots": [_answer(PERM, 6e-7, "cm/s", quote)]})
    (c,) = _slot(got, PERM)
    assert problems == [] and c.value == pytest.approx(6e-7) and c.unit == "cm/s"


def test_the_agent_is_told_and_its_fixed_answer_kept(store):
    quote = "Caco-2 permeability (A to B): 0.6 x 10^-6 cm/s."
    model = Scripted("submit_compound", [{"slots": [_answer(PERM, 6, "cm/s", quote)]},
                                         {"slots": [_answer(PERM, 6e-7, "cm/s", quote)]}])
    # T85: the agent reads the frozen reading's facts; the permeability fact holds the line
    store.put_extraction(Extraction(file="cmc.md", facts=[Fact(field="substance.permeability", value="0.6 x 10^-6",
                                                               unit="cm/s", quote=quote)]),
                         store.files()[0].sha256, agent={"agent": "reader", "model": "recorded"})
    got = compound.run_compound(store, model, actor="user:m", facts=stage.slot_facts(store, withheld=set()))
    assert "lost its exponent" in model.seen[0] and model.seen[-1] == "saved"
    assert [c.value for c in _slot(got, PERM)] == [pytest.approx(6e-7)]


def test_a_table_header_is_not_a_solubility(store):
    got, problems = _got(store, {"slots": [_answer(SOL, 37, "C", "37 C in Medium")]})
    (c,) = _slot(got, SOL)
    assert c.value is None and "test condition" in c.reason and problems
    # the same header quoted with the solubility's unit still reads 37 as a temperature
    got, _ = _got(store, {"slots": [_answer(SOL, 37, "mg/mL", "37 C in Medium")]})
    assert _slot(got, SOL)[0].value is None


def test_one_value_read_twice_is_one_candidate_and_names_both_places(store):
    row = _answer(SOL, 350, "mg/mL", "Water | 350")
    got, problems = _got(store, {"slots": [row, dict(row), _answer(SOL, 300, "mg/mL", "0.1 N HCl | > 300")]})
    sol = _slot(got, SOL)
    assert problems == [] and [c.value for c in sol] == [350, 300]


def test_a_value_the_model_holds_is_not_asked_again(store):
    pka = {"slot_id": "compound.pka", "value": 12.4, "unit": "", "quote": "pKa 12.4 (basic).", "file": "cmc.md",
           "reason": "the CMC summary"}
    known = {"compound.pka": [(12.4, None)]}
    got, problems = _got(store, {"slots": [pka]}, known=known)
    (c,) = _slot(got, "compound.pka")
    assert problems == [] and c.value is None and "already in the model" in c.reason and "12.4" in c.reason
    # another value for the slot is still offered
    got, _ = _got(store, {"slots": [pka]}, known={"compound.pka": [(9.8, None)]})
    assert [c.value for c in _slot(got, "compound.pka")] == [12.4]


def test_the_models_measured_values_are_read_by_slot():
    class P:
        def __init__(self, id, value, unit=None, status="FIXED"):
            self.id, self.value, self.unit, self.status = id, value, unit, status

    known = misread.known_values([P("phys.pka.base.1", 12.4), P("phys.mw", 129.16, "g/mol"), P("phys.logp", None),
                                  P("phys.logp", 2.1, status="PREDICTED"), P("bind.fu@lit", 0.6)])
    assert known == {"compound.pka": [(12.4, None)], "compound.molecular_weight": [(129.16, "g/mol")]}
    assert slot_catalog.for_id("phys.pka.base.1").id == "compound.pka"


def test_correct_values_beside_a_power_of_ten_or_a_temperature_are_kept():
    assert misread.exponent_lost(12, "Papp 1.2 x 10^-6 cm/s; efflux ratio 12") is None
    assert misread.exponent_lost(6e-7, "6E-7 cm/s") is None and misread.exponent_lost(0.6, "6E-7 cm/s")
    assert misread.scientific("3 x 100 mL") == [] and misread.scientific("2 x 10 400 mg tablets") == []
    assert misread.scientific("5e400 and 0.6·10⁻⁶") == [("0.6·10-6", pytest.approx(6e-7))]
    sol = slot_catalog.get(SOL)
    assert misread.condition_read(25, "mg/mL", "Solubility in water at 25 °C: 25 mg/mL", sol) is None
    assert misread.condition_read(25, "°C", "Solubility in water at 25 °C: 25 mg/mL", sol)
    assert misread.condition_read(50, "mg/mL", "Paddle, 50 rpm", sol)
