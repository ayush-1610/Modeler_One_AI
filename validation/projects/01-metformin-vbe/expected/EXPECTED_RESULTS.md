# Project 1 — expected results (metformin HCl, site change, VBE)

Every value below is true **by construction**: the generator wrote the files from it. The campaign section holds
**expectations** to confirm on the first PK-Sim run; after an approved run, its numbers become this project's
regression baseline.

Score the Data room automatically on the server:

```bash
uv run python -m modeler_project.value_score --root ~/modeler-data/read-root --project <project id> --key validation/projects/01-metformin-vbe/expected/value_key.xlsx --source dataroom --tolerance 0.001
```

and every stage with the checker:

```bash
uv run python validation/check_project.py --project <project id> --expected validation/projects/01-metformin-vbe/expected/expected.json
```

## 1. Data room

| What | Expected |
|---|---|
| Files | 12 delivered: 11 read (the scanned CoA by OCR); the cover e-mail (.eml) **unsupported**, and the room asks for its attachments instead |
| Question card | products: site-B tablet = **test**, site-A tablet = **reference**; regulator **FDA**; approach PBBM / VBE |
| Applications decision | suggested **PBBM, bridging and virtual BE** (APP-11 + APP-14) |
| Study HGL-MET-101 | 2x2 crossover, oral, fasted; arms **T = test**, **R = reference** |
| Analysis sets | dosed **24**, completed **23**, the CSR's statistical set **22** |
| Excluded | **014** withdrew after period 1; **007** vomited 1.2 h after the test tablet (period 2) |
| LLOQ / analyte / matrix | 10.0 ng/mL / metformin / plasma |
| Client's NCA | found as linear-up/log-down on actual times; **one value not reproduced**: subject 011 period 1 AUC0-inf (client 5037.2, the data give 4890.5: a +3 % typing error) |
| Dose card | 500 mg is the **hydrochloride**: PK-Sim's dose is the free base, **389.9 mg** |

BE computed by code from the concentrations (n = 22):

| Metric | GMR (%) | 90 % CI (%) | CVw (%) |
|---|---|---|---|
| Cmax | 99.56 | 91.9 – 107.85 | 15.4 |
| AUC0-t | 98.67 | 94.18 – 103.39 | 9.0 |
| AUC0-inf | 99.16 | 94.24 – 104.33 | 9.8 |

The CSR's table (from the CRO's NCA, the typing error included); the room must say **reproduced within 0.5 pp**:

| Metric | GMR (%) | 90 % CI (%) |
|---|---|---|
| Cmax | 99.56 | 91.9 – 107.85 |
| AUC0-t | 98.67 | 94.18 – 103.39 |
| AUC0-inf | 99.28 | 94.4 – 104.41 |

Dissolution: 6 profiles (2 tablets x 3 media, 12 vessels); "0.1 N HCl" is pH 1.2 **by convention, not stated**.

| Medium | f2 | Why |
|---|---|---|
| 0.1 N HCl | — | both release 85 % or more within 15 min: f2 not needed |
| Acetate buffer pH 4.5 | — | both release 85 % or more within 15 min: f2 not needed |
| Phosphate buffer pH 6.8 | — | both release 85 % or more within 15 min: f2 not needed |

Drug substance: MW 165.62 (HCl) and 129.16 (base); pKa 12.4; log P −1.43; fu 1.0; solubility water 350 mg/mL and
"> 300 mg/mL" (a lower bound) at pH 1.2, 4.5 and 6.8.

Problems the room must raise: **PERSONAL_DATA** (initials in the demographics listing), **LOT_CONFLICT** (the protocol
synopsis writes T-2317, every other file T-2311), the NCA value above, and the permeability guard (a raw Caco-2 value
with no reference compounds is never PK-Sim's permeability).

Data requests expected: the **blood-to-plasma ratio** (the cover e-mail says it was never measured) and permeability
with reference compounds (or the value labelled fitted).

"Send to the model" is blocked until the decisions are taken, then not blocked.

## 2. Start

Drafted from the room: applications APP-11 + APP-14; agency FDA; formulation type IR tablet; scenario oral, fasted,
500 mg.

## 3. Inputs

After the send, the only compound value still missing is **an elimination pathway**. Enter
`elim.renal.gfr_fraction = 4.25` (renal clearance 510 mL/min divided by fu 1.0 x GFR 120 mL/min: filtration plus
active secretion), source: the drug substance summary.

## 4. Review & sign

- The **vbe-crossover** application is pinned; food effect is **not** in question.
- The VBE panel suggests TEST = the site-B tablet, reference = the site-A tablet, and the observed BE from the room.
- Limitations include "No IV-SD study", the single dose level, and the room's decisions.
- Give what is never defaulted: intra-subject variability (e.g. `Organism|Lumen|Stomach|Gastric emptying time`, CV
  30 %, source: the literature you cite), 24 subjects per trial, 100 trials, a seed, a PoS threshold of 0.8.

## 5. Campaign (expectations, PK-Sim)

| Stage | Expected |
|---|---|
| S0 | PASS |
| S1 | not achievable (no IV study): distribution and clearance identified from oral data |
| S2 | PASS: AUC and Cmax within 1.25-fold of observed after fitting absorption |
| S3 | PASS: each tablet's Weibull release from its dissolution |
| S4 | PASS |
| S5 | not achievable (no external study) |
| S6 | VBE: Cmax GMR 93–108 %, AUC GMR 94–106 %, PoS ≥ 0.8; **VALIDATED** (observed GMRs inside the simulated 5–95 %) |
| S7 | package released, reproduction passed |
