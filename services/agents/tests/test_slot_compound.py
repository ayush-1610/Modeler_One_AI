"""The Compound slot agent (T14; plan 2026-12-05 slot-first Data room, decisions 1, 4, 5): given the Compound slots and
the pool, one candidate per slot with value, unit, quote, file, page and a plain-English reason; the salt rule applies to
the molecular weight and the dose (the free base's, by the same factor). A scripted model answers; no paid model is
called. The delivery is synthetic (metformin hydrochloride's published molecular weights, as in T25)."""

from __future__ import annotations

import json
from typing import Any

import pytest

from modeler_agents.llm import ChatResult, ToolCall
from modeler_agents.slots import compound
from modeler_project.dataroom import DataRoomStore
from modeler_project.dataroom.reading import read_uploads
from modeler_project.store import FileProjectStore
from modeler_project.workspace import Workspace

pytestmark = pytest.mark.req("T-47")

DELIVERY = ("# Drug substance\n\nMetformin hydrochloride. Molecular weight 165.62 g/mol (as HCl).\n"
            "Partition coefficient: log P -1.43.\n\n# Study design\n\nEach subject received 500 mg as HCl.\n")


class Scripted:
    """Answers the submit tool from a script, one answer per call; says DONE after a clean "saved"."""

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
        return ChatResult(content="", tool_calls=(ToolCall(id=f"c{len(self.seen)}", name="submit_compound",
                                                           arguments=answer, raw_arguments=json.dumps(answer)),),
                          finish_reason="tool_calls", usage={}, model=self.model)


def _store(tmp_path) -> DataRoomStore:
    store = DataRoomStore(Workspace(FileProjectStore(tmp_path), "t1", "p1"))
    store.add_upload("delivery.md", DELIVERY.encode(), by="user:m")
    read_uploads(store, use_ocr=False)
    return store


MW_SALT = {"slot_id": "compound.molecular_weight", "value": 165.62, "unit": "g/mol", "file": "delivery.md",
           "quote": "Molecular weight 165.62 g/mol (as HCl).", "form": "salt", "salt": "HCl",
           "reason": "the drug substance section gives the molecular weight of the hydrochloride"}
DOSE_SALT = {"slot_id": "administration.dose", "value": 500, "unit": "mg", "file": "delivery.md",
             "quote": "Each subject received 500 mg as HCl.", "form": "salt", "salt": "HCl",
             "reason": "the study design states the dose as the hydrochloride"}
LOGP = {"slot_id": "compound.lipophilicity", "value": -1.43, "unit": "dimensionless", "file": "delivery.md",
        "quote": "Partition coefficient: log P -1.43.", "reason": "the drug substance section states log P"}


def _by_slot(candidates: tuple[compound.SlotCandidate, ...]) -> dict[str, compound.SlotCandidate]:
    return {c.slot_id: c for c in candidates}


def test_salt_mw_becomes_the_free_base_and_the_dose_its_base_equivalent(tmp_path):
    store = _store(tmp_path)
    model = Scripted([{"slots": [MW_SALT, DOSE_SALT, LOGP]}])
    got = _by_slot(compound.run_compound(store, model, actor="user:m"))

    mw = got["compound.molecular_weight"]
    assert mw.value == pytest.approx(129.16, abs=0.005)
    assert mw.unit == "g/mol" and mw.form == "base"
    assert (mw.stated_value, mw.stated_form) == (165.62, "salt")
    assert mw.file == "delivery.md" and mw.page and mw.quote.startswith("Molecular weight 165.62")
    assert "free base" in mw.reason and "36.461" in mw.reason and "129.16" in mw.reason

    dose = got["administration.dose"]
    assert dose.value == pytest.approx(389.93, abs=0.01)          # 500 × 129.16 / 165.62 (T25's number)
    assert dose.unit == "mg" and dose.form == "base" and dose.stated_value == 500
    assert dose.factor == pytest.approx(129.16 / 165.62, rel=1e-4)
    assert "165.62" in dose.reason and "389.929" in dose.reason    # written as the dose card writes it

    assert got["compound.lipophilicity"].value == -1.43
    # every Compound slot has a candidate: one the agent did not fill says so, never empty and unnoticed
    assert got["compound.fraction_unbound"].value is None and got["compound.fraction_unbound"].reason
    # stored as slot candidates, as the agent's, for the room's review (T17); nothing reaches the CPF here
    stored = store.slot_candidates("compound")
    assert stored["agent"]["model"] == "scripted/v1"
    assert {c["slot_id"]: c["value"] for c in stored["candidates"]}["compound.molecular_weight"] == pytest.approx(129.16, abs=0.005)
    assert not list(tmp_path.rglob("cpf*.json"))


