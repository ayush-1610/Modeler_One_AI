# Counts, the fasting key, and papers beside client data: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Carry out the owner's three decisions of 2026-12-04 on the calibration's open items: count facts, the
fasting key, and a paper that disagrees with client data.

**Architecture:** All three changes are deterministic code in the data room (`modeler_project.dataroom`) and the
calibration script. No model prompt and no ruleset change. No fact that passes the checks today is refused afterwards,
so cached answers stay accepted and `--again` / `--show` still make no model call.

**Tech Stack:** Python 3.12, pydantic (frozen), pytest, ruff (line 130), uv workspace.

**Spec:** The owner's decisions of 2026-12-04 (quoted under each task), and the answers to the questions in §0.

## 0. What the code says, and the owner's answers (2026-12-04)

Answered: excluded_subjects stays a subject list (count wording is flagged, not converted); the conversion covers
n_planned, n_dosed and n_completed with no new field; decision 3 applies to the data room only.

- **`study.excluded_subjects` is a list of subject IDs, not a count.** The extraction prompt says so
  (`extract.py:352`), and `clinical.py:639` uses it to drop the listed subjects from the completed set. In the made-up
  delivery, "Subjects withdrawn: 4 (adverse event in period 2)" means **subject 4**: there are 8 subjects and only
  subject 4's data stop early (`synthetic.py:68`), and `test_dataroom.py:122` asserts it. The live run's
  "4 subjects withdrawn (adverse event in period 2)" is the model reading subject 4 as four subjects. Converting that
  phrase to the count 4 would score "OK" while meaning something else.
  **Recommended:** the conversion covers the count fields; a count-worded `excluded_subjects` value is kept as text,
  flagged for a person, and no longer read for subject IDs. The calibration fact stays a miss in that case, now with
  a flag that says why.
- **There is no "number enrolled" field.** The count fields are `study.n_planned` ("subjects planned"),
  `study.n_dosed` and `study.n_completed`. **Recommended:** convert those three and add no field. A new
  `study.n_enrolled` would need a vocabulary entry, a prompt change, and a fresh extraction.
- **Item 3 touches no ruleset file.** The change is in `assemble.py`. The locked `pbpk_domain/rulesets/*.yaml`,
  `dataroom_rules.yaml` (its 1 % tolerance is reused unchanged) and `source_selection.yaml` all stay as they are.
- **Not touched:** the client-review compound card (`client_review.py:494`, a 2-fold client-versus-paper "conflict"
  that lets a person keep the paper) and the CPF's 2-fold flag (`evidence_register.flag_conflicts`). Both are outside
  the room. Extending decision 3 to them would be a separate change.

## Global Constraints

- No change to `packages/pbpk-domain/src/pbpk_domain/rulesets/*.yaml`, `dataroom_rules.yaml`, `source_selection.yaml`,
  or any file in `docs/architecture/locked-files.json`.
- A fact that is `ok` today stays `ok`. `check_fact` never newly refuses a fact, because `_accepted` (stages.py:296)
  re-asks a model when a cached answer fails a check.
- `Value` and `Problem` keep their fields, so the API contract (`docs/api/openapi.json`) does not change.
- Every commit that changes behaviour adds a `CHANGELOG.md` entry under `[Unreleased]` in the same commit. No S0–S7
  stage changes status, so §4.1 of the continuation doc is not touched.
- Tests carry `pytest.mark.req("T-47")`, like their neighbours. Run `make lint` and `make test` (with the container's
  usual deselects: `services/orchestrator/tests/test_campaign_workflows.py` and the vault tests) before each commit.
- The owner's copy, verbatim: a disagreeing paper's note reads `a published source reports X`.

## Review Focus

1. A subject list that looks like a count, such as "Subject 12 excluded", "12" quoted from a data row, "S03", or
   "101, 102": it stays a list, it is not flagged, and its subjects are still dropped from the completed set.
2. A count with a bound ("at least 24 subjects"), a spelled number ("twenty-four"), or a decimal ("24.5"): it is not
   converted, and the flag is raised.
3. A model note that already holds the rest of the phrase: the note is not duplicated.
4. A paper within the 1 % tolerance of the client value: the value is "verified" with no note. One agreeing paper
   plus one disagreeing paper: "verified", with a note that names only the disagreeing paper.
5. `--show` on a second run whose first run's folder is missing: a clear error, not a traceback.

