# Project 2 — expected results (dapagliflozin 10 mg tablet, food effect, EMA)

Every value below is true **by construction**: the generator wrote the files from it. The campaign section holds
**expectations** to confirm on the first PK-Sim run; after an approved run, its numbers become this project's
regression baseline.

Score the Data room automatically on the server:

```bash
uv run python -m modeler_project.value_score --root ~/modeler-data/read-root --project <project id> --key validation/projects/02-dapagliflozin-food/expected/value_key.xlsx --source dataroom --tolerance 0.001
```

and every stage with the checker:

```bash
uv run python validation/check_project.py --project <project id> --expected validation/projects/02-dapagliflozin-food/expected/expected.json
```

## 1. Data room

| What | Expected |
|---|---|
| Files | 12 delivered: 11 read (the scanned meal record by OCR); the cover e-mail (.eml) **unsupported**, and the room asks for its attachments instead |
| Same content | the protocol synopsis as Word and as PDF: one content. The exact-text check is expected **not** to pair them today (the PDF's text carries the page header and footer); the facts of both must agree |
| Question card | one product, **Dapagliflozin 10 mg film-coated tablets** (the reference of the work); regulator **EMA**; approach PBPK / PBBM, food effect. The 5 mg strength is the prediction's target, not a product of the card |
| Applications decision | suggested **PBBM, bridging and virtual BE + Food effect** (`pbbm_bridging_vbe+food_effect`): APP-11 + APP-14 + APP-12 on Start, where APP-14 is removed |
| Study LMR-DAP-104 | 2x2 crossover, oral; arms **A = fasted**, **B = fed** (defined only in the protocol and the CSR), both the one product (role reference) |
| Analysis sets | dosed **18**, completed **17**, the CSR's food-effect statistical set **16** |
| Excluded | **1011** discontinued after period 1 (AE: no fed period), out of the modeling set; **1006** ate about 60 % of the breakfast (PD-02): out of the client's statistical set by the protocol's 90 % rule, but it completed both periods and stays in the modeling set |
| Analysis set decision | suggested the modeling set (17); **choose the client's statistical set (16)**, "Better suited to the question": the fed mean must not hold 1006's partial meal. Each arm then has n = 16 |
| Flags (kept) | FLAG_SAMPLE_WINDOW (warning, kept): 1001 P1 0.5 h (+6 min); 1002 P1 0.5 h (+6 min); 1009 P1 0.75 h (+6 min); 1012 P1 0.75 h (+6 min); FLAG_TERMINAL_SPAN (warning, kept): 1006 P1 (t1/2 23.2 h); 1015 P1 (t1/2 18.2 h) |
| Concentrations | long CSV, `;` and decimal commas, a byte-order mark, times in **minutes**, pre-dose actual times negative, "<LLOQ" (34 after the dose, mostly the fed lag), one sample **NS** (1014 period 1, 960 min) |
| LLOQ / analyte / matrix | 0.20 ng/mL / dapagliflozin / plasma |
| Client's NCA | a line per parameter (CDISC codes); found as **linear trapezoidal on actual times**; every value reproduced |
| BE by code | **not computed**, a known gap (BE_NOT_COMPUTED, info): two food states of one product, no test and reference |
| Dose card | 10 mg as written, "equivalent to 10 mg dapagliflozin" (12.30 mg of the propanediol monohydrate): PK-Sim's dose is **10 mg**. 12.30 mg, or 8.13 mg (10 mg taken as the solvate's), is a defect |

The fed/fasted ratios by construction, on the client's statistical set (n = 16: subjects 1001-1005, 1007-1010 and 1012-1018),
equal to the CSR's table (the CRO's NCA holds no error):

| Metric | B/A (%) | 90 % CI (%) | CVw (%) |
|---|---|---|---|
| Cmax | 54.06 | 50.01 – 58.44 | 12.6 |
| AUC0-t | 97.16 | 94.13 – 100.29 | 5.1 |
| AUC0-inf | 97.52 | 94.47 – 100.66 | 5.1 |

