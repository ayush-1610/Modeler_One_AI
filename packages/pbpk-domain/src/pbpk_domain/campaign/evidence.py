"""Evidence signals: a round's curves reduced to the named signals the mechanism catalog keys on (FS-12; design §6.3).

Each signal is defined once here, with its threshold in ``rulesets/evidence_signals.yaml`` (UNVERIFIED until an SME
signs). Every signal is computed whenever its data exists, and every `SignalId` appears in the output: where the data
is absent or too sparse (a terminal phase of two points, one dose level, no fed arm) the signal is
``observable=False`` with the reason, never a number from too few points. Nothing here runs the engine.

Conventions: a ratio is predicted / observed ("high" = the model is above the data); the shape signals read the
simulation at the observed sampling times (as `campaign/evaluate.py` does), so prediction and observation are
reduced from identical sampling. Times stay in the profiles' own unit; every time threshold is relative to the
observed tmax. The onset of an oral profile is taken from the dose at time 0 (concentration 0 before it).

Per study: ``auc_ratio``, ``cmax_ratio``, ``tmax_ratio``, ``thalf_ratio`` (from `StudyPK`), ``early_bias`` and
``late_bias`` (geometric-mean predicted/observed over the early window and the observed terminal phase), ``lag``
(observed onset later than predicted), ``secondary_peak`` (a second maximum in the observed profile; the reason says
whether the simulation shows it), ``accumulation_ratio`` (predicted/observed AUC last interval / first interval) and
``flip_flop`` (the terminal slope's sensitivity to absorption parameters, FS-17). Across studies, per analyte:
``dose_proportionality`` (observed minus predicted power-model exponent), ``fed_fasted_shift`` (observed over
predicted fed/fasted tmax ratio; the fed AUC misfit is the fed study's own ``auc_ratio``) and
``iv_oral_consistency`` (oral over IV geometric-mean AUC ratio).
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from functools import lru_cache
from importlib import resources
from itertools import pairwise
from typing import Any, Literal, get_args

import yaml
from pydantic import BaseModel, ConfigDict, model_validator

from pbpk_domain.campaign.evaluate import ObservedPK, SimulatedProfile, StudyPK, _at
from pbpk_domain.nca import nca

SignalId = Literal["auc_ratio", "cmax_ratio", "tmax_ratio", "thalf_ratio", "early_bias", "late_bias", "lag",
                   "secondary_peak", "dose_proportionality", "accumulation_ratio", "fed_fasted_shift",
                   "iv_oral_consistency", "flip_flop"]
Direction = Literal["low", "high", "present", "absent", "none"]


class Signal(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: SignalId
    study: str                       # the study id; across studies, the ids joined by "+"
    value: float | None
    observable: bool
    direction: Direction
    reason: str = ""

    @model_validator(mode="after")
    def _not_observable_has_no_number(self) -> Signal:
        if not self.observable and (self.value is not None or self.direction != "none" or not self.reason):
            raise ValueError(f"{self.id} ({self.study}): a signal that is not observable has no value, direction "
                             f"'none' and a reason")
        return self


class StudyDesign(BaseModel):
    """What a study's curves cannot tell: route, dose, food state and the dosing regimen (doses at 0, tau, 2 tau, ...)."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    route: Literal["iv", "oral", "other"] | None = None
    dose: float | None = None        # any unit, the same across the studies compared (only ratios are used)
    fed: bool | None = None          # None: read from the study's group ("fed" / "fasted")
    n_doses: int = 1
    tau: float | None = None         # dosing interval, in the profiles' time unit


@lru_cache(maxsize=1)
def load_evidence_ruleset() -> dict[str, Any]:
    text = resources.files("pbpk_domain.rulesets").joinpath("evidence_signals.yaml").read_text(encoding="utf-8")
    return yaml.safe_load(text)


def evidence_ruleset_version() -> str:
    r = load_evidence_ruleset()
    return f"{r['id']}@{r['version']}-{r['status']}"


