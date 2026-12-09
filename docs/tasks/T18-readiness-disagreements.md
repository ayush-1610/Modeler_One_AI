# T18 readiness: every slot where the room's slot map and Inputs' readiness disagree

T18-audit follow-up, docs only (coordinator's request, 2026-12-09). Base: `origin/main` `70cd0bf`; branch
`claude/t18-audit-readiness`, not merged. No code, catalog, CPF or locked file changed.

**The owner's decision** (tracker "Decisions", 2026-12-09) is the frame for this document:

> The room's slot map is the single source of readiness; Inputs' readiness becomes a view of the same slot gate. Every
> slot where the two disagree today is listed with evidence and ruled on one by one by the owner before any build.

**Proposed rulings.** For each slot the last column proposes one of:
- **map right**: the map's answer stands;
- **gate right**: the gate's rule is right, so the map must take it on, since the map becomes the single source;
- **both wrong**.

The owner rules.

## 1. What was compared

**The room's slot map.** `GET /projects/{id}/slots` (`api/slots_api.py`). It returns each slot's `state`, computed by
`slot_states` on the project's CPF, and `required`. Its gap, drawn red, is `state == "empty"` and `required`
(`apps/web/components/dataroom/SlotMap.tsx:63`).

**Inputs' readiness.** The check "every required slot filled (slot-first decision 3)" after `POST /inputs:assemble`
(`pm/inputs.py:555-560`). It calls the T11 gate `dom/slots/gate.py` `slot_gate` through `pm/plan.py`
`project_slot_gate`:
- routes come from the study records, or `any` when there is none;
- questions come from the applications (APP-03 and APP-04 → ddi, APP-12 → food_effect).

The gate uses the same `slot_states` on the same CPF. **The two never differ in state, only in what they call
required, and in what they read.** The gate skips a slot (`gate.py:98-99`) when:
- its state is not empty;
- its catalog `gate.when_empty` is `study_level`;
- it has no CPF key;
- or its S0 requirement is met.

It lists a slot (`gate.py:101`) when `when_empty` is `listed`. It blocks a slot only when that slot is required for the
project's routes and questions.

**Evidence.**
- A scratch Playwright run (stub engine, no AI model; `apps/web/e2e/zz-t18-ready.spec.ts`, not committed) rebuilt the
  audit's projects through the API and saved, for each project, `GET /slots`, `POST /inputs:assemble`, `GET /inputs`
  and `GET /brief`. The result was `7 passed (42.0s)`.
- The comparison was made by script against the catalog (`dom/slots/catalog.yaml` 0.5) with the gate's own rule
  functions (`Slot.required_when.applies`, `plan._SLOT_QUESTIONS`).
- Each project is recreated as in `docs/tasks/T18-parity-audit.md` §8.

| Project | Built | Study routes | Questions | Readiness |
|---|---|---|---|---|
| a | bare (`POST /projects`) | none | — | **gate not run**: assemble answers 409 "no brief: start from P0/P1" |
| b | Inputs: oral 200 mg solution, Start done | oral | any | ready |
| c | Inputs: IV infusion 50 mg (60 min), oral 100 mg fasted and fed, solutions; Start done | iv_infusion, oral | any | ready |
| c2 | **new for this follow-up**: Inputs, oral 100 mg, and oral 100 mg with itraconazole; application APP-03 (enzyme DDI) | oral | any, ddi | not ready (DDI slot) |
| d | room: synthetic delivery + `salt.txt`, read and seeded, **before the send** | none yet | any | not ready |
| f | room: synthetic delivery, before the send, not assembled | none yet | any | **gate not run** (not assembled) |
| h | f after the send (`POST /dataroom/publish` → 200) | oral | any | not ready |
| g | room: validation project 1 zip, read with no model | none yet | any | not ready |

**Not rebuilt:** e (the blinded delivery on Inputs). Its slots were not read, so they are **UNVERIFIED**. In slot terms
its CPF is empty before the delivery is confirmed, as in d.

## 2. Summary

**Of 44 slots:**
- **9** have a different required answer in at least one project where the gate ran (§3, rows marked):
  - halogens;
  - solubility;
  - reference pH;
  - elimination processes;
  - DDI perpetrator;
  - formulation release;
  - dose;
  - route;
  - infusion time.
- **15** study-block slots (administration, events, individual, all with no CPF key) are not checked by the gate. The
  map reads them only from the CPF:
  - **Map wrong in a project (7):** population, ethnicity, age, weight, height, number of subjects, the co-administered drug.
  - **Both silent (1):** the meal template's default.
  - **Nothing recorded to contradict (7):** dosing interval, number of doses, meal time, the co-drug's dose and time, species, sex share (question ii).
- **20** agree wherever the gate runs.

**The causes, in five groups:**
1. **The map's `required` ignores the project** (`slots_api.py:132`: required on any route). It ignores the study
   routes, the question, the catalog's `study_level` and `listed` gates, and the S0 rule. That gives 8 of the 9:
   halogens, reference pH, elimination, DDI, release, dose, route, infusion time.
2. **The map reads only the CPF** (`state.py:141,148`). Study-block slots (administration, events, individual) have no
   CPF key, so the map shows them `empty` or `default` even after the send, when the study records hold them.
   Example h: age 33.67 y, Asian_Tanaka_1996, 65.25 kg, 164.83 cm, MALE, n 6.
3. **Routes before the study records exist.** The gate uses `any` (`plan.py:352`), so it does not require the oral
   slots of a room project whose products are oral tablets (d, g). The map requires oral slots for every project,
   IV-only ones included. **Both wrong.**
4. **The gate does not run at all** on a project with no brief (a) or one not assembled (f). The map shows its gaps;
   Inputs shows no readiness. Under the decision, the map is right here.
5. **The same defaults are silent on both sides:** a fed study with no meal template is given "Meal: High-fat breakfast
   (Human)" (`campaign/map.py:555,649`), and neither page names it.

**If the owner takes the proposed rulings,** the build moves the gate's own rules into the map, which then becomes the
gate's one view:
- project routes, with the room's products before any study record;
- the question;
- `study_level` read from the study records per arm;
- `listed`;
- the S0 rule.

No catalog change is needed for that, except the meal-template default, if the owner wants it listed.

## 3. One row per catalog slot

The map column gives the state, then ", required" where the map draws the red gap, with the projects in each state.
The gate column gives its answer per project:
- **BLOCKS**;
- **listed**;
- **not checked (study level)**;
- **not checked (no CPF key)**;
- **not required (route/question)**: the slot is not required for that project's routes and questions;
- **ok (state not empty)**: filled, or a PK-Sim `default`;
- **gate not run**.

| Slot | Room's slot map | T11 gate (Inputs' readiness) | What the projects hold | Cause | Proposed ruling |
|---|---|---|---|---|---|
| `compound.molecular_weight` | empty, required: a,d,f,g; literature: b,c,c2; matched: h | gate not run: a,f; ok (state not empty): b,c,c2,h; BLOCKS: d,g | see the map column | same `slot_states` on the same CPF; the required flag and the gate agree | agree where the gate runs; a, f: gate not run (map shows a gap) |
| `compound.lipophilicity` | empty, required: a,d,f,h,g; literature: b,c,c2 | gate not run: a,f; ok (state not empty): b,c,c2; BLOCKS: d,h,g | see the map column | same `slot_states` on the same CPF; the required flag and the gate agree | agree where the gate runs; a, f: gate not run (map shows a gap) |
| `compound.pka` | empty, required: a,d,f,g; literature: b,c,c2; matched: h | gate not run: a,f; ok (state not empty): b,c,c2,h; BLOCKS: d,g | see the map column | same `slot_states` on the same CPF; the required flag and the gate agree | agree where the gate runs; a, f: gate not run (map shows a gap) |
| `compound.halogens` | empty, required: a,b,c,c2,d,f,h,g | gate not run: a,f; listed: b,c,c2,d,h,g | all assessed projects: no halogen given | map: `api/slots_api.py:132` (`required` = required on any route); `SlotMap.tsx:63` (gap = empty and required); gate: `gate.py:101` (`when_empty: listed`, catalog 0.2) | **Gate right.** The builder's default (no halogen) is listed at the MAP (T11, owner-confirmed). The map should show it as listed, not as a required gap |
| `compound.fraction_unbound` | empty, required: a,d,f,g; literature: b,c,c2,h | gate not run: a,f; ok (state not empty): b,c,c2,h; BLOCKS: d,g | see the map column | same `slot_states` on the same CPF; the required flag and the gate agree | agree where the gate runs; a, f: gate not run (map shows a gap) |
| `compound.binding_partner` | empty: a,b,c,c2,d,f,h,g | gate not run: a,f; listed: b,c,c2,d,h,g | see the map column | same `slot_states` on the same CPF; the required flag and the gate agree | agree |
| `compound.solubility` | empty, required: a,d,f,g; literature: b,c,c2; matched: h | gate not run: a,f; ok (state not empty): b,c,c2,h; not required (route/question): d,g | d, g: the room's products are oral tablets but no study record exists before the send (routes `any`); b, c, c2, h: filled | map: `api/slots_api.py:132` (`required` = required on any route); `SlotMap.tsx:63` (gap = empty and required) (required for oral); gate: `plan.py:352` (no study route → `any`), `slots/__init__.py:47` (`applies`: an oral-only slot is not required for `any`) | **Both wrong** for a room project before the send. The gate under-requires (it knows no route until study records exist). The map over-requires (it marks oral even for an IV-only project). Proposed: routes come from the study records, else from the room's arms and products, else `any`. **Owner to rule** |
| `compound.solubility_reference_ph` | empty, required: a,b,c,c2,d,f,g; matched: h | gate not run: a,f; listed: b,c,c2,d,g; ok (state not empty): h | b, c, c2, d, g: no pH given; h: matched | map: `api/slots_api.py:132` (`required` = required on any route); `SlotMap.tsx:63` (gap = empty and required); gate: `gate.py:101` (`when_empty: listed`) | **Gate right** (default pH 7.0, listed at the MAP, T11). The map should show it listed |
| `compound.solubility_table` | empty: a,b,c,c2,d,f,h,g | gate not run: a,f; not required (route/question): b,c,c2,d,h,g | see the map column | same `slot_states` on the same CPF; the required flag and the gate agree | agree |
| `compound.intestinal_permeability` | empty, required: a,f; calculated: b,c,c2,d,h,g | gate not run: a,f; ok (state not empty): b,c,c2,d,h,g | filled as `calculated` everywhere a CPF exists | a, f only: no CPF, so no calculated value | agree where the gate runs; a and f see below (gate not run) |
| `compound.cellular_permeability` | default: a,b,c,c2,d,f,h,g | gate not run: a,f; ok (state not empty): b,c,c2,d,h,g | see the map column | same `slot_states` on the same CPF; the required flag and the gate agree | agree |
| `compound.partition_method` | default: a,b,c,c2,d,f,h,g | gate not run: a,f; ok (state not empty): b,c,c2,d,h,g | see the map column | same `slot_states` on the same CPF; the required flag and the gate agree | agree |
| `compound.permeability_method` | default: a,b,c,c2,d,f,h,g | gate not run: a,f; ok (state not empty): b,c,c2,d,h,g | see the map column | same `slot_states` on the same CPF; the required flag and the gate agree | agree |
| `compound.other_parameters` | default: a,b,c,c2,d,f,h,g | gate not run: a,f; ok (state not empty): b,c,c2,d,h,g | see the map column | same `slot_states` on the same CPF; the required flag and the gate agree | agree |
| `compound.alternative_selection` | default: a,b,c,c2,d,f,h,g | gate not run: a,f; ok (state not empty): b,c,c2,d,h,g | see the map column | same `slot_states` on the same CPF; the required flag and the gate agree | agree |
| `adme.elimination_processes` | empty, required: a,b,c,c2,d,f,h,g | gate not run: a,f; ok (S0 met): b,c,c2; BLOCKS: d,h,g | b, c, c2: `elim.renal.gfr_fraction = 1` in the CPF (shown on its own slot as literature); d, g: no CPF value; h: the room's elimination not sent (the decision was taken as suggested, no pathway written) | map: `api/slots_api.py:132` (`required` = required on any route); `SlotMap.tsx:63` (gap = empty and required) and `state.py:47-48` (the GFR fraction resolves to its own slot `adme.gfr_fraction`, longest key wins, so the family reads empty); gate: `gate.py:99` (`s0_requirement: elim`, met by any `elim.*` value) | **Gate right** by the S0 rule (one elimination pathway, owner-approved, locked). The map should count the family as filled when the S0 requirement is met. Whether a GFR-only model is enough is the S0 rule's question, not this one |
| `adme.hepatic_plasma_clearance` | empty: a,b,c,c2,d,f,h,g | gate not run: a,f; not required (route/question): b,c,c2,d,h,g | see the map column | same `slot_states` on the same CPF; the required flag and the gate agree | agree |
| `adme.gfr_fraction` | empty: a,d,f,h,g; literature: b,c,c2 | gate not run: a,f; ok (state not empty): b,c,c2; listed: d,h,g | see the map column | same `slot_states` on the same CPF; the required flag and the gate agree | agree |
| `adme.ehc_fraction` | default: a,b,c,c2,d,f,h,g | gate not run: a,f; ok (state not empty): b,c,c2,d,h,g | see the map column | same `slot_states` on the same CPF; the required flag and the gate agree | agree |
| `adme.transport_processes` | empty: a,b,c,c2,d,f,h,g | gate not run: a,f; not required (route/question): b,c,c2,d,h,g | see the map column | same `slot_states` on the same CPF; the required flag and the gate agree | agree |
| `adme.specific_binding` | empty: a,b,c,c2,d,f,h,g | gate not run: a,f; not required (route/question): b,c,c2,d,h,g | see the map column | same `slot_states` on the same CPF; the required flag and the gate agree | agree |
| `adme.ddi_perpetrator` | empty, required: a,b,c,c2,d,f,h,g | gate not run: a,f; not required (route/question): b,c,d,h,g; BLOCKS: c2 | no DDI question in b, c, d, h, g; c2 has APP-03 (enzyme DDI) and an itraconazole arm | map: `api/slots_api.py:132` (`required` = required on any route); `SlotMap.tsx:63` (gap = empty and required) (required on route any, ignoring the question); gate: `slots/__init__.py:47` (`questions: [ddi]`), `plan.py:346` (APP-03, APP-04 → ddi) | **Gate right.** c2 shows both block when the question is DDI. The map must apply the project's question |
| `expression.profiles` | default: a,b,c,c2,d,f,h,g | gate not run: a,f; ok (state not empty): b,c,c2,d,h,g | see the map column | same `slot_states` on the same CPF; the required flag and the gate agree | agree |
| `formulation.release` | empty, required: a,b,c,c2,d,f,g; matched: h | gate not run: a,f; not checked (study level): b,c,c2,d,g; ok (state not empty): h | b, c, c2: oral solutions (Dissolved, no release); d, g: products not sent; h: Weibull fits sent (matched) | map: `api/slots_api.py:132` (`required` = required on any route); `SlotMap.tsx:63` (gap = empty and required); gate: `gate.py:98` (`when_empty: study_level`) | **Gate right** that it is study-level. **Map wrong**: a solution needs no release, and the map does not read the study records. Proposed: the map judges release per oral solid arm |
| `administration.dose` | empty, required: a,b,c,c2,d,f,h,g | gate not run: a,f; not checked (study level): b,c,c2,d,h,g | b 200 mg; c 50, 100, 100 mg; c2 100, 100 mg; h 100 mg × 2 (study records) | map: `api/slots_api.py:132` (`required` = required on any route); `SlotMap.tsx:63` (gap = empty and required), `dom/slots/state.py:141,148` (a slot reads only the CPF: empty, or `default` when its if-silent rule is pksim_default); gate: `gate.py:98` (`study_level`) | **Gate right** (the record holds it). **Map wrong**: it shows `empty` for dosed studies. Proposed: the map reads each arm's study record (with T46) |
| `administration.route` | empty, required: a,b,c,c2,d,f,h,g | gate not run: a,f; not checked (study level): b,c,c2,d,h,g | b oral; c IV infusion + oral; c2 oral; h oral (records) | as dose | **Gate right; map wrong**, as dose |
| `administration.dosing_interval` | empty: a,b,c,c2,d,f,h,g | gate not run: a,f; not checked (no CPF key): b,c,c2,d,h,g | records: single dose everywhere (h `design: SD`); map `empty`. No contradiction while every study is single-dose | `dom/slots/state.py:141,148` (a slot reads only the CPF: empty, or `default` when its if-silent rule is pksim_default); gate: `gate.py:98` (no CPF key: not checked; the record is checked by Inputs' other readiness checks: the study record, D-29) | agree (nothing recorded to contradict) |
| `administration.number_of_doses` | empty: a,b,c,c2,d,f,h,g | gate not run: a,f; not checked (no CPF key): b,c,c2,d,h,g | as dosing interval | `dom/slots/state.py:141,148` (a slot reads only the CPF: empty, or `default` when its if-silent rule is pksim_default); gate: `gate.py:98` (no CPF key: not checked; the record is checked by Inputs' other readiness checks: the study record, D-29) | agree (nothing recorded to contradict) |
| `administration.infusion_time` | empty, required: a,b,c,c2,d,f,h,g | gate not run: a,f; not checked (study level): b,c,c2,d,h,g | c: 60 min on the IV arm; no IV arm elsewhere | map: `api/slots_api.py:132` (`required` = required on any route); `SlotMap.tsx:63` (gap = empty and required) (marks it required although it is required only for `iv_infusion`, and is red for oral-only projects); gate: `study_level` | **Gate right; map wrong.** The map must also apply the project's routes |
| `events.meal_kind` | default: a,b,c,c2,d,f,h,g | gate not run: a,f; ok (state not empty): b,c,c2,d,h,g | c `po-100-fed`: `food_state: fed`, `meal_type` not set; map `default`. The MAP gives a fed study the plan's default template “Meal: High-fat breakfast (Human)” (`campaign/map.py:555,649`), a default nobody chose that neither the map nor the gate names. **Both silent**: proposed, list it as a default | `dom/slots/state.py:141,148` (a slot reads only the CPF: empty, or `default` when its if-silent rule is pksim_default); gate: `gate.py:98` (no CPF key: not checked; the record is checked by Inputs' other readiness checks: the study record, D-29) | **Both silent**: the map should name the default template, and the gate list it. **Owner to rule** (listing it needs no catalog change; making it a slot does) |
| `events.meal_time` | default: a,b,c,c2,d,f,h,g | gate not run: a,f; ok (state not empty): b,c,c2,d,h,g | no meal time on any record; map `default` | `dom/slots/state.py:141,148` (a slot reads only the CPF: empty, or `default` when its if-silent rule is pksim_default); gate: `gate.py:98` (no CPF key: not checked; the record is checked by Inputs' other readiness checks: the study record, D-29) | agree (nothing recorded to contradict) |
| `events.coadministered_drug` | default: a,b,c,c2,d,f,h,g | gate not run: a,f; ok (state not empty): b,c,c2,d,h,g | c2 `po-100-itz`: `co_medication: itraconazole`; map `default` ("PK-Sim default"). **Map wrong**: the record names the co-drug | `dom/slots/state.py:141,148` (a slot reads only the CPF: empty, or `default` when its if-silent rule is pksim_default); gate: `gate.py:98` (no CPF key: not checked; the record is checked by Inputs' other readiness checks: the study record, D-29) | **Map wrong** (it reads only the CPF): it should read each arm's study record. The gate is silent by design. **Owner to rule** whether these slots gate the send |
| `events.coadministered_dose` | empty: a,b,c,c2,d,f,h,g | gate not run: a,f; not checked (no CPF key): b,c,c2,d,h,g | c2: not recorded; map `empty` | `dom/slots/state.py:141,148` (a slot reads only the CPF: empty, or `default` when its if-silent rule is pksim_default); gate: `gate.py:98` (no CPF key: not checked; the record is checked by Inputs' other readiness checks: the study record, D-29) | agree (nothing recorded to contradict) |
| `events.coadministered_time` | empty: a,b,c,c2,d,f,h,g | gate not run: a,f; not checked (no CPF key): b,c,c2,d,h,g | c2: not recorded; map `empty` | `dom/slots/state.py:141,148` (a slot reads only the CPF: empty, or `default` when its if-silent rule is pksim_default); gate: `gate.py:98` (no CPF key: not checked; the record is checked by Inputs' other readiness checks: the study record, D-29) | agree (nothing recorded to contradict) |
| `individual.species` | default: a,b,c,c2,d,f,h,g | gate not run: a,f; ok (state not empty): b,c,c2,d,h,g | records: Human (default) everywhere; map `default` | `dom/slots/state.py:141,148` (a slot reads only the CPF: empty, or `default` when its if-silent rule is pksim_default); gate: `gate.py:98` (no CPF key: not checked; the record is checked by Inputs' other readiness checks: the study record, D-29) | agree (nothing recorded to contradict) |
| `individual.population` | default: a,b,c,c2,d,f,h,g | gate not run: a,f; ok (state not empty): b,c,c2,d,h,g | h: `Asian_Tanaka_1996` on both arms; map `default`. **Map wrong** | `dom/slots/state.py:141,148` (a slot reads only the CPF: empty, or `default` when its if-silent rule is pksim_default); gate: `gate.py:98` (no CPF key: not checked; the record is checked by Inputs' other readiness checks: the study record, D-29) | **Map wrong** (it reads only the CPF): it should read each arm's study record. The gate is silent by design. **Owner to rule** whether these slots gate the send |
| `individual.ethnicity` | default: a,b,c,c2,d,f,h,g | gate not run: a,f; ok (state not empty): b,c,c2,d,h,g | h: Asian (as the files write it); map `default`. **Map wrong** | `dom/slots/state.py:141,148` (a slot reads only the CPF: empty, or `default` when its if-silent rule is pksim_default); gate: `gate.py:98` (no CPF key: not checked; the record is checked by Inputs' other readiness checks: the study record, D-29) | **Map wrong** (it reads only the CPF): it should read each arm's study record. The gate is silent by design. **Owner to rule** whether these slots gate the send |
| `individual.proportion_of_females` | empty: a,b,c,c2,d,f,h,g | gate not run: a,f; not checked (no CPF key): b,c,c2,d,h,g | h: sex `MALE` (5 men, 1 woman in the files); map `empty`. The slot is a share; the record holds one sex (question ii, ruled by the owner) | `dom/slots/state.py:141,148` (a slot reads only the CPF: empty, or `default` when its if-silent rule is pksim_default); gate: `gate.py:98` (no CPF key: not checked; the record is checked by Inputs' other readiness checks: the study record, D-29) | follows the owner's ruling on question ii |
| `individual.age` | default: a,b,c,c2,d,f,h,g | gate not run: a,f; ok (state not empty): b,c,c2,d,h,g | h: 33.67 y (26–40); b, c, c2: the healthy-adult default chosen (D-29); map `default`. **Map wrong** for h | `dom/slots/state.py:141,148` (a slot reads only the CPF: empty, or `default` when its if-silent rule is pksim_default); gate: `gate.py:98` (no CPF key: not checked; the record is checked by Inputs' other readiness checks: the study record, D-29) | **Map wrong** (it reads only the CPF): it should read each arm's study record. The gate is silent by design. **Owner to rule** whether these slots gate the send |
| `individual.weight` | default: a,b,c,c2,d,f,h,g | gate not run: a,f; ok (state not empty): b,c,c2,d,h,g | h: 65.25 kg; map `default`. **Map wrong** | `dom/slots/state.py:141,148` (a slot reads only the CPF: empty, or `default` when its if-silent rule is pksim_default); gate: `gate.py:98` (no CPF key: not checked; the record is checked by Inputs' other readiness checks: the study record, D-29) | **Map wrong** (it reads only the CPF): it should read each arm's study record. The gate is silent by design. **Owner to rule** whether these slots gate the send |
| `individual.height` | default: a,b,c,c2,d,f,h,g | gate not run: a,f; ok (state not empty): b,c,c2,d,h,g | h: 164.83 cm; map `default`. **Map wrong** | `dom/slots/state.py:141,148` (a slot reads only the CPF: empty, or `default` when its if-silent rule is pksim_default); gate: `gate.py:98` (no CPF key: not checked; the record is checked by Inputs' other readiness checks: the study record, D-29) | **Map wrong** (it reads only the CPF): it should read each arm's study record. The gate is silent by design. **Owner to rule** whether these slots gate the send |
| `individual.number_of_subjects` | empty: a,b,c,c2,d,f,h,g | gate not run: a,f; not checked (no CPF key): b,c,c2,d,h,g | b, c, c2: n 12; h: n 6; map `empty`. **Map wrong** | `dom/slots/state.py:141,148` (a slot reads only the CPF: empty, or `default` when its if-silent rule is pksim_default); gate: `gate.py:98` (no CPF key: not checked; the record is checked by Inputs' other readiness checks: the study record, D-29) | **Map wrong** (it reads only the CPF): it should read each arm's study record. The gate is silent by design. **Owner to rule** whether these slots gate the send |
| `individual.parameters` | default: a,b,c,c2,d,f,h,g | gate not run: a,f; ok (state not empty): b,c,c2,d,h,g | see the map column | same `slot_states` on the same CPF; the required flag and the gate agree | agree |
| `simulation.parameters` | default: a,b,c,c2,d,f,h,g | gate not run: a,f; ok (state not empty): b,c,c2,d,h,g | see the map column | same `slot_states` on the same CPF; the required flag and the gate agree | agree |

**Gate not run, a and f.**
- On the bare project (a) and the room project before assembly (f), the map draws 13 red gaps: MW, logP, pKa,
  halogens, fu, solubility, reference pH, intestinal permeability (no CPF to calculate from), elimination, DDI,
  release, dose, route, infusion time. Inputs shows no readiness at all.
- **Proposed: map right**, with the corrections above applied. Under the owner's decision the map is the one answer,
  and a project with no brief still has gaps to show.

## 4. What was not checked

- **e** (the blinded delivery): not rebuilt, so its slots are UNVERIFIED.
- **Real PK-Sim:** none. The stub engine and the gate's own functions only.
- **A project with transporters, specific binding, expression overrides or `sim.*` values:** none of the audit's
  projects holds one, so their rows show agreement only in the empty or default state. Their disagreement, if any, is
  UNVERIFIED.
- **A multiple-dose study:** the room's send blocks one (question iii), so `dosing_interval` and `number_of_doses`
  were never filled.
