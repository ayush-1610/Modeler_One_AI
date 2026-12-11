"""The mechanism catalog (FS-10; fitting strategist design §6.2): schema, loader and checks.

One entry per mechanism: the evidence pattern that points to it (signatures over the evidence signals, FS-12), its
physiological reason with sources, how PK-Sim builds it (by harvested names, or `expressible=False` with the builder
gap), and its fittable parameters, each with a sourced start value and sourced bounds. The content is data
(`pbpk_domain/mechanisms/*.yaml`, FS-11), so a rule is never added per drug in code. Governance: README.md.

`check_catalog` refuses what would make the strategist silently wrong: an engine name the harvest does not confirm, a
bound or start value without a source, an empirical bound not labelled as such, a parameter id the registry does not
place. `make test` runs it on the real catalog against the committed harvest.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from functools import lru_cache
from importlib import resources
from pathlib import Path
from typing import Any, Literal, Protocol

import yaml
from pydantic import BaseModel, ConfigDict, model_validator

from pbpk_domain import parameters
from pbpk_domain.catalog import Catalog as EngineCatalog

# Defined here until FS-12 (campaign/evidence.py) merges; FS-12 then moves it and this module imports it.
SignalId = Literal["auc_ratio", "cmax_ratio", "tmax_ratio", "thalf_ratio", "early_bias", "late_bias", "lag",
                   "secondary_peak", "dose_proportionality", "accumulation_ratio", "fed_fasted_shift",
                   "iv_oral_consistency", "flip_flop"]
Direction = Literal["low", "high", "present", "absent"]
Family = Literal["distribution", "elimination", "absorption", "formulation", "binding", "interaction", "population",
                 "large_molecule"]

EMPIRICAL_LABEL = "empirical, no physiological limit"
HEADER_FILE = "catalog.yaml"


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Source(_Frozen):
    kind: Literal["doi", "pmid", "url", "osp", "delivery", "regulatory"]
    ref: str
    quote: str = ""


class Signature(_Frozen):
    """One part of a mechanism's evidence pattern. `min_size`: for `high`, the signal's value must be at least this;
    for `low`, at most this (both in the signal's own scale); a size asked for with no value known does not match.
    `needs`: the data the pattern needs to be seen (e.g. IV data, two dose levels, fed and fasted arms)."""

    signal: SignalId
    direction: Direction
    min_size: float | None = None
    needs: tuple[str, ...] = ()


class Realisation(_Frozen):
    """How PK-Sim builds the mechanism. `pksim` keys (each checked against the harvest): `process`, `formulation`,
    `parameter` (of the named process or formulation, else of any), `calculation_method`, `expression`, `event`."""

    kind: Literal["parameter", "process", "method", "simulation_value", "kinetics"]
    pksim: dict[str, str]
    expressible: bool
    gap: str = ""

    @model_validator(mode="after")
    def _gap_iff_not_expressible(self) -> Realisation:
        if self.expressible == bool(self.gap.strip()):
            raise ValueError("a realisation names its builder gap (G#) exactly when it is not expressible")
        return self


class MechanismParameter(_Frozen):
    id: str
    unit: str
    start_source: Source
    lower: float
    upper: float
    bound_kind: Literal["physiological", "empirical"]
    bound_source: Source
    reason: str
    scale: Literal["linear", "log"] = "log"

    @model_validator(mode="after")
    def _ordered(self) -> MechanismParameter:
        if not self.lower < self.upper:
            raise ValueError(f"{self.id}: bounds are [lower, upper] with lower < upper")
        if self.scale == "log" and self.lower <= 0:
            raise ValueError(f"{self.id}: a log-scale parameter has a positive lower bound")
        return self


class Mechanism(_Frozen):
    id: str
    family: Family
    name: str
    signatures: tuple[Signature, ...]
    reason: str
    sources: tuple[Source, ...]
    realisation: Realisation
    parameters: tuple[MechanismParameter, ...]
    identifiability: str = ""
    cases: tuple[str, ...] = ()
    version: str


class _SignalLike(Protocol):
    id: str
    direction: str
    value: float | None
    observable: bool


def _observed(signals: Mapping[str, str] | Iterable[_SignalLike]) -> dict[str, list[tuple[str, float | None]]]:
    """signal id -> every observed (direction, value), one per study. A mapping gives directions only; a non-observable
    signal is left out."""
    if isinstance(signals, Mapping):
        return {sid: [(direction, None)] for sid, direction in signals.items()}
    out: dict[str, list[tuple[str, float | None]]] = {}
    for s in signals:
        if s.observable:
            out.setdefault(s.id, []).append((s.direction, s.value))
    return out


def _one_satisfies(sig: Signature, direction: str, value: float | None) -> bool:
    if direction != sig.direction:
        return False
    if sig.min_size is None or sig.direction not in ("high", "low"):
        return True
    if value is None:
        return False
    return value >= sig.min_size if sig.direction == "high" else value <= sig.min_size


def _satisfied(sig: Signature, seen: Mapping[str, list[tuple[str, float | None]]]) -> bool:
    """Satisfied when any study's signal satisfies it."""
    return any(_one_satisfies(sig, d, v) for d, v in seen.get(sig.signal, ()))


class Catalog(_Frozen):
    version: str
    status: Literal["UNVERIFIED", "VERIFIED"]
    mechanisms: tuple[Mechanism, ...]

    @model_validator(mode="after")
    def _unique(self) -> Catalog:
        seen: set[str] = set()
        for m in self.mechanisms:
            if m.id in seen:
                raise ValueError(f"mechanism {m.id} is listed twice")
            seen.add(m.id)
        return self

    def get(self, id: str) -> Mechanism:
        for m in self.mechanisms:
            if m.id == id:
                return m
        raise KeyError(f"no mechanism {id!r} in catalog {self.version}")

    def matching(self, signals: Mapping[str, str] | Iterable[_SignalLike]) -> tuple[Mechanism, ...]:
        """The mechanisms at least one of whose signatures the signals satisfy, most satisfied signatures first, then
        the larger satisfied share of the entry's signatures, then catalog order. `signals`: FS-12 signal records (id,
        direction, value, observable), or a mapping signal id -> direction (no values: a sized signature never matches)."""
        seen = _observed(signals)
        scored = []
        for index, m in enumerate(self.mechanisms):
            hits = sum(_satisfied(s, seen) for s in m.signatures)
            if hits:
                scored.append((-hits, -hits / len(m.signatures), index, m))
        return tuple(m for *_, m in sorted(scored, key=lambda t: t[:3]))


def load_catalog(directory: str | Path) -> Catalog:
    """Read a catalog directory: `catalog.yaml` (version, status) and one `<family>.yaml` per family (`mechanisms`)."""
    root = Path(directory)
    header = yaml.safe_load((root / HEADER_FILE).read_text(encoding="utf-8")) or {}
    if "mechanisms" in header:
        raise ValueError(f"{HEADER_FILE} holds the version and status only; entries go in <family>.yaml")
    mechanisms: list[Any] = []
    for path in sorted(root.glob("*.yaml")):
        if path.name == HEADER_FILE:
            continue
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if set(data) - {"mechanisms"}:
            raise ValueError(f"{path.name}: a family file holds `mechanisms` only; only catalog.yaml has the version and status")
        for entry in data.get("mechanisms") or ():
            if isinstance(entry, Mapping) and entry.get("family") != path.stem:
                raise ValueError(f"{path.name}: mechanism {entry.get('id')!r} has family {entry.get('family')!r}; "
                                 f"an entry goes in the file of its family")
            mechanisms.append(entry)
    return Catalog.model_validate({**header, "mechanisms": mechanisms})


@lru_cache(maxsize=1)
def catalog() -> Catalog:
    """The packaged catalog (`pbpk_domain/mechanisms/*.yaml`), read once."""
    with resources.as_file(resources.files("pbpk_domain.mechanisms")) as root:
        return load_catalog(root)


# --- checks --------------------------------------------------------------------------------------------------------


def _name_problems(realisation: Realisation, engine: EngineCatalog) -> list[str]:
    pksim = realisation.pksim
    if not pksim:
        return ["an expressible realisation names no harvested engine name"]
    out = []
    owner_params: tuple[str, ...] | None = None
    if "process" in pksim:
        process = engine.process_type(pksim["process"])
        if process is None:
            out.append(f"process {pksim['process']!r} is not in the engine harvest")
        else:
            owner_params = process.parameter_names()
    if "formulation" in pksim:
        formulation = engine.formulation_type(pksim["formulation"])
        if formulation is None:
            out.append(f"formulation {pksim['formulation']!r} is not in the engine harvest")
        else:
            owner_params = (owner_params or ()) + tuple(p.name for p in formulation.parameters)
    owner_missing = bool(out)  # a named process or formulation is not harvested: already reported
    if "parameter" in pksim and not owner_missing:
        known = owner_params if owner_params is not None else tuple(
            p.name for t in (*engine.process_types, *engine.formulation_types) for p in t.parameters)
        if pksim["parameter"] not in known:
            out.append(f"parameter {pksim['parameter']!r} is not a harvested parameter"
                       + (" of its process or formulation" if owner_params is not None else ""))
    if "calculation_method" in pksim:
        method = pksim["calculation_method"]
        if method not in (*engine.calculation_methods.compound, *engine.calculation_methods.individual):
            out.append(f"calculation method {method!r} is not in the engine harvest")
    if "expression" in pksim and pksim["expression"] not in {e.type for e in engine.expression_types}:
        out.append(f"expression type {pksim['expression']!r} is not in the engine harvest")
    if "event" in pksim and pksim["event"] not in {e.name for e in engine.event_templates}:
        out.append(f"event template {pksim['event']!r} is not in the engine harvest")
    for key in sorted(set(pksim) - {"process", "formulation", "parameter", "calculation_method", "expression", "event"}):
        out.append(f"realisation key {key!r} cannot be checked against the engine harvest")
    return out


def _missing(source: Source) -> bool:
    return not source.ref.strip()


def check_catalog(cat: Catalog, *, harvested: Mapping[str, Any]) -> list[str]:
    """Problems with the catalog, each "<mechanism id>: <problem>"; empty when it passes. `harvested`: the engine
    harvest (services/engine-worker/golden/catalog.json, as loaded JSON)."""
    engine = EngineCatalog.from_dict(dict(harvested))
    problems: list[str] = []
    for m in cat.mechanisms:
        if not m.signatures:
            problems.append(f"{m.id}: no signature (the entry can never be matched)")
        if not m.sources or any(_missing(s) for s in m.sources):
            problems.append(f"{m.id}: its reason needs sources, each with a reference")
        if m.realisation.expressible:
            problems += [f"{m.id}: {p}" for p in _name_problems(m.realisation, engine)]
        for p in m.parameters:
            if _missing(p.bound_source):
                problems.append(f"{m.id}: parameter {p.id}: bound without a source")
            if _missing(p.start_source):
                problems.append(f"{m.id}: parameter {p.id}: start value without a source")
            if p.bound_kind == "empirical" and EMPIRICAL_LABEL not in p.reason:
                problems.append(f"{m.id}: parameter {p.id}: an empirical bound's reason carries the label "
                                f"{EMPIRICAL_LABEL!r}")
            if parameters.placement(p.id) not in ("model", "process"):
                problems.append(f"{m.id}: parameter {p.id} is not a parameter the registry (registry.yaml) places in the "
                                f"model")
    return problems
