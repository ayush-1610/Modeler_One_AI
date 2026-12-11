"""P5 · model plan (plan §11, review layer L3; T-50): the planning canvas's API.

`GET /plan` creates the plan from the accepted P4 inputs on first read (the MS-01 default, exactly as `generate_map`)
and returns it with the live validator, the diff against the default, the "Overall Data" (studies, CPF parameters,
dissolution profiles) and the D1 / D2 views. Each change (a drop on D3, a fit, a structure choice, an acknowledgment,
a decision on an A5 proposal) is a new ModelPlan version with its reason; a person's change is userLocked. A5 drafts
in the background. `plan:sign` is refused while any violation is open; otherwise it generates the MAP from the plan,
takes the Part 11 signature from the token's step-up (no password, D-07: the MIDD lead, role modeler-reviewer), stages
the campaign inputs as `campaign:prepare` does, and approves the plan and the MAP (P5 gate). P6 starts the campaign.
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from modeler_api import agent_jobs, jobs
from modeler_api.auth import Principal, ensure_step_up, require_role
from modeler_api.compliance.signatures import SignatureMeaning, Signer, sign_after_step_up
from modeler_api.config import SettingsDep, get_settings
from modeler_api.deps import Reader, StoreDep, Writer, blinded_sources, blinded_studies, version_view, workspace_for
from modeler_api.execution import RunnerDep
from modeler_api.part11 import record_signature
from modeler_api.responses import answers, envelope
from modeler_api.run_guard import prep_folder
from modeler_api.views.plan import DraftStart, KidneyStart, PlacementPreview, PlanPage, PlanSigned, ReviewPage
from modeler_contracts.ports import CampaignRunner
from modeler_project import ArtifactKind, ProjectStore, Workspace
from modeler_project.brief import ProjectBrief, rating_disagreements
from modeler_project.dataroom.store import DataRoomStore
from modeler_project.dissolution_register import profiles as dissolution_profiles
from modeler_project.estimation import KidneyRead
from modeler_project.evidence_register import recheck_gfr_fraction
from modeler_project.inputs import MAIN as INPUTS_MAIN
from modeler_project.inputs import catalog_rows, current_cpf, inputs_ready, refresh_inputs
from modeler_project.inputs_view import study_rows
from modeler_project.map_artifact import MapArtifact, MapSignature, latest_map, record_signed_map, signed_map
from modeler_project.plan import (
    Deviation,
    ModelPlan,
    PlanError,
    acknowledge,
    blocking,
    build_default,
    campaign_cpf,
    current,
    decide_proposal,
    diff,
    gfr_ceiling,
    hold_fixed,
    keep_locked,
    map_from_plan,
    place,
    rebase,
    release,
    save,
    set_fit,
    set_group,
    set_structure,
    structure_from_brief,
    unlock,
    validate,
    with_kidney,
    workspace_gfr_ceiling,
)
from modeler_project.room_basis import room_basis
from pbpk_domain.campaign.map import MapDocument, MapStatus
from pbpk_domain.cpf.models import CPF
from pbpk_domain.kidney import KidneyReading

_log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1", tags=["plan"])
MiddLead = Annotated[Principal, Depends(require_role("modeler-reviewer"))]


def _inputs(ws: Workspace) -> tuple[CPF, list[dict[str, Any]], list[Any]]:
    ok, why = inputs_ready(ws)   # ready and current; no acceptance needed (D-27, redesign §3.2)
    if not ok:
        raise HTTPException(status_code=409, detail=why)
    ready = ws.latest(ArtifactKind.READINESS, INPUTS_MAIN)
    cpf = current_cpf(ws)
    catalog = ws.latest(ArtifactKind.STUDY_CATALOG, INPUTS_MAIN)
    rows = catalog_rows(ws)
    if cpf is None or not rows:
        raise HTTPException(status_code=409, detail="the inputs have no CPF or no study")
    return cpf, rows, [ws.latest(ArtifactKind.CPF, INPUTS_MAIN).ref, catalog.ref, ready.ref]


def _exploratory(ws: Workspace) -> bool:
    settings = get_settings()
    if not settings.read_root:
        return False
    from modeler_storage.filestore import FileReadStore

    project = FileReadStore(settings.read_root).get_project(ws.tenant_id, ws.project_id)
    return bool((project or {}).get("exploratory"))


def _brief(ws: Workspace) -> ProjectBrief | None:
    version = ws.latest(ArtifactKind.BRIEF, "main")
    return ProjectBrief.from_content(version.content) if version else None


def _ensure(ws: Workspace, by: str) -> tuple[Any, ModelPlan, CPF, list[dict[str, Any]]]:
    cpf, rows, refs = _inputs(ws)
    version, plan = current(ws)
    if plan is None:
        measured_fed = cpf.get("food.fed_solubility_factor") is not None
        plan = build_default(cpf, rows, structure_from_brief(_brief(ws), measured_fed_solubility=measured_fed,
                                                             room=room_basis(ws, blinded=blinded_studies(ws))))
        version = save(ws, plan, by=by, reason="the MS-01 default plan (split §3.3, stage plan, budgets)", derived_from=refs)
    return version, plan, cpf, rows


def _d1(cpf: CPF, plan: ModelPlan) -> dict[str, Any]:
    """D1 disposition: binding and distribution, then each elimination / transport pathway with its parameters."""
    def node(pid: str) -> dict[str, Any] | None:
        r = cpf.get(pid)
        if r is None:
            return None
        fit = plan.fits.get(pid)
        return {"id": pid, "value": r.value, "unit": r.unit, "status": r.status.value,
                "source": r.provenance.reference if r.provenance else None, "fit": fit.model_dump() if fit else None,
                "candidate_at": [st for st, ids in plan.fit_candidates.items() if pid in ids]}

    binding = [n for pid in ("bind.fu", "dist.bp_ratio", "bind.partner", "phys.logp") if (n := node(pid))]
    distribution = [n for r in cpf.parameters if r.id.startswith("dist.") and (n := node(r.id))]
    pathways: dict[str, dict[str, Any]] = {}
    for r in cpf.parameters:
        if r.engine_binding is None or not r.engine_binding.process:
            continue
        key = r.engine_binding.process
        lane = pathways.setdefault(key, {"process": key, "kind": "elimination" if r.id.startswith("elim.") else "transport"
                                         if r.id.startswith("transp.") else "other", "parameters": []})
        lane["parameters"].append(node(r.id))
    informed_by = [s.study_id for s in plan.studies if plan.placements[s.study_id].role == "S1"]
    return {"binding": binding, "distribution": distribution, "pathways": list(pathways.values()), "informed_by": informed_by}


def _d2(cpf: CPF, plan: ModelPlan, ws: Workspace) -> dict[str, Any]:
    """D2 absorption and formulation: one lane per formulation (solution, and each CPF formulation) with its studies."""
    from pbpk_domain.cpf.formulations import formulation_names

    absorption = [{"id": r.id, "value": r.value, "unit": r.unit, "status": r.status.value,
                   "fit": plan.fits[r.id].model_dump() if r.id in plan.fits else None,
                   "candidate_at": [st for st, ids in plan.fit_candidates.items() if r.id in ids]}
                  for r in cpf.parameters if r.id.startswith(("phys.solubility", "perm.intestinal", "food.", "elim.ehc"))]
    lanes = [{"name": "solution", "release": "dissolved (solution)", "parameters": [], "studies": [
        {"study_id": s.study_id, "food_state": s.food_state, "role": plan.placements[s.study_id].role}
        for s in plan.studies if s.route == "oral" and s.formulation in ("solution", "suspension")]}]
    for name in formulation_names(cpf):
        params = [{"id": r.id, "value": r.value, "unit": r.unit} for r in cpf.with_prefix(f"form.{name}")]
        kind = next((p["value"] for p in params if p["id"].endswith(".type")), "?")
        lanes.append({"name": name, "release": kind, "parameters": params, "studies": [
            {"study_id": s.study_id, "food_state": s.food_state, "role": plan.placements[s.study_id].role}
            for s in plan.studies if s.route == "oral" and s.formulation not in ("solution", "suspension")]})
    profiles = [{"id": p["id"], "label": p["label"], "release_model": p["release_model"]} for p in dissolution_profiles(ws)]
    return {"absorption": absorption, "lanes": lanes, "dissolution": profiles,
            "food_effect_in_question": plan.structure.food_effect_in_question,
            "measured_fed_solubility": plan.structure.measured_fed_solubility}


def _view(ws: Workspace, version, plan: ModelPlan, cpf: CPF, rows: list[dict[str, Any]]) -> dict[str, Any]:
    violations = validate(plan, cpf, rows, exploratory=_exploratory(ws))
    latest = latest_map(ws)
    return {
        "plan": plan.to_content(),
        "artifact": version_view(ws, version, with_content=False),
        "violations": [v.model_dump() for v in violations],
        "blocking": len(blocking(violations)),
        "diff": diff(plan),
        "overall_data": {
            "studies": [s.model_dump() | {"role": plan.placements[s.study_id].role,
                                          "userLocked": plan.placements[s.study_id].userLocked,
                                          "reason": plan.placements[s.study_id].reason,
                                          "rationale": plan.rationale.get(s.study_id, "")} for s in plan.studies],
            "parameters": [{"id": r.id, "value": r.value, "unit": r.unit, "status": r.status.value} for r in cpf.parameters],
        },
        "d1": _d1(cpf, plan),
        "d2": _d2(cpf, plan, ws),
        "map": ({**version_view(ws, latest[0], with_content=False), "campaign": latest[1].campaign,
                 "map_sha256": latest[1].map_sha256, "map_version": latest[1].map.get("version"),
                 "supersedes": latest[1].map.get("supersedes_sha256")} if latest else None),
        # D-14: once a MAP is signed, every change is a deviation that waits for the MIDD lead's signature
        "signed": bool(latest and latest[1].signed),
        "deviations": [d.model_dump(mode="json") for d in plan.deviations],
        "deviations_pending": len(plan.pending_deviations()),
        # with the project: the company's data permissions apply, as when A5 starts (P21)
        "agents": agent_jobs.agents_status("A5", ws=ws),
        "running": jobs.running(ws.store, ws.tenant_id, ws.project_id, "planning"),
        "kidney_running": jobs.running(ws.store, ws.tenant_id, ws.project_id, "kidney"),
        "gfr_ceiling": asdict(ceiling) if (ceiling := gfr_ceiling(plan, cpf)) else None,
    }


def _respond(ws: Workspace, by: str) -> dict[str, Any]:
    version, plan, cpf, rows = _ensure(ws, by)
    return envelope(_view(ws, version, plan, cpf, rows))


@router.get("/projects/{project_id}/plan", **answers(PlanPage))
def get_plan(project_id: str, principal: Writer, store: StoreDep) -> dict[str, Any]:
    return _respond(workspace_for(project_id, principal, store), principal.user_id)


@router.get("/projects/{project_id}/plan:view", **answers(PlanPage))
def read_plan(project_id: str, principal: Reader, store: StoreDep) -> dict[str, Any]:
    """Read-only view for viewers (the plan must exist)."""
    ws = workspace_for(project_id, principal, store)
    version, plan = current(ws)
    if plan is None:
        raise HTTPException(status_code=404, detail="no model plan yet")
    cpf, rows, _refs = _inputs(ws)
    return envelope(_view(ws, version, plan, cpf, rows))


@router.get("/projects/{project_id}/plan/review", **answers(ReviewPage))
def get_review(project_id: str, principal: Reader, store: StoreDep) -> dict[str, Any]:
    """Step 3 · Review & sign (redesign §3.3): every model input with its source, quote, grade, flags and who supplied
    it; the studies with their roles; the model risk; the budget split and the limitations as the MAP will carry them;
    the estimation plan with MS-01's proposed bounds, the validation plan and the tier's acceptance criteria (R4b);
    the applications the MAP pins with their inputs, and what the campaign does with each of the brief's (R4c).
    Read only: an input or a study is excluded through the Inputs routes, and the plan is changed on the canvas."""
    from modeler_project import review

    ws = workspace_for(project_id, principal, store)
    _version, plan = current(ws)
    if plan is None:
        raise HTTPException(status_code=404, detail="no model plan yet: it is built once the inputs are ready")
    cpf, rows, _refs = _inputs(ws)
    violations = validate(plan, cpf, rows, exploratory=_exploratory(ws))
    table = review.review_rows(ws)
    doc = review.campaign_map(plan, cpf, rows)
    brief = _brief(ws)
    structure = plan.structure
    studies = []
    for row in study_rows(ws, blinded_sources(ws).withholds):     # one rule for a study's values (round 6)
        placement = plan.placements.get(row["study_id"])
        studies.append({"study_id": row["study_id"], "role": placement.role if placement else None,
                        "role_by": placement.by if placement else None, "purpose": row["purpose"],
                        "origin": row["origin"], "blinded": row["blinded"], "excluded": row["excluded"],
                        "demographics": row["demographics"]})
    return envelope({
        "rows": table, "counts": review.counts(table), "studies": studies,
        "risk": {"tier": structure.model_risk, "set_here": "model_risk" in structure.locked,
                 "reason": structure.reasons.get("model_risk", ""),
                 "influence": brief.value("m15.influence_rating") if brief else None,
                 "consequence": brief.value("m15.consequence_rating") if brief else None,
                 "justification": brief.value("m15.risk_justification") if brief else None,
                 # a draft no person confirmed reads as None (DRAFTED is not a value)
                 "influence_text": brief.value("m15.influence") if brief else None,
                 "consequence_text": brief.value("m15.consequence") if brief else None,
                 # a rating kept against the intake agent's suggestion, with the person's reason (2026-11-02)
                 "kept": [asdict(d) for d in rating_disagreements(brief)] if brief else []},
        "budget_seconds": structure.campaign_budget_seconds,
        "stages": review.stage_budgets(plan, doc),
        "limitations": review.limitations(plan, cpf, violations, rows),
        "estimation": review.estimation_rows(plan, cpf, table),
        "fit_groups": review.fit_group_rows(plan),
        "bounds_rule": review.bounds_rule_view(),
        "s2_elimination": review.s2_elimination_view(plan),
        "kidney": {"running": jobs.running(ws.store, ws.tenant_id, ws.project_id, "kidney"),
                   "ceiling": asdict(ceiling) if (ceiling := gfr_ceiling(plan, cpf)) else None,
                   "read": plan.kidney.model_dump(mode="json") if plan.kidney else None},
        "validation": review.validation_plan(doc, studies),
        "acceptance": review.acceptance(plan, doc),
        # the Data room's suggestions for the VBE panel (B8), read only when a VBE crossover is pinned
        "applications": review.applications(plan, cpf, violations, room=room_basis(ws, blinded=blinded_studies(ws)) if any(
            a.template == "vbe-crossover" for a in structure.applications) else None),
        "application_support": review.application_support(plan, brief),
    })


def _signed_map(ws: Workspace) -> tuple[Any, MapDocument] | None:
    """The latest signed MAP (it carries a signature; a newer plan version makes it stale, not unsigned)."""
    signed = signed_map(ws)
    return (signed[0], signed[1].document()) if signed else None


def _deviation(ws: Workspace, plan: ModelPlan, *, kind: str, target: str, change: str, reason: str,
               by: str) -> ModelPlan:
    """After the MAP is signed, a change is a deviation (D-14): recorded on the plan, pending the MIDD lead's signature."""
    signed = _signed_map(ws)
    if signed is None:
        return plan
    record = Deviation(kind=kind, target=target, change=change, reason=reason, by=by, at=datetime.now(UTC),
                       against_map=signed[1].version)
    return plan.model_copy(update={"deviations": (*plan.deviations, record)})


