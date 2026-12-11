# Reproducible, complete reading: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: use superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to carry out this plan task by task. In this repo each task runs as its own task chat
> (`docs/tasks/README.md`), with a brief `docs/tasks/<ID>.md` the coordinator writes from the task below. Steps use
> checkbox (`- [ ]`) syntax.

**Goal:** the same client delivery gives the same, complete set of facts on every run. A file is read once, completely,
against a checklist for its document type, and frozen. Every later use of the same bytes in the tenant reuses that
reading with zero model calls. A missing fact is never filled silently.

**Architecture:**
- **Frozen readings.** A new tenant-wide store of frozen file readings, keyed by content sha256, sits under the Data
  room.
- **One reading of each file.** The reading combines code readers, checklist questions to the model, a second agreeing
  reading of the required items, and an open pass. It replaces A8's question-dependent extraction.
- **Downstream code unchanged.** Each project still gets its per-project `extractions/<sha>.json`, now generated from
  the frozen reading, so every module after `read_extractions` (assemble, clinical, dosecard, publish) keeps working
  unchanged.
- **One fact store.** The slot agents move onto the same frozen facts. Completeness and D-15 work on those facts.

**Tech stack:** Python 3.12, frozen pydantic, the room's `ChatModel` / `run_tool_loop` (`modeler_agents/llm.py`),
FastAPI (`modeler_api/dataroom_api.py`), Next.js (`apps/web/components/dataroom/`), pytest, Playwright.

**Spec:** `docs/plans/2026-12-10-reproducible-complete-reading.md` (approved by the owner 2026-12-11, `34b9de13`).
Read it with this plan; section numbers below (§5.1 …) are the spec's.

**Deviation from superpowers:writing-plans, recorded here:** as in `2026-12-05-slot-first-data-room.md`, this plan is
written at task level. Each task gives its files, interfaces, the failing tests (names and assertions) and how to
verify. The task chat writes its own code steps, test first, as `docs/tasks/README.md` says.

## Global constraints

- **Reading key.** Tenant + the file's content sha256 + `reader_version` (checklist set version + reading prompt
  version + line-reader version + parser and OCR setting). **Not** the path, the project, the question card, the
  triage or the model. The model that read the file is recorded, not keyed.
- **Context-free reading.** A frozen reading contains no path, project, question or triage text. Paths are attached
  only when a project turns a reading into its extraction (`to_extraction`).
- **Immutable.** A frozen reading is never overwritten. Corrections, re-reads and added checklist items each make a
  new reading. Corrections are also appended to `corrections.jsonl`. A project changes reading only when a person
  accepts the new one (audited). The one exception: an additive reading is taken at the project's next send.
- **Tenants stay apart.** Readings live per tenant at `<root>/<tenant>/readings/`. They are never shared across
  tenants.
- **No silent fallback** anywhere: no default value, no "first fact found", no as-written dose when a conversion
  fails. Code never averages or picks between disagreeing values; a disagreement goes to a person.
- **Checklists are science content.** They are versioned YAML, owner-approved, marked `UNVERIFIED`, and the set
  version is bumped on every change. They are not locked at first.
- **Locked files are read, not changed:** `modeler_project/store.py`, `pbpk_domain/slots/catalog.yaml`,
  `pbpk_domain/requirements/*.yaml`, `.github/workflows/ci.yml`, `conftest.py`. A task that finds it must change one
  stops and asks the owner (own PR, CHANGELOG, refreshed hashes).
- **D-15** uses the existing rule only (`blinded_sources.BlindedSources`, `dataroom/withheld.py`); no second list.
- **First-read cost** is at most about 3× today's per file. The estimate (`cost.estimate`) is shown before the run,
  and rereads cost nothing.
- **Project rules from `CLAUDE.md`.**
  - Layers: imports point down only, and routers do not import routers.
  - Domain models are frozen pydantic.
  - Tests carry `@pytest.mark.req("T-xx")`, using the task's ID.
  - Every behaviour change has a CHANGELOG entry in the same commit, and science changes always get one.
  - An API change updates `docs/api/openapi.json` in the same commit.
  - Each task updates its tracker row in the same merge.
  - `make test`, `make lint`, `npm --prefix apps/web run typecheck` and `build` stay green.
  - Branch from `origin/main` and merge back to `main`.
- **Evidence.** A reading counts as evidence only when a real model read the real file. Scripted fakes are test
  fixtures only.

## Review focus

These inputs are implied by the spec but are easy to miss. Each has its test in the task named.

1. **Existing projects after the deploy.** A project with `extractions/<sha>.json` from today's A8 keeps exactly those
   facts. Its next run makes no model call and changes nothing. Its old extraction is wrapped as an `imported` reading
   for that project only, never offered to new projects. Test in T79.
2. **A run stopped mid-reading** (spend limit, provider error, pause). Nothing partial is frozen; the resumed run
   reads that file from the start. Test in T79.
3. **Two runs reading the same new file at once** (two projects of a tenant). One first reading is frozen; the other
   run reuses it rather than writing a second, different first reading. `put` creates the file exclusively. Test in
   T73.
4. **Same bytes, different parse** (a new parser version, OCR on vs off). Line positions would shift, so
   `reader_version` differs. The old reading is not reused against new lines; a re-read is offered. Test in T73 and
   T80.
