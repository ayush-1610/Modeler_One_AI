"""T-49: the P4 endpoints — assemble, structure choices, accept, and hand-over to the campaign path."""

from __future__ import annotations

import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from modeler_api import project_api
from modeler_api.auth import get_verifier
from modeler_api.main import app
from modeler_project import ArtifactKind, FileProjectStore, Workspace
from modeler_project.brief import empty_brief
from modeler_project.dataset_register import decide_dataset, propose_dataset
from modeler_project.datasets import ObservedDataset, Origin, Series, new_dataset_id
from modeler_project.evidence import EvidenceItem, EvidenceState, SourceRef, SourceType, new_id
from modeler_project.evidence_register import decide, propose
from modeler_project.requirements import derive
from modeler_storage.filestore import FileWriteStore

pytestmark = pytest.mark.req("T-49")
H = {"Authorization": "Bearer t"}


class FakeVerifier:
    def verify(self, token):
        return {"sub": "u1", "name": "Dev User", "tenant_id": "t1", "realm_access": {"roles": ["modeler-curator"]},
                "projects": ["*"], "acr": "loa2", "auth_time": int(time.time())}


@pytest.fixture
def setup(tmp_path, api_settings):
    store = FileProjectStore(tmp_path / "projects")
    read_root = tmp_path / "read-root"
    api_settings(read_root=str(read_root), execution_backend="local")
    app.dependency_overrides[get_verifier] = lambda: FakeVerifier()
    app.dependency_overrides[project_api.get_project_store] = lambda: store
    FileWriteStore(str(read_root)).put_project("t1", {"id": "p1", "name": "P1", "compounds": ["Renaldrug"], "openQuestions": 0,
                                                       "risk": "medium", "questions": [], "pipeline": True})
    ws = Workspace(store, "t1", "p1")
    brief = empty_brief("Renaldrug", by="u1")
    b = ws.commit(ArtifactKind.BRIEF, "main", brief.to_content(), actor="u1", reason="start")
    ws.commit(ArtifactKind.REQUIREMENTS, "main", derive(brief).to_content(), derived_from=[b.ref], actor="u1", reason="derived")
    source = SourceRef(title="FDA review", year=2019, locator="Table 2")
    for target, value, unit, conditions in (("phys.mw", 225.2, "g/mol", {}), ("phys.logp", -1.56, None, {"type": "logP"}),
                                            ("bind.fu", 0.85, None, {}), ("phys.solubility.ref", 1.3, "mg/ml", {}),
                                            ("phys.pka", 2.3, None, {"type": "base"}), ("elim.renal.gfr_fraction", 1.0, None, {}),
                                            ("elim.hepatic.CYP3A4.clspec", 0.01, "l/µmol/min", {})):
        item = propose(ws, EvidenceItem(id=new_id(), target=target, value=value, unit=unit, conditions=conditions, source=source,
                                        source_type=SourceType.REGULATORY_REVIEW, quote=f"{target} {value}"), actor="u1")
        extra = {"value_pksim": value, "unit_pksim": unit} if target.endswith("clspec") else {}
        decide(ws, item.id, state=EvidenceState.ACCEPTED, reason="checked", by="u1", **extra)
    ds = ObservedDataset(id=new_dataset_id(), kind="profile", origin=Origin.CLIENT, provider="CLIENT", time_unit="h", unit="µmol/l",
                         demographics_choice="healthy_adult_default",
                         study={"study_id": "cl-iv", "n": 12, "route": "iv_infusion", "dose_mg": 250, "infusion_time_min": 60,
                                "formulation": "solution", "food_state": "fasted", "n_timepoints": 5},
                         series=(Series(times=(0.5, 1, 2, 4, 8), values=(20.0, 35.0, 21.0, 9.0, 2.0), n=12),))
    propose_dataset(ws, ds, actor="u1")
    decide_dataset(ws, ds.id, state=EvidenceState.ACCEPTED, reason="client report", by="u1")
    yield TestClient(app), ws, read_root
    app.dependency_overrides.clear()


