"""Evidence signals (FS-12; fitting-strategist design §6.3): every signal computed, or recorded as not observable."""

from __future__ import annotations

import math
from typing import get_args

import pytest
from pydantic import ValidationError

from pbpk_domain.campaign.evaluate import ObservedPK, SimulatedProfile, StudyPK
from pbpk_domain.campaign.evidence import (
    Signal,
    SignalId,
    StudyDesign,
    evidence_ruleset_version,
    evidence_signals,
    load_evidence_ruleset,
)

pytestmark = pytest.mark.req("FS-12")

TIMES = (0.0, 0.25, 0.5, 1.0, 1.5, 2.0, 3.0, 4.0, 6.0, 8.0, 12.0, 24.0)


def oral(t: float, *, ka: float = 1.5, ke: float = 0.3, scale: float = 10.0) -> float:
    """A one-compartment oral profile (synthetic; a software fixture, not a simulation result)."""
    return scale * ka / (ka - ke) * (math.exp(-ke * t) - math.exp(-ka * t)) if t > 0 else 0.0


def profile(study: str, f, times=TIMES, *, group: str = "") -> SimulatedProfile:
    return SimulatedProfile(study_id=study, role="fitting", times=times, concentrations=tuple(f(t) for t in times),
                            group=group)


def observed(times, f, **kw) -> ObservedPK:
    return ObservedPK(sample_times=tuple(times), sample_values=tuple(f(t) for t in times), **kw)


def pk(study: str, *, group: str = "", pred_tmax: float = 1.0, obs_tmax: float = 1.0, pred_thalf: float | None = 2.3,
       obs_thalf: float | None = 2.3, pred_auc: float = 50.0, obs_auc: float = 50.0) -> StudyPK:
    return StudyPK(study_id=study, role="fitting", group=group, predicted_auc=pred_auc, predicted_cmax=7.0,
                   predicted_tmax=pred_tmax, predicted_thalf=pred_thalf, observed_auc=obs_auc, observed_cmax=7.0,
                   observed_tmax=obs_tmax, observed_thalf=obs_thalf)


def one(signals, sid: str, study: str | None = None) -> Signal:
    found = [s for s in signals if s.id == sid and (study is None or s.study == study)]
    assert len(found) == 1, (sid, study, found)
    return found[0]


def test_metformin_like_tail_flags_flip_flop():
    # the simulated tail falls 3.4-fold slower than the observed one; the terminal slope moves with absorption
    sim = {"po": profile("po", oral)}
    obs = {"po": observed(TIMES[1:], oral)}
    studies = [pk("po", pred_thalf=3.4 * 2.3, obs_thalf=2.3)]
    signals = evidence_signals(sim, obs, studies=studies, absorption_sensitivity={"po": 0.8},
                               design={"po": StudyDesign(route="oral", dose=500.0)})
    thalf = one(signals, "thalf_ratio", "po")
    assert thalf.observable and thalf.direction == "high" and thalf.value == pytest.approx(3.4)
    flip = one(signals, "flip_flop", "po")
    assert flip.observable and flip.direction == "present" and flip.value == pytest.approx(0.8)

    # no sensitivity from the fit loop: flip-flop cannot be judged, and says so
    without = one(evidence_signals(sim, obs, studies=studies), "flip_flop", "po")
    assert not without.observable and without.value is None and "sensitivity" in without.reason


def test_secondary_peak_detected():
    def double(t: float) -> float:
        return oral(t) + (oral(t - 6.0, scale=6.0) if t > 6.0 else 0.0)

    times = (0.25, 0.5, 1.0, 1.5, 2.0, 3.0, 4.0, 6.0, 7.0, 8.0, 10.0, 12.0, 24.0)
    signals = evidence_signals({"po": profile("po", oral, times)}, {"po": observed(times, double)},
                               studies=[pk("po")])
    peak = one(signals, "secondary_peak", "po")
    assert peak.observable and peak.direction == "present" and peak.value is not None and peak.value >= 0.1

    single = one(evidence_signals({"po": profile("po", oral, times)}, {"po": observed(times, oral)},
                                  studies=[pk("po")]), "secondary_peak", "po")
    assert single.observable and single.direction == "absent"


def test_sparse_terminal_phase_not_observable():
    # Review focus 1: only two samples after Cmax -> no t1/2 from two points, whatever the report says
    times = (0.5, 1.0, 1.5, 6.0, 12.0)
    signals = evidence_signals({"po": profile("po", oral)}, {"po": observed(times, oral)},
                               studies=[pk("po", pred_thalf=2.3, obs_thalf=4.0)])
    for sid in ("thalf_ratio", "late_bias"):
        s = one(signals, sid, "po")
        assert not s.observable and s.value is None and s.direction == "none"
        assert "2 observed points" in s.reason and "terminal" in s.reason
    # every signal is present in the output, observable or not (no signal "never set")
    assert {s.id for s in signals} == set(get_args(SignalId))
    assert all(s.observable or s.reason for s in signals)


