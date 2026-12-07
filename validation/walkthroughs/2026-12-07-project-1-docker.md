# Walkthrough — validation project 1 (metformin VBE) on the Mac's Docker PK-Sim, 2026-12-07 (T3)

Task T3 (`docs/tasks/T3.md`): the Data-room e2e on real PK-Sim, then validation project 1 through every step in the
web app, run locally on the owner's Mac. Nothing was fixed during the walk (no code changes in T3).
Screenshots: `2026-12-07-project-1-docker-screens/`.

**Engine, for every number below:** the Mac's Docker image `modeler-engine:ospsuite-12.4.4`, image id
`sha256:5f975ec405be25bb4dffe387c2384485634dd865074138b83b9ff9f1fd9b7e9d`, built 2026-12-07 15:38 UTC from `main`
`327eb155` (ospsuite 12.4.4, R 4.6.1, Ubuntu 24.04, linux/amd64 emulated on an arm64 Mac by Docker Desktop: 10 CPUs,
8 GB). Real PK-Sim, but **not the qualified, digest-pinned production image (T-12)**: development evidence only.

- Platform: `main` at `327eb155`, local API (127.0.0.1:8000) and web (`next start`, 127.0.0.1:3000),
  `MODELER_DEV_AUTH=1` (DEV sign-in: its signatures are the DEV verifier's step-up, **not** Part 11 signatures),
  `MODELER_FIT_WORKERS=2`, data in `~/modeler-local/t3-2026-12-07/`.
- Agents: GroqCloud `openai/gpt-oss-120b` for every agent (the GUIDE's free preset; project 1 is synthetic), from
  `~/.modeler-secrets.env` (filled by the owner).
- Project id: `t3-project-1-docker-2026-12-07`; upload: `upload/HGL-MET-101 data package.zip` on Start, drug
  "metformin hydrochloride", a typed Context (the zip cannot be marked Proposal).
- Tester: Claude (Opus 5.5) driving the browser (Playwright); the owner signs.

Severity: **MUST** (blocks the focus: the campaign on real PK-Sim with results in the web app) · **SHOULD** (wrong or
confusing, the flow goes on) · **PARK** (minor, or outside the focus).

---

## Step 2 — the Data-room e2e on Docker PK-Sim

`E2E_ENGINE_COMMAND="bash $PWD/deploy/dev/docker_engine.sh" npm --prefix apps/web run e2e -- e2e/dataroom-to-map.spec.ts --trace off`
(with `PLAYWRIGHT_CHROMIUM_EXECUTABLE` = the Mac's Chrome: Playwright's own browser is not installed here).

**Result: failed at the campaign's wait (spec line 239), every step before it passed.** The spec waits 8 min for the
campaign to end; on this engine it was still `running` (S0 passed, S1 skipped, S2 in round 3) and the servers stopped
with the test. The campaign cannot be resumed after a restart (it stays `RUNNING` in `campaigns.json`).

| S2 round (Exampleamide, the e2e's made-up drug) | Action | AUC GMFE | Cmax GMFE | Verdict |
|---|---|---|---|---|
| 1 | baseline | 34.35 | 45.16 | no pass |
| 2 | fit `elim.hepatic.total.plasma_clearance` (32 of 32 starts, starts agree 97 %, estimate 20.88) | 5.23 | 11.74 | no pass |
| 3 | started 21:22, cut off with the test | — | — | — |

Timing (Mac Docker engine): S0–S1 and round 1 about 1 min; round 2's parameter identification (32 starts, 2 workers)
6.6 min. S2's notes: "Fit candidates the diagnosis may use at S2: perm.intestinal, phys.solubility.ref,
elim.hepatic.total.plasma_clearance".

- **S2 fits `perm.intestinal` and ends without escalating?** Not shown: the diagnosis chose hepatic clearance in round
  2, and round 3 never finished. The question moves to the project-1 walk below (no time limit there).
- **Calculated permeability (Exampleamide, logP 2.1, not metformin):** PK-Sim's formula value read from the round-1
  and round-3 simulations: `Exampleamide|Intestinal permeability (transcellular)` = 3.417e-7 dm/min =
  **3.42e-6 cm/min**, inside [1e-7, 1e-2] cm/min. Inputs shows it as "calculated by PK-Sim" with no number
  (`00-e2e-inputs-calculated-permeability.png`). Metformin's value: see the walk.

Environment fixes needed before the e2e ran at all on this Mac (no code changed): a stale `apps/web/.next/dev/types`
(2026-10-19) broke `next build`'s type check (moved aside); `apps/web/node_modules` held Next.js 16.4.0 where the lock
pins 16.4.6, and Next refused to build with a security-advisory notice (`npm ci` fixed it).

---

## Step 3 — project 1 in the web app

Two projects from the same zip:
- **a** `t3-project-1-docker-2026-12-07` (15:55 UTC): the room on Groq, then Claude after Groq's daily limit
  (A6 question and A7 triage on `groq/openai/gpt-oss-120b`; A8 extraction 2 files on Groq, 7 on
  `anthropic/claude-opus-5-5`; A9 checks and A10 writing on `claude-opus-5-5`). Stopped at the send: an entered
  reference solubility left it blocked for good (T3-M1).
- **b** `t3-project-1-docker-2026-12-07-b` (18:09 UTC): every agent on `anthropic/claude-opus-5-5` (effort medium,
  fallback `claude-sonnet-5-5`), from `~/.modeler-secrets.env` (changed by the owner).

**Result (project b): the campaign ran on real PK-Sim (Mac Docker image) and its results show in the web app, but it
did not complete: S2 escalated, and the owner aborted it (signed) because of the salt dose (T3-M6).**

| Step | Project b | Screenshot |
|---|---|---|
| Upload (Start from proposal) | zip + typed Context; 12 files read, 1 scanned page by OCR | `01`, `02` |
| Data room | all agents on Claude; question card drafted and confirmed; decisions taken on the page; reference solubility "> 300 mg/mL in 0.1 N HCl" (pH 1.2 by convention, owner's choice, T3-M2) | `12-b-room-done.png` |
| Slot gap view | read on project a (9 gaps before the send) | `09-room-slot-gap-view.png` |
| Start | 13 drafts confirmed; M15 as drafted: influence high, consequence medium, risk high; BCS and EHC questions answered | `13-b-start.png` |
| Send | `pub-20261207T182149Z-2960d6`: 13 inputs, 2 datasets, signed DEV "Dev User · Reviewed" | `14-b-send.png` |
| Inputs | reference solubility 300 mg/mL (owner); GFR fraction 4.25 (the key's value); label values rejected with reasons; both studies' proposals confirmed (European ICRP 2002, female, standard meal) | `15`–`19` |
| Review & sign | VBE design: TEST site B, REF site A, 24 subjects × 100 trials, seed 20261207, PoS 0.8, gastric emptying CV 30 % (an assumption, named so); validator empty; **MAP v1 signed by the owner** (`325b05b8a9ed…`, DEV step-up) | `20`, `21` |
| Campaign | `camp_49b8f66b84c6417aa513b2856797d796`: S0 passed, S1 skipped (no IV), **S2 escalated** after 2 rounds in 5 min 22 s, **aborted by the owner** (signed) | `22`–`24` |

**S2 on the Mac Docker PK-Sim** (study HGL-MET-101-R, fitting; acceptance: within 1.25-fold and, for internal studies,
|PE| ≤ 10 % at high model risk):

| Round | Action | AUC pred / obs | Cmax pred / obs | AUC GMFE | Cmax GMFE | Verdict |
|---|---|---|---|---|---|---|
| 1 | baseline (PK-Sim's calculated permeability) | 1713.95 / 3367.21 | 3.178 / 8.080 | 1.965 | 2.542 | no pass |
| 2 | fit `perm.intestinal` (32 of 32 starts, agree 66 %, objective 4.047) | 3748.69 / 3367.21 | 7.695 / 8.080 | 1.113 | 1.050 | no pass: AUC PE +11 % > 10 % |

- **Metformin's calculated permeability** (PK-Sim formula, round 1): 1.87481e-08 dm/min = **1.87e-7 cm/min**, inside
  [1e-7, 1e-2] cm/min, near its lower end. **S2 fitted** `perm.intestinal` = **4.53e-7 cm/min** (95 % CI 3.33e-7 to
  6.17e-7). So T1's change works on real PK-Sim: the diagnosis fits the permeability, and S2 moved from 2.0/2.5-fold to
  1.11/1.05. S2 still escalated ("no diagnostic rule matched the round's evidence"): the AUC is 11 % high.
- **The dose in the simulation**: `Events|HGL-MET-101-R protocol|…|Application_1|ProtocolSchemaItem|Dose` = 5e-04 kg
  (500 mg) of a compound of MW 129.16 g/mol: 500 mg of free base for a 389.9 mg dose (T3-M6). The fitted permeability
  compensates a 1.28× dose error, which is why the owner aborted S2 rather than accept round 2.
- The round's model set records the engine as `pksim:bash docker_engine.sh@sha256:0000…`: no image digest (the Mac
  image is not the qualified one).
- Correcting the dose through a user's path: none. The room's dose card and the study card (Inputs → Clinical studies,
  "Dose (mg) 500") have no control; the only route is to leave the client's datasets out and type both mean profiles in
  again with another dose, which replaces the client's data rather than correcting it. Not done (owner's rule).

**Checker** (`check_project.py --root ~/modeler-local/t3-2026-12-07/read-root`, project b): **PASS 41 · DIFF 11 ·
MISSING 4**. DIFF: set completed 22 (23), client's statistical set 1 (22), NCA time basis nominal (actual), NCA values
not reproduced 15 (1), dose as free base 500.0 (389.9), S2 ABORTED (PASS), S3–S7 PENDING. MISSING: BE Cmax, AUC0-t,
AUC0-inf by code; problem NCA. **Value scorer** (`--source dataroom`): 1032 scored, **752 found, 0 wrong value,
3 wrong unit, 277 missing** (277 unexpected).

Agent permissions: the local company `dev` starts in-house only; GroqCloud and then the Claude API were recorded for it
(owner's approval, local store only, audited, ending 2026-12-08) through `DataPermissions.set`, as the DEV sign-in cannot
open Admin (T3-S1).

## Findings

### MUST

#### T3-M1 · Send · an entered reference solubility blocks the send for good (project a)
- **Evidence:** project a, after entering `phys.solubility.ref` = 300 mg/mL (owner's value) through
  `POST …/dataroom/entered` (the endpoint the page's own Enter form calls): `GET …/dataroom/publication` answers
  `blocked: ["the reference solubility has no pH: choose a solubility with its pH, or enter the pH"]`; entering
  `phys.solubility.ref_ph` = 1.2 the same way changes nothing. The send of project a cannot be made again.
- **Cause (read in the code):** `assemble.py:1615-1620`: an entered COMPOUND key is written as its row and `continue`s,
  so the solubility branch that also writes the Reference pH row (`:1625-1637`) never runs; an entered
  `phys.solubility.ref_ph` is never read (entered values are read only for the `COMPOUND` keys, `:113-119`), while
  `publish.py:669-670` requires the pH row. Entered values cannot be withdrawn (`store.py:349-362`: latest per key, no
  removal).
- **Expected:** entering a solubility keeps (or asks for) its pH; an entered pH is read; a person can withdraw an entry.

#### T3-M2 · Send · a solubility the files state in water with no pH cannot reach the send
- **Cause (read in the code):** the room has no pH choice for it (the only pH decision is the convention for media
  named without one, `MEDIA_CONVENTION`), and an entered `phys.solubility.ref_ph` is never read (`assemble.py:113-119`,
  `:1616`: entered values are read only for the `COMPOUND` keys); `publish.py:669-670` then blocks the send.
- **Screenshot:** `06-room-substance.png`, `11-room-scenarios-inputs.png`
- **Evidence:** the delivery states 350 mg/mL in water with no pH (Drug substance summary, Table 2, "Water 350",
  37 °C) and "> 300 mg/mL" at 0.1 N HCl / pH 4.5 / pH 6.8. Choosing water (the suggestion) blocks the send ("the
  reference solubility has no pH"); the Reference pH row has no Enter ("Follows a decision in Decisions"); a chosen
  decision has no control to change it; a "> 300" row is sent as **no value** (status `missing`, nothing blocks: the
  send would go without a solubility). Project b takes the one way through: 0.1 N HCl (pH 1.2 by convention), its value
  entered on Inputs (owner's choice).
- **Expected:** the person can enter the pH of a chosen solubility, or use a lower bound as a value, labelled.

#### T3-M3 · Send · a pKa "conflict" blocks the send and the page cannot settle it
- **Screenshot:** `07-room-pka-conflict.png`, `11-room-scenarios-inputs.png`
- **Evidence:** blocked: "pKa (basic): the sources disagree; choose one (enter it) before sending". The file states
  "pKa 12.4 (strongly basic biguanide); a second pKa of 2.8": two pKa of one drug, read as `phys.pka.base.0` = 12.4 and
  `phys.pka.base.1` = 2.8 and flagged as disagreeing sources. The conflict rows have no Enter (only missing rows do), the
  overview's Settle opens the section with no control. Worked around through `POST …/dataroom/entered`
  (`phys.pka.base.0` = 12.4, the answer key's value).
- **Expected:** two stated pKa are two values, not a conflict; a conflict that blocks the send has a control to settle it.

#### T3-M4 · Send · the study's arms are tied to no product, and the page cannot tie them
- **Screenshot:** `11-room-scenarios-inputs.png`
- **Evidence:** blocked: "HGL-MET-101 arm R: its product is not known (Hydrochloride Tablets USP 500 mg (site A,)" and
  "arm T: … (Metformin Hydrochloride Tablets USP 500)". The arms' words are cut short, and with the card's products named
  as a user names them ("Metformin HCl 500 mg tablet, site B" / "…, site A (commercial)") the matching
  (`assemble.py:563-585`, `named_in`, `_set_apart`) ties neither (checked by calling them). Simulation Scenarios then
  plans the arms as two extra formulations and the card's products as "dissolution only". No page control ties an arm
  to a product. Worked around by naming the card's products "T Metformin HCl 500 mg tablet" and
  "R Metformin HCl 500 mg tablet site A" (the arm code sets each apart).
- **Expected:** the arms' full words are read (the CSR's treatment lines), and a person can tie an arm to a product.

#### T3-M5 · Data room · batch R-2207 (site A, reference) suggested as the site-B test tablet
- **Screenshot:** `05-room-decisions.png`
- **Evidence:** decision "Product of batch R-2207": suggested "Metformin HCl 500 mg tablet, site B (test)", reason
  "the batch's label ('Metformin Hydrochloride Tablets USP 500 mg (site A, commercial) R-2207') names no product of the
  card: proposed, its first product; check it". The label says site A; the default is the first product, the wrong
  one. Accepting the suggestion sends the reference's dissolution as the test's release. The person chose site A.
- **Expected:** match "site A"/"site B" (or the role) to the card's products, or suggest nothing.

#### T3-M6 · Data room · the dose card gives PK-Sim the salt dose as the free base (science)
- **Screenshot:** `06-room-substance.png` (Dose in both bases), `09-room-slot-gap-view.png`
- **Evidence:** "As written: One tablet of 500 mg metformin hydrochloride (as the free base, salt: hydrochloride) …
  As the free base (what PK-Sim is given): **500 mg**; as the salt: 641.1 mg". The answer key: 500 mg is the
  hydrochloride, **389.9 mg** free base. PK-Sim would get 1.28× the dose (F-31 of 2026-12-04 in a new form). The gap
  view also shows the CPF before the send holding "Molecular weight (free base) 165.62 g/mol" (the salt's, from a
  database); the send itself carries 129.16. Project b (all agents on Claude) gives the same: dose card
  `basis: base, dose_as_base_mg: 500.0`, while the line it cites reads "One tablet of 500 mg metformin hydrochloride
  (equivalent to 390 mg metformin)" (CSR synopsis p. 1, line 16); Review & sign shows both datasets "oral · 500 mg".
- **On real PK-Sim (Mac Docker image, project b):** the simulation doses 500 mg (`ProtocolSchemaItem|Dose` = 5e-04 kg)
  of MW 129.16; S2 round 2 fitted `perm.intestinal` 4.53e-7 cm/min against PK-Sim's calculated 1.87e-7, giving AUC
  +11 % and Cmax −5 %; the owner aborted S2 (signed): the fit compensates the dose error. No user path corrects the dose.
- **Expected:** "500 mg metformin hydrochloride" is the salt; the free-base dose is 389.9 mg.

### SHOULD

- **T3-S1 · Setup · the DEV sign-in cannot open Admin.** `DevVerifier` holds viewer/curator/reviewer, Admin needs
  `modeler-admin` (`auth.py:100`, `admin_api.py:68`): a local run cannot store a provider key, choose models, or record
  a company's data permission. Every local company starts in-house only, so the room pauses at A6 ("this company's files
  may not be sent to GroqCloud", `03-room-paused-no-model.png`). Recorded here through `DataPermissions.set` directly.
- **T3-S2 · Agents · the free preset cannot read one project in a day.** GroqCloud `gpt-oss-120b` stops at 200,000
  tokens a day: project a's question, triage and 2 of 9 extractions took 133,779 tokens (question 28.5k, triage 36.4k,
  extraction 68.9k), then the run paused ("its daily limit was spent"). GUIDE.md offers the free preset for this set.
- **T3-S3 · Agents · A6 on gpt-oss-120b drafted no question card** ("INCOMPLETE: stopped after 8 turns"; steps show
  "Failed to parse tool call arguments as JSON"), and A7 left 1 of 11 files unsorted. On Claude (project b) both worked.
- **T3-S4 · Start from proposal · a zip cannot be marked Proposal** (`02-start-zip-needs-context.png`): "Nothing to tag"
  above a disabled button asking to mark the proposal or type Context (F-03 of 2026-12-04, still open); the button says
  "You go to Start" and opens the Data room.
- **T3-S5 · Data room · "Confirm the applications in Decisions" leads nowhere**: `?section=decisions` opens Clinical
  Study Design; the decision cards sit at the end of each section, with no Decisions entry in the rail.
- **T3-S6 · Data room · analysis sets miscounted** (both projects, `05-room-decisions.png`): "Client's statistical set:
  1 subjects" (key: 22), "Completed: 22" (key: 23); project a's vomiting flag says subject 7 period 1, the CSR period 2.
- **T3-S7 · Data room · the client's NCA "not reproduced" 13 times** (project a; 12 in project b, "under every NCA
  setting tried"); the key has one typing error (subject 011, period 1, AUC0-inf 5037.2 vs 4890.5).
- **T3-S8 · Data room · the reference BE GMRs differ from the key**: Review & sign takes AUCinf 0.9896 and Cmax 0.9915
  from the room; the key's BE by code gives AUC0-inf 99.16 % and Cmax 99.56 % (CSR 99.28 / 99.56).
- **T3-S9 · Data room · Caco-2 permeability "6 cm/s"** (project a Values, `06-room-substance.png`) for "0.6 x 10^-6
  cm/s": exponent and decimal lost (it is guarded and never sent; project b: "not one number as written").
- **T3-S10 · Data room · the CPF before the send holds literature values that disagree with the client's**: gap view
  (project a, `09-room-slot-gap-view.png`) "Fraction unbound 0.62 · literature" where the file states 1.0, and the
  salt MW as "Molecular weight (free base)". Inputs offers label values of a combination product (ZITUVIMET: fe 90 %,
  fm 0, EHC 0, renal CL 3.5 × CrCL) to settle, as on 2026-12-04 (F-30).
- **T3-S11 · Data room · "37 C in Medium" offered as a reference solubility** (project b): the table's header read as a
  value.
- **T3-S12 · Data room · "Send to the model" is at the bottom of Simulation Scenarios** only; nothing on the Overview
  leads there.
- **T3-S13 · Start · the brief's agent does not see the delivery**: "Does the technical request (in the zip, not
  uploaded) give one [BCS class]?", while the drug substance summary states BCS class III.
- **T3-S14 · Inputs · a client report needs a DOI or URL** ("Give the source's DOI or URL, or call it an assumption"):
  a client's PDF has neither; the file path was typed. EHC 0 is still refused ("a fraction must be in (0, 1]", F-30).
- **T3-S15 · Inputs, Review & sign · slow pages**: "Reading the page from the API" for more than 30 s on each load.
- **T3-S16 · e2e · the Data-room e2e cannot pass on the Mac's Docker engine**: it waits 8 min for the campaign, which
  needs longer (S2's round 2 alone 6.6 min); a campaign left `RUNNING` by a stopped API is never resumed.
- **T3-S17 · Inputs · the calculated permeability shows no number** ("calculated by PK-Sim", value "–"): the user cannot
  check it against [1e-7, 1e-2] cm/min without opening the simulation file.

### PARK

- **T3-P1 · Mac environment**: a stale `apps/web/.next/dev/types` (2026-10-19) failed `next build`'s type check;
  `node_modules` held Next.js 16.4.0 against the lock's 16.4.6, and Next refused to build with a security notice
  (`npm ci` fixed it); Playwright's own browser was not installed (the Mac's Chrome was used).
- **T3-P2 · Data room · duplicated solubility rows** ("Water | 350", "0.1 N HCl | > 300", project a).
- **T3-P3 · MAP · a fed limitation for a fasted-only question** ("A fed parameter would need fitting but no fed study
  is available").
- **T3-P4 · Inputs · "pKa: acidic or basic?" for PubChem's 12.4** after the client's 12.4 (basic) is in the model;
  rejected as a duplicate (Save would not close it on 2026-12-04, F-30).

