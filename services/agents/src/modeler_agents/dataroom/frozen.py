"""The room reads through frozen readings (spec 2026-12-10 §5.1, plan 2026-12-11 §T79): a file of a project is read
once per tenant into a frozen reading (`modeler_project.dataroom.file_readings`), and every project with the same bytes
uses that reading, with no model call and the same facts.

    reading_for(store, readings, path, doc, sha256, *, model, second, by, log_step, ocr, checker) -> (FileReading, read now?)
    import_extraction(store, readings, sha256, extraction, *, project_id, by) -> FileReading
    reread(store, readings, sha256, *, model, second, by, log_step, checker) -> FileReading   (not accepted)
    add_items(store, readings, sha256, doc, *, model, second, by, log_step, ocr, sets, checker) -> FileReading | None
    extraction_of(reading, path) -> (Extraction, agent record)                      (from `file_readings`)

Rules:
- **The reading a project uses** is found in this order: the one it accepted (`ReadingStore.used`), else the tenant's
  reading of these bytes by this reader (`ReadingStore.current`: same content, same `reader_version`), accepted for the
  project with no model call, else a first reading made now (`checklist_reader.read_file`), frozen (`put`) and
  accepted. Nothing of a file is frozen until its whole reading is made: a pause, a spent cap or a model that gave no
  answer leave nothing, and the next run reads the file from its start (Review focus 2).
- **A9 checks a reading once, as it is made** (plan T79, T80): the tables of a first reading, a re-read and the new
  tables of an additive reading are checked before `put` (`checklist_reader.check_tables`); its findings are the one
  re-ask, and are recorded in the reading (`FileReading.check`). A frozen reading, used or the tenant's, is never
  checked again: a project that takes it takes the check with it. No checker (`checker` None) is recorded, not hidden.
- **A frozen reading is never read again by a run**, `redo` included: re-reading on purpose is the room's offer
  (`reread`, plan T80). What it makes is frozen beside the project's reading and not accepted: a person sees what
  changed and takes it or keeps the old one.
- **A checklist that gained items** (spec §5.3): a run reads those items alone (`add_items`: an `additive` reading,
  everything read before copied unchanged), only for a reading that differs from one made now by the checklists alone
  (the same prompt, lines, parser and OCR), never for an imported one. It waits: the project takes it at its next send.
- **A project's extraction from before the switch is kept as it is** (Review focus 1): it is wrapped as an `imported`
  reading accepted for that project only (never the tenant's, never offered to another project), and its
  `extractions/<sha>.json` is not written again, so nothing downstream changes and no model is asked.
- **The project's extraction** is `to_extraction(reading, path)`: the reading's facts and tables with the project's path,
  and an agent record naming the reading (`{"agent": "reader", "reading": "r001", "reader_version": …}`), so every module
  after `read_extractions` reads it as before.
- **Accepted, audited.** The run accepts a reading for a project the first time the project uses those bytes (the
  run's starter, with why); a later change of reading is a person's: accepting it, or the send that takes an additive
  one (T80).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from modeler_agents.dataroom.checklist_reader import (
    check_tables,
    only_the_checklists_differ,
    read_additional,
    read_file,
    reading_version,
)
from modeler_agents.llm import ChatModel
from modeler_intake.room_specs import Extraction
from modeler_intake.source_model import SourceDocument
from modeler_project.dataroom.file_readings import (
    IMPORTED,
    READER,
    FileReading,
    ItemStatus,
    Position,
    ReaderIdentity,
    ReadFact,
    ReadingStore,
    extraction_of,
    made_from,
    missing_items,
)
from modeler_project.dataroom.reading_checklists import ChecklistItem, ChecklistSet, checklists
from modeler_project.dataroom.store import DataRoomStore

Second = ChatModel | Callable[[], ChatModel | None] | None     # the second reading's model, or a function giving it


def reading_for(store: DataRoomStore, readings: ReadingStore, path: str, doc: SourceDocument, sha256: str, *,
                model: ChatModel, second: Second, by: str, log_step: Callable[[dict[str, Any]], None], ocr: bool,
                sets: ChecklistSet | None = None, checker: Second = None) -> tuple[FileReading, bool]:
    """The reading this project uses for the file at `path` (its content `sha256`, parsed as `doc`), and whether it was
    read now (True: the model was asked in this call). `ocr`: whether the run reads scans by OCR (part of the reading's
    key); `sets`: the checklists (default: the owner-approved set). `by`: who the run reads for (the run's starter): it
    accepts the reading for the project. `path` is the project's own: it goes to the acceptance's reason (the project's
    audit), never into the reading. `second` may be given as a function: it is called only when the file is read now,
    so a second model that cannot be used stops only a run that needs it. `checker`: A9's model, likewise (None: none set
    up); it checks the new reading's tables once, before it is frozen."""
    project = store.ws.project_id
    used = readings.used(sha256, project)
    if used is not None:
        return used, False
    sets = sets or checklists()
    frozen = readings.current(sha256, reading_version(doc, checklists=sets, ocr=ocr))
    if frozen is not None:
        readings.accept(sha256, frozen.reading_id, project_id=project, by=by,
                        reason=f"{path}: the tenant's frozen reading of these bytes, used with no model call")
        return frozen, False
    made = read_file(model, doc, sha256, checklists=sets, by=by, log_step=log_step, ocr=ocr, second=_given(second))
    made = check_tables(_given(checker), model, doc, made, log_step=log_step)
    stored = readings.put(made)
    # another run may have frozen its first reading of the same bytes while this one read: that one is used (one first
    # reading per reader_version, plan T73), and this call's is dropped
    read_now = stored.model_copy(update={"reading_id": ""}) == made
    if stored.reading_id:
        readings.accept(sha256, stored.reading_id, project_id=project, by=by,
                        reason=f"{path}: {'read in this run' if read_now else 'read by another run at the same time'}, "
                               "this project's first reading of these bytes")
    return stored, read_now


