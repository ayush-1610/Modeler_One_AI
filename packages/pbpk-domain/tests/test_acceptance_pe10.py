"""FS-28: acceptance everywhere, |prediction error| < 10 % for AUC and Cmax of every comparison (owner, 2026-12-11).

9.9 % passes, 10.0 % fails, on fitting and validation alike, on top of the tier's fold limit (the stricter wins).
A MAP signed before the rule keeps the criteria it recorded. VBE: the 90 % CI of the GMR within 80.00-125.00 %.
"""

from pathlib import Path

import pytest

from pbpk_domain.acceptance import Comparison, evaluate, load_acceptance_ruleset
from pbpk_domain.bioequivalence import STANDARD_LIMITS, BioequivalenceResult
from pbpk_domain.campaign.map import MapDocument
from pbpk_domain.m15 import Rating

from .test_map import _map

FIXTURES = Path(__file__).parent / "fixtures"


def _one(role: str, quantity: str, predicted: float, observed: float = 100.0, tier: Rating = Rating.LOW):
    report = evaluate([Comparison("S", quantity, predicted, observed, role)], tier)  # type: ignore[arg-type]
    (verdict,) = report.verdicts
    return report, verdict


@pytest.mark.req("FS-28")
@pytest.mark.parametrize("role", ["fitting", "validation"])
@pytest.mark.parametrize("quantity", ["AUC", "Cmax"])
@pytest.mark.parametrize("tier", [Rating.LOW, Rating.MEDIUM, Rating.HIGH])
def test_every_role_passes_at_9_9_and_fails_at_10_0_percent(role, quantity, tier):
    for predicted, observed in ((109.9, 100.0), (90.1, 100.0), (1.099, 1.0)):
        report, verdict = _one(role, quantity, predicted, observed, tier)
        assert verdict.passes and report.passes, (predicted, observed)
    for predicted, observed in ((110.0, 100.0), (90.0, 100.0), (1.1, 1.0), (0.9, 1.0), (120.0, 100.0)):
        report, verdict = _one(role, quantity, predicted, observed, tier)
        assert not verdict.passes and not report.passes, (predicted, observed)
    assert "|PE| < 10 %" in verdict.limit


@pytest.mark.req("FS-28")
def test_a_ratio_inside_the_tier_fold_limit_but_at_12_percent_fails():
    for tier in (Rating.LOW, Rating.MEDIUM, Rating.HIGH):      # 1.12 lies inside 1.25-, 1.5- and 2-fold
        for role in ("fitting", "validation"):
            report, verdict = _one(role, "AUC", 112.0, tier=tier)
            assert not verdict.passes and not report.passes
            assert verdict.limit.endswith("and |PE| < 10 %")


@pytest.mark.req("FS-28")
def test_every_auc_and_cmax_comparison_must_pass_not_a_fraction_of_them():
    # medium allows 20 % of studies outside its fold limit; the |PE| rule allows none ("every simulation")
    comparisons = [Comparison(f"S{i}", "AUC", 105.0 if i else 112.0, 100.0, "validation") for i in range(5)]
    report = evaluate(comparisons, Rating.MEDIUM)
    (group,) = report.groups
    assert group.fraction_within == pytest.approx(0.8) and group.required_fraction == 1.0
    assert not report.passes


@pytest.mark.req("FS-28")
def test_ddi_ratios_keep_the_tier_rule():
    report = evaluate([Comparison("itraconazole", "AUCR", 8.5, 5.0, "validation")], Rating.MEDIUM)
    assert report.verdicts[0].passes and report.groups[0].required_fraction == 0.8


@pytest.mark.req("FS-28")
def test_the_report_lists_pe_per_comparison_with_role_and_group():
    comparisons = [Comparison("fit", "AUC", 105.0, 100.0, "fitting"),
                   Comparison("ext-fed", "Cmax", 88.0, 100.0, "validation", group="fed")]
    report = evaluate(comparisons, Rating.HIGH)
    rows = report.prediction_errors()
    assert [(r["study"], r["quantity"], r["role"], r["group"]) for r in rows] == [
        ("fit", "AUC", "fitting", ""), ("ext-fed", "Cmax", "validation", "fed")]
    assert [round(r["abs_prediction_error_pct"], 6) for r in rows] == [5.0, 12.0]
    assert [r["passes"] for r in rows] == [True, False]
    assert report.prediction_error == {"max_abs_pct": 10.0, "strict": True, "parameters": ["AUC", "Cmax"],
                                       "roles": "all", "min_fraction_within": 1.0, "source": "owner_decision_2026_12_11"}
    assert not report.passes   # a failing validation never hides behind a passing fit


@pytest.mark.req("FS-28")
def test_the_ruleset_records_the_rule_unverified_with_its_version_bumped():
    ruleset = load_acceptance_ruleset()
    assert ruleset["status"] == "UNVERIFIED" and ruleset["version"] == "2026.3-draft"
    assert "owner_decision_2026_12_11" in ruleset["sources"]
    for tier in ruleset["tiers"].values():
        assert tier["prediction_error"]["max_abs_pct"] == 10 and tier["prediction_error"]["strict"] is True


