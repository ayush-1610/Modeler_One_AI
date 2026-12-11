"""What a complete reading of a document type gives (plan 2026-12-11 T75, spec §5.3): the reading checklists.

One YAML file per document type in ``pbpk_domain.reading_checklists``, owner-approved and UNVERIFIED for the SME; the
set's version is bumped on every change (that folder's README.md). Each item names one fact in the room's own
vocabulary (`modeler_intake.room_specs.FIELDS`, or ``table:<TableKind>``), says what to look for, whether it is
required (read twice, and flagged for a person when the file lacks it), the form of its answer and the call it is
asked in (`group`), the labels files typically write it under, and whether code may read it (`code_reads`, T76).

An item's id is one question wherever it appears: two types that both ask it share the id, and the field, description,
form, group and code_reads with it. Only `required` and `labels` may differ by type; when a file has several types,
`ChecklistSet.for_types` asks each id once, required when any of its types requires it, with every type's labels.
A type with no checklist (yet) adds no item: such a file gets the open pass only.

`load_checklists` refuses a file that breaks these rules (`ChecklistError`); `checklists()` is the packaged set, read
once.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from functools import lru_cache
from importlib import resources
from importlib.resources.abc import Traversable
from pathlib import Path
from types import MappingProxyType
from typing import Any, Literal, get_args

import yaml
from pydantic import BaseModel, ConfigDict, ValidationError, field_validator

from modeler_intake.room_specs import FIELDS, TableKind
from modeler_project.dataroom.doc_types import DocType

PACKAGE = "pbpk_domain.reading_checklists"
SET_FILE = "set.yaml"

Form = Literal["number_unit", "subjects", "text", "table"]
Status = Literal["UNVERIFIED", "VERIFIED"]

_TABLE_KINDS = frozenset(get_args(TableKind))
_DOC_TYPES = frozenset(get_args(DocType))
# A fact field whose values a file gives as a table of their own kind: its `table` item is answered by that table
TABLE_OF_FIELD: Mapping[str, TableKind] = {"study.be_result": "be_statistics"}
# what must be the same wherever an item's id appears
_ONE_QUESTION = ("field", "description", "form", "group", "code_reads")


class ChecklistError(ValueError):
    """A checklist file that breaks the rules of the set (the folder's README.md)."""


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class ChecklistItem(_Frozen):
    id: str
    field: str                      # a key of FIELDS, or "table:<TableKind>"
    description: str                # what to look for, for the reader
    required: bool
    form: Form
    group: str                      # the items of one group are asked in one call
    labels: tuple[str, ...] = ()    # what files typically write it under (hints, and the code reader's row labels)
    code_reads: bool = False        # code may read it (T76); what code does not answer is asked

    @property
    def table_kind(self) -> TableKind | None:
        """The kind of table a `table` item is answered by: the field's own (``table:<kind>``) or the kind its values
        are given in (`TABLE_OF_FIELD`); None for an item answered by facts."""
        if self.form != "table":
            return None
        kind = self.field.removeprefix("table:") if self.field.startswith("table:") else TABLE_OF_FIELD.get(self.field)
        return kind if kind in _TABLE_KINDS else None      # type: ignore[return-value]


class Checklist(_Frozen):
    doc_type: DocType
    items: tuple[ChecklistItem, ...]


class ChecklistSet(_Frozen):
    version: str
    status: Status
    by_type: Mapping[DocType, Checklist]

    @field_validator("by_type", mode="after")
    @classmethod
    def _read_only(cls, by_type: Mapping[DocType, Checklist]) -> Mapping[DocType, Checklist]:
        return MappingProxyType(dict(by_type))     # the cached set is shared: nobody changes it in place

    def for_types(self, types: Sequence[DocType]) -> tuple[ChecklistItem, ...]:
        """The items a file of these types is read against: each type's in order, each id once (required when any type
        requires it, with every type's labels). A type with no checklist adds none."""
        merged: dict[str, ChecklistItem] = {}
        for doc_type in types:
            checklist = self.by_type.get(doc_type)
            for item in checklist.items if checklist else ():
                first = merged.get(item.id)
                merged[item.id] = item if first is None else first.model_copy(update={
                    "required": first.required or item.required,
                    "labels": tuple(dict.fromkeys((*first.labels, *item.labels)))})
        return tuple(merged.values())


def _yaml(folder: Traversable | Path, name: str) -> dict[str, Any]:
    path = folder.joinpath(name)
    if not path.is_file():
        raise ChecklistError(f"{name}: the set names it, the folder has no such file")
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ChecklistError(f"{name}: not a mapping")
    return raw


def _item(raw: Any, where: str) -> ChecklistItem:
    if not isinstance(raw, dict) or not isinstance(raw.get("labels", []), list):
        raise ChecklistError(f"{where}: an item is a mapping, and its labels a list")
    try:
        item = ChecklistItem.model_validate({**raw, "labels": tuple(raw.get("labels") or ())})
    except ValidationError as e:
        raise ChecklistError(f"{where}: {e}") from e
    where = f"{where} {item.id}"
    if not item.id.strip() or not item.description.strip() or not item.group.strip():
        raise ChecklistError(f"{where}: an item needs an id, a description and a group")
    if item.field.startswith("table:"):
        if item.field.removeprefix("table:") not in _TABLE_KINDS:
            raise ChecklistError(f"{where}: {item.field!r} is not in the Data room's vocabulary (a TableKind)")
        if item.form != "table":
            raise ChecklistError(f"{where}: a table field is answered by a table: form 'table'")
    elif item.field not in FIELDS:
        raise ChecklistError(f"{where}: {item.field!r} is not in the Data room's vocabulary (room_specs.FIELDS)")
    elif item.form == "table" and item.table_kind is None:
        raise ChecklistError(f"{where}: form 'table' needs a table:<kind> field or a field TABLE_OF_FIELD maps")
    return item


def _checklist(folder: Traversable | Path, name: str, loaded: Mapping[str, Checklist]) -> Checklist:
    raw = _yaml(folder, f"{name}.yaml")
    unknown = set(raw) - {"doc_type", "extends", "items", "about"}
    if unknown:
        raise ChecklistError(f"{name}.yaml: unknown keys {sorted(unknown)}")
    if raw.get("doc_type") != name or name not in _DOC_TYPES:
        raise ChecklistError(f"{name}.yaml: its doc_type must be its own name, {name!r}, a DocType")
    base: tuple[ChecklistItem, ...] = ()
    if extends := raw.get("extends"):
        if extends not in loaded:
            raise ChecklistError(f"{name}.yaml: extends {extends!r}, which the set does not list before it")
        base = loaded[extends].items
    own = tuple(_item(i, f"{name}.yaml") for i in raw.get("items") or ())
    items = (*base, *own)
    if not items:
        raise ChecklistError(f"{name}.yaml: no items")
    ids = [i.id for i in items]
    if twice := sorted({i for i in ids if ids.count(i) > 1}):
        raise ChecklistError(f"{name}.yaml: an id appears twice: {twice}")
    return Checklist(doc_type=name, items=items)        # type: ignore[arg-type]


def load_checklists(folder: Traversable | Path | None = None) -> ChecklistSet:
    """The checklist set in `folder` (the packaged one by default), checked; a broken file raises `ChecklistError`."""
    folder = folder if folder is not None else resources.files(PACKAGE)
    head = _yaml(folder, SET_FILE)
    if set(head) - {"version", "status", "files", "about"} or not isinstance(head.get("files"), list):
        raise ChecklistError(f"{SET_FILE}: version, status and files (the checklists, in order) only")
    if head.get("status") not in get_args(Status) or not isinstance(head.get("version"), str):
        raise ChecklistError(f"{SET_FILE}: a quoted version and a status, UNVERIFIED or VERIFIED")
    by_type: dict[str, Checklist] = {}
    for name in head["files"]:
        if name in by_type:
            raise ChecklistError(f"{SET_FILE}: {name!r} is listed twice")
        by_type[name] = _checklist(folder, str(name), by_type)
    unlisted = sorted(p.name for p in folder.iterdir() if p.name.endswith(".yaml") and p.name != SET_FILE
                      and p.name.removesuffix(".yaml") not in by_type)
    if unlisted:
        raise ChecklistError(f"{SET_FILE}: the folder holds checklists the set does not list: {unlisted}")
    first: dict[str, tuple[str, ChecklistItem]] = {}
    for doc_type, checklist in by_type.items():
        for item in checklist.items:
            seen = first.setdefault(item.id, (doc_type, item))
            if any(getattr(seen[1], k) != getattr(item, k) for k in _ONE_QUESTION):
                raise ChecklistError(f"{doc_type}.yaml {item.id}: asked differently in {seen[0]}.yaml; an id is one "
                                     f"question ({', '.join(_ONE_QUESTION)} the same everywhere)")
    return ChecklistSet(version=head["version"], status=head["status"], by_type=by_type)


@lru_cache(maxsize=1)
def checklists() -> ChecklistSet:
    """The packaged checklist set, read and checked once."""
    return load_checklists()


__all__ = ["PACKAGE", "TABLE_OF_FIELD", "Checklist", "ChecklistError", "ChecklistItem", "ChecklistSet", "Form",
           "checklists", "load_checklists"]
