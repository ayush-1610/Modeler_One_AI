"""Electronic-signature endpoint over the OIDC step-up (task T-06).

A signature is accepted only from an authenticated principal who is a member of the project and whose token
proves a recent step-up (acr=loa2, auth_time within 300 s). The signature binds to the record's SHA-256. A MAP's
approval (`map_approval`) also needs the MIDD lead's role, as `plan:sign` does (T64), and must name a MAP of this
project ("{project_id}/…") whose bytes the project staged (T65). A record type signed on its own endpoint (an
escalation decision, a deviation, a MAP signed in the model plan, an intake confirmation, the Data room's publication) is
refused here (T65, the owner 2026-12-10).
"""

from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from modeler_api.auth import CurrentPrincipal, ensure_step_up, require_project
from modeler_api.compliance.signatures import SignatureMeaning, Signer, sign_after_step_up
from modeler_api.config import Settings, SettingsDep
from modeler_api.deps import Reader, StoreDep, project_campaigns, workspace_for
from modeler_api.part11 import record_signature
from modeler_api.responses import answers, answers_without_envelope, envelope
from modeler_api.run_guard import staged_map
from modeler_api.views.campaigns import SignatureCreated, SignatureRegister

router = APIRouter(prefix="/api/v1", tags=["signatures"])


class SignatureRequest(BaseModel):
    meaning: SignatureMeaning
    record_type: str = Field(min_length=1)
    record_id: str = Field(min_length=1)
    record_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


# Record types only one role may sign here. A MAP's approval (`map_approval`, the signature `run_guard.map_signed`
# accepts) is a MIDD lead's, as `plan:sign` requires (T64, the owner 2026-12-10): without this, a curator who owns the
# project approved their own MAP through this endpoint. Every other type accepted here keeps a member's signature.
SIGNER_ROLE = {"map_approval": "modeler-reviewer"}

# Record types signed only on their own endpoint, after that endpoint's checks (T65, the owner 2026-12-10). Sent here,
# any member signed them on any bytes: the signature register listed the forged escalation decision, MAP or intake
# confirmation beside the real ones. The value says where each is signed. `map_approval` and free-form types stay.
OWN_ENDPOINT = {
    "escalation": "POST /campaigns/{campaign_id}/stages/{stage}/escalation:decide or escalation:resolve",
    "deviation": "POST /campaigns/{campaign_id}/deviations",
    "map": "POST /projects/{project_id}/plan:sign (Review & sign)",
    "map-deviation": "POST /projects/{project_id}/plan:sign (Review & sign)",
    "intake-confirmation": "POST /projects/{project_id}/delivery/…:confirm",
    "dataroom-publication": "POST /projects/{project_id}/dataroom/publish",
}

# A record type is lowercase ASCII, as every caller sends it: the register shows it with "-" and "_" as spaces, so a
# variant ("Map", "map ", a zero-width or full-width character, "map_deviation") would read there as a refused type.
_RECORD_TYPE = re.compile(r"^[a-z][a-z0-9_-]*$")

# The refusals `create_signature` answers, for the API contract (docs/api/openapi.json): the contract only describes
# them, it changes no answer. Each body is FastAPI's `{"detail": …}`; a step-up refusal's detail carries a `code`.
_DETAIL_TEXT = {"type": "object", "required": ["detail"], "properties": {"detail": {"type": "string"}}}
_REFUSALS: dict[int | str, dict[str, Any]] = {
    403: {"description": "Refused before anything is signed: the caller is not a member of the project; a "
                         "`map_approval` signer lacks the `modeler-reviewer` role (checked before the step-up); or the "
                         "token has no recent step-up (`detail.code` STEP_UP_REQUIRED or STEP_UP_STALE).",
          "content": {"application/json": {"schema": {
              "type": "object", "required": ["detail"], "properties": {"detail": {"anyOf": [
                  {"type": "string"},
                  {"type": "object", "required": ["code", "message"],
                   "properties": {"code": {"type": "string", "enum": ["STEP_UP_REQUIRED", "STEP_UP_STALE"]},
                                  "message": {"type": "string"}}}]}}}}}},
    409: {"description": "A `map_approval` signs bytes this project did not stage, or that changed since it was "
                         "prepared.",
          "content": {"application/json": {"schema": _DETAIL_TEXT}}},
    422: {"description": "The request is invalid (`detail` lists the fields), or refused (`detail` says why): the record "
                         "type is not lowercase letters, digits, \"-\" and \"_\"; the record type is signed only on its own "
                         "endpoint (escalation, deviation, map, map-deviation, intake-confirmation, "
                         "dataroom-publication, and their \"_\" spellings); or a `map_approval`'s record id does not "
                         "name this project's MAP.",
          "content": {"application/json": {"schema": {
              "type": "object", "required": ["detail"], "properties": {"detail": {"anyOf": [
                  {"type": "string"},
                  {"type": "array", "items": {"$ref": "#/components/schemas/ValidationError"}}]}}}}}},
}


