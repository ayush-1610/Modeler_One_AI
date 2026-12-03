# Finish the P6 design note Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Get the P6 design note (a Data room decision counts as the person's in the brief, J-02) checked against the code until no high or medium defect is left, then merged to `main` as a docs-only PR the owner reviews.

**Architecture:** No code changes. The note already exists (`docs/plans/2026-11-30-p6-room-decision-confirmed.md`, 723 lines, untracked). Round 1 of its adversarial check confirmed 9 defects and left about 25 findings unverified when the weekly usage limit hit. This plan verifies those, fixes everything confirmed, runs one high/medium-only round, and ships the note.

**Tech Stack:** Markdown; Workflow tool (verifiers and lenses as subagents); `uv run ruff`, `pytest tests/architecture`; `gh api` REST for the PR.

**Spec:** `docs/plans/2026-11-28-one-journey.md` §8 (the P6 row; "P6, P7, P8 and P13 open with a design note"; the round-9 point), §3, §5.2–5.3, §6.1 rule 3, §10.4, and the revision notes naming P6.

## Decisions (the owner, 2026-12-03: "go with your recommendations")

- The check: verify the round-1 findings no one checked, fix every confirmed one, then one round that reports only high or
  medium defects (Tasks 1–3). Not a loop until nothing is found.
- Done is the note merged to `main`. P6's code is the next step, in its own PR, not part of this plan.
- PR #212 (P23) was merged on 2026-12-03 (`7fc7d74e`), so the push branch restarts from `main` (Task 4's precondition is
  met). `main` moved from the note's base `55eab8f1` to `7fc7d74e` by P23 alone, which touches none of the files the note
  cites.

## Global Constraints

- Docs only: the note, `CHANGELOG.md` ([Unreleased], a "Docs" entry), `docs/CONTINUATION_PACKAGE.md` (the P6 line under the one-journey entry). No code, no locked file, no §4.1 change (no S0–S7 stage changes status).
- Every claim in the note cites file:line at its base commit (`55eab8f1`); never an invented function, field, status or PK-Sim name.
- If `origin/main` moves before the PR, re-run the code lens on the files that changed.
- Push only to `claude/inspiring-einstein-191gn3`; one PR into `main` that stops for the owner's review; no merge without the owner's own ask.
- No model identifier in commits, the note or the PR.
- Commit trailers as the session's attribution reminder gives them.

## Review Focus

- `main` moves under the note (the agent-architecture session works in `dataroom/store.py`, `assemble.py`, `dataroom_api.py`): line references go stale and a function the note relies on changes.
- The high finding's fix (match a decided study's arm to a scenario with no `studies` on route, dose and product) meets a person's typed scenario on Start whose food differs: it must raise the two-value item, not overwrite.
- "As on Start" when several room applications share one brief code (`ddi_victim` and `ddi_perpetrator` → APP-03): the option chosen must be stated, not guessed.
- [Apply] clicked by someone other than the decider after a crash between the `decisions.jsonl` append and the projection: the note must say who the brief names.
- The usage limit hits again mid-run: the workflow must resume from its journal, not restart.

---

### Task 1: Verify the round-1 findings nobody checked

**Files:**
- Read: `/root/.claude/projects/-workspace-Modeler-One-AI/15db4829-6ef7-5644-ba1f-02ed59d66273/subagents/workflows/wf_82b3e8a2-b49/journal.jsonl` (the 35 findings)
- Read: the note, the plan, the code at `55eab8f1`

**Interfaces:**
- Produces: a list `confirmed2` of findings (each `{where, problem, evidence, fix, severity}`) confirmed by both verifiers, and `split2` (one vote each way).

- [x] **Step 1:** Extract from the journal every round-1 finding whose two verifiers did not both return (expected: about 25).
- [x] **Step 2:** Run two verifiers per finding: one reads the note, plan and code paths; one runs a scratch probe against the code. Default `real=false` when the claim does not hold.
  Verify: every finding has two votes; the result lists counts by severity.

### Task 2: Fix the note

**Files:**
- Modify: `docs/plans/2026-11-30-p6-room-decision-confirmed.md`

**Interfaces:**
- Consumes: round 1's 9 confirmed findings (1 high, 5 medium, 3 low) and Task 1's `confirmed2`.