def test_inputs_are_assembled_and_chosen_and_the_plan_reads_them_once_ready(setup):
    c, _ws, _read_root = setup
    view = c.post("/api/v1/projects/p1/inputs:assemble", headers=H).json()["data"]
    assert view["readiness"]["content"]["ready"] is False
    clspec = next(r for r in view["records"] if r["id"] == "elim.hepatic.CYP3A4.clspec")
    assert set(clspec["candidates"]) == {"MetabolizationSpecific_FirstOrder", "rCYP450_FirstOrder"} and clspec["block"] == "compound"
    bad = c.put("/api/v1/projects/p1/inputs/choices", headers=H,
                json={"kind": "process", "key": "elim.hepatic.CYP3A4", "value": "Made_Up", "reason": "x"})
    assert bad.status_code == 422 and "not a harvested process" in bad.json()["detail"]
    # CYP3A4 needs an expression profile from the library: readiness says so if it is missing, otherwise it is ready
    view = c.put("/api/v1/projects/p1/inputs/choices", headers=H,
                 json={"kind": "process", "key": "elim.hepatic.CYP3A4", "value": "MetabolizationSpecific_FirstOrder",
                       "reason": "first-order specific clearance, as the OSP models write it"}).json()["data"]
    failing = [ch for ch in view["readiness"]["content"]["checks"] if not ch["ok"]]
    assert view["readiness"]["content"]["ready"], failing
    assert "published" not in view
    # R5: nothing is accepted or handed over by hand; the plan reads the ready inputs, the signature stages the campaign's
    for retired in ("inputs:accept", "inputs:publish", "evidence:approve", "client-data:approve"):
        assert c.post(f"/api/v1/projects/p1/{retired}", headers=H, json={}).status_code == 404, retired
    plan = c.get("/api/v1/projects/p1/plan", headers=H)
    assert plan.status_code == 200, plan.text


def test_a_process_type_can_be_chosen_before_the_first_assembly(setup):
    c, _ws, _root = setup
    chosen = c.put("/api/v1/projects/p1/inputs/choices", headers=H,
                   json={"kind": "process", "key": "elim.hepatic.CYP3A4", "value": "MetabolizationSpecific_FirstOrder",
                         "reason": "first-order specific clearance, decided before assembling"})
    assert chosen.status_code == 200, chosen.text
    clspec = next(r for r in chosen.json()["data"]["records"] if r["id"] == "elim.hepatic.CYP3A4.clspec")
    assert clspec["engine_binding"]["process"] == "MetabolizationSpecific_FirstOrder:CYP3A4"


def test_open_items_are_listed_and_settled_from_the_page(setup):
    c, ws, _read_root = setup
    source = SourceRef(title="Second review", year=2020, locator="Table 4")
    extra = []
    for target, value in (("bind.fu", 0.30), ("elim", 0.5)):          # fu 0.30 against the review's 0.85: beyond 2-fold
        item = propose(ws, EvidenceItem(id=new_id(), target=target, value=value, source=source, quote=f"{target} {value}",
                                        source_type=SourceType.REGULATORY_REVIEW), actor="u1")
        decide(ws, item.id, state=EvidenceState.ACCEPTED, reason="checked", by="u1", value_pksim=value)
        extra.append(item.id)
    view = c.post("/api/v1/projects/p1/inputs:assemble", headers=H).json()["data"]
    todo = {(t["kind"], t["target"]): t for t in view["todo"]}
    conflict = todo[("conflict", "bind.fu")]
    assert len(conflict["items"]) == 2 and {i["source"]["title"] for i in conflict["items"]} == {"FDA review", "Second review"}
    assert todo[("correct", "elim")]["items"][0]["id"] == extra[1]
    kept = next(i["id"] for i in conflict["items"] if i["value"] == 0.85)
    chosen = c.post(f"/api/v1/projects/p1/evidence/{kept}:choose", headers=H, json={"reason": "the review's own value"})
    assert chosen.status_code == 200 and chosen.json()["data"]["rejected"] == [extra[0]]
    refused = c.post(f"/api/v1/projects/p1/evidence/{extra[1]}:correct", headers=H, json={"target": "elim.bile", "reason": "x"})
    assert refused.status_code == 422 and "no harvested PK-Sim process" in refused.json()["detail"]
    fixed = c.post(f"/api/v1/projects/p1/evidence/{extra[1]}:correct", headers=H,
                   json={"target": "elim.renal.gfr_fraction", "reason": "renal route"}).json()["data"]["corrected"]
    assert fixed["state"] == "PROPOSED" and fixed["target"] == "elim.renal.gfr_fraction"
    view = c.post("/api/v1/projects/p1/inputs:assemble", headers=H).json()["data"]
    assert not [t for t in view["todo"] if t["kind"] in ("conflict", "correct")]
    missing = c.post("/api/v1/projects/p1/inputs:propose-identity", headers=H)
    assert missing.status_code == 409 and "PubChem record" in missing.json()["detail"]


