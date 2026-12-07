"""The slot catalog (docs/plans/2026-12-05-slot-first-data-room.md, decisions 1, 3, 5, 8; task T7).

One slot per PK-Sim input, grouped by PK-Sim building block, each with its fill rule: the CPF key(s) it fills (from
``parameters/registry.yaml``), the PK-Sim name and storage unit (copied from the registry or a harvested table, never
invented), when it is required, where its value preferably comes from, the check that compares two values, and what
happens when the client's data is silent. The data is ``catalog.yaml`` (science content: UNVERIFIED, versioned, owner
approval); this module reads it and answers lookups.
"""

from __future__ import annotations

from functools import lru_cache
from importlib import resources
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from pbpk_domain import parameters

BuildingBlock = Literal["compound", "adme", "expression", "formulation", "administration", "events", "individual",
                        "simulation", "observed_data"]
# registry: the registry entry of the slot's one key carries the name (pksim_compound / pksim_individual) and storage
# process_table: the harvested process table (reference.osp_import.PROCESS_PARAMETERS) carries name and unit
# builder: the snapshot builder writes the field (snapshot.builder.CompoundSpec) under its harvested name
# family: the key family's ids carry the name (a harvested name or path in the id, or a harvested table: names_from)
# golden: the name occurs in the cited OSP reference file under services/engine-worker/golden/
# none: a modelling choice, not a PK-Sim parameter
NameSource = Literal["registry", "process_table", "builder", "family", "golden", "none"]
Route = Literal["any", "oral", "iv_bolus", "iv_infusion", "other"]
Question = Literal["any", "food_effect", "ddi", "pgx", "special_population", "modified_release"]
Source = Literal["client", "literature", "calculated", "fit", "pksim"]
IfSilent = Literal["literature", "calculated", "to_be_fitted", "pksim_default", "ask_client"]


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class RequiredWhen(_Frozen):
    """Required when the route is one of `routes` and the question one of `questions` ("any" matches all). An empty
    `routes` means the slot is optional."""

    routes: tuple[Route, ...] = ()
    questions: tuple[Question, ...] = ("any",)

    def applies(self, route: str, question: str = "any") -> bool:
        return (("any" in self.routes or route in self.routes)
                and ("any" in self.questions or question in self.questions))


class Check(_Frozen):
    """How two values for the slot are compared: within `tolerance` relative (|a-b|/b), absolute, or as a fold
    (max/min); exact; or not compared (none)."""

    kind: Literal["relative", "absolute", "fold", "exact", "none"]
    tolerance: float | None = None

    @model_validator(mode="after")
    def _tolerance(self) -> Check:
        if (self.kind in ("relative", "absolute", "fold")) != (self.tolerance is not None):
            raise ValueError("a relative, absolute or fold check has a tolerance, and only those")
        if self.tolerance is not None and (self.tolerance <= 0 or (self.kind == "fold" and self.tolerance <= 1)):
            raise ValueError("a tolerance is positive (a fold above 1)")
        return self


class Gate(_Frozen):
    """What Inputs readiness and the MAP check do with the slot when it is empty (the slot gate, T11; owner-confirmed
    2026-12-07). ``block``: a required slot blocks. ``study_level``: the study carries the value (dose, formulation), so
    the per-study checks gate it, not this one. ``listed``: filled but listed, never blocking: `line` says what the
    snapshot builder does instead, ``{default}`` the builder's `CompoundSpec` default named by `default_from`.
    `s0_requirement`: a family slot whose members partly sit in slots of their own counts as filled when the
    registry's S0 requirement of that name is met."""

    when_empty: Literal["block", "study_level", "listed"] = "block"
    line: str | None = None
    default_from: str | None = None
    s0_requirement: str | None = None

    @model_validator(mode="after")
    def _consistent(self) -> Gate:
        if (self.when_empty == "listed") != (self.line is not None):
            raise ValueError("a listed slot says its line, and only it")
        if (self.default_from is not None) != ("{default}" in (self.line or "")):
            raise ValueError("a builder default is named in the line as {default}, and only with default_from")
        return self


