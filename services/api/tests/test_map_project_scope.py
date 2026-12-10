"""A MAP's signature counts only in the project that staged it (T65, after T64's review, 2026-12-10).

`campaign:prepare` and `plan:sign` stage a project's MAP under `prep/{project_id}/`. A `map_approval` at
`POST /projects/{id}/signatures` names one of that project's MAPs (`record_id` "{project_id}/…") and signs bytes the
project staged; a campaign start (`run_guard.map_signed`) accepts only a signature recorded under its own project,
for a MAP approved at `/signatures` and for one signed in the model plan alike. Before this, the start searched the
company's whole audit chain by hash, so a reviewer of project A could approve project B's MAP, and a project could
start on a MAP another project signed.
"""

from __future__ import annotations

import hashlib
import time

import pytest
from fastapi.testclient import TestClient

from modeler_api.auth import get_verifier
from modeler_api.execution import get_campaign_runner
from modeler_api.main import app
from modeler_project import FileProjectStore
from modeler_storage.filestore import FileWriteStore
from pbpk_domain.campaign.map import generate_map
from pbpk_domain.campaign.split import FoodState, FormulationKind, QuestionOfInterest, Route, StudyRecord, split_studies
from pbpk_domain.cpf import CPF, ParameterRecord, ParameterStatus, Provenance
from pbpk_domain.m15 import Rating

pytestmark = pytest.mark.req("T-06")

TENANT = "t1"
H = {"Authorization": "Bearer tok"}


class _FakeVerifier:
    def __init__(self, claims: dict):
        self.claims = claims

    def verify(self, token: str) -> dict:
        return self.claims


class _RecordingRunner:
    def __init__(self):
        self.started: list[str] = []

    def start(self, request, *, read_root, project, question, model_risk):
        self.started.append(request.campaign_id)


@pytest.fixture
def env(tmp_path, api_settings, monkeypatch):
    api_settings(read_root=str(tmp_path), execution_backend="local")
    monkeypatch.setenv("MODELER_DEPLOYMENT", "pilot")
    runner = _RecordingRunner()
    app.dependency_overrides[get_campaign_runner] = lambda: runner
    yield tmp_path, runner
    app.dependency_overrides.clear()


def _as(*projects: str, roles: tuple[str, ...] = ("modeler-reviewer",)) -> TestClient:
    claims = {"sub": "u1", "name": "Dr Lead", "tenant_id": TENANT, "realm_access": {"roles": list(roles)},
              "projects": list(projects), "acr": "loa2", "auth_time": int(time.time())}
    app.dependency_overrides[get_verifier] = lambda: _FakeVerifier(claims)
    return TestClient(app)


def _cpf(compound: str) -> CPF:
    prov = Provenance(source_type="measured", reference="Example 2020")
    return CPF(compound=compound, parameters=(
        ParameterRecord(id="phys.mw", value=408.5, unit="g/mol", status=ParameterStatus.FIXED, provenance=prov),
        ParameterRecord(id="bind.fu", value=0.02, status=ParameterStatus.FIXED, provenance=prov),
    ))


def _stage(root, project: str, compound: str, *, signed_as: str | None = None) -> dict:
    """Stage a MAP and its CPF where the project's prepare (or, `signed_as`, its plan:sign) puts them."""
    studies = [StudyRecord(study_id="iv", n=12, design="SD", route=Route.IV_BOLUS, dose_mg=5.0,
                           formulation=FormulationKind.SOLUTION, food_state=FoodState.FASTED, n_timepoints=15)]
    cpf = _cpf(compound)
    doc = generate_map(compound=compound, cpf=cpf, studies=studies, split=split_studies(studies, QuestionOfInterest()),
                       objective="predict", context_of_use="MIDD", food_effect_in_question=False, model_risk=Rating.MEDIUM,
                       engine_image_digest="sha256:abcd", software_versions={"ospsuite": "12.4.4"})
    folder = f"prep/{project}/plan-v1" if signed_as else f"prep/{project}/q1"
    if signed_as:
        doc = doc.sign(printed_name="Dr Lead", signature_id=f"sig-{signed_as}")
        FileProjectStore(str(root)).audit(TENANT).append(
            actor="u1", action="signature.create", resource_type="map", resource_id=f"{signed_as}/plan-v1",
            reason="Dr Lead | Approved", after={"signature_id": f"sig-{signed_as}",
                                                "record_sha256": doc.content_sha256(), "meaning": "Approved"})
    write = FileWriteStore(str(root))
    map_bytes = doc.model_dump_json().encode("utf-8")
    cpf_bytes = cpf.model_dump_json().encode("utf-8")
    return {"map_uri": write.materialize(TENANT, f"{folder}/map.json", map_bytes).as_uri(),
            "map_sha256": hashlib.sha256(map_bytes).hexdigest(),
            "cpf_uri": write.materialize(TENANT, f"{folder}/cpf.json", cpf_bytes).as_uri(),
            "cpf_sha256": hashlib.sha256(cpf_bytes).hexdigest(), "compound": compound}


def _approve(http: TestClient, project: str, staged: dict, record_id: str | None = None):
    body = {"meaning": "Approved", "record_type": "map_approval",
            "record_id": record_id or f"{project}/map_1a2b3c4d", "record_sha256": staged["map_sha256"]}
    return http.post(f"/api/v1/projects/{project}/signatures", json=body, headers=H)


