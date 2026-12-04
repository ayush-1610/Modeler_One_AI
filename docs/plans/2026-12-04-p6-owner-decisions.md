# P6 follow-up: the owner's decisions on PR #215 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the owner's two changes to P6 (2026-12-04): each brief version has one writer, and a click on an item
someone else settled answers 200 only when it was settled to the value the click asked for.

**Architecture:** `room_decisions.write` splits each placement into code's records (a scenario's `studies`, an added
scenario's arm drafts) and the person's `edit_field`; code's are saved first as their own `code:data-room` version,
then the person's, inside the same brief lock. `settle` takes the value the click asks for (a new `RoomSettle.value`)
and, when its item is no longer open, compares it with what the brief now holds.

**Tech Stack:** Python 3.12, frozen pydantic 2, FastAPI, pytest; Next.js and TypeScript in `apps/web`; Playwright.

**Spec:** the owner's message of 2026-12-04, which decided PR #215's five open points:
1. Departure 11: split it. Save a separate `code:data-room` brief version first, then the person's version, both inside
   the same lock. Each brief version should have one writer.
2. The settle race: a click on an item someone else already settled gets 200 only if it was settled to the same value
   the click asked for. If it was settled to a different value, 409 "changed since it was shown: look again".
3. "As on Start" with shared codes: kept as built; no ruleset or requirement mapping changes; added to the open
   questions for the scientific owner.
4. The drafter reading the sent snapshot after a send: kept as built.
5. A choice the room no longer offers: kept as built.

The design it amends is `docs/plans/2026-11-30-p6-room-decision-confirmed.md` ("the note"): §3.5 (`write`,
`project_decision` step 6, `settle` steps 1 and 3), §5 (routes and crash points), §6 (`RoomSettle`) and §7 (departures
11 and 12).

## Global Constraints

- Local branch `p6-followup`, from `origin/main` at 9462ca60 (PR #215 merged). Each task commits locally; the branch is
  pushed to `claude/inspiring-einstein-191gn3` and its PR into `main` waits for the owner's review. Not merged, not
  deployed.
- Green before every commit: `make test`, `make lint` (ruff, line 130, Python 3.12), `npm --prefix apps/web run
  typecheck` and `build`. Known container-only failures, not this plan's: 14 orchestrator tests (the Temporal test
  server cannot be downloaded) and 1 data-intake vault test (the container runs as root). Run the gates one at a time
  (parallel runs were killed for memory).
- Every new test carries `@pytest.mark.req(...)` with existing ids only: T-41 (the brief), T-47 (the Data room).
- Domain models stay frozen pydantic. No locked file changes (`docs/architecture/locked-files.json`); no ruleset,
  requirement template or `ROOM_TO_BRIEF` change.
- An API contract change updates `docs/api/openapi.json` (`UPDATE_SNAPSHOTS=1 uv run pytest
  tests/architecture/test_openapi_contract.py`), `apps/web/lib/api-types.ts` (`npm --prefix apps/web run api-types`) and
  `CHANGELOG.md` in the same commit.
- Every behavior commit adds its line to this follow-up's `CHANGELOG.md` entry under `[Unreleased]`, heading
  `### Changed — P6 follow-up: the owner's decisions on PR #215 (2026-12-04)`, placed above P6's own entry.
- No model identifier in any file, test or commit message. Commit messages end with the session's attribution lines.
- Browser runs: `PLAYWRIGHT_CHROMIUM_EXECUTABLE=/opt/pw-browsers/chromium npm --prefix apps/web run e2e -- <specs> --trace
  off --timeout 180000`. They run on the stub engine: the software path only, not PBPK evidence.
