"""Frozen file readings (spec 2026-12-10 §5.1, plan 2026-12-11 §T73): one complete, immutable reading of a file's
content, kept per tenant and shared by every project of the tenant, so the same bytes give the same facts on every run.

    <root>/<tenant>/readings/<sha256>/r001.json, r002.json, …   the readings of one content, oldest first, write-once
    <root>/<tenant>/readings/<sha256>/accepted.jsonl            which reading each project accepted, append-only
    <root>/<tenant>/readings/<sha256>/corrections.jsonl         each person's correction, signed, append-only

Rules:
- **Keyed by content.** A reading is found by the file's content sha256 and its `reader_version` (checklist set,
  reading prompt, line reader, parser and OCR setting), never by the path, the project, the question card, the triage
  or the model. The models that read it are recorded in `reader`, not keyed.
- **Context-free.** A reading holds no path: its facts and tables point to a part, a line and a cell. A project attaches
  its own path when it turns a reading into its extraction (`to_extraction`).
- **Immutable.** A reading file is written once, whole or not at all, and never rewritten. A re-read, an added
  checklist item or a correction is a new reading beside it (`based_on` names the one it starts from).
- **One first reading.** Two runs reading the same new file at once freeze one first reading: `put` creates each file
  exclusively, and a run that finds a first reading of the same `reader_version` already there gets that one back.
- **Accepted, audited.** A project uses a reading only once a person (or the run, for its first reading) accepted it:
  a line in `accepted.jsonl` and a record in the tenant's audit chain. An `imported` reading (a project's extraction
  from before the switch) is that project's alone and never becomes the tenant's reading.
- **Per tenant.** Readings sit beside the tenant's projects and are never read for another tenant.
- **Off** (every lookup a miss, nothing written) when the project store has no file root, as `AnswerCache` is.
- **Two readings that disagree keep both** (plan T78): the item is `readings_disagree` with every value (or table) the
  readings gave, and none of them is a fact of the reading, so no value is chosen; a person decides. `same_value` is
  the one rule for when two readings agree.
- **A newer reading never replaces one by itself** (plan T80, spec §5.1 G5): a re-read or a correction sits beside the
  project's reading until a person accepts it, and `reading_diff` says what it would change. An `additive` reading (the
  items a checklist gained, everything else copied unchanged) waits too (`waiting_additive`), and is taken at the
  project's next send (spec §5.3).
- **The project's extraction** of a file is made from the reading it takes (`extraction_of`); `made_from` says whether
  a stored extraction is that reading's.
- **A person's correction** ("the file says 22, not 24"; spec §5.1, plan T81) is a new reading too (`kind="correction"`,
  the person's facts `how="person"`), never an edit in place, and every one is signed (`ReadingStore.correct`): one line
  in `corrections.jsonl` keeps who, when, why, each fact before and after and the signature, and an audit record says
  it was made. The project that made it uses it from now on; another project is offered it, as a re-read. A
  disagreement a person settles is a correction. A correction with no line (its record failed) is never offered or
  accepted.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import unicodedata
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from modeler_intake.room import LINES_VERSION
from modeler_intake.room_specs import Extraction, Fact, TableDescription
from modeler_intake.source_model import SourceDocument
from modeler_project.dataroom.answer_cache import _TENANT
from modeler_project.dataroom.extract import COUNT_FIELDS, count_in, parse_number
from modeler_project.dataroom.reading_checklists import ChecklistItem, ChecklistSet, Form
from modeler_project.store import _publish  # the project store's write-once primitive: linked into place, never replaced
from modeler_project.workspace import Workspace
from pbpk_domain.atomic_io import file_lock
from pbpk_domain.units import UnitError, is_molar, minutes_per, umol_per_l_per

READINGS_DIR = "readings"
ACCEPTED = "accepted.jsonl"
CORRECTIONS = "corrections.jsonl"
READER = "reader"            # the agent record of an extraction made from a frozen reading
IMPORTED = "imported"        # … and the kind (and `how`) of a reading wrapped around an extraction from before the switch

ReadHow = Literal["code", "reader", "second", "open", "person", "imported"]
ItemState = Literal["read", "not_in_file", "readings_disagree", "unreadable"]
ReadingKind = Literal["first", "reread", "additive", "correction", "imported"]

_SHA256 = re.compile(r"[0-9a-f]{64}")
_READING_ID = re.compile(r"r(\d{3,})")
_PUT_ATTEMPTS = 1000           # each failed attempt means another run froze a reading first, so this is never reached
_PERSON_TEXT = 2000            # the longest text a person's fact may give (a value, a quote, a note …), in characters
CORRECTED = "corrected by a person"
NOT_STATED = "a person: the file does not state it"


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Position(_Frozen):
    """Where in the file's parsed lines a fact stands: a part (p<page>, sheet:<name> or body), a line, a cell."""

    part: str
    line: int | None = None
    cell: str = ""


