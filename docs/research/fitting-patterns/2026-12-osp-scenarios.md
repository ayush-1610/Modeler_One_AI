# The 15 OSP library models tagged by scenario (FS-08)

Task FS-08, 2026-12-09. Read-only: tags come from the snapshots in `services/engine-worker/golden/fixtures/`
(`SOURCES.md` lists the repository commits) by reading simulation, protocol, observed-data, individual, population and
compound-process names. Nothing was run on an engine, nothing was edited. Column names are the plan's
(`docs/plans/FS_FITTING_STRATEGIST.md`, "Owner direction").

**Column meanings (owner, 2026-12-09, `docs/plans/FS_FITTING_STRATEGIST.md` "Column meanings"; re-tagged under them).** `hepatic` = hepatic impairment only; `IR/XR` = a modified-release form or a comparison between formulations, not any oral dose.

**How to read the marks.** `x` = present, with the evidence in the notes below. `p` = the process is in the model's own
compounds (e.g. an `Induction` or `*Inhibition` process). `d` = only observed datasets named for it (e.g. control arms of
DDI studies, or a patient group), no such process in the model's compounds. Blank = not seen in any name or process.
These are name-based tags: the datasets were not opened, so a blank means "not found by name", not "absent". The
owner or FS-01 decides the final tag per case.

| Model | no-IV | IR/XR | particle-size/ dissolution | food | DDI-inhibition | DDI-induction | PGx | renal | hepatic | paediatric | other-special-pop. | prodrug | metabolite | transporter | nonlinear | EHC |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Alfentanil |  |  |  |  | d |  |  |  | d |  |  |  |  |  |  |  |
| Alprazolam |  |  |  | x | d |  |  |  |  |  | x |  |  |  |  |  |
| Clarithromycin |  |  |  |  | p |  |  |  |  |  |  |  |  |  | p |  |
| Dabigatran |  | x |  |  | p, d | p |  |  |  |  |  | x | x | x |  |  |
| Dapagliflozin |  | x | x | x | d |  |  | d |  |  |  |  | x |  |  |  |
| Digoxin |  |  |  |  | d | d |  |  |  |  |  |  |  | x |  |  |
| Itraconazole |  | x | x | x | p |  |  |  |  | x | x |  | x |  |  |  |
| Ketoconazole | x | x | x | x | p |  |  |  |  |  |  |  | x | x |  |  |
| Metformin |  | x | x | x | d |  |  | d |  |  |  |  |  | x |  |  |
| Midazolam |  |  |  | x | d | d | d |  |  |  | x |  | x |  |  |  |
| Omeprazole |  |  |  |  | p, d |  | x |  |  |  | x |  |  |  |  |  |
| Raltegravir | x | x | x | x |  |  |  |  |  |  |  |  |  |  |  |  |
| Rifampicin |  |  |  | x | p | p |  |  | d |  |  |  |  | x |  | x |
| Verapamil |  | x |  | x | p, d |  |  |  |  |  |  |  | x | x |  |  |
| Voriconazole |  |  |  |  | p, d |  |  |  |  |  |  |  |  |  | p |  |

## Evidence per model (names as in the snapshot)
- **Alfentanil** (12 sims, 19 observed): IV and PO protocols (`0.05 mgperkg IV bolus`, `60 µg/kg PO`); `Solution` only.
  Observed "Ferrier 1985 - cirrhosis patients" (`hepatic`, d) and Kharasch 1997/2004/2011 "Control (Perpetrator Placebo)"
  plus "Kharasch 2011b … Grapefruit coadmin" (`DDI-inhibition`, d). Two PI sets (global; CYP3A4 reference concentration).
- **Alprazolam** (15 sims, 33 observed): IV 0.25–4 mg and PO; formulations `Xanax_IR`, `Solanax`; "Eller 1990 - Treatment C
  (fasting IR)" (food), "Greenblatt 1992 … Fluoxetine" (DDI, d); individual `Japanese (Yasui studies)` (other special pop.,
  ethnicity).
- **Clarithromycin** (17 sims, 17 observed): oral except one IV simulation (`Clarithromycin iv, Chu 1992, 250 mg, 0.75 h`),
  so `no-IV` is not set. Processes `CompetitiveInhibition`, `IrreversibleInhibition`
  (CYP3A4 mechanism-based inhibition: `DDI-inhibition` p), `MetabolizationLiverMicrosomes_MM` (saturable; `nonlinear` p),
  `KidneyClearance`. Single tablet formulation.
- **Dabigatran** (11 sims, 35 observed, 4 compounds `DabiEtex`, `Dabigatran`, `DabiGluc`, `Rifampicin`): etexilate
  prodrug (`DabiEtex`, `prodrug`), glucuronide (`metabolite`), `ActiveTransportSpecific_MM` and "Transporter concentration"
  (`transporter`, P-gp), `Induction` (rifampicin: `DDI-induction` p), DDI sims with clarithromycin, verapamil and
  rifampicin (`DDI-inhibition` d), capsule and solution formulations.
