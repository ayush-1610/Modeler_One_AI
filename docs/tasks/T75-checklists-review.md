# T75: reading checklists 0.1, for the owner's approval

What a complete reading of each clinical and compound document type gives, in plain words, generated from the YAML in
`packages/pbpk-domain/src/pbpk_domain/reading_checklists/` (the YAML is the record; this page only reads it out).
Science content: UNVERIFIED for the SME. **Approved by the owner as is, 2026-12-11** (set 0.1, content sha256
`0ea9fd3e…73fba62`, pinned in `test_dataroom_reading_checklists.py`).

Calls made in writing it (open to correction):
- **CSR synopsis**: the required items are the spec's §5.3 example word for word. The other items are what a synopsis
  also states and the room uses (route, treatment codes, demographics, sampling, batches): asked, not required.
- **Withdrawals and exclusions overlap on purpose**: a subject who withdrew and is left out of the analysis is in both
  (project 1's 014), as the value key has it.
- **BE results are read as a table** (the spec's "BE results table"; every synopsis of projects 1-5 has one), so code
  reads the ratio and CI cells; the PK results table is a table item too.
- **Drug substance summary**: required as the plan lists (MW salt and base, salt, pKa, log P, solubility). fu and the
  blood-to-plasma ratio are asked but not required.
- **Label**: required are which drug and product it is for (so its values are never taken as another drug's, e.g. the
  itraconazole extract in project 3), the protein binding, the metabolism and the interactions.
- **Code reads first** only the molecular weights and the "PK population" row (T76); everything else is asked.
- **Four new words in the room's vocabulary** (`room_specs.FIELDS`, marked † below): periods and sequences,
  withdrawals, protocol deviations, and a batch's assay. Today's extractor (A8) also sees them; the withdrawals entry says
  a withdrawn subject left out of the analysis stays in the exclusions, so today's analysis-set reading should not
  change (not checked on a live run).

Set 0.1, UNVERIFIED. **R** = required (read twice; flagged for a person when the file lacks it). Fields marked † are new words in the room's vocabulary.

### CSR synopsis (41 items, 16 required)
- *study*
  - **R** The study's number as written (the sponsor's protocol or study number; a CRO's or laboratory's own project number is not it). — `study.id`, text
  - The study's title as written. — `study.title`, text
  - The study period or the dosing dates, as written. — `study.dates`, text
- *design*
  - **R** The design as written: crossover or parallel, randomised or fixed-sequence, single or replicate. — `study.design`, text
  - **R** The number of periods and of sequences, and each sequence's order of treatments as written (e.g. TR / RT). — `study.periods` †, text
  - Open-label or blinded, as written. — `study.blinding`, text
  - Who took part: healthy volunteers or patients (with the condition and its severity), as written. — `study.population`, text
  - Each treatment's route of administration (oral, intravenous infusion and its duration, ...), as written. — `study.route`, text
  - Single or multiple dosing; for multiple dosing the interval and the number of doses, per treatment, as written. — `study.regimen`, text
  - The washout between periods, with its unit. — `study.washout`, number + unit
- *treatments*
  - Each treatment code or arm as written (T, R, A, B, Day 1, ...) and what it is: product, dose, route and condition (fasted, fed, with an interacting drug). — `study.treatment_code`, text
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
  - **R** The number of subjects dosed (or randomised and dosed), per period or treatment when the file splits it. — `study.n_dosed`, number + unit
  - **R** The number of subjects who completed the study (all periods). — `study.n_completed`, number + unit
  - **R** Every subject who withdrew, discontinued or was withdrawn, each with the reason and when (period or day), as written. — `study.withdrawals` †, subjects
  - **R** Every dosed subject left out of the statistical or PK analysis, or of one of its periods (withdrawn subjects included), each with the reason as written (vomiting, a protocol deviation, a missing period, ...). — `study.excluded_subjects`, subjects
  - **R** The statistical / PK analysis set: its number of subjects and, when listed, their subject numbers (or how the file defines it, e.g. all who completed both periods). — `study.statistical_set`, subjects (code reads it first)
  - Protocol deviations that touch dosing, meals, sampling or the analysis, each with the subject, the period and what happened, and whether the subject was kept in the analysis. — `study.deviations` †, text
- *demographics*
  - The number or share of women and men. — `study.sex`, text
  - Age: mean, SD and range as written, with the unit. — `study.age`, number + unit
  - Body weight: mean, SD and range as written, with the unit. — `study.weight`, number + unit
  - Height: mean, SD and range as written, with the unit. — `study.height`, number + unit
  - Body mass index: mean, SD and range as written, with the unit. — `study.bmi`, number + unit
  - Ethnicity or race as written, with each group's count. — `study.ethnicity`, text
- *bioanalysis*
  - **R** Every analyte measured (the drug, its metabolites, an interacting drug), as written. — `study.analyte`, text
  - **R** The matrix of each measurement (plasma, serum, whole blood, urine), with the anticoagulant when written. — `study.matrix`, text
  - **R** The lower limit of quantification with its unit, for each analyte and matrix. — `study.lloq`, number + unit
  - The bioanalytical method (e.g. LC-MS/MS), its laboratory and its report number, as written. — `study.bioanalytical_method`, text
  - The sampling times relative to the dose, per matrix and per treatment or day, as written (urine collection intervals included). — `study.sampling_times`, text
- *results*
  - **R** The comparison of treatments: for each metric (Cmax, AUC0-t, AUC0-inf, ...), the ratio of geometric means (test/reference, fed/fasted, with/without the interacting drug, oral/IV) with its 90 % confidence interval, and the within-subject CV when given. — `study.be_result`, table
  - Every table of PK parameters: by treatment (means or medians) or by subject, as written. — `table:pk_parameters`, table

### Full clinical study report (CSR) (46 items, 16 required)
Everything the CSR synopsis asks (same required items), plus:
- *disposition*
  - The subject numbers that completed all periods, as listed. — `study.completed_subjects`, subjects
- *listings*
  - The table of each subject's disposition: completed, withdrawn or excluded, with the reason and the period. — `table:disposition`, table
  - The table of each subject's demographics: sex, age, weight, height, BMI, race. — `table:demographics`, table
  - The table of what each subject was given on each occasion: product, dose, route and time. — `table:dosing`, table
  - Every table of individual concentrations by subject, time and treatment (the 16.2 listings included). — `table:concentrations`, table

### Drug substance summary (23 items, 5 required)
- *identity*
  - **R** The form the drug substance is: the salt (e.g. hydrochloride) as written, or the file's statement that it is the free base, a solvate or hydrate, or not a salt. — `substance.salt`, text
  - **R** Every molecular weight the file gives, each with the form it is of as written (salt, free base, solvate or hydrate) and its formula when given. — `substance.mw`, number + unit (code reads it first)
  - The solid form: polymorph, crystalline or amorphous, solvate or hydrate, as written. — `substance.solid_form`, text
  - Whether a dose or strength is stated as the salt (or solvate) or as the free base, with any equivalence the file writes (e.g. 12.30 mg of the solvate, equivalent to 10 mg of the drug). — `substance.dose_basis`, text
- *physchem*
  - **R** Every pKa with its type (acidic or basic) and the group it belongs to, as written; or the file's statement that the drug has no ionisable group. — `substance.pka`, number + unit
  - **R** Every log P the file gives, each with how it was obtained (measured, calculated, a published model's optimised value) and its conditions, as written. — `substance.logp`, number + unit
  - Every log D, each with its pH. — `substance.logd`, number + unit
  - **R** Every solubility value, each with its medium, pH (start and final when given), temperature and the form measured, as written; a bound (e.g. > 300 mg/mL) as written. — `substance.solubility`, number + unit
  - The solubility table, when the file gives one: medium, pH and solubility on each row. — `table:solubility`, table
  - The BCS class as written, with its reasons. — `substance.bcs`, text
  - Every permeability value (Caco-2, MDCK, Peff), each with its direction, concentration and conditions, and the reference compounds' values when given; or the file's statement that none was measured. — `substance.permeability`, number + unit
  - The particle size distribution (d10, d50, d90) with its unit, its method and the drug-substance batch. — `substance.particle_size`, number + unit
  - The melting point with its unit. — `substance.melting_point`, number + unit
- *adme*
  - The fraction unbound in plasma or the plasma protein binding, each value as written with its method and source (a % bound stays a % bound: it is not the fraction unbound). — `adme.fu`, number + unit
  - The blood-to-plasma concentration ratio with its source (measured or literature), or the file's statement that it was not measured. — `adme.bp_ratio`, number + unit
  - How the drug is metabolised: the enzymes, each pathway's share (fm) when given, the main metabolites; or the file's statement that it is not metabolised. — `adme.metabolism`, text
  - The share of the dose excreted unchanged in urine (and in faeces), with the route it was given by, as written. — `adme.excretion`, number + unit
  - The transporters the drug is a substrate or an inhibitor of, as written. — `adme.transporters`, text
  - The elimination half-life, as written. — `adme.half_life`, number + unit
  - The absolute oral bioavailability, with the product it is of and its source. — `adme.bioavailability`, number + unit
  - Every clearance the file gives (total, renal, hepatic, oral), each with what it is and its source. — `adme.cl`, number + unit
  - The volume of distribution (Vss, Vz, ...), with what it is and its source. — `adme.vd`, number + unit
  - The effect of food on exposure (Cmax, AUC, tmax) and the advice the file gives on taking the drug with food. — `adme.food_effect`, text

### Certificate of analysis (7 items, 3 required)
- *product*
  - **R** Each product as the file names it: the drug, its dosage form and, in a study, its role (test, reference). — `product.name`, text
  - **R** Each product's strength per unit (tablet, capsule, mL), as written, with the salt or free base it is stated as. — `product.strength`, number + unit
  - **R** Each product's batch or lot number, as written. — `product.batch`, text
  - The dosage form as written (tablet, film-coated tablet, capsule, oral solution, ...). — `product.dosage_form`, text
  - Who made the product and where (the manufacturing site), as written. — `product.manufacturer`, text
- *batch*
  - The drug-substance batch the product batch was made from, as written. — `batch.api_batch`, text
  - The assay of the batch: its content as % of label claim, with its limits, as written. — `batch.assay` †, number + unit

### Bioanalytical report (5 items, 4 required)
- *study*
  - **R** The study's number as written (the sponsor's protocol or study number; a CRO's or laboratory's own project number is not it). — `study.id`, text
- *bioanalysis*
  - **R** Every analyte measured (the drug, its metabolites, an interacting drug), as written. — `study.analyte`, text
  - **R** The matrix of each measurement (plasma, serum, whole blood, urine), with the anticoagulant when written. — `study.matrix`, text
  - **R** The lower limit of quantification with its unit, for each analyte and matrix. — `study.lloq`, number + unit
  - The bioanalytical method (e.g. LC-MS/MS), its laboratory and its report number, as written. — `study.bioanalytical_method`, text

### Label (prescribing information / SmPC) (20 items, 4 required)
- *product*
  - **R** Each product as the file names it: the drug, its dosage form and, in a study, its role (test, reference). — `product.name`, text
  - Each product's strength per unit (tablet, capsule, mL), as written, with the salt or free base it is stated as. — `product.strength`, number + unit
  - The dosage form as written (tablet, film-coated tablet, capsule, oral solution, ...). — `product.dosage_form`, text
- *identity*
  - The form the drug substance is: the salt (e.g. hydrochloride) as written, or the file's statement that it is the free base, a solvate or hydrate, or not a salt. — `substance.salt`, text
  - Every molecular weight the file gives, each with the form it is of as written (salt, free base, solvate or hydrate) and its formula when given. — `substance.mw`, number + unit (code reads it first)
- *physchem*
  - Every pKa with its type (acidic or basic) and the group it belongs to, as written; or the file's statement that the drug has no ionisable group. — `substance.pka`, number + unit
  - Every log P the file gives, each with how it was obtained (measured, calculated, a published model's optimised value) and its conditions, as written. — `substance.logp`, number + unit
  - Every solubility value, each with its medium, pH (start and final when given), temperature and the form measured, as written; a bound (e.g. > 300 mg/mL) as written. — `substance.solubility`, number + unit
- *adme*
  - The absolute oral bioavailability, with the product it is of and its source. — `adme.bioavailability`, number + unit
  - The time to the peak concentration, as written. — `adme.tmax`, number + unit
  - The effect of food on exposure (Cmax, AUC, tmax) and the advice the file gives on taking the drug with food. — `adme.food_effect`, text
  - **R** The fraction unbound in plasma or the plasma protein binding, each value as written with its method and source (a % bound stays a % bound: it is not the fraction unbound). — `adme.fu`, number + unit
  - The blood-to-plasma concentration ratio with its source (measured or literature), or the file's statement that it was not measured. — `adme.bp_ratio`, number + unit
  - The volume of distribution (Vss, Vz, ...), with what it is and its source. — `adme.vd`, number + unit
  - **R** How the drug is metabolised: the enzymes, each pathway's share (fm) when given, the main metabolites; or the file's statement that it is not metabolised. — `adme.metabolism`, text
  - The share of the dose excreted unchanged in urine (and in faeces), with the route it was given by, as written. — `adme.excretion`, number + unit
  - Every clearance the file gives (total, renal, hepatic, oral), each with what it is and its source. — `adme.cl`, number + unit
  - The elimination half-life, as written. — `adme.half_life`, number + unit
  - The transporters the drug is a substrate or an inhibitor of, as written. — `adme.transporters`, text
  - **R** Every interaction the file states: the other drug, which drug is the victim and which the perpetrator, the mechanism (enzyme, transporter) and the change in exposure, as written. — `adme.ddi`, text