def test_single_dose_level_dose_proportionality_not_observable():
    sim = {"a": profile("a", oral), "b": profile("b", oral)}
    obs = {"a": observed(TIMES[1:], oral), "b": observed(TIMES[1:], oral)}
    studies = [pk("a"), pk("b")]
    same = {"a": StudyDesign(route="oral", dose=500.0), "b": StudyDesign(route="oral", dose=500.0)}
    s = one(evidence_signals(sim, obs, studies=studies, design=same), "dose_proportionality")
    assert not s.observable and s.value is None and "one dose level" in s.reason

    # two dose levels: observed AUC rises more than proportionally, the model's proportionally -> high
    two = {"a": StudyDesign(route="oral", dose=500.0), "b": StudyDesign(route="oral", dose=1000.0)}
    studies = [pk("a", pred_auc=50.0, obs_auc=50.0), pk("b", pred_auc=100.0, obs_auc=150.0)]
    s = one(evidence_signals(sim, obs, studies=studies, design=two), "dose_proportionality")
    assert s.observable and s.direction == "high" and s.value == pytest.approx(math.log(3) / math.log(2) - 1.0)


def test_fed_fasted_shift():
    sim = {"fasted": profile("fasted", oral, group="fasted"), "fed": profile("fed", oral, group="fed")}
    obs = {"fasted": observed(TIMES[1:], oral), "fed": observed(TIMES[1:], oral)}
    # the fed arm's observed tmax is 2 h later than fasted; the model shows no shift
    studies = [pk("fasted", group="fasted", pred_tmax=1.0, obs_tmax=1.0),
               pk("fed", group="fed", pred_tmax=1.0, obs_tmax=3.0)]
    s = one(evidence_signals(sim, obs, studies=studies), "fed_fasted_shift")
    assert s.observable and s.direction == "high" and s.value == pytest.approx(3.0)
    assert s.study == "fasted+fed"

    none = one(evidence_signals({"fasted": sim["fasted"]}, {"fasted": obs["fasted"]}, studies=studies[:1]),
               "fed_fasted_shift")
    assert not none.observable and "fed" in none.reason


def test_thresholds_from_ruleset_unverified():
    ruleset = load_evidence_ruleset()
    assert ruleset["status"] == "UNVERIFIED"
    assert ruleset["version"] == "0.1"
    assert evidence_ruleset_version() == "evidence-signals@0.1-UNVERIFIED"
    th = ruleset["thresholds"]
    for key in ("ratio_high", "ratio_low", "min_terminal_points", "flip_flop_sensitivity",
                "secondary_peak_min_fraction", "secondary_peak_min_rise", "dose_exponent_tolerance",
                "lag_fraction_of_tmax", "onset_fraction", "min_phase_points", "min_interval_points"):
        assert key in th, key
        assert key in ruleset["notes"], f"{key}: every threshold states its basis"
    # a caller's threshold overrides the file's (here: flip-flop needs a larger sensitivity)
    sim = {"po": profile("po", oral)}
    obs = {"po": observed(TIMES[1:], oral)}
    s = one(evidence_signals(sim, obs, studies=[pk("po")], absorption_sensitivity={"po": 0.8},
                             thresholds={"flip_flop_sensitivity": 0.9}), "flip_flop", "po")
    assert s.observable and s.direction == "absent"
    with pytest.raises(ValueError):
        evidence_signals(sim, obs, studies=[pk("po")], thresholds={"no_such_threshold": 1.0})


def test_iv_study_has_no_absorption_signals_and_iv_oral_consistency():
    sim = {"iv": profile("iv", lambda t: 10.0 * math.exp(-0.3 * t)), "po": profile("po", oral)}
    obs = {"iv": observed(TIMES[1:], lambda t: 10.0 * math.exp(-0.3 * t)), "po": observed(TIMES[1:], oral)}
    studies = [pk("iv", pred_auc=33.0, obs_auc=33.0), pk("po", pred_auc=25.0, obs_auc=50.0)]
    design = {"iv": StudyDesign(route="iv", dose=100.0), "po": StudyDesign(route="oral", dose=500.0)}
    signals = evidence_signals(sim, obs, studies=studies, design=design, absorption_sensitivity={"iv": 0.9})
    for sid in ("lag", "flip_flop"):
        s = one(signals, sid, "iv")
        assert not s.observable and "IV" in s.reason
    s = one(signals, "iv_oral_consistency")
    assert s.observable and s.direction == "low" and s.value == pytest.approx(0.5)


