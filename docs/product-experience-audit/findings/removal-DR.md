# Data room: removal list (read-only inventory), 2026-12-10

Base: worktree `t64-signing-role` (current main + one unrelated PR). Nothing in the repo was changed.
Checked against: `docs/tasks/T18-parity-v2.md` (D1–D4, S1a–S13, I1a–I13), TRACKER "Decisions every task relies on",
`docs/plans/2026-12-05-slot-first-data-room.md` (decisions 1–8).

Paths: `web/` = `apps/web/`; `dr/` = `apps/web/components/dataroom/`; `api/` = `services/api/src/modeler_api/`;
`pm/` = `packages/project-model/src/modeler_project/`. Every HTTP route is under `/api/v1/projects/{project_id}`.

How the page is put together (verified, it matters for several rows):
- The rail and the sections come from `room.layout`, which `pm/dataroom/assemble.py:2327` **always** builds
  (`build_layout`, groups from `pm/dataroom/dataroom_layers.yaml`). So the code paths for a room with no layout are dead:
  the flat rail, the flat "Sections" list, "Needs attention first" and the per-section "Data requests from this section".
- The page adds two groups itself (`dr/DataRoom.tsx:132-146`): "Data plan" (GET /requirements) and "Model inputs by
  building block" (GET /slots, plus "Simulation settings").
- `SectionBody` (`dr/DataRoom.tsx:31-61`) draws the room's 14 old flat sections. The live page uses it only for the
  Overview. **The report uses it for every page** (`dr/Report.tsx:117-125`), so the report shows the old client-first
  sections, not the grouped layout or the slot map.

Legend: Proposed = keep / merge (→ the surface that stays) / remove. "keep-reword" = keep, wording to change (internal
codes or page names that are going away).