def test_the_molecular_weight_is_proposed_from_the_briefs_pubchem_record(setup):
    # phase 6d: no test reached inputs:propose-identity's answer (the conftest guard checks each answer)
    from modeler_project.brief import Citation, FieldStatus, ProjectBrief
    from modeler_project.brief_ops import agent_set
    from modeler_project.documents import DocumentLibrary

    c, ws, _ = setup
    record = DocumentLibrary(ws).add_text('{"CID": 123, "MolecularWeight": "225.2"}', "pubchem-renaldrug.txt",
                                          role="retrieved_record", by="system")
    latest = ws.latest(ArtifactKind.BRIEF, "main")
    brief = agent_set(ProjectBrief.from_content(latest.content), "drug.pubchem_cid", value=123, unit=None,
                      citations=(Citation(doc_sha256=record.content["sha256"], page=1, quote='"CID": 123'),),
                      status=FieldStatus.RETRIEVED, confidence="A", by="system")
    ws.commit(ArtifactKind.BRIEF, "main", brief.to_content(), derived_from=latest.derived_from, actor="system",
              reason="identity resolved")
    proposed = c.post("/api/v1/projects/p1/inputs:propose-identity", headers=H)
    assert proposed.status_code == 201, proposed.text
    data = proposed.json()["data"]
    assert data["evidence"] and data["todo"] is not None


def test_a_studys_facts_are_set_with_no_reason_and_the_default_individual_is_explicit(setup):
    """D-27 and D-29: the multiple-dose regimen and the demographics are set in place; the healthy adult default is a
    person's explicit choice, never applied silently."""
    c, ws, _read_root = setup
    ds = next(d for d in c.get("/api/v1/projects/p1/evidence", headers=H).json()["data"]["datasets"])
    url = f"/api/v1/projects/p1/datasets/{ds['id']}:study"
    assert c.post(url, headers=H, json={}).status_code == 422
    regimen = c.post(url, headers=H, json={"changes": {"design": "MD", "n_doses": 7, "dosing_interval_h": 24}})
    assert regimen.status_code == 200, regimen.text
    assert regimen.json()["data"]["study"]["n_doses"] == 7
    entered = c.post(url, headers=H, json={"changes": {"demographics": {"population": "Japanese_Population", "sex": "FEMALE",
                                                                         "age_years": 35}}}).json()["data"]
    assert entered["demographics_choice"] == "entered" and entered["study"]["demographics"]["sex"] == "FEMALE"
    back = c.post(url, headers=H, json={"demographics_choice": "healthy_adult_default"}).json()["data"]
    assert back["demographics_choice"] == "healthy_adult_default" and "demographics" not in back["study"]
    refused = c.post(url, headers=H, json={"changes": {"study_id": "other"}})
    assert refused.status_code == 422 and "study id" in refused.json()["detail"]
    # the Data room's proposals (D1; plan 2026-11-26 §9, slice 5b): confirmed as they are, by name only
    ws.commit(ArtifactKind.DATASET, ds["id"], {**ws.latest(ArtifactKind.DATASET, ds["id"]).content,
                                                "proposed": {"sex": {"value": "MALE", "label": "male", "why": "", "sources": []}}},
               actor="u", reason="as the Data room sends it")
    assert c.post(url, headers=H, json={"confirm": ["dose"]}).status_code == 422
    assert c.post(url, headers=H, json={"meal_template": "Meal: Standard (Human)"}).status_code == 422   # it has no meal
    confirmed = c.post(url, headers=H, json={"confirm": ["sex"]})
    assert confirmed.status_code == 200 and "proposed" not in confirmed.json()["data"]


def test_the_inputs_assemble_after_each_change_and_the_plan_reads_them_without_an_acceptance(setup):
    """Redesign §3.2 and D-27: the CPF is assembled after every change, not on a button, and the plan reads ready,
    current inputs; the inputs need no acceptance."""
    c, ws, _read_root = setup
    assert ws.latest(ArtifactKind.READINESS, "main") is None
    refused = c.get("/api/v1/projects/p1/plan", headers=H)
    assert refused.status_code == 409 and "not assembled yet" in refused.json()["detail"]
    ds = next(d for d in c.get("/api/v1/projects/p1/evidence", headers=H).json()["data"]["datasets"])
    assert c.post(f"/api/v1/projects/p1/datasets/{ds['id']}:study", headers=H, json={"changes": {"n": 14}}).status_code == 200
    assert ws.latest(ArtifactKind.READINESS, "main") is not None                      # assembled by the change itself
    waiting = c.get("/api/v1/projects/p1/plan", headers=H)
    assert waiting.status_code == 409 and "not ready: assembly" in waiting.json()["detail"]
    c.put("/api/v1/projects/p1/inputs/choices", headers=H, json={"kind": "process", "key": "elim.hepatic.CYP3A4",
                                                                "value": "MetabolizationSpecific_FirstOrder", "reason": "x"})
    plan = c.get("/api/v1/projects/p1/plan", headers=H)
    assert plan.status_code == 200, plan.text                                          # nothing accepted