class Slot(_Frozen):
    id: str
    building_block: BuildingBlock
    label: str
    cpf_keys: tuple[str, ...] = ()
    name_source: NameSource
    pksim_name: str | None = None
    pksim_process: str | None = None
    unit: str | None = None
    builder_field: str | None = None
    names_from: str | None = None
    name_file: str | None = None
    required_when: RequiredWhen = Field(default_factory=RequiredWhen)
    preferred_source: Source
    check: Check
    if_silent: IfSilent
    method: str | None = None
    salt_sensitive: bool = False
    gate: Gate = Field(default_factory=Gate)
    note: str | None = None

    @model_validator(mode="after")
    def _consistent(self) -> Slot:
        problems = []
        if (self.if_silent == "calculated") != (self.method is not None):
            problems.append("a calculated if-silent rule names its method, and only it")
        src = self.name_source
        if src == "registry" and (len(self.cpf_keys) != 1 or not self.pksim_name):
            problems.append("a registry name belongs to one CPF key and is given")
        if src == "process_table" and not (self.pksim_process and self.pksim_name):
            problems.append("a process-table name gives its process and parameter")
        if src == "builder" and not self.builder_field:
            problems.append("a builder name gives the builder field")
        if src in ("family", "none") and not self.names_from:
            problems.append("a family or modelling choice says where its names come from")
        if src == "golden" and not (self.pksim_name and self.name_file):
            problems.append("a golden name cites its file")
        # a field only where its name source's test checks it (tests/test_slot_catalog.py)
        for field, sources in (("pksim_name", ("registry", "process_table", "golden")),
                               ("unit", ("registry", "process_table", "golden")), ("pksim_process", ("process_table",)),
                               ("builder_field", ("builder",)), ("names_from", ("family", "none")),
                               ("name_file", ("golden",))):
            if getattr(self, field) is not None and src not in sources:
                problems.append(f"{field} is not given for a {src} name")
        if problems:
            raise ValueError(f"{self.id}: " + "; ".join(problems))
        return self


class SlotCatalog(_Frozen):
    id: str
    version: str
    status: str
    slots: tuple[Slot, ...]

    @model_validator(mode="after")
    def _unique(self) -> SlotCatalog:
        ids = [s.id for s in self.slots]
        keys = [k for s in self.slots for k in s.cpf_keys]
        for name, values in (("slot id", ids), ("CPF key", keys)):
            twice = sorted({v for v in values if values.count(v) > 1})
            if twice:
                raise ValueError(f"{name} listed twice: {', '.join(twice)}")
        return self


@lru_cache(maxsize=1)
def catalog() -> SlotCatalog:
    text = resources.files("pbpk_domain.slots").joinpath("catalog.yaml").read_text(encoding="utf-8")
    return SlotCatalog.model_validate(yaml.safe_load(text))


def get(slot_id: str) -> Slot:
    for slot in catalog().slots:
        if slot.id == slot_id:
            return slot
    raise KeyError(slot_id)


def by_cpf_key(key: str) -> Slot:
    """The slot whose `cpf_keys` lists `key` exactly (a registry key, not a member id of a family; see `for_id`)."""
    for slot in catalog().slots:
        if key in slot.cpf_keys:
            return slot
    raise KeyError(key)


def for_id(cpf_id: str) -> Slot | None:
    """The slot a CPF id fills: its exact key's slot, else (an alias) the slot of the id it stands for, else the slot of
    the longest family key it starts with. An alternative (`<id>@<name>`) resolves as its id. None: no slot."""
    base = cpf_id.partition("@")[0]
    for candidate in dict.fromkeys((base, parameters.canonical(base))):
        try:
            return by_cpf_key(candidate)
        except KeyError:
            pass
    families = [(k, s) for s in catalog().slots for k in s.cpf_keys if k.endswith((".", "[")) and base.startswith(k)]
    return max(families, key=lambda f: len(f[0]))[1] if families else None
