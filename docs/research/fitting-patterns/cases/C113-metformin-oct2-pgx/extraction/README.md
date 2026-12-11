# C113 / C114 extraction record (FS-02b, 2026-12-11, UNVERIFIED)

One record for both metformin cases (same paper: Hanke 2020, PMID 32449077; article `../sources/PMC7658088.xml`, ESM
`../sources/40262_2020_896_MOESM1_ESM.pdf`). "ESM p." is the ESM's printed page (= PDF page); the article XML has no
page numbers, so main-text references name the section. This folder is **FS-internal and never given to the strategist**
(FS-03 passes neither `extraction/` nor `sources/`); it names which data the paper fitted, but holds no fitted value.

## What is in each case
| | C113-metformin-oct2-pgx (development) | C114-metformin-renal (evaluation, held out) |
|---|---|---|
| Arms (data files) | 53: 5 healthy IV, 37 healthy oral (Table S2.2.1; plasma and, where plotted, whole blood), 11 SLC22A2 genotype arms (Table S5.2.1) | 20: 5 Sirtori 1978 IV CKD3A-5 patients, 3 Dissanayake 2017, 3 Lalau 2018, 3 × 2 Sambol 1995 CKD2 / 3B / 4 (plasma, whole blood), 3 healthy reference arms |
| Evidence roles | the paper's own labels: 15 training → development, 38 test → evaluation | 6 training (Sirtori IV CKD and healthy IV) → development, 14 test → evaluation |
| Data | ESM Figs S2.4.1, S2.4.2, S5.3.1 (pp. 11-15, 72): 641 mean points, 272 with SD | ESM Fig S8.4.1 (pp. 93-94): 210 points, 47 with SD |
| Inputs (case.yaml) | ESM Table S2.3.1 literature column (MW, pKa, solubility, logP, fu, transporter Km and the PMAT Hill coefficient, fasted tablet Weibull from in vitro data), literature statements of the Introduction | C113's inputs plus haematocrit factors per CKD stage (ref [87]), CKD stage GFR ranges |
| Not given | transporter kcat, measured permeabilities, fed dissolution, a B/P value, assay / LLOQ | the same; the Lalau 2018 evening dose |
| Answer (`answer/`) | every "Optimized" value of Table S2.3.1, the "Assumed" / "Calculated" model choices, GMFE and DGI results | the GFR-dependent uptake inhibition fitted to Sirtori, the intact-nephron scaling, basolateral permeability hypothesis, CKD4-5 induction, dose recommendations, MRD / GMFE |

Split of inputs and answers (brief difference 1): a value the ESM marks "Optimized" went to `answer/`; "Assumed" and
"Calculated" (PK-Sim) values are model choices, also `answer/`; the literature value printed next to an optimised one
(PMAT Km 1320 µmol/l) and the literature PMAT Hill coefficient (2.64; the model uses another value, blinded) are inputs.
**One fitted value cannot be blinded:** the optimised fed Weibull time prints the same number as the fasted literature
input (Table S2.3.1); the input stays, labelled as the fasted in vitro value.

## Open points for the owner
1. **Snapshot data (brief difference 4).** The OSP library snapshot (`services/engine-worker/golden/fixtures/Metformin-Model.json`)
   holds the authors' observed data. FS read one arm only, to cross-check: Stopfer 2016, 500 mg tablet (ESM Fig S2.4.2 e).
   Result: all 12 times identical; concentrations within 0.03 % (digitised / snapshot 1.0000-1.0003); SDs identical to
   4 digits. Nothing from the snapshot was copied. Note: the snapshot names this arm "po 390 mg" (the metformin base
   equivalent) where the paper prints 500 mg; whether the paper's doses are the hydrochloride salt is not stated in the
   paper or the ESM. Reading the snapshot's arm names (for this note only) shows the same pattern for other oral arms
   (0.78 × the printed dose), Sirtori 1978 IV as 723 mg for the printed 1000 mg, and the Sambol 1996a high dose as
   0.78 × 2550 mg (not 2250 mg); these are in `answer/` only. `case.yaml` says the dose form is not stated (UNVERIFIED).
   The owner decided (2026-12-11) that snapshot data are a cross-check only, never a replacement. **Question:**
   should the case tell the strategist the dose form (salt or base), which the paper does not state?
2. **Duplicated data.** Two healthy arms are the same data as two genotype arms: `wang2008-po-500mg` = `wang2008-po-500mg-808GG`
   (11 of 12 points identical to 4 digits; the genotype panel has one more point at 146.5 h) and `chen2009-po-tab-850mg` =
   `chen2009-po-tab-850mg-808GG` (9 points identical). Both pairs are kept as the paper shows them (all four are test arms).
   FS-03 should fit / score each once; the owner picks which copy.
3. **Sambol 1996b, 850 mg (all training).** Table S2.2.1 lists one solution (fasted) and two tablet (fed) rows; the figure
   has two panels without and one with "(fed)" (ESM p. 14, u, v, w). The panel-to-row mapping is not stated, so
   panels u and v have formulation and food "not determinable". Role is unaffected (all training).
4. **Sambol 1996a high dose:** the figure title says 2250 mg (ESM p. 15, ai), Table S2.2.1 says 2550 mg; the main text
   and abstract give the range as up to 2550 mg. Recorded with both values; not resolved.
5. **Sirtori 1978 CKD3A patients (C114).** Two CKD3A patients (CLCR 34 or 45 ml/min; weight 53 or 67 kg) are panels b
   and c of ESM p. 93; the ESM does not say which is which. Both recorded with both possibilities.
