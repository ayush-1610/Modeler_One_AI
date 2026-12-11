"""T-50: the P5 endpoints — default plan, drops with reasons, validator gate, A5 proposals, sign, campaign inputs."""

from __future__ import annotations

import json
import time
from pathlib import Path
from urllib.parse import unquote, urlparse

import pytest
from fastapi.testclient import TestClient

from modeler_api import project_api
from modeler_api.auth import get_verifier
from modeler_api.main import app
from modeler_project import ArtifactKind, FileProjectStore, Workspace
from modeler_project.brief import FieldStatus, empty_brief
from modeler_project.brief_ops import edit_field
from modeler_project.dataset_register import decide_dataset, propose_dataset
from modeler_project.datasets import ObservedDataset, Origin, Series, new_dataset_id
from modeler_project.evidence import EvidenceItem, EvidenceState, SourceRef, SourceType, new_id
from modeler_project.evidence_register import decide, propose
from modeler_project.inputs import assemble
from modeler_project.requirements import derive
from modeler_storage.filestore import FileReadStore, FileWriteStore

pytestmark = pytest.mark.req("T-50")
H = {"Authorization": "Bearer t"}
ROLES = {"value": ["modeler-curator", "modeler-reviewer"]}


def map_doc_sha(doc: dict) -> str:
    from pbpk_domain.campaign.map import MapDocument

    return MapDocument.model_validate(doc).content_sha256()


class FakeVerifier:
    def verify(self, token):
        return {"sub": "u1", "name": "Dr MIDD Lead", "tenant_id": "t1", "realm_access": {"roles": ROLES["value"]},
                "projects": ["*"], "acr": "loa2", "auth_time": int(time.time())}


def _dataset(ws, sid, route, dose, food="fasted", **extra):
    ds = ObservedDataset(id=new_dataset_id(), kind="profile", demographics_choice="healthy_adult_default", origin=Origin.LITERATURE, time_unit="h", unit="µmol/l",
                         study={"study_id": sid, "n": 12, "route": route, "dose_mg": dose, "formulation": "solution",
                                "food_state": food, "n_timepoints": 5, **({"infusion_time_min": 60} if route == "iv_infusion" else {}),
                                **extra},
                         series=(Series(times=(0.5, 1, 2, 4, 8), values=(20.0, 35.0, 21.0, 9.0, 2.0), n=12),))
    propose_dataset(ws, ds, actor="u1")
    decide_dataset(ws, ds.id, state=EvidenceState.ACCEPTED, reason="checked", by="u1")


@pytest.fixture
def setup(tmp_path, monkeypatch, api_settings):
    store = FileProjectStore(tmp_path / "projects")
    read_root = tmp_path / "read-root"
    api_settings(read_root=str(read_root), execution_backend="local")
    monkeypatch.delenv("MODELER_LLM_PROVIDER", raising=False)
    ROLES["value"] = ["modeler-curator", "modeler-reviewer"]
    app.dependency_overrides[get_verifier] = lambda: FakeVerifier()
    app.dependency_overrides[project_api.get_project_store] = lambda: store
    FileWriteStore(str(read_root)).put_project("t1", {"id": "p1", "name": "P1", "compounds": ["Renaldrug"], "openQuestions": 0,
                                                       "risk": "medium", "questions": [], "pipeline": True})
    ws = Workspace(store, "t1", "p1")
    # the person's ICH M15 tier (never assumed: a plan without one cannot be signed)
    brief = edit_field(empty_brief("Renaldrug", by="u1"), "acceptance.tier", value="medium", status=FieldStatus.EDITED,
                       note="influence medium, consequence medium", by="u1")
    b = ws.commit(ArtifactKind.BRIEF, "main", brief.to_content(), actor="u1", reason="start")
    ws.commit(ArtifactKind.REQUIREMENTS, "main", derive(brief).to_content(), derived_from=[b.ref], actor="u1", reason="derived")
    for target, value, conditions in (("phys.mw", 225.2, {}), ("phys.logp", -1.56, {}), ("bind.fu", 0.85, {}),
                                      ("phys.solubility.ref", 1.3, {}), ("phys.pka", 2.3, {"type": "base"}),
                                      ("elim.renal.gfr_fraction", 1.0, {})):
        unit = {"phys.mw": "g/mol", "phys.solubility.ref": "mg/ml"}.get(target)
        item = propose(ws, EvidenceItem(id=new_id(), target=target, value=value, unit=unit, conditions=conditions,
                                        source=SourceRef(title="review"), source_type=SourceType.REGULATORY_REVIEW,
                                        quote=f"{target} {value}"), actor="u1")
        decide(ws, item.id, state=EvidenceState.ACCEPTED, reason="checked", by="u1")
    for sid, route, dose in (("iv-250", "iv_infusion", 250), ("iv-500", "iv_infusion", 500), ("po-10", "oral", 10),
                             ("po-50", "oral", 50), ("po-100", "oral", 100)):
        _dataset(ws, sid, route, dose)
    _dataset(ws, "ddi-itra", "oral", 50, co_medication="itraconazole")
    assemble(ws, by="u1")                     # ready inputs are what the plan reads; nothing is accepted (D-27)
    yield TestClient(app), ws, read_root
    app.dependency_overrides.clear()


@pytest.mark.req("T-47")
def test_the_plan_shows_its_agent_off_when_the_company_allows_none_of_its_models(setup, monkeypatch):
    """The audit, 2026-11-28 (LLM-05; P21): the plan's page read A5 without the project, so an in-house-only company (or
    one with no record, as here) saw it on, and Draft then answered 409. It reads A5 with the company's record now."""
    from modeler_api import agent_jobs

    class _Groq:
        provider, model = "groq", "openai/gpt-oss-120b"

    c, _ws, _root = setup
    monkeypatch.setattr(agent_jobs, "chat_model", lambda agent=None: (_Groq(), None))
    agents = c.get("/api/v1/projects/p1/plan", headers=H).json()["data"]["agents"]
    assert agents["enabled"] is False and "may not be sent to GroqCloud" in agents["problem"]