def test_lag_and_phase_bias():
    lagged = lambda t: oral(t - 1.5) if t > 1.5 else 0.0
    times = (0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 3.0, 4.0, 6.0, 8.0, 12.0, 24.0)
    signals = evidence_signals({"po": profile("po", oral, times)}, {"po": observed(times, lagged)},
                               studies=[pk("po", obs_tmax=3.0)], design={"po": StudyDesign(route="oral", dose=1.0)})
    assert one(signals, "lag", "po").direction == "present"
    assert one(signals, "late_bias", "po").direction == "low"   # the model's tail runs below the delayed data
    same = evidence_signals({"po": profile("po", oral, times)}, {"po": observed(times, oral)},
                            studies=[pk("po")], design={"po": StudyDesign(route="oral", dose=1.0)})
    assert one(same, "lag", "po").direction == "absent"
    assert one(same, "early_bias", "po").direction == "none"
    assert one(same, "early_bias", "po").value == pytest.approx(1.0)


def test_accumulation_ratio():
    tau, n = 12.0, 3

    def md(f):
        return lambda t: sum(f(t - k * tau) for k in range(n) if t - k * tau > 0)

    times = tuple(sorted({k * tau + dt for k in range(n) for dt in (0.5, 1.0, 2.0, 4.0, 8.0, 12.0)}))
    slow = lambda t: oral(t, ke=0.1)  # the observed drug accumulates more
    signals = evidence_signals({"md": profile("md", md(oral), times)}, {"md": observed(times, md(slow))},
                               studies=[pk("md")], design={"md": StudyDesign(route="oral", dose=1.0, n_doses=n, tau=tau)})
    s = one(signals, "accumulation_ratio", "md")
    assert s.observable and s.direction == "low" and s.value is not None and s.value < 0.8
    single = one(evidence_signals({"md": profile("md", oral)}, {"md": observed(TIMES[1:], oral)}, studies=[pk("md")]),
                 "accumulation_ratio", "md")
    assert not single.observable and "single" in single.reason


def test_signal_is_frozen():
    s = Signal(id="lag", study="x", value=None, observable=False, direction="none", reason="r")
    with pytest.raises(ValidationError):
        s.value = 1.0  # type: ignore[misc]


def test_sparse_terminal_counted_without_a_simulation():
    # review fix: the terminal points are counted on the observed samples even when no simulation is given
    times = (0.5, 1.0, 1.5, 6.0, 12.0)
    signals = evidence_signals({}, {"po": observed(times, oral)}, studies=[pk("po", obs_thalf=4.0)])
    s = one(signals, "thalf_ratio", "po")
    assert not s.observable and "2 observed points" in s.reason


def test_reported_thalf_refused_when_samples_show_no_terminal_decline():
    times = (0.5, 1.0, 2.0, 4.0, 6.0, 8.0)
    values = dict(zip(times, (1.0, 5.0, 4.0, 4.2, 4.1, 4.15), strict=True))
    obs = {"po": ObservedPK(sample_times=times, sample_values=tuple(values[t] for t in times))}
    s = one(evidence_signals({"po": profile("po", oral)}, obs, studies=[pk("po", obs_thalf=3.0)]), "thalf_ratio", "po")
    assert not s.observable


def test_late_bias_leaves_out_a_flat_assay_limit_tail():
    times = (0.5, 1.0, 1.5, 2.0, 3.0, 4.0, 6.0, 8.0, 12.0, 16.0, 24.0)
    floor = lambda t: max(oral(t), oral(8.0))  # observed tail stuck at the assay limit from 8 h on
    signals = evidence_signals({"po": profile("po", oral, times)}, {"po": observed(times, floor)}, studies=[pk("po")])
    late = one(signals, "late_bias", "po")
    assert late.observable and late.direction == "none"


def test_bad_inputs_are_not_observable():
    bad = {"po": ObservedPK(sample_times=(1.0, 2.0, 3.0), sample_values=(1.0, 2.0))}
    s = one(evidence_signals({"po": profile("po", oral)}, bad, studies=[pk("po")]), "early_bias", "po")
    assert not s.observable and "3 observed sample times but 2 values" in s.reason
    s = one(evidence_signals({"po": profile("po", oral)}, {}, studies=[pk("po")],
                             absorption_sensitivity={"po": float("nan")}), "flip_flop", "po")
    assert not s.observable


def test_fed_fasted_arms_paired_by_dose():
    studies = [pk("a", group="fasted", obs_tmax=1.0), pk("b", group="fed", obs_tmax=3.0)]
    design = {"a": StudyDesign(route="oral", dose=500.0), "b": StudyDesign(route="oral", dose=1000.0)}
    signals = evidence_signals({}, {}, studies=studies, design=design)
    shifts = [s for s in signals if s.id == "fed_fasted_shift"]
    assert shifts and not any(s.observable for s in shifts)