@pytest.mark.req("FS-28")
@pytest.mark.parametrize("name", ["map_signed_on_main_no_fit.json", "map_signed_on_main_with_fit.json"])
def test_a_map_signed_before_the_rule_keeps_its_recorded_criteria(name):
    signed = MapDocument.model_validate_json((FIXTURES / name).read_text(encoding="utf-8"))
    assert signed.signature is not None and signed.content_sha256() == signed.signature.content_sha256
    assert "prediction_error" not in signed.acceptance.criteria
    at_12 = [Comparison("ext", "AUC", 112.0, 100.0, "validation")]
    recorded = evaluate(at_12, signed.model_risk, signed.acceptance.as_ruleset())
    assert recorded.passes and recorded.prediction_error is None          # judged as it was signed
    assert not evaluate(at_12, signed.model_risk).passes                    # today's ruleset applies the rule


@pytest.mark.req("FS-28")
def test_a_new_map_records_the_rule():
    criteria = _map().acceptance.criteria
    assert criteria["prediction_error"]["max_abs_pct"] == 10
    at_12 = [Comparison("ext", "AUC", 112.0, 100.0, "validation")]
    assert not evaluate(at_12, _map().model_risk, _map().acceptance.as_ruleset()).passes


@pytest.mark.req("FS-28")
def test_vbe_judges_the_90_percent_ci_within_80_00_to_125_00():
    assert STANDARD_LIMITS == (0.80, 1.25)

    def be(lo: float, hi: float) -> BioequivalenceResult:
        return BioequivalenceResult(geometric_mean_ratio=1.0, ci_lower=lo, ci_upper=hi, n=24, confidence=0.90,
                                    limits=STANDARD_LIMITS)

    assert not be(0.799, 1.10).passes
    assert be(0.800, 1.249).passes
    assert be(0.8000, 1.2500).passes            # the limits themselves are inside 80.00-125.00 %
    assert not be(0.85, 1.2501).passes


@pytest.mark.req("FS-28")
def test_a_round_s_metrics_carry_each_comparison_s_pe_with_role():
    from pbpk_domain.campaign.evaluate import ObservedPK, SimulatedProfile, assess_round

    times, concs = [0.0, 1.0, 2.0, 4.0], [0.0, 10.0, 6.0, 2.0]
    simulated = [SimulatedProfile("fit", "fitting", times, concs), SimulatedProfile("ext", "validation", times, concs)]
    observed = {"fit": ObservedPK(cmax=10.5), "ext": ObservedPK(cmax=11.2)}   # PE -4.8 % and -10.7 %
    round_ = assess_round(simulated, observed, model_risk=Rating.MEDIUM)
    rows = {(r["study"], r["role"]): r for r in round_.metrics["comparisons"]}
    assert rows[("fit", "fitting")]["passes"] and not rows[("ext", "validation")]["passes"]
    assert rows[("ext", "validation")]["abs_prediction_error_pct"] == pytest.approx(100 * (1 - 10 / 11.2))
    assert round_.metrics["prediction_error"]["max_abs_pct"] == 10 and not round_.gate_passed


@pytest.mark.req("FS-28")
def test_the_default_internal_target_is_not_named_twice_and_a_malformed_rule_is_refused():
    report = evaluate([Comparison("fit", "AUC", 105.0, 100.0, "fitting")], Rating.MEDIUM, internal_target_pe=10)
    assert report.verdicts[0].limit == "0.67-1.5-fold and |PE| < 10 %" and report.verdicts[0].passes
    stricter = evaluate([Comparison("fit", "AUC", 107.0, 100.0, "fitting")], Rating.MEDIUM, internal_target_pe=5)
    assert stricter.verdicts[0].limit == "0.67-1.5-fold and |PE| ≤ 5 % and |PE| < 10 %" and not stricter.passes
    ruleset = load_acceptance_ruleset()
    broken = {**ruleset, "tiers": {"low": {**ruleset["tiers"]["low"], "prediction_error": {"max_abs_pct": 10}}}}
    with pytest.raises(ValueError, match="must name its parameters"):
        evaluate([Comparison("S", "AUC", 1.0, 1.0, "fitting")], Rating.LOW, broken)
    validation_only = {**ruleset, "tiers": {"low": {**ruleset["tiers"]["low"], "prediction_error": {
        **ruleset["tiers"]["low"]["prediction_error"], "roles": "validation"}}}}
    report = evaluate([Comparison("f", "AUC", 1.12, 1.0, "fitting"), Comparison("v", "AUC", 1.12, 1.0, "validation")],
                      Rating.LOW, validation_only)
    assert [v.passes for v in report.verdicts] == [True, False]
