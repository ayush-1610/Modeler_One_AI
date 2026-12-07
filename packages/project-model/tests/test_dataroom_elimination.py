"""T1b (the owner's rules, 2026-12-07): the room derives the elimination pathways from the clearances the delivery's
files state, as one decision a person confirms; nothing is derived from a clearance the files do not qualify."""

from __future__ import annotations

import pytest

from modeler_intake.room_specs import Fact
from modeler_project.dataroom.elimination import GFR_ML_MIN, decision, derive
from modeler_project.dataroom.model import CheckedFact, Chip

pytestmark = pytest.mark.req("T-49")


def _fact(field: str, value: str, unit: str = "", quote: str = "", number: float | None = None) -> CheckedFact:
    return CheckedFact(fact=Fact(field=field, value=value, unit=unit, quote=quote or value, file="D/label.pdf"), ok=True,
                       chip=Chip(file="D/label.pdf", part="p3", line=1, text=quote or value),
                       number=number if number is not None else float(value.rstrip("%")) if value.rstrip("%").replace(".", "").isdigit() else None)


def test_a_stated_renal_clearance_gives_the_gfr_fraction_as_project_1_enters_it():
    d = derive([_fact("adme.cl", "510", "mL/min", "Renal clearance (CLr) is approximately 510 mL/min")], fu=1.0, weight_kg=None)
    (row,) = d.rows
    assert (row.name, row.value, row.status, row.decision) == ("elim.renal.gfr_fraction", 4.25, "calculated", "elimination")
    assert GFR_ML_MIN == 120.0 and "tubular secretion" in row.note and row.sources
    assert any("total clearance CL is not known" in g for g in d.gaps)       # no hepatic share without CL


def test_cl_over_f_with_f_and_fe_split_kidney_and_liver():
    facts = [_fact("adme.cl", "42.9", "L/h", "Apparent oral clearance (CL/F) 42.9 L/h"),
             _fact("adme.bioavailability", "70", "%", "Absolute bioavailability is 70 %"),
             _fact("adme.excretion", "30 % of the dose is excreted unchanged in urine", number=30)]
    d = derive(facts, fu=0.5, weight_kg=70.0)
    rows = {r.name: r for r in d.rows}
    cl = 42.9 * 1000 / 60 * 0.7                       # 500.5 ml/min
    assert rows["elim.renal.gfr_fraction"].value == pytest.approx(0.3 * cl / (0.5 * 120), rel=1e-3)
    assert rows["elim.hepatic.total.plasma_clearance"].value == pytest.approx(0.7 * cl / 70, rel=1e-3)
    assert rows["elim.hepatic.total.plasma_clearance"].unit == "ml/min/kg"
    choice = decision(d)
    assert choice.suggested == "derive" and {o.id for o in choice.options} == {"derive", "inputs"} and choice.chosen is None


def test_an_unqualified_clearance_or_one_without_f_derives_nothing_and_says_why():
    d = derive([_fact("adme.cl", "42.9", "L/h", "Clearance 42.9 L/h")], fu=0.5, weight_kg=70.0)
    assert d.rows == [] and any("CL (IV) or CL/F" in g for g in d.gaps)
    d = derive([_fact("adme.cl", "42.9", "L/h", "CL/F 42.9 L/h")], fu=0.5, weight_kg=70.0)
    assert d.rows == [] and any("not the bioavailability F" in g for g in d.gaps)
    assert decision(d).suggested == "inputs"
    assert derive([_fact("adme.half_life", "6", "h")], fu=0.5, weight_kg=70.0) is None


def test_a_drug_cleared_by_the_kidney_alone_has_no_hepatic_pathway():
    facts = [_fact("adme.cl", "500", "mL/min", "Total plasma clearance after IV dosing 500 mL/min"),
             _fact("adme.cl", "520", "mL/min", "Renal clearance 520 mL/min")]
    d = derive(facts, fu=1.0, weight_kg=70.0)
    assert [r.name for r in d.rows] == ["elim.renal.gfr_fraction"]
    assert any("no hepatic pathway" in g for g in d.gaps)


def test_a_clearance_is_qualified_by_its_own_clause_never_a_roman_numeral():
    # T1b review: "BCS class IV" is no route; a quote naming two clearances qualifies each value by its own clause
    d = derive([_fact("adme.cl", "42.9", "L/h", "Clearance 42.9 L/h (a BCS class IV drug)")], fu=0.5, weight_kg=70.0)
    assert d.rows == [] and any("CL (IV) or CL/F" in g for g in d.gaps)
    quote = "Total clearance is 500 mL/min, of which renal clearance accounts for 400 mL/min"
    d = derive([_fact("adme.cl", "500", "mL/min", quote), _fact("adme.cl", "400", "mL/min", quote)], fu=1.0, weight_kg=80.0)
    rows = {r.name: r.value for r in d.rows}
    assert rows == {"elim.renal.gfr_fraction": pytest.approx(400 / 120, rel=1e-3),
                    "elim.hepatic.total.plasma_clearance": pytest.approx(100 / 80, rel=1e-3)}


def test_two_renal_clearances_that_disagree_derive_nothing_and_say_so():
    d = derive([_fact("adme.cl", "510", "mL/min", "Renal clearance 510 mL/min"),
                _fact("adme.cl", "440", "mL/min", "Renal clearance (CLr) 440 mL/min")], fu=1.0, weight_kg=None)
    assert d.rows == [] and any("renal clearances that disagree" in g for g in d.gaps)
