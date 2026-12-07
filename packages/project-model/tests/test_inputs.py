"""T-49: CPF v1 assembled from the evidence, the study catalog from the datasets, and readiness."""

from __future__ import annotations

import pytest

from modeler_project import ArtifactKind, FileProjectStore, Workspace
from modeler_project.brief import empty_brief
from modeler_project.dataset_register import decide_dataset, propose_dataset
from modeler_project.datasets import ObservedDataset, Origin, Series, new_dataset_id
from modeler_project.evidence import EvidenceItem, EvidenceState, SourceRef, SourceType, new_id
from modeler_project.evidence_register import decide, propose
from modeler_project.inputs import assemble, current_cpf, inputs_ready, set_choice
from modeler_project.requirements import derive
from pbpk_domain.cpf.models import ParameterStatus

pytestmark = pytest.mark.req("T-49")
PAPER = SourceRef(title="Doe, clinical pharmacology review", authors="Doe J", year=2019, doi="10.1/x", locator="Table 2", page=3)


def _accept(ws, target, value, unit=None, *, source=SourceType.REGULATORY_REVIEW, conditions=None, pksim=None):
    item = propose(ws, EvidenceItem(id=new_id(), target=target, value=value, unit=unit, source_type=source, source=PAPER,
                                    quote=f"{target} {value}", conditions=conditions or {}), actor="u", value_in_quote=True)
    decide(ws, item.id, state=EvidenceState.ACCEPTED, reason="checked", by="u", **(pksim or {}))
    return item


def _project(tmp_path):
    ws = Workspace(FileProjectStore(tmp_path), "t1", "p1")
    brief = empty_brief("Renaldrug", by="u")
    b = ws.commit(ArtifactKind.BRIEF, "main", brief.to_content(), actor="u", reason="start")
    ws.commit(ArtifactKind.REQUIREMENTS, "main", derive(brief).to_content(), derived_from=[b.ref], actor="u", reason="derived")
    for target, value, unit, conditions in (
        ("phys.mw", 225.2, "g/mol", {}), ("phys.logp", -1.56, None, {"type": "logP", "pH": "7.4", "method": "shake flask"}),
        ("bind.fu", 85, "%", {"species": "human"}), ("phys.solubility.ref", 1.3, "mg/ml", {"pH": "7"}),
        ("phys.pka", 2.3, None, {"type": "base", "method": "potentiometric"}),
        ("elim.renal.gfr_fraction", 1.0, None, {}),
    ):
        _accept(ws, target, value, unit, conditions=conditions)
    dataset = ObservedDataset(
        id=new_dataset_id(), kind="profile", origin=Origin.LITERATURE, time_unit="h", unit="µmol/l",
        study={"study_id": "doe-iv-250", "reference": "Doe 2019", "n": 12, "route": "iv_infusion", "dose_mg": 250,
               "infusion_time_min": 60, "formulation": "solution", "food_state": "fasted", "n_timepoints": 6},
        series=(Series(name="mean", statistic="arithmetic_mean", times=(0.5, 1, 2, 4, 8, 12),
                       values=(20.1, 35.2, 21.0, 9.1, 2.0, 0.5), n=12),),
        demographics_choice="healthy_adult_default")
    propose_dataset(ws, dataset, actor="u")
    decide_dataset(ws, dataset.id, state=EvidenceState.ACCEPTED, reason="table 3 checked", by="u")
    return ws


