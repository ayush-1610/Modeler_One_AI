# Walkthrough — validation project 1 (metformin VBE) through the slot room on the server's PK-Sim, 2026-12-09 (T19)

Task T19 (`docs/tasks/T19.md`): validation project 1 through the slot-first Data room to S2 on real PK-Sim, driven
through the server's web app and API. Nothing was fixed during the walk (no code changes in T19).
Screenshots: `2026-12-09-project-1-server-screens/`.

- **Platform:** the server (`adt-server`), `main` at **`70cd0bf0`** (`.deployed.json`: branch `main`, clean, deployed
  2026-12-09 17:31 UTC by the owner from the Mac). `origin/main` at the start of the walk was `98c9a312`, which differs
  from `70cd0bf0` by one line of `docs/plans/TRACKER.md` only: the server ran `main`'s code, no redeploy was needed.
  Production mode (Keycloak sign-in); the owner signed in; Claude (Opus 5.5) drove the browser (Playwright) and the
  page's own API calls.
- **Engine:** the server's own PK-Sim, ospsuite 12.4.4 (Step 1 gives its identity as the reading and the model sets
  record it).
- **Agents:** the server's settings, not read here (Admin → Models answers 403 to the owner's account); the room's run
  records `anthropic/claude-sonnet-5-5` for every agent, A6 to A10.
- **Project id:** `t19-project-1-server-2026-12-09`; upload: `upload/HGL-MET-101 data package.zip` on Start from
  proposal, drug "metformin hydrochloride", a typed Context. Created 17:39 UTC.

Severity: **MUST** (blocks the focus: S2 on real PK-Sim through the room) · **SHOULD** (wrong or confusing, the flow
goes on) · **PARK** (minor, or outside the focus).

---

## The walk, step by step (room first; every step that needed an old page is marked **OLD PAGE**)

