"""FS-17 (G18): sensitivity and identifiability inside the fit loop (design §6.6, step 3).

Before a parameter is added to a stepwise fit, the plan runner asks which candidates the data can identify:
- **sensitivity** (the engine's local `sensitivity` task, `prediction.parse_sensitivity`): a candidate whose largest
  |relative sensitivity| over the plasma PK parameters is below the plan's `min_sensitivity` cannot move the
  prediction, so fitting it is not attempted;
- **correlation** (`pi_result.json` `correlations[{a, b, r}]`, from the Hessian of a finished fit): two parameters with
  |r| beyond `max_abs_r` cannot be told apart by the data, so only the more sensitive of the pair is kept and the pair
  is reported (the plan runner's `not_identifiable` stop names it). 0.95 is MS-01 §5's value (diag-rules
  `non_identifiable_pair`);
- **profile likelihood** (`profile_flat`): the objective of repeated fits with one parameter fixed across a grid. A
  profile that does not rise by more than `delta` on both sides of its minimum leaves the parameter practically
  non-identifiable.

Which pair member to fix at its signed source value once a fit is done stays MS-01's rule in
`pbpk_domain.identifiability` (the owner's rule of 2026-10-25); this module decides what is fitted before a fit.

The thresholds (`min_sensitivity`, `max_abs_r`, `delta`) are SME content, UNVERIFIED: the signed fitting plan carries
them (FS-18), so none but MS-01's 0.95 has a default here.
"""

from __future__ import annotations

import math
from collections.abc import Collection, Mapping, Sequence

from pydantic import BaseModel, ConfigDict

from pbpk_domain.campaign.prediction import SensitivityRow

MAX_ABS_R = 0.95                 # MS-01 §5: |r| > 0.95 is a non-identifiable pair [SME, UNVERIFIED]
TERMINAL_HALF_LIFE_PK = "Thalf"  # the engine's PK parameter name (golden results_sample/pk_analyses.csv)


class IdentifiabilityResult(BaseModel):
    """The candidates the data can identify (most sensitive first), those too insensitive to fit, and the correlated
    pairs (a, b, r) beyond the threshold, of which only the more sensitive member is in `identifiable`."""
    model_config = ConfigDict(frozen=True)

    identifiable: tuple[str, ...]
    insensitive: tuple[str, ...]
    correlated: tuple[tuple[str, str, float], ...]


def _largest_sensitivity(sensitivity: Sequence[SensitivityRow]) -> dict[str, float]:
    """Per parameter, its largest |relative sensitivity| over the PK parameters the rows carry."""
    out: dict[str, float] = {}
    for row in sensitivity:
        if not math.isfinite(row.value):
            raise ValueError(f"sensitivity of {row.pk_parameter} to {row.parameter} is not finite ({row.value})")
        out[row.parameter] = max(out.get(row.parameter, 0.0), abs(row.value))
    return out


