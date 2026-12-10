# T66 reality check — validation project 1 (metformin VBE) end to end on the server, 2026-12-10

Task T66 (`docs/tasks/T66.md`): a first-time user walks validation project 1 through the web UI only (Playwright,
headed Chrome, deviceScaleFactor 2), on the deployed `main`, on real PK-Sim, the same way as the 2026-12-04 walk
(`2026-12-04-project-1.md`). Nothing was fixed during the walk. Expected results:
`validation/projects/01-metformin-vbe/expected/EXPECTED_RESULTS.md`. The 2026-12-10 recheck
(`2026-12-10-recheck-of-2026-12-04.md`) is confirmed or closed finding by finding at the step it belongs to.
Screenshots: `2026-12-10-project-1-reality-check-screens/`.

- **Deployed commit (pinned for the whole walk): `main` @ `be972cae`** (`.deployed.json`: branch `main`, clean,
  deployed 2026-12-10 19:36:55 UTC by the owner). It contains PR #253 (UX-03, room + Start). `origin/main` moved during
  the walk to `dfb07f01` (UX-14, UX-21, UX-22, UX-09, UX-03 leftovers: web wording and admin panels); those are **not**
  on the server and are not judged here. Nobody redeployed during the walk.
- **IQ:** PASS at 20:03 UTC (`iq-20261210T200323Z.json`): IQ-01 main @ be972cae clean, locked files 79/79, ospsuite
  12.4.4 + parameteridentification 2.2.0, catalog `sha256:4ae49f74…`, PostgreSQL 16.15, Keycloak 26.7.5, API and web up.
- **Engine:** real PK-Sim, `MODELER_ENGINE_COMMAND="Rscript …/services/engine-worker/r/run_job.R"` (the running API's
  environment), never the stub or analytical engine.
- **Agents' models:** not verifiable through the UI (R-02): Admin → Models answers "There is no page here" to the
  owner's account, and the room run names no model. The run's agents did run (read, slots, public check).
- **Project:** `validation-p1-walkthrough-2026-12-10`, created 20:06 UTC on Start from proposal: the 12 files of
  `client-delivery/HGL-MET-101 data package/` dropped (not the zip), drug "metformin hydrochloride", the technical
  request marked Proposal, no Context typed. The owner signed in and gave every Part 11 signature; the chat never typed,
  stored or sent a password. The session cookie was kept outside the repository (scratchpad) this time.

Types (as on 12-04): **blocker** · **wrong data** · **confusing** · **missing** · **cosmetic**. Labels (owner,
2026-12-09): **plan gap** · **general bug** · **science**. **T30?** = whether it blocks T30 (project 1 end to end on
real PK-Sim through the room).

---

## Pre-checks (before step 1)

| Check | Result |
|---|---|
| `.deployed.json` = origin/main | **failed first** (19:00 UTC): no `.deployed.json`, 106 tracked files differed from `origin/main` (UX-03's Inputs, UX-25's `IntakeStatus.tsx` missing). The owner redeployed from `main`: `be972cae` at 19:36 (R-01) |
| IQ | incomplete first (IQ-01 "no deployment record"), **PASS** after the redeploy |
| Admin → Models has a model for the room's agents | **not verifiable** with the owner's account (R-02); the room run itself ran every agent stage |
| Engine is real PK-Sim | yes (`Rscript run_job.R`, ospsuite 12.4.4) |

## The walk, step by step (T66 steps 1–9)

