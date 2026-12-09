# Tier 1: five OSP library models as re-fit cases (FS-05)

Task FS-05, 2026-12-09. Cases built by `validation/benchmark/osp_to_case.py` from the golden snapshots
(`services/engine-worker/golden/fixtures/`, copied unedited into each case's `sources/`). Nothing was run on an engine.
Everything here is **UNVERIFIED** until the owner or SME confirms. Criteria are **proposed, not frozen**.

| Case | Model | Scenarios (FS-08 x / p, as re-tagged in 3b2a32c) | Datasets | Fitted (snapshot) | Not determinable | Evidence roles (dev / eval / n.d.) |
|---|---|---|---|---|---|---|
| `T101-digoxin-pgp` | Digoxin | transporter | 155 | 6 | 5 | 0 / 0 / 155 (no PI block) |
| `T102-clarithromycin-mbi` | Clarithromycin | DDI-inhibition, nonlinear | 17 | 2 | 7 | 0 / 0 / 17 (no PI block) |
| `T103-raltegravir-formulation` | Raltegravir | no-IV, IR/XR, particle-size/dissolution, food | 19 | 11 | 0 | 18 / 0 / 1 |
| `T104-dapagliflozin-ugt` | Dapagliflozin | IR/XR, particle-size/dissolution, food, metabolite | 55 | 16 | 6 | 39 / 0 / 16 |
| `T105-midazolam-cyp3a` | Midazolam | food, other-special-population, metabolite | 115 | 32 | 1 | 17 / 0 / 98 |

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
Datasets mapped as outputs of the snapshot's PIs are `development`. The rest are `evaluation` only when every fitted
value names (in its value-origin description) a PI the snapshot holds and nothing is not determinable; that holds for no
case, so no case has a dataset-level hold-out yet. The OSP evaluation report of each model would settle the fitting vs
evaluation datasets; the owner can supply it.

## Schema additions (FS-01, additive)
`case_schema.py`: ids `T1nn-drug-theme` for tier 1 (a T-id must be tier 1); `citation.url` (the model repository) when
there is no DOI / PMID; `evidence_roles.not_determinable` for studies whose role the source does not state. FS-01's
tests are unchanged and pass.

## Needs the owner
1. Approve or set each case's criteria before freezing (2-fold AUC / Cmax and GMFE ≤ 2 are placeholders; Dapagliflozin
   depends on the S1 SME answer).
2. The not-determinable items above (Clarithromycin's fitted set is only partly determinable): the OSP evaluation
   reports for Digoxin, Clarithromycin, Raltegravir, Dapagliflozin and Midazolam would name the fitted parameters and the
   fitting vs evaluation datasets.
3. Which of the five is the hold-out (`split: evaluation`, 1 in 4); all are `development` now.
4. A tier-0 re-run on the server on current `main` to confirm these five.

## Blinding note for FS-03
`sources/` holds the unedited snapshot, which contains the fitted values (as a paper holds its results). The case loader
(FS-03) must keep `sources/` away from the strategist, as it does `answer/`.
