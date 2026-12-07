"""T28 (walkthrough 2026-12-07, T3-M4 and T3-M5): the study's arms are read whole from the CSR's wrapped treatment lines
and tied to the card's products as a person names them (by their site), an arm nothing ties is the person's to tie, and a
dissolution batch's suggested product follows its label's site or role, or there is no suggestion."""

from __future__ import annotations

import pytest

from modeler_intake.room_specs import Fact, ProductRef, QuestionCard
from modeler_project.dataroom.assemble import _arm_decisions, _arms, _batch_decision, _code_pairs, _tie_arms
from modeler_project.dataroom.model import CheckedFact

pytestmark = pytest.mark.req("T-47")

# the CSR synopsis's "Treatments" cell of project 1 as the PDF reader gives it: wrapped at the cell's width
CELL = ("T: Metformin Hydrochloride Tablets USP 500\nmg (site B), batch T-2311. R: Metformin\nHydrochloride Tablets USP "
        "500 mg (site A,\ncommercial), batch R-2207.")
SITE_B, SITE_A = "Metformin HCl 500 mg tablet, site B", "Metformin HCl 500 mg tablet, site A (commercial)"
CARD = QuestionCard(question="q", products=[ProductRef(name=SITE_B, role="test"), ProductRef(name=SITE_A, role="reference")])


def fact(subject: str, value: str, quote: str = "q") -> CheckedFact:
    return CheckedFact(ok=True, fact=Fact(field="study.treatment_code", subject=subject, value=value, quote=quote))


def test_the_arms_full_treatment_lines_are_read_across_the_cells_wraps():
    assert _code_pairs(CELL) == [
        ("T", "Metformin Hydrochloride Tablets USP 500 mg (site B), batch T-2311"),
        ("R", "Metformin Hydrochloride Tablets USP 500 mg (site A, commercial), batch R-2207")]
    # a code on a line of its own still starts a new arm
    assert _code_pairs("A: Refamide 100 mg\nB: Exampleamide 100 mg") == [("A", "Refamide 100 mg"), ("B", "Exampleamide 100 mg")]
    assert _code_pairs("A: Refamide 100 mg\n  B: Exampleamide 100 mg") == [("A", "Refamide 100 mg"), ("B", "Exampleamide 100 mg")]
    assert _code_pairs("A: Refamide\nTREATMENT B: Examp") == [("A", "Refamide"), ("B", "Examp")]
    # a line after a sentence's end is no wrap: it is not read into the last arm
    assert _code_pairs("T: Test tablet.\nR: Reference tablet.\nAdministered after a high-fat breakfast.") == [
        ("T", "Test tablet"), ("R", "Reference tablet")]
    # an agent that gave one wrapped line as the value: the quote's whole line is read
    (arm,) = _arms([fact("R", "Hydrochloride Tablets USP 500 mg (site A,", quote=CELL)], CARD)
    assert arm.meaning == "Metformin Hydrochloride Tablets USP 500 mg (site A, commercial), batch R-2207"


def test_site_a_and_site_b_arms_tie_to_the_cards_naturally_named_products():
    arms = {a.treatment: a for a in _arms([fact("CSR", CELL)], CARD)}
    assert (arms["R"].product, arms["R"].role) == (SITE_A, "reference")
    assert (arms["T"].product, arms["T"].role) == (SITE_B, "test")
    # the site alone ties it, whatever other words the card's name has ("commercial" not said by the arm)
    (t,) = _arms([fact("R", "Metformin tablets made at site A")], CARD)
    assert t.product == SITE_A and "site A" in t.tied


def test_an_arm_nothing_ties_offers_a_tie_control_whose_choice_is_the_persons():
    arms = _arms([fact("CSR", "X: Metformin tablet, lot 1; Y: Metformin tablet, lot 2")], CARD)
    assert all(not a.product for a in arms)
    asked = _arm_decisions("HGL-MET-101", arms, CARD, {"X", "Y"})
    assert [d.id for d in asked] == ["arm-product:HGL-MET-101:X", "arm-product:HGL-MET-101:Y"]
    assert all(d.suggested == "" and {o.id for o in d.options} == {SITE_A, SITE_B} for d in asked)
    # not chosen: nothing is tied (no proposal stands in for the person)
    assert all(not a.product for a in _tie_arms("HGL-MET-101", arms, asked, CARD))
    chosen = asked[0].model_copy(update={"chosen": SITE_A, "by": "ayush"})
    tied = {a.treatment: a for a in _tie_arms("HGL-MET-101", arms, [chosen, asked[1]], CARD)}
    assert (tied["X"].product, tied["X"].role, tied["X"].tied) == (SITE_A, "reference", "chosen by ayush")
    assert not tied["Y"].product
    # only arms the send needs a product for: in the data, and not given another way than by mouth
    assert [d.id for d in _arm_decisions("S", arms, CARD, {"Y"})] == ["arm-product:S:Y"]
    iv = _arms([fact("CSR", "A: pilot tablet, lot 1; B: 10 mg intravenous infusion over 30 min")], CARD)
    assert [d.id for d in _arm_decisions("S", iv, CARD, {"A", "B"})] == ["arm-product:S:A"]
    # one arm of the data, untied: asked too
    assert [d.id for d in _arm_decisions("S", arms[:1], CARD, {"X"})] == ["arm-product:S:X"]
    # an arm already tied asks nothing
    assert _arm_decisions("HGL-MET-101", _arms([fact("CSR", CELL)], CARD), CARD) == []


def test_a_batch_label_naming_its_site_or_role_suggests_that_product_and_none_suggests_nothing():
    by_site = _batch_decision("R-2207", "Metformin Hydrochloride Tablets USP 500 mg (site A, commercial) R-2207", CARD, ())
    assert by_site.suggested == SITE_A and "site A" in by_site.why
    assert _batch_decision("T-2311", "Batch: T-2311 Site: B (proposed)", CARD, ()).suggested == SITE_B
    assert _batch_decision("L-1", "Reference tablet L-1", CARD, ()).suggested == SITE_A
    none = _batch_decision("L-9", "Metformin tablet L-9", CARD, ())
    assert none.suggested == "" and "no suggestion" in none.why
    # a label naming both sites names neither; "site of" names no site; a site and a role of two products: no suggestion
    assert _batch_decision("L-3", "made at the site of Acme, site A, L-3", CARD, ()).suggested == SITE_A
    clash = _batch_decision("L-4", "Reference (RLD) tablet, packaged at site B", CARD, ())
    assert clash.suggested == "" and "no suggestion" in clash.why
    assert _batch_decision("L-2", "site A vs site B tablets L-2", CARD, ()).suggested == ""
