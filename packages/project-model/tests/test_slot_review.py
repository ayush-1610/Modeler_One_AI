"""T17: the review queue's rules (the owner, 2026-12-08, from T3-S10): the client's value is the suggestion; a
product-specific slot never offers a public value in its place; another product's value (a combination product) is
shown, never offered; a family slot is settled on Inputs. Software test data (the made-up Exampleamide)."""

from __future__ import annotations

import pytest

from modeler_project import ArtifactKind, FileProjectStore, Workspace
from modeler_project.dataroom.slot_review import ReviewError, choose, other_product, reviews
from modeler_project.dataroom.store import DataRoomStore

pytestmark = pytest.mark.req("T-41")
_AGENT = {"model": "recorded", "label": "recorded", "prompt": "test", "by": "u1"}


@pytest.fixture
def room(tmp_path):
    ws = Workspace(FileProjectStore(tmp_path), "t1", "p1")
    ws.commit(ArtifactKind.BRIEF, "main", {"drug_name": "Exampleamide"}, actor="u1", reason="test")
    return DataRoomStore(ws)


def _verdict(slot_id: str, outcome: str, *public: dict) -> dict:
    return {"slot_id": slot_id, "outcome": outcome, "reason": "scripted", "check": "relative, within 25%", "flags": [],
            "public": list(public)}


def _put(room: DataRoomStore, block: str, candidates: list[dict], verdicts: list[dict]) -> None:
    room.put_slot_candidates(block, candidates, agent=_AGENT)
    room.put_slot_verdicts(block, verdicts, compound="Exampleamide", candidates_at=room.slot_candidates(block)["at"])


def test_another_products_value_is_named():
    assert other_product("JANUMET (sitagliptin and exampleamide HCl) tablets: fe 90 %", "Exampleamide") == "sitagliptin"
    assert other_product("exampleamide hydrochloride/sitagliptin", "Exampleamide") == "sitagliptin"
    assert other_product("exampleamide + ritonavir", "Exampleamide hydrochloride") == "ritonavir"
    assert other_product("exampleamide free base and its salt", "Exampleamide") is None
    assert other_product("fu of exampleamide was 0.62", "Exampleamide") is None


def test_a_combination_products_public_value_is_shown_never_offered(room):
    _put(room, "compound", [{"slot_id": "compound.fraction_unbound", "value": 1.0, "quote": "fu 1.0", "file": "ib.pdf",
                             "page": "2", "reason": "IB"}],
         [_verdict("compound.fraction_unbound", "differs",
                   {"value": 0.9, "unit": "", "source": "FDA label", "quote": "sitagliptin and exampleamide: fu 0.9",
                    "within": False, "flags": []})])
    review = reviews(room)["compound.fraction_unbound"]
    public = review.options[1]
    assert not public.offered and "sitagliptin" in public.why_not and review.suggested == "file"
    with pytest.raises(ReviewError, match="not offered"):
        choose(room, "compound.fraction_unbound", "public-1", by="u1", reason="test")


def test_a_product_specific_slot_keeps_the_clients_value(room):
    # a formulation slot is the client's (decision 5): a differing literature value is shown beside it, not offered
    _put(room, "compound", [{"slot_id": "compound.fraction_unbound", "value": 1.0, "quote": "fu 1.0", "file": "ib.pdf",
                             "reason": "IB"}], [])
    room.put_slot_candidates("adme", [], agent=_AGENT)
    review = reviews(room)["compound.fraction_unbound"]
    assert [o.id for o in review.options] == ["file"] and review.outcome == ""   # no verdict yet: the candidate alone
    from modeler_project.dataroom import slot_review
    from pbpk_domain import slots as catalog

    formulation = next(s for s in catalog.catalog().slots if s.building_block == "formulation")
    options, suggested = slot_review._options(
        formulation, {"slot_id": formulation.id, "value": 5.0, "file": "cmc.pdf"},
        _verdict(formulation.id, "differs", {"value": 9.0, "unit": "", "source": "Doe 2010", "within": False}),
        "Exampleamide", set())
    assert suggested == "file" and not options[1].offered and "product-specific" in options[1].why_not


def test_stale_verdicts_are_not_shown_and_a_family_slot_is_settled_on_inputs(room):
    room.put_slot_candidates("compound", [{"slot_id": "compound.fraction_unbound", "value": 1.0, "file": "ib.pdf",
                                           "reason": "IB"}], agent=_AGENT)
    room.put_slot_verdicts("compound", [_verdict("compound.fraction_unbound", "differs",
                                                 {"value": 0.5, "source": "x", "within": False})],
                           compound="Exampleamide", candidates_at="an earlier run")
    assert reviews(room)["compound.fraction_unbound"].outcome == ""
    room.put_slot_candidates("compound", [{"slot_id": "compound.pka", "value": 7.1, "file": "ib.pdf", "reason": "IB"}],
                             agent=_AGENT)
    pka = reviews(room)["compound.pka"]              # a family slot: shown, settled on Inputs
    assert not pka.settle_here and "Inputs" in pka.settle_note
    with pytest.raises(ReviewError):
        choose(room, "compound.pka", "file", by="u1")


