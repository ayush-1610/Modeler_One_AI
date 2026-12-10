"""The audit trail as a reader may see it under D-15 (T67): an event about a blinded study, or about a file that holds a
blinded study's values, has the digits of its reason and of its before and after masked while the study is blinded, as
the delivery masks a decision's why (`intake_decisions.mask`). A read-side view only: the chain keeps every event as
written, and `chain_verifies` and `row_hash` are computed on the stored record.

Which events are about a withheld subject, by the rule of the page each comes from (no second list):
- intake: the delivery's rule (`intake_decisions.blinded_audit`);
- dataroom: the room's rule (`dataroom.withheld`): a decision the room leaves out (`held_decisions`), an event on a
  withheld file, or one whose resource, reason or values name a withheld study (a value's key `study.n[EX-01]`);
- document: an event on a file the project's rule (`deps.blinded_sources`) or the room withholds.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from modeler_api.deps import blinded_sources, model_risk, project_record
from modeler_api.room_cache import room_of
from modeler_project import intake_decisions, intake_review
from modeler_project.blinded_sources import BlindedSources
from modeler_project.dataroom import DataRoomStore
from modeler_project.dataroom.withheld import RoomWithheld, held_decisions, withheld_of
from modeler_project.intake_store import IntakeStore
from modeler_project.ledger_view import LedgerView
from modeler_project.workspace import Workspace


def masked(value: Any) -> Any:
    """`value` with every digit masked, at any depth: a string's digits, and a number written as its masked digits (a
    person or a run may have recorded a value). Keys, booleans and None stay: they are the record's shape, not its values."""
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, str):
        return intake_decisions.mask(value)
    if isinstance(value, int | float):
        return intake_decisions.mask(str(value))
    if isinstance(value, dict):
        return {k: masked(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [masked(v) for v in value]
    return value


def withheld_events(ws: Workspace, events: list[Any]) -> Callable[[Any], bool]:
    """Whether an event (an `AuditEvent` of this project) is about a subject D-15 withholds now. Nothing is when nothing
    is blinded; each page's rule is read only when an event of its kind is listed."""
    prefix = f"{ws.project_id}/"
    kinds = {e.resource_type for e in events}
    hidden = blinded_sources(ws) if kinds & {"dataroom", "document"} else BlindedSources()
    intake = _blinded_intake(ws) if "intake" in kinds else set()
    room = _room(ws, hidden) if hidden and kinds & {"dataroom", "document"} else None
    files = set(hidden.files) | set(room[0].files if room else ())
    documents = {f"doc-{sha[:12]}" for sha in files}

    def about(event: Any) -> bool:
        rid = event.resource_id.removeprefix(prefix)
        if event.resource_type == "intake":
            return rid in intake
        if event.resource_type == "document":
            return rid in documents
        if event.resource_type == "dataroom" and room is not None:
            w, decisions = room
            return (rid in decisions or w.file(rid) or w.held(rid)
                    or any(w.names(x) for x in (rid, event.reason, _text(event.before), _text(event.after))))
        return False

    return about


def _blinded_intake(ws: Workspace) -> set[str]:
    """The intake events about a blinded study or a file holding its values (`intake_decisions.blinded_audit`): none while
    nothing is blinded, and none asked for in a project the intake pipeline never wrote to."""
    base = IntakeStore(ws).base
    if base is None or not base.exists():
        return set()
    hidden = intake_review.blinded_subjects(ws, project_record(ws), model_risk(ws))
    return intake_decisions.blinded_audit(ws, reader=LedgerView(ws), hidden=hidden) if hidden else set()


def _room(ws: Workspace, hidden: BlindedSources) -> tuple[RoomWithheld, set[str]] | None:
    """What the room withholds now and its decisions about it, or None for a project without a room."""
    store = DataRoomStore(ws)
    if store.base is None or not store.base.exists():
        return None
    view = room_of(store)
    w = withheld_of(view, hidden)
    return (w, held_decisions(view, w)) if w else None


def _text(value: Any) -> str:
    """Every string and number of a before or after, joined, for `RoomWithheld.names`."""
    if isinstance(value, dict):
        return " ; ".join(_text(v) for v in value.values())
    if isinstance(value, list | tuple):
        return " ; ".join(_text(v) for v in value)
    return "" if value is None or isinstance(value, bool) else str(value)
