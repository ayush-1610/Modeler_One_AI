"""The slot gate: no required slot is left empty and unnoticed (docs/plans/2026-12-05-slot-first-data-room.md, decision 3;
task T11).

Inputs readiness and the MAP check both read it. A slot the project's routes and question require (`required_when`)
whose state (`slot_states`) is ``empty`` blocks, with one plain line saying what to choose. Some values are filled but
listed, never blocking: a value taken from an assumption (``assumed``, T21), and a slot left to what the snapshot
builder writes when the CPF is silent (its `CompoundSpec` default, or nothing: T7's parked notes), so a reviewer sees
every value nobody chose. Pure: no I/O, no engine.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable

from pydantic import BaseModel, ConfigDict

from pbpk_domain import parameters
from pbpk_domain.campaign.map import STAGE_PLAN
from pbpk_domain.cpf.models import CPF, ParameterStatus
from pbpk_domain.slots import Slot, SlotCatalog, catalog
from pbpk_domain.slots.state import SlotState, slot_states
from pbpk_domain.snapshot.builder import CompoundSpec

# Slots whose value lives on the study, not in the CPF: the dose (the administration protocol) and the formulation of
# each solid study; the study catalog and readiness's formulation check gate those per study.
_STUDY_LEVEL = ("formulation", "administration")
_FIT_STAGES = ("S1", "S2", "S3")
# A family slot whose members partly sit in slots of their own (GFR fraction, hepatic plasma clearance): the S0
# requirement of the registry decides whether it is filled, as `check_completeness` does.
_BY_S0 = {"adme.elimination_processes": "elim"}


def _spec_default(field: str) -> object:
    return CompoundSpec.model_fields[field].default


# What the snapshot builder does with a slot the CPF leaves empty (T7's parked notes; the default read from the
# builder, never restated here). Listed, not blocking.
_BUILDER_DEFAULTS: dict[str, Callable[[], str]] = {
    "compound.solubility_reference_ph": lambda: f"not given; the builder writes pH {_spec_default('solubility_reference_ph'):g}",
    "compound.binding_partner": lambda: f"not given; the builder writes {_spec_default('binding_partner')}, which nobody chose",
    "compound.halogens": lambda: "none stated; the builder counts no halogen atoms (effective molecular weight = molecular "
                                 "weight)",
    "adme.gfr_fraction": lambda: "not given; the model has no glomerular filtration (the builder adds it only from a value)",
}


class GateLine(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    slot_id: str
    text: str


class SlotGate(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    blocking: tuple[GateLine, ...] = ()   # required slots left empty: one line each, what to choose
    listed: tuple[GateLine, ...] = ()     # filled but listed: assumed values and builder defaults

    @property
    def ready(self) -> bool:
        return not self.blocking


def fit_stages(slot: Slot) -> tuple[str, ...]:
    """The MS-01 stages (S1–S3) whose fit candidates name one of the slot's CPF keys exactly."""
    return tuple(st for st in _FIT_STAGES if set(slot.cpf_keys) & set(STAGE_PLAN[st]["fit_candidates"]))


def _choices(slot: Slot) -> str:
    options = ["literature"]
    if slot.if_silent == "calculated" or slot.method:
        options.append("calculated")
    if stages := fit_stages(slot):
        options.append(f"to be fitted at {', '.join(stages)}")
    if slot.if_silent == "ask_client" or slot.preferred_source == "client":
        options.insert(0, "the client's value")
    return options[0] if len(options) == 1 else f"{', '.join(options[:-1])}, or {options[-1]}"


def _required(slot: Slot, routes: tuple[str, ...], questions: tuple[str, ...]) -> bool:
    return any(slot.required_when.applies(r, q) for r in routes for q in questions)


def _s0_met(cpf: CPF, requirement: str) -> bool:
    present = {p.id for p in cpf.parameters
               if p.status is not ParameterStatus.MISSING and p.value is not None and p.provenance is not None}
    return all(req.requirement != requirement for req in parameters.unmet_s0(present))


def _value(state: SlotState) -> str:
    value = state.value if not isinstance(state.value, tuple) else ", ".join(str(v) for v in state.value)
    return f"{value}{f' {state.unit}' if state.unit else ''}"


def slot_gate(cpf: CPF, routes: Iterable[str], questions: Iterable[str] = ("any",),
              slot_catalog: SlotCatalog | None = None) -> SlotGate:
    """Every slot of the catalog against the CPF, for a project whose studies take `routes` (oral, iv_bolus,
    iv_infusion, other) and whose question is one of `questions` (``any`` always counts)."""
    cat = slot_catalog or catalog()
    routes_, questions_ = tuple(dict.fromkeys(routes)), tuple(dict.fromkeys(("any", *questions)))
    by_id = {s.id: s for s in cat.slots}
    blocking, listed = [], []
    for state in slot_states(cpf, cat):
        slot = by_id[state.slot_id]
        if state.state == "assumed":
            listed.append(GateLine(slot_id=slot.id, text=f"{slot.label}: assumed ({_value(state)}), not client data"))
        elif (state.state != "empty" or slot.building_block in _STUDY_LEVEL or not slot.cpf_keys
              or (slot.id in _BY_S0 and _s0_met(cpf, _BY_S0[slot.id]))):
            continue
        elif slot.id in _BUILDER_DEFAULTS:
            listed.append(GateLine(slot_id=slot.id, text=f"{slot.label}: {_BUILDER_DEFAULTS[slot.id]()}"))
        elif _required(slot, routes_, questions_):
            blocking.append(GateLine(slot_id=slot.id, text=f"{slot.label}: not given. Choose: {_choices(slot)}"))
    return SlotGate(blocking=tuple(blocking), listed=tuple(listed))
