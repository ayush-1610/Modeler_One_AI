"""The gap view's read (task T10, docs/plans/2026-12-05-slot-first-data-room.md, decisions 3 and 7).

``GET /projects/{id}/slots``: one row per slot of the catalog, in its order and grouped by building block, with how the
project's CPF fills it (``pbpk_domain.slots.state.slot_states``): its state, value, source and reason. Read-only; a
project with no CPF yet answers every slot as it stands against an empty one. ``required`` is the slot being required
on some route (``required_routes``): which route this project sends is the readiness check's (T11), not this view's.
"""

from __future__ import annotations

from fastapi import APIRouter

from modeler_api.deps import Reader, StoreDep, workspace_for
from modeler_api.responses import answers, envelope
from modeler_api.views.common import View
from modeler_project.inputs import current_cpf
from pbpk_domain import slots
from pbpk_domain.cpf.models import CPF
from pbpk_domain.slots.state import State, slot_states

router = APIRouter(prefix="/api/v1", tags=["slots"])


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


class SlotsPage(View):
    catalog_version: str
    catalog_status: str
    has_cpf: bool
    slots: list[SlotRow]


@router.get("/projects/{project_id}/slots", **answers(SlotsPage))
def get_slots(project_id: str, principal: Reader, store: StoreDep):
    """Every PK-Sim input slot by building block and how the project's CPF fills it (read-only)."""
    ws = workspace_for(project_id, principal, store)
    cpf = current_cpf(ws)
    catalog = slots.catalog()
    states = slot_states(cpf or CPF(compound="none", version=1, parameters=()), catalog)
    rows = []
    for slot, st in zip(catalog.slots, states, strict=True):
        value = list(st.value) if isinstance(st.value, tuple) else st.value
        rows.append({"slot_id": slot.id, "building_block": slot.building_block, "label": slot.label,
                     "pksim_name": slot.pksim_name, "unit": st.unit or slot.unit,
                     "required": bool(slot.required_when.routes), "required_routes": list(slot.required_when.routes),
                     "state": st.state, "value": value, "source_ref": st.source_ref, "reason": st.reason,
                     "ids": list(st.ids)})
    return envelope({"catalog_version": catalog.version, "catalog_status": catalog.status, "has_cpf": cpf is not None,
                     "slots": rows})