def _given(second: Second) -> ChatModel | None:
    """The second reading's model, asked for now that a file is read (a function gives it only then)."""
    return second() if callable(second) and not hasattr(second, "complete") else second


def reread(store: DataRoomStore, readings: ReadingStore, sha256: str, *, model: ChatModel, second: Second, by: str,
           log_step: Callable[[dict[str, Any]], None], sets: ChecklistSet | None = None,
           checker: Second = None) -> FileReading:
    """The file read again from its start, on a person's word (spec §5.1, G5): a new reading beside the one the project
    uses (kind "reread", based on it), frozen and NOT accepted, so nothing in the project changes until a person takes
    it. A9 checks its tables once, as for any reading being made. A pause or a model that gave no answer
    (`NotAnswered`) freezes nothing."""
    used = readings.used(sha256, store.ws.project_id)
    file = next((f for f in store.files() if f.sha256 == sha256 and not f.duplicate_of), None)
    doc = store.doc(sha256) if file is not None else None
    if used is None or file is None or doc is None:
        raise ValueError(f"this project has no reading of {sha256[:12]}… to read again: run the room first")
    made = read_file(model, doc, sha256, checklists=sets or checklists(), by=by, log_step=log_step,
                     ocr=bool(file.ocr_pages), second=_given(second))
    made = check_tables(_given(checker), model, doc, made, log_step=log_step)
    return readings.put(made.model_copy(update={"kind": "reread", "based_on": used.reading_id}))


def items_to_add(readings: ReadingStore, sha256: str, project_id: str, doc: SourceDocument, *, ocr: bool,
                 sets: ChecklistSet | None = None) -> tuple[FileReading, tuple[ChecklistItem, ...]] | None:
    """What the project's reading of a file lacks of the checklists as they are now: the reading to add to (the one
    already waiting, else the one the project uses) and the items it never asked. None when there is nothing to add: it
    asked them all, or it was made otherwise than this reader reads now (a re-read is offered instead), or it is an
    imported reading, which is kept as it is."""
    used = readings.used(sha256, project_id)
    if used is None or used.kind == IMPORTED:
        return None
    sets = sets or checklists()
    base = readings.waiting_additive(sha256, project_id) or used
    if not only_the_checklists_differ(base, doc, checklists=sets, ocr=ocr):
        return None
    missing = missing_items(base, sets)
    return (base, missing) if missing else None


def add_items(store: DataRoomStore, readings: ReadingStore, sha256: str, doc: SourceDocument, *, model: ChatModel,
              second: Second, by: str, log_step: Callable[[dict[str, Any]], None], ocr: bool,
              sets: ChecklistSet | None = None, checker: Second = None) -> FileReading | None:
    """The items the checklists gained since this project's reading of the file, read now into an additive reading,
    frozen and not accepted: the project takes it at its next send (spec §5.3), or when a person accepts it. None when
    there is nothing to add. A9 checks the tables the new items gave, once, before it is frozen."""
    sets = sets or checklists()
    todo = items_to_add(readings, sha256, store.ws.project_id, doc, ocr=ocr, sets=sets)
    if todo is None:
        return None
    base, items = todo
    made = read_additional(model, doc, base, items, by=by, log_step=log_step, second=_given(second), checklists=sets)
    made = check_tables(_given(checker), model, doc, made, first=len(base.tables), log_step=log_step)
    return readings.put(made)


def import_extraction(store: DataRoomStore, readings: ReadingStore, sha256: str, extraction: Extraction, *,
                      project_id: str, by: str) -> FileReading:
    """A project's extraction from before the switch (A8's, made per question), kept as this project's reading: its facts,
    tables and the checklist ids it did not find, with no path, read "imported"; accepted for `project_id` only. The
    extraction's agent record (its model and prompt) is the reading's reader. Nothing is read and nothing is asked."""
    got = store.extraction(sha256)
    agent = got[1] if got is not None else {}
    what = " ".join(x for x in (agent.get("agent", ""), agent.get("prompt", "")) if x) or "unknown"
    models = tuple(x for x in (agent.get("identity", "") or agent.get("model", ""),) if x)
    reading = FileReading(
        sha256=sha256, kind=IMPORTED, project=project_id, doc_types=(),
        facts=tuple(ReadFact(fact=f.model_copy(update={"file": ""}), how=IMPORTED, position=Position(part=f.part))
                    for f in extraction.facts),
        tables=tuple(t.model_copy(update={"file": ""}, deep=True) for t in extraction.tables),
        # A8's `not_found` are the question card's checklist ids; each is kept as written, so the project's extraction
        # made from this reading gives them back
        items=tuple(ItemStatus(item=x, field=x, state="not_in_file", reason="not found by the extraction before the switch")
                    for x in dict.fromkeys(extraction.not_found)),
        reader=ReaderIdentity(reader_version=f"{IMPORTED}: {what}", checklist_version="", prompt_version=agent.get("prompt", ""),
                              lines_version="", parser="", models=models),
        read_at=datetime.now(UTC), by=by, calls=0, cost_usd=0.0)
    stored = readings.put(reading)
    if stored.reading_id:
        readings.accept(sha256, stored.reading_id, project_id=project_id, by=by,
                        reason="this project's extraction from before frozen readings, kept as it was (no model call)")
    return stored


__all__ = ["IMPORTED", "READER", "add_items", "extraction_of", "import_extraction", "items_to_add", "made_from",
           "read_additional", "reading_for", "reread"]
