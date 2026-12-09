"""The estimation plan's bounds (redesign §3.3; D-34): the bounds proposed for a parameter a person frees, and what the
plan's validator checks about a fit's bounds.

The proposal follows MS-01 §2.2's "Default bounds" (`fit_bounds.yaml`, a provisional data rule UNVERIFIED until the SME
signs): relative bounds around the start value, the start value ± a margin, or absolute bounds as written (only when the
parameter is stored in MS-01's unit), each clipped to the registry's physical bounds (`parameters.physical_bounds`,
only when the parameter is stored in the registry's unit). A parameter MS-01 gives no default for gets the redesign's
0.1–10× the start value. MS-01 keeps a measured fu fixed: nothing is proposed for it.

A proposal fills the form a person confirms with a reason (`plan.set_fit`). MS-01's own defaults (`ms01_default`) also
bound the fits the diagnosis may make of every candidate a person neither frees nor holds fixed (D-37, `plan.default_fits`).

A `ceiling` row (MS-01 v1.4: the GFR fraction, T37) has no fixed upper bound: its upper bound is the ceiling the simulated
individuals set (`Ceiling`, from `pbpk_domain.kidney` and the compound's fu, read from PK-Sim by the plan). Without one no
bounds are proposed or defaulted, and a person sets them with a reason. Where a ceiling is computed it replaces the
registry's physical upper bound (10 for the GFR fraction), which stays only the fallback when none can be computed
(owner, 2026-12-09; T42; UNVERIFIED until the SME signs).
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from functools import lru_cache
from importlib import resources
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict

from pbpk_domain import parameters
from pbpk_domain.cpf.models import CPF, ParameterRecord, ParameterStatus
from pbpk_domain.kidney import KidneyReading, gfr_fraction_ceiling

Scale = Literal["linear", "log"]
_DIMENSIONLESS = {"", "-", "–", "none", "dimensionless", "fraction", "log units", "u"}


@dataclass(frozen=True)
class BoundsRule:
    id: str
    unit: str
    ms01: str
    by_kind: dict[str, Any]          # measured / predicted / any → "fixed" or {relative|additive|absolute: …}
    row: str = ""

    def matches(self, cpf_id: str) -> bool:
        if "{" not in self.id:
            return parameters.canonical(cpf_id) == parameters.canonical(self.id)
        pattern = "^" + re.sub(r"\\\{[a-z]+\\\}", "[^.]+", re.escape(self.id)) + "$"
        return re.match(pattern, cpf_id) is not None


@dataclass(frozen=True)
class Rule:
    version: str
    status: str
    source: str
    fallback: dict[str, Any]
    bounds: tuple[BoundsRule, ...]


@lru_cache
def rule() -> Rule:
    raw = yaml.safe_load(resources.files("modeler_project").joinpath("fit_bounds.yaml").read_text(encoding="utf-8"))
    rows = tuple(BoundsRule(id=r["id"], unit=str(r["unit"]), ms01=str(r["ms01"]), row=str(r.get("row", "")),
                            by_kind={k: r[k] for k in ("measured", "predicted", "any") if k in r}) for r in raw["bounds"])
    return Rule(version=str(raw["version"]), status=raw["status"], source=raw["source"], fallback=raw["fallback"], bounds=rows)


@dataclass(frozen=True)
class Ceiling:
    """The upper bound the simulated individuals allow a `ceiling` row's parameter, and in words where it comes from."""

    upper: float
    basis: str


NO_CEILING = ("no ceiling: the simulated individuals' GFR and renal plasma flow have not been read from PK-Sim for this "
              "plan, or the compound has no fu: set the bounds, with a reason")


class KidneyRead(BaseModel):
    """The simulated individuals' kidneys, read from PK-Sim for a plan (T37): one per study the MAP simulates, by study
    id, with what could not be read and which engine read them. Only real PK-Sim's reading sets a ceiling."""

    model_config = ConfigDict(frozen=True)

    studies: tuple[str, ...]                    # the plan's studies when they were read
    individuals: dict[str, KidneyReading]       # study id -> its simulated individual's kidney
    problems: tuple[str, ...] = ()              # a study not built or not read: then no ceiling
    engine_kind: str                            # pksim | software-fixture | injected | unknown
    engine: str = ""
    read_at: str = ""
    by: str = ""


