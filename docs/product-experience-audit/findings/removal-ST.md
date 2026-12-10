# ST — Start surfaces after T18c: removal list (read-only inventory)

Base: worktree `t64-signing-role` (main + one unrelated PR), 2026-12-10. Read: `docs/tasks/T18-parity-v2.md` §2, §4;
`docs/plans/TRACKER.md` "Decisions" (T18b-1..4 done, T18c done 2026-12-10); `docs/plans/2026-11-27-one-way-in.md`.
Paths below: web = `apps/web`, api = `services/api/src/modeler_api`, pm = `packages/project-model/src/modeler_project`.
Nothing in the repo was changed.

## 0. What still renders for `/projects/[projectId]/start`

- `web/next.config.mjs:21` answers **308** `/projects/:projectId/start` → `/projects/:projectId/dataroom?section=question`
  (MUST KEEP, T18c). Next applies `redirects()` before the filesystem routes, for page loads and for client-side
  (RSC) navigations alike; `web/proxy.ts` only handles auth and never rewrites to `/start`. Asserted by
  `web/e2e/dataroom-pre-send.spec.ts:124`.
- So `web/app/projects/[projectId]/start/page.tsx` (mounts `StartScreen`) and `.../start/loading.tsx` **cannot be reached
  at any address**. Everything that only `StartScreen` draws is now invisible, including three rows the parity list keeps
  (see the three gaps below).
- The room's question section (`layout` part `question`, `web/components/dataroom/layout.tsx:228`) draws, in order:
  `QuestionCard` (overview.tsx), `BriefQuestions`, `ModelRisk`, `WhatIsModelled`. The API always builds the layout
  (`pm/dataroom/assemble.py:2327`), so `?section=question` resolves. (A store with no file folder keeps no Data room, per the
  one-way-in plan §5. On such a store, Start now has no page at all. This is an edge case, untested here.)

### Three gaps the 308 opened (items that must stay but no longer show)
1. **S7b "Fill from the Data room" (MUST KEEP)**: the only button is `StartScreen.tsx:123-129`, which can't be reached.
   The room can't retry a failed redraft: its "Read the proposal again" calls `brief:extract`, not `brief:from-dataroom`.
   T5's message still says `Use "Fill from Data room" on Start to retry` (`api/dataroom_api.py:304-305`, shown after
   a send at :541).
2. **S3b elimination and transport pathways**: the only editor is `ShortBrief.tsx:76-160` (`Pathways`), mounted only by
   StartScreen. `WhatIsModelled` has no pathways field. `pm/steps.py:95` still lists `scope.pathways` and
   `scope.pathways_stated` as drafts Start waits on ("confirm the draft, or change it"). In the room these drafts can be
   cleared only by "Confirm all N drafts", and only while at least 2 drafts remain (`BriefQuestions.tsx:75`). Their open
   questions are filtered out too (`ELSEWHERE` regex `^scope\.`, `BriefQuestions.tsx:31`). If pathways is the last draft,
   Start can't be finished from the UI. The parity list had S3b → T18b-1, but T18b-1's brief covered S5a–S5e only.
3. **S6 intake status** ("The intake agent is off…" or "last read did not finish: …"): only in `StartScreen.tsx:193-219`
   (`lib/start.ts:91 intakeStopped`). The parity list had S6 → T18b-2 ("run banner: Partial"), but T18b-2's done row
   lists S1b, S2b–d, S7a, S8 and S12, without S6. The room's run banner (`Intake.tsx`) reports the room's own run, not A1.

## 1. Inventory

Legend: **remove** = duplicate (the other copy is named), dead or unreachable, or dropped by the parity list.
**merge** = fold into the named surface. **keep-reword** = keep, and change the label or link only.

### A. The unreachable Start screen (`/projects/[id]/start`)

