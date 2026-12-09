"""T51: the room's slot map is the single source of readiness, and Inputs' readiness is the same gate. One test per row
the owner ruled on in docs/tasks/T18-readiness-disagreements.md (2026-12-09), on the audit's projects (§1: a, b, c, c2,
d, g, h), each asserting the ruled answer on the map (`project_slots`) and the same answer on Inputs' readiness check
"every required slot filled" (`inputs.readiness`)."""

from __future__ import annotations

import pytest

from modeler_project.brief import FieldStatus, empty_brief
from modeler_project.brief_ops import edit_field
from modeler_project.inputs import calculated_permeability, readiness
from modeler_project.plan import project_slot_gate
from modeler_project.slot_readiness import DEFAULT_MEAL, WITHHELD, meal_default_lines, product_routes, project_slots
from pbpk_domain.cpf.models import CPF, EngineBinding, ParameterRecord, ParameterStatus, Provenance

pytestmark = pytest.mark.req("T-10")
PROV = Provenance(source_type="Publication", reference="review")
CHECK = "every required slot filled (slot-first decision 3)"


def _r(pid, value, unit=None, binding=None):
    return ParameterRecord(id=pid, value=value, unit=unit, status=ParameterStatus.FIXED, provenance=PROV, engine_binding=binding)


# b, c, c2: compound values entered and accepted (MW, logP, pKa, fu, solubility, GFR fraction), permeability calculated
FILLED = CPF(compound="Routeamide", parameters=(
    _r("phys.mw", 225.2, "g/mol"), _r("phys.logp", -1.56, "Log Units"), _r("bind.fu", 0.85),
    _r("phys.solubility.ref", 1.3, "mg/ml"), _r("phys.pka.base.0", 2.3),
    _r("elim.renal.gfr_fraction", 1.0, binding=EngineBinding(building_block="Compound", process="GlomerularFiltration",
                                                             parameter="GFR fraction", data_source="Literature")),
    calculated_permeability()))
# d, g: a room project before the send: no compound value yet, the permeability calculated
BARE = CPF(compound="Exampleamide", parameters=(calculated_permeability(),))
HEALTHY = {"demographics_choice": "healthy_adult_default"}
H_DEMO = {"population": "Asian_Tanaka_1996", "sex": "MALE", "age_years": 33.67, "weight_kg": 65.25, "height_cm": 164.83}


def _row(sid, route="oral", dose=100.0, food="fasted", **extra):
    return {"study_id": sid, "n": 12, "route": route, "dose_mg": dose, "formulation": "solution", "food_state": food,
            "n_timepoints": 6, "origin": "LITERATURE", "evaluable": True, "design": "SD",
            "profile": {"times": [0.5, 1, 2, 4, 8, 12], "values": [5, 9, 7, 4, 1, 0.3], "time_unit": "h", "unit": "µmol/l"},
            **({"infusion_time_min": 60} if route == "iv_infusion" else {}), **HEALTHY, **extra}


B = [_row("po-200", dose=200)]
C = [_row("iv-50", "iv_infusion", 50), _row("po-100-fasted"), _row("po-100-fed", food="fed")]
C2 = [_row("po-100"), _row("po-100-itz", co_medication="itraconazole")]
H = [{**_row(sid, formulation="ir_tablet", formulation_name=name), "n": 6, "demographics": H_DEMO,
      "demographics_choice": None} for sid, name in (("EX-01-REF", "REF"), ("EX-01-TEST", "TEST"))]


def _brief(*codes):
    return edit_field(empty_brief("Routeamide", by="u1"), "qoi.applications", value=list(codes), status=FieldStatus.EDITED,
                      by="u1") if codes else None


def _views(cpf, rows, codes=(), products=()):
    """The map's view and Inputs' readiness check of one project."""
    codes = tuple(c.split(" ", 1)[0] for c in codes)
    full = tuple(c for c in codes)
    room = project_slots(cpf, rows, codes, products=products)
    check = next(c for c in readiness(cpf, rows, {"problems": []}, _brief(*full) if full else None, products=products)["checks"]
                 if c["check"] == CHECK)
    return {s.state.slot_id: s for s in room.slots}, room, check