def identifiable_set(sensitivity: Sequence[SensitivityRow], correlations: Sequence[tuple[str, str, float]], *,
                     min_sensitivity: float, max_abs_r: float = MAX_ABS_R, names: Mapping[str, str] | None = None,
                     candidates: Collection[str] | None = None) -> IdentifiabilityResult:
    """Split the candidates of `sensitivity` into identifiable and insensitive, and keep one member of each pair
    correlated beyond `max_abs_r`: the more sensitive (ties by name, so the choice is reproducible).

    The sensitivity rows carry engine paths, `pi_result.json` correlations the fit's names (CPF ids): `names` maps an
    engine path to its name, and the result uses the names. `candidates` (names) are the parameters the sensitivity
    run was asked for: one with no row is an error, not a silent omission. A correlation naming a parameter with no
    sensitivity row is an error too."""
    if not (math.isfinite(min_sensitivity) and min_sensitivity >= 0):
        raise ValueError(f"min_sensitivity must be a finite value >= 0, not {min_sensitivity}")
    if not (math.isfinite(max_abs_r) and 0 < max_abs_r <= 1):
        raise ValueError(f"max_abs_r must lie in (0, 1], not {max_abs_r}")
    names = names or {}
    largest = _largest_sensitivity([SensitivityRow(parameter=names.get(r.parameter, r.parameter),
                                                   pk_parameter=r.pk_parameter, value=r.value) for r in sensitivity])
    unassessed = sorted(set(candidates or ()) - set(largest))
    if unassessed:
        raise ValueError(f"no usable sensitivity for {unassessed}: the engine returned no finite row for them")
    unknown = sorted({p for a, b, _r in correlations for p in (a, b)} - set(largest))
    if unknown:
        raise ValueError(f"correlations name {unknown}, which have no sensitivity row (map engine paths with `names`)")
    ranked = sorted(largest, key=lambda p: (-largest[p], p))
    sensitive = [p for p in ranked if largest[p] >= min_sensitivity]
    insensitive = tuple(p for p in ranked if largest[p] < min_sensitivity)
    correlated = tuple((a, b, float(r)) for a, b, r in correlations
                       if a in sensitive and b in sensitive and a != b and abs(r) > max_abs_r)
    partners: dict[str, set[str]] = {}
    for a, b, _r in correlated:
        partners.setdefault(a, set()).add(b)
        partners.setdefault(b, set()).add(a)
    kept: list[str] = []
    for p in sensitive:  # most sensitive first: a parameter is kept unless a kept one is its correlated partner
        if not partners.get(p, set()) & set(kept):
            kept.append(p)
    return IdentifiabilityResult(identifiable=tuple(kept), insensitive=insensitive, correlated=correlated)


def profile_flat(objectives: Sequence[float], *, delta: float) -> bool:
    """True when the profile of one parameter (the objective of fits with it fixed at each grid value, in grid order)
    does not rise by more than `delta` above its minimum on both sides: the data do not pin the parameter. A minimum at
    the grid's edge leaves one side unseen, so identifiability is not shown and the profile counts as flat."""
    if len(objectives) < 3:
        raise ValueError(f"a profile needs at least 3 grid points, not {len(objectives)}")
    if not all(math.isfinite(o) for o in objectives):
        raise ValueError(f"profile objectives not finite: {list(objectives)} (a failed fit is a run problem, not a value)")
    if not (math.isfinite(delta) and delta > 0):
        raise ValueError(f"delta must be a finite value > 0, not {delta}")
    low = min(range(len(objectives)), key=lambda i: objectives[i])
    floor = objectives[low]
    left, right = objectives[:low], objectives[low + 1:]
    rises = (bool(left) and max(left) - floor > delta) and (bool(right) and max(right) - floor > delta)
    return not rises


def absorption_sensitivity(rows: Sequence[SensitivityRow], *,
                           absorption_parameters: Collection[str] | None = None) -> Mapping[str, float]:
    """The terminal half-life's |relative sensitivity| to each absorption parameter (keyed by engine path; one
    sensitivity run is one study, so FS-12's per-study `flip_flop` takes the largest value), for that signal
    (design §6.3: metformin's t½ shrank as permeability rose). `rows` come from a sensitivity run whose PK parameters
    include the engine's `Thalf` (`parse_sensitivity(..., pk_parameters=("Thalf", ...))`); `absorption_parameters`
    are the engine paths the caller counts as absorption (the catalog's), else every parameter of the run is."""
    out: dict[str, float] = {}
    for row in rows:
        if row.pk_parameter != TERMINAL_HALF_LIFE_PK:
            continue
        if absorption_parameters is not None and row.parameter not in absorption_parameters:
            continue
        if not math.isfinite(row.value):
            raise ValueError(f"sensitivity of {TERMINAL_HALF_LIFE_PK} to {row.parameter} is not finite ({row.value})")
        out[row.parameter] = max(out.get(row.parameter, 0.0), abs(row.value))
    return out
