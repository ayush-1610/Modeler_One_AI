# FS tracker: Fitting strategist

Owned by the chat "FS: Fitting strategist coordinator" (owner, 2026-12-09). It owns this file,
`docs/plans/FS_FITTING_STRATEGIST.md`, `docs/tasks/FS-*.md`, `docs/research/fitting-patterns/` and
`validation/benchmark/`. FS uses only FS-numbers; its task chats are named "FS-xx: …" on short `fs/…` branches merged
into `main`. It never edits `docs/plans/TRACKER.md` or T-rows. The Data room coordinator never edits this file.

Links to the Data room tracker (read only from here): T30 waits for FS; T56, T57 and project 1's S2 (escalated, not
aborted) are held until FS decides.

## Rows

Separate workstream (owner, 2026-12-09): Modeler One does a modeller's parameter-identification loop, within biology,
physiology, regulatory, project, model and applicant context, with guardrails and the owner's approval at each step.
Planning first; it does not change the Data room rows or queue. T30 waits for FS. Plan: `docs/plans/FS_FITTING_STRATEGIST.md`.
Inputs: `docs/research/fitting-patterns/`. Held until FS decides: T56, T57, and project 1's S2 (left escalated, not aborted).

| ID | What | Status | Needs | Who / model | Touches | Done when | Notes |
|---|---|---|---|---|---|---|---|
| FS-00 | Brainstorm: how a modeller does PI and fitting, parts A–J; propose the FS build rows | done (owner, 2026-12-11): answered by the design `docs/plans/2026-12-11-fitting-strategist-design.md` (brainstormed in the T66 chat, approved `3adab4e0`); build rows FS-10 to FS-27 | — | coordinator / Opus | `docs/plans/FS_FITTING_STRATEGIST.md`, `docs/research/fitting-patterns/` | parts A–J written and shown; every build row `FS-01…` proposed | `docs/tasks/FS-00.md`; batch 01 (MID3 supplement) received 2026-12-09: an index, no case; waiting for full-text papers |
| FS-01 | Case folder layout, case record and pass-criteria schema with a validator; criteria frozen by hash before any run | done (merged into `main` 2026-12-09) | — | Sonnet / normal | `docs/research/fitting-patterns/cases/README.md`, `validation/benchmark/`, `tests/validation/` | a sample case validates; a changed `criteria.yaml` after freezing fails the check | `docs/tasks/FS-01.md`; `validate_case.py` (+ `--freeze`), 15 tests on a placeholder fixture. Open: `criteria_changes` approval is self-declared (no owner identity in the repo) |
| FS-02 | Case extraction, one row per batch of the owner's papers: each case into `case.yaml` with page / figure refs, data CSVs, a blinded `answer/`; UNVERIFIED until the owner or SME confirms | batch 1 (C101/C102) on `main`; follow-up done 2026-12-11 (branch `fs/02-c101-followup`): roles per the owner (fasted tablets and fed 10 mg = development, fed 20 mg = C102 evaluation; no `IR/XR`), `pe_limit_pct: 10` criteria on every arm with data, both cases FROZEN (`validate_case.py` OK; `tests/validation` passes); M15 medium "proposed by FS", UNVERIFIED; batches 2 (C105–C110) and 3 (C113–C123) queued | FS-01 | Opus / science | `cases/<case-id>/` | every case in the batch validates and the owner has confirmed its question and criteria | `docs/tasks/FS-02.md`; record and open points 1–2 `cases/C101-rivaroxaban-oral-base/extraction/README.md`; test `tests/validation/test_rivaroxaban_cases.py`; C102 not tagged `IR/XR` (no suspension data) |
| FS-02b | FS-02 batch 04: C113 / C114 metformin (PGx, renal; C114 held out) | done 2026-12-11 (`main` 9937529), coordinator verified (both validate): C113 53 arms (15 dev / 38 eval), C114 20 arms (6 / 14), criteria |PE| < 10 % proposed; waits on the owner: dose form, duplicates, Sambol 2250/2550, Sirtori CKD3A, Lalau and Wang regimens, food tag, M15 ratings, freezing |PE| < 10 % rule; owner questions in `cases/C113-metformin-oct2-pgx/extraction/README.md` (dose form salt or base, Wang 2008 regimen, duplicated arms, criteria and M15 proposals, C113 `food` tag) | FS-01, FS-09 approval | Opus / science | `cases/C113-*`, `cases/C114-*` | every case validates; inputs and data cite page / table / figure; `tests/validation/test_metformin_cases.py` passes | `docs/tasks/FS-02-batch04.md` |
| FS-02c | FS-02 batch 04: C115 / C116 / C117 cabozantinib (EHC, hepatic, rifampin; C116 held out) | approved (owner 2026-12-11), ready; queued (3 FS chats running) | FS-01, FS-09 approval | Opus / science | `cases/C115-*` to `cases/C117-*` | every case validates; inputs and data cite page / table / figure; `tests/validation/test_cabozantinib_cases.py` passes | `docs/tasks/FS-02-batch04.md` |
| FS-02d | FS-02 batch 04: C118 dextromethorphan; C119 / C120 buprenorphine (PGx, DDI-induction, paediatric; C120 held out) | approved (owner 2026-12-11), ready; queued (3 FS chats running) | FS-01, FS-09 approval | Opus / science | `cases/C118-*` to `cases/C120-*` | every case validates; inputs and data cite page / table / figure; one `tests/validation/test_<drug>_cases.py` per drug passes | `docs/tasks/FS-02-batch04.md` |
| FS-02e | FS-02 batch 04: C121 acetaminophen pregnancy, C122 atomoxetine, C123 propranolol cirrhosis | approved (owner 2026-12-11), ready; queued (3 FS chats running) | FS-01, FS-09 approval | Opus / science | `cases/C121-*` to `cases/C123-*` | every case validates; inputs and data cite page / table / figure; one `tests/validation/test_<drug>_cases.py` per drug passes | `docs/tasks/FS-02-batch04.md` |
| FS-03 | A case becomes a test project through the normal intake (Data room, slots, send), never a direct CPF write; `answer/` never reaches the project | approved (2026-12-09), waiting | FS-01, T53 | Opus / normal | a case loader using the public API, tests | one case builds a project whose send passes, with no blinded value reachable |; `sources/` and `extraction/` are blinded too (snapshots and papers hold the fitted values), FS-05 note |
| FS-04 | Benchmark runner and report: freezes case set, criteria hashes, image digest, strategist version; runs every case on the server's PK-Sim; pass / fail per criterion; `validation/benchmark/<date>-<run>/` | approved (2026-12-09), waiting | FS-03 | Opus / normal | runner script, report, docs | a run over 2 cases on real PK-Sim gives the table; a stub engine is refused | criteria changes accepted only against a dated decision line here (owner, 2026-12-09) Note (2026-12-17): the tier-1 case ids are now **O1nn** (renamed from T1nn with the task-id allocation); when the runner is built, nothing in it should match cases by a `T1*` glob — `tests/validation/test_osp_to_case.py` had four such globs and they had to be changed. |
| FS-05 | Tier 1: OSP library models (`services/engine-worker/golden/fixtures/`) that pass the tier-0 round trip become re-fit cases (fitted values reset and hidden; the library's values and evaluation are the answer key) | done; follow-up done 2026-12-11 (`main` 7c31d84), coordinator verified (5 cases validate, 79 validation tests pass): OSP evaluation reports vendored, not-determinable items mostly resolved, evaluation sets for Clarithromycin 12 / Dapagliflozin 6 / Midazolam 77, O103 held out, criteria |PE| < 10 % proposed; waits on the owner: 3 snapshot-vs-report conflicts (Digoxin Kd, Dapagliflozin B/P, Midazolam fu), Clarithromycin renal CL, Digoxin roles, Chang 2015, Chu 1991 mapping, then freezing |PE| < 10 % AUC and Cmax, `pe_limit_pct`); waits on the server tier-0 run and on the owner for three report vs snapshot conflicts, Clarithromycin's renal `Plasma clearance` and Digoxin's roles | FS-01, tier-0 round trip per model | Opus / science | `validation/benchmark/osp_to_case.py`, `cases/O1nn-*/`, `tests/validation/` | at least 3 library models as cases that validate | `docs/tasks/FS-05.md`; record `docs/research/fitting-patterns/2026-12-osp-tier1-cases.md`. reports vendored in `validation/benchmark/osp_reports/` |
| FS-06 | Baseline: run today's fixed-rule pipeline over all cases and record the score the strategist must beat | approved (2026-12-09), waiting | FS-04, cases | coordinator + server run | `validation/benchmark/` | baseline report on `main` | |
| FS-07 | Scout the 103 MID3 case studies (batch 01) online; ranked shortlist of proposed cases with inputs, data, objective, platform, edge-case tags, access, suggested hold-out | done: C105–C110 approved (owner 2026-12-11), hold-outs C106, C108; C111/C112 dropped; extraction is FS-02 batch 2 | — | Opus / docs | `docs/research/fitting-patterns/2026-12-mid3-shortlist.md`, `incoming/batch-01/fulltext/` | shortlist shown to the owner; paywalled list given | `docs/tasks/FS-07.md`; owner approves the shortlist before FS-02; interim shortlist `2026-12-mid3-shortlist.md` part (vi) lists the owner's decisions |
| FS-08 | Existing datasets p2–p5 (`validation/generator/`) as cases: verify each one's data origin (published → tier 2; generated → product test case); tag p2–p5 and the 15 OSP models by scenario | done 2026-12-09, merged to `main`; result: all four p2–p5 projects are generated (product test cases), none published or mixed; 15 OSP models tagged; verdicts approved by the owner 2026-12-09; done (coordinator verified on `main`); tags re-checked for the new `hepatic` / `IR/XR` meanings (3b2a32c, verified) | — | Sonnet / docs | `docs/research/fitting-patterns/2026-12-p2-p5-origin.md`, `2026-12-osp-scenarios.md` | origin of every p2–p5 dataset traced to a source or labelled generated; scenario tags for p2–p5 and 15 OSP models | `docs/tasks/FS-08.md`; case folders after FS-01 and owner approval of the verdicts |
| FS-09 | Targeted search for published PK-Sim / PBPK cases with open data that fill empty coverage columns (no-IV, PGx, hepatic impairment, observed paediatric, prodrug, EHC, DDI-induction), after MID3 gave 1 of 26 | done (merged into `main` 2026-12-09); 11 cases approved by the owner 2026-12-10: C113–C123 (C124 dropped), hold-outs C114, C116, C120; UNVERIFIED; next: extraction (FS-02) | FS-07 result | Opus / docs | `docs/research/fitting-patterns/` | ranked shortlist in the FS-07 format, shown to the owner before extraction | `2026-12-gap-search.md`, rows in `coverage.md`, full texts `incoming/batch-04/fulltext/`; paywalled to request: PMID 18840029 (Edginton 2008), 22352453 (codeine) |
| FS-10 | The mechanism catalog: schema, loader, checks | done 2026-12-11 (`main` dc998c5), coordinator verified: 11 tests pass; catalog 0.1 header only, UNVERIFIED (content is FS-11) | — | Opus / normal | `catalog.py`, `README.md`, `test_mechanism_catalog.py` | plan's "Done when" tests pass; `make test`, `make lint` green | `docs/tasks/FS-10.md`; plan FS-10 |
| FS-11 | Catalog v0.1 content: the core mechanisms and metformin's | approved (owner 2026-12-11), ready (FS-10 done); queued | FS-10 | Opus / science | see plan | plan's "Done when" tests pass; `make test`, `make lint` green | `docs/plans/2026-12-11-fitting-strategist-plan.md` FS-11 |
| FS-12 | Evidence signals, all computed | done 2026-12-11, coordinator verified (FS-12, catalog and locked-file tests pass on `main`), merged into `main`: 15 tests (`req("FS-12")`); new locked `rulesets/evidence_signals.yaml` 0.1 UNVERIFIED approved by the owner (FS-12 chat), hashes refreshed; SME questions R04b; `SignalId` moved from `mechanisms/catalog.py`; optional `design` input added (deviation, CHANGELOG) | — | Opus / science | `evidence.py`, `evidence_signals.yaml`, `test_evidence_signals.py` | plan's "Done when" tests pass; `make test`, `make lint` green | `docs/tasks/FS-12.md`; plan FS-12; locked files in their own owner-approved PR |
| FS-13 | Harvest the engine's names for the core structures (G20) | running (chat "FS-13: harvest core names") | — | Sonnet / normal (locked data) | `harvest_catalog.sh`, `catalog.json` | plan's "Done when" tests pass; `make test`, `make lint` green | `docs/tasks/FS-13.md`; plan FS-13; locked files in their own owner-approved PR |
| FS-14 | Structure variants, and every chosen action runs (G14, G6, G17) | approved (owner 2026-12-11), waiting | FS-13 | Opus / science | `variants.py`, `campaign_activities.py`, `build.py` | plan's "Done when" tests pass; `make test`, `make lint` green | `docs/plans/2026-12-11-fitting-strategist-plan.md` FS-14; locked files in their own owner-approved PR |
| FS-15 | Transporters with Hill kinetics are fittable (G4) | approved (owner 2026-12-11), waiting | FS-13 | Opus / science | `pksim_paths.py:38-92`, `process_bindings.py`, `test_pksim_paths_hill.py` | plan's "Done when" tests pass; `make test`, `make lint` green | `docs/plans/2026-12-11-fitting-strategist-plan.md` FS-15; locked files in their own owner-approved PR |
| FS-16 | Regional absorption: simulation-level fits and the colon switch (G5) | approved (owner 2026-12-11), waiting | FS-14, FS-15 (both touch `pksim_paths.py`: run after FS-15) | Opus / science | `pksim_paths.py`, `fit_spec.py:166-199`, `variants.py` | plan's "Done when" tests pass; `make test`, `make lint` green | `docs/plans/2026-12-11-fitting-strategist-plan.md` FS-16; locked files in their own owner-approved PR |
| FS-17 | Sensitivity and identifiability inside the fit loop (G18) | done 2026-12-11, coordinator verified (9 tests pass on `main`) (merged to `main`, branch `fs/17-identifiability`): 9 FS-17 tests; `make test` 5033 passed; profile_jobs' zero-width fix to confirm on real PK-Sim before FS-21 | — | Opus / science | `identifiability.py`, `identifiability_activities.py`, `test_identifiability_loop.py` | plan's "Done when" tests pass; `make test`, `make lint` green | `docs/tasks/FS-17.md`; plan FS-17 |
| FS-18 | The fitting plan model and its code generator | approved (owner 2026-12-11), waiting | FS-10, FS-14 | Opus / science | `fitting_plan.py`, `test_fitting_plan.py` | plan's "Done when" tests pass; `make test`, `make lint` green | `docs/plans/2026-12-11-fitting-strategist-plan.md` FS-18 |
| FS-19 | AI drafting from the literature, with code checks | approved (owner 2026-12-11), waiting | FS-18 | Opus / normal | `plan_drafter.py`, `test_plan_drafter.py` | plan's "Done when" tests pass; `make test`, `make lint` green | `docs/plans/2026-12-11-fitting-strategist-plan.md` FS-19 |
| FS-20 | The signed plan in the MAP, amendments, resume per stage | approved (owner 2026-12-11), waiting | FS-18 | Opus / security | `map.py`, `plan_api.py`, `local_runner.py` | plan's "Done when" tests pass; `make test`, `make lint` green | `docs/plans/2026-12-11-fitting-strategist-plan.md` FS-20; locked files in their own owner-approved PR |
| FS-21 | The plan runner: ranked alternatives, stepwise fitting, tie-break | approved (owner 2026-12-11), waiting | FS-12, FS-14, FS-17, FS-20 | Opus / science | `plan_runner.py`, `stops.py`, `local_runner.py` | plan's "Done when" tests pass; `make test`, `make lint` green | `docs/plans/2026-12-11-fitting-strategist-plan.md` FS-21; before relying on FS-17's `profile_jobs` (fix by min = max = start), confirm it on real PK-Sim |
| FS-22 | Five stop classes, the named structure, and the record | approved (owner 2026-12-11), waiting | FS-21 | Opus / science | `stops.py`, `openapi.json`, `test_stops.py` | plan's "Done when" tests pass; `make test`, `make lint` green | `docs/plans/2026-12-11-fitting-strategist-plan.md` FS-22 |
| FS-23 | The "selection" data role | running (chat "FS-23: selection data role") | — | Opus / science | `split.py`, `acceptance.py:28`, `campaign_activities.py:793` | plan's "Done when" tests pass; `make test`, `make lint` green | `docs/tasks/FS-23.md`; plan FS-23; locked files in their own owner-approved PR |
| FS-24 | MS-01 v2 and the switch | approved (owner 2026-12-11), waiting | FS-20, FS-21, FS-22, and FS-06 for the retirement step | Opus / science | `PBPK_MODELING_WORKFLOW.md`, `map.py`, `test_ms01_v2.py` | plan's "Done when" tests pass; `make test`, `make lint` green | `docs/plans/2026-12-11-fitting-strategist-plan.md` FS-24; locked files in their own owner-approved PR; also from FS-28: retire or rework MS-01 §6.6 "learn" (moves a failed validation study into fitting: conflicts with the owner's rule) and cap the internal \|PE\| target at 10 % for new plans |
| FS-25 | Benchmark additions: answer sources barred, benchmark signatures, held-out per milestone | approved (owner 2026-12-11), waiting | FS-04 (approved, waiting), FS-19, FS-20 | Opus / security | `case_schema.py`, `validation_case.py`, `test_benchmark_barring.py` | plan's "Done when" tests pass; `make test`, `make lint` green | `docs/plans/2026-12-11-fitting-strategist-plan.md` FS-25 |
| FS-26 | The OSP metformin model as a tier-1 case | approved (owner 2026-12-11), waiting | FS-25 | Opus / science | ``, `README.md` | plan's "Done when" tests pass; `make test`, `make lint` green | `docs/plans/2026-12-11-fitting-strategist-plan.md` FS-26 |
| FS-27 | The core proof | approved (owner 2026-12-11), waiting | FS-06, FS-21 to FS-26 | Opus / normal (live evidence) | see plan | plan's "Done when" tests pass; `make test`, `make lint` green | `docs/plans/2026-12-11-fitting-strategist-plan.md` FS-27 |
| FS-28 | Acceptance everywhere: \|PE\| < 10 % for AUC and Cmax of every simulation (calibration and validation), VBE 90 % CI within 80–125 %; acceptance ruleset, `acceptance.py` (today the \|PE\| target applies to fitting comparisons only), MS-01 §8 | done 2026-12-11, coordinator verified (31 acceptance + locked-file tests pass on `main` 761940a): locked files approved by the owner (FS-28 chat), hashes refreshed, merged into `main`; 2026.3-draft criteria, MS-01 v1.4.1; FS-28 tests 23 passed (chat "FS-28: acceptance \|PE\| < 10 %"); branch `fs/28-acceptance-pe10`; `docs/tasks/FS-28.md` | — | Opus / science | `rulesets/pbpk_acceptance_criteria.yaml`, `acceptance.py`, MS-01 (all locked: own PR with the before → after → effect block) | every comparison role judged at < 10 % with tests at 9.9 % pass and 10.0 % fail; VBE GMR CI test | owner decision 2026-12-11 in Decisions; SME note; FS-24 (MS-01 v2) carries it |