def test_a_complete_compound_assembles_builds_and_is_accepted(tmp_path):
    ws = _project(tmp_path)
    result = assemble(ws, by="u")
    ready = result["readiness"].content
    assert ready["ready"], [c for c in ready["checks"] if not c["ok"]]
    cpf = current_cpf(ws)
    logp, fu, gfr = cpf.get("phys.logp"), cpf.get("bind.fu"), cpf.get("elim.renal.gfr_fraction")
    assert logp.unit == "Log Units" and fu.value == pytest.approx(0.85) and cpf.get("phys.pka.base.0").value == 2.3
    assert gfr.engine_binding.process == "GlomerularFiltration" and gfr.engine_binding.parameter == "GFR fraction"
    # provenance reaches PK-Sim's ValueOrigin with harvested Source / Method only, the citation in the description
    assert (logp.provenance.source_type, logp.provenance.method) == ("Publication", "InVitro")
    assert "Doe J, 2019" in logp.provenance.reference and "grade" in logp.provenance.reference
    assert logp.provenance.evidence.startswith("ev-") and gfr.provenance.method == "InVivo"
    catalog = result["catalog"].content["studies"]
    assert catalog[0]["origin"] == "LITERATURE" and catalog[0]["profile"]["values"][1] == 35.2
    assert any("built" in d for c in ready["checks"] for d in c["detail"] if c["check"].startswith("every planned"))
    assert inputs_ready(ws) == (True, "")                       # what the plan reads: ready and current, never accepted
    # a later evidence decision gives a new CPF version when the inputs are assembled again
    _accept(ws, "perm.intestinal", 1e-5, "cm/s")
    assert assemble(ws, by="u")["cpf"].version == 2


def test_no_permeability_from_the_client_gives_pk_sims_calculated_one(tmp_path):
    # T1a (the owner's decision 2026-12-06): PK-Sim's calculated intestinal permeability (from lipophilicity and
    # molecular weight), a DERIVED record with no value of ours, so S2 may fit it; a value the client gives is kept
    ws = _project(tmp_path)
    assemble(ws, by="u")
    perm = current_cpf(ws).get("perm.intestinal")
    assert perm is not None and perm.status is ParameterStatus.DERIVED and perm.value is None
    assert perm.unit == "cm/min" and perm.provenance.source_type == "calculated" and "PK-Sim" in perm.provenance.reference
    # a value refused from the CPF (a description, not a number) states nothing: PK-Sim's calculated one stays
    refused = _accept(ws, "perm.intestinal", "high (BCS I)")
    assemble(ws, by="u")
    assert current_cpf(ws).get("perm.intestinal").status is ParameterStatus.DERIVED
    decide(ws, refused.id, state=EvidenceState.REJECTED, reason="not a value", by="u")
    _accept(ws, "perm.intestinal", 1e-5, "cm/min", pksim={"value_pksim": 1e-5, "unit_pksim": "cm/min"})
    assemble(ws, by="u")
    perm = current_cpf(ws).get("perm.intestinal")
    assert perm.status is ParameterStatus.FIXED and perm.value == pytest.approx(1e-5)


def test_conflicts_and_open_structure_choices_are_named_never_resolved_by_code(tmp_path):
    ws = _project(tmp_path)
    _accept(ws, "bind.fu", 0.3, None, conditions={"species": "human"})        # a second accepted fu, 2.8-fold apart
    _accept(ws, "elim.hepatic.CYP3A4.clspec", 0.5, "l/µmol/min", pksim={"value_pksim": 0.5, "unit_pksim": "l/µmol/min"})
    ready = assemble(ws, by="u")["readiness"].content
    assembly = next(c for c in ready["checks"] if c["check"] == "assembly")
    assert not ready["ready"]
    assert any(d.startswith("bind.fu: values more than 2-fold apart") and "never averaged" in d for d in assembly["detail"])
    assert any("choose the process type for elim.hepatic.CYP3A4" in d and "rCYP450_FirstOrder" in d for d in assembly["detail"])
    set_choice(ws, kind="process", key="elim.hepatic.CYP3A4", value="MetabolizationSpecific_FirstOrder",
               reason="OSP standard first-order specific clearance", by="u")
    assemble(ws, by="u")
    clspec = current_cpf(ws).get("elim.hepatic.CYP3A4.clspec")
    assert clspec.engine_binding.process == "MetabolizationSpecific_FirstOrder:CYP3A4"
    assert clspec.engine_binding.parameter == "CLspec/[Enzyme]"
    ok, why = inputs_ready(ws)
    assert not ok and "not ready" in why


