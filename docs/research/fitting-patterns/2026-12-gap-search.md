# Gap search: published PBPK cases for the empty coverage columns (FS-09)

**Owner decision (2026-12-10):** C113–C123 approved; C124 dropped; hold-outs C114, C116, C120 (3 of 11).

Status: **UNVERIFIED** throughout. Written 2026-12-09 by FS-09 (docs risk). Targets from `coverage.md`, "Gaps":
none for PGx, renal impairment, hepatic impairment; one each for DDI-induction, observed paediatric PK, EHC and
other special populations. No `cases/<id>/` folder was created; extraction is FS-02, after the owner approves.

**Result.** 12 cases proposed from 8 open-access papers (C113–C124; C124 weak). All eight papers built their models in PK-Sim
(OSP); for four of them the OSP GitHub library holds the model (README checked). Filled: PGx 3, renal 2 (one weak),
hepatic 2, DDI-induction +2, paediatric +1, EHC +1, other-special-population +1; also transporter +4, nonlinear +1.
Stopped at 12 as the brief says.

**Access used.** Europe PMC REST on `www.ebi.ac.uk` (`search`, `fullTextXML`, `/supplementaryFiles`). This time
`/supplementaryFiles` worked: supplements were fetched for six papers and read for four (metformin,
cabozantinib, dextromethorphan, apixaban). `raw.githubusercontent.com` answered for the OSP
model READMEs (HTTP 200). Not used: web search (none in this session), publisher hosts (not tried, per the brief).
Nothing was blocked. Two supplements are PK-Sim project files (`.pksim5`, 45 MB and 2 × 70–100 MB) and were **not
stored**; they hold the authors' fitted values and observed data (see part (iv)).

**Page references.** The Europe PMC XML has no page breaks, so main-text locations are given as section, table and
figure (journal page ranges from Europe PMC metadata), as in FS-07. Supplement locations are PDF pages ("ESM p. n").

**Case ids.** `C113` onward, continuing FS-07's `C1nn` range.

## (i) Ranked shortlist (one line per proposed case)