class ReadFact(_Frozen):
    """One fact as read from the file, with how it was read and the checklist item it answers ("" from the open pass)."""

    fact: Fact
    how: ReadHow
    item: str = ""
    position: Position

    @field_validator("fact")
    @classmethod
    def _no_path(cls, fact: Fact) -> Fact:
        if fact.file != "":
            raise ValueError("a frozen reading holds no path: the fact's file must be empty (to_extraction sets it)")
        return fact


class ItemStatus(_Frozen):
    """What became of one checklist item: read, not in the file (with the parts searched), two readings that disagree
    (both values kept), or unreadable (an OCR page, say). `values` and `tables` hold what the readings gave for an item
    that is not read (both sides of a disagreement; what an unreadable item was read as elsewhere): never facts of the
    reading, so no value of theirs reaches a project."""

    item: str
    field: str
    state: ItemState
    searched: tuple[str, ...] = ()
    values: tuple[ReadFact, ...] = ()
    tables: tuple[TableDescription, ...] = ()
    reason: str = ""

    @field_validator("tables")
    @classmethod
    def _tables_have_no_path(cls, tables: tuple[TableDescription, ...]) -> tuple[TableDescription, ...]:
        if any(t.file != "" for t in tables):
            raise ValueError("a frozen reading holds no path: every table's file must be empty (to_extraction sets it)")
        return tables

    @model_validator(mode="after")
    def _a_disagreement_keeps_its_values(self) -> ItemStatus:
        if self.state == "readings_disagree" and not (self.values or self.tables):
            raise ValueError(f"{self.item}: readings that disagree keep what each gave (values or tables); none is given")
        if self.state == "read" and (self.values or self.tables):
            raise ValueError(f"{self.item}: a read item's values are the reading's facts, not its status's")
        return self


class ReaderIdentity(_Frozen):
    """Who read the file: the versions that make up `reader_version`, and the models (recorded, not keyed)."""

    reader_version: str
    checklist_version: str
    prompt_version: str
    lines_version: str
    parser: str
    models: tuple[str, ...]


class TableFinding(_Frozen):
    """What the checker (A9) found wrong with one table as the file was read, where the table is, and whether the reader
    described it again after being told. Nobody checks the new description: a person does."""

    kind: str
    part: str
    first_line: int
    last_line: int
    issue: str
    corrected: bool = False


class ReadingCheck(_Frozen):
    """A9's check of the reading's tables (plan T79, T80), made once, before the reading was frozen: never again, by any
    project. `identity`: the model that checked (provider/model; "" when none did); `same_model`: it also read the file,
    so it was not a second opinion; `checked`: tables it looked at; `not_checked`: why it did not (no model set up for it,
    or it gave no answer), so a person knows these tables had no second reader."""

    by: str = ""
    identity: str = ""
    same_model: bool = False
    checked: int = 0
    findings: tuple[TableFinding, ...] = ()
    not_checked: str = ""


class FileReading(_Frozen):
    """One frozen reading of one file's content. `reading_id` is assigned by `ReadingStore.put`."""

    # identity
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    reading_id: str = Field(default="", pattern=r"^(r\d{3,})?$")
    kind: ReadingKind
    based_on: str = Field(default="", pattern=r"^(r\d{3,})?$")
    project: str = ""                     # set only for an `imported` reading: the project it was imported for
    # contents
    doc_types: tuple[str, ...]
    facts: tuple[ReadFact, ...]
    tables: tuple[TableDescription, ...]
    items: tuple[ItemStatus, ...]
    # provenance
    reader: ReaderIdentity
    read_at: datetime
    by: str
    calls: int = Field(ge=0)
    cost_usd: float = Field(ge=0)
    check: ReadingCheck | None = None     # None: no tables to check, or made before A9 moved here (an imported reading)

    @field_validator("tables")
    @classmethod
    def _tables_have_no_path(cls, tables: tuple[TableDescription, ...]) -> tuple[TableDescription, ...]:
        if any(t.file != "" for t in tables):
            raise ValueError("a frozen reading holds no path: every table's file must be empty (to_extraction sets it)")
        return tables

    @model_validator(mode="after")
    def _project_only_when_imported(self) -> FileReading:
        if (self.kind == "imported") != bool(self.project):
            raise ValueError("an imported reading names the project it was imported for, and only an imported one does")
        return self

    @model_validator(mode="after")
    def _facts_only_of_items_read(self) -> FileReading:
        """No fact of an item that is not read: a disagreement, an absence or an unreadable item gives none (a value of
        it would be chosen silently)."""
        state = {s.item: s.state for s in self.items}
        if wrong := sorted({f.item for f in self.facts if f.item and state.get(f.item, "read") != "read"}):
            raise ValueError(f"facts of items that are not read: {', '.join(wrong)}")
        return self


