"""Campaign-facing endpoints: start a campaign (task T-17 <-> T-16/T-13 API surface).

Starting a campaign requires an authenticated project member (T-06) and runs it through the configured execution
backend: the single-node ``local`` executor in-process (the no-Docker path — no Temporal needed) or the Temporal
cluster (``temporal``). The MAP comes from the plan canvas (`plan_api`), which generates, persists and signs it;
`map:generate`, a stateless MAP from a client-supplied CPF, is retired (the console redesign's slice 9).
"""

from __future__ import annotations

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from modeler_api.auth import Principal, require_project, require_role
from modeler_api.config import SettingsDep
from modeler_api.execution import RunnerDep
from modeler_api.responses import answers_without_envelope
from modeler_api.run_guard import one_campaign_at_a_time, require_cpf_matches_map, require_signed_limits, require_signed_map
from modeler_api.views.campaigns import CampaignStarted

router = APIRouter(prefix="/api/v1", tags=["campaigns"])

Author = Annotated[Principal, Depends(require_role("modeler-curator", "modeler-reviewer"))]


class CampaignStartRequest(BaseModel):
    compound: str = Field(min_length=1)
    map_id: str = Field(min_length=1)
    cpf_uri: str = Field(min_length=1)
    cpf_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    map_uri: str = ""
    observed_uri: str = ""
    system_uri: str = ""      # a model system staged by campaign:prepare ("" for a single compound)
    system_sha256: str = ""
    question: str = ""
    model_risk: Literal["low", "medium", "high"]  # the signed MAP's ICH M15 tier: required, never assumed
    stages: list[str] | None = None
    stage_budgets_seconds: dict[str, int] = Field(default_factory=dict)  # development only: the signed MAP decides


@router.post("/projects/{project_id}/campaigns", status_code=202, **answers_without_envelope(CampaignStarted))
async def start_campaign(project_id: str, request: CampaignStartRequest, principal: Author,
                         settings: SettingsDep, runner: RunnerDep) -> dict[str, Any]:
    """Start a modeling campaign through the configured execution backend (local single-node, or Temporal). Outside
    development, only on a MAP a person signed and on the CPF it signed; on one server, only when no other campaign of
    the project is under way, whichever page asks (409; `modeler_api.run_guard`)."""
    require_project(project_id, principal)
    require_signed_map(settings, principal.tenant_id, project_id, request.map_uri)
    require_signed_limits(request.stage_budgets_seconds)
    require_cpf_matches_map(request.cpf_uri, request.map_uri)

    from modeler_contracts.runs import CAMPAIGN_STAGES, CampaignRequest

    campaign_id = f"camp_{uuid.uuid4().hex}"
    campaign_request = CampaignRequest(
        campaign_id=campaign_id, tenant_id=principal.tenant_id, compound=request.compound, map_id=request.map_id,
        cpf_uri=request.cpf_uri, cpf_sha256=request.cpf_sha256, map_uri=request.map_uri, observed_uri=request.observed_uri,
        system_uri=request.system_uri, system_sha256=request.system_sha256,
        stages=request.stages or list(CAMPAIGN_STAGES), stage_budgets_seconds=request.stage_budgets_seconds,
    )

    if settings.execution_backend == "temporal":
        if not settings.temporal_address:
            raise HTTPException(status_code=503, detail="Campaign orchestration is not configured. Set MODELER_TEMPORAL_ADDRESS.")
        from temporalio.client import Client

        client = await Client.connect(settings.temporal_address, namespace=settings.temporal_namespace)
        await client.start_workflow(
            "ModelingCampaignWorkflow", campaign_request, id=campaign_id, task_queue="orchestrator",
        )
        return {"campaign_id": campaign_id, "status": "QUEUED", "status_url": f"/api/v1/campaigns/{campaign_id}"}

    # local backend: run single-node in-process (no Temporal). Requires a read root for the monitor artifacts. The
    # campaign's first monitor record is written before `start` returns, so the id handed out is already readable.
    if not settings.read_root:
        raise HTTPException(status_code=503, detail="Local execution needs a read root. Set MODELER_READ_ROOT.")
    with one_campaign_at_a_time(settings, principal.tenant_id, project_id):
        runner.start(campaign_request, read_root=settings.read_root, project=project_id,
                     question=request.question, model_risk=request.model_risk)
    return {"campaign_id": campaign_id, "status": "QUEUED", "status_url": f"/api/v1/campaigns/{campaign_id}"}