CEILING_ID = "elim.renal.gfr_fraction"


def _fu(cpf: CPF) -> float | None:
    record = cpf.get("bind.fu")
    if record is None or isinstance(record.value, bool) or not isinstance(record.value, int | float):
        return None
    return float(record.value) if unit_key(record.unit) == "" else None


def plan_ceiling(read: KidneyRead | None, studies: tuple[str, ...], cpf: CPF, *,
                 fu_upper: float | None = None) -> Ceiling | None:
    """The GFR fraction's ceiling for this plan: the lowest 1 / (FF × fu) of the simulated individuals PK-Sim read, with
    the compound's fu, or `fu_upper` when fu itself may be fitted (the highest fu the fit may reach gives the lowest
    ceiling, so renal clearance stays below renal plasma flow wherever fu ends). None (a person sets the bound) when nothing was read, the reading is not real PK-Sim's, the plan's
    studies changed since, a study was not read, or the compound has no fu."""
    if read is None or read.engine_kind != "pksim" or read.problems or not read.individuals \
            or set(read.studies) != set(studies):
        return None
    fu = _fu(cpf)
    if fu is not None and fu_upper is not None:
        fu = max(fu, min(fu_upper, 1.0))
    found = gfr_fraction_ceiling(tuple(read.individuals.values()), fu)
    if found is None:
        return None
    upper, kidney = found
    study = next(sid for sid, k in read.individuals.items() if k == kidney)
    basis = (f"the individual of {study}: GFR {kidney.gfr_l_min * 1000:.4g} ml/min, renal plasma flow "
             f"{kidney.renal_plasma_flow_l_min * 1000:.4g} ml/min, FF {kidney.filtration_fraction:.3g}; fu {fu:g}; "
             f"read from PK-Sim{' ' + read.read_at[:10] if read.read_at else ''}")
    return Ceiling(upper=float(f"{upper:.6g}"), basis=basis)


def ceiling_for(record_id: str, ceiling: Ceiling | None) -> Ceiling | None:
    """The ceiling that applies to this parameter: the compound's own GFR fraction only (a metabolite's has its own fu)."""
    return ceiling if record_id == CEILING_ID else None


@dataclass(frozen=True)
class BoundsProposal:
    """The bounds proposed for one parameter, and on what basis. No bounds (`lower` None) with a note when none can be
    proposed; `fixed` when MS-01 keeps the parameter fixed."""

    lower: float | None
    upper: float | None
    scale: Scale | None
    basis: str                       # e.g. "MS-01 §2.2, predicted: [0.5×, 2×]" or "no MS-01 default: 0.1–10×"
    note: str = ""
    fixed: bool = False
    from_ms01: bool = False

    def to_content(self) -> dict[str, Any]:
        return asdict(self)


def unit_key(unit: str | None) -> str:
    """A unit as compared here: case and µ/μ folded, and every way of writing "dimensionless" the same."""
    text = (unit or "").strip().lower().replace("μ", "µ")
    return "" if text in _DIMENSIONLESS else text


def _ms01_row(record_id: str) -> BoundsRule | None:
    return next((r for r in rule().bounds if r.matches(record_id)), None)


def _kind(record: ParameterRecord) -> str:
    return "predicted" if record.status is ParameterStatus.PREDICTED else "measured"


def _storage_unit(cpf_id: str) -> str | None | bool:
    """The unit the registry's physical bounds are written in (False when the registry has none for this id)."""
    canonical = parameters.canonical(cpf_id)
    entry = next((r for r in parameters.registry().parameters if r.key == canonical and r.suffix is None), None)
    return entry.storage if entry and entry.physical_bounds else False


def _ceiling_applies(record: ParameterRecord, ceiling: Ceiling | None) -> bool:
    """A computed ceiling bounds this parameter: a `ceiling` row, in MS-01's unit (a GFR fraction in % gets none)."""
    row = _ms01_row(record.id)
    return ceiling is not None and row is not None and unit_key(record.unit) == unit_key(row.unit) \
        and any(isinstance(v, dict) and "ceiling" in v for v in row.by_kind.values())