class FactCorrection(_Frozen):
    """A person's correction of one fact of a reading (spec §5.1, plan T81): `before`, a fact of the reading corrected
    (None: the reader missed it), and `after`, what the file says, the person's (`how="person"`; None: the file does not
    state it). `item` is the checklist item both answer ("" for a fact of no item, as the open pass reads them)."""

    item: str
    before: ReadFact | None = None
    after: ReadFact | None = None

    @model_validator(mode="after")
    def _a_change(self) -> FactCorrection:
        name = self.item or "a fact of no item"
        if self.before is None and self.after is None:
            raise ValueError(f"{name}: a correction gives the fact before, the fact after, or both")
        if self.before == self.after:
            raise ValueError(f"{name}: the fact after is the fact before, so nothing is corrected")
        for side, read in (("before", self.before), ("after", self.after)):
            if read is not None and read.item != self.item:
                raise ValueError(f"{name}: the fact {side} answers {read.item or 'no item'}")
        after = self.after
        if after is None:
            return self
        if after.how != "person":
            raise ValueError(f"{name}: the fact after is the person's (how \"person\"), not \"{after.how}\"")
        fact = after.fact
        if not (fact.field.strip() and fact.value.strip() and fact.quote.strip() and after.position.part.strip()):
            raise ValueError(f"{name}: the fact after gives its field, its value, the words of the file that state it, "
                             "and the part of the file they stand in")
        if fact.part != after.position.part:
            raise ValueError(f"{name}: the fact after stands in {after.position.part}, its part says {fact.part!r}")
        texts = {**fact.model_dump(), "cell": after.position.cell}
        if long := sorted(k for k, v in texts.items() if isinstance(v, str) and len(v) > _PERSON_TEXT):
            raise ValueError(f"{name}: at most {_PERSON_TEXT} characters each ({', '.join(long)})")
        return self


def _from_a_correction(reading: FileReading, by_id: dict[str, FileReading]) -> bool:
    """Whether the reading holds a person's correction: it is one, or it is an additive reading (which copies the facts
    of the reading it adds to) made on one. A re-read is read from the file afresh and holds none."""
    seen: set[str] = set()
    current: FileReading | None = reading
    while current is not None and current.reading_id not in seen:
        if current.kind == "correction":
            return True
        if current.kind != "additive":
            return False
        seen.add(current.reading_id)
        current = by_id.get(current.based_on)
    return False


def reader_version(*, checklist_version: str, prompt_version: str, lines_version: str, parser: str, ocr: bool) -> str:
    """The reading's version, which keys it with the content: a change to any part gives another reading (new lines,
    new questions). Every part must be known; an empty one is refused rather than keyed as ""."""
    parts = {"checklists": checklist_version, "prompt": prompt_version, "lines": lines_version, "parser": parser}
    if empty := [name for name, value in parts.items() if not value.strip()]:
        raise ValueError(f"reader_version: {', '.join(empty)} not given")
    return "; ".join(f"{name} {value}" for name, value in parts.items()) + f"; ocr {'on' if ocr else 'off'}"


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _number(reading_id: str) -> int:
    return int(reading_id[1:])