def test_the_plan_is_ms01_by_default_and_a_rule_breaking_drop_blocks_the_signature(setup):
    c, ws, _root = setup
    view = c.get("/api/v1/projects/p1/plan", headers=H).json()["data"]
    roles = {s["study_id"]: s["role"] for s in view["overall_data"]["studies"]}
    assert roles["iv-250"] == "S1" and roles["ddi-itra"] == "SUPPORTIVE" and view["diff"] == []
    assert view["d1"]["pathways"][0]["process"] == "GlomerularFiltration" and view["d1"]["informed_by"] == ["iv-250"]
    assert view["d2"]["lanes"][0]["name"] == "solution"
    no_reason = c.put("/api/v1/projects/p1/plan/placements/ddi-itra", headers=H, json={"role": "S2", "reason": ""})
    assert no_reason.status_code == 422
    bad = c.put("/api/v1/projects/p1/plan/placements/ddi-itra", headers=H,
                json={"role": "S2", "reason": "more oral data"}).json()["data"]
    error = next(v for v in bad["violations"] if v["target"] == "ddi-itra")
    assert error["severity"] == "error" and error["rule"] == "rule-4" and bad["blocking"] >= 1
    assert bad["diff"][0] == {"kind": "role", "target": "ddi-itra", "from": "SUPPORTIVE", "to": "S2", "by": "u1",
                              "reason": "more oral data", "status": "APPLIED"}
    refused = c.post("/api/v1/projects/p1/plan:sign", headers=H, json={})
    assert refused.status_code == 409 and "open rule violations" in refused.json()["detail"]
    # "Back to the MS-01 default" says first what it would change (the console redesign's slice 5): its dry run saves
    # nothing; the study's move leaves the diff and the rule it broke with it
    dry = c.post("/api/v1/projects/p1/plan/placements/ddi-itra:unlock?dry_run=true", headers=H).json()["data"]
    assert set(dry) == {"violations", "diff", "deviation"} and dry["deviation"] is False
    assert not any(v["target"] == "ddi-itra" for v in dry["violations"]) and not any(d["target"] == "ddi-itra" for d in dry["diff"])
    assert ws.latest(ArtifactKind.MODEL_PLAN, "main").version == 2
    back = c.post("/api/v1/projects/p1/plan/placements/ddi-itra:unlock", headers=H).json()["data"]
    assert not any(v["target"] == "ddi-itra" for v in back["violations"])
    assert ws.latest(ArtifactKind.MODEL_PLAN, "main").version == 3


def test_a5_explains_and_proposes_and_only_a_person_applies(setup):
    from modeler_agents.llm import ChatResult, ToolCall
    from modeler_api.plan_api import run_planning_job

    c, ws, _root = setup
    c.put("/api/v1/projects/p1/plan/placements/po-50", headers=H, json={"role": "S5", "reason": "mid dose for validation"})

    class Scripted:
        provider, model = "test", "s"

        def __init__(self):
            self.turn = 0

        def complete(self, messages, tools):
            self.turn += 1
            calls = () if self.turn > 1 else (
                ToolCall(id="0", name="get_plan", arguments={}),
                ToolCall(id="1", name="explain", arguments={"target": "iv-250", "rationale": "the IV study trains S1"}),
                ToolCall(id="2", name="propose_role", arguments={"study_id": "po-50", "role": "S2", "reason": "x"}),
                ToolCall(id="3", name="propose_role", arguments={"study_id": "ddi-itra", "role": "S2", "reason": "y"}),
                ToolCall(id="4", name="propose_fit", arguments={"parameter": "elim.renal.gfr_fraction", "stages": ["S1"],
                                                                "lower": 0.1, "upper": 10, "scale": "log",
                                                                "reason": "GFR fraction is uncertain in this population"}))
            return ChatResult(content="" if calls else "done", tool_calls=calls, finish_reason="", usage={}, model="s")

    result = run_planning_job(ws.store, "t1", "p1", model=Scripted())
    assert result["explained"] == 1 and result["proposed"] == ["fit elim.renal.gfr_fraction"]
    assert set(result["refused"]) == {"po-50 → S2", "ddi-itra → S2"}   # a person's choice; a rule-4 break
    view = c.get("/api/v1/projects/p1/plan", headers=H).json()["data"]
    pending = [d for d in view["diff"] if d["status"] == "PENDING"]
    assert len(pending) == 1 and pending[0]["reason"] == "GFR fraction is uncertain in this population"
    assert next(s for s in view["overall_data"]["studies"] if s["study_id"] == "iv-250")["rationale"] == "the IV study trains S1"
    decided = c.post(f"/api/v1/projects/p1/plan/proposals/{pending[0]['proposal']}:decide", headers=H,
                     json={"accept": True, "reason": "agreed: one renal parameter free in S1"}).json()["data"]
    assert decided["plan"]["fits"]["elim.renal.gfr_fraction"]["userLocked"] is True


def test_approve_and_sign_generates_the_map_signs_it_and_stages_the_campaign(setup):
    c, ws, _root = setup
    view = c.get("/api/v1/projects/p1/plan", headers=H).json()["data"]
    for v in [v for v in view["violations"] if v["severity"] == "warning" and not v["acknowledged"]]:
        c.post(f"/api/v1/projects/p1/plan/violations/{v['id']}:acknowledge", headers=H, json={"reason": "accepted limitation"})
    ROLES["value"] = ["modeler-curator"]
    assert c.post("/api/v1/projects/p1/plan:sign", headers=H, json={}).status_code == 403   # the MIDD lead signs (D-07)
    ROLES["value"] = ["modeler-curator", "modeler-reviewer"]
    signed = c.post("/api/v1/projects/p1/plan:sign", headers=H, json={"note": "plan reviewed"})
    assert signed.status_code == 200, signed.text
    data = signed.json()["data"]
    assert data["signature"]["signature_id"] and data["map"]["status"] == "APPROVED"
    campaign = data["map"]["campaign"]
    map_doc = json.loads(Path(unquote(urlparse(campaign["map_uri"]).path)).read_text())
    assert map_doc["status"] == "SIGNED" and map_doc["signature"]["printed_name"] == "Dr MIDD Lead"
    observed = json.loads(Path(unquote(urlparse(campaign["observed_uri"]).path)).read_text())
    assert observed["iv-250"]["origin"] == "LITERATURE"
    from pbpk_domain.campaign.map import MapDocument, cpf_differences
    from pbpk_domain.cpf import CPF

    staged = CPF.model_validate_json(Path(unquote(urlparse(campaign["cpf_uri"]).path)).read_text())
    assert cpf_differences(MapDocument.model_validate(map_doc), staged) == []   # D-36: a pilot starts on the staged pair
    # PI-2b: each value's source grade, as the review showed it, is signed with the parameter table
    grades = {r["id"]: r["grade"] for r in c.get("/api/v1/projects/p1/plan/review", headers=H).json()["data"]["rows"]}
    signed_grades = {p["id"]: p.get("grade") for p in map_doc["cpf_parameters"]}
    assert signed_grades["phys.logp"] and signed_grades["phys.logp"] == grades["phys.logp"]
    assert all(signed_grades[pid] == grade for pid, grade in grades.items() if pid in signed_grades)
    steps = {s["step"]: s["state"] for s in c.get("/api/v1/projects/p1/steps", headers=H).json()["data"]["steps"]}
    assert steps["review"] == "done"                                             # the signed MAP closes Review & sign
    # D-14: after the signature a change is a MAP deviation, pending until the MIDD lead signs it
    after = c.put("/api/v1/projects/p1/plan/placements/po-10", headers=H, json={"role": "S5", "reason": "late change"})
    assert after.status_code == 200, after.text
    view = after.json()["data"]
    assert view["signed"] and view["deviations_pending"] == 1
    (dev,) = view["deviations"]
    assert (dev["kind"], dev["target"], dev["change"], dev["against_map"], dev["signature_id"]) == (
        "role", "po-10", "placed in S5", 1, None)
    assert c.put("/api/v1/projects/p1/plan/layout", headers=H, json={"layout": {"S1": {"x": 1, "y": 2}}}).json()[
        "data"]["deviations_pending"] == 1                                   # the layout is a view, never a deviation
    resigned = c.post("/api/v1/projects/p1/plan:sign", headers=H, json={"note": "deviation reviewed"})
    assert resigned.status_code == 200, resigned.text
    data = resigned.json()["data"]
    assert data["deviations_pending"] == 0 and data["deviations"][0]["signed_map"] == 2
    assert data["map"]["map_version"] == 2 and data["map"]["supersedes"] == map_doc_sha(map_doc)
    v2 = json.loads(Path(unquote(urlparse(data["map"]["campaign"]["map_uri"]).path)).read_text())
    assert v2["status"] == "SIGNED" and any("Deviation from MAP v1 (role, po-10)" in r for r in v2["split_rationale"])
    assert c.post("/api/v1/projects/p1/plan:sign", headers=H, json={}).status_code == 409    # nothing new to sign
    # phase 6e: MAP/main is written and read through modeler_project.map_artifact; its stored content keeps the keys the
    # router wrote before and reads back byte for byte (the audit chain hashes content)
    from modeler_project.map_artifact import MapArtifact

    versions = ws.versions(ArtifactKind.MAP, "main")
    assert [v.version for v in versions] == [1, 2]
    for stored in versions:
        assert set(stored.content) == {"map", "map_sha256", "signature", "campaign"}
        assert MapArtifact.from_content(stored.content).to_content() == stored.content


