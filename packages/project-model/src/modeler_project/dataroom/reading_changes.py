"""A project changing the reading it uses of a file (spec 2026-12-10 §5.1 and §5.3, plan 2026-12-11 §T80, §T81). Three ways,
all audited, and no other:

- a person accepts a reading (`take_reading`): a re-read, an added one, another project's correction;
- a person corrects the reading the project uses (`correct_reading`), signed: the correction is a new reading, which
  the project uses from now on;
- the send takes the additive readings waiting (`waiting_additions`): the checklists gained items, a run read them
  alone, and the project takes them at its next send, never before and never retroactively. What the send would add is
  said in its notes (`addition_notes`) before it is signed.

Taking a reading rewrites the project's extraction of the file from it, so every module after the extraction reads it,
together with what A9 found when the reading was made (`FileReading.check`): the project's review of the file and the
checker as its author, so the room shows it for a person without asking a model again (`write_extraction`).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from modeler_intake.room_specs import Extraction, TableDescription
from modeler_project.dataroom.file_readings import (
    IMPORTED,
    FactCorrection,
    FileReading,
    ItemStatus,
    ReadFact,
    ReadingStore,
    extraction_of,
    made_from,
    reading_diff,
    same_lines,
)
from modeler_project.dataroom.model import FileView
from modeler_project.dataroom.store import DataRoomStore


def write_extraction(store: DataRoomStore, reading: FileReading, path: str, *, note: str) -> None:
    """The project's extraction of the file at `path` from `reading` (`extraction_of`), its author, and what A9 found when
    the reading was made: the project's review of the file (replacing an earlier one, which was of another reading), and
    the checker as the file's "check" author, when it checked. A reading with no check (an imported one) leaves the
    review as it was. Nothing is asked of a model."""
    sha = reading.sha256
    extraction, agent = extraction_of(reading, path)
    store.put_extraction(extraction, sha, agent=agent)
    store.record_author(stage="extract", file=path, model=agent["model"] or "no model", identity=agent["identity"],
                        prompt=agent["prompt"], note=note)
    check = reading.check
    if check is None or not check.identity:
        # nothing was checked: no review says so (an earlier reading's stands only for an imported one)
        if reading.kind != IMPORTED and store.review(sha) is not None:
            store.put_review(sha, [], agent="", extraction=store.extraction_stamp(sha))
        return
    numbered = {(t.kind, t.part, t.first_line, t.last_line): n for n, t in enumerate(reading.tables, start=1)}
    issues = [{"table": numbered.get((f.kind, f.part, f.first_line, f.last_line), 0), "ok": False,
               "issue": f.issue + (" (the reader then described the table again; not checked again)" if f.corrected else "")}
              for f in check.findings]
    store.put_review(sha, issues, agent=check.by, extraction=store.extraction_stamp(sha))
    store.record_author(stage="check", file=path, model=check.by, identity=check.identity, prompt=reading.reader.prompt_version,
                        note="checked when the file was read" + (
                            "; not a second opinion: the same model wrote the extraction" if check.same_model else ""))


def _room_file(store: DataRoomStore, sha256: str) -> FileView:
    file = next((f for f in store.files() if f.sha256 == sha256 and not f.duplicate_of), None)
    if file is None:
        raise KeyError(f"no file {sha256} in the room")
    return file


def _follow(store: DataRoomStore, reading: FileReading, file: FileView, *, note: str) -> None:
    """The project's extraction of `file` written from `reading`, the one it now uses, when the project uses the file
    and its extraction is not that reading's already."""
    known = store.extraction(reading.sha256)
    used = known is not None or file.triage is None or file.triage.purpose == "used"
    if not used or made_from(known[1] if known is not None else None, reading):
        return
    write_extraction(store, reading, file.path, note=note)


def take_reading(store: DataRoomStore, reading: FileReading, *, by: str, reason: str) -> None:
    """The project uses `reading` for its file from now on: accepted (a line and an audit record, with who and why), and
    the project's extraction written from it when the project uses the file."""
    file = _room_file(store, reading.sha256)
    ReadingStore(store.ws).accept(reading.sha256, reading.reading_id, project_id=store.ws.project_id, by=by, reason=reason)
    _follow(store, reading, file, note=f"frozen reading {reading.reading_id}, taken by a person")


def correct_reading(store: DataRoomStore, sha256: str, base_id: str, changes: Sequence[FactCorrection], *, by: str,
                    why: str, signature_id: str) -> FileReading:
    """A person's correction of the reading the project uses for one of its files (`ReadingStore.correct`: a new reading,
    frozen, its signed record in corrections.jsonl, audited, accepted for this project), and the project's extraction
    written from it. `signature_id`: the person's signature of the correction's record, taken with the step-up."""
    file = _room_file(store, sha256)
    reading = ReadingStore(store.ws).correct(sha256, base_id, changes, by=by, why=why, signature_id=signature_id)
    _follow(store, reading, file, note=f"frozen reading {reading.reading_id}, corrected by a person")
    return reading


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


__all__ = ["Addition", "addition_notes", "correct_reading", "take_reading", "waiting_additions", "write_extraction"]