## Queue (coordinator, 2026-12-11)
Starts in this order as FS chat slots free (at most 3 at once): ~~FS-28~~ (started) → ~~FS-13~~ (started 2026-12-11; critical path for FS-14 to FS-18; locked PR and
an engine harvest by the owner) → ~~FS-02b~~ (started) metformin (shares the model family with FS-26) → ~~FS-23~~ (started) → ~~C101/C102~~ (started: roles, \|PE\| < 10 % criteria, freeze) → FS-02c cabozantinib → FS-02d
dextromethorphan + buprenorphine → FS-02e → FS-02 batch 2 (C105–C110). Then FS-11 (ready since FS-10), FS-14, FS-15 … as their
dependencies finish.

## Decisions (owner)
- 2026-12-11: FS-12's new locked ruleset `rulesets/evidence_signals.yaml` (0.1, UNVERIFIED) approved; hashes
  refreshed and merged into `main` (owner, FS-12 chat).
- 2026-12-11: the fitting strategist design is approved (`docs/plans/2026-12-11-fitting-strategist-design.md`, `3adab4e0`;
  FS-00's answer, brainstormed in the T66 chat) and the build plan's rows FS-10 to FS-27 are approved and handed to
  this coordinator ("Approve, hand over", T66 chat; plan `docs/plans/2026-12-11-fitting-strategist-plan.md`, `1d03ae64`).
  The owner's 13 decisions are design §5; the main ones:
  - a generated fitting plan, signed in the MAP, **supersedes "the owner's approval at each step" (2026-12-09)**: the
    owner approves once at the plan and at every amendment; inside the plan the campaign runs alone, with evidence;
  - never silently wrong: five stop classes (`data_missing`, `not_expressible`, `not_identifiable`, `needs_decision`,
    `run_problem`), each naming the structure needed and its evidence; every value has a physiological justification
    and a source; bounds without a physiological limit are a cited empirical range, labelled;
  - tie-break signed in the plan: independent support → fewer fitted parameters → held-out studies decide (a new
    **"selection"** data role, kept apart from final validation) → stop and report both;
  - order: the shared core first, proven on metformin, **including metformin's G4, G5, G6**; then DDI/PGx → renal →
    biliary → formulations and routes → biologics;
  - first proof: the OSP metformin model at tier 0 and refitted at tier 1 (**case O106**, FS-26); project 1 runs as a
    product test;
  - trust is earned on the case library on real PK-Sim, with held-out cases and no regression;
  - **MS-01 v2** (FS-24): MAPs signed under MS-01 v1.4 keep the old loop until re-signed; the old loop goes only after
    the FS-06 baseline.
- 2026-12-11: the owner accepts the coordinator's open recommendations ("I'm just accepting whatever you are
  suggesting"):
  - tier-1 exposure criteria: AUC and Cmax within 2-fold of observed, and the strategist's GMFE no worse than 1.25× the
    library model's own GMFE on the same datasets (from the server tier-0 run); Dapagliflozin's stays tied to the S1
    SME question;
  - tier-1 hold-out: O103 Raltegravir;
  - C105–C110 approved, hold-outs C106 and C108; C111/C112 dropped (no disposition inputs, second-hand data);
    C110 bambuterol kept as a mechanism case (passes by recognising and recording that oral cannot be fitted from the
    given inputs, not by forcing a fit); enteric (delayed-release) coating counts as `IR/XR`;
  - prodrug original data papers (Grobecker & Kees 1993, Lamarre-Cliché 2008, Bullingham 1996, Nyberg 1998) not
    available: digitise the prodrug paper's figures, labelled "second-hand";
  - C101/C102: fasted tablets (Fig 3a–b) = development (they were the dissolution fit); criteria as proposed by FS-02
    (0.67–1.5-fold AUC / Cmax, GMFE ≤ 2, M15 medium, labelled "proposed by FS"); `IR/XR` dropped from C102 (no
    suspension data without the ESM). Revised by the coordinator after FS-02's report (2026-12-11): fed 10 mg
    (Fig 3c) may contain Study E data, which the paper used to fit fed gastric emptying, so it is **development**, not
    evaluation; fed 20 mg (Fig 3d) is C102's evaluation arm. Reason: a fitted arm can never be scored as a prediction.
  - FS-05 follow-up: fetch the OSP evaluation reports from GitHub at the pinned commits.
- 2026-12-11 (owner): **acceptance is |prediction error| < 10 % for AUC and Cmax of every simulation compared with
  observed data**: IV, oral, absorption, model building and calibration, and every validation. 9.9 % passes; at 10 %
  or above the strategist keeps working. VBE: 90 % CI of the test/reference GMR within 80.00–125.00 % (AUC, Cmax). The
  owner's words: "We don't have any options." How it is met (coordinator, consistent with design §5 and the handbook):
  on development data by fitting; on validation data never by fitting to them, but by revisiting the model
  (mechanism, development data) and predicting again, with every attempt recorded; a miss that cannot be closed this
  way is a `needs_decision` stop with its evidence (e.g. the observed study-to-study variability). Implemented by
  FS-28; benchmark case criteria use it from now on (replaces the 2-fold / 1.25× GMFE and 0.67–1.5-fold proposals).
- 2026-12-11 (owner): a protected-file change is welcome when it makes Modeler One better. Every such request shows:
  what the file says now, what it will say, the effect on behaviour and results, and why it is better for
  regulator-grade PBPK. Standard launch prompt with this rule: `docs/tasks/FS-LAUNCH.md`.
- 2026-12-11 (owner): goal order: the intended projects (validation projects and the benchmark cases) pass through
  the automated pipeline to a regulator-acceptable model and package first; more types after.
- 2026-12-11: T56 and T57 are superseded by the design (closed in the Data room tracker by the T66 chat).
- 2026-12-09: FS-01 to FS-06 approved.
- 2026-12-09: project 1's stated test context of use confirmed: "Internal software test of the Modeler One pipeline on
  metformin. No regulatory, clinical or development decision depends on it." M15 ratings kept, labelled "chosen to
  exercise the strictest acceptance path; not a risk assessment".
- 2026-12-09: hold-out share 1 in 4 cases (`split: evaluation`), confirmed by the owner; the owner picks which from the shortlists.
- 2026-12-09: p2–p5 are product test cases (all generated; FS-08 verdicts approved), scored separately.
- 2026-12-09: `hepatic` = hepatic impairment only; `IR/XR` = modified release or a formulation comparison (tags
  re-checked in `2026-12-osp-scenarios.md`, 3b2a32c).
- 2026-12-09: published counterparts for p2–p5 come through FS-05 (OSP tier 1); a tier-2 dapagliflozin food case from
  Kasichayanula 2011 is considered with FS-07's shortlist.
- 2026-12-09: FS-04 accepts a `criteria_changes` entry only if it matches a dated owner decision line in this
  section on `main` (the self-declared `approved_by` is not enough).
- 2026-12-09: C101-rivaroxaban-oral-base (development) and C102-rivaroxaban-food-suspension (held out) approved for
  extraction; C103/C104 (allopurinol, paracetamol) stay conditional; the 77 unscreened MID3 entries are not screened.
- 2026-12-09: storing and using CC BY-NC papers (e.g. PMID 23912563) for the internal benchmark is acceptable (owner).
- 2026-12-09: FS-09 (targeted search for cases filling empty coverage columns) approved.
- 2026-12-10: FS-09 shortlist: C113–C123 approved for extraction (FS-02); C124 (apixaban renal, weak) dropped;
  held out (`split: evaluation`): C114 metformin CKD, C116 cabozantinib hepatic, C120 buprenorphine paediatric.
- 2026-12-11: FS-02 batch 04 (C113–C123) started by the owner: rows FS-02b–e, brief `docs/tasks/FS-02-batch04.md`;
  queued behind the 3-chat limit. FS-02b (metformin) relates to FS-26 (OSP metformin tier-1) and FS-25 (answer
  sources barred): C113 / C114 answers come from the same model family.
- 2026-12-11: FS-02 batch 04 rows stay queued behind the 3-chat limit (no over-limit start). OSP library snapshot
  observed data are a cross-check only (one digitised arm per paper); every case's `data/` is digitised from the paper.
- 2026-12-09: FS-01 verified done (coordinator: 19 tests pass on `main`, CHANGELOG and tracker row present).
- 2026-12-09: FS-07 and FS-08 approved. Direction (purpose, case requirements, case origin, what is scored,
  coverage columns) recorded in `docs/plans/FS_FITTING_STRATEGIST.md`, "Owner direction".
- 2026-12-09: tier-0 build failures are builder issues, not fitting failures; generated data = product test case,
  scored separately.