def _thresholds(override: Mapping[str, float] | None) -> dict[str, float]:
    th = {k: float(v) for k, v in load_evidence_ruleset()["thresholds"].items()}
    unknown = sorted(set(override or {}) - set(th))
    if unknown:
        raise ValueError(f"unknown evidence thresholds: {unknown}")
    th.update({k: float(v) for k, v in (override or {}).items()})
    return th


def _off(sid: SignalId, study: str, reason: str) -> Signal:
    return Signal(id=sid, study=study, value=None, observable=False, direction="none", reason=reason)


def _ratio_signal(sid: SignalId, study: str, value: float, th: Mapping[str, float], reason: str = "") -> Signal:
    direction: Direction = "high" if value > th["ratio_high"] else "low" if value < th["ratio_low"] else "none"
    return Signal(id=sid, study=study, value=value, observable=True, direction=direction, reason=reason)


def _gmean(values: Sequence[float]) -> float:
    return math.exp(sum(math.log(v) for v in values) / len(values))


class _Curves:
    """One study's observed samples and the simulation read at those sampling times (positive pairs only)."""

    def __init__(self, sim: SimulatedProfile | None, obs: ObservedPK | None):
        self.problem = ""
        self.obs: list[tuple[float, float]] = []
        self.pred: dict[float, float] = {}
        self.samples: list[tuple[float, float]] = []   # every observed sample, with or without a simulation
        if obs is not None and obs.sample_times and obs.sample_values:
            if len(obs.sample_times) != len(obs.sample_values):
                self.problem = (f"{len(obs.sample_times)} observed sample times but {len(obs.sample_values)} "
                                f"values")
                return
            self.samples = sorted(zip(obs.sample_times, obs.sample_values, strict=True))
        if sim is None or len(sim.times) < 2:
            self.problem = "no simulated profile"
        elif obs is None or not obs.sample_times or not obs.sample_values:
            self.problem = "no observed concentration-time samples"
        else:
            self.obs = list(self.samples)
            at_t, at_c = _at(list(sim.times), list(sim.concentrations), [t for t, _ in self.obs])
            self.pred = dict(zip(at_t, at_c, strict=True))
            self.obs = [(t, c) for t, c in self.obs if t in self.pred]
            if not self.obs:
                self.problem = "no observed sample inside the simulated window"

    def positive(self) -> list[tuple[float, float]]:
        return [(t, c) for t, c in self.obs if c > 0]

    def tmax(self) -> float | None:
        pos = self.positive()
        return max(pos, key=lambda p: p[1])[0] if pos else None

    def terminal_points(self) -> int:
        """Declining observed points after Cmax, as the NCA counts them (a flat or rising last point is dropped),
        from every observed sample, whether or not a simulation covers it."""
        pos = [(t, c) for t, c in self.samples if c > 0]
        if not pos:
            return 0
        i_max = max(range(len(pos)), key=lambda i: pos[i][1])
        tail = pos[i_max + 1:]
        while len(tail) >= 2 and tail[-1][1] >= tail[-2][1]:
            tail.pop()
        return len(tail)

    def bias(self, window: Sequence[tuple[float, float]]) -> tuple[float | None, int]:
        ratios = [self.pred[t] / c for t, c in window if c > 0 and self.pred[t] > 0]
        return (_gmean(ratios) if ratios else None), len(ratios)


def _onset(points: Sequence[tuple[float, float]], fraction: float) -> float | None:
    """The first time the curve (dose at 0, concentration 0 before it) reaches `fraction` of its own Cmax."""
    pts = [(0.0, 0.0)] + [(t, c) for t, c in points if t > 0]
    cmax = max(c for _, c in pts)
    if cmax <= 0:
        return None
    level = fraction * cmax
    for (t0, c0), (t1, c1) in pairwise(pts):
        if c1 >= level:  # c0 < level here: the first pair starts at 0, and every earlier pair stayed below
            return t0 + (t1 - t0) * (level - c0) / (c1 - c0)
    return None