| ID | What the user sees | Where (file:line) | Back end (method route; module) | Parity row(s) | Proposed | Reason | Owner decision? |
|---|---|---|---|---|---|---|---|
| **Page frame** | | | | | | | |
| DR-01 | Hero: "Step 2 of 4 · Inputs", "Data room", lede "every value with the file, page and line it came from" | web/app/projects/[projectId]/dataroom/page.tsx:16-17 | none | S10 | keep-reword | Page identity. The lede still describes the read-everything room ("every value"); slot-first shows what PK-Sim needs | N |
| DR-02 | "Export report" button | page.tsx:13,18 | opens /dataroom/report?print=1 (GET /dataroom) | none | keep | Only way to the printable evidence report (see DR-125) | N |
| DR-03 | Loading skeleton "Data room" | dataroom/loading.tsx:5 | none | none | keep | Loading state | N |
| DR-04 | "Waiting on you:" banner under the hero, each reason linked to an Inputs tab | page.tsx:19; web/components/kit/StepWaiting.tsx:35-51 | GET /steps (`pm/steps.py:185` inputs_step, Inputs' READINESS checks) | I12a | merge → DR-17 | Same /steps reasons as the status strip's "Inputs waits on you" line (identical whenever Inputs is the first waiting step). Keep one line, take over this one's per-reason links and point them at room sections (T18c). Leaks the raw check name "every required slot filled (slot-first decision 3)" (`pm/inputs.py:562`; `web/lib/words.ts` CHECKS has no entry, so `stepReason` falls back to the raw text) | Y |
| DR-05 | "Opening the Data room…" | page.tsx:20; dr/DataRoom.tsx:206 | none | none | keep | Loading state | N |
| **Intake and run (dr/Intake.tsx)** | | | | | | | |
| DR-06 | Drop zone: "Drop the client's delivery here" (+ formats), later "Add more files · N uploads so far · M files read"; hidden file picker | Intake.tsx:166-176 | POST /dataroom/uploads; GET /dataroom/uploads (api/dataroom_api.py:152-169) | S1a; one way in (decision) | keep | The room is the one way in for client files | N |
| DR-07 | "Run" / "Run again" / "Running…" | Intake.tsx:177-179 | GET /dataroom/run/estimate; POST /dataroom/run (dataroom_api.py:218,240) | S6 | keep | Verified: "Run again" is enabled whenever there are uploads and no run is going. The server re-reads only new files, so with no new upload and no skipped stage the click does nothing visible. Still needed after an AI model is set up (skipped stages run then). Proposal: disable it, with a reason, when there is no new upload and no skipped stage. Not a removal | N |
| DR-08 | Paid-run dialog: "This run uses a paid model: about $X (…) It pauses at the $Y limit… Start? / Not now" | Intake.tsx:180-192 | GET /dataroom/run/estimate (api/views/dataroom.py:106 RoomRunEstimate) | none | keep | The person agrees to the cost before a paid run | N |
| DR-09 | Intake note ("N files added… Run reads them", or the error) | Intake.tsx:193 | — | none | keep | Feedback | N |
| DR-10 | Run head: "Reading N files" / "The run stopped" / "The run is paused" / "Last run" + one-line summary + "N min so far" | Intake.tsx:78-87, 34-39 | GET /dataroom/run, polled (dataroom_api.py:212) | S6 | keep | Intake status (S6). Checked against DR-11 below | N |
| DR-11 | "Show the steps / Hide the steps" and the stage list (mark, label, "n of m", note) | Intake.tsx:88-90, 105-117 | GET /dataroom/run (agent_jobs RUN_STAGES) | S6 | keep | Verified the known "Last run vs steps" duplicate: the summary repeats the read stage's note and the skipped count, but the steps start folded once a run is done (`useState(run.state !== "done")`). Both show only when a run ends while the page is open (`open` stays true): fold the steps then. Agent ids (A6–A10, `RoomRunStage.agent`) are never drawn: no leak | N |
| DR-12 | "Sections fill in as the files are read. You can leave this page…" | Intake.tsx:91-94 | — | S6 | keep | Run guidance | N |
| DR-13 | Run error line | Intake.tsx:95 | GET /dataroom/run (`error`) | S6 | keep | Failure reason | N |
| DR-14 | Paused block: sentence, provider's words, "Resume now" | Intake.tsx:96-104, 43-57 | POST /dataroom/run:resume (dataroom_api.py:225; dataroom_runs.py:95) | S6 | keep | Paused-run recovery | N |
| **Top of the room** | | | | | | | |
| DR-15 | Room read error banner | dr/DataRoom.tsx:190 | GET /dataroom | none | keep | Error state | N |
| DR-16 | Status strip: step chips "Start · Inputs · Review & sign · Run" with "done / waits on you / running / not started" | dr/PreSend.tsx:85-93 | GET /steps | I12a | remove | Duplicates the side navigation's four steps with the same states and reasons (web/components/shell/SideNav.tsx:104-130, same GET /steps) | Y |
| DR-17 | Status strip line "<Step> waits on you: reasons" | dr/PreSend.tsx:94-97 | GET /steps | I12a | keep (absorbs DR-04) | The status line that stays. Same leak as DR-04 (`plain()` does not strip "(slot-first decision 3)"): reword | Y |
| DR-18 | Rail: Overview, group titles, sections with status dots and "Title: state" tooltips ("Reading" while a run reads) | dr/layout.tsx:39-69 | GET /dataroom (`layout`, pm/dataroom/layout.py:138); GET /slots; GET /requirements | I12a (section dots), S10 | keep | Navigation; the dots are the room's status | N |
| DR-19 | Section dropdown (narrow screens) | dr/layout.tsx:70-80 | same | none | keep | Mobile form of DR-18 | N |
| DR-20 | Flat rail (no grouped layout) | dr/DataRoom.tsx:63-87, 195 | — | none | remove | Dead: `assemble.py:2327` always builds a layout, so `grouped` is always true | N |
| DR-21 | Section title and its one-line finding (Overview: "Where the delivery stands, and what needs you first." etc.) | dr/DataRoom.tsx:176-182, 197-200 | GET /dataroom | none | keep | Each section's headline | N |
| DR-22 | Footer "Data room rules <version>" | dr/DataRoom.tsx:207-209 | GET /dataroom (`rules`) | none | keep | Which rules version read the room (provenance) | N |
| DR-23 | Source drawer: file name, sheet / page / line, path, quote, page image with the value boxed or the numbered lines with the cell marked, "Close" | dr/SourceDrawer.tsx:89-107 | GET /dataroom/files/{sha256}, …/pages/{page}.png, …/parts/{part} (dataroom_api.py:578-627) | S11, I2a | keep | Every value's source, the evidence trail | N |
| DR-24 | Source chips ("file · p. n") on every value | dr/kit.tsx:47-72 | — | I2a | keep | Opens DR-23 | N |
| DR-25 | Status tags and dots (a word as well as a colour) | dr/kit.tsx:21-37 | — | I12a | keep | Accessibility and state | N |
| **Overview (dr/overview.tsx)** | | | | | | | |
| DR-26 | Question card on the Overview (question, For whom, Approach, Context of use, Products compared; "Confirmed" / "Draft: confirm it"; "Confirm", "Edit") | overview.tsx:105-162, called at 329 and 333 | PUT /dataroom/question (dataroom_api.py:274; confirm drafts the brief, `brief_from_room.confirm_card_in_brief`) | S2a, S5f | merge → DR-44 | The same card is drawn again in "Question and Context of Use" (layout.tsx:228), and an unconfirmed question is also Needs you's first item ("Confirm the question" → opens that section). Keep it in the section; at most one read-only line on the Overview | N |
| DR-27 | "Show the checklist of N inputs" (the question card's checklist) | overview.tsx:139-148 (form: 56-67) | GET /dataroom (`question.checklist`, from the question agent) | none | merge → DR-117 / DR-111 | A fourth list of what is needed, beside the slot map's Gaps (readiness, T51), the Data plan (D1) and the Requirements drafts (DR-62). Left over from read-everything. The checklist is audited when the card is confirmed, so the owner decides | Y |
| DR-28 | Question form: "What must the modelling answer?", For whom, Approach, Context of use, Products compared (Add a product / Remove, role), Checklist (Remove), "Save and confirm", "Save as draft", "Cancel" | overview.tsx:22-76 | PUT /dataroom/question | S2a, S5f, I3c (name, role) | keep | The only editor of the room's question card (S2a). The checklist part follows DR-27 | N |
| DR-29 | No card yet: "Start's question, as drafted from the proposal: confirm it here and Start has it too." / "No question card yet…" | overview.tsx:81-103 | GET /brief; PUT /dataroom/question | S2a, D3 (one question card) | keep-reword | Needed. It names Start, which 308s to `?section=question` after T18b | N |
| DR-30 | Headline tiles: "files read", "X of Y inputs found", "data requests open", "decisions waiting" (also on the report cover) | overview.tsx:165-179; dr/Report.tsx:112 | GET /dataroom (`files`, `inputs`, `requests`, `decisions`) | I12a | merge | "Inputs found" counts the old `room.inputs` rows, not the slot map: a second readiness number against T51 (the slot map is the single source). "Decisions waiting" = Needs you's "Decide N" filter (DR-32). "Requests open" = the Data Requests section. Keep "files read", take the inputs count from the slot map (or drop it), drop the decisions tile | Y |
| DR-31 | "Needs you" card ("Each opens where it is done; a brief item is settled here") | overview.tsx:192-217 | GET /dataroom `needs_you` (pm/dataroom/layout.py:197 `needs_you`; brief items added by dataroom_api.py:120 `_with_brief_items`) | I1a | keep | The room's to-do list (T18c, I1a) | N |
| DR-32 | Needs you filter: "All N / Question / Decide / Settle / Check / Apply" | overview.tsx:218-227 | same (`?status=`) | I1a | keep | I1a status filter | N |
| DR-33 | "Only what needs me" | overview.tsx:228-230 | same (`?only=`) | I1a; T18c reading (2) | keep | Owner-accepted reading | N |
| DR-34 | Need item: tag, title, (count), detail, sources, section name + "Open" | overview.tsx:235-265 | same | I1a | keep | Each item opens where it is done | N |
| DR-35 | Brief items: "Start: … / The room: …" with "Apply", "Use the room's", "Keep Start's" | overview.tsx:186, 196-203, 241-256 | POST /dataroom/settle (dataroom_api.py:356; pm/room_decisions.settle) | S9 ("dropped (signed)") | keep | Could not settle against the parity list. S9 drops Start's "Room advice" panel and names these buttons as what the room has. They are the only write path for a decision missing from the brief (`not_in_brief`) or a field where Start and the room differ (`two_values`). Confirm S9 does not mean these; reword "Keep Start's" once /start redirects | Y |
| DR-36 | "Waiting on the client" (open requests, shown when "Only what needs me" is off) | overview.tsx:211, 268-275 | GET /dataroom `requests` | I1a, I10a; T18c reading (2) | keep | Owner-accepted reading (2) | N |
| DR-37 | "and N more, each in its section" | overview.tsx:276 | — | I1a | keep | Truncation note | N |
| DR-38 | Needs you footer: "The population, sex, meal template and release model are chosen on Inputs: Clinical Study Design and In Vitro Release Input show…" | overview.tsx:277-280 | — | I3a, I7c | remove | Says again what the "Chosen on Inputs" cards say (DR-78, DR-82), which also carry the link to Inputs | N |
| DR-39 | "Send to the model" card on the Overview (opens the send's section) | overview.tsx:314-322, 329, 336 | none (navigation) | S12 | keep | Signed parity S12; the send itself stays in one place (DR-92) | N |
| DR-40 | "What you will see here" (no file yet: every group, its meaning, each section's "holds") | overview.tsx:287-310, 329 | GET /dataroom `layout` | none | merge → DR-18 + DR-67 | Repeats the rail's groups and sections. Each empty section already says "It holds: …" (layout.tsx:211). Keep the first sentence as the Overview finding | N |
| DR-41 | "Sections" card at the bottom of the Overview (every group and section with its dot and finding) | overview.tsx:348-367 | — | none | remove | Verified duplicate of the rail (DR-18): same groups, sections and dots. The finding shows in each section's header (DR-21) | N |
| DR-42 | "Needs attention first" (no layout) | overview.tsx:337-347 | — | none | remove | Dead (the layout is always built) | N |
| DR-43 | Flat "Sections" list (no layout) | overview.tsx:368-381 | — | none | remove | Dead (the layout is always built) | N |
| **Question and Context of Use (parts `question`, `requirements`; layout.tsx:228-229)** | | | | | | | |
| DR-44 | Question card in the section (same component as DR-26) | layout.tsx:228 → overview.tsx:105 | PUT /dataroom/question | S2a, S5f, S3a | keep | The one that stays | N |
| DR-45 | "Read the proposal again" / "Reading the proposal…" | dr/BriefQuestions.tsx:73-74 | POST /brief:extract | S7a | keep | Signed S7a | N |
| DR-46 | "Confirm all N drafts as shown" | BriefQuestions.tsx:75-79 | PUT /brief | S8 | keep | Signed S8 | N |
| DR-47 | Brief notice ("The intake agent is reading…", the redraft note) | BriefQuestions.tsx:81-84 | POST /brief:extract | S6, S7a (T5) | keep | Feedback; T5 message | N |
| DR-48 | Drug name | BriefQuestions.tsx:85-90 | GET /brief | S1a | keep | Signed S1a | N |
| DR-49 | PubChem CID and SMILES, each with Confirm and the source chip | BriefQuestions.tsx:91; web/components/start/Blocks.tsx (Fields) | PUT /brief | S1b, S2b | keep | Signed S1b, S2b | N |
| DR-50 | "The drug's disposition, as the proposal or the FDA label states it": BCS class | BriefQuestions.tsx:93-94 | PUT /brief | S2d | keep | Signed S2d | N |
| DR-51 | "Open questions on other brief fields" ("Answer", "Accept as a limitation") | BriefQuestions.tsx:95-100; web/components/start/FieldRow.tsx (QuestionRow) | POST /brief/questions/{question_id} | S2c | keep | Signed S2c | N |
| DR-52 | "The populations the proposal names" (kind, age range, sex, ethnicity, impairment, genotype, species; "Add a population", "Remove it" with a reason) | BriefQuestions.tsx:103-106; web/components/brief/BriefList.tsx:74-99 | PUT /brief (populations) | I7a | keep | T18c, I7a | N |
| DR-53 | Brief source peek line ("source: “quote”"), one under each brief card | BriefQuestions.tsx:107; dr/ModelRisk.tsx:62; dr/WhatIsModelled.tsx:57 | — | S11 | keep | The brief's own citation, not a room chip. Three copies of the same pattern, one per card: one shared line would do (not a removal) | N |
| DR-54 | Model risk (ICH M15): Model influence, Decision consequence, the tier, "Why this tier", suggested vs kept, rationales, "Internal target" + "Use the default", "Save the model risk" | dr/ModelRisk.tsx:54; web/components/start/RiskPicker.tsx:205-263 | PUT /brief | S4a–S4d | keep | The owner's separate S4 review; UNVERIFIED, moved as it is | N |
| DR-55 | "Open questions on the model risk" | ModelRisk.tsx:55-60 | POST /brief/questions/{question_id} | S4 | keep | Same | N |
| DR-56 | What is modelled: "What is built · <modality · model · site>" + "Change", then the gates (Pick, drafted Confirm, source, gate note, needs-you marks) | dr/WhatIsModelled.tsx:47; web/components/start/ScopeGates.tsx:146-197 | PUT /brief | S5a | keep | Signed S5a | N |
| DR-57 | Formulation types + "None: intravenous only" | ScopeGates.tsx:199-216 | PUT /brief | S5b | keep | Signed S5b | N |
| DR-58 | Routes: route, food state, dose per route; "Add a route" | ScopeGates.tsx:217-228, 118-129 | PUT /brief | S5c | keep | Signed S5c | N |
| DR-59 | "Disposition the model must carry": nonlinearity, enterohepatic recycling (yes / no / not stated) | WhatIsModelled.tsx:48-55 | PUT /brief | S5d, S5e | keep | Signed S5d, S5e | N |
| DR-60 | Requirements note: "Requirements: <label>. Drafted from the literature… No data plan, gate or template reads them." | dr/requirements.tsx:89-92 | GET /dataroom (`requirements`, pm/dataroom/drafts.py) | none | merge (with DR-62) | Goes with the list it introduces | Y |
| DR-61 | "What the question is for" (applications as read, "Chosen" / "As read from the question card", "Confirm the applications in Decisions") | requirements.tsx:93-108 | GET /dataroom | S3a | merge → DR-69 (the applications decision card) | The applications decision is placed in this same section (`layout.py` DECISION_SECTION applications → question/question). Its card shows the suggestion and evidence and is where the choice is made | N |
| DR-62 | Requirements checklist: Required / Usually needed / Conditional / Optional, each item's coverage tag ("Found", "Missing", "To ask"…), coverage line, data request code, "Why, and the literature" | requirements.tsx:109-119, 33-64 | GET /dataroom (`room.requirements`) | none (D1 is the Data plan) | merge → DR-111 (Data plan) | Two requirement lists for the same question: this one (literature drafts, "no gate reads them") and the signed Data plan (D1–D4). Readiness is the slot map (T51). The drafts also decide which values are promoted into Model Input Data (`layout.py` `required_from_drafts`), and they are SME-governed drafts | Y |
| DR-63 | "Not needed for this question (N)" / "Context only (N)" folds | requirements.tsx:120-123 | same | none | merge (with DR-62) | Part of DR-62 | Y |
| DR-64 | "What code read about the compound and the question" (Property, Value, How, Basis) | requirements.tsx:124-138 | same | none | merge (with DR-62) | The basis of DR-62's conditions | Y |
| DR-65 | Requirements version line | requirements.tsx:139 | same | none | merge (with DR-62) | Part of DR-62 | Y |
| DR-66 | "Draft item `<id>` · note" in each item's details | requirements.tsx:59 | same | none | keep-reword | Shows an internal draft id (if DR-62 stays) | N |
| **On every section (dr/layout.tsx LayoutBody)** | | | | | | | |
| DR-67 | Empty section: "Nothing yet: drop the client's delivery above…" / "Reading…" / "Nothing in this delivery belongs here yet." + "It holds: …" | layout.tsx:204-214, 262 | GET /dataroom `layout` | none | keep | Each section's empty state | N |
| DR-68 | "Checks" card ("What code found here, and why it matters"; Error / Check / Note tags) | layout.tsx:263; dr/science.tsx:29-46 | GET /dataroom `problems` (placed by layout.py CHECK_SECTION) | none | keep-reword | Shows what code found where it applies. Detector messages leak rule ids "(R03)", "(R07)" (pm/dataroom/detectors.py:79,108,116) | N |
| DR-69 | Decision cards: question, "Suggested" + why + evidence, "Choose the suggestion", "The other N options" / "Choose one" / "Change the choice", radio options (Suggested / Chosen tags), "Choose it because" reasons, "Chosen by … when" | layout.tsx:265-270; dr/work.tsx:42-141 | POST /dataroom/decisions/{decision_id} (dataroom_api.py:319) | S3a, I1b, I3a (which profile), T25 dose basis | keep | The room's decisions. The sex decision stays hidden (on_inputs; T50) | N |
| DR-70 | "Data requests from this section" | dr/DataRoom.tsx:60; work.tsx:296-302 | — | none | remove | Dead: drawn only by `SectionBody` with an area. The page calls it only for the Overview (no area); the report passes `withRequests={false}` | N |
| **Model Input Data** | | | | | | | |
| DR-71 | Test and Reference Products: "Values" table (value, sources; details As written / Rule / Note / Also read) | layout.tsx:230-231; science.tsx:68-82 | GET /dataroom (`products`) | I3c (partial) | keep | Product values; the slot map has no lot or strength rows | N |
| DR-72 | Drug Substance Properties: "Values" table (every substance value) | layout.tsx:233-234 | GET /dataroom (`substance`) | I2a | merge → DR-118 (Compound block) | Same compound values, sources and statuses as the slot map's Compound rows, which are the readiness source (T51). Values no slot needs are pool-only (slot-first decision 2) | Y |
| DR-73 | "Solubility by pH" (log chart, volume for the dose) | science.tsx:138-142 | GET /dataroom (`solubility`) | none | keep | Behind the T26 lower-bound rule (dose number) | N |
| DR-74 | "What it means for the dose" (medium, solubility, volume, dissolved in 250 mL, dose number; "pH … by convention, not stated: confirm it under Decisions") | science.tsx:143-159 | same | none | keep | T26 dose number; the pH-convention decision | N |
| DR-75 | "Which step may limit absorption" (absorption statements, Amidon) | science.tsx:161-174 | GET /dataroom (`absorption`) | none | remove | Sentences quoted from the files; no slot takes them. Context for the MAP stays in the pool (slot-first decision 2) | Y |
| DR-76 | "Dose in both bases" (as written, MW base / salt, as the free base, stated equivalents, molar dose, "Basis chosen by…", rule, its checks) | layout.tsx:115-144, 236 | GET /dataroom (`dose_card`) | none | keep | Owner decision T25 (salt or free base blocks the send); the salt rule | N |
| DR-77 | In Vitro Release Input: dissolution cards per medium (chart, "≥ 85 % in 15 min", "Levels off at", profile checks, sink index, client's mean row, f2) | layout.tsx:237; science.tsx:190-263 | GET /dataroom (`dissolution`, `f2`) | I4 | keep | Signed I4; the release slot | N |
| DR-78 | "Chosen on Inputs" (release model as proposed or chosen, why, sources, "Open Inputs") | layout.tsx:177-201, 246 (release) | link /inputs?tab=formulations | I3a | keep | MUST KEEP: the release-model confirmation stays on Inputs; this card points to it | N |
| DR-79 | Clinical Study Design: study card (design facts, "Show all N facts", demographics, arms with role and "tied by code") | layout.tsx:238; science.tsx:322-348 | GET /dataroom (`studies`) | I7b (partial) | keep | Study design behind the Administration and Individual slots | N |
| DR-80 | "Subject flow" bars and "Who is out, and why" | science.tsx:297-320, 350-352 | same | none | keep | Analysis sets for the observed data; keeps the exclusions (see DR-97) | N |
| DR-81 | "Exclusion flags" ("Flagged, never deleted…") | science.tsx:353-354 | same | none | keep | Decision 5: individuals kept | N |
| DR-82 | "Chosen on Inputs" (population, sex, meal template, "Open Inputs") | layout.tsx:177-201, 246 (design) | link /inputs?tab=individuals | I7b, I7c; T50 | keep | Record page (option b); sex rule T50 | N |
| DR-83 | Observed PK: mean profiles chart ("Arithmetic ± SD / Geometric", "Linear / Log", meal marks, LLOQ note) | layout.tsx:239; science.tsx:366-410 | GET /dataroom (`studies.profiles`) | I6a | keep | Observed data slot | N |
| DR-84 | "The client's own mean profiles" | science.tsx:450-477 | same | I6a | keep | Observed data metadata (decision 6) | N |
| DR-85 | "Exposure, ours beside the client's" (NCA table, method note, tiers) | science.tsx:412-448 | same | I6a | keep | Checks the NCA reproduction; feeds Needs you (NCA_DIFFERS) | N |
| DR-86 | "Bioequivalence, computed by code" (+ "confirm it against the CRO's statement (D3)") | layout.tsx:89-110, 240 | GET /dataroom (`studies.be`) | none | keep-reword | The observed BE outcome. The "(D3)" reference leaks | N |
| DR-87 | Simulation Scenarios: "What each simulation is compared with" + "signed with the Modeling Analysis Plan" | layout.tsx:241; work.tsx:337-353 | GET /dataroom (`plan`) | none | keep | Preview of the MAP's simulation plan | N |
| DR-88 | "PK-Sim inputs" blocks ("X of Y filled", "Fold / Show", PK-Sim name / Value / Status / Source, per-study rows, "Follows a decision in Decisions") | layout.tsx:242; work.tsx:486-532, 363-425 | GET /dataroom (`inputs`, assembled in pm/dataroom/assemble.py) | I1d, I12a, I12c | merge → DR-118 (slot map) | Verified duplicate: both list every PK-Sim input by building block with value, status and source. This one carries a second status per input (the audit's I12c disagreements); the slot map is the single source of readiness (T51). Move its actions (DR-89 to DR-91) to the slot rows; keep it until they move | Y |
| DR-89 | "Enter" on an input row (Value, Unit, "Where it comes from", "Enter / Cancel"; also for conflicts and unitless values) | work.tsx:145-171, 377-389, 403-405 | POST /dataroom/entered (dataroom_api.py:386) | I1e; T54 | keep (moves with DR-88) | MUST KEEP the units invariant (T54): a unitless value is entered with its unit before the send | N |
| DR-90 | "Pick one": values side by side, "Why this one", "Use this value" | work.tsx:175-210, 393-395, 406-408 | POST /dataroom/entered | I1b; T27, T54 | keep (moves with DR-88) | MUST KEEP T54 (the pick keeps the unit) | N |
| DR-91 | "Withdraw" + "Withdraw it because" | work.tsx:390-392, 409-421 | POST /dataroom/entered/withdraw (dataroom_api.py:406) | I1d | keep (moves with DR-88) | Takes back a person's entry, with a reason | N |
| DR-92 | "Send to the model": "N inputs and M observed datasets will be sent…", "What still keeps it from being sent", "Nothing blocks it… it is signed", "Sent otherwise than the files might suggest", "Why now", the button, the result ("Sent as … Signed …"; the redraft-failed note names "Fill from Data room") | work.tsx:427-472 | GET /dataroom/publication; POST /dataroom/publish, step-up signature (dataroom_api.py:473-555) | S12, I5b (MD block), S7b (the note) | keep | MUST KEEP: Part 11, the send's signature, the multiple-dose block (T48) and the S7b retry pointer | N |
| **Supporting Evidence** | | | | | | | |
| DR-93 | Formulation Differences (Q1/Q2): "Composition, side by side" (Changed, excipient class), "Functional excipients that differ", "Products and batches" | layout.tsx:230-232 (products, composition); science.tsx:91-121 | GET /dataroom (`composition`, `checks.formulation`) | none | remove | Slot-first decision 2: Q1/Q2 are pool only, context for the MAP. Plan progress row 2: "the room still holds every fact the client-first readers find" | Y |
| DR-94 | Solid-State and Particle Characterization (substance values) | layout.py PARTS supporting/solid_state; layout.tsx:233 | GET /dataroom | none (I3b particle dissolution is a record page on Inputs) | remove | Decision 2: CMC is pool only; particle dissolution is entered on Inputs (I3b) | Y |
| DR-95 | Dissolution in Other Media and Batches (unselected profiles, "Across batches" checks, the media pH-convention decision) | layout.tsx:237; science.tsx:265-283 | GET /dataroom | I4 | keep | Decision 6: each distinct profile may be its own Formulation block or run; holds the media-pH-convention decision | N |
| DR-96 | Study Conduct and Deviations: "Facts" (conduct values) | layout.tsx:243-244 | GET /dataroom (study facts placed in conduct) | none | remove | No slot takes conduct or deviation facts; pool only (decision 2) | Y |
| DR-97 | Study Conduct: "Who is out, and why" table | layout.tsx:162-172, 245 | GET /dataroom (`studies.excluded`) | none | merge → DR-80 | Verified: the same `study.excluded` is listed under Subject flow in Clinical Study Design (science.tsx:312-317) | N |
| DR-98 | Metabolites and Other Analytes (Study, Analyte, Subjects dosed, Profiles with NCA, Unit) | layout.tsx:146-160, 247 | GET /dataroom (`other_analytes`) | none | keep | Behind the analyte decision (Observed; decision 6 splits observed curves by analyte) | N |
| DR-99 | Label and Literature PK ("Values": ADME values) | layout.tsx:248-249 | GET /dataroom (`adme`) | none | merge → DR-118 (ADME block) | Same ADME values as the slot map's ADME rows (literature state, slot agents). Values no slot needs are pool only | Y |
| DR-100 | Other Delivered Facts ("Values": everything placed nowhere else) | layout.py PARTS supporting/other_context; layout.tsx:248-249 | GET /dataroom | none | remove | The catch-all of the read-everything model; decision 2: only slot values reach the room | Y |
| **Source Records** | | | | | | | |
| DR-101 | "N files" table (File, Pages, Purpose, Notes; Duplicate / Not sorted yet / purpose tags; Personal data; Never names the drug; Read by OCR; row details) | overview.tsx:432-470 | GET /dataroom (`files`) | S1a, I9a | keep | The pool's index: every file kept and cited (decision 2) | N |
| DR-102 | "Blinded" tag and the "Withheld until the MAP is signed" card | overview.tsx:422-426, 453, 461, 471-482 | GET /dataroom (`withheld`; pm/dataroom/withheld.py, T47) | I11a | keep-reword | MUST KEEP D-15. The text prints the decision code "(D-15)" (overview.tsx:425, 473; withheld.py:38-39; slots_api.py:207,210): say it in words | N |
| DR-103 | "Reading checks" ("What code refused or could not place, and why") | overview.tsx:483-491 | GET /dataroom (`problems`) | none | keep | Reading problems, shown with the files | N |
| DR-104 | "Not sorted: the sorting step has no AI model yet" | overview.tsx:439, 444 | GET /dataroom/run (triage skipped) | S6 | keep | Why the files are not sorted | N |
| **Data Requests** | | | | | | | |
| DR-105 | "Copy as text", "Print or save as PDF" (+ the hidden print copy) | work.tsx:305-316, 322-328 | none (client) | I10a | keep | The requests to send to the client | N |
| DR-106 | Request groups "A · … / B · … / C · … / D · …" | work.tsx:317-321 | GET /dataroom (`requests`) | I10a | keep | — | N |
| DR-107 | Request: code, title, "Open / Not needed / Answered", why | work.tsx:229-242 | PATCH /dataroom/requests/{request_id} (dataroom_api.py:427) | I10a | keep | — | N |
| DR-108 | "Edit the wording" → "Save the wording" / "Cancel" | work.tsx:243-265 | PATCH /dataroom/requests/{request_id} | I10a (T18c) | keep | Signed T18c row | N |
| DR-109 | "Enter the value yourself" | work.tsx:266-271 | POST /dataroom/entered | I1e | keep | Answers a request in place. Same write as DR-89 for the same input; two ways in, both reasonable | N |
| **Data plan (added by the page)** | | | | | | | |
| DR-110 | Rail group "Data plan" / section "What the applications require" with its dot | dr/DataRoom.tsx:132-136; dr/DataNeeds.tsx:17-22 | GET /requirements | D1 | keep | Signed T18a | N |
| DR-111 | Data plan: summary line, "Find an item", "Every status", "Every provider", table (Item, Needed for, Who provides it, Purpose, Status) | web/components/dataplan/DataPlan.tsx:41-79 | GET /requirements | D1, D2 | keep | Signed D1, D2; also stays for DR-62 | N |
| DR-112 | "Settled on" links (Compound / Products and dissolution / Clinical studies → Inputs; "Needs you (Data room)") | DataPlan.tsx:71-76 | none (links) | D3 | keep | Signed D3 (retarget per T18c) | N |
| DR-113 | "No data plan yet: it is derived from the brief once Start is confirmed. Go to Start." | dr/DataNeeds.tsx:31-39 | GET /requirements (no-plan answer) | D4 | keep | Signed D4; the link follows /start's redirect | N |
| **Model inputs by building block (dr/SlotMap.tsx)** | | | | | | | |
| DR-114 | Rail group / section "Model inputs by building block" with the gate's dot | dr/DataRoom.tsx:137-141; SlotMap.tsx:69-73 | GET /slots (api/slots_api.py:172) | I12a; T51 | keep | MUST KEEP: readiness from the slot map | N |
| DR-115 | "Review" card ("N values the slot agents found wait for you…") | SlotMap.tsx:229-237 | GET /slots | I1d (T17) | keep | The review queue | N |
| DR-116 | "Check against public sources" / "Checking public sources…" | SlotMap.tsx:199-216 | POST /slots:verify (slots_api.py:226) | none (T15) | keep | Starts the verifier | N |
| DR-117 | "Gaps" card: "catalog X, unverified", routes and question line, "Inputs' readiness reads the same gate.", red gap list or "Every required input has a value or a PK-Sim default." | SlotMap.tsx:238-253 | GET /slots | I12b; T51 | keep | MUST KEEP (T51 readiness). Lists the red rows of DR-118 again, which is acceptable as their summary. "unverified" is the required SME mark | N |
| DR-118 | Block tables (Input, State with "required for <route>", Value or per-arm values "(nobody chose it from the data)", Source, Why) | SlotMap.tsx:254-269, 75-96 | GET /slots | I12a, I12b, I12c; T50; T51 | keep | MUST KEEP; the surface DR-72, DR-88 and DR-99 merge into | N |
| DR-119 | Slot review: outcome chip, options with source links, "Accept" / "Pick this one" + "Why this value", "Not offered: …", "Chosen by …", settle note, flags | SlotMap.tsx:108-170, 192-195 | POST /slots/{slot_id}/choose (slots_api.py:187) | I1d; T17, T61, T62 | keep | A person confirms every agent value; withheld files are refused | N |
| DR-120 | Study-record lines and "The study record holds another value… Keep the study record's: <reason>" | SlotMap.tsx:171-191 | POST /slots/{slot_id}/choose (option "study") | T43 | keep | Blocks the send until settled | N |
| DR-121 | "Simulation settings" card (text, settings rows, add a `sim.*` value) | dr/PreSend.tsx:27-50 | GET /inputs; the Inputs row writes (web/components/inputs/InputRows) | I8 | keep-reword | Signed I8 (T18c). Its rail dot is fixed at "ok" (DataRoom.tsx:143): show the real state | N |
| DR-122 | "Solver settings, per study" | PreSend.tsx:51-68 | GET /inputs | I8 | keep | Signed I8 | N |
| **Room report (/dataroom/report)** | | | | | | | |
| DR-123 | "Print or save as PDF" | dr/Report.tsx:90-92 | none | none | keep | — | N |
| DR-124 | Cover: logo, "Evidence report", project, date, question card facts, products, headline tiles, contents list | Report.tsx:93-116; app/projects/[projectId]/dataroom/report/page.tsx:10 | GET /dataroom; project | none | keep | The tiles follow DR-30 | N |
| DR-125 | One page per section | Report.tsx:117-125 → DataRoom.tsx:31-61 (SectionBody) | GET /dataroom (`sections`: the 14 old flat sections, assemble.py ~2280-2317) | none | keep | Could not classify. The report lays out the old client-first sections (every substance and ADME value, the old PK-Sim input rows), not the grouped layout, the slot map, the Data plan, the model risk or the brief cards. Owner: rebase it on the slot map, or keep it as the delivery's full evidence record. `SectionBody`'s cases other than the Overview are reachable only from here | Y |
| DR-126 | "How this report was made" (model per stage per file, where it ran, prompt, note) | Report.tsx:34-66 | GET /dataroom (`made_by`, `made_summary`) | none | keep | Governance: which model wrote what | N |
| DR-127 | Footer: rules label · sha256 · date, "page n of m" | Report.tsx:82-88, 127 | GET /dataroom (`rules`) | none | keep | Provenance on paper | N |

## Counts

127 rows, counted from the Proposed column:
- **keep: 100.** 7 of them are keep-reword (DR-01, 29, 66, 68, 86, 102, 121). DR-17 and DR-35 also need rewording.
  DR-89 to DR-91 stay but move with DR-88.
- **merge: 15:** DR-04, 26, 27, 30, 40, 60, 61, 62, 63, 64, 65, 72, 88, 97, 99.
- **remove: 12:** DR-16, 20, 38, 41, 42, 43, 70, 75, 93, 94, 96, 100. 4 of them are dead code (DR-20, 42, 43, 70).

Owner decision needed (Y): 20 rows: DR-04, 16, 17, 27, 30, 35, 60, 62, 63, 64, 65, 72, 75, 88, 93, 94, 96, 99, 100,
125.

## The 10 most consequential remove / merge rows

1. **DR-88: PK-Sim inputs table → slot map.** Two per-input status lists sit in one room, and the old one disagrees
   with the readiness source (T51, I12c). The send's blockers and T54's Enter / Pick one live on the old rows, so
   those actions have to move first.
2. **DR-62 to DR-65: Requirements drafts → Data plan (D1).** Two requirement lists for one question. The drafts also
   decide which values are promoted into Model Input Data, and they are SME-governed content.
3. **DR-04 + DR-16 + DR-17: three step and waiting surfaces → one line.** The "Waiting on you" banner, the status-strip
   chips and the strip's waiting line all read GET /steps, and the side navigation already shows the steps. Both lines
   leak "(slot-first decision 3)". This touches parity I12a.
4. **DR-30: Headline "X of Y inputs found".** A second readiness number taken from `room.inputs`, against T51. The
   report's cover shows it too.
5. **DR-100, DR-93, DR-94, DR-96: Supporting Evidence sections of the read-everything model** (Other Delivered Facts,
   Q1/Q2 composition, solid state, conduct facts). Slot-first decision 2 says these are pool only.
6. **DR-72 and DR-99: Substance and Literature "Values" tables → slot map Compound and ADME rows.** The same values in
   two structures. Slot-first decision 7 wants the sections to be the building blocks.
7. **DR-41: the Overview's "Sections" card.** A verified copy of the rail.
8. **DR-26: the question card drawn on both the Overview and the Question section**, besides Needs you's "Confirm the
   question" item.
9. **DR-27: the question card's input checklist.** A fourth "what is needed" list; it is audited when the card is
   confirmed.
10. **DR-20, DR-42, DR-43, DR-70: dead code.** The flat rail, the flat "Sections" list, "Needs attention first" and
    "Data requests from this section" cannot be reached, because the layout is always built.

## Known duplicates from the 2026-12-10 audit, checked in code

- **Overview "Sections" list repeats the rail:** confirmed (DR-41). The empty-stage "What you will see here" does too
  (DR-40).
- **"Waiting on you" strip vs "Needs you" card:** related but not the same data. The strip lists Inputs' readiness
  checks (GET /steps, `pm/steps.py:185`); Needs you lists the room's own items (`layout.py:197` + brief items). The real
  duplicate is between the "Waiting on you" banner and the status strip's own "waits on you" line, which read the same
  /steps reasons (DR-04 / DR-17).
- **"Run again" when nothing changed:** confirmed it is enabled and does nothing visible when there is no new upload
  and no skipped stage. It is still useful after a model is set up, so: disable it, not remove it (DR-07).
- **Run "Last run" line vs the run steps:** a partial overlap only. The steps start folded once a run is done; both
  show only if a run ends while the page is open (DR-11).

## Internal codes in the UI (keep, reword)

- "every required slot filled (slot-first decision 3)": `pm/inputs.py:562`, shown raw by StepWaiting (`web/lib/words.ts`
  has no CHECKS entry for it) and by the status strip (`plain()` does not strip it). DR-04, DR-17.
- "(D-15)": `overview.tsx:425, 473`; `pm/dataroom/withheld.py:38-39`; `api/slots_api.py:207, 210`;
  `pm/dataroom/publish.py:603` (publication notes). DR-102, DR-119, DR-92.
- "(D3)": `dr/layout.tsx:107`. DR-86.
- "(R03)", "(R07)": `pm/dataroom/detectors.py:79, 108, 116`, shown in Checks and Needs you. DR-68.
- "Draft item `<id>`": `dr/requirements.tsx:59`. DR-66.
- Agent ids A6 to A10: **not shown.** `RoomRunStage.agent` is never drawn (Intake.tsx).
- Page names that are going away: "Start's question" (DR-29), "Keep Start's" (DR-35), "chosen on Inputs" (DR-38, but
  Inputs stays as the record page, so this one is fine).

## Could not classify, or out of scope

- **DR-35:** S9 "Room advice, dropped (signed)" names the Overview's Apply / Use the room's / Keep Start's as what the
  room has. Nothing says whether "dropped" covers them. They are the only write path for `not_in_brief` / `two_values`
  (POST /dataroom/settle). Owner to rule.
- **DR-125:** the report's scope (old flat sections vs the slot-first layout) is a product decision, not a duplicate.
- **DR-75** (absorption statements) and **DR-98** (other analytes): whether a slot or the MAP needs them is a science
  question; proposed remove and keep respectively.
- **POST /dataroom/import-existing** (`dataroom_api.py:172`): no caller in `apps/web` (only `lib/api-types.ts`). Not
  user-visible, so it is not a row; it may be dead.
- Layout parts the server places but the page never draws: `design_values` (model_input/design) and `f2`
  (supporting/other_dissolution; f2 is drawn inside the dissolution cards). They are in `layout.py` PARTS with no case
  in `LayoutBody` (`dr/layout.tsx:226-257`). Not visible; server-side clean-up.
- **DR-87** (simulation plan) may duplicate the plan on Review & sign; that page is outside this scope and was not
  checked.
