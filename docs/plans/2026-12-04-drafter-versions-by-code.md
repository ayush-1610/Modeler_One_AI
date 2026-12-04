# The drafter's brief versions saved as code Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the brief versions the Data room's drafter saves carry code as their writer, not the person who asked.

**Architecture:** `draft_brief_from_room` (`packages/project-model/src/modeler_project/brief_from_room.py`) drafts two
kinds of code records in one pure pass (`draft_from_room`): the room's drafts, written by `CODE` (`"code:data-room"`), and
the ICH M15 ratings, written by the rule's `RULE` (`"code:m15-draft-rule"`, `risk_draft.py:24`). Today both are saved in
one version whose actor is the person who asked. After this plan the room's drafts are saved in a version by `CODE`, and
the rule's ratings, when it drafted any, in a version of their own by `RULE`, each with a reason naming who asked. The two
callers (`brief_api.py:661`, "Fill from Data room"; `dataroom_api.py:336-343`, the room's redraft when a person confirms
the question card or sends the room) are unchanged: they pass `by`, the person.

**Tech Stack:** Python 3.12, pydantic (frozen), pytest; no web or contract change.

**Spec:** the owner's decisions on PR #216's open points (2026-12-04), quoted in Global Constraints. The P6 note
(`docs/plans/2026-11-30-p6-room-decision-confirmed.md`) departure 13 and §10 point 1 record the gap this closes.

## Global Constraints

- The owner, 2026-12-04, point 1: "The drafter's versions: save them as code:data-room too. 'Fill from Data room' and the
  room's redraft save code's records in a version by code:data-room, with a reason naming who asked. A person's own edits
  stay in their name."