@pytest.mark.req("F-402")
@pytest.mark.req("T-50")
def test_external_values_are_blinded_until_the_map_is_signed(setup):
    """D-15: with blinding on, an external study's values are left out of every view (its metadata stays) until the
    MAP is signed; a curator reveals one dataset for a check with a reason on the audit chain."""
    c, _ws, _root = setup
    state = c.get("/api/v1/projects/p1/blinding", headers=H).json()["data"]
    assert state["on"] is False and "default" in state["source"]                 # medium risk: off by default
    ROLES["value"] = ["modeler-curator"]
    assert c.put("/api/v1/projects/p1/blinding", headers=H, json={"on": True, "reason": "r"}).status_code == 403
    ROLES["value"] = ["modeler-curator", "modeler-reviewer"]
    on = c.put("/api/v1/projects/p1/blinding", headers=H, json={"on": True, "reason": "ICH M15 §4.1 for this project"})
    assert on.status_code == 200 and on.json()["data"]["on"] is True
    c.get("/api/v1/projects/p1/plan", headers=H)                                  # the plan places the external studies
    blinded = c.get("/api/v1/projects/p1/blinding", headers=H).json()["data"]["blinded"]
    assert blinded and "iv-250" not in blinded
    sid = blinded[0]

    evidence = c.get("/api/v1/projects/p1/evidence", headers=H).json()["data"]
    hidden = next(d for d in evidence["datasets"] if d["study"]["study_id"] == sid)
    shown = next(d for d in evidence["datasets"] if d["study"]["study_id"] == "iv-250")
    assert hidden["blinded"] and set(hidden["series"][0]["values"]) == {None} and hidden["series"][0]["times"]
    assert shown["series"][0]["values"][0] == 20.0 and "blinded" not in shown
    # with why its study is on the blinding list (round 5: the Every dataset line said only that it was blinded)
    assert hidden["blinded_why"] == "the plan places it in S5 (external validation)" and "blinded_why" not in shown
    artifact = c.get(f"/api/v1/projects/p1/artifacts/dataset/{hidden['id']}", headers=H).json()["data"]["content"]
    assert set(artifact["series"][0]["values"]) == {None}
    catalog = c.get("/api/v1/projects/p1/inputs", headers=H).json()["data"]["catalog"]["content"]["studies"]
    row = next(r for r in catalog if r["study_id"] == sid)
    assert row["blinded"] and "profile" not in row

    from modeler_api.read_api import get_read_store

    # the studies uploaded for the campaign path are blinded the same way
    from modeler_api.studies import StudyUpload

    def row(study_id: str, value: float) -> dict:  # a study as the study upload stores it
        return StudyUpload(study_id=study_id, route="iv_infusion", dose_mg=250, infusion_time_min=60,
                           profile={"times": [1.0], "values": [value]}).model_dump()

    FileWriteStore(str(_root)).put_studies("t1", "p1", [row(sid, 1.0), row("iv-250", 2.0)])
    app.dependency_overrides[get_read_store] = lambda: FileReadStore(str(_root))
    listed = {s["study_id"]: s for s in c.get("/api/v1/projects/p1/studies", headers=H).json()["data"]["studies"]}
    assert listed[sid]["blinded"] and "profile" not in listed[sid] and listed["iv-250"]["profile"]
    assert c.post(f"/api/v1/projects/p1/datasets/{hidden['id']}:reveal", headers=H, json={}).status_code == 422
    revealed = c.post(f"/api/v1/projects/p1/datasets/{hidden['id']}:reveal", headers=H,
                      json={"reason": "check the digitized points before acceptance"}).json()["data"]
    assert revealed["series"][0]["values"][0] == 20.0
    # the stored dataset, read through its owner: every key of ObservedDataset, and no redaction mark (phase 9e); the
    # Data room's proposals are written only while they wait (plan 2026-11-26 §9, slice 5b), so old content is unchanged
    assert set(revealed) == set(ObservedDataset.model_fields) - {"proposed"} and "blinded" not in revealed
    audit = c.get("/api/v1/projects/p1/audit", headers=H).json()["data"]["events"]
    assert any(e["action"] == "dataset.reveal" and "digitized points" in e["reason"] for e in audit)
    assert any(e["action"] == "blinding.set" and e["after"] is True for e in audit)

    for v in [v for v in c.get("/api/v1/projects/p1/plan", headers=H).json()["data"]["violations"] if v["severity"] == "warning"]:
        c.post(f"/api/v1/projects/p1/plan/violations/{v['id']}:acknowledge", headers=H, json={"reason": "accepted"})
    assert c.post("/api/v1/projects/p1/plan:sign", headers=H, json={}).status_code == 200
    after = c.get("/api/v1/projects/p1/evidence", headers=H).json()["data"]
    assert next(d for d in after["datasets"] if d["study"]["study_id"] == sid)["series"][0]["values"][0] == 20.0


