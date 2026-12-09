# T18 audit: answers to the owner's follow-up questions (2026-12-09)

These are evidence and proposals only. Nothing here changes the slot catalog, the CPF or the builder; each change waits
on the owner's approval (owner, 2026-12-09). Paths: dom = `packages/pbpk-domain/src/pbpk_domain`, pm =
`packages/project-model/src/modeler_project`, api = `services/api/src/modeler_api`. "Locked" means listed in
`docs/architecture/locked-files.json`.

## (i) The room's slot map against Inputs' readiness, on project c

**Project c.** Routeamide is built through Inputs (audit §8):
- `iv-50`: IV infusion, 50 mg over 60 min;
- `po-100-fasted`: oral 100 mg, fasted, as a solution;
- `po-100-fed`: oral 100 mg, fed, as a solution;
- compound values entered as evidence and accepted: MW, logP, pKa (basic), fu, solubility, GFR fraction;
- Start finished with the application "model build and verification", so no DDI question.

Inputs: "Inputs are ready". Screenshots: `docs/tasks/T18-audit/c-inputs-compound.png`, `c-room-slots.png`.

| Slot | Room's slot map | What project c holds | The T11 gate (`dom/slots/gate.py`) | Which is right |
|---|---|---|---|---|
| administration.dose | empty, required | study records: 50 mg, 100 mg, 100 mg | not checked: the slot has no CPF key, and its catalog `gate.when_empty` is `study_level` (the study record holds it) | Inputs. The map does not read study records |
| administration.route | empty, required | records: IV infusion, oral, oral | not checked (no CPF key; `study_level`) | Inputs |
| administration.infusion_time | empty, required | `iv-50`: 60 min | not checked (no CPF key; `study_level`) | Inputs |
| formulation.release | empty, required for oral | both oral studies are solutions, built as PK-Sim's Dissolved formulation, which has no release | not blocking: `gate.when_empty: study_level` | Inputs. A solution needs no release |
| adme.elimination_processes (`elim.`) | empty, required | `elim.renal.gfr_fraction = 1`, shown in the same map one row below as "literature" | not blocking: `gate.s0_requirement: elim`, which any `elim.*` value meets (`_s0_met`) | Inputs. The family is "empty" only because the GFR fraction resolves to its own slot (`adme.gfr_fraction`, longest key wins) |
| adme.ddi_perpetrator (`ddi.perp.`) | empty, required | no DDI question | required only when the question is DDI (`required_when.questions: [ddi]`; `plan.project_slot_gate` passes the project's application codes) | Inputs |

**Why they differ.**
- The room's map sets `required` to "required on some route" (`api/slots_api.py` line 132:
  `"required": bool(slot.required_when.routes)`). Its own docstring (lines 5–6) leaves the project's routes to the
  readiness check.
- So the map ignores the project's routes and question, the gate's `study_level` exception, its `s0_requirement`
  exception, and the study records.
