# T88: reading checklists 0.2, the remaining document types, for the owner's approval

What a complete reading of each remaining document type gives, in plain words, generated from the YAML in
`packages/pbpk-domain/src/pbpk_domain/reading_checklists/` (the YAML is the record; this page only reads it out).
Science content: UNVERIFIED for the SME. **Waiting for the owner's approval** (set 0.2, content sha256
`b30aa252…8dbb906`, pinned in `test_dataroom_reading_checklists.py`). T75's six checklists (approved 2026-12-11,
`docs/tasks/T75-checklists-review.md`) are unchanged; only `set.yaml` moves to 0.2.

**Complete for projects 1-5.** Every type a file of the five deliveries gets now has a checklist (all but the eight
files T74 types "other"). Every fact of each project's value key (`expected.json`: question, studies, dissolution,
solubility, substance) has an item in the checklist of a file it comes from (`test_projects_1_to_5_expected_facts_are_covered`).
On T75's 0.1 alone that test fails for all five projects: the question card (products, regulator, approach), the
dissolution facts, the concentration tables' periods, markers and gaps, project 2's 1006 (the protocol's 90 % meal
rule), and all of SKP-VRC-202 (it has no CSR: protocol synopsis and listings only) are covered only by the new lists.

Calls made in writing it (open to correction):
- **Item ids are shared.** Where a new list asks the CSR synopsis's, the substance summary's or the label's question,
  it uses the same id and wording, so a file of two types is asked it once (a bare "synopsis" gets both the CSR and the
  protocol synopsis lists: required when either requires it).
- **Protocol synopsis, required:** study number, design, each treatment (its code and what it is), the dose with salt,
  fasting, the meals after the dose (or "none") and the number planned. Periods/sequences, bioanalysis (analyte, matrix,
  LLOQ) and sampling are asked, not required: a parallel or multiple-dose protocol states no sequences, and project 1's
  protocol synopsis has no bioanalysis (the CSR synopsis and the bioanalytical report require them).
- **The full protocol** asks exactly what its synopsis asks (no delivery of projects 1-5 holds one).
- **Dissolution report, required:** product, batch, apparatus, speed, volume, medium and every profile (a profile is a
  release input only with its method and batch; project 1's batch on the dissolution report differs from the protocol's,
  which the room must see). f2, temperature, units tested and the acceptance criterion are asked.
- **NCA output, concentration and demographics listings, required:** the study number and the table itself. Their
  titles and footnotes are asked for the rest (analyte, LLOQ, treatment codes, groups, the analysis set, exclusions; the
  NCA's own method). How a file writes "below the LLOQ" or a missing sample (BLQ, ND, NS) and its units belong to the
  table's description, not an item.
- **Proposal, required:** the question, the approach, the regulator and the products (they make the question card).
- **Cover e-mail:** nothing required; asked are the regulator, question, approach, studies and every "we do not have /
  will follow" statement (project 1: no blood-to-plasma ratio measured in house), which becomes a data request.
- **Literature:** only which drug and product its values are of is required (as for the label); a paper is chosen for
  some facts, never all. No delivery of projects 1-5 holds a paper.
- **Five new words in the room's vocabulary** (`room_specs.FIELDS`, marked †, placed in `dataroom_layers.yaml`):
  subject groups by genotype or renal function (`study.groups`, project 4's CYP2C19 groups, project 5's renal groups),
  the protocol's rules for leaving subjects out of the analysis (`study.analysis_rules`), how the NCA was done
  (`study.nca_method`), a dissolution acceptance criterion and its result (`dissolution.acceptance`, projects 4 and 5)
  and data the client says is missing (`question.data_not_provided`). Today's extractor (A8) also sees them.
- **Not covered here (named in the test):** two facts come only from files T74 types "other": project 3's treatments
  from the SDTM dosing records (`ex.xpt`) and project 4's genotype typo in the genotyping workbook. They are read by the
  open pass, until a dosing-dataset and a genotyping type exist.

Set 0.2, UNVERIFIED. **R** = required (read twice; flagged for a person when the file lacks it). Fields marked † are new words in the room's vocabulary.

### Protocol synopsis (28 items, 7 required)
- *study*
  - **R** The study's number as written (the sponsor's protocol or study number; a CRO's or laboratory's own project number is not it). — `study.id`, text
  - The study's title as written. — `study.title`, text