class ReadingStore:
    """The tenant's frozen file readings (see the module docstring)."""

    def __init__(self, ws: Workspace):
        self.ws = ws
        root = getattr(ws.store, "root", None)
        ok = root is not None and bool(_TENANT.fullmatch(ws.tenant_id))
        self.base: Path | None = Path(root) / ws.tenant_id / READINGS_DIR if ok else None

    @property
    def available(self) -> bool:
        return self.base is not None

    def _folder(self, sha256: str) -> Path | None:
        if self.base is None or not _SHA256.fullmatch(sha256):
            return None
        return self.base / sha256

    def _load(self, path: Path, sha256: str) -> FileReading:
        """A stored reading, checked against its place. A file that cannot be read is an error, never a miss: a frozen
        reading is the record of what the file said, and skipping one would let a second first reading be frozen."""
        try:
            reading = FileReading.model_validate_json(path.read_text(encoding="utf-8"))
        except (OSError, ValidationError, ValueError) as exc:
            raise ValueError(f"frozen reading {path} cannot be read: {exc}") from exc
        if reading.sha256 != sha256 or reading.reading_id != path.stem:
            raise ValueError(f"frozen reading {path} names {reading.sha256[:12]}…/{reading.reading_id}, not its own place")
        return reading

    # --- reads ------------------------------------------------------------------------------------------------------

    def readings(self, sha256: str) -> tuple[FileReading, ...]:
        """Every reading of this content, oldest first."""
        folder = self._folder(sha256)
        if folder is None or not folder.is_dir():
            return ()
        paths = [p for p in folder.glob("r*.json") if _READING_ID.fullmatch(p.stem)]
        return tuple(self._load(p, sha256) for p in sorted(paths, key=lambda p: _number(p.stem)))

    def get(self, sha256: str, reading_id: str) -> FileReading | None:
        folder = self._folder(sha256)
        if folder is None or not _READING_ID.fullmatch(reading_id):
            return None
        path = folder / f"{reading_id}.json"
        return self._load(path, sha256) if path.is_file() else None

    def _accepted(self, sha256: str) -> list[dict[str, str]]:
        return self._rows(sha256, ACCEPTED)

    def corrections(self, sha256: str) -> list[dict[str, Any]]:
        """Every correction of this content's readings, oldest first: its line in corrections.jsonl (`correct`)."""
        return self._rows(sha256, CORRECTIONS)

    def _signed(self, sha256: str) -> set[str]:
        """The corrections whose signed record is in corrections.jsonl: the only ones a project may take."""
        return {str(row["reading_id"]) for row in self.corrections(sha256)}

    def _rows(self, sha256: str, name: str) -> list[dict[str, Any]]:
        folder = self._folder(sha256)
        path = folder / name if folder is not None else None
        if path is None or not path.is_file():
            return []
        rows = []
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if not line.strip():
                continue
            try:
                rows.append(json.loads(line))
            except ValueError as exc:
                raise ValueError(f"{path} line {number} cannot be read: {exc}") from exc
        return rows

    def current(self, sha256: str, reader_version: str) -> FileReading | None:
        """The tenant's reading of this content by this reader, which a project reading it for the first time takes
        with no person's word: the newest reading of that version any project accepted that the reader made (not
        imported, not a person's correction nor a reading made on one), else its first reading; None when it was never
        read by this reader. A correction reaches another project only when a person there accepts it (`newer`, spec
        §5.1), never by being current."""
        every = self.readings(sha256)
        by_id = {r.reading_id: r for r in every}
        accepted = {row["reading_id"] for row in self._accepted(sha256)}
        taken = [r for r in every if r.reader.reader_version == reader_version and r.kind != "imported"
                 and r.reading_id in accepted and not _from_a_correction(r, by_id)]
        if taken:
            return taken[-1]
        return next((r for r in every if r.kind == "first" and r.reader.reader_version == reader_version), None)

    def used(self, sha256: str, project_id: str) -> FileReading | None:
        """The reading this project accepted last; None when it accepted none."""
        mine = [row for row in self._accepted(sha256) if row["project"] == project_id]
        return self.get(sha256, mine[-1]["reading_id"]) if mine else None

    def newer(self, sha256: str, project_id: str) -> tuple[FileReading, ...]:
        """The readings of this content frozen after the one the project uses, oldest first: what it could take
        instead. Another project's imported reading is never among them, nor a correction with no signed record. None
        when the project uses no reading."""
        used = self.used(sha256, project_id)
        if used is None:
            return ()
        signed = self._signed(sha256)
        return tuple(r for r in self.readings(sha256)
                     if _number(r.reading_id) > _number(used.reading_id) and r.kind != IMPORTED
                     and (r.kind != "correction" or r.reading_id in signed))

    def waiting_additive(self, sha256: str, project_id: str) -> FileReading | None:
        """The additive reading waiting for this project: the newest one that adds checklist items to the reading it
        uses, directly or through other additive readings; None when none does."""
        used = self.used(sha256, project_id)
        if used is None:
            return None
        chain, waiting = {used.reading_id}, None
        for reading in self.newer(sha256, project_id):
            if reading.kind == "additive" and reading.based_on in chain:
                chain.add(reading.reading_id)
                waiting = reading
        return waiting

    # --- writes -----------------------------------------------------------------------------------------------------

    def put(self, reading: FileReading) -> FileReading:
        """Freeze a reading under the next free id (r001, r002, …), created exclusively: no reading is ever written over.
        A `first` reading when a first reading of the same `reader_version` is already there returns that one,
        unchanged (two runs reading one new file at once keep one first reading). When the store is off nothing is
        written and the reading comes back as given."""
        folder = self._folder(reading.sha256)
        if folder is None:
            return reading
        if reading.based_on and self.get(reading.sha256, reading.based_on) is None:
            raise KeyError(f"reading {reading.based_on} of {reading.sha256}, which this one is based on, does not exist")
        folder.mkdir(parents=True, exist_ok=True)
        for _ in range(_PUT_ATTEMPTS):
            existing = self.readings(reading.sha256)
            if reading.kind == "first":
                same = next((r for r in existing if r.kind == "first"
                             and r.reader.reader_version == reading.reader.reader_version), None)
                if same is not None:
                    return same
            taken = max((_number(r.reading_id) for r in existing), default=0)
            stored = reading.model_copy(update={"reading_id": f"r{taken + 1:03d}"})
            text = stored.model_dump_json(indent=1)
            if _publish(folder / f"{stored.reading_id}.json", text.encode("utf-8")):
                return stored
            # another run froze a reading under that id first: look again (it may be this file's first reading)
        raise RuntimeError(f"could not freeze a reading of {reading.sha256} after {_PUT_ATTEMPTS} attempts")

    def accept(self, sha256: str, reading_id: str, *, project_id: str, by: str, reason: str) -> None:
        """Record that this project uses this reading from now on: a line in `accepted.jsonl` and an audit record. An
        imported reading can be accepted only by the project it was imported for, and a correction only once its signed
        record is in corrections.jsonl. When the store is off nothing is written."""
        folder = self._folder(sha256)
        if folder is None:
            return
        if not by.strip() or not reason.strip():
            raise ValueError("accepting a reading needs who accepts it and why")
        reading = self.get(sha256, reading_id)
        if reading is None:
            raise KeyError(f"no reading {reading_id} of {sha256}")
        if reading.kind == "imported" and reading.project != project_id:
            raise ValueError(f"reading {reading_id} was imported for project {reading.project}, not {project_id}")
        if reading.kind == "correction" and reading_id not in self._signed(sha256):
            raise ValueError(f"reading {reading_id} is a correction with no signed record in {CORRECTIONS}: it is never used")
        path = folder / ACCEPTED
        with file_lock(path):
            before = self.used(sha256, project_id)
            # the audit record first: if the chain (or its Part 11 mirror) refuses it, the project does not switch; a
            # line that then fails to be written leaves an audited acceptance not taken, the safer of the two failures
            self.ws.store.audit(self.ws.tenant_id).append(
                actor=by, action="dataroom.reading.accept", resource_type="dataroom",
                resource_id=f"{project_id}/{READINGS_DIR}/{sha256}/{reading_id}",
                before={"reading_id": before.reading_id} if before is not None else None,
                after={"reading_id": reading_id, "kind": reading.kind, "reader_version": reading.reader.reader_version},
                reason=reason,
            )
            row = {"at": _now(), "reading_id": reading_id, "project": project_id, "by": by, "reason": reason}
            with path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
                handle.flush()

    def correct(self, sha256: str, base_id: str, changes: Sequence[FactCorrection], *, by: str, why: str,
                signature_id: str) -> FileReading:
        """A person's correction of the reading this project uses (spec §5.1, plan T81): a new reading, `corrected`
        (kind "correction", based on it, the person's facts `how="person"`), never an edit in place. Every correction is
        signed: `signature_id` is the person's signature of `correction_record`, taken by the caller with the token's
        step-up before this is called. Then, in this order: the reading frozen; an audit record (no value in it); one
        line in corrections.jsonl (the signed record whole, when, the new reading, the signature and the digest it
        covers, each item's status before and after); the reading accepted for this project. Another project is offered
        it like a re-read and keeps its own until a person there accepts it. If the audit or the line fails, the reading
        stays frozen with no line and is never offered or accepted. Refused (ValueError, nothing written) unsigned, with
        no reason, when the store is off, for a reading the project does not use, and for changes `corrected` refuses;
        KeyError for no such reading."""
        folder = self._folder(sha256)
        if folder is None:
            raise ValueError("readings are kept only where the project store has a file root: a correction cannot be recorded")
        if not signature_id.strip():
            raise ValueError("every correction is signed: no signature is given")
        base = self.get(sha256, base_id)
        if base is None:
            raise KeyError(f"no reading {base_id} of {sha256}")
        project = self.ws.project_id
        used = self.used(sha256, project)
        if used is None or used.reading_id != base_id:
            uses = f"reading {used.reading_id}" if used is not None else "no reading"
            raise ValueError(f"project {project} uses {uses} of this file, not {base_id}: a project corrects the reading it uses")
        made = corrected(base, changes, by=by, why=why)
        record = correction_record(base, changes, project=project, by=by, why=why)
        digest = correction_sha256(record)
        stored = self.put(made)
        before, after = {s.item: s for s in base.items}, {s.item: s for s in stored.items}
        touched = list(dict.fromkeys(c.item for c in changes if c.item))
        path = folder / CORRECTIONS
        with file_lock(path):
            # the audit record first, as `accept` does: a line that then fails to be written leaves an audited correction
            # never used, the safer of the two failures
            self.ws.store.audit(self.ws.tenant_id).append(
                actor=by, action="dataroom.reading.correct", resource_type="dataroom",
                resource_id=f"{project}/{READINGS_DIR}/{sha256}/{stored.reading_id}",
                before={"reading_id": base_id},
                after={"reading_id": stored.reading_id, "items": touched, "changes": len(changes),
                       "signature_id": signature_id, "record_sha256": digest},
                reason=why,
            )
            line = {**record, "at": _now(), "reading_id": stored.reading_id, "signature_id": signature_id,
                    "record_sha256": digest,
                    "items": [{"item": i, "before": before[i].model_dump(mode="json"), "after": after[i].model_dump(mode="json")}
                              for i in touched]}
            with path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(line, ensure_ascii=False, sort_keys=True) + "\n")
                handle.flush()
        self.accept(sha256, stored.reading_id, project_id=project, by=by, reason=f"{CORRECTED}: {why}")
        return stored


