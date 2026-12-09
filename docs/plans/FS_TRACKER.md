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
| FS-01 | Case folder layout, case record and pass-criteria schema with a validator; criteria frozen by hash before any run | running (approved 2026-12-09; chat "FS-01: case schema and validator") | — | Sonnet / normal | `docs/research/fitting-patterns/cases/README.md`, `validation/benchmark/`, `tests/validation/` | a sample case validates; a changed `criteria.yaml` after freezing fails the check | `docs/tasks/FS-01.md` |
| FS-02 | Case extraction, one row per batch of the owner's papers: each case into `case.yaml` with page / figure refs, data CSVs, a blinded `answer/`; UNVERIFIED until the owner or SME confirms | approved (2026-12-09), waiting (starts when the first batch arrives) | FS-01 | Opus / science | `cases/<case-id>/` | every case in the batch validates and the owner has confirmed its question and criteria | |
| FS-03 | A case becomes a test project through the normal intake (Data room, slots, send), never a direct CPF write; `answer/` never reaches the project | approved (2026-12-09), waiting | FS-01, T53 | Opus / normal | a case loader using the public API, tests | one case builds a project whose send passes, with no blinded value reachable | |
| FS-04 | Benchmark runner and report: freezes case set, criteria hashes, image digest, strategist version; runs every case on the server's PK-Sim; pass / fail per criterion; `validation/benchmark/<date>-<run>/` | approved (2026-12-09), waiting | FS-03 | Opus / normal | runner script, report, docs | a run over 2 cases on real PK-Sim gives the table; a stub engine is refused | |
| FS-05 | Tier 1: OSP library models (`services/engine-worker/golden/fixtures/`) that pass the tier-0 round trip become re-fit cases (fitted values reset and hidden; the library's values and evaluation are the answer key) | approved (2026-12-09), waiting | FS-01, tier-0 round trip per model | Opus / science | case folders, a converter | at least 3 library models as cases that validate | |
| FS-06 | Baseline: run today's fixed-rule pipeline over all cases and record the score the strategist must beat | approved (2026-12-09), waiting | FS-04, cases | coordinator + server run | `validation/benchmark/` | baseline report on `main` | |


## Decisions (owner)
- 2026-12-09: FS-01 to FS-06 approved.
- 2026-12-09: project 1's stated test context of use confirmed: "Internal software test of the Modeler One pipeline on
  metformin. No regulatory, clinical or development decision depends on it." M15 ratings kept, labelled "chosen to
  exercise the strictest acceptance path; not a risk assessment".
- Open: hold-out share (proposed 1 in 4 cases marked `evaluation`; the owner picks which).