def _secondary_peak(points: Sequence[tuple[float, float]], th: Mapping[str, float]) -> float | None:
    """The largest qualifying secondary maximum as a fraction of Cmax, or None when there is none."""
    cs = [c for _, c in points]
    g = max(range(len(cs)), key=lambda i: cs[i])
    best: float | None = None
    for i in range(1, len(cs) - 1):
        if i == g or not (cs[i] > cs[i - 1] and cs[i] >= cs[i + 1]):
            continue
        between = cs[min(i, g) + 1:max(i, g)]
        trough = min(between) if between else min(cs[i - 1], cs[i + 1])
        fraction, rise = cs[i] / cs[g], (cs[i] - trough) / cs[i]
        if fraction >= th["secondary_peak_min_fraction"] and rise >= th["secondary_peak_min_rise"]:
            best = fraction if best is None else max(best, fraction)
    return best


def _interval_auc(points: Sequence[tuple[float, float]], lo: float, hi: float) -> tuple[float, int]:
    pts = [(t, c) for t, c in points if lo <= t <= hi]
    auc = sum((t1 - t0) * (c0 + c1) / 2 for (t0, c0), (t1, c1) in pairwise(pts))
    return auc, len(pts)


def _route(design: StudyDesign | None, obs: ObservedPK | None) -> str | None:
    if design is not None and design.route is not None:
        return design.route
    return "iv" if obs is not None and obs.infusion_time is not None else None


