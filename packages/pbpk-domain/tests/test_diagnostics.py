from __future__ import annotations

import pytest

from pbpk_domain.campaign.map import STAGE_PLAN
from pbpk_domain.diagnostics import (
    FedSignals,
    FitSignals,
    StudyResidual,
    diag_ruleset_version,
    diagnose,
)


def cands(stage: str) -> tuple[str, ...]:
    return STAGE_PLAN[stage]["fit_candidates"]


def branches(stage: str) -> tuple[str, ...]:
    return STAGE_PLAN[stage]["branches"]


def _diag(stage: str, residuals, **kw):
    return diagnose(residuals, stage=stage, stage_candidates=cands(stage), stage_branches=branches(stage), **kw)


def iv(**kw) -> StudyResidual:
    return StudyResidual(study_id=kw.pop("study_id", "iv"), role="fitting", route="iv", **kw)


def po(**kw) -> StudyResidual:
    return StudyResidual(study_id=kw.pop("study_id", "po"), role="fitting", route="oral", **kw)


def test_ruleset_version_is_unverified() -> None:
    assert diag_ruleset_version() == "diag-rules@0.7-UNVERIFIED"


# --- individual rules ----------------------------------------------------------------------------


def test_clearance_offers_clearance_parameters_before_logp() -> None:
    d = _diag("S1", [iv(thalf_ratio=1.4, auc_ratio=1.4)])
    assert d.escalate is False
    assert d.permitted_actions == ("fit elim.hepatic.{enzyme}.clspec", "fit elim.hepatic.{enzyme}.kcat",
                                   "fit elim.hepatic.total.plasma_clearance", "fit transp.{name}.kcat", "fit elim.renal.gfr_fraction",
                                   "fit elim.renal.ts_clspec", "fit phys.logp")


def test_saturable_clearance_is_offered_its_catalytic_rates_before_logp() -> None:
    """diag-rules 0.4: a compound cleared by Michaelis-Menten metabolism or transport (rifampicin: AADAC, OATP1B1,
    P-gp) is offered its kcat fits; before 0.4 only first-order clspec, renal clearance and logP were offered."""
    d = _diag("S1", [iv(thalf_ratio=1.4, auc_ratio=1.9)], actions_tried=["fit elim.hepatic.{enzyme}.clspec"])
    assert d.permitted_actions[:3] == ("fit elim.hepatic.{enzyme}.kcat", "fit elim.hepatic.total.plasma_clearance", "fit transp.{name}.kcat")


def test_renally_cleared_compound_is_offered_renal_clearance_not_logp_first() -> None:
    """diag-rules 0.2: with hepatic clearance ruled out (the compound has none), the next offer is the renal
    clearance — not logP, which would distort distribution to hide a clearance error (seen on PK-Sim)."""
    tried = ["fit elim.hepatic.{enzyme}.clspec", "fit elim.hepatic.{enzyme}.kcat", "fit elim.hepatic.total.plasma_clearance", "fit transp.{name}.kcat"]
    d = _diag("S1", [iv(thalf_ratio=1.4, auc_ratio=1.9)], actions_tried=tried)
    assert d.permitted_actions[0] == "fit elim.renal.gfr_fraction"


def test_clearance_low_direction() -> None:
    d = _diag("S1", [iv(thalf_ratio=0.6, auc_ratio=0.6)])
    assert d.permitted_actions[0] == "fit elim.hepatic.{enzyme}.clspec"


