# Tier 1: five OSP library models as re-fit cases (FS-05)

Task FS-05, 2026-12-09. Cases built by `validation/benchmark/osp_to_case.py` from the golden snapshots
(`services/engine-worker/golden/fixtures/`, copied unedited into each case's `sources/`). Nothing was run on an engine.
Everything here is **UNVERIFIED** until the owner or SME confirms. Criteria are **proposed, not frozen**.
Follow-up of 2026-12-11 (owner decisions in `docs/plans/FS_TRACKER.md`): each model's OSP evaluation report settles what
the snapshot leaves open (section "What the evaluation reports settle" below), O103 is the hold-out, and the exposure
criteria follow the owner's acceptance rule (|PE| < 10 %).

| Case | Model | Split | Scenarios (FS-08 x / p, as re-tagged in 3b2a32c) | Datasets | Fitted (snapshot + report) | Not determinable | Evidence roles (dev / eval / n.d.) |
|---|---|---|---|---|---|---|---|
| `O101-digoxin-pgp` | Digoxin | development | transporter | 155 | 6 + 1 report-only | 5 | 0 / 0 / 155 (report does not separate) |
| `O102-clarithromycin-mbi` | Clarithromycin | development | DDI-inhibition, nonlinear | 17 | 6 + 1 report-only | 1 | 5 / 12 / 0 |
| `O103-raltegravir-formulation` | Raltegravir | **evaluation (hold-out)** | no-IV, IR/XR, particle-size/dissolution, food | 19 | 11 | 0 | 19 / 0 / 0 |
| `O104-dapagliflozin-ugt` | Dapagliflozin | development | IR/XR, particle-size/dissolution, food, metabolite | 55 | 18 | 0 | 42 / 6 / 7 |
| `O105-midazolam-cyp3a` | Midazolam | development | food, other-special-population, metabolite | 115 | 33 | 0 | 16 / 77 / 22 |

Spread: one transporter (Digoxin, P-gp), one DDI perpetrator with mechanism-based inhibition and saturable kinetics
(Clarithromycin), one formulation and food case without IV data (Raltegravir), plus two multi-PI models (Dapagliflozin,
Midazolam). Excluded as the brief says: Verapamil and Ketoconazole (system round trips not read).

## Tier-0 evidence per model (as recorded; not re-run here)
The commits below are cited from the record; this checkout is shallow and does not hold them.

| Model | Run, commit | Result line (CHANGELOG section) |
|---|---|---|
| Digoxin | Run 26; Run 33 (PK-Sim, fixes to 9768b96); Run 35 (da2b2c8) | "Digoxin 44 of 44" (Fixed — older snapshots' expression…); "Voriconazole 2/2, Clarithromycin 17/17, Digoxin 44/44 identical" (Changed — round-trip summaries separate solver-level residuals…) |
| Clarithromycin | Run 26; Run 33 (9768b96); Run 35 (da2b2c8) | "Clarithromycin 17 of 17 identical (the suspension fix)"; "Clarithromycin 17/17" (same sections) |
| Raltegravir | Run 14; Run 35 (da2b2c8) | "Raltegravir 14/19 (the rest labelled or fixed above)" (Run 14 results); Run 35: "every round-trip pair identical, within 1e-3 of the peak, or labelled by design" (Changed — reference checks run on the server). **No per-model count after the Run-14 fixes is recorded.** |
| Dapagliflozin | run 37922984864; Actions 39131983498 / 39132704379 on 2ab39c9 (2026-10-18) | "round trip: 25 of 34 identical within 1e-6 of the peak, 3 within 1e-3, 6 labelled by design". **As-is escalates at S1** on the Boulton 2013 IV microdose Cmax (0.52×): exposure criteria depend on the SME answer (`docs/SME_SIGNOFF.md` §1). |
| Midazolam | Run 14; Run 35 (da2b2c8) | "every parameter identical for Dapagliflozin, Rifampicin, Midazolam; remaining curve differences are labelled by design or solver noise (<= 2e-5 of the peak …)" |

Run 35 was the last on Actions; the server re-run on current `main` is the owner's step
(`bash deploy/reference/run_all.sh roundtrip` in `~/Modeler_One_AI` on the server after deploying `main`).

## What counts as fitted (read from the snapshot only)
- **Fitted:** a value origin with `Source: ParameterIdentification` (or `Method`), or a value-origin description naming
  fitting / optimisation. Recorded in `answer/fitted_parameters.yaml` with the location, value, unit and value origin
  exactly as in the snapshot. Simulation-level overrides are grouped (Midazolam: 22 gut-wall permeabilities, each in 34
  simulations; Dapagliflozin: B/P ratio and logP in 9).
- **Not determinable:** a parameter with no value origin inside a process or alternative the library itself names as
  fitted (DataSource / alternative name "fit", "fitted", "Optimized"). Listed, never asserted as fitted.
- The snapshot's parameter identifications (name, simulations, output mappings, identification parameters with
  start / min / max and `IsFixed`) are copied into `answer/` too.

Per model, what the snapshot leaves open:
- **Digoxin:** intestinal and cellular permeability in the alternative named "fitted" carry no value origin; the
  `LiverClearance` process (DataSource "Fitted") has its specific clearance PI-marked but its plasma clearance (0) and
  experiment values unmarked. No PI block: which datasets were fitted is not determinable.
- **Clarithromycin:** `KidneyClearance` (DataSource "fitted": plasma clearance 1.75 ml/min/kg and its experiment values)
  and `IrreversibleInhibition` CYP3A4 (DataSource "fitted": kinact, K_kinact_half) carry no value origin. The fitted set
  is **only partly determinable** (kcat CYP3A4 and intestinal permeability are). No PI block.
- **Raltegravir:** the only PI is named "2. Fit all formulations weilbul + fix CL eq. fitresult PI 1": clearance
  (UGT1A1 / UGT1A9 Vmax, PI-marked) came from a "PI 1" the snapshot does not hold, so the datasets outside the PI's
  output mappings are not called evaluation.
- **Dapagliflozin:** the colon "Effective surface area enhancement factor" values name "Parameter Identification-17457",
  which the snapshot does not hold; the three "Optimized" first-order processes leave enzyme concentration (1) and
  specific clearance (0) unmarked.
- **Midazolam:** CYP3A4 "In vitro Vmax for liver microsomes" (850) in the "Optimized" process is unmarked (the process
  uses kcat, which is PI-marked).

## Evidence roles
Without a report: datasets mapped as outputs of the snapshot's PIs are `development`; the rest are `evaluation` only
when every fitted value names a PI the snapshot holds and nothing is not determinable (true for no case). With a
report (below): the report's role per dataset, from its building / verification tables, except that a dataset the
snapshot's own PI fits is never called `evaluation` (then `not_determinable`, both sides named). A dataset neither
names is `not_determinable`. Each study's role and its basis are in `answer/fitted_parameters.yaml`,
`evidence_roles_basis`.

## What the evaluation reports settle (follow-up, 2026-12-11)
Source: each model repository's report text blocks (`Evaluation/Input/Content/*.md`) and `evaluation_plan.json`, from
which the OSP report is generated, fetched from GitHub and copied unedited into the case's
`sources/evaluation_report/` (with `SOURCE.md`: URL, commit, why that commit). The rendered PDF is published on the
library's releases page, which was not used. The cited readings are in
`validation/benchmark/osp_reports/<Model>/curation.yaml`; every statement names its report file and section.

| Model | Commit used | Why |
|---|---|---|
| Clarithromycin | 90e9e333 | pinned in `SOURCES.md` |
| Digoxin | 1550093a | pinned in `SOURCES.md` |
| Raltegravir | 9217d915 | pinned in `SOURCES.md` |
| Dapagliflozin | 440e0990 (2025-04-07) | no pin; latest `master` commit whose snapshot is byte-identical to the golden copy |
| Midazolam | cc916b56 (2026-04-10) | no pin; latest `master` commit whose snapshot is byte-identical to the golden copy |

Every commit's snapshot is byte-identical to the golden copy (git blob hash compared).

- **Clarithromycin:** §2.3.4 (final PI table) names kcat, intestinal permeability, K_kinact_half 6.04 µmol/L, kinact
  0.04 1/min, the two blood-cell permeabilities and the renal specific clearance 0.87 1/min. kinact, K_kinact_half and
  the blood-cell permeabilities are now in the answer key. Body weight, kidney blood flow, fu (experiment) and the unused
  in vitro Vmax are not in that table (recorded as not fitted). **Still open:** the snapshot stores renal clearance as
  `Plasma clearance` 1.75 ml/min/kg, and the report names the derived specific clearance; how the two relate is not
  stated. Roles (§2.2.2.1 / §2.2.2.2): Chu 1992b IV and Chu 1993a for building (the IV dataset is named "Chu 1991" in the
  snapshot; its simulation is "Chu 1992, 250 mg, 0.75 h"); Chu 1992a, Kees 1995, Rengelshausen 2003 and Abduljalil 2009
  for verification.
- **Digoxin:** §2.3.1 states the P-gp reference concentration (1.41 µmol/L) and a 3.57-fold intestinal-mucosa
  expression factor were optimized (the factor is not a snapshot parameter; recorded as report-only). The report does
  not separate building and evaluation datasets, so all 155 stay not determinable. The five open snapshot items stay
  open. **Conflict:** the snapshot marks the ATP1A2 Kd (25.6 nmol/l) fitted; the report lists the same value as a Katz 2010
  literature input.
- **Raltegravir:** §3 states the fitting steps: the Iwamoto lactose single-dose data (10 to 1600 mg) for clearance (one
  scaling factor f_UGT on both UGT Vmax, ratio fixed), permeability and Weibull; then all other formulations (film-coated,
  chewable fasted / fed, granules) for their Weibull parameters. All 19 datasets are fitting data (Wenning 2009 by the
  snapshot's PI). No dataset-level evaluation set exists; the whole case is the hold-out. Note for the scorer: the
  library fits one factor for both Vmax values.
- **Dapagliflozin:** §2.3.4 confirms the PI-marked compound values; §2.3.1 says the IC-tablet Weibull parameters were
  identified by manual sensitivity analysis (now in the answer key); the "Optimized" processes' enzyme concentration and
  specific clearance are not in the final table. The colon surface-area factors (PI-marked, from a PI not in the
  snapshot) are not named in the report. **Conflict:** B/P 0.88 is PI-marked in the snapshot, "FIXED" in the report.
  Roles per arm from §2.2.2.1 / §2.2.2.2; not determinable: Kasichayanula 2011a fed and the four T2DM arms of
  Kasichayanula 2013b (neither table lists them), and Chang 2015 (listed for verification, but it is the only IC-tablet
  data and the report does not say what the IC-tablet Weibull was identified on, so a re-fit could not predict it
  without fitting it).
- **Midazolam:** §2.3.4 confirms the PI-marked values and adds the GABRG2 reference concentration (1.088, updated to
  1.041 with PK-Sim 10). The CYP3A4 in vitro Vmax is not in the final table (Km fixed, kcat fitted). **Conflict:** fu 0.031
  is PI-marked in the snapshot, while §2.3.2 says 3.1% "was used". Roles: 16 building and 77 verification datasets.
  Not determinable (22): arms neither table lists (Greenblat 1984, Majumdar 2007, Reitman 2011, Greenblat 2003 with
  grapefruit juice, the IV control arms of Olkkola 1996, Saari 2006 and Link 2008, Yu 2004 *1/*1 and *1/*3), Yu 2004
  *3/*3 (listed for verification, but the snapshot's "PI Korean" fits CYP3A4 to it), Tham 2006 (listed as 5 mg oral;
  the dataset is 1 mg IV) and three Bornemann 1986 arms (the report's "po 15 mg (tablet)" row does not say which meal
  condition).

## Criteria (owner, 2026-12-11)
The owner's acceptance rule (FS-28; it replaced the same day's 2-fold / 1.25× GMFE form): per concentration profile,
|prediction error| < 10 % for AUC and Cmax, development and evaluation alike (`pe_limit_pct: 10`, strict: 9.9 % passes,
10.0 % fails; `auc_ratio` / `cmax_ratio` [0.9, 1.1] are its edges, which fail). An evaluation miss is closed by revisiting
the model on development data, never by fitting evaluation data. Dapagliflozin: the published model as-is misses on the
Boulton 2013 IV microdose Cmax (0.52×), so the library's own fit does not meet the rule there. Still proposed, not frozen.

## Schema additions (FS-01)
`case_schema.py`: ids `O1nn-drug-theme` for tier 1 (an O-id must be tier 1); `citation.url` (the model repository) when
there is no DOI / PMID; `evidence_roles.not_determinable` for studies whose role the source does not state. FS-01's
tests are unchanged and pass. Follow-up: an exposure criterion takes `gmfe_max` or `pe_limit_pct` (the owner's |PE| rule; its ratio
bounds must be its edges); at least one is required.

## Needs the owner
1. The server tier-0 run on current `main`: it confirms these five (and shows how far the library's own fits are from
   the |PE| < 10 % rule on each dataset).
2. The conflicts the report and snapshot leave (Digoxin Kd, Dapagliflozin B/P, Midazolam fu: whether each counts as
   fitted), the Clarithromycin renal `Plasma clearance`, Digoxin's evidence roles (the report does not separate them),
   Dapagliflozin's Chang 2015 / IC-tablet Weibull, and the Clarithromycin IV dataset's identity (named "Chu 1991" in the
   snapshot, simulated as "Chu 1992 … 0.75 h", mapped to the report's Chu 1992b training row).
3. Freezing each case's criteria.

## Blinding note for FS-03
`sources/` holds the unedited snapshot, which contains the fitted values (as a paper holds its results). The case loader
(FS-03) must keep `sources/` away from the strategist, as it does `answer/`.