@pytest.mark.req("T-49")
def test_the_run_page_reads_the_studies_and_the_cpf_inputs_assembled(setup):
    """Final review OWN-13: the Run page's study list and its compound page read what Inputs shows. With no study
    uploaded for the campaign path, GET /studies lists the catalog Inputs assembled (what a signed plan stages), each
    marked as the inputs'; an upload of the same study wins. GET /compounds/{c}/cpf answers the CPF Inputs assembled."""
    c, ws, root = setup
    from modeler_api.studies import StudyUpload
    from modeler_project.inputs import catalog_rows, current_cpf

    listed = c.get("/api/v1/projects/p1/studies", headers=H).json()["data"]["studies"]
    assert {s["study_id"] for s in listed} == {str(r["study_id"]) for r in catalog_rows(ws)} and listed
    iv = next(s for s in listed if s["study_id"] == "iv-250")
    assert iv["source"] == "inputs" and iv["route"] == "iv_infusion" and iv["dose_mg"] == 250 and iv["project"] == "p1"
    assert iv["profile"]["values"][:2] == [20.0, 35.0] and not iv["blinded"]
    FileWriteStore(str(root)).put_studies("t1", "p1", [{**StudyUpload(study_id="iv-250", route="iv_infusion", dose_mg=250,
                                                                        infusion_time_min=60,
                                                                        profile={"times": [1.0], "values": [9.0]}).model_dump(),
                                                        "project": "p1"}])
    again = c.get("/api/v1/projects/p1/studies", headers=H).json()["data"]["studies"]
    assert [s["profile"]["values"] for s in again if s["study_id"] == "iv-250"] == [[9.0]]       # the upload, once
    assert next(s for s in again if s["study_id"] == "iv-250").get("source", "upload") == "upload"
    assert len(again) == len(listed)
    cpf = c.get("/api/v1/projects/p1/compounds/Renaldrug/cpf", headers=H)
    assert cpf.status_code == 200
    view = cpf.json()["data"]
    assert view["compound"] == "Renaldrug" and view["version"] == current_cpf(ws).version
    assert {p["id"] for p in view["parameters"]} == {r.id for r in current_cpf(ws).parameters}
    assert c.get("/api/v1/projects/p1/compounds/Otherdrug/cpf", headers=H).status_code == 404


@pytest.mark.req("T-49")
def test_an_assembled_cpf_with_no_value_is_not_answered_in_place_of_the_stored_one(setup):
    """Round 3 (the skeptic's risk on OWN-13): the CPF Inputs assembled is answered only once it holds a value. One that
    holds none (a pipeline project whose inputs assembled nothing yet) answers as before: the stored CPF when there is
    one, else 404, which the compound page says as "No values … filled in on Inputs", never an empty table."""
    from pbpk_domain.cpf.models import CPF, ParameterRecord, ParameterStatus, Provenance

    c, ws, root = setup
    empty = CPF(compound="Renaldrug", version=1, parameters=(
        ParameterRecord(id="phys.mw", value=None, unit="g/mol", status=ParameterStatus.MISSING),))
    ws.commit(ArtifactKind.CPF, "main", {"cpf": empty.model_dump(mode="json", exclude={"created_at"}), "assembly": {"problems": []}},
              actor="u1", reason="assembled from 0 evidence items")
    assert c.get("/api/v1/projects/p1/compounds/Renaldrug/cpf", headers=H).status_code == 404
    stored = CPF(compound="Renaldrug", version=7, parameters=(
        ParameterRecord(id="phys.mw", value=225.2, unit="g/mol", status=ParameterStatus.FIXED,
                        provenance=Provenance(source_type="measured", reference="label")),))
    FileWriteStore(str(root)).put_cpf("t1", "p1", "Renaldrug", stored)
    view = c.get("/api/v1/projects/p1/compounds/Renaldrug/cpf", headers=H).json()["data"]
    assert view["version"] == 7 and [p["id"] for p in view["parameters"]] == ["phys.mw"]
    assemble(ws, by="u1")                                    # the inputs hold values again: theirs is answered
    again = c.get("/api/v1/projects/p1/compounds/Renaldrug/cpf", headers=H).json()["data"]
    assert {p["id"] for p in again["parameters"]} >= {"phys.mw", "phys.logp", "bind.fu"} and again["version"] != 7


def test_every_canvas_route_answers_the_typed_page(setup, monkeypatch):
    """Phase 9b: the routes no other test reaches answer their response model (the conftest guard compares each typed
    answer with the handler's own value): the read-only view, a move's dry run, a fit set and removed, a structure
    choice, a rebase and the A5 draft."""
    from modeler_api import plan_api

    c, _ws, _root = setup
    c.get("/api/v1/projects/p1/plan", headers=H)
    viewed = c.get("/api/v1/projects/p1/plan:view", headers=H)
    assert viewed.status_code == 200 and viewed.json()["data"]["plan"]["schema"] == "model-plan/1"

    preview = c.put("/api/v1/projects/p1/plan/placements/po-50?dry_run=true", headers=H,
                    json={"role": "S5", "reason": "mid dose for validation"}).json()["data"]
    assert set(preview) == {"violations", "diff", "deviation"} and preview["deviation"] is False

    fit = {"stages": ["S1"], "lower": 0.1, "upper": 10, "scale": "log", "reason": "GFR fraction is uncertain"}
    fitted = c.put("/api/v1/projects/p1/plan/fits/elim.renal.gfr_fraction", headers=H, json=fit).json()["data"]
    assert fitted["plan"]["fits"]["elim.renal.gfr_fraction"]["stages"] == ["S1"]
    removed = c.post("/api/v1/projects/p1/plan/fits/elim.renal.gfr_fraction:remove", headers=H,
                     json={"reason": "fixed after all"}).json()["data"]
    assert "elim.renal.gfr_fraction" not in removed["plan"]["fits"]

    food = c.put("/api/v1/projects/p1/plan/structure", headers=H,
                 json={"key": "food_effect_in_question", "value": True, "reason": "the label asks about food"}).json()["data"]
    row = next(d for d in food["diff"] if d["kind"] == "structure")
    assert row["to"] is True and food["d2"]["food_effect_in_question"] is True

    rebased = c.post("/api/v1/projects/p1/plan:rebase", headers=H)
    assert rebased.status_code == 200 and rebased.json()["data"]["artifact"]["kind"] == "model_plan"

    monkeypatch.setattr(plan_api.agent_jobs, "require_project_model", lambda _off, agent=None, ws=None: object())
    monkeypatch.setattr(plan_api, "run_planning_job", lambda *a, **k: None)
    draft = c.post("/api/v1/projects/p1/plan:draft", headers=H)
    assert draft.status_code == 202 and draft.json()["data"] == {"status": "RUNNING"}


def test_a_brief_edit_makes_the_plan_stale_and_the_rebase_reads_it_while_a_persons_choice_stays(setup):
    """Redesign §3.1 (the "read once" gap): the structure follows the brief on every rebase, except the keys a person
    set on the canvas."""
    c, ws, _root = setup
    c.get("/api/v1/projects/p1/plan", headers=H)
    chosen = c.put("/api/v1/projects/p1/plan/structure", headers=H,
                   json={"key": "context_of_use", "value": "internal go / no-go", "reason": "agreed at kick-off"})
    assert chosen.status_code == 200, chosen.text
    edit = c.put("/api/v1/projects/p1/brief", headers=H, json={"changes": [
        {"path": "qoi.text", "status": "EDITED", "value": "exposure after 100 mg"},
        {"path": "qoi.context_of_use", "status": "EDITED", "value": "support a dose change"},
        {"path": "m15.influence_rating", "status": "EDITED", "value": "high"},
        {"path": "m15.consequence_rating", "status": "EDITED", "value": "high"},
        {"path": "acceptance.tier", "status": "EDITED", "value": "high"}]})
    assert edit.status_code == 200, edit.text
    assemble(ws, by="u1")                     # the CPF derives from the brief: the inputs are put together again
    stale = c.put("/api/v1/projects/p1/plan/placements/po-50", headers=H, json={"role": "S5", "reason": "validation"})
    assert stale.status_code == 409 and "the brief changed" in stale.json()["detail"]
    structure = c.post("/api/v1/projects/p1/plan:rebase", headers=H).json()["data"]["plan"]["structure"]
    assert structure["objective"] == "exposure after 100 mg" and structure["model_risk"] == "high"
    assert structure["context_of_use"] == "internal go / no-go" and structure["locked"] == ["context_of_use"]
    assert c.put("/api/v1/projects/p1/plan/placements/po-50", headers=H,
                 json={"role": "S5", "reason": "validation"}).status_code == 200