def _per_study(sid: str, pk: StudyPK | None, sim: SimulatedProfile | None, obs: ObservedPK | None,
               design: StudyDesign | None, sensitivity: float | None, th: Mapping[str, float]) -> list[Signal]:
    out: list[Signal] = []
    route = _route(design, obs)
    curves = _Curves(sim, obs)
    n_term_min = int(th["min_terminal_points"])

    # PK ratios (from the round's reduction, campaign/evaluate.py)
    pairs: list[tuple[SignalId, float | None, float | None, str]] = [
        ("auc_ratio", pk.predicted_auc if pk else None, pk.observed_auc if pk else None, "AUC"),
        ("cmax_ratio", pk.predicted_cmax if pk else None, pk.observed_cmax if pk else None, "Cmax"),
        ("tmax_ratio", pk.predicted_tmax if pk else None, pk.observed_tmax if pk else None, "tmax"),
    ]
    for name, pred, observed, label in pairs:
        if pk is None:
            out.append(_off(name, sid, "no PK reduction for this study"))
        elif observed is None or observed <= 0 or pred is None or pred <= 0:
            out.append(_off(name, sid, f"no {'observed' if observed is None or observed <= 0 else 'predicted'} {label}"))
        else:
            out.append(_ratio_signal(name, sid, pred / observed, th))

    # terminal t1/2: never from fewer observed terminal points than the threshold (Review focus 1)
    n_term = curves.terminal_points() if curves.samples else None
    sparse = (f"the observed terminal phase has {n_term} observed points after Cmax (needs >= {n_term_min})"
              if n_term is not None and n_term < n_term_min else "")
    positive_samples = [(t, c) for t, c in curves.samples if c > 0]
    terminal = nca([t for t, _ in positive_samples], [c for _, c in positive_samples],
                   terminal_min_points=n_term_min) if positive_samples and not sparse else None
    no_tail = terminal is not None and terminal.t_half is None
    obs_thalf = pk.observed_thalf if pk and pk.observed_thalf else (terminal.t_half if terminal else None)
    if pk is None:
        out.append(_off("thalf_ratio", sid, "no PK reduction for this study"))
    elif sparse:
        out.append(_off("thalf_ratio", sid, sparse))
    elif no_tail:
        out.append(_off("thalf_ratio", sid, "the observed samples show no declining terminal phase"))
    elif not obs_thalf:
        out.append(_off("thalf_ratio", sid, "no observed terminal t1/2"))
    elif not pk.predicted_thalf:
        out.append(_off("thalf_ratio", sid, "the simulated profile has no declining terminal phase"))
    else:
        src = "" if curves.samples else "observed t1/2 as reported (no samples to count its terminal points)"
        out.append(_ratio_signal("thalf_ratio", sid, pk.predicted_thalf / obs_thalf, th, src))

    # phase bias
    if curves.problem:
        out.append(_off("early_bias", sid, curves.problem))
        out.append(_off("late_bias", sid, curves.problem))
    else:
        tmax = curves.tmax()
        early = [(t, c) for t, c in curves.obs if tmax is not None and t <= th["early_window_tmax_multiple"] * tmax]
        value, n = curves.bias(early)
        if value is None or n < int(th["min_phase_points"]):
            out.append(_off("early_bias", sid, f"{n} positive observed points in the early window "
                                                f"(needs >= {int(th['min_phase_points'])})"))
        else:
            out.append(_ratio_signal("early_bias", sid, value, th))
        if sparse or terminal is None or terminal.t_terminal_first is None:
            out.append(_off("late_bias", sid, sparse or "no declining observed terminal phase"))
        else:
            used = [(t, c) for t, c in curves.positive() if t >= terminal.t_terminal_first]
            while len(used) >= 2 and used[-1][1] >= used[-2][1]:
                used.pop()  # the flat or rising last points the terminal regression left out (assay-limit artefacts)
            value, n = curves.bias(used)
            out.append(_ratio_signal("late_bias", sid, value, th) if value is not None
                       else _off("late_bias", sid, "no positive predicted concentration in the terminal phase"))

    # lag: oral only, from the onsets at identical sampling
    if route == "iv":
        out.append(_off("lag", sid, "IV study: no absorption phase"))
    elif route is None:
        out.append(_off("lag", sid, "route not given"))
    elif curves.problem:
        out.append(_off("lag", sid, curves.problem))
    else:
        tmax = curves.tmax()
        rising = [t for t, _ in curves.obs if tmax is not None and 0 < t < tmax]
        if tmax is None or len(rising) < int(th["min_phase_points"]):
            out.append(_off("lag", sid, f"{len(rising)} observed points before tmax "
                                        f"(needs >= {int(th['min_phase_points'])})"))
        else:
            t_obs = _onset(curves.obs, th["onset_fraction"])
            t_pred = _onset([(t, curves.pred[t]) for t, _ in curves.obs], th["onset_fraction"])
            if t_obs is None or t_pred is None:
                out.append(_off("lag", sid, "no onset in the observed or the predicted curve"))
            else:
                value = (t_obs - t_pred) / tmax
                out.append(Signal(id="lag", study=sid, value=value, observable=True,
                                  direction="present" if value > th["lag_fraction_of_tmax"] else "absent"))

    # secondary peak in the observed profile
    if curves.problem:
        out.append(_off("secondary_peak", sid, curves.problem))
    elif len(curves.positive()) < int(th["min_profile_points"]):
        out.append(_off("secondary_peak", sid, f"{len(curves.positive())} positive observed points "
                                               f"(needs >= {int(th['min_profile_points'])})"))
    else:
        found = _secondary_peak(curves.positive(), th)
        sim_found = _secondary_peak([(t, curves.pred[t]) for t, _ in curves.positive() if curves.pred[t] > 0], th)
        note = "the simulation shows one too" if sim_found is not None else "the simulation shows none"
        out.append(Signal(id="secondary_peak", study=sid, value=found if found is not None else 0.0, observable=True,
                          direction="present" if found is not None else "absent",
                          reason=note if found is not None else ""))

    # accumulation over multiple doses
    if design is None or design.n_doses < 2 or not design.tau:
        out.append(_off("accumulation_ratio", sid, "single-dose study (no multiple-dose design given)"))
    elif curves.problem:
        out.append(_off("accumulation_ratio", sid, curves.problem))
    else:
        tau, last = design.tau, (design.n_doses - 1) * design.tau
        pred_pts = [(t, curves.pred[t]) for t, _ in curves.obs]
        first_o, n1 = _interval_auc(curves.obs, 0.0, tau)
        last_o, n2 = _interval_auc(curves.obs, last, last + tau)
        first_p, _ = _interval_auc(pred_pts, 0.0, tau)
        last_p, _ = _interval_auc(pred_pts, last, last + tau)
        need = int(th["min_interval_points"])
        if min(n1, n2) < need:
            out.append(_off("accumulation_ratio", sid, f"{n1} observed points in the first interval and {n2} in the "
                                                       f"last (needs >= {need} in each)"))
        elif min(first_o, last_o, first_p, last_p) <= 0:
            out.append(_off("accumulation_ratio", sid, "a dosing interval with no positive AUC"))
        else:
            out.append(_ratio_signal("accumulation_ratio", sid, (last_p / first_p) / (last_o / first_o), th))

    # flip-flop: the terminal slope's sensitivity to absorption parameters (FS-17)
    if route == "iv":
        out.append(_off("flip_flop", sid, "IV study: no absorption phase"))
    elif sensitivity is None:
        out.append(_off("flip_flop", sid, "no terminal-slope sensitivity to absorption parameters for this study"))
    elif not math.isfinite(sensitivity):
        out.append(_off("flip_flop", sid, f"the terminal-slope sensitivity is not a finite number ({sensitivity})"))
    else:
        out.append(Signal(id="flip_flop", study=sid, value=abs(sensitivity), observable=True,
                          direction="present" if abs(sensitivity) >= th["flip_flop_sensitivity"] else "absent"))
    return out


