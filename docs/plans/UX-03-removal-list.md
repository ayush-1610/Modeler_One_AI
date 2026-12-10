# UX-03: Removal list for the Data room, Start and Inputs (approved, 2026-12-10)

**Status: approved by the owner (2026-12-10), with the coordinator's corrections below.** Tracked in
`docs/plans/UX_TRACKER.md`.

## Owner's approval and the coordinator's corrections (2026-12-10)
The owner approved the list as proposed, the "Owner" rows included, and asked that the Data room coordinator's review
(`docs/plans/UX-03-coordinator-review.md`, 4074c5dd) be applied. Where a row below and this section differ, this
section wins.

- **G1–G3 and I3c (IN-64) → UX-25** (ID allocated by the coordinator), "Restore Start's hidden signed features in the
  room": the S7b button and the reworded send note; the pathways editor in "What is modelled", with the scope questions
  answerable in the room (G2 blocks T30); the intake-agent status in "The drug and the brief"; the brief's products
  (dosage form, strength, release). It runs first; no ST row is deleted before it merges.
- **IN-05: keep** the "Start is not finished" banner on Inputs (one-way-in D4; `e2e/start-project.spec.ts:43-49`).
- **ST-23: merge into `kit/SourcePeek`**, not SourceDrawer (SourcePeek reads the documents store and already masks D-15).
- **ST-07: remove the UI only**; `steps.room_advice` stays (it feeds S7b's answer).
- **IN-04: keep** Inputs' "Waiting on you" (it also says "inputs changed since last checked" and "not put together yet").
- **DR-04: keep** beside DR-17 (different data); the DR-04 + DR-17 + ST-38 merge is dropped. Their "(slot-first
  decision n)" text is still reworded (§5).
- **DR-16: kept.** Removing the strip's step chips would reverse the signed I12a (delivered by T18c); not reversed
  without a separate, explicit owner decision (parked in the UX tracker).
- **IN-116:** the two confirm paths stay; any later merge keeps the Part 11 "Confirm and sign".
- **§3 owner questions answered by existing Decisions** (coordinator's review): Q1 (UX-25), Q4 (slot map is the single
  source of readiness), Q5 (DR-93/94/96/100 go: slot-first decision 2), Q6 (a `sim.*` test to write, then IN-74–77
  go), Q7 (DR-35 stays, reworded without "Start"), Q9 (To do stays; I3c is UX-25).