# --- a person's correction (plan T81) ---------------------------------------------------------------------------------


def corrected(base: FileReading, changes: Sequence[FactCorrection], *, by: str, why: str) -> FileReading:
    """`base` with a person's corrections, as `ReadingStore.correct` freezes it (nothing is written here, so a caller can
    check a correction before it is signed). Each `before` is one of the reading's facts, replaced by its `after` where
    it stood, or taken away; each `after` with no `before` is added after the reading's facts. An item a correction
    touches is read when facts of it remain (a disagreement a person settles, a value the reader missed), else not in
    the file by the person's word; every other item, the tables and the reader are the base's. Refused (ValueError): an
    imported reading (one project's, from before frozen readings: read the file again first), no change, no reason, a
    fact the reading does not hold, an item it never asked, a table, a fact whose field is not its item's, and a fact of
    no item on a checklist item's field (correct it under that item)."""
    if base.kind == IMPORTED:
        raise ValueError(f"reading {base.reading_id} is one project's, imported from before frozen readings: read the file "
                         "again, then correct that reading")
    if not base.reading_id:
        raise ValueError("only a frozen reading is corrected")
    if not changes:
        raise ValueError("a correction changes at least one fact")
    if not by.strip() or not why.strip():
        raise ValueError("a correction needs who makes it and why")
    status = {s.item: s for s in base.items}
    fields = {s.field for s in base.items}
    replaced: dict[int, ReadFact | None] = {}
    added: list[ReadFact] = []
    for change in changes:
        name, item = change.item or "a fact of no item", status.get(change.item)
        if change.item and item is None:
            raise ValueError(f"{name}: reading {base.reading_id} asked no such item")
        if item is not None and (item.field.startswith("table:") or item.tables):
            raise ValueError(f"{name}: a table is not corrected by a fact: read the file again")
        if (after := change.after) is not None:
            if item is not None and after.fact.field != item.field:
                raise ValueError(f"{name}: the item asks {item.field}, the fact after gives {after.fact.field}")
            if item is None and after.fact.field in fields:
                raise ValueError(f"{name}: {after.fact.field} is a checklist item's field: correct it under that item")
        if change.before is None:
            added.append(after)       # type: ignore[arg-type]       # a correction with no fact before gives one after
            continue
        at = next((n for n, f in enumerate(base.facts) if f == change.before and n not in replaced), None)
        if at is None:
            raise ValueError(f"{name}: the fact before is not one of reading {base.reading_id}'s")
        replaced[at] = after
    facts = [replaced.get(n, f) for n, f in enumerate(base.facts)]     # a fact taken away is None here
    kept = tuple(f for f in [*facts, *added] if f is not None)
    touched = {c.item for c in changes if c.item}
    items = tuple(s if s.item not in touched
                  else ItemStatus(item=s.item, field=s.field, state="read", reason=CORRECTED)
                  if any(f.item == s.item for f in kept)
                  else ItemStatus(item=s.item, field=s.field, state="not_in_file", reason=NOT_STATED)
                  for s in base.items)
    return FileReading.model_validate({**dict(base), "reading_id": "", "kind": "correction", "based_on": base.reading_id,
                                       "facts": kept, "items": items, "read_at": datetime.now(UTC), "by": by,
                                       "calls": 0, "cost_usd": 0.0})