def _change(ws: Workspace, principal: Principal, fn, reason: str, *, dry_run: bool = False,
            deviation: tuple[str, str, str] | None = None) -> dict[str, Any]:
    """Apply a canvas change. ``deviation`` = (kind, target, change): what the change is if the MAP is already signed
    (D-14); None for a view-only change (the layout), which never deviates."""
    version, plan, cpf, rows = _ensure(ws, principal.user_id)
    if ws.status(version).value == "STALE":
        raise HTTPException(status_code=409, detail="the inputs or the brief changed since this plan: bring it up to date (rebase) first")
    try:
        changed = fn(plan)
    except (PlanError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    signed = _signed_map(ws) is not None
    if dry_run:  # the canvas asks what a move would do before the person confirms it: nothing is saved
        return envelope({"violations": [v.model_dump() for v in validate(changed, cpf, rows, exploratory=_exploratory(ws))],
                         "diff": diff(changed), "deviation": signed and deviation is not None})
    if deviation is not None:
        kind, target, what = deviation
        changed = _deviation(ws, changed, kind=kind, target=target, change=what, reason=reason, by=principal.user_id)
    version = save(ws, changed, by=principal.user_id,
                   reason=f"MAP deviation (pending signature): {reason}" if signed and deviation else reason)
    return envelope(_view(ws, version, changed, cpf, rows))


class PlacementRequest(BaseModel):
    role: Literal["S1", "S2", "S3", "S5", "S6", "SELECTION", "SUPPORTIVE"]  # = modeler_project.plan.Role
    reason: str = Field(min_length=1)


@router.put("/projects/{project_id}/plan/placements/{study_id}", **answers(PlanPage | PlacementPreview))
def put_placement(project_id: str, study_id: str, body: PlacementRequest, principal: Writer, store: StoreDep,
                  dry_run: bool = False) -> dict[str, Any]:
    """A study dropped on a D3 node: placed by a person (userLocked), with the reason. ``dry_run`` validates only."""
    ws = workspace_for(project_id, principal, store)
    return _change(ws, principal, lambda p: place(p, study_id, body.role, by=principal.user_id, reason=body.reason),
                   f"{study_id} → {body.role}: {body.reason}", dry_run=dry_run,
                   deviation=("role", study_id, f"placed in {body.role}"))


@router.post("/projects/{project_id}/plan/placements/{study_id}:unlock", **answers(PlanPage | PlacementPreview))
def unlock_placement(project_id: str, study_id: str, principal: Writer, store: StoreDep, dry_run: bool = False) -> dict[str, Any]:
    """A study a person placed, given back to the MS-01 default ("Back to the MS-01 default" on Review & sign). ``dry_run``
    says what it would change (the validator, the diff, whether it is a MAP deviation) and saves nothing."""
    ws = workspace_for(project_id, principal, store)
    return _change(ws, principal, lambda p: unlock(p, study_id), f"{study_id} back to the MS-01 default", dry_run=dry_run,
                   deviation=("unlock", study_id, "back to the MS-01 default"))


class FitRequest(BaseModel):
    stages: list[str] = Field(min_length=1)
    lower: float
    upper: float
    scale: Literal["linear", "log"] = "linear"
    reason: str = Field(min_length=1)


@router.put("/projects/{project_id}/plan/fits/{parameter}", **answers(PlanPage))
def put_fit(project_id: str, parameter: str, body: FitRequest, principal: Writer, store: StoreDep) -> dict[str, Any]:
    ws = workspace_for(project_id, principal, store)
    fit = {"stages": tuple(body.stages), "lower": body.lower, "upper": body.upper, "scale": body.scale}
    return _change(ws, principal, lambda p: set_fit(p, parameter, fit, by=principal.user_id, reason=body.reason),
                   f"fit {parameter} in {', '.join(body.stages)}: {body.reason}",
                   deviation=("fit", parameter, f"fitted in {', '.join(body.stages)} [{body.lower:g}, {body.upper:g}] {body.scale}"))


class ReasonRequest(BaseModel):
    reason: str = Field(min_length=1)


@router.post("/projects/{project_id}/plan/fits/{parameter}:remove", **answers(PlanPage))
def remove_fit(project_id: str, parameter: str, body: ReasonRequest, principal: Writer, store: StoreDep) -> dict[str, Any]:
    """The person's fit taken back: the parameter is fixed again, or an MS-01 candidate within MS-01's default (D-37)."""
    ws = workspace_for(project_id, principal, store)
    return _change(ws, principal, lambda p: set_fit(p, parameter, None, by=principal.user_id, reason=body.reason),
                   f"{parameter}: the fit set by a person removed: {body.reason}",
                   deviation=("fit removed", parameter, "fixed, or within MS-01's default if it is a candidate"))


@router.post("/projects/{project_id}/plan/fits/{parameter}:hold", **answers(PlanPage))
def hold_fit(project_id: str, parameter: str, body: ReasonRequest, principal: Writer, store: StoreDep) -> dict[str, Any]:
    """An MS-01 candidate kept fixed: the diagnosis does not fit it within MS-01's default (D-37)."""
    ws = workspace_for(project_id, principal, store)
    return _change(ws, principal, lambda p: hold_fixed(p, parameter, by=principal.user_id, reason=body.reason),
                   f"{parameter} held fixed: {body.reason}", deviation=("fit held", parameter, "held fixed"))


@router.post("/projects/{project_id}/plan/fits/{parameter}:release", **answers(PlanPage))
def release_fit(project_id: str, parameter: str, body: ReasonRequest, principal: Writer, store: StoreDep) -> dict[str, Any]:
    """A held candidate back to MS-01's default: the diagnosis may fit it again (D-37)."""
    ws = workspace_for(project_id, principal, store)
    return _change(ws, principal, lambda p: release(p, parameter), f"{parameter} back to MS-01's default: {body.reason}",
                   deviation=("fit released", parameter, "within MS-01's default"))


class GroupRequest(BaseModel):
    members: list[str] = Field(min_length=2)
    lower: float = 0.1
    upper: float = 10.0
    scale: Literal["linear", "log"] = "log"
    split_source: str = Field(min_length=1)   # where the members' split comes from
    reason: str = Field(min_length=1)         # why they are fitted as one


@router.put("/projects/{project_id}/plan/groups/{name}", **answers(PlanPage))
def put_group(project_id: str, name: str, body: GroupRequest, principal: Writer, store: StoreDep) -> dict[str, Any]:
    """Estimated parameters fitted as one, through one factor (PI-4 B2): each at f x its start value, so their split
    is kept. Why, and where the split comes from, are required and signed with the MAP."""
    ws = workspace_for(project_id, principal, store)
    group = {"members": tuple(body.members), "lower": body.lower, "upper": body.upper, "scale": body.scale,
             "split_source": body.split_source}
    return _change(ws, principal, lambda p: set_group(p, name, group, by=principal.user_id, reason=body.reason),
                   f"group {name} ({', '.join(body.members)}) fitted as one: {body.reason}",
                   deviation=("group", name, (f"{', '.join(body.members)} fitted as one, factor "
                                              f"[{body.lower:g}, {body.upper:g}] {body.scale}; split from {body.split_source}")))


@router.post("/projects/{project_id}/plan/groups/{name}:remove", **answers(PlanPage))
def remove_group(project_id: str, name: str, body: ReasonRequest, principal: Writer, store: StoreDep) -> dict[str, Any]:
    """A group taken back: its members are fitted each on its own again."""
    ws = workspace_for(project_id, principal, store)
    return _change(ws, principal, lambda p: set_group(p, name, None, by=principal.user_id, reason=body.reason),
                   f"group {name} removed: {body.reason}",
                   deviation=("group removed", name, "its members fitted each on its own"))


class StructureRequest(BaseModel):
    key: Literal["objective", "context_of_use", "model_risk", "campaign_budget_seconds", "food_effect_in_question",
                 "measured_fed_solubility", "planned_applications", "applications", "internal_target_pe",
                 "s2_elimination"]
    value: Any
    reason: str = Field(min_length=1)


@router.put("/projects/{project_id}/plan/structure", **answers(PlanPage))
def put_structure(project_id: str, body: StructureRequest, principal: Writer, store: StoreDep) -> dict[str, Any]:
    """A structure choice; the default split depends on some of them, so non-locked placements follow the new default."""
    ws = workspace_for(project_id, principal, store)
    cpf, rows, _refs = _inputs(ws)

    def apply(plan: ModelPlan) -> ModelPlan:
        changed = set_structure(plan, body.key, body.value, by=principal.user_id, reason=body.reason)
        return rebase(changed, build_default(cpf, rows, changed.structure)).model_copy(update={"structure": changed.structure})

    return _change(ws, principal, apply, f"{body.key} = {body.value}: {body.reason}",
                   deviation=("structure", body.key, f"set to {body.value}"))


@router.post("/projects/{project_id}/plan/violations/{violation_id}:acknowledge", **answers(PlanPage))
def acknowledge_violation(project_id: str, violation_id: str, body: ReasonRequest, principal: Writer,
                          store: StoreDep) -> dict[str, Any]:
    ws = workspace_for(project_id, principal, store)
    return _change(ws, principal, lambda p: acknowledge(p, violation_id, by=principal.user_id, reason=body.reason),
                   f"acknowledged {violation_id}: {body.reason}",
                   deviation=("acknowledged", violation_id, "accepted as a limitation"))


class DecisionRequest(BaseModel):
    accept: bool
    reason: str = Field(min_length=1)


@router.post("/projects/{project_id}/plan/proposals/{proposal_id}:decide", **answers(PlanPage))
def decide(project_id: str, proposal_id: str, body: DecisionRequest, principal: Writer, store: StoreDep) -> dict[str, Any]:
    ws = workspace_for(project_id, principal, store)
    return _change(ws, principal,
                   lambda p: decide_proposal(p, proposal_id, accept=body.accept, by=principal.user_id, reason=body.reason),
                   f"{'accepted' if body.accept else 'rejected'} {proposal_id}: {body.reason}",
                   deviation=("proposal", proposal_id, "accepted" if body.accept else "rejected"))


class LayoutRequest(BaseModel):
    layout: dict[str, dict[str, float]]


@router.put("/projects/{project_id}/plan/layout", **answers(PlanPage))
def put_layout(project_id: str, body: LayoutRequest, principal: Writer, store: StoreDep) -> dict[str, Any]:
    ws = workspace_for(project_id, principal, store)
    return _change(ws, principal, lambda p: p.model_copy(update={"layout": body.layout}), "canvas layout")


@router.post("/projects/{project_id}/plan:rebase", **answers(PlanPage))
def rebase_plan(project_id: str, principal: Writer, store: StoreDep) -> dict[str, Any]:
    """New inputs (P4 changed) or a brief edit: the default is recomputed and the structure read again from the brief,
    a person's choices are kept, new studies are marked."""
    ws = workspace_for(project_id, principal, store)
    version, plan, _cpf, _rows = _ensure(ws, principal.user_id)
    cpf, rows, refs = _inputs(ws)
    from_brief = structure_from_brief(_brief(ws), measured_fed_solubility=cpf.get("food.fed_solubility_factor") is not None,
                                      room=room_basis(ws, blinded=blinded_studies(ws)))
    fresh = build_default(cpf, rows, keep_locked(plan.structure, from_brief))
    rebased = _deviation(ws, rebase(plan, fresh), kind="rebase", target="inputs", by=principal.user_id,
                         change="re-placed on the current inputs (a person's choices kept, new studies placed by default)",
                         reason="the model inputs or the brief changed after the MAP was signed")
    version = save(ws, rebased, by=principal.user_id, reason="rebased on the current inputs", derived_from=refs)
    return envelope(_view(ws, version, ModelPlan.from_content(version.content), cpf, rows))


# --- A5 ---------------------------------------------------------------------------------------------------------


def run_planning_job(store: ProjectStore, tenant_id: str, project_id: str, *, model, max_turns: int = 20,
                     exploratory: bool = False) -> dict[str, Any]:
    ws = Workspace(store, tenant_id, project_id)
    _version, plan, cpf, rows = _ensure(ws, "system")
    run = agent_jobs.AgentRun(store.root, tenant_id=tenant_id, project_id=project_id,  # type: ignore[attr-defined]
                              agent="A5-planning", model=model, max_turns=max_turns)
    brief = _brief(ws)
    ctx, outcome = agent_jobs.planning(model, plan=plan, cpf=cpf, rows=rows, actor=run.actor, exploratory=exploratory,
                                       drug=brief.drug_name if brief else cpf.compound, max_turns=max_turns,
                                       log_step=run.log_step)
    # the plan may have changed while the agent worked: apply its rationales and proposals to the latest version
    _v, latest = current(ws)
    merged = latest.model_copy(update={
        "rationale": {**latest.rationale, **ctx.plan.rationale},
        "proposals": (*latest.proposals, *[p for p in ctx.plan.proposals if p.id not in {q.id for q in latest.proposals}
                                          and not (p.kind == "role" and latest.placements[p.target].userLocked)]),
    })
    save(ws, merged, by=ctx.actor, reason=f"A5 draft: {ctx.explained} rationales, {len(ctx.proposed)} proposals")
    summary = {"explained": ctx.explained, "proposed": ctx.proposed, "refused": ctx.refused, "summary": outcome.final_text[:2000],
               "error": outcome.error}
    run.finish(outcome, summary)
    return {"run_id": run.run_id, "status": outcome.status, **summary}


@router.post("/projects/{project_id}/plan:draft", status_code=202, **answers(DraftStart))
def start_draft(project_id: str, principal: Writer, store: StoreDep) -> dict[str, Any]:
    ws = workspace_for(project_id, principal, store)
    _ensure(ws, principal.user_id)
    # through the company's data permissions: A5 is sent the project's CPF and plan, drawn from the client's files
    model = agent_jobs.require_project_model("agents are off: the MS-01 default stands; explain changes yourself", "A5", ws)
    exploratory = _exploratory(ws)

    def job() -> None:
        run_planning_job(store, principal.tenant_id, project_id, model=model, exploratory=exploratory)

    jobs.start(store, principal.tenant_id, project_id, "planning", job, by=principal.user_id, busy="A5 is already drafting",
               name=f"plan-{project_id}")
    return envelope({"status": "RUNNING"})


# --- the individuals' kidneys, read from PK-Sim before signing (T37) -------------------------------------------


def run_kidney_read(store: ProjectStore, tenant_id: str, project_id: str, runner: CampaignRunner, *, by: str,
                    exploratory: bool = False) -> KidneyRead:
    """Build every study's simulated individual of the draft MAP on the engine, read back its GFR, kidney blood flow and
    hematocrit, and keep them with the plan (its latest version): the GFR fraction's ceiling (MS-01 v1.4 §2.2). A study
    not read, or an engine that is not real PK-Sim, leaves the plan without a ceiling, and the reading says why."""
    ws = Workspace(store, tenant_id, project_id)
    _version, plan, cpf, rows = _ensure(ws, by)
    studies = tuple(s.study_id for s in plan.studies)
    try:
        doc = map_from_plan(plan, cpf, rows, exploratory=exploratory)
        answer = runner.read_kidneys(cpf_json=campaign_cpf(plan, cpf).model_dump_json(), map_json=doc.model_dump_json(),
                                     tenant_id=tenant_id, job_id=f"kidney-{project_id}-{_version.version}")
    except Exception as exc:  # noqa: BLE001 - kept with the plan, so the page says why there is no ceiling
        answer = {"individuals": {}, "problems": [f"not read: {exc}"], "engine_kind": "unknown", "engine": "",
                  "read_at": datetime.now(UTC).isoformat(timespec="seconds")}
    read = KidneyRead(studies=studies, individuals={sid: KidneyReading(**k) for sid, k in answer["individuals"].items()},
                      problems=tuple(answer["problems"]), engine_kind=answer["engine_kind"], engine=answer["engine"],
                      read_at=answer["read_at"], by=by)
    _v, latest = current(ws)
    # after the MAP is signed the reading changes the GFR fraction's bounds: a deviation, signed like any other (D-14)
    kept = _deviation(ws, with_kidney(latest, read), kind="kidney", target="elim.renal.gfr_fraction", by=by,
                      change=f"the simulated individuals' kidneys read from {read.engine_kind}: the GFR fraction's ceiling",
                      reason="the individuals were read from PK-Sim after the MAP was signed")
    save(ws, kept, by=by,
         reason=f"the simulated individuals' kidneys read from {read.engine_kind} ({len(read.individuals)} of {len(studies)})")
    # the GFR fraction's flags raised before this reading, against the registry's [0, 10], are re-checked against the
    # ceiling the project has now: the evidence register's and the room's slot verdicts (T45)
    # (kept apart from the reading: a failed re-check never fails the reading that is already saved)
    try:
        if recheck_gfr_fraction(ws, by=by):
            refresh_inputs(ws, by=by)          # the inputs follow every change to the evidence (redesign §3.2)
        room = DataRoomStore(ws)
        if room.available:
            agent_jobs.recheck_slot_bounds(room, gfr_ceiling=workspace_gfr_ceiling(ws))
    except Exception:  # noqa: BLE001 - logged; the flags stay as they were and the next reading re-checks them
        _log.exception("the GFR fraction's flags were not re-checked after the kidney reading of %s", project_id)
    return read


@router.post("/projects/{project_id}/plan:read-kidneys", status_code=202, **answers(KidneyStart))
def start_kidney_read(project_id: str, principal: Writer, store: StoreDep, runner: RunnerDep) -> dict[str, Any]:
    """Read the simulated individuals' GFR and renal plasma flow from PK-Sim, for the GFR fraction's ceiling (T37): one
    engine job builds every study's individual. Refused while the plan has a blocking violation (no MAP to read from)."""
    ws = workspace_for(project_id, principal, store)
    _version, plan, cpf, rows = _ensure(ws, principal.user_id)
    exploratory = _exploratory(ws)
    try:
        map_from_plan(plan, cpf, rows, exploratory=exploratory)
    except PlanError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    def job() -> None:
        run_kidney_read(store, principal.tenant_id, project_id, runner, by=principal.user_id, exploratory=exploratory)

    jobs.start(store, principal.tenant_id, project_id, "kidney", job, by=principal.user_id,
               busy="the individuals are already being read from PK-Sim", name=f"kidney-{project_id}")
    return envelope({"status": "RUNNING"})


# --- approve and sign -------------------------------------------------------------------------------------------


class SignRequest(BaseModel):
    note: str = ""


@router.post("/projects/{project_id}/plan:sign", **answers(PlanSigned))
def sign_plan(project_id: str, body: SignRequest, principal: MiddLead, store: StoreDep,
              settings: SettingsDep) -> dict[str, Any]:
    """Approve and sign: the MAP generated from the plan, signed (Part 11, step-up), and the campaign inputs staged."""
    from modeler_api.studies import observed_from_studies
    from modeler_project import review
    from modeler_storage.filestore import FileWriteStore

    ws = workspace_for(project_id, principal, store)
    version, plan, cpf, rows = _ensure(ws, principal.user_id)
    if ws.status(version).value == "STALE":
        raise HTTPException(status_code=409, detail="the inputs or the brief changed since this plan: rebase it first")
    previous = _signed_map(ws)
    pending = plan.pending_deviations()
    if previous is not None and not pending:
        raise HTTPException(status_code=409, detail=f"MAP v{previous[1].version} is signed and the plan has not changed since")
    exploratory = _exploratory(ws)
    try:
        # each value's source grade, as the review shows it: MS-01's "more reliable source" for a non-identifiable pair
        doc = map_from_plan(plan, cpf, rows, exploratory=exploratory, grades=review.grades(review.review_rows(ws)))
    except PlanError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if previous is not None:
        # D-14: the deviations make a new MAP version that supersedes the signed one and states each change
        old = previous[1]
        lines = tuple(f"Deviation from MAP v{d.against_map} ({d.kind}, {d.target}): {d.change}. Reason: {d.reason}"
                      for d in pending)
        doc = doc.model_copy(update={"version": old.version + 1, "supersedes_sha256": old.content_sha256(),
                                     "status": MapStatus.DRAFT, "signature": None,
                                     "split_rationale": (*doc.split_rationale, *lines),
                                     "split_limitations": (*doc.split_limitations, *lines)})
    if not settings.read_root:
        raise HTTPException(status_code=503, detail="Campaign inputs need a read root. Set MODELER_READ_ROOT.")
    ensure_step_up(principal)  # the signature comes from the token's recent step-up, never a password
    content_sha = doc.content_sha256()
    signature = sign_after_step_up(
        signer=Signer(user_id=principal.user_id, printed_name=principal.printed_name), meaning=SignatureMeaning.APPROVED,
        record_type="map-deviation" if previous else "map", record_id=f"{project_id}/plan-v{version.version}",
        record_sha256=content_sha, acr=principal.acr or "")
    record_signature(settings, principal.tenant_id, signature)
    signed = doc.sign(printed_name=principal.printed_name, signature_id=signature.signature_id)
    if pending:  # the deviations now carry their signature and the MAP version that holds them
        marked = tuple(d.model_copy(update={"signature_id": signature.signature_id, "signed_map": signed.version})
                       if d.signature_id is None else d for d in plan.deviations)
        plan = plan.model_copy(update={"deviations": marked})
        version = save(ws, plan, by=principal.user_id, reason=f"{len(pending)} deviation(s) signed into MAP v{signed.version}")

    # the campaign's inputs, staged like campaign:prepare: the campaign CPF (with the plan's fit policies), the
    # signed MAP, and the observed PK of the judged studies (with their origin)
    write = FileWriteStore(settings.read_root)
    prep = prep_folder(project_id, f"plan-v{version.version}")
    run_cpf = campaign_cpf(plan, cpf)
    cpf_bytes = run_cpf.model_dump_json().encode("utf-8")
    map_bytes = signed.model_dump_json().encode("utf-8")
    mw = cpf.get("phys.mw")
    observed = observed_from_studies([r for r in rows if r.get("profile")], mw.numeric_value if mw else None)
    cpf_path = write.materialize(principal.tenant_id, f"{prep}/cpf.json", cpf_bytes)
    map_path = write.materialize(principal.tenant_id, f"{prep}/map.json", map_bytes)
    observed_path = write.materialize(principal.tenant_id, f"{prep}/observed.json",
                                      json.dumps(observed, ensure_ascii=False).encode("utf-8"))
    from modeler_contracts.runs import CAMPAIGN_STAGES

    campaign = {"compound": cpf.compound, "map_id": f"map-{project_id}-v{signed.version}",
                "cpf_uri": cpf_path.as_uri(), "cpf_sha256": hashlib.sha256(cpf_bytes).hexdigest(),
                "map_uri": map_path.as_uri(), "observed_uri": observed_path.as_uri(),
                # SM only when the MAP plans it (a model system with metabolite data, MS-01 v1.3)
                "stages": [s for s in CAMPAIGN_STAGES if s != "SM" or any(p.stage == "SM" for p in signed.stage_plan)],
                "question": plan.structure.objective, "model_risk": plan.structure.model_risk}
    artifact = MapArtifact(map=json.loads(map_bytes), map_sha256=content_sha,
                           signature=MapSignature(signature_id=signature.signature_id,
                                                  manifestation=signature.manifestation()),
                           campaign=campaign)
    map_version = record_signed_map(ws, artifact, derived_from=[version.ref], actor=principal.user_id,
                                    reason=f"MAP v{signed.version} from plan v{version.version}"
                                    + (f" ({len(pending)} deviation(s), superseding v{previous[1].version})" if previous else ""))
    for ref in (version.ref, map_version.ref):
        ws.approve(ref, by=principal.user_id, printed_name=principal.printed_name, meaning="Approved",
                   signature_id=signature.signature_id, note=body.note)
    return envelope(_view(ws, version, plan, cpf, rows) | {"signature": {"signature_id": signature.signature_id,
                                                                        "manifestation": signature.manifestation()}})