def test_a_formulations_release_model_is_answered_on_inputs(setup):
    """The owner's D1 (plan 2026-11-26 §8): the Data room's release-model proposal is listed on the Inputs page; a person
    confirms it, holds the formulation for particle dissolution with a reason, or takes the Weibull fit again."""
    from modeler_project.evidence import EvidenceItem, EvidenceState, SourceType
    from modeler_project.evidence_register import decide, propose

    c, ws, _read_root = setup
    url = "/api/v1/projects/p1/formulations/Tab_100_mg:release-model"
    assert c.post(url, headers=H, json={"model": "weibull"}).status_code == 422          # nothing waits yet
    proposal = {"release_model": {"value": "weibull", "label": "Weibull fitted to the profile as measured",
                                  "why": "the highest mean is 87 % at 60 min", "sources": ["diss.csv · sheet:diss"],
                                  "other": {"value": "particles", "label": "Particle dissolution", "detail": "needs d50"}}}
    propose(ws, EvidenceItem(id="ev-dr0release", target="form.Tab_100_mg.type", value="Weibull",
                             source_type=SourceType.CLIENT_FILE, proposed=proposal), actor="u")
    decide(ws, "ev-dr0release", state=EvidenceState.ACCEPTED, reason="sent from the Data room", by="u")
    listed = c.get("/api/v1/projects/p1/inputs", headers=H).json()["data"]["release_models"]
    assert [(r["formulation"], r["state"], r["other"]["value"]) for r in listed] == [("Tab_100_mg", "proposed", "particles")]
    assert c.post(url, headers=H, json={"model": "particles"}).status_code == 422          # a hold needs its reason
    held = c.post(url, headers=H, json={"model": "particles", "reason": "the plateau is the solubility limit"})
    assert held.status_code == 200, held.text
    assert [(r["state"], r["reason"]) for r in held.json()["data"]["release_models"]] == [
        ("held", "the plateau is the solubility limit")]
    taken = c.post(url, headers=H, json={"model": "weibull", "reason": "no particle size given"})
    assert taken.status_code == 200 and taken.json()["data"]["release_models"] == []


def test_a_held_formulations_particle_inputs_are_posted_all_or_none(setup):
    """Registry 1.3: a held formulation's radius and layer thickness, with their source, converted and accepted; a unit
    that does not convert keeps none of them."""
    from modeler_project.evidence import EvidenceItem, EvidenceState, SourceType
    from modeler_project.evidence_register import decide, items, propose

    c, ws, _read_root = setup
    propose(ws, EvidenceItem(id="ev-dr0kind", target="form.Tab_100_mg.type", value="Weibull", source_type=SourceType.CLIENT_FILE,
                             proposed={"release_model": {"value": "weibull", "label": "Weibull", "other": None}}), actor="u")
    decide(ws, "ev-dr0kind", state=EvidenceState.ACCEPTED, reason="sent", by="u")
    url = "/api/v1/projects/p1/formulations/Tab_100_mg"
    body = {"radius": {"value": 25, "unit": "µm"}, "thickness": {"value": 30, "unit": "µm"}, "source_type": "PUBLICATION",
            "title": "Particle size report", "quote": "d50 50 µm"}
    assert c.post(f"{url}:particles", headers=H, json=body).status_code == 422          # not held yet
    assert c.post(f"{url}:release-model", headers=H, json={"model": "particles", "reason": "solubility-limited"}).status_code == 200
    bad = c.post(f"{url}:particles", headers=H, json={**body, "thickness": {"value": 30, "unit": "min"}})
    assert bad.status_code == 422 and not [e for e in items(ws) if ".particles." in e.target and e.state is EvidenceState.ACCEPTED]
    done = c.post(f"{url}:particles", headers=H, json=body)
    assert done.status_code == 200, done.text
    assert done.json()["data"]["release_models"] == []
    kept = {e.target: e for e in items(ws) if e.target.startswith("form.Tab_100_mg.") and e.state is EvidenceState.ACCEPTED}
    assert kept["form.Tab_100_mg.type"].value == "Particles"
    assert (kept["form.Tab_100_mg.particles.thickness"].value_pksim, kept["form.Tab_100_mg.particles.thickness"].unit_pksim) \
        == (0.03, "mm")