def correction_record(base: FileReading, changes: Sequence[FactCorrection], *, project: str, by: str,
                      why: str) -> dict[str, Any]:
    """What a person states, and signs, when correcting a reading: the file's content, the reading corrected, the
    project, who, why and each change (the fact before and after). The signature covers its digest
    (`correction_sha256`); the correction's line in corrections.jsonl keeps it whole, so the two can be compared."""
    return {"sha256": base.sha256, "based_on": base.reading_id, "project": project, "by": by, "why": why,
            "changes": [c.model_dump(mode="json") for c in changes]}


def correction_sha256(record: dict[str, Any]) -> str:
    """The digest of a correction's record (`correction_record`), as its signature covers it: canonical JSON."""
    text = json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# --- when two readings give the same value (plan T78) -----------------------------------------------------------------

_AMOUNT = re.compile(r"\s*([-+]?\d+(?:,\d{3})*(?:\.\d+)?(?:[eE][-+]?\d+)?)\s*(.*?)\s*")
_SUBJECT_ID = re.compile(r"(?:[A-Za-z]+-?)?\d[\w/-]*")      # 001, 1008, S-001, 01-003; "Subject 007" names 007
_EDGE = " .,;:"


def _plain(text: str) -> str:
    """NFKC, the minus sign as "-", spacing collapsed, case aside."""
    return " ".join(unicodedata.normalize("NFKC", text or "").replace("−", "-").split()).casefold()


def _text(text: str) -> str:
    return _plain(text).strip(_EDGE)


