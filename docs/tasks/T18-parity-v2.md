# T18 parity list, v2: signed (owner, 2026-12-09)

**Status: signed by Ayush, owner, 2026-12-09.** S4 waits for the owner's separate review. It carries every owner decision taken on the audit. It replaces the signed
`T18-parity.md` once the owner signs it below. The evidence for each row is in the audit
`docs/tasks/T18-parity-audit.md`, with the readiness list `docs/tasks/T18-readiness-disagreements.md`. Base: `origin/main` `95963c6`.

**What changed from v1:**
- Rows that hid several features are split.
- The three wrong statuses are corrected: S2, I3 and I11.
- I8 is rewritten to what the old page does.
- 36 features with no row are added.

**Owner's decisions applied (2026-12-09, tracker "Decisions"):**
1. **T47 first:** D-15 blinding in the Data room, before T18b and T18c (row I11a).
2. **`/data-plan` → room** (T18a) is kept (§1).
3. **T18b is four tasks:**
   - T18b-1: what is modelled;
   - T18b-2: the question fields;
   - T18b-3: model risk. The owner reviews S4 separately; it stays UNVERIFIED with a ruleset version bump;
   - T18b-4: a zip as the proposal.
4. **T18c is option (b).** Inputs stays the after-send record page, the Delivery path included, and only its pre-send
   parts redirect. The room as the after-send editor (option a) is its own plan later. Every after-send row below is
   therefore "record page", no longer a T18c blocker.
5. **Readiness:**
   - The room's slot map is the single source of readiness; Inputs' readiness becomes a view of the same gate.
   - Every disagreement has been ruled (I12b): built in T51, proposed.
6. **Sex:** the Individual takes the study's majority sex with its reason, and a person chooses at 50 %. The
   Population's share of females comes from the demographics; one is never derived from the other silently. This is T50,
   proposed, and UNVERIFIED until the SME confirms (row I7b).
7. **Multiple dose:** the block at the room's send stays, as a stated MAP limitation (T48, proposed). Support for it is
   its own task (T49, proposed) (row I5b).
8. Nothing new goes into the slot catalog, the CPF or the builder until the owner approves it.

**Handling words:**
- **T18b-1 … T18b-4, T18c:** the planned tasks.
- **record page:** stays on Inputs or Delivery after the send, no redirect.
- **T47, T48–T51:** other tasks.
- **drop:** the owner confirms.
- **science:** an SME decision first.

**Order:**
1. T47.
2. T18b-1, T18b-2 and T18b-4, then `/start` → 308 once every Start row passes in the room. T18b-3 waits on the owner's S4 review.
3. T18c: the rows marked T18c pass in the room, then the pre-send addresses of Inputs redirect. Inputs itself stays.

**Open at sign-off:**
- S7b: keep "Fill from the Data room" until the room can retry a failed redraft; drop it then and update T5's message in the same task (owner, 2026-12-09).
- S4: the owner's separate review (T18b-3).

## 1. Data plan (T18a, merged: unchanged)

| # | Feature | Room | Status | Handling |
|---|---|---|---|---|
| D1 | Requirements list, status per item, filters | `?section=needs` (same component) | Present, tested | done |
| D2 | Who provides each item; covered or open | same | Present, tested | done |
| D3 | Link each item to where it is settled | links lead to `/inputs?tab=…` | Present; links follow T18c | T18c: retarget |
| D4 | "No plan yet", linking to Start | same | Present, tested | T18b: the link follows `/start`'s redirect |

## 2. Start

