# T18 parity list, v2: proposed, needs owner sign-off

**Status: proposed, needs owner sign-off.** It does not replace the signed `T18-parity.md` until the owner signs it.
Source: the audit `docs/tasks/T18-parity-audit.md` (T18-AUDIT, 2026-12-09), which gives the evidence for each row.
Base `origin/main` `be8b883`.

**What changed from v1:**
- Rows that hid several features are split.
- The three wrong statuses are corrected: S2, I3 and I11.
- I8 is rewritten to what the old page does.
- 33 features with no row are added.
- Each row names its handling: **T18b**, **T18c**, **new** (a proposed task), **record page** (the old page stays the editor; no redirect), **drop** (needs the owner's yes), **science** (an owner or SME decision first).

**Proposed order:**
1. Decide the T18c question first (§4).
2. Redirect `/start` once every T18b row passes.
3. Redirect `/inputs` only for the parts the room fully covers.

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
| S1b | Drug identity: PubChem CID, SMILES (Inputs' MW proposal and the halogen count read them) | none | Missing | T18b |
| S2a | Question and context of use, edit | QuestionForm | **Present** (v1 said Partial) | test only |
| S2b | Per-field Confirm of drafted brief fields, with the source chip | none | Missing | T18b |
| S2c | Open brief questions: Answer, "Accept as a limitation" | none | Missing | T18b |
| S2d | BCS class | none | Missing | T18b |
| S3a | Applications | `applications` decision | Present | test only |
| S3b | Elimination and transport pathways (kind, enzyme or transporter name; "Add it" for those the published model has) | none | Missing | T18b |
| S4a | Model influence and decision consequence ratings; the tier among the admitted tiers; "Why this tier" | none | Missing | T18b; **owner approval** (M15, locked, UNVERIFIED, ruleset bump) |
| S4b | Suggested vs kept: "Take {suggested}" / "Keep {rating}, and say why" | none | Missing | T18b; owner approval |
| S4c | Rationale texts `m15.influence`, `m15.consequence` | none | Missing | T18b; owner approval |
| S4d | Internal target \|prediction error\|, "Use the default (10 %)" | none | Missing | T18b; owner approval |
| S5a | Product gates: modality, PBPK model, site of action | none | Missing | T18b |
| S5b | Formulation types, "None: intravenous only" | none | Missing | T18b |
| S5c | Brief scenarios: route, food state, dose (mg) per route; "Add a route" | dose basis only | Missing | T18b |
| S5d | Nonlinearity yes / no / not stated | none | Missing | T18b |
| S5e | Enterohepatic recycling yes / no / not stated | none | Missing (no v1 row) | T18b |
| S5f | Products (name, role) | QuestionForm products | Present | test only |
| S6 | Intake status (agent off, last run failed) | run banner | Partial | T18b |
| S7a | Read the proposal again | none | Missing | T18b |
| S7b | Fill from the Data room | the question's Confirm drafts the brief | Not a separate feature after the redirect | drop (owner) |
| S8 | Confirm all N drafts | none | Missing; moves with S2b, S4, S5 | T18b |
| S9 | Room advice | the overview's "Apply / Use the room's / Keep Start's" | dropped (signed) | — |
| S10 | Step state; Continue to Inputs | step bar | Present; the link follows T18c | T18c: retarget |
| S11 | Question source peek | SourceDrawer | Present | test only |
| S12 | Send to the model reachable from the Overview | in the scenarios section | Missing on the Overview | T18b |
| S13 | A zip on the start form marked as the proposal | the form says a zip is never the proposal | Missing | T18b |

## 3. Inputs

| # | Feature | Room today | Status | Handling |
|---|---|---|---|---|
| I1a | To do list, status filter, "only what needs me" | Needs you list | Partial | T18c |
| I1b | Keep one of conflicting values (reason kept) | Pick one, pre-send rows only | Partial | new (evidence register) |
| I1c | Correct a value: refile its target, choose the enzyme (fm per enzyme) | none | Missing | new; **science** (family slots) |
| I1d | Accept / Reject a value with its value in PK-Sim's unit | slot review for single-id slots, candidates only | Partial | new (evidence register) |
| I1e | Missing values in a batch with source, DOI, file and page citation | Enter against a data request only | Partial | new (evidence register) |
| I2a | Compound values with kept source, peek, sources list, exclude a source | substance values (read), slot review | Partial | new (evidence register) |
| I2b | **pKa type** (acidic / basic) and the neutral statement | none (family, "settled on Inputs") | Missing | new; **science**: blocker |
| I2c | **Elimination pathways**: file a value under a pathway; process kinetics (CLspec, Vmax, Km, kcat, transporter, binding, DDI) | `elimination` decision (derive vs Inputs) | Missing after the send | new; **science**: blocker |
| I2d | The PK-Sim process carrying a parameter | none | Missing | new |
| I2e | Dose fractions of a model system (salt × enantiomer) | none | Missing | new |
| I3a | Release model: "Use this profile as the release", "Confirm the Weibull fit" | `release:<product>` (which profile); `release-model` hidden in the grouped room | **Partial** (v1 said Present) | new; revisit the `on_inputs` rule: blocker |
| I3b | Particle dissolution: hold, radius, layer thickness, source | none | Missing | new |
| I3c | Brief products: name, role, dosage form, strength, release; add, remove | QuestionForm name and role | Partial | T18b or T18c |
| I3d | The formulation a solid study used | none | Missing | new |
| I4 | Dissolution profiles and notes | Dissolution (T13, T22) | Present | test only |
| I5a | **Dose after the send**, including the unit mg or mg/kg | InputDose row before the send only | Missing after the send | new (with T46): blocker |
| I5b | **Multiple-dose regimen**: number of doses, interval | the send blocks MD studies | Missing | new; **science** (the MD send rule): blocker |
| I5c | Leave a study out / include it again | none | Missing | new |
| I5d | Leave a dataset out / use it again; approve a digitized overlay | none | Missing | new |
| I5e | Typed table; digitizer; client-data template | none | Missing | new, or record page |
| I5f | Delivery facts: enter, correct (with unit), accept as is, keep one, same study | none | Missing | record page (Delivery) |
| I5g | **Part 11 "Confirm and sign"** a delivery subject; the spot check | none | Missing | record page (Delivery) |
| I6a | Observed mean curves | Observed (T12) | Present | test only |
| I6b | Reading tray, "Read it for data", SheetReader | none | Missing | record page (Delivery) |
| I7a | Brief populations: kind, age range, sex, ethnicity, impairment, genotype, species | none | Missing | T18c |
| I7b | Per-study individual: population database, sex, age and range, weight, height; healthy-adult default | individual slots (decision only); `population` and `sex` decisions hidden | Missing | new (with T46); sex vs ProportionOfFemales: **science**; blocker |
| I7c | Confirm the room's population, sex and meal proposals | hidden (`on_inputs`) | Missing | new: blocker |
| I8 | Settings: show the settings and the solver per study; add a `sim.*` value | slots display only | Missing (v1 named controls that do not exist) | T18c |
| I9a | Client files by area, tag a file, classify a sheet, AI triage and reading | the room's own uploads | Different store | record page, or a design decision |
| I9c | Reading a client's files with no AI model: Inputs' Delivery reads by code (67 values on project e); the room reads 0 of 7 inputs from the same files (audit §9.1.4) | none without a model | Missing | record page (Delivery), or new |
| I9b | Table layouts: review, approve, reject, correct; unread tables; set aside / restore; link values elsewhere | none | Missing | record page (Delivery) |
| I10a | Data requests | room requests (status, copy, print; no wording editor) | Partial | T18c (the wording editor) |
| I10b | Request workbook (.xlsx); requirement disposition (ask the client, literature, not needed) | none | Missing | new |
| I10c | Search the sources and the literature (A2); find observed data (A3) | none | Missing | new |
| I10d | Take a published OSP model's values; value reuse from another project | none | Missing | new |
| I10e | Propose the MW from PubChem | none | Missing | new |
| I11a | **D-15 masking**: values, reasons, sheets, figures, pages withheld | none: the room's API never calls the blinding rules | **Missing** (v1 said Unknown); the room serves a blinded report's pages today (audit §9.2.10) | new; **security**; before any `/inputs` redirect, and on its own now |
| I11b | "Reveal for this check" (audited); "Change the purpose…" (by role) | none | Missing | new (with I11a) |
| I12a | Status strip | slot states, section dots | Partial | T18c |
| I12b | The room's slot states agree with Inputs' readiness: on an Inputs-built project the room shows dose, route, infusion time, formulation and elimination "empty, required" while Inputs is ready (audit §9.1.1) | the slot map reads only the CPF and room candidates | **Wrong** | new; which is right is **science** (T11 gate's exceptions) |
| I12c | Before the send, the slot map says "empty" for values the room's own sections show (audit §9.1.2) | — | Wrong | T18c |
| I13 | Start-not-done banner | — | dropped (signed) | — |

## 4. The decision before T18c

The room is a **pre-send** workspace. Inputs edits the CPF, the study records and the evidence **after** the send,
through 45 write endpoints, none of them shared with the room.

- **(a)** The room becomes the after-send editor. That means every "new" row above, about 10 to 14 tasks.
- **(b)** Inputs stays as the record page for after-send edits and the Delivery path, and only its pre-send parts redirect.

The audit recommends (b) now and (a) as its own plan.

## Sign-off

_Owner: sign here, or mark rows to change._