def test_a_study_on_the_healthy_adult_default_is_a_limitation_of_the_plan(setup):
    """D-29: the person's explicit choice of the default individual is named in the plan, so the MAP and its report
    name it."""
    c, _ws, _root = setup
    limits = c.get("/api/v1/projects/p1/plan", headers=H).json()["data"]["plan"]["default_limitations"]
    assert any(l.startswith("iv-250: demographics not reported; simulated with the healthy adult default") for l in limits)


def test_the_review_shows_every_input_with_its_source_and_the_split_and_limitations_the_map_will_carry(setup):
    """Step 3 · Review & sign (redesign §3.3): read only; the split and limitations are the MAP's own."""
    from modeler_project.inputs import catalog_rows, current_cpf
    from modeler_project.plan import ModelPlan, map_from_plan

    c, ws, _root = setup
    c.get("/api/v1/projects/p1/plan", headers=H)                                   # the plan is built on first read
    answer = c.get("/api/v1/projects/p1/plan/review", headers=H)
    assert answer.status_code == 200, answer.text
    data = answer.json()["data"]
    rows = {r["id"]: r for r in data["rows"]}
    mw = rows["phys.mw"]
    assert mw["state"] == "kept" and mw["value"] == 225.2 and mw["source"]["type"] == "REGULATORY_REVIEW"
    assert mw["quote"] == "phys.mw 225.2" and mw["supplied_by"] == "person" and mw["changed_by_person"]
    assert mw["evidence_id"] and mw["confidence"] == "medium"                     # one source: not "high"
    # every value but PK-Sim's calculated permeability (T1a: no source, nobody supplied it) was entered by a person
    calculated = rows["perm.intestinal"]
    assert (calculated["status"], calculated["value"], calculated["source"], calculated["supplied_by"]) == ("DERIVED", None, None, None)
    assert data["counts"] == {"all": len(rows), "flagged": data["counts"]["flagged"], "by_person": len(rows) - 1,
                              "from_agent": 0, "open": data["counts"]["open"]}
    studies = {s["study_id"]: s for s in data["studies"]}
    assert studies["iv-250"]["role"] == "S1" and studies["ddi-itra"]["role"] == "SUPPORTIVE"
    assert studies["iv-250"]["demographics"] == "default"
    assert data["risk"] == {"tier": "medium", "set_here": False, "reason": "", "influence": None, "consequence": None,
                            "justification": None, "influence_text": None, "consequence_text": None, "kept": []}
    # the budget split and the limitations are the ones the MAP generated from this plan carries
    plan = ModelPlan.from_content(ws.latest(ArtifactKind.MODEL_PLAN, "main").content)
    doc = map_from_plan(plan, current_cpf(ws), catalog_rows(ws))
    assert [(s["stage"], s["budget_seconds"]) for s in data["stages"]] == [(s.stage, s.budget_seconds)
                                                                         for s in doc.stage_plan]
    assert {s["stage"]: s["fraction"] for s in data["stages"]}["S3"] == 0.07
    assert data["limitations"] == list(doc.split_limitations)
    assert any("healthy adult default" in limitation for limitation in data["limitations"])
    assert c.get("/api/v1/projects/nope/plan/review", headers=H).status_code in (403, 404)


def test_the_review_shows_the_estimation_plan_the_validation_plan_and_the_tiers_criteria(setup):
    """R4b (redesign §3.3, D-34): each numeric parameter fixed or estimated with MS-01 §2.2's proposed bounds; what S4
    and S5 judge under the MAP and what follows a failure; the tier's limits and a stricter internal target only."""
    from modeler_project.inputs import catalog_rows, current_cpf
    from modeler_project.plan import ModelPlan, map_from_plan
    from pbpk_domain.campaign.map import stage_coverage

    c, ws, _root = setup
    view = c.get("/api/v1/projects/p1/plan", headers=H).json()["data"]
    for v in [v for v in view["violations"] if v["severity"] == "warning" and not v["acknowledged"]]:
        c.post(f"/api/v1/projects/p1/plan/violations/{v['id']}:acknowledge", headers=H, json={"reason": "accepted limitation"})
    data = c.get("/api/v1/projects/p1/plan/review", headers=H).json()["data"]
    estimation = {r["id"]: r for r in data["estimation"]}
    fu, logp = estimation["bind.fu"], estimation["phys.logp"]
    assert fu["estimated"] is None and fu["proposal"]["fixed"] and fu["grade"] and fu["source"]   # measured: MS-01 keeps it
    assert logp["proposal"]["basis"] == "MS-01 §2.2, measured: the start value ± 1.5" and logp["proposal"]["scale"] == "linear"
    assert data["bounds_rule"] == {"version": "0.2", "status": "UNVERIFIED", "source": 'MS-01 v1.4 §2.2 "Default bounds"'}

    # the validation plan and the criteria are the MAP's own
    plan = ModelPlan.from_content(ws.latest(ArtifactKind.MODEL_PLAN, "main").content)
    doc = map_from_plan(plan, current_cpf(ws), catalog_rows(ws))
    validation = {v["stage"]: v for v in data["validation"]}
    for stage in ("S4", "S5"):
        coverage = stage_coverage(doc, stage)
        assert [s["study_id"] for s in validation[stage]["studies"]] == list(coverage.studies)
        assert validation[stage]["skip_reason"] == coverage.skip_reason
    assert "MS-01 §6.6" in validation["S5"]["on_failure"] and "never refitted" in validation["S4"]["on_failure"]
    criteria = data["acceptance"]
    assert criteria["tier"] == "medium" and criteria["ruleset"] == doc.acceptance.ruleset and criteria["status"] == "UNVERIFIED"
    assert {q["quantity"]: q["max_fold"] for q in criteria["pk_parameters"]} == {"AUC": 1.5, "Cmax": 1.5}
    assert {q["quantity"]: q["guest_delta"] for q in criteria["ddi_ratios"]} == {"AUCR": 2, "CmaxR": 2}
    # FS-28: the signer sees the |PE| < 10 % rule the MAP records for every comparison
    pe = criteria["prediction_error"]
    assert (pe["max_abs_pct"], pe["strict"], pe["parameters"], pe["min_fraction_within"]) == (10, True, ["AUC", "Cmax"], 1.0)
    assert pe["citation"].startswith("Modeler One project standard")
    # no one set a target: the default applies (the owner, 2026-11-06), and the review says so
    assert (criteria["min_fraction_within"], criteria["loosest_target_pe"], criteria["internal_target_pe"]) == (0.8, 33.3, 10.0)
    assert criteria["target_applied"] is True and criteria["target_default"] and not criteria["target_set_here"]
    assert doc.acceptance.internal_target_pe == 10.0                     # the MAP records it, and the verdicts apply it

    # estimating logP with the proposed bounds: the estimated come first, with nothing to say
    proposal = logp["proposal"]
    fitted = c.put("/api/v1/projects/p1/plan/fits/phys.logp", headers=H, json={
        "stages": ["S1"], "lower": proposal["lower"], "upper": proposal["upper"], "scale": proposal["scale"],
        "reason": "lipophilicity drives the partition coefficients"})
    assert fitted.status_code == 200, fitted.text
    first = c.get("/api/v1/projects/p1/plan/review", headers=H).json()["data"]["estimation"][0]
    assert first["id"] == "phys.logp" and first["estimated"]["stages"] == ["S1"] and first["findings"] == []
    inverted = c.put("/api/v1/projects/p1/plan/fits/phys.logp", headers=H, json={
        "stages": ["S1"], "lower": 3, "upper": 1, "scale": "linear", "reason": "x"})
    assert inverted.status_code == 422 and "must be below the upper bound" in inverted.json()["detail"]
    fu_fit = c.put("/api/v1/projects/p1/plan/fits/bind.fu", headers=H, json={
        "stages": ["S1"], "lower": 0.05, "upper": 0.9, "scale": "log", "reason": "binding uncertain"})
    assert [f["rule"] for f in next(r for r in fu_fit.json()["data"]["violations"] if r["target"] == "bind.fu") and
            next(r for r in c.get("/api/v1/projects/p1/plan/review", headers=H).json()["data"]["estimation"]
                 if r["id"] == "bind.fu")["findings"]] == ["fit-fixed"]

    # a stricter internal target is a criterion of the MAP (R4d), no longer a limitation; a looser one blocks the signature
    c.put("/api/v1/projects/p1/plan/structure", headers=H, json={"key": "internal_target_pe", "value": 20, "reason": "tighter"})
    review = c.get("/api/v1/projects/p1/plan/review", headers=H).json()["data"]
    assert review["acceptance"]["internal_target_pe"] == 20 and review["acceptance"]["target_set_here"]
    assert not review["acceptance"]["target_default"]
    assert not any("Internal target" in line for line in review["limitations"])
    loose = c.put("/api/v1/projects/p1/plan/structure", headers=H, json={"key": "internal_target_pe", "value": 40, "reason": "x"})
    assert any(v["rule"] == "target" and v["severity"] == "error" for v in loose.json()["data"]["violations"])
    budget = c.put("/api/v1/projects/p1/plan/structure", headers=H,
                   json={"key": "campaign_budget_seconds", "value": 36000, "reason": "a larger budget"})
    assert budget.status_code == 200, budget.text                     # a number in the changes list is shown as text
    assert {d["target"]: d["to"] for d in budget.json()["data"]["diff"]}["campaign_budget_seconds"] == "36000"


