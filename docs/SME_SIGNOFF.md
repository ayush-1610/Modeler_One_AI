# SME sign-off list (T-30)

Every piece of scientific content that decides a model, a verdict or an application result, and still waits for a
PBPK SME (and QA where named). Each item is data in a versioned, locked file (`docs/architecture/locked-files.json`);
none is code. Until it is signed it stays `UNVERIFIED` / `DRAFT`, and every report built on it says so.

**How to sign one off:**
1. The SME reviews the file and the questions below.
2. The owner approves the change in its own PR: set `status: SME_APPROVED` (templates: `APPROVED`), bump the version,
   and add a CHANGELOG entry naming the reviewer and the date.
3. Refresh the locked hashes: `UPDATE_LOCKED=1 uv run pytest tests/architecture/test_locked_files.py`.

Last brought up to date: 2026-10-29.

## 1. The modelling standard and its rulesets

| Item | File | Version | What the SME decides |
|---|---|---|---|
| MS-01 modelling standard | `docs/PBPK_MODELING_WORKFLOW.md`, `MS01_VERSION` in `campaign/map.py` | 1.3 | The [SME] defaults from v1.0. Stage SJ and the §7 budget split (v1.1). Feedback cycles (v1.2). Stage SM, per-analyte split rule 7, and metabolite gating (v1.3, D-25). **Open:** §9 (what the MAP contains) does not list the MAP's applications yet (B6 PR 2) |
| Acceptance criteria | `rulesets/pbpk_acceptance_criteria.yaml` | 2026.2-draft | Tier limits. Metabolites judged by the parent's tier limits (2026.2). **Open (found on PK-Sim, 2026-10-09):** should S1 judge the Cmax of a short IV infusion, or only AUC and t½? The published Itraconazole (Heykants 1989 IV, Cmax 2.14×), Verapamil (McAllister 1982 IV, 3.10×) and Dapagliflozin (IV Cmax 0.52×) models escalate at S1 on IV Cmax with AUC in band, and their IV simulations round-trip identically to the published ones. **Open (2026-11-24):** two findings of the literature review, the `guest_2011` title and the 1.5-fold limit attributed to EMA (`docs/research/2026-11-24-note-for-the-sme-acceptance-ruleset.md`) |
| Diagnostic rules | `rulesets/diag_rules.yaml` | 0.6 | Every rule's evidence, thresholds and actions. The metabolite clearance and formation rules, and SM in the shared rules (0.6) |
| Dissolution similarity | `rulesets/dissolution_similarity.yaml` | 2026.1-draft | f2 conditions and the release-model evidence |
| DDI static screening | `rulesets/ddi_static_screening.yaml` | 2026.1-draft | Static DDI thresholds |
| Parameter registry | `parameters/registry.yaml` | 1.2 | Placement and units of every CPF id. `ehc_fraction` placed at `Organism|Liver|EHC continuous fraction` (B3) |

## 2. Data requirements (P1 data plan)