def test_a_salt_value_called_the_base_and_a_quote_not_in_the_file_are_sent_back(tmp_path):
    store = _store(tmp_path)
    as_base = {**MW_SALT, "form": "base", "salt": ""}
    invented = {**LOGP, "quote": "log P was -1.43 at pH 7.4"}
    model = Scripted([{"slots": [as_base, invented]}, {"slots": [MW_SALT, LOGP]}])
    got = _by_slot(compound.run_compound(store, model, actor="user:m"))
    assert any("names a salt" in s for s in model.seen)
    assert any("not in delivery.md" in s for s in model.seen)
    assert got["compound.molecular_weight"].value == pytest.approx(129.16, abs=0.005)


def _pool(tmp_path, name: str, text: str) -> DataRoomStore:
    store = DataRoomStore(Workspace(FileProjectStore(tmp_path), "t1", "p1"))
    store.add_upload(name, text.encode(), by="user:m")
    read_uploads(store, use_ocr=False)
    return store


def test_a_salt_with_an_unknown_counterion_is_not_guessed(tmp_path):
    store = _pool(tmp_path, "p.md", "Exampleamide pamoate: molecular weight 776.9 g/mol.\nDose: 100 mg as the pamoate.\n")
    mw = {"slot_id": "compound.molecular_weight", "value": 776.9, "unit": "g/mol", "file": "p.md", "form": "salt",
          "salt": "pamoate", "quote": "Exampleamide pamoate: molecular weight 776.9 g/mol.", "reason": "the salt's MW"}
    dose = {"slot_id": "administration.dose", "value": 100, "unit": "mg", "file": "p.md", "form": "salt",
            "salt": "pamoate", "quote": "Dose: 100 mg as the pamoate.", "reason": "the salt's dose"}
    got = _by_slot(compound.run_compound(store, Scripted([{"slots": [mw, dose]}]), actor="user:m"))
    mw_c = got["compound.molecular_weight"]
    assert mw_c.value is None and mw_c.stated_value == 776.9 and "pamoate" in mw_c.reason
    dose_c = got["administration.dose"]
    assert dose_c.value is None and dose_c.stated_value == 100 and "molecular weight" in dose_c.reason


def test_a_dose_of_the_salt_converts_with_a_free_base_mw(tmp_path):
    # the MW given as the free base and the dose as the salt: the salt's MW is the base's plus the counterion
    store = DataRoomStore(Workspace(FileProjectStore(tmp_path), "t1", "p1"))
    store.add_upload("d.md", b"Metformin (free base) MW 129.16 g/mol.\nDose: 500 mg metformin hydrochloride.\n", by="user:m")
    read_uploads(store, use_ocr=False)
    mw = {"slot_id": "compound.molecular_weight", "value": 129.16, "unit": "g/mol", "file": "d.md", "form": "base",
          "quote": "Metformin (free base) MW 129.16 g/mol.", "reason": "stated for the free base"}
    dose = {"slot_id": "administration.dose", "value": 500, "unit": "mg", "file": "d.md", "form": "salt",
            "salt": "hydrochloride", "quote": "Dose: 500 mg metformin hydrochloride.", "reason": "the salt's dose"}
    got = _by_slot(compound.run_compound(store, Scripted([{"slots": [mw, dose]}]), actor="user:m"))
    assert got["compound.molecular_weight"].value == 129.16
    assert got["administration.dose"].value == pytest.approx(389.93, abs=0.01)