def test_ms01_candidates_are_fitted_within_ms01_defaults_and_a_person_can_hold_one_fixed(setup):
    """D-37: the review says which MS-01 candidates the diagnosis may fit within MS-01 §2.2's defaults; holding one fixed
    and letting it go again are plan changes with a reason; the staged campaign CPF and the signed MAP carry the
    defaults as fit policies."""
    c, _ws, _root = setup
    view = c.get("/api/v1/projects/p1/plan", headers=H).json()["data"]
    for v in [v for v in view["violations"] if v["severity"] == "warning" and not v["acknowledged"]]:
        c.post(f"/api/v1/projects/p1/plan/violations/{v['id']}:acknowledge", headers=H, json={"reason": "accepted limitation"})
    review = c.get("/api/v1/projects/p1/plan/review", headers=H).json()["data"]
    estimation = {r["id"]: r for r in review["estimation"]}
    logp = estimation["phys.logp"]
    assert logp["diagnosis_may_fit"] == {"stages": ["S1"], "lower": logp["proposal"]["lower"],
                                         "upper": logp["proposal"]["upper"], "scale": "linear"} and logp["held_fixed"] is None
    assert estimation["bind.fu"]["diagnosis_may_fit"] is None                  # a measured fu stays fixed (MS-01 §2.2)
    assert any("D-37" in line and "phys.logp in S1" in line for line in review["limitations"])

    assert c.post("/api/v1/projects/p1/plan/fits/phys.mw:hold", headers=H, json={"reason": "x"}).status_code == 422
    held = c.post("/api/v1/projects/p1/plan/fits/phys.logp:hold", headers=H, json={"reason": "logP is measured; keep it"})
    assert held.status_code == 200, held.text
    assert held.json()["data"]["plan"]["held_fixed"]["phys.logp"]["reason"] == "logP is measured; keep it"
    row = next(r for r in c.get("/api/v1/projects/p1/plan/review", headers=H).json()["data"]["estimation"] if r["id"] == "phys.logp")
    assert row["diagnosis_may_fit"] is None and row["held_fixed"]["by"]
    released = c.post("/api/v1/projects/p1/plan/fits/phys.logp:release", headers=H, json={"reason": "let the diagnosis decide"})
    assert released.status_code == 200 and released.json()["data"]["plan"]["held_fixed"] == {}
    assert c.post("/api/v1/projects/p1/plan/fits/phys.logp:release", headers=H, json={"reason": "x"}).status_code == 422

    ROLES["value"] = ["modeler-curator", "modeler-reviewer"]
    signed = c.post("/api/v1/projects/p1/plan:sign", headers=H, json={"note": "plan reviewed"})
    assert signed.status_code == 200, signed.text
    campaign = signed.json()["data"]["map"]["campaign"]
    map_doc = json.loads(Path(unquote(urlparse(campaign["map_uri"]).path)).read_text())
    staged = json.loads(Path(unquote(urlparse(campaign["cpf_uri"]).path)).read_text())
    policy = next(r for r in staged["parameters"] if r["id"] == "phys.logp")["fit_policy"]
    mapped = next(p for p in map_doc["cpf_parameters"] if p["id"] == "phys.logp")
    assert policy["stage"] == ["S1"] and policy["lower"] == logp["proposal"]["lower"] and policy["scale"] == "linear"
    assert mapped["fittable_stages"] == ["S1"] and mapped["bounds"]["lower"] == logp["proposal"]["lower"]


def test_the_review_shows_each_application_its_inputs_and_what_is_still_missing(setup):
    """R4c: the VBE application's inputs are set on Review & sign through the structure route, with a reason; the review
    shows the template's inputs, the values and what the validator still says."""
    c, _ws, _root = setup
    c.get("/api/v1/projects/p1/plan", headers=H)                                   # the plan is built on first read
    review = c.get("/api/v1/projects/p1/plan/review", headers=H).json()["data"]
    assert review["applications"] == {"pinned": [], "addable": []}
    assert review["application_support"] == {"rows": [], "scenarios": []}
    inputs = {"test_formulation": "Test", "reference_formulation": "Ref", "n_subjects": 24, "n_trials": 100, "seed": 7,
              "pos_threshold": 0.8, "limits": "standard",
              "variability": [{"parameter": "Organism|Lumen|Stomach|Gastric emptying time", "cv_percent": 30,
                               "source": "a cited crossover study"}]}
    set_vbe = c.put("/api/v1/projects/p1/plan/structure", headers=H, json={
        "key": "applications", "value": [{"template": "vbe-crossover", "inputs": inputs}], "reason": "the BE question"})
    assert set_vbe.status_code == 200, set_vbe.text
    [vbe] = c.get("/api/v1/projects/p1/plan/review", headers=H).json()["data"]["applications"]["pinned"]
    values = {i["id"]: i["value"] for i in vbe["inputs"]}
    assert values["n_trials"] == 100 and values["variability"][0]["cv_percent"] == 30 and values["observed_be"] is None
    assert vbe["formulations"] == [] and all("is not a CPF formulation" in p for p in vbe["problems"])
    assert len(vbe["problems"]) == 2                                   # only the two formulations are left to give


