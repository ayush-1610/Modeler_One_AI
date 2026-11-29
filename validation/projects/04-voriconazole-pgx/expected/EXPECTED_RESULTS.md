# Project 4 — expected results (voriconazole IV and oral, CYP2C19 genotypes, dosing regimen, PMDA)

Every value below is true **by construction**: the generator wrote the files from it. The campaign section holds
**expectations** to confirm on the first PK-Sim run. This project tests what the platform does **not** support yet as
much as what it does: the known gaps below are expected results, not failures.

Score the Data room automatically on the server:

```bash
uv run python -m modeler_project.value_score --root ~/modeler-data/read-root --project <project id> --key validation/projects/04-voriconazole-pgx/expected/value_key.xlsx --source dataroom --tolerance 0.001
```

Expected: 828 of 831 key rows **found**; the
3 AUC0-inf cells written with a footnote mark ("51.98*") read as no value
(**wrong value**: the room's number reader takes no trailing mark, a finding).

and every stage with the checker:

```bash
uv run python validation/check_project.py --project <project id> --expected validation/projects/04-voriconazole-pgx/expected/expected.json
```

## 0. The truth (what the files were generated from)

- Two compartments: V1 70 L, V2 65 L, Q 22 L/h (about 2.1 L/kg).
- Elimination: a linear CYP3A4/2C9 clearance of 4.7 L/h, and one Michaelis-Menten CYP2C19 pathway,
  Km 1.22 mg/L (3.49 µmol/l), Vmax EM 22, IM 11,
  PM 0 mg/h.
- Absorption: ka 1.1 /h after a 0.25 h lag; oral F 0.96 (EM), 0.98 (IM), 0.99 (PM).
- Size: the values are for a 63 kg man; clearances scale by (weight/63)^0.75, volumes by weight/63.
- Between-subject CV: linear CL 30 %, Vmax 35 %, V 20 %, ka 45 %, F 3 %.
- Assay: LC-MS/MS, 7 % proportional error, LLOQ 0.010 µg/mL; concentrations to three significant figures.

SKP-VRC-201, 200 mg: **typical / achieved** (the typical 63 kg subject as sampled; the CRO's geometric means
of the generated subjects; AUC0-inf without the profiles more than 20 % extrapolated):

| Phenotype | Route | Cmax (µg/mL) | tmax (h) | AUC0-inf (µg·h/mL) | t1/2 (h) | CL or CL/F (L/h) |
|---|---|---|---|---|---|---|
| EM | IV | 1.91 / 1.93 | 2 / 2 | 12.4 / 12.8 | 5.4 / 5.4 | 16.2 / 15.6 |
| EM | PO | 1.46 / 1.46 | 1.5 / 2 | 11.7 / 11.6 | 5.4 / 5.5 | 17.0 / 17.2 |
| IM | IV | 2.01 / 1.83 | 2 / 2 | 19.1 / 19.1 | 8.2 / 9.3 | 10.5 / 10.4 |
| IM | PO | 1.59 / 1.47 | 2 / 1.75 | 18.6 / 18.4 | 8.2 / 9.2 | 10.7 / 10.9 |
| PM | IV | 2.12 / 2.1 | 2 / 2 | 42.5 / 37.5 (n = 2) | 20.8 / 20.0 | 4.7 / 5.3 |
| PM | PO | 1.71 / 1.77 | 2 / 1.5 | 42.2 / 36.8 (n = 3) | 20.9 / 18.6 | 4.7 / 5.4 |

PM / EM AUC0-inf (typical): IV 3.43, PO 3.61. Absolute F (achieved, geometric
mean %): EM 90.8, IM 96.0, PM 96.1.

SKP-VRC-202 (400 mg q12h on day 1, 200 mg q12h to day 7): typical troughs days 2–7, then **typical / achieved** day 7:

| Phenotype | Typical troughs d2 · d3 · d4 · d5 · d6 · d7 (µg/mL) | Cmax,ss | AUCτ 0–12 h (µg·h/mL) | Achieved trough d7 | Linear prediction, trough d7 | Typical / linear |
|---|---|---|---|---|---|---|
| EM | 1.39 · 0.766 · 0.621 · 0.59 · 0.583 · 0.582 | 2.01 / 1.78 | 14.2 / 9.5 | 0.247 | 0.459 | 1.27 |
| IM | 2.17 · 1.67 · 1.48 · 1.41 · 1.38 · 1.37 | 2.87 / 2.77 | 24.5 / 23.5 | 1.39 | 0.951 | 1.44 |
| PM | 3.09 · 2.94 · 2.87 · 2.84 · 2.83 · 2.82 | 4.35 / 5.27 | 42.2 / 51.3 | 3.63 | 2.83 | 1.0 |

The "linear prediction" superposes the clearance the 200 mg oral dose shows: EM and IM accumulate **more than linear**
(trough 1.27× and 1.44× the linear prediction: CYP2C19 saturates); PMs accumulate most (troughs about
3 µg/mL) but, in this truth, linearly (1.0×): their only pathway is the linear one.

## 1. Data room

| What | Expected |
|---|---|
| Files | 13 delivered, **13 read**; the genotyping lab's signed summary is a scan: **read by OCR** |
| Question card | products Voriconazole for Intravenous Infusion 200 mg 'SKP' and Voriconazole Tablets 200 mg 'SKP', both role **other** (no test/reference comparison); regulator **PMDA** |
| Applications decision | suggested **`ddi_victim+ddi_perpetrator`**: the card names CYP2C19, and the phrase table reads `CYP\w*` as a DDI. **A misread**: the room has no pharmacogenomics or regimen application. Choose **`none`** ("None of these (core items only)", reason "Better suited to the question"): APP-01 on Start |
| Study SKP-VRC-201 | two-period crossover, single dose; arms **IV** and **PO** (role other; the synopsis and each listing page define the codes, else the room proposes IV = the infusion, PO = the tablet: right); sets dosed **16**, completed **16**, modeling **16**, AUC **16**, client's PK set **16**; nobody excluded; the room's plan marks both arms **verification** (no reference product); BE not computed (no test/reference) |
| Study SKP-VRC-202 | multiple dose: **MULTIPLE_DOSE** ("each day … is its own profile"); occasions days 2–7, the room's plan names them by **day** ("SKP-VRC-202 day 7 (N = …)") |
| SKP-VRC-202 days as treatments (a finding) | the days become the study's treatment codes, and with two products on the card the room asks what each stands for (`treatment-product:SKP-VRC-202:2` … `:7`), proposing the card's products in turn: **days 2, 4, 6 the IV product**, 3, 5, 7 the tablet. Choose the tablet for every day |
| SKP-VRC-202 day-2 flag (a finding) | **FLAG_PREDOSE** on day 2 for all 12 subjects ("pre-dose … is 100.0 % of its Cmax … carry-over or an earlier dose"): day 2 is the data's first day, so its trough is not exempt as a later day's is |
| SKP-VRC-202 sets (a finding) | dosed **12**, completed **12**, modeling **0**: each trough day is a profile with one sample at its day's nominal 0 h, not counted as after the dose, so every subject reads "every sample below the LLOQ in period 2, 3, 4, 5, 6: a possible non-absorber or dosing error". The troughs are quantified. Choose the **completed** set (12) |
| BLQ | the listing and the workbook write **"ND"**, defined in each footnote as not detected, below 0.010 µg/mL: read as **below the LLOQ**, never as a missing sample. "ND" is a default missing-sample marker: if the agent leaves it there, the room raises **MARKER_IS_BELOW_LLOQ** |
| Client's NCA | reproduced with **linear-up/log-down on nominal times**: 189 values compared (Cmax, tmax, AUC0-t, AUC0-inf, λz, t½ of 32 profiles, less the starred cells), **all reproduced**. The AUC0-inf (and CL, Vz) of the profiles more than 20 % extrapolated are written with a footnote mark (**"51.98*"**): the room's number reader takes no footnote mark, so they are **not compared** (a finding); the value scorer reads them as the file writes them |
| NCA flags | FLAG_AUC_EXTRAPOLATED for 1001 period 1 (PO, 26.8 %), 1001 period 2 (IV, 29.2 %), 1016 period 1 (IV, 22.8 %); FLAG_TERMINAL_SPAN for 1001 period 1 (PO, 0.96 half-lives), 1001 period 2 (IV, 0.83 half-lives) (by the generator's λz; the room's own choice may differ near the limits) |
| Carry-over | a quantifiable period-2 pre-dose value after the 7-day washout: subject 1001 period 2 (IV): 0.0136 µg/mL, 0.61 % of its Cmax; under the 5 %-of-Cmax rule, so **no FLAG_PREDOSE** |
| Genotype | **no genotype dimension** (an expected gap): the listing's CYP2C19 column is at most a table's group and is not used; each arm's mean pools EM, IM and PM. Groups by construction: SKP-VRC-201: EM 1003, 1004, 1006, 1007, 1010, 1014; IM 1005, 1008, 1009, 1011, 1012, 1015; PM 1001, 1002, 1013, 1016. SKP-VRC-202: EM 2002, 2003, 2010, 2012; IM 2001, 2006, 2007, 2009; PM 2004, 2005, 2008, 2011 |
| Phenotype typo | the genotyping workbook calls subject **1008** (*1/*3) **PM**; the listing, the NCA and the scanned summary's counts say IM (the truth). The room cannot catch it (no genotype dimension): **a person's check** |
| Population | decision **population:<study>** (on Inputs) suggests **Japanese_Population** ("Japanese"): the subjects are Japanese. All men: no sex decision |
| Route rows | each arm's own: IV **Intravenous infusion, 120 min** ("a 2-h infusion"), PO **Oral (tablet)** (FINDINGS R4, fixed 2026-11-29) |
| Dissolution | one profile (6 vessels, 0.1 N HCl, USP 2, 50 rpm, 900 mL): **f2 does not apply** (one product); "0.1 N HCl" is pH 1.2 **by convention, not stated**; very rapid release (≥ 85 % in 15 min) |
| Drug substance | MW **349.31** (free base, no salt); pKa **1.76** (base); log P **1.8**; fu **0.42**; blood-to-plasma about 1 (**literature, not measured**); solubility 0.71 (water, no pH), 2.9 (0.1 N HCl), 0.72 (pH 4.5), 0.70 mg/mL (pH 6.8); CYP2C19 (major), CYP2C9, CYP3A4 named, **no Km or Vmax**; the N-oxide not measured |
| Data requests | none certain (a finding): the checklist counts a field's presence, so the qualitative metabolism statement covers "In vitro intrinsic clearance … with Km and Vmax where saturable", and the listing covers the actual sampling times. The room should ask for the CYP2C19 kinetics and the actual times |

**"Send to the model" stays blocked**, before and after every decision: both studies are **held back for their
genotype groups** (`GENOTYPE_GROUPS`, since 2026-11-29):

- `SKP-VRC-201: the files describe genotype groups (…): the room does not keep such groups, and one mean over them would be sent as a healthy study and fitted. Not sent from here yet: enter each group's data on Inputs (it is classed apart there, never fitted)`
- `SKP-VRC-202: the files describe genotype groups (…): the room does not keep such groups, and one mean over them would be sent as a healthy study and fitted. Not sent from here yet: enter each group's data on Inputs (it is classed apart there, never fitted)` (behind it, the multiple-dose rule)

The room keeps no genotype groups, so one mean over EM, IM and PM would be sent as a healthy study and fitted, where
MS-01 classes genotype studies apart (PGX). The IV arm itself would now go (an IV infusion of 120 min, FINDINGS G1).
Any block stops the whole send, so **nothing reaches Inputs from the Data room** for this delivery: expected (FINDINGS
R8: genotype groups; G2: multiple dose; G3: one held study holds the send).

## 2. Start

The room's draft is **APP-01** (from "none"); add **APP-05 pharmacogenomics** and **APP-18 dose and regimen** (the room
has neither). Agency **PMDA**. Formulation types **immediate-release tablet** and **solution** (the infusion). Scenarios
from the room's arms: check that the SKP-VRC-201 PO arm is oral and the IV arm an IV infusion of 120 min (the room
takes one route per study). Add the regimens asked about: IV 6 mg/kg q12h ×2 then 4 mg/kg q12h; oral 300 mg q12h ×2 then
200 mg q12h (APP-18: not simulated). Populations: healthy Japanese men (Japanese_Population, male), and genotype
CYP2C19 EM / IM / PM.

## 3. Inputs

Missing (the S0 gate), since the send is blocked: every compound value and an elimination pathway. Enter (source: the
file named, or the literature):

| Target | Value | Unit | Why |
|---|---|---|---|
| `phys.mw` | 349.31 | g/mol | drug substance summary |
| `phys.logp` | 1.8 | — | drug substance summary (octanol/water) |
| `phys.pka.base.0` | 1.76 | — | drug substance summary: weak base |
| `bind.fu` | 0.42 | fraction | drug substance summary (58 % bound) |
| `phys.solubility.ref` | 0.7 | mg/ml | drug substance summary, phosphate buffer pH 6.8 (the water value states no pH) |
| `phys.solubility.ref_ph` | 6.8 | — | its pH |
| `dist.bp_ratio` | 1.0 | — | about 1, published literature (not measured by the sponsor): a reference value |
| `elim.hepatic.CYP2C19.vmax_recombinant` | 1.19 | pmol/min/pmol rec. enzyme | not in the delivery (qualitative only): the OSP library's voriconazole model, data source 'Bhara et al 2011'; source: the literature |
| `elim.hepatic.CYP3A4.vmax_recombinant` | 2.12 | pmol/min/pmol rec. enzyme | not in the delivery (qualitative only): the OSP library's voriconazole model, data source 'VM 2.12 KM 15'; source: the literature |
| `elim.hepatic.CYP2C19.km` | 3.5 | µmol/l | as above (the OSP model, 'Bhara et al 2011'); 3.5 µmol/l is the truth's Km 1.22 mg/L for CYP2C19 |
| `elim.hepatic.CYP3A4.km` | 15.0 | µmol/l | as above (the OSP model, 'VM 2.12 KM 15') |

The delivery names the CYP pathways **only qualitatively**: the kinetics are the OSP library's published voriconazole
model (`services/engine-worker/golden/fixtures/Voriconazole-Model.json`, process `rCYP450_MM`). Inputs' pathway list
offers `elim.hepatic.<enzyme>.km` and `.vmax` (MetabolizationSpecific_MM, µmol/l/min); if it does not offer the
recombinant-enzyme form (`vmax_recombinant`), say so: a finding.

**The studies, another way.** Inputs' "+ Add data" with the client data template (Studies and PK_Individual sheets),
from the listing, one Studies row per arm:

- `SKP-VRC-201-IV`: route iv_infusion, infusion_time_min 120, 200 mg, SD, solution, fasted; the **EM subjects only**
  (1003, 1004, 1006, 1007, 1010, 1014), **genotype left empty** so MS-01 classes it IV-SD (any genotype makes a
  study PGX, never fitted);
- `SKP-VRC-201-PO`: route oral, 200 mg, SD, ir_tablet (Voriconazole Tablets 200 mg 'SKP', lot VT-2408), fasted; the same EM subjects;
- the IM and PM arms with their genotype: PGX, external for APP-05, which no stage runs (unused);
- the study card's individual (D-29): **Japanese_Population, MALE**, age 31.5 years
  (20–39), weight 61.9 kg, height 173.8 cm (the EM subjects);
- **SKP-VRC-202 cannot be entered as dosed through the template** (one dose per arm, no loading phase). Only the studies
  upload (`POST /projects/{id}/studies`, `dose_phases`: 400 mg ×2 q12h from 0 h, then 200 mg ×11 q12h from 24 h; times
  after the first dose: day d's trough at 24·(d−1) h, the day-7 profile at 144 + t h) carries it, outside the UI; a PM
  group would also need `inactive_processes` for the CYP2C19 process.

## 4. Review & sign

- No application is pinned (no template runs for APP-01, APP-05 or APP-18); food effect is **not** in question.
- Roles (studies entered as above): SKP-VRC-201 IV (EM) **S1**, PO (EM) **S2**; IM and PM arms **PGX**; SKP-VRC-202
  not in the plan.
- Acknowledge the warnings "APP-05 pharmacogenomics: not supported yet — S6 simulates no genotype other than the
  studies' own" and "APP-18 dose and regimen: not supported yet — S6 does not simulate the brief's prediction regimens
  yet": both become MAP limitations.
- Limitations include "Only one IV-SD study" and "Fasted oral data cover a single dose level": **one dose level** (200 mg),
  so the CYP2C19 nonlinearity (Km and Vmax) is not identifiable from the SD data; the troughs that show it are not in
  the plan.

## 5. Campaign (expectations, PK-Sim)

| Stage | Expected |
|---|---|
| S0 | PASS once the compound values and the CYP2C19 and CYP3A4 kinetics are entered (none is in the delivery as a number) |
| S1 | PASS or ESCALATED: AUC and t1/2 of the EM IV arm in band expected; IV Cmax at the end of a 2-h infusion is the SME's open question (docs/SME_SIGNOFF.md §1: S1 escalated on IV Cmax for itraconazole, verapamil and dapagliflozin); Km and Vmax from one dose level may correlate (> 0.95) |
| S2 | PASS (the EM oral arm; absorption fitted; AUC and Cmax within 1.25-fold) |
| S3 | not achievable: no fed or formulation study (the tablet's release from its dissolution) |
| S4 | PASS |
| S5 | not achievable: no external study (SKP-VRC-202 not in the plan; PGX arms validate S6) |
| S6 | runs sensitivity and uncertainty only: no template for APP-05 or APP-18 |
| S7 | package with the acknowledged limitations; reproduction passed |

Not answered by the campaign: the question itself (PM exposure at the approved regimens, a PM dose): APP-05 and APP-18 are limitations; a PM simulation needs the CYP2C19 process left out (inactive_processes), which only the studies upload sets.