def physical_range(record: ParameterRecord, ceiling: Ceiling | None = None) -> tuple[float, float] | None:
    """The registry's physical bounds for this parameter, when it is stored in the registry's unit (else None: bounds
    in another unit are never applied). For a `ceiling` row with a computed ceiling, the ceiling replaces the registry's
    upper bound, which is only the fallback when none can be computed (owner, 2026-12-09; T42)."""
    bounds = parameters.physical_bounds().get(parameters.canonical(record.id))
    storage = _storage_unit(record.id)
    if bounds is None or storage is False or unit_key(record.unit) != unit_key(storage or ""):
        return None
    if _ceiling_applies(record, ceiling):
        return bounds[0], ceiling.upper  # type: ignore[union-attr]
    return bounds


def _fmt(x: float) -> str:
    return f"{x:g}"


def proposed_bounds(record: ParameterRecord, ceiling: Ceiling | None = None) -> BoundsProposal:
    """MS-01 §2.2's default bounds for this parameter around its start value (`fit_bounds.yaml`), clipped to the physical
    bounds; the redesign's 0.1–10× when MS-01 gives none. A value PK-Sim calculates (DERIVED, no value of ours: T1a) takes
    MS-01's absolute bounds only, which need no start; its fit starts from the value PK-Sim calculates. A `ceiling` row
    takes [lo, `ceiling`], and proposes nothing without one."""
    calculated = record.status is ParameterStatus.DERIVED and record.value is None
    if not calculated and (not isinstance(record.value, int | float) or isinstance(record.value, bool)):
        return BoundsProposal(None, None, None, "", note="not a number: nothing to fit")
    start = None if calculated else float(record.value)  # type: ignore[arg-type]
    row = _ms01_row(record.id)
    kind = _kind(record)
    spec = (row.by_kind.get(kind) or row.by_kind.get("any")) if row else None
    label = f"MS-01 §2.2, {kind}" if row is not None and kind in row.by_kind else "MS-01 §2.2"
    note = ""
    if row is not None and spec == "fixed":
        return BoundsProposal(None, None, None, f"{label}: fixed", fixed=True, from_ms01=True,
                              note=f"MS-01 §2.2 keeps a {kind} {record.id} fixed ({row.ms01})")
    if row is not None and spec and "absolute" in spec and unit_key(record.unit) != unit_key(row.unit):
        note = (f"MS-01's default is in {row.unit}; this value is in {record.unit or 'no unit'}, so the "
                "0.1–10× default is proposed instead")
        spec = None
    from_ms01 = row is not None and bool(spec)
    ceiling_basis = ""
    if spec and "ceiling" in spec and unit_key(record.unit) != unit_key(row.unit):  # type: ignore[union-attr]
        return BoundsProposal(None, None, None, f"{label}: {row.ms01}", from_ms01=True,  # type: ignore[union-attr]
                              note=f"MS-01's ceiling is for a GFR fraction in {row.unit}; this value is in "  # type: ignore[union-attr]
                                   f"{record.unit or 'no unit'}: set the bounds, with a reason")
    if spec and "ceiling" in spec:
        if ceiling is None:
            return BoundsProposal(None, None, None, f"{label}: {row.ms01}", from_ms01=True,  # type: ignore[union-attr]
                                  note=(note + "; " if note else "") + NO_CEILING)
        spec = {"absolute": [spec["ceiling"], ceiling.upper]}
        ceiling_basis = f" (1 / (FF × fu): {ceiling.basis})"
    if not spec:
        spec = rule().fallback
    if start is None and "absolute" not in spec:
        return BoundsProposal(None, None, None, "", from_ms01=from_ms01,
                              note="PK-Sim calculates its start, so bounds around a start value cannot be proposed: set them")
    if "relative" in spec:
        lo_f, hi_f = (float(x) for x in spec["relative"])
        lower, upper, scale = start * lo_f, start * hi_f, "log"
        basis = f"[{_fmt(lo_f)}×, {_fmt(hi_f)}×] the start value"
    elif "additive" in spec:
        margin = float(spec["additive"])
        lower, upper, scale = start - margin, start + margin, "linear"
        basis = f"the start value ± {_fmt(margin)}"
    else:
        lower, upper = (float(x) for x in spec["absolute"])
        scale = "log" if lower > 0 else "linear"
        unit = row.unit if row and unit_key(row.unit) else ""
        basis = f"[{_fmt(lower)}, {_fmt(upper)}] {unit}".strip() + ceiling_basis
    basis = f"{label}: {basis}" if from_ms01 else f"no MS-01 default: {basis}"
    physical = physical_range(record, ceiling)
    if physical is not None and (lower < physical[0] or upper > physical[1]):
        lower, upper = max(lower, physical[0]), min(upper, physical[1])
        note = (note + "; " if note else "") + f"clipped to the physical bounds [{_fmt(physical[0])}, {_fmt(physical[1])}]"
    if scale == "log" and lower <= 0:
        return BoundsProposal(None, None, None, basis, from_ms01=from_ms01,
                              note=(note + "; " if note else "") + "a log scale needs a positive start value: set the bounds")
    if not lower < upper:
        return BoundsProposal(None, None, None, basis, from_ms01=from_ms01,
                              note=(note + "; " if note else "") + "the bounds have no width at this start value: set them")
    if start is not None and not lower <= start <= upper:
        return BoundsProposal(None, None, None, basis, from_ms01=from_ms01,
                              note=(note + "; " if note else "") + f"the start value {_fmt(start)} lies outside "
                                   f"[{_fmt(lower)}, {_fmt(upper)}]: check the value or set the bounds")
    return BoundsProposal(float(f"{lower:.6g}"), float(f"{upper:.6g}"), scale, basis, note=note, from_ms01=from_ms01)  # type: ignore[arg-type]


