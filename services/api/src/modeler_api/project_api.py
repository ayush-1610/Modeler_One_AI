"""The project start-up pipeline's shared API: phases, artifacts, version history, impact preview, audit (T-40).

Every phase of `docs/plans/2026-09-25-project-startup-pipeline.md` stores its output as versioned artifacts in a
`modeler_project.Workspace`; these endpoints let the web app show the phase rail, any artifact and its history, what
an edit would make stale before it is saved (plan §13.2), and the project's audit trail. The phase-specific routers
(brief, requirements, evidence, client data, inputs, plan) build on `workspace_for`.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from modeler_api.audit_masks import brief_changes, masked, withheld_events, withheld_files, without_withheld_cites
from modeler_api.config import get_settings
from modeler_api.deps import (  # noqa: F401 - re-exported: tests override project_api.get_project_store
    MiddLead,
    Reader,
    StoreDep,
    Writer,
    blinded_sources,
    blinding_view,
    get_project_store,
    hidden_paths,
    impact_view,
    model_risk,
    parse_kind,
    project_campaigns,
    project_record,
    redact,
    version_view,
    workspace_for,
)
from modeler_api.responses import answers, envelope
from modeler_api.views.common import ImpactView, VersionView
from modeler_api.views.project import Artifacts, AuditTrail, BlindingView, History, StaleArtifacts, Steps
from modeler_project import ArtifactKind, ArtifactRef
from modeler_project import blinding as blind
from modeler_project.datasets import ObservedDataset
from modeler_project.steps import project_steps
from modeler_storage.records import BlindingChoice, ProjectRecord

router = APIRouter(prefix="/api/v1", tags=["project-pipeline"])



@router.get("/projects/{project_id}/stale", **answers(StaleArtifacts))
def get_stale(project_id: str, principal: Reader, store: StoreDep) -> dict[str, Any]:
    """What was made from inputs that have since changed, with why. Where a project stands is its steps (below), read
    from what is filled and missing, never from approvals (D-27)."""
    ws = workspace_for(project_id, principal, store)
    return envelope({"stale": [{"ref": item.ref.model_dump(mode="json"), "reasons": list(item.reasons)}
                               for item in ws.stale()]})


@router.get("/projects/{project_id}/steps", **answers(Steps))
def get_steps(project_id: str, principal: Reader, store: StoreDep) -> dict[str, Any]:
    """Start, Inputs, Review & sign and Run, each done, waiting on the person, running or not started, from what is
    filled and what is missing (the redesign, D-27), never from an approval."""
    ws = workspace_for(project_id, principal, store)
    statuses = [str(c.get("status", "")) for c in project_campaigns(ws)]
    return envelope({"steps": [s.model_dump(mode="json") for s in project_steps(ws, statuses)]})


@router.get("/projects/{project_id}/artifacts", **answers(Artifacts))
def list_artifacts(project_id: str, principal: Reader, store: StoreDep, kind: str | None = None) -> dict[str, Any]:
    ws = workspace_for(project_id, principal, store)
    versions = ws.list(parse_kind(kind) if kind else None)
    return envelope({"artifacts": [version_view(ws, v, with_content=False) for v in versions]})


@router.get("/projects/{project_id}/artifacts/{kind}/{artifact_id}", **answers(VersionView))
def get_artifact(project_id: str, kind: str, artifact_id: str, principal: Reader, store: StoreDep,
                 version: int | None = None) -> dict[str, Any]:
    ws = workspace_for(project_id, principal, store)
    k = parse_kind(kind)
    found = ws.get(ArtifactRef(kind=k, id=artifact_id, version=version)) if version else ws.latest(k, artifact_id)
    if found is None:
        raise HTTPException(status_code=404, detail=f"no {kind}/{artifact_id}" + (f"@v{version}" if version else ""))
    view = version_view(ws, found)
    view["content"] = redact(ws, found.kind, found.content)
    if found.kind is ArtifactKind.BRIEF:      # no quote of a file D-15 withholds now (T92, D8), any version
        view["content"] = without_withheld_cites(view["content"], withheld_files(ws))
    return envelope(view)


@router.get("/projects/{project_id}/artifacts/{kind}/{artifact_id}/history", **answers(History))
def get_history(project_id: str, kind: str, artifact_id: str, principal: Reader, store: StoreDep) -> dict[str, Any]:
    ws = workspace_for(project_id, principal, store)
    k = parse_kind(kind)
    rows = ws.history(k, artifact_id)
    if not rows:
        raise HTTPException(status_code=404, detail=f"no {kind}/{artifact_id}")
    hidden = hidden_paths(ws, k, ws.latest(k, artifact_id).content)
    # a brief's history quotes no file D-15 withholds now (T92, D8): the words of a withheld citation in any version
    files = withheld_files(ws) if k is ArtifactKind.BRIEF else frozenset()
    versions = [ws.get(row["ref"]).content for row in rows] if files is None or files else []

    def changes(row: dict[str, Any]) -> list[dict[str, Any]]:
        shown = [{"path": c.path, "before": c.before, "after": c.after, "kind": c.kind} for c in row["changes"]
                 if not c.path.startswith(hidden)]
        return brief_changes(shown, versions, files) if k is ArtifactKind.BRIEF else shown

    return envelope({"versions": [
        {**{k: v for k, v in row.items() if k not in ("ref", "approvals", "changes", "status", "created_at")},
         "version": row["ref"].version, "status": row["status"].value, "created_at": row["created_at"].isoformat(),
         "approvals": [a.model_dump(mode="json") for a in row["approvals"]],
         "changes": changes(row)}
        for row in rows
    ]})


class ImpactRequest(BaseModel):
    kind: ArtifactKind
    id: str = Field(min_length=1)
    content: dict[str, Any]


@router.post("/projects/{project_id}/impact", **answers(ImpactView))
def preview_impact(project_id: str, body: ImpactRequest, principal: Reader, store: StoreDep) -> dict[str, Any]:
    """What saving `content` as the next version of `kind/id` would change and make stale. Saves nothing."""
    ws = workspace_for(project_id, principal, store)
    impact = impact_view(ws.impact(body.kind, body.id, body.content))
    if body.kind is ArtifactKind.BRIEF:       # what it would change, with no quote of a file D-15 withholds (T92, D8)
        latest = ws.latest(body.kind, body.id)
        impact["changes"] = brief_changes(impact["changes"], [latest.content if latest else {}, body.content],
                                          withheld_files(ws))
    return envelope(impact)


@router.get("/projects/{project_id}/audit", **answers(AuditTrail))
def get_audit(project_id: str, principal: Reader, store: StoreDep, limit: int = 200) -> dict[str, Any]:
    """This project's audit events (newest first) and whether the tenant's chain verifies: its artifacts' events, and the
    events on the project itself (its members, archiving and restoring)."""
    ws = workspace_for(project_id, principal, store)
    log = store.audit(ws.tenant_id)
    prefix = f"{project_id}/"
    events = [r for r in log.records() if r.event.resource_id.startswith(prefix) or r.event.resource_id == project_id]
    broken = log.verify()
    shown = events[-max(1, min(limit, 2000)):]
    # D-15 (T67): an event about a blinded study or a file holding its values has the digits of its reason, before and
    # after masked while the study is blinded, by the rule of the page it comes from (`audit_masks`). The chain keeps the
    # event as written: `chain_verifies` and `row_hash` are computed on it.
    withheld = withheld_events(ws, [r.event for r in shown])

    def view(e: Any) -> dict[str, Any]:
        hide = withheld(e)
        return {"before": masked(e.before), "after": masked(e.after), "reason": masked(e.reason)} if hide else {
            "before": e.before, "after": e.after, "reason": e.reason}

    return envelope({
        "chain_verifies": broken is None, "first_broken_index": broken,
        "events": [{"seq": r.event.seq, "occurred_at": r.event.occurred_at, "actor": r.event.actor,
                    "action": r.event.action, "resource_type": r.event.resource_type, "resource_id": r.event.resource_id,
                    **view(r.event), "row_hash": r.row_hash}
                   for r in reversed(shown)],
    })


# --- blinding (D-15): the views live in modeler_api.deps ------------------------------------------------------------


@router.get("/projects/{project_id}/blinding", **answers(BlindingView))
def get_blinding(project_id: str, principal: Reader, store: StoreDep) -> dict[str, Any]:
    return envelope(blinding_view(workspace_for(project_id, principal, store)))


class BlindingRequest(BaseModel):
    on: bool
    reason: str = Field(min_length=1)


@router.put("/projects/{project_id}/blinding", **answers(BlindingView))
def set_blinding(project_id: str, body: BlindingRequest, principal: MiddLead, store: StoreDep) -> dict[str, Any]:
    """The MIDD lead's choice for this project (D-15), with its reason, on the audit chain."""
    from modeler_storage.filestore import FileWriteStore

    ws = workspace_for(project_id, principal, store)
    project = project_record(ws)
    if project is None:
        raise HTTPException(status_code=404, detail="the project record is not in the read store")
    before = blind.setting(project, model_risk(ws))
    choice = BlindingChoice(on=body.on, reason=body.reason, by=principal.user_id, at=datetime.now(UTC).isoformat())
    record = ProjectRecord.model_validate({**project, "blinding": choice.model_dump()})
    FileWriteStore(get_settings().read_root).put_project(ws.tenant_id, record.stored())
    store.audit(ws.tenant_id).append(actor=principal.user_id, action="blinding.set", resource_type="project",
                                     resource_id=f"{project_id}/blinding", before=before["on"], after=body.on,
                                     reason=body.reason)
    return envelope(blinding_view(ws))


class RevealRequest(BaseModel):
    reason: str = Field(min_length=1)


@router.post("/projects/{project_id}/datasets/{dataset_id}:reveal", **answers(ObservedDataset))
def reveal_dataset(project_id: str, dataset_id: str, body: RevealRequest, principal: Writer,
                   store: StoreDep) -> dict[str, Any]:
    """A blinded dataset's values for one check (digitization, acceptance), with the reason on the audit chain."""
    ws = workspace_for(project_id, principal, store)
    version = ws.latest(ArtifactKind.DATASET, dataset_id)
    if version is None:
        raise HTTPException(status_code=404, detail=f"no dataset {dataset_id}")
    dataset = ObservedDataset.from_content(version.content)
    if blinded_sources(ws).holds(version.content):     # as the evidence withholds it (rounds 6 and 7)
        store.audit(ws.tenant_id).append(actor=principal.user_id, action="dataset.reveal", resource_type="dataset",
                                         resource_id=f"{project_id}/{dataset_id}@v{version.version}",
                                         after=version.sha256, reason=body.reason)
    return envelope(dataset.to_content())