- **Not done here (parked):** Q2, the one-way-in step 5 doors (needs the feature check and the owner's word);
  DR-75 and DR-62–65 (science: need the SME).

**Goal (owner, 2026-12-10):** the screen shows only the slot-first design, i.e. what PK-Sim needs. No leftovers of the
old "read everything" model and no duplicates.

**Checked against:**
- `docs/tasks/T18-parity-v2.md` §1–§4, signed: option (b), so every "record page" row stays on Inputs or Delivery after
  the send; S9 and I13 are dropped.
- The tracker's Decisions: the slot map is the single source of readiness (T51); D-15 blinding everywhere; T50 sex; T54
  units; T18c's redirect readings; the Data room scope frozen after T18c, T59 and T63.
- `docs/plans/2026-12-05-slot-first-data-room.md`: decision 2, facts no slot takes are pool only; decision 3, readiness;
  decision 7, sections as building blocks.

**How it was made:**
- Three read-only inventories of everything a user sees, at `main` `7017c912` plus PR #239:
  - Data room: 127 rows (`DR-`);
  - Start surfaces after the 308: 47 rows (`ST-`);
  - Inputs: 122 rows (`IN-`).
  The full tables, with file:line and back-end path for every row, are in
  `docs/product-experience-audit/findings/removal-DR.md`, `removal-ST.md` and `removal-IN.md`.
- The product audit session re-checked the findings that carry the most weight in the code. Rows marked **✓** were
  re-checked there; the rest are the inventories' readings with their code references.
- A local copy (made-up Exampleamide delivery, stub engine) confirmed what renders. Screenshots are in
  `docs/product-experience-audit/screenshots/ux03-*.jpg`. The question section, where `/start` now lands, is
  13,319 px tall with 110 buttons.

**Labels:** plan gap / general bug / science (tracker rule). "Owner" = the owner decides this row.

---

## 0. Before anything is removed: three signed features the `/start` redirect hid (general bugs)

The 308 `/projects/:id/start` → `/dataroom?section=question` (`apps/web/next.config.mjs:20`, T18c) runs before the page
routes, so the Start screen (`start/page.tsx`, `StartScreen.tsx`) is unreachable. Three things the parity list keeps
were drawn only there and are now invisible. ✓ for all three.

| # | Feature (parity row) | Only place it was drawn | Back-end path | What happens now | Proposed | Label |
|---|---|---|---|---|---|---|
| G1 | "Fill from the Data room" (S7b, must keep until the room can retry a failed redraft) | `StartScreen.tsx:123-129` | POST `/projects/{id}/brief:from-dataroom` (`brief_api.py:681`) | No button anywhere. The send's failure note still says `Use "Fill from Data room" on Start to retry` (`dataroom_api.py:304-305`). | Move the button into the room's question section, beside "Read the proposal again"; reword the note (ST-03, ST-04) | general bug; Owner |
| G2 | Elimination and transport pathways (S3b) | `ShortBrief.tsx:76-160` (`Pathways`) | PUT brief `scope.pathways`, `scope.pathways_stated` | `pm/steps.py:95` still makes Start wait on the pathways draft. The room has no editor, hides its open questions (`BriefQuestions.tsx:31`), and clears it only through "Confirm all", shown only while 2 or more drafts remain. If it is the last draft, Start cannot be finished. | Move the editor into "What is modelled" (ST-09) | general bug; Owner |
| G3 | Intake-agent status: agent off / last read did not finish, and why (S6) | `StartScreen.tsx:193-219`, `lib/start.ts:91` | GET `/projects/{id}/brief` (`agents`, `runs`) | Not shown anywhere. The room's run banner reports the room's own run, not the intake agent's. | Move it into the room's "The drug and the brief" card (ST-05) | general bug; Owner |

Also a signed decision not applied: **I13 "Start is not finished (N left)…" (dropped, signed)** still renders on Inputs
(`inputs/page.tsx:49-56`, `data-testid="inputs-start-not-done"`) ✓. Remove it (IN-05). Label: general bug.

**Recommendation:** G1–G3 are fixes to T18c's scope, not cleanup. Do them first, as one task (UX or a T-task, as the
coordinator allocates). Only then delete the Start screen's code (§1, ST-01 etc.).

## 1. Remove

