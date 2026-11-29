# Project 5 — expected results (digoxin, IV and oral, renal impairment, Health Canada)

Every value below is true **by construction**: the generator wrote the files from it. The campaign section holds
**expectations** to confirm on the first PK-Sim run; after an approved run, its numbers become this project's
regression baseline.

Score the Data room automatically on the server:

```bash
uv run python -m modeler_project.value_score --root ~/modeler-data/read-root --project <project id> --key validation/projects/05-digoxin-renal/expected/value_key.xlsx --source dataroom --tolerance 0.001
```

and every stage with the checker:

```bash
uv run python validation/check_project.py --project <project id> --expected validation/projects/05-digoxin-renal/expected/expected.json
```

The urine rows (`excretion.amount`, `excretion.fraction`) and the `pk.CL/F` rows score **missing** for now: the Data
room has no excretion table kind and its scorer emits neither (`dataroom/scoring.py`).

## 1. Data room

| What | Expected |
|---|---|
| Files | 13 delivered, 13 read; the PNG figure read by OCR as a one-page image, a figure (Not data), never a table |
| Question card | one product, Digoxin Tablets USP 0.25 mg (Northriver) (role other: no comparison); regulator **Health Canada**; approach PBPK (PK-Sim) |
| Applications decision | suggested **Renal impairment** (`organ_impairment.renal_impairment`) only |
| Study NRV-DGX-101 | 2x2 crossover; **A** = 0.5 mg IV over 5 min, **B** = 2 x 0.25 mg tablets; the urine file writes them **IV** and **PO** |
| Study NRV-DGX-102 | parallel, four renal function groups of 6 (Normal, Mild, Moderate, Severe), named only by the LIMS's group column; subject numbers interleaved |
| Analysis sets | 101: dosed 12, completed 12; 102: dosed 24, completed 24 (one NS at 192 h, one NR at 72 h: missing, not BLQ) |
| Matrix / BLQ / LLOQ | **serum** (not plasma) / **BQL** / 0.050 ng/mL |
| Deviation | subject 004's infusion ran 12 min (kept in the analysis); the room holds no per-subject infusion time |
| Client's NCA, 101 | linear-up/log-down on **nominal** times: reproduced |
| Client's NCA, 102 | linear trapezoidal on **actual** times; **subject 204 not reproduced** under the study's settings: t1/2 70.5 h and AUC0-inf 31.66 (manual λz, last four points) against 62.0 h and 30.89 by the best fit |
| Exclusion flags (CRO's λz) | 101: AUC extrapolated > 20 %: none; span < 1.5 t½: 002 A, 002 B, 004 B, 010 B. 102: AUC extrapolated > 20 %: 203, 204, 208, 210, 212, 213, 217, 218, 221, 224; span < 1.5 t½: 203, 204, 205, 206, 209, 210, 213, 220, 221 |
| Visit column | "Day 1 … Day 11" is a study day, **not a period** |
| Dose card | 101 A and B 0.5 mg (B is two tablets), A infused over 5 min; 102 0.25 mg; digoxin is neutral (no salt) |
| Absolute F by code | 73.65 % (90 % CI 68.27 – 79.44) |

Renal function groups (by CKD-EPI eGFR), geometric means from the CRO's NCA, and the daily dose that gives an average
steady state of 0.7 ng/mL (dose = 0.7 ng/mL x CL/F x 24 h):

| Group | eGFR range | eGFR mean | CrCl mean | Cmax | AUC0-inf | t½ (h) | CL/F (L/h) | Daily dose (mg) |
|---|---|---|---|---|---|---|---|---|
| Normal | >= 90 | 98 | 124 | 0.89 | 19.0 | 38.8 | 13.12 | 0.220 |
| Mild | 60-89 | 74 | 85 | 1.03 | 24.7 | 47.7 | 10.12 | 0.170 |
| Moderate | 30-59 | 46 | 57 | 0.97 | 33.2 | 69.2 | 7.53 | 0.126 |
| Severe | 15-29 | 20 | 28 | 1.24 | 59.5 | 82.6 | 4.2 | 0.071 |

Ratios to the normal group by code (ANOVA on logs, pooled MSE, 20 df), as the CSR gives them:

| Group | AUC0-inf GMR (%) | 90 % CI (%) | Cmax GMR (%) |
|---|---|---|---|
| Mild | 129.6 | 96.0 – 174.9 | 115.9 |
| Moderate | 174.4 | 129.2 – 235.4 | 109.2 |
| Severe | 312.1 | 231.2 – 421.3 | 140.3 |

CL/F = 1.31 + 0.1058 x CrCl (r² 0.88).
The Cockcroft-Gault CrCl puts these subjects in another class than their eGFR group: 202 (eGFR 51: Moderate; CrCl 60: Mild); 203 (eGFR 93: Normal; CrCl 87: Mild); 204 (eGFR 21: Severe; CrCl 35: Moderate); 205 (eGFR 22: Severe; CrCl 30: Moderate); 206 (eGFR 21: Severe; CrCl 33: Moderate); 215 (eGFR 54: Moderate; CrCl 71: Mild); 216 (eGFR 86: Mild; CrCl 94: Normal).

**Special population — an expected gap, not a guess:** the Data room has no special-population dimension. Its demographics roles are subject, sex, age, weight, height, bmi, race, smoking and group (room_specs.ROLES): serum creatinine, CrCl and eGFR have no role and are not read; `egfr` and `special_population` exist in the intake vocabulary (modeler_intake.fields) but no Data room code uses them; the concentration samples keep no group (clinical.samples_from), so the four groups are one arm unless the group column is read as the treatment; the published study record carries no population_type or special_population (publish._dataset), so MS-01's split would class NRV-DGX-102 PO-IR-FASTED, a healthy study, unless a person marks it renal_impairment on Inputs.

**Urine (101).** fe0–168 by the data: IV 0.593, oral 0.431; renal clearance 93.3 mL/min; truth fe after IV 0.633 (mean of the subjects; typical 0.667). The room reads the file but has no excretion table kind: kept as context.

Dissolution: one profile (6 vessels, USP 1 basket 120 rpm, 500 mL **0.1 N HCl** = pH 1.2 **by convention, not
stated**); f2 does not apply (one product); a Weibull fit of the means gives t50 about
12.8 min, shape 0.9; Q 65 % at 60 min complies.

Drug substance: MW 780.94; **neutral** (no pKa); log P 1.26 (measured); fu 0.71 (29 % bound); B/P about 1.0
(literature, not measured); solubility 0.0648 mg/mL in water **with no pH**; P-gp substrate; 60–70 % unchanged in urine.
Permeability: the drug's Caco-2 value stays the drug's although digoxin is on the lab's reference-compound list (the
product names digoxin); metoprolol and atenolol are the lab's calibration set; a raw cell-assay value is never
PK-Sim's permeability.