def ms01_default(record: ParameterRecord, ceiling: Ceiling | None = None) -> BoundsProposal | None:
    """MS-01 §2.2's own default bounds for this parameter, when there are some to fit within (D-37): None when MS-01
    gives no default (the redesign's 0.1–10× is a proposal for a person, never a default), keeps it fixed, or no bounds
    can be taken at this start value."""
    proposal = proposed_bounds(record, ceiling)
    if not proposal.from_ms01 or proposal.fixed or proposal.lower is None or proposal.upper is None:
        return None
    return proposal


def fit_findings(record: ParameterRecord, lower: float, upper: float,
                 ceiling: Ceiling | None = None) -> list[tuple[str, str, str]]:
    """What the validator says about a fit's bounds beyond the plan's own rules: (severity, rule, message).
    - error `fit-plausible`: a bound beyond the physical bounds (MS-01 §2.2: never widen them beyond plausibility);
    - warning `fit-default`: wider than MS-01's default (the MAP may narrow it; widening is said and acknowledged);
    - error `fit-ceiling`: an upper bound above the ceiling the simulated individuals set (a `ceiling` row, MS-01 v1.4);
    - warning `fit-fixed`: MS-01 keeps this parameter fixed."""
    out: list[tuple[str, str, str]] = []
    physical = physical_range(record, ceiling)
    capped = _ceiling_applies(record, ceiling)   # the upper bound is `fit-ceiling`'s to check
    if physical is not None and (lower < physical[0] or (upper > physical[1] and not capped)):
        message = (f"{record.id}: the bounds [{_fmt(lower)}, {_fmt(upper)}] reach beyond the physical bounds "
                   f"[{_fmt(physical[0])}, {_fmt(physical[1])}] (MS-01 §2.2: never wider than plausibility)")
        out.append(("error", "fit-plausible", message))
    def slack(x: float) -> float:   # the proposal is rounded to 6 significant digits; a sign-safe margin
        return 1e-6 * max(1.0, abs(x))

    if capped and upper > ceiling.upper + slack(ceiling.upper):  # type: ignore[union-attr]
        message = (f"{record.id}: the upper bound {_fmt(upper)} is above the ceiling {_fmt(ceiling.upper)} the simulated "
                   f"individuals allow ({ceiling.basis}; MS-01 §2.2: renal clearance cannot exceed renal plasma flow)")
        out.append(("error", "fit-ceiling", message))
        return out
    proposal = proposed_bounds(record, ceiling)
    if proposal.fixed:
        out.append(("warning", "fit-fixed", f"{record.id}: {proposal.note}; estimating it is a departure from MS-01"))
    elif proposal.from_ms01 and proposal.lower is not None and proposal.upper is not None \
            and (lower < proposal.lower - slack(proposal.lower) or upper > proposal.upper + slack(proposal.upper)):
        message = (f"{record.id}: the bounds [{_fmt(lower)}, {_fmt(upper)}] are wider than MS-01's default "
                   f"[{_fmt(proposal.lower)}, {_fmt(proposal.upper)}] ({proposal.basis}); say why")
        out.append(("warning", "fit-default", message))
    return out
