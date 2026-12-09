"""The gap view (task T10) and the review queue (task T17), docs/plans/2026-12-05-slot-first-data-room.md, decisions 3, 5, 7.

``GET /projects/{id}/slots``: one row per slot of the catalog, in its order and grouped by building block, with how the
project's CPF fills it (``pbpk_domain.slots.state.slot_states``): its state, value, source and reason. Read-only; a
project with no CPF yet answers every slot as it stands against an empty one.

The single source of readiness (T51, the owner's decision 2026-12-09): ``required`` and ``gate`` are the T11 gate's own
answer for this project (`modeler_project.slot_readiness`, the function Inputs' readiness calls): its routes (the study
records', else the room's products', else any), its question, the study-level, listed and S0 rules. A study-level slot
(Administration, Events, Individual, a formulation's release) is read from each arm's study record (``arms``), and a fed
arm with no meal named shows the PK-Sim default meal the MAP gives it.

The review (T17): a slot a slot agent filled carries ``review``: the candidate and the verifier's public values side by
side, the outcome (matched / differs / not found / not checked / unavailable) and the person's choice
(`modeler_project.dataroom.slot_review`). ``POST .../slots/{slot_id}/choose`` takes a person's [Accept] or pick: their
room decision, written to the CPF as theirs. ``POST .../slots:verify`` runs the verifier (T15, with T38's public
lookups) on the stored candidates in the background. The agents' candidates never reach the CPF but by a person's
choice. The choose route lives here, not in `dataroom_api`, because it answers this page.

Every block (T43): the Administration, Events and Individual slots are reviewed too. Their choice is the person's room
decision only (`review.lands` "decision"; the CPF holds compound parameters): the study records the send would write
are shown beside it per arm (`review.study`), and an arm that holds another value (`review.study_differs`) blocks the
send until the person keeps the study record's value (option `study`) or changes the study.
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from modeler_api import agent_jobs, jobs
from modeler_api.deps import Reader, StoreDep, Writer, blinded_sources, workspace_for
from modeler_api.responses import answers, envelope
from modeler_api.room_cache import room_of
from modeler_api.views.common import View
from modeler_project import ProjectStore, Workspace
from modeler_project.dataroom.slot_review import (
    BLOCKS,
    PREFIX,
    STUDY_BLOCKS,
    ReviewError,
    choose,
    compound_name,
    reviews_with_files,
    study_records,
)
from modeler_project.dataroom.store import DataRoomStore
from modeler_project.dataroom.withheld import withheld_of, withhold_review
from modeler_project.evidence_register import EvidenceError
from modeler_project.inputs import current_cpf
from modeler_project.plan import workspace_gfr_ceiling
from modeler_project.slot_readiness import workspace_slots
from pbpk_domain import slots
from pbpk_domain.slots.state import State

router = APIRouter(prefix="/api/v1", tags=["slots"])


class SlotOptionView(View):
    id: str
    value: float | str
    unit: str
    kind: str
    source: str
    url: str
    doi: str
    quote: str
    within: bool | None = None
    offered: bool
    why_not: str
    note: str


class StudyValueView(View):
    arm: str
    value: str
    differs: bool


class SlotReviewView(View):
    outcome: str
    reason: str
    check: str
    flags: list[str]
    options: list[SlotOptionView]
    suggested: str | None = None
    settle_here: bool
    settle_note: str
    chosen: str | None = None
    chosen_by: str
    chosen_at: str
    chosen_reason: str
    lands: str = Field(description='where a choice goes: "cpf", "decision" (the room decision only: a study slot), or ""')
    study: list[StudyValueView] = Field(description="a study slot's chosen value beside each arm's study record (the send's)")
    study_differs: bool = Field(description="an arm's study record holds another value: the send waits until it is settled")


class ArmValueView(View):
    arm: str
    value: str
    default: bool = Field(description="a default nobody chose from the data (the PK-Sim default meal, the healthy adult)")


class SlotRow(View):
    slot_id: str
    building_block: str
    label: str
    pksim_name: str | None = None
    unit: str | None = None
    required: bool = Field(description="this project's routes and question require it (the T11 gate's rule, as Inputs')")
    required_routes: list[str]
    gate: Literal["blocks", "listed", "study_level", "met", "filled", "not_required"] = Field(
        description="the gate's verdict for this project: `blocks` is the red gap, `listed` a value nobody chose")
    gate_line: str = Field(description="the gate's line: what to choose (blocks), or what is used instead (listed, met)")
    arms: list[ArmValueView] = Field(description="a study-level slot: each arm's study record (read only)")
    state: State
    value: float | str | list[float | str | None] | None = None
    source_ref: str | None = None
    reason: str
    ids: list[str]
    review: SlotReviewView | None = None


class SlotsPage(View):
    catalog_version: str
    catalog_status: str
    has_cpf: bool
    verifying: bool
    ready: bool = Field(description="no slot blocks: Inputs' readiness check 'every required slot filled' says the same")
    routes: list[str] = Field(description="the routes the gate reads for this project")
    routes_from: str = Field(description="where the routes come from: the study records, the room's products, or any")
    questions: list[str] = Field(description="the questions the gate reads (ddi, food_effect) from the applications")
    slots: list[SlotRow]


def _page(ws: Workspace) -> dict[str, Any]:
    cpf = current_cpf(ws)
    catalog = slots.catalog()
    hidden = blinded_sources(ws)
    # the gate's answer for this project, as Inputs' readiness reads it (T51); a blinded study's arms are not shown (D-15)
    project = workspace_slots(ws, hidden.withholds if hidden else lambda _sid: False)
    room = DataRoomStore(ws)
    # the study records the send would write, read only when a study slot's choice stands (T43)
    made = {k for k in room.decisions() if k.startswith(PREFIX)}
    study = any(PREFIX + s.id in made for s in catalog.slots if s.building_block in STUDY_BLOCKS)
    review = reviews_with_files(room, study_records(room, hidden=hidden) if study else None)   # no blinded arm (T61)
    # D-15 (T47): a candidate read from a file that holds a blinded study's values, and a blinded study's arms, are not
    # shown (`dataroom.withheld`, the rule Inputs follows); the CPF's values stand as Inputs shows them
    withheld = withheld_of(room_of(room), hidden) if hidden and review else None
    rows = []
    for slot, readiness in zip(catalog.slots, project.slots, strict=True):
        st, verdict = readiness.state, readiness.verdict
        value = list(st.value) if isinstance(st.value, tuple) else st.value
        got, sha = review.get(slot.id, (None, None))
        if got is not None and withheld:
            got = withhold_review(got, sha, withheld)
        rows.append({"slot_id": slot.id, "building_block": slot.building_block, "label": slot.label,
                     "pksim_name": slot.pksim_name, "unit": st.unit or slot.unit,
                     "required": verdict.required, "required_routes": list(slot.required_when.routes),
                     "gate": verdict.verdict, "gate_line": verdict.line,
                     "arms": [a.model_dump() for a in readiness.arms], "state": st.state, "value": value,
                     "source_ref": st.source_ref, "reason": st.reason,
                     "ids": list(st.ids), "review": got.model_dump(mode="json", exclude={"slot_id"}) if got else None})
    return {"catalog_version": catalog.version, "catalog_status": catalog.status, "has_cpf": cpf is not None,
            "verifying": jobs.running(ws.store, ws.tenant_id, ws.project_id, "slots"), "ready": project.gate.ready,
            "routes": list(project.routes), "routes_from": project.routes_from, "questions": list(project.questions),
            "slots": rows}


@router.get("/projects/{project_id}/slots", **answers(SlotsPage))
def get_slots(project_id: str, principal: Reader, store: StoreDep):
    """Every PK-Sim input slot by building block, how the project's CPF fills it, and its review (read-only)."""
    return envelope(_page(workspace_for(project_id, principal, store)))


