# T18 parity audit: the signed parity list against the software

Task T18-AUDIT (`docs/tasks/T18-audit.md`; owner's prompt and the coordinator's amendments of 2026-12-09). Docs only:
no product code, no redirect, no locked file, no T43 file changed. Base `origin/main` `be8b883`, branch `claude/t18-audit`.

Delivered in three parts (amendment 1). **This commit is Part 1:** the PK-Sim input coverage matrix and the row-by-row
verdicts, from the code, the slot catalog, the golden snapshots and the CPF schema, with targeted runs where a status
was unclear. **Part 2** (§8, §9: the running-app inventory and screenshots of projects a, c, d, e, g) followed in the
second commit. **Part 3** (§8 to §10: projects b, f, h, i and the spec audit) is the third commit.

## 1. Summary

**The parity list is too coarse to redirect Inputs, and three of its rows have the wrong status.** It lists 30 rows.
The old pages carry about 290 controls (Start 64 and the project-start form 7; Inputs about 225, plus 21 frame and
URL controls) behind 61 Inputs endpoints (45 of them writes) and about 10 Start endpoints. The room writes through its own 12 endpoints (`dataroom/*`, `slots*`). **The
room and Inputs share no write endpoint.** The only endpoints both call are two reads, `GET /brief` and `GET /steps`.

| Verdict | Rows |
|---|---|
| Correct | S6, S9 (drop), S10, S11, S12, S13, I4, I12, I13 (drop), D1, D2, D4 |
| Correct, with a note for the build | S3, S8, D3 (its links lead to `/inputs`, which T18c redirects) |
| Wrong status | S2 (the room already edits the context of use), I3 (the release-model choice is not in the room), I11 (the room has no masking: Missing, not Unknown) |
| Too coarse (one row hides several features, some missing) | S1, S4, S5, S7, I1, I2, I5, I6, I7, I9, I10 |
| Not a real feature as worded | I8 (no solver or tolerance control exists on the old page either) |
| Duplicate | none |

**Features with no row:** 9 on Start and 24 on Inputs (§5), plus 3 found only by running the app (I9c, I12b, I12c, §9.1).

**Security, now (Part 3, §9.2.10):** the room serves every page and the original of a report that Inputs withholds as
blinded (D-15). This is an exposure today, whatever T18 does; the owner should see it first.

**Blockers for T18c** (amendment 4 leads, confirmed in code):
- the dose, including mg/kg and the multiple-dose regimen;
- the pKa type and the neutral statement;
- the elimination pathways with fm and their kinetic parameters;
- the release-model choice and the particle inputs;
- the population, sex and meal confirmation;
- the D-15 masking (I11);
- the whole Delivery path (Part 11 confirm and sign, spot check, table layouts, linking values);
- the evidence register (accept, reject, correct, keep one, exclude).

Each of these is settled only on Inputs today.

**T18a (D1 to D4) dropped nothing.** The room renders the same `DataPlan` component. `e2e/data-plan.spec.ts` passes
4 of 4 here, including the 308. One follow-up: the "Settled on" links (D3) lead to `/inputs?tab=…`, and T18c must
retarget them.

**Size (stop rule):** T18c is much larger than planned. Its brief lists 9 rows. The audit finds about 20 missing
features grouped into 8 blockers, and some need a design decision: the room is today a **pre-send** workspace, and
Inputs is where the CPF, the study records and the evidence are edited **after** the send. Estimate: T18c as signed is
1 task; the real work is 10 to 14 tasks (§7). T18b is 3 to 4 tasks, one of them on locked M15 content. Nothing was
built.

## 2. Method and evidence (Part 1)

- **Science side, read from:**
  - the slot catalog `packages/pbpk-domain/src/pbpk_domain/slots/catalog.yaml` (0.5, UNVERIFIED, 44 slots);
  - the parameter registry `parameters/registry.yaml` (1.3);
  - the CPF schema `cpf/models.py`, `cpf/build.py`, `cpf/formulations.py`, `cpf/process_bindings.py`;
  - the snapshot builder `snapshot/builder.py`, `campaign/round_build.py`, `campaign/map.py` (`MapScenario`) and `campaign/split.py` (`StudyRecord`);
  - the 15 OSP reference snapshots in `services/engine-worker/golden/fixtures/`. They were counted by script; no name was typed by hand.
- **UI side:** two code inventories, one per page, each verified on spot checks by this chat: every control with its `file:line`, label, field, endpoint and the condition it shows under. Verified:
  - `ObservedDatasets.tsx:167` (reveal);
  - `DeliveryReview.tsx:1046` (confirm and sign);
  - `StudiesTab.tsx:142` (regimen);
  - `fileTags.ts:34` (a zip is never the proposal);
  - `layout.py:164` (`on_inputs` decisions are kept out of the grouped room);
  - `slot_review.py:19-27` (the families and the dose stay on Inputs).
- **Targeted runs** (stub engine, a software fixture; no pharmacology claimed). Chromium came from `PLAYWRIGHT_CHROMIUM_EXECUTABLE`, so no config was changed. The command:
  `npx playwright test e2e/inputs-blinded.spec.ts e2e/inputs-blinded-follow.spec.ts e2e/blinding.spec.ts e2e/data-plan.spec.ts --trace off`
  The result was **15 passed (2.3 min)**: the I11 masking on Inputs (7 + 4 specs), the external-value blinding (1), and D1 to D4 with the 308 (4). These specs prove masking on **Inputs**. The room's side was read in code: `dataroom_api.py`, `slots_api.py` and `modeler_project/dataroom/*.py` never call `blinded_studies` or `blinded_sources`. Whether the room shows a held-out study's values in practice is Part 2 (project e).
- **Status words** used in the matrix:
  - **Both**: settable in the room and on Inputs.
  - **Room (candidates)**: the room accepts or picks only a value a slot agent or a public source proposed. No free entry.
  - **Room before the send**: the room fills it on its pre-send input rows (from the files, a decision, or a value entered against a data request), and the send writes it. After the send only Inputs edits it.
  - **Decision only**: the room records `slot:<id>` (T43). It does not reach the study record, and the send is blocked while it differs from the record. T46, writing the record, is proposed.
  - **Inputs only**.
  - **Import only**: only a published OSP model's import (`evidence:published-model`) or an agent sets it.
  - **Default**: the builder or PK-Sim default. No UI sets it.

## 3. PK-Sim input coverage matrix (amendment 2 scope)

One row per slot (44), per registry key not in a slot, and per parameter the snapshot builder sets. PK-Sim names are
the builder's and the catalog's (harvested). "Old page" is Inputs unless marked Start.

### 3.1 Compound