- *design*
  - **R** The design as written: crossover or parallel, randomised or fixed-sequence, single or replicate. — `study.design`, text
  - The number of periods and of sequences, and each sequence's order of treatments as written (e.g. TR / RT). — `study.periods`, text
  - Open-label or blinded, as written. — `study.blinding`, text
  - Who took part: healthy volunteers or patients (with the condition and its severity), as written. — `study.population`, text
  - Every group the subjects are put in by a characteristic rather than a treatment (CYP genotype or phenotype, renal or hepatic function, age): the group's name and definition as written, its number of subjects and, when listed, their subject numbers. — `study.groups` †, text
  - Each treatment's route of administration (oral, intravenous infusion and its duration, ...), as written. — `study.route`, text
  - Single or multiple dosing; for multiple dosing the interval and the number of doses, per treatment, as written. — `study.regimen`, text
  - The washout between periods, with its unit. — `study.washout`, number + unit
- *treatments*
  - **R** Each treatment code or arm as written (T, R, A, B, Day 1, ...) and what it is: product, dose, route and condition (fasted, fed, with an interacting drug). — `study.treatment_code`, text
  - **R** Each treatment's dose per administration: the number and unit as written, with the salt or free base it is stated as and any equivalence the file writes (e.g. 500 mg metformin hydrochloride, equivalent to 390 mg metformin). — `study.dose`, number + unit
  - The water given with the dose, with its unit. — `study.water`, number + unit
  - Any other drug given in the study (an interacting drug, a co-medication): its name, dose, times relative to the study drug and lot, as written. — `study.comedication`, text
- *product*
  - Each product as the file names it: the drug, its dosage form and, in a study, its role (test, reference). — `product.name`, text
  - Each product's strength per unit (tablet, capsule, mL), as written, with the salt or free base it is stated as. — `product.strength`, number + unit
  - Each product's batch or lot number, as written. — `product.batch`, text
- *meals*
  - **R** Fasting before and after the dose, for each treatment, as written (e.g. an overnight fast of at least 10 hours; no food until 4 h after dosing). — `study.fasting`, text
  - For a fed treatment: the meal before dosing (what it was, its calories) and when it started relative to the dose, as written. — `study.fed`, text
  - **R** The meals after the dose with their times relative to it (e.g. lunch 4 h, dinner 10 h after dosing), in every treatment; or the file's statement that none was given. — `study.meal_times`, number + unit
  - A meal's composition as written: kcal, fat, protein, carbohydrate. — `study.meal_composition`, text
- *disposition*
  - **R** The number of subjects planned (to be enrolled or randomised). — `study.n_planned`, number + unit
  - The rules the file sets for leaving a subject or a period out of the statistical or PK analysis (vomiting within a stated time, a meal not eaten in full, a missing period, ...), as written. — `study.analysis_rules` †, text
- *bioanalysis*
  - Every analyte measured (the drug, its metabolites, an interacting drug), as written. — `study.analyte`, text
  - The matrix of each measurement (plasma, serum, whole blood, urine), with the anticoagulant when written. — `study.matrix`, text
  - The lower limit of quantification with its unit, for each analyte and matrix. — `study.lloq`, number + unit
  - The bioanalytical method (e.g. LC-MS/MS), its laboratory and its report number, as written. — `study.bioanalytical_method`, text
  - The sampling times relative to the dose, per matrix and per treatment or day, as written (urine collection intervals included). — `study.sampling_times`, text

### Full clinical study protocol (28 items, 7 required)
Everything the protocol synopsis asks (same items, same required set); nothing more.

