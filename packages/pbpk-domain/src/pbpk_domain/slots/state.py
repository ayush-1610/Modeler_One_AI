"""What each slot holds today (docs/plans/2026-12-05-slot-first-data-room.md, decision 3; task T9).

`slot_states` reads a CPF against a slot catalog and says, per slot and in the catalog's order, how it is filled:
matched (a value from the client's data or the project, one per id) · assumed (a value taken from an assumption, not
client data: owner's decision 2026-12-06, T21) · differs (two or more values for one id beyond
the slot's check, side by side) · literature · calculated (predicted, derived, IVIVE) · to_be_fitted (marked for
parameter identification, or already identified by it: the reason says which) · default (nothing in the CPF, and PK-Sim
fills it: the slot's if-silent rule is ``pksim_default``) · empty. Pure: no I/O, no engine; the gap view (T10) shows it and the readiness check (T11) decides what an empty
required slot means.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

from pbpk_domain import parameters
from pbpk_domain.cpf.models import CPF, ParameterRecord, ParameterStatus
from pbpk_domain.slots import Check, Slot, SlotCatalog
from pbpk_domain.snapshot.models import value_origin_source

State = Literal["empty", "matched", "assumed", "differs", "literature", "calculated", "to_be_fitted", "default"]
Value = float | str

# Several records fill one slot (a family, an alternative) with different states: the slot shows the one that needs a
# reviewer's eye first (a value still to be fitted, an assumption, then one from outside the client's data).
_PRECEDENCE: tuple[State, ...] = ("to_be_fitted", "assumed", "literature", "calculated", "matched")
_LITERATURE_SOURCES = ("Publication", "Database")  # the OSP ValueOrigin sources a literature value is filed under
# source labels of a computed value (the labels the code writes: cpf.models.Provenance, identifiability, inputs)
_CALCULATED_SOURCES = ("predicted", "ivive", "calculated", "in silico")


class SlotState(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    slot_id: str
    state: State
    value: Value | tuple[Value | None, ...] | None = None  # a tuple when several records fill the slot (`ids` order)
    unit: str | None = None                                 # the records' unit when they share one
    source_ref: str | None = None                           # the evidence item, else the provenance reference
    reason: str
    ids: tuple[str, ...] = ()                               # the CPF ids that fill the slot, in CPF order


def _index(catalog: SlotCatalog) -> tuple[dict[str, Slot], list[tuple[str, Slot]]]:
    exact = {k: s for s in catalog.slots for k in s.cpf_keys}
    families = [(k, s) for s in catalog.slots for k in s.cpf_keys if k.endswith((".", "["))]
    return exact, families


def _slot_for(cpf_id: str, exact: dict[str, Slot], families: list[tuple[str, Slot]]) -> Slot | None:
    # the resolution of `slots.for_id`, against the given catalog: exact key, alias, longest family prefix
    base = cpf_id.partition("@")[0]
    for candidate in dict.fromkeys((base, parameters.canonical(base))):
        if candidate in exact:
            return exact[candidate]
    matches = [(k, s) for k, s in families if base.startswith(k)]
    return max(matches, key=lambda m: len(m[0]))[1] if matches else None


def _is_assumption(record: ParameterRecord) -> bool:
    prov = record.provenance
    return prov is not None and (prov.method == "Assumption" or prov.source_type.strip().lower() == "assumed")


def _record_state(record: ParameterRecord) -> State | None:
    """How one record fills its slot; None when it states nothing (no value, or a value with no source)."""
    if record.status is ParameterStatus.FITTED or record.is_fittable:
        return "to_be_fitted"
    if record.status is ParameterStatus.DERIVED and record.value is None and record.provenance is not None:
        return "calculated"   # PK-Sim calculates it in the simulation (T1a: the permeability the client does not give)
    if record.status is ParameterStatus.MISSING or record.value is None or record.provenance is None:
        return None
    if _is_assumption(record):
        return "assumed"
    if value_origin_source(record.provenance.source_type) in _LITERATURE_SOURCES:
        return "literature"
    if (record.status in (ParameterStatus.DERIVED, ParameterStatus.PREDICTED)
            or record.provenance.source_type.strip().lower() in _CALCULATED_SOURCES):
        return "calculated"
    return "matched"


def _number(value: Value) -> float | None:
    if isinstance(value, int | float):
        return float(value)
    try:
        return float(value)
    except ValueError:
        return None


def _conflict(a: ParameterRecord, b: ParameterRecord, check: Check) -> str | None:
    """Why two values for one id fail the slot's check (b is the reference: |a-b|/|b|), or None when they agree."""
    if a.value is None or b.value is None or check.kind == "none":
        return None
    if a.unit != b.unit:
        return f"units differ ({a.unit or 'none'} vs {b.unit or 'none'})"
    x, y = _number(a.value), _number(b.value)
    tol = check.tolerance or 0.0
    beyond = f"beyond the {check.kind}{f' {tol:g}' if check.tolerance is not None else ''} check"
    if x is None or y is None:
        return None if str(a.value) == str(b.value) else f"not equal ({beyond})"
    if check.kind == "exact" or x == y:
        agree = x == y
    elif check.kind == "absolute":
        agree = abs(x - y) <= tol
    elif check.kind == "relative":
        agree = y != 0 and abs(x - y) / abs(y) <= tol
    else:  # fold
        agree = x > 0 and y > 0 and max(x, y) / min(x, y) <= tol
    return None if agree else beyond