def _amount(fact: Fact) -> tuple[float, str] | None:
    """A value that is one number, with its unit (given apart, or as the word written after the number): the number
    and the unit as written. None for anything else (a statement, a bound, a range, "2 x 50 mg"). A count
    (`COUNT_FIELDS`) is its one whole number, the words with it are not a unit ("22 subjects" is 22)."""
    if fact.field in COUNT_FIELDS:
        count = count_in(fact.value)[0]
        return None if count is None else (float(count), "")
    m = _AMOUNT.fullmatch(unicodedata.normalize("NFKC", fact.value).replace("−", "-"))
    if m is None or re.search(r"\d", m.group(2)):
        return None
    number = parse_number(m.group(1))
    if number is None:
        return None
    after = (m.group(2).split() or [""])[0]
    unit = fact.unit.strip() or ("" if after.startswith("(") else after)       # "165.62 (hydrochloride)": no unit
    return number, unit.strip(_EDGE)


def _unit_key(unit: str) -> str:
    key = _plain(unit).replace("μ", "µ").replace(" ", "")
    for alias in ("mcg", "ug"):
        if key.startswith(alias):
            key = "µg" + key[len(alias):]
    return key


def _converted(number: float, unit: str) -> tuple[str, float] | None:
    """The number in the canonical unit of its kind when code knows the unit (`pbpk_domain.units`): a time in minutes,
    a concentration in µmol/l (molar) or µg/l (mass; the two kinds are never the same without a molecular weight)."""
    try:
        return "time", number * minutes_per(unit)
    except UnitError:
        pass
    try:
        return ("molar" if is_molar(unit) else "mass"), number * umol_per_l_per(unit, 1.0)
    except UnitError:
        return None


def _close(a: float, b: float) -> bool:
    return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12)


def _same_amount(a: tuple[float, str], b: tuple[float, str], *, same_place: bool) -> bool:
    (x, u), (y, v) = a, b
    if not u and not v or u and v and _unit_key(u) == _unit_key(v):
        return _close(x, y)
    if not u or not v:
        # a unit only one reading gives is no difference where both quote the same place ("22 subjects", "22"); from
        # two places it may be another unit ("1.0" and "1.0 µg/mL"): a person looks
        return same_place and _close(x, y)
    p, q = _converted(x, u), _converted(y, v)
    return p is not None and q is not None and p[0] == q[0] and _close(p[1], q[1])


def _subject_ids(value: str) -> frozenset[str]:
    return frozenset(m.group(0).strip("-/").casefold()
                     for m in _SUBJECT_ID.finditer(unicodedata.normalize("NFKC", value)))


def _table_key(t: TableDescription) -> tuple[object, ...]:
    return (t.kind, t.part, t.first_line, t.last_line, frozenset((c.index, c.role, c.time) for c in t.columns))


def same_value(a: ReadFact | TableDescription, b: ReadFact | TableDescription, form: Form) -> bool:
    """Whether two readings of one checklist item give the same value, by the item's form (plan T78):

    - number_unit: one number each, equal once their units are normalised: the spelling ("days", "d"), and an exact
      conversion within time, or within mass or molar concentration (`pbpk_domain.units`); a unit only one reading
      gives is no difference only where both quote the same place ("22 subjects" and "22"). A count (`COUNT_FIELDS`) by its whole number. A value that is
      not one number (a statement such as "no ionisable group", a bound, a range, "2 x 50 mg") is compared as text.
    - subjects: the sets of subject numbers named ("001, 002" and "002 and 001"); "7" and "007" are not the same.
    - text: after Unicode normalisation, case and spacing (and a stop at either end).
    - table: two `TableDescription`s of the same kind, part and data lines, each column with the same role and time.

    Both name the same field, and, when both say what the value is about (`subject`), the same thing. Rounding is not
    agreement: 165.62 and 165.6 differ. This only says whether two readings agree; code never picks between two that
    do not."""
    if form == "table":
        return isinstance(a, TableDescription) and isinstance(b, TableDescription) and _table_key(a) == _table_key(b)
    if not isinstance(a, ReadFact) or not isinstance(b, ReadFact):
        return False
    x, y = a.fact, b.fact
    if x.field != y.field or (x.subject.strip() and y.subject.strip() and _text(x.subject) != _text(y.subject)):
        return False
    if form == "subjects":
        ids = _subject_ids(x.value), _subject_ids(y.value)
        return ids[0] == ids[1] if ids[0] or ids[1] else _text(x.value) == _text(y.value)
    if form == "number_unit" and (p := _amount(x)) is not None and (q := _amount(y)) is not None:
        place = (a.position.part, a.position.line) == (b.position.part, b.position.line)
        return _same_amount(p, q, same_place=place)
    return _bound(f"{x.value} {x.unit}") == _bound(f"{y.value} {y.unit}")


def _bound(text: str) -> str:
    """Text, with no space after a comparison sign ("< 0.5" and "<0.5" are one bound)."""
    return re.sub(r"([<>≤≥])\s+", r"\1", _text(text))


# --- what a newer reading changes (plan T80) ------------------------------------------------------------------------