- The owner, 2026-12-04 (PR #215's point 1): each brief version has one writer.
- Point 2 (a second [Apply] beside an open two-value item): kept as built, no contract change. Point 3 ("As on Start"):
  kept as built until the scientific owner answers. Neither is changed here.
- `CODE` is `brief_from_room.CODE`; `RULE` is `risk_draft.RULE`. Never invent another writer name.
- No locked file changes (`docs/architecture/locked-files.json`); `risk_draft.py`, `brief_from_room.py`, `brief_api.py`
  and `dataroom_api.py` are not locked. No ruleset, requirement template or `m15_draft.yaml` change.
- Every behaviour commit adds to one CHANGELOG entry under `[Unreleased]`: "### Changed — the Data room's drafter saves
  its brief versions as code (the owner's point 1 on PR #216) (2026-12-04)".
- Tests carry `@pytest.mark.req("T-41")` (the brief) or `T-47` (the Data room); T-50 is the model plan and MAP signature.

## Rulings (the controller's, before Task 1)

1. **The ICH M15 rule's ratings get a version of their own, by `RULE`.** They are code's records too, but written by
   `code:m15-draft-rule`, so one version by `CODE` holding them would have two writers, against the owner's point 1 on
   PR #215. Cost if wrong: a fill that drafts ratings makes one more version; folding them into `CODE`'s version later is
   a one-line change.
2. **The data plan is derived once, after the drafter's versions, in the name of who asked, as today.** P6 derives it in
   the person's name too (`room_decisions._save`). Cost if wrong: the data plan's version names the person, as today.
3. **A1's extraction (`brief_api.py:257-265`) is out of scope.** It saves A1's, code's and the rule's records in one
   version by A1's run or "system"; the owner's point names only the drafter. Recorded as a known gap for the owner.

## Review Focus

1. A fill that drafts nothing makes no version (as today), and one that drafts only ratings makes only the rule's.
2. A crash after the room's version, before the rule's: the head holds the room's drafts and no ratings; the next fill
   drafts the ratings alone, in the rule's version, and drafts nothing else again.
3. A person's value is never written by the drafter (as today): the versions hold only `CODE`'s or `RULE`'s records.
4. The room's redraft on confirming the card: code's versions first, then the person's confirming version
   (`confirm_card_in_brief`), each with one writer.
5. Existing tests that read the drafter's version's `created_by` or `reason` change to the new values, each with a
   comment naming the owner's point.

---

### Task 1: The drafter saves code's versions

**Files:**
- Modify: `packages/project-model/src/modeler_project/brief_from_room.py` (`draft_from_room`, `draft_brief_from_room`)
- Test: `packages/project-model/tests/test_brief_from_room.py`, `services/api/tests/test_brief_from_room_api.py`,
  `services/api/tests/test_dataroom_api.py` (only where they read the drafter's version)
- Modify: `CHANGELOG.md`

**Interfaces:**
- Produces, in `brief_from_room.py`:

  ```python
  class Drafts(NamedTuple):
      room: ProjectBrief      # the brief with the room's drafts, by CODE
      brief: ProjectBrief     # `room` with the rule's ratings on it, by RULE
      drafted: list[str]      # the room's paths drafted, in order, no repeats
      ruled: list[str]        # the rule's paths drafted
      kept: list[str]

  def drafts_from_room(brief: ProjectBrief, basis: RoomBasis, *, proposal: list[str] | tuple[str, ...] = ()) -> Drafts
  ```

  `draft_from_room` keeps its signature and result (`(drafts.brief, drafted + ruled, kept)`), built on
  `drafts_from_room`. `draft_brief_from_room` keeps its signature and return value (`drafted` lists both, as today).
- Inside the brief lock, `draft_brief_from_room` saves:
  1. when `drafted`: `save_brief(ws, drafts.room, actor=CODE, reason=f"drafted from the Data room, asked by {by}: {paths}")`;
  2. when `ruled`: `save_brief(ws, drafts.brief, actor=RULE, reason=f"the ICH M15 ratings drafted by the rule from the
     brief's question and context of use, asked by {by}: {paths}")`;
  3. when either saved: `refresh_data_plan(ws, actor=by, reason="derived from the brief")`, once.

- [ ] **Step 1: Write the failing tests** (`test_brief_from_room.py`)
  - `test_the_drafters_versions_have_code_as_their_writer`: a fill on a brief with the room's card confirmed and no
    ratings makes two versions: the first by `CODE`, reason starting "drafted from the Data room, asked by u1: ", every
    record new or changed in it written by `CODE`; the second by `RULE`, reason starting "the ICH M15 ratings drafted by
    the rule from the brief's question and context of use, asked by u1: ", every record new or changed in it by `RULE`.
    The data plan's latest version is by "u1" and derives from the second. A second fill makes no version.
  - `test_a_fill_that_drafts_only_ratings_makes_only_the_rules_version`: the room's drafts already in the brief and the
    ratings empty: one version, by `RULE`.
  - `test_a_crash_between_the_drafters_versions_is_mended_by_the_next_fill`: `save_brief` as `brief_from_room` imports it
    patched to raise on its second call: the head is the room's version, by `CODE`, with no rating; the next fill writes
    one version, by `RULE`, holding the ratings, and drafts no room path again.
  - `test_the_brief_is_saved_by_its_writers_and_the_data_plan_follows` changes to the new versions (a comment names the
    owner's point).
- [ ] **Step 2: Run them to see them fail** — `uv run pytest packages/project-model/tests/test_brief_from_room.py -q`.
  Expected: the new tests fail on `created_by` (today "u1", one version).
- [ ] **Step 3: Implement `Drafts`, `drafts_from_room` and the saves as in Interfaces.**
- [ ] **Step 4: The API tests.** In `services/api/tests/test_brief_from_room_api.py` and `test_dataroom_api.py`, any
  assertion on the drafter's version's `created_by`, `reason` or version count changes to the new values, with a comment
  naming the owner's point. Add one route test,
  `test_confirming_the_card_saves_codes_versions_then_the_persons` (api): a card confirmed through the room's route
  gives, in order, the drafter's version by `CODE`, the rule's by `RULE` (when ratings are drafted), then
  `confirm_card_in_brief`'s by the person; each version's changed records are by its writer.
- [ ] **Step 5: Gates** — the three test files, then `make test` (known environmental failures: 14 orchestrator, 1 vault),
  `make lint`, one at a time.
- [ ] **Step 6: CHANGELOG and commit.** The heading in Global Constraints with What, Why (the owner's point 1 on PR #216;
  21 CFR Part 11: a version's actor made every record it changed), Known gap (ruling 3: A1's extraction), Impact (a fill or
  redraft that drafts makes one or two versions by code; the History shows `code:data-room` and `code:m15-draft-rule` with
  who asked in the reason; the data plan as today; no contract change), Tests.

### Task 2: The docs

**Files:**
- Modify: `docs/plans/2026-11-30-p6-room-decision-confirmed.md` (departure 13; §10 point 1; a new departure 15 if 13 is
  not the right place, said in the report), `docs/CONTINUATION_PACKAGE.md` §4, `CHANGELOG.md`

- [ ] **Step 1:** Departure 13 and §10 point 1: the drafter's gap is closed by the owner's decision on PR #216 (point 1),
  built here, with rulings 1 to 3 in one sentence each; the A1 extraction gap stays open.
- [ ] **Step 2:** CONTINUATION_PACKAGE §4: the line "PR #216, open for the owner's review" says PR #216 was merged
  (2026-12-04); a new paragraph names this change, the owner's points 2 and 3 kept as built, and A1's gap. §4.1 is
  unchanged (no stage changes status).
- [ ] **Step 3:** A CHANGELOG docs line in this entry. Commit.
