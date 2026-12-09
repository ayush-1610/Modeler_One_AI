# MID3 case-study scout: shortlist (FS-07)

Status: **UNVERIFIED** throughout. Written 2026-12-09 by FS-07 (docs risk). Source index:
`incoming/batch-01/PSP4-5-093-s002.xlsx`, sheet "Application Examples" (Marshall 2016, PMID 27069774).
No `cases/<id>/` folder was created; extraction is FS-02, after the owner approves.

**Why interim.** The brief's stop rule: "if after the 26 PBPK entries fewer than 3 papers qualify, report then instead
of continuing blind". After the 26 entries with modelling approach "Systems Pharmacology and PBPK", **one paper
qualifies on its full text** (PMID 23912563, rivaroxaban), one is conditional (PMID 23133351, needs its Text S1), and
**six cannot be judged without the paywalled full text** (12, 13, 35, 42, 46, 102). The 77 non-PBPK entries were not
screened; they appear in part (iii) as "not screened". The owner decides whether to continue (part vi).

**Update, batch 02 (2026-12-09).** Owner decisions (`docs/plans/FS_TRACKER.md`, "Decisions"): C101 / C102 approved
(C102 held out), C103 / C104 stay conditional, the 77 are not screened, CC BY-NC storage acceptable. The owner then
supplied 5 of the 6 paywalled papers (`incoming/batch-02/`, publisher copyright, internal use only). Judged on full
text: **102 quetiapine kept (3 cases), 35 prodrugs kept (3 cases), 46 diclofenac kept as weak (2 cases), 12 Chen and
13 PhRMA dropped.** Entry 42 (codeine) not yet received. Two batch-02 PDFs carry no journal pagination (accepted
manuscript, article in press); their locations are PDF pages, marked as such.

Access used: Europe PMC REST on `www.ebi.ac.uk` (search, `fullTextXML`). `/supplementaryFiles` returned an HTML error
page (after an HTTP 429) on two attempts for PMC3889826 and PMC3486908, so **no supplements were read**. No other
host was tried. Page numbers: the Europe PMC XML has no page breaks, so locations are given as section, table and
figure; journal page ranges are from Europe PMC metadata.

Case ids: `C1nn` is a suggested range for MID3 cases so as not to collide with FS-08; the coordinator assigns.

## (i) Ranked shortlist (one line per proposed case)