class SlotChoice(BaseModel):
    model_config = ConfigDict(extra="forbid")

    option: str = Field(pattern=r"^(file|public-\d{1,3}|study)$",
                        description="the review option taken: `file`, `public-<n>`, or `study` (a study slot: keep the "
                                    "study record's value)")
    reason: str = Field(default="", max_length=2000, description="why: needed when the option is not the suggested one")


@router.post("/projects/{project_id}/slots/{slot_id}/choose", **answers(SlotsPage))
def choose_slot_value(project_id: str, slot_id: str, principal: Writer, store: StoreDep, body: SlotChoice):
    """A person's [Accept] or pick for a slot: recorded as their room decision and written to the CPF as theirs, with
    the chosen value's source; every other standing value of the slot's CPF id is rejected as not chosen. A study slot's
    (Administration, Events, Individual) is the room decision only; `study` keeps the study record's value (T43). 404 when no
    slot agent filled the slot; 422 when the choice cannot be taken (not offered, a family slot, no reason for a value
    other than the suggested one)."""
    ws = workspace_for(project_id, principal, store)
    room = DataRoomStore(ws)
    found = reviews_with_files(room).get(slot_id)
    if found is None:
        raise HTTPException(status_code=404, detail="no candidate for this slot in the room")
    hidden = blinded_sources(ws)
    reason = body.reason
    if hidden:      # D-15: a value not shown is not taken either, nor one kept against a blinded study's arms (T47)
        withheld = withheld_of(room_of(room), hidden)
        shown = withhold_review(found[0], found[1], withheld)
        by = withheld.by(found[1]) if withheld.file(found[1]) else ()
        if body.option == "file" and withheld.file(found[1]) or body.option == "study" and shown.study != found[0].study:
            raise HTTPException(status_code=409, detail={"code": "BLINDED", "blinded_by": list(by), "message": (
                "this value rests on a study blinded until the MAP is signed (D-15): it is not taken until then")})
        if withheld.file(found[1]) and found[0].suggested == "file" and not reason.strip():
            # the page showed no suggestion (the file's value is withheld): another value needs no reason of its own
            reason = "the file's value is withheld until the MAP is signed (D-15)"
    try:
        choose(room, slot_id, body.option, by=principal.user_id, reason=reason, hidden=hidden)
    except (ReviewError, EvidenceError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return envelope(_page(ws))


def run_verify(store: ProjectStore, tenant_id: str, project_id: str) -> None:
    """The verifier over the room's stored candidates, its verdicts stored beside them (a job's body; tests call it)."""
    ws = Workspace(store, tenant_id, project_id)
    room = DataRoomStore(ws)
    agent_jobs.verify_slots(room, agent_jobs.slot_lookup(ws), compound=compound_name(room),
                            gfr_ceiling=workspace_gfr_ceiling(ws))


@router.post("/projects/{project_id}/slots:verify", status_code=202, **answers(SlotsPage))
def verify_slots(project_id: str, principal: Writer, store: StoreDep):
    """Check the slot agents' candidates against public sources (T15, T38) in the background; the page's `verifying`
    says while it runs. 409 when no candidates are stored, the drug is not named yet (Start), or a check is running."""
    ws = workspace_for(project_id, principal, store)
    room = DataRoomStore(ws)
    if not compound_name(room).strip():
        raise HTTPException(status_code=409, detail="the drug is not named yet: Start names it, then its values are checked")
    if not any(room.slot_candidates(b) for b in BLOCKS):
        raise HTTPException(status_code=409, detail="no slot candidates to check: run the slot agents first")
    jobs.start(store, principal.tenant_id, project_id, "slots", lambda: run_verify(store, principal.tenant_id, project_id),
               by=principal.user_id, busy="the public check is already running", name=f"slots-verify-{project_id}")
    return envelope(_page(ws))
