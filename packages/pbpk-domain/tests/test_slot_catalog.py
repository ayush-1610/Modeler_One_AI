"""T7: the slot catalog (docs/plans/2026-12-05-slot-first-data-room.md, decisions 1, 3, 5, 8). One slot per PK-Sim
input with its fill rule; every PK-Sim name and unit is the registry's or a harvested table's, never invented."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from pbpk_domain import parameters, slots
from pbpk_domain.reference.osp_import import PROCESS_PARAMETERS
from pbpk_domain.snapshot.builder import CompoundSpec

pytestmark = pytest.mark.req("T-25")

_GOLDEN = Path(__file__).resolve().parents[3] / "services" / "engine-worker" / "golden"


def _model_keys() -> set[str]:
    return {r.key for r in parameters.registry().parameters if r.placement == "model" and r.suffix is None}


def test_header_is_unverified_and_versioned():
    catalog = slots.catalog()
    assert catalog.status == "UNVERIFIED"
    assert catalog.version == "0.5"


def test_every_model_key_maps_to_exactly_one_slot():
    catalog = slots.catalog()
    for key in _model_keys():
        owners = [s.id for s in catalog.slots if key in s.cpf_keys]
        assert len(owners) == 1, f"{key}: {owners}"


def test_every_cpf_key_is_a_registry_key():
    registry_keys = {r.key for r in parameters.registry().parameters}
    for slot in slots.catalog().slots:
        assert set(slot.cpf_keys) <= registry_keys, slot.id


def test_names_and_units_equal_the_registry():
    rules = {r.key: r for r in parameters.registry().parameters if r.suffix is None}
    for slot in slots.catalog().slots:
        if slot.name_source != "registry":
            continue
        (key,) = slot.cpf_keys
        rule = rules[key]
        assert slot.pksim_name == (rule.pksim_compound or rule.pksim_individual), slot.id
        assert slot.unit == rule.storage, slot.id


def test_process_names_and_units_equal_the_harvested_table():
    for slot in slots.catalog().slots:
        if slot.name_source == "process_table":
            assert slot.pksim_process in PROCESS_PARAMETERS, slot.id
            _, unit = PROCESS_PARAMETERS[slot.pksim_process][slot.pksim_name]
            assert slot.unit == unit, slot.id


def _named(node, name: str, unit: str | None) -> bool:
    if isinstance(node, dict):
        if node.get("Name") == name and node.get("Unit") == unit:
            return True
        node = list(node.values())
    return isinstance(node, list) and any(_named(n, name, unit) for n in node)


def test_golden_names_and_units_occur_in_the_cited_file():
    for slot in slots.catalog().slots:
        if slot.name_source == "golden":
            snapshot = json.loads((_GOLDEN / slot.name_file).read_text(encoding="utf-8"))
            assert _named(snapshot, slot.pksim_name, slot.unit), slot.id


def test_builder_fields_exist():
    for slot in slots.catalog().slots:
        if slot.name_source == "builder":
            assert slot.builder_field in CompoundSpec.model_fields, slot.id


def test_gate_builder_defaults_name_real_builder_fields():
    # T11: a listed slot's {default} is read from the snapshot builder, so it names a CompoundSpec field
    for slot in slots.catalog().slots:
        if slot.gate.default_from is not None:
            assert slot.gate.default_from in CompoundSpec.model_fields, slot.id


def test_gate_exceptions_are_the_owners():
    # T11, confirmed by the owner 2026-12-07: what an empty slot does besides blocking
    gates = {s.id: s.gate for s in slots.catalog().slots if s.gate != slots.Gate()}
    assert {k: g.when_empty for k, g in gates.items()} == {
        "compound.halogens": "listed", "compound.binding_partner": "listed", "compound.solubility_reference_ph": "listed",
        "adme.elimination_processes": "block", "adme.gfr_fraction": "listed", "formulation.release": "study_level",
        "administration.dose": "study_level", "administration.route": "study_level",
        "administration.infusion_time": "study_level"}
    assert gates["adme.elimination_processes"].s0_requirement == "elim"
    assert {r.requirement for r in parameters.s0_requirements()} >= {"elim"}


def test_gate_rejects_a_listed_slot_without_its_line():
    with pytest.raises(ValueError):
        slots.Gate(when_empty="listed")
    with pytest.raises(ValueError):
        slots.Gate(when_empty="listed", line="no default here", default_from="binding_partner")


def test_intestinal_permeability_is_never_left_empty():
    slot = slots.by_cpf_key("perm.intestinal")
    assert slot.if_silent in {"calculated", "to_be_fitted"}
    assert slot.pksim_name == "Specific intestinal permeability (transcellular)"


def test_mw_and_dose_are_salt_sensitive():
    assert slots.by_cpf_key("phys.mw").salt_sensitive
    assert slots.get("administration.dose").salt_sensitive
    assert {s.id for s in slots.catalog().slots if s.salt_sensitive} == {"compound.molecular_weight", "administration.dose"}


@pytest.mark.parametrize(("cpf_id", "slot_id"), [
    ("elim.renal.gfr_fraction", "adme.gfr_fraction"),
    ("elim.hepatic.total_cl", "adme.hepatic_plasma_clearance"),
    ("elim.hepatic.CYP3A4.clspec", "adme.elimination_processes"),
    ("phys.pka.acid.1", "compound.pka"),
    ("perm.intestinal@fed", "compound.intestinal_permeability"),
    ("sim[oral].Organism|X", "simulation.parameters"),
    ("form.tablet.weibull.t50", "formulation.release"),
])
def test_an_id_resolves_to_its_most_specific_slot(cpf_id, slot_id):
    assert slots.for_id(cpf_id).id == slot_id


def test_an_id_outside_every_slot_resolves_to_none():
    assert slots.for_id("dist.bp_ratio") is None


def test_a_builder_slot_cannot_carry_an_unchecked_name():
    raw = slots.get("compound.solubility_reference_ph").model_dump()
    raw["pksim_name"] = "Solubility pH"
    with pytest.raises(ValidationError):
        slots.Slot.model_validate(raw)


def test_calculated_needs_a_method():
    for slot in slots.catalog().slots:
        assert (slot.if_silent == "calculated") == (slot.method is not None), slot.id


def test_slot_rejects_an_unknown_if_silent_rule():
    raw = slots.catalog().slots[0].model_dump()
    raw["if_silent"] = "guess"
    with pytest.raises(ValidationError):
        slots.Slot.model_validate(raw)


def test_administration_route_names_the_harvested_application_types():
    # T39: the route slot's PK-Sim names are the protocols' ApplicationType values the OSP reference snapshots use
    route = slots.get("administration.route")
    assert route.name_source == "none" and route.gate.when_empty == "study_level"
    for name, file in (("Oral", "Midazolam-Model.json"), ("Intravenous", "Midazolam-Model.json"),
                       ("IntravenousBolus", "Alfentanil-Model.json")):
        assert name in route.names_from and file in route.names_from, name
        assert f'"ApplicationType": "{name}"' in (_GOLDEN / "fixtures" / file).read_text(encoding="utf-8"), name
    assert slots.get("administration.infusion_time").required_when.applies("iv_infusion")
    assert not slots.get("administration.infusion_time").required_when.applies("iv_bolus")


def test_events_slots_name_the_harvested_meal_templates_and_coadministration():
    # T40: the meal kinds are the event Templates the OSP reference snapshots use, the meal time the simulation's event
    # StartTime (Midazolam: the drug 1 h before the breakfast is the meal at 1.0 h), the co-administered drug a second
    # compound in one simulation (Voriconazole: alfentanil with voriconazole). Every Events slot is optional.
    kind = slots.get("events.meal_kind")
    for name, file in (("Meal: High-fat breakfast (Human)", "Dapagliflozin-Model.json"),
                       ("Meal: Standard (Human)", "Itraconazole-Model.json")):
        assert name in kind.names_from and file in kind.names_from, name
        assert f'"Template": "{name}"' in (_GOLDEN / "fixtures" / file).read_text(encoding="utf-8"), name
    assert {t["name"] for t in json.loads((_GOLDEN / "catalog.json").read_text(encoding="utf-8"))["event_templates"]} \
        >= {"Meal: High-fat breakfast (Human)", "Meal: Standard (Human)"}
    midazolam = json.loads((_GOLDEN / "fixtures" / "Midazolam-Model.json").read_text(encoding="utf-8"))
    before = next(s for s in midazolam["Simulations"] if "1 h before high-fat breakfast" in s["Name"])
    assert before["Events"][0]["StartTime"]["Value"] == 1.0 and before["Events"][0]["StartTime"]["Unit"] == "h"
    assert "StartTime" in slots.get("events.meal_time").names_from
    vrz = json.loads((_GOLDEN / "fixtures" / "Voriconazole-Model.json").read_text(encoding="utf-8"))
    sim = next(s for s in vrz["Simulations"] if s["Name"] == "Saari 2006 Afentanil VRZ")
    assert [c["Name"] for c in sim["Compounds"]] == ["Alfentanil", "Voriconazole1"]
    assert all(c.get("Protocol") for c in sim["Compounds"])
    events = [s for s in slots.catalog().slots if s.building_block == "events"]
    assert [s.id for s in events] == ["events.meal_kind", "events.meal_time", "events.coadministered_drug",
                                      "events.coadministered_dose", "events.coadministered_time"]
    assert all(not s.required_when.routes and s.gate == slots.Gate() and not s.salt_sensitive for s in events)


def test_individual_slots_name_the_harvested_origin_data_and_population_settings():
    # T41: the Individual / population slots are the OriginData keys the OSP reference individuals carry (and
    # snapshot.builder's SubjectSpec writes, with its units) and a Population's Settings; values from catalog.json.
    from pbpk_domain.snapshot.builder import SubjectSpec

    def fixture(name: str) -> dict:
        return json.loads((_GOLDEN / "fixtures" / name).read_text(encoding="utf-8"))

    catalog = json.loads((_GOLDEN / "catalog.json").read_text(encoding="utf-8"))
    assert "Human" in catalog["species"] and "European_ICRP_2002" in catalog["populations"]["Human"]
    origin = [i["OriginData"] for f in ("Metformin-Model.json", "Verapamil-Model.json", "Voriconazole-Model.json")
              for i in fixture(f)["Individuals"]]
    for key, unit in (("Age", "year(s)"), ("Weight", "kg"), ("Height", "cm")):
        assert any(o.get(key, {}).get("Unit") == unit for o in origin), key
    assert {o["Gender"] for o in origin} == {"MALE", "FEMALE"}
    assert {"species", "population", "gender", "age_years", "weight_kg", "height_cm"} <= set(SubjectSpec.model_fields)
    settings = {f: next(iter(fixture(f)["Populations"]))["Settings"] for f in ("Omeprazole-Model.json",
                                                                                 "Voriconazole-Model.json")}
    assert settings["Omeprazole-Model.json"]["ProportionOfFemales"] == 50
    assert settings["Voriconazole-Model.json"]["NumberOfIndividuals"] == 100
    cited = {"individual.species": "Species", "individual.population": "Population",
             "individual.proportion_of_females": "ProportionOfFemales", "individual.age": "Age",
             "individual.weight": "Weight", "individual.height": "Height",
             "individual.number_of_subjects": "NumberOfIndividuals"}
    for slot_id, name in cited.items():
        assert name in slots.get(slot_id).names_from, slot_id
    individual = [s for s in slots.catalog().slots if s.building_block == "individual"]
    assert [s.id for s in individual] == ["individual.species", "individual.population", "individual.ethnicity",
                                          "individual.proportion_of_females", "individual.age", "individual.weight",
                                          "individual.height", "individual.number_of_subjects", "individual.parameters"]
    assert all(not s.required_when.routes and s.gate == slots.Gate() and not s.cpf_keys for s in individual[:-1])
