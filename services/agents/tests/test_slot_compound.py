"""The Compound slot agent (T14; plan 2026-12-05 slot-first Data room, decisions 1, 4, 5; T85): given the Compound slots
and the room's frozen facts, one candidate per slot with value, unit, quote, file, page and a plain-English reason; the
molecular weight and the dose are code's, by the dose card's reading of the same facts (the salt rule, `identity.to_base`);
the model maps the other facts to their slots and reads no file. A scripted model answers; no paid model is called. The
delivery is synthetic (metformin hydrochloride's published molecular weights, as in T25)."""

from __future__ import annotations

import json
from typing import Any

import pytest

from modeler_agents.llm import ChatResult, ToolCall
from modeler_agents.slots import compound, stage
from modeler_intake.room_specs import Extraction, Fact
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


def _store(tmp_path, name: str = "delivery.md", text: str = DELIVERY, facts: list[Fact] | None = None) -> DataRoomStore:
    """A delivery read, with the facts its frozen reading holds (T85: what the slot agents read)."""
    store = DataRoomStore(Workspace(FileProjectStore(tmp_path), "t1", "p1"))
    store.add_upload(name, text.encode(), by="user:m")
    read_uploads(store, use_ocr=False)
    store.put_extraction(Extraction(file=name, facts=list(FACTS if facts is None else facts)), store.files()[0].sha256,
                         agent={"agent": "reader", "model": "recorded"})
    return store


def _run(store: DataRoomStore, model: Any) -> tuple[compound.SlotCandidate, ...]:
    return compound.run_compound(store, model, actor="user:m", facts=stage.slot_facts(store, withheld=set()))


MW_FACT = Fact(field="substance.mw", value="165.62", unit="g/mol", quote="Molecular weight 165.62 g/mol (as HCl).", note="HCl")
LOGP_FACT = Fact(field="substance.logp", value="-1.43", quote="Partition coefficient: log P -1.43.")
DOSE_FACT = Fact(field="study.dose", subject="EX-01", value="500", unit="mg", quote="Each subject received 500 mg as HCl.")
FACTS = [MW_FACT, LOGP_FACT, DOSE_FACT]
LOGP = {"slot_id": "compound.lipophilicity", "value": -1.43, "unit": "dimensionless", "file": "delivery.md",
        "quote": "Partition coefficient: log P -1.43.", "reason": "the drug substance section states log P"}
MW_SALT = {"slot_id": "compound.molecular_weight", "value": 165.62, "unit": "g/mol", "file": "delivery.md",
           "quote": "Molecular weight 165.62 g/mol (as HCl).", "form": "salt", "salt": "HCl", "reason": "the salt's MW"}


def _by_slot(candidates: tuple[compound.SlotCandidate, ...]) -> dict[str, compound.SlotCandidate]:
    return {c.slot_id: c for c in candidates}


def test_salt_mw_becomes_the_free_base_and_the_dose_its_base_equivalent(tmp_path):
    store = _store(tmp_path)
    model = Scripted([{"slots": [LOGP]}])
    got = _by_slot(_run(store, model))

    mw = got["compound.molecular_weight"]
    assert mw.value == pytest.approx(129.16, abs=0.005)
    assert mw.unit == "g/mol" and mw.form == "base"
    assert (mw.stated_value, mw.stated_form) == (165.62, "salt")
    assert mw.file == "delivery.md" and mw.page and mw.quote.startswith("Molecular weight 165.62")
    assert "free base" in mw.reason and "36.461" in mw.reason and "129.16" in mw.reason

    # the dose is the dose card's on the same facts: the salt's MW minus its counterion (T14's rule) is the base's
    dose = got["administration.dose"]
    assert dose.value == pytest.approx(389.93, abs=0.01)          # 500 × 129.16 / 165.62 (T25's number)
    assert dose.unit == "mg" and dose.form == "base" and dose.stated_value == 500 and dose.stated_form == "salt"
    assert dose.factor == pytest.approx(129.16 / 165.62, rel=1e-4)
    assert "165.62" in dose.reason and "389.929" in dose.reason    # written as the dose card writes it

    assert got["compound.lipophilicity"].value == -1.43
    # every Compound slot has a candidate: one the agent did not fill says so, never empty and unnoticed
    assert got["compound.fraction_unbound"].value is None and got["compound.fraction_unbound"].reason
    assert "no reading checklist item" in got["compound.halogens"].reason
    # stored as slot candidates, as the agent's, for the room's review (T17); nothing reaches the CPF here
    stored = store.slot_candidates("compound")
    assert stored["agent"]["model"] == "scripted/v1"
    assert {c["slot_id"]: c["value"] for c in stored["candidates"]}["compound.molecular_weight"] == pytest.approx(129.16, abs=0.005)
    assert not list(tmp_path.rglob("cpf*.json"))