- The gate (Inputs' readiness and the MAP check) applies all four.

**Proposal for the owner.**
- Make the map's "required" the gate's own answer: call `plan.project_slot_gate` for the project, and show
  study-level slots from each arm's study record.
- One rule for both pages, no catalog change.
- The listed lines (assumed values, builder defaults) would then show in the room too.
- This is a view fix, risk normal. Proposed as a T18c row (v2 I12b).

## (ii) The sex slot (% females) against one individual of one sex

**What the code does today:**
- **The slot:** `individual.proportion_of_females`, "Sex split, share of females in % (0 all male, 100 all female)", catalog 0.5 (locked), tolerance 1 point absolute, `if_silent: ask_client`.
- **The study record:** `Demographics.sex` is one value, `MALE` or `FEMALE` (`dom/campaign/split.py`, locked).
- **The mean curve:** the builder builds one individual (`SubjectSpec.gender`, `OriginData` Gender; `dom/snapshot/builder.py`, locked). The room proposes the sex `sex:<sid>` from the split: "Male · 5 men and 1 woman in the modeling set" (project d).
- **The population runs:** they already take a share. The VPC (`services/orchestrator/.../campaign_activities.py:624`) and the virtual BE (`vbe_activities.py:117`) send `proportion_of_females` to the engine (`services/engine-worker/r/run_job.R:229`, locked). Both set it to **100 or 0 from the one sex**, so a 5-men-1-woman study runs as an all-male population.

**Proposal:**
1. Keep the mean-curve simulation as one typical individual of one sex. Choose the majority sex, and a person chooses
   when the split is 50 %. The room's `sex:<sid>` proposal already does this; it stays as the person's choice.
2. Carry the study's share as its own value: `Demographics.proportion_of_females`, in %, from the slot. Population
   runs (VPC, virtual BE) then use it instead of 100 or 0.
3. When the share is not stated, the VPC and VBE keep today's behaviour, and the MAP lists it ("sex split not
   stated: the population is all {sex}"), as the gate lists builder defaults.

**What it touches:**
- `split.py` (locked: a new optional field);
- the two orchestrator activities;
- the room's send (`pm/dataroom/publish.py`) and the Inputs individual form.

`run_job.R` already reads the share, so the engine is unchanged. Risk: science, locked. The owner's approval and a
`split.py` change in its own PR. No catalog change is needed, because the slot exists.

## (iii) Multiple-dose studies blocked at the room's send

**What blocks today.** `pm/dataroom/publish.py` `_multiple_dose()` stops the send for a study when:
- its data have a profile per day (problem `MULTIPLE_DOSE`), or
- its `study.regimen` or `study.design` words say multiple dose.

The module docstring says why: "the model is built from single-dose data … the regimen is free text, so no dose
interval or count is mapped by guess".

**What already supports MD downstream:**
- `StudyRecord`: `design: MD`, `n_doses`, `dosing_interval_h`, `dose_phases`.
- The round builder: `_schedule` uses a named DosingInterval (DI_24, DI_12_12) or schema repetitions, and phases for a loading dose (OSP Voriconazole, Dapagliflozin, Rifampicin protocols).
- The split classes an oral MD study PO-MD. PO-MD is an **S5 external-validation** class (`dom/campaign/map.py`, `_S5_CLASSES`); it never trains a stage, so allowing MD at the send changes no fit.
- Inputs sets MD today: Studies tab "doses" and "every (h)", the To do regimen item, and the delivery facts form.

**What allowing MD at the room's send would take:**
1. **The regimen as numbers, never guessed.**
   - The number of doses and the interval come from the dosing data: CDISC EX `EXDOSFRQ` and one `EXSTDTC` per dose, already read by `pm/dataroom/cdisc.py`. Otherwise they come from words that state both.
   - Failing that, they come from a data request a person answers.
   - The slots `administration.number_of_doses` and `administration.dosing_interval` exist (catalog 0.3, approved). T46 (proposed) writes a study slot's choice onto the study record.
   - A regimen whose doses differ becomes phases.
2. **The observed profiles on one clock.**
   - Per-day profiles must be placed at their time since the first dose, from the EX dates or `(day − 1) × interval`.
   - The T8 split dimension `day` (custom) already tells them apart. The rule placing them is science content (UNVERIFIED, owner approval).
3. **The send writes** `design: MD`, `n_doses`, `dosing_interval_h` (or phases) instead of blocking. A study whose regimen is not settled still blocks, with what to give.
4. **The room's NCA reproduction.**
   - `dom/nca.py` has no dosing-interval (tau) metrics, so the client's steady-state NCA (AUCtau, Cmax,ss) cannot be reproduced.
   - Either add tau metrics (science; NCA tolerances are an open SME question), or mark an MD study's NCA "not reproduced: multiple dose" and let the send go on.
5. **Acceptance at S5 for MD:** the acceptance criteria were not checked for MD metrics (UNVERIFIED). That is locked content, and SME-governed.

**Size:** two tasks, normal risk plus one science rule.
- Steps 1 and 3: the room's send and the regimen reading, with T46.
- Step 2: the observed time placement rule.

Steps 4 and 5 are SME decisions. No locked file is needed for steps 1 to 3.

## 3. PK-Sim parameters Modeler One does not set that matter for our use cases

The use cases are the five validation projects (`validation/projects/`): 01 metformin virtual BE, 02 dapagliflozin
food effect, 03 midazolam DDI, 04 voriconazole PGx, 05 digoxin renal. Every name below is harvested: from the golden
snapshots, the builder or the catalog. The "today" column is from the audit §3.

| Parameter (PK-Sim name or path) | Building block | Today | Why it matters | Use cases | Suggestion |
|---|---|---|---|---|---|
| Volume of water/body weight (ml/kg) | Protocol | default 3.5; the room reads "Water with the dose" before the send; no Inputs control, no slot | the fluid the dose dissolves in; published models change it (OSP Itraconazole 2.82 with the first dose, then 3.5) | 01 VBE, 02 food | **slot** (administration), `ask_client`, the default listed |
| Cellular partition coefficient method (R&R, PK-Sim Standard, Berezhkovskiy in golden) | Compound calculation method | slot exists (`compound.partition_method`), but no page lets a person choose: default Rodgers and Rowland | sets the volume of distribution; changes every curve | all | make the existing slot **choosable** and list the default at the MAP |
| Cellular permeability method (PK-Sim Standard, Charge dependent Schmitt) | Compound calculation method | as above; default PK-Sim Standard | tissue uptake of charged compounds (metformin) | 01, all | as above |
| Solubility table (pH profile) | Compound | import only | a weak base's solubility across the GI pH, and the fed state | 02, 04, any ionizable oral | **slot** to fill from the client's pH-solubility table (the room already reads it: "Solubility by pH", project d) |
| Organism\|Kidney\|GFR (specific) | Individual | `indiv.*`, import only | renal impairment and renal clearance | 05 digoxin | **slot** (individual), with the special population |
| Organism\|Lumen\|Stomach\|Gastric emptying time | Individual | `indiv.*`, import only | fed vs fasted absorption timing | 02 food | **slot** (individual or events), listed default |
| Meal volume, Meal fraction solid (and the meal's energy content, a builder parameter) | Event | import only; the template's defaults | the food effect's size | 02 food | **slot** (events), `if_silent: pksim_default`, listed |
| Inactive processes (a phenotype, e.g. CYP2C19 poor metabolisers) | Simulation | import only (`StudyRecord.inactive_processes`) | PGx arms | 04 PGx | **slot** (simulation), from the genotype |
| Expression profiles: reference concentration, relative expression, ontogeny | Expression | harvested library default; overrides import only | DDI and PGx magnitude | 03, 04 | keep the library default, **listed** at the MAP; a slot only for the reference concentration |
| Co-administered drug's dose and start time | Event | slots exist (catalog 0.4) but decision only; the co-drug is not dosed in the model | the DDI itself | 03 DDI | wire the existing slots to a dosed co-compound (builder `CoCompoundSpec`); no new slot |
| Dose phases (a loading dose) | Protocol | import only | voriconazole's loading regimen | 04 | via (iii) above, no new slot |
| Enable supersaturation, Treat precipitated drug as, Aqueous diffusion coefficient, Density (drug) | Compound (`cmpd.<name>`) | import only | precipitation and particle dissolution of poorly soluble drugs | 01, PBBM | listed default now; slots when a PBBM project needs them |
| Solver RelTol (golden: Dabigatran 1e-09) | Simulation | import only, read-only on Inputs | numerical reproducibility of stiff models and fits | all (reproducibility) | **listed** at the MAP, not a slot |
| Output intervals: Start time, End time, Resolution | Simulation | code: 0–2 h at 60 pts/h, then 10 pts/h | catching Cmax of fast absorption | 01 VBE (Cmax) | listed, not a slot |
| Individual calculation methods (SurfaceAreaPlsInt_VAR1, Body surface area - Mosteller) | Individual | builder default | small; body surface area scaling | pediatrics only | default, not a slot |
| Hematocrit; Effective surface area enhancement factor (colon segments) | Individual | `indiv.*`, import only | blood binding; colonic absorption of MR products | MR projects | later |

**Proposed first set for the catalog**, if approved (UNVERIFIED, version bump):
1. Volume of water/body weight.
2. The two calculation methods, made choosable.
3. The solubility table.
4. GFR (specific).
5. Gastric emptying time.
6. The meal's volume and fraction solid.
7. Inactive processes.

The rest is listed at the MAP as defaults nobody chose.