---

### Task 1: Count facts

Owner (2026-12-04): "convert, but narrowly. Only for count fields …, and only when the phrase holds exactly one
number. Keep the rest of the phrase as the note and the original quote as the source. If there is no number or more
than one, keep the text and flag it for a person."

**Files:**
- Modify: `packages/project-model/src/modeler_project/dataroom/extract.py` (the constants beside `_SUBJECT_LISTS`
  at :301; `check_fact` :332–369)
- Modify: `packages/project-model/src/modeler_project/dataroom/assemble.py` (`assemble`, after the `FACT_REFUSED`
  loop at ~:1104)
- Modify: `packages/project-model/src/modeler_project/dataroom/layout.py` (`NEEDS_YOU`, `CHECK_SECTION` :75)
- Modify: `packages/project-model/src/modeler_project/dataroom/clinical.py` (`subjects_in` :60; the excluded map :639)
- Create: `packages/project-model/tests/test_dataroom_counts.py`
- Modify: `CHANGELOG.md`

**Interfaces (produces):**
- `COUNT_FIELDS: tuple[str, ...] = ("study.n_planned", "study.n_dosed", "study.n_completed")` in extract.py
- `count_in(value: str) -> tuple[int | None, str]` in extract.py. Returns the count and the rest of the phrase when
  the value holds exactly one number, that number is whole, and it is not a bound (`_BOUND`). Otherwise it returns
  `(None, "")`. The rest is the value without the number, with whitespace collapsed and surrounding punctuation and
  one enclosing pair of brackets stripped.
- `worded_as_count(value: str) -> bool` in extract.py. True when the value states a number of subjects instead of
  naming them: a digit or a spelled number from one to twenty, then optionally one adjective, then a plural subject
  word (subjects, volunteers, patients or participants). Examples: "4 subjects withdrawn", "two healthy volunteers".
- Problem codes: `COUNT_NOT_ONE_NUMBER` and `COUNT_NOT_SUBJECTS`, each with a `NEEDS_YOU` title and
  `CHECK_SECTION` = `"model_input/design"`.

- [ ] **Step 1: Write the failing tests** in `test_dataroom_counts.py`:

```python
@pytest.mark.parametrize(("value", "count", "rest"), [
    ("24", 24, ""), ("24 healthy subjects", 24, "healthy subjects"), ("26 subjects enrolled.", 26, "subjects enrolled"),
    ("24 (twelve per sequence)", 24, "twelve per sequence"),
    ("24 (12 per sequence)", None, ""), ("at least 24 subjects", None, ""), ("twenty-four", None, ""),
    ("24.5", None, ""), ("", None, "")])
def test_a_count_is_its_one_whole_number_and_the_rest_of_the_phrase(value, count, rest):
    assert count_in(value) == (count, rest)

def test_a_count_field_holds_the_number_with_the_rest_as_its_note_and_its_quote_unchanged():
    # check_fact on study.n_dosed "24 healthy subjects" (quote "24 healthy subjects were dosed"):
    # number == 24.0, fact.note == "healthy subjects", chip.text == the quote, fact.value unchanged ("24 healthy subjects")

def test_a_note_the_model_gave_is_kept_and_not_repeated():
    # value "24 (twelve per sequence)", note "twelve per sequence" -> note "twelve per sequence"
    # value "24 healthy subjects", note "per protocol" -> note "healthy subjects; per protocol"

@pytest.mark.parametrize("value", ["24 (12 per sequence)", "about twenty", "at least 24 subjects"])
def test_a_count_field_without_one_number_keeps_its_text_and_is_flagged(value, room):
    # the room's n_dosed Value has value == the phrase; one view problem COUNT_NOT_ONE_NUMBER naming the field and the
    # phrase; build_layout has a NeedItem id "check:COUNT_NOT_ONE_NUMBER:" in section "design"; the fact is ok (not refused)

@pytest.mark.parametrize("value", ["4 subjects withdrawn (adverse event in period 2)", "two subjects were withdrawn"])
def test_a_count_where_the_subjects_are_named_is_kept_flagged_and_not_read_as_subjects(value, room):
    # excluded_subjects with that value: one COUNT_NOT_SUBJECTS problem; no SUBJECTS_NOT_IN_DATA; the completed set is
    # the data's own (subject 4 out only because its sampling stopped early); the fact is ok

@pytest.mark.parametrize("value", ["S03", "101, 102", "Subject 12 excluded", "12"])
def test_a_subject_list_is_neither_converted_nor_flagged(value):
    assert not worded_as_count(value)

def test_a_subject_with_its_reason_in_brackets_is_that_subject():
    assert subjects_in("4 (adverse event in period 2)", [str(i) for i in range(1, 9)]) == ["4"]
    assert subjects_in("14 (01, 02, 06)", []) == ["1", "2", "6"]       # a count, then the subjects: as before
```

