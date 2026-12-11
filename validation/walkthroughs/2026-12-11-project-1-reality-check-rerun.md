# T66 re-check: validation project 1 on the server, 2026-12-11 (steps 1–6; stopped at the send)

A re-run of T66 (`docs/tasks/T66.md`), asked by the owner on 2026-12-11 after the UX cleanup (UX-03 … UX-25) and the
T66 blocker rows T68–T72 merged. Same method as `2026-12-10-project-1-reality-check.md`: a first-time user walks
project 1 through the web UI only (Playwright, headed Chrome, viewport 1440 × 900, CSS scale), on the deployed `main`,
nothing fixed during the walk. Every finding is compared with T66's (R-xx); new ones are N-xx. Key:
`validation/projects/01-metformin-vbe/expected/EXPECTED_RESULTS.md`. Screenshots:
`2026-12-11-project-1-reality-check-rerun-screens/`.

**The walk stopped at step 6.** The send is blocked for both arms by "the dose is missing … the salt's molecular weight
is not known", and the room offers no correct way past it (N-01). Steps 7–9 (Inputs after the send, the MAP and its
signature, S0–S2 on PK-Sim) were **not reached**; nothing was sent or signed. The owner chose to write up steps 1–6
now (2026-12-11) rather than wait for T76.

- **Deployed commit (pinned for the walk): `main` @ `3d246b37`** (`.deployed.json`: branch `main`, clean, deployed
  2026-12-11 07:47:11 UTC from a clean clone). It holds T67–T72, T73, T74, T75, T84 and every UX task. The
  coordinator froze deploys for the walk (`c935cfa0`). Before it, the server ran `34b9de13` (deployed 04:36 UTC).
- **CI on that code:** `c935cfa0` (same code; later commits change docs only): every job green except one browser
  test, `dataroom-brief-questions.spec.ts:150` (UX-13 R12), a race in the test (`route.fulfill` after `unroute`), not
  in the product; fixed separately.
- **IQ:** PASS at 07:48 UTC (`iq-20261211T074807Z.json`): main @ 3d246b37 clean, locked files 79/79, ospsuite 12.4.4 +
  parameteridentification 2.2.0, catalog `sha256:4ae49f74…`, PostgreSQL 16.15, Keycloak 26.7.5, API and web up.
- **Engine:** real PK-Sim, `MODELER_ENGINE_COMMAND="Rscript …/services/engine-worker/r/run_job.R"` (the running API's
  environment). Not used: the walk stopped before any simulation.
- **Agents' model:** `MODELER_LLM_PROVIDER=litellm`, `MODELER_LLM_MODEL=qwen-coder` (the running API's environment,
  read over ssh; still not visible in the UI, R-02).
- **Project:** `validation-p1-rerun-2026-12-11`, created 07:53:33 UTC on Start from proposal: the 12 files of
  `client-delivery/HGL-MET-101 data package/` (not the zip), drug "metformin hydrochloride", the technical request
  marked Proposal, no Context. The owner signed in; the chat never typed, stored or sent a password, and kept no
  session file.

Types and labels as T66: **blocker** · **wrong data** · **confusing** · **missing** · **cosmetic**; **plan gap** ·
**general bug** · **science**. **T30?** = whether it blocks T30.

---

## The walk, step by step

