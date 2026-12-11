# FS-28: protected-file changes awaiting the owner's approval

Branch `fs/28-acceptance-pe10`, commit `7785489`. Locked-file hashes are **not** refreshed; after approval:
`UPDATE_LOCKED=1 uv run pytest tests/architecture/test_locked_files.py`, then merge into `main`.
Tests: `packages/pbpk-domain/tests/test_acceptance_pe10.py` (`req("FS-28")`, 23 passed). Full `pytest`: 5119 passed,
2 failed, both from the unrefreshed hashes (`test_locked_files_are_unchanged`, `test_qualify_deploy` IQ-02).

## 1. `packages/pbpk-domain/src/pbpk_domain/rulesets/pbpk_acceptance_criteria.yaml`
- **Now:** version 2026.2-draft. Each tier has a fold limit on AUC and Cmax (high 1.25, medium 1.5, low 2) and a
  minimum share of studies within it (1.0, 0.8, 0.8).
- **After:** version 2026.3-draft, still `UNVERIFIED`. Every tier adds
  `prediction_error: {max_abs_pct: 10, strict: true, parameters: [AUC, Cmax], roles: all, min_fraction_within: 1.0,
  source: owner_decision_2026_12_11}`. The new source cites the owner's decision of 2026-12-11. It cites the FDA 1997
  IVIVC guidance only as precedent, marked [VERIFY]: fda.gov was not reachable, so the wording is taken from
  `docs/sme/2026-12-review-pack-p1.md` ref. 10.
- **Effect:** an AUC or Cmax comparison at |PE| ≥ 10 % fails at every tier and in every role (fitting and
  validation, every group and analyte), even inside the fold limit. Every such comparison must pass, so the tier's
  80 % allowance no longer applies to AUC and Cmax. DDI ratios keep the tier rule.
- **Why better:** the MAP records the owner's standard as written, and validation is held to the same bar as
  fitting.
- **Test:** `test_the_ruleset_records_the_rule_unverified_with_its_version_bumped`,
  `test_every_auc_and_cmax_comparison_must_pass_not_a_fraction_of_them`, `test_ddi_ratios_keep_the_tier_rule`.

## 2. `packages/pbpk-domain/src/pbpk_domain/acceptance.py`
- **Now:** |PE| is checked only through an optional MAP internal target, on fitting comparisons, as "≤ t".
  Validation is judged by the tier alone.
- **After:** the tier's `prediction_error` rule applies to every role, strictly ("<", with a 1e-12 relative guard
  so that 0.9/1.0 and 1.1/1.0 fail), and the stricter of the rule and the fold limit decides. `AcceptanceReport`
  gains `prediction_error` (the recorded rule) and `prediction_errors()` (each comparison's |PE| with role, group,
  analyte, limit and verdict). A rule without `parameters` or `max_abs_pct` is refused. The internal target is named
  in a verdict's limit only when it is stricter than the rule.
- **Effect:** a failing validation can no longer hide behind a passing fit. Criteria recorded without the rule
  (MAPs signed before 2026.3-draft) are judged exactly as before (D-35).
- **Why better:** the owner's rule is applied the same way to every comparison, and signed MAPs keep their
  criteria.
- **Test:** `test_every_role_passes_at_9_9_and_fails_at_10_0_percent` (fitting and validation × AUC and Cmax ×
  low, medium and high), `test_a_ratio_inside_the_tier_fold_limit_but_at_12_percent_fails`,
  `test_the_report_lists_pe_per_comparison_with_role_and_group`,
  `test_a_map_signed_before_the_rule_keeps_its_recorded_criteria`,
  `test_the_default_internal_target_is_not_named_twice_and_a_malformed_rule_is_refused`.

## 3. `packages/pbpk-domain/src/pbpk_domain/campaign/map.py`
- **Now:** `MS01_VERSION = "1.4 (SJ, feedback cycles, metabolite stage SM, GFR-fraction ceiling UNVERIFIED)"`.
- **After:** `"1.4.1 (SJ, feedback cycles, metabolite stage SM, GFR-fraction ceiling, |PE| < 10 % on every
  comparison UNVERIFIED)"`. No other change. The rule reaches new MAPs through `MapAcceptance.criteria`, which
  copies the tier from the ruleset.
- **Effect:** new MAPs name the standard version that includes the rule, and their content hash changes. Signed
  MAPs keep their stored text and hashes.
- **Why better:** the MAP states which version of the standard judged it.
- **Test:** `test_a_new_map_records_the_rule`, `test_a_map_signed_before_the_rule_keeps_its_recorded_criteria`
  (both signed fixtures still verify), and the pinned new-MAP hash in `test_map.py` (updated, with a comment).

## 4. `docs/PBPK_MODELING_WORKFLOW.md` (MS-01)
- **Now:** §8 allows a stricter |PE| target "for internal groups" only. There is no v1.4.1 note.
- **After:** a v1.4.1 version note, and a §8 paragraph stating that the AUC and Cmax of every comparison pass only
  at |PE| < 10 % (9.9 % passes, 10.0 % fails). The stricter of this and the fold limit wins, and every such
  comparison must pass. On development data the rule is met by fitting. A validation miss is never closed by
  fitting the validation data: the model is revisited on development data and mechanism and predicted again, with
  every attempt recorded, and a miss that cannot be closed stops for a decision. A MAP signed before keeps its
  criteria. VBE keeps its own rule: the 90 % CI of the GMR within 80.00–125.00 %.
- **Effect:** documentation only; it matches the code.
- **Why better:** what a regulator reads in the MAP matches what the machine ran.
- **Test:** none (text). The VBE rule it restates is proved by
  `test_vbe_judges_the_90_percent_ci_within_80_00_to_125_00`.

## Open points for the owner (not changed here)
- MS-01 §6.6 "learn" path: on a validation failure, it moves the failing study into the fitting set and refits.
  That conflicts with "never fit the validation data". Recommendation: retire or rework it in FS-24 (MS-01 v2).
- The internal target can still be set up to the tier's loosest value (33.3 % at medium), and any target above
  10 % now has no effect. Capping it at 10 % would make plans with saved larger targets fail to build their MAP.
  Recommendation: decide with FS-24.