def _agree(room, check):
    """Inputs' check is the map's gate, line for line."""
    gate = room.gate
    assert check["ok"] is gate.ready
    assert [d for d in check["detail"] if not d.startswith("listed, not blocking: ")] == [b.text for b in gate.blocking]
    assert {d.removeprefix("listed, not blocking: ") for d in check["detail"] if d.startswith("listed, not blocking: ")} >= {
        line.text for line in gate.listed}


def _red(slot):
    return slot.verdict.verdict == "blocks"


# --- ruling (1): the 8 'required' rows, the gate is right and the map adopts its rules -------------------------------


@pytest.mark.parametrize("rows", [B, C, C2])
def test_halogens_are_listed_never_a_red_gap(rows):
    slots, room, check = _views(FILLED, rows)
    halogens = slots["compound.halogens"]
    assert halogens.verdict.verdict == "listed" and not halogens.verdict.required and not _red(halogens)
    assert any(d.startswith("listed, not blocking: Halogen") for d in check["detail"])
    _agree(room, check)


def test_solubility_reference_ph_is_listed_never_a_red_gap():
    slots, room, check = _views(FILLED, B)
    ph = slots["compound.solubility_reference_ph"]
    assert ph.state.state == "empty" and ph.verdict.verdict == "listed" and not _red(ph)
    assert any("pH" in d and d.startswith("listed, not blocking:") for d in check["detail"])
    _agree(room, check)


def test_elimination_counts_as_filled_when_the_s0_requirement_is_met():
    slots, room, check = _views(FILLED, C)
    elim = slots["adme.elimination_processes"]
    assert elim.verdict.verdict == "met" and not _red(elim) and "GFR" not in check["detail"]
    _agree(room, check)
    # no elimination value at all (d, g, h): both block it
    slots, room, check = _views(BARE, [], products=("oral",))
    assert _red(slots["adme.elimination_processes"]) and any(d.startswith("Elimination") for d in check["detail"])
    _agree(room, check)


def test_the_ddi_perpetrator_blocks_only_when_the_question_is_ddi():
    slots, room, check = _views(FILLED, C)
    assert slots["adme.ddi_perpetrator"].verdict.verdict == "not_required" and not slots["adme.ddi_perpetrator"].verdict.required
    _agree(room, check)
    slots, room, check = _views(FILLED, C2, codes=("APP-03 enzyme DDI",))
    ddi = slots["adme.ddi_perpetrator"]
    assert ddi.verdict.required and _red(ddi) and room.questions == ("ddi",)
    assert check["ok"] is False and any(ddi.verdict.line == d for d in check["detail"])
    _agree(room, check)


def test_a_formulations_release_is_study_level_and_read_per_oral_arm():
    slots, room, check = _views(FILLED, C)
    release = slots["formulation.release"]
    assert release.verdict.verdict == "study_level" and not _red(release)
    assert [(a.arm, a.value) for a in release.arms] == [("po-100-fasted", "solution: dissolved, no release"),
                                                         ("po-100-fed", "solution: dissolved, no release")]
    _agree(room, check)


def test_the_dose_is_read_from_each_arms_study_record():
    slots, room, check = _views(FILLED, C)
    dose = slots["administration.dose"]
    assert dose.verdict.verdict == "study_level" and not _red(dose) and dose.state.state == "matched"
    assert [(a.arm, a.value) for a in dose.arms] == [("iv-50", "50 mg"), ("po-100-fasted", "100 mg"), ("po-100-fed", "100 mg")]
    assert dose.state.source_ref == "study record" and dose.state.value == ("50 mg", "100 mg")
    _agree(room, check)


def test_the_route_is_read_from_each_arms_study_record():
    slots, room, check = _views(FILLED, C)
    route = slots["administration.route"]
    assert not _red(route) and route.state.state == "matched"
    assert [a.value for a in route.arms] == ["iv_infusion", "oral", "oral"]
    assert room.routes == ("iv_infusion", "oral") and room.routes_from == "study records"
    _agree(room, check)