def test_s3_slow_tablet_release_adjusts_weibull_t50_then_shape() -> None:
    """diag-rules 0.3: MS-01 §4 S3 in-vivo release adjustment."""
    d = _diag("S3", [po(cmax_ratio=0.5, tmax_ratio=1.8, auc_in_limits=True)])
    assert d.permitted_actions[:2] == ("fit form.{name}.weibull.t50", "fit form.{name}.weibull.shape")
    # the PK-Sim case: Cmax 0.797-fold, AUC in limits, sampled tmax 90 vs simulated 102 min (1.13-fold)
    d = _diag("S3", [po(cmax_ratio=0.797, tmax_ratio=1.13, auc_in_limits=True)])
    assert d.permitted_actions[0] == "fit form.{name}.weibull.t50"
    # a tmax clearly earlier than observed contradicts slow release: not offered
    assert "fit form.{name}.weibull.t50" not in _diag("S3", [po(cmax_ratio=0.7, tmax_ratio=0.6, auc_in_limits=True)]).permitted_actions


def test_distribution_branches_partition() -> None:
    d = _diag("S1", [iv(auc_in_limits=True, early_phase_off=True, vss_off=True)])
    assert d.permitted_actions == ("branch dist.partition_method", "fit phys.logp")


def test_permeability_limited_branches_permeability() -> None:
    d = _diag("S1", [iv(permeability_shape_off=True, vss_off=False)])
    assert d.permitted_actions == ("branch dist.permeability_method", "fit perm.cellular")


def test_absorption_fast() -> None:
    d = _diag("S2", [po(cmax_ratio=1.6, tmax_ratio=0.5)])
    assert d.permitted_actions == ("fit perm.intestinal",)


def test_absorption_slow() -> None:
    d = _diag("S2", [po(cmax_ratio=0.5, tmax_ratio=1.6, auc_in_limits=True)])
    assert d.permitted_actions == ("fit perm.intestinal", "fit phys.solubility.ref")


def test_saturable_elimination_switches_to_mm() -> None:
    lo = po(study_id="lo", dose_mg=10, observed_auc=100)   # norm 10
    hi = po(study_id="hi", dose_mg=100, observed_auc=2000)  # norm 20 -> increasing
    d = _diag("S2", [lo, hi])
    assert d.permitted_actions == ("switch elim.hepatic.{enzyme}.mm",)


def test_low_bioavailability_solubility_when_dose_dependent() -> None:
    lo = po(study_id="lo", dose_mg=10, observed_auc=200, auc_ratio=0.5)   # norm 20
    hi = po(study_id="hi", dose_mg=100, observed_auc=1000, auc_ratio=0.5)  # norm 10 -> decreasing
    d = _diag("S2", [lo, hi])
    assert d.permitted_actions == ("fit phys.solubility.ref",)


def test_low_bioavailability_firstpass_when_dose_independent() -> None:
    d = _diag("S2", [po(dose_mg=10, observed_auc=200, auc_ratio=0.5)])  # single dose -> no trend
    assert d.permitted_actions == ("fit perm.intestinal",)


def test_enterohepatic_recycling() -> None:
    d = _diag("S2", [po(secondary_peak=True)])
    assert d.permitted_actions == ("fit elim.ehc_fraction",)


def test_fed_solubility() -> None:
    d = _diag("S3", [po()], fed=FedSignals(auc_ratio_off=True, cmax_consistent=True))
    assert d.permitted_actions == ("fit food.fed_solubility_factor",)


def test_correlated_pair_fix_and_refit() -> None:
    d = _diag("S1", [iv(thalf_ratio=1.0, auc_ratio=1.0)], fit=FitSignals(correlated_pairs=(("phys.logp", "perm.cellular"),)))
    assert d.permitted_actions == ("fix_and_refit phys.logp|perm.cellular",)


def test_starts_disagree_switches_algorithm() -> None:
    d = _diag("S1", [iv()], fit=FitSignals(starts_agreement=0.3))
    assert d.permitted_actions == ("switch_algorithm DEoptim",)


# --- escalations ---------------------------------------------------------------------------------


def test_param_at_bound_escalates_with_name() -> None:
    d = _diag("S1", [iv(thalf_ratio=1.4, auc_ratio=1.4)], fit=FitSignals(at_bound=("phys.logp",)))
    assert d.escalate is True
    assert "phys.logp" in d.reason