Median tmax shift (B − A): **+1.47 h**. Had 1006 been kept (n = 17), against the protocol:

| Metric | B/A (%) | 90 % CI (%) |
|---|---|---|
| Cmax | 55.34 | 50.84 – 60.24 |
| AUC0-t | 97.34 | 94.49 – 100.29 |
| AUC0-inf | 97.84 | 94.92 – 100.85 |

Meals the send should place: the high-fat breakfast at **−0.5 h on arm B only**; the standard lunch at **4 h** and the
dinner at **10 h on both arms** (A: [4.0, 10.0]; B: [-0.5, 4.0, 10.0]). Not meal times: "eaten
within 25 minutes" (the breakfast's duration) and "an overnight fast of at least 10 hours" (the fast before dosing). One
template per study (the meal decision's, proposed on Inputs): lunch and dinner share it (publish.py's known gap).
Breakfast 950 kcal: 55 g fat, 35 g
protein, 75 g carbohydrate. Water 240 mL: 3.338 mL/kg
(240 mL / the modeling set's mean weight 71.9 kg (17 subjects)).

Dissolution: 5 profiles of batch D10-0425 (6 vessels; times down, vessels across, then the lab's Mean, SD and %RSD, which
are not vessels). 900 mL for the compendial media, 500 mL for FaSSIF and FeSSIF. FaSSIF and FeSSIF are written without
their pH: **6.5 and 5.0 by convention**, to confirm. Very rapid (≥ 85 % at 15 min): 0.1 N HCl (pH 1.2) yes, Acetate buffer pH 4.5 yes, Phosphate buffer pH 6.8 yes, FaSSIF yes, FeSSIF no. One product: no f2.

Drug substance: MW 408.87 (dapagliflozin) and 502.98 (the propanediol monohydrate, a solvate, not a salt); pKa 12.6
**acidic** (neutral in the gut, not a weak base); log P 2.67; fu **0.09** (written beside "91 % bound"); blood-to-plasma 0.9; solubility (mg/mL) 0.1 N HCl 0.24; Acetate buffer 0.23; Phosphate buffer 0.22; Purified water 0.22; FaSSIF (pH 6.5) 0.31; FeSSIF (pH 5.0) 0.48;
particle size d10/d50/d90 4.1/17.8/46.3 µm (laser diffraction); Caco-2 8.9 × 10⁻⁶ cm/s with atenolol 0.35 and
propranolol 26.5 (the reference compounds); UGT1A9 to the 3-O-glucuronide, under 2 % unchanged in urine; IV clearance
207 mL/min and Vss 118 L from the literature (no IV data in the delivery).

Watch (each a defect if it happens): fu 0.09, never 0.0009 (a fraction beside '91 % bound'); PK-Sim dose 10 mg, never 12.30 mg (the solvate's) nor 8.13 mg (10 mg converted as if the solvate's); no meal at +0.42 h ('eaten within 25 minutes') and the 10 h dinner on both arms ('an overnight fast of at least 10 hours' is no meal); 1006 in the completed set (17): only the statistics leave it out; the individual's mean weight 71.9 kg (the listing's 17 modeling subjects, decimal commas); 72.0 kg is the CSR's all-subject mean, a fallback that shows the listing's decimal-comma weights were not read (assemble._demographics reads numbers without the table's decimal comma); APP-14 removed on Start: no vbe-crossover template for a one-product question.

Problems the room must raise: BE_NOT_COMPUTED (info); the permeability guard (a Caco-2 value is never PK-Sim's
permeability; its reference compounds are evidence for a calibration); the media by convention. It must **not** raise
PERSONAL_DATA (the listing holds no initials or dates of birth), LOOKS_SIMULATED, a lot conflict (D10-0425 everywhere), a
dose-basis problem, or an NCA difference.

Data requests expected: surface solubility; permeability through the laboratory's calibration (or labelled fitted). A
person adds one the drafts cannot know: the 5 mg strength's composition and dissolution (the waiver is for it; only the
10 mg batch is delivered).