def _start(http: TestClient, project: str, staged: dict):
    body = {"compound": staged["compound"], "map_id": "map_1a2b3c4d", "cpf_uri": staged["cpf_uri"],
            "cpf_sha256": staged["cpf_sha256"], "map_uri": staged["map_uri"], "model_risk": "medium"}
    return http.post(f"/api/v1/projects/{project}/campaigns", json=body, headers=H)


def test_a_reviewer_of_one_project_cannot_approve_another_projects_map(env):
    root, _ = env
    theirs = _stage(root, "proj-b", "Drug-B")
    mine = _stage(root, "proj-a", "Drug-A")
    http = _as("proj-a")                                    # a reviewer of A only, who knows B's MAP hash

    refused = _approve(http, "proj-a", theirs)
    assert refused.status_code == 409 and "not a MAP this project staged" in refused.json()["detail"]
    named = _approve(http, "proj-a", mine, record_id="proj-b/map_1a2b3c4d")   # A's bytes, B's name
    assert named.status_code == 422 and "proj-a/" in named.json()["detail"]
    assert not [r for r in FileProjectStore(str(root)).audit(TENANT).records() if r.event.action == "signature.create"]

    assert _approve(http, "proj-a", mine).status_code == 201


def test_the_refusal_comes_before_the_step_up(env):
    root, _ = env
    theirs = _stage(root, "proj-b", "Drug-B")
    http = _as("proj-a")
    app.dependency_overrides[get_verifier]().claims["acr"] = "loa1"
    refused = _approve(http, "proj-a", theirs)
    assert refused.status_code == 409                        # not STEP_UP_REQUIRED: nobody confirms identity for nothing


def test_a_start_refuses_a_map_approved_under_another_project(env):
    root, runner = env
    staged = _stage(root, "proj-b", "Drug-B")
    assert _approve(_as("proj-b"), "proj-b", staged).status_code == 201

    http = _as("proj-a", "proj-b")
    refused = _start(http, "proj-a", staged)                 # B's approved MAP, started in A
    assert refused.status_code == 409 and "not signed" in refused.json()["detail"] and not runner.started
    assert _start(http, "proj-b", staged).status_code == 202 and len(runner.started) == 1


def test_a_start_refuses_a_map_signed_in_another_projects_plan(env):
    root, runner = env
    signed = _stage(root, "proj-b", "Drug-B", signed_as="proj-b")  # Approve and Sign in B's model plan
    http = _as("proj-a", "proj-b")
    refused = _start(http, "proj-a", signed)
    assert refused.status_code == 409 and "not signed" in refused.json()["detail"] and not runner.started
    assert _start(http, "proj-b", signed).status_code == 202


def test_a_signed_map_document_needs_its_own_signature_event(env):
    # a document that only says SIGNED, with no signature of the project's on its content, does not start
    root, runner = env
    forged = _stage(root, "proj-a", "Drug-A", signed_as="proj-b")   # B's event, staged in A's folder
    refused = _start(_as("proj-a"), "proj-a", forged)
    assert refused.status_code == 409 and not runner.started


def test_a_start_reads_its_map_only_from_what_the_server_staged(env):
    # a copy marked SIGNED, kept outside prep (an uploaded file): the start never reads it as the project's signed MAP,
    # whatever signature its content hash has (`/signatures` refuses a `map` record since T65; an older one may stand)
    root, runner = env
    signed = _stage(root, "proj-a", "Drug-A", signed_as="proj-a")
    from pathlib import Path
    from urllib.parse import unquote, urlparse

    staged = Path(unquote(urlparse(signed["map_uri"]).path))
    copy = root / TENANT / "projects" / "proj-a" / "blobs" / "map.json"
    copy.parent.mkdir(parents=True)
    copy.write_bytes(staged.read_bytes())
    http = _as("proj-a")
    assert _start(http, "proj-a", {**signed, "map_uri": copy.as_uri()}).status_code == 409
    escaped = (staged.parent / ".." / ".." / ".." / "projects" / "proj-a" / "blobs" / "map.json").as_uri()
    assert _start(http, "proj-a", {**signed, "map_uri": escaped}).status_code == 409
    assert not runner.started
    assert _start(http, "proj-a", signed).status_code == 202


def test_a_plan_signed_before_t65_still_starts_in_its_own_project_only(env):
    # Approve and Sign staged into the company's shared prep/plan-v{n}/ before T65; its event names the project
    root, runner = env
    signed = _stage(root, "proj-b", "Drug-B", signed_as="proj-b")
    staged = signed["map_uri"].replace("/prep/proj-b/plan-v1/", "/prep/plan-v1/")
    from pathlib import Path
    from urllib.parse import unquote, urlparse

    old = Path(unquote(urlparse(staged).path))
    old.parent.mkdir(parents=True)
    old.write_bytes(Path(unquote(urlparse(signed["map_uri"]).path)).read_bytes())
    (old.parent / "cpf.json").write_bytes(Path(unquote(urlparse(signed["cpf_uri"]).path)).read_bytes())
    legacy = {**signed, "map_uri": staged, "cpf_uri": (old.parent / "cpf.json").as_uri()}
    http = _as("proj-a", "proj-b")
    assert _start(http, "proj-a", legacy).status_code == 409 and not runner.started
    assert _start(http, "proj-b", legacy).status_code == 202