def test_time_dependent_clearance_escalates() -> None:
    d = _diag("S2", [po(accumulation_off=True)])
    assert d.escalate is True
    assert "clearance" in d.reason.lower()


def test_fed_tmax_escalates() -> None:
    d = _diag("S3", [po()], fed=FedSignals(tmax_off=True))
    assert d.escalate is True


def test_exposure_fallback_fits_clearance_when_thalf_contradicts_auc() -> None:
    """diag-rules 0.5: AUC 2-fold high with t1/2 short (several parameters wrong at once, the refit case seen on
    PK-Sim) matches no specific rule; the fallback offers the clearance parameters, then logP."""
    d = _diag("S1", [iv(thalf_ratio=0.7, auc_ratio=2.0)])
    assert d.escalate is False
    assert "exposure_off" in d.evidence
    assert d.permitted_actions == ("fit elim.hepatic.{enzyme}.clspec", "fit elim.hepatic.{enzyme}.kcat",
                                   "fit elim.hepatic.total.plasma_clearance", "fit transp.{name}.kcat", "fit phys.logp")


@pytest.mark.parametrize("auc", [1.49, 0.68, 1.0])
def test_exposure_fallback_needs_more_than_one_and_a_half_fold(auc: float) -> None:
    d = _diag("S1", [iv(thalf_ratio=1.0, auc_ratio=auc)])
    assert "exposure_off" not in d.evidence
    assert d.escalate is True


def test_exposure_fallback_yields_to_a_specific_rule() -> None:
    # clearance_off matches: the clearance rule's own order (renal before logP) applies, not the fallback's
    d = _diag("S1", [iv(thalf_ratio=2.0, auc_ratio=2.0)])
    assert d.causes == ("Systemic clearance mis-specified",)
    # oral AUC low without dose trend: first-pass rule, not the fallback
    d = _diag("S2", [po(auc_ratio=0.4)])
    assert "Exposure off with no specific diagnosis (clearance first)" not in d.causes
    assert d.permitted_actions[0] == "fit perm.intestinal"


def test_exposure_fallback_escalates_once_its_actions_are_tried() -> None:
    tried = ["fit elim.hepatic.{enzyme}.clspec", "fit elim.hepatic.{enzyme}.kcat", "fit elim.hepatic.total.plasma_clearance", "fit transp.{name}.kcat",
             "fit phys.logp"]
    d = _diag("S1", [iv(thalf_ratio=0.7, auc_ratio=2.0)], actions_tried=tried)
    assert d.escalate is True
    assert "already been tried" in d.reason


def test_no_evidence_escalates() -> None:
    d = _diag("S1", [iv(thalf_ratio=1.0, auc_ratio=1.0)])
    assert d.escalate is True
    assert "no diagnostic rule matched" in d.reason


# --- action bookkeeping --------------------------------------------------------------------------


def test_tried_action_is_skipped() -> None:
    tried = ["fit elim.hepatic.{enzyme}.clspec", "fit elim.hepatic.{enzyme}.kcat", "fit elim.hepatic.total.plasma_clearance", "fit transp.{name}.kcat",
             "fit elim.renal.gfr_fraction", "fit elim.renal.ts_clspec"]
    d = _diag("S1", [iv(thalf_ratio=1.4, auc_ratio=1.4)], actions_tried=tried)
    assert d.permitted_actions == ("fit phys.logp",)


def test_all_actions_tried_escalates() -> None:
    tried = ["fit elim.hepatic.{enzyme}.clspec", "fit elim.hepatic.{enzyme}.kcat", "fit elim.hepatic.total.plasma_clearance", "fit transp.{name}.kcat",
             "fit elim.renal.gfr_fraction", "fit elim.renal.ts_clspec", "fit phys.logp"]
    d = _diag("S1", [iv(thalf_ratio=1.4, auc_ratio=1.4)], actions_tried=tried)
    assert d.escalate is True
    assert "already been tried" in d.reason