5. **A scanned file the reader cannot read** (project 1's `CMC/CoA T-2311 scanned.pdf` with poor OCR). Its items are
   `unreadable`, never `not_in_file`; a required one stays visible to a person. Test in T77.

---

## Phase A: the frozen reading (store, document types, checklists, code readers)

### T73: Frozen file readings, the tenant store

**Why:** G1 needs one immutable reading per content hash, shared by every project of the tenant (§5.1).

**Files:**
- Create: `packages/project-model/src/modeler_project/dataroom/file_readings.py`
- Test: `packages/project-model/tests/test_dataroom_file_readings.py`

**Interfaces:**
- Consumes: `Fact`, `TableDescription`, `Extraction` (`modeler_intake/room_specs.py:140,161,183`); `Workspace`;
  `answer_cache._TENANT` and `stable_sha256` (follow `AnswerCache`'s layout and off-switch).
- Produces, all frozen pydantic:
  - Types:
    - `ReadHow = Literal["code", "reader", "second", "open", "person", "imported"]`
    - `ItemState = Literal["read", "not_in_file", "readings_disagree", "unreadable"]`
    - `ReadingKind = Literal["first", "reread", "additive", "correction", "imported"]`
  - `Position(part: str, line: int | None = None, cell: str = "")`
  - `ReadFact(fact: Fact, how: ReadHow, item: str = "", position: Position)`. A validator refuses `fact.file != ""`.
  - `ItemStatus(item: str, field: str, state: ItemState, searched: tuple[str, ...] = (), values: tuple[ReadFact, ...] = (), reason: str = "")`
  - `ReaderIdentity(reader_version: str, checklist_version: str, prompt_version: str, lines_version: str, parser: str, models: tuple[str, ...])`
  - `FileReading` fields:
    - identity: `sha256: str`, `reading_id: str = ""`, `kind: ReadingKind`, `based_on: str = ""`, and
      `project: str = ""` (set only for `imported`);
    - contents: `doc_types: tuple[str, ...]`, `facts: tuple[ReadFact, ...]`, `tables: tuple[TableDescription, ...]`
      (`file == ""`), `items: tuple[ItemStatus, ...]`;
    - provenance: `reader: ReaderIdentity`, `read_at: datetime`, `by: str`, `calls: int`, `cost_usd: float`.
  - `reader_version(*, checklist_version: str, prompt_version: str, lines_version: str, parser: str, ocr: bool) -> str`
  - `class ReadingStore(ws: Workspace)`. Files go to `<root>/<tenant>/readings/<sha256>/<reading_id>.json`
    (`r001`, `r002`, …) and `accepted.jsonl` beside them. Members:
    - `available: bool`
    - `readings(sha256) -> tuple[FileReading, ...]`, oldest first
    - `get(sha256, reading_id) -> FileReading | None`
    - `put(reading) -> FileReading`. It assigns `reading_id` with exclusive create. For `kind == "first"`, if a first
      reading with the same `reader_version` already exists, it returns that one unchanged.
    - `current(sha256, reader_version) -> FileReading | None`. This is the tenant's reading: the newest non-imported
      reading of that `reader_version` that any project accepted, else its first reading.
    - `used(sha256, project_id) -> FileReading | None`: the project's last accepted reading.
    - `accept(sha256, reading_id, *, project_id, by, reason) -> None`. It appends to `accepted.jsonl` and to the
      project's audit through `ws`.
  - `to_extraction(reading: FileReading, path: str) -> Extraction`. It sets `file=path` on every fact and table and
    gives `not_found` the `not_in_file` items' fields.

**Done when** these tests pass:
```python
def test_put_never_overwrites_and_numbers_readings(): ...   # two puts → r001, r002; r001 bytes unchanged
def test_first_reading_race_keeps_one(): ...                 # two "first" puts, same reader_version → same reading_id
def test_key_ignores_path_and_project(): ...                 # used()/current() found by sha256 alone
def test_tenants_do_not_see_each_other(): ...                # tenant B's current(sha) is None after tenant A's put
def test_frozen_reading_has_no_path(): ...                   # "Clinical/" not in reading.model_dump_json()
def test_to_extraction_sets_path(): ...                      # every fact.file == path; not_found == not_in_file fields
def test_reader_version_changes_with_parser_and_ocr(): ...   # ocr=True vs False → different strings
def test_accept_is_audited(): ...                            # accepted.jsonl line + one audit record with project, by, reason
```
- [ ] Write the tests and see them fail. - [ ] Implement. - [ ] `uv run pytest packages/project-model/tests/test_dataroom_file_readings.py -q`, `make test`, `make lint` green. - [ ] CHANGELOG, tracker row, merge.

Risk: normal. Model: Opus.

### T74: Document types by code

**Why:** a checklist is chosen per document type (§5.2). `roles.py` already classifies every document, but nothing in
the room reads its result.

**Files:**
- Create: `packages/project-model/src/modeler_project/dataroom/doc_types.py`
- Test: `packages/project-model/tests/test_dataroom_doc_types.py`

**Interfaces:**
- Consumes: `SourceDocument.role` (`DocumentRole`, `modeler_intake/source/fields.py:46`), set by `roles.classify`.
  `roles.py` itself is not changed.
- Produces:
  - `DocType = Literal["csr_synopsis", "csr", "protocol_synopsis", "protocol", "bioanalytical_report", "drug_substance_summary", "drug_product_composition", "certificate_of_analysis", "dissolution_report", "nca_output", "concentration_listing", "demographics_listing", "label", "literature", "proposal", "cover_email", "other"]`
  - `DocTypes(types: tuple[DocType, ...], by_code: bool, evidence: str)`
  - `doc_types(doc: SourceDocument, *, name: str) -> DocTypes`. `name` is the file's name, used only for its
    extension and title words (e.g. `.eml`, "synopsis"). It is not stored in the reading.
- **Decision (deviation from spec §5.2, recorded):** A7's triage is *not* used. Triage depends on the question, so it
  would make the reading depend on the question (G1). When code gives `("other",)`, the reader names the type in its
  first, context-free call (T77). The `DocTypes` mapping is part of `reader_version` through the checklist set
  version.

**Done when:**
```python
@pytest.mark.parametrize("path,expected", [
    ("Clinical/HGL-MET-101 CSR synopsis.pdf", "csr_synopsis"),
    ("Clinical/HGL-MET-101 protocol synopsis.docx", "protocol_synopsis"),
    ("Clinical/HGL-MET-101 Phoenix NCA output.csv", "nca_output"),
    ("Clinical/HGL-MET-101 demographics listing.csv", "demographics_listing"),
    ("Clinical/HGL-MET-101 plasma concentrations.xlsx", "concentration_listing"),
    ("CMC/Drug substance summary metformin hydrochloride.pdf", "drug_substance_summary"),
    ("CMC/Formulation composition Q1-Q2 comparison.docx", "drug_product_composition"),
    ("CMC/CoA T-2311 scanned.pdf", "certificate_of_analysis"),
    ("CMC/Comparative dissolution report site A vs site B.xlsx", "dissolution_report"),
    ("Bioanalytical/QB-2311 bioanalytical summary.docx", "bioanalytical_report"),
    ("Technical request - PBBM VBE for site change.docx", "proposal"),
    ("Cover e-mail.eml", "cover_email")])
def test_project_1_types(path, expected): ...   # file under validation/projects/01-metformin-vbe/client-delivery/HGL-MET-101 data package/
def test_projects_2_to_5_have_no_other(): ...  # every client-delivery file of projects 2–5 gets a type other than "other",
                                               # or is listed in the test with the reason (e.g. a literature PDF)
def test_csr_with_protocol_appendix_gets_both(): ...   # a synthetic doc with both titles → both types, csr first
```
- [ ] Tests fail. - [ ] Implement. - [ ] Pytest, `make test`, `make lint` green. - [ ] CHANGELOG, tracker, merge.

Risk: normal. Model: Sonnet.

### T75: Reading checklists v0.1, clinical and compound document types

**Why:** "complete" needs a definition per document type (§5.3). T66 failed on the CSR synopsis and the drug substance
summary, so those come first.

**Files:**
- Create the YAML in `packages/pbpk-domain/src/pbpk_domain/reading_checklists/`: `set.yaml` (`version: "0.1"`,
  `status: UNVERIFIED`), `csr_synopsis.yaml`, `csr.yaml`, `drug_substance_summary.yaml`,
  `certificate_of_analysis.yaml`, `bioanalytical_report.yaml`, `label.yaml`, and a `README.md` with the governance
  rules.
- Create the loader: `packages/project-model/src/modeler_project/dataroom/reading_checklists.py`
- Modify `modeler_intake/room_specs.py` `FIELDS` only if an item needs a key that does not exist yet (a new key is
  added there with its description).
- Test: `packages/project-model/tests/test_dataroom_reading_checklists.py`

**Interfaces:**
- Consumes: `DocType` (T74), `FIELDS` and `TableKind` (`room_specs.py:23,33`), the requirement drafts' `room_fields`
  (`dataroom/drafts.py:77`), and `expected/expected.json` of the validation projects.
- Produces:
  - `Form = Literal["number_unit", "subjects", "text", "table"]`
  - `ChecklistItem(id: str, field: str, description: str, required: bool, form: Form, group: str, labels: tuple[str, ...] = (), code_reads: bool = False)`
  - `Checklist(doc_type: DocType, items: tuple[ChecklistItem, ...])`
  - `ChecklistSet(version: str, status: Literal["UNVERIFIED", "VERIFIED"], by_type: Mapping[DocType, Checklist])`,
    with `.for_types(types: Sequence[DocType]) -> tuple[ChecklistItem, ...]` (union, de-duplicated by `id`, stable
    order)
  - `checklists() -> ChecklistSet` (cached)
- **Content rule.** The CSR synopsis list is the spec's §5.3 example, word for word. Required items: `study.id`,
  `study.design`, periods/sequences, `study.n_planned`, `study.n_dosed`, `study.n_completed`, withdrawals (subject +
  reason), `study.excluded_subjects` (subject + reason, vomiting included), `study.statistical_set` (n and subjects),
  `study.dose` as written with salt, `study.fasting` and `study.meal_times`, `study.analyte`, `study.matrix`,
  `study.lloq`, `study.be_result`. Not required: the PK results table and deviations.
- **Drug substance summary, required:** `substance.mw` (salt and base, each with its form), `substance.salt`,
  `substance.pka`, `substance.logp`, `substance.solubility` (with medium and pH).
- **Owner gate:** the task chat shows the owner the YAML before merging; science content changes only with the
  owner's approval.

**Done when:**
```python
def test_every_item_field_is_in_the_room_vocabulary(): ...   # field in FIELDS or "table:<TableKind>"
def test_set_is_unverified_and_versioned(): ...              # status == "UNVERIFIED", version == "0.1"
def test_csr_synopsis_required_items_match_spec(): ...       # exact set of required fields listed above
def test_project_1_expected_facts_are_covered(): ...         # each fact in expected.json["dataroom"]["substance"]
                                                             # (mw_salt, mw_base, pka, logp, fu) and the studies'
                                                             # statistical set / exclusions has an item in its file's type
def test_for_types_deduplicates(): ...                       # csr + csr_synopsis → each id once
```
- [ ] Tests fail. - [ ] Write the YAML and the loader; the owner approves the YAML. - [ ] Green. - [ ] CHANGELOG (science), tracker, merge.

Risk: science. Model: Opus.

### T76: Code readers

**Why:** what code can read reliably is read by code, so it repeats exactly (§5.4 step 1). T66 missed "PK population
22" and the salt molecular weight; both are code-readable.

**Files:**
- Create: `packages/project-model/src/modeler_project/dataroom/code_readers.py`
- Modify: `services/agents/src/modeler_agents/slots/compound.py`. `_mw_pairs` (l.212) moves to `code_readers` as
  `mw_pairs`, and `compound.py` imports it. Behaviour is unchanged: `test_slot_*` stays green.
- Test: `packages/project-model/tests/test_dataroom_code_readers.py`

**Interfaces:**
- Consumes: `ChecklistItem` (T75), `ReadFact` and `Position` (T73), `SourceDocument` parts/lines, and
  `identity.salt_of` / `SALT_PER_BASE` (`modeler_project/identity.py:49,61`).
- Produces:
  - `MwPair(value: float, unit: str, form: Literal["salt", "base"], salt: str, quote: str, position: Position)`
  - `mw_pairs(doc: SourceDocument) -> tuple[MwPair, ...]`
  - `read_by_code(doc: SourceDocument, items: Sequence[ChecklistItem]) -> tuple[ReadFact, ...]`. It only answers
    items with `code_reads=True`, and every fact has `how="code"`. The patterns cover:
    - "label | value" rows from PDF and Word tables, matched against the item's `labels`;
    - MW pairs, including a form word wrapped to the next line;
    - number + unit.

**Done when** (project 1's real files, parsed as the room parses them):
```python
def test_pk_population_row(): ...      # CSR synopsis → study.statistical_set fact, value starts "22", how == "code", position.part set
def test_mw_salt_and_base(): ...       # drug substance summary → mw_pairs == (165.62 salt hydrochloride, 129.16 base)
def test_mw_form_word_wrapped(): ...   # synthetic doc, "(hydro-\nchloride)" on the next line → still salt
def test_deterministic(): ...          # read_by_code twice → equal tuples
def test_only_code_reads_items(): ...  # an item with code_reads=False is never answered
```
- [ ] Tests fail. - [ ] Implement. - [ ] Green (with the slot tests). - [ ] CHANGELOG, tracker, merge.

Risk: science (the molecular weight reaches the dose). Model: Opus.

## Phase B: the reader

### T77: The checklist reader: explicit asks, checks, one re-ask

**Why:** every checklist item ends in a stated outcome, in one run (§5.4 steps 2 and 5, G2).

**Files:**
- Create: `services/agents/src/modeler_agents/dataroom/checklist_reader.py`
- Test: `services/agents/tests/test_dataroom_checklist_reader.py`

**Interfaces:**
- Consumes:
  - `ChatModel`, `run_tool_loop` and `Tool` (`llm.py:119,867,831`);
  - the tool shapes of `stages._doc_tools` (`stages.py:191`: outline, read_lines, search), limited to the one file,
    which the tools call `this-file`;
  - `check_fact` and `read_table` (`dataroom/extract.py:360,185`);
  - `read_by_code` (T76), `ChecklistSet` (T75), `doc_types` (T74), and `FileReading` / `reader_version` (T73).
- Produces:
  - `READ_PROMPT_VERSION = "read-1"`
  - `ItemsRead(facts: tuple[ReadFact, ...], statuses: tuple[ItemStatus, ...], calls: int, cost_usd: float)`
  - `classify(model, doc, *, log_step) -> tuple[DocType, ...]`. It is called only when code gives `("other",)`.
  - `read_items(model, doc, sha256, items, *, log_step) -> ItemsRead`. Items are asked by `group`, one loop per
    group. The submit tool needs, for each item id, either `{value, unit, quote, part}` or
    `{not_in_file: true, searched: [parts]}`. A fact refused by `check_fact` is asked once more with its problem; if
    refused again, it becomes `unreadable` with the reason.
  - `read_file(model, doc, sha256, *, checklists, by, log_step, second=None) -> FileReading` (`kind="first"`). Here it
    covers code readers then `read_items`; T78 adds the second reading and the open pass.
- **No context in the prompt.** The prompt carries no question card, triage, products or path.

**Done when** (scripted fakes in the style of `test_dataroom_run.py`'s `Scripted`):
```python
def test_item_read_with_quote(): ...           # status "read", fact.quote non-empty, position.part set
def test_not_in_file_with_searched_parts(): ...
def test_code_filled_items_are_not_asked(): ... # no message to the model names an item read_by_code answered
def test_prompt_has_no_context(): ...           # messages contain neither the path, the question text nor a triage topic
def test_refused_fact_reasked_once_then_unreadable(): ...   # 2 asks, then state "unreadable", reason = check_fact problem
def test_scanned_coa_is_unreadable_not_absent(): ...        # Review focus 5: an OCR doc whose lines are noise → "unreadable"
def test_other_type_is_classified_by_the_reader(): ...
```
- [ ] Tests fail. - [ ] Implement. - [ ] Green. - [ ] CHANGELOG, tracker, merge.

Risk: normal. Model: Opus.

### T78: Second agreeing reading, and the open pass

**Why:** a fact the model missed or misread once must not pass unseen (§5.4 steps 3 and 4).

**Files:**
- Modify: `checklist_reader.py` and `file_readings.py`
- Test: `services/agents/tests/test_dataroom_checklist_reader.py`, plus `packages/project-model/tests/test_dataroom_file_readings.py` for `same_value`

**Interfaces:**
- Produces:
  - `same_value(a: ReadFact, b: ReadFact, form: Form) -> bool` in `file_readings.py`. Numbers are compared after unit
    normalisation, `subjects` as sets, `text` after casefold and whitespace collapse, and `table` by kind, line range
    and column roles.
  - `second_reading(model, doc, sha256, items, *, log_step) -> ItemsRead`. It is an independent conversation, with the
    items in reverse order and reworded descriptions, over the required items only.
  - `open_pass(model, doc, sha256, *, known: Sequence[ReadFact], log_step) -> OpenRead(facts: tuple[ReadFact, ...], tables: tuple[TableDescription, ...], calls: int, cost_usd: float)`.
    It is today's `EXTRACT_SYSTEM` task (`stages.py:652`) with the question, triage and path removed. Its facts get
    `how="open"`.
  - `read_file(..., second: ChatModel | None)`. `None` means the same model in a new conversation.
- **On disagreement:** the item becomes `readings_disagree` with both `ReadFact`s in `values`. No value is chosen.

**Done when:**
```python
def test_agreeing_second_reading_keeps_read(): ...
def test_disagreeing_second_reading_keeps_both(): ...   # state "readings_disagree", len(values) == 2, no fact for the item
def test_second_reading_only_required(): ...
def test_open_pass_adds_unlisted_facts_and_tables(): ...
def test_same_value_rules(): ...                        # "22 subjects" vs "22"; {001,002} vs {002,001}; 165.62 g/mol vs 165.620
```
- [ ] Tests fail. - [ ] Implement. - [ ] Green. - [ ] CHANGELOG, tracker, merge.

Risk: normal. Model: Opus.

### T79: The room reads through frozen readings (the switch)

**Why:** this is where G1 becomes true for users. A8 stops reading per question, and every run uses the frozen
reading.

**Files:**
- Create: `services/agents/src/modeler_agents/dataroom/frozen.py`
- Modify:
  - `services/agents/src/modeler_agents/dataroom/stages.py`: `extract` (l.726) and its skip rule (l.750-758);
  - `run.py`: `_check_again` (l.210) and `RUN_STAGES` (l.44);
  - `cost.py`: `files_to_do` (l.50) and `estimate` (l.119).
- Test: `services/agents/tests/test_dataroom_frozen_reading.py`

**Interfaces:**
- Consumes: `ReadingStore`, `to_extraction` and `reader_version` (T73); `read_file` (T77/T78);
  `DataRoomStore.put_extraction` (`dataroom/store.py:304`).
- Produces:
  - `reading_for(store: DataRoomStore, readings: ReadingStore, path: str, doc: SourceDocument, sha256: str, *, model, second, by, log_step) -> tuple[FileReading, bool]`.
    The bool is True if the file was read now. Lookup order: `used(sha, project)`, then
    `current(sha, reader_version)`, then `read_file` → `put` → `accept`.
  - `import_extraction(store, readings, sha256, extraction, *, project_id, by) -> FileReading`. Its kind is
    `imported`, and it is accepted for that project only.
- **Behaviour:**
  - Every used file is read, whatever triage says; triage decides only what the project uses afterwards. CDISC files
    keep their code reading. The extraction written per project is `to_extraction(reading, path)`, with
    `agent={"agent": "reader", "reading": reading_id, "reader_version": ...}`.
  - `redo` does not re-read a frozen file (re-reading is T80).
  - A9 runs only on a reading being made, before `put`; its feedback is the one re-ask. A frozen reading is never
    checked again, so `_check_again` no longer re-extracts.
  - Files with a frozen reading cost 0 in the estimate. A first reading is estimated with the checklist reader's
    calibration, shown before the run as today.
  - **The second model** is a setting: the agent `reader_second` in Admin → Models, through the existing `chat_for`.
    When it is not set, `second=None`.
  - **The send records the readings it used.** `publication_basis` (`publish.py:1229`) gains
    `readings: dict[str, str]` (sha256 → reading_id), so the reproducibility record covers the readings plus the
    project's choices (§5.1). If the locked `pbpk_domain/reproducibility.py` (the reproducibility gate) must change to include it, stop and ask
    the owner.

**Done when:**
```python
def test_second_project_same_bytes_zero_calls(): ...     # project B, other path + other question → model never called, facts equal except file
def test_other_tenant_reads_again(): ...
def test_existing_project_keeps_its_facts(): ...         # Review focus 1: extractions/<sha>.json present, no reading → imported, 0 calls, identical facts
def test_imported_not_offered_to_new_projects(): ...
def test_interrupted_run_freezes_nothing(): ...          # Review focus 2: Spent raised mid-file → readings(sha) == (); resume reads it whole
def test_redo_does_not_reread_frozen(): ...
def test_estimate_frozen_files_free(): ...
def test_send_records_reading_ids(): ...                 # publication_basis.readings == {sha: reading_id} for every used file
```
- [ ] Tests fail. - [ ] Implement. - [ ] Green, plus the room's existing suites (`services/agents/tests/test_dataroom_*.py`, `packages/project-model/tests/test_dataroom_*.py`). - [ ] CHANGELOG (science: what reaches PK-Sim can change), §4.1 of the continuation doc if the S0 coverage line changes, tracker, merge.

Risk: science. Model: Opus.

## Phase C: re-reads, corrections, the room's view of readings

### T80: Re-read on purpose, added checklist items, the diff

**Why:** G5. A newer reader never replaces a reading by itself. A person sees what changed and decides.

**Files:**
- Modify: `file_readings.py`, `frozen.py`, `services/api/src/modeler_api/dataroom_api.py`, `docs/api/openapi.json`
- Test: `packages/project-model/tests/test_dataroom_file_readings.py`,
  `services/agents/tests/test_dataroom_frozen_reading.py`, and
  `services/api/tests/test_dataroom_readings_api.py` (new)

**Interfaces:**
- Produces:
  - `ReadingDiff(added: tuple[ReadFact, ...], removed: tuple[ReadFact, ...], changed: tuple[tuple[ReadFact, ReadFact], ...], states: tuple[tuple[ItemStatus, ItemStatus], ...])`
  - `reading_diff(old: FileReading, new: FileReading) -> ReadingDiff`
  - `reread(store, readings, sha256, *, model, second, by, log_step) -> FileReading` (`kind="reread"`, not accepted)
  - `read_additional(model, doc, reading, items, *, by, log_step) -> FileReading` (`kind="additive"`,
    `based_on=reading.reading_id`; existing facts are copied unchanged)
  - API (colon style as `run:resume`):
    - `GET {BASE}/readings` → `RoomReadings`: per file, the path, sha256, the used reading id and kind, the count per
      `ItemState`, newer readings, and whether an additive reading is waiting;
    - `POST {BASE}/readings/{sha256}:reread` → 202 `RoomRun`;
    - `GET {BASE}/readings/{sha256}/diff?base=&new=` → `RoomReadingDiff`;
    - `POST {BASE}/readings/{sha256}:accept` with `{reading_id, reason}`.
- **Behaviour:**
  - A run with a newer checklist set reads only the new items (`read_additional`).
  - `plan_publication` accepts a waiting additive reading at the send (audited), and the send's notes list the added
    facts.
  - A project that was sent or signed changes reading only by `:accept`.

**Done when:**
```python
def test_diff_added_removed_changed_states(): ...
def test_reread_is_not_used_until_accepted(): ...
def test_additive_reads_only_new_items(): ...        # model asked only for the new ids; old facts identical
def test_additive_taken_at_next_send(): ...
def test_parser_change_offers_reread(): ...          # Review focus 4: new reader_version → GET readings shows "newer", facts unchanged
def test_api_contract(): ...                         # openapi.json matches the app (existing contract test)
```
- [ ] Tests fail. - [ ] Implement. - [ ] Green. - [ ] CHANGELOG, tracker, merge.

Risk: normal. Model: Sonnet.

### T81: Reading corrections, appended and signed

**Why:** "the file says 22, not 24" is a correction to the reading, never an edit in place (§5.1, Part 11).

**Files:**
- Modify: `file_readings.py` and `dataroom_api.py`; `openapi.json`
- Test: `test_dataroom_file_readings.py`, `test_dataroom_readings_api.py`

**Interfaces:**
- Produces:
  - `FactCorrection(item: str, before: ReadFact | None, after: ReadFact | None)`
  - `ReadingStore.correct(sha256, base_id, changes: Sequence[FactCorrection], *, by, why, signature_id: str) -> FileReading`.
    The result has `kind="correction"` and `how="person"` on the new facts. One line goes to `corrections.jsonl`; the
    new reading is accepted for the project that made the correction, and offered to other projects like a re-read.
  - `POST {BASE}/readings/{sha256}/corrections` uses the step-up signature the send already uses (`dataroom_api._publish`).
- **My call:** every correction is signed, not only those that reach the model. It is simpler, and safe under Part 11.
- **A disagreement settled by a person** (`readings_disagree`) is a correction.

**Done when:**
```python
def test_correction_is_a_new_reading(): ...       # base reading bytes unchanged; new reading_id; corrections.jsonl has who/when/why/before/after
def test_correction_needs_step_up(): ...           # API without step-up → 401/403 as the send does
def test_disagreement_settled_by_correction(): ...
def test_other_project_keeps_its_reading(): ...
```
- [ ] Tests fail. - [ ] Implement. - [ ] Green. - [ ] `/code-review` and `/security-review` once each. - [ ] CHANGELOG, tracker, merge.

Risk: security. Model: Opus.

### T82: The room shows each reading

**Why:** "missing is loud" (G3) needs the reading's state on screen. The spec gives the room only four additions,
with no redesign (§2, non-goals).

**Files:**
- Modify:
  - `apps/web/components/dataroom/SourceDrawer.tsx`: per file, the reading state counts, the items "not in this
    file", and the disagreements with both quotes;
  - `apps/web/components/dataroom/DataRoom.tsx`: one line per file with a newer or additive reading, plus "Re-read"
    and "See what changed" (the diff, then Accept or Keep);
  - `apps/web/lib/api.ts`: the T80 and T81 calls.
- Test: `apps/web/e2e/dataroom-readings.spec.ts` (new), seeded by `e2e/fixtures/dataroom.py` writing a frozen reading
  directly.

**Done when** the spec passes:
- a file shows "22 read · 1 not in this file · 1 readings disagree";
- the disagreement shows both values and quotes, and the person's pick goes through the step-up and becomes a
  correction;
- a newer reading shows its diff, and Accept changes the used reading.

Then `npm --prefix apps/web run typecheck` and `build` pass, with one screenshot checked.

- [ ] Spec fails. - [ ] Implement. - [ ] Green. - [ ] CHANGELOG, tracker, merge.

Risk: ui. Model: Sonnet.

## Phase D: completeness, fallbacks, one fact store, D-15

### T83: "Missing from the delivery" blocks the send

**Why:** G3. A needed fact no file gives is a data request, a literature value or a person's entry, never a gap
nobody sees (§5.5).

**Files:**
- Modify:
  - `packages/project-model/src/modeler_project/dataroom/checklist.py`: `requirements` (l.799) and `_coverage`
    (l.599);
  - `publish.py`: the blocking codes near `_BLOCKING_STUDY` (l.655) and `plan_publication` (l.796).
- Test: `packages/project-model/tests/test_dataroom_missing_from_delivery.py` (new)

**Interfaces:**
- Consumes: `RequirementItem.level` and `.coverage` (`model.py:541-571`). Builds on the existing ledger; no second list
  of needs.
- Produces: problem code `MISSING_FROM_DELIVERY` (severity `"error"`) for a requirement item with
  `level == "required"` and `coverage in {"missing", "absent"}`. Its message is "<label> is missing from the delivery:
  request it, enter it, or accept a literature value". It is added to the send's blocking codes.
- **Unblocking.** An entered value, an accepted literature value, or `not_from_delivery` coverage unblocks. A data
  request alone does not, because the fact is still missing.
- **Science change.** This makes the UNVERIFIED drafts' REQUIRED items gate the send for the first time (approved in
  the spec §5.5). The CHANGELOG says so.
- **Withheld files.** A requirement a withheld file satisfies keeps its coverage, as the D-15 rule already does, so
  it never blocks.

**Done when:**
```python
def test_required_missing_blocks_send(): ...
def test_entered_value_unblocks(): ...
def test_request_alone_does_not_unblock(): ...
def test_withheld_coverage_does_not_block(): ...
def test_project_1_bp_ratio(): ...   # adme.bp_ratio not_in_file in every file of project 1 → coverage "missing", a data request offered;
                                     # the send blocks exactly when its item's level == "required" (asserted both ways with two cards)
```
- [ ] Tests fail. - [ ] Implement. - [ ] Green. - [ ] CHANGELOG (science), tracker, merge.

Risk: science. Model: Opus.

### T84: The remaining silent fallbacks

**Why:** anti-goal, "a silent fallback anywhere". T68, T69 and T71 fixed three; these remain on `main` (code map,
2026-12-11).

**Files:** `dataroom/assemble.py`, `clinical.py`, `dosecard.py`, `observed.py`, `administration.py`, `publish.py`.
Test: `packages/project-model/tests/test_dataroom_no_silent_fallback.py` (new).

| Where | Today | Becomes |
|---|---|---|
| `clinical.py:966-970` | stated N matches no set → `candidates[0]` with a warning | a decision for a person (`STATISTICAL_SET_DIFFERS` blocks the send) |
| `assemble.py:2164-2165` | male/female counts `or 0` | `status="missing"` row with "not stated" |
| `assemble.py:2296,2324,2332,2341`, `dosecard.py:133`, `administration.py:231` | dose unit `or "mg"` | "dose unit not stated", blocking like `UNIT_NOT_STATED` |
| `assemble.py:1823-1824` | solubility dose number from the as-written (salt) strength | the base dose from the dose card, or "held back" with `held_back(card)` |
| `observed.py:88` | `_hours` `or 1.0` | a time unit that is not stated stays `TIME_UNIT_NOT_STATED` |
| `assemble.py:1616` | study id `or "study"` | the file's study id is required; none → a person names it |

Kept, because they are said on screen and are a person's decision: population `European_ICRP_2002` with its reason
(`assemble.py:1747,2141`), route oral with a note (`publish.py:1047`), the analysis set `"modeling"` (a named choice).

**Done when:** one test per row of the table asserts the new state, and each fails on `main`.

- [ ] Tests fail. - [ ] Implement. - [ ] Green. - [ ] `/code-review` high. - [ ] CHANGELOG (science), tracker, merge.

Risk: science. Model: Opus. It does not depend on Phases A–C and may run in parallel with them.

### T85: One fact store, part 1: compound and administration slots from frozen facts

**Why:** G4. In T66 the slot agents had 389.93 mg while A8 had no salt. A slot agent must stop reading the raw files
on its own (§5.6).

**Files:**
- Modify:
  - `services/agents/src/modeler_agents/slots/compound.py`: `candidates` (l.251) uses frozen facts;
  - `slots/administration.py`;
  - `slots/stage.py`: `fill_slots` (l.63) and `inputs_key` (l.53);
  - `dataroom/dosecard.py` and `modeler_project/identity.py`.
- Test: `services/agents/tests/test_slot_from_frozen_facts.py` (new)

**Interfaces:**
- Consumes: `ReadingStore.used` (T73) and the project's frozen facts, through `room_inputs` / `read_extractions`
  (`assemble.py:1444`).
- Produces:
  - `slot_facts(store: DataRoomStore, *, withheld: AbstractSet[str]) -> tuple[CheckedFact, ...]` in `slots/stage.py`:
    the facts slot agents may use, with withheld files' facts left out.
  - `inputs_key` hashes those facts in place of the pool's sha256s.
  - The salt-to-base conversion lives once, in `identity.to_base` (l.125). `compound._as_base_mw` / `_as_base_dose`
    and `dose_card` call it; no second formula.
- **Catalog coverage.** Every catalog slot whose fill rule reads the client's files has a checklist item for its field
  (T75 items added if needed, so the owner approves them).

**Done when:**
```python
def test_compound_slots_make_no_file_reads(): ...   # the fake model is offered no outline/read_lines/search tool
def test_slot_and_dose_card_agree_on_base_dose(): ... # project 1 facts → slot administration.dose == dose card base == 389.93 mg (500 × 129.16/165.62)
def test_salt_rule_single_place(): ...              # to_base is the only conversion (grep test over slots/ and dataroom/)
def test_every_file_slot_has_a_checklist_item(): ...
```
- [ ] Tests fail. - [ ] Implement. - [ ] Green with `test_slot_*`. - [ ] `/code-review` high. - [ ] CHANGELOG (science), tracker, merge.

Risk: science. Model: Opus.

### T86: One fact store, part 2: the other slot agents and frozen lookups

**Why:** "the same inputs every time" covers everything the model receives (§5.6).

**Files:**
- Modify: `slots/adme.py`, `slots/events.py`, `slots/population.py` and `slots/stage.py`
- Modify: `services/agents/src/modeler_agents/public_cache.py`. Today it caches answers for a time to live; it gains a
  frozen, accepted lookup per tenant.
- Test: `services/agents/tests/test_slot_frozen_answers.py` (new)

**Interfaces:**
- **Derived slots with approved rules.** A slot with an approved code rule (`elimination-scenarios-0.1` for fm/fe, the
  salt rule) is computed in code from `slot_facts`.
- **Other slots.** A slot without one keeps its agent, but the agent reads only `slot_facts`. Its answer is frozen
  under `stable_sha256(facts) + agent prompt version` in `<root>/<tenant>/readings/slots/`, and reused.
- **Literature and public values.** `FrozenLookup(query: str, source: str, source_version: str, answer: dict, accepted_by: str = "")`
  is stored once per (query, source, version). A rerun reuses it, and a person accepts it before it reaches the model.

**Done when:**
```python
def test_slot_agent_answer_reused_zero_calls(): ...
def test_new_fact_gives_new_frozen_answer(): ...
def test_lookup_frozen_and_needs_acceptance(): ...   # second run: no HTTP request; unaccepted lookup not sent
```
- [ ] Tests fail. - [ ] Implement. - [ ] Green. - [ ] `/code-review` high. - [ ] CHANGELOG (science), tracker, merge.

Risk: science. Model: Opus.

### T87: D-15 over frozen readings

**Why:** the owner's answer, "read, keep hidden" (§5.7).

**Files:**
- Modify: `frozen.py`, `file_readings.py`, `dataroom_api.py` (`GET readings` hides newer readings of withheld files),
  `slots/stage.py`, and `dataroom/withheld.py` (only if a filter is missing)
- Test: `packages/project-model/tests/test_dataroom_withheld_readings.py` (new), using
  `test_dataroom_withheld.py`'s fixtures

**Interfaces:**
- Consumes: `BlindedSources.file(sha256)` (`blinded_sources.py:138`) and `withhold_room` (`withheld.py:249`); no new
  rule.

**Done when:**
```python
def test_withheld_file_is_read_and_frozen(): ...              # reading exists; withhold_room view shows none of its facts
def test_after_signature_facts_appear_with_zero_calls(): ...  # MAP signed → facts shown, fake model call count 0, values == frozen
def test_correction_elsewhere_not_offered_before_map(): ...   # project B corrects → project A's GET readings shows nothing new until signed
def test_derived_value_uses_only_showable_facts(): ...        # salt MW only in a withheld file → base dose missing before; derived after, change shown
def test_missing_vs_withheld(): ...                           # a need only a withheld file gives → "withheld until the MAP is signed", no request
```
- [ ] Tests fail. - [ ] Implement. - [ ] Green with `test_dataroom_withheld.py`, `test_dataroom_blinding_api.py`, `e2e/dataroom-blinded.spec.ts`. - [ ] `/code-review` and `/security-review`. - [ ] CHANGELOG, tracker, merge.

Risk: security (D-15). Model: Opus.

## Phase E: the rest of the delivery, and proof

### T88: Reading checklists for the remaining document types

**Why:** complete means every document type of projects 1–5 (§5.3).

**Files:**
- Add YAML under `pbpk_domain/reading_checklists/` for `protocol_synopsis`, `protocol`, `drug_product_composition`,
  `dissolution_report`, `nca_output`, `concentration_listing`, `demographics_listing`, `literature`, `proposal` and
  `cover_email`.
- Bump `set.yaml` to `0.2`.
- Test: `test_dataroom_reading_checklists.py`

**Done when:**
- `test_projects_1_to_5_expected_facts_are_covered` passes for every fact in each project's `expected.json`
  `dataroom` section (files, question, studies, dissolution, solubility, substance);
- `test_additive_reads_only_new_items` (T80) passes against 0.1 → 0.2.

The owner approves the YAML.

- [ ] Tests fail. - [ ] YAML; the owner approves. - [ ] Green. - [ ] CHANGELOG (science), tracker, merge.

Risk: science. Model: Opus. Depends only on T75, so it may run beside Phase B.

### T89: Proof in CI: recorded readings, both upload routes, quoted facts scored

**Why:** G6. A Data room change counts only when projects 1–5 pass as a zip and as loose files (§5.8).

**Files:**
- Create: `validation/record_readings.py`, a live script. It shows the cost first, then writes
  `packages/project-model/tests/fixtures/readings/<project>/<sha256>.json`.
- Create: `tests/validation/test_frozen_readings.py`.
- Modify: `packages/project-model/src/modeler_project/value_score.py` and `dataroom/scoring.py` (`from_dataroom`,
  l.153).

**Interfaces:**
- Produces:
  - `score_facts(expected: Mapping[str, Any], facts: Sequence[CheckedFact]) -> FactScore(found: int, wrong: tuple[str, ...], missing: tuple[str, ...], flagged: tuple[str, ...])`
    in `value_score.py`, over `expected.json["dataroom"]`. A fact is `flagged` when its item is `readings_disagree` or `unreadable`.

**Done when:**
```python
@pytest.mark.parametrize("project", ["01-metformin-vbe", "02-dapagliflozin-food", "03-midazolam-ddi", "04-voriconazole-pgx", "05-digoxin-renal"])
@pytest.mark.parametrize("route", ["zip", "loose"])
def test_room_from_frozen_readings(project, route): ...  # model that raises on any call; facts hash identical across routes
def test_quoted_facts_score(project): ...                # wrong == () and missing == (); flagged listed
def test_tables_score_unchanged(project): ...            # value_key score not lower than before T79
def test_bp_ratio_not_in_file_project_1(): ...
```
- **Recorded readings.** They come from a live run on the owner's model budget: the coordinator asks the owner once,
  with the estimate.
- **CI.** The tests run in the existing pytest job; no change to the locked `ci.yml`.

- [ ] Record (owner's yes). - [ ] Tests fail before the fixtures, pass after. - [ ] Green. - [ ] CHANGELOG, tracker, merge.

Risk: normal. Model: Sonnet.

### T90: The finish line: five first readings, and the server run

**Why:** the spec's finish line (§5.8), and the owner's requirement shown on the real server.

**Files:**
- Create: `validation/reading_stability.py` (live; the frozen store bypassed; `--project`, `--runs 5`).
- Write the report to `validation/readings/<date>-stability.md`.
- Add a walkthrough note under `validation/walkthroughs/`.

**Done when:**
- **Five first readings of project 1.** In each of the five, every required checklist item is either read with the
  `expected.json` value or flagged for a person. It fails if any wrong value stands as read, or any required item is
  missing without a flag. At most one required item may be flagged in some readings and read in others.
- **The server run.** After the deploy (the owner's), project 1 goes through the web room by the spec's three routes
  (zip + Context, loose + Proposal, a new project). The second and third runs make zero model calls and give the same
  facts hash.
- **Not done.** If any of this fails, the task is "not done" and its report lists every failing item.

- [ ] Run (owner's yes for the budget and the deploy). - [ ] Report. - [ ] Tracker, CHANGELOG session row.

Risk: normal (live evidence). Model: Opus.

---

## Order and parallel work

```
T73 ─┬─ T74 ── T75 ─┬─ T76 ── T77 ── T78 ── T79 ─┬─ T80 ─┬─ T82
     │              └─ T88 (beside Phase B)      ├─ T81 ─┘
     │                                           ├─ T83
     │                                           ├─ T85 ── T86 ── T87 (also needs T80, T81)
T84 (any time, beside Phases A–C)                └─ T89 (also needs T88) ── T90
```

## Not in this plan (the owner's call)

- **A scheduled live re-read in CI** (§5.8, last line). It needs a new workflow next to the locked `ci.yml` and a
  model key in GitHub secrets; it is proposed after T90.
- **Fitting strategist.** It is the second priority, with its own design.

## Proposed tracker rows

T73–T90 as above. Following the tracker's rule ("no new task without the owner"), they are added to
`docs/plans/TRACKER.md` only after the owner approves this plan.
