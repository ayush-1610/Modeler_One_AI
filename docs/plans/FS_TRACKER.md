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
| FS-00 | Brainstorm: how a modeller does PI and fitting, parts A–J; propose the FS build rows | waiting for the owner's papers (set-up done; parts A–J after the benchmark is set up) | — | coordinator / Opus | `docs/plans/FS_FITTING_STRATEGIST.md`, `docs/research/fitting-patterns/` | parts A–J written and shown; every build row `FS-01…` proposed | `docs/tasks/FS-00.md`; batch 01 (MID3 supplement) received 2026-12-09: an index, no case; waiting for full-text papers |
| FS-01 | Case folder layout, case record and pass-criteria schema with a validator; criteria frozen by hash before any run | done (merged into `main` 2026-12-09) | — | Sonnet / normal | `docs/research/fitting-patterns/cases/README.md`, `validation/benchmark/`, `tests/validation/` | a sample case validates; a changed `criteria.yaml` after freezing fails the check | `docs/tasks/FS-01.md`; `validate_case.py` (+ `--freeze`), 15 tests on a placeholder fixture. Open: `criteria_changes` approval is self-declared (no owner identity in the repo) |
| FS-02 | Case extraction, one row per batch of the owner's papers: each case into `case.yaml` with page / figure refs, data CSVs, a blinded `answer/`; UNVERIFIED until the owner or SME confirms | batch 1 extracted, merged into `main` 2026-12-10; waiting for the owner (evidence roles, criteria): C101 / C102 rivaroxaban validate, 675 points digitised from Fig 2 / 3a–d, suspension / oral solution / site-of-absorption arms "data not available", criteria proposed not frozen, UNVERIFIED | FS-01 | Opus / science | `cases/<case-id>/` | every case in the batch validates and the owner has confirmed its question and criteria | `docs/tasks/FS-02.md`; record and open points 1–2 `cases/C101-rivaroxaban-oral-base/extraction/README.md`; test `tests/validation/test_rivaroxaban_cases.py`; C102 not tagged `IR/XR` (no suspension data) |
| FS-03 | A case becomes a test project through the normal intake (Data room, slots, send), never a direct CPF write; `answer/` never reaches the project | approved (2026-12-09), waiting | FS-01, T53 | Opus / normal | a case loader using the public API, tests | one case builds a project whose send passes, with no blinded value reachable |; `sources/` is blinded too (snapshots and papers hold the fitted values), FS-05 note |
| FS-04 | Benchmark runner and report: freezes case set, criteria hashes, image digest, strategist version; runs every case on the server's PK-Sim; pass / fail per criterion; `validation/benchmark/<date>-<run>/` | approved (2026-12-09), waiting | FS-03 | Opus / normal | runner script, report, docs | a run over 2 cases on real PK-Sim gives the table; a stub engine is refused | criteria changes accepted only against a dated decision line here (owner, 2026-12-09) |
| FS-05 | Tier 1: OSP library models (`services/engine-worker/golden/fixtures/`) that pass the tier-0 round trip become re-fit cases (fitted values reset and hidden; the library's values and evaluation are the answer key) | done (merged into `main` 2026-12-09); result: 5 cases (T101 Digoxin, T102 Clarithromycin, T103 Raltegravir, T104 Dapagliflozin, T105 Midazolam) validate, criteria proposed not frozen, UNVERIFIED; coordinator verified (5 cases validate, 18 converter tests pass on `main`); follow-up running: fitted set and evidence roles from the OSP evaluation reports at the pinned commits; waits on the owner for criteria and the hold-out | FS-01, tier-0 round trip per model | Opus / science | `validation/benchmark/osp_to_case.py`, `cases/T1nn-*/`, `tests/validation/` | at least 3 library models as cases that validate | `docs/tasks/FS-05.md`; record `docs/research/fitting-patterns/2026-12-osp-tier1-cases.md`. No dataset-level hold-out (snapshots do not say); Clarithromycin's fitted set only partly determinable |
| FS-06 | Baseline: run today's fixed-rule pipeline over all cases and record the score the strategist must beat | approved (2026-12-09), waiting | FS-04, cases | coordinator + server run | `validation/benchmark/` | baseline report on `main` | |
| FS-07 | Scout the 103 MID3 case studies (batch 01) online; ranked shortlist of proposed cases with inputs, data, objective, platform, edge-case tags, access, suggested hold-out | batch 02 judged (coordinator verified on `main`, 30e2118): C105–C112 proposed (C111/C112 weak), entries 12 and 13 dropped; waits on the owner to approve C105–C112 and hold-outs | — | Opus / docs | `docs/research/fitting-patterns/2026-12-mid3-shortlist.md`, `incoming/batch-01/fulltext/` | shortlist shown to the owner; paywalled list given | `docs/tasks/FS-07.md`; owner approves the shortlist before FS-02; interim shortlist `2026-12-mid3-shortlist.md` part (vi) lists the owner's decisions |
| FS-08 | Existing datasets p2–p5 (`validation/generator/`) as cases: verify each one's data origin (published → tier 2; generated → product test case); tag p2–p5 and the 15 OSP models by scenario | done 2026-12-09, merged to `main`; result: all four p2–p5 projects are generated (product test cases), none published or mixed; 15 OSP models tagged; verdicts approved by the owner 2026-12-09; done (coordinator verified on `main`); tags re-checked for the new `hepatic` / `IR/XR` meanings (3b2a32c, verified) | — | Sonnet / docs | `docs/research/fitting-patterns/2026-12-p2-p5-origin.md`, `2026-12-osp-scenarios.md` | origin of every p2–p5 dataset traced to a source or labelled generated; scenario tags for p2–p5 and 15 OSP models | `docs/tasks/FS-08.md`; case folders after FS-01 and owner approval of the verdicts |
| FS-09 | Targeted search for published PK-Sim / PBPK cases with open data that fill empty coverage columns (no-IV, PGx, hepatic impairment, observed paediatric, prodrug, EHC, DDI-induction), after MID3 gave 1 of 26 | done (merged into `main` 2026-12-09); 11 cases approved by the owner 2026-12-10: C113–C123 (C124 dropped), hold-outs C114, C116, C120; UNVERIFIED; next: extraction (FS-02) | FS-07 result | Opus / docs | `docs/research/fitting-patterns/` | ranked shortlist in the FS-07 format, shown to the owner before extraction | `2026-12-gap-search.md`, rows in `coverage.md`, full texts `incoming/batch-04/fulltext/`; paywalled to request: PMID 18840029 (Edginton 2008), 22352453 (codeine) |


## Decisions (owner)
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
- 2026-12-09: FS-01 verified done (coordinator: 19 tests pass on `main`, CHANGELOG and tracker row present).
- 2026-12-09: FS-07 and FS-08 approved. Direction (purpose, case requirements, case origin, what is scored,
  coverage columns) recorded in `docs/plans/FS_FITTING_STRATEGIST.md`, "Owner direction".
- 2026-12-09: tier-0 build failures are builder issues, not fitting failures; generated data = product test case,
  scored separately.