def test_a_send_does_not_add_a_second_value_beside_a_choice_that_stands(room):
    from modeler_project import evidence_register
    from modeler_project.dataroom.publish import _slot_choices
    from modeler_project.evidence import EvidenceItem, EvidenceState, SourceType

    assert _slot_choices(room.ws) == {}
    item = EvidenceItem(id="ev-sr-000000000001", target="phys.mw", value=300.0, unit="g/mol",
                        source_type=SourceType.CLIENT_REPORT, provider="CLIENT")
    evidence_register.propose(room.ws, item, actor="u1")
    evidence_register.decide(room.ws, item.id, state=EvidenceState.ACCEPTED, reason="chosen", by="u1")
    assert _slot_choices(room.ws) == {"phys.mw": "u1"}
    evidence_register.decide(room.ws, item.id, state=EvidenceState.REJECTED, reason="corrected on Inputs", by="u2")
    assert _slot_choices(room.ws) == {}                 # rejected since: a send may bring the value again


def test_words_that_are_not_a_drug_are_not_another_product():
    assert other_product("clearance of exampleamide and renal secretion", "Exampleamide") is None
    assert other_product("exampleamide and metformin were given together", "Exampleamide") == "metformin"


# --- T43: every block reviewed, a combination product caught by its brand name, literature refused on product ids ----

def _route(room: DataRoomStore, value: str = "oral") -> None:
    room.put_slot_candidates("administration", [{"slot_id": "administration.route", "value": value, "unit": "",
                                                 "quote": "a single oral dose", "file": "csr.pdf", "page": "4",
                                                 "reason": "the CSR"}], agent=_AGENT)


@pytest.mark.req("T-41")
def test_an_administration_candidate_is_accepted_as_the_persons_room_decision(room):
    from modeler_project import evidence_register

    _route(room)
    review = reviews(room)["administration.route"]
    assert review.settle_here and review.lands == "decision" and review.suggested == "file"
    choose(room, "administration.route", "file", by="u1")
    review = reviews(room)["administration.route"]
    assert review.chosen == "file" and review.chosen_by == "u1"
    decision = room.decisions()["slot:administration.route"]
    assert decision["by"] == "u1" and decision["chosen"].startswith("file.")
    # the CPF holds compound parameters: nothing is written there (the owner, 2026-12-09)
    assert not [i for i in evidence_register.items(room.ws) if i.id.startswith("ev-sr")]
    _route(room, "iv_bolus")       # a new run with another value: the earlier choice no longer shows as made
    assert reviews(room)["administration.route"].chosen is None


@pytest.mark.req("T-41")
def test_an_accepted_value_the_study_record_does_not_hold_blocks_the_send_until_settled(room):
    from modeler_project.dataroom.slot_review import STUDY, study_differences

    _route(room)
    choose(room, "administration.route", "file", by="u1")
    records = [{"study_id": "S1-A", "route": "oral"}, {"study_id": "S1-B", "route": "iv_infusion", "infusion_time_min": 30.0}]
    review = reviews(room, records)["administration.route"]
    assert review.study_differs and [(v.arm, v.value, v.differs) for v in review.study] == [
        ("S1-A", "oral", False), ("S1-B", "iv_infusion", True)]
    blocked = study_differences(room, records)
    assert len(blocked) == 1 and "oral" in blocked[0] and "S1-B: iv_infusion" in blocked[0]
    assert study_differences(room, records[:1]) == []
    with pytest.raises(ReviewError, match="say why"):
        choose(room, "administration.route", STUDY, by="u1", records=records)
    with pytest.raises(ReviewError, match="nothing to keep"):
        choose(room, "administration.route", STUDY, by="u1", reason="test", records=records[:1])
    choose(room, "administration.route", STUDY, by="u1", reason="arm B is the IV reference", records=records)
    assert reviews(room, records)["administration.route"].chosen == STUDY and study_differences(room, records) == []
    _route(room, "iv_infusion")       # a new candidate: kept against the earlier one only, so it is asked again
    assert reviews(room, records)["administration.route"].chosen is None


@pytest.mark.req("T-41")
def test_a_value_the_study_record_does_not_carry_or_another_unit_is_not_compared(room):
    from modeler_project.dataroom.slot_review import study_differences

    room.put_slot_candidates("individual", [
        {"slot_id": "individual.weight", "value": 72.0, "unit": "kg", "quote": "mean weight 72 kg", "file": "csr.pdf",
         "reason": "CSR"},
        {"slot_id": "individual.height", "value": 70.0, "unit": "in", "quote": "height 70 in", "file": "csr.pdf",
         "reason": "CSR"}], agent=_AGENT)
    choose(room, "individual.weight", "file", by="u1")
    choose(room, "individual.height", "file", by="u1")
    no_weight = {"study_id": "S1-A", "route": "oral", "demographics": {"population": "European_ICRP_2002", "sex": "MALE",
                                                                       "age_years": 30.0, "height_cm": 178.0}}
    assert study_differences(room, [no_weight]) == []                       # no weight on the record; inches not compared
    heavier = {**no_weight, "demographics": {**no_weight["demographics"], "weight_kg": 80.0}}
    assert len(study_differences(room, [heavier])) == 1 and "80" in study_differences(room, [heavier])[0]