def test_a_total_clearance_filed_under_total_cl_is_placed_on_liver_clearance(tmp_path):
    # parameter registry 1.1 (phase 4e, the owner's decision): elim.hepatic.total_cl is an alias of the id PK-Sim's
    # LiverClearance is bound to; before, it satisfied S0 while nothing placed it
    ws = _project(tmp_path)
    _accept(ws, "elim.hepatic.total_cl", 0.3, "l/h/kg")
    report = assemble(ws, by="u")["cpf"].content["assembly"]
    cpf = current_cpf(ws)
    assert cpf.get("elim.hepatic.total_cl") is None
    clearance = cpf.get("elim.hepatic.total.plasma_clearance")
    assert clearance.value == pytest.approx(5.0) and clearance.unit == "ml/min/kg"
    assert (clearance.engine_binding.process, clearance.engine_binding.parameter) == ("LiverClearance", "Plasma clearance")
    assert clearance.provenance.method == "InVivo"   # MS-01: a total clearance is clinical
    assert not [i for i in report["issues"] if "total" in i["target"]]


def test_an_ehc_fraction_is_set_on_the_individual_at_its_harvested_path(tmp_path):
    # registry 1.2 (the owner's decision, 2026-10-09; UNVERIFIED): MS-01 places it on the Individual, at the path the OSP
    # reference snapshots set (Organism|Liver|EHC continuous fraction); before, it was refused
    from pbpk_domain.cpf.build import individual_parameters

    ws = _project(tmp_path)
    _accept(ws, "elim.ehc_fraction", 0.5)
    report = assemble(ws, by="u")["cpf"].content["assembly"]
    record = current_cpf(ws).get("elim.ehc_fraction")
    assert record is not None and record.value == 0.5
    assert (record.engine_binding.building_block, record.engine_binding.parameter) == (
        "Individual", "Organism|Liver|EHC continuous fraction")
    assert individual_parameters(current_cpf(ws))["Organism|Liver|EHC continuous fraction"].value == 0.5
    assert not [i for i in report["issues"] if i["target"] == "elim.ehc_fraction"]


def test_the_data_rooms_proposals_keep_the_inputs_waiting_until_a_person_confirms_them(tmp_path):
    """The owner's D1 (plan 2026-11-26 §9, slice 5b): a study the Data room sent carries its population and meal template
    as proposals; readiness waits, the to-do opens Individuals, and a person's confirmation there clears it."""
    from modeler_project.dataset_register import datasets, set_study_facts
    from modeler_project.inputs import catalog_rows, todo

    ws = _project(tmp_path)
    ds = datasets(ws)[0]
    proposal = {"value": "Asian_Tanaka_1996", "label": "Asian (Tanaka 1996)", "why": "the study's subjects are Asian",
                "sources": ["synopsis.md · body, line 4"]}
    ws.commit(ArtifactKind.DATASET, ds.id, {**ws.latest(ArtifactKind.DATASET, ds.id).content, "proposed": {"population": proposal}},
              actor="u", reason="as the Data room sends it")
    ready = assemble(ws, by="u")["readiness"].content
    assert next(r for r in catalog_rows(ws) if r["dataset_id"] == ds.id)["proposed"] == {"population": proposal}
    failing = {c["check"]: c["detail"] for c in ready["checks"] if not c["ok"]}
    assert not ready["ready"] and failing["the Data room's proposals confirmed (D1)"] == [
        "doe-iv-250: confirm or change its population (proposed by the Data room)"]
    assert [(t["target"], t["tab"], t["dataset_id"]) for t in todo(ws) if t["kind"] == "proposal"] == [
        ("doe-iv-250", "individuals", ds.id)]
    with pytest.raises(ValueError, match="no meal to give a template"):
        set_study_facts(ws, ds.id, changes={}, meal_template="Meal: Standard (Human)", by="u")
    set_study_facts(ws, ds.id, changes={}, confirm=["population"], by="u")
    assert "proposed" not in ws.latest(ArtifactKind.DATASET, ds.id).content
    checks = {c["check"]: c["ok"] for c in assemble(ws, by="u")["readiness"].content["checks"]}
    assert checks["the Data room's proposals confirmed (D1)"]
    assert ws.history(ArtifactKind.DATASET, ds.id)[-1]["reason"] == "study facts set: population confirmed"