def _conflicts(records: list[ParameterRecord], check: Check) -> list[str]:
    """Each id (aliases resolved, an alternative kept apart) filled more than once with values that fail the check."""
    groups: dict[str, list[ParameterRecord]] = {}
    for r in records:
        groups.setdefault(parameters.canonical(r.id), []).append(r)
    found = []
    for canonical_id, group in groups.items():
        ref = next((r for r in group if r.id == canonical_id), group[0])
        why = sorted({c for r in group if r is not ref and (c := _conflict(r, ref, check))})
        if why:
            shown = ", ".join(f"{r.id} = {r.value}{f' {r.unit}' if r.unit else ''}" for r in group)
            found.append(f"{canonical_id}: {len(group)} values, {'; '.join(why)}: {shown}")
    return found


def _source_ref(record: ParameterRecord) -> str | None:
    prov = record.provenance
    return (prov.evidence or prov.reference) if prov else None


def _silent_reason(slot: Slot, unsourced: list[ParameterRecord]) -> str:
    if unsourced:
        return (f"{', '.join(r.id for r in unsourced)}: a value without a source, which states nothing; "
                f"if silent: {slot.if_silent.replace('_', ' ')}")
    rule = slot.if_silent.replace("_", " ") + (f" ({slot.method})" if slot.method else "")
    return f"no value in the CPF for {', '.join(slot.cpf_keys) or slot.id}; if silent: {rule}"


def _state(slot: Slot, records: list[ParameterRecord]) -> SlotState:
    filled = [(r, s) for r in records if (s := _record_state(r)) is not None]
    if not filled:
        unsourced = [r for r in records if r.value is not None and r.provenance is None]
        if slot.if_silent == "pksim_default" and not unsourced:
            return SlotState(slot_id=slot.id, state="default", reason="no value in the CPF; PK-Sim's own value is used")
        return SlotState(slot_id=slot.id, state="empty", reason=_silent_reason(slot, unsourced))
    used = [r for r, _ in filled]
    ids = tuple(r.id for r in used)
    units = {r.unit for r in used}
    unit = units.pop() if len(units) == 1 else None
    refs = tuple(dict.fromkeys(ref for r in used if (ref := _source_ref(r))))
    source_ref = "; ".join(refs) or None
    if conflicts := _conflicts(used, slot.check):
        return SlotState(slot_id=slot.id, state="differs", value=tuple(r.value for r in used), unit=unit,
                         source_ref=source_ref, ids=ids, reason="; ".join(conflicts))
    states = {s for _, s in filled}
    state = next(s for s in _PRECEDENCE if s in states)
    if len(used) == 1:
        record = used[0]
        return SlotState(slot_id=slot.id, state=state, value=record.value, unit=record.unit, source_ref=source_ref,
                         ids=ids, reason=_one_reason(record, state))
    mix = ", ".join(f"{r.id}: {s.replace('_', ' ')}" for r, s in filled)
    return SlotState(slot_id=slot.id, state=state, value=tuple(r.value for r in used), unit=unit,
                     source_ref=source_ref, ids=ids, reason=f"{len(used)} values ({mix})")


def _one_reason(record: ParameterRecord, state: State) -> str:
    source = record.provenance.source_type if record.provenance else "no source"
    if _is_assumption(record):
        source += " (an assumption, not client data)"
    if state == "to_be_fitted":
        stages = ", ".join(record.fit_policy.stage) if record.fit_policy and record.fit_policy.stage else ""
        done = f"fitted at {record.fitted_at_stage}" if record.status is ParameterStatus.FITTED else "to be fitted"
        return f"{record.id}: {done}" + (f" (stages {stages})" if stages else "") + f"; source {source}"
    return f"{record.id}: {record.status.value.lower()} value from {source}"


def slot_states(cpf: CPF, catalog: SlotCatalog) -> tuple[SlotState, ...]:
    """Each slot of `catalog`, in its order, with what the CPF holds for it. A CPF id no slot owns is left out."""
    exact, families = _index(catalog)
    by_slot: dict[str, list[ParameterRecord]] = {s.id: [] for s in catalog.slots}
    for record in cpf.parameters:
        if (slot := _slot_for(record.id, exact, families)) is not None:
            by_slot[slot.id].append(record)
    return tuple(_state(slot, by_slot[slot.id]) for slot in catalog.slots)