def _fed(pk: StudyPK, design: StudyDesign | None) -> bool | None:
    if design is not None and design.fed is not None:
        return design.fed
    return {"fed": True, "fasted": False}.get(pk.group)


def _across(pks: Sequence[StudyPK], design: Mapping[str, StudyDesign], observed: Mapping[str, ObservedPK],
            th: Mapping[str, float]) -> list[Signal]:
    out: list[Signal] = []
    analytes = sorted({p.analyte for p in pks}) or [""]
    for analyte in analytes:
        group = [p for p in pks if p.analyte == analyte]
        prefix = f"{analyte}: " if analyte else ""

        def label(ps: Sequence[StudyPK]) -> str:
            return "+".join(sorted(p.study_id for p in ps))

        def single(p: StudyPK) -> bool:
            d = design.get(p.study_id)
            return d is None or d.n_doses < 2

        # dose proportionality, per route and food state
        dosed = [p for p in group if single(p) and design.get(p.study_id) and design[p.study_id].dose
                 and p.observed_auc and p.predicted_auc and design[p.study_id].dose > 0]
        if not dosed:
            out.append(_off("dose_proportionality", label(group), prefix + "no single-dose study with a dose and AUC"))
        buckets: dict[tuple[str | None, bool | None], list[StudyPK]] = {}
        for p in dosed:
            buckets.setdefault((_route(design.get(p.study_id), observed.get(p.study_id)), _fed(p, design.get(p.study_id))),
                               []).append(p)
        for ps in buckets.values():
            doses = sorted({design[p.study_id].dose for p in ps})
            if len(doses) < 2:
                out.append(_off("dose_proportionality", label(ps), f"{prefix}only one dose level ({doses[0]:g})"))
                continue
            xs = [math.log(design[p.study_id].dose) for p in ps]

            def slope(ys: Sequence[float], xs: Sequence[float] = xs) -> float:
                mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
                return sum((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True)) / sum((x - mx) ** 2 for x in xs)

            diff = slope([math.log(p.observed_auc) for p in ps]) - slope([math.log(p.predicted_auc) for p in ps])
            tol = th["dose_exponent_tolerance"]
            out.append(Signal(id="dose_proportionality", study=label(ps), value=diff, observable=True,
                              direction="high" if diff > tol else "low" if diff < -tol else "none"))

        # fed vs fasted tmax shift, observed over predicted; arms are paired by dose when the design gives one
        arms: dict[float | None, list[StudyPK]] = {}
        for p in group:
            if single(p) and _fed(p, design.get(p.study_id)) is not None:
                d = design.get(p.study_id)
                arms.setdefault(d.dose if d is not None else None, []).append(p)
        if not arms:
            out.append(_off("fed_fasted_shift", label(group), prefix + "no fed study and no fasted study"))
        for dose, ps in arms.items():
            fed = [p for p in ps if _fed(p, design.get(p.study_id)) is True]
            fasted = [p for p in ps if _fed(p, design.get(p.study_id)) is False]
            at = f" at dose {dose:g}" if dose is not None else ""
            if not fed or not fasted:
                out.append(_off("fed_fasted_shift", label(ps), prefix + ("no fed study" if not fed else "no fasted study")
                                + at))
            elif not all(p.observed_tmax and p.predicted_tmax for p in ps):
                out.append(_off("fed_fasted_shift", label(ps), prefix + "a fed or fasted study has no tmax"))
            else:
                obs_shift = _gmean([p.observed_tmax for p in fed]) / _gmean([p.observed_tmax for p in fasted])
                pred_shift = _gmean([p.predicted_tmax for p in fed]) / _gmean([p.predicted_tmax for p in fasted])
                out.append(_ratio_signal("fed_fasted_shift", label(ps), obs_shift / pred_shift, th))

        # IV vs oral: is the oral misfit beyond the IV one (absorption / first pass rather than disposition)?
        def auc_ratios(route: str, group: Sequence[StudyPK] = group) -> list[StudyPK]:
            return [p for p in group if single(p) and _fed(p, design.get(p.study_id)) is not True
                    and _route(design.get(p.study_id), observed.get(p.study_id)) == route
                    and p.observed_auc and p.predicted_auc]

        iv, po = auc_ratios("iv"), auc_ratios("oral")
        unrouted = [p for p in group if _route(design.get(p.study_id), observed.get(p.study_id)) is None]
        if not iv or not po:
            missing = "no IV study with AUC" if not iv else "no oral study with AUC"
            if unrouted:
                missing += f" (route not given for {label(unrouted)})"
            out.append(_off("iv_oral_consistency", label(iv + po or group), prefix + missing))
        else:
            value = (_gmean([p.predicted_auc / p.observed_auc for p in po])
                     / _gmean([p.predicted_auc / p.observed_auc for p in iv]))
            out.append(_ratio_signal("iv_oral_consistency", label(iv + po), value, th))
    return out


