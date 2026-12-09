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