| Time (UTC) | T66 step | Where | What happened | Screenshot |
|---|---|---|---|---|
| 07:48 | — | sign-in, Home | the owner signed in; Home: 6 projects, "Risk across programs" all medium (R-27) | `00`, `01` |
| 07:49 | — | /admin/models | "There is no page here" (R-02) | `02` |
| 07:52 | 1 | Start from proposal | 12 files dropped; "No file is marked Proposal"; the button waits for a Proposal mark (R-03); then "1 read for the brief · 11 to the Data room" (R-04) | `03`–`05` |
| 07:53:33–~07:57 | 2 | Data room run | no estimate before (R-05); 11 read (1 OCR page), question drafted, 10 sorted (10 from an earlier run), 9 of 9 extracted, 6 checked, 15 values proposed, 22 checked publicly; about 3.5 min, most answers from frozen readings (T73); no duration or cost after | `06`, `07` |
| 07:57–07:59 | 3 | every room section | read against the key (below) | `07`–`21` |
| 07:59 | 4 | slot map → Accept ×13 | all suggested values accepted: MW 129.16, log P −1.43, fu 1, solubility 350, dose 389.9288 mg free base, oral, 1 dose, population slots | `22`, `23` |
| 07:59 | 4 | Clinical Study Design → Exclude a subject by hand | subject 7, whole study, "vomited 1.2 h after the test tablet in period 2" → sets 22 | `24`, `25` |
| 07:59–08:00 | 4 | decisions ×7 (suggestions) | applications, dose basis salt, reference solubility (water), releases ×2, analysis set (22), media pH | `26`, `27` |
| 08:00–08:04 | 5 | Question section | card: FDA typed into "For whom", saved and confirmed; "Confirm all 12 drafts"; model risk saved **high** (the agent's suggestion, as T66); two open questions answered (BCS, enterohepatic) → "Start done" | `28`–`31` |
| 08:05 | 6 | send | blocked: solubility without pH; changed to "> 300 mg/mL pH 6.8" + bound 300 mg/mL; then blocked by the dose (both arms) and by the solubility's two writers | `32`–`34` |
| 08:06 | — | Inputs (before the send) | reachable; 4 to settle (EHC, GFR ×2, pKa), "no observed data confirmed yet" | `35` |

---

## What changed since T66: the T30 blocker rows on the server

| Row | Task | On the server today | Findings |
|---|---|---|---|
| A · analysis set | T68 | **Works as built.** No silent "Client's PK set" any more: a blocking Check says the CSR's statistical set and excluded subjects were not read, where to read them (CSR p.1 l.25), and offers **Exclude a subject by hand**. With 007 excluded: dosed 24, completed 23, modeling set **22**, AUC set 22; BE by code on n = 22: Cmax **99.56 %** (91.9–107.8), AUC0-t **98.67 %** (94.18–103.4), AUC0-inf **99.16 %** (94.24–104.3) — the key's values. The room still does not read 007 itself (T76/T77's job), and the BE table now says "no CSR value" in every row (N-02) | R-09, R-18, R-26 → **fixed by hand**; N-02, N-03 |
| B · salt dose | T69 | **The guard works and blocks the send**: no 500 mg reaches PK-Sim. But the room cannot fill the dose: the salt's MW is "not known" although the room holds 165.62 g/mol (N-01). The dose card now shows the accepted base MW (129.2 g/mol; T66 showed the salt's 165.6 as "base") | R-08, R-19, R-24 → **N-01 (blocker)** |
| C · one send | T70 | **not reached** (no send possible) | R-22 → open |
| E · one writer | T71 | **The block works**: "two values are chosen and one is sent: 350 mg/mL in the slot review … and 300 mg/ml in the room". The room's own suggestion is still the water value with no pH (T66 F-21), and the advice sends the user to Inputs, which follows the send (N-04) | R-21 → **partly fixed**; N-04 |
| D · T arm blinded | (SME R33, D2 parked) | not reached: "0 observed datasets will be sent" with no reason given (N-05); model risk saved high as in T66 | R-22 → not judged |

---

## New findings (N-xx)

### N-01 · Step 6 · the send is blocked: the dose card never takes the salt's MW the room has read — **blocker**
- **Screenshot:** `23-room-dose-card-after-accept.jpg`, `26-room-dose-card-after-basis.jpg`, `34-room-send-blocked-by-dose.jpg`
- **Seen:** after the base MW (129.16) and the dose slot (389.9288 mg free base, "factor 0.7799") were accepted and the
  dose basis set to "the salt's", the dose card reads "Molecular weight: base 129.2 g/mol, salt not known · As the free
  base: **not known**", and the send lists, for both arms, "the dose is missing: … the salt's molecular weight is not
  known … Accept the free base's molecular weight in the slot review, or ask the client for both molecular weights; if
  the dose is the free base's, set the dose basis to it". The same card lists "phys.mw: the room's **165.62 g/mol** not
  sent; the value chosen in the slot review … 129.16 g/mol, stands": the room has read the salt's MW but files it as the
  compound's, not the salt's. The file states both on one line ("165.62 g/mol (hydrochloride); 129.16 g/mol (free
  base)"). The room offers no field for the salt's MW; the accepted dose slot (389.93 mg) is not used for the arms.
- **Why no workaround was taken:** the first advice is already done; asking the client is pointless (the file has both);
  the third (dose basis = free base) would send 500 mg as the base — the 28 % overdose T69 exists to stop.
- **Expected (key §1):** 500 mg HCl → **389.9 mg** free base; the send not blocked once the decisions are taken.
- **Type:** blocker · **Label:** general bug (science impact) · **T30?** **yes**: nothing can be sent
- **Likely place:** `pm/dataroom/dosecard.py` (salt MW from the extract stage's MW pair); T76 reads the pair by code
  ("MW 165.62 salt / 129.16 base") — whether T76 or a later T7x wires it into the dose card is the coordinator's call.

### N-02 · Step 3 · the BE table no longer shows the CSR's values; the subtitle still claims it reproduces them
- **Screenshot:** `13-room-observed-pk-and-be-outcome.jpg`, `27-room-observed-n22.jpg`
- **Seen:** "Against the CSR: **no CSR value**" in all six rows, under "Bioequivalence, computed by code — the CSR
  reproduced within 0.5 percentage points". T66 (same files) showed "CSR 99.56 %: differs by −2.01 pp".
- **Expected (key §1):** the CSR's table (99.56 / 98.67 / 99.28 %) beside ours, "reproduced within 0.5 pp".
- **Type:** wrong data · **Label:** general bug (reading not reproducible run to run; F-12's subtitle) · **T30?** no
  (S6 uses the observed BE by code, which is right on n = 22) · **Likely place:** the CSR extraction (T73–T90 scope).

### N-03 · Step 4 · the exclusion form's placeholder is project 1's answer
- **Screenshot:** `24-room-exclude-007-form.jpg`
- **Seen:** "Why it is left out" shows the placeholder "**vomited 1.2 h after the test tablet**" — on every project.
- **Expected:** a neutral example ("for example: vomited within 2 × Tmax; protocol deviation").
- **Type:** confusing · **Label:** general bug · **T30?** no · **Likely place:** the exclusion form in
  `apps/web/components/dataroom/` (Subject flow).

### N-04 · Step 6 · T71's advice points to Inputs, which comes after the send; the room still suggests the pH-less solubility
- **Screenshot:** `32-room-send-before.jpg`, `33-room-ref-solubility-ph68.jpg`, `34-room-send-blocked-by-dose.jpg`
- **Seen:** the suggested reference solubility is "350 mg/mL in Water" (no pH), which blocks ("the reference solubility
  has no pH"). After choosing "> 300 mg/mL pH 6.8" and its bound: "two values are chosen and one is sent … Keep the
  room's: reject the slot review's choice **on Inputs**". The bound decision itself suggests "Do not use it … the dose
  is not known" (it follows N-01). The options repeat media with their values in the name ("Water | 350",
  "Phosphate buffer pH 6.8 | > 300", R-11).
- **Expected (T71's row):** the room suggests only a solubility with its pH; the conflict is settled where it is shown.
- **Type:** confusing / wrong data · **Label:** general bug · **T30?** yes while it blocks the send (with N-01)

### N-05 · Step 6 · "10 inputs and 0 observed datasets will be sent", with no reason
- **Screenshot:** `34-room-send-blocked-by-dose.jpg`
- **Seen:** the arms R and T (N = 22) are on the simulation plan, but the send would carry **0** observed datasets;
  nothing on the card says why (D-15 withheld? no dose?). Inputs: "no observed data confirmed yet".
- **Type:** confusing · **Label:** general bug · **T30?** to confirm once N-01 is fixed (S2 and S6 need the data)

### N-06 · Step 5 · negations tagged as pathways in the disposition
- **Screenshot:** `28-room-question.jpg`
- **Seen:** "Elimination and transport pathways: Excreted unchanged in urine · renal filtration / **no hepatic
  metabolism · hepatic metabolism** / **no biliary excretion · biliary excretion** / renal clearance about 3.5 times
  creatinine clearance … · renal tubular secretion", from the FDA label p.3. The statements are right (R-16's "PMAT …
  gut-wall metabolism" is gone); the tags after "no …" name the pathway the label rules out.
- **Expected:** "no hepatic metabolism" carries no hepatic-metabolism tag (or a "ruled out" mark).
- **Type:** wrong data · **Label:** science · **T30?** no (the model's pathways are set on Inputs)

### N-07 · Step 5 · the brief's open question says the drug substance summary was not uploaded
- **Screenshot:** `28-room-question.jpg`
- **Seen:** "BCS class (as stated): No document states the BCS class of metformin HCl. **The drug substance summary was
  not uploaded.** Should the reviewer supply it?" It was uploaded, to the room (the brief reads only the Proposal, R-04).
- **Type:** wrong data · **Label:** plan gap (the brief does not see the room's files) · **T30?** no

### N-08 · Step 6 · "The inputs changed since they were last checked: check them again" with no link to the check
- **Screenshot:** `34-room-send-blocked-by-dose.jpg`
- **Seen:** the banner and the status strip say "Data waits on you: The inputs changed … check them again"; nothing on
  the page says which check or where to run it.
- **Type:** confusing · **Label:** general bug · **T30?** no

---

## T66's findings, re-checked (steps 1–6)

| R | T66 said | Today (`3d246b37`) | Screenshot |
|---|---|---|---|
| R-01 | server not on main | **closed**: IQ-01 main @ 3d246b37 clean; deployed from a clean clone (nothing untracked shipped) | — |
| R-02 | Admin → Models hidden; run names no model | **confirmed** (model read over ssh: `qwen-coder`) | `02` |
| R-03 | "Nothing to tag", then a required tag | **confirmed** | `04`, `05` |
| R-04 | proposal not a room file; regulator "a data request" | **confirmed**: the card's Approach says "The regulator is not named in the files and is a data request" | `05`, `28` |
| R-05 | no estimate before, no time or cost after | **confirmed**; "finished 11 Dec 2026, 13:26" is local time with no zone | `06`, `07` |
| R-06 | counts disagree | **confirmed**: "11 files read" (header), "10 files read" (Overview), "0 of 7 required inputs filled", "13 values … wait" vs "15 values proposed" | `07`, `17` |
| R-07 | slot map: no quote | **confirmed** (file and page only) | `20` |
| R-08 | dose card: MW 165.6 shown as base | **changed**: base 129.2 (the accepted MW); salt "not known" → N-01 | `23`, `26` |
| R-09 | 007 missed; BE on 23 | **open in the reading, fixed by hand** (T68): manual exclusion → 22 | `25`, `27` |
| R-10 | agreeing values raised as conflicts | **confirmed** (solubility "350 vs > 300", food state, design wording) | `07`, `14` |
| R-11 | solubility media carry their value in the name | **confirmed**: 6 rows for 4 media; "0.1 N HCl · pH 1.2 by convention, not stated" now named (key ✓) | `10` |
| R-12 | Tmax difference in h; batch/strength without unit | **confirmed**: "Tmax · R 2.341 vs 2.382 h: **−1.718 h**"; "Batch 2207", "Strength 500" | `09`, `27` |
| R-13 | NCA: one value not reproduced | **confirmed fixed**: 281 of 282 within 1 %; subject 11 period 1 AUC0-inf 4890 vs 5037 | `13` |
| R-14 | routes 850 / 1000 mg only, no remove | **confirmed** | `28` |
| R-15 | populations and products twice | **confirmed**: products "Site-B tablet (test)" / "Commercial site-A tablet (reference)" from the brief beside the room's two, "The products the proposal names · 4" after confirming; the brief's populations: 0 | `28`, `31` |
| R-16 | "PMAT uptake" as gut-wall metabolism | **closed**: disposition from the FDA label; a new tagging error → N-06 | `28` |
| R-17 | "Chosen by" a user id; evidence ids | **confirmed**: "Chosen by 884d5e4a-…", "ev-sr-1598142fa12a@v2 · phys.mw: fixed value from Other", "-1.43 Log Units" | `22` |
| R-18 | the CSR's 22 not offered | **changed**: "Client's PK set" is gone; 22 reached by excluding 007 by hand (T68) | `25` |
| R-19 | dose card ignores the basis and the MW | **partly**: takes the accepted base MW; "Basis chosen by 884d5e4a-…" twice; free base "not known" → N-01 | `26` |
| R-20 | no regulator field; "Why this tier" empty after save | **confirmed** (both) | `29`, `30` |
| R-21 | suggested solubility blocks; value and pH from two media | **partly fixed** by T71 → N-04 | `32`–`34` |
| R-22 | triple send; T arm blinded; digits masked | **not reached** | — |
| R-23 … R-29 | Inputs after the send, MAP, campaign | **not reached** | — |
| R-27 | project list "medium" for a "high" project | **confirmed** on Home (all six projects medium) | `01` |
| R-30 | F-01, F-02 (address, sign-in wording) | not re-checked (the owner signed in) | — |

The key's problems the room must raise: **PERSONAL_DATA** ✓ (column INITIALS, demographics listing), **LOT_CONFLICT** ✓
(T-2317 in the protocol synopsis, T-2311 elsewhere; also in the drafted Approach), the NCA value ✓, the permeability
guard ✓ ("0.6 × 10⁻⁶ cm/s stays evidence only"); data requests ✓ (B:P ratio, permeability reference compounds, NCA
settings); the cover e-mail "no parser for .eml" ✓.

---

## T30 blockers, proposed for the owner (not added as tasks)

| Proposed | Findings | Label | Why it blocks T30 |
|---|---|---|---|
| **N-01. The dose card takes the salt's MW the room has read**, so a salt dose is converted and the send is reachable without a wrong basis | N-01 (R-08, R-19, R-24) | general bug (science) | no send, no MAP, no campaign; possibly T76's reader wired into `dosecard.py` |
| **N-04. The room's suggested reference solubility carries its pH, and a two-writer conflict is settled where it is shown** | N-04 (R-21) | general bug | the room's own suggestions block the send |

Everything else above is proposed for the tracker's Parked list with its label. R-22 (T70, one send) and D (T arm
blinded) wait for the send.

## Counts
8 new findings (N-01 … N-08): general bug 5, science 1, plan gap 1, general bug with science impact 1 (N-01).
T66's 30 entries, steps 1–6: 3 closed (R-01, R-13, R-16), 4 changed or partly fixed (R-08, R-18, R-19, R-21),
1 fixed by hand (R-09), 14 confirmed, 8 not reached (R-22 … R-29 except R-27, which is confirmed), R-30 not re-checked.
Proposed T30 blockers: 2.

## For the record
- The walk changed nothing in code. The project `validation-p1-rerun-2026-12-11` stays on the server, before the send,
  with the decisions above; it can continue from step 6 once N-01 is fixed and deployed.
- Screenshots: CSS scale (1440 px wide), JPEG quality 70, full page; 16 MB in all.
