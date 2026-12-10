"""Who may sign what at `POST /signatures` (T64, the owner's approval 2026-12-10).

A MAP's approval is a MIDD lead's: `plan:sign` asks for `modeler-reviewer`, and the same approval sent straight to
`/signatures` (record type `map_approval`, the one `run_guard.map_signed` accepts) must ask for it too, or a curator
who owns the project approves their own plan. Other record types keep today's rule (a project member with a fresh
step-up), except those signed on their own endpoint, which are refused here (T65, the owner 2026-12-10). The role
and the refusal come before the step-up, so a person who may not sign is not sent to confirm their identity.
"""

from __future__ import annotations

import hashlib
import time

import pytest
from fastapi.testclient import TestClient

from modeler_api.auth import get_verifier
from modeler_api.main import app

SHA = "b" * 64
URL = "/api/v1/projects/proj-1/signatures"
MAP_APPROVAL = {"meaning": "Approved", "record_type": "map_approval", "record_id": "proj-1/map_1a2b3c4d", "record_sha256": SHA}
H = {"Authorization": "Bearer tok"}


class FakeVerifier:
    def __init__(self, claims: dict):
        self.claims = claims

    def verify(self, token: str) -> dict:
        return self.claims


def claims(*, roles: tuple[str, ...], acr: str) -> dict:
    return {"sub": "u1", "name": "Dr Lead", "tenant_id": "t1", "realm_access": {"roles": list(roles)},
            "projects": ["proj-1"], "acr": acr, "auth_time": int(time.time())}


def _as(*roles: str, acr: str = "loa2") -> TestClient:
    app.dependency_overrides[get_verifier] = lambda: FakeVerifier(claims(roles=roles, acr=acr))
    return TestClient(app)


def teardown_function() -> None:
    app.dependency_overrides.clear()


@pytest.mark.req("T-06")
def test_a_curator_cannot_approve_a_map_at_signatures():
    r = _as("modeler-curator").post(URL, json=MAP_APPROVAL, headers=H)
    assert r.status_code == 403
    assert "MIDD lead" in r.json()["detail"]


@pytest.mark.req("T-06")
def test_the_role_is_checked_before_the_step_up():
    r = _as("modeler-curator", acr="loa1").post(URL, json=MAP_APPROVAL, headers=H)
    assert r.status_code == 403
    assert "MIDD lead" in r.json()["detail"]                    # not STEP_UP_REQUIRED: no identity check is asked for


@pytest.mark.req("T-06")
def test_a_reviewer_approves_a_map_at_signatures(tmp_path, api_settings):
    api_settings(read_root=str(tmp_path))
    staged = tmp_path / "t1" / "prep" / "proj-1" / "q1" / "map.json"   # the project's MAP, as campaign:prepare stages it
    staged.parent.mkdir(parents=True)
    staged.write_bytes(b'{"map": "staged"}')
    sha = hashlib.sha256(staged.read_bytes()).hexdigest()
    r = _as("modeler-reviewer").post(URL, json={**MAP_APPROVAL, "record_sha256": sha}, headers=H)
    assert r.status_code == 201, r.text
    assert r.json()["record_sha256"] == sha


@pytest.mark.req("T-06")
def test_other_record_types_keep_todays_rule():
    body = {**MAP_APPROVAL, "record_type": "artifact", "record_id": "proj-1/x"}
    assert _as("modeler-curator").post(URL, json=body, headers=H).status_code == 201


# Record types signed on their own endpoint, each after that endpoint's own checks (the owner, 2026-12-10, T65): sent
# to `/signatures` instead, any member signed them on any bytes, and the signature register listed a forged escalation
# decision, MAP or intake confirmation beside the real ones.
OWN_ENDPOINT = {
    "escalation": "escalation:decide",
    "deviation": "/deviations",
    "map": "plan:sign",
    "map-deviation": "plan:sign",
    "intake-confirmation": ":confirm",
    "dataroom-publication": "dataroom/publish",
}


@pytest.mark.req("T-06")
@pytest.mark.parametrize("record_type", sorted(OWN_ENDPOINT))
def test_a_record_type_with_its_own_signing_endpoint_is_refused(record_type, tmp_path, api_settings):
    from modeler_project import FileProjectStore

    api_settings(read_root=str(tmp_path))
    body = {**MAP_APPROVAL, "record_type": record_type, "record_id": "proj-1/plan-v1"}
    r = _as("modeler-reviewer", "modeler-curator", acr="loa1").post(URL, json=body, headers=H)
    assert r.status_code == 422, r.text                          # before the step-up, whatever the signer's roles
    assert OWN_ENDPOINT[record_type] in r.json()["detail"]       # says where this record is signed
    assert not [e for e in FileProjectStore(str(tmp_path)).audit("t1").records() if e.event.action == "signature.create"]


@pytest.mark.req("T-06")
@pytest.mark.parametrize("record_type", ["Map", "map ", "map\u200b", "ＭＡＰ", "map_deviation", "intake_confirmation",
                                         "dataroom_publication", "Escalation"])
def test_a_lookalike_of_a_refused_record_type_is_refused_too(record_type, tmp_path, api_settings):
    # the register shows a record type with "-" and "_" as spaces: a variant would read as the real record there
    from modeler_project import FileProjectStore

    api_settings(read_root=str(tmp_path))
    body = {**MAP_APPROVAL, "record_type": record_type, "record_id": "proj-1/plan-v1"}
    r = _as("modeler-reviewer", acr="loa1").post(URL, json=body, headers=H)
    assert r.status_code == 422, r.text
    assert not [e for e in FileProjectStore(str(tmp_path)).audit("t1").records() if e.event.action == "signature.create"]