def test_estimated_parameters_are_fitted_as_one_with_a_reason_and_the_split_s_source(setup):
    """PI-4 B2 (the owner, 2026-11-02): a person chooses a group of estimated parameters, fitted through one factor
    that keeps their split, with why and where the split comes from; the plan shows it and the validator checks it."""
    c, _ws, _root = setup
    members = ["elim.renal.gfr_fraction", "bind.fu"]
    body = {"members": members, "split_source": "the review's fractions (Review 2020)", "reason": "one IV profile"}
    early = c.put("/api/v1/projects/p1/plan/groups/renal", headers=H, json=body)
    assert early.status_code == 422 and "estimate" in early.json()["detail"]          # estimated parameters only
    for pid in members:
        fitted = c.put(f"/api/v1/projects/p1/plan/fits/{pid}", headers=H, json={
            "stages": ["S1"], "lower": 0.1, "upper": 1.0, "scale": "log", "reason": "uncertain"})
        assert fitted.status_code == 200, fitted.text
    assert c.put("/api/v1/projects/p1/plan/groups/renal", headers=H,
                 json={**body, "split_source": ""}).status_code == 422                  # the split's source is required
    assert c.put("/api/v1/projects/p1/plan/groups/renal", headers=H, json={**body, "lower": 2}).status_code == 422
    grouped = c.put("/api/v1/projects/p1/plan/groups/renal", headers=H, json=body)
    assert grouped.status_code == 200, grouped.text
    view = grouped.json()["data"]
    assert not [v for v in view["violations"] if v["rule"] == "fit-group"]
    assert next(d for d in view["diff"] if d["kind"] == "group")["to"].startswith(
        "elim.renal.gfr_fraction, bind.fu fitted as one, factor [0.1, 10] log; split from the review's fractions")
    review = c.get("/api/v1/projects/p1/plan/review", headers=H).json()["data"]
    assert review["fit_groups"] == [{"name": "renal", "members": members, "lower": 0.1, "upper": 10.0, "scale": "log",
                                     "reason": "one IV profile", "split_source": "the review's fractions (Review 2020)",
                                     "by": review["fit_groups"][0]["by"]}]
    assert {r["id"]: r["group"] for r in review["estimation"] if r["id"] in members} == dict.fromkeys(members, "renal")
    twice = c.put("/api/v1/projects/p1/plan/groups/again", headers=H, json=body)
    assert twice.status_code == 422 and "already in another group" in twice.json()["detail"]
    # a member no longer estimated: the validator blocks the signature until it is estimated or the group goes
    unfit = c.post("/api/v1/projects/p1/plan/fits/bind.fu:remove", headers=H, json={"reason": "measured after all"}).json()["data"]
    assert any(v["rule"] == "fit-group" and v["severity"] == "error" and "bind.fu not estimated" in v["message"]
               for v in unfit["violations"])
    gone = c.post("/api/v1/projects/p1/plan/groups/renal:remove", headers=H, json={"reason": "fu is measured"})
    assert gone.status_code == 200
    assert c.get("/api/v1/projects/p1/plan/review", headers=H).json()["data"]["fit_groups"] == []
    assert c.post("/api/v1/projects/p1/plan/groups/renal:remove", headers=H, json={"reason": "x"}).status_code == 422


def test_the_plan_reads_the_data_rooms_send_and_the_vbe_panel_is_offered_its_suggestions(setup):
    """Plan 2026-11-24 §7, phase 4 (R2, B6, B7, B8): with a Data room whose card a person confirmed and whose decisions
    are made (the synthetic delivery; no client data), the plan takes the room's applications where the brief has none a
    person set, names the room's decisions, open requests and BLQ convention among the MAP's limitations, and the VBE
    panel is offered the room's formulations and observed BE summary, never saved."""
    from modeler_project.dataroom import DataRoomStore, room_view
    from modeler_project.dataroom.reading import read_uploads
    from modeler_project.dataroom.synthetic import delivery_zip, seed

    c, ws, _root = setup
    room = DataRoomStore(ws)
    room.add_upload("delivery.zip", delivery_zip(), by="u1")
    read_uploads(room, use_ocr=False, workers=1)
    seed(room, confirmed=True)
    for d in room_view(room).decisions:
        room.decide(d.id, d.suggested, by="u1", reason="as suggested")
    structure = c.get("/api/v1/projects/p1/plan", headers=H).json()["data"]["plan"]["structure"]
    assert structure["room_applications"] == ["APP-11", "APP-14"] and structure["applications_from_room"]
    assert structure["application_codes"] == ["APP-11", "APP-14"] and not structure["food_effect_in_question"]
    assert [a["template"] for a in structure["applications"]] == ["vbe-crossover"]
    assert any(line.startswith("Data room decision, Applications of the question: PBBM, bridging and virtual BE")
               for line in structure["room_limitations"])
    assert any(line.startswith("Observed mean profiles (Data room), EX-01: the observed arithmetic mean profiles sent to "
                               "the model count a concentration below the LLOQ") for line in structure["room_limitations"])
    review = c.get("/api/v1/projects/p1/plan/review", headers=H).json()["data"]
    assert set(structure["room_limitations"]) <= set(review["limitations"])
    [vbe] = review["applications"]["pinned"]
    suggested = vbe["suggested"]
    assert suggested["test_formulation"]["value"] == "Exampleamide_100_mg_reformulated"   # the question asks about it
    assert suggested["test_formulation"]["available"] is False                   # not sent yet: the CPF has no tablets
    assert suggested["reference_formulation"]["value"] == "Refamide_100_mg"
    auc = suggested["observed_be"]["metrics"]["AUC_inf"]
    assert auc["n"] == 5 and 0.8 < auc["gmr"] < 1.25 and auc["between_subject_cv_percent"] > 0   # the room's BE: AUC on the AUC set (T36)
    assert {i["id"]: i["value"] for i in vbe["inputs"]}["observed_be"] is None   # a suggestion, never saved


RECORDED_KIDNEYS = (Path(__file__).resolve().parents[2] / "orchestrator" / "tests" / "fixtures" / "engine"
                    / "kidney-parameters-2026-12-08" / "kidney-parameters.json")