- **Dapagliflozin** (17 sims, 55 observed): IV 0.08 mg plus PO 2.5–500 mg; `PO SD 250 mg fed (perm)` and "Kasichayanula
  2011a - fasted / fed" (`food`); `IC tablet (Chang 2015)` (formulation: `particle-size/dissolution`, `IR/XR`);
  "Kasichayanula 2013b - T2DM with mild / moderate / severe renal impairment" (`renal`, d); mass-balance 2OG / 3OG
  glucuronides (`metabolite`); 5 PI sets; "Imamura 2013 - Control (Perpetrator Placebo)" (d).
- **Digoxin** (22 sims, 155 observed): IV and PO; `ActiveTransportSpecific_MM` (P-gp, `transporter`), `SpecificBinding`;
  observed controls for verapamil, clarithromycin, erythromycin, hyperforin / St John's wort, rifampicin
  (`DDI-inhibition` d, `DDI-induction` d). One compound only, one formulation (`Solution`), no PI sets.
- **Itraconazole** (24 sims, 103 observed, 4 compounds: parent, hydroxy-, keto-, N-desalkyl-itraconazole): `Capsule
  fasted/fed`, `Solution` (`food`, `IR/XR`); "Abdel-Rahman 2007 - 0.5-2y / 2-6y / 6-12y / 12-16y" and `Groll all children`
  (`paediatric`); "Miura 2010 … Japanese", "Bae 2011 … Korean" (`other-special-pop.`, ethnicity); "with cola / vit. C"
  (gastric pH effect); `CompetitiveInhibition`, `rCYP450_MM` (itraconazole as perpetrator, `DDI-inhibition` p); metabolites.
- **Ketoconazole** (53 sims, 59 observed): tablet only plus solutions; 3-bin dissolution formulations
  (`PD_tablet_3Bins_B1..B3`, `PD_solution`: `particle-size/dissolution`); fed/fasted datasets ("Daneshmend 1981 fed");
  metabolites `n-deacetyl-*`; `ActiveTransportSpecific_MM` (`transporter`); `CompetitiveInhibition`; male and female
  individuals. No intravenous protocol → `no-IV` set.
- **Metformin** (39 sims, 95 observed): IV (Tucker 1981, Sirtori 1978, Gormsen 2016) and PO; solution vs tablet, fed vs
  fasted ("Sambol 1996b … tab, fed"); Glucophage tablet Weibull (`particle-size/dissolution`); `ActiveTransportSpecific_Hill`
  and `_MM` (OCT / MATE, `transporter`); observed "Gormsen 2016 … Kidney" PET and urine data; "Cho 2011 …
  Rifampicin + Metformin" DDI (d). No renal-impairment dataset by name (`renal` d: kidney PET only, a weak tag).
- **Midazolam** (37 sims, 115 observed): IV and PO; `po 15 mg (tablet) - with high-fat breakfast`, "Bornemann 1986 …
  meal" (`food`); many DDI control arms (e.g. "Olkkola 1993 - po Control (Perpetrator Placebo)"; perpetrators named in observed data:
  clarithromycin, ketoconazole, fluvoxamine: `DDI-inhibition` d; rifampicin: `DDI-induction` d); "Okudaira 2007 - EM / *1 / *3" CYP3A5 genotype groups (`PGx` d);
  "Greenblatt 1984 … elderly male / obese female" (`other-special-pop.`); `Korean (Yu 2004 study)` individual;
  1'-OH metabolite fractions (`metabolite`); 3 PI sets.
- **Omeprazole** (36 sims, 55 observed, compounds esomeprazole / R-omeprazole / omeprazole): "EM", "PM" groups throughout
  (`PGx` x, CYP2C19), `Japanese` individual and sims (`other-special-pop.`), `IrreversibleInhibition`,
  `CompetitiveInhibition` (`DDI-inhibition` p), moclobemide and fluvoxamine DDI sets, IV and PO, `Population: European 1000`.
- **Raltegravir** (16 sims, 19 observed): no intravenous protocol (`no-IV` set; all 16 sims are PO, from `Iwamoto 2008`,
  `Markowitz 2006`); lactose, filmcoated, chewable, granule formulations (Weibull; `particle-size/dissolution`, `IR/XR`);
  `chewable fed / fasted` (`food`). One PI set ("Fit all formulations weibull + fix CL").
- **Rifampicin** (13 sims, 89 observed): IV and PO; `Induction`, `CompetitiveInhibition` (`DDI-induction` p,
  `DDI-inhibition` p); bile / biliary data ("Acocella 1972a … Bile") and a simulation with `EHC off` individual (`EHC`);
  "Acocella 1972b - patients with liver disease" (`hepatic` d); `ActiveTransportSpecific_MM` (OATP1B1, P-gp: `transporter`);
  "Peloquin 1999 - fed" (`food`). **Caveat (CONTINUATION_PACKAGE §4):** the Stone 2004 dataset is labelled mg/L with
  values about 1000× too low and is excluded from the import by the owner's D5 decision of 2026-10-09
  (`pbpk_domain/reference/exclusions.yaml`); the published data are not altered.