- Real-file tests use `FileProjectStore(tmp_path)`; a nested brief lock hangs a test.
- `CODE` is `brief_from_room.CODE` (`"code:data-room"`); `CHANGED` is `room_decisions.CHANGED` ("changed since it was
  shown: look again").

## Review Focus

1. A crash between code's version and the person's: the brief holds an added scenario's studies and arm drafts and no
   food. Expected: Needs you shows [Apply], the send is refused, and one [Apply] writes the food there and adds no
   second scenario (Task 1, test 35).
2. Several adds in one write: code's version gives them the group's next indices in order, and the person's version
   writes each food at the index its add got (Task 1, test 34).
3. A closed two-value item whose field shows the asked value while another placement of the decision is open on that
   path (a document value equal to the choice, waiting for [Apply]). Expected: 409, not 200 (Task 2, test 36).
4. [Keep Start's] on an item another person already settled with [Keep Start's]: 200, and no second decisions row
   (Task 2, test 36).
5. The value words compare exactly as the item showed them: the applications' labels joined by ", ", "fed" or
   "fasted", and "not applicable" (Task 2, tests 36 and 37).

---

### Task 1: Each brief version has one writer (the owner's point 1; departure 11 split)

**Files:**
- Modify: `packages/project-model/src/modeler_project/room_decisions.py` (`write`, `_put`, `_save`, `project_decision`,
  `settle`; the module docstring's last paragraph)
- Modify: `services/api/src/modeler_api/dataroom_api.py` (the decide route's comment only: code's records are saved in a
  version of their own, first)
- Test: `packages/project-model/tests/test_room_decisions.py`, `services/api/tests/test_room_decisions_api.py`
- Modify: `CHANGELOG.md`

**Interfaces:**
- Produces, in `room_decisions.py`:

  ```python
  class Written(NamedTuple):
      code: ProjectBrief       # the brief with code's records only: saved first, as CODE, when code_paths is not empty
      brief: ProjectBrief      # `code` with every person's write on it: saved second, in the person's name
      paths: list[str]         # the person's paths written (an add's at the index its add got)
      code_paths: list[str]    # the paths code wrote: a scenario's `studies`, an add's route, dose, product, population

  def write(brief: ProjectBrief, placements: Iterable[Placement], *, by: str | None = None,
            start: NeedValue | None = None) -> Written
  def _save(room: DataRoomStore, written: Written, *, actor: str, reason: str) -> None
  ```

- `write` runs code's part of every `write` placement first, in order, then each person's part on the paths code's part
  resolved. Code's part is what `_put` writes with `agent_set(..., by=CODE)` today: an add's `studies` at the group's
  length at that moment and its `draft` fields at the same index; a `set_studies` placement's `studies` when `stamp` and
  not `fed_arm`. The person's part is `_put`'s `edit_field`, unchanged (value, status, citations, decision id, note).
  `start` is passed to the person's note of each placement, as `_put(..., start=)` does today ([Use the room's] passes
  one placement).
- `_save`: when `written.code_paths` is not empty, first `save_brief(room.ws, written.code, actor=CODE,
  reason=f"drafted by code for the Data room, ahead of {actor}'s version: {', '.join(written.code_paths)}")`; then
  `save_brief(room.ws, written.brief, actor=actor, reason=reason)`; then `refresh_data_plan(room.ws, actor=actor,
  reason="derived from the brief")`, once, after the person's version.
- `project_decision` and `settle` call `write` and `_save` as above; return values and refusals are unchanged.