- [ ] **Step 2: Run** `uv run pytest packages/project-model/tests/test_dataroom_counts.py -q`. Expected: FAIL
  (`count_in` and `worded_as_count` are not defined).
- [ ] **Step 3: Implement.**
  - extract.py: add `count_in` and `worded_as_count`. In `check_fact`, for a field in `COUNT_FIELDS` whose
    `count_in` gives a count, return `number=float(count)` and `fact.model_copy(update={"note": …})`, with the note
    being the rest (merged with the model's note as in the test). Every other field keeps `number_of`.
  - assemble.py: after the `FACT_REFUSED` loop, for each ok fact in `COUNT_FIELDS` with no count, raise
    `Problem(code="COUNT_NOT_ONE_NUMBER", where=f.chip, message=f"{label} “{value}” ({file}): no single whole number in it: enter the count")`.
    For each ok `study.excluded_subjects` fact that is `worded_as_count`, raise
    `Problem(code="COUNT_NOT_SUBJECTS", where=f.chip, message=f"… “{value}” ({file}): a count where the subjects are named: name them")`.
  - layout.py: `NEEDS_YOU["COUNT_NOT_ONE_NUMBER"] = "A count that is not one number: enter it"`;
    `NEEDS_YOU["COUNT_NOT_SUBJECTS"] = "Withdrawn or excluded subjects given as a count: name them"`. Both get
    `CHECK_SECTION` = `"model_input/design"`.
  - clinical.py: the excluded map at :639 skips facts that are `worded_as_count`. In `subjects_in`, the
    "count (subjects)" form applies only when the bracket holds subject IDs (every token has a digit). Otherwise the
    bracket is a reason, and the number before it is the subject.
- [ ] **Step 4: Run** the new file, then `uv run pytest packages/project-model/tests -q`. Expected: PASS, including
  `test_dataroom_recorded.py` (still ≥ 56 OK) and `test_dataroom_file_names.py` (the key still scores all OK but
  the regulator).
- [ ] **Step 5: Commit** with a CHANGELOG entry, "Changed — a count field holds its one number …". Name the fields,
  the two flags, the subject-4 reading, and the calibration effect (the live phrase is now flagged, not scored OK).

### Task 2: The fasting key, and `--show` for a second run

Owner (2026-12-04): "accept 'overnight fast' as an alternative wording for this one fact only; do not loosen the
scorer's word matching in general. Re-score the earlier calibration runs with --show so the baselines stay comparable,
and record the key change."

**Files:**
- Modify: `packages/project-model/src/modeler_project/dataroom/synthetic.py` (`score_room` :345)
- Modify: `deploy/dev/calibrate_dataroom.py` (the `--show` branch :161–176, which today refuses an `again-*` folder)
- Modify: `packages/project-model/tests/test_dataroom_file_names.py` or a new test beside it
- Modify: `services/api/tests/test_calibrate_dataroom.py` (replaces
  `test_show_on_a_second_runs_folder_says_to_use_the_first_runs`)
- Modify: `CHANGELOG.md`

**Interfaces (produces):** `ALSO_RIGHT: dict[str, tuple[str, ...]] = {"study.fasting": ("overnight fast",)}` in
synthetic.py. Keys are field names; a study fact's key `study.fasting[EX-01]` is looked up by the part before `[`.

- [ ] **Step 1: Write the failing tests:**

```python
def test_overnight_fast_is_right_for_the_fasting_fact_only():
    # score_room of a room whose EX-01 study.fasting is "overnight fast" -> that row is OK
    # the same room with study.design "crossover" (the key: "open two-period crossover") -> that row is still WRONG

def test_show_scores_a_second_runs_room(server, monkeypatch, capsys):
    # a first run, then --again; --show on the again folder prints "ACCURACY" with the again room's score and makes
    # no model call; --show on an again folder whose first run's folder is gone exits with a message naming it
```

- [ ] **Step 2: Run** both. Expected: FAIL (the row is WRONG; `--show` refuses an `again-*` folder).
- [ ] **Step 3: Implement.** `score_room` passes `ALSO_RIGHT.get(field, ())` for study facts, and `add` accepts a
  row when the key's wording or any alternative passes the same words-in-order test. `--show` on a folder whose
  report has `again_of` reads the store at `<again_of>/run` with the project named after the folder (`again-<stamp>`).
- [ ] **Step 4: Run** `uv run pytest packages/project-model/tests services/api/tests/test_calibrate_dataroom.py -q`.
  Expected: PASS.
- [ ] **Step 5: Commit** with a CHANGELOG entry, "Changed — calibration key: study.fasting also accepts
  'overnight fast' …". Say the scores before this commit are not comparable without a re-score, which Task 4 does.

### Task 3: A paper that disagrees with client data is a note

Owner (2026-12-04): "client data stays the value the room uses, and a disagreeing paper never replaces it. Instead of
a blocking conflict, show the paper's value as a note on that value ('a published source reports X')."

**Files:**
- Modify: `packages/project-model/src/modeler_project/dataroom/assemble.py` (`_value_status` :150, `_values` :166)
- Modify: `packages/project-model/tests/test_dataroom.py` (beside
  `test_sources_that_disagree_block_sending_until_a_person_chooses` :615)
- Modify: `CHANGELOG.md`

**Interfaces:** `_values` keeps its signature. Within one group, a fact is the client's when its chip's file is not in
`literature_files`.

- [ ] **Step 1: Write the failing tests** (the paper file triaged with topic "literature", as at test_dataroom.py:747):

```python
def test_a_paper_that_disagrees_with_the_client_is_a_note_and_does_not_block(room):
    # client mw 412.5 g/mol (mw1.txt), paper 421.5 g/mol (paper.txt, literature): phys.mw value 412.5, status "sponsor",
    # note contains "a published source reports 421.5 g/mol (paper.txt", others == (), sources hold only mw1.txt's chip;
    # no NeedItem "conflict:substance.mw…"; plan_publication(...).blocked has no "sources disagree"

def test_a_paper_that_agrees_verifies_the_client_value(room):
    # paper 413.0 (within 1 %): status "verified", no "published source" note

def test_one_agreeing_and_one_disagreeing_paper(room):
    # status "verified", the note names only the disagreeing paper

def test_papers_alone_that_disagree_are_still_a_conflict(room):
    # two literature files, no client fact: status "conflict" (unchanged)
```

  The existing `test_sources_that_disagree_block_sending_until_a_person_chooses` (two client files) stays as it is
  and must still pass.
- [ ] **Step 2: Run** them. Expected: FAIL (status "conflict").
- [ ] **Step 3: Implement.** In a group with both client facts and paper facts, the status comes from the client
  facts plus the papers that agree with them (same tolerance rule; a paper agrees when adding it to the client facts
  does not make them disagree). `first` is the first client fact. `sources` are the client chips and the agreeing
  papers' chips. Each disagreeing paper adds
  `f"a published source reports {value}{' ' + unit if unit else ''} ({chip.file}, {chip.part})"` to the note, joined
  after the model's note with "; ". A group of client facts only, or of paper facts only, works as it does today.
- [ ] **Step 4: Run** `uv run pytest packages/project-model/tests services/api/tests -q`. Expected: PASS.
- [ ] **Step 5: Commit** with a CHANGELOG entry, "Changed — a paper that disagrees with client data is a note on the
  client's value, not a conflict …". Say that no ruleset changed and that the compound card and the CPF flag are
  unchanged.

### Task 4: Merge, re-score, record

- [ ] /code-review of the branch, fix what it finds, merge into `main` (fast-forward or merge commit), push `main`.
- [ ] The owner deploys and re-scores each earlier run with `--show`. No model call is made:
      `20261129T063941Z-in-house`, `20261129T070902Z-free`, `20261129T080841Z-claude-demo`,
      `20261204T054730Z-free` and its `again-*` folder.
- [ ] Record the re-scored baselines next to the scores from the day: CHANGELOG (the Task 2 entry), CONTINUATION
      §4 (the 12-04 entry) and the progress page.