def test_escalation_takes_precedence_over_fit_rule() -> None:
    # clearance_off would offer a fit, but a parameter at its bound forces escalation
    d = _diag("S1", [iv(thalf_ratio=1.4, auc_ratio=1.4)], fit=FitSignals(at_bound=("elim.hepatic.CYP3A4.clspec",)))
    assert d.escalate is True
    assert d.permitted_actions == ()


# --- acceptance: >= 80% of the 20 cases agree on the ruleset's first action ----------------------

CASES = [
    ("S1", [iv(thalf_ratio=1.4, auc_ratio=1.4)], {}, "fit elim.hepatic.{enzyme}.clspec"),
    ("S1", [iv(thalf_ratio=0.6, auc_ratio=0.6)], {}, "fit elim.hepatic.{enzyme}.clspec"),
    ("S1", [iv(auc_in_limits=True, early_phase_off=True, vss_off=True)], {}, "branch dist.partition_method"),
    ("S1", [iv(permeability_shape_off=True, vss_off=False)], {}, "branch dist.permeability_method"),
    ("S2", [po(cmax_ratio=1.6, tmax_ratio=0.5)], {}, "fit perm.intestinal"),
    ("S2", [po(cmax_ratio=0.5, tmax_ratio=1.6, auc_in_limits=True)], {}, "fit perm.intestinal"),
    ("S2", [po(study_id="lo", dose_mg=10, observed_auc=100), po(study_id="hi", dose_mg=100, observed_auc=2000)], {},
     "switch elim.hepatic.{enzyme}.mm"),
    ("S2", [po(study_id="lo", dose_mg=10, observed_auc=200, auc_ratio=0.5),
            po(study_id="hi", dose_mg=100, observed_auc=1000, auc_ratio=0.5)], {}, "fit phys.solubility.ref"),
    ("S2", [po(dose_mg=10, observed_auc=200, auc_ratio=0.5)], {}, "fit perm.intestinal"),
    ("S2", [po(secondary_peak=True)], {}, "fit elim.ehc_fraction"),
    ("S3", [po()], {"fed": FedSignals(auc_ratio_off=True, cmax_consistent=True)}, "fit food.fed_solubility_factor"),
    ("S1", [iv()], {"fit": FitSignals(correlated_pairs=(("phys.logp", "perm.cellular"),))}, "fix_and_refit phys.logp|perm.cellular"),
    ("S1", [iv()], {"fit": FitSignals(starts_agreement=0.3)}, "switch_algorithm DEoptim"),
    ("S1", [iv(thalf_ratio=1.4, auc_ratio=1.4, study_id="a"), iv(study_id="b", thalf_ratio=1.0, auc_ratio=1.0)], {},
     "fit elim.hepatic.{enzyme}.clspec"),
    ("S2", [po(cmax_ratio=2.0, tmax_ratio=0.4)], {}, "fit perm.intestinal"),
    ("S2", [po(cmax_ratio=0.4, tmax_ratio=2.0, auc_in_limits=True)], {}, "fit perm.intestinal"),
    ("S1", [iv(thalf_ratio=1.4, auc_ratio=1.4)], {"actions_tried": ["fit elim.hepatic.{enzyme}.clspec", "fit elim.hepatic.{enzyme}.kcat",
                                                                "fit elim.hepatic.total.plasma_clearance", "fit transp.{name}.kcat"]},
     "fit elim.renal.gfr_fraction"),
    ("S3", [po()], {"fed": FedSignals(auc_ratio_off=True, cmax_consistent=True)}, "fit food.fed_solubility_factor"),
    ("S2", [po(study_id="lo", dose_mg=5, observed_auc=50), po(study_id="hi", dose_mg=50, observed_auc=1500)], {},
     "switch elim.hepatic.{enzyme}.mm"),
    ("S1", [iv(thalf_ratio=1.3, auc_ratio=1.3)], {}, "fit elim.hepatic.{enzyme}.clspec"),
]