### Drug product composition (Q1/Q2) (10 items, 3 required)
- *product*
  - **R** Each product as the file names it: the drug, its dosage form and, in a study, its role (test, reference). — `product.name`, text
  - **R** Each product's strength per unit (tablet, capsule, mL), as written, with the salt or free base it is stated as. — `product.strength`, number + unit
  - The dosage form as written (tablet, film-coated tablet, capsule, oral solution, ...). — `product.dosage_form`, text
  - The release type as written (immediate, delayed, extended or modified release). — `product.release`, text
  - Who made the product and where (the manufacturing site), as written. — `product.manufacturer`, text
  - Each product's batch or lot number, as written. — `product.batch`, text
- *composition*
  - **R** Every composition table: each component with its function and grade, and its amount per unit (mg per tablet) or its share (%), per product, as written. — `table:composition`, table
  - What differs between the products (a component, its grade or amount, the process, the site or the supplier), as the file states it. — `product.composition_change`, text
  - The unit's weight, core (uncoated) and coated, per product, with its unit. — `product.core_weight`, number + unit
  - The coating (its type and amount per unit), per product, as written. — `product.coating`, text

### Dissolution report (12 items, 7 required)
- *product*
  - **R** Each product as the file names it: the drug, its dosage form and, in a study, its role (test, reference). — `product.name`, text
  - Each product's strength per unit (tablet, capsule, mL), as written, with the salt or free base it is stated as. — `product.strength`, number + unit
  - **R** Each product's batch or lot number, as written. — `product.batch`, text
- *method*
  - **R** The apparatus as written (USP 1 basket, USP 2 paddle, ...), per profile when it differs. — `dissolution.apparatus`, text
  - **R** The rotation speed, with its unit (rpm), per profile when it differs. — `dissolution.speed`, number + unit
  - **R** The volume of medium, with its unit, per medium when it differs. — `dissolution.volume`, number + unit
  - **R** Each medium as written, with its pH, buffer and surfactant when the file gives them (e.g. 0.1 N HCl; acetate buffer pH 4.5; FaSSIF). — `dissolution.medium`, text
  - The temperature of the medium, with its unit. — `dissolution.temperature`, number + unit
  - The number of units (tablets, capsules) tested per profile. — `dissolution.units`, number + unit
- *profiles*
  - **R** Every dissolution profile: the % dissolved at each time, per vessel or as the mean (with its SD), for each product or batch and medium, as written. — `table:dissolution`, table
- *comparison*
  - Every similarity factor f2 the file gives, with the two products or batches and the medium it compares; or the file's statement that f2 is not needed or not calculated (e.g. both release 85 % or more within 15 min). — `dissolution.f2`, number + unit
  - The acceptance criterion as written (e.g. Q = 80 % at 30 min) and the result the file states (complies, at which stage). — `dissolution.acceptance` †, text

### NCA output (9 items, 2 required)
- *study*
  - **R** The study's number as written (the sponsor's protocol or study number; a CRO's or laboratory's own project number is not it). — `study.id`, text
- *treatments*
  - Each treatment code or arm as written (T, R, A, B, Day 1, ...) and what it is: product, dose, route and condition (fasted, fed, with an interacting drug). — `study.treatment_code`, text
- *design*
  - Every group the subjects are put in by a characteristic rather than a treatment (CYP genotype or phenotype, renal or hepatic function, age): the group's name and definition as written, its number of subjects and, when listed, their subject numbers. — `study.groups` †, text
- *bioanalysis*
  - Every analyte measured (the drug, its metabolites, an interacting drug), as written. — `study.analyte`, text
  - The matrix of each measurement (plasma, serum, whole blood, urine), with the anticoagulant when written. — `study.matrix`, text
  - The lower limit of quantification with its unit, for each analyte and matrix. — `study.lloq`, number + unit
- *results*
  - **R** Every table of PK parameters: by treatment (means or medians) or by subject, as written. — `table:pk_parameters`, table
  - How the non-compartmental analysis was done, as written: the software, the AUC rule (linear, linear-up/log-down), nominal or actual times, how values below the LLOQ were handled, how lambda_z was chosen (and any profile where it was set by hand), and any value flagged or left out (e.g. AUC0-inf with more than 20 % extrapolated). — `study.nca_method` †, text
- *disposition*
  - Every dosed subject left out of the statistical or PK analysis, or of one of its periods (withdrawn subjects included), each with the reason as written (vomiting, a protocol deviation, a missing period, ...). — `study.excluded_subjects`, subjects