@router.post("/projects/{project_id}/signatures", status_code=201, responses=_REFUSALS,
             **answers_without_envelope(SignatureCreated))
def create_signature(project_id: str, request: SignatureRequest, principal: CurrentPrincipal, settings: SettingsDep) -> dict:
    require_project(project_id, principal)   # 403 for a project the principal is not a member of
    # before the step-up, as the role is
    if not _RECORD_TYPE.match(request.record_type):
        raise HTTPException(status_code=422, detail="A record type is lowercase letters, digits, \"-\" and \"_\", "
                                                    "starting with a letter.")
    own = OWN_ENDPOINT.get(request.record_type.replace("_", "-"))
    if own is not None:
        raise HTTPException(status_code=422, detail=f"A \"{request.record_type}\" record is signed only on {own}, "
                                                    "not here.")
    role = SIGNER_ROLE.get(request.record_type)
    if role is not None and role not in principal.roles:
        # before the step-up: a person who may not sign is not asked to confirm their identity first
        raise HTTPException(status_code=403, detail="Only a MIDD lead (the reviewer role) approves a MAP, as signing it "
                                                    "on Review & sign requires.")
    if request.record_type == "map_approval":
        _require_projects_map(settings, principal.tenant_id, project_id, request)
    ensure_step_up(principal)                # 403 STEP_UP_REQUIRED / STEP_UP_STALE
    signature = sign_after_step_up(
        signer=Signer(user_id=principal.user_id, printed_name=principal.printed_name),
        meaning=request.meaning, record_type=request.record_type, record_id=request.record_id,
        record_sha256=request.record_sha256, acr=principal.acr or "",
    )
    record_signature(settings, principal.tenant_id, signature)
    return {
        "signature_id": signature.signature_id,
        "manifestation": signature.manifestation(),
        "record_sha256": signature.record_sha256,
        "auth_method": signature.auth_method,
        "signed_by": principal.user_id,
    }


def _require_projects_map(settings: Settings, tenant_id: str, project_id: str, request: SignatureRequest) -> None:
    """A MAP's approval names one of this project's MAPs and signs bytes the project staged (T65). The campaign start
    accepts only a signature recorded under its own project (`run_guard.map_signed`); without this, a reviewer of one
    project could approve another project's MAP in the same company by its hash. Checked before the step-up, as the
    role is."""
    if not request.record_id.startswith(f"{project_id}/"):
        raise HTTPException(status_code=422, detail=f"A MAP's approval names this project's MAP: its record id is "
                                                    f"\"{project_id}/<map id>\".")
    if not staged_map(settings, tenant_id, project_id, request.record_sha256):
        raise HTTPException(status_code=409, detail="This is not a MAP this project staged, or it changed since it was "
                                                    "prepared. Prepare the campaign again and approve the MAP it shows.")


# an escalation decision signs "{campaign_id}-{stage}" (`escalations.resolve_escalation`)
_DECISION = re.compile(r"^(?P<campaign>.+)-(?P<stage>S\d+|SJ)$")


@router.get("/projects/{project_id}/signatures", **answers(SignatureRegister))
def get_signatures(project_id: str, principal: Reader, store: StoreDep) -> dict[str, Any]:
    """The signatures given on this project's records (R-N09), newest first: every `signature.create` event of the
    company's audit chain whose record is the project's (its id starts with the project's: an intake confirmation, the
    MAP and its deviations, the Data room's publication) or a decision on one of its campaigns' escalations (signed as
    "{campaign_id}-{stage}"), which the project's audit trail, filtered by the project's prefix, does not list."""
    ws = workspace_for(project_id, principal, store)
    log = store.audit(ws.tenant_id)
    prefix = f"{project_id}/"
    campaigns = {c["id"] for c in project_campaigns(ws)}

    def mine(record_type: str, record_id: str) -> bool:
        if record_id == project_id or record_id.startswith(prefix):
            return True
        decision = _DECISION.match(record_id) if record_type == "escalation" else None
        return decision is not None and decision["campaign"] in campaigns

    rows = []
    for r in log.records():
        event = r.event
        if event.action != "signature.create" or not mine(event.resource_type, event.resource_id):
            continue
        after = event.after or {}
        manifestation = event.reason or ""
        rows.append({"signature_id": str(after.get("signature_id", "")), "signer_id": event.actor,
                     "printed_name": manifestation.split(" | ", 1)[0] or None if " | " in manifestation else None,
                     "meaning": str(after.get("meaning", "")), "record_type": event.resource_type,
                     "record_id": event.resource_id, "record_sha256": str(after.get("record_sha256", "")),
                     "signed_at": str(event.occurred_at), "manifestation": manifestation, "seq": event.seq})
    return envelope({"chain_verifies": log.verify() is None, "signatures": list(reversed(rows))})
