"""A project changing the reading it uses of a file (spec 2026-12-10 §5.1 and §5.3, plan 2026-12-11 §T80). Two ways, both
audited, and no other:

- a person accepts a reading (`take_reading`): a re-read, an added one, another project's correction;
- the send takes the additive readings waiting (`waiting_additions`): the checklists gained items, a run read them
  alone, and the project takes them at its next send, never before and never retroactively. What the send would add is
  said in its notes (`addition_notes`) before it is signed.

Taking a reading rewrites the project's extraction of the file from it, so every module after the extraction reads it.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from modeler_intake.room_specs import Extraction, TableDescription
from modeler_project.dataroom.file_readings import (
    FileReading,
    ItemStatus,
    ReadFact,
    ReadingStore,
    extraction_of,
    made_from,
    reading_diff,
    same_lines,
)
from modeler_project.dataroom.store import DataRoomStore


def take_reading(store: DataRoomStore, reading: FileReading, *, by: str, reason: str) -> None:
    """The project uses `reading` for its file from now on: accepted (a line and an audit record, with who and why), and
    the project's extraction written from it when the project uses the file."""
    sha = reading.sha256
    file = next((f for f in store.files() if f.sha256 == sha and not f.duplicate_of), None)
    if file is None:
        raise KeyError(f"no file {sha} in the room")
    ReadingStore(store.ws).accept(sha, reading.reading_id, project_id=store.ws.project_id, by=by, reason=reason)
    known = store.extraction(sha)
    used = known is not None or file.triage is None or file.triage.purpose == "used"
    if not used or made_from(known[1] if known is not None else None, reading):
        return
    extraction, agent = extraction_of(reading, file.path)
    store.put_extraction(extraction, sha, agent=agent)
    store.record_author(stage="extract", file=file.path, model=agent["model"] or "no model", identity=agent["identity"],
                        prompt=agent["prompt"], note=f"frozen reading {reading.reading_id}, taken by a person")


@dataclass(frozen=True)
class Addition:
    """An additive reading waiting for the project's next send: the reading it uses now, and the one it would take."""

    path: str
    base: FileReading
    reading: FileReading

    @property
    def sha256(self) -> str:
        return self.reading.sha256

    @property
    def extraction(self) -> Extraction:
        """The project's extraction of the file as it would be once taken."""
        return extraction_of(self.reading, self.path)[0]


def waiting_additions(store: DataRoomStore) -> list[Addition]:
    """Every additive reading the next send takes: of a file whose extraction the project holds, the additive reading
    waiting for it, when it was made from the lines the project reads now."""
    readings, project = ReadingStore(store.ws), store.ws.project_id
    out = []
    for f in store.files():
        if f.duplicate_of or f.same_content_as or store.extraction(f.sha256) is None:
            continue
        used, waiting = readings.used(f.sha256, project), readings.waiting_additive(f.sha256, project)
        if used is None or waiting is None:
            continue
        doc = store.doc(f.sha256)
        if doc is not None and same_lines(waiting, doc, ocr=bool(f.ocr_pages)):
            out.append(Addition(f.path, used, waiting))
    return out


def _fact(f: ReadFact) -> str:
    about = f" ({f.fact.subject})" if f.fact.subject else ""
    return f"{f.fact.field}{about} = {f.fact.value} {f.fact.unit}".strip()


def _table(t: TableDescription) -> str:
    return f"a table of kind {t.kind} on {t.part}, lines {t.first_line}-{t.last_line}"


_NOT_READ = {"not_in_file": "not in the file", "readings_disagree": "two readings disagree, for you to settle",
             "unreadable": "could not be read"}


def _item(s: ItemStatus) -> str:
    return f"{s.field}: {_NOT_READ[s.state]}"


def addition_notes(additions: Sequence[Addition], withheld: Callable[[str], bool]) -> list[str]:
    """What the send adds, one line a file: each fact and table, and each new item that gave none. Of a file `withheld`
    says D-15 withholds, only that it gains them."""
    notes = []
    for a in additions:
        head = f"{a.path}: this send takes what the checklists now also ask ({a.reading.reading_id})"
        if withheld(a.sha256):
            notes.append(f"{head}; the file is withheld until the MAP is signed (D-15)")
            continue
        diff = reading_diff(a.base, a.reading)
        said = [*(_fact(f) for f in diff.added), *(_table(t) for t in diff.tables_added),
                *(_item(s) for s in diff.new_items if s.state != "read")]
        notes.append(f"{head}: {'; '.join(said) or 'nothing the project did not have'}")
    return notes


__all__ = ["Addition", "addition_notes", "take_reading", "waiting_additions"]
