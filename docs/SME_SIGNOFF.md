# SME sign-off register (T-30, rebuilt in T32)

Every piece of scientific content that decides a model, a verdict or an application result and still waits for a
PBPK SME (and QA where named). Until an item is signed it stays `UNVERIFIED` / `DRAFT`, and every report built on it
says so. Nothing in this file changes a value: it lists them, ranks them and asks the questions.

**Last brought up to date:** 2026-12-08 (T32, from `main` at 7913f2c). Before: 2026-10-29.
**Review pack for the P1 items:** [`docs/sme/2026-12-review-pack-p1.md`](sme/2026-12-review-pack-p1.md) (the question,
the current value, a recommendation with sources, alternatives, the effect on project 1).

**How to sign one off:**
1. The SME reviews the item and its questions (for P1, the review pack).
2. The owner approves the change in its own PR (one PR per locked file): set `status: SME_APPROVED` (templates:
   `APPROVED`), bump the version, and add a CHANGELOG entry naming the reviewer and the date. An item marked
   "not locked" below is still science content: the same CHANGELOG entry and version bump apply.
3. Refresh the locked hashes: `UPDATE_LOCKED=1 uv run pytest tests/architecture/test_locked_files.py`.

## How this register was built

**The sweep** (run from the repository root; tests, fixtures, `design-review/` and archives excluded):

```
grep -rnE 'UNVERIFIED|DRAFT|\[SME\]|2026\.[0-9]+-draft' packages/pbpk-domain/src/pbpk_domain \
  packages/project-model/src/modeler_project services docs/PBPK_MODELING_WORKFLOW.md \
  --exclude-dir=tests --exclude-dir=test --exclude-dir=fixtures --exclude-dir=design-review \
  --exclude-dir=archive --exclude-dir=archives --exclude-dir=__pycache__ --exclude-dir=node_modules \
  | grep -v '/tests\?/' | wc -l
```