| Item | File | Version | What the SME decides |
|---|---|---|---|
| Core small molecule | `requirements/core_small_molecule.yaml` | 2026.1-draft | The items, their criticality and default providers |
| Food effect, DDI, FIH, special populations | `requirements/app_food_effect.yaml`, `app_ddi.yaml`, `app_fih.yaml`, `app_special_populations.yaml` | 2026.1-draft | The same |
| Virtual bioequivalence | `requirements/app_vbe.yaml` | 2026.2-draft | The intra-subject variability (`REQ-vbe.variability`) has no default provider; the data plan names who gives it (D-26) |
| Start's scope gates (D-28) | `modeler_project/feasibility.py`, `scope_gates` (code that follows the builder, not a locked data file) | R2b, 2026-10-19 | Which products Start admits: small molecules, full PBPK, a systemic site of action, the MS-01 split's formulation kinds (solution, suspension, IR tablet and capsule) and **modified release as "limited"** (a Weibull fitted to dissolution; delayed release needs a harvested lag / pH-dependent model), IV and oral routes. Everything else is refused "not supported yet". **Open:** is modified release admitted as it is, or only with a measured dissolution profile? |
| Evidence grade (owner's decision 8c, 2026-10-29) | `modeler_project/evidence_grading.yaml`, read by `evidence.assess` | 0.1 | The A–D grade of each evidence item, first matching rule wins. It decides which source a model input keeps (source selection) and which parameter of a non-identifiable pair is fixed (PI-2b). 0.1 keeps the code's earlier rules (an assumption D; a prediction, a figure reading or a computed value C; animal data, an incomplete or unquoted value, or a secondary source B; else A). Three rules are new in 0.1: a value its own source calls predicted is C; a human in vitro value of clearance, transport or permeability is B, below an in vivo one; and more species count as animal. The rules and their order; the words that mark a value as predicted or in vitro; which parameters an in vivo study can measure; whether a human in vitro value should be B for every such parameter |
| Source selection (D-32) | `modeler_project/source_selection.yaml` | 0.1 (R3a, 2026-10-19) | Which value a model input takes when several sources give one: values within 10 % agree (one value, all sources); within 2-fold the best source wins (client, regulatory review, publication by grade, database, OSP library, proposal, predicted, assumption); beyond 2-fold a person keeps one. Never averaged. The thresholds, the source order and the hold flags |
| Fit bounds (D-34, D-37) | `modeler_project/fit_bounds.yaml` | 0.1 (R4b, 2026-10-19) | The bounds proposed when a person frees a parameter, copied from MS-01 §2.2's "Default bounds" (a test fails if the two drift), and 0.1–10× the start value where MS-01 gives none. **Since D-37 (2026-10-22) MS-01's defaults also bound what the diagnosis may fit** for every candidate a person neither frees nor holds fixed, so these values now decide real fits. The values themselves (above all the six-decade absolute clearance range, [0.0001, 100] l/µmol/min); whether bounds wider than the default should stay a warning (today) or be refused; and whether every candidate should be fittable by default |
| Internal target (MS-01 §8, R4d) | `acceptance.evaluate`, `acceptance.loosest_internal_target` | criteria 2026.2-draft (R4d, 2026-10-19) | A project's stricter target |PE| ≤ t % is applied to the AUC and Cmax of internal (fitting) comparisons, on top of the tier's limit; external (S5) comparisons and DDI ratios are judged by the tier only; a target is "no looser than the tier" when t ≤ (1 − 1/f) × 100. Whether it should also apply to DDI ratios or to S5 |
| Non-identifiable pair (PI-2b, MS-01 fix_and_refit) | `pbpk_domain/identifiability.py`; the MAP's `grade` per parameter | owner's rule, 2026-10-25 | A fit pair with \|r\| > 0.95 fixes the parameter with the more reliable source at its signed source value and refits the rest. More reliable = the higher evidence grade (A–D); a measured value (FIXED) beats a predicted one (PREDICTED); FITTED and DERIVED are not ranked. Where they disagree, the grade decides (owner, 2026-10-27). An equal grade and status escalates to the modeller. The 0.95 limit; whether grade should lead status (a grade rates the source's quality, the status how the value was obtained); whether a fixed parameter may be freed again at a later stage |
| ICH M15 draft (page review 1) | `modeler_agents/proposal_intake.py` (`draft_risk_assessment` and its prompt), `modeler_project/steps.py` (`start_issues`) | owner's decisions 1b and 4, 2026-10-29 | From the question of interest and context of use, the intake agent suggests the model influence and decision consequence, each with why. All four are DRAFTED: none is a value until a person confirms it. The ratings that count and the tier stay human-only, and Start is not done until a person has written or confirmed why each rating is what it is. The rating guidance in the agent's prompt (influence low when other evidence decides, high when the model is the main evidence; consequence low when a wrong decision does no harm, high when it could seriously harm patients); whether a preselected suggestion anchors the person's rating, or should only be shown after they rate |
| Data room rules (plans 2026-11-21 v2 §8, 2026-11-24 §8–§9) | `modeler_project/dataroom/dataroom_rules.yaml` | 0.3 (2026-11-24) | The analysis-set, mean, NCA, dissolution and conflict tolerances (0.1); the media named without a pH and their conventional pH (0.2, D4). **New in 0.3, the literature reviews' proposals:** the tiers for re-computing a client's NCA (≤ 1 % reproduced, 1–5 % investigate, > 5 % the data differ) and the settings tried; the exclusion flags (pre-dose > 5 % of Cmax, > 20 % of AUC extrapolated, a terminal span under 1.5 t½, vomiting at or before 2 × median Tmax); the sink index minimum (3); the permeability reference compounds; the excipient classes and their names. **Placeholders with no published value, for the SME to set:** the sampling window (10 % of nominal, at least 5 min), the bell-shape drop (5 points), the disintegration-lag level (5 %). Whether any excipient class should carry an mg threshold (none is set; the review's < 400 mg for sugar alcohols stays out) |
| Healthy adult default (D-29) | `plan.default_individuals` | R3a, 2026-10-19 | A study without stated demographics is simulated as European_ICRP_2002, male, 30 years, only when a person chooses it, and the MAP lists it as a limitation. Whether that default is acceptable for each application |
| Room applications from Start's codes ("As on Start", P6) | `modeler_project/room_basis.py` (`ROOM_TO_BRIEF`) and `modeler_project/dataroom/checklist.py` (`chosen_applications`) (code, not a locked data file) | P6, 2026-12-04 | When a person keeps Start's applications in the Data room ("As on Start"), a room application is in force when every brief code it maps to is recorded. So a Start code shared by several room applications puts each of them in force: APP-03 puts both `ddi_victim` and `ddi_perpetrator` (the drug as victim and as perpetrator), and APP-10 both `special_populations.geriatrics` and `special_populations.ethnicity` (the elderly, an ethnic population), the two `ROOM_TO_BRIEF` maps to it. The checklist then asks for more data, never less. **Open:** keep it, or should a shared code ask which application? Kept as built by the owner, 2026-12-04, UNVERIFIED until the SME confirms (`docs/plans/2026-11-30-p6-room-decision-confirmed.md` §2.3, §10 point 3) |

## 3. Analysis templates (T-31)

| Item | File | Version | What the SME and QA decide |
|---|---|---|---|
| VBE crossover | `analysis_templates/vbe-crossover.yaml` | 0.2.0-draft | The NTI limits 0.90–1.1111, marked [VERIFY] (the standard 0.80–1.25 at a 90 % CI is verified). Which parameters carry intra-subject variability (ARCHITECTURE Q7). The F-304 criterion: simulated vs observed between-subject CV within 1.5-fold, `verified: false`. The observed GMR within the simulated 5–95 %. The design (n, K, seed and PoS threshold are the person's inputs, never defaulted). The engine occasion's median-1 log-normal factor (`run_job.R`, B6 PR 3) |
| DDI CYP3A4 victim | `analysis_templates/ddi-cyp3a4-victim.yaml` | 1.0.0-draft | The whole template. No S6 runner exists for it yet |

## 4. Methods confirmed on PK-Sim but not yet signed as acceptance methods

| Item | Where | Evidence on PK-Sim | What the SME decides |
|---|---|---|---|
| Weibull release equation | `pbpk_domain/dissolution.py` (`ENGINE_CONFIRMED = True`) | Engine-image run 37919482630: max deviation 4.2e-05 of the dose | Its use as release-model evidence from in-vitro dissolution |
| Equal weight per study in PI | `fit_spec.build_fit_spec` weights, `run_pi.R` (D-04) | The weighted PI golden case: "objective x 4 (expected 4)" | The weighting rule w = √(N / (k·nₛ)) |
| EHC fraction | registry 1.2, `indiv.*` route | Placed at the harvested path; round trip unchanged | Its placement and use |
| Population occasions | `run_job.R` `variability` + `occasion_seed` | Engine-image run 37958733969: same individuals, seeds differ, a seed reproduces, an unknown path stops | As in §3 |

## 5. Reference-data decisions already taken by the owner (for the record)

| Item | File | Decision |
|---|---|---|
| OSP Rifampicin Stone 2004 | `reference/exclusions.yaml` | Excluded. It is labelled mg/l, but its values are about 1000× below the other 600 mg studies (owner, D5, 2026-10-09). The published data are not altered |

## 6. What the PK-Sim reference runs found that the SME should see

- **The published models as imported, judged by our gates.**
  - Dapagliflozin and Rifampicin as-is are unchanged before and after the architecture refactor (run 37922984864 vs
    36079717728).
  - Dapagliflozin S1 IV Cmax is 0.52×; Rifampicin Cmax is 1.59×.
  - The Itraconazole and Verapamil systems escalate at S1 on IV Cmax (section 1).
- **Refits from shifted starts.**
  - Rifampicin refit: VPC 3/6.
  - Dapagliflozin refit: UGT1A9 at its bound.
  - Verapamil system refit (run 37951203929): escalates at S1 after 3.3 h. The R-Verapamil formation kcats end at
    their lower bounds and the racemic-sum AUC is still 0.46×. The co-parent's shifted parameters (S-Verapamil) are
    not S1 candidates for the sum analyte, so the refit cannot recover the published values. **Question:** should
    S1 fit a co-parent's parameters against a racemic sum, or should a system refit shift one compound at a time?
- **Illustrative VBE** (run 37965688096; an invented TEST tablet with t50 × 1.5 and an illustrative 30 % CV on
  gastric emptying).
  - Results: AUC GMR 0.979, Cmax GMR 0.880, PoS 100 %, NOT_VALIDATED.
  - The narrow trial-to-trial spread says gastric emptying variability barely moves Dapagliflozin exposure. Which
    parameters should carry the intra-subject variability is a question for section 3.