### 1a. Dead code: unreachable for every user (general bug)
| ID | What | Where | Why it is dead | Owner |
|---|---|---|---|---|
| ST-01, ST-02 | Start page and its loading skeleton ("Step 1 of 4 · Start") | `app/projects/[projectId]/start/page.tsx`, `loading.tsx`; `components/start/StartScreen.tsx` | Behind the 308 ✓. Delete **after §0**; `e2e/acceptance.spec.ts:80` lists the route | after G1–G3 |
| ST-16, ST-17 | Start's "Continue to Inputs" and its source peek | `StartScreen.tsx` | Behind the 308; the room has the step bar and SourceDrawer | N |
| — | `components/start/FilePicker.tsx`; `Blocks.DrugAndFiles`, `Blocks.Problem`, `ShortBrief.ShortBrief` (not `Stated`, which the room uses ✓); the `/start` branches in SideNav and AddData; about 5 CSS classes | see `removal-ST.md` §2 (grep evidence) | Imported nowhere, or only by the Start screen | N |
| DR-20, DR-42, DR-43, DR-70 | The room's flat rail, flat "Sections" list, "Needs attention first", "Data requests from this section" | `components/dataroom/*` | The server always builds the grouped layout (`assemble.py:2327`, `build_layout` unconditional ✓), so the no-layout branches never run | N |
| IN-36 | `StudyFix` (number of doses / interval, "Use the …") | `InputsTodo.tsx:288-316` | Both tabs that could show it filter its items out | N (verify with a coverage run first) |
| IN-120 | "Dissolution (n profiles)" panel with "Propose as release model" | `client/ClientFiles.tsx:270-355` | Exported, imported nowhere ✓ (Inputs uses `cards/ProductCard.tsx`'s `Dissolution`) | N |

### 1b. Duplicates: the same data or action on the same screen or step (plan gap)
| ID | What | Where | Back-end path | Duplicate of | Owner |
|---|---|---|---|---|---|
| DR-41 | Overview "Sections" card | `dataroom/overview.tsx` | GET dataroom (layout) | the rail (DR-18), same groups, sections and dots | N |
| DR-38 | Needs you footer "The population, sex, meal template and release model are chosen on Inputs…" | `dataroom/work.tsx` | — | the "Chosen on Inputs" cards (DR-78, DR-82), which carry the link | N |
| DR-16 | Status strip step chips "Start · Inputs · Review & sign · Run" | `dataroom/PreSend.tsx:79-100` | GET `/steps` | the side navigation's steps, same states and reasons (touches I12a) | Owner |
| ST-06, ST-08, ST-10, ST-11, ST-12, ST-13, ST-14, ST-15 | Start's copies of: Read the proposal again; drug, CID, SMILES; the question block; BCS class; nonlinearity / EHC; model risk; scope gates; "Confirm all N" | `StartScreen.tsx`, `Blocks.tsx`, `ShortBrief.tsx` | brief routes | the room's `BriefQuestions`, `QuestionCard`, `ModelRisk`, `WhatIsModelled` (same components, same API). S4 content kept exactly | N |
| ST-07 | "The Data room says otherwise" advice on Start | `StartScreen.tsx` | — | **S9 dropped (signed)** | N |
| IN-05 | "Start is not finished" banner | `inputs/page.tsx:49-56` | GET `/steps` | **I13 dropped (signed)** ✓ | N |
| IN-68 | "The populations the proposal names" on Inputs | `inputs/…` | brief populations | the room's `BriefQuestions.tsx:103` (same component, same API; I7a is T18c, moved) | N |
| IN-74–IN-77 | Inputs' Settings tab: the text, `sim.*` rows with "Add a value", solver per study | `inputs/…` (Settings) | settings routes | the room's `dataroom/PreSend.tsx:27` `SimSettings`, same rows, same API (I8 is T18c, moved) | **Owner**: adding a `sim.*` value in the room is untested |

### 1c. Leftovers of the "read everything" model (plan gap; science where marked)
Slot-first decision 2: facts no slot takes stay in the pool as context for the MAP; they do not need their own screen.
| ID | What | Back-end path | Why | Label | Owner |
|---|---|---|---|---|---|
| DR-100 | Other Delivered Facts ("everything placed nowhere else") | GET dataroom (`view.sections`) | the catch-all of the read-everything model | plan gap | Owner |
| DR-93 | Formulation Differences (Q1/Q2), composition side by side | GET dataroom (`composition`) | Q1/Q2 is pool only (decision 2) | plan gap | Owner |
| DR-94 | Solid-State and Particle Characterization | GET dataroom (`substance`) | CMC is pool only; particle dissolution is entered on Inputs (I3b) | plan gap | Owner |
| DR-96 | Study Conduct and Deviations: "Facts" | GET dataroom (`studies`) | no slot takes conduct facts | plan gap | Owner |
| DR-75 | "Which step may limit absorption" (absorption statements) | GET dataroom (`absorption`) | no slot takes them; MAP context stays in the pool | **science** | Owner |

## 2. Merge (one place stays)
| ID(s) | What | Stays in | Back-end path | Why | Label | Owner |
|---|---|---|---|---|---|---|
| DR-88 (+ DR-89–91 move with it) | Room's "PK-Sim inputs" blocks ("X of Y filled", per-input status) | the slot map | GET dataroom `inputs`; POST enter / pick / withdraw | a second per-input status that disagrees with the readiness source (T51, I12c). **Enter, Pick one (T54 units) and Withdraw move to the slot rows first**; the send stays | plan gap | Owner |
| DR-30 | Headline tile "X of Y inputs found" (also on the report cover) | the slot map's count | GET dataroom `inputs` | counts `room.inputs`, not the slot map ✓ (`overview.tsx:166-170`), a second readiness number against T51 | plan gap | Owner |
| DR-04 + DR-17 + ST-38 | "Waiting on you" banner, the strip's "waits on you" line, StepWaiting under other steps | one line per page | GET `/steps` | same reasons drawn twice on one page; both leak "(slot-first decision 3)" | plan gap | Owner (I12a) |
| IN-04 | Inputs' "Waiting on you" banner | To do's "Model checks" | GET `/steps`, readiness | the same failing checks, twice on one page (`BlindedReason.tsx:54` links its anchor: retarget) | plan gap | Owner |
| DR-62–DR-65, DR-60 | Requirements drafts checklist (literature drafts, "no gate reads them") | the Data plan (D1–D4, signed) | GET dataroom `requirements` | two lists of what the question requires. The drafts also decide which values are promoted into Model Input Data: SME-governed | **science** | Owner |
| DR-72, DR-99 | Substance "Values" and Label/Literature "Values" tables | the slot map's Compound and ADME rows | GET dataroom `substance`, `adme` | the same values in two structures (decision 7) | plan gap | Owner |
| DR-26, DR-61 | Question card drawn on the Overview and again in its section; "What the question is for" | the Question section (Overview keeps the Needs you item) | GET dataroom `question` | drawn twice | plan gap | N |
| DR-27 | The question card's "checklist of N inputs" | the slot map's gaps | GET dataroom `question` | a fourth "what is needed" list | plan gap | Owner |
| DR-97 | "Who is out, and why" | Clinical Study Design's Subject flow | GET dataroom `studies` | same `study.excluded` twice (`science.tsx:312-317`) | plan gap | N |
| DR-40 | "What you will see here" (no file yet) | each section's own "It holds: …" | — | repeats the rail | plan gap | N |
| ST-30, ST-31, ST-34 | Sidebar "+ Add data", Documents' "Add documents", Run page's "Add data" | the room's drop zone (ST-29), the one way in | POST `/client-data`, `/documents` vs POST `/dataroom/uploads` | three more upload doors into the older reader. The sidebar card brings back per-file tags (removed in D2) and its first upload switches off Inputs' pre-send redirect | plan gap | **Owner** (one-way-in step 5) |
| IN-90 → IN-08 | Client files "Files for … Add files" | Inputs' "Add data" menu (feeds the Delivery path, I9c, must keep) | POST `/client-data` | same upload twice on one page | plan gap | Owner |
| IN-85, IN-87 | Studies tab's template / "Type a table in" / "Find observed data with AI" | Inputs' "Add data" menu | evidence routes | same actions twice on one page | plan gap | N |
| IN-26, IN-27 | To do's filter chips; "Go to Review & sign" | the status strip; "Next: Review & sign" | — | same state or action twice | plan gap | N |
| IN-60 | Dissolution card with one profile: "Use this profile as the release" and "Use as release" | one button | same POST | same POST twice | plan gap | N |
| ST-23 | Citation as a plain "source: …" line, three copies | SourceDrawer | — | ad-hoc copies of the drawer | plan gap | N |

## 3. Owner questions (no recommendation can settle them)
1. **G1–G3:** move them now (recommended), and who builds them.
2. **One-way-in step 5:** do the sidebar, Documents and Run "Add data" doors go to the room (ST-30/31/34)? Which Inputs upload stays (IN-08 vs IN-90)?
3. **I12a:** one "waits on you" line per page; the room's step chips go (DR-04/16/17, IN-04).
4. **T51 everywhere:** the room's "PK-Sim inputs" table and its "inputs found" tile give way to the slot map, actions moved first (DR-88, DR-30); Inputs' Model checks read only the slot map (IN-43).
5. **Read-everything leftovers:** DR-93/94/96/100 go (plan gap); DR-75 and the requirements drafts DR-62–65 need the SME (science).
6. **Settings:** Inputs' Settings tab goes once adding a `sim.*` value in the room is tested (IN-74–77).
7. **S9 wording (DR-35):** the Overview's "Apply / Use the room's / Keep Start's" is the only write path for `not_in_brief` / `two_values` (POST `/dataroom/settle`). Keep it, reworded without "Start", or does "S9 dropped" cover it?
8. **Two confirm paths on a delivery (IN-116):** an unsigned "Confirm with the sheet form" beside the Part 11 "Confirm and sign". The code records this as an open owner decision.
9. **To do vs the room's Needs you; Inputs' status strip (I12a);** "Products named in the proposal" (I3c: are form, strength and release in the room yet?); "Example data (test only)" offered in the typed table; a template card that offers nothing; the printed report still in the flat layout (DR-125); not-read table actions shown twice (IN-33/95).

## 4. Must keep: where each stays (confirmed present)
| Item | Where it stays |
|---|---|
| Inputs as the after-send record page, the Delivery path included (the only no-AI reader, I9c) | Inputs, Client files, Delivery |
| Part 11 "Confirm and sign" on a delivery; the spot check (I5g) | Delivery card (see owner question 8) |
| "Reveal for this check" (audited); D-15 masking everywhere | Inputs (reveal); every surface (masking; DR-102, Inputs) |
| Release-model confirmation (I3a) | Inputs, after the send; the room points to it (DR-78) |
| "Fill from the Data room" (S7b) | **nowhere today: G1** |
| Units invariant (T54) | the room's Enter / Pick one (DR-89/90: they move with DR-88, not removed) |
| Sex rule (T50) | the room and Inputs |
| Readiness from the slot map (T51) | the slot map (DR-114/117/118) |
| Redirects (T18c) | `next.config.mjs`; Inputs' 307 while Start is unfinished |
| The signed send (Part 11) | the room (DR-92) |
| S4 model risk, exactly as it is | the room's ModelRisk |

## 5. Keep, reword (internal codes and names on screen)
- "every required slot filled (slot-first decision 3)". Source `pm/inputs.py:562`; shown raw by StepWaiting and the room's strip (DR-04/17).
- "(D-15)", "(D3)", "(R03)", "(R07)", "Draft item `<id>`" (DR-68/86/102/66).
- "Agent A4" (`client/ClientFiles.tsx:132,135,207,213`); "MS-01 split" (`StudiesTab.tsx:115`); "source selection {version}";
  the raw `routes_from` value; "PK-Sim test load" (IN-122).
- One step, two names: "Inputs" and "Data" (ST-39). "Start" in labels for a page that no longer exists: "Start's question"
  (DR-29), "Keep Start's" (DR-35), the sidebar's "1 · Start" and the "Finish Start first" tooltip (ST rows).
- "Create project", "Start from proposal" and "Start a project" are one action: give it one name (ST rows).
- Side-tab accent borders in `inputs.css`, `design.css`, `delivery.css`, `dataroom.css` (design hook): restyle with the
  rest of these pages, not separately.

## 6. Not user-visible (for the coordinator)
- POST `/dataroom/import-existing` (`dataroom_api.py:172`): no caller in `apps/web`.
- Layout parts the server places but the page never draws: `design_values`, and `f2` as its own part.
- DR-87 (simulation plan) may duplicate Review & sign's plan; out of this list's scope.

## 7. Counts
| Area | Rows | Keep (incl. reword, move) | Merge | Remove | Owner |
|---|---:|---:|---:|---:|---:|
| Data room (DR) | 127 | 100 | 15 | 12 | 20 |
| Start (ST) | 47 | 29 | 5 | 13 | 8 |
| Inputs (IN) | 122 | 106 | 8 | 8 | 15 |
| **Total** | **296** | **235** | **28** | **33** | **43** |

Inputs' counts are the inventory's own; its table has rows whose cells contain "|", so a mechanical count differs slightly.
