"""The gap view (task T10) and the review queue (task T17), docs/plans/2026-12-05-slot-first-data-room.md, decisions 3, 5, 7.

``GET /projects/{id}/slots``: one row per slot of the catalog, in its order and grouped by building block, with how the
project's CPF fills it (``pbpk_domain.slots.state.slot_states``): its state, value, source and reason. Read-only; a
project with no CPF yet answers every slot as it stands against an empty one. ``required`` is the slot being required
on some route (``required_routes``): which route this project sends is the readiness check's (T11), not this view's.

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

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from modeler_api import agent_jobs, jobs
from modeler_api.deps import Reader, StoreDep, Writer, blinded_sources, workspace_for
from modeler_api.responses import answers, envelope
from modeler_api.views.common import View
from modeler_project import ProjectStore, Workspace
from modeler_project.dataroom import room_view
from modeler_project.dataroom.slot_review import (
    BLOCKS,
    PREFIX,
    STUDY_BLOCKS,
    ReviewError,
    choose,
    compound_name,
    reviews,
    study_records,
)
from modeler_project.dataroom.store import DataRoomStore
from modeler_project.dataroom.withheld import RoomWithheld, withheld, withhold_review, withholds_option
from modeler_project.evidence_register import EvidenceError
from modeler_project.inputs import current_cpf
from modeler_project.plan import workspace_gfr_ceiling
from pbpk_domain import slots
from pbpk_domain.cpf.models import CPF
from pbpk_domain.slots.state import State, slot_states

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


class SlotRow(View):
    slot_id: str
    building_block: str
    label: str
    pksim_name: str | None = None
    unit: str | None = None
    required: bool
    required_routes: list[str]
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
    slots: list[SlotRow]


def _page(ws: Workspace) -> dict[str, Any]:
    cpf = current_cpf(ws)
    catalog = slots.catalog()
    states = slot_states(cpf or CPF(compound="none", version=1, parameters=()), catalog)
    room = DataRoomStore(ws)
    # the study records the send would write, read only when a study slot's choice stands (T43)
    made = {k for k in room.decisions() if k.startswith(PREFIX)}
    study = any(PREFIX + s.id in made for s in catalog.slots if s.building_block in STUDY_BLOCKS)
    review = reviews(room, study_records(room) if study else None)
    # D-15 (T47): the one rule Inputs follows; a candidate or a CPF value from a withheld file, or naming a withheld
    # study, is left out here too, with why
    held = _held(ws, room)
    sources = _evidence_files(ws) if held is not None else {}
    rows = []
    for slot, st in zip(catalog.slots, states, strict=True):
        value = list(st.value) if isinstance(st.value, tuple) else st.value
        source_ref, reason = st.source_ref, st.reason
        got = review.get(slot.id)
        if held is not None:
            got = withhold_review(got, held) if got else None
            refs = [r.strip() for r in (source_ref or "").split(";") if r.strip()]
            if any(held.file(sources.get(r)) or held.hidden.file(sources.get(r)) or held.names(r) for r in refs) \
                    or held.names(reason):
                value, source_ref, reason = None, None, held.why()
        rows.append({"slot_id": slot.id, "building_block": slot.building_block, "label": slot.label,
                     "pksim_name": slot.pksim_name, "unit": st.unit or slot.unit,
                     "required": bool(slot.required_when.routes), "required_routes": list(slot.required_when.routes),
                     "state": st.state, "value": value, "source_ref": source_ref, "reason": reason,
                     "ids": list(st.ids), "review": got.model_dump(mode="json", exclude={"slot_id"}) if got else None})
    return {"catalog_version": catalog.version, "catalog_status": catalog.status, "has_cpf": cpf is not None,
            "verifying": jobs.running(ws.store, ws.tenant_id, ws.project_id, "slots"), "slots": rows}


def _held(ws: Workspace, room: DataRoomStore) -> RoomWithheld | None:
    """What D-15 withholds of the room now (None when nothing is): the rule Inputs follows, over the room's files and
    the studies it read, or the rule alone for a project with no room store."""
    hidden = blinded_sources(ws)
    if not hidden:
        return None
    held = withheld(room.files(), hidden, room_view(room)) if room.available else withheld((), hidden)
    return held


def _evidence_files(ws: Workspace) -> dict[str, str | None]:
    """Each evidence item's stored document (its sha256), by the item's id: a CPF value's source."""
    from modeler_project import evidence_register

    return {i.id: i.source.doc_sha256 for i in evidence_register.items(ws)}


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
    found = reviews(room)
    if slot_id not in found:
        raise HTTPException(status_code=404, detail="no candidate for this slot in the room")
    # D-15 (T47): an option the page leaves out may not be taken either
    if (held := _held(ws, room)) is not None and withholds_option(found[slot_id], body.option, held):
        raise HTTPException(status_code=409, detail={"code": "BLINDED", "message": (
            f"this value is read from a file that holds a blinded study's values: {held.why()}")})
    try:
        choose(room, slot_id, body.option, by=principal.user_id, reason=body.reason)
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
