# Fitting strategist (FS): plan

Status: **FS-01 to FS-08 approved; FS-01, FS-07, FS-08 running; batch 01 is an index of 103 case studies being scouted (FS-07)** (owner, 2026-12-09). Parts A–J of FS-00 are written only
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

Hold-out (1 in 4 cases; the owner picks which from the shortlists, 2026-12-09): a share of cases is marked "evaluation" and never used while the strategist is designed or tuned, so the
benchmark measures it rather than teaching it (handbook p. 11).

### How a benchmark run works
1. Freeze: the case set, each case's `criteria.yaml` hash, the engine image digest, the strategist version.
2. For each case: create the test project from the case (blinded `answer/`), run the pipeline on the server's
   PK-Sim, collect results and the strategist's decision record.
3. Judge against the frozen criteria: pass / fail per criterion, per case.
4. Report `validation/benchmark/<date>-<run>/`: one table across all cases (pass / fail per criterion, ratios, the
   mechanism reached vs published, runtime), each case's record, and comparison with the previous run.
5. First run = today's fixed-rule pipeline, to record the baseline the strategist must beat.

## Owner direction (2026-12-09)
**Purpose.** The benchmark tests Modeler One's *modelling*, not its snapshot building. Snapshot creation will mature
over time; what matters most is what comes after it: parameter identification, fitting, diagnosis, and reaching a
regulatory-grade model fit for the stated purpose or context of use (ICH M15).

**What a case must have.** A clear objective as the source states it, a real need for PBPK, and the kind of inputs a
client would bring: physicochemical and in vitro data (MW, logP, pKa, solubility, fu, B:P, permeability, CLint,
enzyme and transporter kinetics), formulation, dosing, and observed clinical PK to fit and to evaluate against.
One paper may give several cases (e.g. adult fit, then paediatric prediction; base model, then DDI / food /
formulation) where the data support the split. Only data actually in the sources; no gap filled with invented values;
everything UNVERIFIED until the owner or SME confirms.

**Case origin.** Published clinical data → tier-2 case, scored. Generated or synthetic data → "product test case",
scored separately and never counted as evidence of fitting quality.

**What is scored.**
- Build or snapshot failures are recorded as builder issues (tier 0), not counted against the fitting.
- The score centres on fitting: (1) the right mechanism, (2) plausible parameters within justified bounds,
  (3) evaluation studies predicted, not fitted, (4) acceptance met for the case's context of use and M15 risk level,
  (5) a complete decision record.

**Coverage.** MID3 cases (FS-07), p2–p5 (FS-08) and the OSP tier-1 models together cover these scenario columns; the
coverage matrix (case × scenario) lives in `docs/research/fitting-patterns/coverage.md` so gaps are visible:
`no-IV`, `IR/XR`, `particle-size/dissolution`, `food`, `DDI-inhibition`, `DDI-induction`, `PGx`, `renal`, `hepatic`,
`paediatric`, `other-special-population` (elderly, obese, pregnancy, ethnicity), `prodrug`, `metabolite`,
`transporter`, `nonlinear`, `EHC`.
Column meanings (owner, 2026-12-09): `hepatic` = hepatic **impairment** only (like `renal`), not hepatic metabolism;
`IR/XR` = a modified-release form or a comparison between formulations, not any oral dose.

**New rows.** FS-07 (scout the 103 MID3 case studies) and FS-08 (p2–p5 as cases) approved. A shortlist is shown to
the owner and approved before any extraction (FS-02).

## Acceptance (owner, 2026-12-11)
|PE| < 10 % for AUC and Cmax of every simulation against observed data (IV, oral, calibration, validation); VBE by the
90 % CI of the GMR within 80.00–125.00 %. Validation misses are closed by revisiting the model on development data and
mechanism, never by fitting the validation data; every attempt is recorded. Benchmark criteria use this rule. Row
FS-28; see the tracker's Decisions.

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