6. **Lalau 2018 (C114):** "morning dose 500 mg, evening dose dependent on CKD stage" (Table S8.2.1 footnote a); the
   evening dose is not given. Main text Fig 6b plots these arms from 672 h. FS-03 must record what the strategist
   assumes; the criteria comment proposes "not expressible" handling (owner decides).
6b. **Wang 2008 regimen (C113):** all four Wang 2008 arms (808GG / GT / TT and the healthy duplicate) are plotted from
   about 146 h (ESM pp. 12, 72) while Table S5.2.1 gives a single 500 mg dose; the dosing before 146 h is not given.
   The 808TT arm is one of the two arms the paper fitted the 808T OCT2 turnover to. The criteria comment proposes
   "not expressible" handling if the regimen cannot be reconstructed (owner decides).
7. **Coverage tags.** C113 gains `food`: the case holds fed tablet studies (one training, seven test) and the paper fits the
   fed dissolution to Sambol 1996b (FS proposal; revert if the owner prefers the gap-search tags). `IR/XR` is not added:
   solution and tablet arms exist, but no study compares them head to head except Sambol 1996b, whose panels cannot
   be matched to formulation (point 3). C114 keeps `renal`, `transporter`.
8. **Name spellings** differ between figures and tables (Oh 2015 / 2016, Gustler / Gusler, Dissayanake / Dissanayake,
   Caille / Caillé; main text Fig 2 says "Di Cicco 2000", the ESM "DiCicco 2014"). Study ids use the table spelling;
   legends are kept as printed in each study's `design`.
9. **Criteria** follow the owner's acceptance rule of 2026-12-11 (|PE| < 10 % for AUC and Cmax of every arm,
   `pe_limit_pct: 10`), which replaced the paper's own GMFE ≤ 2 while this task ran. The paper's own predictions miss
   10 % on many arms (its tables are in `answer/`); the M15 ratings (C113 medium, C114 high) are FS proposals. The
   owner approves before freezing.
10. **Evidence roles** follow the paper's own training / test labels (no FS proposal needed). C114 includes the healthy
   reference arms of its figure (Sirtori 1000 mg IV, training; Sambol 1995 healthy, test), which are also C113 arms.

## Not digitised in this batch (ESM location)
- Fraction excreted to urine, healthy: ESM Figs S2.4.9-S2.4.10 (pp. 23-25).
- Tissue PET concentrations (Gormsen 2016): main Fig 3, ESM Figs S2.4.5-S2.4.8 (pp. 21-22).
- Fraction excreted to urine, genotypes (Song 2008, Wang 2008): ESM Fig S5.3.3 (p. 74).
- Fraction excreted to urine, renal impairment: ESM Fig S8.4.3 (pp. 97-98).
- Cimetidine DDI / DDGI arms: ESM Section 6 (pp. 77-83); not part of C113 / C114 (gap search part ii).
- Linear-scale copies of every plasma panel (ESM Figs S2.4.3-S2.4.4, S5.3.2, S8.4.2): the same observed data.

## Digitisation method
Scripts in this folder (run from the repo root with `uv run python`): `digitise.py` (reads the panels), `arms.py` (each
arm's panel and study-table row, transcribed as printed), `write_cases.py` (writes `data/*.csv`, `case.yaml` and the
proposed `criteria.yaml` of both cases from `arms.py`, the panels and the hand-written `case_head_*` / `case_tail_*` /
`criteria_head_*` / `criteria_tail_*` files). Re-running `write_cases.py` reproduces both cases byte for byte.
1. **Vector, not pixels.** The ESM figures are R vector graphics. Observed markers are ZapfDingbats glyph "l" (filled
   dot), filled triangle paths (R pch 17) or filled squares; error bars are vertical segments in the marker's fill
   colour; ticks are thin black segments with their printed labels. `digitise.py` reads these objects with pdfplumber,
   so each point is the drawn position (PDF points, origin top-left). Marker centre: the dot glyph's ink centre from the
   ZapfDingbats metrics (glyph box 35 -14 757 708); a triangle's centre two thirds of its height below the apex; a
   square's box centre. All three rules were checked on the legend symbols of ESM p. 72, whose centres sit on the legend lines.
2. **Axes.** Each panel's plot region is R's L-shaped frame. Ticks are paired with their labels (y labels are rotated,
   e.g. 10^-3 printed as base "10" with a small exponent); a least-squares line through all labelled ticks (log for
   concentration, linear for time) gives two reference points per axis for `pbpk_domain.digitize.AxisCalibration`.
   Largest tick residual over the 59 panels: 0.007 pt. Every CSV header records its calibration and residual.
3. **Series.** Markers are assigned to legend entries by shape and colour (legend symbols sit on the legend lines and
   are excluded). Every marker found was assigned (no unlabelled series).
4. **SD.** `sd` = the error bar's upper end minus the mean; `sd_lower_end` keeps the bar's lower end as drawn. Over the
   319 points with bars, mean − sd agrees with the lower end within 0.24 % of the mean (symmetric bars, as expected).
5. **Units** are each panel's own axis labels: µg/ml for all but the Gormsen 2016 microdose panels (IV: ng/ml; oral:
   pg/ml; time in minutes, with `time_h` = minutes / 60 and the plotted value kept). Matrix (venous / arterial plasma,
   whole blood) from the legend.
6. **Check.** `overlays/` holds each ESM page rendered at 150 dpi with every digitised point circled in red; the owner
   or SME compares them with the ESM. Cross-check against the snapshot: open point 1.