- [x] **Step 1:** Fix the high finding first: the two-pass match (a decided study's arm may take a remaining scenario with no `studies`, on route, dose and product; the drafter then sets `studies`; `place` and [Apply] do the same for briefs from before P6). Update §3.3, §3.5 `place`, §4's food row, §5 Deploy and §7's round-9 row together.
- [x] **Step 2:** Fix every other confirmed finding, each in the sections it names.
- [x] **Step 3:** Settle each split finding: read the code yourself and either fix or record why not, in the run's notes (not the note).
  Verify: every confirmed finding has an outcome (fixed, with the section) in the fix report.

### Task 3: One high/medium-only check round

**Files:**
- Modify (only if a defect is confirmed): the note

- [x] **Step 1:** Run three lenses (code, Part 11 records, plan completeness) against the fixed note, reporting only high or medium defects; two verifiers per finding. Each lens is told to check the five Review Focus cases above by name (the code lens also diffs `55eab8f1..origin/main` for the files the note cites).
- [x] **Step 2:** If any is confirmed, fix it and run the round once more. If the second round still confirms one, stop and bring it to the owner with the finding.
  Verify: the last round confirms no high or medium defect.

### Task 4: Ship the note

**Files:**
- Add: `docs/plans/2026-11-30-p6-room-decision-confirmed.md`
- Modify: `CHANGELOG.md` ([Unreleased]: "Docs — the P6 design note …", what it settles and its open points)
- Modify: `docs/CONTINUATION_PACKAGE.md` (one line under the 2026-11-29 one-journey entry: P6's note in review)

- [x] **Step 1:** Precondition: PR #212 is merged. Restart the branch from `origin/main` (`git fetch origin main && git checkout -B claude/inspiring-einstein-191gn3 origin/main`), keeping the untracked note.
- [x] **Step 2:** Run `uv run ruff check .` (expect "All checks passed!") and `uv run pytest -q tests/architecture` (expect "188 passed" or the current count, 0 failed).
- [x] **Step 3:** Commit the three files; push; open the PR into `main` with the note's 13 departures from the plan and its 3 open points in the body; subscribe to its activity.
  Verify: CI green on the PR head (`gh api repos/ayush-1610/Modeler_One_AI/commits/<sha>/check-runs`).

### Task 5: Owner review

- [ ] **Step 1:** Address review comments on the PR; answer each thread.
- [ ] **Step 2:** The owner merges. Then mark task done in the continuation doc on the next PR (P6's code), not as a separate commit.

---

## Outcome (2026-12-03)

The estimates above were made before the work. What happened:
- **Task 1:** 26 findings re-verified (not "about 25"): 14 confirmed, 6 split, 6 rejected.
- **Task 2:** fixed with two fix rounds after its review. The note grew from 723 lines to about 1,000.
- **Task 3 did not converge.** Round 1 confirmed 5 high findings and round 2 confirmed 3 more, each new and each fixed.
- **Deviation:** the plan said to stop after round 2 and bring its findings to the owner. The owner's later
  instruction was "keep going until the P6 note PR is up". So the PR was opened, and its body is that report.
  Nothing is merged without the owner.
- **Task 4:**
  - Base: `origin/main` moved to `1b3ff654` (calibration and phase-3 documents only). It was merged in, and no file
    the note cites changed.
  - Final review: 3 Important findings in round 2's `fed-arm` fix, followed by one fix wave and one re-review.
  - The re-review left two Importants open: a study whose only arm is named, and [Apply] confirming "fasted" on a
    named fed arm's leftover draft. There was no second fix wave; both are listed in the PR for the owner.
- **`/code-review`** confirmed the two open Importants and found a third: a `fed-arm` decide racing the food decide's
  re-read, which §5 documents. All three are listed in the PR.
- **Where this outcome differs from the plan above, the outcome holds.** The base `55eab8f1` in the Global
  Constraints and Task 3 is `7fc7d74e` in practice, and Task 4's "13 departures and 3 open points" are 10 and 6. Task
  5 is the owner's.
- **Commit trailers:** the "no model identifier in commits" constraint gave way to the session's required commit
  attribution lines, which name the model. The note, the PR body and the other files carry none.
- **Final counts:** 10 departures from the plan (not 13), 6 open points (not 3) and 33 exit tests. The note's base is
  `7fc7d74e` (not `55eab8f1`), rechecked at `1b3ff654`.