def test_the_infusion_time_shows_on_the_iv_arm_and_is_never_red_for_an_oral_project():
    slots, _room, _check = _views(FILLED, C)
    assert [(a.arm, a.value) for a in slots["administration.infusion_time"].arms] == [("iv-50", "60 min")]
    slots, room, check = _views(FILLED, B)
    infusion = slots["administration.infusion_time"]
    assert not _red(infusion) and infusion.arms == () and infusion.state.state == "empty"
    _agree(room, check)


# --- ruling (2): the 7 study-record rows, the map reads each arm's study record --------------------------------------


@pytest.mark.parametrize(("slot_id", "value"), [
    ("individual.population", "Asian_Tanaka_1996"), ("individual.age", "33.67 y"), ("individual.weight", "65.25 kg"),
    ("individual.height", "164.83 cm"), ("individual.number_of_subjects", "6")])
def test_project_h_after_the_send_shows_its_study_record(slot_id, value):
    slots, room, check = _views(FILLED, H)
    row = slots[slot_id]
    assert row.state.state == "matched" and row.state.value == value and row.state.source_ref == "study record"
    assert [(a.arm, a.value) for a in row.arms] == [("EX-01-REF", value), ("EX-01-TEST", value)]
    _agree(room, check)


def test_the_co_administered_drug_is_read_from_the_ddi_arm():
    slots, room, check = _views(FILLED, C2, codes=("APP-03 enzyme DDI",))
    drug = slots["events.coadministered_drug"]
    assert [(a.arm, a.value) for a in drug.arms] == [("po-100", "none"), ("po-100-itz", "itraconazole")]
    assert drug.state.state == "matched" and "po-100-itz: itraconazole" in drug.state.reason
    _agree(room, check)


def test_ethnicity_is_not_on_the_study_record_so_it_stays_as_the_cpf_says():
    slots, _room, _check = _views(FILLED, H)
    assert slots["individual.ethnicity"].arms == () and slots["individual.ethnicity"].state.state == "default"


def test_a_healthy_adult_default_is_shown_as_a_default_nobody_chose_from_the_data():
    slots, _room, _check = _views(FILLED, B)
    age = slots["individual.age"]
    assert age.state.state == "default" and [a.value for a in age.arms] == ["healthy adult default (chosen, D-29)"]


def test_an_arm_without_a_value_shows_the_default_the_map_simulates_it_with():
    rows = [{**_row("a"), "demographics": {"age_years": 30, "weight_kg": 70}}, {**_row("b"), "demographics_choice": None}]
    slots, _room, _check = _views(FILLED, rows)
    weight = slots["individual.weight"]
    assert weight.state.state == "default"
    assert [(a.arm, a.value, a.default) for a in weight.arms] == [
        ("a", "70 kg", False), ("b", "not stated (the send waits for it, D-29)", True)]
    height = slots["individual.height"]
    assert [(a.arm, a.default) for a in height.arms] == [("a", True), ("b", True)] and height.state.state == "default"
    population = slots["individual.population"]
    assert population.arms[0].value == "European_ICRP_2002 (the study record's default, not stated)"


def test_every_arm_blinded_keeps_the_state_and_says_why():
    room = project_slots(FILLED, B, (), withheld=lambda _sid: True)
    dose = next(s for s in room.slots if s.state.slot_id == "administration.dose")
    assert dose.state.state == "empty" and dose.state.value is None and WITHHELD in dose.state.reason


def test_a_release_the_cpf_holds_is_the_cpfs_not_the_records():
    release = ParameterRecord(id="form.REF.weibull.dissolution_time_50", value=30.0, unit="min", status=ParameterStatus.FIXED,
                              provenance=PROV)
    cpf = CPF(compound=FILLED.compound, parameters=(*FILLED.parameters, release))
    slots, _room, _check = _views(cpf, H)
    assert slots["formulation.release"].verdict.verdict == "filled" and slots["formulation.release"].arms == ()


