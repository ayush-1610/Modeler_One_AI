# C101 / C102 extraction record (FS-02, 2026-12-10, UNVERIFIED)

One record for both rivaroxaban cases (same paper: Willmann 2014, PMID 23912563, `../sources/s40262-013-0090-5.pdf`).
Pages are PDF pages 1–14. No fitted value is in this folder (they are only in each case's `answer/`), but the open
points below quote which data the paper fitted what to: this folder is **FS-internal and never given to the
strategist** (FS-03 must pass neither `extraction/` nor `sources/`).

## What is in each case
| | C101-rivaroxaban-oral-base (development) | C102-rivaroxaban-food-suspension (evaluation, held out) |
|---|---|---|
| Studies | B IV 1 mg; C oral solution 5 / 10 mg; D site of absorption; tablet 10 / 20 mg fasted | E food effect 2 × 5 mg (gastric-emptying fit); tablet 10 / 20 mg fed; suspension 10 / 20 mg fasted, 20 mg fed |
| Data (digitised) | Fig 2 (B), Fig 3a, Fig 3b | Fig 3c, Fig 3d |
| Data not available | C, D: profiles only described in the text; ESM not obtainable | E as a separate profile; all three suspension arms (text only, ESM not obtainable) |
| Inputs (case.yaml) | Table 2 measured / in silico values, clearance fractions (p. 4), mass balance and absolute F (Table 1), P-gp substrate (Table 3), particle size 3 µm (p. 5) | the same, plus the fed meals 593–1,051 kcal (p. 5) |
| Not given in the paper | pKa, B:P, CLint / enzyme kinetics, in vitro permeability (recorded as "not given") | same |
| Answer (`answer/`) | fitted lipophilicity, small- and large-intestine permeabilities, diffusion coefficient; clearance model, platform, results | fitted fed gastric emptying, meal model, Weibull variability, results |

Split of inputs and answers: a value the paper calls fitted, optimised, adjusted, identified or "determined based on"
data went to `answer/`; a value it reports as measured, in silico, "data on file", physiological, a mass-balance /
in vitro fraction or a powder specification went to `case.yaml`. Derived model settings (GFR × fu = 6.1 mL/min,
tubular secretion set at 30 mL/min, diffusion layer 20 µm "PK-Sim default", 50 % solid / liquid meal) are modelling
choices, so they are in `answer/`.

## Open point 1 (RESOLVED by the owner, 2026-12-11: fasted tablets = development): the fasted tablets, development or evaluation?
What the paper says, page by page:
- p. 5 (2.5): the diffusion coefficient is "(fitted to experimental data [16])" (value in `answer/`). Ref [16] is Kubitza 2005,
  single doses 1.25–80 mg as oral solution or tablet (= Study C, Table 1).
- p. 5 (2.5): "For model qualification, population simulations ... were performed for 10 and 20 mg tablets first under
  fasted and then under fed conditions and compared with independent experimental data sets."
- p. 8 (3.1.2): "The monodisperse particle dissolution parameters were optimised by comparing simulated plasma AUC with
  experimental data that were obtained after administration of tablets containing rivaroxaban 10 or 20 mg to fasted
  healthy volunteers ... (data not shown)."
- p. 8 (3.1.3): "independent data sets obtained from several phase I studies that assessed the pharmacokinetics of
  rivaroxaban 10 and 20 mg administered as tablets in healthy adults under fasted and fed conditions were compared with
  the corresponding simulation (Fig. 3)."
- Nowhere does the paper say which studies feed Fig 3, or that the fit data and the Fig 3a–b data differ.

**FS proposal:** fasted tablets 10 / 20 mg (Fig 3a–b) = **development** (C101). The dissolution parameter was fitted on
fasted 10 / 20 mg tablet AUCs, and the paper does not show those data are different from Fig 3a–b, so scoring Fig 3a–b
as "predicted, not fitted" cannot be checked. The strategist may fit the dissolution to them, as the paper did.

## Open point 2 (RESOLVED by the owner, 2026-12-11: Fig 3c = development, Fig 3d = evaluation): Fig 3c (10 mg fed) may contain the gastric-emptying fit data
- p. 5 (2.5): "the gastric emptying time under fed conditions was fitted to experimental data taken from the food
  effect study of rivaroxaban 10 mg (administered as two 5 mg tablets)" (= Study E, Table 1).
- Fig 3c is "10 mg ... fed" from "independent data sets" (p. 8); which studies is not stated (E, F or G could hold
  10 mg fed tablets, Table 1).

**FS proposal:** keep Fig 3c as **evaluation** in C102 but flag it: if Study E's data are in it, the fed gastric
emptying fitted to Study E is partly fitted to Fig 3c. Alternatives for the owner: (a) as proposed; (b) score only
Fig 3d (20 mg fed) as evaluation and move Fig 3c to development; (c) give the strategist no fed data to fit and let it
use a published fed gastric emptying (then Fig 3c is clean evaluation). Studies E's own profile is not available, so
under (a) and (c) the strategist has no fed data to fit the gastric emptying to.

## Other points for the owner
- **Coverage:** with the suspension data not available, C102 cannot score the tablet-vs-suspension comparison, so FS
  did not tag it `IR/XR` (the coverage matrix `coverage.md` lists it; the coordinator owns that file). C101 is not
  tagged `renal` (renal excretion, not impairment).
- **Data points that cannot be told apart:** the dots of one sampling time overlap in columns; markers hidden entirely
  behind others cannot be recovered. Counts per arm are a lower bound (below).
- **Study and subject numbers, assay and LLOQ:** not stated in the paper.

## Digitisation method (Fig 2, Fig 3a–d)
Script: `digitise.py` in this folder (run from the repo root with `uv run python`, arguments: the PDF and an output
folder; numpy, pdfplumber, pypdfium2, Pillow and `pbpk_domain.digitize`).
1. **Axis calibration.** For each axis of the main graph (linear) and the inset (time linear, concentration log), the
   tick values printed on the figure are placed on the figure's own gridline or frame line: the thin dark vector
   segments of the PDF within 2 pt of the printed label (main-graph gridlines only where the inset does not cover
   them). A least-squares line through all ticks gives two reference points per axis (first and last tick), which go to
   `pbpk_domain.digitize.AxisCalibration`. Each CSV header records the reference points and the largest tick residual
   (all ≤ 0.4 pt; one 2-h tick per Fig 3b–d had no gridline segment and used its label position).
2. **Markers.** The page is rendered at 600 dpi (greyscale). Marker pixels are the grey between the black lines and the
   light-grey prediction band (30–165 of 255; the markers are 125 (Fig 2) and 96 (Fig 3)); an opening removes thin
   anti-aliased line edges. The marker diameter is the most common horizontal run of marker pixels (markers stacked at
   one time are exactly one diameter wide). The mask is decomposed greedily into discs of that size: each disc placed
   where it covers the most uncovered marker pixels, until a disc would cover less than 30 % of a marker.
3. **Mapping.** Disc centres (pixels) → data with `pbpk_domain.digitize.digitize`; `dx` / `dy` in the CSV are its
   resolution (data units per pixel).
4. **Inset.** Inset points after 12.5 h are taken (the inset's 12-h points repeat the main graph's).
5. **CSV.** `write_csv.py` (this folder) writes one CSV per arm from the digitiser output, with both calibrations in the
   header. `at_zero_line = true` marks a main-graph marker whose centre is within one marker radius of the 0 µg/L axis
   (it may be zero, below the LLOQ or small; its reading can be slightly negative): censored, never in a geometric mean.
6. **Inset exclusion.** Main-graph detection skips a hand-set box around the inset (from 22 pt left of the inset to
   14 pt below its lowest label). No marker in these figures lies in it (the overlays show the closest, the 8-h columns
   of Fig 3a and 3c, 15–20 µg/L below it); a reuse on other figures must check this.
7. **Check.** `overlays/` holds, per panel, the marker pixels (grey) and every digitised point (red: main graph; blue:
   inset). Only marker pixels are drawn (no simulated curves). The owner or SME compares them with the PDF figure.

| Panel | Arm | Main-graph points | Inset points (> 12.5 h) | Concentration range (µg/L) |
|---|---|---|---|---|
| Fig 2 (p. 7) | B IV 1 mg (C101) | 105 | 17 | 0.05–43.3 |
| Fig 3a (p. 9) | tablet 10 mg fasted (C101) | 137 | 22 | 0.25–290 |
| Fig 3b (p. 9) | tablet 20 mg fasted (C101) | 121 | 20 | −0.38–258 (one point on the zero line, kept as read) |
| Fig 3c (p. 9) | tablet 10 mg fed (C102) | 118 | 21 | 0.56–332 |
| Fig 3d (p. 9) | tablet 20 mg fed (C102) | 94 | 20 | 0.62–553 |

Rows with `at_zero_line = true`: 1 (Fig 2), 4 (3a), 6 (3b), 6 (3c), 7 (3d). Markers with `marker_visible` < 0.4 (16 of 675) are the least certain: mostly overlapped by others; one could be a
merged blob read as two. The owner or SME checks them on the overlay.
