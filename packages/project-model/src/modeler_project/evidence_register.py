"""Working with the evidence register: propose, decide, see conflicts and coverage, close the phase (plan §5.2 P2).

Evidence items are EVIDENCE artifacts (one per item, a new version per decision). Conflicts and coverage are computed
when read, from the latest versions, so they always reflect the current state. The phase register
(EVIDENCE/register-literature) is a snapshot of the accepted items and the coverage at approval time, derived from
the data plan and from each accepted item's version: a later change to any of them makes the approved register stale.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from modeler_project.artifacts import ArtifactKind
from modeler_project.evidence import (
    PHYSICAL_FLAG,
    EvidenceItem,
    EvidenceState,
    Extraction,
    SourceType,
    assess,
    flag_conflicts,
    new_id,
    numeric_target,
    recheck_physical,
)
from modeler_project.requirements import RequirementItem, RequirementMatrix, literature_items
from modeler_project.workspace import Workspace
from pbpk_domain import parameters

REGISTER_LITERATURE = "register-literature"
# the slot catalog's blocks whose values are the client's own product's (the owner, 2026-12-08, decision 5; T43): a
# literature value is another product's or a reference product's, never the client's, so it is refused at write time
PRODUCT_BLOCKS = ("formulation", "administration")
REFUSED = "refused_product_specific"     # the flag of a literature value refused at write time


class EvidenceError(ValueError):
    pass


class NotAllowed(EvidenceError):
    """A value its parameter cannot take: PK-Sim takes it only by one of its names (`inputs.allowed_values`)."""

    def __init__(self, message: str, allowed: tuple[str, ...]):
        super().__init__(message)
        self.allowed = allowed


def not_allowed(target: str, value: float | str) -> NotAllowed | None:
    """The refusal of a value that would enter the model under `target` (accepted, kept or corrected into it) though
    the model builder cannot take it (`inputs.value_problem`, a published model's "unspecified" let through); None: it
    can."""
    from modeler_project.inputs import allowed_values, value_problem

    problem = value_problem(target, value, unset=True)
    return NotAllowed(problem, allowed_values(target)) if problem else None


def product_specific(target: str) -> str:
    """Why a CPF id holds the client's own product's value (its slot's block, `PRODUCT_BLOCKS`), or "" when it does not."""
    from pbpk_domain import slots as slot_catalog

    slot = slot_catalog.for_id(target)
    if slot is None or slot.building_block not in PRODUCT_BLOCKS:
        return ""
    return f"{target} is the client's own product's ({slot.label}, the {slot.building_block} block)"


def refused_literature(item: EvidenceItem) -> str:
    """Why `propose` refuses the item at write time (T43), or "": a literature value (a publication's or a database's,
    provider LITERATURE, not typed in by a person) of a product-specific CPF id."""
    if (item.provider != "LITERATURE" or item.source_type not in (SourceType.PUBLICATION, SourceType.DATABASE)
            or item.extraction is Extraction.MANUAL):
        return ""
    return product_specific(item.target)


def items(ws: Workspace) -> list[EvidenceItem]:
    """Latest version of every evidence item, with conflicts flagged (the fold of the source-selection rule, D-32)."""
    from modeler_project.sources import rule

    loaded = [EvidenceItem.from_content(v.content) for v in ws.list(ArtifactKind.EVIDENCE) if v.id.startswith("ev-")]
    return flag_conflicts(sorted(loaded, key=lambda i: (i.target, i.proposed_at)), fold=rule().conflict_fold)


def propose(ws: Workspace, item: EvidenceItem, *, actor: str, requirement: RequirementItem | None = None,
            value_in_quote: bool | None = None) -> EvidenceItem:
    """Grade and store a new proposal (PROPOSED). A literature value (a publication's or a database's, provider
    LITERATURE, not typed in by a person) of a product-specific CPF id (`product_specific`)
    is refused at write time (T43): stored REJECTED with its reason and the flag `REFUSED`, so it is shown beside the
    client's value and never reaches the CPF; it cannot be accepted or reopened (`decide`)."""
    if ws.latest(ArtifactKind.EVIDENCE, item.id) is not None:
        raise EvidenceError(f"evidence {item.id} already exists")
    if why := refused_literature(item):
        reason = f"refused at write time: {why}; a literature value is not the client's product's (shown beside it)"
        refused = item.model_copy(update={"state": EvidenceState.REJECTED, "proposed_by": actor, "decided_by": "code",
                                          "decided_at": datetime.now(UTC), "decision_reason": reason,
                                          "flags": (*item.flags, REFUSED)})
        ws.commit(ArtifactKind.EVIDENCE, item.id, refused.to_content(), actor=actor, reason=reason)
        return refused
    from modeler_project.plan import target_gfr_ceiling

    assessed = assess(item, required_conditions=requirement.conditions if requirement else (), value_in_quote=value_in_quote,
                      gfr_ceiling=target_gfr_ceiling(ws, item.target))     # the plan's ceiling for a GFR fraction (T44)
    assessed = assessed.model_copy(update={"state": EvidenceState.PROPOSED, "proposed_by": actor})
    ws.commit(ArtifactKind.EVIDENCE, item.id, assessed.to_content(), actor=actor,
              reason=f"proposed {item.target} = {item.value} {item.unit or ''}".strip())
    return assessed


def recheck_gfr_fraction(ws: Workspace, *, by: str) -> list[str]:
    """Redo the GFR fraction's physical-range flag on every stored item (not a rejected one) against the ceiling the
    project has now (after PK-Sim's kidney reading, T45): a value flagged against the registry's [0, 10] before the
    reading loses the flag when it is below the ceiling, and one above it gains it. A new version only where the bounds
    changed (a flag reworded alone is left as it is); returns those ids."""
    from modeler_project.plan import workspace_gfr_ceiling

    ceiling = workspace_gfr_ceiling(ws)
    changed = []
    for version in ws.list(ArtifactKind.EVIDENCE):
        if not version.id.startswith("ev-"):
            continue
        with ws.editing(ArtifactKind.EVIDENCE, version.id):
            latest = ws.latest(ArtifactKind.EVIDENCE, version.id)      # re-read under the lock: a decision since stands
            item = EvidenceItem.from_content(latest.content)          # as stored, not `items`: conflicts are computed when read
            if parameters.canonical(item.target) != parameters.CEILING_KEY or item.state is EvidenceState.REJECTED:
                continue
            redone = recheck_physical(item, ceiling)
            if _physical(redone.flags) == _physical(item.flags):
                continue
            ws.commit(ArtifactKind.EVIDENCE, item.id, redone.to_content(), actor=by,
                      reason=f"{item.target}'s physical range re-checked against "
                             f"{f'the ceiling {ceiling:g}' if ceiling is not None else 'the fallback [0, 10]'} (kidney reading)")
            changed.append(item.id)
    return changed


def _physical(flags: tuple[str, ...]) -> list[tuple[float, ...]]:
    """The bounds a physical-range flag names, whatever its wording (before T45: "0–10"; now "above 0, at most 10")."""
    return [tuple(float(x) for x in re.findall(r"-?\d+(?:\.\d+)?(?:e[+-]?\d+)?", f)) for f in flags
            if f.startswith(PHYSICAL_FLAG)]


def decide(ws: Workspace, evidence_id: str, *, state: EvidenceState, reason: str, by: str,
           value_pksim: float | None = None, unit_pksim: str | None = None) -> EvidenceItem:
    """A person accepts or rejects a proposal (or reopens it). Accepting may set the PK-Sim value by hand, e.g. when the
    unit change was not automatic; that is recorded as the conversion."""
    version = ws.latest(ArtifactKind.EVIDENCE, evidence_id)
    if version is None:
        raise EvidenceError(f"no evidence {evidence_id}")
    if not reason.strip():
        raise EvidenceError("a decision needs a reason")
    item = EvidenceItem.from_content(version.content)
    if REFUSED in item.flags and state is not EvidenceState.REJECTED:
        raise EvidenceError(f"{item.target}: {item.decision_reason}")
    update: dict[str, Any] = {"state": state, "decided_by": by, "decided_at": datetime.now(UTC), "decision_reason": reason}
    if value_pksim is not None:
        update.update(value_pksim=value_pksim, unit_pksim=unit_pksim,
                      conversion=f"set by {by} on acceptance: {value_pksim:g} {unit_pksim or ''}".strip(),
                      flags=tuple(f for f in item.flags if not f.startswith("needs_conversion")))
    if state is EvidenceState.ACCEPTED and update.get("value_pksim", item.value_pksim) is None and isinstance(item.value, int | float):
        raise EvidenceError(f"{item.target}: give the value in the PK-Sim unit to accept it ({'; '.join(item.flags)})")
    decided = item.model_copy(update=update)
    ws.commit(ArtifactKind.EVIDENCE, evidence_id, decided.to_content(), actor=by, reason=f"{state.value.lower()}: {reason}")
    return decided


def answer_proposal(ws: Workspace, evidence_id: str, *, reason: str, by: str) -> EvidenceItem:
    """The Data room's proposal on an item answered by a person on Inputs (the owner's D1; `release_choice`): a new
    version without it, with who and why (the audit keeps the version that carried it)."""
    version = ws.latest(ArtifactKind.EVIDENCE, evidence_id)
    if version is None:
        raise EvidenceError(f"no evidence {evidence_id}")
    item = EvidenceItem.from_content(version.content).model_copy(update={"proposed": None})
    ws.commit(ArtifactKind.EVIDENCE, evidence_id, item.to_content(), actor=by, reason=reason)
    return item


def choose(ws: Workspace, evidence_id: str, *, reason: str, by: str) -> list[str]:
    """Keep one value for its parameter: every other value of the same target not yet excluded is rejected, each with
    the person's reason and the value kept (the person's choice, recorded; it settles a conflict `sources.select`
    leaves to a person). The kept item is accepted if it was only proposed. Returns the ids rejected."""
    if not reason.strip():
        raise EvidenceError("say why this value is the one to keep")
    version = ws.latest(ArtifactKind.EVIDENCE, evidence_id)
    if version is None:
        raise EvidenceError(f"no evidence {evidence_id}")
    kept = EvidenceItem.from_content(version.content)
    if kept.state is EvidenceState.REJECTED:
        raise EvidenceError(f"{evidence_id} was rejected; reopen it on the Literature page first")
    if kept.state is EvidenceState.PROPOSED:
        decide(ws, evidence_id, state=EvidenceState.ACCEPTED, reason=reason, by=by)
    others = [e for e in items(ws) if e.target == kept.target and e.id != kept.id and e.state is not EvidenceState.REJECTED]
    for other in others:
        decide(ws, other.id, state=EvidenceState.REJECTED, reason=f"{kept.target}: {evidence_id} kept ({reason})", by=by)
    return [o.id for o in others]


_NUMBER = re.compile(r"[-+]?\d+(?:[.,]\d+)?(?:[eE][-+]?\d+)?")


def _stated(value: float, quote: str) -> bool:
    """Whether `value` is one of the numbers written in the quote (a correction never introduces a number)."""
    numbers = [float(n.replace(",", ".")) for n in _NUMBER.findall(quote)]
    return any(abs(n - value) <= 1e-9 * max(1.0, abs(value)) for n in numbers)


def correct(ws: Workspace, evidence_id: str, *, reason: str, by: str, target: str | None = None,
            conditions: dict[str, str] | None = None, value: float | None = None, unit: str | None = None) -> EvidenceItem:
    """A person corrects what a value is for: the parameter it fills (a template or placeholder target, a name the
    model does not use) or the conditions it was measured under (a pKa's acid / base). Nothing changes in place: the
    item is rejected, pointing at its correction, and a corrected copy with the same source and quote takes its place.
    A copy with new conditions only keeps the acceptance. A copy filed under another parameter is only proposed and held
    (a `refiled` flag): its value is converted for the new parameter and enters the model only once a person accepts it,
    because a new name can change what the number means (30 % "plasma protein binding" is bound, not unbound: as bind.fu
    it would read 0.30 instead of 0.70).
    A sentence filed as a value ("Km = 290 µM (NODV) and …") becomes a number only by naming one the quote states
    (`value`, with its `unit`). A value its new parameter cannot take (a binding partner that is not one of PK-Sim's
    names) is refused (`NotAllowed`), and nothing is written."""
    from modeler_project.inputs import target_problem

    if not reason.strip():
        raise EvidenceError("say why the value is corrected")
    version = ws.latest(ArtifactKind.EVIDENCE, evidence_id)
    if version is None:
        raise EvidenceError(f"no evidence {evidence_id}")
    item = EvidenceItem.from_content(version.content)
    if item.state is EvidenceState.REJECTED:
        raise EvidenceError(f"{evidence_id} was rejected; nothing to correct")
    new_target = (target or item.target).strip()
    problem = target_problem(new_target)
    if problem:
        raise EvidenceError(problem)
    merged = {**item.conditions, **{k: v for k, v in (conditions or {}).items() if v.strip()}}
    new_value, new_unit = item.value, item.unit
    if value is not None:
        if not _stated(float(value), item.quote):
            raise EvidenceError(f"{value:g} is not a number the quote states ({item.quote[:160]!r})")
        new_value, new_unit = float(value), (unit if unit is not None else item.unit)
    if isinstance(new_value, str) and numeric_target(new_target):
        raise EvidenceError(f"{new_value[:80]!r} is a description, not a value: give the number the quote states, or reject it")
    if refused := not_allowed(new_target, new_value):    # "albumin" filed elsewhere, then corrected into bind.partner
        raise refused
    if new_target == item.target and merged == item.conditions and new_value == item.value and new_unit == item.unit:
        raise EvidenceError("nothing changes: give a new target, new conditions or the number the quote states")
    note = f"refiled: from {item.target}; a new name can change what the number means, so a person confirms the converted value"
    refiled = (note,) if new_target != item.target else ()
    copy = item.model_copy(update={
        "id": new_id(), "target": new_target, "conditions": merged, "value": new_value, "unit": new_unit,
        "value_pksim": None, "unit_pksim": None, "conversion": "",
        "flags": tuple(f for f in item.flags if f.startswith("unconfirmed")) + refiled, "state": EvidenceState.PROPOSED,
        "decided_by": None, "decided_at": None, "decision_reason": "",
        "note": f"corrected from {evidence_id} by {by}: {reason}" + (f" · {item.note}" if item.note else "")})
    corrected = propose(ws, copy, actor=by)
    if item.state is EvidenceState.ACCEPTED and new_target == item.target and new_value == item.value:
        numeric = isinstance(corrected.value, int | float)
        if not numeric or corrected.value_pksim is not None:
            corrected = decide(ws, corrected.id, state=EvidenceState.ACCEPTED, reason=f"corrected from {evidence_id}: {reason}", by=by)
    decide(ws, evidence_id, state=EvidenceState.REJECTED, reason=f"corrected as {corrected.id}: {reason}", by=by)
    return corrected


@dataclass(frozen=True)
class Coverage:
    req_id: str
    label: str
    target: str
    criticality: str
    applies: str
    provider: str
    status: str                 # ACCEPTED | PROPOSED | CONFLICTING | NOT_FOUND | NOT_AVAILABLE | WAIVED
    accepted: tuple[str, ...]
    proposed: tuple[str, ...]


def _matches(requirement: RequirementItem, item: EvidenceItem) -> bool:
    if item.req_id:
        return item.req_id == requirement.req_id
    base = requirement.target.split("{", 1)[0].rstrip(".")
    return item.target == requirement.target or item.target.startswith(base + ".") or item.target == base


def coverage(matrix: RequirementMatrix, evidence: list[EvidenceItem], observed: list | None = None) -> list[Coverage]:
    """For every literature item of the data plan: what was found, accepted, or not found. Dataset needs (IV study,
    fasted oral range, external studies …) are met by observed datasets."""
    from modeler_project.dataset_register import dataset_matches

    out = []
    for requirement in literature_items(matrix):
        if requirement.kind == "dataset":
            mine_ds = [d for d in (observed or []) if dataset_matches(requirement, d)]
            accepted = tuple(d.id for d in mine_ds if d.state is EvidenceState.ACCEPTED)
            proposed = tuple(d.id for d in mine_ds if d.state is EvidenceState.PROPOSED)
            mine: list[EvidenceItem] = []
        else:
            mine = [e for e in evidence if _matches(requirement, e)]
            accepted = tuple(e.id for e in mine if e.state is EvidenceState.ACCEPTED)
            proposed = tuple(e.id for e in mine if e.state is EvidenceState.PROPOSED)
        if requirement.status in ("NOT_AVAILABLE", "WAIVED"):
            status = requirement.status
        elif accepted:
            status = "ACCEPTED"
        elif any(any(f.startswith("conflict") for f in e.flags) for e in mine if e.state is EvidenceState.PROPOSED):
            status = "CONFLICTING"
        elif proposed:
            status = "PROPOSED"
        else:
            status = "NOT_FOUND"
        out.append(Coverage(req_id=requirement.req_id, label=requirement.label, target=requirement.target,
                            criticality=requirement.criticality, applies=requirement.applies, provider=requirement.provider,
                            status=status, accepted=accepted, proposed=proposed))
    return out


def blocking(rows: list[Coverage]) -> list[Coverage]:
    """Required, applicable literature items with nothing accepted and not marked not available (plan P2 gate)."""
    return [r for r in rows if r.criticality == "REQUIRED" and r.applies == "yes" and r.provider == "LITERATURE"
            and r.status not in ("ACCEPTED", "NOT_AVAILABLE", "WAIVED")]


def access_requests(ws: Workspace) -> list[dict[str, Any]]:
    """Every paper requested (title, authors, DOI, what it is needed for, its status), each with its id."""
    return [{"id": v.id, **v.content} for v in ws.list(ArtifactKind.ACCESS_REQUEST)]


def request_access(ws: Workspace, *, title: str, authors: str, doi: str | None, journal: str | None, year: int | None,
                   needed_for: str, by: str) -> tuple[str, bool]:
    """File a request for a paper the tools cannot read legally (deduplicated by DOI or title)."""
    key = (doi or title).strip().lower()
    for version in ws.list(ArtifactKind.ACCESS_REQUEST):
        if (version.content.get("doi") or version.content["title"]).strip().lower() == key:
            return version.id, False
    request_id = f"acc-{uuid.uuid4().hex[:8]}"
    ws.commit(ArtifactKind.ACCESS_REQUEST, request_id, {"title": title, "authors": authors, "doi": doi, "journal": journal,
                                                        "year": year, "needed_for": needed_for, "status": "OPEN",
                                                        "fulfilled_by": None}, actor=by, reason="full text needed")
    return request_id, True


def fulfil_access(ws: Workspace, request_id: str, *, doc_sha256: str, by: str) -> None:
    version = ws.latest(ArtifactKind.ACCESS_REQUEST, request_id)
    if version is None:
        raise EvidenceError(f"no access request {request_id}")
    ws.commit(ArtifactKind.ACCESS_REQUEST, request_id, {**version.content, "status": "FULFILLED", "fulfilled_by": doc_sha256},
              actor=by, reason="full text supplied")
