# Fitting strategist (FS): plan

Status: **FS-01 to FS-06 approved; FS-01 running; batch 01 received (an index, no case); waiting for full-text papers** (owner, 2026-12-09). Parts A–J of FS-00 are written only
after the case benchmark is in place. Tracker: `docs/plans/FS_TRACKER.md`.

## How FS runs
- Its own tracker section, IDs `FS-00`, `FS-01`… Rows go in `proposed`; none starts before the owner approves it.
- Folders: plan `docs/plans/FS_FITTING_STRATEGIST.md`; briefs `docs/tasks/FS-*.md`; inputs
  `docs/research/fitting-patterns/`; cases `docs/research/fitting-patterns/cases/<case-id>/`; benchmark results
  `validation/benchmark/<date>-<run>/`.
- Branches: one short branch per FS task, merged into `main` when done (CLAUDE.md). No long-lived FS branch.
- It runs alongside the Data room work and never changes its rows or queue. T30 waits for FS. Held until FS decides:
  T56, T57, project 1's S2 (escalated, not aborted).
- Labels: plan gap / general bug / science. Science questions are collected at the end of each FS part and sent to
  the SME register (`docs/SME_SIGNOFF.md`) as one batch per part.
- Only real PK-Sim results count. SME-governed and locked files change only in their own approved PR.

## The benchmark (the strategist's exam)
Many published cases (the owner's papers), each with a question of interest and its PBPK solution. One test project
per case. The strategist must reproduce each case within pass criteria set per case **before** any run.

Three tiers, each a prerequisite for the next on the same drug:
1. **Tier 0, build fidelity (exists):** `services/engine-worker/golden/` holds 15 OSP library models;
   `reference_compare.R` + `pbpk_domain/reference/roundtrip.py` check that the CPF → PK-Sim build reproduces the
   published model's own simulations. A drug whose round trip fails cannot be a fitting case: the defect is the
   builder's, not the strategist's.
2. **Tier 1, OSP re-fit cases:** for a library model that passes tier 0, its fitted parameters are reset to their
   pre-fit inputs and hidden; the strategist must recover a fit on the model's own observed data. The library's
   published values and evaluation report are the answer key. Gives many cases fast, with known-good data.
3. **Tier 2, published-paper cases (the owner's):** built from the paper through the product's normal intake (Data
   room, slots, send), never by writing the CPF directly. The hard cases live here (no IV, transporters, nonlinearity,
   EHC, DDI, food, formulation, special populations).

Hold-out (proposed share 1 in 4, open for the owner): a share of cases is marked "evaluation" and never used while the strategist is designed or tuned, so the
benchmark measures it rather than teaching it (handbook p. 11).

### How a benchmark run works
1. Freeze: the case set, each case's `criteria.yaml` hash, the engine image digest, the strategist version.
2. For each case: create the test project from the case (blinded `answer/`), run the pipeline on the server's
   PK-Sim, collect results and the strategist's decision record.
3. Judge against the frozen criteria: pass / fail per criterion, per case.
4. Report `validation/benchmark/<date>-<run>/`: one table across all cases (pass / fail per criterion, ratios, the
   mechanism reached vs published, runtime), each case's record, and comparison with the previous run.
5. First run = today's fixed-rule pipeline, to record the baseline the strategist must beat.

## Project 1's context of use (confirmed by the owner, 2026-12-09)
Project 1 is a test project created by Claude; it has no real context of use. Proposed stated test context:
"Internal software test of the Modeler One pipeline on metformin. No regulatory, clinical or development decision
depends on it." Its ICH M15 ratings (influence high, consequence medium → risk high, 1.25-fold, internal |PE| ≤ 10%,
chosen during T19) are kept, labelled "chosen to exercise the strictest acceptance path; not a risk assessment".
Published metformin IV data may be added as one benchmark case only.

## Part A addition (owner, 2026-12-09)
Part A covers how Modeler One asks for and uses the context of use for the product: who states it, what happens when
there is none, and how it sets evidence roles and pass criteria. Input: the MID3 good-practice supplement (batch 01:
key question, EMA / EFPIA impact level, documentation), read with the handbook and ICH M15.

## Parts A–J
Written after the benchmark is set up (see `docs/tasks/FS-00.md`).