def test_a_blinded_arm_shows_no_value():
    room = project_slots(FILLED, H, (), withheld=lambda sid: sid == "EX-01-TEST")
    age = next(s for s in room.slots if s.state.slot_id == "individual.age")
    assert [(a.arm, a.value) for a in age.arms] == [("EX-01-REF", "33.67 y"), ("EX-01-TEST", WITHHELD)]
    assert WITHHELD not in str(age.state.value) and "33.67" not in age.state.reason.split("EX-01-TEST")[1]


# --- ruling (3): solubility by the room's products -------------------------------------------------------------------


def test_solubility_is_required_when_the_rooms_products_include_an_oral_one():
    slots, room, check = _views(BARE, [], products=("oral",))
    assert room.routes == ("oral",) and room.routes_from == "the room's products"
    assert _red(slots["compound.solubility"]) and slots["compound.solubility"].verdict.line in check["detail"]
    _agree(room, check)


def test_solubility_is_not_required_when_no_product_is_known_or_the_only_product_is_iv():
    for products in ((), ("iv_bolus", "iv_infusion")):
        slots, room, check = _views(BARE, [], products=products)
        assert not slots["compound.solubility"].verdict.required and not _red(slots["compound.solubility"])
        assert not any("solubility at the reference pH: not given" in d for d in check["detail"])
        _agree(room, check)
    assert project_slots(BARE, [], ()).routes == ("any",)


def test_the_products_routes_come_from_their_own_words():
    from modeler_project.dataroom.model import Value

    tablets = [Value(key="product.dosage_form[REF]", label="", as_written="film-coated tablet"),
               Value(key="product.name[REF]", label="", as_written="Exampleamide 100 mg"),
               # another drug's product (a DDI perpetrator in the files) is not the room's own: not read
               Value(key="product.dosage_form[ITZ]", label="", as_written="itraconazole oral solution")]
    assert product_routes(tablets, ["REF"]) == ("oral",)
    assert product_routes(tablets, []) == ()
    assert product_routes([Value(key="product.dosage_form[IV]", label="", as_written="solution for intravenous infusion")],
                          ["IV"]) == ("iv_bolus", "iv_infusion")
    assert product_routes([], ["Exampleamide 100 mg"]) == ()
    # the gate the plan and the MAP read takes the same routes
    assert project_slot_gate(BARE, [], (), ("oral",)).blocking == project_slots(BARE, [], (), products=("oral",)).gate.blocking


# --- ruling (4): the fed default meal, shown in the map and listed in the MAP ----------------------------------------


def test_a_fed_arm_with_no_meal_shows_the_pksim_default_meal_and_the_map_lists_it():
    assert DEFAULT_MEAL == "Meal: High-fat breakfast (Human)"     # generate_map's own default, read from its signature
    slots, room, check = _views(FILLED, C)
    meal = slots["events.meal_kind"]
    assert ("po-100-fed", f"PK-Sim default: {DEFAULT_MEAL}") in [(a.arm, a.value) for a in meal.arms]
    assert meal.state.state == "default" and room.meal_defaults == ("po-100-fed",)
    line = meal_default_lines(C)[0]
    assert "po-100-fed" in line and DEFAULT_MEAL in line
    assert f"listed, not blocking: {line}" in check["detail"]
    assert meal_default_lines(B) == ()


def test_the_maps_limitations_name_the_default_meal():
    from modeler_project.plan import Structure, build_default, map_from_plan

    plan = build_default(FILLED, C, Structure(model_risk="medium"))
    limits = map_from_plan(plan, FILLED, C).split_limitations
    assert f"Not chosen from the data: {meal_default_lines(C)[0]}" in limits


# --- ruling (5): projects a and f, the map shows its gaps with no brief and no assembly --------------------------------


def test_a_bare_project_shows_its_gaps():
    room = project_slots(None, [], ())
    red = [s.state.slot_id for s in room.slots if _red(s)]
    assert {"compound.molecular_weight", "compound.lipophilicity", "compound.pka", "compound.fraction_unbound",
            "adme.elimination_processes"} <= set(red)
    assert "compound.halogens" not in red and "administration.dose" not in red and not room.gate.ready