| ID | What the user sees | Where (file:line) | Back-end path (method + route; module) | Parity row(s) | Proposed | Reason (one line) | Owner decision? |
|---|---|---|---|---|---|---|---|
| ST-01 | Start page: hero "Step 1 of 4 · Start · {drug}", the lede, and the whole one-screen brief | web/app/projects/[projectId]/start/page.tsx:5-11; web/components/start/StartScreen.tsx:44-176 | GET /projects/{id}/brief (api/brief_api.py:672), GET /projects/{id}/documents (:481) | S1a–S13 | remove (page file + StartScreen), after ST-03, ST-09, ST-05 are rehomed | Dead: the 308 (next.config.mjs:21) runs first. The redirect itself stays | N (the redirect was decided in T18c); e2e/acceptance.spec.ts:80 lists the route and must drop it |
| ST-02 | Loading skeleton "Step 1 of 4 · Start" | web/app/projects/[projectId]/start/loading.tsx:5 | none | — | remove | Dead, behind the 308 | N |
| ST-03 | "Fill from the Data room" button, and its notice ("The Data room drafted N fields…") | web/components/start/StartScreen.tsx:84-96, 123-129 | POST /projects/{id}/brief:from-dataroom (api/brief_api.py:681; pm/brief_from_room.py:433 draft_brief_from_room) | **S7b** | **keep: move** into the room's question section (BriefQuestions header beside "Read the proposal again", shown when `start.room.confirmed_card`) | MUST KEEP (owner 2026-12-09) and invisible since the 308; T5's note sends users to it | **Y** (where it sits; T5's note at api/dataroom_api.py:304 reworded in the same task) |
| ST-04 | T5 note after a send: "Use "Fill from Data room" on Start to retry; do not send again." | api/dataroom_api.py:304-305 (added at :541) | POST /projects/{id}/dataroom/publish (api/dataroom_api.py:490) | S7b | keep-reword | It names a button on a page nobody can reach; point to ST-03's new place | **Y** (with ST-03) |
| ST-05 | Intake status line: agent off on this server / last read did not finish, and why | web/components/start/StartScreen.tsx:193-219; web/lib/start.ts:91 | GET /projects/{id}/brief (`agents`, `runs`) | **S6** | **keep: move** into the room's "The drug and the brief" card | The only copy; parity says T18b-2, which was never built | **Y** (the 308 shipped while it was missing) |
| ST-06 | "Read the proposal again" (Start's copy) and its notice line | web/components/start/StartScreen.tsx:98-102, 130-141 | POST /projects/{id}/brief:extract (api/brief_api.py:695) | S7a | remove | Duplicate of BriefQuestions.tsx:73-84 (`brief-read`, `brief-notice`) | N |
| ST-07 | "The Data room says otherwise (advice; Start is done without it)" list | web/components/start/StartScreen.tsx:180-189 | GET brief `start.room.advice` (api/brief_api.py:667-669; pm/steps.py:151 room_advice) | S9 | remove (the UI now; the API field later, with openapi.json + CHANGELOG) | Dropped (signed v1/v2); D3: one question card | N |
| ST-08 | Block 1 "The drug and the files": drug, PubChem CID, SMILES, "N files: …", "See them in Documents", "Add more files with + Add data" | web/components/start/Blocks.tsx:73-98 | PUT /projects/{id}/brief (api/brief_api.py:727); GET documents | S1a, S1b | remove | Duplicate of BriefQuestions.tsx:71-92 (`brief-drug`) and the room's Files/header (S1a "Present") | N |
| ST-09 | Elimination and transport pathways: each named enzyme, transporter or route with its kind; "Add it" for those the published model has | web/components/start/ShortBrief.tsx:76-160, 222-223 | PUT brief `scope.pathways`, `scope.pathways_stated` | **S3b** | **keep: move** into the room's WhatIsModelled | The only editor; pm/steps.py:95 still waits on its draft (gap 2) | **Y** (parity T18b-1 left it out; room scope frozen after T18c) |
| ST-10 | Block 2 "The question": question, context of use, applications with "+ what each adds" | web/components/start/ShortBrief.tsx:14-25, 214-216 | PUT brief `qoi.*` | S2a, S3a | remove | Duplicate of the room's QuestionCard (PUT dataroom/question → confirm_card_in_brief) and the `applications` decision | N |
| ST-11 | BCS class (Start's copy) | web/components/start/ShortBrief.tsx:217-218 | PUT brief `drug.bcs_class` | S2d | remove | Duplicate of BriefQuestions.tsx:93-94 | N |
| ST-12 | Nonlinearity and enterohepatic recycling (Start's copy) | web/components/start/ShortBrief.tsx:224-227 | PUT brief `scope.nonlinearity`, `scope.ehc` | S5d, S5e | remove the Start mount (keep `Stated`) | Duplicate of WhatIsModelled.tsx:48-55 (same component) | N |
| ST-13 | Model risk block on Start (ratings, tier, why, suggested vs kept, rationales, internal target) | web/components/start/StartScreen.tsx:147 | PUT brief `m15.*`, `acceptance.*` | S4a–S4d | remove the Start mount only; RiskPicker.tsx unchanged byte for byte | Duplicate of ModelRisk.tsx:54 (same component). S4 content kept exactly | N |
| ST-14 | Scope gates on Start (modality, PBPK model, site of action, formulation types, scenarios) | web/components/start/StartScreen.tsx:148 | PUT brief `drug.modality`, `scope.*`, `scenarios[]` | S5a–S5c | remove the Start mount (keep ScopeGates.tsx) | Duplicate of WhatIsModelled.tsx:47 | N |
| ST-15 | "N things still need you, marked in red above" with "Confirm all N drafts as shown" | web/components/start/StartScreen.tsx:149-158 | PUT brief (CONFIRMED / NOT_APPLICABLE) | S8 | remove | Duplicate of BriefQuestions.tsx:57-63, 75-79 (`brief-confirm-all`) | N |
| ST-16 | "Continue to Inputs" (disabled, or a link) and "Start is done: …" | web/components/start/StartScreen.tsx:159-165 | none | S10 | remove | Dead. S10's link follows T18c through the step bar and StatusStrip | N |
| ST-17 | Source page peek over Start (SourcePeek) | web/components/start/StartScreen.tsx:168-172 | GET document pages (brief_api) | S11 | remove | Dead. The room has SourceDrawer | N |

### B. The room's question section (`/dataroom?section=question`, where `/start` lands)

| ID | What the user sees | Where (file:line) | Back-end path | Parity row(s) | Proposed | Reason | Owner decision? |
|---|---|---|---|---|---|---|---|
| ST-18 | Question card: question, regulator, approach, context of use (typed); Confirm, Edit, "Confirmed" | web/components/dataroom/overview.tsx:22-160; rendered at layout.tsx:228 **and** on the room Overview overview.tsx:329, 333 | PUT /projects/{id}/dataroom/question (api/dataroom_api.py:274; then `_draft_brief` + `confirm_card_in_brief`) | S2a, S3a | keep (the room shows the same card twice, on Overview and in Question; the owner may keep one) | The one question card (D3) | N |
| ST-19 | "The drug and the brief": Read the proposal again, Confirm all N drafts, Drug, PubChem CID, SMILES, BCS class, open questions on other fields (Answer / Accept as a limitation) | web/components/dataroom/BriefQuestions.tsx:71-101 | GET/PUT brief (api/brief_api.py:672, 727); POST brief:extract (:695); POST brief/questions/{qid} (:773) | S1b, S2b, S2c, S2d, S7a, S8 | keep | Signed rows, tested (dataroom-brief-questions.spec.ts) | N |
| ST-20 | "The populations the proposal names" (kind, age range, sex, ethnicity, impairment, genotype, species) | web/components/dataroom/BriefQuestions.tsx:103-106 (BriefList) | PUT brief groups `populations` | I7a | keep | T18c row; same list as Inputs' Individuals (record page) | N |
| ST-21 | Model risk (ICH M15): the RiskPicker, plus "Open questions on the model risk" | web/components/dataroom/ModelRisk.tsx:53-63 | PUT brief; POST brief/questions | S4a–S4d | keep **exactly** | MUST KEEP S4 as is (UNVERIFIED, no ruleset change) | N |
| ST-22 | What is modelled: scope gates and scenarios; "Disposition the model must carry" (nonlinearity, EHC) | web/components/dataroom/WhatIsModelled.tsx:46-55 | PUT brief | S5a–S5f | keep (this is where ST-09's pathways go) | Signed rows, tested (dataroom-what-modelled.spec.ts) | N |
| ST-23 | A citation as a plain text line ("source: "quote"") under each of the three brief cards | BriefQuestions.tsx:107; ModelRisk.tsx:62; WhatIsModelled.tsx:57 | none | S11 | merge into the room's SourceDrawer (the page peek) | Three ad-hoc copies of what SourceDrawer does for room values | N |

### C. Entry points that start a project or add files

| ID | What the user sees | Where (file:line) | Back-end path | Parity row(s) | Proposed | Reason | Owner decision? |
|---|---|---|---|---|---|---|---|
| ST-24 | Sidebar "+ Start from proposal" | web/components/shell/SideNav.tsx:58-60 → /projects/start | POST /api/v1/projects:initiate (api/brief_api.py:291) | S13 | keep | The product's one primary action: the one way to start a project | N |
| ST-25 | Home "Create project" | web/components/portfolio/Home.tsx:46 → /projects/start | same | S13 | keep-reword ("Start from proposal") | Same page under a third name | N |
| ST-26 | Projects page "Create project"; empty table "Create one" | web/app/projects/page.tsx:13; web/components/projects/ProjectsTable.tsx:95 | same | S13 | keep-reword | Same page, same naming problem | N |
| ST-27 | Not-found page "Start from a proposal" | web/app/not-found.tsx:13 | same | — | keep | A link only | N |
| ST-28 | The "Start a project" page: drug, project name, context, one drop zone with a "Proposal" mark per file (a zip can be marked), "Start the project", where you land | web/app/projects/start/page.tsx:53-101; web/components/start/DropFiles.tsx:16-54 | POST projects:initiate with `dataroom=true`: files marked Proposal go to the brief (A1); `client_files` go to the room's uploads and its run starts | S13, S1a | keep (keep-reword: "Start a project" / "Start the project" / "Start from proposal": one name) | The one way in at project start (one-way-in step 1) | N |
| ST-29 | Data room drop zone "Drop the client's delivery here" / "Add more files", and Run | web/components/dataroom/Intake.tsx:132-139, 165-179 | POST /projects/{id}/dataroom/uploads (api/dataroom_api.py:157); POST dataroom/run (:240) | one-way-in D1/D2 | keep | **The** one way in for client files | N |
| ST-30 | Sidebar "+ Add data" card: files tagged as client data ("read on Inputs") or as a document (annex, paper, context, proposal, other) | web/components/shell/SideNav.tsx:165-168, 186; web/components/library/AddData.tsx:76-234 | client data → POST /projects/{id}/client-data (api/client_api.py:284, the earlier reader); documents → POST /projects/{id}/documents (api/brief_api.py:437) | I9a; (documents: S1a) | **merge**: send client files to ST-29; keep the document roles | Duplicate of ST-29 for client files. It brings back upload tags (D2 removed them). On the Data room page it preselects "Start" but files go to Inputs' reader. The first file also switches off Inputs' pre-send redirect (inputs/page.tsx:31) | **Y** (one-way-in step 5: retiring the earlier reader needs the owner's word) |
| ST-31 | Documents page "Add documents" (the same Add data card) | web/components/library/AddDocuments.tsx:16 | same as ST-30 | I9a | merge (same decision as ST-30) | Same component as ST-30 | Y (with ST-30) |
| ST-32 | Inputs head "Add data" → "Clinical and bioanalytical files…", "Formulation and dissolution files…", "In vitro and physico-chemistry files…" | web/components/inputs/AddDataMenu.tsx:45-53, 71-75 (TabFiles.addClientFiles → :55) | POST /projects/{id}/client-data (api/client_api.py:284) | I9a, I9c | keep as the record page after the send; before the send it duplicates ST-29 | Parity option (b): Delivery stays; the only reader that needs no AI model (I9c) | **Y** (pre-send duplicate under the one-way-in rule) |
| ST-33 | Inputs "Add data" → Download the client-data template, Digitize a figure, Type a table in, Find observed data · AI, Values from elsewhere | web/components/inputs/AddDataMenu.tsx:54-69 | template / evidence routes (Inputs) | I5e, I10c, I10d | keep-reword (the menu shares its "Add data" name with ST-30, which is something else) | Record-page tools, not file intake | N |
| ST-34 | Run page "Observed studies" panel "Add data", and "No observed data yet. Use Add data…" | web/app/projects/[projectId]/campaigns/page.tsx:87, 114 → /inputs?tab=studies (never redirected) | (lands on Inputs; uploads go to POST client-data) | I6a, I9a | merge: before the send, point to ST-29; after it, reword "Open Clinical studies" | A third "Add data" that is really a link into Inputs' earlier reader | **Y** |

### D. Start's blocker list and links to Start (where each lands after the 308)

| ID | What the user sees | Where (file:line) | Back-end path | Parity row(s) | Proposed | Reason | Owner decision? |
|---|---|---|---|---|---|---|---|
| ST-35 | Sidebar step "1 · Start" (state icon; tooltip with the reasons) → lands on the room's question section under a hero that reads "Step 2 of 4 · Inputs" | web/components/shell/SideNav.tsx:89, 123-124, 139; web/lib/pipeline.ts:26-27; web/app/projects/[projectId]/dataroom/page.tsx:16 | GET /projects/{id}/steps (api/project_api.py:60) | S10 | keep-reword: the hero eyebrow, and highlight "1 · Start" on `?section=question` (`stepAt`, SideNav.tsx:96-100, maps /dataroom to inputs) | Start is now a room section, but the page says step 2 and marks no step current | N |
| ST-36 | Locked later steps "after Start" with tooltip "Finish Start first: {raw reasons}" | web/components/shell/SideNav.tsx:130-135 | GET steps | S10 | keep-reword (pass the reasons through `stepReason`/`plain`, as line 123 does) | Raw reasons can show internal codes | N |
| ST-37 | StepBlocked on Review & sign and Run: "Start is not finished. N things still need you there:" list + "Go to Start" → room question section | web/components/kit/StepBlocked.tsx:38-69; mounted web/components/plan/PlanCanvas.tsx:274, web/app/projects/[projectId]/campaigns/page.tsx:61 | GET steps | S10 | keep-reword ("Go to Start" lands in the Data room: say "Go to the question") | Start's blocker list, still useful | N |
| ST-38 | StepWaiting "Waiting on you: …" under Review & sign, Run, Data room, Inputs | web/components/kit/StepWaiting.tsx:34-52; plan/page.tsx:10, campaigns/page.tsx:54, dataroom/page.tsx:19, inputs/page.tsx:48 | GET steps | — | keep; on the Data room, merge with ST-39 | Never shows Start now (no page passes `current="start"`). The room shows it and ST-39: two "waits on you" lines | N |
| ST-39 | Room status strip: Start · Inputs · Review & sign · Run chips, plus "{Step} waits on you: {reasons}" (often Start's list) | web/components/dataroom/PreSend.tsx:79-100 (DataRoom.tsx:191) | GET steps | I12a | keep (absorb ST-38's line on this page); keep-reword "Inputs" vs "Data" (sidebar and portfolio say "Data") | One step, two names | N |
| ST-40 | Inputs banner "Start is not finished (N left): … Nothing is sent to the model until it is. Finish Start." → room question section | web/app/projects/[projectId]/inputs/page.tsx:49-55 | GET steps | I13 (dropped for the room only) | keep | Inputs is the record page (option b); D4's statement | N |
| ST-41 | Project Overview "Steps" table: "1 · Start", state, "What it waits on" (first reason), "Confirm the brief" / "View"; later rows "after Start" | web/app/projects/[projectId]/page.tsx:69-77 | GET steps | S10 | keep | Lands on the room's question section | N |
| ST-42 | Project Overview primary button (e.g. "Confirm the brief") | web/app/projects/[projectId]/page.tsx:56 | GET steps | S10 | keep | Same target | N |
| ST-43 | Overview "Questions of interest" → "Edit on Start", and "No question of interest yet: it is set on Start." | web/app/projects/[projectId]/page.tsx:85-86 (hard-coded `${base}/start`) | GET /projects/{id} | S10 | keep-reword: use `STEP_ROUTES.start` (no 308 hop), say "Edit the question" | The only link in the app that still goes through the redirect | N |
| ST-44 | Your work / Home / Overview "Waiting on you": "To confirm · Confirm the brief · Start" | web/lib/portfolio.ts:66-77 (web/app/work/page.tsx:10; Overview :134); project links web/lib/portfolio.ts:44 | GET steps | S10 | keep | Lands on the room's question section | N |
| ST-45 | Room Data plan empty: "No data plan yet: it is derived from the brief once Start is confirmed. Go to Start." | web/components/dataroom/DataNeeds.tsx:33-37 | GET requirements | D4 | keep-reword ("Confirm the question"; the link goes from the room to the room) | Names a page that no longer exists | N |
| ST-46 | Documents table "Uses": `<code>drug.pubchem_cid</code> = …` linking to Start / Inputs; "Relates to: Start" | web/components/library/LibraryTable.tsx:63-64, 81 | GET /projects/{id}/library (api/brief_api.py:491) | S1a | keep-reword (internal field codes shown as labels) | Internal codes in labels | N |
| ST-47 | Add data card note "“Read the proposal again” on Start reads it into the brief"; "relates to" preselected as Start on the Data room | web/components/library/AddData.tsx:72-75, 130 | — | S7a | keep-reword (the button lives in the room's question section; drop the dead "/start" key) | Names an unreachable page | N |

## 2. Dead files and dead code (grep evidence)

| Item | Evidence |
|---|---|
| `web/components/start/FilePicker.tsx` (whole file: `FilePicker`, `TagFields`, `picked`, `ACCEPT`, `Picked`) | `grep -rn FilePicker apps/web --include=*.ts*` → only its own definition (:49) and a CSS comment (app/styles/start.css:88). No import of `TagFields` / `picked` anywhere; its comment says "+ Add data" shares it, but AddData.tsx does not import it |
| `web/components/start/StartScreen.tsx` | its only importer is `app/projects/[projectId]/start/page.tsx:1`, which can't be reached |
| `web/app/projects/[projectId]/start/page.tsx`, `loading.tsx` | unreachable behind next.config.mjs:21 (308); asserted by e2e/dataroom-pre-send.spec.ts:124 |
| `Blocks.DrugAndFiles` | its only importer is StartScreen.tsx:8 |
| `Blocks.Problem` | no importer (`grep "Problem" … from "@/components/start/Blocks"` → none) |
| `ShortBrief.ShortBrief` (with its private `Pathways`, `ApplicationsAdd`, `kindOf`, `names`, `rows`, `pathwayChanges`) | its only importer is StartScreen.tsx:11; `Stated` from the same file **is** used (WhatIsModelled.tsx:11). `Pathways` must be moved, not deleted (ST-09) |
| `lib/start.ts intakeStopped` | used by StartScreen.tsx:16 and e2e/start-intake-words.spec.ts:4 only; becomes live again when ST-05 moves |
| SideNav `stepAt` "/start" branch | SideNav.tsx:98; that path never renders after the 308 |
| AddData `stepOf` "/start" key | AddData.tsx:74 |
| CSS used only by dead code | `.start-top` (StartScreen only), `.start-add-hint` (DrugAndFiles only), `.start-check` (no user), `.start-continue` (StartScreen; also design.css:40, console.css:148), `.pathway-edit`, `.app-adds` (ShortBrief's dead parts; `.pathway-edit` is live again if ST-09 moves) |
| API with no web caller | `POST /projects/{id}/dataroom/import-existing` (api/dataroom_api.py:172; only in lib/api-types.ts). The brief view's `start.room.advice` (api/brief_api.py:667-669) is read only by the dead RoomAdvice |
| Specs that still go through `/start` | e2e/library.spec.ts:25, 104, 144, 176 (`goto(.../start)` then the sidebar; they pass through the 308); e2e/acceptance.spec.ts:80 (route list: must drop `/projects/[projectId]/start` when the page file goes) |

Still live, used by the room (**not** dead): `Blocks.tsx` (`Block`, `Fields`, `HiddenMarks`), `FieldRow.tsx` (`QuestionRow`, `Seg`,
`Source`, `ValueInput`, `NeedsYou`, `FieldRow`), `RiskPicker.tsx`, `ScopeGates.tsx`, `ShortBrief.Stated`, and `DropFiles.tsx`
(used by /projects/start). `Blocks.Fields` is also used by `components/brief/BriefList.tsx`.

## 3. Not user-visible, for the owner

- `POST projects:initiate` without `dataroom=true` still reads client files the earlier way (api/brief_api.py:291). Only
  API callers use that path; the web page always sends `dataroom=true` (one-way-in §5, step 5 not done).
- The room's three brief cards (BriefQuestions, ModelRisk, WhatIsModelled) each run their own polled `GET /brief`, while
  Start ran one. React Query probably shares the key, so this is a check, not a confirmed cost.

## 4. Counts

47 rows (ST-01 … ST-47).
- keep: 18 (ST-03, 05, 09, 18–22, 24, 27, 28, 29, 32, 39–42, 44). Of these, **3 must move back into the room** because the
  308 hid them: ST-03 (S7b), ST-05 (S6), ST-09 (S3b). ST-28 and ST-39 also carry a label note.
- keep-reword: 11 (ST-04, 25, 26, 33, 35, 36, 37, 43, 45, 46, 47).
- merge: 5 (ST-23, 30, 31, 34, and ST-38 into ST-39).
- remove: 13 (ST-01, 02, 06, 07, 08, 10, 11, 12, 13, 14, 15, 16, 17).
- Owner decision needed (Y): 8 (ST-03, 04, 05, 09, 30, 31, 32, 34). ST-01 is N but comes after ST-03, 05 and 09.

**Dead files:** 4 whole files (FilePicker.tsx, StartScreen.tsx, and the `start/` route's page.tsx and loading.tsx). Also 3 dead
exports (DrugAndFiles, Problem, ShortBrief), 2 dead branches, about 5 dead CSS classes, 1 API route with no web caller,
and 1 API field read only by dead code.

## 5. The 10 most consequential remove / merge rows

1. **ST-30: sidebar "+ Add data" client-file upload → merge into the room's drop zone.** It is the second way in that
   one-way-in step 5 left open. It reintroduces tags, feeds Inputs' earlier reader from the Data room page, and its first
   file turns off Inputs' pre-send redirect. (Y)
2. **ST-01: remove the Start page and StartScreen**, but only after ST-03 (S7b), ST-05 (S6) and ST-09 (S3b) are back in
   the room. Deleting first would remove the only code of a must-keep row. (N, with that order)
3. **ST-34: Run page "Add data" → retarget.** Before the send, it sends observed-data uploads to Inputs, not to the room. (Y)
4. **ST-32 and ST-31: Inputs' file uploads and Documents' "Add documents"** are pre-send duplicates of the room's drop
   zone. They stay as the record page after the send (I9a/I9c). (Y)
5. **ST-07: remove Room advice** (S9 dropped), and later the API's `start.room.advice` and `steps.room_advice`, with
   openapi.json and the CHANGELOG. (N)
6. **ST-13 and ST-14: remove Start's mounts of RiskPicker and ScopeGates.** The components stay unchanged (S4 must stay
   as it is). (N)
7. **ST-10: remove Start's question, context and applications block.** The room's one question card (D3) is the record. (N)
8. **ST-15 and ST-06: remove Start's "Confirm all drafts" and "Read the proposal again"**: exact duplicates in BriefQuestions. (N)
9. **ST-38 → ST-39: one "waits on you" line on the Data room**, not StepWaiting and the StatusStrip both. (N)
10. **ST-23: the citation text lines under the room's brief cards → SourceDrawer.** Three hand-made copies of the room's
    page peek. (N)

Keep (not removable): S7b (ST-03, ST-04), S4 exactly (ST-21; RiskPicker unchanged), the redirects (next.config.mjs:19-21;
Inputs' 307 in inputs/page.tsx:24-38), D-15 (the room's question section adds no D-15 surface; `brief:from-dataroom` and
the room's routes stay behind the T47/T61 rules).