Problems the room must raise: **PERSONAL_DATA** (dates of birth in the 102 demographics), the NCA value above, the
permeability guard, the solubility with no pH.

Population: European_ICRP_2002 suggested for both studies (the CSRs' ethnicity names Caucasian first); a sex decision
per study. PK-Sim's population list has no renal impairment database.

"Send to the model" is blocked before the decisions, and **still blocked after them**:

- NRV-DGX-102: the files describe a special population (…): the room does not keep such groups, and one mean over them would be sent as a healthy study and fitted. Not sent from here yet: enter each group's data on Inputs (it is classed apart there, never fitted) (SPECIAL_POPULATION, since 2026-11-29; FINDINGS R8)
- the reference solubility has no pH, until a person enters it

What would go once nothing holds it (FINDINGS G1, fixed 2026-11-29): NRV-DGX-101 arm A as an **IV infusion of 5 min**
(0.5 mg, from "0.5 mg digoxin IV over 5 min"), arm B as an **oral tablet** with its Weibull release (0.5 mg). But
NRV-DGX-102 is held (the room keeps no renal-function groups) and one held study stops the whole send (FINDINGS G3), so
both studies are entered on Inputs for now.

## 2. Start

From the room: applications **APP-08** (the person adds **APP-01**: the room maps renal impairment to APP-08 only);
agency **Health Canada**; formulation type IR tablet; scenarios IV infusion 0.5 mg over 5 min, oral fasted 0.5 mg,
oral fasted 0.25 mg.

## 3. Inputs

Missing whichever way the data arrive: the pKa statement (neutral), the reference solubility's pH, the elimination pathways, NRV-DGX-102's special population (renal_impairment) on its study card. Enter:

- `phys.pka = neutral`: the summary states no ionisable group: filed as phys.pka.neutral (inputs._pka_kind).
- `phys.solubility.ref_ph = 7.0`: neutral, so solubility does not change with pH; 7.0 as the OSP Digoxin model's Reference pH (golden/fixtures/Digoxin-Model.json).
- `elim.renal.gfr_fraction = 1.09`: renal clearance 93.3 mL/min (Ae0-168 / AUC0-t, IV arm, geometric mean) / (fu 0.71 x GFR 120 mL/min) = 1.09: filtration plus net tubular secretion. The OSP model instead keeps GFR fraction 1.0 and adds P-gp in the kidney.
- `elim.hepatic.total.plasma_clearance = 0.74` ml/min/kg: nonrenal clearance = CL(IV) 147.6 - CLR 93.3 = 54.3 mL/min, / mean weight 73.0 kg = 0.74 mL/min/kg (biliary and intestinal secretion included: an approximation filed as total hepatic clearance).
- `elim.fe_urine = 0.59`: Ae0-168 / dose after IV (reference only: a check of the renal pathway, not set in PK-Sim).

## 4. Review & sign

- No analysis template is pinned (APP-08 has none); food effect is **not** in question.
- NRV-DGX-101 A (IV) trains S1 (distribution and clearance), NRV-DGX-101 B (oral) trains S2 (absorption); NRV-DGX-102 cannot train the healthy model: a special population, EXTERNAL for the planned SPECIAL application (S6) or SUPPORTIVE, never INTERNAL.
- Acknowledge at signing: APP-08 is **not supported** (S6 simulates no population other than the studies' own).

## 5. Campaign (expectations, PK-Sim)

| Stage | Expected |
|---|---|
| S0 | PASS once the pKa statement, the solubility pH and the elimination pathways are entered |
| S1 | IV arm A: AUC and t1/2 within band after fitting distribution and clearance; the IV Cmax (the 0.25 h sample, 10 min after a 5-min infusion) may escalate alone: the open question of docs/SME_SIGNOFF.md §1 (short IV infusion Cmax), not a model failure. PK-Sim's partition coefficients from log P 1.26 and fu 0.71 are unlikely to reach a Vss of about 490 L: the OSP Digoxin model gets it with specific binding to ATP1A2 (SpecificBinding, Kd and koff) and a fitted lipophilicity (1.40), so expect S1 to fit or escalate on volume |
| S2 | oral arm B: F about 0.7 and tmax about 1 h after fitting the intestinal permeability |
| S3 | Weibull release from the dissolution (t50 about 13 min): release is not rate-limiting |
| S4 | not achievable: both arms of the only healthy study train S1 and S2 |
| S5 | not achievable: no external healthy study (NRV-DGX-102 is a special population) |
| S6 | APP-08 not run: an acknowledged limitation in the MAP |
| S7 | package with reproduction passed; the limitations list APP-08 |

Sampling: 168 h covers about 4.3 half-lives in healthy adults (0.5 mg: AUC0-inf extrapolated over 20 % in 0 of 24 profiles); 240 h is about 2.9 half-lives in severe impairment, and 0.25 mg with a 0.050 ng/mL LLOQ leaves a short terminal phase: AUC0-inf extrapolated over 20 % in 10 of 24 NRV-DGX-102 subjects. A model is compared on the observed points (AUC0-t), not on extrapolated AUCs.

PK truth (typical): CL 9.0 L/h (renal 6.0, nonrenal 3.0), Vss 490 L
per 70 kg of ideal body weight, F 0.7, fe after IV 0.667; Vss in severe impairment
0.81 x the normal group's (Jusko's relation to CrCl). Achieved in the files (geometric means): IV CL 8.86 L/h,
Vz 495 L, t½ 38.7 h, IV Cmax at 0.25 h 5.39 ng/mL; oral Cmax
2.17 ng/mL at a median 1.0 h; F 73.6 %.