def evidence_signals(
    simulated: Mapping[str, SimulatedProfile],
    observed: Mapping[str, ObservedPK],
    *,
    studies: Sequence[StudyPK],
    absorption_sensitivity: Mapping[str, float] | None = None,
    thresholds: Mapping[str, float] | None = None,
    design: Mapping[str, StudyDesign] | None = None,
) -> tuple[Signal, ...]:
    """Every evidence signal for the round: per study, then across studies. A signal whose data is absent is in the
    output as not observable, with the reason. ``design`` (route, dose, food, regimen per study) unlocks the signals
    that the curves alone cannot give; without it those signals say what is missing."""
    th = _thresholds(thresholds)
    design = design or {}
    by_id: dict[str, StudyPK] = {}
    for p in studies:
        by_id.setdefault(p.study_id, p)
    ids = list(dict.fromkeys([p.study_id for p in studies] + list(simulated)))
    out: list[Signal] = []
    for sid in ids:
        out += _per_study(sid, by_id.get(sid), simulated.get(sid), observed.get(sid), design.get(sid),
                          (absorption_sensitivity or {}).get(sid), th)
    out += _across(list(by_id.values()), design, observed, th)
    missing = set(get_args(SignalId)) - {s.id for s in out}
    out += [_off(m, "", "no study in the round") for m in sorted(missing)]  # type: ignore[arg-type]
    return tuple(out)