def test_demographics_are_never_defaulted_silently_and_a_multiple_dose_study_names_its_regimen(tmp_path):
    """D-29: a study without demographics waits until a person enters them or chooses the healthy adult default; an
    MD study without its number of doses and interval is not run as a single dose."""
    from modeler_project.dataset_register import datasets, set_study_facts
    from modeler_project.inputs import todo

    ws = _project(tmp_path)
    ds = datasets(ws)[0]
    set_study_facts(ws, ds.id, changes={"design": "MD"}, by="u")
    ws.commit(ArtifactKind.DATASET, ds.id, {**ws.latest(ArtifactKind.DATASET, ds.id).content, "demographics_choice": None},
              actor="u", reason="as an older dataset, with no choice")
    ready = assemble(ws, by="u")["readiness"].content
    failing = {c["check"]: c["detail"] for c in ready["checks"] if not c["ok"]}
    assert not ready["ready"] and failing["demographics stated (D-29)"] == [
        "doe-iv-250: give the demographics, or choose the healthy adult default"]
    assert failing["multiple-dose regimens"] == ["doe-iv-250: a multiple-dose study needs its number of doses and dosing interval"]
    assert {(t["kind"], t["target"], t["tab"], t["dataset_id"]) for t in todo(ws) if t["kind"] in ("demographics", "regimen")} == {
        ("demographics", "doe-iv-250", "individuals", ds.id), ("regimen", "doe-iv-250", "studies", ds.id)}   # where the fix goes
    with pytest.raises(ValueError, match="give the demographics"):
        set_study_facts(ws, ds.id, changes={}, demographics_choice="entered", by="u")
    set_study_facts(ws, ds.id, changes={"n_doses": 7, "dosing_interval_h": 24}, demographics_choice="healthy_adult_default",
                    by="u")
    assert assemble(ws, by="u")["readiness"].content["ready"]
    entered = set_study_facts(ws, ds.id, changes={"demographics": {"population": "European_ICRP_2002", "sex": "FEMALE",
                                                                   "age_years": 42}}, by="u")
    assert entered.demographics_choice == "entered" and entered.study["demographics"]["sex"] == "FEMALE"


@pytest.mark.req("T-25")
def test_readiness_refuses_an_empty_required_slot_until_it_has_a_how_filled_state(tmp_path):
    """T11: an oral project with no perm.intestinal is not ready, said in plain words; marked to be fitted (S2) it is."""
    from modeler_project.inputs import readiness
    from pbpk_domain.cpf.models import CPF, FitPolicy, ParameterRecord, Provenance, Scale

    ws = _project(tmp_path)
    assemble(ws, by="u")
    cpf = current_cpf(ws)
    rows = [{**r, "route": "oral", "formulation": "solution"} for r in ws.latest(ArtifactKind.STUDY_CATALOG, "main").content["studies"]]
    without = CPF(compound=cpf.compound, parameters=tuple(p for p in cpf.parameters if p.id != "perm.intestinal"))
    ready = readiness(without, rows, {"problems": []}, None)
    slots = next(c for c in ready["checks"] if c["check"] == "every required slot filled (slot-first decision 3)")
    assert not ready["ready"] and not slots["ok"]
    assert slots["detail"][0] == ("Specific intestinal permeability (transcellular): not given. Choose: literature, "
                                  "calculated, or to be fitted at S2")
    fitted = ParameterRecord(id="perm.intestinal", value=1e-5, unit="cm/min", status=ParameterStatus.FIXED,
                             provenance=Provenance(source_type="calculated", reference="PK-Sim"),
                             fit_policy=FitPolicy(stage=("S2",), lower=1e-7, upper=1e-2, scale=Scale.LOG))
    ready = readiness(CPF(compound=cpf.compound, parameters=(*without.parameters, fitted)), rows, {"problems": []}, None)
    slots = next(c for c in ready["checks"] if c["check"] == "every required slot filled (slot-first decision 3)")
    assert slots["ok"] and not any("permeability" in d for d in slots["detail"])
    assert any(d.startswith("listed, not blocking: ") and "pH 7" in d for d in slots["detail"])   # a builder default