def test_another_salts_mw_does_not_convert_the_dose(tmp_path):
    store = _store(tmp_path)
    dose = {**DOSE_SALT, "salt": "mesylate"}
    got = _by_slot(compound.run_compound(store, Scripted([{"slots": [MW_SALT, dose]}]), actor="user:m"))
    assert got["compound.molecular_weight"].value == pytest.approx(129.16, abs=0.005)
    assert got["administration.dose"].value is None


# --- the code review's findings (T14) ---------------------------------------------------------------------------------

def test_a_number_sent_as_text_is_still_converted(tmp_path):
    got = _by_slot(compound.run_compound(_store(tmp_path), Scripted([{"slots": [{**MW_SALT, "value": "165.62"}]}]),
                                         actor="user:m"))
    assert got["compound.molecular_weight"].value == pytest.approx(129.16, abs=0.005)


def test_equivalent_to_decides_whose_amount_it_is(tmp_path):
    line = "Each tablet contains 500 mg metformin hydrochloride (equivalent to 390 mg metformin)."
    store = _pool(tmp_path, "e.md", line + "\n")
    salt_as_base = {"slot_id": "administration.dose", "value": 500, "unit": "mg", "file": "e.md", "form": "base",
                    "quote": line, "reason": "the tablet's dose"}
    base = {**salt_as_base, "value": 390}
    model = Scripted([{"slots": [salt_as_base]}, {"slots": [base]}])
    got = _by_slot(compound.run_compound(store, model, actor="user:m"))
    assert any("form 'salt'" in s for s in model.seen)
    assert got["administration.dose"].value == 390 and got["administration.dose"].form == "base"


def test_a_free_base_mw_called_a_salt_is_sent_back(tmp_path):
    store = _pool(tmp_path, "b.md", "Metformin free base: molecular weight 129.16 g/mol.\n")
    wrong = {"slot_id": "compound.molecular_weight", "value": 129.16, "unit": "g/mol", "file": "b.md", "form": "salt",
             "salt": "HCl", "quote": "Metformin free base: molecular weight 129.16 g/mol.", "reason": "x"}
    model = Scripted([{"slots": [wrong]}, {"slots": [{**wrong, "form": "base", "salt": ""}]}])
    got = _by_slot(compound.run_compound(store, model, actor="user:m"))
    assert any("give form 'base'" in s for s in model.seen)
    assert got["compound.molecular_weight"].value == 129.16


def test_two_mw_pairs_leave_the_dose_factor_to_a_person(tmp_path):
    store = _pool(tmp_path, "two.md", "MW 165.62 g/mol (as HCl).\nMW 166.1 g/mol (as HCl).\nDose 500 mg as HCl.\n")
    mw1 = {"slot_id": "compound.molecular_weight", "value": 165.62, "unit": "g/mol", "file": "two.md", "form": "salt",
           "salt": "HCl", "quote": "MW 165.62 g/mol (as HCl).", "reason": "one"}
    mw2 = {**mw1, "value": 166.1, "quote": "MW 166.1 g/mol (as HCl).", "reason": "two"}
    dose = {"slot_id": "administration.dose", "value": 500, "unit": "mg", "file": "two.md", "form": "salt",
            "salt": "HCl", "quote": "Dose 500 mg as HCl.", "reason": "the dose"}
    got = compound.run_compound(store, Scripted([{"slots": [mw1, mw2, dose]}]), actor="user:m")
    assert len([c for c in got if c.slot_id == "compound.molecular_weight"]) == 2
    d = _by_slot(got)["administration.dose"]
    assert d.value is None and "more than one molecular weight pair" in d.reason


def test_a_refused_answer_says_why_on_its_slot(tmp_path):
    invented = {**LOGP, "quote": "log P was -1.43 at pH 7.4"}
    model = Scripted([{"slots": [invented]}, {"slots": [invented]}])
    got = _by_slot(compound.run_compound(_store(tmp_path), model, actor="user:m"))
    assert got["compound.lipophilicity"].value is None
    assert "refused" in got["compound.lipophilicity"].reason and "quote is not in" in got["compound.lipophilicity"].reason