| Rank | Case id (suggested) | PMID | Objective (short) | Scenario tags | Inputs | Data | Access | Platform | Suggested hold-out |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `C101-rivaroxaban-oral-base` | 23912563 | Adult PBPK, IV → oral solution → IR tablet (fasted) | particle-size/dissolution, transporter (P-gp secretion as first-order), nonlinear (dose-dependent F) | ✓ (Table 2; clearance fractions in text) | partial (individual points in Figs 2, 3a–b; oral solution profiles not shown in the main text) | OA, CC BY-NC | PK-Sim 4.2, MoBi 2.3, MATLAB toolbox | no (development) |
| 2 | `C102-rivaroxaban-food-suspension` | 23912563 | Predict IR tablet fed and oral suspension fasted/fed with the C101 model | IR/XR (tablet vs suspension), food, particle-size/dissolution | ✓ (same as C101) | partial (tablet fed: Fig 3c–d; suspension: described in text, figure not in main text, probably ESM, not reached) | OA, CC BY-NC | PK-Sim 4.2 | **yes** (it is the paper's qualification step) |
| 3 (conditional) | `C103-allopurinol-metabolite` | 23133351 | Coupled parent–metabolite PBPK (allopurinol → oxypurinol), then multiple dosing | metabolite | partial (Text S1, Table S1; not reached) | partial (overlay Fig 3A; data from Turnheim 1999, Br J Clin Pharmacol 48:501–509) | OA, CC BY | PK-Sim + MoBi | owner |
| 4 (conditional) | `C104-paracetamol-metabolite` | 23133351 | Paracetamol + glucuronide, sulfate, NAPQI PBPK after 1 g oral | metabolite | partial (Text S1, Table S5; not reached) | partial (overlay; data from Shinoda 2007, Biol Pharm Bull 30:157–161) | OA, CC BY | PK-Sim + MoBi | owner |
| 5 | `C105-quetiapine-ddi` | 24797229 | Adult IR base; CYP3A4 fm / CLint set from ketoconazole and carbamazepine DDI studies | no-IV, DDI-inhibition, DDI-induction | ✓ (Table 1; Methods PDF pp. 5–6) | partial (Fig 2 points; DDI ratios in text, PDF p. 9) | paywalled, owner copy (batch 02) | Simcyp v11 | no (development) |
| 6 | `C106-quetiapine-ir-paediatric` | 24797229 | Predict 400 mg IR bid at steady state in adults and children 10–17 y | no-IV, paediatric | ✓ (as C105) | ✓ (Fig 3A–B individual + mean; Table 2 obs/pred; Table 3 ratios) | paywalled, owner copy | Simcyp v11 paediatric | **yes** |
| 7 | `C107-quetiapine-xr` | 24797229 | Adult XR: release from IVIVC + colonic permeability; 150 mg IR bid vs 300 mg XR qd; XR / XR-F / XR-S | no-IV, IR/XR | partial (release from deconvolution; colonic Peff by sensitivity analysis) | partial (Figs 6, 8 individual points; no obs PK table for XR) | paywalled, owner copy | Simcyp v11, ADAM | no (development) |
| 8 | `C108-midodrine-prodrug` | 23280406 | Predict desglymidodrine after oral midodrine 2.5 and 5 mg from in vitro conversion | no-IV, prodrug, metabolite | ✓ (Table 3) | partial (Fig 3A–B means digitised by the authors from 2 literature studies; Table 4) | paywalled, owner copy | Berkeley-Madonna 8.3.14 (lumped PBPK) | **yes** |
| 9 | `C109-mycophenolate-prodrug` | 23280406 | Predict MPA after 1500 mg oral MMF from in vitro conversion | no-IV, prodrug, metabolite, EHC | ✓ (Table 3) | partial (Fig 2 means; Table 4) | paywalled, owner copy | Berkeley-Madonna 8.3.14 | no |
| 10 | `C110-bambuterol-prodrug` | 23280406 | Terbutaline after IV and oral bambuterol; oral prediction failed (~10-fold): mechanism case | prodrug, metabolite | ✓ (Table 3) | partial (Fig 4A–B means; Table 4) | paywalled, owner copy | Berkeley-Madonna 8.3.14 | no |
| 11 (weak) | `C111-diclofenac-pellet-fasted` | 24462791 | Predict fasted profile of enteric-coated pellets (50 mg) from biorelevant dissolution | no-IV, particle-size/dissolution | partial (solubility, dissolution, Papp; no pKa, logP, fu, B:P, CLint; disposition = literature IV 3-compartment) | partial (means from Scheidel 1994 via Fig 4) | paywalled, owner copy | STELLA 9.1 (compartmental absorption) | owner (candidate) |
| 12 (weak) | `C112-diclofenac-pellet-food` | 24462791 | Fed profile (1077 kcal); pellet gastric emptying chosen against observed data | no-IV, particle-size/dissolution, food | partial (as C111) | partial (means from Scheidel 1994 via Fig 8) | paywalled, owner copy | STELLA 9.1 | no (fed emptying effectively fitted) |

Not proposed as a case: rivaroxaban **paediatric** (PMID 23912563). The paper predicts children only by simulation
(Fig 4) with no observed paediatric PK; the paediatric trial (NCT01145859) was "currently ongoing". It becomes a case
only if the owner supplies published paediatric data.

## (ii) Per-case detail

### C101 / C102, rivaroxaban (PMID 23912563)
- **Citation:** Willmann S, Becker C, Burghaus R, et al. Development of a paediatric population-based model of the
  pharmacokinetics of rivaroxaban. Clin Pharmacokinet 2014;53(1):89–102. DOI 10.1007/s40262-013-0090-5, PMC3889826.
- **Objective and context of use, as stated:** Abstract, Objective (p. 89): "The objective of this study was to
  develop and qualify a physiologically based pharmacokinetic (PBPK) model for rivaroxaban doses of 10 and 20 mg in
  adults and to scale this model to the paediatric population (0–18 years) to inform the dosing regimen for a clinical
  study of rivaroxaban in paediatric patients." Introduction, last paragraph: "The second objective was to predict the
  pharmacokinetic properties of rivaroxaban in children and to use this information to guide dosing in a paediatric
  phase I trial". Context of use beyond that: not stated.
- **Drug:** rivaroxaban, small molecule, oral (IV given experimentally in Study B only).
- **Inputs available and where:** Table 2: MW 435.89 g/mol; plasma fu 5.1 %; water solubility 7 mg/L; FaSSIF 20 mg/L
  (used fasted); FeSSIF 80 mg/L (used fed); cLogP / cLogMA 2.39 (in silico, Bayer tool), fitted lipophilicity 2.275;
  intestinal permeability 4.74e-6 cm/s (small), 9.48e-6 cm/s (large), both fitted. Methods, "Clearance Processes":
  fractions 6 % GFR, 30 % tubular secretion, 7 % faecal unchanged, 18 % CYP3A4/5, 14 % CYP2J2, 14 % hydrolysis,
  11 % unaccounted; GFR × fu ≈ 6.1 mL/min; tubular secretion set at 30 mL/min. Methods, "PBPK Model for Oral
  Administration": particle median diameter 3 µm, diffusion coefficient 4.9e-5 cm²/s (fitted), diffusion layer 20 µm
  (PK-Sim default); fed meal 593–1,051 kcal; fed gastric emptying fitted to Study E. Several values are "Bayer
  HealthCare data on file" (Table 2, footnote b). No pKa, B:P or CLint values are given.
- **Observed data and where:** Table 1 lists studies A–H (healthy male adults). Fig 2: individual plasma
  concentrations after 1 mg IV 30-min infusion (Study B). Fig 3a–d: individual concentrations, IR tablet 10 and 20 mg,
  fasted (a, b) and fed (c, d). Oral solution 5 and 10 mg (Study C) and suspension 10/20 mg fasted, 20 mg fed: results
  described in Results text; no figure in the main text (probably the ESM, not reached). Studies E–H food data: Table 1
  summaries only. All profiles need digitising.
- **Development vs evaluation, as the paper uses them:** development: Study B IV (lipophilicity fit), Study C oral
  solution (small-intestine permeability), Study D site-of-absorption (large-intestine permeability), tablets 10/20 mg
  fasted (diffusion coefficient fitted on AUC, "data not shown"), Study E fed (gastric emptying fit). Evaluation
  ("qualification"): "independent data sets" of tablets 10/20 mg fasted and fed (Fig 3) and suspension (text).
  **Open point:** the fasted-tablet data appear both as the dissolution fit and in the qualification figure; FS-02
  must resolve which arms are independent.
- **Platform:** PK-Sim 4.2 and MoBi 2.3 (Bayer Technology Services); MATLAB R2010b with MoBi Toolbox 2.3.
- **Proposed split:** C101 = IV + oral solution + fasted tablet (development); C102 = fed tablet and suspension
  predicted, not fitted (evaluation). Suggested hold-out: C102.
- **Access:** open access, Creative Commons Attribution Noncommercial. Stored:
  `incoming/batch-01/fulltext/23912563/`. Supplement not reached.

### C103 / C104, allopurinol and paracetamol (PMID 23133351), conditional
- **Citation:** Krauss M, Schaller S, Borchers S, Findeisen R, Lippert J, Kuepfer L. Integrating cellular metabolism
  into a multiscale whole-body model. PLoS Comput Biol 2012;8(10):e1002750. DOI 10.1371/journal.pcbi.1002750,
  PMC3486908. The MID3 index gives PMID 3133351, which Europe PMC resolves to an unrelated 1988 paper.
- **Objective as stated (Abstract):** "We here present an approach relying on dynamic flux balance analysis that
  allows the integration of metabolic networks at the cellular scale into standardized physiologically-based
  pharmacokinetic models at the whole-body level." Drug-specific context of use: not stated.
- **Inputs:** fitted and physicochemical parameters in Text S1 (Tables S1, S5), not reached. Results text:
  allopurinol model fitted "four physiological parameters … as well as four physicochemical parameters"; paracetamol
  "Eight model parameters were identified", plus 3, 3 and 4 for the metabolites.
- **Observed data:** literature, overlaid in figures: allopurinol/oxypurinol after 200 mg oral (Fig 3A; Turnheim
  1999); paracetamol and metabolites after 1 g oral (Fig 6A; Shinoda 2007). Data are in those source papers, not
  tabulated here.
- **Why conditional:** the objective is a method demonstration rather than a drug question, the inputs are mainly
  fitted, and the supplement is not reached. Kept only as a possible `metabolite` case; the owner decides.
- **Platform:** PK-Sim and MoBi (versions in Text S1, not reached). **Access:** CC BY. Stored:
  `incoming/batch-01/fulltext/23133351/`.

### C105 / C106 / C107, quetiapine (PMID 24797229), batch 02
- **Citation:** Johnson TN, Zhou D, Bui KH. Development of physiologically based pharmacokinetic model to evaluate the
  relative systemic exposure to quetiapine after administration of IR and XR formulations to adults, children and
  adolescents. Biopharm Drug Dispos 2014;35(6):341–352. DOI 10.1002/bdd.1899. Owner's copy is the accepted manuscript
  (no journal pagination): pages below are **PDF pages**.
- **Objective and context of use, as stated:** PDF p. 2: "The purpose of current study was to use
  physiologically-based pharmacokinetic modeling (PBPK) to quantitatively predict the PK of the XR formulation in
  children and adolescents." PDF p. 4: "…to predict the PK of quetiapine XR in pediatrics and to estimate the relative
  bioavailability between IR and XR formulation in pediatrics." Context: "can help inform dosing regimens in pediatrics
  using quetiapine XR formulation" (PDF p. 2); nothing further stated.
- **Drugs:** quetiapine (oral; no IV). Perpetrators: ketoconazole 200 mg, carbamazepine 300 mg (Fig 2 legends).
- **Inputs and where:** Table 1 (PDF p. 21): MW 384; logP 2.86; pKa 3.46, 6.93 (diprotic base); fu 0.17; B:P 1.26
  (predicted in Simcyp); Vss 4.5 L/kg (predicted); intrinsic solubility 0.43 mg/ml; PSA 48.3; ka 1.77 h⁻¹ (internal
  data); CLpo 65–138 L/h; CLR 0.13; Peff 43.3 / 47.4 (Caco-2 pH 7.4 / 6.5), 34.8 (MDCK-II), unit as printed "cm/s";
  Kp values. Methods: HLM CLuint printed "206 l/min/mg" (PDF p. 5, unit garbled in the text layer: check the PDF);
  fm CYP3A4 / 2C9 / 2D6 95 / 4 / 1 %, FG 0.9 (PDF p. 5); CYP CLint 1.34 / 0.106 / 0.24 µL/min/pmol (PDF pp. 5–6),
  then 3A4 optimised, 2C9 / 2D6 set at 0.027 / 0.97 µL/min/pmol (PDF p. 9); XR % absorbed from IVIVC at 0–24 h and
  colonic Peff 2 × 10⁻⁴ cm/s (PDF p. 6). Several inputs are AstraZeneca "internal data".
- **Observed data and where:** studies 1–6 (PDF p. 7). Fig 2 (PDF p. 26): DDI profiles (points); DDI ratios in text
  (PDF p. 9): ketoconazole AUC obs 6.20-fold vs pred 4.95, Cmax 3.35 vs 3.56; carbamazepine AUC 0.13 vs 0.16, Cmax,ss
  0.2 vs 0.27. Fig 3A–B (PDF p. 27): 400 mg IR bid, adults n = 26, children 10–17 y n = 27 (individual and mean).
  Table 2 (PDF p. 22): observed geometric-mean AUC, Cmax, tmax, CL/F per age band. Table 3 (PDF p. 23): child/adult
  ratios. Fig 6 (150 mg IR bid vs 300 mg XR qd, n = 24) and Fig 8 (400 mg XR, XR-F, XR-S, n = 16): individual points.
  All profiles need digitising.
- **Development vs evaluation, as the paper uses them** ("learn and confirm", Fig 1, PDF p. 25): DDI studies 1–2 used
  to optimise CYP3A4 CLint (development, C105); IR adults and children, studies 3–4, "evaluated by comparison"
  (evaluation, C106); study 5 sets colonic permeability by sensitivity analysis (development, C107); study 6 XR
  formulations "further validated" (evaluation inside C107). Paediatric XR (Fig 9, Table 4) is prediction only: no
  observed paediatric XR data (PDF p. 2), so **not a case**.
- **Platform:** Simcyp v11 with paediatric module and ADAM; minimal (SAC) and full PBPK; adult DDI simulations used
  first-order absorption (PDF p. 6).
- **Open points:** two CLint sets (PDF pp. 5–6 vs p. 9); CLuint unit; Peff units as printed; adult IR study was mixed
  race but simulated as North European Caucasian (PDF p. 10); adult Cmax 1124 in Table 2 vs 1126 in text (PDF p. 10).
- **Access:** paywalled; owner's copy `incoming/batch-02/bdd.1899.pdf`.

### C108 / C109 / C110, midodrine, mycophenolate mofetil, bambuterol (PMID 23280406), batch 02
- **Citation:** Malmborg J, Ploeger BA. Predicting human exposure of active drug after oral prodrug administration,
  using a joined in vitro/in silico-in vivo extrapolation and physiologically-based pharmacokinetic modeling approach.
  J Pharmacol Toxicol Methods 2013;67(3):203–213. DOI 10.1016/j.vascn.2012.12.002. Printed page = PDF page + 202.
- **Objective, as stated (p. 204):** "In this study, a PBPK–IVIVE approach is presented to predict human exposure of
  active drug after oral prodrug administration." The drugs "were selected on the basis of having different functional
  groups attached to the active moiety and the availability of clinical PK data of the active moiety after oral
  prodrug administration from literature" (p. 204). Context: retrospective evaluation of a prodrug-screening approach
  (Abstract, p. 203); no regulatory context of use stated.
- **Inputs and where (Table 3, p. 209), prodrug / active:** MW 433.5 / 320.34 (MMF / MPA), 254.28 / 197.23 (midodrine
  / DGM), 367.44 / 225.29 (bambuterol / terbutaline); elogD, pKa, fu, B/P, ka (Caco-2), CL (hepatocyte CLint by
  regression), Vss (QSAR) and Kp per compound; conversion rates in human intestinal fluid and blood (h⁻¹) and % active
  formed in liver S9. Methods §2.2–2.11 (pp. 205–208); physiology Table 2 (p. 208).
- **Observed data and where:** literature studies (Table 1, p. 205), shown as means "derived by digitizing the data in
  the published figures" (§2.13, p. 208). C109: Fig 2 (p. 209), MPA after 1500 mg MMF, n = 12 (Bullingham 1996).
  C108: Fig 3A–B (p. 210), DGM after 2.5 mg (n = 12, Grobecker & Kees 1993) and 5 mg (n = 15, Lamarre-Cliché 2008).
  C110: Fig 4A–B (p. 210), terbutaline after 270 µg/kg oral and 30 µg/kg IV bambuterol (Nyberg 1998). Observed and
  predicted Cmax, Tmax, AUC, F: Table 4 (p. 211).
- **Development vs evaluation:** all arms are prospective predictions, nothing fitted (§2.13, p. 208). Proposed: C108
  hold-out; C110 IV arm for development, oral arm as the mechanism test.
- **Platform:** custom 6-compartment lumped PBPK with 9-segment GI transit, Berkeley-Madonna 8.3.14 (pp. 207–208); not
  PK-Sim.
- **Open points:** C109 model omits enterohepatic recycling, "reported to contribute 40% to the overall MPA exposure"
  (p. 211). C108 predicted Tmax ~2-fold late (p. 209); two doses from two studies. C110 oral prediction failed (Table
  4: F obs 0.1 vs pred 0.97) and the cause is unresolved ("additional studies would be required", p. 212). Table 4
  dose column (18.9 mg oral, 2.1 mg IV) looks like µg/kg × 70 kg, not stated.
- **Access:** paywalled; owner's copy `incoming/batch-02/j.vascn.2012.12.002.pdf`.

### C111 / C112, diclofenac pellets (PMID 24462791), batch 02, weak
- **Citation:** Kambayashi A, Blume H, Dressman JB. Predicting the oral pharmacokinetic profiles of multiple-unit
  (pellet) dosage forms using a modeling and simulation approach coupled with biorelevant dissolution testing: case
  example diclofenac sodium. Eur J Pharm Biopharm 2014;87(2):236–243. DOI 10.1016/j.ejpb.2014.01.007. Owner's copy is
  the article in press: pages below are **PDF pages**.
- **Objective, as stated:** Abstract (PDF p. 1): "The objective of this research was to characterize the dissolution
  profile of a poorly soluble drug, diclofenac, from a commercially available multiple-unit enteric coated dosage form,
  Diclo-Puren® capsules, and to develop a predictive model for its oral pharmacokinetic profile." Context of use: not
  stated.
- **Drug:** diclofenac sodium, single 50 mg oral dose, enteric-coated pellets in a capsule.
- **Inputs and where:** Table 1 (PDF p. 5): solubility in FaSSGF / FaSSIF-V2 / FeSSGF / FeSSIF-V2 (0.001 / 1.871 /
  1.624 / 0.676 mg/mL, from ref 27), dissolution z values and lag times; Table 2: after FaSSGF pre-exposure; Caco-2
  Papp 20.2 × 10⁻⁶ cm/s (§2.7.5, PDF p. 4); oral bioavailability 54 % (§2.6, PDF p. 3); fed meal 1077 kcal (PDF p. 3).
  Model-specific (STELLA): IV 3-compartment disposition (Willis 1979), Weibull pellet gastric emptying, fluid volumes.
  Not stated: pKa, logP, fu, B:P, CLint, MW value.
- **Observed data and where:** means from Scheidel B et al., Arzneimittelforschung 1994;44:544–550 (ref 29; 12 male
  subjects, fasted and fed), overlaid in Fig 4 (fasted, PDF p. 5) and Fig 8a–c (fed, PDF p. 7). No individual data,
  SDs or tables; the source paper is needed.
- **Development vs evaluation:** fasted: four gastric-emptying / pre-exposure options compared with the observed
  profile, best one chosen, no PK fitting (C111, candidate hold-out). Fed: Weibull η / β varied and η 4.0 h, β 8.0
  chosen to match (Fig 8b), effectively a fit (C112). Fed simulation "based on many assumptions" (PDF p. 7).
- **Platform:** STELLA 9.1 (compartmental absorption + 3-compartment disposition), GraphPad Prism 5.0.
- **Why weak:** no disposition inputs a PK-Sim build could use; observed data second-hand; the source model is not a
  whole-body PBPK.
- **Access:** paywalled; owner's copy `incoming/batch-02/j.ejpb.2014.01.007.pdf`.

### Dropped from batch 02
- **12, Chen 2012 (PMID 22228214):** "Compound 1–4" from Genentech, not named; inputs only as ranges or single values
  (Table 1, p. 90: cLogP ranges, pKa class, fup, fumic); MW range 400–600 g/mol across the set (p. 90); doses, CLint,
  B:P not stated ("a dose regimen matched to that of the representative clinical PK study", p. 91). Observed means
  exist (Table 3, Figs 1–4) but cannot be simulated without doses. Platform Simcyp 10.1 sp2 (p. 87).
- **13, Poulin 2011 (PMID 21541937):** objective is method assessment over "a diverse and blinded dataset of 108
  compounds" (p. 4134); compounds coded; results only as fold-error summaries (Tables 3–5, pp. 4142–4147), no
  concentration–time data. Companion PhRMA papers would not give named compounds; not worth requesting.

## (iii) Screening table, all 103 entries

Order of the brief: the 26 "Systems Pharmacology and PBPK" entries were screened (on full text where open, otherwise
on the Europe PMC abstract); the other 77 were **not screened** because the stop rule was reached. Columns: index
number, PMID as given in the index, modelling approach, key theme, title (truncated), decision, one-phrase reason.

| # | PMID | Approach | Theme | Title | Decision | Reason |
|---|---|---|---|---|---|---|
| 1 | 3133351 | Systems Pharmacology and PBPK | PK | Integrating cellular metabolism into a multiscale whole-body model. Krauss M, Schaller S, … | conditional | PK-Sim/MoBi multiscale method paper; allopurinol/oxypurinol and paracetamol + 3 metabolites fitted to literature human PK (refs 43, 65); inputs in Text S1 (not reached); objective methodological. Index PMID 3133351 is wrong: the paper is PMID 23133351 |
| 2 | 24402116 | Systems Pharmacology and PBPK | Design | A multiscale model of interleukin-6-mediated immune regulation in Crohn's disease and its … | dropped | QSP (IL-6 signalling), no client-style PK inputs |
| 3 | 24427523 | Systems Pharmacology and PBPK | Efficacy | Systems pharmacology of the nerve growth factor pathway: use of a systems biology model fo… | dropped | QSP target selection (NGF pathway), no PK data |
| 4 | 23212239 | Systems Pharmacology and PBPK | Efficacy | Cross-membrane signal transduction of receptor tyrosine kinases (RTKs): from systems biolo… | dropped | QSP signalling review/method, no PK data |
| 5 | 23943608 | Systems Pharmacology and PBPK | Clinical Viability | Computational Modeling of ERBB2-Amplified Breast Cancer Identifies Combined ErbB2/3 Blocka… | dropped | QSP oncology signalling, no PK data |
| 6 | 23945606 | Systems Pharmacology and PBPK | Design | A Generic Integrated Physiologically based Whole-body Model of the Glucose-Insulin-Glucago… | dropped | glucose-insulin-glucagon physiology model, no drug inputs |
| 7 | 22174430 | Semi-mechanistic PKPD | Efficacy | Identification of the mechanism of action of a glucokinase activator from oral glucose tol… | not screened | stop rule reached after the 26 PBPK entries |
| 8 | 24026253 | Systems Pharmacology and PBPK | Efficacy | Systems pharmacology models can be used to understand complex pharmacokinetic-pharmacodyna… | dropped | QSP 5-LO inhibitors, PKPD focus; not checked further |
| 9 | 24500431 | Systems Pharmacology and PBPK | Efficacy | A model-based approach to investigating the pathophysiological mechanisms of hypertension … | dropped | QSP hypertension physiology (Guyton), no drug PBPK inputs |
| 10 | 23665277 | Empirical PKPD, Semi-mechanistic PKPD | Clinical Viability | The virtue of translational PKPD modeling in drug discovery: selecting the right clinical … | not screened | stop rule reached after the 26 PBPK entries |
| 11 | 23726890 | Empirical PKPD, Semi-mechanistic PKPD | Clinical Viability | Model-based drug discovery: implementation and impact. Visser SA, Aurell M, Jones RD, Schu… | not screened | stop rule reached after the 26 PBPK entries |
| 12 | 22228214 | Semi-mechanistic PKPD, Systems Pharmacology and PBPK | PK | Application of IVIVE and PBPK modeling in prospective prediction of clinical pharmacokinet… | dropped | full text (batch 02): coded Genentech compounds; inputs only as ranges; dose, CLint, B:P not stated |
| 13 | 21541937 | Systems Pharmacology and PBPK | PK | PHRMA CPCDC initiative on predictive models of human pharmacokinetics, part 5: Prediction … | dropped | full text (batch 02): blinded coded compounds, no per-compound objective, no observed profiles (summary metrics only) |
| 14 | 21847689 | Empirical PKPD | Design | Quantitative PK–PD Model-Based Translational Pharmacology of a Novel Kappa Opioid Receptor… | not screened | stop rule reached after the 26 PBPK entries |
| 15 | 21336535 | Semi-mechanistic PKPD | PK, Efficacy | From target selection to the minimum acceptable biological effect level for human study: u… | not screened | stop rule reached after the 26 PBPK entries |
| 16 | 23060797 | Semi-mechanistic PKPD | Efficacy | Integrating experimentation and quantitative modeling to enhance discovery of Beta amyloid… | not screened | stop rule reached after the 26 PBPK entries |
| 17 | 23568527 | Systems Pharmacology and PBPK | Clinical Viability | Systems pharmacology modeling of drug-induced modulation of thyroid hormones in dogs and t… | dropped | QSP thyroid hormones, dog → human; PD focus |
| 18 | — | Semi-mechanistic PKPD | PK | Modeling and simulation support for design of first-in-man studies: the MABEL approach – P… | not screened | stop rule reached after the 26 PBPK entries |
| 19 | 22414855 | Semi-mechanistic PKPD | PK | A model-based approach to predicting the human pharmacokinetics of a monoclonal antibody e… | not screened | stop rule reached after the 26 PBPK entries |
| 20 | 23771513 | Empirical PKPD | Clinical Viability | Death receptor 5 agonistic antibody PRO95780: preclinical pharmacokinetics and concentrati… | not screened | stop rule reached after the 26 PBPK entries |
| 21 | 21647578 | Empirical PKPD | Efficacy, Design | Translational PK-PD modelling of molecular target modulation for the AMPA receptor positiv… | not screened | stop rule reached after the 26 PBPK entries |
| 22 | 24667227 | Empirical PKPD | Safety & Tolerability | Model-based analysis of thromboxane B₂ and prostaglandin E₂ as biomarkers in the safety ev… | not screened | stop rule reached after the 26 PBPK entries |
| 23 | 23197247 | Empirical PKPD | Design | Application of ED-optimality to screening experiments for analgesic compounds in an experi… | not screened | stop rule reached after the 26 PBPK entries |
| 24 | 22711220 | Empirical PKPD | Efficacy | Evaluation of an innovative population pharmacokinetic-based design for behavioral pharmac… | not screened | stop rule reached after the 26 PBPK entries |
| 25 | — | Semi-mechanistic PKPD | Design | Internal decision making PK-PD modeling to support go/no go decisions for a novel gp120 in… | not screened | stop rule reached after the 26 PBPK entries |
| 26 | 23712554 | Semi-mechanistic PKPD | Design | A semi-physiological model of amyloid-β biosynthesis and clearance in human cerebrospinal … | not screened | stop rule reached after the 26 PBPK entries |
| 27 | 24862330 | Empirical PKPD | PK, Design | Modeling and Simulation Approach to Support Dosing and Study Design Requirements for Treat… | not screened | stop rule reached after the 26 PBPK entries |
| 28 | 24941311 | Semi-mechanistic PKPD | PK, Effficacy, Design | Model-Based Optimal Design and Execution of the First-Inpatient Trial of the Anti-IL-6, Ol… | not screened | stop rule reached after the 26 PBPK entries |
| 29 | 23782955 | Empirical DT | Design | An adaptive-design dose-ranging study of PD 0348292, an oral factor Xa inhibitor, for thro… | not screened | stop rule reached after the 26 PBPK entries |
| 30 | 16906456 | MBMA | Design | Application of clinical trial simulation to compare proof-of-concept study designs for dru… | not screened | stop rule reached after the 26 PBPK entries |
| 31 | 23884206 | MBMA | Design | Clinical Trial Simulation to Inform Phase 2: Comparison of Concentrated vs. Distributed Fi… | not screened | stop rule reached after the 26 PBPK entries |
| 32 | 12087349 | Empirical PKPD | Design | Lessons learned from a phase III population pharmacokinetic study of cariporide in coronar… | not screened | stop rule reached after the 26 PBPK entries |
| 33 | 24060672 | Systems Pharmacology and PBPK | PK | PBPK models for the prediction of in vivo performance of oral dosage forms. Kostewicz ES, … | dropped | review (OrBiTo), no case data |
| 34 | 22287668 | Empirical PKPD | Clinical Viability | Exploratory translational modeling approach in drug development to predict human brain pha… | not screened | stop rule reached after the 26 PBPK entries |
| 35 | 23280406 | Systems Pharmacology and PBPK | PK | Predicting human exposure of active drug after oral prodrug administration, using a joined… | kept | full text (batch 02): MMF, midodrine, bambuterol; inputs Table 3, data Figs 2–4 / Table 4 (digitised literature); lumped PBPK, Berkeley-Madonna |
| 36 | 20554023 | Systems Pharmacology and PBPK | PK | Mechanism-based prediction of particle size-dependent dissolution and absorption: cilostaz… | dropped | dog PK only (cilostazol), no human data |
| 37 | 21981752 | Systems Pharmacology and PBPK | Clinical Viability | Using absorption simulation and gastric pH modulated dog model for formulation development… | dropped | proprietary compound A; dog + human PPI study, inputs not public (abstract) |
| 38 | 23887724 | Semi-mechanistic PKPD | PK | A Nonlinear Mixed Effects Pharmacokinetic Model for Dapagliflozin and Dapagliflozin 3-O-gl… | not screened | stop rule reached after the 26 PBPK entries |
| 39 | 23965782 | Empirical PKPD | PK, Risk/Benefit | Pharmacometric Analyses to Support Early Development Decisions for LY2878735: A Novel Sero… | not screened | stop rule reached after the 26 PBPK entries |
| 40 | 24522402 | Empirical PKPD | PK | Population pharmacokinetics of afatinib, an irreversible ErbB family blocker, in patients … | not screened | stop rule reached after the 26 PBPK entries |
| 41 | 21860339 | Empirical PKPD | PK | Integration of absorption, distribution, metabolism, and elimination genotyping data into … | not screened | stop rule reached after the 26 PBPK entries |
| 42 | 22352453 | Systems Pharmacology and PBPK | PK | PBPK based: Pharmacogenomics of codeine, morphine, and morphine-6-glucuronide: model-based… | pending full text | codeine/morphine/M6G PBPK (PK-Sim), PGx/renal/CYP3A4; observed data presence not confirmed (abstract says virtual trial); paywalled, not yet received |
| 43 | 22398858 | Empirical PKPD | PK | A combined pharmacometric analysis of dabigatran etexilate in healthy volunteers and patie… | not screened | stop rule reached after the 26 PBPK entries |
| 44 | 24682029 | MBMA | PK | Prediction of Clinical Irrelevance of PK Differences in Atorvastatin Using PK/PD Models De… | not screened | stop rule reached after the 26 PBPK entries |
| 45 | — | Empirical DT | Efficacy | A longitudinal model-based test as primary analysis in phase III is appropriate provided i… | not screened | stop rule reached after the 26 PBPK entries |
| 46 | 24462791 | Systems Pharmacology and PBPK | PK | Predicting the oral pharmacokinetic profiles of multiple-unit (pellet) dosage forms using … | kept (weak) | full text (batch 02): dissolution inputs Tables 1–2; data second-hand (Scheidel 1994); STELLA compartmental absorption, no PBPK disposition inputs |
| 47 | 24027111 | Empirical PKPD | PK, Efficacy, Design | The use of pharmacometrics to optimize biosimilar development. Dodds M, Chow V, Markus R, … | not screened | stop rule reached after the 26 PBPK entries |
| 48 | 20039105 | Empirical PKPD | PK | Population in vitro-in vivo correlation model for pramipexole slow-release oral formulatio… | not screened | stop rule reached after the 26 PBPK entries |
| 49 | 21300721 | Systems Pharmacology and PBPK | Safety & Tolerability | Simulation of multiple ion channel block provides improved early prediction of compounds' … | dropped | cardiac ion-channel safety model, no PK |
| 50 | 24218541 | Empirical PKPD | PK, Efficacy | Preclinical to clinical translation of tofacitinib, a Janus kinase inhibitor, in rheumatoi… | not screened | stop rule reached after the 26 PBPK entries |
| 51 | 23567074 | Empirical PKPD | Clinical Viability, Risk/Benefit | Translational pharmacokinetic–pharmacodynamic modeling of QTc effects in dog and human.  P… | not screened | stop rule reached after the 26 PBPK entries |
| 52 | 22875368 | Systems Pharmacology and PBPK | Safety & Tolerability | In vitro to in vivo extrapolation and species response comparisons for drug-induced liver … | dropped | QSP DILI (DILIsym), no client-style PK case |
| 53 | 23351036 | Empirical PKPD | Clinical Viability | Identifying the translational gap in the evaluation of drug-induced QTc interval prolongat… | not screened | stop rule reached after the 26 PBPK entries |
| 54 | 21870203 | Semi-mechanistic PKPD | Efficacy | Pharmacodynamic model of sodium-glucose transporter 2 (SGLT2) inhibition: implications for… | not screened | stop rule reached after the 26 PBPK entries |
| 55 | 19199043 | Empirical PKPD, Semi-mechanistic PKPD | PK, Safety&Tolerability | Model-based decision making in early clinical development: minimizing the impact of a bloo… | not screened | stop rule reached after the 26 PBPK entries |
| 56 | 23887363 | Empirical PKPD, Systems Pharmacology and PBPK | Efficacy | Integrated pharmacometrics and systems pharmacology model-based analyses to guide GnRH rec… | dropped | GnRH QSP/PKPD (endocrine), PD focus |
| 57 | 20927084 | Semi-mechanistic PKPD | Safety & Tolerability | Prediction of neutropenia-related effects of a new combination therapy with the anticancer… | not screened | stop rule reached after the 26 PBPK entries |
| 58 | 24429592 | Systems Pharmacology and PBPK | Clinical Viability | A systems pharmacology perspective on the clinical development of Fatty Acid amide hydrola… | dropped | QSP FAAH inhibitors, PD focus |
| 59 | 24571584 | Systems Pharmacology and PBPK | Risk/Benefit | The university of Virginia/Padova type 1 diabetes simulator matches the glucose traces of … | dropped | T1D glucose simulator, no drug PBPK |
| 60 | 23606523 | Semi-mechanistic PKPD | Efficacy | A model-based approach to predict longitudinal HbA1c, using early phase glucose data from … | not screened | stop rule reached after the 26 PBPK entries |
| 61 | 20974604 | Empirical PKPD | Efficacy | Lack of efficacy of the selective iNOS inhibitor GW274150 in prophylaxis of migraine heada… | not screened | stop rule reached after the 26 PBPK entries |
| 62 | 21526168 | Systems Pharmacology and PBPK | Clinical Viability, Risk/Benefit | Evaluation of the efficacy and safety of rivaroxaban using a computer model for blood coag… | dropped | coagulation QSP (rivaroxaban PD); PK not from client-style inputs (full text checked) |
| 63 | 19602719 | Empirical PKPD | Safety & Tolerability | A thorough QTc study to assess the effect of sitagliptin, a DPP4 inhibitor, on ventricular… | not screened | stop rule reached after the 26 PBPK entries |
| 64 | 19841922 | Empirical PKPD | Efficacy | Preclinical pharmacokinetic/pharmacodynamic models to predict synergistic effects of co-ad… | not screened | stop rule reached after the 26 PBPK entries |
| 65 | 23263773 | Semi-mechanistic PKPD | Efficacy | Assessment of glycemic response to an oral glucokinase activator in a proof of concept stu… | not screened | stop rule reached after the 26 PBPK entries |
| 66 | 24812409 | Empirical PKPD | Efficacy | Preclinical optimization of MDM2 antagonist scheduling for cancer treatment by using a mod… | not screened | stop rule reached after the 26 PBPK entries |
| 67 | 20062994 | Semi-mechanistic PKPD | Efficacy | Semi-mechanistic population pharmacokinetic/pharmacodynamic model for neutropenia followin… | not screened | stop rule reached after the 26 PBPK entries |
| 68 | — | Empirical PKPD | Design | Dose finding under model uncertainty—a case study based on a multiregional clinical trial … | not screened | stop rule reached after the 26 PBPK entries |
| 69 | 23754735 | Empirical PKPD | Design | Population pharmacokinetics of JNJ-37822681, a selective fast-dissociating dopamine D₂-rec… | not screened | stop rule reached after the 26 PBPK entries |
| 70 | 22777045 | Empirical PKPD | Safety & Tolerability | Feasibility of a fixed-dose regimen of pyrazinamide and its impact on systemic drug exposu… | not screened | stop rule reached after the 26 PBPK entries |
| 71 | — | Empirical PKPD | Risk/Benefit | Support of Modeling & Simulation for getting drug approval of non-tested dosing scheme : 2… | not screened | stop rule reached after the 26 PBPK entries |
| 72 | 17962428 | Empirical PKPD | Risk/Benefit | Modeling and simulation of abatacept exposure and interleukin-6 response in support of rec… | not screened | stop rule reached after the 26 PBPK entries |
| 73 | 17192508 | Empirical PKPD | PK | Population Pharmacokinetic–Based Dosing of Intravenous Busulfan in Pediatric Patients  Boo… | not screened | stop rule reached after the 26 PBPK entries |
| 74 | 24118047 | Empirical PKPD | Clinical Viability | A model-based approach for the evaluation of once daily dosing of lamivudine in HIV-infect… | not screened | stop rule reached after the 26 PBPK entries |
| 75 | 23891432 | Empirical PKPD | PK, Efficacy | Population pharmacokinetics of daptomycin in patients affected by severe Gram-positive inf… | not screened | stop rule reached after the 26 PBPK entries |
| 76 | 11709326 | Empirical PKPD | Clinical Viability | Population pharmacokinetics and use of Monte Carlo simulation to evaluate currently recomm… | not screened | stop rule reached after the 26 PBPK entries |
| 77 | 24850445 | MBMA | Clinical Viability | Model-based meta-analysis for quantifying Paclitaxel dose response in cancer patients. Lu … | not screened | stop rule reached after the 26 PBPK entries |
| 78 | 24113674 | Empirical PKPD | Efficacy | Population pharmacokinetic-pharmacodynamic modeling of haloperidol in patients with schizo… | not screened | stop rule reached after the 26 PBPK entries |
| 79 | 23478962 | Semi-mechanistic PKPD | Efficacy | Quantifying subpopulation synergy for antibiotic combinations via mechanism-based modeling… | not screened | stop rule reached after the 26 PBPK entries |
| 80 | 23288352 | MBMA | Clinical Viability | Has inhibition of Aβ production adequately been tested as therapeutic approach in mild AD?… | not screened | stop rule reached after the 26 PBPK entries |
| 81 | 18325493 | Empirical PKPD | PK, Efficacy | Using pharmacokinetic-pharmacodynamic modelling as a tool for prediction of therapeutic ef… | not screened | stop rule reached after the 26 PBPK entries |
| 82 | 23791777 | Systems Pharmacology and PBPK | Efficacy | High-resolution peripheral quantitative computed tomography and finite element analysis of… | dropped | bone strength imaging/FE model, no PK |
| 83 | 24837591 | Empirical PKPD | Design | A model-based meta-analysis of monoclonal antibody pharmacokinetics to guide optimal first… | not screened | stop rule reached after the 26 PBPK entries |
| 84 | 22048227 | MBMA | Commercial Viability | A dose-response meta-analysis for quantifying relative efficacy of biologics in rheumatoid… | not screened | stop rule reached after the 26 PBPK entries |
| 85 | — | MBMA | PK, Efficacy | Phase 2b dose selection for the treatment of autoimmune disorders leveraging comparator da… | not screened | stop rule reached after the 26 PBPK entries |
| 86 | 16109054 | MBMA | Clinical Viability, Efficacy | Therapeutic benefit of eletriptan compared to sumatriptan for the acute relief of migraine… | not screened | stop rule reached after the 26 PBPK entries |
| 87 | — | Empirical DT, MBMA | Design | PPAR phase III dose selection using a general PPAR (two case studies in one presentation) … | not screened | stop rule reached after the 26 PBPK entries |
| 88 | 22760002 | MBMA | Clinical Viability | Longitudinal Model-Based Meta-Analysis in Rheumatoid Arthritis: An Application Toward Mode… | not screened | stop rule reached after the 26 PBPK entries |
| 89 | 24172651 | Semi-mechanistic PKPD | Efficacy | Longitudinal Modeling of the Relationship Between Mean Plasma Glucose and HbA1c Following … | not screened | stop rule reached after the 26 PBPK entries |
| 90 | 23468467 | MBMA | Efficacy | A novel model-based meta-analysis to indirectly estimate the comparative efficacy of two m… | not screened | stop rule reached after the 26 PBPK entries |
| 91 | 22566747 | Empirical DT | Commercial Viability | Health and economic outcomes for exenatide once weekly, insulin, and pioglitazone therapie… | not screened | stop rule reached after the 26 PBPK entries |
| 92 | 23912563 | Systems Pharmacology and PBPK | PK | Development of a paediatric population-based model of the pharmacokinetics of rivaroxaban.… | kept | rivaroxaban adult PBPK (PK-Sim 4.2) → paediatric; inputs Table 2, data Figs 2–3 (full text, CC BY-NC) |
| 93 | 20880232 | Empirical PKPD | PK, Efficacy | Pharmacokinetic-pharmacodynamic assessment of topiramate dosing regimens for children with… | not screened | stop rule reached after the 26 PBPK entries |
| 94 | — | MBMA | PK, Efficacy | Revatio (sildenafil) in paediatric pulmonary arterial hypertension (PAH, orphan indication… | not screened | stop rule reached after the 26 PBPK entries |
| 95 | — | Empirical PKPD | PK, Efficacy | Improvement of clinical benefit for a subgroup of pediatric sJIA patients utilizing model-… | not screened | stop rule reached after the 26 PBPK entries |
| 96 | 22174428 | Empirical PKPD | PK, Risk/Benefit | Dosing rationale for liraglutide in type 2 diabetes mellitus: a pharmacometric assessment.… | not screened | stop rule reached after the 26 PBPK entries |
| 97 | 23723124 | Semi-mechanistic PKPD | PK | Impact of tumor HER2/ERBB2 expression level on HER2-targeted liposomal doxorubicin-mediate… | not screened | stop rule reached after the 26 PBPK entries |
| 98 | 23422374 | Empirical DT | Risk/Benefit | An integrated approach for establishing dosing recommendations: paliperidone for the treat… | not screened | stop rule reached after the 26 PBPK entries |
| 99 | 21999172 | Empirical PKPD | Efficacy | Model-based design of rituximab dosage optimization in follicular non-Hodgkin's lymphoma. … | not screened | stop rule reached after the 26 PBPK entries |
| 100 | 21535448 | Empirical PKPD | PK, Efficacy | Population pharmacokinetic-pharmacodynamic analysis for sugammadex-mediated reversal of ro… | not screened | stop rule reached after the 26 PBPK entries |
| 101 | 24902982 | Empirical PKPD | PK | Determination of optimal vitamin D3 dosing regimens in HIV-infected paediatric patients us… | not screened | stop rule reached after the 26 PBPK entries |
| 102 | 24797229 | Systems Pharmacology and PBPK | PK | Development of physiologically based pharmacokinetic model to evaluate the relative system… | kept | full text (batch 02): quetiapine; inputs Table 1; DDI, adult/paediatric IR, adult XR data Figs 2, 3, 6, 8, Tables 2–3; Simcyp v11 |
| 103 | 21956604 | Empirical PKPD | PK | Dabigatran Etexilate in Atrial Fibrillation Patients with Severe Renal Impairment: Dose Id… | not screened | stop rule reached after the 26 PBPK entries |

## (iv) Papers to request (paywalled; Europe PMC lists no open full text)

Received from the owner in batch 02: entries 102, 35, 46, 12, 13 (judged above). Still to request:

| # | PMID | Citation (Europe PMC metadata) | DOI | Why it matters |
|---|---|---|---|---|
| 42 | 22352453 | Eissing T, Lippert J, Willmann S. Mol Diagn Ther 2012;16(1):43–53 | 10.2165/11597930-000000000-00000 | codeine → morphine → M6G (PK-Sim): PGx, renal, DDI-inhibition, metabolite |

Source papers whose observed data the kept cases rely on (FS-02 needs them for digitising): Scheidel B et al.,
Arzneimittelforschung 1994;44:544–550 (C111 / C112); for C108–C110 the studies in Malmborg 2013, Table 1 (Bullingham
1996; Grobecker & Kees 1993; Lamarre-Cliché 2008; Nyberg 1998), since Figs 2–4 show only means the authors digitised.

Also not reached: the ESM of PMID 23912563 (`40262_2013_90_MOESM1_ESM.pdf`, Sections 1–2: study details, paediatric
assumptions) and Text S1 of PMID 23133351. Dropped paywalled entries (33, 36, 37) need no request.

## (v) Case × scenario rows for the coverage matrix

Columns exactly as in `docs/plans/FS_FITTING_STRATEGIST.md`, "Owner direction". ✓ = the case exercises it; blank = no.

| Case | no-IV | IR/XR | particle-size/dissolution | food | DDI-inhibition | DDI-induction | PGx | renal | hepatic | paediatric | other-special-population | prodrug | metabolite | transporter | nonlinear | EHC |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C101-rivaroxaban-oral-base | | | ✓ | | | | | | | | | | | ✓ | ✓ | |
| C102-rivaroxaban-food-suspension | | ✓ | ✓ | ✓ | | | | | | | | | | | | |
| C103-allopurinol-metabolite (conditional) | ✓ | | | | | | | | | | | | ✓ | | | |
| C104-paracetamol-metabolite (conditional) | ✓ | | | | | | | | | | | | ✓ | | | |
| C105-quetiapine-ddi | ✓ | | | | ✓ | ✓ | | | | | | | | | | |
| C106-quetiapine-ir-paediatric | ✓ | | | | | | | | | ✓ | | | | | | |
| C107-quetiapine-xr | ✓ | ✓ | | | | | | | | | | | | | | |
| C108-midodrine-prodrug | ✓ | | | | | | | | | | | ✓ | ✓ | | | |
| C109-mycophenolate-prodrug | ✓ | | | | | | | | | | | ✓ | ✓ | | | ✓ |
| C110-bambuterol-prodrug | | | | | | | | | | | | ✓ | ✓ | | | |
| C111-diclofenac-pellet-fasted (weak) | ✓ | | ✓ | | | | | | | | | | | | | |
| C112-diclofenac-pellet-food (weak) | ✓ | | ✓ | ✓ | | | | | | | | | | | | |

Notes: column meanings per the owner (2026-12-09): `renal` and `hepatic` = impairment only; `IR/XR` = modified
release or a formulation comparison (so C101 has no `renal` tag, and C102 has `IR/XR` for tablet vs suspension). C101
`transporter` = P-gp tubular secretion modelled as a first-order process; `nonlinear` = less than dose-proportional
oral bioavailability (Table 1, Study B: 5 mg complete, 20 mg 66 %). C103/C104 `no-IV` = only oral data are used.
C107 `IR/XR` without `particle-size/dissolution`: release is a user-defined profile from IVIVC, not a dissolution
model. C109 `EHC`: the observed MPA profile includes enterohepatic recycling ("reported to contribute 40% to the
overall MPA exposure", p. 211), which the paper's model omits. C110 has IV data, so no `no-IV`. C111 / C112 `IR/XR`
blank: the paper calls the pellets "enteric coated", not modified release; the owner decides. The owner may judge
these tags too generous; they are UNVERIFIED.

## (vi) For the owner

Decided 2026-12-09 (FS tracker): C101 / C102 approved, C102 held out; C103 / C104 conditional; the 77 not screened;
CC BY-NC acceptable. Open now:
1. Approve, change or reject C105–C112. Suggested hold-outs: C106 (quetiapine IR paediatric) and C108 (midodrine);
   with C102 that is 3 of 10 non-conditional cases (target 1 in 4).
2. C105–C112 were not built in PK-Sim (Simcyp; Berkeley-Madonna lumped PBPK; STELLA compartmental absorption): the
   published model is a reference, not an answer the builder can match structurally. C111 / C112 also lack
   disposition inputs and rely on second-hand means: keep or drop them.
3. C110 (bambuterol) has no published correct mechanism ("additional studies would be required", p. 212): its pass
   criteria would rest on mechanism plausibility.
4. Supply entry 42 (codeine) when available, and for FS-02 the source papers listed in part (iv).
5. Whether enteric coating counts as `IR/XR` (C111 / C112).