### Concentration listing (10 items, 2 required)
- *study*
  - **R** The study's number as written (the sponsor's protocol or study number; a CRO's or laboratory's own project number is not it). — `study.id`, text
- *treatments*
  - Each treatment code or arm as written (T, R, A, B, Day 1, ...) and what it is: product, dose, route and condition (fasted, fed, with an interacting drug). — `study.treatment_code`, text
- *design*
  - Every group the subjects are put in by a characteristic rather than a treatment (CYP genotype or phenotype, renal or hepatic function, age): the group's name and definition as written, its number of subjects and, when listed, their subject numbers. — `study.groups` †, text
- *bioanalysis*
  - Every analyte measured (the drug, its metabolites, an interacting drug), as written. — `study.analyte`, text
  - The matrix of each measurement (plasma, serum, whole blood, urine), with the anticoagulant when written. — `study.matrix`, text
  - The lower limit of quantification with its unit, for each analyte and matrix. — `study.lloq`, number + unit
  - The bioanalytical method (e.g. LC-MS/MS), its laboratory and its report number, as written. — `study.bioanalytical_method`, text
- *listings*
  - **R** Every table of individual concentrations by subject, time and treatment (the 16.2 listings included). — `table:concentrations`, table
- *disposition*
  - The statistical / PK analysis set: its number of subjects and, when listed, their subject numbers (or how the file defines it, e.g. all who completed both periods). — `study.statistical_set`, subjects (code reads it first)
  - Every dosed subject left out of the statistical or PK analysis, or of one of its periods (withdrawn subjects included), each with the reason as written (vomiting, a protocol deviation, a missing period, ...). — `study.excluded_subjects`, subjects

### Demographics listing (11 items, 2 required)
- *study*
  - **R** The study's number as written (the sponsor's protocol or study number; a CRO's or laboratory's own project number is not it). — `study.id`, text
- *listings*
  - **R** The table of each subject's demographics: sex, age, weight, height, BMI, race. — `table:demographics`, table
- *design*
  - Every group the subjects are put in by a characteristic rather than a treatment (CYP genotype or phenotype, renal or hepatic function, age): the group's name and definition as written, its number of subjects and, when listed, their subject numbers. — `study.groups` †, text
- *demographics*
  - The number or share of women and men. — `study.sex`, text
  - Age: mean, SD and range as written, with the unit. — `study.age`, number + unit
  - Body weight: mean, SD and range as written, with the unit. — `study.weight`, number + unit
  - Height: mean, SD and range as written, with the unit. — `study.height`, number + unit
  - Body mass index: mean, SD and range as written, with the unit. — `study.bmi`, number + unit
  - Ethnicity or race as written, with each group's count. — `study.ethnicity`, text
- *disposition*
  - The subject numbers that completed all periods, as listed. — `study.completed_subjects`, subjects
  - Every subject who withdrew, discontinued or was withdrawn, each with the reason and when (period or day), as written. — `study.withdrawals`, subjects

### Literature paper (23 items, 1 required)
- *product*
  - **R** Each product as the file names it: the drug, its dosage form and, in a study, its role (test, reference). — `product.name`, text
- *design*
  - The design as written: crossover or parallel, randomised or fixed-sequence, single or replicate. — `study.design`, text
  - Who took part: healthy volunteers or patients (with the condition and its severity), as written. — `study.population`, text
  - Each treatment's route of administration (oral, intravenous infusion and its duration, ...), as written. — `study.route`, text
- *treatments*
  - Each treatment's dose per administration: the number and unit as written, with the salt or free base it is stated as and any equivalence the file writes (e.g. 500 mg metformin hydrochloride, equivalent to 390 mg metformin). — `study.dose`, number + unit
- *disposition*
  - The number of subjects dosed (or randomised and dosed), per period or treatment when the file splits it. — `study.n_dosed`, number + unit
- *results*
  - Every table of PK parameters: by treatment (means or medians) or by subject, as written. — `table:pk_parameters`, table