| Time (UTC) | Step | Where | What happened |
|---|---|---|---|
| 17:39 | Upload | Start from proposal | zip + drug + typed Context; no Proposal mark is asked any more ("Nothing to tag"); lands in the Data room |
| 17:39–17:42 | Room run | Data room | 12 files read (1 scanned page by OCR), question card drafted, 11 files sorted (cached), 9 extracted, 7 checked (1 issue), findings written: **3 min 16 s**, every agent `anthropic/claude-sonnet-5-5` |
| 17:45 | Question card | room · Question | confirmed as drafted (`01-room-overview.png`) |
| 17:45 | Applications | room · Question → "Confirm the applications in Decisions" | the link now scrolls to the decision and focuses "Choose the suggestion" (T3-S5 fixed); PBBM, bridging and virtual BE (`02-room-applications-decision.png`) |
| 17:46 | Dose basis | room · Drug Substance Properties | salt (suggested): 500 mg HCl → **389.93 mg free base** (T25 holds) |
| 17:46 | MW "conflict" | room · Simulation Scenarios → Pick one | 165.6 (salt) vs 129.2 (base) from the same line; picked 129.2, reason "the client's own measurement" (T19-M2, T19-S1) |
| 17:47 | Analysis set | room · Observed PK | proposed modeling set, 22 (suggested) |
| 17:47 | Release ×2 | room · In Vitro Release Input | 0.1 N HCl Weibull fits (suggested): R t50 4.39 min, shape 1.09; T t50 3.80 min, shape 1.16 |
| 17:48 | Media pH convention | room · Dissolution in Other Media | use, labelled "by convention, not stated" |
| 17:52 | Reference solubility | room · Drug Substance Properties | **owner's choice:** "> 300 mg/mL" in phosphate buffer pH 6.8; then the bound decision: use 300 mg/mL, labelled "a lower bound" (dose number 0.0067, T26 rule) |
| 17:53 | Start's 18 items | **OLD PAGE: Start** | the room shows none of them, yet the send waits on all ("Start is not finished"); "Confirm all 13 drafts"; ICH M15 **owner's choice** as T3: influence high, consequence medium → risk high (1.25-fold, internal \|PE\| ≤ 10 %), each kept with a reason; EHC question answered "not applicable" |
| 17:55 | Open question q6 (modality) | **API** (Start's own Answer endpoint) | Start says "1 thing still needs you, marked in red above" and shows nothing (T19-M3) |
| 17:57 | Send | room · Simulation Scenarios | `pub-20261209T175734Z-933992`: 14 inputs, 2 datasets, reason "A first model to start from", signed by the owner (step-up, signature `d2e00bb2…`) (`03-room-send-ready.png`) |
| 17:58 | Slot map after the send | room · Model inputs by building block | 6 matched, 1 assumed (MW), 19 empty, 18 PK-Sim default; no slot candidate before the send (T19-M1) |
| 17:59 | Literature values | **OLD PAGE: Inputs** (its decide endpoint) | rejected with reasons: GFR fraction "3.5 × creatinine clearance" ×2 and EHC 0 (ZITUVIMET combination label), intestinal permeability "5.8 cm/min" (quote: 5.80 × 10⁻⁸), PubChem pKa 12.4 (duplicate) |
| 18:00 | GFR fraction 4.25 | **OLD PAGE: Inputs** | entered as an **assumption**: the client's file cannot be cited on Inputs (T19-S5); derivation in the title (CLr 510 mL/min and fu 1.0 from the client's summary, GFR 120 mL/min assumed) |
| 18:01 | Population, sex, meal (R, T) | **OLD PAGE: Inputs** | the room's proposals confirmed: European ICRP 2002, female (12 women, 10 men in the modeling set), standard meal at 4 h and 10 h |
| 18:01 | Readiness | Inputs | "every pathway placeable" fails: the MW has no unit (T19-M2) |
| 18:02 | MW again, with its unit | **API** (the room's own Enter endpoint) | `phys.mw` = 129.16 g/mol entered with the reason |
| 18:02 | Send again | room · Simulation Scenarios | `pub-20261209T180211Z-c93568`: 1 input (MW), 1 superseded, reason "Sent again after a change", signature `6dafaa54…` (made in the owner's name under the 17:57 step-up, still within its window: no second identity prompt); Inputs **ready** (readiness v10) |
| 18:03 | Kidney read, first try | Review & sign · The estimation plan | **refused**: "the plan has open rule violations: vbe-crossover: TEST formulation …: not given; …" (7, the VBE inputs never defaulted) |
| 18:03 | VBE design | Review & sign · Applications | "Use the Data room's values" (TEST site B, REF site A, observed BE AUC_inf GMR 0.9916, Cmax 0.9956, N 22); 24 subjects, 100 trials, seed 20261209, PoS 0.8, `Organism\|Lumen\|Stomach\|Gastric emptying time` CV 30 % (an assumption, named so); validator empty |
| 18:04 | Kidney read (Step 1) | Review & sign · "Read the individuals from PK-Sim" | started 18:04:04, done by 18:04:31; see Step 1 |
| 18:06 | MAP | Review & sign · Approve and Sign | **MAP v1 signed by the owner** (step-up), 18:06:59 UTC, `71d66018dd8b…` (`05-map-signed.png`) |
| 18:07 | Campaign | Review & sign · Run the campaign | `camp_b0b572fbf1ae477e97b0aecd26564ae4`: S0 passed, S1 skipped (no IV), **S2 escalated** at 18:08:16 after 2 rounds (about a minute; the campaign records 39 s elapsed); left at the escalation for the owner (no decision taken) |

## Step 1 — the simulated individuals read from PK-Sim before signing (T37)

**Engine:** the server's own PK-Sim installation (`~/modeler-engine`, set up by T-01; not the published image):
`MODELER_ENGINE_COMMAND="Rscript …/services/engine-worker/r/run_job.R"` (`deploy/server/_env.sh`), ospsuite **12.4.4**,
R 4.6.1, Ubuntu 24.04.5, native x86_64. The reading records `engine_kind: pksim`, `engine: Rscript run_job.R`; the
model sets record `pksim:Rscript run_job.R@catalog:sha256:4ae49f74…` (the harvested catalog's digest, not an image's).

- **First try (18:03): refused**, as the brief foresaw: "the plan has open rule violations: vbe-crossover: TEST
  formulation (a CPF formulation, form.{name}.*): not given; vbe-crossover: Reference (RLD) formulation …: not given;
  … Intra-subject variability …; Subjects per virtual trial …; Virtual trials …; Random seed …; Probability of BE
  success …" (7 errors, the VBE template's inputs that are never defaulted). **Cleared** on Review & sign →
  Applications with the values EXPECTED_RESULTS §4 names (table above). Not a MUST: the page says what is missing and
  takes it; but the read waits on application inputs that have nothing to do with the kidneys (SHOULD T19-S12).
- **Second try (18:04): read.** One engine job built both studies' individual (one individual: European ICRP 2002,
  female, 37.86 y, 68.26 kg):

| Study | GFR | Kidney blood flow | Hematocrit | Renal plasma flow | FF | Ceiling 1 / (FF × fu), fu 1 |
|---|---|---|---|---|---|---|
| HGL-MET-101-R | 0.10735 l/min (107.4 ml/min) | 1.12548 l/min | 0.41 | 664 ml/min | 0.162 | **6.185** |
| HGL-MET-101-T | the same individual | | | | | 6.185 |

- **The GFR-fraction ceiling: 6.185, on the server's PK-Sim (ospsuite 12.4.4).** T37 read 6.96 for the OSP metformin
  individual and 5.97 for the builder's 35-year-old man; this study's individual (a 37.86-year-old woman of 68.26 kg)
  gives 6.185. The estimation plan then proposes `elim.renal.gfr_fraction` start 4.25, bounds **[0, 6.185]** (MS-01
  §2.2), fittable at S1 and S2 (`04-review-gfr-ceiling.png`). UNVERIFIED until the SME signs.

## S2 on the server's PK-Sim

Study HGL-MET-101-R (fitting); acceptance of the signed MAP: within 1.25-fold at high model risk and, for the internal
studies, |PE| ≤ 10 %. The dose in the model: **389.93 mg free base** (T25's fix; T3 dosed 500 mg).

| Round | Action | AUC pred / obs | Cmax pred / obs | t½ pred / obs (min) | AUC GMFE | Cmax GMFE | Verdict |
|---|---|---|---|---|---|---|---|
| 1 | baseline (PK-Sim's calculated permeability) | 1336.63 / 3367.21 (ratio 0.40) | 2.478 / 8.080 (0.31) | 2101.8 / 416.2 | 2.519 | 3.26 | no pass |
| 2 | fit `perm.intestinal` (32 of 32 starts, agree 69 %, objective 3.765) | 3704.07 / 3367.21 (**1.1000**, PE +10.0 %) | 7.792 / 8.080 (0.964) | 1416.9 / 416.2 | 1.10 | 1.037 | no pass: AUC \|PE\| > 10 % |

- **S2 fitted** `perm.intestinal` = **6.08e-7 cm/min** (95 % CI 4.42e-7 to 8.37e-7). T3 (500 mg) fitted 4.53e-7 and
  ended at AUC +11 %, Cmax −5 %: with the right dose the fit moved up and the outcome is the same, AUC +10.0 %.
- **S2 escalated**: "Round 2: causes none found; actions tried fit perm.intestinal; no permitted action left (no
  diagnostic rule matched the round's evidence)". The predicted terminal half-life is **3.4× the observed** (5.1× at
  baseline; the Fit tab shows the predicted profile far too flat, about 4× the observed at 24 h,
  `06-campaign-s2-fit.png`), so elimination (or distribution) is off and the permeability fit compensates for it. The
  GFR fraction is a fit candidate at S2 within [0, 6.185] and was never tried (T19-M4).
- The escalation offers Retry the stage, Accept the best round, or Abort the stage (each signed); none adds a fit
  parameter. **Left for the owner**; nothing was decided in T19.

## Checker and value scorer (on the server, `~/Modeler_One_AI` at `70cd0bf0`)

`uv run python validation/check_project.py --project t19-project-1-server-2026-12-09 --expected …/expected.json`:
**PASS 46 · DIFF 7 · MISSING 3 · NOT REACHED 0** (T3, project b: 41 / 11 / 4).
- DIFF: `substance mw_base` expected 129.16, got [165.62] (T19-S1); S2 ESCALATED (expected PASS); S3–S7 PENDING.
- MISSING: `HGL-MET-101 analyte` (metformin); `problem NCA` (the room shows "the client's NCA is not reproduced" as a
  conflict, not as a raised problem); `Start: proj.agencies` (FDA: Start's question q4 "Which regulatory agencies are
  involved?" stays open while the room's confirmed card says FDA).
- Now PASS where T3 failed: completed 23, statistical 22, NCA time basis actual, NCA values not reproduced 1, BE Cmax,
  AUC0–t, AUC0–inf by code (99.56 / 98.67 / 99.16 %, CIs exact), dose as free base 389.93.

`uv run python -m modeler_project.value_score … --source dataroom --tolerance 0.001`: 1032 scored, **0 found**, 1032
unexpected, 1032 missing, **1029 "missing rows read under other labels"**: every concentration is read with the right
value and time (e.g. 339 ng/mL at 30 min, subject 001, period 1, arm T) but without the study, analyte and matrix the
key joins on (T19-S11). T3 scored 752 found.

## Steps that still need an old page (for T18)

| Step | Old page | Why the room cannot do it today |
|---|---|---|
| The brief's 18 items: 13 drafts to confirm, the ICH M15 ratings (influence, consequence, risk and its reason), the open questions (EHC, modality) | **Start** | the send waits on "Start is not finished: …", but the room's Needs you lists none of these items (T18b/T18c territory) |
| The modality question q6 | **none** (API only) | Start does not show it either (T19-M3) |
| Population, sex and meal template of each study (the room's proposals) | **Inputs** → Populations and individuals | the room says "chosen on Inputs" (decisions `population:`, `sex:`, `meal:` carry `on_inputs: true`) |
| The research agent's literature values (GFR fraction ×2, EHC, intestinal permeability, a PubChem pKa) | **Inputs** → Settle disagreements | the room never shows them; they block "the model can't be built" until settled |
| The elimination pathway (GFR fraction 4.25) | **Inputs** → Compound → Add a value | the room's PK-Sim inputs table has no elimination row and no Enter for it |
| The MW's unit after the Pick | **none** (the room's own Enter endpoint) | the conflict row has Pick one only, no Enter (T19-M2) |

## Findings

### MUST

#### T19-M1 · Slot room · the slot agents never run: a live room has no slot candidates to fill or confirm
- **Evidence:** before the send, `GET /projects/t19-project-1-server-2026-12-09/slots`: catalog 0.5, `has_cpf: false`,
  44 slots, every `review` empty. After the send the map fills only from the CPF: 6 matched, 1 assumed, 19 empty,
  18 PK-Sim default; Administration dose and route stay empty although the study record holds 389.93 mg oral.
- **Cause (read in the code):** `run_compound`, `run_adme`, `run_administration`, `run_events`, `run_population`
  (`ag/slots/*.py`, T14, T16, T39–T41) have no caller outside tests. The API offers only `GET …/slots`,
  `POST …/slots/{id}/choose` and `POST …/slots:verify` (`api/slots_api.py`), and the room's run has the stages read,
  question, triage, extract, check, write. The review queue (T17) and the verifier (T15, T38) have nothing to work on.
- **Expected:** the room's run (or a button) runs the slot agents, so each slot gets its candidate with quote and
  reason, and a person accepts or picks it (T4's "slots filled and confirmed"). Blocks T4's proof; not S2.

#### T19-M2 · Room → model · "Pick one" on a conflict enters the value without its unit: the model cannot be built
- **Evidence:** the MW conflict (165.6 vs 129.2, both from the drug substance summary p. 1, line 6) picked 129.2 on
  Simulation Scenarios. The send carried `phys.mw = 129.16` with no unit (the solubility beside it: `300 mg/ml`).
  Inputs then said "the model can't be built": readiness check "every pathway placeable" failed with "Molecular weight
  must be given in 'g/mol' (got None); convert before building … not placed by the builder".
- **Cause (read in the code):** `apps/web/components/dataroom/work.tsx:188` enters the chosen candidate with that
  candidate's own unit (`acts.enter(r.name, r.label, c.value, c.unit, …)`), and the conflict's "also read" value 129.2
  carries none. A conflict row has no Enter, so no page control can add the unit.
- **Worked around:** `POST …/dataroom/entered` (the room's own Enter endpoint) with `phys.mw` 129.16 `g/mol`, then sent
  again (`pub-20261209T180211Z-c93568`). Inputs became ready.
- **Expected:** a picked value keeps the unit of its row (or of the slot), and a value with no unit never reaches the
  send.

#### T19-M3 · Start · an open question on a scope gate is shown nowhere: Start cannot finish and the send stays blocked
- **Evidence:** after every Start item was confirmed, the send still waited on "Start is not finished: Open question on
  Modality: Please confirm the modality. Metformin is presumably a small molecule, but no document states it.". Start
  said "1 thing still needs you, marked in red above" and showed nothing red, also after a reload and after "Change" on
  What is built.
- **Cause (read in the code):** the question `q6` targets `drug.modality`. Open questions render only in `FieldRow`
  (`components/start/FieldRow.tsx:25`). The modality, PBPK model and site of action are gates (`ScopeGates.tsx`), which
  show `NeedsYou` issues and never a question, and which collapse into "What is built" once all three are supported.
- **Worked around:** `POST /brief/questions/q6` (Start's own Answer endpoint) with the answer "small molecule"; the
  send was then unblocked.
- **Expected:** every open question that blocks is shown where it can be answered.

#### T19-M4 · Campaign · S2 escalates on a 3.4× terminal half-life because the diagnosis does not read it: the GFR fraction is never tried (science)
- **Evidence:** in round 2, AUC ratio 1.1000 (PE +10.0 % > the signed MAP's 10 %), Cmax 0.964, predicted t½ 1416.9 min
  against 416.2 min observed (ratio 3.40; 5.05 at baseline). S2: "causes none found … no permitted action left (no
  diagnostic rule matched the round's evidence)". `elim.renal.gfr_fraction` is an S2 fit candidate within [0, 6.185]
  and was never fitted.
- **Cause (read in the code):** the clearance rule (`dom/diagnostics.py:137-140`) fires only when the t½ ratio and the
  AUC ratio are both outside [0.8, 1.25] in the same direction (`diag_rules.yaml` 0.7: `ratio_high: 1.25`,
  `ratio_low: 0.8`, UNVERIFIED). An AUC that fails only the internal |PE| ≤ 10 % target, inside 1.25-fold, never
  counts as "off", so a stage can fail with no rule able to act.
- **Expected (for the SME and owner, SME-governed ruleset):** the diagnosis reads a terminal half-life far off even
  when the AUC is within 1.25-fold, or matches its "off" threshold to the stage's acceptance. The modeller then gets
  an elimination action (the GFR fraction within its ceiling) before the escalation. Whether the model's flat terminal
  phase is elimination or distribution (a large Vss for a pKa 12.4 cation) is an open science question.
- **The escalation's choices** (Retry the stage / Accept the best round / Abort the stage) do not let a person add a fit
  parameter: today the owner can only retry the same diagnosis or accept round 2.

### SHOULD

- **T19-S1 · Room · the salt's and the base's MW read as two sources that disagree.** "Molecular weight | 165.62 g/mol
  (hydrochloride); 129.16 g/mol" (one line of one file) is a conflict that blocks the send. Pick's reasons (better
  method, the client's own measurement, agreed with the client, the literature) have none for "the salt's vs the
  base's". The 165.6 option shows no source ("—"). The checker reads `mw_base` 165.62 (expected 129.16).
- **T19-S2 · Room · false conflicts in Needs you:** solubility (350 in water vs > 300 in three buffers, four media),
  design ("two-sequence crossover" vs the same design written out), excluded subjects ("014 vs 007": two subjects, two
  reasons), fasting (three wordings of one 10 h fast), healthy (three wordings). The solubility conflict stays after the
  reference solubility is chosen; the Protocol table shows "fasted · Conflict".
- **T19-S3 · Provenance lost:** the MW picked from the client's file reaches the CPF as "entered in the Data room" with
  no source, and the slot map calls it "assumed (129.16 g/mol), not client data" (also on Inputs' readiness). The GFR
  fraction entered on Inputs as an assumption shows as "measured … grade D" in Review & sign's estimation plan.
- **T19-S4 · Room · the stated renal clearance is not read:** Label and Literature PK says "No elimination pathway could
  be derived from the stated clearance, because the total and renal clearances are not given", while the drug substance
  summary states "renal clearance about 510 mL/min (active tubular secretion); not metabolised". The elimination
  pathway is then a data request and an Inputs entry.
- **T19-S5 · Inputs · a Data room file cannot be cited:** Add a value → Source "client report" lists only the library's
  documents (research outputs, the context note, PubChem and ChEMBL extracts), none of the 12 delivered files. A
  client-derived value can only be an assumption or carry a typed "URL" (T3-S14 carries on).
- **T19-S6 · Inputs · values from a combination product's label still offered:** the research agent's GFR fraction
  "3.5 × creatinine clearance" (twice, grades A and B), EHC 0 and fu "38 % bound" come from the ZITUVIMET (sitagliptin
  and metformin HCl) label (`fda-label-zituvimet-20260812.txt`); T43 caught the brand in the room, not on Inputs (T3-S10
  carries on). The fu is **the other drug's**: its quote is "The fraction of sitagliptin reversibly bound to plasma
  proteins is low (38%)", proposed for metformin as fu 0.62 (`ev-60d6bb27fb`, still PROPOSED, not in the model: the
  client's fu 1 is). The GFR and EHC values were rejected with reasons in T19; the fu was left as found.
- **T19-S7 · Inputs · a literature permeability lost its exponent:** "Intestinal permeability 5.8 cm/min" from the quote
  "Intestinal permeability (transcellular) | cm/min | 5.80 × 10−8 | optimized" (Zhao et al. 2025, a metformin-glyburide
  fixed-dose PBBM); flagged out of range, never sent; rejected.
- **T19-S8 · Inputs · EHC 0 flagged "Outside the physically possible range (above 0, at most 1)"**, where T34 accepts
  an EHC of 0.
- **T19-S9 · Signatures · the dialog says the password is asked "every time"**, but a signature within 300 s of a
  step-up uses it (`auth.py:24`, `STEP_UP_MAX_AGE_S = 300`, decision D10): the second send (18:02:11, 281 s after the
  17:57 step-up) was signed in the owner's name with no prompt. The behaviour is the design. The wording should say it,
  or the design be checked against 21 CFR 11.200(a)(1) (for the security review).
- **T19-S10 · Room · the Tmax difference is a percent shown in hours:** Observed PK, "Tmax · R 2.341 h vs 2.382 h,
  difference −1.718 h" (it is −1.72 %).
- **T19-S11 · Value scorer · 0 of 1032 found:** the room reads every concentration right, but the scored values carry no
  study, analyte or matrix (1029 rows "read under other labels"; the checker's analyte is MISSING). T3 scored 752 found.
- **T19-S12 · Review & sign · the kidney read waits on unrelated violations:** the GFR-fraction ceiling is refused until
  the VBE application's inputs (trial size, seed, PoS, variability) are given; they have nothing to do with the
  individuals' kidneys.
- **T19-S13 · Start · the regulator is asked again:** Start's open questions q4 "Which regulatory agencies are
  involved?" and q5 (the client) stay open although the room's confirmed card states FDA (checker: `Start:
  proj.agencies` MISSING).

### PARK

- **T19-P1 · Room · duplicated solubility options:** the Reference solubility decision offers 8 options for 4
  measurements ("350 mg/mL in Water" and "350 mg/mL in Water | 350", …) (T3-P2 carries on).
- **T19-P2 · Room · `?section=decisions` opens Clinical Study Design**, which holds no decision.
- **T19-P3 · Start · "confirmed by 884d5e4a-…"**: the person's id, not their name.
- **T19-P4 · Room · each release decision's evidence repeats one cell three times** (B23 for R, B6 for T) instead of
  each profile's own.
- **T19-P5 · Review & sign · Credibility shows a "Model risk (ICH M15): not set" control** while the MAP carries high,
  as set at Start.
- **T19-P6 · Start · the scenarios drafted from the room show an empty dose** (the room sends 389.93 mg).
- **T19-P7 · Room · the second pKa (2.8) stays "Missing" with no type** on the PK-Sim inputs table (not sent, not
  blocking).