def test_the_mw_and_the_dose_are_codes_and_a_quote_no_fact_holds_is_sent_back(tmp_path):
    store = _store(tmp_path)
    invented = {**LOGP, "quote": "log P was -1.43 at pH 7.4"}
    model = Scripted([{"slots": [MW_SALT, invented]}, {"slots": [LOGP]}])
    got = _by_slot(_run(store, model))
    assert any("code works it out from the facts" in s for s in model.seen)
    assert any("no fact of delivery.md holds the quote" in s for s in model.seen)
    assert got["compound.molecular_weight"].value == pytest.approx(129.16, abs=0.005)
    assert got["compound.lipophilicity"].value == -1.43


def test_no_fact_for_the_models_slots_asks_no_model(tmp_path):
    store = _store(tmp_path, facts=[MW_FACT, DOSE_FACT])
    model = Scripted([])
    got = _by_slot(_run(store, model))
    assert model.seen == [] and store.slot_candidates("compound")["agent"]["model"] == "code"
    assert got["compound.molecular_weight"].value == pytest.approx(129.16, abs=0.005)


def test_a_salt_with_a_counterion_code_cannot_read_is_not_guessed(tmp_path):
    text = "Exampleamide hydrochloride hemihydrate: molecular weight 776.9 g/mol.\nDose: 100 mg as the hydrochloride.\n"
    facts = [Fact(field="substance.mw", value="776.9", unit="g/mol", note="hydrochloride hemihydrate",
                  quote="Exampleamide hydrochloride hemihydrate: molecular weight 776.9 g/mol."),
             Fact(field="study.dose", value="100", unit="mg", quote="Dose: 100 mg as the hydrochloride.")]
    got = _by_slot(_run(_store(tmp_path, "p.md", text, facts), Scripted([])))
    mw_c = got["compound.molecular_weight"]
    assert mw_c.value is None and mw_c.stated_value == 776.9 and "asked, not guessed" in mw_c.reason
    dose_c = got["administration.dose"]
    assert dose_c.value is None and dose_c.stated_value == 100 and "molecular weight" in dose_c.reason


def test_a_dose_of_the_salt_converts_with_a_free_base_mw_and_the_salts_stated(tmp_path):
    text = "Metformin hydrochloride MW 165.62 g/mol; free base MW 129.16 g/mol.\nDose: 500 mg metformin hydrochloride.\n"
    facts = [Fact(field="substance.mw", value="165.62", unit="g/mol", quote="Metformin hydrochloride MW 165.62 g/mol",
                  subject="metformin hydrochloride"),
             Fact(field="substance.mw", value="129.16", unit="g/mol", quote="free base MW 129.16 g/mol", note="free base"),
             Fact(field="study.dose", value="500", unit="mg", quote="Dose: 500 mg metformin hydrochloride.")]
    got = _by_slot(_run(_store(tmp_path, "d.md", text, facts), Scripted([])))
    assert [c.value for c in _run(_store(tmp_path / "again", "d.md", text, facts), Scripted([]))
            if c.slot_id == "compound.molecular_weight"] == [129.16]          # one value, read twice, one candidate
    assert got["administration.dose"].value == pytest.approx(389.93, abs=0.01)