class _KidneyRunner:
    """Answers `read_kidneys` with the kidney real PK-Sim built for the OSP metformin model's individual (the recorded
    engine output), for every study the draft MAP simulates."""

    def __init__(self, engine_kind: str = "pksim"):
        self.engine_kind, self.asked = engine_kind, []

    def read_kidneys(self, *, cpf_json, map_json, tenant_id, job_id):
        self.asked.append(job_id)
        raw = json.loads(RECORDED_KIDNEYS.read_text(encoding="utf-8"))["snapshot-iv 1000 mg, Sirtori 1978, n=5.pkml"]
        kidney = {"simulation": "x", "gfr_l_min": raw["Organism|Kidney|GFR"]["value"],
                  "blood_flow_l_min": raw["Organism|Kidney|Blood flow rate"]["value"],
                  "hematocrit": raw["Organism|Hematocrit"]["value"]}
        studies = {s["study_id"] for s in json.loads(map_json)["scenarios"]}
        return {"individuals": {sid: kidney for sid in studies}, "problems": [], "engine_kind": self.engine_kind,
                "engine": "modeler-engine:ospsuite-12.4.4", "read_at": "2026-12-08T12:00:00+00:00"}


def _read_kidneys(c, monkeypatch, runner):
    from modeler_api import plan_api
    from modeler_api.execution import get_campaign_runner

    app.dependency_overrides[get_campaign_runner] = lambda: runner
    monkeypatch.setattr(plan_api.jobs, "start", lambda _store, _t, _p, _kind, target, **_k: target())   # at once
    return c.post("/api/v1/projects/p1/plan:read-kidneys", headers=H)


def test_the_individuals_read_from_pk_sim_set_the_gfr_fraction_ceiling_before_signing(setup, monkeypatch):
    """T37 (MS-01 v1.4 §2.2): one engine read of every study's individual; the review shows the ceiling 1 / (FF × fu)
    (fu 0.85: 6.96 / 0.85 = 8.18) and proposes [0, ceiling]; an upper bound above it blocks the signature."""
    c, _ws, _root = setup
    c.get("/api/v1/projects/p1/plan", headers=H)
    review = c.get("/api/v1/projects/p1/plan/review", headers=H).json()["data"]
    assert review["kidney"] == {"running": False, "ceiling": None, "read": None}
    gfr = next(r for r in review["estimation"] if r["id"] == "elim.renal.gfr_fraction")
    assert gfr["proposal"]["lower"] is None and "no ceiling" in gfr["proposal"]["note"]

    runner = _KidneyRunner()
    started = _read_kidneys(c, monkeypatch, runner)
    assert started.status_code == 202 and started.json()["data"] == {"status": "RUNNING"} and len(runner.asked) == 1
    review = c.get("/api/v1/projects/p1/plan/review", headers=H).json()["data"]
    assert review["kidney"]["ceiling"]["upper"] == pytest.approx(8.18294, rel=1e-4)
    assert set(review["kidney"]["read"]["individuals"]) >= {"iv-250", "iv-500"}
    gfr = next(r for r in review["estimation"] if r["id"] == "elim.renal.gfr_fraction")
    assert (gfr["proposal"]["lower"], gfr["proposal"]["upper"]) == (0.0, pytest.approx(8.18294, rel=1e-4))
    page = c.get("/api/v1/projects/p1/plan", headers=H).json()["data"]
    assert page["gfr_ceiling"]["upper"] == pytest.approx(8.18294, rel=1e-4) and page["kidney_running"] is False

    over = c.put("/api/v1/projects/p1/plan/fits/elim.renal.gfr_fraction", headers=H,
                 json={"stages": ["S1"], "lower": 0.0, "upper": 9.0, "scale": "linear", "reason": "secretion"})
    assert over.status_code == 200, over.text
    assert any(v["rule"] == "fit-ceiling" and v["severity"] == "error" for v in over.json()["data"]["violations"])


def test_a_software_fixture_s_reading_sets_no_ceiling(setup, monkeypatch):
    """CLAUDE.md: a fixture engine's numbers are never PBPK evidence; the page says why there is no ceiling."""
    c, _ws, _root = setup
    c.get("/api/v1/projects/p1/plan", headers=H)
    _read_kidneys(c, monkeypatch, _KidneyRunner(engine_kind="software-fixture"))
    review = c.get("/api/v1/projects/p1/plan/review", headers=H).json()["data"]
    assert review["kidney"]["ceiling"] is None and review["kidney"]["read"]["engine_kind"] == "software-fixture"


def test_a_reading_after_the_signature_is_a_deviation(setup, monkeypatch):
    """D-14 (T37 review): the reading changes the GFR fraction's bounds, so after the MAP is signed it waits for the MIDD
    lead's signature like any other change."""
    c, _ws, _root = setup
    view = c.get("/api/v1/projects/p1/plan", headers=H).json()["data"]
    for v in [v for v in view["violations"] if v["severity"] == "warning" and not v["acknowledged"]]:
        c.post(f"/api/v1/projects/p1/plan/violations/{v['id']}:acknowledge", headers=H, json={"reason": "accepted"})
    assert c.post("/api/v1/projects/p1/plan:sign", headers=H, json={"note": "reviewed"}).status_code == 200
    _read_kidneys(c, monkeypatch, _KidneyRunner())
    view = c.get("/api/v1/projects/p1/plan", headers=H).json()["data"]
    assert view["deviations_pending"] == 1 and view["deviations"][0]["kind"] == "kidney"
    assert view["gfr_ceiling"]["upper"] == pytest.approx(8.18294, rel=1e-4)


def test_the_kidney_reading_rechecks_the_gfr_fraction_s_flags(setup, monkeypatch):
    """T45: flags raised against the registry's [0, 10] before the reading are redone against the ceiling (fu 0.85:
    8.18): a sourced 9 gains the flag in the register and in the room's stored slot verdicts."""
    from modeler_project.dataroom.store import DataRoomStore
    from modeler_project.evidence_register import items

    c, ws, _root = setup
    c.get("/api/v1/projects/p1/plan", headers=H)
    nine = propose(ws, EvidenceItem(id="ev-gfr-9", target="elim.renal.gfr_fraction", value=9.0, unit=None,
                                    source=SourceRef(title="review"), source_type=SourceType.REGULATORY_REVIEW,
                                    quote="GFR fraction 9"), actor="u1")
    assert not [f for f in nine.flags if f.startswith("outside")]
    assemble(ws, by="u1")                     # the proposal changed the inputs (a PROPOSED item is not in the CPF)
    room = DataRoomStore(ws)
    room.put_slot_verdicts("adme", [{"slot_id": "adme.gfr_fraction", "outcome": "not_found", "candidate_value": 9.0,
                                     "candidate_stored": 9.0, "storage_unit": "", "flags": [], "public": [],
                                     "reason": "no public source gave a value for this slot"}],
                           compound="Renaldrug", candidates_at="t0")
    started = _read_kidneys(c, monkeypatch, _KidneyRunner())
    assert started.status_code == 202, started.text
    (flag,) = [f for f in next(i for i in items(ws) if i.id == "ev-gfr-9").flags if f.startswith("outside")]
    assert flag.startswith("outside_physical_range above 0, at most 8.18")
    (verdict,) = room.slot_verdicts("adme")["verdicts"]
    assert any("above 0, at most 8.18" in f for f in verdict["flags"])
    assert room.slot_verdicts("adme")["candidates_at"] == "t0"
    # the inputs were assembled again after the re-check: the plan still reads them (review, T45)
    assert c.get("/api/v1/projects/p1/plan", headers=H).status_code == 200