class ReadingDiff(_Frozen):
    """What `new` gives otherwise than `old`, for a person to decide by (spec §5.1): facts added, removed and changed
    (before, after), the checklist items whose outcome differs (before, after), the items only one of them asked, and
    the tables added and removed (a table described otherwise is both)."""

    added: tuple[ReadFact, ...] = ()
    removed: tuple[ReadFact, ...] = ()
    changed: tuple[tuple[ReadFact, ReadFact], ...] = ()
    states: tuple[tuple[ItemStatus, ItemStatus], ...] = ()
    new_items: tuple[ItemStatus, ...] = ()
    dropped_items: tuple[ItemStatus, ...] = ()
    tables_added: tuple[TableDescription, ...] = ()
    tables_removed: tuple[TableDescription, ...] = ()


def _about(f: ReadFact) -> tuple[str, str]:
    """What a fact is about: its field and subject."""
    return f.fact.field, _text(f.fact.subject)


def _words(f: ReadFact) -> tuple[str, ...]:
    """Everything a fact says. The unit keeps its case (mM is not MM); where it was quoted from is not said by it."""
    unit = " ".join(unicodedata.normalize("NFKC", f.fact.unit).split())
    return (*_about(f), _plain(f.fact.value), unit, _plain(f.fact.note), _plain(f.fact.product))


def _outcome(status: ItemStatus) -> tuple[object, ...]:
    """An item's outcome: its state, and what a state that gives no fact keeps (both sides of a disagreement)."""
    return status.state, sorted(_words(v) for v in status.values), sorted(t.model_dump_json() for t in status.tables)


def reading_diff(old: FileReading, new: FileReading) -> ReadingDiff:
    """What `new` changes of `old`. A fact said the same way in both is no change; of the rest, two about the same
    field and subject are one changed fact, and the others are added or removed."""
    left = list(new.facts)
    unmatched = []
    for fact in old.facts:
        same = next((n for n, other in enumerate(left) if _words(other) == _words(fact)), None)
        if same is None:
            unmatched.append(fact)
        else:
            del left[same]
    changed, removed = [], []
    for fact in unmatched:
        other = next((n for n, o in enumerate(left) if _about(o) == _about(fact)), None)
        if other is None:
            removed.append(fact)
        else:
            changed.append((fact, left.pop(other)))
    before, after = {s.item: s for s in old.items}, {s.item: s for s in new.items}
    return ReadingDiff(
        added=tuple(left), removed=tuple(removed), changed=tuple(changed),
        states=tuple((s, after[s.item]) for s in old.items if s.item in after and _outcome(s) != _outcome(after[s.item])),
        new_items=tuple(s for s in new.items if s.item not in before),
        dropped_items=tuple(s for s in old.items if s.item not in after),
        tables_added=tuple(t for t in new.tables if t not in old.tables),
        tables_removed=tuple(t for t in old.tables if t not in new.tables))


def missing_items(reading: FileReading, checklists: ChecklistSet) -> tuple[ChecklistItem, ...]:
    """The items the checklists of the reading's document types ask that the reading never asked (spec §5.3)."""
    asked = {s.item for s in reading.items}
    return tuple(i for i in checklists.for_types(reading.doc_types) if i.id not in asked)


def same_lines(reading: FileReading, doc: SourceDocument, *, ocr: bool) -> bool:
    """Whether the reading was made from the lines `doc` gives now: the same line reader, parser and OCR setting. Its
    facts point to lines, so a reading made from other lines is not put onto these (Review focus 4)."""
    return (reading.reader.lines_version == LINES_VERSION
            and reading.reader.parser == f"{doc.parser} {doc.parser_version}"
            and reading.reader.reader_version.endswith(f"; ocr {'on' if ocr else 'off'}"))


# --- a project's extraction from a reading ----------------------------------------------------------------------------


def to_extraction(reading: FileReading, path: str) -> Extraction:
    """The project's extraction of a file from a frozen reading: the project's path set on every fact and table, and
    the fields of the checklist items not in the file as `not_found`. The reading itself is not changed."""
    not_found = list(dict.fromkeys(i.field for i in reading.items if i.state == "not_in_file"))
    return Extraction(file=path,
                      tables=[t.model_copy(update={"file": path}, deep=True) for t in reading.tables],
                      facts=[f.fact.model_copy(update={"file": path}) for f in reading.facts],
                      not_found=not_found)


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


__all__ = [
    "ACCEPTED",
    "CORRECTIONS",
    "IMPORTED",
    "READER",
    "READINGS_DIR",
    "FactCorrection",
    "FileReading",
    "ItemState",
    "ItemStatus",
    "Position",
    "ReadFact",
    "ReadHow",
    "ReaderIdentity",
    "ReadingCheck",
    "ReadingDiff",
    "ReadingKind",
    "ReadingStore",
    "TableFinding",
    "corrected",
    "correction_record",
    "correction_sha256",
    "extraction_of",
    "made_from",
    "missing_items",
    "reader_version",
    "reading_diff",
    "same_lines",
    "same_value",
    "to_extraction",
]