ENGINE_OUTPUT = (Path(__file__).resolve().parents[2] / "orchestrator" / "tests" / "fixtures" / "engine"
                 / "read-parameters-2026-12-08")


def _campaign(read_root, campaign_id: str, values: dict, engine: str) -> None:
    """A campaign record of project p1 holding the values a round read back (the runner's `engineValues`)."""
    FileWriteStore(str(read_root)).upsert_campaign("t1", {
        "id": campaign_id, "project": "p1", "compound": "Renaldrug", "question": "q", "modelRisk": "medium",
        "budgetSeconds": 3600, "elapsedSeconds": 60, "currentStage": "S1", "status": "RUNNING", "stages": [],
        "engineValues": {cpf_id: {**v, "stage": "S1", "round": 1, "engine": engine} for cpf_id, v in values.items()}})


@pytest.mark.req("T-13")
def test_the_calculated_permeability_shows_pk_sims_number_and_the_ms01_check(setup):
    """T34 (T3-S17): the row of a permeability PK-Sim calculates says "not yet run" before a simulation, then carries the
    number the engine read back from the model PK-Sim built (recorded on PK-Sim 12.3.173, 2026-12-08), with MS-01 §2.2's
    default bounds; a software fixture's number is marked as such. Nothing is computed here."""
    from modeler_contracts.runs import EngineManifest, OutputFile
    from modeler_orchestrator.campaign_activities import read_back_values

    c, _ws, read_root = setup
    row = lambda view: next(r for r in view["compound"] if r["id"] == "perm.intestinal")
    before = row(c.post("/api/v1/projects/p1/inputs:assemble", headers=H).json()["data"])
    assert (before["status"], before["value"], before["calculated"]) == ("DERIVED", None, None)

    out = ENGINE_OUTPUT / "calculated.parameters.json"
    manifest = EngineManifest(job_id="j", status="SUCCEEDED", engine_id="pksim", image_digest="", started_at="", finished_at="",
                              inputs={}, outputs=[OutputFile(name="parameters.json", uri=out.as_uri(), sha256="", size_bytes=0)],
                              warnings=[], engine_info={}, stderr_tail="")
    # the basis it was calculated from is the project's own lipophilicity and molecular weight
    asked = [{"cpf_id": "perm.intestinal", "path": "Example-A|Specific intestinal permeability (transcellular)", "unit": "cm/min",
              "basis": {"phys.logp": -1.56, "phys.mw": 225.2}}]
    _campaign(read_root, "c-1", read_back_values(manifest, asked), "pksim")
    shown = row(c.get("/api/v1/projects/p1/inputs", headers=H).json()["data"])["calculated"]
    assert shown["value"] == 0.000175358461086914 and shown["unit"] == "cm/min"
    assert shown["simulations"] == {"IV": 0.000175358461086914, "PO": 0.000175358461086914}
    assert (shown["lower"], shown["upper"], shown["within"]) == (1e-7, 1e-2, True)
    assert (shown["campaign_id"], shown["stage"], shown["round"], shown["engine"]) == ("c-1", "S1", 1, "pksim")
    assert (shown["changed_since"], shown["not_checked"]) == ([], None)

    # calculated from another lipophilicity than the project's now: said, so the number is not taken for today's model
    stale = read_back_values(manifest, [{**asked[0], "basis": {"phys.logp": 2.3, "phys.mw": 225.2}}])
    _campaign(read_root, "c-1", stale, "pksim")
    assert row(c.get("/api/v1/projects/p1/inputs", headers=H).json()["data"])["calculated"]["changed_since"] == ["phys.logp"]

    # a later campaign on a software fixture: its number is no PK-Sim value, and is marked so
    _campaign(read_root, "c-2", {"perm.intestinal": {"value": 0.05, "unit": "cm/min", "simulations": {"PO": 0.05}}},
              "software-fixture")
    later = row(c.get("/api/v1/projects/p1/inputs", headers=H).json()["data"])["calculated"]
    assert (later["campaign_id"], later["engine"], later["within"]) == ("c-2", "software-fixture", False)