@pytest.mark.req("T-41")
def test_a_meal_only_some_arms_have_differs_only_where_no_arm_has_it(room):
    from modeler_project.dataroom.slot_review import study_differences

    room.put_slot_candidates("events", [{"slot_id": "events.meal_kind", "value": "high_fat_breakfast", "unit": "",
                                         "quote": "a high-fat breakfast", "file": "csr.pdf", "reason": "CSR"}], agent=_AGENT)
    choose(room, "events.meal_kind", "file", by="u1")
    fed = {"study_id": "S1-FED", "route": "oral", "meals": [{"time_h": -0.5, "template": "Meal: High-fat breakfast (Human)"}]}
    fasted = {"study_id": "S1-FAST", "route": "oral", "meals": []}
    assert study_differences(room, [fed, fasted]) == []                 # the fasted arm has no meal: shown, not differing
    assert len(study_differences(room, [fasted])) == 1                  # no arm has the meal accepted
    standard = {**fed, "meals": [{"time_h": -0.5, "template": "Meal: Standard (Human)"}]}
    assert len(study_differences(room, [standard])) == 1


@pytest.mark.req("T-41")
def test_a_combination_products_label_values_are_not_offered_by_its_brand_name(room):
    from modeler_intake.room import read_file
    from modeler_project.dataroom.model import FileView
    from modeler_project.dataroom.slot_review import combination_brands

    assert combination_brands(["ZITUVIMET (sitagliptin and exampleamide HCl) tablets"], "Exampleamide") == {
        "ZITUVIMET": "sitagliptin"}
    assert combination_brands(["EXAMPLAR (exampleamide) tablets", "Table (exampleamide and its salt)",
                               "CLINICAL STUDY (sitagliptin and exampleamide)"], "Exampleamide") == {}
    label = read_file("label.txt", b"ZITUVIMET (sitagliptin and exampleamide HCl) tablets\nfe 90 %\nfu 0.9\n").document
    other = read_file("ib.txt", b"Investigator's brochure: Exampleamide\nfu 1.0\n").document
    room.set_files([FileView(path="D/label.txt", name="label.txt", sha256=label.file_sha256, kind="text"),
                    FileView(path="D/ib.txt", name="ib.txt", sha256=other.file_sha256, kind="text")])
    room.put_doc(label.file_sha256, label)
    room.put_doc(other.file_sha256, other)
    _put(room, "compound", [{"slot_id": "compound.fraction_unbound", "value": 0.9, "quote": "fu 0.9",
                             "file": "D/label.txt", "reason": "label"},
                            {"slot_id": "compound.lipophilicity", "value": 2.0, "quote": "logP 2.0", "file": "D/ib.txt",
                             "reason": "IB"}],
         [_verdict("compound.lipophilicity", "differs",
                   {"value": 3.1, "unit": "", "source": "ZITUVIMET prescribing information", "quote": "logP 3.1",
                    "within": False, "flags": []})])
    rows = reviews(room)
    fu = rows["compound.fraction_unbound"]
    assert not fu.options[0].offered and "ZITUVIMET" in fu.options[0].why_not and fu.suggested is None
    logp = rows["compound.lipophilicity"]
    assert logp.options[0].offered and not logp.options[1].offered and "ZITUVIMET" in logp.options[1].why_not
    with pytest.raises(ReviewError, match="not offered"):
        choose(room, "compound.fraction_unbound", "file", by="u1", reason="test")


@pytest.mark.req("T-41")
def test_a_literature_write_to_a_product_specific_id_is_refused_and_shown_beside(room):
    from modeler_project import evidence_register
    from modeler_project.evidence import EvidenceItem, EvidenceState, SourceRef, SourceType

    item = EvidenceItem(id="ev-lit-000000000001", target="form.tablet.weibull.t50", value=30.0, unit="min",
                        source_type=SourceType.PUBLICATION, source=SourceRef(title="Doe 2010"), quote="t50 30 min",
                        provider="LITERATURE")
    stored = evidence_register.propose(room.ws, item, actor="agent")
    assert stored.state is EvidenceState.REJECTED and evidence_register.REFUSED in stored.flags
    assert "refused at write time" in stored.decision_reason and "client's own product" in stored.decision_reason
    with pytest.raises(evidence_register.EvidenceError, match="refused at write time"):
        evidence_register.decide(room.ws, item.id, state=EvidenceState.ACCEPTED, reason="take it", by="u1")
    row = reviews(room)["formulation.release"]
    assert not row.settle_here and [(o.kind, o.offered) for o in row.options] == [("literature", False)]
    client = item.model_copy(update={"id": "ev-cl-000000000001", "provider": "CLIENT",
                                     "source_type": SourceType.CLIENT_REPORT})
    assert evidence_register.propose(room.ws, client, actor="agent").state is EvidenceState.PROPOSED