"Send to the model" is blocked until the decisions are taken (and Start is finished), then not blocked.

## 2. Start

Drafted from the room: applications APP-11 + APP-12 + APP-14; **remove APP-14** (no test and reference: the vbe-crossover
template would be pinned with nothing to compare), leaving APP-11 + APP-12. Agency EMA; formulation type IR tablet;
scenarios oral fasted 10 mg and oral fed 10 mg.

## 3. Inputs

Sent: MW 408.87 g/mol, pKa 12.6 (acidic), log P 2.67, solubility 0.22 mg/ml at pH 7.0 (the row a person chooses), fu 0.09,
blood-to-plasma 0.9; no permeability (the Caco-2 value is kept as evidence).

After the send, the only compound value still missing is **an elimination pathway**. Enter
`elim.hepatic.total.plasma_clearance = 2.82 ml/min/kg`: IV plasma clearance 207 mL/min (literature, the CMC summary) x (1 - fe 0.02; under 2 % excreted unchanged) = 202.9 mL/min hepatic, divided by the simulated individual's weight, the LMR-DAP-104 modeling set's mean 71.9 kg (17 subjects); with another weight on Inputs, 202.9 / that weight. Source: the drug substance and CMC summary
(literature), entered by hand.

If the requirement list asks for it (APP-12): `food.fed_solubility_factor = 1.55` (FeSSIF 0.48 / FaSSIF 0.31 mg/mL; the requirement list asks for it under APP-12, but it has no PK-Sim path (TO_HARVEST): evidence, it changes no split (food effect already keeps the fed arm external)).

Confirm the room's proposals on Individuals: population European_ICRP_2002, sex MALE (13 men and 4 women in the modeling set), meal
template "Meal: High-fat breakfast (Human)".

## 4. Review & sign

- Food effect **is** in question; no application template is pinned (once APP-14 is removed).
- Arm A (fasted) trains S2; arm B (fed) is external, judged at S5 as its own group (MS-01 rule 5: no fed parameter
  fitted).
- Limitations include "No IV-SD study", the single fasted dose level, "APP-12 food effect: partly supported — fed studies
  are judged at S5 as their own group; the S3 fed fit has no engine path yet", and the room's proposals chosen on Inputs.

## 5. Campaign (expectations, PK-Sim)

| Stage | Expected |
|---|---|
| S0 | PASS once the hepatic plasma clearance is entered |
| S1 | not achievable (no IV study): the literature clearance is an input, not a dataset |
| S2 | PASS: arm A's AUC and Cmax within 1.25-fold of observed after fitting absorption |
| S3 | PASS: the tablet's Weibull release (very rapid in the compendial media); no fed fit (no engine path) |
| S4 | PASS |
| S5 | arm B predicted with PK-Sim's high-fat meal: AUC ratio expected 90–110 %, Cmax ratio 40–85 % (observed 54.06 % and 97.52 %), tmax later by 0.5–3.0 h (observed +1.47 h) |
| S6 | PASS: sensitivity and prediction intervals of the internal studies; no template runs for APP-12 (the 5 mg fed prediction is a scenario a person adds) |
| S7 | package released, reproduction passed |

PK-Sim's high-fat breakfast template delays gastric emptying and changes the fluids and bile salts; for this neutral, soluble, rapidly dissolving drug the delay should lower Cmax and leave AUC close to fasted. Whether it reproduces a Cmax fall of about half is not known before the run; a smaller predicted fall is a model limitation to report at S5, not a data problem. The OSP reference model (golden/fixtures/Dapagliflozin-Model.json) holds a fed simulation with the same template ('PO SD 250 mg fed (perm)').