- *physchem*
  - Every pKa with its type (acidic or basic) and the group it belongs to, as written; or the file's statement that the drug has no ionisable group. — `substance.pka`, number + unit
  - Every log P the file gives, each with how it was obtained (measured, calculated, a published model's optimised value) and its conditions, as written. — `substance.logp`, number + unit
  - Every solubility value, each with its medium, pH (start and final when given), temperature and the form measured, as written; a bound (e.g. > 300 mg/mL) as written. — `substance.solubility`, number + unit
  - Every permeability value (Caco-2, MDCK, Peff), each with its direction, concentration and conditions, and the reference compounds' values when given; or the file's statement that none was measured. — `substance.permeability`, number + unit
- *adme*
  - The fraction unbound in plasma or the plasma protein binding, each value as written with its method and source (a % bound stays a % bound: it is not the fraction unbound). — `adme.fu`, number + unit
  - The blood-to-plasma concentration ratio with its source (measured or literature), or the file's statement that it was not measured. — `adme.bp_ratio`, number + unit
  - Every clearance the file gives (total, renal, hepatic, oral), each with what it is and its source. — `adme.cl`, number + unit
  - The volume of distribution (Vss, Vz, ...), with what it is and its source. — `adme.vd`, number + unit
  - The absolute oral bioavailability, with the product it is of and its source. — `adme.bioavailability`, number + unit
  - The elimination half-life, as written. — `adme.half_life`, number + unit
  - The time to the peak concentration, as written. — `adme.tmax`, number + unit
  - How the drug is metabolised: the enzymes, each pathway's share (fm) when given, the main metabolites; or the file's statement that it is not metabolised. — `adme.metabolism`, text
  - The share of the dose excreted unchanged in urine (and in faeces), with the route it was given by, as written. — `adme.excretion`, number + unit
  - The transporters the drug is a substrate or an inhibitor of, as written. — `adme.transporters`, text
  - Every interaction the file states: the other drug, which drug is the victim and which the perpetrator, the mechanism (enzyme, transporter) and the change in exposure, as written. — `adme.ddi`, text
  - The effect of food on exposure (Cmax, AUC, tmax) and the advice the file gives on taking the drug with food. — `adme.food_effect`, text

### Proposal / technical request (9 items, 4 required)
- *question*
  - **R** What the work must answer: the question as written. — `question.text`, text
  - **R** The modelling approach asked for (PBPK, PBBM, virtual bioequivalence, IVIVC, ...), as written. — `question.approach`, text
  - **R** The agency the work is for (FDA, EMA, PMDA, Health Canada, ...) and the submission it supports, as written. — `question.regulator`, text
  - The context of use: what the model is used for, in which population and for which decision, as written. — `question.context_of_use`, text
  - Every statement of data the client says is not in the delivery, does not exist or will follow (e.g. no blood-to-plasma ratio measured in house; a strength's dissolution to follow), as written. — `question.data_not_provided` †, text
- *product*
  - **R** Each product as the file names it: the drug, its dosage form and, in a study, its role (test, reference). — `product.name`, text
  - Each product's part in the work as written: test, reference, original or reformulated (or the file's own words for it). — `product.role`, text
  - Each product's strength per unit (tablet, capsule, mL), as written, with the salt or free base it is stated as. — `product.strength`, number + unit
- *study*
  - The study's number as written (the sponsor's protocol or study number; a CRO's or laboratory's own project number is not it). — `study.id`, text

### Cover e-mail or letter (5 items, 0 required)
- *question*
  - The agency the work is for (FDA, EMA, PMDA, Health Canada, ...) and the submission it supports, as written. — `question.regulator`, text
  - What the work must answer: the question as written. — `question.text`, text
  - The modelling approach asked for (PBPK, PBBM, virtual bioequivalence, IVIVC, ...), as written. — `question.approach`, text
  - Every statement of data the client says is not in the delivery, does not exist or will follow (e.g. no blood-to-plasma ratio measured in house; a strength's dissolution to follow), as written. — `question.data_not_provided` †, text
- *study*
  - The study's number as written (the sponsor's protocol or study number; a CRO's or laboratory's own project number is not it). — `study.id`, text

