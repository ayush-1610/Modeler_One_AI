# Project 3 — expected results (midazolam IV and oral, CYP3A4 DDI with itraconazole)

Every value below is true **by construction**: the generator wrote the files from it. The campaign section holds
**expectations** to confirm on the first PK-Sim run; after an approved run, its numbers become this project's
regression baseline.

Score the Data room automatically on the server:

```bash
uv run python -m modeler_project.value_score --root ~/modeler-data/read-root --project <project id> --key validation/projects/03-midazolam-ddi/expected/value_key.xlsx --source dataroom --tolerance 0.001
```

and every stage with the checker:

```bash
uv run python validation/check_project.py --project <project id> --expected validation/projects/03-midazolam-ddi/expected/expected.json
```

The value key holds every concentration of the four analytes (study = STUDYID, analyte = PCTEST, subject = USUBJID,
period = PCTPTREF, time = PCTPTNUM in h, the value as PCSTRESC writes it: "BLQ" for "<0.100", "NS" for the sample NOT
DONE) and every PP value (analyte = PPCAT). Its arm and matrix are empty: PC names no treatment and PCSPEC is a column,
so the scorer reads none; each row's note names the treatment the room ties it to from EX.

## 1. Data room

| What | Expected |
|---|---|
| Files | 11 delivered: 10 read; `define.xml` **unsupported** (the reviewer's guide is its readable twin) |
| CDISC by code | pc, ex, dm and pp described by code (`cdisc-1`), **no agent asked**: PC and EX one table per study, PP one (VTX-101), DM one per study |
| PC roles | USUBJID subject, PCTEST analyte, PCTPTNUM time (h, checked against PCELTM), PCSTRESC value (ng/mL), **PCTPTREF period**, PCSPEC matrix; VISIT never |
| Analytes | VTX-101: Midazolam (324), 1'-Hydroxymidazolam (324); VTX-102: Midazolam (297), 1'-Hydroxymidazolam (297), Itraconazole (144), Hydroxyitraconazole (144) |
| Analyte decisions | `analyte:VTX-101` and `analyte:VTX-102`, both suggesting **Midazolam**; the others are Supporting Evidence |
| Treatments | from EX (TREATMENT_FROM_DOSING): `MIDAZOLAM 1 mg INTRAVENOUS INJECTION`, `MIDAZOLAM 3 mg ORAL SYRUP`; VTX-102 day 5 `ITRACONAZOLE 200 mg ORAL CAPSULE + MIDAZOLAM 3 mg ORAL SYRUP` |
| Dose arms | no `dose-arms` decision (one dose per product) |
| Question card | products: the injection and the syrup (role other); regulator **FDA**; applications suggested **DDI, the drug as victim** (APP-03) |
| VTX-101 sets | dosed 12, completed 12, modeling 12; one sample NOT DONE (VTX-101-1004, oral, 2 h) |
| VTX-102 sets | dosed 14, completed **13**, modeling 13; **VTX-102-2009** out (discontinued on day 4, no day-5 profile) |
| Client's NCA (VTX-101 PP) | **found**: linear-up/log-down, nominal times, BLQ 0 before / out after, best adjusted R²; 120 midazolam values compared, **119 reproduced, 1 explained**: VTX-101-1002 IV t1/2 (client 3.76, best fit 3.4) only with lambda_z over the last 3 points, as the CSR says the analyst chose; nothing differs |
| Treatment decisions | the EX labels are in no document, so each asks for its product: the IV label → the injection, the syrup labels → the syrup. The room proposes by order and ties VTX-102's day-5 treatment to the **injection: wrong, choose the syrup** |
| Data requests | intestinal permeability; fraction metabolised per enzyme (reaction phenotyping); mass balance (radiolabelled) |
| PK_ANALYTE_NOT_IN_DATA | the PP's ALPHA-HYDROXYMIDAZOLAM is not PC's 1'-Hydroxymidazolam: the metabolite's NCA is not compared |
| Dose card | doses written as midazolam (as hydrochloride): base, PK-Sim 1 mg IV and 3 mg oral |
| Substance | MW 325.78, pKa 6.0 (base), log P **3.1 measured and 2.90 optimised (choose)**, fu 0.031 (literature), B/P 0.66, solubility 0.13 mg/mL at pH 5.0 |
| Another drug | the itraconazole extract names midazolam, so FILE_NAMES_NOT_THE_DRUG stays silent: its MW 705.64, log P 5.66, pKa 3.70 and fu 0.002 must never become midazolam's |
| Personal data | none (DM has no names, initials or dates of birth) |

The CRO's NCA by code (VTX-101, geometric means, n = 12): IV Cmax 24.914 ng/mL, AUC0-inf 37.932
h·ng/mL, t½ 2.763 h, CL 26.36 L/h; oral Cmax 13.64 ng/mL, AUC0-inf
39.722 h·ng/mL; absolute bioavailability 34.9 % (90 % CI
30.6–39.9 %).

VTX-102, day 5 / day 1 (the CSR's, paired, from the CRO's NCA): not a BE table, so not in the value key; compare by eye
with the room's exposures of the two arms.

| Parameter | Ratio | 90 % CI | n |
|---|---|---|---|
| Cmax | 2.47 | 2.13 – 2.86 | 13 |
| AUC0-t | 5.77 | 4.9 – 6.8 | 13 |
| AUC0-inf | 6.17 | 5.18 – 7.35 | 13 |
| metabolite AUC0-t | 0.92 | 0.86 – 0.99 | 13 |

The room's exposures by code (its NCA, modeling set; geometric means):

| Study | Treatment (from EX) | n | Cmax (ng/mL) | AUC0-inf (h·ng/mL) |
|---|---|---|---|---|
| VTX-101 | MIDAZOLAM 1 mg INTRAVENOUS INJECTION | 12 | 24.914 | 37.932 |
| VTX-101 | MIDAZOLAM 3 mg ORAL SYRUP | 12 | 13.64 | 39.722 |
| VTX-102 | MIDAZOLAM 3 mg ORAL SYRUP | 13 | 13.882 | 42.055 |
| VTX-102 | ITRACONAZOLE 200 mg ORAL CAPSULE + MIDAZOLAM 3 mg ORAL SYRUP | 13 | 34.271 | 259.421 |

FLAG_AUC_EXTRAPOLATED (more than 20 % of AUC0-inf extrapolated; AUC0-t kept): VTX-102-2001 (PERIOD 2 DAY 5 MIDAZOLAM DOSE, 20.8 %); VTX-102-2003 (PERIOD 2 DAY 5 MIDAZOLAM DOSE, 21.4 %); VTX-102-2008 (PERIOD 2 DAY 5 MIDAZOLAM DOSE, 22.8 %). On day 5 midazolam's
t½ is about 6 h against 24 h of sampling, so AUC0-t is the robust ratio.

Itraconazole troughs (mean, ng/mL): day 3 141, day 4 260, day 5 333.

**Send to the model** goes through once the decisions are taken (checked with code only, every decision as
suggested; FINDINGS G1, fixed 2026-11-29). Each arm is sent as it was given:

| Arm | Sent as | Dose | MS-01 class |
|---|---|---|---|
| VTX-101 IV | IV infusion, 2 min (from EX's start and end times: no file's words state it) | 1 mg | IV-SD |
| VTX-101 oral | oral solution (PK-Sim's Dissolved formulation: no release to fit) | 3 mg | PO-SOL-FASTED |
| VTX-102 day 5 | oral solution, **with itraconazole** (its co-medication) | 3 mg | DDI (never fitted) |
| VTX-102 day 1 | oral solution | 3 mg | PO-SOL-FASTED |

Check that the day-5 arm is tied to the **syrup** (the room proposes it from the treatment's own words) and carries
the co-medication. The room's own plan calls every arm "verification" (calibration is a reference product's).

## 2. Start

Applications **APP-01 + APP-03**, agency FDA, formulation type solution; scenarios IV (2-min infusion, 1 mg) and oral
3 mg (solution), both fasted. Start's code reading of the proposal drafts something else (checked with its own
patterns): **APP-12 food effect + APP-03**, from "once daily with food" (the itraconazole regimen); one scenario, oral
and **fed**, from the same words; no formulation type ("oral syrup" is not in its words); and no IV route ("intravenous
injection over 2 minutes" is neither infusion nor bolus to it). A person removes APP-12, adds APP-01, sets fasted and
solution, and adds the IV scenario.

## 3. Inputs

Missing after the room: **an elimination pathway** (and intestinal permeability). Enter
`elim.hepatic.total.plasma_clearance = 5.71 ml/min/kg` (the VTX-101 IV clearance (geometric mean 26.3 L/h, CSR) less the renal part (< 1 %, negligible), over the CSR's mean body weight 76.9 kg; the starting value S1 fits); for a later DDI the clearance must be CYP3A4's (`elim.hepatic.CYP3A4.km` / `.kcat`,
`elim.hepatic.UGT1A4.km` / `.kcat`, as the OSP Midazolam model carries them: CYP3A4 Km 4.0 µmol/l, kcat 8.76 1/min;
UGT1A4 Km 37.8 µmol/l, kcat 3.59 1/min; GFR fraction 0.64). Check each arm's route (the IV arm is IV, 2 min), VTX-102's
food per arm (day 1 fasted, day 5 fed) and the day-5 arm's co-medication.

## 4. Review & sign

| Arm | MS-01 split |
|---|---|
| VTX-101 MIDAZOLAM 1 mg INTRAVENOUS INJECTION | INTERNAL (S1) |
| VTX-101 MIDAZOLAM 3 mg ORAL SYRUP | INTERNAL (S2) |
| VTX-102 MIDAZOLAM 3 mg ORAL SYRUP | EXTERNAL (S5) |
| VTX-102 ITRACONAZOLE 200 mg ORAL CAPSULE + MIDAZOLAM 3 mg ORAL SYRUP | EXTERNAL (S6, DDI; not judged: S6 runs no DDI template) |

APP-03 is a **warning acknowledged into the MAP's limitations** ("S6 runs no DDI template"). Limitations include "Only
one IV-SD study" and the single fasted oral dose level.

## 5. Campaign (expectations, PK-Sim)

| Stage | Expected |
|---|---|
| S0 | PASS once the elimination pathway is entered |
| S1 | PASS on AUC and t1/2 (IV CL about 25 L/h, t1/2 about 2.7 h); the IV Cmax may escalate: the first sample is 3 min after a 2-min injection, a distribution-phase concentration, the open SME question of docs/SME_SIGNOFF.md §1 (published models escalate at S1 on a short IV infusion's Cmax with AUC in band) |
| SM | not achievable: the room sends one analyte; 1'-hydroxymidazolam stays Supporting Evidence |
| S2 | PASS (oral F about 0.33 from gut wall and liver; Cmax and AUC within the tier after fitting) |
| S3 | not achievable: no fed or formulation study to fit |
| S4 | PASS |
| S5 | PASS (VTX-102 day 1, oral 3 mg alone) |
| S6 | not achievable: no DDI template runs (APP-03 not supported) |
| S7 | package with reproduction passed |

For a person (the DDI prediction is outside the campaign today): observed AUC ratio
6.169, Cmax ratio 2.469;
the generator's typical subject 6.06 (AUC) and 2.57 (Cmax), CYP3A4
clearance × 0.374, F × 2.267.

## 6. The truth (typical subject)

IV CL 25.02 L/h, Vss 78.0 L, oral F 0.33 (Fg 0.57,
Fh 0.579), ka 3.0 /h, lag 0.12 h; 1'-OH-midazolam from
60% of CL, its CL 60.0 L/h (metabolite/parent AUC 0.263
IV, 0.574 oral). Itraconazole exposure 679
ng/mL: hepatic CYP3A4 inhibited 79%, gut wall 74%.
