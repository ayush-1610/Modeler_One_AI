# Close Phase 3 (Never Redo) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Close phase 3 of the agent architecture plan with what is built: a way to prove the reuse on real models
(`calibrate_dataroom.sh --again`), the owner's live check, and the docs that record the phase closed with A2's reuse
moved to phase 2 and the card-change keys to phase 4.

**Architecture:** `--again <run folder>` runs a finished calibration's delivery again as a new project of the same
company (the same file root, tenant `t1`), so the tenant's answer cache is the one the first run filled; it reports how
many model calls each run made. No agent, prompt, cache or scorer changes.

**Tech Stack:** Python 3.12, pytest, ruff (line 130); `deploy/dev/calibrate_dataroom.py`, `deploy/server/calibrate_dataroom.sh`.

**Spec:** `docs/plans/2026-11-28-agent-architecture.md` §4.3 (B3) and §9 "Phase 3, in progress"; the owner's decision of
2026-12-03 ("build what you recommend": close phase 3 now, A2's reuse to phase 2, card-change keys to phase 4).

## Global Constraints

- Every behaviour change has a `CHANGELOG.md` entry under `[Unreleased]` in the same commit.
- §4.1 of `docs/CONTINUATION_PACKAGE.md` changes only when a pipeline stage (S0–S7) changes: none does here; say so.
- The calibration uses the made-up Exampleamide delivery only; one run at a time (the script's `flock`).
- A paid run stays under its cap and on the platform's paid ledger; a reused answer costs nothing and writes no ledger row.
- No locked file (`docs/architecture/locked-files.json`) is touched.
- Tests tagged `@pytest.mark.req("T-47")`; `make lint`, `make test`, web typecheck and build stay green.

## Review Focus

1. `--again` on a folder with no finished run (no `run/` or no `report.json`): exits with a plain message, calls no model, writes nothing.
2. `--again` together with `--dry` or `--show`: refused, one mode at a time.
3. The first run's `report.json` and `baseline.json` are left as they were.
4. `--again` twice on the same folder: each is a new project, and each makes no model call.
5. The second run uses the first run's preset even when `--preset` is not given (a different preset would make every key miss).

---

### Task 1: `calibrate_dataroom.sh --again <run folder>`

**Files:**
- Modify: `deploy/dev/calibrate_dataroom.py` (`_room`, `main`)
- Modify: `deploy/server/calibrate_dataroom.sh` (usage lines only)
- Test: `services/api/tests/test_calibrate_dataroom.py`
- Modify: `CHANGELOG.md`

**Interfaces:**
- Produces: `_room(root: Path, fill, project: str = "calibration") -> DataRoomStore`.
- Produces: CLI `--again FOLDER`. It reads `FOLDER/report.json` (its `"preset"`), runs the same stages as a first run in
  `DataRoomStore(Workspace(FileProjectStore(FOLDER / "run"), "t1", f"again-{stamp}"))`, writes
  `FOLDER/again-{stamp}/report.json` (the first run's keys, plus `"again_of": str(FOLDER)` and
  `"calls": {"first": int, "again": int}`) and `FOLDER/again-{stamp}/baseline.json` (this project's rows of
  `deliveries(FOLDER / "run")`), and prints `REUSE the second run made {again} model calls (the first made {first})`.
- Calls per run: the `calls` of each project's `total` row in `deliveries(FOLDER / "run")` (`usage_report`).

- [ ] **Step 1: Write the failing tests** in `services/api/tests/test_calibrate_dataroom.py`, using the file's `server`
  fixture and `_run` helper, with a scripted model whose answers code accepts (a submit per stage, as
  `services/agents/tests/test_dataroom_cache.py::Recording` does):
  - `test_a_finished_run_run_again_as_a_new_project_asks_no_model`: a first run, then `_run(monkeypatch, "--again", folder)`;
    the output holds `REUSE the second run made 0 model calls`; `again-*/report.json` has `calls.again == 0`,
    `calls.first > 0`, `usd == 0`; the first run's `report.json` bytes are unchanged; the paid ledger has no row for the
    second run; a second `--again` makes a second `again-*` folder, also 0 calls.
  - `test_again_needs_a_finished_run_and_runs_alone`: `--again` on an empty folder exits with "no finished calibration run";
    `--again X --dry` and `--again X --show X` exit with "one at a time"; no model is called in any of them.
- [ ] **Step 2: Run them, see them fail** — `uv run pytest services/api/tests/test_calibrate_dataroom.py -k "again" -v`; expected FAIL (unrecognized argument `--again`).
- [ ] **Step 3: Implement** `--again` in `main()` and the `project` parameter of `_room` (the first run's path unchanged).
- [ ] **Step 4: Run them, see them pass**, then the whole file and `uv run ruff check deploy/dev services/api/tests`.
- [ ] **Step 5: Usage lines and CHANGELOG** — one usage line in `deploy/server/calibrate_dataroom.sh` (`--again <run folder>`; it is a run, so the lock applies); a CHANGELOG entry (what, why, impact, verified).
- [ ] **Step 6: Commit** — `git commit -m "Calibration: --again runs a finished delivery again as a new project, to prove the reuse"`.

### Task 2 (the owner): deploy and check live

- [ ] Deploy `main` from the Mac: `bash deploy/dev/deploy_to_server.sh`.
- [ ] On the server, the free preset (no cost): a first run, then `--again` on its folder. Expected: `REUSE the second run made 0 model calls`.
- [ ] Two projects for the same drug in the app; `ls ~/modeler-data/read-root/_platform/public_cache/*` shows entries for the public sources.
- [ ] Send the last lines of both runs' output.

### Task 3: close phase 3 in the docs

**Files:**
- Modify: `docs/plans/2026-11-28-agent-architecture.md` (§9 "Phase 3, in progress" → closed, with what moved and why)
- Modify: `docs/CONTINUATION_PACKAGE.md` (§4 entry for 2026-12-03; the §4 heading's date; §4.1 unchanged, said so)
- Modify: `CHANGELOG.md` (the missing session-table rows for 2026-11-28 → 29 and 2026-12-03; a "Decided" entry for the scope)

- [ ] **Step 1:** Plan §9: phase 3 closed; item 3 (A2's reuse) moved to phase 2, item 4 (card-change keys for A1, A2, A5) moved to phase 4 with the one-journey plan's P8 question stamp; what each deferral costs; the live results (from Task 2) or "pending the owner's live check".
- [ ] **Step 2:** CONTINUATION §4: a 2026-12-03 entry (phase 3 closed, `--again`, the live check's result or its pending state); the §4 heading's date; §4.1 unchanged (no stage changed).
- [ ] **Step 3:** CHANGELOG: a "Decided" entry (the scope and why); session-table rows.
- [ ] **Step 4:** `uv run pytest tests/architecture -q`; expected PASS. Commit: `git commit -m "Docs: phase 3 closed; A2's reuse to phase 2, card-change keys to phase 4 (the owner)"`.

### Finish

- [ ] Whole suite (`uv run pytest -q`, apart from the container's Temporal and vault tests), `uv run ruff check`, `npm --prefix apps/web run typecheck` and `build`.
- [ ] `/code-review` on the branch's diff against `origin/main`; fix what it finds.
- [ ] Merge `origin/main` in, push the session branch, fast-forward `main`.
- [ ] Update the progress page.