- **Verapamil** (53 sims, 82 observed, R / S enantiomers and norverapamil): IV and PO; IR vs SR formulations
  ("240 mg QD (SR)"; `IR/XR`); fasting vs fed ("Karim 1995 … IR fasting"); `IrreversibleInhibition` and
  `NoncompetitiveInhibition` (`DDI-inhibition` p; cimetidine and atorvastatin datasets d); vesicular-assay transporter
  process (`transporter`); metabolite series (`metabolite`). Stereoselectivity: two enantiomer compounds.
- **Voriconazole** (6 sims, 38 observed): the snapshot is the voriconazole-as-perpetrator model
  (`Saari 2006` midazolam and alfentanil with and without voriconazole; `Purkin 2003` A/B). Compounds also include
  `Midazolam`, `Alfentanil`. `IrreversibleInhibition`, `CompetitiveInhibition`, `rCYP450_MM` (`DDI-inhibition` p; the
  saturable CYP2C19 / CYP3A4 kinetics make it `nonlinear` p). **No genotype dataset by name, so `PGx` is blank here**; the
  p4 generator takes only its kinetics from this model (`p4:80-82`). Pre-PK-Sim-10 individuals (expression handling fixed
  after Run 26).

## Evidence for every `IR/XR` and `hepatic` mark (snapshot names)
`IR/XR` marked (formulation comparison or modified release):
- **Dabigatran:** `1160-0194 - 150 mg Capsule` vs `150 mg Solution` (same study; observed `1160-0194_Capsule_DAB_Mean` and `_Solution_`).
- **Dapagliflozin:** formulation `IC tablet (Chang 2015)` with sims `PO SD 5 mg / 10 mg IC tablet (Chang 2015)` beside the plain doses.
- **Itraconazole:** capsule vs solution within studies ("Barone 1998b - Solution" vs "F05 Capsule"; "Van Peer 1989 - 100 mg Solution" vs "Capsules").
- **Ketoconazole:** "Huang 1986 - solution 200 mg" vs "tablet 200 mg"; also the `PD_tablet_3Bins` vs `PD_solution` formulations.
- **Metformin:** "Sambol 1996b, n=24, sol, fast" vs "tab, fast" vs "tab, fed" (same study).
- **Raltegravir:** `lactose formulation`, `filmcoated tablet`, `chewable`, `granules in suspension` compared (Iwamoto 2008, Markowitz 2006).
- **Verapamil:** `po_Verapamil 240 mg QD (SR), Blume, Mutschler 1994` (modified release) beside IR sims.

`IR/XR` blank (single formulation, or several formulations but no same-study comparison seen by name; datasets not opened):
Alfentanil (`Solution`), Alprazolam (`Xanax_IR`, `Solanax`: two IR brands), Clarithromycin (one tablet), Digoxin (`Solution`),
Midazolam (solution and tablet sims at different doses, no same-study pair by name), Omeprazole (`Oral Solution`, `capsule`:
no same-study pair by name), Rifampicin (`Oral solution`), Voriconazole (`Weibul`, `Dissolved`: no comparison by name).

`hepatic` (impairment) marked: **Alfentanil** "Ferrier 1985 - cirrhosis patients - Alfentanil - IV" (observed; `d`) and
**Rifampicin** "Acocella 1972b - patients with liver disease" (observed, two sets; `d`). No other snapshot name mentions
cirrhosis, liver disease or hepatic impairment. Hepatic metabolism (e.g. CYP3A4 clearance) is no longer tagged.

### no-IV set
`no-IV` = Ketoconazole and Raltegravir: none of their protocols has an intravenous route and no simulation or protocol
name says IV (checked in the JSON). Clarithromycin has one IV protocol (`Clarithromycin iv, Chu 1992, 250 mg, 0.75 h`),
so it is not `no-IV`.

## Tier-0 caveats already recorded (not re-derived here)
`docs/CONTINUATION_PACKAGE.md` §4 (lines 961, 1029–1031):
- Run 35 (da2b2c8): "every pair identical, within 1e-3, or labelled"; Verapamil and Ketoconazole system round trips
  finished but were **not read**; residuals 1e-6 to 3e-5 of the peak with AUC ratios 1.00000x (Metformin, Omeprazole,
  Itraconazole system) are not yet explained.
- Rifampicin Stone 2004 dataset excluded (see above).
- "Both campaigns escalate at S1 on the IV study's Cmax" (line 961), and the p3 generator records "published models
  escalate at S1 on a short …" (`p3_midazolam_ddi.py:1188`). A re-fit case (FS-05) on
  these models must expect that escalation.
- Verapamil and Ketoconazole system round trips are unread, so those two have no recorded tier-0 pass; FS-05 should not
  count them as cases that validate until read.
