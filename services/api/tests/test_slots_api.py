"""T10: GET /projects/{id}/slots, the gap view's read: every catalog slot with how the project's CPF fills it."""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from modeler_api import project_api
from modeler_api.auth import get_verifier
from modeler_api.main import app
from modeler_project import ArtifactKind, FileProjectStore, Workspace
from pbpk_domain import slots
from pbpk_domain.cpf.models import CPF, ParameterRecord, ParameterStatus, Provenance

pytestmark = pytest.mark.req("T-10")
H = {"Authorization": "Bearer t"}


class FakeVerifier:
    def verify(self, token):
        return {"sub": "u1", "name": "U", "tenant_id": "t1", "realm_access": {"roles": ["modeler-viewer"]},
                "projects": ["p1"], "acr": "loa2", "auth_time": int(time.time())}


@pytest.fixture
def setup(tmp_path, api_settings):
    store = FileProjectStore(tmp_path / "projects")
    api_settings(read_root=str(tmp_path / "read-root"), execution_backend="local")
    app.dependency_overrides[get_verifier] = lambda: FakeVerifier()
    app.dependency_overrides[project_api.get_project_store] = lambda: store
    yield TestClient(app), Workspace(store, "t1", "p1")
    app.dependency_overrides.clear()


def _commit(ws: Workspace) -> None:
    prov = Provenance(source_type="measured", reference="label")
    cpf = CPF(compound="X", version=1, parameters=(
        ParameterRecord(id="phys.mw", value=225.2, unit="g/mol", status=ParameterStatus.FIXED, provenance=prov),))
    ws.commit(ArtifactKind.CPF, "main", {"cpf": cpf.model_dump(mode="json", exclude={"created_at"}), "assembly": {"problems": []}},
              actor="u1", reason="test")


def _row(body, slot_id):
    return next(r for r in body["data"]["slots"] if r["slot_id"] == slot_id)


def test_a_cpf_without_intestinal_permeability_shows_that_slot_empty_and_required_for_an_oral_project(setup):
    c, ws = setup
    _commit(ws)
    body = c.get("/api/v1/projects/p1/slots", headers=H).json()
    assert [r["slot_id"] for r in body["data"]["slots"]] == [s.id for s in slots.catalog().slots]
    perm = _row(body, "compound.intestinal_permeability")
    # no study record and no product (T51, the owner's ruling 3): any route, so the oral-only slot is not required
    assert perm["state"] == "empty" and perm["required"] is False and perm["gate"] == "not_required"
    assert perm["label"].startswith("Specific intestinal") and body["data"]["routes"] == ["any"]
    ws.commit(ArtifactKind.STUDY_CATALOG, "main", {"studies": [{"study_id": "po-1", "route": "oral", "dose_mg": 10}],
                                                    "notes": []}, actor="u1", reason="test")
    body = c.get("/api/v1/projects/p1/slots", headers=H).json()
    perm = _row(body, "compound.intestinal_permeability")
    assert perm["required"] is True and perm["gate"] == "blocks" and body["data"]["routes_from"] == "study records"
    assert _row(body, "administration.dose")["arms"] == [{"arm": "po-1", "value": "10 mg", "default": False}]
    mw = _row(body, "compound.molecular_weight")
    assert mw["state"] == "matched" and mw["value"] == 225.2 and mw["source_ref"] == "label"
    assert body["data"]["has_cpf"] is True and body["data"]["catalog_status"] == "UNVERIFIED"


def test_a_project_with_no_cpf_answers_every_slot_against_an_empty_one(setup):
    c, _ws = setup
    body = c.get("/api/v1/projects/p1/slots", headers=H).json()
    assert body["data"]["has_cpf"] is False
    assert _row(body, "compound.intestinal_permeability")["state"] == "empty"


def test_another_projects_slots_are_refused(setup):
    c, _ws = setup
    assert c.get("/api/v1/projects/other/slots", headers=H).status_code == 403