def test_a_molecular_weight_no_word_places_is_asked_when_the_drug_is_a_salt(tmp_path):
    # T66: "165.62" with no form word, the drug substance named as the hydrochloride: never the free base's by default
    text = "Drug substance: metformin hydrochloride.\nMolecular weight: 165.62 g/mol\n"
    facts = [Fact(field="substance.salt", value="metformin hydrochloride", quote="Drug substance: metformin hydrochloride."),
             Fact(field="substance.mw", value="165.62", unit="g/mol", quote="Molecular weight: 165.62 g/mol", subject="metformin")]
    got = _by_slot(_run(_store(tmp_path, "s.md", text, facts), Scripted([])))
    mw = got["compound.molecular_weight"]
    assert mw.value is None and mw.stated_value == 165.62 and "person" in mw.reason


def test_equivalent_to_decides_whose_amount_it_is(tmp_path):
    line = "Each tablet contains 500 mg metformin hydrochloride (equivalent to 390 mg metformin)."
    facts = [Fact(field="study.dose", value="500", unit="mg", quote=line)]
    dose = _by_slot(_run(_store(tmp_path, "e.md", line + "\n", facts), Scripted([])))["administration.dose"]
    # the line's own equivalent, no molecular weight given: 500 mg of the salt is 390 mg of the base, as the card reads it
    assert dose.value == 390 and dose.form == "base" and dose.stated_value == 500 and dose.stated_form == "salt"


def test_two_mw_pairs_leave_the_dose_factor_to_a_person(tmp_path):
    text = "MW 165.62 g/mol (as HCl).\nMW 166.1 g/mol (as HCl).\nMW 129.16 g/mol (free base).\nDose 500 mg as HCl.\n"
    facts = [Fact(field="substance.mw", value="165.62", unit="g/mol", quote="MW 165.62 g/mol (as HCl).", note="HCl"),
             Fact(field="substance.mw", value="166.1", unit="g/mol", quote="MW 166.1 g/mol (as HCl).", note="HCl"),
             Fact(field="substance.mw", value="129.16", unit="g/mol", quote="MW 129.16 g/mol (free base).", note="free base"),
             Fact(field="study.dose", value="500", unit="mg", quote="Dose 500 mg as HCl.")]
    got = _run(_store(tmp_path, "two.md", text, facts), Scripted([]))
    d = _by_slot(got)["administration.dose"]
    assert d.value is None and "more than one molecular weight of the salt" in d.reason


def test_a_refused_answer_says_why_on_its_slot(tmp_path):
    invented = {**LOGP, "quote": "log P was -1.43 at pH 7.4"}
    model = Scripted([{"slots": [invented]}, {"slots": [invented]}])
    got = _by_slot(_run(_store(tmp_path), model))
    assert got["compound.lipophilicity"].value is None
    assert "refused" in got["compound.lipophilicity"].reason and "no fact of" in got["compound.lipophilicity"].reason


@pytest.mark.req("T85")
def test_a_molecular_weight_whose_quote_names_the_salt_is_asked_not_taken_for_the_base(tmp_path):
    # an older reading: "165.62" with no form word in its value or note, its quote naming the hydrochloride, no salt fact
    text = "Molecular weight: 165.62 g/mol (hydrochloride)\n"
    facts = [Fact(field="substance.mw", value="165.62", unit="g/mol", quote="165.62 g/mol (hydrochloride)", subject="metformin")]
    mw = _by_slot(_run(_store(tmp_path, "q.md", text, facts), Scripted([])))["compound.molecular_weight"]
    assert mw.value is None and mw.stated_value == 165.62 and "hydrochloride" in mw.reason


@pytest.mark.req("T85")
def test_a_products_strengths_are_not_each_a_dose(tmp_path):
    text = "Strengths: 500 mg, 850 mg and 1000 mg tablets.\n"
    facts = [Fact(field="product.strength", value=v, unit="mg", quote="Strengths: 500 mg, 850 mg and 1000 mg tablets.")
             for v in ("500", "850", "1000")]
    doses = [c for c in _run(_store(tmp_path, "s.md", text, facts), Scripted([])) if c.slot_id == "administration.dose"]
    assert [c.stated_value for c in doses] == [500]                  # the first, as the dose card takes it