@pytest.mark.parametrize("stage,residuals,kw,expected_first", CASES)
def test_first_action_matches_ruleset(stage, residuals, kw, expected_first) -> None:
    d = _diag(stage, residuals, **kw)
    assert d.permitted_actions and d.permitted_actions[0] == expected_first


@pytest.mark.req("T-14", "D7")
def test_case_agreement_at_least_80_percent() -> None:
    agree = 0
    for stage, residuals, kw, expected_first in CASES:
        d = _diag(stage, residuals, **kw)
        if d.permitted_actions and d.permitted_actions[0] == expected_first:
            agree += 1
    assert agree / len(CASES) >= 0.8


# --- SM: a model system's metabolites (MS-01 v1.3 §6.5, diag-rules 0.6) ---------------------------------------------


def _sm(residuals, **kw):
    # the caller diagnoses each metabolite's studies apart, with the stage's candidates for that metabolite (bare)
    bare = tuple(c.split("::", 1)[1] for c in cands("SM"))
    return diagnose(residuals, stage="SM", stage_candidates=bare, stage_branches=(), **kw)


def test_a_metabolite_eliminated_wrongly_is_offered_its_own_clearance_then_logp() -> None:
    d = _sm([po(thalf_ratio=1.5, auc_ratio=1.6)])
    assert d.permitted_actions == ("fit elim.hepatic.{enzyme}.clspec", "fit elim.hepatic.{enzyme}.kcat",
                                   "fit transp.{name}.kcat", "fit elim.renal.gfr_fraction", "fit phys.logp")


def test_a_metabolite_formed_in_the_wrong_amount_is_offered_its_formation_rate() -> None:
    # AUC 2-fold low with the terminal t1/2 right: elimination is fine, formation is not
    d = _sm([po(thalf_ratio=1.0, auc_ratio=0.5)])
    assert "formation_off" in d.evidence and d.permitted_actions == ("fit formation",)


def test_formation_is_judged_only_at_sm() -> None:
    d = _diag("S2", [po(thalf_ratio=1.0, auc_ratio=0.5)])
    assert "formation_off" not in d.evidence
    assert "fit formation" not in d.permitted_actions  # the fallback's formation is no S2 candidate


def test_a_metabolite_fit_at_its_bound_escalates() -> None:
    d = _sm([po(thalf_ratio=1.5, auc_ratio=1.6)], fit=FitSignals(at_bound=("Hydroxy::elim.hepatic.CYP3A4.kcat",)))
    assert d.escalate and "Hydroxy::elim.hepatic.CYP3A4.kcat" in d.reason


def test_a_total_hepatic_clearance_is_fitted_at_s1_and_where_s2_may_fit_elimination() -> None:
    """The owner's decision 2026-12-07 (T1): PK-Sim's Total Hepatic Clearance (one plasma clearance, no enzyme) is a
    clearance candidate at S1 and in S2's elimination switch; the clearance and exposure rules offer it."""
    from pbpk_domain.campaign.map import S2_ELIMINATION

    token = "elim.hepatic.total.plasma_clearance"
    assert token in STAGE_PLAN["S1"]["fit_candidates"] and token in S2_ELIMINATION
    assert f"fit {token}" in _diag("S1", [iv(thalf_ratio=1.4, auc_ratio=1.4)]).permitted_actions
    at_s2 = diagnose([po(thalf_ratio=1.6, auc_ratio=1.8)], stage="S2", stage_candidates=(*cands("S2"), *S2_ELIMINATION))
    assert f"fit {token}" in at_s2.permitted_actions
    assert f"fit {token}" not in _diag("S2", [po(thalf_ratio=1.6, auc_ratio=1.8)]).permitted_actions   # switch off
