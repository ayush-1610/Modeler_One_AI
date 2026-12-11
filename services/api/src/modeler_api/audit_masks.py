"""The audit trail as a reader may see it under D-15 (T67): an event about a blinded study, or about a file that holds a
blinded study's values, has the digits of its reason and of its before and after masked while the study is blinded, as
the delivery masks a decision's why (`intake_decisions.mask`). A read-side view only: the chain keeps every event as
written, and `chain_verifies` and `row_hash` are computed on the stored record.

Which events are about a withheld subject, by the rule of the page each comes from (no second list):
- intake: the delivery's rule (`intake_decisions.blinded_audit`);
- dataroom: the room's rule as the send applies it (`withheld_of`, `held_scope(held_studies)`): a decision the room
  leaves out, an event on a withheld file, one whose resource, reason or values name a withheld study or a study whose
  values rest on a withheld file (a value's key `study.n[EX-01]`), and a study the project's rule withholds though the
  room never read it (`BlindedSources.withholds`);
- document: an event on a file the project's rule or the room withholds;
- dataset: an event on a dataset the project's rule withholds (`BlindedSources.holds`, as `deps.redact` reads it).
A rule that cannot be read masks every event of its kind (hiding too much is the safe failure, TRACKER decisions).

The evidence (T72, UX-22): a value cited from a file the project's rule or the room withholds now, or whose conditions
name a withheld study, is read with its value, PK-Sim value, quote and conversion left out and every digit of its text
masked, `withheld` saying so (`evidence_mask`): the document events' rule, so a file is withheld for its values where its
events are. Read-side only: the stored item is unchanged and is shown as written once the study is not blinded.

The brief (T92, D8): a citation quoting a file the project's rule or the room withholds now (`withheld_files`) is left
out of every answer that carries the brief: its pages (`GET /brief`, `PUT /brief`, the item and question routes, the
fill's answer; `without_withheld_cites`), the artifact routes (a version's content; its history's and an impact's
changes, `brief_changes`). Read-side only, as the evidence: the brief keeps the room's citations as drafted (stripping
them on write would lose them for good, since an unchanged draft is not redrafted), so they show again once the study is
not blinded. A rule that cannot be read hides every citation of a file.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from typing import Any

from modeler_api.deps import blinded_sources, model_risk, project_record
from modeler_api.room_cache import room_of
from modeler_project import ArtifactKind, intake_decisions, intake_review
from modeler_project.blinded_sources import BlindedSources
from modeler_project.dataroom import DataRoomStore
from modeler_project.dataroom.withheld import LINE, RoomWithheld, held_decisions, held_scope, held_studies, withheld_of
from modeler_project.intake_store import IntakeStore
from modeler_project.ledger_view import LedgerView
from modeler_project.workspace import Workspace

log = logging.getLogger(__name__)
WITHHELD = "withheld (blinded)"                    # the word every view of a withheld value shows (web `WITHHELD`)
_KEYED = re.compile(r"\[([^\]]+)\]")              # a room value's study, `study.n_completed[EX-01]`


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
    every: set[str] = set()                       # the kinds whose rule could not be read: all their events masked

    def read(kind_set: set[str], fn: Callable[[], Any], empty: Any) -> Any:
        if not kinds & kind_set:
            return empty
        try:
            return fn()
        except Exception:
            log.exception("D-15 rule for %s events unreadable in project %s: their values are masked", kind_set, ws.project_id)
            every.update(kind_set)
            return empty

    hidden: BlindedSources = read({"dataroom", "document", ArtifactKind.DATASET.value}, lambda: blinded_sources(ws),
                                  BlindedSources())
    intake: set[str] = read({"intake"}, lambda: _blinded_intake(ws), set())
    room = read({"dataroom", "document"}, lambda: _room(ws, hidden), None) if hidden else None
    documents = {f"doc-{sha[:12]}" for sha in _files(hidden, room)}
    listed = RoomWithheld({s: LINE for s in hidden.listed}, {}) if hidden else RoomWithheld({}, {})

    def about_room(rid: str, event: Any) -> bool:
        words = (rid, event.reason, _text(event.before), _text(event.after))
        if any(hidden.withholds(s) for s in _KEYED.findall(rid)) or any(listed.names(x) for x in words):
            return True
        if room is None:
            return False
        scope, decisions = room
        return rid in decisions or scope.file(rid) or scope.held(rid) or any(scope.names(x) for x in words)

    def about(event: Any) -> bool:
        kind, rid = event.resource_type, event.resource_id.removeprefix(prefix)
        if kind in every:
            return True
        if kind == "intake":
            return rid in intake
        if not hidden:
            return False
        if kind == "document":
            return rid in documents
        if kind == "dataroom":
            return about_room(rid, event)
        if kind == ArtifactKind.DATASET.value:
            return _dataset_held(ws, hidden, rid.split("@", 1)[0])
        return False

    return about


def evidence_mask(ws: Workspace, hidden: BlindedSources | None = None) -> Callable[[dict[str, Any]], dict[str, Any]]:
    """How an evidence item's view (`EvidenceItem` content, or `inputs.evidence_view`) is read now under D-15: as written
    with `withheld` None, or masked (`withheld_evidence`). Withheld: an item cited from a file the project's rule or the
    room withholds (the document events' rule above), or whose conditions name a study the rule or the room withholds
    (the room's: every study whose values rest on a withheld file, as the send withholds it). A rule that cannot be read
    masks every item cited from a file, given by the client or naming a study (hiding too much is the safe failure).
    `hidden`: the project's rule, when the caller has it."""
    try:
        hidden = blinded_sources(ws) if hidden is None else hidden
        room = _room(ws, hidden) if hidden else None
    except Exception:
        log.exception("D-15 rule for the evidence unreadable in project %s: values from a file, the client or a study are "
                      "masked", ws.project_id)
        return lambda view: (withheld_evidence(view) if (view.get("source") or {}).get("doc_sha256")
                             or view.get("provider") == "CLIENT" or _studies_named(view) else {**view, "withheld": None})
    files = _files(hidden, room)
    scope = room[0] if room else None

    def held(view: dict[str, Any]) -> bool:
        if not hidden:
            return False
        if (view.get("source") or {}).get("doc_sha256") in files:
            return True
        return any(hidden.withholds(v) or (scope is not None and scope.held(v)) for v in _studies_named(view))

    return lambda view: withheld_evidence(view) if held(view) else {**view, "withheld": None}


def _studies_named(view: dict[str, Any]) -> list[str]:
    """The study ids an evidence item's conditions name (a condition whose key says study)."""
    return [str(v) for k, v in (view.get("conditions") or {}).items() if "study" in str(k).casefold() and v]


def withheld_evidence(view: dict[str, Any]) -> dict[str, Any]:
    """An evidence item's view with its value withheld: no value, PK-Sim value, quote or conversion; every digit of its
    note, reasons, flags, conditions, proposal and locator masked; which file and its decision kept (what a page says is withheld)."""
    out = {**view, "withheld": WITHHELD, "value": None, "value_pksim": None, "quote": ""}
    if "conversion" in out:
        out["conversion"] = ""
    # flags too: a failed conversion's flag quotes the value ("needs_conversion: … 45.0 looks like a percentage")
    for key in ("note", "decision_reason", "grade_reason", "conditions", "proposed", "flags"):
        if key in out:
            out[key] = masked(out[key])
    if isinstance(out.get("source"), dict):
        out["source"] = {**out["source"], "locator": masked(out["source"].get("locator"))}
    return out


def withheld_files(ws: Workspace, hidden: BlindedSources | None = None) -> frozenset[str] | None:
    """The sha256 of every file D-15 withholds now, the project's rule's and the room's (as the send withholds them, the
    document events' rule above); None when the rule cannot be read (the caller then hides every citation of a file).
    `hidden`: the project's rule, when the caller has it."""
    try:
        hidden = blinded_sources(ws) if hidden is None else hidden
        return frozenset(_files(hidden, _room(ws, hidden))) if hidden else frozenset()
    except Exception:
        log.exception("D-15 rule for the files unreadable in project %s: every citation of a file is hidden", ws.project_id)
        return None


def _cites_file(x: Any, files: frozenset[str] | None) -> bool:
    """Whether `x` is a quote from a withheld file: a brief citation (`doc_sha256`, `quote`) or a room cite (`file`,
    `sha256`, `quote`); with the rule unreadable (`files` None), any citation of a file."""
    if not isinstance(x, dict) or "quote" not in x:
        return False
    sha = x.get("doc_sha256") if "doc_sha256" in x else x.get("sha256") if {"file", "sha256"} <= x.keys() else None
    if sha is None:
        return False
    return files is None or sha in files


def without_withheld_cites(item: Any, files: frozenset[str] | None) -> Any:
    """`item` (a dumped brief, a brief view, a room basis) without any quote from a file D-15 withholds now, at any depth:
    each such citation is left out of its list, with its words, its file's sha256 and its locator (T92, D8: the brief is
    drafted from the live room, whose arms quote the study's synopsis). Read-side: the stored brief keeps its citations,
    shown as written once the study is not blinded."""
    if files is not None and not files:
        return item

    def strip(x: Any) -> Any:
        if isinstance(x, dict):
            # a client-review offer (`study_offers._offer`: value, label, source, document) whose source is a withheld
            # citation keeps its value and loses its source; any other citation held as a field is left as it is
            offer = {"value", "label", "source", "document"} <= x.keys() and _cites_file(x.get("source"), files)
            return {k: None if offer and k == "source" else strip(v) for k, v in x.items()}
        if isinstance(x, list | tuple):
            return [strip(v) for v in x if not _cites_file(v, files)]
        return x

    return strip(item)


def brief_changes(changes: list[dict[str, Any]], contents: Any, files: frozenset[str] | None) -> list[dict[str, Any]]:
    """A brief's field changes (`diff.Change` as dicts: version history, an edit's impact) as a reader may see them under
    D-15 (T92, D8): a change at the place of a withheld citation in any of `contents` (the brief versions the changes
    compare), or inside it, is left out, as is one whose before or after is a whole withheld citation; a subtree before
    or after keeps everything but its withheld citations. By place, never by comparing values: matching a change's value
    against the withheld quotes would tell a reader which of their guesses is the quote (the second security review). A
    rule that cannot be read (`files` None) leaves out every change to a citation."""
    if files is not None and not files:
        return changes
    at = _withheld_paths(contents, files)

    def under(path: str) -> bool:
        # a change at a withheld citation or inside it (its quote, page, locator, source), in either version: by its
        # place, whatever its value (the security review's leaf-diff case)
        return any(path == p or path.startswith((f"{p}.", f"{p}[")) for p in at)

    def shown(v: Any) -> Any:
        return without_withheld_cites(v, files) if isinstance(v, dict | list) else v

    return [{**c, "before": shown(c.get("before")), "after": shown(c.get("after"))} for c in changes
            if not (files is None and "citations" in str(c.get("path", "")))
            and not under(str(c.get("path", "")))
            and not _cites_file(c.get("before"), files) and not _cites_file(c.get("after"), files)]


def _withheld_paths(contents: Any, files: frozenset[str] | None) -> set[str]:
    """The place of every withheld citation in each of `contents` (brief versions), spelled as `diff.Change.path` is:
    keys joined by ".", list items as "[i]"."""
    out: set[str] = set()

    def walk(x: Any, path: str) -> None:
        if isinstance(x, dict):
            if path and _cites_file(x, files):
                out.add(path)
                return
            for k, v in x.items():
                walk(v, f"{path}.{k}" if path else str(k))
        elif isinstance(x, list | tuple):
            for i, v in enumerate(x):
                walk(v, f"{path}[{i}]")

    for content in contents if isinstance(contents, list | tuple) else [contents]:
        walk(content, "")
    return out


def _files(hidden: BlindedSources, room: tuple[RoomWithheld, set[str]] | None) -> set[str]:
    """The files withheld now: the project's rule's and the room's (as the send withholds them)."""
    return set(hidden.files) | set(room[0].files if room else ())


def _blinded_intake(ws: Workspace) -> set[str]:
    """The intake events about a blinded study or a file holding its values (`intake_decisions.blinded_audit`): none while
    nothing is blinded, and none asked for in a project the intake pipeline never wrote to."""
    base = IntakeStore(ws).base
    if base is None or not base.exists():
        return set()
    hidden = intake_review.blinded_subjects(ws, project_record(ws), model_risk(ws))
    return intake_decisions.blinded_audit(ws, reader=LedgerView(ws), hidden=hidden) if hidden else set()


def _room(ws: Workspace, hidden: BlindedSources) -> tuple[RoomWithheld, set[str]] | None:
    """What the room withholds now as the send does (the rule's studies, every study whose values rest on a withheld file,
    and the withheld files) and its decisions about them; None for a project without a room or nothing withheld in it."""
    store = DataRoomStore(ws)
    if store.base is None or not store.base.exists():
        return None
    view = room_of(store)
    w = withheld_of(view, hidden)
    if not w:
        return None
    scope = held_scope(w, held_studies(view, w))
    return scope, held_decisions(view, scope)


def _dataset_held(ws: Workspace, hidden: BlindedSources, dataset_id: str) -> bool:
    """Whether the dataset's values are withheld now, by its latest version (as `deps.redact` reads it)."""
    version = ws.latest(ArtifactKind.DATASET, dataset_id)
    return hidden.holds(version.content if version is not None else {"id": dataset_id})


def _text(value: Any) -> str:
    """Every string and number of a before or after, joined, for `RoomWithheld.names`."""
    if isinstance(value, dict):
        return " ; ".join(_text(v) for v in value.values())
    if isinstance(value, list | tuple):
        return " ; ".join(_text(v) for v in value)
    return "" if value is None or isinstance(value, bool) else str(value)