**Count on 2026-12-08: 525 markers in 102 files** (`main` after T15's merge, 7913f2c). Appendix A maps every one of them, file and line, to an item below.
58 of them are not science items (N0: the workflow status words `DRAFT` / `DRAFTED` of a MAP, an artifact or a brief
field) and one is an engineering note (N1). Seven items carry no marker in code at all (R10–R13, R22, R28, R29: rules
approved by the owner in T14 and T25–T27, and older decisions recorded only here); they are listed because they decide
values sent to PK-Sim.

**Priority.** P1: on the focus path (project 1, metformin VBE, S0–S2 on real PK-Sim, `docs/plans/TRACKER.md`) and it
changes what is sent or judged, or it is wrong for a known drug. P2: decides a verdict or a value, off project 1's
path or with no effect on it today. P3: drafts not in use (inert), or stages no project reaches yet.

**Project 1** is validation project 1 (`validation/walkthroughs/2026-12-07-project-1-docker.md`): metformin
hydrochloride 500 mg IR tablets, two sites (VBE), no IV study, so S1 is skipped and S2 fits absorption and
elimination. "Hits" means the item decided something in that run or will in T30.

**Locked** means listed in `docs/architecture/locked-files.json`.

## 1. The register

| ID | Item | File (locked?) | Version | What it decides | Used at | Project 1 | P |
|---|---|---|---|---|---|---|---|
| R01 | MS-01 modelling standard, its [SME] defaults | `docs/PBPK_MODELING_WORKFLOW.md`; `MS01_VERSION` in `dom/campaign/map.py` (both locked) | 1.3 | The whole pipeline's defaults; each [SME] value below | S0–S7; MAP (Review & sign) | Hits: every stage it runs | P1 |
| R01a | MS-01 §2.2 default bounds, above all `elim.renal.gfr_fraction` [0, 3] and `elim.hepatic.clspec` [1e-4, 1e2] | `PBPK_MODELING_WORKFLOW.md` §2.2 (locked) | 1.3 | What the diagnosis may fit, and the bounds proposed when a person frees a parameter (D-37) | S1–S3, SM; Inputs, Review & sign | **Hits:** its GFR fraction 4.25 (CLr 510 / 120) lies outside [0, 3], so S2 keeps it fixed. **Owner's decision 2026-12-08:** a per-compound ceiling 1 / (FF × fu) replaces [0, 3] (review pack item 1; SME to confirm; build: T37, proposed) | **P1** |
| R01c | MS-01 v1.3: stage SM, per-analyte split rule 7, metabolite gating (D-25) | `PBPK_MODELING_WORKFLOW.md` §3.3, §4 SM, §6.5; `dom/campaign/split.py`, `dom/system.py` (locked) | 1.3 | Model systems and metabolites | SM, split | No (one analyte) | P3 |
| R01d | MS-01 v1.1: stage SJ, equal weight per study, §7 budget split (S1 20 %, S2 20 %, S3 7 %, SJ 15 %; SM 10 %) | §4 SJ, §7; `map.py`; `joint.py`, `local_runner.py`, `campaign_activities.py` | 1.1 | The joint refit and how the 60-min budget is shared | SJ; every stage's rounds | Budget: yes (S2's share); SJ: not reached | P2 |
| R01e | MS-01 v1.2: the feedback cycle (D-05, D-06) | §5 / v1.2 note | 1.2 | An S5 failure stops for a signed decision | S5 | Not reached | P2 |
| R01f | MS-01 §4 S6: n = 200 parameter samples; the VPC default | `PBPK_MODELING_WORKFLOW.md` §4 S6; `dom/campaign/prediction.py`, `dom/campaign/vpc.py` | 1.0 | Prediction intervals at S6 | S6 | Not reached (VBE at S6) | P2 |
| R01g | MS-01's other [SME] numbers: output resolution 20 pts/h (0–2 h) then 4 pts/h; dose-range deviation 25 %; fed/fasted delta 2; fed solubility sensitivity ±10-fold; diagnostic thresholds are ruleset data | §4 S0, S2, S3, §5, §6 | 1.0 | Sampling of every simulation; the nonlinearity trigger; the S3 fed gate | S0–S3 | Resolution: yes (Cmax at S2). The rest: no (one dose, fasted) | P2 |
| R02 | Acceptance criteria: tier limits (high 1.25-fold, medium 1.5-fold, low 2-fold on AUC and Cmax; DDI ratios); metabolites held to the parent's limits | `dom/rulesets/pbpk_acceptance_criteria.yaml` (locked) | 2026.2-draft | Every pass / no pass | S1–S5, S6 DDI; Review & sign, Results | **Hits:** tier high, 1.25-fold | **P1** |
| R02b | \|PE\| < 10 % (strict) for AUC and Cmax of every comparison, fitting and validation, every tier; all such comparisons must pass (owner, 2026-12-11, FS-28) | `dom/rulesets/pbpk_acceptance_criteria.yaml` `prediction_error`; `dom/acceptance.py`; MS-01 §8 (all locked) | 2026.3-draft | Every AUC / Cmax pass / no pass; stricter than the tier's fold limit | S1–S5; Review & sign, Results | Hits: S2's AUC PE +11 % now fails at every role | **P1** |
| R03 | The default internal target, \|PE\| ≤ 10 % on internal AUC and Cmax when no one set one (owner, 2026-11-06), and how a target applies (R4d) | `pm/brief.py` `DEFAULT_INTERNAL_TARGET_PE`; `pm/plan.py` `applied_internal_target`; `dom/acceptance.py` (locked) | owner's rule 2026-11-06; criteria 2026.2-draft | A stricter verdict on internal (fitting) studies | S1–S3; Start, Review & sign | **Hits:** S2 round 2 failed on AUC PE +11 % (within 1.25-fold) | **P1** |
| R04 | Diagnostic rules: every rule's evidence, thresholds (ratio 0.8 / 1.25, dose-norm 25 %, starts 0.5, exposure fallback 1.5-fold) and ordered actions; 0.7 adds Total Hepatic Clearance; `exposure_fallback` has no renal action | `dom/rulesets/diag_rules.yaml` (locked); `dom/diagnostics.py` | 0.7 | Which parameter each round fits, or escalation | S1–S3, SM; Campaign | **Hits:** S2 fitted `perm.intestinal`, then escalated ("no rule matched") at AUC 1.11× | **P1** |
| R04b | Evidence-signal thresholds (FS-12): ratio 0.8 / 1.25, terminal ≥ 3 points, onset 10 % of Cmax, lag 0.25 × tmax, secondary peak ≥ 10 % of Cmax with a 20 % rise, dose exponent ± 0.2, flip-flop sensitivity 0.5, minimum points per phase / profile / interval | `dom/rulesets/evidence_signals.yaml` (locked); `dom/campaign/evidence.py` | 0.1 | When a curve signal reads high / low / present, and when data is too sparse to read it | Fitting strategist (FS-21 on) | Not yet used | P2 |
| R05 | Fit bounds proposed when a person frees a parameter (copy of R01a; 0.1–10× where MS-01 gives none); wider than default is a warning | `pm/fit_bounds.yaml` (not locked); `pm/estimation.py` | 0.1 | The bounds a person sees and signs | Inputs, Review & sign | **Hits:** the GFR fraction can be freed only with a bound wider than [0, 3] | **P1** |
| R06 | Parameter registry: placement, unit and S0 requirement of every CPF id (1.3: the release model) | `dom/parameters/registry.yaml` (locked) | 1.3 | Where each CPF value lands in PK-Sim | S0 builder; every stage | Hits (every input); names harvested, round-tripped | P2 |
| R07 | Slot catalog: one slot per PK-Sim input, its fill rule, tolerance, `if_silent`, preferred source and gate | `dom/slots/catalog.yaml` (locked); read by `modeler_agents/slots/verify.py` (T15) | 0.2 | What the room must fill, how two values are compared, what happens when the client is silent, what blocks | Data room (T14–T19), Inputs readiness, MAP check | **Hits:** every slot of project 1 (T15–T19 build on it) | **P1** |
| R08 | Split dimensions for observed data and dissolution; the product-role mapping (0.2) | `dom/slots/metadata.yaml` (locked) | 0.2 | Which data become separate curves or formulations | Data room (T12, T13); S0 observed data | Hits: test / reference arms, fasted | P2 |
| R09 | The observed series rule: one mean curve per arm of the chosen analysis set, in one statistic | `pm/dataroom/observed.py` `SERIES_RULE_VERSION` (not locked) | 0.1 | The curves S2 is fitted to | Data room → S0 observed data | Hits: two mean curves (R, T) | P2 |
| R10 | **The salt rule** (T14, T25): a salt's MW and dose become the free base's (MW salt − counterions from `identity.COUNTERIONS`; dose × MW base / MW salt); an "equivalent to N" check (2 %); salt / base ratio 1–5; unreadable counterion → a person | `pm/identity.py`, `pm/dataroom/dosecard.py`, `modeler_agents/slots/compound.py` (not locked; **no marker in code**) | owner 2026-12-07 / 2026-12-08 | MW and dose sent to PK-Sim | Data room (dose card, Compound slot agent), S0 | **Hits:** 500 mg HCl → 389.93 mg base; MW 129.16 not 165.62 (T3-M6: the 1.28× dose error) | **P1** |
| R11 | **Dose basis** question for every salt project (T25): blocks the send until a person chooses salt or free base | `pm/dataroom/dosecard.py` (not locked; no marker) | owner 2026-12-07 | Whether a dose is converted | Data room → Send | **Hits** | **P1** |
| R12 | **Solubility lower bound** (T26): "> X mg/mL" used as the value, labelled, only when Amidon's dose number at the bound (largest dose, 250 mL) is ≤ 1 | `pm/dataroom/assemble.py` `_reference_solubility` (not locked; no marker) | owner 2026-12-07 | The reference solubility sent | Data room → Inputs → S0, S2 | **Hits:** "> 300 mg/mL" in 0.1 N HCl | **P1** |
| R13 | **Unlabelled pKa type** (T27): a pKa with no type beside it takes its file's sentence's type, flagged "check it"; no type at all stays Missing | `pm/dataroom/assemble.py` `_pka_clusters`, `_pka_rows` (not locked; no marker) | owner 2026-12-07 | The pKa sent (type and count) | Data room → S0 | **Hits:** 12.4 and 2.8, both basic | **P1** |
| R14 | **Elimination derivation** (T1b): CL, CLr = fe × CL, `gfr_fraction = CLr / (fu × 120 ml/min)`, hepatic `(CL − CLr) / body weight` | `pm/dataroom/elimination.py` `GFR_ML_MIN = 120` (not locked) | owner 2026-12-07 | Every elimination value sent from the room | Data room → Send → S0, S1/S2 | **Hits** when the delivery states clearances (project 1's key: GFR fraction 4.25) | **P1** |
| R15 | **S2 elimination switch** (T1c): no clearance refit at S2 after IV disposition, unless a person allows it; on by default with no IV | `dom/campaign/map.py` `S2_ELIMINATION`, `STAGE_PLAN` (locked) | owner 2026-12-06 / 2026-12-07 | What S2 may fit | S2; Review & sign | **Hits:** no IV, so on | **P1** |
| R16 | Data-room rules: analysis sets, means, NCA (method, 1 % tolerance, reproduce tiers 1 % / 5 %), exclusion flags (pre-dose 5 %, AUC extrapolated 20 %, terminal span 1.5 t½, vomiting 2 × Tmax), dissolution (bell 5 points, lag 5 %, sink 3), media pH conventions, permeability references, excipient classes, BE (90 % CI, 80–125 %, CSR 0.5 pp) | `pm/dataroom/dataroom_rules.yaml` (not locked); `rules.py`, `flags.py`, `clinical.py`, `bestats.py`, `invitro.py`, `reproduce.py` | 0.4 | Which profiles are flagged, which client values conflict, the analysis set fitted | Data room (Clinical, In vitro) | Hits: 15 NCA values not reproduced; pH 1.2 convention for 0.1 N HCl; BE 80–125 % | P2 |
| R17 | Intake rules: checks (MW tolerance), the landing rules (BLQ "omit"), study routing | `pm/intake_rules.yaml` (not locked); `intake_checks.py`, `profile_landing.py`, `study_routing.py`, `dataset_points.py` | see file | Which points reach a dataset | Intake, datasets | Hits (BLQ points) | P2 |
| R18 | Client reconciliation: how a client's value and ours are compared and shown | `pm/client_reconciliation.yaml` (not locked); `client_review.py` | see file | Conflicts shown to a person | Client data review | Hits | P2 |
| R19 | Evidence grading A–D (decision 8c) | `pm/evidence_grading.yaml` (not locked) | 0.1 | Source selection and which parameter of a pair is fixed | Inputs; PI-2b | Hits (grades) | P2 |
| R20 | Source selection (D-32): 10 % agree, 2-fold best source wins, beyond 2-fold a person keeps one | `pm/source_selection.yaml` (not locked); `sources.py` | 0.1 | Which value an input takes | Inputs | Hits where sources disagree | P2 |
| R21 | ICH M15 draft ratings: code's rules and the intake agent's prompt suggest influence and consequence (DRAFTED; a person rates) | `pm/m15_draft.yaml` (not locked), `risk_draft.py`; `modeler_agents/proposal_intake.py` | 0.1 | The pre-selected ratings, hence the tier a person most likely keeps | Start | **Hits:** influence high, consequence medium, risk high, kept as drafted | **P1** |
| R22 | Healthy adult default (D-29): European_ICRP_2002, male, 30 years, only when a person chooses it | `pm/plan.py` `default_individuals` (not locked; no marker) | R3a 2026-10-19 | The virtual individual when a study states none | Inputs | No: the proposal's female individual was confirmed | P2 |
| R23 | Data requirement templates: core small molecule, food effect, DDI, FIH, special populations, VBE (`REQ-vbe.variability` has no provider) | `dom/requirements/*.yaml` (locked) | 2026.1-draft; VBE 2026.2-draft | The data plan: items, criticality, providers | Data plan, room checklist | Hits: core + VBE | P2 |
| R24 | Requirement drafts per context of use (core, ARA, context-only, DDI victim / perpetrator, FIH, food effect, organ impairment, PBBM / VBE, paediatric, special populations, transporter DDI) | `dom/requirement_drafts/context_of_use/*.yaml` (not locked); read by `pm/dataroom/drafts.py`, `checklist.py`, `assemble.py`, `model.py` | DRAFT / UNVERIFIED | The room's "what the question needs" checklist and data requests, each labelled "(draft requirement, UNVERIFIED)" | Data room (question card, checklist) | Hits: PBBM / VBE and core asks | P2 |
| R24b | Draft checklists for biologics, dermal and ocular products | `dom/requirement_drafts/{biologics,dermal,ocular}.yaml` (not locked) | DRAFT, inert | Nothing today | none | No | P3 |
| R25 | VBE crossover analysis template: NTI limits 0.90–1.1111 [VERIFY], intra-subject variability parameters, F-304 (between-subject CV within 1.5-fold), observed GMR within the simulated 5–95 %, the occasion factor | `dom/analysis_templates/vbe-crossover.yaml` (locked); `dom/vbe.py`, `report/campaign_mar.py` | 0.2.0-draft | The VBE result and its gate | S6; Results, MAR | Planned (VBE, gastric emptying CV 30 % an assumption); S6 not reached | P2 |
| R26 | Dissolution similarity: f2 conditions and release-model evidence | `dom/rulesets/dissolution_similarity.yaml` (locked); `dom/dissolution.py` | 2026.1-draft | Whether f2 is computed and quoted | Data room (In vitro), S3 | Two sites' dissolution: f2 shown; S3 not reached | P2 |
| R27 | DDI static screening thresholds; the DDI CYP3A4 victim template (no S6 runner) | `dom/rulesets/ddi_static_screening.yaml`, `analysis_templates/ddi-cyp3a4-victim.yaml` (locked) | 2026.1-draft; 1.0.0-draft | DDI screening | S6 DDI | No | P3 |
| R28 | Room applications from Start's codes ("As on Start", P6): a shared code puts each room application in force | `pm/room_basis.py` `ROOM_TO_BRIEF`, `pm/dataroom/checklist.py` (not locked; no marker) | P6 2026-12-04 | The room's applications, hence the checklist | Data room | No (VBE only) | P3 |
| R29 | Start's scope gates (D-28): which products are admitted; modified release "limited" | `pm/feasibility.py` (not locked; no marker) | R2b 2026-10-19 | Refuse or admit a project | Start | Admitted (IR tablet, oral) | P3 |
| R30 | Non-identifiable pair (PI-2b): \|r\| > 0.95 fixes the better-sourced parameter (grade before status) | `dom/identifiability.py` (not locked); `diag_rules` `non_identifiable_pair` | owner 2026-10-25 / 10-27 | Which parameter is fixed | S1–S3, SM | Not triggered (one parameter fitted) | P2 |
| R31 | Equal weight per study in PI, w = √(N / (k·nₛ)) (D-04) | `dom/fit_spec.py` | MS-01 1.1 | The PI objective across studies | Every PI | Hits (two studies, R and T) | P2 |
| R32 | Reported vs recomputed NCA tolerance 20 % [SME] | `pm/datasets.py` `NCA_TOLERANCE` (not locked) | — | A dataset's NCA flag | Datasets | Hits | P2 |
| R33 | The test arm of a 2×2 crossover proposed for S5 (external validation), so D-15 blinds it at high model risk (T66 R-22/R-25, D1; 12-04 F-33): is a same-study arm ever 'external'? Project 1's key says S5 not achievable | `dom/campaign/split.py:479-481` (locked); D-15 blinding default | MS-01 1.3 | Whether a crossover's other arm is held out and blinded | Split, D-15, S5, S6 VBE | Hits (T arm blinded until the MAP; S5 judged on it) | P1 |
| N0 | Workflow status words, not science: `MapStatus.DRAFT`, `ArtifactStatus.DRAFT`, `FieldStatus.DRAFTED`, the agents' `DRAFT_ONLY`, the migration's `'DRAFT'` | `map.py`, `artifacts.py`, `workspace.py`, `brief*.py`, `steps.py`, `room_decisions.py`, `plan_api.py`, `0001_core.sql`, agents | — | Nothing for the SME | — | — | — |
| N1 | Engineering note: a polite request pace for ChEMBL / Europe PMC | `modeler_agents/public_cache.py` | — | Not science | — | — | — |

The P1 items are R01, R01a, R02, R03, R04, R05, R07, R10, R11, R12, R13, R14, R15 and R21. Each has its question,
recommendation and sources in the review pack.

## 2. What the SME decides, item by item

Carried over from the 2026-10-29 list where it still holds, with the questions found since.

- **R01 MS-01.** The [SME] defaults from v1.0; stage SJ and the §7 budget split (v1.1); feedback cycles (v1.2); stage
  SM, per-analyte split rule 7 and metabolite gating (v1.3, D-25). **Open:** §9 (what the MAP contains) does not list
  the MAP's applications yet (B6 PR 2).
- **R02b \|PE\| < 10 % everywhere (owner, 2026-12-11).** The owner's project standard, stricter than any FDA / EMA
  PBPK default (EMA/CHMP/458101/2016 sets no number; FDA review practice cited by R02 is 0.8–1.25-fold). Precedent
  only, not a PBPK rule: FDA's 1997 IVIVC guidance judges internal and external predictability by %PE of Cmax and AUC
  (mean absolute %PE ≤ 10 %; each formulation ≤ 15 % internally, as review pack ref. 10 summarises it; **[VERIFY]**
  the wording against the guidance, not fetched here). The rule is stricter still: every comparison, not a mean, and
  strict < 10 %. **Questions:** (1) is < 10 % on every single comparison achievable given observed study-to-study
  variability, or should a miss explained by that variability be a recorded `needs_decision` (as the Decisions entry
  says) rather than a fail; (2) should Cmax, more variable than AUC, carry the same bound; (3) should DDI ratios
  (today the tier rule) follow.
- **R01a / R05 bounds.** The owner chose (2026-12-08) a per-compound GFR-fraction ceiling, 1 / (FF × fu), from the
  individual's GFR and renal plasma flow read from PK-Sim; the SME confirms it, and whether to use the blood-flow form
  Q_kidney × B:P / (fu × GFR) (review pack item 1). The GFR fraction is not the filtration fraction: it may exceed 1.
  **Open (T42, 2026-12-09):** at a very low fu the ceiling is very wide (fu 0.001 gives a fit range of about [0, 6955],
  searched on a linear scale). Should the fit search the GFR fraction on a log scale, or cap the ceiling, and at what?
  **Open (T44, 2026-12-09):** the physical limit is on the product, GFR fraction × fu ≤ 1 / FF. When a fit moves both fu
  and the GFR fraction, should it limit the product instead of each one (today: the ceiling at the highest fu the fit may
  reach)? Checks of a sourced value use the compound's own fu (owner, 2026-12-09).
  The other values, above all the GFR fraction's [0, 3] and the six-decade clearance range
  [1e-4, 1e2] l/µmol/min; whether bounds wider than the default stay a warning (today) or are refused; whether every
  candidate is fittable by default (D-37).
- **R02 acceptance.** The tier limits. **Open (2026-10-09):** should S1 judge the Cmax of a short IV infusion, or only
  AUC and t½? (The published Itraconazole, Verapamil and Dapagliflozin models escalate at S1 on IV Cmax with AUC in
  band; §5.) **Open (2026-11-24):** the `guest_2011` title and the 1.5-fold limit attributed to EMA
  (`docs/research/2026-11-24-note-for-the-sme-acceptance-ruleset.md`). **Open (T32):** whether the high tier's
  1.25-fold applies to base PK or to the decision metric only.
- **R03 internal target.** Whether the 10 % default applies at all when no one set one, to which comparisons (the mean
  over formulations or each one), and whether it also applies to DDI ratios or to S5.
- **R04b evidence signals (FS-12).** All thresholds except the 0.8 / 1.25 ratios (copied from R04) are the builder's
  proposals without a published source. **Open:** (1) is a terminal t1/2 from 3 points enough, or should it be 4?
  (2) onset at 10 % of Cmax and a lag beyond 0.25 × observed tmax; (3) a secondary peak at ≥ 10 % of Cmax rising ≥ 20 %
  above its trough (assay noise); (4) dose proportionality as observed minus predicted power-model exponent, ± 0.2;
  (5) flip-flop when |d ln(terminal slope) / d ln(absorption parameter)| ≥ 0.5 (with FS-17's definition); (6) the
  fed/fasted signal reads tmax only, the fed AUC misfit being the fed study's own AUC ratio.
- **R04 diag rules.** Every rule's evidence, thresholds and actions. **Open (T1, T3):** a renal action in
  `exposure_fallback`; the 0.7 Total Hepatic Clearance candidate; **new (T32):** the gap between the internal target
  (10 %) and the fallback's 1.5-fold, where no rule can fire and every round escalates.
- **R06 registry.** Placement and units of every CPF id; `ehc_fraction` at `Organism|Liver|EHC continuous fraction`
  (1.2); the release model (1.3).
- **R07 / R08 / R09 slots.** Each slot's tolerance (MW 1 %, the rest new proposals), `if_silent` rule, preferred source
  and gate; the split dimensions and the product-role mapping; the series rule.
- **R10–R13 (T14, T25–T27).** The rules as stated in the register; these carry no `UNVERIFIED` marker in code yet
  (a follow-up, not done here: adding markers is a code change outside this task).
- **R14 / R15 (T1b, T1c).** The derivation's formulas and the assumed GFR of 120 ml/min; the S2 elimination switch.
- **R16 data-room rules.** The tolerances of 0.1; the media pH conventions (0.2); the literature review's proposals in
  0.3 (NCA re-computation tiers and settings, exclusion flags, sink index minimum, permeability references, excipient
  classes); the BE rules of 0.4. **Placeholders with no published value:** the sampling window (10 % of nominal, at
  least 5 min), the bell-shape drop (5 points), the disintegration-lag level (5 %). Whether any excipient class should
  carry an mg threshold. Two flag sources are marked `[REG – recalled, verify]` in the file.
- **R19 evidence grade.** The rules and their order; the words that mark a value predicted or in vitro; which
  parameters an in vivo study can measure; whether a human in vitro value should be B for every such parameter.
- **R20 source selection.** The 10 % and 2-fold thresholds, the source order, the hold flags.
- **R21 M15 drafts.** The rating guidance; whether a preselected suggestion anchors the person's rating, or should be
  shown only after they rate.
- **R22 healthy adult.** Whether the default is acceptable for each application.
- **R23 templates.** The items, their criticality and default providers; who provides `REQ-vbe.variability` (D-26).
- **R24 drafts.** Each per-CoU draft before it becomes a template (`docs/research/2026-11-24-cou-requirement-drafts-for-review.md`).
- **R25 VBE.** The NTI limits 0.90–1.1111 [VERIFY] (0.80–1.25 at 90 % CI is verified); which parameters carry
  intra-subject variability (ARCHITECTURE Q7); F-304; the observed GMR within the simulated 5–95 %; the design inputs
  (never defaulted); the occasion's median-1 log-normal factor (`run_job.R`).
- **R26 / R27.** f2 conditions and release-model evidence; static DDI thresholds and the whole CYP3A4 template.
- **R28 "As on Start".** Keep it (each shared code puts every room application in force), or ask which application?
  Kept as built by the owner 2026-12-04 (`docs/plans/2026-11-30-p6-room-decision-confirmed.md` §2.3, §10 point 3).
- **R29 scope gates.** Is modified release admitted as it is, or only with a measured dissolution profile?
- **R30 pair rule.** The 0.95 limit; whether grade should lead status; whether a fixed parameter may be freed later.
- **R32.** The 20 % NCA tolerance of datasets (distinct from R16's 1 % / 5 %: one of the two should go).

## 3. Methods confirmed on PK-Sim but not yet signed as acceptance methods

| Item | Where | Evidence on PK-Sim | What the SME decides |
|---|---|---|---|
| Weibull release equation | `pbpk_domain/dissolution.py` (`ENGINE_CONFIRMED = True`) | Engine-image run 37919482630: max deviation 4.2e-05 of the dose | Its use as release-model evidence from in-vitro dissolution |
| Equal weight per study in PI (R31) | `fit_spec.build_fit_spec` weights, `run_pi.R` (D-04) | The weighted PI golden case: "objective x 4 (expected 4)" | The weighting rule w = √(N / (k·nₛ)) |
| EHC fraction | registry 1.2, `indiv.*` route | Placed at the harvested path; round trip unchanged | Its placement and use |
| Population occasions | `run_job.R` `variability` + `occasion_seed` | Engine-image run 37958733969: same individuals, seeds differ, a seed reproduces, an unknown path stops | As in R25 |

## 4. Reference-data decisions already taken by the owner (for the record)

| Item | File | Decision |
|---|---|---|
| OSP Rifampicin Stone 2004 | `reference/exclusions.yaml` | Excluded. It is labelled mg/l, but its values are about 1000× below the other 600 mg studies (owner, D5, 2026-10-09). The published data are not altered |

## 5. What the PK-Sim reference runs found that the SME should see

- **The published models as imported, judged by our gates.**
  - Dapagliflozin and Rifampicin as-is are unchanged before and after the architecture refactor (run 37922984864 vs
    36079717728).
  - Dapagliflozin S1 IV Cmax is 0.52×; Rifampicin Cmax is 1.59×.
  - The Itraconazole and Verapamil systems escalate at S1 on IV Cmax (R02).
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
    parameters should carry the intra-subject variability is a question for R25.
- **Project 1 on the Mac's Docker PK-Sim (T3, 2026-12-07; development evidence, not the qualified image).** S2 round 1
  (PK-Sim's calculated permeability 1.87e-7 cm/min): AUC 0.51×, Cmax 0.39×. Round 2 fitted `perm.intestinal`
  4.53e-7 cm/min: AUC 1.11×, Cmax 0.95×, no pass on the 10 % internal target (R03), then "no diagnostic rule matched"
  (R04). The dose was 500 mg of free base for a 389.9 mg dose, since corrected by T25 (R10, R11): the fitted
  permeability compensated that error, so the round's numbers are not evidence for any value above.

## Appendix A. Every marker the sweep found (2026-12-08)

One row per file and item; "Lines" are the sweep's line numbers on `main` after T15's merge (7913f2c). Paths: `dom` =
`packages/pbpk-domain/src/pbpk_domain`, `pm` = `packages/project-model/src/modeler_project`.

| File | Lines | Item |
|---|---|---|
| `dom/diagnostics.py` | 3 | R04 |
| `dom/campaign/split.py` | 524 | R01c |
| `dom/campaign/vpc.py` | 23 | R01f |
| `dom/campaign/prediction.py` | 10, 30 | R01f |
| `dom/campaign/map.py` | 49, 57 | R15 |
| `dom/campaign/map.py` | 67, 87 | R01c |
| `dom/campaign/map.py` | 75, 84 | R01d |
| `dom/campaign/map.py` | 90 | R01 |
| `dom/campaign/map.py` | 141, 365, 413, 417, 657 | N0 |
| `dom/analysis_templates/vbe-crossover.yaml` | 3, 11 | R25 |
| `dom/analysis_templates/__init__.py` | 4 | R25 |
| `dom/analysis_templates/__init__.py` | 65 | N0 |
| `dom/analysis_templates/ddi-cyp3a4-victim.yaml` | 6, 22 | R27 |
| `dom/requirements/app_food_effect.yaml` | 1, 3, 4 | R23 |
| `dom/requirements/app_special_populations.yaml` | 1, 3, 4 | R23 |
| `dom/requirements/__init__.py` | 3 | R23 |
| `dom/requirements/core_small_molecule.yaml` | 2, 5, 6 | R23 |
| `dom/requirements/app_ddi.yaml` | 1, 3, 4 | R23 |
| `dom/requirements/app_vbe.yaml` | 2, 3, 8, 9 | R23 |
| `dom/requirements/app_fih.yaml` | 1, 3, 4 | R23 |
| `dom/rulesets/diag_rules.yaml` | 5, 13, 14, 17, 25, 32, 37, 43 | R04 |
| `dom/rulesets/dissolution_similarity.yaml` | 6, 7 | R26 |
| `dom/rulesets/ddi_static_screening.yaml` | 6, 7 | R27 |
| `dom/rulesets/pbpk_acceptance_criteria.yaml` | 12, 16, 17, 18 | R02 |
| `dom/vbe.py` | 10 | R25 |
| `dom/system.py` | 201 | R01c |
| `dom/dissolution.py` | 5 | R26 |
| `dom/fit_spec.py` | 203 | R31 |
| `dom/report/campaign_mar.py` | 196 | R25 |
| `dom/slots/catalog.yaml` | 4, 32, 38, 44 | R07 |
| `dom/slots/__init__.py` | 6 | R07 |
| `dom/slots/metadata.py` | 7 | R08 |
| `dom/slots/metadata.yaml` | 7, 27, 32, 38 | R08 |
| `dom/parameters/__init__.py` | 5 | R06 |
| `dom/parameters/registry.yaml` | 5, 30, 33, 41, 45, 52 | R06 |
| `dom/requirement_drafts/__init__.py` | 7 | R24 |
| `dom/requirement_drafts/ocular.yaml` | 1, 12, 52, 59, 65, 67, 71, 73, 77, 79, 84, 86, 91, 93, 97, 99, 105, 108, 113, 115, 119, 121, 128, 129, 134, 138, 142 | R24b |
| `dom/requirement_drafts/dermal.yaml` | 1, 11, 54, 61, 67, 70, 75, 77, 82, 85, 90, 94, 101, 104, 107, 109, 114, 116, 120, 122, 128, 131, 135, 138, 145, 146, 152, 156, 161, 165, 169 | R24b |
| `dom/requirement_drafts/biologics.yaml` | 1, 12, 57, 64, 69, 72, 76, 79, 83, 85, 88, 91, 97, 101, 108, 113, 119, 124, 130, 133, 139, 142, 147, 148, 153, 155, 160, 163, 168, 171, 177, 180, 185, 187, 192, 194, 198 | R24b |
| `dom/requirement_drafts/context_of_use/special_populations.yaml` | 1, 4, 17, 41, 55, 69, 85, 100, 116, 130, 146, 162, 176 | R24 |
| `dom/requirement_drafts/context_of_use/__init__.py` | 4, 8, 34, 35 | R24 |
| `dom/requirement_drafts/context_of_use/organ_impairment.yaml` | 1, 3, 17, 39, 53, 68, 82, 96, 110, 125, 139, 153, 166, 181, 195, 208, 221, 236, 250, 264, 280, 294, 307 | R24 |
| `dom/requirement_drafts/context_of_use/transporter_ddi.yaml` | 1, 4, 15, 33, 46, 58, 71, 83, 100, 115, 132 | R24 |
| `dom/requirement_drafts/context_of_use/food_effect.yaml` | 1, 3, 19, 39, 59, 74, 89, 102, 115, 139, 153, 166, 183, 200, 213 | R24 |
| `dom/requirement_drafts/context_of_use/fih_dose_prediction.yaml` | 1, 3, 16, 35, 48, 60, 72, 87, 101, 114, 126 | R24 |
| `dom/requirement_drafts/context_of_use/ddi_victim.yaml` | 1, 3, 8, 14, 32, 50, 64, 78, 93, 108, 121, 136, 153, 168, 182, 195 | R24 |
| `dom/requirement_drafts/context_of_use/context_only.yaml` | 1, 3, 20, 46, 65, 85, 107 | R24 |
| `dom/requirement_drafts/context_of_use/pbbm_bridging_vbe.yaml` | 1, 3, 18, 38, 52, 66, 83, 99, 114, 126, 144, 158, 175, 192, 215, 231, 246, 261, 276, 290, 305, 318, 331, 346, 358 | R24 |
| `dom/requirement_drafts/context_of_use/ddi_perpetrator.yaml` | 1, 4, 15, 36, 51, 66, 78, 92, 109, 122, 136, 155, 167, 179 | R24 |
| `dom/requirement_drafts/context_of_use/pediatric.yaml` | 1, 3, 15, 32, 45, 58, 70, 84, 97, 110, 132, 147, 160, 173, 188, 200, 213 | R24 |
| `dom/requirement_drafts/context_of_use/acid_reducing_agents.yaml` | 1, 4, 18, 37, 49, 63, 77, 91, 104, 116 | R24 |
| `dom/requirement_drafts/context_of_use/core.yaml` | 1, 3, 12, 28, 67, 339, 353, 368, 383, 397, 414, 429, 445, 458, 475, 488, 506, 522, 537, 550, 564, 583, 598, 613 | R24 |
| `dom/identifiability.py` | 1 | R30 |
| `pm/intake_checks.py` | 5 | R17 |
| `pm/fit_bounds.yaml` | 4, 7, 18 | R05 |
| `pm/datasets.py` | 27 | R32 |
| `pm/brief_ops.py` | 38, 41, 115 | N0 |
| `pm/review.py` | 16 | R02 |
| `pm/evidence_grading.yaml` | 3, 13 | R19 |
| `pm/artifacts.py` | 60 | N0 |
| `pm/m15_draft.yaml` | 3 | N0 |
| `pm/m15_draft.yaml` | 6, 9 | R21 |
| `pm/estimation.py` | 4 | R05 |
| `pm/source_selection.yaml` | 3, 6 | R20 |
| `pm/brief.py` | 35, 501 | N0 |
| `pm/brief.py` | 516 | R03 |
| `pm/dataroom/model.py` | 157, 357 | R16 |
| `pm/dataroom/model.py` | 493, 548, 552, 555, 679 | R24 |
| `pm/dataroom/elimination.py` | 2, 214 | R14 |
| `pm/dataroom/assemble.py` | 1053 | R16 |
| `pm/dataroom/assemble.py` | 1725, 1771, 1827 | R24 |
| `pm/dataroom/flags.py` | 4 | R16 |
| `pm/dataroom/clinical.py` | 372, 851 | R16 |
| `pm/dataroom/dataroom_rules.yaml` | 3, 13, 91, 104, 116 | R16 |
| `pm/dataroom/checklist.py` | 19, 21, 55, 777, 855, 860 | R24 |
| `pm/dataroom/bestats.py` | 18 | R16 |
| `pm/dataroom/rules.py` | 3, 26, 56 | R16 |
| `pm/dataroom/invitro.py` | 5, 266, 594 | R16 |
| `pm/dataroom/reproduce.py` | 8 | R16 |
| `pm/dataroom/observed.py` | 241, 245, 247 | R09 |
| `pm/dataroom/drafts.py` | 3, 30, 207, 208 | R24 |
| `pm/dataset_points.py` | 11 | R17 |
| `pm/sources.py` | 11 | R20 |
| `pm/profile_landing.py` | 7, 198 | R17 |
| `pm/plan.py` | 426 | R03 |
| `pm/steps.py` | 97, 108, 131 | N0 |
| `pm/client_review.py` | 13 | R18 |
| `pm/client_review.py` | 441, 651 | N0 |
| `pm/brief_from_room.py` | 4, 91, 230, 243, 343, 345, 370, 473, 486 | N0 |
| `pm/client_reconciliation.yaml` | 5, 8 | R18 |
| `pm/start_drafts.py` | 5, 200, 323 | N0 |
| `pm/workspace.py` | 195, 271 | N0 |
| `pm/room_decisions.py` | 172, 228, 329, 338, 343 | N0 |
| `pm/risk_draft.py` | 2 | R21 |
| `pm/risk_draft.py` | 6, 107 | N0 |
| `pm/intake_rules.py` | 4 | R17 |
| `pm/study_routing.py` | 26 | R17 |
| `pm/intake_rules.yaml` | 2, 5 | R17 |
| `services/orchestrator/src/modeler_orchestrator/campaign_activities.py` | 181 | R04 |
| `services/orchestrator/src/modeler_orchestrator/local_runner.py` | 880 | R04 |
| `services/orchestrator/src/modeler_orchestrator/joint.py` | 1 | R04 |
| `services/agents/src/modeler_agents/proposal_intake.py` | 15, 55, 75, 134, 135, 169, 193, 199, 211, 235, 239 | N0 |
| `services/agents/src/modeler_agents/slots/verify.py` | 10 | R07 |
| `services/agents/src/modeler_agents/public_cache.py` | 59 | N1 |
| `services/agents/src/modeler_agents/evals/proposal_intake.py` | 11, 277 | N0 |
| `services/api/src/modeler_api/plan_api.py` | 243, 555 | N0 |
| `services/api/src/modeler_api/views/client_data.py` | 262 | R17 |
| `services/api/src/modeler_api/views/brief.py` | 302 | N0 |
| `services/api/src/modeler_api/views/plan.py` | 346, 420 | R02 |
| `services/api/src/modeler_api/views/delivery.py` | 295 | R17 |
| `services/api/src/modeler_api/brief_api.py` | 255 | R21 |
| `services/api/src/modeler_api/brief_api.py` | 582 | R02 |
| `services/api/src/modeler_api/brief_api.py` | 656 | N0 |
| `services/api/migrations/0001_core.sql` | 41, 42 | N0 |
| `docs/PBPK_MODELING_WORKFLOW.md` | 3, 5, 10, 15, 16, 129 | R01 |
| `docs/PBPK_MODELING_WORKFLOW.md` | 74, 83 | R01a |
| `docs/PBPK_MODELING_WORKFLOW.md` | 174, 262, 356, 357, 383, 457 | R01c |
| `docs/PBPK_MODELING_WORKFLOW.md` | 241, 259, 337, 423 | R01g |
| `docs/PBPK_MODELING_WORKFLOW.md` | 279, 290, 443, 445 | R01d |
| `docs/PBPK_MODELING_WORKFLOW.md` | 320 | R01f |
| `docs/PBPK_MODELING_WORKFLOW.md` | 355 | R04 |
| `docs/PBPK_MODELING_WORKFLOW.md` | 406 | R01e |

Total: 525 markers in 102 files. Per item: N0 58, N1 1, R01 7, R01a 2, R01c 10, R01d 6, R01e 1, R01f 4, R01g 4, R02 8, R03 2, R04 13, R05 4, R06 7, R07 6, R08 5, R09 3, R14 2, R15 2, R16 19, R17 10, R18 3, R19 2, R20 3, R21 4, R23 20, R24 209, R24b 95, R25 5, R26 3, R27 4, R30 1, R31 1, R32 1.

## S4 content review (owner, 2026-12-09)

Model risk (ICH M15) moves into the Data room exactly as it is (T18b-3): the questions, fields, model influence and
decision consequence ratings, the tier logic among the admitted tiers, the rationale texts (`m15.influence`,
`m15.consequence`), the internal target |prediction error| with its 10 % default, and the answer/approval flow. Its
content stays UNVERIFIED. **For the SME:** review that content (`pm/m15_draft.yaml`, register item R21, review pack
item 10) and say what to change; any change is its own PR with a version bump.
