"""The room reads through frozen readings (spec 2026-12-10 §5.1, plan 2026-12-11 §T79): a file of a project is read
once per tenant into a frozen reading (`modeler_project.dataroom.file_readings`), and every project with the same bytes
uses that reading, with no model call and the same facts.

    reading_for(store, readings, path, doc, sha256, *, model, second, by, log_step, ocr) -> (FileReading, read now?)
    import_extraction(store, readings, sha256, extraction, *, project_id, by) -> FileReading
    extraction_of(reading, path) -> (Extraction, agent record)

Rules:
- **The reading a project uses** is found in this order: the one it accepted (`ReadingStore.used`), else the tenant's
  reading of these bytes by this reader (`ReadingStore.current`: same content, same `reader_version`), accepted for the
  project with no model call, else a first reading made now (`checklist_reader.read_file`), frozen (`put`) and
  accepted. Nothing of a file is frozen until its whole reading is made: a pause, a spent cap or a model that gave no
  answer leave nothing, and the next run reads the file from its start (Review focus 2).
- **A frozen reading is never read again by a run**, `redo` included: re-reading on purpose is the room's offer (T80).
- **A project's extraction from before the switch is kept as it is** (Review focus 1): it is wrapped as an `imported`
  reading accepted for that project only (never the tenant's, never offered to another project), and its
  `extractions/<sha>.json` is not written again, so nothing downstream changes and no model is asked.
- **The project's extraction** is `to_extraction(reading, path)`: the reading's facts and tables with the project's path,
  and an agent record naming the reading (`{"agent": "reader", "reading": "r001", "reader_version": …}`), so every module
  after `read_extractions` reads it as before.
- **Accepted, audited.** The run accepts a reading for a project the first time the project uses those bytes (the
  run's starter, with why); a later change of reading is a person's (T80).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from modeler_agents.dataroom.checklist_reader import read_file, reading_version
from modeler_agents.llm import ChatModel
from modeler_intake.room_specs import Extraction
from modeler_intake.source_model import SourceDocument
from modeler_project.dataroom.file_readings import (
    FileReading,
    ItemStatus,
    Position,
    ReaderIdentity,
    ReadFact,
    ReadingStore,
    to_extraction,
)
from modeler_project.dataroom.reading_checklists import ChecklistSet, checklists
from modeler_project.dataroom.store import DataRoomStore

READER = "reader"            # the agent record of an extraction made from a frozen reading
IMPORTED = "imported"        # … and the kind (and `how`) of a reading wrapped around an extraction from before the switch


def reading_for(store: DataRoomStore, readings: ReadingStore, path: str, doc: SourceDocument, sha256: str, *,
                model: ChatModel, second: ChatModel | Callable[[], ChatModel | None] | None, by: str,
                log_step: Callable[[dict[str, Any]], None], ocr: bool,
                sets: ChecklistSet | None = None) -> tuple[FileReading, bool]:
    """The reading this project uses for the file at `path` (its content `sha256`, parsed as `doc`), and whether it was
    read now (True: the model was asked in this call). `ocr`: whether the run reads scans by OCR (part of the reading's
    key); `sets`: the checklists (default: the owner-approved set). `by`: who the run reads for (the run's starter): it
    accepts the reading for the project. `path` is the project's own: it goes to the acceptance's reason (the project's
    audit), never into the reading. `second` may be given as a function: it is called only when the file is read now,
    so a second model that cannot be used stops only a run that needs it."""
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
    if callable(second) and not hasattr(second, "complete"):
        second = second()
    made = read_file(model, doc, sha256, checklists=sets, by=by, log_step=log_step, ocr=ocr, second=second)
    stored = readings.put(made)
    # another run may have frozen its first reading of the same bytes while this one read: that one is used (one first
    # reading per reader_version, plan T73), and this call's is dropped
    read_now = stored.model_copy(update={"reading_id": ""}) == made
    if stored.reading_id:
        readings.accept(sha256, stored.reading_id, project_id=project, by=by,
                        reason=f"{path}: {'read in this run' if read_now else 'read by another run at the same time'}, "
                               "this project's first reading of these bytes")
    return stored, read_now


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


def extraction_of(reading: FileReading, path: str) -> tuple[Extraction, dict[str, str]]:
    """The project's extraction of the file at `path` from `reading`, and the agent record stored with it."""
    models = reading.reader.models
    return to_extraction(reading, path), {
        "agent": READER, "reading": reading.reading_id, "reader_version": reading.reader.reader_version,
        "model": " + ".join(models), "identity": models[0] if models else "", "prompt": reading.reader.prompt_version}


def made_from(agent: dict[str, Any] | None, reading: FileReading) -> bool:
    """Whether a stored extraction (its agent record) is this reading's: one that names it, or, for an imported reading,
    the project's extraction from before the switch it was made from."""
    if agent is None:
        return False
    if agent.get("agent") == READER:
        return agent.get("reading") == reading.reading_id
    return reading.kind == IMPORTED and agent.get("agent") != "code"


__all__ = ["IMPORTED", "READER", "extraction_of", "import_extraction", "made_from", "reading_for"]