| Time (UTC) | T66 step | Where | What happened | Screenshot |
|---|---|---|---|---|
| 20:03 | — | sign-in | the owner signed in (Keycloak); session cookie kept outside the repo | `00-signin.jpg` |
| 20:05 | — | /admin/models | "There is no page here" for the owner (R-02) | `01-admin-models.jpg` |
| 20:06 | 1 | Start from proposal | 12 files dropped; Start disabled until a Proposal is marked (R-03); "1 read for the brief · 11 to the Data room" (R-04) | `02`–`04` |
| 20:06–20:14 | 2 | Data room run | no estimate before (R-05); read 11 files (1 OCR page), question drafted, 10 sorted (10 from an earlier run's cache), 9 extracted, 7 checked, **slots: 15 values proposed, 22 checked against public sources**, put together: about 8 min | `05`–`07`, `24` |
| 20:15–20:22 | 3 | room sections, slot map | every section read against the key (R-06 … R-16); slot map: candidates with file and page, no quote (R-07); 007 missed (R-09) | `08`–`23` |
| 20:22 | 4 | slot map → Accept ×12 | no MW conflict to pick; 129.16 g/mol matched PubChem (R-17) | `25` |
| 20:23 | 4 | room decisions ×7 | analysis set 23 (22 not offered, R-18), applications, dose basis salt, reference solubility, releases ×2, media pH: the suggestions | `26`, `27` |
| 20:24–20:28 | 5 | room · Question | question card + FDA in "For whom" (R-20); model risk saved **high** (agent's suggestion); 7 open questions answered; scenario 1 dose 850 → 500 mg (R-14); "Confirm all 11 drafts" | `28`–`32` |
| 20:29 | 6 | room · send | blocked by "the reference solubility has no pH" (R-21); reference solubility → "> 300 mg/mL pH 6.8", bound → 300 mg/mL; nothing blocks; reason "A first model to start from" | `33`–`36` |
| 20:30:44–54 | 6 | room · send (owner's step-up) | the owner pressed Send **once**; **three** signed publications (R-22); the T arm blinded (high risk, D-15) | `37`, `38` |
| 20:31–20:34 | 7 | Inputs | literature rows settled (R-23); GFR fraction 4.25 entered (no delivered file can be cited); 2 arms' proposals confirmed; "Inputs are ready"; arms dosed "500 mg" (R-24) | `39`–`50` |
| 20:34–20:37 | 8 | Review & sign | 7 VBE violations cleared with the key's values; individuals read from PK-Sim, GFR ceiling 6.172 (R-26); plan v3 | `51`–`61` |
| 20:37:47 | 8 | Review & sign (owner) | **MAP v1 signed** by the owner (plan v3, `f00c78db0a3e`); the owner started the campaign | `62` |
| 20:38 | 9 | campaign `camp_cf8fd1b4ffc94bfc890fdd3f8966379c` | S0 passed, S1 skipped, **S2 escalated** after 2 rounds (R-28); not decided | `63`–`68` |
| 20:40 | — | Projects | Risk "medium" for a project whose MAP is "high" (R-27) | `69`, `70` |

Every T66 step was reached; every step has its screenshots.

---

## Findings
Each entry: step · screenshot · what the user sees · expected · type · label · T30? · recheck ref · likely place.

### R-01 · Pre-check · the server was not on `main`; the deploy copies untracked files
- **Screenshot:** — (shell checks)
- **Seen:** no `~/Modeler_One_AI/.deployed.json`; a dry-run `rsync -c` of the tracked tree found 106 files different from
  `origin/main` `923f42ee`; `TRACKER.md` matched `90b4e2f0`, `CHANGELOG.md` matched `main`: a mixed tree. The server also
  held untracked files from a Mac checkout: `.claude/worktrees/` (10 agent worktrees), `.claude/settings.local.json`,
  `.playwright-mcp/` (300 page snapshots) and the 12-04 walk's session-cookie file
  (`validation/walkthroughs/.session/`, removed by this redeploy's `--delete` after the local copy was deleted).
- **Expected:** the server is a mirror of the tracked tree of `main`, recorded in `.deployed.json`.
- **Type:** wrong data (deployment) · **Label:** general bug · **T30?** no (process; T30 must start from IQ PASS)
- **Likely place:** `deploy/dev/deploy_to_server.sh` rsync (`./` with a short exclude list; it does not use
  `git ls-files` or `.gitignore`); whoever synced on 12-10 18:54 did not use the script.

### R-02 · Pre-check · Admin → Models is hidden from the owner's account; the run names no model
- **Screenshot:** `01-admin-models.jpg`, `24-room-run-steps.jpg`
- **Seen:** `/admin` and `/admin/models` render "There is no page here" (the tab title says "Agents and models"); no
  Admin link in the sidebar. The room run's steps say "same model: no model call" for cached answers but never which
  model ran.
- **Expected:** the owner can see which model each agent uses (or the run records it on the page).
- **Type:** missing · **Label:** plan gap · **T30?** no (T30's pre-check can use IQ or the run record instead)
- **Likely place:** `apps/web/lib/admin.ts` `hideUnlessAdmin` (role gate); the run panel `Intake.tsx`.

### R-03 · Step 1 · F-03 confirmed open: "Nothing to tag", then a required tag
- **Screenshot:** `03-start-files-dropped.jpg`, `04-start-proposal-marked.jpg`
- **Seen:** the drop zone still says "Nothing to tag: the agents sort the client's files"; with 12 files the button is
  disabled with "Mark the technical proposal, or describe the project in Context". "Technical request - PBBM VBE for
  site change.docx" is not auto-marked.
- **Expected:** as 12-04 F-03.
- **Type:** confusing · **Label:** general bug · **T30?** no · **Recheck:** F-03 open → **confirmed open**
- **Likely place:** `apps/web/components/start/DropFiles.tsx:33`, `apps/web/lib/fileTags.ts`.

### R-04 · Steps 1–2 · F-04 / F-06 confirmed: the proposal is not a room file, so the room never finds FDA
- **Screenshot:** `04-start-proposal-marked.jpg`, `08-room-question-and-context-of-use.jpg`, `18-room-data-requests.jpg`
- **Seen:** "1 read for the brief · 11 to the Data room"; the room's drafted question card: "The regulator is not named
  in the files and is a data request." No such request exists (3 requests: C-01 permeability reference compounds, C-02
  B:P, D-01 NCA settings). The technical request says "a post-approval change submitted to the FDA".
- **Expected (key §1):** regulator **FDA**; 12 delivered files.
- **Type:** wrong data · **Label:** general bug · **T30?** see the MAP step (R-30): no, if the signed MAP carries FDA
  from the brief · **Recheck:** F-04 open → **confirmed**; F-06 partly → **confirmed open on this path**
- **Likely place:** `services/api/src/modeler_api/brief_api.py:326-327`; `services/agents/.../dataroom/stages.py:444`.

### R-05 · Step 2 · no estimate before the room run; no time or cost after it
- **Screenshot:** `05-room-run-start.jpg`, `24-room-run-steps.jpg`
- **Seen:** "Start the project" starts the run at once (20:06:17 UTC); no estimate is shown before. After (20:14, about
  8 min) the steps list counts (11 files, 15 values proposed, 22 checked against public sources) but no duration and
  no cost. "finished 11 Dec 2026, 01:44" is the browser's local time with no zone.
- **Expected (T66 step 2):** the estimate before the run beside the time and cost after.
- **Type:** missing · **Label:** plan gap · **T30?** no
- **Likely place:** `apps/web/app/projects/start/page.tsx` (starts the run directly), `Intake.tsx` (`Progress`),
  `dataroom_api.py` estimate route (not called on this path).

### R-06 · Step 2 · F-05 confirmed: the counts disagree
- **Screenshot:** `07-room-overview.jpg`, `17-room-all-source-files.jpg`, `20-room-model-inputs-by-building-block.jpg`
- **Seen:** "11 uploads so far · 11 files read" and "11 files were read" (the .eml among them, "no parser"), but the
  Overview tile "10 files read"; the run "15 values proposed … for a person to review", the slot map "12 values the slot
  agents found wait for you"; Question "27 requirements found, 2 missing"; Overview "0 of 7 required inputs filled".
- **Expected:** 12 delivered, 11 read, 1 unsupported; one count per thing.
- **Type:** confusing · **Label:** general bug · **T30?** no · **Recheck:** F-05 open → **confirmed**

### R-07 · Step 3 · the slot map: a value, its file and page, Accept — but no quote; UX-03 removed the read values
- **Screenshot:** `20-room-model-inputs-by-building-block.jpg`, `10-room-drug-substance-properties.jpg`
- **Seen (before the send):** every required compound slot is "empty, required" with the agent's candidate below it:
  MW **129.16 g/mol** (matched, PubChem CID 4091 agrees), log P −1.43 ("not found" publicly), fu 1 ("not found"),
  solubility 350 mg/mL, dose **389.9288 mg** free base ("factor 0.7799"), route oral, 1 dose, species Human, ethnicity
  White, 54.2 % female, age 37.5 y, weight 68.3 kg, 24 subjects. Each shows "· <file>, p1 · suggested" and Accept;
  the source has **no quote, no line and no link** to the file (the DOM holds only the file name and page; the status
  tooltip repeats the two values). pKa ("12.4 (strongly basic biguanide); second pKa 2.8"), elimination, dose and the
  per-arm slots say "settled on Inputs": they cannot be reviewed or accepted before the send. Formulation is "empty, if
  silent: ask client" although In Vitro Release holds both Weibull fits. Drug Substance Properties now says "6 drug
  substance properties found" and lists none of them (UX-03 removed the table); only solubility and the dose card stay.
- **Answer to the T66 prompt:** a modeller **can** still review what fills each scalar slot before the send (value,
  unit, file, page, public check, Accept), but **not** the sentence that states it, and not pKa, elimination, dose or the
  arm-level slots, which wait for Inputs after the send. This does not stop T30 (the values reach the model, each with
  its file), so it is **not a T30 blocker**; it is a review gap for the regulator-facing record.
- **Expected (T66 step 3):** every required slot with its candidate, quote, unit and state.
- **Type:** missing · **Label:** plan gap · **T30?** no
- **Likely place:** slot review rows in `apps/web/components/dataroom/` (slot map, `slot-review-*`); the candidate's
  quote is in the slot agents' output (`ag/slots/*`) but not rendered.

### R-08 · Step 3 · F-07: the dose card and the slot map disagree on the MW and the dose
- **Screenshot:** `10-room-drug-substance-properties.jpg`, `20-room-model-inputs-by-building-block.jpg`
- **Seen:** slot map: MW 129.16 g/mol (free base), dose 389.9288 mg free base. Drug Substance Properties' dose card on
  the same page load: "Molecular weight: base **165.6 g/mol**, salt not known · As the free base (what PK-Sim is given):
  **not known**" and a Check "the salt's molecular weight is not given … ask for both molecular weights" (also on the
  Overview's Needs you). The file states both on one line ("165.62 g/mol (hydrochloride); 129.16 g/mol (free base)").
- **Expected (key §1):** 500 mg HCl = 389.9 mg free base; MW base 129.16.
- **Type:** wrong data · **Label:** general bug · **T30?** see the send (R-21): the slot value is right; the room tells
  the user the opposite · **Recheck:** F-07 partly → **confirmed partly** (the slot side is fixed, the dose card is not)
- **Likely place:** `packages/project-model/src/modeler_project/dataroom/dosecard.py` (reads the extract stage's MW,
  not the slot's).

### R-09 · Step 3 · F-11 is back: subject 007's vomiting exclusion missed; BE on n = 23
- **Screenshot:** `12-room-clinical-study-design.jpg`, `13-room-observed-pk-and-be-outcome.jpg`
- **Seen:** Subject flow: dosed 24, completed 23, "**Client's PK set 24**", proposed modeling set **23**; "Who is out":
  subject 14 only. BE by code on n 23: Cmax 97.55 % (89.78–106), AUC0-inf 96.81 %; "CSR 99.56 %: differs by −2.01 pp";
  Needs you: "The bioequivalence result differs from the CSR's (3)". The analysis-set decision suggests "Proposed
  modeling set: 23 subjects … not excluded by the client".
- **Expected (key §1):** dosed 24, completed 23, statistical set **22**; 014 withdrew, **007 vomited 1.2 h after the
  test tablet (period 2)** (CSR synopsis lines 30–33); BE on n = 22 reproduces the CSR within 0.5 pp. T36 built this
  and T19 passed it (zip upload); on this upload (separate files) the room misses it.
- **Type:** wrong data · **Label:** general bug (a regression of T36 on this path) · **T30?** **yes**: the observed BE
  that S6 validates against comes from this set · **Recheck:** F-11 fixed → **reopened**
- **Likely place:** CSR conduct extraction (`stages.py` `extract`; `pm/dataroom/clinical.py`, `flags.py`); T36's
  `client excluded` reading depends on the extractor finding the vomiting sentence.

### R-10 · Step 3 · F-13 confirmed and wider: agreeing values raised as "sources disagree"
- **Screenshot:** `07-room-overview.jpg`, `14-room-simulation-scenarios.jpg`
- **Seen:** 8 "Settle" items, among them: solubility "350 vs > 300" (water vs pH 6.8 buffer: different media, not a
  conflict), "LC-MS/MS …", "two-sequence crossover vs Open-label, randomised, single-dose, two-period, two-sequence
  crossover", "overnight fast of at least 10 vs overnight fast (10 h) …", plasma ×3, "healthy adults vs healthy adults,
  18-55 years"; "Food state: fasted · The sources disagree · Enter" in Values to settle.
- **Expected:** these agree (or are different media); merge them.
- **Type:** confusing · **Label:** general bug · **T30?** only if one blocks the send (R-21: it does not)
  · **Recheck:** F-13 open → **confirmed**
- **Likely place:** `assemble.py:139,169-173` (`_norm` exact match).

### R-11 · Step 3 · F-17 worse: solubility media carry their value in the name; 6 rows for 4 media
- **Screenshot:** `10-room-drug-substance-properties.jpg`
- **Seen:** rows "Phosphate buffer pH 6.8 | > 300 · pH 6.8" and "Water | 350" beside "Phosphate buffer pH 6.8" and
  "Water"; the chart labels the same; axis "5 100 2 5 1000 2".
- **Expected (key §1):** water 350 mg/mL and "> 300 mg/mL" at pH 1.2, 4.5, 6.8: 4 rows.
- **Type:** wrong data (display) · **Label:** general bug · **T30?** no · **Recheck:** F-17 open → **confirmed, worse**
- **Likely place:** media naming in `pm/dataroom/invitro.py` / the extractor's table split; `science.tsx:141`.

### R-12 · Step 3 · F-10, F-12, F-14, F-18 confirmed open (display and wording)
- **Screenshot:** `13-room-observed-pk-and-be-outcome.jpg`, `09-room-test-and-reference-products.jpg`,
  `11-room-in-vitro-release-input.jpg`
- **Seen:** Tmax "2.326 h · 2.367 h · **−1.745 h**" (F-10); "Bioequivalence, computed by code — the CSR reproduced within
  0.5 percentage points" above rows that differ, "BE zone" unexplained (F-12); "Batch 2207", "Batch 2311", "Strength
  500" with no unit (F-14); each release decision repeats "…where the Dissolution register would send it as dissolved;
  the SME decides (dissolution_similarity / MS-01)" three times (F-18).
- **Type:** wrong data (F-10, F-14) / confusing · **Label:** general bug · **T30?** no
- **Recheck:** F-10, F-14, F-18 open → **confirmed**; F-12 partly → **confirmed partly**

### R-13 · Step 3 · F-09 closed: actual times used, one value not reproduced
- **Screenshot:** `13-room-observed-pk-and-be-outcome.jpg`
- **Seen:** "linear-up/log-down; actual times … 281 of 282 of the client's values reproduced within 1 %; 1 to
  investigate": subject 11 period 1 AUC0-inf ours 4890 vs 5037 (−2.9 %). Data request D-01 asks only for the NCA
  settings.
- **Expected (key §1):** exactly this (4890.5 vs 5037.2).
- **Type:** — · **Recheck:** F-09 fixed → **confirmed fixed**

### R-14 · Step 5 · the routes hold only 850 and 1000 mg; the study's 500 mg scenario is gone; no remove
- **Screenshot:** `22-room-question-routes.jpg`
- **Seen:** Routes 1 = oral, fasted, **850 mg**; 2 = oral, fasted, **1000 mg** (both from the technical request's
  biowaiver ask); no 500 mg row; "Add a route" but no remove.
- **Expected (key §2):** scenario oral, fasted, **500 mg**. (12-04 had all three, F-23.)
- **Type:** wrong data · **Label:** general bug · **T30?** no (S6 "simulates the validated studies, not these regimens
  yet") · **Recheck:** F-23 open → **confirmed, changed** (500 mg now missing)
- **Likely place:** `pm/start_drafts.py:223-246`; routes block reused from `ScopeGates.tsx:81-129`.

### R-15 · Step 5 · populations and products appear twice, from the brief and from the room, and disagree
- **Screenshot:** `08-room-question-and-context-of-use.jpg`, `12-room-clinical-study-design.jpg`,
  `20-room-model-inputs-by-building-block.jpg`
- **Seen:** the question section's "populations the proposal names": healthy, sex **not set**, ethnicity **not set**;
  the slot map on the same page: ethnicity "White", 54.2 % female; Clinical Study Design: "Population: European (ICRP
  2002) · no ethnicity found", "Sex of the individual: Female (the majority: 10 men and 13 women)". Products: the
  brief's "Site-B metformin HCl tablet (test)" and "Commercial site-A metformin HCl tablet (reference)" (500 mg, IR)
  beside the room's "Metformin Hydrochloride Tablets USP 500 mg (site B)/(site A, commercial)".
- **Expected:** one population and one product list per project; "no ethnicity found" contradicts "White" in the same
  room.
- **Type:** confusing / wrong data ("no ethnicity found") · **Label:** plan gap · **T30?** no
  · **Recheck:** F-32 unknown → **confirmed open** (now inside the room)
- **Likely place:** UX-25 (I3c products, G2); `pm/dataroom` population proposal (ethnicity from the slot not read).

### R-16 · Step 5 · disposition from a literature paper: "PMAT uptake" filed as gut-wall metabolism
- **Screenshot:** `08-room-question-and-context-of-use.jpg`
- **Seen:** "Elimination and transport pathways: … renal tubular secretion (Michaelis-Menten) · intestinal absorption
  via PMAT transporter · **gut-wall metabolism** · transporter uptake or efflux", cited to `fulltext-PMC12566952.md p.5`
  (a paper the agents fetched); the client's own drug substance summary ("excreted unchanged in urine … not
  metabolised") is not cited here.
- **Expected:** PMAT is an absorptive uptake transporter, not gut-wall metabolism; the client's file first.
- **Type:** wrong data · **Label:** science · **T30?** no (the pathways the model carries are set on Inputs)
- **Likely place:** the brief's pathway tagging (intake agent, pathway vocabulary).

### R-17 · Step 4 · the review queue: Accept works in one click; the record names a user id and an evidence id
- **Screenshot:** `25-room-slots-after-accept.jpg`
- **Seen:** all 12 suggested candidates accepted (MW 129.16 g/mol, log P −1.43, fu 1, solubility 350 mg/mL, route oral,
  1 dose, Human, White, 54.2 % women, 37.5 y, 68.3 kg, 24 subjects); "No value the slot agents found waits for you".
  There was **no MW conflict to Pick** this time (T66 step 4 expected "129.2 → 129.16"): the slot agent read 129.16 and
  PubChem agreed. Each row then reads "Chosen by **884d5e4a-e7c1-44db-9ba2-802ea65c8b81**: …" with Source
  "**ev-sr-1598142fa12a@v2** · phys.mw: fixed value from Other"; log P accepted as "dimensionless" shows as "Log Units".
- **Expected:** the person's name; the file and page, not an evidence id; "fixed value from Other" in words.
- **Type:** cosmetic / confusing · **Label:** general bug · **T30?** no · **Recheck:** F-24 partly → **confirmed**
  ("by" is the Keycloak `sub`), F-34 open → **confirmed** · **Likely place:** slot map rows (`apps/web/components/
  dataroom/`), `overview.tsx:243`.

### R-18 · Step 4 · F-20 confirmed: the CSR's set (22) is not offered
- **Screenshot:** `26-room-analysis-set-options.jpg`
- **Seen:** options: Proposed modeling set 23 (suggested), "Client's PK set: 24 subjects", Completed 23, Dosed 24; no
  22 and no way to exclude a subject by hand. Chose the suggestion (23).
- **Type:** wrong data · **Label:** general bug · **T30?** **yes** (with R-09) · **Recheck:** F-20 partly → **open
  again** on this path

### R-19 · Step 4 · the dose card ignores the dose-basis decision and the accepted MW
- **Screenshot:** `27-room-dose-card-after-basis.jpg`
- **Seen:** after "Dose basis: the salt's" (chosen) and MW 129.16 accepted in the slot map, the dose card still reads
  "Molecular weight: base 165.6 g/mol, salt not known · As the free base (what PK-Sim is given): not known", the Check
  "ask for both molecular weights" stays, and "Basis chosen by 884d5e4a-…" appears twice (the decision card itself
  says "by Ayush Rahangdale").
- **Type:** wrong data · **Label:** general bug · **T30?** see R-24 (what dose reaches PK-Sim) · **Likely place:**
  `pm/dataroom/dosecard.py`, `layout.tsx` `DoseCardView`.

### R-20 · Step 5 · the question card: F-22 confirmed; Start's items now live in the room (UX-25)
- **Screenshot:** `28-room-question-edit.jpg`, `23-room-question-model-risk.jpg`, `32-room-confirm-all-drafts.jpg`
- **Seen:** the edit form has "For whom", a one-line "Approach" and no regulator field (FDA typed into "For whom").
  Start's 18 items are in the room's Question section (gates, model risk, routes, populations, products, disposition,
  open questions), the strip says "Start waits on you" and clears after "Confirm all 11 drafts", the model risk save and
  seven answers. **No visit to the old Start page was needed.** The model risk: influence high, consequence medium →
  **high** (1.25-fold, 100 % of studies; internal |PE| ≤ 10 %), the agent's suggestion, saved; "Why this tier" shows
  no text after saving.
- **Type:** missing (regulator field) · **Label:** general bug · **T30?** no · **Recheck:** F-22 open → **confirmed**;
  F-19 partly → **mostly closed** (the send still says "Start is not finished" until these room items are done, but
  they are now in the same section); F-25 superseded → **confirmed superseded**

### R-21 · Step 6 · the send: F-21 back (the suggested solubility blocks), value and pH from different media
- **Screenshot:** `33-room-send-before.jpg`, `34-room-ref-solubility-ph68.jpg`, `35-room-send-ready.jpg`
- **Seen:** with every decision taken as suggested, one blocker remains: "the reference solubility has no pH: choose a
  solubility with its pH, or enter the pH" (the suggestion is 350 mg/mL in water). Chose "> 300 mg/mL in phosphate
  buffer pH 6.8" and then T26's bound decision ("use 300 mg/mL, labelled a lower bound", dose number 0.0067): nothing
  blocks. But the send lists "phys.solubility.ref: not sent, the value chosen in the slot review … stands": the slot's
  **350 mg/mL (water)** goes to the model with the decision's **pH 6.8**. Inputs confirms: "Reference solubility 350
  mg/ml · pH of the reference solubility 6.8", both cited "Drug substance summary … grade A".
- **Units invariant:** pKa, log P, fu and the pH are listed "Read with no unit · Enter" under "Values to enter or settle
  before the send" (they are dimensionless); they do not block. **Multiple dose:** not applicable (single dose).
  **D-15:** see R-22.
- **Expected:** the room's own suggestion is sendable (F-21 was fixed by T26 on the Start path); one value with the pH
  it was measured at.
- **Type:** wrong data · **Label:** general bug (two writers of one CPF slot: slot review vs room decision) · **T30?**
  no for the campaign (solubility does not limit absorption: dose number ≤ 0.007), yes for a correct record — proposed
  as a T30 row because the CPF is the system of record · **Recheck:** F-21 fixed → **reopened**
- **Likely place:** `pm/dataroom/publish.py` (`plan_publication`: slot-review values "stand" over decisions);
  `assemble.py` reference-solubility decision.

### R-22 · Step 6 · the send was signed three times in 10 s; model risk "high" blinds the test arm; digits masked
- **Screenshot:** `36-room-send-reason.jpg`, `37-room-after-send.jpg`, `38-history-after-send.jpg`, `48-inputs-studies.jpg`
- **Seen:** History: three `dataroom.publish` records, each with its own signature "Ayush Rahangdale | Reviewed":
  20:30:44 (`pub-…eee200`: both datasets accepted, CPF v5 from 14 evidence items), 20:30:47 (`pub-…6b65fc`: both
  datasets **rejected "blinded after it was sent"**, catalog 0 studies), 20:30:54 (`pub-…fdaf5f`: accepted again "sent
  again"). After it, the send card still offers "Send to the model" (no "sent" state, F-26), now "10 inputs and **0**
  observed datasets", "1 study withheld until the MAP is signed", and **every digit on the card is masked**: "Tablets USP
  ••• mg", "MS-••", "batch R-••••", the user id; History masks some publication ids and not others
  ("pub-••••••••T••••••Z-fdaf•f" beside the same id unmasked). Inputs: "HGL-MET-101-T · blinded until the plan is signed
  · because the project's blinding list names it: the study split proposes it for S5 (external validation)". Console:
  `POST …/dataroom/publish` 403 (the step-up), React error #418 (hydration).
- **Expected:** one user action, one signed send, with a "sent" confirmation; D-15 masks the blinded study's values,
  not every number on the page; the T arm of a 2×2 crossover is not an external-validation study (key: S5 not
  achievable), so high risk should not withhold it.
- **Type:** blocker-risk / wrong data · **Label:** general bug (triple send, over-masking) + science (T arm as S5,
  F-33) · **T30?** **yes**: with "high" (the room's own suggestion) T30 blinds the arm the VBE compares against
  · **Recheck:** F-26 open → **confirmed** (and now multiplies signatures); F-33 open, science → **confirmed, with a new
  consequence (D-15)**
- **Likely place:** `work.tsx` `Publish` ~427-470 (no sent state; the step-up retry in `apps/web/lib/api.ts` ~124);
  D-15 masking (`audit_masks.py`, the room's mask helper); locked `split.py:479-481`.

### R-23 · Step 7 · Inputs after the send: F-28, F-29, F-30 confirmed; the individual disagrees with the accepted slots
- **Screenshot:** `39-inputs.jpg`, `40-inputs-compound.jpg`, `41-inputs-add-gfr-form.jpg`,
  `42-inputs-add-gfr-needs-link.jpg`, `43-inputs-gfr-added.jpg`, `44-inputs-after-settle.jpg`,
  `45-inputs-individuals-before.jpg`, `46-inputs-ready.jpg`
- **Seen:** the same five "settle" items as 12-04 and T19: EHC 0 (ZITUVIMET label) "Outside the physically possible
  range (above 0, at most 1)"; GFR fraction "3.5 x creatinine clearance" **twice** (grades B and A); intestinal
  permeability "**5.8 cm/min**" (quote "5.80 × 10−8"); PubChem pKa 12.4 "acidic or basic?" — choosing basic answers
  "pKa 12.4 recorded as basic." and the item **stays open** (only Reject closes it). GFR fraction 4.25 (key §3): the
  form's file chooser appears for "client report" but lists only library documents (the fetched paper, the label, the
  technical request, PubChem pages), **not the delivered files**; the drug substance summary cannot be cited (the Data
  room URL used as the link, as on 12-04). Individual: "European ICRP 2002 · female · 37.04 y · 67.44 kg · no ethnicity
  found", sex "female, the majority: 10 men and 13 women", cited to the protocol synopsis line 5 (which says "24 healthy
  male and female adults"); the accepted slot values (White, 54.2 % women, 37.5 y, 68.3 kg) are not used and the share
  of women is not shown. "Inputs are ready" without the permeability choice the model check had asked ("literature,
  calculated, or to be fitted at S2"). Products: "0 products" then 4 cards (F-32).
- **Type:** wrong data / confusing · **Label:** general bug (F-28, F-30, R-23 individual) + science (F-29 literature
  numbers) · **T30?** F-28: no (workaround); F-29: no (rejected); F-30: no (Reject closes it)
  · **Recheck:** F-28 partly → **confirmed partly**; F-29 partly → **confirmed open on Inputs**; F-30 partly →
  **confirmed**; F-32 unknown → **confirmed open**
- **Likely place:** `apps/web/components/inputs/` (source picker lists the library, not `client` files);
  `evidence.py:265` (EHC range); the literature extractor (exponent); the individual proposal (`pm/dataroom`
  population/sex, `inputs.py`).

### R-24 · Step 7 · the arms' dose is 500 mg (the salt) in the study record
- **Screenshot:** `48-inputs-studies.jpg`, `50-inputs-study-R-card.jpg`
- **Seen:** both arms "Oral · 500 mg · fasted"; the R study card "Dose (mg) 500" beside MW 129.16 g/mol (free base) in
  the compound. The slot map had proposed "Dose (free base) 389.9288 mg … settled on Inputs"; Inputs never asks for it.
- **Expected (key §1):** PK-Sim's dose is the free base's, **389.9 mg** (T19 sent 389.93 mg).
- **Type:** wrong data (to confirm on the MAP and the campaign, R-27) · **Label:** science · **T30?** **yes**, if the
  builder sends 500 mg with the base MW (28 % overdose)
- **Likely place:** `pm/dataroom/publish.py` (study dose vs `dose-basis` decision), `dosecard.py`.

### R-25 · Step 8 · the MAP: roles, canvas, limitations and versions (F-35, F-36, F-37, F-39, F-41 confirmed)
- **Screenshot:** `51-map-top.jpg`, `52-map-studies.jpg`, `53-map-the-inputs.jpg` … `58-map-validator-and-changes.jpg`,
  `61-map-ready-to-sign.jpg`, `62-map-signed.jpg`
- **Seen:** the MAP's question and context of use come from the brief and name **the FDA** (so R-04 does not reach the
  signed MAP). Canvas: S1 · IV empty, S2 ← R, S3 empty, SJ/S4 ← R, **S5 ← T (blinded)**, S6 "DDI · PGx · special
  populations · preclinical" (the VBE is not named); "DISSOLUTION: none" though both Weibull releases come from the
  dissolution report; CPF line "**perm.intestinal null cm/min**". Validation plan: "Judged by the acceptance criteria of
  the high tier" (no 10 % target there; it is only under Credibility, where the control still reads "Model risk (ICH
  M15) **not set**" beside "The MAP carries high, **as set at Start**" — it was set in the room). Credibility: the 8 h
  budget (S1 and S2 1 h 36 min each) with no word on why. 29 limitations: "No IV-SD study" ✓, "single dose level" ✓,
  the room's decisions ✓, but also "A fed parameter would need fitting but no fed study is available …" (no fed
  question) and the open data requests **B-01, B-02, D-01 (regulator), C-03** that the room's Data Requests page (3
  requests) never shows. Signature: "Model plan **v3**" signed as "**MAP v1** signed · f00c78db0a3e" (20:37:47 UTC,
  History `map:plan-v3`); "Run the campaign (P6)".
- **Expected (key §4):** vbe-crossover pinned ✓; food effect not in question (no fed limitation); limitations as named;
  one version number; S3 takes the dissolution, S5 not achievable.
- **Type:** confusing / wrong data · **Label:** general bug (display, ids, versions) + science (S5 role, fed limitation,
  locked `split.py`) · **T30?** no (wording), except the S5 role → R-22
- **Recheck:** F-35 open, science → **confirmed**; F-36 open → **confirmed**; F-37 by design → **confirmed (unexplained)**;
  F-39 partly → **confirmed**; F-41 open → **confirmed**; F-40 fixed → **confirmed fixed** (GFR fraction bounds
  [0, 6.172] from PK-Sim, R-26)

### R-26 · Step 8 · the GFR-fraction ceiling read from PK-Sim works; the VBE's observed BE inherits n = 23
- **Screenshot:** `59-map-vbe-filled.jpg`, `60-map-gfr-ceiling.jpg`
- **Seen:** "Read the individuals from PK-Sim" took 15 s: GFR 107.7 mL/min, renal plasma flow 664.5 mL/min, FF 0.162,
  fu 1 → ceiling **6.172**; `elim.renal.gfr_fraction` 4.25, bounds [0, 6.172], fittable at S1/S2 (T19: 6.185 for a
  37.86-year-old 68.26 kg woman; here 37.04 y, 67.44 kg). VBE: "Use the Data room's values" fills TEST = site B,
  reference = site A ✓ and observed BE "AUC_inf GMR 0.9681 (0.9096–1.0303) … C_max 0.9755 (0.8978–1.0599) … **N 23**".
  The 7 never-defaulted inputs were given as the key says (24 subjects, 100 trials, seed 20261210, PoS 0.8,
  `Organism|Lumen|Stomach|Gastric emptying time` CV 30 %, named an assumption); validator green.
- **Expected (key §4):** observed BE from the room on n = 22 (99.56 / 99.16 %).
- **Type:** wrong data · **Label:** general bug (follows R-09) · **T30?** **yes** (with R-09) · **Recheck:** F-38 fixed
  → **reopened on this path**

### R-27 · Step 8 · backend I-1: the signed MAP carries the room's "high"; the project list still says "medium"
- **Screenshot:** `30-room-model-risk-saved.jpg`, `57-map-credibility.jpg`, `63-campaign-stages.jpg`,
  `69-projects-risk-column.jpg`
- **Seen:** the room saved influence high, consequence medium → **high**; the MAP "carries high", the acceptance is
  1.25-fold in 100 % of studies, the campaign header says "high" and judges by 1.25-fold. The Projects list shows
  **"medium"** for `validation-p1-walkthrough-2026-12-10` (and for the 12-04 and T19 projects).
- **Answer to the owner's question:** the signed MAP has the **right** tier; only the project record (lists, Home's
  "Risk across programs") shows the assumed "medium".
- **Type:** wrong data (display) · **Label:** general bug (backend I-1, parked) · **T30?** no

### R-28 · Step 9 · S0 passed, S1 skipped, S2 escalated after 2 rounds — and the dose looks like 500 mg again
- **Screenshot:** `63-campaign-stages.jpg`, `64-campaign-stages.jpg`, `65-campaign-fit.jpg`, `66-campaign-rounds.jpg`,
  `68-campaign-escalation.jpg`
- **Seen:** campaign `camp_cf8fd1b4ffc94bfc890fdd3f8966379c` (started by the owner from the signed MAP), real PK-Sim
  (`Rscript run_job.R`). S0 passed; S1 skipped ("No internal IV study"); S2: round 1 baseline (PK-Sim's calculated
  permeability) AUC **1.97**-fold, Cmax **2.52**-fold; round 2 "fit perm.intestinal": 32 of 32 starts, objective 3.918,
  starts agree 66 %, **perm.intestinal 4.536e-7 cm/min** (95 % CI 3.35e-7 – 6.15e-7) → AUC **1.11**, Cmax **1.04**, "no
  pass"; "Round 2: causes none found … no diagnostic rule matched the round's evidence" → **escalated** (by 20:38 UTC).
  Dialog evidence: "AUC (fitting): ratio 1.11 outside 0.80-1.25-fold and |PE| ≤ 10 % (PE +11%)". Retry / Accept best
  round / Abort: **not decided** (left for FS, as the brief says).
- **The dose:** T19 (389.93 mg free base) fitted 6.08e-7 cm/min and ended at AUC +10.0 %, Cmax −3.6 %; T3 (500 mg)
  fitted **4.53e-7** and ended at **AUC +11 %**; this run fitted **4.536e-7** and ended at **AUC +11 %**, Cmax +4 %,
  with the same GFR fraction (4.25) and nearly the same individual. A lower permeability with higher exposure is what a
  28 % larger dose gives. With R-24 (the study record's "Dose (mg) 500" and MW 129.16), the model was very likely dosed
  **500 mg as the free base**. Not proved from the UI (no page shows the dose PK-Sim received).
- **Expected (key §5):** S2 PASS within 1.25-fold after fitting absorption (internal target 10 %): the S2 outcome
  itself belongs to the fitting strategist (FS; T19-M4, T56, T57). The dose must be 389.9 mg.
- **Type:** blocker (S2) · **Label:** science (FS) + science (dose, R-24) · **T30?** **yes** (FS, and the dose)
- **Recheck:** F-43 → **confirmed for FS** (S2 now fits permeability, F-43's original cause is fixed; the escalation is
  the T19 one)

### R-29 · Step 9 · the campaign page: project navigation kept now; still "proposed", 0 min used, µmol/L
- **Screenshot:** `64-campaign-stages.jpg`, `65-campaign-fit.jpg`, `68-campaign-escalation.jpg`
- **Seen:** the sidebar keeps the project's steps (Overview, 1 · Start … 4 · Run): F-42's first half is fixed. Stages
  not run are still "proposed". "Time budget · Used **0 min** / 480 min (0%)" after two rounds of 32 PK-Sim starts. Fit
  plot in µmol/L with log ticks "1μ 100μ 0.01 1" (observed data are ng/mL everywhere else). The dialog: "no diagnostic
  rule matched the round's evidence NO DIAGNOSTIC RULE MATCHED THE ROUND'S EVIDENCE".
- **Type:** confusing / wrong data (time used) · **Label:** general bug · **T30?** no
- **Recheck:** F-42 open → **partly fixed** (navigation kept; "proposed" stays); F-44 open → **confirmed**

### R-30 · Pre-check · F-01 and F-02 confirmed open
- **Seen:** `http://adt-server:3000` and `https://adt-server:3000` give no page (empty reply / certificate name); only
  `https://adt-server.tail92d134.ts.net:3000` works. The Keycloak theme on `main` still says `usernameOrEmail=Your Name`,
  `doLogIn=Lets Go →` (`messages_en.properties:6-7`); the owner signed in through it.
- **Type:** confusing / cosmetic · **Label:** general bug · **T30?** no · **Recheck:** F-01, F-02 open → **confirmed**

---

## The 2026-12-10 recheck, finding by finding

| F | Recheck said | T66 on the server (`be972cae`) | Where |
|---|---|---|---|
| 01 | open | **confirmed open** | R-30 |
| 02 | open | **confirmed open** | R-30 |
| 03 | open | **confirmed open** | R-03 |
| 04 | open | **confirmed open** | R-04 |
| 05 | open | **confirmed open** | R-06 |
| 06 | partly | **confirmed open** in the room on this path; the signed MAP names FDA (from the brief) | R-04, R-25 |
| 07 | partly | **confirmed partly**: slot map right (129.16, 389.93 mg); dose card wrong | R-08, R-19 |
| 08 | unknown | **closed**: the "Metabolism: metabolised" row is gone with UX-03; the disposition reads "No hepatic metabolism" | R-16 |
| 09 | fixed | **confirmed fixed** | R-13 |
| 10 | open | **confirmed open** | R-12 |
| 11 | fixed | **reopened** (007 missed; separate files, not the zip) | R-09 |
| 12 | partly | **reopened** (numbers on n = 23 again) + subtitle open | R-09, R-12 |
| 13 | open | **confirmed open, wider** | R-10 |
| 14 | open | **confirmed open** | R-12 |
| 15 | open, science | **not reached**: UX-03 removed the composition table; "1 functional class differs" is still counted | — |
| 16 | open | **partly**: fewer sections; "Dissolution in Other Media" still repeats In Vitro Release's summary | R-12 (screens `11`, `15`) |
| 17 | open | **confirmed, worse** | R-11 |
| 18 | open | **confirmed open** | R-12 |
| 19 | partly | **mostly closed**: Start's items are in the room's Question section | R-20 |
| 20 | partly | **open again** (22 not offered) | R-18 |
| 21 | fixed | **reopened** on the room path | R-21 |
| 22 | open | **confirmed open** | R-20 |
| 23 | open | **confirmed, changed** (500 mg missing, 850/1000 only; no remove) | R-14 |
| 24 | partly | **confirmed partly** (user id as "by"; room card vs brief question) | R-17, R-25 |
| 25 | superseded | **confirmed superseded** | R-20 |
| 26 | open | **confirmed, worse** (one press, three signed sends) | R-22 |
| 27 | fixed | **confirmed fixed** (elimination is the one choice left; GFR fraction entered) | R-23 |
| 28 | partly | **confirmed partly** (file chooser lists the library, not the delivered files) | R-23 |
| 29 | partly | **confirmed open on Inputs** (5.8 cm/min) | R-23 |
| 30 | partly | **confirmed** (EHC 0 range; GFR ×2; pKa loop) | R-23 |
| 31 | fixed | **reopened in another form**: MW is the base's now, but the arms are dosed 500 mg | R-24, R-28 |
| 32 | unknown | **confirmed open** (products twice: brief + room; "0 products") | R-15, R-23 |
| 33 | open, science | **confirmed**, and with high risk the T arm is now blinded (D-15) | R-22 |
| 34 | open | **confirmed open** | R-17, R-23 |
| 35 | open, science | **confirmed open** | R-25 |
| 36 | open | **confirmed open** | R-25 |
| 37 | by design | **confirmed** (still unexplained on the page) | R-25 |
| 38 | fixed | **reopened** on this path (N 23) | R-26 |
| 39 | partly | **confirmed partly** | R-25 |
| 40 | fixed | **confirmed fixed** (ceiling 6.172 from PK-Sim) | R-26 |
| 41 | open | **confirmed open** | R-25 |
| 42 | open | **partly fixed** (project navigation kept; "proposed" stays) | R-29 |
| 43 | FS | **FS**: permeability is fitted now; S2 escalates as in T19 | R-28 |
| 44 | open | **confirmed open** | R-29 |

## T30 blockers, proposed as rows for the owner's approval (not added as tasks)

| Proposed row | Findings | Label | Why it blocks T30 |
|---|---|---|---|
| **A. The analysis set misses the CSR's exclusions when the delivery is dropped as files** (007's vomiting; the CSR's statistical set 22 not offered): BE by code and the VBE's observed BE are on n = 23 | R-09, R-18, R-26 (F-11, F-20, F-38) | general bug | S6's VBE is validated against the observed BE; on n = 23 it differs from the CSR by 2 pp |
| **B. The dose reaches PK-Sim as 500 mg, not 389.9 mg free base** (study record "Dose (mg) 500" with MW 129.16; the fit repeats T3's 500 mg result) | R-24, R-28, R-19 (F-31, F-07) | science | every simulation is 28 % overdosed; confirm on the engine job first (the UI shows no dose sent) |
| **C. One "Send to the model" makes three signed publications**, the second rejecting both datasets ("blinded after it was sent") | R-22 (F-26) | general bug (Part 11) | three signatures for one approval in the audit trail; the send's outcome flips within 10 s |
| **D. Model risk "high" blinds the test arm of the crossover** (the split proposes it for S5; D-15 withholds it until the MAP), and the masking hides every digit on the send card | R-22, R-25 (F-33, F-35) | science (locked `split.py`, SME) + general bug (masking) | T30 with the room's own "high" withholds the arm the VBE compares; the T arm is not an external study |
| **E. Two writers of one CPF slot**: the slot review's 350 mg/mL (water) "stands" over the room's decision, sent with the decision's pH 6.8 | R-21 (F-21) | general bug | not for the campaign (solubility does not limit absorption), but the signed record pairs a value with another medium's pH — the owner decides whether this is a T30 row |
| (held) S2's escalation | R-28 (F-43) | science (FS) | already held for the fitting strategist (T56, T57): no new row |

Not T30 blockers, although the recheck listed them as likely: F-04/F-06 (the signed MAP names FDA from the brief),
F-13 (no false conflict blocks the send), F-19 (Start's items are in the room now), F-28 (a workaround exists),
F-29/F-30 (Reject closes them).

## Counts

30 entries: 29 findings and 1 confirmation of a fix (R-13). By primary label: **general bug 22**, **plan gap 4**,
**science 3** (R-22, R-23 and R-25 also carry a science part). T30 blockers proposed: **5** (A–E, E for the owner to
decide) plus S2 held for FS.

## For the record
- The walk changed nothing in code. The project `validation-p1-walkthrough-2026-12-10` and its campaign stay on the
  server; the S2 escalation waits, undecided.
- Screenshots were taken at deviceScaleFactor 2 and stored as JPEG; the tall full-page captures (checks) were halved
  to scale 1, the viewport shots kept at scale 2 (26 MB in all).
- Local evidence not committed: the page text captured at each step (`.playwright-mcp/t66-*.json`, ignored).
