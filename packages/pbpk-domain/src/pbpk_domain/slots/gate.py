"""The slot gate: no required slot is left empty and unnoticed (docs/plans/2026-12-05-slot-first-data-room.md, decision 3;
task T11).

Inputs readiness and the MAP check both read it. A slot the project's routes and question require (`required_when`)
whose state (`slot_states`) is ``empty`` blocks, with one plain line saying what to choose. Some values are filled but
listed, never blocking: a value taken from an assumption (``assumed``, T21), and a slot left to what the snapshot
builder writes when the CPF is silent (its `CompoundSpec` default, or nothing: T7's parked notes), so a reviewer sees
every value nobody chose. Which slots are study-level, listed or decided by an S0 requirement is each slot's `gate` in
the catalog (science content, versioned; the owner's confirmation 2026-12-07). Pure: no I/O, no engine.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Literal

from pydantic import BaseModel, ConfigDict

from pbpk_domain import parameters
from pbpk_domain.campaign.map import STAGE_PLAN
from pbpk_domain.cpf.models import CPF, ParameterStatus
from pbpk_domain.slots import Slot, SlotCatalog, catalog
from pbpk_domain.slots.state import SlotState, slot_states
from pbpk_domain.snapshot.builder import CompoundSpec

_FIT_STAGES = ("S1", "S2", "S3")


def _listed_line(slot: Slot) -> str:
    """The slot's listed line (catalog `gate.line`), its builder default read from `CompoundSpec`, never restated."""
    line = slot.gate.line or ""
    if slot.gate.default_from is None:
        return line
    default = CompoundSpec.model_fields[slot.gate.default_from].default
    return line.replace("{default}", f"{default:g}" if isinstance(default, float) else str(default))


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


Verdict = Literal["blocks", "listed", "study_level", "met", "filled", "not_required"]


class SlotVerdict(BaseModel):
    """One slot's answer for a project (T51: the room's slot map and Inputs' readiness both read it). `required`: the
    project's routes and question require it and an empty one would block (a ``block`` slot with a CPF key). `verdict`:
    ``blocks`` (required and empty), ``listed`` (assumed, or left to the builder's default: `line` says which),
    ``study_level`` (the study records carry it), ``met`` (its S0 requirement is met by other values), ``filled`` or
    ``not_required``."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    slot_id: str
    required: bool
    verdict: Verdict
    line: str = ""


def slot_verdicts(cpf: CPF, routes: Iterable[str], questions: Iterable[str] = ("any",),
                  slot_catalog: SlotCatalog | None = None) -> tuple[SlotVerdict, ...]:
    """Every slot of the catalog against the CPF, in its order, for a project whose studies take `routes` (oral,
    iv_bolus, iv_infusion, other, or ``any``) and whose question is one of `questions` (``any`` always counts)."""
    cat = slot_catalog or catalog()
    routes_, questions_ = tuple(dict.fromkeys(routes)), tuple(dict.fromkeys(("any", *questions)))
    by_id = {s.id: s for s in cat.slots}
    out = []
    for state in slot_states(cpf, cat):
        slot = by_id[state.slot_id]
        required = bool(slot.cpf_keys) and slot.gate.when_empty == "block" and _required(slot, routes_, questions_)
        if state.state == "assumed":
            verdict, line = "listed", f"{slot.label}: assumed ({_value(state)}), not client data"
        elif state.state != "empty":
            verdict, line = "filled", ""
        elif slot.gate.when_empty == "study_level" or not slot.cpf_keys:
            verdict, line = "study_level", ""
        elif slot.gate.s0_requirement is not None and _s0_met(cpf, slot.gate.s0_requirement):
            verdict, line = "met", f"{slot.label}: met by the values the S0 requirement '{slot.gate.s0_requirement}' counts"
        elif slot.gate.when_empty == "listed":
            verdict, line = "listed", f"{slot.label}: {_listed_line(slot)}"
        elif required:
            verdict, line = "blocks", f"{slot.label}: not given. Choose: {_choices(slot)}"
        else:
            verdict, line = "not_required", ""
        out.append(SlotVerdict(slot_id=slot.id, required=required, verdict=verdict, line=line))
    return tuple(out)


def gate_of(verdicts: Iterable[SlotVerdict]) -> SlotGate:
    """The gate the verdicts make: the blocking lines and the listed ones, in the catalog's order."""
    verdicts = tuple(verdicts)
    return SlotGate(blocking=tuple(GateLine(slot_id=v.slot_id, text=v.line) for v in verdicts if v.verdict == "blocks"),
                    listed=tuple(GateLine(slot_id=v.slot_id, text=v.line) for v in verdicts if v.verdict == "listed"))


def slot_gate(cpf: CPF, routes: Iterable[str], questions: Iterable[str] = ("any",),
              slot_catalog: SlotCatalog | None = None) -> SlotGate:
    """Every slot of the catalog against the CPF, for a project whose studies take `routes` (oral, iv_bolus,
    iv_infusion, other) and whose question is one of `questions` (``any`` always counts): `slot_verdicts`' gate."""
    return gate_of(slot_verdicts(cpf, routes, questions, slot_catalog))