- [ ] **Step 1: Write the failing tests**

  - Test 34, `test_each_brief_version_has_one_writer` (pm, `@pytest.mark.req("T-41")`). A test helper
    `_writers(ws, after: int) -> list[tuple[str, set[str]]]` gives, for each brief version after version `after`, its
    `created_by` and the `by` of every record (fields and every group item's sub-records) that is new or differs from
    the previous version's. Assert every pair's set equals `{created_by}`, and, case by case:
    - (a) the setup of `test_a_scenario_the_projection_adds_carries_its_arms_code_drafts` (B's scenario added): two
      versions, `[("code:data-room", {"code:data-room"}), ("u2", {"u2"})]`; the first's reason starts "drafted by code
      for the Data room, ahead of u2's version: " and names `scenarios[2].studies`; the data plan's `created_by` is
      "u2" and it derives from the second version.
    - (b) two adds in one write (a brief with no scenario for either arm of EX-01, the food decided): code's version
      holds both added scenarios at indices n and n+1 with their studies and drafts, and the person's version writes
      `scenarios[n].food_state` and `scenarios[n+1].food_state`, matching each add's arm.
    - (c) [Apply] on a choice made before P6 over a scenario with no studies that pass 4 gives the arm (a `set_studies`
      placement): code's version writes only that scenario's `studies`, then the clicker's version its food.
    - (d) the applications decide: one version, by the decider (no code part).
  - Test 35, `test_a_crash_between_codes_version_and_the_persons_shows_apply` (api, `@pytest.mark.req("T-47")`): a food
    decide through the route that adds a scenario, with `save_brief` as `room_decisions` imports it patched to raise on
    its second call: the decide answers 500; the head is code's version (`created_by` "code:data-room"), whose added
    scenario holds its `studies` and arm drafts and no `food_state`; Needs you shows `brief:food:EX-01` (kind
    `not_in_brief`, takes `["apply"]`); the send's `blocked` names it; one [Apply] writes `food_state` there (EDITED,
    the clicker, the decision id), adds no scenario, writes exactly one version (the clicker's), and leaves no item.
  - Every existing `write(...)` call in the tests unpacks the new `Written` (`.brief`, `.paths`); assertions on version
    counts that now see code's version first change to count it, each with a comment naming the owner's point 1.

- [ ] **Step 2: Run the tests to see them fail**

  Run: `uv run pytest packages/project-model/tests/test_room_decisions.py services/api/tests/test_room_decisions_api.py -q`
  Expected: tests 34 and 35 fail (one version holds code's and the person's records; no crash leaves code's version).

- [ ] **Step 3: Implement `Written`, `write` and `_save` as in Interfaces**

- [ ] **Step 4: Run the tests, then the gates**

  Run the two files, then `make test`, `make lint`. Expected: all pass, save the known container-only failures.

- [ ] **Step 5: CHANGELOG and commit**

  The follow-up's heading (Global Constraints) with this point's line: what (code's records in their own version,
  first, inside the same lock), why (the owner: each brief version has one writer; 21 CFR Part 11 actor per version),
  impact (a decide or click that adds a scenario or sets `studies` now makes two versions; a crash between them shows
  [Apply]; the data plan is derived once, from the person's version).

### Task 2: A click on a closed item answers by the value it asked for (the owner's point 2)

**Files:**
- Modify: `packages/project-model/src/modeler_project/room_decisions.py` (`settle`)
- Modify: `services/api/src/modeler_api/dataroom_api.py` (`RoomSettle.value`, the route passes it)
- Modify: `apps/web/components/dataroom/acts.ts` (`settle` takes `value`), `apps/web/components/dataroom/overview.tsx`
  (each button sends its side's value)
- Regenerate: `docs/api/openapi.json`, `apps/web/lib/api-types.ts`
- Test: `packages/project-model/tests/test_room_decisions.py`, `services/api/tests/test_room_decisions_api.py`,
  `services/api/tests/test_dataroom_api.py` (`test_settle_is_typed_and_guarded`)
- Modify: `CHANGELOG.md`

**Interfaces:**
- `settle(room, view, read, *, decision, take, path, seen, value: str, by) -> list[str]`. `value` is what the click
  asks for, in the words its item showed: the item's `values` entry with side "start" for take "start", else side
  "room".
- `RoomSettle` gains `value: str = Field(max_length=2000, description="the value the click asks for, as its item showed
  it: the room's side for apply and room, Start's side for start")`, required.
- Web: `Acts.settle: (decision, take, path, seen, value) => Promise<Outcome>`; `overview.tsx` passes
  `(n.values ?? []).find((v) => v.side === (take === "start" ? "start" : "room"))?.value ?? ""`.

The rule, inside the brief lock, after `placed` and `item` are built as today:
- **Item open:** refuse `CHANGED` when `seen` differs or the rows differ from `read` (as today); then "<take words> is not
  offered for this item" when the item does not offer `take` (as today); then refuse `CHANGED` when `value` is not the
  item's value for `take`. Otherwise write as today.
- **No brief:** `CHANGED` (it was 200): nothing can have been shown, so nothing was settled to the click's value.
- **Item not open:**
  - `_removed(head, path)`: `CHANGED`, as today (departure 12).
  - `path` given: `CHANGED` when `path` is no brief field (`BriefPathError`; it was 200), or a placement of the decision
    on `path` is open, or the field's shown words (`_start_value(head.get(path)).value`) differ from `value`. Otherwise
    `[]`: 200, nothing written.
  - `path` empty ([Apply]'s item): `[]` when no placement of the decision is open (`placed` is empty) and a pick in force
    shows `value` (`_room_value(pick).value == value`); otherwise `CHANGED`.
- Unchanged: [Keep Start's] whose own decide is followed by another decide before its re-read still answers 200 and
  writes nothing more (its row is recorded; the later decide's route projects its own).

- [ ] **Step 1: Write the failing tests**

  - Test 36, `test_a_click_on_an_item_someone_else_settled_answers_by_the_value` (pm, `@pytest.mark.req("T-47")`),
    parametrised over the first click (u2) and the second (u1) on the same shown two-value item (`_with_two_values`:
    Start's APP-05 by u1, the room's food_effect by u2), each pair on a fresh project:
    - room then room: u1's click returns `[]`; one brief version from both clicks; no decisions row from u1.
    - start then start: u1's returns `[]`; the decisions rows equal those after u2's click (no second row).
    - room then start, and start then room: u1's raises `SettleRefused` matching "changed since it was shown"; no brief
      version and no decisions row from u1.
    And, unparametrised in the same test file:
    - an open item clicked with a value other than its side's: `CHANGED`, nothing written;
    - a path that is no brief field (`"scenarios[x].food_state"`): `CHANGED` (was 200);
    - [Use the room's] after a third person (u3) set the field on Start to the room's value: `[]`;
    - [Apply] twice by two people on a choice with no projection (`store.decide` alone): the second returns `[]`;
      after a third person's decide of another choice is projected in between: `CHANGED`;
    - a closed two-value item whose field shows the asked value while the decision's `write` placement on that path is
      open (an EXTRACTED value equal to the choice): `CHANGED`.
  - Test 37, `test_settle_answers_a_closed_item_by_the_value_it_asked_for` (api, `@pytest.mark.req("T-47")`): through
    the route with two clients shown the same food two-value item: the same take twice gives 200 then 200 with one
    brief version; different takes give 200 then 409 with `detail` "changed since it was shown: look again", and
    nothing written by the second.
  - `test_settle_is_typed_and_guarded`: the body carries `value`; a body without it answers 422; its "no item open"
    click now answers 409 (no pick in force shows its value; the 200 of a closed item is test 37's).
  - The test helpers `_settle` (api) and `_click` (pm), and every direct `settle(...)` call, pass the shown value.

- [ ] **Step 2: Run the tests to see them fail**

  Run: `uv run pytest packages/project-model/tests/test_room_decisions.py services/api/tests/test_room_decisions_api.py
  services/api/tests/test_dataroom_api.py -q`. Expected: `settle` takes no `value`; the route forbids it (extra).

- [ ] **Step 3: Implement the rule, the route field and the web call**

- [ ] **Step 4: Contract, tests and the browser**

  `UPDATE_SNAPSHOTS=1 uv run pytest tests/architecture/test_openapi_contract.py`, then `npm --prefix apps/web run
  api-types`. Then `make test`, `make lint`, `npm --prefix apps/web run typecheck`, `npm --prefix apps/web run build`,
  and the browser specs that click a settle button: `e2e/release-model.spec.ts` and `e2e/dataroom-to-start.spec.ts`.
  Expected: all pass, save the known container-only failures.

- [ ] **Step 5: CHANGELOG and commit**

  This point's line under the follow-up's heading: what (the rule above), why (the owner: a click that lost a race to
  another value must not read as done), impact (contract: `RoomSettle.value`, required; a browser tab older than the
  deploy gets 422 on a click until it reloads; a malformed path now answers 409).

### Task 3: The note, the SME list and the status docs

**Files:**
- Modify: `docs/plans/2026-11-30-p6-room-decision-confirmed.md` (§7 departures 11 and 12 amended, 13 and 14 added; §8
  tests 34 to 37; a new §10)
- Modify: `docs/SME_SIGNOFF.md` (§2, one row)
- Modify: `docs/plans/2026-11-28-one-journey.md` (the P6 row's contract cell: `RoomSettle.value`)
- Modify: `docs/CONTINUATION_PACKAGE.md` (§4's P6 entry: PR #215 merged; this follow-up; §4.1 unchanged)
- Modify: `CHANGELOG.md` (the docs line of the follow-up's entry)

- [ ] **Step 1: The note.**
  - Departure 11: its records by code are saved in a version of code's own, ahead of the person's (departure 13).
  - Departure 12: "a malformed path still answers 200" becomes "a path that is no brief field is refused too
    (departure 14)".
  - Departure 13 (the owner, 2026-12-04): each brief version has one writer. Code's records (a scenario's `studies`, an
    added scenario's arm drafts) are saved as a `code:data-room` version, then the person's, inside the same brief
    lock; the data plan is derived once, after the person's. §3.5 (`write`; `project_decision` step 6; `settle` step 3)
    and §5's routes table give way to this. §5's crash table gains a row: after code's version, before the person's,
    the brief holds code's records only; `pending` shows `not_in_brief`, the send is refused, and [Apply] writes the
    food on the scenario code made, adding none.
  - Departure 14 (the owner, 2026-12-04): §3.5 `settle` step 1's "Not open: 200" and §6's Answer give way to the rule of
    Task 2, with `RoomSettle.value` (contract). The note's §9-point-2 contradiction (§3.5 step 1 against §5) is settled
    by it.
  - §8: tests 34 to 37 with their files, as in Tasks 1 and 2.
  - §10, "The owner's decisions on P6's PR (decided 2026-12-04)": the five points as the Spec section words them.
- [ ] **Step 2: `docs/SME_SIGNOFF.md` §2 row.** Item "Room applications from Start's codes ("As on Start", P6)"; file
  `modeler_project/room_basis.py` (`ROOM_TO_BRIEF`) and `modeler_project/dataroom/checklist.py`
  (`chosen_applications`); version "P6, 2026-12-04"; what the SME decides: a Start code shared by several room
  applications puts each of them in force (APP-03: `ddi_victim` and `ddi_perpetrator`; APP-10: the two the mapping
  gives it, read from `ROOM_TO_BRIEF`), so the checklist asks for more data, never less. **Open:** keep it, or should a
  shared code ask which application? Kept as built by the owner, 2026-12-04, until the SME confirms.
- [ ] **Step 3: The one-journey plan's P6 row, the continuation doc's §4, and the CHANGELOG docs line.**
- [ ] **Step 4: Check and commit.** `make test` (the doc-link and architecture tests), `make lint`. Commit.
