"""Judge a round's simulated profiles against observed PK, at the MAP's acceptance tier (task T-13 wiring).

`evaluate_round` (the Temporal activity) is a thin adapter over `assess_round` here. Given each simulated
study profile (concentration-time) and the observed PK for that study, this reduces the simulation to PK by
non-compartmental analysis (`pbpk_domain.nca`, T-18), compares predicted vs observed AUC and Cmax
(`pbpk_domain.acceptance`, tiered by ICH M15 model risk), and reports whether the tier gate passes plus the
fold-error metrics. Fitting and validation studies are judged in the same call but grouped separately by the
acceptance ruleset, because only validation studies show predictive performance. A "selection" study (FS-23) chose
between tied model alternatives: it is judged in its own group and never counted as final validation.

Predicted and observed AUC/Cmax must be in the same units and the AUC of the same kind: predicted AUC is the
trapezoidal AUC to the last simulated time (matching the engine's ``AUC_tEnd``); pass ``auc_kind="inf"`` to
compare against an extrapolated observed AUC instead. Nothing here runs the engine or invents an observed
value; a study with no observed PK simply contributes no comparison.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

from pbpk_domain.acceptance import AcceptanceReport, Comparison, Role, evaluate
from pbpk_domain.m15 import Rating
from pbpk_domain.metrics import fraction_within_fold, gmfe
from pbpk_domain.nca import nca

AucKind = Literal["last", "inf"]


def acceptance_role(assignment: str) -> Role:
    """The acceptance role of a MAP study's assignment: INTERNAL fits, SELECTION breaks a tie between model alternatives
    (design §5 decisions 8 and 12, FS-23) and is never final validation, everything else held out validates."""
    value = getattr(assignment, "value", assignment)
    return "fitting" if value == "INTERNAL" else "selection" if value == "SELECTION" else "validation"


@dataclass(frozen=True)
class SimulatedProfile:
    study_id: str
    role: Role                      # "fitting" (INTERNAL) | "selection" (SELECTION) | "validation" (EXTERNAL)
    times: Sequence[float]
    concentrations: Sequence[float]
    group: str = ""                 # judged as its own group within the role (S5: "fasted" / "fed")
    analyte: str = ""               # a model system's analyte, judged as its own group (MS-01 v1.3 §6.5)


@dataclass(frozen=True)
class ObservedPK:
    """Observed PK for one study, in the same units and AUC kind as the predicted profile.

    ``tmax`` and ``thalf`` are optional and feed the diagnostics ruleset (T-14); they take no part in the
    acceptance gate, which compares AUC and Cmax only.

    ``t_first`` / ``t_last`` are the first and last observed sampling times. The observed AUC runs from the
    first sample to the last, so it is only comparable with a prediction reduced over the same interval: the
    simulated profile is cut to [t_first, t_last] before it is reduced. Without the end cut a study that stopped
    sampling early is scored against a longer window (severely biased for a slowly eliminated compound); without
    the start cut an IV study sampled from 5 min, or a steady-state study sampled only over its last interval,
    is scored against area the observation never measured."""
    auc: float | None = None
    cmax: float | None = None
    tmax: float | None = None
    thalf: float | None = None
    t_last: float | None = None
    t_first: float | None = None
    # The observed sampling times (same time unit as the simulation). When given, the prediction is read at exactly
    # these times before it is reduced, so predicted and observed AUC, Cmax, tmax and t1/2 come from identical
    # sampling: a simulated peak between two samples is not compared with a sampled observed one, and a coarse
    # simulation grid cannot miss an early IV sample (the Dapagliflozin IV microdose, sampled from 5 min).
    sample_times: tuple[float, ...] | None = None
    # The observed concentrations at `sample_times` and, for an IV study, its infusion time (same time unit): the
    # profile-shape evidence of the diagnostics (early distribution phase, Vss) compares prediction and
    # observation sample by sample.
    sample_values: tuple[float, ...] | None = None
    infusion_time: float | None = None


def _at(times: Sequence[float], concs: Sequence[float], at: Sequence[float]) -> tuple[list[float], list[float]]:
    """The simulated curve linearly interpolated at the times `at` that lie inside the simulated window."""
    out_t: list[float] = []
    out_c: list[float] = []
    j = 0
    for t in sorted(at):
        if t < times[0] or t > times[-1]:
            continue
        while j + 1 < len(times) and times[j + 1] < t:
            j += 1
        if times[j] == t or j + 1 >= len(times):
            c = concs[j]
        else:
            t0, t1, c0, c1 = times[j], times[j + 1], concs[j], concs[j + 1]
            c = c0 + (c1 - c0) * (t - t0) / (t1 - t0) if t1 > t0 else c0
        out_t.append(t)
        out_c.append(c)
    return out_t, out_c


@dataclass(frozen=True)
class StudyPK:
    study_id: str
    role: Role
    group: str
    predicted_auc: float | None
    predicted_cmax: float
    predicted_tmax: float
    predicted_thalf: float | None
    observed_auc: float | None
    observed_cmax: float | None
    observed_tmax: float | None
    observed_thalf: float | None
    early_ratio: float | None = None  # IV: geometric mean predicted/observed over samples up to 2 x observed tmax
    vss_ratio: float | None = None    # IV: predicted/observed Vss (MRT/AUC over identical sampling; dose cancels)
    analyte: str = ""


@dataclass(frozen=True)
class RoundAssessment:
    gate_passed: bool
    report: AcceptanceReport | None       # None when there was no observed PK to compare against
    studies: tuple[StudyPK, ...]
    findings: tuple[str, ...]
    metrics: dict[str, Any]


def _predicted_auc(result, auc_kind: AucKind) -> float | None:
    return result.auc_inf if auc_kind == "inf" else result.auc_last


def assess_round(
    simulated: Sequence[SimulatedProfile],
    observed: Mapping[str, ObservedPK],
    *,
    model_risk: Rating,
    auc_kind: AucKind = "last",
    reported: frozenset[str] = frozenset(),
    ruleset: dict[str, Any] | None = None,
    internal_target_pe: float | None = None,
) -> RoundAssessment:
    """Reduce each simulated profile to PK, compare with the observed PK, and judge the tier gate.

    ``ruleset`` is the criteria the signed MAP recorded (`MapAcceptance.as_ruleset`, D-35) and ``internal_target_pe``
    its stricter target for internal groups (MS-01 §8); without them, the ruleset file's tier alone.
    ``reported`` studies (a model system's analyte the stage does not judge: a metabolite at a parent stage, a mass
    sum) are reduced and reported but take no part in the gate. Each analyte is judged as its own group."""
    studies: list[StudyPK] = []
    comparisons: list[Comparison] = []
    findings: list[str] = []

    for profile in simulated:
        if len(profile.times) < 2:
            findings.append(f"{profile.study_id}: fewer than two simulated points; skipped")
            continue
        obs = observed.get(profile.study_id)
        times, concs = list(profile.times), list(profile.concentrations)
        sampled = _at(times, concs, obs.sample_times) if obs is not None and obs.sample_times else ([], [])
        if len(sampled[0]) >= 2:
            times, concs = sampled
        elif obs is not None and (obs.t_last is not None or obs.t_first is not None):
            # Compare like with like: reduce the prediction over the interval that was actually sampled.
            lo = obs.t_first if obs.t_first is not None else float("-inf")
            hi = obs.t_last if obs.t_last is not None else float("inf")
            kept = [(t, c) for t, c in zip(times, concs, strict=False) if lo <= t <= hi]
            if len(kept) >= 2:
                times = [t for t, _ in kept]
                concs = [c for _, c in kept]
            else:
                findings.append(
                    f"{profile.study_id}: the observed window [{lo:g}, {hi:g}] holds fewer than two simulated "
                    f"points; comparing over the full simulated window instead"
                )
        result = nca(times, concs)
        pred_auc = _predicted_auc(result, auc_kind)
        early, vss = _profile_shape(obs, sampled) if obs is not None else (None, None)
        studies.append(StudyPK(
            study_id=profile.study_id, role=profile.role, group=profile.group,
            predicted_auc=pred_auc, predicted_cmax=result.c_max, predicted_tmax=result.t_max,
            predicted_thalf=result.t_half,
            observed_auc=obs.auc if obs else None, observed_cmax=obs.cmax if obs else None,
            observed_tmax=obs.tmax if obs else None, observed_thalf=obs.thalf if obs else None,
            early_ratio=early, vss_ratio=vss, analyte=profile.analyte,
        ))
        if obs is None:
            findings.append(f"{profile.study_id}: no observed PK; not compared")
            continue
        if profile.study_id in reported:
            continue  # reported beside the gate
        if obs.auc is not None and pred_auc is not None and pred_auc > 0:
            comparisons.append(Comparison(profile.study_id, "AUC", pred_auc, obs.auc, profile.role, profile.group,
                                          profile.analyte))
        if obs.cmax is not None and result.c_max > 0:
            comparisons.append(Comparison(profile.study_id, "Cmax", result.c_max, obs.cmax, profile.role, profile.group,
                                          profile.analyte))

    if not comparisons:
        findings.append("no observed PK to compare against; acceptance gate cannot be judged this round")
        return RoundAssessment(
            gate_passed=False, report=None, studies=tuple(studies), findings=tuple(findings),
            metrics=_metrics(studies, report=None, reported=reported),
        )

    report = evaluate(comparisons, model_risk, ruleset, internal_target_pe=internal_target_pe)
    if not report.passes:
        for v in report.failures():
            group = "".join(f", {x}" for x in (v.comparison.analyte, v.comparison.group) if x)
            findings.append(
                f"{v.comparison.study} {v.comparison.quantity} ({v.comparison.role}{group}): "
                f"ratio {v.ratio:.2f} outside {v.limit} (PE {v.prediction_error_pct:+.0f}%)"
            )
    return RoundAssessment(
        gate_passed=report.passes, report=report, studies=tuple(studies), findings=tuple(findings),
        metrics=_metrics(studies, report=report, reported=reported),
    )


def _moments(times: Sequence[float], concs: Sequence[float]) -> tuple[float, float]:
    """AUC and AUMC by the linear trapezoid over the given samples."""
    auc = aumc = 0.0
    for (t0, c0), (t1, c1) in zip(zip(times, concs, strict=True), list(zip(times, concs, strict=True))[1:], strict=False):
        auc += (t1 - t0) * (c0 + c1) / 2
        aumc += (t1 - t0) * (t0 * c0 + t1 * c1) / 2
    return auc, aumc


def _profile_shape(obs: ObservedPK, sampled: tuple[list[float], list[float]]) -> tuple[float | None, float | None]:
    """Evidence for the IV distribution rule (MS-01 §5 "early concentrations (< 2 x tmax,IV) off, Vss off"), from the
    prediction read at the observed sampling times: the geometric-mean ratio over the early samples, and the
    Vss ratio, Vss being CL x MRT = dose x (AUMC/AUC - T/2) / AUC with the dose cancelling (T: infusion time)."""
    if obs.infusion_time is None or not obs.sample_values or not obs.sample_times or len(sampled[0]) < 3:
        return None, None
    observed = dict(zip(obs.sample_times, obs.sample_values, strict=False))
    pairs = [(t, p, observed[t]) for t, p in zip(*sampled, strict=True) if t in observed and observed[t] > 0 and p > 0]
    if len(pairs) < 3:
        return None, None
    early = None
    if obs.tmax is not None:
        window = [p / o for t, p, o in pairs if t <= 2 * obs.tmax]
        if window:
            early = math.exp(sum(math.log(r) for r in window) / len(window))
    times = [t for t, _p, _o in pairs]
    auc_p, aumc_p = _moments(times, [p for _t, p, _o in pairs])
    auc_o, aumc_o = _moments(times, [o for _t, _p, o in pairs])
    vss = None
    if min(auc_p, auc_o) > 0:
        mrt_p, mrt_o = aumc_p / auc_p - obs.infusion_time / 2, aumc_o / auc_o - obs.infusion_time / 2
        if mrt_p > 0 and mrt_o > 0:
            vss = (mrt_p / auc_p) / (mrt_o / auc_o)
    return early, vss


def _metrics(studies: Sequence[StudyPK], *, report: AcceptanceReport | None,
             reported: frozenset[str] = frozenset()) -> dict[str, Any]:
    # per (study, quantity) pass/fail, so diagnostics can read whether each study's AUC/Cmax was in limits
    passed = {(v.comparison.study, v.comparison.quantity): v.passes for v in report.verdicts} if report else {}
    metrics: dict[str, Any] = {
        "studies": [
            {
                "study_id": s.study_id, "role": s.role, "group": s.group, "analyte": s.analyte,
                "predicted_auc": s.predicted_auc, "observed_auc": s.observed_auc,
                "predicted_cmax": s.predicted_cmax, "observed_cmax": s.observed_cmax,
                "predicted_tmax": s.predicted_tmax, "observed_tmax": s.observed_tmax,
                "predicted_thalf": s.predicted_thalf, "observed_thalf": s.observed_thalf,
                "early_ratio": s.early_ratio, "vss_ratio": s.vss_ratio, "gated": s.study_id not in reported,
                "auc_in_limits": passed.get((s.study_id, "AUC")),
                "cmax_in_limits": passed.get((s.study_id, "Cmax")),
            }
            for s in studies
        ],
    }
    for quantity, pred_attr, obs_attr in (("AUC", "predicted_auc", "observed_auc"), ("Cmax", "predicted_cmax", "observed_cmax")):
        pred = [getattr(s, pred_attr) for s in studies if getattr(s, obs_attr) is not None and getattr(s, pred_attr) is not None]
        obs = [getattr(s, obs_attr) for s in studies if getattr(s, obs_attr) is not None and getattr(s, pred_attr) is not None]
        if pred and obs:
            metrics[quantity] = {
                "n": len(pred),
                "gmfe": gmfe(pred, obs).value,
                "fraction_within_2fold": fraction_within_fold(pred, obs, 2.0).value,
            }
    if report is not None:
        metrics["tier"] = report.tier
        metrics["ruleset"] = report.ruleset
        if report.internal_target_pe is not None:
            metrics["internal_target_pe"] = report.internal_target_pe
        metrics["groups"] = [
            {"role": g.role, "group": g.group, "analyte": g.analyte, "quantity": g.quantity, "n": g.n,
             "fraction_within": g.fraction_within, "required_fraction": g.required_fraction, "passes": g.passes}
            for g in report.groups
        ]
    return metrics