| PK-Sim input | CPF id | Slot | Old page control | Room control | Status |
|---|---|---|---|---|---|
| Molecular weight (g/mol) | `phys.mw` | compound.molecular_weight | Compound row: Add a value, Accept / Reject, Correct; To do "Propose it" (MW from the brief's PubChem record) | substance input row (Enter only if a data request names it, Pick one on a conflict); slot Accept / Pick (CPF evidence `ev-sr-…`); salt rule via `dose-basis` | Both (room: candidates or a request) |
| Lipophilicity (Log Units) | `phys.logp` | compound.lipophilicity | as above | as above | Both (room: candidates) |
| pKa values with type (acid, base; up to 3, `PkaType`) | `phys.pka.acid.N`, `phys.pka.base.N` | compound.pka (family) | Add a value; To do "acidic or basic?" select → `evidence/{id}:correct {conditions.type}` | pre-send rows typed by the file's words; a typeless pKa is a Missing row whose Enter has no type field; slot says "settled on Inputs" | **Inputs only for the type: blocker** |
| Neutral statement | `phys.pka.neutral` | compound.pka | "State it is neutral" | none | **Inputs only** |
| Halogens F, Cl, Br, I (effective MW) | `phys.halogens.X` | compound.halogens (family) | Add a value; Correct "one value per atom" | slot shown, not reviewable (a family) | Inputs only; gate lists the default "no halogens" |
| Fraction unbound (plasma, reference value) | `bind.fu` | compound.fraction_unbound | Add a value, Accept, Correct | input row, slot Accept / Pick | Both (room: candidates) |
| Plasma protein binding partner | `bind.partner` | compound.binding_partner | "PK-Sim's name" select | slot Accept / Pick | Both (room: candidates); default Albumin, listed by the gate |
| Solubility at reference pH (mg/ml) | `phys.solubility.ref` | compound.solubility | Add a value | always enterable; `solubility-ref` and lower-bound decisions | Both |
| Reference pH | `phys.solubility.ref_ph` | compound.solubility_reference_ph | Add a value | always enterable | Both; gate lists the default pH 7.0 |
| Solubility table (pH profile) | `phys.solubility.table` | compound.solubility_table | not offered ("a table of solubility by pH") | none | Import only |
| Specific intestinal permeability (transcellular) (cm/min) | `perm.intestinal` | compound.intestinal_permeability | Add a value; PK-Sim's calculated value shown with bounds | slot Accept / Pick | Both (room: candidates); default calculated, fitted at S2 |
| Permeability (cellular) (cm/min) | `perm.cellular` | compound.cellular_permeability | Add a value | slot Accept / Pick | Both (room: candidates); default PK-Sim's |
| Cellular partition coefficient method | `dist.partition_method` | compound.partition_method | Settings tab row, but Add a value is not offered ("the name of a PK-Sim calculation method") | slot Accept / Pick if an agent proposes one | Default (Rodgers and Rowland); golden also uses Berezhkovskiy and PK-Sim Standard |
| Cellular permeability method | `dist.permeability_method` | compound.permeability_method | as above | as above | Default (PK-Sim Standard); golden also uses Charge dependent Schmitt |
| Other compound parameters by name (golden: Aqueous diffusion coefficient, Density (drug), Enable supersaturation, Treat precipitated drug as) | `cmpd.<name>` | compound.other_parameters (family) | a row when the CPF holds one (UNVERIFIED in the running app: Part 2) | none | Import only |
| Alternative selection per product and food state | `alt.select` | compound.alternative_selection | not offered | none | Import only |
| Solubility and permeability alternatives ("Capsule fed", "Fit fed") | `phys.solubility.ref~<name>`, `perm.intestinal~<name>` | none | none | none | Import only |
| Dose fractions per compound (salt × enantiomer, model system) | system, not CPF | none | Compound tab "Dose fraction of X in Y", Save (`PUT /system`) | none | **Inputs only** (multi-compound projects) |

### 3.2 ADME and elimination

| PK-Sim input | CPF id | Slot | Old page control | Room control | Status |
|---|---|---|---|---|---|
| Elimination processes (the family) | `elim.*` | adme.elimination_processes | Add a value with "Elimination pathway" pick; To do "File it under this pathway"; Correct with "parameter" and "enzyme…" selects; process choice (`PUT /inputs/choices {kind:"process"}`) | `elimination` decision (send the derived pathways, or enter on Inputs); derives hepatic CL and GFR fraction rows before the send | **Room derives two pathways before the send; the rest Inputs only: blocker** |
| fm per enzyme | `elim.fm.<enzyme>` (reference), `elim.fm` | none | Correct → target `elim.fm.<enzyme>` with the enzyme select | none | **Inputs only: blocker** (amendment 4) |
| Plasma clearance (LiverClearance), ml/min/kg | `elim.hepatic.total.plasma_clearance` | adme.hepatic_plasma_clearance | Add a value | derived row (elimination.py); slot Accept / Pick | Both |
| GFR fraction (GlomerularFiltration) | `elim.renal.gfr_fraction` | adme.gfr_fraction | Add a value | derived row; slot Accept / Pick | Both; gate: absent means no filtration |
| CLspec/[Enzyme] (MetabolizationSpecific_FirstOrder) | `elim.hepatic.<enzyme>.clspec` | family | Add a value under the pathway | none | Inputs only |
| Vmax, Km, kcat, enzyme concentration (MetabolizationSpecific_MM; LiverMicrosomes_MM; rCYP450_MM / FirstOrder; Intrinsic_FirstOrder) | `elim.hepatic.<enzyme>.*` | family | as above | none | Inputs only |
| KidneyClearance plasma clearance | `elim.renal.total.*` | family | as above | none | Inputs only |
| EHC continuous fraction (`Organism\|Liver\|EHC continuous fraction`) | `elim.ehc_fraction` | adme.ehc_fraction | a Compound row (generic) | slot Accept / Pick | Both (room: candidates); Start's `scope.ehc` yes/no is a scope statement, not this value |
| Active transport (ActiveTransportSpecific_MM / Hill, vesicular assay): Vmax, Km, transporter concentration, Hill | `transp.*` | adme.transport_processes | Add a value under the process | none | Inputs only |
| Specific binding: koff, Kd | `bind.specific.*` | adme.specific_binding | as above | none | Inputs only |
| Inhibition and induction: Ki, Ki_c, Ki_u, kinact, K_kinact_half, EC50, Emax | `ddi.perp.*` | adme.ddi_perpetrator | as above | none | Inputs only |
| Fraction excreted in urine; blood:plasma ratio (reference placement, not model inputs) | `elim.fe_urine`, `dist.bp_ratio` | none | Add a value | substance values (read) | Inputs only; not written to PK-Sim |

### 3.3 Expression

| PK-Sim input | CPF id | Slot | Old page control | Room control | Status |
|---|---|---|---|---|---|
| Expression profiles: reference concentration, relative expression per organ, half-lives, ontogeny | `expr.*`, `expr.profile.<molecule>` | expression.profiles | Individuals tab rows when the CPF holds them | slot shown (display only) | Default: harvested library profile; overrides Inputs only |

### 3.4 Formulation

| PK-Sim input | CPF id | Slot | Old page control | Room control | Status |
|---|---|---|---|---|---|
| Formulation type: Formulation_Dissolved, Formulation_Tablet_Weibull, Formulation_Particles (Lint80 and table release are not placed by the builder) | `form.<name>.type` | formulation.release | "Use this profile as the release" (`dissolution/{id}:propose`); "Confirm the Weibull fit" / "Hold for particle dissolution" (`formulations/{name}:release-model`); the formulation a solid study used (`PUT /inputs/choices {kind:"formulation"}`) | `release:<product>` decision (which profile); `release-model:<product>` is `on_inputs`, so it is not drawn in the grouped room; the send writes IR → Weibull, solution or syrup → Dissolved, MR blocks | **Room before the send by rule; the choice Inputs only: blocker** |
| Dissolution time (50% dissolved), Dissolution shape, Lag time, Use as suspension | `form.<name>.weibull.{t50,shape,lag,suspension}` | formulation.release | Weibull fit from the profile; folded rows (Add a value) | Weibull input rows before the send (Enter only if requested) | Room before the send; Inputs after |
| Thickness (unstirred water layer) mm, Particle radius (mean) µm, Type of particle size distribution (monodisperse only) | `form.<name>.particles.*` | formulation.release | particle inputs form with its source (`formulations/{name}:particles`) | none | **Inputs only** |
| Particle-size bins and mass fractions | `form.<product>.bins` | none | none | none | Import only |

### 3.5 Administration (protocol)

| PK-Sim input | Where it lives | Slot | Old page control | Room control | Status |
|---|---|---|---|---|---|
| ApplicationType (Oral, Intravenous, IntravenousBolus; golden also UserDefined, not placed) | `StudyRecord.route` | administration.route | typed table, Digitizer, SheetReader, DraftItem selects; delivery facts Correct | route per arm before the send (ApplicationType row, Enter if requested); slot is a decision only after | Room before the send; Decision only after; Inputs after |
| InputDose (mg or mg/kg) | `StudyRecord.dose_mg`, `dose_per_kg` | administration.dose | delivery facts form with Unit (mg or mg/kg); typed table, Digitizer, SheetReader, DraftItem in mg only; Start scenario dose (brief, mg only) | InputDose row before the send; `dose-basis` decision (salt or free base); the slot is not settled in review ("the dose stays on Inputs") | **Room before the send in mg; mg/kg and any change after the send Inputs only: blocker** |
| Infusion time (min) | `infusion_time_min` | administration.infusion_time | facts form, typed and digitized studies | from the words, EX dates, or entered against a request; slot decision | Room before the send; Inputs after |
| DosingInterval (DI_24, DI_12_12), NumberOfRepetitions, TimeBetweenRepetitions, End time | `n_doses`, `dosing_interval_h` | administration.number_of_doses, administration.dosing_interval | Studies tab "doses", "every (h)", Save; To do regimen; facts form | **the send blocks a multiple-dose study** ("built from single-dose data"); slot decision only | **Inputs only: blocker** |
| Phases (loading then maintenance) | `dose_phases` | none | none | none | Import only |
| Start time | code (0, shifted by a meal before the dose) | none | none | none | Default |
| Volume of water/body weight (ml/kg) | `water_ml_per_kg` | none | none | "Water with the dose" row before the send | Room before the send; default 3.5 ml/kg |

### 3.6 Events

| PK-Sim input | Where it lives | Slot | Old page control | Room control | Status |
|---|---|---|---|---|---|
| Fed or fasted | `food_state` | (events) | typed table, Digitizer, SheetReader, DraftItem, facts form | `food:<sid>` decision, projected to the brief; `fed-arm` | Both |
| Meal template ("Meal: High-fat breakfast (Human)", "Meal: Standard (Human)") | `meal_type`, `meals[].template` | events.meal_kind | Individuals tab "meal template for {study}" + Confirm (`datasets/{id}:study`) | `meal:<sid>` is `on_inputs` (not drawn in the grouped room); `fed-meal`; slot decision | **Inputs only for the confirmation: blocker** |
| Meal StartTime (h, negative before the dose) | `meals[].time_h` | events.meal_time | none | from the words before the send; slot decision | Room before the send |
| Meal parameters (golden: Meal volume, Meal fraction solid) | `meals[].parameters` | none | none | none | Import only |
| Co-administered drug, its InputDose and Start time | `co_medication` (text) | events.coadministered_drug / _dose / _time | no control (the API field exists) | "Co-medication" row; slot decision | Decision only; such arms are classed DDI and never fitted; the co-drug is not dosed in the model |

### 3.7 Individual

| PK-Sim input | Where it lives | Slot | Old page control | Room control | Status |
|---|---|---|---|---|---|
| Species (OriginData) | `StudyRecord.species` (default Human) | individual.species | brief populations "species" field | slot decision | Inputs (brief); Default Human |
| Population (golden: European_ICRP_2002, WhiteAmerican_NHANES_1997, BlackAmerican_NHANES_1997, Asian_Tanaka_1996, Japanese_Population) | `demographics.population` | individual.population | Individuals "population database…" select; facts form "PK-Sim population"; Confirm of the room's proposal | `population:<sid>` is `on_inputs` (a proposal, not drawn in the grouped room); slot decision | **Inputs only: blocker** |
| Gender (one per individual) | `demographics.sex` | individual.proportion_of_females (%) | "sex…" select; facts "sex to simulate" | `sex:<sid>` is `on_inputs`; slot decision | **Inputs only: blocker**. The slot is a population share (`ProportionOfFemales`); the builder builds one individual of one sex. This is a science question for the owner, UNVERIFIED, and was not changed here |
| Age (year(s)), age range | `age_years`, `age_min`, `age_max` | individual.age | Individuals form; facts form | from the demographics table before the send; with no age stated the individual is left to Inputs (D-29); slot decision | Room before the send when stated; Inputs otherwise |
| Weight (kg), Height (cm) | `weight_kg`, `height_cm` | individual.weight, individual.height | as above | as above | Room before the send when stated; Inputs |
| Number of subjects | `n` | individual.number_of_subjects | facts form, typed table | from the facts | Room before the send; Inputs |
| Ethnicity as written | brief population | individual.ethnicity | brief "ethnicity" field | slot decision | Decision only |
| Individual CalculationMethods (SurfaceAreaPlsInt_VAR1, Body surface area - Mosteller) | builder | none | none | none | Default |
| Individual parameters by path (golden: 10 distinct paths) | `indiv.*` | individual.parameters | Individuals tab rows when the CPF holds them | none | Inputs only / Import |
| Special population, genotype | `special_population`, `genotype`, brief | none | brief fields | none | Inputs only (brief) |
| Seed | code | none | none | none | Default |

### 3.8 Simulation

| PK-Sim input | Where it lives | Slot | Old page control | Room control | Status |
|---|---|---|---|---|---|
| Model (4Comp) | builder | none | none | none | Default |
| Output intervals: Start time, End time, Resolution (0–2 h at 60 pts/h, then 10 pts/h to the sampled end) | code (`_output_schema`) | none | Settings tab text only | none | Default |
| Solver (golden: RelTol) | `StudyRecord.solver` | none | Settings "Solver settings, per study" (read only) | none | Import only |
| Simulation parameters by path (all, or one route's) | `sim.*`, `sim[<route>].*` | simulation.parameters | Settings tab rows behind "Change…" | slot shown (display only) | Inputs only / Import |
| Inactive processes (a phenotype); default simulation values; observer sets; extra outputs | `StudyRecord` fields | none | none | none | Import only |

### 3.9 PK-Sim defaults not set by Modeler One (amendment 2: counted, not listed)

Distinct parameter names or paths in the 15 golden snapshots that the builder does not place by name. They reach a model
only through a CPF family when a published model is imported.

| Building block | Distinct in golden | Placed by the builder by name | Not set by Modeler One | Set only through |
|---|---|---|---|---|
| Compound | 14 | 11 | 3 (Aqueous diffusion coefficient, Density (drug), Treat precipitated drug as) | `cmpd.<name>` |
| Processes | 48 | 48 | 0 | |
| Protocol | 7 | 7 | 0 | |
| Formulation | 7 | 7 | 0 | |
| Events | 3 | 1 (the template) | 2 (Meal volume, Meal fraction solid) | `meals[].parameters` |
| Individual | 10 | 0 | 10 | `indiv.*` |
| Expression | 404 (per organ) | 1 (Reference concentration) | 403 | the harvested profile, `expr.*` |
| Simulation | 3,255 | 0 | 3,255 | `sim.*`, `sim[<route>].*` |

No old page can set any of these by a name it does not already hold: a row appears only when the CPF holds the id.
Whether "+ n more you can fill in" offers family paths is checked in the running app in Part 2.

## 4. Row verdicts

### 4.1 Data plan (T18a, merged; amendment 3: checked first)

| Row | Verdict | Evidence |
|---|---|---|
| D1 Requirements list, status per item, filter | Correct, Present | the room renders the old `components/dataplan/DataPlan.tsx` unchanged (`DataNeeds.tsx:8,41`); filter "Find an item", Status and Provider selects, sortable columns; `data-plan.spec.ts` D1–D3 pass |
| D2 Who provides each item; covered or open | Correct, Present | same component, "Who provides it" and "Status" columns |
| D3 Link each item to its Inputs area | Correct, Present, **with a follow-up** | the links are `inputsHref(…)` → `/inputs?tab=compound|formulations|studies|todo`; when T18c redirects `/inputs`, these land on the room's sections only if the redirect maps each tab; T18c must retarget them |
| D4 "No plan yet" linking to Start | Correct, Present | `data-plan-none` with "Go to Start"; spec passes. When T18b redirects `/start`, this link follows the redirect |

The redirect dropped nothing. Two changes from the old page, neither a loss: the Hero title and lede are gone (the
section title says the same), and an API error other than "no data plan yet" now shows the error, where the old page
showed the empty state. There is no reason to revert the 308.

### 4.2 Start

| Row | Verdict | Evidence and what the row misses |
|---|---|---|
| S1 Drug name, files list, link to library | **Too coarse** | Start also edits the drug identity `drug.pubchem_cid` and `drug.smiles` (Blocks.tsx:86, FieldRow). Inputs' "Propose it" (MW) and the halogen count read the structure from them; the room has no such field |
| S2 Question, context of use, confirm / edit with source chip | **Wrong status** | the room's QuestionForm already edits the question **and** the context of use (`overview.tsx:34-41`); what is missing: the per-field Confirm of drafted brief fields, the open-question Answer / "Accept as a limitation" (`FieldRow.tsx:307-310`), and `drug.bcs_class` |
| S3 Applications, disposition pathways | Correct (Partial) | the room has the `applications` decision; the pathways editor (kind, enzyme or transporter name, "Add it" for pathways the published model has) is Start only. Start has **no fm field**; fm is Inputs (§3.2) |
| S4 Model risk (ICH M15) | **Too coarse** (Missing) | the row covers: the two ratings, the tier among the admitted tiers, "Why this tier", "Take {suggested}" / "Keep {rating}, and say why" (`m15.*_differs`), the two rationale texts `m15.influence` / `m15.consequence`, the internal target \|prediction error\| with "Use the default (10 %)". None is in the room. Owner approval and UNVERIFIED per the sign-off |
| S5 What is modelled | **Too coarse** | the row covers: the three product gates (modality, PBPK model, site of action), formulation types with "None: intravenous only", brief scenarios (route, food state, dose in mg; "Add a route"), nonlinearity yes / no / not stated, **enterohepatic recycling yes / no / not stated** (no row). The room has products (name, role) in QuestionForm and the dose basis, none of the rest |
| S6 Intake status | Correct (Partial) | text only on Start; the room's run banner covers the run |
| S7 Fill from the Data room / Read the proposal again | **Too coarse** | two features. "Fill from the Data room" drafts the brief from the room's card. The room's question Confirm already drafts the brief (`put_dataroom_question`), so after the redirect it is not a separate feature. "Read the proposal again" (`brief:extract`) is real and missing |
| S8 Confirm all N drafts | Correct (Missing) | it exists only while drafted brief fields are shown somewhere; it moves with S2, S4, S5 |
| S9 Room advice | Correct (drop) | read-only list; the room's overview already has "Apply" / "Use the room's" / "Keep Start's" (`dataroom/settle`) for the two projected decisions |
| S10 Start-not-done count; Continue to Inputs | Correct | step state; "Continue to Inputs" leads to `/inputs`, retarget with T18c |
| S11 Question source peek | Correct, Present | SourceDrawer |
| S12 Send reachable from the room's Overview | Correct | "Send to the model" is in the scenarios section (`work.tsx:438`), not on Overview |
| S13 Zip on the start form marked as proposal | Correct (Missing) | `fileTags.ts:34` and `DropFiles.tsx:44`: a zip shows "the client's files" and has no Proposal checkbox |

### 4.3 Inputs

| Row | Verdict | Evidence and what the row misses |
|---|---|---|
| I1 To do list, status filter, "only needs me" | **Too coarse** | To do holds about 70 controls of settling work, not a list. **Blockers:** keep one of conflicting values; the pKa type; Correct (refile, the enzyme for fm); Accept / Reject with the value in PK-Sim's unit; file a value under an elimination pathway; the regimen; the healthy-adult default; table-layout approval; linking values to study, arm, product, batch, analyte; unread tables; the missing-values batch with its source and file citation. Each calls an Inputs-only endpoint (`evidence/*`, `datasets/*:study`, `delivery/*`) |
| I2 Compound cards: values, source, edit, accept evidence | **Too coarse** | the room cannot: type any value with a source (only against a data request, or solubility); exclude a kept source; choose the PK-Sim process carrying a parameter (`inputs/choices process`); set the pKa type or the neutral statement; file under a pathway; take a published OSP model's values; set dose fractions of a model system. Slot review accepts only agents' or public candidates. Blocker |
| I3 Product and formulation cards, release model choice | **Wrong status** (Partial, not Present) | `release-model:<product>` is `on_inputs` and is not drawn in the grouped room (`layout.py:164`, the "Chosen on Inputs" list is read only); "Confirm the Weibull fit", "Hold for particle dissolution", particle inputs, "Use this profile as the release" and the brief's product fields (name, role, dosage form, strength, release) call Inputs-only endpoints. Blocker |
| I4 Dissolution notes and profiles | Correct (Present for display) | proposing a profile as the release belongs to I3 |
| I5 Studies: design, food, dose, demographics, add data | **Too coarse** | the row covers: the multiple-dose regimen (the room's send blocks MD studies); leave a study out; leave a dataset out / use it again; the digitized overlay approval; the typed table; the digitizer; the delivery card's facts with **dose unit mg or mg/kg**; "Confirm and sign…" (Part 11 step-up) and the spot check. Blocker |
| I6 Observed datasets, reading tray, sheets on arrival | **Too coarse** | the room shows the mean curves (T12). The reading tray ("Read it for data"), the SheetReader (map a sheet: layout, units, LLOQ, study constants) and dataset decisions are Inputs only |
| I7 Individuals tab | Correct (Missing) | the row covers: the brief's populations (kind, age range, sex, ethnicity, impairment, genotype, species); the per-study individual (population database, sex, age and range, weight, height); the healthy-adult default; confirming the room's population, sex and meal proposals. Blocker |
| I8 Settings: solver, tolerance, line to change | **Not a real feature as worded** | the old page has no solver or tolerance control: the solver is read only and the rest is generic `sim.*` rows behind "Change…" (`InputsWorkspace.tsx:876-908`). The real row: show the settings and the solver per study; let a person add a `sim.*` value |
| I9 Client files by area | **Too coarse** | the room's Files hold the room's own uploads (`dataroom/uploads`); Inputs' Client files hold `client-data` and the Delivery: tag a file, classify a sheet, AI triage and reading, SheetReader, "Read again", set a region aside / restore, layout approval, "Link elsewhere". Different stores |
| I10 Ask the client / literature / value reuse | **Too coarse** | the room has data requests (status, copy, print; the wording editor exists in the API, not the UI). Inputs-only: the request workbook (`client-data/request.xlsx`), "Search the sources and the literature" (A2), "Find observed data" (A3), the published OSP model import, value reuse, and the requirement disposition (ask the client, literature, not needed) |
| I11 Blinded study masking and follow | **Wrong status: Missing in the room** | Inputs passes 11 of 11 masking specs here. The room's API and pm code never call `blinded_studies` / `blinded_sources`, and the room has no "Reveal for this check" or "Change the purpose…". Redirecting `/inputs` before the room masks would lose D-15 controls. Whether the room shows a held-out study's values today: Part 2, project e |
| I12 Status strip | Correct (Partial) | slot states and the room's section dots |
| I13 Start-not-done banner | Correct (drop) | "Finish Start" link (`inputs/page.tsx:35`) |

## 5. Features with no row

**Start (9):**
1. drug identity: PubChem CID and SMILES;
2. BCS class;
3. enterohepatic recycling yes / no;
4. open brief questions: Answer, "Accept as a limitation";
5. "Add it" for pathways the published model has;
6. M15 suggested-vs-kept ("Keep {rating}, and say why");
7. the M15 rationale texts;
8. the internal target with its default;
9. brief scenarios: route, food and dose per route, "Add a route".

**Inputs (24):**
1. Part 11 "Confirm and sign" of a delivery subject;
2. the spot check;
3. table-layout review, approve, reject, correct (LayoutEditor);
4. linking values to study, arm, product, batch, analyte;
5. unread tables (read with a layout, set aside, restore);
6. dose fractions of a model system;
7. the PK-Sim process carrying a parameter;
8. the formulation a solid study used;
9. leave a study out;
10. leave a dataset out / use it again;
11. approve a digitized overlay;
12. "Reveal for this check" (D-15, audited);
13. "Change the purpose…" (unblinding by role);
14. the typed table;
15. the digitizer;
16. the client-data template download;
17. "Read it for data" (library backlog);
18. the published OSP model import;
19. A3 "Find observed data";
20. brief product fields (name, role, dosage form, strength, release; add, remove);
21. brief questions on the products tab;
22. "Propose it" (MW from PubChem);
23. the requirement disposition;
24. evidence "Exclude" of a kept source.

## 6. Gap list with handling

Handling: **T18b** or **T18c** (inside the planned task), **new** (a proposed task, report only; the owner approves new
rows), **record page** (keep the old page as the editor after the send, no redirect yet), **drop** (needs the owner's
approval), **science** (an owner or SME decision first).

| Gap | Rows | Handling |
|---|---|---|
| Model risk (ratings, tier, why, suggested vs kept, rationales, internal target) | S4 | T18b; **OWNER APPROVAL NEEDED** (M15 content, locked; UNVERIFIED; ruleset version bump) |
| Scope gates, formulation types, nonlinearity, EHC, brief scenarios | S5, new | T18b, as one section "What is modelled" |
| Question fields' confirm, open questions, BCS class, drug identity | S1, S2, S8, new | T18b |
| "Read the proposal again"; drop "Fill from the Data room" | S7 | T18b; drop needs the owner's yes |
| Zip as the proposal on the start form | S13 | T18b (a project-start form change) |
| pKa type and neutral statement in the room | I1, I2 | new; also a slot rule change (family slots in review), so **science** first: catalog 0.x is locked |
| Elimination pathways, fm per enzyme, process kinetics in the room | I1, I2 | new; **science** (the elimination scenario rule; family slots) |
| Dose after the send, mg/kg, the multiple-dose regimen | I5 | new (T46 writes the study record from a slot choice; the MD block is a send rule: **science**) |
| Release model choice and particle inputs in the room | I3 | new; the `on_inputs` rule (D1 of the 2026-11 plan) is a decision to revisit |
| Population, sex, meal confirmation in the room | I7 | new; the same `on_inputs` rule; the sex vs ProportionOfFemales question is **science** |
| D-15 masking in the room (values, sheets, reveal, purpose) | I11 | new, **security** risk; must precede any `/inputs` redirect |
| The Delivery path (confirm and sign, spot check, layouts, linking, unread tables, SheetReader) | I1, I5, I6, I9 | **record page** for now; a design decision whether the room replaces Delivery |
| Evidence register in the room (accept, reject, correct, keep one, exclude, add with source) | I1, I2 | new |
| Literature, A3, published model import, value reuse, request workbook, dispositions | I10 | new (one task) |
| Typed table, digitizer, template, overlay approval, dataset and study leave-out | I5, I6 | new (one task) |
| Settings rows and solver display | I8 | T18c (small) |
| The room's slot states contradict Inputs' readiness on Inputs-built projects (Part 2) | I12b | new; **science** (which is right) |
| The slot map is an after-send view on a pre-send page (Part 2) | I12c | T18c |
| Reading client files with no AI model exists only on Inputs (Part 2) | I9c | record page, or new |
| Status strip, To do list shape | I1, I12 | T18c |
| D3 and S10 links to `/inputs` | D3, S10 | T18c |

UNVERIFIED with reason:
- ~~whether "+ n more you can fill in" offers family paths~~: settled in Part 2 (§9.1.8): it does not;
- whether the room shows a blinded study's values: needs project e (Part 2);
- live-agent behaviour: no provider is configured in this container (amendment 5).

## 7. Size and proposed tasks (report only; nothing added to the tracker)

T18b as signed: 9 rows, 1 task. Found: 3 to 4 tasks:
1. **T18b-1** "What is modelled" (gates, types, scenarios, nonlinearity, EHC);
2. **T18b-2** question fields, open questions, drug identity, BCS, Read the proposal again;
3. **T18b-3** model risk (owner approval);
4. **T18b-4** zip as the proposal.

T18c as signed: 9 rows, 1 task. Found: 10 to 14 tasks, and a decision before them:

- **Decision for the owner:** the room is a pre-send workspace. Inputs edits the CPF, the study records and the
  evidence after the send, through 45 write endpoints, none shared with the room. Redirecting `/inputs` means either
  (a) the room becomes the after-send editor (the tasks below), or (b) Inputs stays as the record page for after-send
  edits and the Delivery path, and only its pre-send parts redirect. The audit recommends (b) for T18c now and (a) as
  its own plan.
- Proposed, under (a):
  1. **T47** D-15 masking in the room (security, first);
  2. **T46** (already proposed) the study record from slot choices;
  3. **T48** the dose and regimen after the send (with the MD send rule, science);
  4. **T49** family slots in review: pKa type, neutral (science);
  5. **T50** elimination pathways, fm, process kinetics (science);
  6. **T51** release model and particles in the room;
  7. **T52** population, sex, meal confirmation in the room (with the sex-share question);
  8. **T53** the evidence register in the room;
  9. **T54** literature, A3, published model, value reuse, request workbook;
  10. **T55** typed table, digitizer, overlay, leave-out;
  11. **T56** settings and solver display;
  12. **T57** the Delivery path (or keep it as a record page).

## 8. Projects and how to recreate them

Every project ran on the Playwright configuration (`apps/web/playwright.config.ts`) with a fresh data directory, the
**stub engine** (a software fixture: no pharmacology), DEV sign-in, and **no AI model** (`MODELER_LLM_PROVIDER` unset)
unless said otherwise. The data is made-up software test data, except g, which is the validation delivery.

The walks were made by a scratch spec that is not committed (`apps/web/e2e/zz-t18-audit*.spec.ts`, kept out of git).
The recipes below rebuild each project through the API in the same way.

| Project | Id in the run | How it was made |
|---|---|---|
| a bare | `bareamide…` | `POST /projects {name, compound: "Bareamide"}`; nothing else |
| c IV + oral, fed + fasted | `routeamide-pbpk` | `e2e/fixtures/inputs.ts` `projectWithInputs("Routeamide", [iv_infusion 50 mg (60 min), oral 100 mg fasted, oral 100 mg fed])` (solution; values entered as evidence and accepted), then `finishStart` and `POST /inputs:assemble`: Inputs ready |
| d salt, ionizable, two products | `exampleamide-pbpk` | `projects:initiate` Exampleamide, `finishStart`; into the room: `e2e/fixtures/dataroom.py zip` (synthetic delivery: pKa 8.9 basic; Refamide and Exampleamide products, batches LOT-R and LOT-T; dissolution at pH 6.8 and 1.2; individual concentrations) plus `salt.txt` ("Exampleamide hydrochloride … 448.96 g/mol"); run; `dataroom.py seed`; `dataroom.py fact … substance.salt / substance.mw`. **The salt was read as a second MW (a conflict 412.5 vs 448.96), not as a salt form**: the dose card says "no salt form is stated", so the `dose-basis` decision did not appear. The salt state is UNVERIFIED in the running app; its code path is T25's |
| e blinded study | `exampleamide-pbpk-f318` | as `e2e/inputs-blinded.spec.ts` test 1: `e2e/fixtures/delivery.py` workbook + PDF report through Inputs' Delivery, blinding on, studies 231-24 and 230-25 entered for external validation; then the same two files uploaded to the room and run |
| b Start done + one oral study | `oneamide-pbpk` | `projectWithInputs("Oneamide", [oral 200 mg fasted])`, `finishStart`, `inputs:assemble` |
| f observed, dissolution, individual data | `exampleamide-pbpk` (run 2) | `projects:initiate` Exampleamide; into the room: `dataroom.py zip` (synthetic: mean and individual concentrations of EX-01, dissolution of LOT-R and LOT-T in two media), run, seed. Start not finished |
| h before and after the send | the same project as f | f, then: the room's card confirmed; every room decision that is not `on_inputs` taken as suggested; Start's drafts confirmed and M15 rated through the API (as `e2e/dataroom-to-map.spec.ts`); "Send to the model" with reason 1. **Sent and signed.** The "before" states are f's; the "after" states are `h-*.png` |
| e2 blinded report in the room | `exampleamide-pbpk` (run 3) | as e, then only the PDF report uploaded to the room and run; the report's pages requested through the room's API |
| i agents off / on | `suggestamide-pbpk` | `projects:initiate` Suggestamide; `e2e/fixtures/agent_suggestion.py` writes A1's M15 suggestion (medium, high) as the agent would (scripted answers, amendment 5). Off: no provider. On: the same run with `MODELER_LLM_PROVIDER=groq` and a placeholder key (the proxy holds the real one); no agent run was started |
| g validation project 1 | `metformin-pbpk` | `projects:initiate` Metformin; room upload `validation/projects/01-metformin-vbe/upload/HGL-MET-101 data package.zip` (12 files); run; Start not done |

## 9. Inventory per page and state (running app)

**Screenshots.** One per state, PNG, device scale 1, 1280 px wide, full page. They are colour-reduced to keep the folder
small. The names are `docs/tasks/T18-audit/<project>-<page>-<state>.png`.

**Pages and states walked for each project:**
- `/start`;
- `/inputs` at `?tab=` todo, compound, formulations, studies, individuals, settings and files;
- `?only=1` on compound, and `?tab=todo&status=missing` (projects c, d, e only);
- the room's overview, question, products, substance, release, design, observed, scenarios, files, requests, needs and slots.

**Counting.** The count below is the visible interactive controls in `main` (buttons, links, inputs, selects, summaries),
read by the browser. The full lists and page texts were kept by the scratch run and summarised here.

| State | a | c | d | e | g |
|---|---|---|---|---|---|
| start | 0 | 45 | 45 | 45 | 47 |
| inputs todo | 17 | 19 | 49 | 73 | 50 |
| inputs compound | 12 | 33 | 26 | 27 | 27 |
| inputs formulations | 12 | 13 | 17 | 62 | 18 |
| inputs studies | 14 | 34 | 19 | 75 | 20 |
| inputs individuals | 12 | 16 | 17 | 22 | 18 |
| inputs settings | 13 | 13 | 17 | 18 | 18 |
| inputs files | 14 | 14 | 18 | 36 | 19 |
| inputs `?only=1` | — | 15 | 25 | 26 | — |
| inputs `?status=missing` | — | 17 | 50 | 58 | — |
| room overview | 44 | 45 | 64 | 50 | 51 |
| room question | 28 | 29 | 134 | 33 | 32 |
| room products | 21 | 21 | 31 | 25 | 25 |
| room substance | 21 | 21 | 46 | 25 | 25 |
| room release | 21 | 21 | 46 | 25 | 25 |
| room design | 21 | 21 | 42 | 25 | 25 |
| room observed | 21 | 21 | 36 | 25 | 25 |
| room scenarios | 35 | 35 | 56 | 45 | 45 |
| room files | 21 | 21 | 36 | 27 | 37 |
| room requests | 21 | 21 | 48 | 55 | 55 |
| room needs | 22 | 54 | 58 | 58 | 59 |
| room slots | 21 | 21 | 25 | 25 | 25 |

About 21 of each room count are the section rail. A room count near 21 means the section is empty.

### 9.1 What the running app showed, beyond the code inventory

1. **The room and Inputs disagree on the same project (c, built through Inputs).**
   - Inputs says "Inputs are ready", with 3 studies and 7 compound values in the model.
   - The room's slot map, on the same CPF, shows **5 slots "empty, required"**:
     - Dose (free base): the study records hold 50 and 100 mg;
     - Route of administration: the records hold IV infusion and oral;
     - Infusion time: the record holds 60 min;
     - Formulation type and release: every oral study is a solution, which needs no release;
     - Elimination processes: the GFR fraction, an `elim.*` value, is in the CPF and shown as "literature" one row below;
   - and "Inhibition and induction parameters (perpetrator)" as required.

   Screenshots: `c-room-slots.png`, `c-inputs-compound.png`.

   The slot map does not read the study records (administration slots come from room candidates only). Its family state
   `elim.` does not count the ids that other slots claim. After a `/inputs` redirect, a person would see false gaps on
   every project built through Inputs or Delivery. **New row I12b** (the room's status must agree with Inputs'
   readiness), handling new. The question whether the room or the T11 gate is right is **science** (the gate's
   study-level exceptions are in `catalog.yaml`).
2. **Before the send, the room's own two views disagree (d).**
   - The substance section shows MW 412.5 g/mol and pKa 8.9.
   - The slot map shows MW, logP, pKa "empty, required", because it reads only the CPF, which is empty before the send.

   Screenshots: `d-room-substance.png`, `d-room-slots.png`.

   The slot map is an after-send view inside a pre-send page. **New row I12c**, T18c (say "after the send" on the map,
   or read the room's rows).
3. **The room says that the individual and the meal are chosen on Inputs (d, design).** The room's own text reads:

   > "The population, the sex and the meal template are chosen on Inputs. Each goes there as this proposal, with why and its sources, once the room is sent."

   It then lists "Population for EX-01: Asian (Tanaka 1996) (proposed)", "Sex … Male (proposed)" and "Open Inputs" (`d-room-design.png`). This confirms the I7 and I3 blockers at runtime.
4. **With no AI model, only Inputs reads a client's files (e, g).**
   - e: Inputs' Delivery read 67 values for study 230-23 by code (dose 50 mg, fasted, analytes) and asks for "Confirm and sign" (`e-inputs-studies.png`).
   - e: the room, given the same two files, shows "2 files read · Not sorted: the sorting step has no AI model yet" and "0 of 7 inputs found" (`e-room-files.png`, `e-room-overview.png`).
   - g: validation project 1's 12 files gave the same result in the room: 0 of 7 inputs found (`g-room-files.png`, `g-room-substance.png`).

   Redirecting `/inputs` would remove the only path that reads client files without a model. **New row I9c**,
   handling **record page** (keep the Delivery path) or new.
5. **D-15 in the room (e): inconclusive at runtime, confirmed in code.**
   - With no model the room extracted nothing, so no held-out value could show: neither study label (231-24, 230-25) appears in any room section (checked by text in all 12 sections).
   - The room's file and page endpoints (`GET /dataroom/files/{sha}`, `/pages/{page}.png`) have no blinding check, so the report that holds a held-out study is served page by page. Inputs withholds those pages.
   - Part 3 requested the pages at runtime (§9.2.10, project e2): served, HTTP 200.
   - Verdict I11 stands: Missing in the room.
6. **Start on a bare project (a)** shows only "this project has no brief yet (start it from a technical proposal)", with no control (`a-start.png`). The room on the same project offers the QuestionForm (`a-room-overview.png`). A redirect of `/start` helps here: the room is the only place a bare project can start its question.
7. **The `?only=1` and `?status=` states** narrow the same controls. No control appears only in them. Their parity is the filter itself (I1a).
8. **"+ n more you can fill in" (c compound)** offers registry rows of a block ("Show the 2 more inputs of Elimination, by process you can fill in"). It never offers a free path. `cmpd.*`, `indiv.*` and `sim.*` appear only when the CPF holds them. This settles the UNVERIFIED item of §6: the old page cannot set PK-Sim defaults it does not hold either (§3.9 stands).

### 9.2 Part 3: projects b, f, h, i

Counts of visible controls (as in §9):

| State | b | f (before the send) | h (after the send) | i off | i on |
|---|---|---|---|---|---|
| start | 45 | 47 | 51 | 50 | 50 |
| inputs todo | 19 | 50 | 42 | 50 | 50 |
| inputs compound | 33 | 27 | 43 | — | — |
| inputs formulations | 13 | 18 | 42 | — | — |
| inputs studies | 28 | 20 | 37 | — | — |
| inputs individuals | 22 | 18 | 32 | — | — |
| inputs settings | 13 | 18 | 16 | — | — |
| inputs files | 14 | 19 | 17 | 16 | 16 |
| room overview | 45 | 61 | 45 | 44 | 44 |
| room question / products / substance / release / design / observed / scenarios | — | 133 / 31 / 46 / 46 / 42 / 36 / 54 | 130 / 30 / 41 / 40 / 41 / 34 / 53 | — | — |
| room files / requests / needs / slots | — / — / 54 / 21 | 35 / 48 / 59 / 25 | 34 / 56 / 58 / 24 | 21 / — / — / — | 21 / — / — / — |

9. **After the send, the work moves to Inputs and only to Inputs (h).**
   - Individuals tab: "Proposed by the Data room … Confirm them, choose another meal template, or change an individual below: the inputs wait for it". It offers population Asian (Tanaka 1996), sex Male and a Standard / High-fat breakfast choice, with Confirm, per arm (`h-inputs-individuals.png`).
   - Products tab: "Release models proposed by the Data room … confirm it, or hold the formulation for particle dissolution. The inputs wait for it" (`h-inputs-formulations.png`).
   - The brief's products and populations arrive as drafts ("draft · by code, from Data room") to confirm there.
   - Lipophilicity is missing with "Add a value" (`h-inputs-compound.png`).

   The room's sections after the send show the same reading as before it (`h-room-*.png`). This is the runtime proof of the §1 blockers: a person cannot finish a room project without Inputs.
10. **D-15: the room serves a blinded report (e2), confirmed at runtime.** Inputs' document list marks `study-report.pdf` `"blinded": true, "blinded_by": ["230-25"]`. The same file uploaded to the room answered **HTTP 200 for each of its 5 pages and for the original** (`GET /dataroom/files/{sha}/pages/{1..5}.png`, `GET /dataroom/files/{sha}`); the room's Files section lists it (`e2-room-files.png`). This is an exposure **today**, not only after a redirect. A person can drop a held-out study's report into the room and read it there. **Security; Needs the owner** (out of this docs-only task: a new task, proposed T47, should come first).
11. **Agents on could not be reached (i).**
    - Off: "no AI model is set up on this server"; Start says the intake agent is off and code drafted the model risk; M15's scripted suggestion (medium, high) is shown pre-selected (`i-off-start.png`).
    - On, with the provider set: the project still says agents are off, because "this company's files may not be sent to GroqCloud: an administrator records the client's permission for it (Admin → Companies → …)". So the UI with agents on, and every live-agent behaviour, is **UNVERIFIED** (amendment 5).
    - The two runs show identical controls (`i-on-*.png`).
12. **b (Start done, one oral study)** matches c: Inputs ready, and the room's slot map reports the dose, route and formulation "empty, required" (`b-room-slots.png`). This is I12b again.

## 10. Spec audit

**Count.** 70 committed specs under `apps/web/e2e/` mention `/start`, `/inputs` or `/data-plan`; the two scratch specs
of this audit are not counted. The list was found by grep and each spec's `page.goto` targets were read. A redirect
leaves a spec in one of four positions:
- it **moves** with T18b or T18c: its assertions must be rewritten against the room, and it is the test of a parity row;
- it **stays**: it tests the project-start form `/projects/start`, which is not redirected, or an API;
- it **breaks on a link**: it only asserts a link or a nav entry to the old page;
- it is **already moved** (T18a).

| Group | Specs (tests) | Old page they drive | Rows they test | On redirect |
|---|---|---|---|---|
| Data plan | data-plan (3) | `?section=needs`, and the 308 | D1–D4 | already moved; D3's link assertion (`/inputs\?tab=`) must change with T18c |
| Start step | m15-suggestion (2), implied-drafts (1), start-prefilled (2), start-intake-words (3), start-step (1), dashboard (1), projects-archive (1) | `/projects/{id}/start` | S2, S4, S5, S6, S8, S10 | **move with T18b**. m15-suggestion is S4's test (owner approval) |
| Room ↔ Start | dataroom-to-start (1), dataroom-to-map (1) | `/start` and `/inputs` after the room | S2, S3, S9, S12, I3, I7 | **move**: they confirm Start's drafts and take the `on_inputs` decisions (population, sex, meal, release model) on Inputs. These are the end-to-end tests of the gap in §6 |
| Start form | start-project (2), library (7), auth-pages (4), protected-text (1), target-size (1), portfolio (2), shell (1), escalation-popup (3) | `/projects/start` (stays), nav | S13 (start-project) | **stay**, except where they assert that the form leads to `/projects/{id}/start` (start-project, start-step: `/start$/`) |
| Inputs, To do | inputs-task-first (11), inputs-todo (1), inputs-owner-job (5), inputs-cite-client-file (2), inputs-fill (2) | `?tab=todo`, `compound`, `studies` | I1, I2 | **move with T18c** (blockers I1c, I1e, I2b, I2c) |
| Inputs, compound | compound-sources (1), inputs-calculated-permeability (1), source-peek (1), value-reuse (2), model-system (1), published-model (1) | `?tab=compound` | I2, I10 | move with T18c (value reuse, published model, dose fractions are new rows) |
| Inputs, products | release-model (1), inputs-files-by-area (1) | `?tab=formulations` | I3, I9 | move with T18c (I3a, I3b blockers) |
| Inputs, studies and Delivery | delivery (1), client-confirm (2), client-data (1), client-data-guided (1), client-documents (2), digitize (1), digitize-pdf-figure (1), inputs-sheets-on-arrival (1), studies-client-sheets (1) | `?tab=studies`, `files` | I5, I6, I9 | **stay** if Inputs keeps the Delivery path as a record page (§7, option b); otherwise move |
| Inputs, blinding | inputs-blinded (7), inputs-blinded-follow (4), blinding (1) | `?tab=studies`, `formulations`, `files`, `todo` | I11 | **must pass in the room before any `/inputs` redirect** (15 of 15 pass on Inputs here) |
| Inputs, frame | inputs-frame (3), inputs-workspace (1), inputs-a11y (9), inputs-data-cards (1), table-sort (1), console-shell (1), model-inputs (1), inputs-work (57) | `/inputs` and every tab | I1, I12; the page's own accessibility and request counts | move or retire with T18c. inputs-work's 57 tests are the largest single block |
| Room | dataroom (5), dataroom-arm-tie (1), dataroom-pka-pick (1), dataroom-solubility-ph (1), dataroom-applications-link (1), slot-map (1), slot-review (2) | `/dataroom` | room rows | stay; dataroom asserts a link to `/inputs` |
| Links only | acceptance (2), applications (1), campaign-monitor (3), dashboard-partial (1), model-plan (1), open-card (1), plan-viewer (1), project-frame (2), records (1), review-sign (4), review-tabs (1), upload-limits (1) | a link, a nav entry, or `fixtures/inputs` | — | **break on a link** when the address answers 308: a link test that checks `href` keeps passing, one that follows the link must expect the room |

**Rows with no test in the room today:** every row marked Missing or Partial in v2 (§2, §3 of `T18-parity-v2.md`).
The row tests the signed list requires ("every parity row has a test") exist for D1–D4 only.

**Specs that test a feature with no v1 row:**
- value-reuse, published-model, model-system, digitize, digitize-pdf-figure, client-confirm and delivery: the features with no row in §5;
- inputs-blinded's reveal and purpose change: I11b.

## 11. What was not checked

- **The old Data plan page in the running app:** it is removed (T18a). Its component was compared, not the page.
- **A salt project's dose-basis decision in the running app:** project d's salt fact made an MW conflict, not a salt form. T25's own specs cover it; this audit did not.
- **Live agents, and the UI with agents on:** the provider was set, but the project refused it for want of the company's permission (§9.2.11).
- **Every control clicked:** the walk opened each page and state and listed its controls. It did not press every control; the code inventory maps each to its endpoint.
- **Phone width and accessibility of the room sections:** not checked.
- **Real PK-Sim:** nothing in this audit is a simulation result. The stub engine drove the UI only.
- **Live agents:** no provider in this container. Agent behaviour is UNVERIFIED.
- **The old Data plan page as a page:** only its component, which is unchanged in the room. The page file was read from git (`8dae793^`).