| # | Feature | Room today | Status | Handling |
|---|---|---|---|---|
| S1a | Drug name, files list, link to the library | header, Files | Present | — |
| S1b | Drug identity: PubChem CID, SMILES (Inputs' MW proposal and the halogen count read them) | none | Missing | T18b-2 |
| S2a | Question and context of use, edit | QuestionForm | **Present** (v1 said Partial) | T18b-2 (test only) |
| S2b | Per-field Confirm of drafted brief fields, with the source chip | none | Missing | T18b-2 |
| S2c | Open brief questions: Answer, "Accept as a limitation" | none | Missing | T18b-2 |
| S2d | BCS class | none | Missing | T18b-2 |
| S3a | Applications | `applications` decision | Present | T18b-2 (test only) |
| S3b | Elimination and transport pathways (kind, enzyme or transporter name; "Add it" for those the published model has) | none | Missing | T18b-1 (pathways with the scope) |
| S4a | Model influence and decision consequence ratings; the tier among the admitted tiers; "Why this tier" | none | Missing | T18b-3: the owner reviews S4 separately; UNVERIFIED, ruleset version bump |
| S4b | Suggested vs kept: "Take {suggested}" / "Keep {rating}, and say why" | none | Missing | T18b-3 (as S4a) |
| S4c | Rationale texts `m15.influence`, `m15.consequence` | none | Missing | T18b-3 (as S4a) |
| S4d | Internal target \|prediction error\|, "Use the default (10 %)" | none | Missing | T18b-3 (as S4a) |
| S5a | Product gates: modality, PBPK model, site of action | none | Missing | T18b-1 |
| S5b | Formulation types, "None: intravenous only" | none | Missing | T18b-1 |
| S5c | Brief scenarios: route, food state, dose (mg) per route; "Add a route" | dose basis only | Missing | T18b-1 |
| S5d | Nonlinearity yes / no / not stated | none | Missing | T18b-1 |
| S5e | Enterohepatic recycling yes / no / not stated | none | Missing (no v1 row) | T18b-1 |
| S5f | Products (name, role) | QuestionForm products | Present | T18b-1 (test only) |
| S6 | Intake status (agent off, last run failed) | run banner | Partial | T18b-2 |
| S7a | Read the proposal again | none | Missing | T18b-2 |
| S7b | Fill from the Data room | the question's Confirm drafts the brief | Not a separate feature after the redirect | keep until the room can retry a failed redraft; then drop it and update T5's message in the same task (owner, 2026-12-09) |
| S8 | Confirm all N drafts | none | Missing; moves with S2b, S4, S5 | T18b-2 |
| S9 | Room advice | the overview's "Apply / Use the room's / Keep Start's" | dropped (signed) | dropped (signed v1) |
| S10 | Step state; Continue to Inputs | step bar | Present; the link follows T18c | T18c: retarget the link |
| S11 | Question source peek | SourceDrawer | Present | T18b-2 (test only) |
| S12 | Send to the model reachable from the Overview | in the scenarios section | Missing on the Overview | T18b-2 |
| S13 | A zip on the start form marked as the proposal | the form says a zip is never the proposal | Missing | T18b-4 |

## 3. Inputs

| # | Feature | Room today | Status | Handling |
|---|---|---|---|---|
| I1a | To do list, status filter, "only what needs me" | Needs you list | Partial | T18c (pre-send: redirect) |
| I1b | Keep one of conflicting values (reason kept) | Pick one, pre-send rows only | Partial | record page (Inputs, option b) |
| I1c | Correct a value: refile its target, choose the enzyme (fm per enzyme) | none | Missing | record page (Inputs, option b); room review of family slots: the later option (a) plan, **science** |
| I1d | Accept / Reject a value with its value in PK-Sim's unit | slot review for single-id slots, candidates only | Partial | record page (Inputs, option b) |
| I1e | Missing values in a batch with source, DOI, file and page citation | Enter against a data request only | Partial | record page (Inputs, option b) |
| I2a | Compound values with kept source, peek, sources list, exclude a source | substance values (read), slot review | Partial | record page (Inputs, option b) |
| I2b | **pKa type** (acidic / basic) and the neutral statement | none (family, "settled on Inputs") | Missing | record page (Inputs, option b); in the room: the later option (a) plan, **science** (family slots) |
| I2c | **Elimination pathways**: file a value under a pathway; process kinetics (CLspec, Vmax, Km, kcat, transporter, binding, DDI) | `elimination` decision (derive vs Inputs) | Missing after the send | record page (Inputs, option b); in the room: the later option (a) plan, **science** (family slots) |
| I2d | The PK-Sim process carrying a parameter | none | Missing | record page (Inputs, option b) |
| I2e | Dose fractions of a model system (salt × enantiomer) | none | Missing | record page (Inputs, option b) |
| I3a | Release model: "Use this profile as the release", "Confirm the Weibull fit" | `release:<product>` (which profile); `release-model` hidden in the grouped room | **Partial** (v1 said Present) | record page (Inputs, option b): the release-model confirmation stays on Inputs after the send |
| I3b | Particle dissolution: hold, radius, layer thickness, source | none | Missing | record page (Inputs, option b) |
| I3c | Brief products: name, role, dosage form, strength, release; add, remove | QuestionForm name and role | Partial | T18b-1 (brief products belong with "What is modelled") |
| I3d | The formulation a solid study used | none | Missing | record page (Inputs, option b) |
| I4 | Dissolution profiles and notes | Dissolution (T13, T22) | Present | T18c (test only) |
| I5a | **Dose after the send**, including the unit mg or mg/kg | InputDose row before the send only | Missing after the send | record page (Inputs, option b); writing the study record from the room: T46 (held) |
| I5b | **Multiple-dose regimen**: number of doses, interval | the send blocks MD studies | Missing | decided: the block at the send stays, stated as a MAP limitation (T48, proposed); MD support T49 (proposed); Inputs keeps the regimen fields (record page) |
| I5c | Leave a study out / include it again | none | Missing | record page (Inputs, option b) |
| I5d | Leave a dataset out / use it again; approve a digitized overlay | none | Missing | record page (Inputs, option b) |
| I5e | Typed table; digitizer; client-data template | none | Missing | record page (Inputs, option b) |
| I5f | Delivery facts: enter, correct (with unit), accept as is, keep one, same study | none | Missing | record page (Delivery, option b) |
| I5g | **Part 11 "Confirm and sign"** a delivery subject; the spot check | none | Missing | record page (Delivery, option b) |
| I6a | Observed mean curves | Observed (T12) | Present | T18c (test only) |
| I6b | Reading tray, "Read it for data", SheetReader | none | Missing | record page (Delivery, option b) |
| I7a | Brief populations: kind, age range, sex, ethnicity, impairment, genotype, species | none | Missing | T18c (pre-send: the brief populations, with the question) |
| I7b | Per-study individual: population database, sex, age and range, weight, height; healthy-adult default | individual slots (decision only); `population` and `sex` decisions hidden | Missing | record page (Inputs, option b); sex: decided, the Individual takes the majority sex with its reason, the share goes to population runs (T50, proposed; UNVERIFIED for the SME) |
| I7c | Confirm the room's population, sex and meal proposals | hidden (`on_inputs`) | Missing | record page (Inputs, option b): confirmed on Inputs after the send |
| I8 | Settings: show the settings and the solver per study; add a `sim.*` value | slots display only | Missing (v1 named controls that do not exist) | T18c |
| I9a | Client files by area, tag a file, classify a sheet, AI triage and reading | the room's own uploads | Different store | record page (Delivery, option b) |
| I9c | Reading a client's files with no AI model: Inputs' Delivery reads by code (67 values on project e); the room reads 0 of 7 inputs from the same files (audit §9.1.4) | none without a model | Missing | record page (Delivery, option b): the only path that reads files with no AI model |
| I9b | Table layouts: review, approve, reject, correct; unread tables; set aside / restore; link values elsewhere | none | Missing | record page (Delivery, option b) |
| I10a | Data requests | room requests (status, copy, print; no wording editor) | Partial | T18c (the wording editor) |
| I10b | Request workbook (.xlsx); requirement disposition (ask the client, literature, not needed) | none | Missing | record page (Inputs, option b) |
| I10c | Search the sources and the literature (A2); find observed data (A3) | none | Missing | record page (Inputs, option b) |
| I10d | Take a published OSP model's values; value reuse from another project | none | Missing | record page (Inputs, option b) |
| I10e | Propose the MW from PubChem | none | Missing | record page (Inputs, option b) |
| I11a | **D-15 masking**: values, reasons, sheets, figures, pages withheld | none: the room's API never calls the blinding rules | **Missing** (v1 said Unknown); the room serves a blinded report's pages today (audit §9.2.10) | **T47 (running, first)** |
| I11b | "Reveal for this check" (audited); "Change the purpose…" (by role) | none | Missing | record page (Inputs, option b): reveal and purpose change stay on Inputs (T47 out of scope) |
| I12a | Status strip | slot states, section dots | Partial | T18c |
| I12b | The room's slot states agree with Inputs' readiness: on an Inputs-built project the room shows dose, route, infusion time, formulation and elimination "empty, required" while Inputs is ready (audit §9.1.1) | the slot map reads only the CPF and room candidates | **Wrong** | decided: the slot map is the single source of readiness; rulings on every disagreement recorded (2026-12-09); built in T51 (proposed) |
| I12c | Before the send, the slot map says "empty" for values the room's own sections show (audit §9.1.2) | — | Wrong | T51 (proposed): the map reads the study records per arm |
| I13 | Start-not-done banner | — | dropped (signed) | dropped (signed v1) |

## 4. T18c: decided

Option (b), owner, 2026-12-09:
- Inputs stays the record page after the send, the Delivery path included.
- Only the rows marked **T18c** move to the room, then their addresses redirect.
- The room as the after-send editor (option a) is its own plan later. It would take the rows marked "record page", the
  family slots (pKa type, elimination pathways) among them, which are **science** first.

## Sign-off

**Signed:** Ayush, owner, 2026-12-09. S7b answered above. S4 (T18b-3) waits for the owner's separate review.