| Rank | Case id (suggested) | PMID | Objective (short) | Scenario tags | Inputs | Data | Access | Platform | Suggested hold-out |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `C113-metformin-oct2-pgx` | 32449077 | Whole-body metformin model (IV + oral, transporters), then the SLC22A2 808G>T drug–gene interaction | PGx, transporter, nonlinear | ✓ (ESM Table S2.3.1, p. 10) | ✓ (Figs 2, 4; ESM Tables S2.2.1, S5.2.1 with training/test per study) | OA, CC BY-NC 4.0 | PK-Sim / MoBi 8.0 | no (development) |
| 2 | `C114-metformin-renal` | 32449077 | Metformin in CKD stages 2–5: renal impairment changes, dose recommendations | renal, transporter | ✓ (C113 + ESM Table S8.3.1, p. 92) | ✓ (Fig 6a–b; ESM Table S8.2.1 p. 91, Figs S8.4.1–3) | OA, CC BY-NC 4.0 | PK-Sim 8.0 | **yes** (oral CKD studies are the paper's test set) |
| 3 | `C115-cabozantinib-ehc` | 34067429 | Oral cabozantinib with enterohepatic circulation (MRP2 + gallbladder), solution / tablet / capsule | no-IV, IR/XR, transporter, EHC | ✓ (Table 1; 8 values marked optimised, footnote a) | ✓ (Figs 3–4; ESM Table S1 p. 4 training/test; Table S5 p. 13) | OA, CC BY | PK-Sim 8 | no (development) |
| 4 | `C116-cabozantinib-hepatic` | 34067429 | Predict 60 mg capsule in mild and moderate hepatic impairment | no-IV, hepatic | ✓ (C115 + Table 3) | ✓ (Fig 8a–c; ESM Table S1 "liver" rows) | OA, CC BY | PK-Sim 8 | **yes** |
| 5 | `C117-cabozantinib-rifampin` | 34067429 | Cabozantinib 140 mg with and without rifampin (CYP3A4 induction) | no-IV, DDI-induction | ✓ (C115; rifampicin model from Hanke 2018) | ✓ (Fig 7a–b; Table 2; ESM Table S1 "DDI" row) | OA, CC BY | PK-Sim 8 | no (owner may choose) |
| 6 | `C118-dextromethorphan-cyp2d6` | 35257505 | Parent–metabolite model (dextrorphan, its glucuronide) across CYP2D6 activity scores 0–3 | PGx, metabolite | ✓ (ESM Tables S2.1.1–2, pp. 6–7) | ✓ (Figs 2, 4, 6; ESM Tables S2.2.3 p. 8, S4.2.2 p. 22 with training/test) | OA, CC BY-NC 4.0 | PK-Sim / MoBi 9.1 | no (development) |
| 7 | `C119-buprenorphine-iv-ddi` | 32585880 | Adult IV parent–metabolite model (norbuprenorphine); rifampicin DDI | metabolite, transporter, DDI-induction | ✓ (Table 2) | ✓ (Fig 2; Table 1 internal / external per study; Table 3, Fig 6a–b) | OA, CC BY | PK-Sim (OSP; model files PK-Sim 8.0) | no (development) |
| 8 | `C120-buprenorphine-paediatric` | 32585880 | Scale the adult model to children (4.6–7.5 y) and preterm neonates | paediatric | ✓ (C119; paediatric fu in Table 2) | ✓ (Fig 4a–f; Table 1 "Pediatrics"; ESM Table S6) | OA, CC BY | PK-Sim | **yes** |
| 9 | `C121-acetaminophen-pregnancy` | 31347013 | Non-pregnant women model, then pregnant women at delivery (IV) and first trimester (oral) | other-special-population (pregnancy), metabolite | ✓ (Table 1; fitted values marked, footnote a) | ✓ (Figs 2–3; Table 2 studies; Table 3 obs vs pred) | OA, CC BY-NC 4.0 | PK-Sim / MoBi 7.2.0 | no (candidate; see part vi) |
| 10 | `C122-atomoxetine-cyp2d6` | 30120390 | Atomoxetine in CYP2D6\*wt/\*wt and \*10/\*10 (own study), then EM / PM literature studies | no-IV, PGx | ✓ (Tables 2–3) | ✓ (Figs 1–3 means ± SD; Table 1; Table 4 literature obs vs sim) | OA, CC BY 4.0 | PK-Sim 7.1.0 | no |
| 11 | `C123-propranolol-cirrhosis` | 33762817 | Propranolol IV and oral in healthy adults, then cirrhosis Child-Pugh A–C | hepatic | ✓ (Table 3) | ✓ (Figs 2–4; Tables 1–2 studies; Tables 5–6 obs vs pred) | OA, CC BY-NC 3.0 | PK-Sim (version not stated) | no (owner may choose) |
| 12 (weak) | `C124-apixaban-renal` | 38099940 | Apixaban oral in healthy adults, then renal impairment (CLcr-scaled renal clearance) | no-IV, renal | partial (Table 1: lumped CLH; fu printed 0.93, see detail) | ✓ (Fig 3; Table 3 obs vs pred ratios; ESM Table S2) | OA, CC BY 4.0 | PK-Sim 11.1 | no |

Suggested hold-outs: C114, C116, C120 (3 of 12, target 1 in 4). The owner decides.

## (ii) Per-case detail

### C113 / C114, metformin (PMID 32449077)
- **Citation:** Hanke N, Türk D, Selzer D, et al. A Comprehensive Whole-Body Physiologically Based Pharmacokinetic
  Drug–Drug–Gene Interaction Model of Metformin and Cimetidine in Healthy Adults and Renally Impaired Individuals.
  Clin Pharmacokinet 2020;59(11):1419–1431. DOI 10.1007/s40262-020-00896-w, PMC7658088.
- **Objective and context of use, as stated:** Abstract, Objective: "The objective of this study was to provide
  mechanistic whole-body physiologically based pharmacokinetic models of metformin and cimetidine, built and evaluated
  to describe the metformin-SLC22A2 808G>T drug–gene interaction, the cimetidine-metformin drug–drug interaction, and
  the impact of renal impairment on metformin exposure." Introduction, last paragraph: "(3) to analyze the impact of
  renal impairment on metformin exposure and generate dose recommendations for different stages of CKD." Context of use
  beyond that: not stated.
- **Drug:** metformin (BCS III, IV and oral). Perpetrator in the paper: cimetidine (not proposed here).
- **Inputs available and where:** ESM Table S2.3.1 (ESM p. 10): MW 129.16 g/mol; pKa 2.80 and 11.50 (base); solubility
  350.90 g/L (pH 6.8); logP −1.43; fu 100 %; B/P time-dependent; PMAT, OCT1, OCT2, MATE1 Km from literature (1320 →
  optimised 367.57, 1180, 810, 283 µmol/L); kcat values optimised; OCT2 808G and 808T kcat optimised separately;
  intestinal permeabilities optimised; tablet Weibull dissolution (fasted from literature, fed optimised). Renal
  impairment system changes: ESM Table S8.3.1 (ESM p. 92) and Section 8.1 (ESM p. 90): individual GFR, OCT2/MATE1
  scaled with GFR, haematocrit, OCT1 and PMAT inhibition fitted as a linear function of GFR to Sirtori 1978 IV data,
  reduced basolateral intestinal permeability, OCT2/MATE1 induction assumed in CKD 4–5.
- **Observed data and where:** main text Fig 2 (IV and oral plasma), Fig 3 (PET tissue), Fig 4 (SLC22A2 genotypes),
  Fig 5 (cimetidine DDI), Fig 6a–b (CKD). ESM: study tables S2.2.1 (pp. 8–9, 39 studies), S5.2.1 (p. 71, genotype
  studies), S8.2.1 (p. 91, CKD studies), with per-study profiles in ESM Sections 2.4, 5.3, 8.4 and AUC/Cmax tables
  S2.5.2, S5.4.1, S8.5.2. Profiles must be digitised from figures, or taken from the OSP library snapshot (part iv).
- **Development vs evaluation, as the paper uses them:** every study is labelled "training" or "test" in the ESM
  study tables. Genotype (Table S5.2.1): 808TT arms of Christensen 2013 and Wang 2008 are training (808T kcat fitted);
  all other genotype arms are test. CKD (Table S8.2.1): Sirtori 1978 IV (5 patients, CKD 3A–5) is training; Dissanayake
  2017 (spelled "Dissayanake" in the ESM), Lalau 2018 and Sambol 1995 oral studies are test.
- **Platform:** PK-Sim and MoBi, Open Systems Pharmacology Suite 8.0 (Methods, "Software").
- **Proposed split:** C113 = healthy IV + oral + genotype arms (PGx), development, test arms inside the case as its
  evaluation; C114 = CKD, fit only what the paper fitted (Sirtori IV), oral CKD studies held out.
- **Overlap:** an OSP library model of metformin exists (`services/engine-worker/golden/fixtures/Metformin-Model.json`;
  GitHub README says it is an update of Hanke 2020). FS-08 found no renal-impairment dataset by name in that snapshot,
  so C114's data come only from this paper. Project 1 is metformin: the coordinator decides whether that matters.
- **Access:** OA, CC BY-NC 4.0 (owner accepted CC BY-NC for the benchmark, 2026-12-09). Stored:
  `incoming/batch-04/fulltext/32449077/` (XML + ESM PDF).

### C115 / C116 / C117, cabozantinib (PMID 34067429)
- **Citation:** Gerner B, Scherf-Clavel O. Physiologically Based Pharmacokinetic Modelling of Cabozantinib to
  Simulate Enterohepatic Recirculation, Drug-Drug Interaction with Rifampin and Liver Impairment. Pharmaceutics
  2021;13(6):778. DOI 10.3390/pharmaceutics13060778, PMC8224782.
- **Objective, as stated:** Abstract: "The goal of this work was to develop a physiologically based pharmacokinetic
  (PBPK) model to investigate EHC, to simulate DDI with Rifampin and to simulate subjects with hepatic impairment."
  Introduction: "To investigate different liver disease states, one aim was to expand the PBPK model to patients with
  mild and moderate liver impairment." Context of use beyond that: not stated.
- **Drug:** cabozantinib, oral only in humans (rat IV and intragastric data used for development, Fig 1).
- **Inputs and where:** Table 1: MW 501.50; pKa 6.32 (base); fup 0.24; logP 4.40 (literature 5.15, optimised);
  solubility pH 6.5 7.72 × 10⁻³ mg/mL (optimised); CYP3A4 Km 0.97 µmol/L (optimised; literature 21.32) and kcat 0.67
  min⁻¹; MRP2 Km and kcat optimised; transcellular intestinal permeability optimised; tablet Weibull optimised; capsule
  Weibull 45 min / 5.00; gallbladder emptying half-time 41.44 min (literature 69.98), refilling 241 min (literature
  419), ejection fraction 0.45, EHC continuous fraction 0.1. Footnote a marks 8 optimised values; the gallbladder times
  were also optimised (Methods 2.4). Hepatic impairment
  changes: Table 3 and Methods 2.7 (Edginton-based blood flows, CYP3A4 activity, liver volume, haematocrit, plasma
  protein scale factor). Rifampicin: the published Hanke et al. model (Methods 2.6).
- **Observed data and where:** Fig 4 (all human single-dose profiles: solution, tablets 20/40/60/100/140 mg, capsule
  140 mg); Fig 7a–b (140 mg capsule ± rifampin); Fig 8a–c (60 mg capsule: healthy, mild, moderate). ESM Table S1
  (ESM p. 4) lists every study, n, demographics and its set; ESM Table S5 (p. 13) observed vs predicted AUC and Cmax.
  Text (Results 3.4): observed AUC reduction with rifampin 77 % (Nguyen et al.). Means only, no SD (Discussion).
- **Development vs evaluation:** ESM Table S1: training = rat studies, mass balance solution 140 mg, tablet 20 mg,
  BE tablet and capsule 140 mg, DDI study 2 control arm, food study fasted arm; test = tablet 40 and 60 mg, DDI study 1
  control arm, PPI study 100 mg; "DDI" = the rifampin arm; "liver" = the three hepatic-impairment groups. The
  plasma protein scale factor in hepatic impairment was adapted to the observed fup per group (Results 3.5), so C116
  is partly informed by that study's binding data.
- **Platform:** PK-Sim version 8 (Methods 2.1).
- **Proposed split:** C115 development; C117 the rifampin arm predicted; C116 hepatic impairment predicted (held out).
- **Overlap:** OSP library `Cabozantinib-Model` (README: EHC and CYP3A4-inducer DDI). The rifampicin model is the
  library model in `golden/fixtures/Rifampicin-Model.json`.
- **Access:** OA, CC BY. Stored: `incoming/batch-04/fulltext/34067429/` (XML + ESM PDF).

### C118, dextromethorphan (PMID 35257505)
- **Citation:** Rüdesheim S, Selzer D, Fuhr U, Schwab M, Lehr T. Physiologically-based pharmacokinetic modeling of
  dextromethorphan to investigate interindividual variability within CYP2D6 activity score groups. CPT Pharmacometrics
  Syst Pharmacol 2022;11(4):494–511. DOI 10.1002/psp4.12776, PMC9007601.
- **Objective, as stated:** Introduction: "The objectives of this study were (1) to develop and evaluate a
  physiologically‐based pharmacokinetic (PBPK) parent‐metabolite DGI model of dextromethorphan, dextrorphan, and
  dextrorphan O‐glucuronide, (2) to describe the effects of different CYP2D6 activity scores on the PK of
  dextromethorphan by implementing specific CYP2D6 activity score‐dependent metabolic processes, and (3) to apply the
  developed model to explain the observed IIV in individual subjects sharing the same CYP2D6 activity score." Context
  of use: not stated beyond "clinical research tool".
- **Inputs and where:** ESM S1 Table S2.1.1 (p. 6): MW 271.41; pKa 9.10; solubility (HBr) 15 g/L; logP 4.10; fu 35 %;
  CYP2D6 Km 4.65 µmol/L, kcat (EM) optimised 90.89 min⁻¹ (literature 6.60); CYP3A4 Km 176.80, kcat 7.94; UGT2B15 for
  dextrorphan; lysosomal trapping; metabolite parameters Table S2.1.2 (p. 7). Activity-score kcat values: Table S4.1.1
  (p. 21).
- **Observed data and where:** main text Fig 2 (IV and oral, parent and metabolites), Fig 4 (DGI studies), Fig 6
  (individual cocktail subjects, Frank 2009); Table 1 (demographics, CYP2D6 activity of all modelled studies). ESM
  study tables S2.2.3 (p. 8, with "training" / "test" per study), S4.2.2 (p. 22, DGI), S6.3.2 (pp. 35–36, individuals);
  observed vs predicted AUC / Cmax in S3.5.2, S5.5.2, S6.7.4.
- **Development vs evaluation:** Methods: "All collected dextromethorphan plasma concentration‐time profiles were split
  into a training dataset, for model building and a test dataset, for model evaluation." Per study in the ESM tables.
- **Platform:** PK-Sim and MoBi, OSP Suite 9.1.
- **Overlap:** OSP library `Dextromethorphan-Model` (README: based on Rüdesheim 2022). The paper's supplements S2/S3 are
  PK-Sim projects (`.pksim5`) with the authors' simulations: not stored (size), and they are answer material.
- **Access:** OA, CC BY-NC 4.0. Stored: `incoming/batch-04/fulltext/35257505/` (XML + Supplementary S1 PDF).

### C119 / C120, buprenorphine (PMID 32585880)
- **Citation:** Kovar L, Schräpel C, Selzer D, et al. Physiologically-Based Pharmacokinetic (PBPK) Modeling of
  Buprenorphine in Adults, Children and Preterm Neonates. Pharmaceutics 2020;12(6):578. DOI
  10.3390/pharmaceutics12060578, PMC7355427.
- **Objective, as stated:** Introduction: "The objectives of this study were (1) to establish and evaluate a whole-body
  parent-metabolite intravenous PBPK model of buprenorphine and norbuprenorphine in adults, (2) to scale the adult PBPK
  model to pediatrics for the assessment of plasma concentration-time profiles, and (3) to use the developed adult PBPK
  model for the evaluation of DDIs with frequently used CYP3A4 and P-gp perpetrator drugs that have not been
  investigated yet."
- **Inputs and where:** Table 2: MW 467.64 / 413.55; pKa 12.54 (base), 7.50 (acid); logP 3.40 / 3.19; fu adults 4.0 %,
  children 5.1 %, preterm 7.2 % (calculated); CYP2C8, CYP3A4, UGT1A1/1A3/2B7 Km and vmax from literature with optimised
  scaling factors f1–f3; norbuprenorphine fu (optimised 21.7 %) and P-gp Km / kcat (optimised).
- **Observed data and where:** Table 1 lists 18 adult IV arms and 2 paediatric studies, each marked internal training
  (i) or external test (e); the text counts 7 training and 16 test profiles. Fig 2 (adult profiles), Fig 3 (GOF), Fig 4a–f (preterm neonates a–e, children f), Fig 5
  (paediatric AUC / Cmax), Table 3 and Fig 6a–b (rifampicin: observed buprenorphine AUC ratio 0.85, predicted 0.89;
  clarithromycin and itraconazole are simulation only). ESM Table S6: paediatric AUC / Cmax.
- **Development vs evaluation:** Table 1 (i / e per arm). Paediatric (Results, "Pediatric PBPK Model
  Building and Evaluation"): "All other drug-dependent parameters were kept fixed to the values of the adult PBPK
  model"; both paediatric studies are external test.
- **Proposed split:** C119 = adult IV (development) with the rifampicin arm as its evaluation; C120 = paediatric
  prediction, held out. Note: the rifampicin effect on IV buprenorphine is small (AUC ratio 0.85), so C119 is a weak
  test of induction.
- **Platform:** PK-Sim (OSP); OSP library `Buprenorphine-Model` README: "PK-Sim Version 8.0".
- **Access:** OA, CC BY. Stored: `incoming/batch-04/fulltext/32585880/` (XML + supplementary PDF).

### C121, acetaminophen in pregnancy (PMID 31347013)
- **Citation:** Mian P, van den Anker JN, van Calsteren K, et al. Physiologically Based Pharmacokinetic Modeling to
  Characterize Acetaminophen Pharmacokinetics and N-Acetyl-p-Benzoquinone Imine (NAPQI) Formation in Non-Pregnant and
  Pregnant Women. Clin Pharmacokinet 2020;59(1):97–110. DOI 10.1007/s40262-019-00799-5, PMC6994454.
- **Objective, as stated:** Introduction: "the main objective of this study was to develop a pregnancy PBPK model that
  can be used to (1) predict maternal pharmacokinetics of acetaminophen and its metabolites in pregnant women at
  delivery; and (2) extrapolate the pharmacokinetics of acetaminophen and its metabolites to earlier stages of pregnancy
  in order to compare the acetaminophen average concentration at steady state (Css,avg) and NAPQI formation, as a marker
  for efficacy and potential hepatotoxicity, respectively, to those in non-pregnant women."
- **Inputs and where:** Table 1 for parent and three metabolites: MW 151; logP 1.11; pKa 9.41; fu 0.82; solubility
  17.3 mg/mL; CYP2E1 CLint, UGT1A1 and SULT1A1 Km / Vmax, Weibull and permeability are "simultaneously fitted to in vivo
  pharmacokinetic data of non-pregnant subjects" (footnote a); fm and fe values listed.
- **Observed data and where:** Table 2 (studies: Allegaert IV 2000 mg non-pregnant n = 8 and pregnant at delivery
  n = 47; Beaulac-Baillargeon oral 650 mg non-pregnant n = 10 and first trimester n = 8; Mitchell oral 1500 mg); Fig 2
  (oral, non-pregnant vs first trimester), Fig 3 (IV plasma and metabolite urine); Table 3 (observed vs simulated /
  predicted AUC, CL, Vd, Cmax).
- **Development vs evaluation:** non-pregnant oral studies [33, 34] fit (Table 1 footnote a); pregnant arms are
  "predicted" (Table 3 column heading); Table 2 is titled "in vivo studies used for model evaluation". Later trimesters
  are simulation only (no observed data).
- **Overlap:** C104 (paracetamol metabolites, conditional) is the same drug; an OSP `Paracetamol-Model` repository
  exists (README reachable; its source not checked).
- **Platform:** PK-Sim and MoBi 7.2.0. **Access:** OA, CC BY-NC 4.0. Stored: `incoming/batch-04/fulltext/31347013/`.

### C122, atomoxetine (PMID 30120390)
- **Citation:** Kim SH, Byeon JY, Kim YH, et al. Physiologically based pharmacokinetic modelling of atomoxetine with
  regard to CYP2D6 genotypes. Sci Rep 2018;8(1):12405. DOI 10.1038/s41598-018-30841-8, PMC6098032.
- **Objective, as stated:** Abstract: "The aim of this study was to to develop a pharmacologically based pharmacokinetic
  (PBPK) model of atomoxetine in different CYP2D6 genotypes." (sic). Context of use: not stated.
- **Inputs and where:** Table 2 (\*wt/\*wt): MW 255.35; logP 3.9 (input 3.8); fu 1.3 %; pKa 9.23; solubility 27.8
  mg/mL; CYP2D6 50 and CYP2C19 0.75 µL/min/mg (Ring et al.); permeabilities calculated by PK-Sim; 80 % dissolution 15
  min. Table 3: \*10/\*10 CYP2D6 5 µL/min/mg (Shen et al.); EM and PM settings.
- **Observed data and where:** own study, 20 mg single oral dose, 11 \*wt/\*wt and 8 \*10/\*10 Korean subjects (Methods;
  Figs 1–3 means ± SD; Table 1 NCA; Fig 4 individual AUC, Cmax, CL/F). Literature studies (EM, \*10/\*10, PM; single
  and multiple dose; one paediatric, Brown et al.): Table 4 observed vs simulated Cmax and AUC only.
- **Development vs evaluation:** Methods, "PBPK model development workflow": parameters modified after sensitivity
  analysis and parameter identification against the own study; "Both simulations were validated with the experimental
  results from diverse studies" (Table 4).
- **Platform:** PK-Sim 7.1.0. An OSP `Atomoxetine-Model` repository exists (README reachable; its source not checked).
- **Access:** OA, CC BY 4.0. Stored: `incoming/batch-04/fulltext/30120390/`.

### C123, propranolol in cirrhosis (PMID 33762817)
- **Citation:** Kalam MN, Rasool MF, Alqahtani F, et al. Development and Evaluation of a Physiologically Based
  Pharmacokinetic Drug-Disease Model of Propranolol for Suggesting Model Informed Dosing in Liver Cirrhosis Patients.
  Drug Des Devel Ther 2021;15:1195–1211. DOI 10.2147/DDDT.S297981, PMC7982780.
- **Objective, as stated:** Abstract, Aim: "The study was aimed to understand the underlying causes for the differences
  in propranolol pharmacokinetics (PK) between healthy and cirrhosis populations by using a systematic whole-body
  physiologically based pharmacokinetic (PBPK) model-building approach for suggesting model informed propranolol dosing
  in liver cirrhosis patients with different stages of disease severity."
- **Inputs and where:** Table 3: MW 259.3; solubility 61.7 mg/mL; pKa 9.45 (base); logP 3.48; fu 10 % (α1-acid
  glycoprotein); B/P 0.89; intestinal permeability 5.24 × 10⁻⁶ cm/min (optimised); CYP2D6, CYP1A2, CYP2C19 rates
  back-calculated from hepatic clearance 46 L/h; additional hepatic clearance 8.06 L/h; renal clearance 0.013 L/h/kg.
  Cirrhosis changes: Table 4.
- **Observed data and where:** Table 1 (healthy studies), Table 2 (cirrhosis studies: IV 0.4 mg/kg and 1 mg, oral 40,
  80, 80 bid, 160 mg; Child-Pugh A/B/C counts); Figs 2–3 (healthy IV and oral), Fig 4 (cirrhosis); Tables 5–6
  (observed vs predicted PK parameters).
- **Development vs evaluation:** Methods: "All the observed data sets were used for model evaluation." No training /
  test split is stated; the cirrhosis model is extrapolated from the healthy model (Fig 1 workflow).
- **Platform:** PK-Sim (version not stated in the text). No OSP library model found (`Propranolol-Model` README 404).
- **Access:** OA, CC BY-NC 3.0 (Dove). Stored: `incoming/batch-04/fulltext/33762817/`.

### C124, apixaban in renal impairment (PMID 38099940), weak
- **Citation:** Xu Y, Zhang L, Dou X, Dong Y, Guo X. Physiologically based pharmacokinetic modeling of apixaban to
  predict exposure in populations with hepatic and renal impairment and elderly populations. Eur J Clin Pharmacol
  2024;80(2):261–271. DOI 10.1007/s00228-023-03602-4, PMC10847219.
- **Objective, as stated:** Abstract: "This study was conducted to examine how the physiologically based
  pharmacokinetic (PBPK) model describes the PKs of apixaban in adult and elderly populations and to determine the PKs
  of apixaban in elderly populations with renal and hepatic impairment."
- **Inputs and where:** Table 1: logP 2.22; "fu (plasma, albumin) 0.93"; MW 459; pKa (acid) 13.07; intestinal
  permeability 9E-07 cm/min; partition and permeability PK-Sim standard; CLH 2.4 L/h; fGFR 0.18 (calculated).
- **Observed data and where:** Fig 2 (healthy, Frost 2013 single and multiple doses; ESM Table S1), Fig 3 (renal
  impairment, Chang 2016, 10 mg; ESM Table S2: healthy, mild, moderate, severe by eGFR), Table 3 (observed vs predicted
  Cmax and AUC ratios). Hepatic impairment (Frost 2021, CP-A and CP-B, Fig 4, Table 4) is available but not proposed.
- **Development vs evaluation:** model built on 2.5 mg tablet data, "validated using data from other single- and
  multiple-dosing regimens"; renal clearance scaled by CLcr; Chang 2016 "was used to validate the model".
- **Why weak:** clearance is a lumped hepatic value (no enzyme kinetics); fu 0.93 conflicts with apixaban's known high
  plasma binding and must be checked against the source (it may be the bound fraction); Table 5's caption says
  "candesartan"; the ESM Table S2 citation field embeds an unrelated levetiracetam record. Quality to be judged by the
  owner. ESM 2 is a PK-Sim project file (SQLite, 45 MB), not stored.
- **Platform:** PK-Sim 11.1. **Access:** OA, CC BY 4.0. Stored: `incoming/batch-04/fulltext/38099940/` (XML + ESM 1
  docx).

### Seen but not proposed (reserve; screened on abstract or tables only)
| PMID | Paper | Columns | Why not now |
|---|---|---|---|
| 38099940 | apixaban, hepatic impairment arm (same paper as C124) | hepatic | weak inputs (above); hepatic already has C116, C123 |
| 38157240 | Guo 2023, candesartan, renal and hepatic impairment, elderly (Ther Adv Drug Saf, CC BY-NC, PK-Sim) | renal, hepatic, prodrug | same group and method as C124; second renal reserve |
| 38139819 | Alqahtani 2023, ondansetron in cirrhosis (Pharmaceuticals, CC BY, PK-Sim 11) | hepatic | cirrhosis data IV only, one source study |
| 30091221 | Hanke 2018, rifampicin / itraconazole / clarithromycin / midazolam / alfentanil / digoxin network (CPT:PSP, CC BY-NC) | DDI-induction, DDI-inhibition | the models are tier-1 OSP library models already (FS-05) |
| 33671323 | Fuhr 2021, carbamazepine CYP3A4 / CYP2B6 inducer (Pharmaceutics, CC BY) | DDI-induction | DDI-induction reached 3 with C117, C119 |
| 31129789 | Türk 2019, CYP2C8 / SLCO1B1 DDGI network (Clin Pharmacokinet, CC BY-NC) | PGx, DDI | network of six drugs; larger than one case |
| 33302490 | Kanacher 2020, CYP1A2 / CYP2C19 DDGI network (Pharmaceutics, CC BY) | PGx, DDI | as above |
| 32977559 | Kovar 2020, fentanyl adults and paediatrics (Pharmaceutics, CC BY) | paediatric | second paediatric case if wanted |
| 27351180 | Schlender 2016, PBPK in the elderly (Clin Pharmacokinet, CC BY-NC) | other-special-population | platform method across drugs, not one drug question |

## (iii) Screening

FS-09 is a targeted search, not an index screen. Searches (Europe PMC, `OPEN_ACCESS:y`, sorted by citations):
`"PK-Sim"` with CYP2C19 / CYP2D6 / CYP2C9 / SLCO1B1 / CYP2C8 and "drug-gene" or genotype; "renal impairment" (all
fields and title); "hepatic impairment" / cirrhosis / Child-Pugh (title); rifampicin / carbamazepine / efavirenz and
induction; paediatric / children / neonates (title); enterohepatic; pregnancy / obese / elderly (title). About 100 hits
were read by title; 15 full texts were fetched and 13 of them read; 8 kept (part ii), the rest listed in reserve above or
dropped as reviews and method papers (e.g. PMIDs 33270249, 31628859, 25353188).

Keep criteria (FS-07): (a) client-style inputs, (b) observed human PK to fit and evaluate, (c) an objective that needs
PBPK. All 8 kept papers meet all three; C124 meets (a) only in part.

## (iv) Papers to request (paywalled) and material not stored

| PMID | Citation (Europe PMC metadata) | DOI | Why it matters |
|---|---|---|---|
| 18840029 | Edginton AN, Willmann S. Physiology-based simulations of a pathological condition: prediction of pharmacokinetics in patients with liver cirrhosis. Clin Pharmacokinet 2008;47(11):743–752 | 10.2165/00003088-200847110-00005 | the PK-Sim cirrhosis method that C116 and C123 cite; may hold several drugs with observed cirrhosis data |
| 22352453 | Eissing T, Lippert J, Willmann S. Mol Diagn Ther 2012;16(1):43–53 (codeine, PK-Sim; already requested in FS-07 part iv) | 10.2165/11597930-000000000-00000 | PGx (CYP2D6), renal, metabolite |

Not stored (size, and they hold the authors' fitted values, so they are answer material for FS-03 blinding):
PMID 35257505 supplements S2 and S3 (`.pksim5`, ~100 MB and ~70 MB uncompressed); PMID 38099940 ESM 2 (PK-Sim project,
45 MB). OSP library repositories with models for these drugs (READMEs reachable on `raw.githubusercontent.com`):
`Metformin-Model`, `Cabozantinib-Model`, `Buprenorphine-Model`, `Dextromethorphan-Model`, `Atomoxetine-Model`,
`Paracetamol-Model`, `Cimetidine-Model`. Their snapshots contain digitised observed data, which could save FS-02
digitising, and fitted values, which must stay blinded.

## (v) Case × scenario rows for the coverage matrix

Columns exactly as in `docs/plans/FS_FITTING_STRATEGIST.md`, "Owner direction". ✓ = the case exercises it.

| Case | no-IV | IR/XR | particle-size/dissolution | food | DDI-inhibition | DDI-induction | PGx | renal | hepatic | paediatric | other-special-population | prodrug | metabolite | transporter | nonlinear | EHC |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C113-metformin-oct2-pgx | | | | | | | ✓ | | | | | | | ✓ | ✓ | |
| C114-metformin-renal | | | | | | | | ✓ | | | | | | ✓ | | |
| C115-cabozantinib-ehc | ✓ | ✓ | | | | | | | | | | | | ✓ | | ✓ |
| C116-cabozantinib-hepatic | ✓ | | | | | | | | ✓ | | | | | | | |
| C117-cabozantinib-rifampin | ✓ | | | | | ✓ | | | | | | | | | | |
| C118-dextromethorphan-cyp2d6 | | | | | | | ✓ | | | | | | ✓ | | | |
| C119-buprenorphine-iv-ddi | | | | | | ✓ | | | | | | | ✓ | ✓ | | |
| C120-buprenorphine-paediatric | | | | | | | | | | ✓ | | | | | | |
| C121-acetaminophen-pregnancy | | | | | | | | | | | ✓ | | ✓ | | | |
| C122-atomoxetine-cyp2d6 | ✓ | | | | | | ✓ | | | | | | | | | |
| C123-propranolol-cirrhosis | | | | | | | | | ✓ | | | | | | | |
| C124-apixaban-renal (weak) | ✓ | | | | | | | ✓ | | | | | | | | |

Notes: C113 `nonlinear` = saturable PMAT uptake with a Hill coefficient over 0.001–2550 mg; C113 `transporter` =
PMAT, OCT1, OCT2, MATE1. C115 `IR/XR` = solution vs tablet vs capsule (formulation comparison, the owner's meaning);
`particle-size/dissolution` left blank because the Weibull functions are fitted, not a particle model (FS-07 C107
rule); `food` blank because only the fasted arm of the food study is used. C115 `transporter` = MRP2 biliary efflux.
C119 `transporter` = P-gp for norbuprenorphine. C120 is IV only and has no oral data, but the case uses IV data, so
`no-IV` is blank. The metformin, dextromethorphan and buprenorphine papers include more arms (cimetidine DDI, food,
formulations) that are not tagged because they are not proposed in these cases.

## (vi) For the owner
1. Approve, change or reject C113–C124. Suggested hold-outs: C114 (metformin CKD), C116 (cabozantinib hepatic), C120
   (buprenorphine paediatric): 3 of 12.
2. C124 is weak (lumped clearance, an implausible fu, caption errors): keep as the second renal case, swap for
   candesartan (PMID 38157240, same group and method), or drop and leave renal at one case.
3. All eight papers were built in PK-Sim; four have OSP library models whose snapshots hold the fitted values. FS-03 must
   keep those snapshots out of the project (as for `sources/`).
4. C121 (pregnancy) duplicates the drug of C104 (paracetamol, conditional): keep both, or let C121 replace C104.
5. Supply PMID 18840029 (Edginton 2008) if a third hepatic source is wanted.
