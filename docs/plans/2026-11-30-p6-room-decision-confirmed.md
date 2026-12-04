# P6 design note: a room decision counts as confirmed (J-02)

**Status:** design note for step P6 of `docs/plans/2026-11-28-one-journey.md` ("the plan", §8: "P6, P7, P8 and P13 open
with a design note"). Written against the code at the base below. The plan requires an adversarial check of this note
against the code before any code. Paths: `pm/` = `packages/project-model/src/modeler_project/`, `api/` =
`services/api/src/modeler_api/`, `ag/` = `services/agents/src/modeler_agents/`, `web/` = `apps/web/`. Every `file:line` is
at the base. Where the plan's reference has moved or no longer holds, this note says so where the reference is used.

---

## 1. Base and scope

**Base.** origin/main `7fc7d74e`. The citations were rechecked at `1b3ff654` (main after the calibration `--again`
work): no cited code file changed. The note was drafted at `55eab8f1`; PR #212 (P23), merged between them, changes the
storage package's `part11.py`, the API's `part11.py`, `keycloak_connect.py` and `settings_rewrite.py`, deploy scripts,
`CHANGELOG.md`, docs and tests, none of the code files below, so every line cited is the same at both. The plan read
the code at `cefe1de`. Since then, `brief.py`, `brief_ops.py`, `brief_from_room.py`, `room_basis.py`, `steps.py`,
`plan.py`, `dataroom/checklist.py` and `dataroom/model.py` have not changed. `api/dataroom_api.py` has one changed line
(:213, P21), and `ag/proposal_intake.py` changed for P21 (`2ad79db4`) and gained A1's answer cache (`55eab8f1`).
`dataroom/assemble.py`, `publish.py`, `store.py`, `layout.py` and `api/brief_api.py` have moved; the new lines are
given where each is used. `dataroom/__init__.py` (`d4884b60`, P21), `ag/dataroom/stages.py` (phases 1 and 3, P21,
P22), `web/components/start/StartScreen.tsx` and `web/lib/api-types.ts` (P21) changed too; the lines cited are the
base's.

**What P6 does.** It fixes J-02 (§10.3, plan line 662). Today a person's choice in the room reaches the brief only as a code
draft, if at all. A food decision writes nothing to the brief (`api/dataroom_api.py:343-344` drafts only for
`applications`). The applications decision is drafted as DRAFTED by `code:data-room` (`pm/brief_from_room.py:169`,
:198-202), and `start_issues` lists it (`pm/steps.py:92-102`). So the send refuses with "Start is not finished"
(`pm/dataroom/publish.py:612-613`; the plan's `:579-580`), and the person is asked a second time. P6:
- projects a person's `applications` and `food:<study>` decisions into the brief at the decide route, as that person, from
  the decision record (never through `room_basis`, which returns the sent snapshot after a send, `pm/room_basis.py:204-205`);
- adds the decision id to `FieldRecord`, the three-state citations to `edit_field`, and explicit citations to its CONFIRMED
  branch;
- drafts each scenario with its study ids, and gives a scenario with none (Start's, A1's, a person's, or one drafted before
  P6) to a decided study only when it could not be the scenario of a study whose food a file states, one holding the
  study's food first. A scenario counts as a decided study's only when its study ids are exactly that study, also after
  a stated study becomes decided. A food decision then never touches another study's stated food (round 9);
- reads an arm's own Food state row before its study's, as the send does, and never writes a study's food onto the
  scenario of an arm a person named fed (`fed-arm:<sid>`), or onto one only that arm fits, in the room the write is
  placed on: a decide reads that room inside the brief lock, and a click is refused when a decide landed after its
  route read it (§3.3, §3.5, §5);
- adds two Needs you items and one click route: "not in the brief yet" with [Apply], and the two-value item with [Use the
  room's] or [Keep Start's]. [Keep Start's] for the applications records "As on Start" with Start's codes. A click
  carries what its item showed, and is refused when the item has changed since;
- refuses the send while either item is open;
- makes the decide and request-edit routes read a fresh `room_view` (§6.1 rule 3).

**What P6 does not do.**
- It does not project `fed-arm:<sid>`, `arm-product:<sid>`, `treatment-product:<sid>:<code>` or `dose-arms:<sid>` (§9, point 1).
- It does not touch `question.json`, the card's parts or `confirm_card_in_brief` (P7).
- It does not bind the brief into the send or check the MAP (P8). It changes no basis key: an "As on Start" choice is an
  option id inside format 2's existing fields (§2.3).
- It does not change `room_of`, `_stamp`, or the view the send and its drawer read (P5).
- It does not change `writable()` (`pm/brief_from_room.py:75-83`).
- It writes nothing on a read, and nothing inside the send.
- It edits no locked file.

**Files P6 changes** (checked against `docs/architecture/locked-files.json`, its `files` and `patterns`):

| File | What | Locked | The other session |
|---|---|---|---|
| `pm/brief.py` | `FieldRecord.decision`; the scenarios sub-field `studies` | No | No |
| `pm/brief_ops.py` | `edit_field`: citations `None`/`()`, CONFIRMED citations, `decision`, `studies` refused; `agent_set` refuses `studies` to all but code | No | No |
| `ag/proposal_intake.py` | `_catalog_text` leaves `studies` out, so A1's prompt keeps its bytes | No | **Agree** (not in §7's list; its phase 3 cache keys on this prompt, `55eab8f1`) |
| `pm/room_decisions.py` (new) | the projection, the waiting items, the clicks | No | No |
| `pm/brief_from_room.py` | `_scenario` with studies; the dedupe (`wanted_scenarios`); `match`; a study that became decided dropped from shared scenarios; `_Drafter.put` skip; `_Drafter.scenarios` | No | No |
| `pm/room_basis.py` | `brief_codes` and `_card_part` read "As on Start"; `chip_citation`, `arms_of` (an arm's own food row first), `decided_studies` | No | No |
| `pm/dataroom/checklist.py` | "As on Start": the option, the stated rule, `no_checklist` | No | No |
| `pm/dataroom/model.py` | `NeedItem` kinds and fields, `NeedValue`, `Requirements.no_checklist` | No | No |
| `pm/dataroom/publish.py` | `plan_publication`'s new refusal | No | **Agree** (§7 lists it for P8 only; P6 adds itself) |
| `api/dataroom_api.py` | decide (:331-345; the plan's :332-345), request-edit (:378-388), `_answer` (:158-159), `_named` (:145-155), the new settle route | No | **Agree** (§7, the P6 row) |
| `docs/api/openapi.json`, `web/lib/api-types.ts` | regenerated (contract) | No | No |
| `web/components/dataroom/overview.tsx`, `acts.ts` | the new kinds, their buttons, `settle` | No | No |
| `docs/plans/2026-11-28-one-journey.md` | §6.7's list and the P6 row's "Locked" cell gain "contract" (§10.4, plan line 684) | No | No |
| `CHANGELOG.md` | the science entry (the drafter's match, an arm's own food row, A1's catalog), with the contract named | No | No |

P6 calls these locked files without changing them:
- `pm/store.py`, through `Workspace.commit`;
- `pm/audit.py`, through `Workspace.commit` and `DataRoomStore.audit`, `pm/dataroom/store.py:173-176`;
- `tests/architecture/boundaries.toml`. Brief writes stay with `brief_ops.save_brief`, its `[owners]` rule. `ProjectBrief.from_content(v.content)` is not a raw read (`tests/architecture/test_artifact_owners.py:51-66`), so the new module needs no exception;
- `docs/validation/requirements.yaml`. The tests tag the existing T-41, T-47 and T-50.

P6 does not touch `pm/dataroom/store.py`, `layout.py` or `assemble.py`, where the other session's phase 1 and 3 work landed (the DocCache at `pm/dataroom/store.py:57-97`, `layout.py` in `d4884b60`). That session's branch equals main and has nothing pending in `dataroom_api.py`. The decide and request-edit routes are unchanged since `cefe1de`.

**Steps assumed, and what P6 does itself.** P0 is merged (it is in the base). P1 to P5 are not built:
- **P5.** Not built. `_stamp` hashes only `dataroom/` (`api/dataroom_api.py:117-129`), so an item that depends on the
  brief cannot live inside the cached view. P6 overlays its items in `_answer`, after `room_of`, from the brief head.
  P6 moves only its own two routes to a fresh `room_view`. The send and the drawer stay on `room_of`; their P6 check reads
  the brief fresh, and an append to `decisions.jsonl` grows its size, so the stamp moves. If P5 lands first, P6's items
  move into P5's stored bytes, keyed by the brief head (agree with that session).
- **P3.** Not built. The overlay and the send's check read the brief head with `ws.latest`, which parses every version
  (`pm/store.py:114-118`). The send's check does so as `_start_waiting` does today (`pm/dataroom/publish.py:597`); the
  overlay does so on every room answer, each GET poll included, where today a poll parses no brief. P3's cached store
  makes that read one stat (plan §6.2, line 412).
- **P2.** Not built. P6 adds the steps and brief reads to its own two web acts (`decide`, `settle`); P2 adds them to
  every room write (`web/components/dataroom/acts.ts:33`).
- **P1 and P4.** Nothing.

---

## 2. Data

### 2.1 `FieldRecord.decision` (`pm/brief.py:53-63`)

```python
    # the Data room decision this record mirrors, written by P6: "applications" or "food:<study>" (`RoomDecision.id`)
    decision: str | None = Field(default=None, exclude_if=lambda v: v is None)
```

- It goes last in the model, after `at`. The pattern is the repository's own (`pm/datasets.py:61, 115`,
  `pm/evidence.py:106`, `pm/room_basis.py:100`; pydantic 2.13.5).
- **Older versions read with none.** A record without the key validates to `None`.
- **Bytes do not change.** A record holding `None` dumps no key, so a brief saved before P6 keeps its bytes and sha256 when
  saved again. `Workspace.commit`'s no-op still holds (`pm/workspace.py:133-135`), and history shows no change on every
  record. The scratch probe `probe_key.py` showed both: a plain `str | None = None` adds `"decision": null` to every record
  and changes the sha256; `exclude_if` keeps the bytes.
- **The id names the decision, not the row.** Rows in `decisions.jsonl` have no id of their own, and `at` is to the
  second (`pm/dataroom/store.py:106-107, 341`). So "projected" is decided by comparing values (§3.5), never the id alone.
- **Rollback.** Code from before P6 cannot read a version whose record holds the key (`extra="forbid"`,
  `pm/brief.py:54`), so a rollback past P6 must come with this field. That is the same as for any key added under
  `extra="forbid"`.

### 2.2 `scenarios[i].studies`, the round-9 study ids (`pm/brief.py:221-235`)

```python
        FieldDef("studies", "E", "Data room studies", "list",
                 help="the Data room studies this scenario stands for (kept by code, never typed)"),
```

- It is appended after `trial_design`, so the existing order is unchanged.
- **Value.** A sorted list of room study ids: `ArmLine.study` (`pm/room_basis.py:130`), the `<sid>` of `food:<sid>`
  (`pm/dataroom/assemble.py:800`; the plan's `:662`). Not `ArmLine.study_id`.
- **Who writes it.** Only code, through `agent_set`, as DRAFTED by `CODE = "code:data-room"` with no citations.
  `edit_field` refuses it, and `agent_set` refuses it to any other writer, A1 included (§3.1). So no person or agent can
  set or lock it, and it stays writable for code.
- **Why it blocks nothing and is not shown.** `start_issues` does not list it (`pm/steps.py:92-95`). The review reads only
  valued records (`pm/review.py:333-334`). Start's scenarios show only route, food and dose
  (`web/components/start/ScopeGates.tsx:80-99`), and `BriefList` shows only the fields its caller names
  (`web/components/brief/BriefList.tsx:49`).
- **The contract.** The schema of `BriefCatalog` is unchanged: only its content gains the field.
- **Older code** loads such a brief: groups are validated as `dict[str, FieldRecord]`, not against the FieldDefs.
- **Scenarios with none.** Every scenario Start (`pm/start_drafts.py:224-252`), A1 (`ag/proposal_intake.py:155-157`) or
  a person (`web/components/start/ScopeGates.tsx:115-126`) adds, and every one the room drafted before P6, has no
  studies, as has one whose studies all became decided (§3.3). The match's pass 4 can give one to a decided study
  (§3.3), and gets its `studies` only when its food was empty or a draft, or when P6 writes its food with the decision
  id (§4); one the room drafted before P6 can also be §3.5's duplicate target.

### 2.3 "As on Start": an option id of the applications decision

- **The id.** `as-on-start:<codes>` is the brief codes joined by `+` in code order, for example `as-on-start:APP-05+APP-12`.
  It matches `_ID` (`pm/dataroom/store.py:49`; 19 codes come to 144 characters, under the limit of 200).
- **What it saves.** The row keeps its shape `{id, chosen, reason, by, at}` (`pm/dataroom/store.py:341`). The audit row's
  `after.chosen` carries the codes (`:343`). `DataRoomStore.decide` is unchanged. Format 2's basis records the codes in
  `applications.chosen` (`pm/dataroom/publish.py:838-840`) and in `room_basis.applications`, with no new key.
- **The option.** `applications_decision` offers it only when the stored row chose it. Label: `As on Start: <the codes'
  brief labels>`; detail: "Start's applications, kept by a person".
- **The stated rule** for the room ids (§10.4, plan line 681). The room applications in force are those whose
  `ROOM_TO_BRIEF` codes all lie in the recorded codes (`pm/room_basis.py:37-52`): "the room applications that
  `ROOM_TO_BRIEF` maps into them" (§3, plan line 154). For example:
  - APP-03 gives both DDI sides;
  - APP-10 gives geriatrics and ethnicity;
  - APP-11 alone gives none, since `pbbm_bridging_vbe` maps to APP-11 and APP-14.
- **Codes with no room checklist.** A recorded code no room application in force covers, other than APP-01 (the core items
  are always asked), is named in `Requirements.no_checklist`. These are APP-05, APP-15 to APP-19, and APP-11 or APP-14
  alone.

### 2.4 Needs you, and the checklist (contract, `pm/dataroom/model.py`)

```python
class NeedValue(_B):
    """One side of a two-value item: Start's record or the room's choice, with who and when."""
    side: Literal["start", "room"]
    value: str                       # as shown: "Fed", "APP-12 food effect", "not applicable"
    by: str = ""                     # the subject; the answer overlays printed names (`_named`)
    at: str = ""

class NeedItem(_B):                  # :587-598, four fields and two kinds added
    id: str                          # … and brief:<decision id> (not_in_brief), brief:<decision id>:<path> (two_values)
    kind: Literal["question", "decision", "conflict", "check", "not_in_brief", "two_values"]
    ...                              # title, detail, section, severity, count, sources as today
    decision: str = ""               # the room decision a click settles (P6's kinds)
    path: str = ""                   # two_values: the brief field ("qoi.applications", "scenarios[2].food_state")
    values: tuple[NeedValue, ...] = ()
    takes: tuple[Literal["apply", "room", "start"], ...] = ()   # the clicks it offers (§3.5 `need_items`)
    seen: str = ""                   # P6's kinds: the sha256 of what the item shows (§3.5 `need_items`); a click sends it

class Requirements(_B):              # :532-542, one field added
    no_checklist: tuple[str, ...] = ()   # recorded "As on Start" codes no room checklist covers (their brief labels)
```

### 2.5 Internal records (`pm/room_decisions.py`, not in the contract)

```python
class RoomPick(_B):
    """A person's choice in force: for a decision P6 projects, the latest row, while the decision still offers it; or
    the `fed-arm:<study>` choice a `fed_arm` placement shows and records."""
    decision: str                    # "applications", "food:<study>" or "fed-arm:<study>"
    title: str                       # the decision's title
    chosen: str                      # the option id
    label: str                       # the option's label
    value: Any                       # the brief value: the codes' labels, or "fasted" / "fed"
    codes: tuple[str, ...] = ()      # the applications: the brief codes
    study: str = ""                  # food and fed-arm: the study id
    citations: tuple[Citation, ...] = ()   # the decision's evidence as citations; () for the applications and fed-arm,
                                           # which have none (`pm/dataroom/checklist.py:182-185`,
                                           # `pm/dataroom/assemble.py:768-781`)
    by: str                          # the row's subject
    at: str
    reason: str = ""

class Placement(_B):
    """What one pick means for one brief field."""
    pick: RoomPick
    path: str                        # the field; an added scenario's index is the group's length when written
    state: Literal["write", "in_brief", "two_values"]
    status: FieldStatus | None = None            # write: EDITED or CONFIRMED
    citations: tuple[Citation, ...] | None = None  # write: what edit_field gets (None keeps)
    add: bool = False                # write: a scenario added for the study (studies, then food)
    set_studies: bool = False        # a scenario with no studies that is the study's (§3.5): code sets them first,
                                     # when its food is written with the decision id
    stamp: bool = True               # write: False when it confirms a document's value (§4): no decision id, no studies
    fed_arm: RoomPick | None = None  # two_values on a named fed arm's scenario (§3.5): the `fed-arm:<sid>` pick, value
                                     # "fed"; it is the room's side, and [Use the room's] writes it with () and no
                                     # decision id, its note and the version's reason naming this pick, not `pick`
```

---

## 3. Functions

### 3.1 `pm/brief_ops.py`

```python
CODE_KEPT = {("scenarios", "studies"): "code:data-room"}   # sub-fields only one code writer sets, and that writer
# (`brief_from_room.CODE`, which this module cannot import: `pm/brief_from_room.py:32` imports it)

def edit_field(brief: ProjectBrief, path: str, *, value: Any = None, unit: str | None = None, status: FieldStatus,
               note: str = "", by: str, citations: tuple[Citation, ...] | None = None,
               decision: str | None = None) -> ProjectBrief:
```

- **`studies`.** A path in `CODE_KEPT` raises `EditError("…: kept by code from the Data room")`. `PUT /brief` turns it
  into a 422 (`api/brief_api.py:688-695`; the plan's `:640-645`).
- **`agent_set`** (`:88-104`) raises the same for a `CODE_KEPT` path unless `by` is its writer. A1's `propose_field`
  then rejects it (`ag/proposal_intake.py:155-159`). A1's `_catalog_text` (`:84-89`) leaves `CODE_KEPT` sub-fields out,
  so `SYSTEM_PROMPT` (`:93-107`) and A1's answer-cache key, which hashes it (`:462`), keep their bytes.
- **The citation clear.**
  - EDITED writes `current.citations if citations is None else citations`.
  - So `None` keeps, `()` clears, and a tuple replaces.
  - Today's `citations or current.citations` (`:75`) is the same for every existing caller: none passes `citations`
    (a multi-line grep over `packages`, `services` and the tests finds none), so each gets the default. That default is
    `()` today (`:50`) and becomes `None` with the signature above. Both changes are needed: with the three-state rule
    and a `()` default, every existing EDITED write would clear its citations.
- **CONFIRMED** (`:62-66`). The record is `current.model_copy(update=…)` with `status`, `by`, `at` and `note` as today.
  - `citations` is added when not `None` (today the branch ignores them, which the probe `probe_edit.py` showed).
  - `decision` is added when not `None`; otherwise the current key is kept.
  - It still ignores `value`: CONFIRMED keeps the current value by definition. P6 compares values itself before it
    chooses CONFIRMED (§3.5).
- **EDITED** writes `decision=decision`.
- **NOT_APPLICABLE and MISSING** write no key, as today they write no citations.
- **The effect on Start.** A Start CONFIRMED of a projected field keeps its decision id, so it is still that decision's
  projection. A Start EDITED, NOT_APPLICABLE or MISSING drops it, so the field is that person's own value (§4).

### 3.2 `pm/brief.py`

The data of §2.1 and §2.2 only. `coerce` (`:345`) is unchanged: it maps labels and codes by prefix ("APP-12" → "APP-12 food effect").

### 3.3 `pm/brief_from_room.py`, the drafter

- **`_scenario(arm: ArmLine)`** (`:125-137`) also returns `"studies": ([arm.study], ())`.
- **The dedupe** (`:208-212`) becomes `wanted_scenarios(arms, *, decided)`, which `place` calls too. It compares values
  without `studies`. A twin takes the union of both arms' studies; today the first arm's citations win and the second
  study is lost.
  - **It never merges** an arm of a study in `decided` with an arm of another study.
  - `decided` maps each study with a `food:<sid>` decision (`decided_studies`, §3.4) to its food citations (below).
    Such a decision exists exactly when no file of that study states its food (`pm/dataroom/assemble.py:1267-1270`).
    Its row is the study's (`:1658-1664`), so every arm of a decided study takes its food, except an arm a person named
    in `fed-arm:<sid>`. That decision is raised when the pick is not fed and a meal is timed at or before the dose
    (`:1826-1835`); the named arm gets a fed row of its own (`:1840-1844`), which `arms_of` reads first (§3.4), as the
    send does.
  - **A study's status can change** after its scenario is drafted: a stated study becomes decided once its statement
    leaves the reading (a file's extraction replaced, `pm/dataroom/store.py:284-286`). So the match reads a scenario's
    studies as its `studies` less its decided studies when it holds more than one. The drafter writes them so on each
    scenario a wanted item takes, at each draft; P6's `write` sets them too, by `CODE`, on a scenario it adds or gives
    the study (§3.5). `put` skips an empty list (`:160-161`), so a scenario whose two or more studies all became
    decided keeps its list, which the match reads as none: it is a scenario with no studies. Its food, drafted from a
    statement that left, cites that statement, so it is another study's room draft (below) and waits for a person on
    Start, unless that statement gave no citation (`()`, below). So a scenario is a decided study's only when its
    studies, read so, are exactly that study.
- **`_Drafter.put`** (`:159-171`) returns at once for a record whose `decision` names a decision in `basis.decisions`.
  Such a field is neither written nor put in `kept`. Its EDITED or CONFIRMED status already makes `writable()` refuse it
  (`:79`); the skip keeps a value the sent snapshot predates out of Start's kept notice
  (`web/components/start/StartScreen.tsx:92-95`). A record whose decision is gone takes `put`'s rules as today (§4).
- **The match.** The scenarios call at `:213` becomes `_Drafter.scenarios(wanted, decided=…)` over a pure function that
  `place` also calls (§3.5); `group` stays for products and populations.

  ```python
  def match(brief: ProjectBrief, wanted: list[dict[str, tuple[Any, tuple[Citation, ...]]]], *,
            decided: Mapping[str, tuple[Citation, ...]]) -> list[int | None]   # the scenario each item takes; None: add
  ```

  A wanted item W *fits* a scenario i when, for each of `route`, `dose`, `product` and (unless W holds a decided study)
  `food_state` in W, i's field is empty, `_same`, or carries a decision id, as today's match tests (`:179-181`). i's
  studies are read as above. The passes run in order, each over the wanted items still without a scenario; each takes
  the first unused i that it allows:
  1. an i whose studies meet W's (for a W of a decided study: are exactly its study), and that W fits;
  2. for a W with no decided study: an i with no studies that W fits, as today;
  3. for a W of a decided study: an i whose studies are exactly its study, whatever its route and dose (a person may
     have changed them on Start, `web/components/start/ScopeGates.tsx:55-57, 94`), and that no other item of the study
     fits (§9, point 5). Within each round below, every item first takes such an i whose product agrees, and only then
     one whose product differs. So a named fed arm never takes here a scenario an arm taking the pick fits, such as a
     second one [Apply] wrote for it, on one product or two; a named arm whose own scenario has no studies yet reaches
     it in pass 4. One no other item fits, such as one whose dose a person changed, can still go to an item of another
     product, whose `put` rewrites its drafted product, which Start's row does not show
     (`web/components/start/ScopeGates.tsx:80-99`);
  4. for a W of a decided study: an i with no studies that W fits on route, dose and product, that no W of a study
     whose food a file states fits, `food_state` included, and whose food is not another study's room draft (below).
     Such an i serves no other study.

  For the items of decided studies, passes 1, 3 and 4 skip an i whose `food_state` carries a decision id other than
  the study's `food:<sid>` (§4), and each runs in three rounds over those items, so the pairing does not hang on their
  order: first an i whose `food_state` is `_same` as W's food in force (`ArmLine.food`: the choice, else the
  suggestion, else a named arm's fed; in `place`, the pick's value for the arms that take it); then an empty one (a
  person's MISSING included) or a draft; only then one a person or a document set to the other value (ENTERED, EDITED,
  CONFIRMED, NOT_APPLICABLE, EXTRACTED, RETRIEVED, COMPUTED). So a study's fasted arms and its named fed arm each take
  a scenario of their own food.

  Otherwise W is added. `studies` is put as the union of i's and W's, except on a pass-4 i whose food a person or a
  document set: that one is matched afresh at each draft and each `place`, so a later choice can pair the study with
  another scenario, and it gets `studies` only when P6 writes its food with the decision id (§3.5). So a scenario
  Start, A1 or a person added, or the room drafted before P6, becomes the decided study's own only when it could not be
  a file-stated study's.
  In pass 3 `put` keeps the person's route or dose and names it in Start's kept notice (`:163-166`), as today.
  `food_state` stays a key for the studies whose food a file states, so a food-effect crossover whose arms state fasted
  and fed keeps two scenarios. A field P6 wrote is skipped. A wanted item from the sent snapshot therefore finds the
  person's scenario and adds none, after a Start edit of its route or dose too. The probes `probe_post_send.py` and
  `snapshot_probe.py` showed today's extra scenario.

  **Another study's room draft.** A `food_state` DRAFTED by `CODE` whose citations are neither `()` nor exactly the
  food citations of W's study is another study's stated food: a stated study's row cites its own statement
  (`pm/dataroom/assemble.py:1641-1657, 1665-1669`). Such a draft dates from before P6 (its study's arm no longer fits it
  once a person changed its route, dose or product on Start, `pm/brief_from_room.py:179-181`), or from a statement that
  has since left the reading (above). It is left for a person on Start, and W gets a scenario of its own. A stated food
  whose chips give no citation drafts `()` and cannot be told apart; pass 4's other exclusion still covers it while its
  study's arm fits it.

  A decided study's food citations, not W's own, are those its arms that take the study's row carry
  (`ArmLine.food.cites` from `arms_of`, `pm/room_basis.py:301-309`), else `()`. The drafter and `place` both read them
  so, from the same arms, so they agree; the drafter's basis holds no decision evidence (`pm/room_basis.py:88-100`).
  That row cites the decision's evidence (`pm/dataroom/assemble.py:1658-1664`), so they are `chip_citation` of it
  (§3.4). A named fed arm's own row cites nothing (`:1841-1844`). So a named fed arm's scenario the room drafted before
  P6 from the study's row (`pm/room_basis.py:301-302`) is its own when another arm takes that row. In a study whose
  only arm is named, no arm does: the citations are `()`, that draft reads as another study's, and the arm gets a
  scenario of its own (§5, Deploy).
- `writable()`, `put`'s other rules, `draft_from_room`'s other puts and `draft_brief_from_room` are unchanged.

### 3.4 `pm/room_basis.py` and `pm/dataroom/checklist.py`

- **`room_basis.py`:**
  - `brief_codes(applications)` (`:61-63`) reads an `as-on-start:` id as exactly its recorded codes.
  - `_card_part` (`:242-253`) keeps `applications=(picked,)` when `picked` is an `as-on-start:` id, and labels it with the
    codes' brief labels. `RoomBasis.codes` (`:186-189`) then gives exactly Start's codes. So does every reader of it:
    `structure_from_brief`'s `room_applications=sent.codes` (`pm/plan.py:427`), the `room-applications` warning
    (`:706-707`) and `room_advice` (`pm/steps.py:169`), as §10.4 asks.
  - New: `def chip_citation(chip: Chip) -> Citation | None` is `_cite` (`:231-232`) then `RoomCite.citation`
    (`:78-85`); it gives None for an empty sha256 or quote.
  - New: `def arms_of(view: DataRoomView) -> list[ArmLine]` is `_arms` (`:292-312`) renamed; `basis_from_view` calls it.
    It takes an arm's own Food state row before its study's (today the study's comes first, `:301-302`), as the send
    does (`pm/dataroom/publish.py:734-735`). Only an arm named in `fed-arm:<sid>` has both
    (`pm/dataroom/assemble.py:1840-1844`; otherwise a study has one row or one per arm, `:1641-1669`). So the drafter,
    the only reader of `ArmLine.food` (`pm/brief_from_room.py:131-132`), drafts that arm fed, and a send's basis
    records it fed: a value, not a key, and nothing signed is rewritten.
  - New: `def decided_studies(decisions: Iterable[DecisionLine | RoomDecision]) -> frozenset[str]` gives the `<sid>` of
    each `food:<sid>` id.
- **`checklist.py`:**
  - New: `AS_ON_START = "as-on-start"`.
  - New: `def as_on_start(codes: Iterable[str]) -> str` builds the id.
  - New: `def recorded_codes(option_id: str) -> tuple[str, ...]` gives the id's codes, keeping only codes in
    `pm/brief.py:96-102`, else `()`.
  - `applications_decision` (`:167-191`) appends the as-on-start option before the merge (`:186-190`) when the stored row
    holds one with recorded codes. That stored choice then stands whatever the card says.
  - `chosen_applications` (`:194-199`) maps an as-on-start pick by the stated rule (§2.3). It imports `ROOM_TO_BRIEF`
    inside the function, since `room_basis` imports this module (`pm/room_basis.py:28`). So the room's checklist
    (`:772`), `food_effect` (`pm/dataroom/assemble.py:1681`) and A8's required items (`ag/dataroom/stages.py:705`) follow
    Start's codes.
  - `requirements()` (`:766-798`) sets `no_checklist`.

### 3.5 `pm/room_decisions.py` (new): the projection

```python
def projected(decision_id: str) -> bool                       # "applications", or an id starting "food:"
def start_codes(record: FieldRecord) -> frozenset[str] | None # NOT_APPLICABLE -> {"APP-01"}; a value's codes; else None
def picks(view: DataRoomView, rows: Mapping[str, Mapping[str, str]] | None = None, *,
          only: Container[str] | None = None) -> tuple[RoomPick, ...]   # only: these decision ids
def place(brief: ProjectBrief, pick: RoomPick, view: DataRoomView) -> tuple[Placement, ...]
def pending(brief: ProjectBrief, view: DataRoomView) -> tuple[Placement, ...]
def write(brief: ProjectBrief, placements: Iterable[Placement], *, by: str | None = None) -> tuple[ProjectBrief, list[str]]
def need_items(placements: Iterable[Placement], brief: ProjectBrief, view: DataRoomView) -> tuple[NeedItem, ...]
def project_decision(room: DataRoomStore, view: DataRoomView, row: Mapping[str, str]) -> list[str]
def settle(room: DataRoomStore, view: DataRoomView, read: Mapping[str, Mapping[str, str]], *, decision: str,
           take: Literal["apply", "room", "start"], path: str, seen: str, by: str) -> list[str]
                                                  # read: the rows the route read just before `view`
```

#### `picks`

- **What it reads.** The view's decisions with `projected(id)`. Options, title and evidence come from the view.
- **Which choice.**
  - With `rows=None` (the read paths), each decision's merged `chosen`, `by`, `at` and `reason`
    (`pm/dataroom/assemble.py:882-887`, `pm/dataroom/checklist.py:186-190`).
  - With `rows` (inside the brief lock), the latest row per id (`pm/dataroom/store.py:346-347`). It counts only while it
    is among the options, or, for `applications`, while it is an as-on-start id with recorded codes.
- **Only a person's choice.** A decision with no choice yields no pick; its suggestion is the drafter's.
- **The applications.**
  - Codes: `recorded_codes(chosen) or brief_codes(tuple(chosen.split("+")))`, where `chosen` is the row's when `rows`
    is given (the view was assembled before the append). That is `RoomBasis.codes`' rule over `chosen_applications`'
    split (`pm/dataroom/checklist.py:199`), so "None of these" gives APP-01 (`pm/room_basis.py:51, 186-189`, revision 3.6).
  - Value: `[application_label(c) for c in codes]` (`pm/plan.py:308-310`), the labels the drafter puts
    (`pm/brief_from_room.py:199`).
  - Citations: `()`, since the decision has no evidence (`pm/dataroom/checklist.py:182-185`).
- **Food.** Value: `chosen` ("fasted" or "fed"). Citations: `chip_citation` of each `evidence` chip, the meal chip
  (`pm/dataroom/assemble.py:804`).

#### `place`

The rows of §4. For the applications it gives one placement on `qoi.applications`. For food, `place` runs the drafter's
`match` (§3.3) on `wanted_scenarios(arms_of(view), decided=…)`, the pick's value as the food of the arms that take it:
every arm of the study for a fed pick, which raises no `fed-arm:<sid>` (`pm/dataroom/assemble.py:1826-1834`), else
the arms whose Food state row is the study's. Under a pick that is not fed, an arm named in `fed-arm:<sid>` keeps its
own fed (below). Which arm is named depends on the pick itself: `fed-arm:<sid>` is raised only while the pick is not
fed, and its stored choice comes back each time it is (`:882-887`). So for a pick that is not fed, `view` must be
assembled under it. The read paths' view is. `project_decision` reads the room inside the brief lock (below).
`settle` refuses a view read before a decide that landed ahead of its lock (409), and offers a fasted [Keep Start's]
only where no arm can be named. So a brief from before P6, one Start drafted, and an arm that arrives after its study's
others are matched as the drafter would.

The targets are the scenarios below that an item of an arm taking the pick may take: the one the match gives it, or,
among those the match gives no item, one of the study that it fits or, as pass 3 allows, that no other item of the
study fits, or one with no studies that it fits by pass 4's rule. "Fits" is §3.3's here and below: route, dose and
product. So a leftover of the study whose product no such arm has is a target when no item of the study fits it (an
arm's second scenario after an `arm-product:<sid>` decision changed its product), not when a named fed arm does (§5,
Deploy). Never a target, whatever its status: the scenario the match gives a named fed arm (below), and one whose
`food_state` carries another decision's id (§4). So a scenario only a named fed arm fits is never written:
- every scenario whose studies, read as the match reads them (§3.3), are exactly the study;
- a scenario with no studies that pass 4 gives such an item (its food first), with `set_studies`, which applies only
  when its food is written with the decision id: one holding a person's or a document's value that P6 leaves
  (`in_brief`), confirms (a document's, §4) or only flags (`two_values`) gets no `studies`, and the next `place`
  matches it afresh;
- revision 8.5's duplicate, with `set_studies`: a scenario with no studies that no wanted item takes, whose `food_state`
  is DRAFTED by the room's own drafter (`by == CODE`, `pm/brief_from_room.py:39, 169-170`) and cites `()` or exactly the
  pick's citations (any other such draft is another study's, §3.3), and that such an item fits by pass 4's rule. Its
  food would otherwise wait in `start_issues` (`pm/steps.py:92-97`). Only the room drafted it, before P6,
  since today's match keys on food (`:179-181, 213`) and P6's drafter puts `studies` on every scenario whose food it
  drafts; a draft left with none when its studies became decided cites their statements, so it is this target only
  when it cites `()`. A food value set by anyone else never qualifies: a person's (EDITED, CONFIRMED, NOT_APPLICABLE),
  A1's (EXTRACTED, `ag/proposal_intake.py:156-157`) or Start's draft (`code:start-reading`, `pm/start_drafts.py:44,
  200-201`). So a person's fed scenario for a food-effect prediction, beside a study decided fasted, is never this
  target; pass 4 takes it only when no other scenario that fits holds fasted, an empty food or a draft, and the study
  holds none, and then it raises the two-value item (plan line 155). When two decided studies' arms both fit a
  duplicate that cites `()`, each one's [Apply] lists it, and the first to run sets its `studies`.

An item of the arms that take the pick, which takes no scenario and whose route is empty or `oral`, gets an `add`
placement.

**A named fed arm.** The scenario the match gives an arm named in `fed-arm:<sid>`, and one only that arm fits, get no
write and no item, save one case: when its route is empty or `oral` and its food still carries this decision's earlier
projection of fasted (written before the arm was named, or before a person moved the scenario to that arm's route and
dose), `place` gives a `two_values` placement offering [Use the room's] only. Its `fed_arm` is the
`fed-arm:<sid>` pick, built from the view's merged decision (`pm/dataroom/assemble.py:768-781, 882-887`): title "A meal
at dosing in <sid>", the arm's option ("Treatment <arm> was dosed fed"), value fed, its maker and time. That is the
room's side. The click writes fed, EDITED, with `()` and no decision id: a person's value, which the drafter then
keeps. Its note and the version's reason name that pick, not `food:<sid>` (`write`, `settle`). Without it the brief
would hold, in the person's name, a food the send no longer sends, and the drafter's skip (§3.3) would hide it.
Otherwise that arm's fed stays the drafter's and Start's, as today (§9, point 1).

That is round 9's "study plus route, dose and product": the match keys on them when it gives a scenario its studies, and
the targets follow those studies. The food state is not a key; it only orders the candidates. One `food:<sid>` covers
every arm of its study whose Food state row is the study's (`pm/dataroom/assemble.py:1658-1664`; the plan's
`:1438-1444`), so a scenario whose studies are the study stays a target after a person changes its route, dose or
product on Start, save one the match then gives a named fed arm or only such an arm fits, and its studies stay the
study's. So it may place into several scenarios; the plan's
"the arm's scenario" is one case of this.

The send gives food only to oral arms, an unstated route counting as oral (`pm/dataroom/publish.py:715-718, 733-735`).
So on a target whose route is set and not `oral`, `place` writes only over a draft or its own earlier projection, which
settles Start's draft (`pm/steps.py:92-97`), and gives nothing otherwise: no value into an empty field and no
`two_values` item, which would refuse a send that gives that scenario no food.

The added scenario holds only `studies` and the decided `food_state`. Its route, dose, product and population are the
drafter's to draft, matched by study, at the next draft. Apart from `studies`, P6 writes no code draft in a person's name.

#### `pending` and `write`

- **`pending`** is `picks(view)` then `place`, keeping every placement not `in_brief`. It is pure. A `write` is "not in the
  brief yet"; a `two_values` is the two-value item. So [Apply] shows after a crash, for a choice made before P6 was
  deployed, for a scenario with no studies the match gives an arm that takes the pick, and for a scenario the drafter
  added later to a decided study.
- **`write`** applies each `write` placement in order: one `edit_field(…, status=p.status, by=by or p.pick.by,
  citations=p.citations, decision=p.pick.decision if p.stamp else None, note=…)`.
  - An `add` takes n, the group's length at that moment, and first runs `agent_set(scenarios[n].studies, [study],
    DRAFTED, by=CODE)`, which creates item n (`pm/brief.py:398-409`). So adds apply in any order.
  - A `set_studies` placement whose `stamp` is True first runs the same `agent_set` on its scenario; so does [Use the
    room's] on one, save a `fed_arm` one (no decision id).
  - The note names the placement's source pick, `p.fed_arm` when set, else `p.pick`: "the Data room's decision
    “<title>”: <label>", the reason when given, and, when `by` is not that pick's decider, "chosen by <decider> at <at>,
    applied by <by>".

#### `project_decision` (the decide route)

1. Take `ws.editing(BRIEF, "main")` (`pm/workspace.py:114-125`).
2. Inside it, for a food decision, read the room again, `room_view(room)` (`pm/dataroom/__init__.py:14-34`; it takes no
   file lock, the store's only one being `_append`'s, `pm/dataroom/store.py:129-134`, and releases each in-process
   lock, `Memo`'s and `DocCache`'s, `pm/dataroom/memo.py:22-35` and `pm/dataroom/store.py:69-94`, before it takes
   another), and use it in place of `view`, the route's
   read from before the append. Which arm `fed-arm:<sid>` names follows this pick (`place`): from fed back to fasted, the
   route's view names none, while the new pick brings the stored choice back (`pm/dataroom/assemble.py:882-887`). A
   view under a fed pick has no `fed-arm:<sid>` decision, so it does not hold that stored choice, and deriving it would
   copy the meal rule into P6 (`:1808-1844`). Read inside the lock, not before it: which arm is named also follows the
   `fed-arm` row, the `meal:<sid>` decision and the files' meal times, any of which may land between the append and
   the lock. So the projection is placed on the room as it is while the brief cannot change; a `fed-arm` decide that
   lands after that read comes after the write (§5). The applications' placement reads nothing in the view that the
   pick changes, and uses the route's.
3. Then read `room.decisions()`. If the latest row for `row["id"]` does not equal `row`, the row `decide()` returned
   (`pm/dataroom/store.py:344`), return `[]`: a later choice is in force, and its own route projects it, or [Apply] does
   after a crash. Two decides a moment apart thus end with the later one in the brief, and no one is written in another's
   name. Rows are only appended and step 2's view was read before them, so `row` still the latest here means that view
   holds it.
4. Read the brief head, `ws.latest(ArtifactKind.BRIEF, BRIEF_ID)` (as `pm/brief_from_room.py:242`; no brief: `[]`).
5. Run `picks(view, rows, only={row["id"]})`, then `place`, then `write` as the decider.
6. If anything was written, `save_brief(actor=row["by"], reason="the Data room's decision <id>: <label>, chosen by <by> at
   <at>")`, then `refresh_data_plan` (`pm/data_plan.py:41-50`), which derives the data plan when it is STALE or missing.
   Nothing written: no data plan either, so a decide already in the brief commits nothing in the decider's name.
7. Release.

#### `settle` (the three clicks)

1. Take the brief lock, then read the rows and the head, then `place` the decision's pick and build its items
   (`need_items`). Only placements on `path` count (all of the decision's when `path` is empty, as [Apply]'s item sends
   it). The clicked item is `brief:<decision>` (empty `path`) or `brief:<decision>:<path>`. Not open: 200, nothing
   written. Open with another `seen`, or rows other than `read` (a decide landed between the route's read and the lock:
   of this decision, or of another, such as a `fed-arm:<sid>` that changes which arms take a food pick): 409, "changed
   since it was shown: look again", nothing written. So a click never records what its item did not show: a scenario
   that moved to the clicked index after a removal (`pm/brief.py:412-417`, `api/brief_api.py:719-735`), a Start value
   changed since, or a newer room choice; and `place` reads the arms under the choices in force. A click is refused,
   not placed again, so that it writes only what its person was shown.
2. Then, by `take` (409 when the item does not offer it, `need_items`):
   - **`apply`** writes the `write` placements in order, as the clicker.
   - **`room`** writes each `two_values` placement as EDITED, with the pick's citations and the decision id (a
     `fed_arm` one: fed, `()`, no decision id), as the clicker. The note names the source pick as `write` does
     (`fed-arm:<sid>`'s title, choice, maker and time on a `fed_arm` one), then Start's value, who set it and when.
   - **`start`**, on a `two_values` placement:
     1. Choose the option for Start's value.
        - Applications: always `as_on_start(start_codes(record))`, as the plan says (line 154), never a card option
          with the same codes: `ddi_victim` alone also has APP-03 (`pm/room_basis.py:41-42`), but Start's APP-03 gives
          both DDI sides by the stated rule (§2.3). A NOT_APPLICABLE reads as `{APP-01}`, which the rule maps to no room
          application: the core items only, as "None of these".
        - Food: Start's value. Offered only when it is fed or fasted (a NOT_APPLICABLE has none, and the decision offers
          only those two, `pm/dataroom/assemble.py:802`), not on a named fed arm's scenario, and only when the new
          choice would raise no `two_values` item on the study's other targets: one decision sets the food of the
          study's arms that take it (`:1658-1664`), so it cannot keep two. The check places the new choice on the
          route's view, assembled under the old one. That is exact for fed, which every arm takes (`place`). Fasted
          is offered only for a study with no `meal:<sid>` decision in the view, since only a meal can name an arm
          (`:1808-1810`), and a view under fed shows neither the stored `fed-arm:<sid>` choice nor whether fasted
          would raise it again. Elsewhere a person chooses fasted in the room's decision, whose route reads the room
          again (`project_decision` step 2).
     2. Call `room.decide(decision, chosen, by=clicker, reason="kept Start's value: <value>, set by <who> at <at>")`,
        still inside the brief lock, so Start's value cannot change between its read and the record.
     3. Read the rows again. If the latest row for the decision does not equal the one `room.decide` returned, a decide
        landed in between (that route appends outside the brief lock, `api/dataroom_api.py:342`): write nothing more;
        that route, waiting for the lock, projects its own row (`project_decision` step 3). Otherwise write every `write`
        placement of the new choice, placed on the same view, as the clicker: the study's other scenarios, and the
        clicked field itself when Start's value is EXTRACTED, RETRIEVED or COMPUTED (CONFIRMED, citations kept, no
        decision id and no `studies`: §4).
3. If anything was written, `save_brief(actor=clicker, reason=…)`, the reason naming each placement's source pick
   (`fed-arm:<sid>`'s on a `fed_arm` one) with its decider and time, then `refresh_data_plan`; then release.

A click on an item that is no longer open writes nothing. A double click therefore makes one version. This is forced,
since `edit_field` stamps `at` (`pm/brief_ops.py:61`), so `commit`'s no-op never fires. A click on an item that changed
since it was shown is refused.

#### `need_items`

- **Items.**
  - `not_in_brief`: one per decision, "Not in the brief yet: <title>", with the room's `NeedValue`; the detail lists its
    fields. `path` is empty, so [Apply] writes all of them at once; `takes` is `("apply",)`. Id `brief:<decision>`.
  - `two_values`: one per placement, "<`steps._named(path)`>: Start and the room differ" (`pm/steps.py:72-76`, which
    numbers a scenario), with both `NeedValue`s. Start's side is its record's value, `by` and `at`, or "not
    applicable". `takes` is `("room", "start")`, or `("room",)` where `settle` does not offer `start`. For food, the
    detail says [Keep Start's] sets the study's food and names the study's other scenarios it rewrites, or, where it is
    not offered, why; on a named fed arm's scenario it says the room names that arm fed (`fed-arm:<sid>`), and the
    room's side is that pick's (`Placement.fed_arm`). Id `brief:<decision>:<path>`.
- **`seen`.** The sha256 of the item's `values` (subjects, before `_named`), `path`, the paths its detail lists and, for
  a scenario path, every record of that scenario (`studies` included). It changes when Start's value, its maker or time,
  the room's choice, its maker or time, or the scenario at that index changes.
- **Section.** The decision's, as `needs_you` gives decisions (`pm/dataroom/layout.py:119-120, 213`).

### 3.6 `pm/dataroom/publish.py`

```python
def _brief_apart(ws: Workspace, view: DataRoomView) -> list[str]:
```

It reads the brief head fresh, as `_start_waiting` does (`:588-598`; the plan's `:555-566`; it calls `start_problems`,
`pm/steps.py:137-139`, not `start_issues` at `:104-117` as §5.3 says). It returns one message per item `need_items` gives
for `pending`:
- "<title>: not in the brief yet (Apply it in Needs you)";
- "<`steps._named(path)`>: Start says <x>, the room <y> (settle it in Needs you)".

`plan_publication` (`:601-613`; the plan's `:568-580`) appends "the brief and the room's decisions differ: …" after the
Start block.

This is the new refusal. It is needed because a chosen decision is not "waiting" (`:607`), and `start_issues` sees only a
DRAFTED field. An earlier projection left by a crash after a second decision is EDITED and older, and today it would be
sent.

It writes nothing. It runs at each of `plan_publication`'s three calls: the drawer at `api/dataroom_api.py:412`, the
route at `:435`, before the step-up, and `publish()` at `pm/dataroom/publish.py:902`, after the signature. A brief change
between the last two refuses after signing (409, `api/dataroom_api.py:452-453`). That window already exists for
`_start_waiting`; P8's single checked basis closes it.

### 3.7 `api/dataroom_api.py`

- **Decide** (`:331-345`; the plan's `:332-345`).
  1. `view = room_view(room)` replaces `room_of(room)` at `:335`.
  2. The checks are unchanged (`:336-341`).
  3. `row = room.decide(…)` keeps the row that `:342` drops today.
  4. `if projected(decision_id): project_decision(room, view, row)` replaces `_draft_brief` at `:343-344`. For a food
     decision `project_decision` reads the room again inside the brief lock (§3.5, its step 2).
  5. `return _answer(room, principal)`.

  The projection writes what the decision sets. A full draft at a decision would re-read the sent snapshot after a send
  (`pm/room_basis.py:204-205`) and could add scenarios, so Start's count would grow (exit test 1). The card confirm
  (`:306`) and the send (`:460`) still draft.
- **Request-edit** (`:378-388`). `room_view(room).requests` replaces `room_of(room).requests` at `:383`. Nothing else
  changes. The entered route (`:358-368`) reads no view and stays as it is (revision 3.17).
- **`_answer`** (`:158-159`) returns
  `envelope(_named(_with_brief_items(room_of(room), room.ws), principal, room.ws.store))`.
  - New: `def _with_brief_items(view: DataRoomView, ws: Workspace) -> DataRoomView` reads the brief head. When there is
    none it returns the view unchanged. Otherwise it puts `need_items(pending(brief, view), brief, view)` right after the
    question item in `needs_you`.
  - It is a read: it writes nothing, and the cache keeps the view without the items.
- **`_named`** (`:145-155`) also renames `needs_you[].values[].by`; its early return (`:153-154`) looks at those subjects
  too, so Start's person is named when no decision's maker is.
- **Settle** is the new route (§6). It runs `read = room.decisions()` and `view = room_view(room)`, then 404 unless some
  decision in the view has that id and `projected` holds, then `settle(room, view, read, …)` as the principal (409 when
  the open item does not offer `take` or has another `seen`, or when a decide landed after `read`, §3.5), then
  `_answer`.

---

## 4. Statuses and citations

"Decider" is the row's subject. "Clicker" is the principal of the settle route. Every write is one `edit_field`, with
`decision=<id>` unless a row says none, saved by `save_brief` and followed by `refresh_data_plan`. Audit rows:
- `artifact.revise` of the brief;
- the requirements and feasibility versions after it (`pm/data_plan.py:35-38`), each `artifact.revise`, or
  `artifact.create` for a first derivation (`pm/workspace.py:144`);
- for a decision, `dataroom.decide` before them (`pm/dataroom/store.py:343`).

"The send" means P6's refusal (§3.6); every other refusal is as today.

**The applications** (`qoi.applications`; the pick's codes C, value `labels(C)`, citations `()`):

| The field before | Written | Citations | Decision id | The send |
|---|---|---|---|---|
| Empty (MISSING, whoever set it) | EDITED `labels(C)`, as the decider | `()` | `applications` | not refused by P6 |
| DRAFTED (the room, A1, `code:start-reading`), same codes | CONFIRMED, as the decider | `()`: the card's quotes are cleared (`pm/brief_from_room.py:200-202`) | `applications` | not refused |
| DRAFTED, other codes | EDITED | `()` | `applications` | not refused |
| Its own earlier projection (`decision == "applications"`, EDITED or CONFIRMED), same codes | nothing | kept | kept | not refused |
| Its own earlier projection, other codes (a second choice, before or after a send) | EDITED | `()` | `applications` | not refused |
| A person's Start value (ENTERED, EDITED, CONFIRMED; no decision id), same codes | nothing | kept | none | not refused |
| A person's Start value, other codes | nothing; a `two_values` item | kept | none | refused until one click |
| A person's NOT_APPLICABLE; the room's "None of these" | nothing: both are the core items only (`start_codes` reads N/A as APP-01) | none | none | not refused (exit test 6) |
| A person's NOT_APPLICABLE; any other choice | nothing; a `two_values` item | none | none | refused |
| EXTRACTED, RETRIEVED or COMPUTED, same codes | CONFIRMED, as the decider | kept (`None`): the document's quote of this value | none: it then reads as a Start value a person kept, so a later different choice raises the two-value item (departure 4) | not refused |
| EXTRACTED, RETRIEVED or COMPUTED, other codes | nothing; a `two_values` item | kept | none | refused |
| "None of these" over empty or a draft | EDITED or CONFIRMED `["APP-01 model build and verification"]`; never NOT_APPLICABLE (revision 3.6) | `()` | `applications` | not refused |
| The choice fell away (a changed card, `pm/dataroom/checklist.py:186-190`) | nothing; the brief keeps its projection | kept | kept | refused as today: "decisions waiting" (`pm/dataroom/publish.py:607-609`) |

A person's MISSING counts as empty for P6. No value is lost, and the room's choice is a person's word too; `writable()`
keeps its own rule for code.

**A food decision** (`food:<sid>`; value v, citations `chip_citation(evidence)`), for each target scenario i of §3.5:

| `scenarios[i].food_state` before | Written | Citations | Decision id | The send |
|---|---|---|---|---|
| Empty | EDITED v, as the decider | the decision's evidence, or `()` | `food:<sid>` | not refused |
| DRAFTED (the room's suggestion, `code:start-reading` or A1), the same value | CONFIRMED | the decision's evidence, set explicitly (it replaces a proposal quote from `code:start-reading`, `pm/start_drafts.py:247-252`) | `food:<sid>` | not refused |
| DRAFTED, the other value (revision 8.5) | EDITED v | the decision's evidence (exit test 8) | `food:<sid>` | not refused; no new scenario |
| Its own earlier projection, same or other value | nothing, or EDITED v | kept, or the evidence | kept, or `food:<sid>` | not refused |
| A person's Start value (a typed scenario the match took included), same or other value | nothing, or a `two_values` item | kept | none | not refused, or refused |
| A person's NOT_APPLICABLE | a `two_values` item offering only [Use the room's] (no fed or fasted to keep) | none | none | refused |
| EXTRACTED and the like (A1, `ag/proposal_intake.py:156`), same or other value | CONFIRMED with citations kept and no `studies`, or a `two_values` item | kept | none: as for the applications (departure 4) | not refused, or refused |
| On a target whose route is set and not `oral` (§3.5) | the two DRAFTED rows and its own projection as above; nothing for every other row | as those rows | as those rows | not refused by P6: the send gives that arm no food (`pm/dataroom/publish.py:733-735`) |
| **A food state a document states** (a study with no `food:<sid>`), a scenario with no studies that such a study's arm fits, or one whose food the room drafted from a study's statement, before P6 or before that statement left the reading (§3.3, pass 4 and another study's room draft) | **never a target: nothing** | kept | none | not refused by P6; its DRAFTED state still counts in `start_issues` (by design, plan revision 2.9) |
| A scenario with no studies (§3.5's second and third targets) | the one pass 4 gives an arm that takes the pick, its food first, and revision 8.5's duplicate that such an arm fits (food DRAFTED by `code:data-room`, citing `()` or the decision's evidence): the rows above, with `studies` DRAFTED by code first when its food is written with the decision id. A scenario whose food a person, A1 or Start set is never a third target: nothing, no item | as those rows | as those rows | as those rows; not refused by P6 for a scenario it leaves |
| An arm that takes the pick and that the match gives no scenario | an added scenario, when its route is empty or `oral`: `studies` DRAFTED by code, `food_state` EDITED v | the evidence | `food:<sid>` on the food record only | not refused |
| The scenario the match gives an arm a person named in `fed-arm:<sid>` (its own fed row, §3.3), and one only that arm fits (its room drafts from before P6 included, §5) | nothing, no item; when its food still carries this decision's earlier projection of fasted, a `two_values` item with [Use the room's] only, which writes fed, EDITED, its note and the version's reason naming `fed-arm:<sid>` (§3.5) | kept, or `()` | kept, or none | not refused, or refused until the click |
| A `food_state` carrying another decision's id (a scenario whose studies changed, §3.3) | never a target, and never taken by the study's arms: nothing, no item | kept | kept | not refused by P6 |

A food projection can outlive its decision. `food:<sid>` is raised only while no file of the study states its food
(`pm/dataroom/assemble.py:1267-1270`). If a later file does, the decision goes and P6 places nothing for the field. The
drafter's skip no longer applies (§3.3), so the field is a person's value under today's rules: kept, and named in
Start's kept notice when the file's value differs (`pm/brief_from_room.py:163-166`;
`web/components/start/StartScreen.tsx:92-95`). P6 does not refuse the send for it, as today for any person's value
against a document, as the owner decided (§9, point 4).

**The clicks:**

| Click | Written | Citations | Decision id | Audit | The send then |
|---|---|---|---|---|---|
| [Apply] (`not_in_brief`, one per decision) | every row above for that decision, in order, as the clicker; the note and the version's reason name the decider and the time (§10.4, plan line 683) | as above | the decision's | `artifact.revise` (actor: the clicker); no decisions row | proceeds |
| [Use the room's] (`two_values`) | EDITED, the room's value, as the clicker; the note and the version's reason name the room's pick (on a named fed arm's scenario, `fed-arm:<sid>`'s choice, maker and time), then Start's value, who set it and when | the pick's (`()` for the applications and on a named fed arm's scenario) | the decision's (none on a named fed arm's scenario) | `artifact.revise`; no decisions row | proceeds |
| [Keep Start's] (`two_values`; for food, only where §3.5 `settle` offers it, else 409) | A new choice by the clicker, with a generated reason (rule 2: nothing typed): `as-on-start:<codes>` for the applications, Start's fed or fasted for food (§3.5). Then its `write` placements, as the clicker: the study's other scenarios, and that field itself when Start's value is EXTRACTED, RETRIEVED or COMPUTED (CONFIRMED, its quote kept) | as above | the decision's, on what was written, save that field (none, §4) | `dataroom.decide` (its `after.chosen` carries the codes); `artifact.revise` when anything was written | proceeds; the checklist asks for the mapped room ids, and `no_checklist` names the rest |
| A Start CONFIRMED of a projected field | as today, keeping the id | as today | kept: a later room choice overwrites it | as today | — |
| A Start EDITED, NOT_APPLICABLE or MISSING of a projected field | as today; the id is dropped | as today | none: a later different room choice gives a two-value item | as today | — |

The round-9 point is settled by the bold row and §3.3.
- A scenario is a decided study's only when its studies, read as the match reads them, are exactly that study: the
  drafter never merges a decided study's arm with another study's, drops a study that becomes decided later from the
  scenarios it shares (§3.3), and no person or agent can set `studies`.
- P6 targets only those, the scenario with no studies pass 4 gives an arm that takes the pick, and revision 8.5's
  duplicate such an arm fits; never one only a named fed arm fits (§3.5).
- A scenario with no studies goes first to the arms of studies whose food a file states. A decided study's arm takes it
  only when none of those arms fits it, `food_state` included, and when its food is not a room draft citing another
  study, so it cannot be theirs, also after a Start edit took it from their arm; an arm left with none gets a scenario
  of its own.

So "a food state cited to a document" is, for a scenario that holds studies (read as the match reads them), one whose
study has no `food:<sid>` decision, which `pm/dataroom/assemble.py:1267-1270` makes exact. For a room draft that holds
none (from before P6, or left with none, §3.3), the citations tell: a decided study's draft cites exactly its decision's
evidence, which its arms that take its row carry (`:1658-1664`; `pm/room_basis.py:301-309`), a stated study's its own
statement (§3.3). In round 9's pair:
- picking fed for B writes B's own scenario only;
- A's "after an overnight fast" stays DRAFTED with A's quote, also when a person changed that scenario's dose on Start.

---

## 5. Lock order and crash points

The locks, none of them reentrant (`pbpk_domain/atomic_io.py:76-89`):

| Lock | What it is | Code |
|---|---|---|
| R | `decisions.jsonl.lock`, held for the append only | `pm/dataroom/store.py:129-134` |
| Q | `requests.jsonl.lock` | — |
| A | the audit: `_LOCK` and the tenant's `audit.jsonl` flock, with the mirror inside | `pm/audit.py:82-108` |
| B | `edits/brief-main.lock` | `pm/workspace.py:114-125` |

The routes, in order:

| Route | Order |
|---|---|
| decide | `room_view` (no file lock) → R [append] → A [`dataroom.decide`] → B { `room_view` again for food (no file lock), `decisions()`, head, `edit_field`, `commit` → A, `refresh_data_plan` → A, A } → `room_of` and the overlay (no file lock); the commit and refresh only when something was written |
| request-edit | `room_view` → Q → A → `room_of` |
| settle (`apply`, `room`) | `decisions()`, `room_view` → B { `decisions()`, head, the rows and `seen` checks, `commit` → A, refresh → A, A } |
| settle (`start`) | `decisions()`, `room_view` → B { `decisions()`, head, the rows and `seen` checks, R [append] → A, `decisions()`, `commit` → A, refresh → A, A } |
| send | as today; P6 adds a read of the head at each `plan_publication` call (§3.6) |

- **A decide during settle `start`.** The decide route appends outside B, so its row can land between settle's own append
  and its re-read. Settle then writes nothing more (§3.5), rather than save that person's choice in a version whose actor
  is the clicker; the decide route, once it takes B, finds its row the latest and projects it.

- **A `fed-arm` decide during a food projection or a click.** It appends outside B. A food projection reads the room
  inside B (§3.5 `project_decision`, step 2), so a `fed-arm` row appended before that read is placed: the arm it names
  is skipped. One appended after it comes after the write, as if made a moment later: the arm it names over this
  projection's fasted gets the `fed_arm` item, [Use the room's] (§3.5). A click is refused (409) when a decide of any
  id landed between its route's read and the lock (§3.5 `settle`, step 1).

- **The `seen` check.** A Start edit and a removal take B (`api/brief_api.py:703, 728`), so neither lands between the
  check and the write. A decide landing after the check is projected by its own route once it takes B, in its maker's
  name.

- **No cycle.** `room_view` takes no file lock, and releases each in-process lock before it takes another (§3.5
  `project_decision`, step 2), so reading it inside B adds no pair. The
  pairs taken are B→R, B→A and R→A, and no path takes B while it holds R or A. No path calls
  `draft_brief_from_room` or `confirm_card_in_brief` inside B: both take B themselves (`pm/brief_from_room.py:241, 265`),
  and the probe `probe_lock.py` showed a nested B blocking. There is no in-memory store, contrary to §5.1's "on the in-memory store `editing()` takes no lock": `FileProjectStore` is the only
  `ProjectStore` (`pm/store.py:93`). So a nested B hangs a test; it does not pass it.
- **Cost.** A food decide goes from one audit append to four, each O(A) until P17. It goes from one assembly to three
  (the fresh read, the read inside B, then the answer's rebuild); the applications decide already makes two. That
  departs from §6.1 rule 3's "one assembly per click" (plan line 403): the answer must show the choice, which the read
  before it cannot, and a food projection must read the arms under the new choice (§3.5 `project_decision`); P5's
  stored bytes are where the last two can be shared. The read inside B holds the brief lock one assembly longer, so a
  Start edit or a click on that project waits as long. §6.1's "70 to 83 ms warm" is older than phase 3; the other session
  reports a rebuild of 26 ms (`docs/plans/2026-11-28-agent-architecture.md:417`), which is their number, not one taken
  for P6.

**Crash points of the decide route.** Each repair is a person's click or the next write, never a write on a read or inside
the send.

| Crash | What it leaves | Repair |
|---|---|---|
| Before the append | nothing | the person decides again |
| A torn append | `_rows` skips the cut line (`pm/dataroom/store.py:136-140`). The next append joins it into a line that ends with "}" and fails `json.loads`, so every `decisions()` read raises, P6's inside B included, until the file is repaired. Pre-existing; P6's tests assume whole lines | not P6's |
| After the append, before `dataroom.decide` (or the mirror raises inside it) | the choice in force with no audit row; a 500; no projection. Pre-existing order (`:342-343`) | [Apply] repairs the brief; the missing audit row is §9, point 3 |
| After the audit, before B or inside B before `store.put` | the choice in force; the brief without it | `pending` shows `not_in_brief`; the send is refused; [Apply] |
| Inside B, after code's version, before the person's (departure 13) | the choice in force; the brief head is code's version, holding code's records only: an added scenario's `studies` and arm drafts, or a scenario's `studies`, with no food written; the data plan STALE | `pending` shows `not_in_brief`; the send is refused; [Apply] writes the food on the scenario code's version made or gave its studies, adding none, in one version (exit test 35). For [Use the room's] on a two-value placement that gave a scenario its `studies`, `pending` shows the two-value item (`two_values`, not `not_in_brief`) with a new `seen`, the old `seen` is refused, and a click with the new one writes the food in one version (`test_a_crash_between_codes_version_and_the_persons_leaves_the_two_value_item`, a sub-case of exit test 35) |
| After `store.put`, before `artifact.revise` | a brief version with no audit row. Pre-existing for every commit (`pm/workspace.py:142-147`, locked) | not P6's |
| After the brief commit, before or between the requirements and feasibility commits | the data plan STALE | the next brief write that refreshes it: `PUT /brief` (`api/brief_api.py:715`), the room's draft (`pm/brief_from_room.py:248`), any P6 write |
| After B, before the answer | the work is done; a 500 | a reload shows it |
| A power loss (not a process crash) | `decisions.jsonl` and `audit.jsonl` are only flushed, while versions are fsynced (`pm/store.py:68`) | pre-existing; not P6's |

**Settle `start`.** A crash between its decide and its writes leaves the room's new choice equal to Start's value. That
field agrees unless Start's value is EXTRACTED, RETRIEVED or COMPUTED; then it, like the study's other scenarios, shows
`not_in_brief`, and [Apply] repairs them.

**Deploy.** No brief holds a decision id or `studies` yet.
- A choice made before P6 whose field is DRAFTED or empty shows `not_in_brief`, and that project's send waits for one
  [Apply]. For food, `place` runs the match (§3.5): an arm that takes the pick takes a scenario with no studies on
  route, dose and product, one holding the chosen food first, then an empty food or a draft (§3.3, pass 4); a
  duplicate the room drafted before P6 for such an arm (revision 8.5, today's match keying on food,
  `pm/brief_from_room.py:179-181, 213`; its food DRAFTED by `code:data-room`, citing the decision's evidence or none)
  is a target too; [Apply] writes each and sets its `studies`, adding a scenario only for an arm none matches. Every
  food item the room drafted for those arms then leaves `start_issues`; a route or dose the room or Start drafted still
  waits there for a person's confirm, as today (plan revision 2.9), and so does the food Start drafted on a scenario no
  arm takes, and a named fed arm's (below). Where the field is DRAFTED, today's send is already refused for it (J-02).
- A choice made before P6 whose field holds an EXTRACTED, RETRIEVED or COMPUTED value equal to it shows `not_in_brief`
  too, and the send waits for one [Apply]: P6 confirms such a value (§4), which is a write. Today it does not refuse
  the send.
- A scenario the room drafted before P6 that only a named fed arm fits holds the study's "fasted", citing the study's
  evidence (today's `_arms` reads the study's row first, `pm/room_basis.py:301-302`). P6 never writes it and raises no
  item there, since no arm that takes the pick fits it (§3.5). Where another arm takes the study's row, it is the
  named arm's (§3.3), and the next draft writes "fed" there, unless that arm also has a fed draft from before P6
  (revision 8.5's pair, the pick changed from fed to fasted), which it takes first. Where the named arm is its study's
  only one, the drafter reads it as another study's and adds the arm's fed scenario (§3.3). A "fasted" draft left so
  waits in `start_issues`, and the send on Start, until a person sets or confirms its food on Start or removes the
  scenario in the brief (`web/components/brief/BriefList.tsx:65`). After deploy, a leftover of the study that only a
  named fed arm fits, whatever its product, is likewise never written: an earlier projection of fasted there gets that
  arm's two-value item, [Use the room's] only, and any other value stays (§3.5).
- A choice that differs from a person's Start value shows a `two_values` item; for food, only where pass 4 finds no
  other scenario that fits with the chosen food, an empty one or a draft (a person's fasted and fed scenarios at one
  route and dose give a study decided fed the fed one, and no item). Today that is only advice (`pm/steps.py:167-174`)
  and a MAP warning (`pm/plan.py:706-707`); for food, today it is nothing at all.

The plan intends this (§3, §10.1). Code never writes these at deploy: that would be writing in people's names without
their click.

---

## 6. API contract

All of these are **contract** changes: `docs/api/openapi.json` (`UPDATE_SNAPSHOTS=1 uv run pytest
tests/architecture/test_openapi_contract.py`), then `npm --prefix apps/web run api-types`, then the CHANGELOG. §10.4 (plan
line 684) has P6's PR add itself to §6.7's list (plan line 487) and put "contract" in the P6 row's "Locked" cell; neither
says so today.

- **contract:** `NeedItem.kind` gains `not_in_brief` and `two_values` (`pm/dataroom/model.py:592`; openapi's
  `NeedItem.kind` enum). It also gains the fields `decision`, `path`, `values`, `takes` and `seen`, and a new schema `NeedValue`
  (§2.4). Every room answer carries them in `DataRoomView.needs_you`.
- **contract:** `Requirements.no_checklist` (§2.4).
- **contract:** `POST /api/v1/projects/{project_id}/dataroom/settle`, Writer:

  ```python
  class RoomSettle(BaseModel):
      model_config = ConfigDict(extra="forbid")
      decision: str = Field(min_length=1, max_length=200, description="the room decision the item is about")
      take: Literal["apply", "room", "start"] = Field(description="apply: the room's decision into the brief; room: the "
                                                      "room's value over Start's; start: Start's value as the room's choice")
      path: str = Field(default="", max_length=120, description="the brief field of a two-value item; empty for "
                                                                "not in the brief yet")
      seen: str = Field(pattern=r"^[0-9a-f]{64}$", description="the item's `seen`: what the person was shown")
  ```

  - **Answer.** `Envelope[DataRoomView]` (`ROOM`, `api/dataroom_api.py:82`). When no item of that decision is open on
    `path` (settled, or a double click), 200 and nothing is written.
  - **Errors.** 404 when no projected decision has that id; 409 when the open item does not offer `take` (a food
    [Keep Start's] that §3.5 does not offer) or has another `seen`, or a decide landed between the route's read and
    the lock (it changed since it was shown); 422 for the body;
    503 when the room is off.
  - **Why not under `/decisions`.** The route is not under `{BASE}/decisions/`: the `{decision_id:path}` converter
    (`:331`) would take it, and decision ids hold ":".
  - **Covered.** `owner_guard` covers it like every write route of the room's router (`api/main.py:85-86, 100`). `test_every_dataroom_route_is_typed`
    (`services/api/tests/test_dataroom_api.py:275`) covers it.
  - No step-up: it is an audited click, not a signature (OJ13).
- **Not contract.** `FieldRecord.decision` (`BriefPage.brief` is an untyped object) and the `studies` FieldDef
  (`BriefCatalog`'s schema is unchanged).
- **Web.**
  - `NEED_KIND` (`web/components/dataroom/overview.tsx:180-182`) is exhaustive, so `tsc` asks for both kinds.
  - The list's only action today is Open (`:206-209`). P6 adds [Apply], [Use the room's] and [Keep Start's], which call a
    new `acts.settle(decision, take, path, seen)`; a 409 reloads the list.
  - `decide` and `settle` also mark the brief and the steps stale (§1, P2).

---

## 7. Items settled

| Item (plan line) | How this note settles it |
|---|---|
| Round 9: "a food decision must not overwrite another study's stated food state … draft each scenario with its study ids, match on study plus route, dose and product, never overwrite a food state cited to a document, and add a scenario where the match also serves another study" (538) | §2.2 (`studies`), §3.3 (the dedupe never merges a decided study; the match's four passes), §3.5 (targets follow `studies`, which the match assigns on study plus route, dose and product), §4 (the bold row and the round-9 bullets). "Cited to a document" is read as "its study has no `food:<sid>`" for a scenario that holds studies, and, for a room draft that holds none, as citing anything but the decided study's own evidence (§3.3, §4). A scenario is a decided study's only when its studies are exactly that study, also after a stated study becomes decided (the drafter then drops it from the scenarios it shares), and no person or agent can set `studies`. A scenario with no studies (Start's, A1's, a person's, or one drafted before P6) goes first to the arms of studies whose food a file states; a decided study's arm takes one only when none of those arms fits it, food state included, and its food is not another study's room draft, and a scenario is added only for an arm none matches (§3.3, §3.5) |
| §10.4: `ROOM_TO_BRIEF` does not reverse; "As on Start" records the brief codes, and room ids by a stated rule; the checklist names codes that have no room checklist; `structure_from_brief` reads the recorded codes (681) | §2.3 (the id, the ⊆ rule), §3.4 (`brief_codes`, `_card_part`, `chosen_applications`, `no_checklist`; `structure_from_brief` reads `sent.codes`, `pm/plan.py:427`) |
| §10.4: [Apply]'s signer, a decision with no matching scenario, the data plan after the save (683) | §3.5 and §4: [Apply] writes as the clicker, naming the decider in the note and the version's reason (the `artifact.revise` row carries the actor and the reason). A decision with no scenario of its study takes, by the match, a scenario with no studies on route, dose and product that no file-stated arm fits, one holding the chosen food first, then an empty food or a draft, and adds one only for an arm none matches whose route is empty or oral (§3.3, §3.5). The match is on study plus route, dose and product, superseding round 8's "keys the decision does not set". `refresh_data_plan` runs after every save |
| §10.4: P6's Needs you kinds and click route, marked contract and added to §6.7's list (684) | §6. P6's PR edits §6.7 and its row |
| R3: overwrites only its own earlier projection; written at the decision from the live decision (730) | §3.5 (`picks` from the rows inside B; never `room_basis`), §4 |
| 2.3: the repair comes on the next write, in memory on read for P6's decisions; crash tests in P6 (747) | §3.5 `pending` (pure), §3.7 (the overlay), §5 (the crash table); exit test 7 |
| 2.4: `writable()` unchanged; P6 writes through `edit_field` and overwrites only its own decision id; `_Drafter` skips decision-id fields; a send after an applications decision returns 200 (748) | §3.3 (the skip in `put`, while the decision is in the basis, and the match), §4; exit test 5. "Overwrites only its own decision id" applies to a person's Start value; an empty field or a draft is also written, as the P6 row says |
| 2.26: agreement marks (770) | §1 (files table); `publish.py` and `ag/proposal_intake.py` added |
| 3.2: a person's room decision that differs from a person's Start value raises one two-value item; "Keep Start's" records "As on Start" with Start's codes (784) | §2.3, §3.5 `settle` (always `as-on-start:<codes>`, never a card option with the same codes; the click carries its item's `seen`, so it records only what the person was shown), §4; exit tests 17 and 32 |
| 3.5: no writes inside the send; a crash repair is a person's click (787) | §3.6 (writes nothing), §5 |
| 3.6: a person's NOT_APPLICABLE counts; "None of these" projects APP-01; P6 writes no NOT_APPLICABLE (788) | §3.5 `start_codes`, §4 (N/A equals "None of these"); exit test 6 |
| 3.17: decide and request-edit read a fresh `room_view`; the entered route is unchanged (799) | §3.7 |
| 3.18: a `food:<study>` decision projected with its decision id into the matched scenario; a person's differing value raises the two-value item (800) | §3.5, §4 (every matched scenario of the study's arms that take its food; an arm a person named in `fed-arm:<sid>` keeps its own, §3.3); exit test 33 |
| Round 3: §7 and §8 name the request-edit route for P6 (807) | §1, §3.7 |
| 5.3: P6 passes its own quotes; `edit_field` gets an explicit replace (812) | §3.1 |
| 6.1: the explicit clear moved into P6; a test for the applications decision, which has no chips (816) | §3.1; exit test 10 |
| 8.5: a food decision for the option not suggested added a second scenario and left the first one's draft blocking the send (833) | §3.5 (targets by study, not food; a duplicate the room drafted before P6 is a target too, never a scenario whose food a person, A1 or Start set), §3.3 (for a decided study the drafter's match takes food as a preference, not a key: it takes a scenario with no studies, the chosen food first, instead of adding one, keeps the study's scenario after a Start edit, and skips decision-id fields); exit tests 9, 12, 27, 28, 30 and 31 |
| 8.6 and round 9: the note checked against the code before code (834, 836) | This note; the adversarial check follows it |
| §10.1: crash tests (P6, P7) (615) | §5; exit tests 7 and 15 |
| §10.1: set on Start and in the room differently (617) | §4; exit test 4. The MAP's code comparison is P8's: it reads `start_codes` and `recorded_codes` |
| §10.1: the J-02 fix changes what the send signs; nothing signed is rewritten (623) | §2.3: no new basis key; an as-on-start id inside format 2's fields; owner review |
| §10.3: J-02 (662) | §1 |
| §5.2: the send refused while a two-value item or a decision not in the brief is open (344) | §3.6 |
| §5.2: `_Drafter` skips decision-id fields (346) | §3.3 |
| §5.1: `citations=None` keeps, `()` clears (326) | §3.1 |
| The §3 and P6 rows' "the arm's scenario found on the keys the decision does not set (route, dose and product)" (155, 554) | Superseded by round 9. A study-level decision covers every scenario of its study, save a named fed arm's and one only that arm fits (§3.5) |

**Where this note departs from the plan**, with the section that settles each:
1. A food decision covers every scenario whose `studies` are exactly its study, save departure 10's, and revision 8.5's
   duplicate the room drafted before P6 from that study's decision (§3.5), not "the arm's scenario"; a scenario stays
   the study's after a Start edit of its route, dose or product: the decision is the study's (§3.3, §3.5). A study that
   becomes decided is dropped from the scenarios it shares with another study, so `studies` can shrink (§3.3).
2. "A food state cited to a document" is read as "its study has no `food:<sid>`", and, for a room draft with no
   studies, as citing anything but the decided study's own evidence (§3.3, §4).
3. Round 8's "keys the decision does not set" gives way to round 9's study plus route, dose and product (§3.3, §3.5).
   The food state orders the candidates, in rounds over a decided study's arms (§9, point 5).
4. Beyond "empty, a draft, or the same decision id", P6 confirms an EXTRACTED, RETRIEVED or COMPUTED value equal to the
   choice (quotes kept), with no decision id and, for food, no `studies`, so it then reads as a Start value a person kept;
   and it raises the two-value item for one that differs, now or after a later choice, as for a person's value: a
   document's value is not a draft, and writing over it would drop its quote (§4).
5. On a scenario whose route is set and not oral, a food decision writes only over a draft or its own projection and
   raises no two-value item: the send gives that arm no food (§3.5).
6. A food [Keep Start's] is offered only for fed or fasted, only when the study's other scenarios would agree, and for
   fasted only in a study with no `meal:<sid>` decision, where no arm can be named; a NOT_APPLICABLE on Start gets [Use
   the room's] only (§3.5, §4).
7. `_Drafter` skips a decision-id field only while the decision is in the basis; a projection whose decision went away
   is kept and named in Start's kept notice, with no two-value item (§3.3, §4; §9, point 4).
8. The decide route assembles the room twice, not once (§6.1 rule 3), and three times for a food decision: the answer
   must show the choice, and a food projection reads the arms under the new choice, inside the brief lock (§3.5, §5).
9. P6 edits `pm/dataroom/publish.py`, which §7 lists for P8 only, and `ag/proposal_intake.py`, which it does not list;
   both are marked Agree (§1).
10. A food decision that is not fed skips an arm a person named in `fed-arm:<sid>` under it, which `arms_of` now reads
    fed, as the send does: it writes neither the scenario the match gives that arm nor one only that arm fits, in the
    room the write is placed on, which a decide reads inside the brief lock and a click's route reads before the
    lock's refusal check (§5). P6 writes there only through [Use the room's], when its own earlier projection
    contradicts the arm, and records that click as `fed-arm:<sid>`'s (§3.3 to §3.5; §9, point 1).
11. Made during the build: a scenario the projection adds for an arm the brief has none for also carries that arm's
    route, dose, product and population, DRAFTED by `code:data-room` with the arm's citations (`Placement.draft`), as
    the room's drafter drafts them; its food stays the person's and its studies are code's. With only its studies and
    its food, the next draft matched the added scenario to another arm of the study, whose route, dose and product
    agree with empty fields, so the brief depended on whether the card was drafted before or after the choice (exit
    test 31). §3.5's "the added scenario holds only `studies` and the decided `food_state`" gives way to this (§3.5).
    Since the owner's decisions on P6's PR (§10, point 1), these records by code are saved in a version of code's own,
    ahead of the person's (departure 13).
12. Made during the build: a click on an item whose `path` names a group item that no longer exists in the brief (its
    scenario removed, and nothing moved onto its index) is refused with 409, "changed since it was shown: look again",
    and nothing is written. §6's 200 stays for "settled, or a double click", which a removal is neither (§3.5
    `settle`, step 1; §6, Answer); a path that is no brief field is refused too (departure 14).
13. The owner, deciding P6's PR (§10, point 1, 2026-12-04): each brief version P6 writes (the decide's projection and
    the three clicks) has one writer. Code's records (a scenario's `studies`, and an added scenario's arm drafts,
    departure 11) are saved first, as a version of their own
    by `code:data-room` with the reason "drafted by code for the Data room, ahead of <person>'s version: <paths>", then
    the person's version, inside the same brief lock; the data plan is derived once, after the person's, in their name.
    `write` returns `Written` (`pm/room_decisions.py:297-325`): code's brief, the person's brief on top of it, and the
    paths each wrote. Code's part of every placement runs first, in order (an add at the group's length at that moment,
    its `studies` and drafts there; a `set_studies` placement's `studies` when it is written with the decision id), then
    each person's part on the paths code's part resolved. `_save` (`:476-484`) commits code's version when code wrote
    anything, then the person's, then `refresh_data_plan`. A write with no records by code (the applications; a scenario
    that already holds its studies) still makes one version. §3.5 (`write`, its return and its add and `set_studies`
    steps; `project_decision` step 6; `settle` step 3), §4's audit rows (an `artifact.revise` by `code:data-room` comes
    first where code wrote) and §5's routes table (code's `commit` → A, then the person's, inside B) give way to this. A
    crash between the two versions is a row of §5's crash table (exit test 35).

    **Known gap, closed** (the final review, 2026-12-04; the owner's decision on PR #216, 2026-12-04): the room's
    drafter was not one of P6's writes, and this departure did not change it. `draft_brief_from_room` saved its records,
    written by `code:data-room`, in a version whose actor was the person who asked: "Fill from Data room"
    (`api/brief_api.py`) and the room's redraft when a person confirms the question card or sends the room
    (`_draft_brief`, `api/dataroom_api.py`). The owner decided PR #216's point 1: the drafter's versions are saved as
    code too, and a person's own edits stay in their name. Built per `docs/plans/2026-12-04-drafter-versions-by-code.md`
    (CHANGELOG, "the Data room's drafter saves its brief versions as code"), with three rulings the owner approved:
    - the ICH M15 ratings the rule drafts on the room's drafts get a version of their own by `code:m15-draft-rule`, so
      each version has one writer; each version is saved only when its writer drafted something, inside the brief lock;
    - the data plan is derived once, after both, in the asker's name, as today and as in P6's writes;
    - A1's extraction (`api/brief_api.py:257-265`, one version by A1's run or "system" holding A1's, code's and the
      rule's records) is out of scope and stays a known gap (open, for the owner).
    The reason of each version names who asked. Exit tests 38 and 39.
14. The owner, deciding P6's PR (§10, point 2, 2026-12-04): a click on an item no longer open answers by the value it
    asked for. **contract:** `RoomSettle.value` (required, at most 2000 characters, `api/dataroom_api.py:386-387`) is
    the value the click asks for, in the words its item showed: the room's side for `apply` and `room`, Start's side
    for `start`. `settle` takes it as `value`, and the web's `acts.settle(decision, take, path, seen, value)` sends its
    button's side from `NeedItem.values`. Inside the brief lock (`pm/room_decisions.py:558-612`):
    - an open item is refused with 409, "changed since it was shown: look again", when its `seen` or the rows differ
      (as before); then with "<take> is not offered for this item" when it does not offer the click (as before); then
      with "changed since it was shown: look again" when `value` is not its value for that click;
    - with no brief, 409 (it was 200): nothing can have been shown, so nothing was settled to the click's value;
    - an item no longer open writes nothing, and answers 200 only when it was settled to `value` (`_settled_to`,
      `:497-518`). On a field: the path is a brief field, not removed (departure 12), no placement of the decision is
      open there, and the field's shown words (`_start_value`) are `value`. A closed [Keep Start's] answers 200 only
      when the field shows Start's value and the room's choice in force agrees with it there (a pick in force places
      `in_brief` on the field; the final review): a field that still shows Start's value after a Start edit set its
      scenario intravenous, or after the room's choice dropped out of force, was not settled to it. [Use the room's]
      needs no such pick: a named fed arm's leaves no placement on its scenario, and its double click still answers
      200. [Apply]'s item (empty `path`): no placement of the decision is open, and a pick in force shows `value`
      (`_room_value`). Otherwise 409, "changed since it was shown: look again", also for a path that is no brief field
      (it was 200).

    The comparison is exact on the words Needs you shows: the applications' labels joined by ", ", "fed" or "fasted",
    and "not applicable". A value written in another form answers 409, and the person looks again. A double click, or a
    second person's click for the value the first settled, still answers 200 and writes nothing more. Unchanged: a
    [Keep Start's] whose own decide is followed by another decide before its re-read answers 200 and writes nothing
    more (its row is recorded; §3.5 `settle`, step 2). **Known limit** (the final review): a second [Apply] answers
    409, where it was 200, while another two-value item of the decision is open; the click names no fields, so that
    item cannot be told from a field changed after the [Apply] was shown (exit test 36). §3.5 `settle` step 1's "Not
    open: 200", §3.7's settle bullet and §6 (`RoomSettle`, its Answer and Errors, and `acts.settle`'s arguments) give
    way to this. So does §5's "A click is refused (409) when a decide of any id landed between its route's read and the
    lock", once that decide has closed the clicked item: the value then decides. That settles the contradiction PR #215
    put to the owner (its point 2: §3.5 `settle` step 1 against §5). Exit tests 36 and 37 test the rule. Exit test 25
    now sends `value`, and answers 422 without it and 409 for its click with no brief; departure 12's test
    (`test_a_click_on_a_removed_scenarios_item_is_refused`) refuses a malformed path with 409.

Lines cited in departures 13 and 14, and in §10, are at `f04ae1ed` (the follow-up's code after its final review), not
at the base.

---

## 8. Exit tests

Every test runs on `FileProjectStore(tmp_path)`. The synthetic delivery (`pm/dataroom/synthetic.py`) states EX-01's food
(`:308`), so the food tests use either of two rooms:
- it with that `study.fasting` fact left out of the seeded extraction, which raises `food:EX-01`, suggested fasted;
- a `DataRoomView` built by hand, for two studies.

Where a test says "Start's draft", the brief first holds what `read_for_start` drafts from a proposal (`code:start-reading`,
`pm/start_drafts.py:224-252`): scenarios with no `studies`.

Sends use the step-up as `services/api/tests/test_dataroom_api.py:162` sets it up, and take every other waiting decision as
suggested. Tags: `T-41`, `T-47`, and `T-50` for the plan.

New files: `packages/project-model/tests/test_room_decisions.py` (pm) and `services/api/tests/test_room_decisions_api.py`
(api).

| # | The plan's exit test (P6 row, line 554) | Test | File |
|---|---|---|---|
| 1 | The j02 probe as a test: Start's count does not grow after a room decision | `test_start_count_does_not_grow_after_a_room_decision` (Start's draft first; the card confirmed and drafted; the applications, then food) | api |
| 2 | The applications decision changed twice, once after a send, and the brief follows both times | `test_the_applications_decision_changed_twice_once_after_a_send_reaches_the_brief_both_times` | api |
| 3 | A fed or fasted decision reaches the scenario's food state as that person's, not as a draft | `test_a_food_decision_reaches_the_scenario_as_that_persons_value` | api |
| 4 | A value set on Start is kept, the two-value item shows both, and the send is refused until one click settles it | `test_a_start_value_is_kept_and_the_two_value_item_refuses_the_send_until_one_click`, parametrised over the applications and food and over `room` and `start`; also a scenario a person added on Start (no studies, the match takes it), a food NOT_APPLICABLE on Start (`room` only; `start` gives 409), a food [Keep Start's] while another scenario of the study holds another person's value (409), and an EXTRACTED Start value ([Keep Start's] confirms the field, its quote kept and no decision id; a later different choice raises the two-value item again, the quote still kept) | api |
| 5 | A send after an applications decision returns 200 and the brief's applications stay confirmed | `test_a_send_after_an_applications_decision_returns_200_and_the_applications_stay_confirmed` (also after the post-send draft, `:460`) | api |
| 6 | "None of these" sends with APP-01 on the brief, and so does a project marked not applicable on Start | `test_none_of_these_sends_with_app_01_and_so_does_not_applicable_on_start` | api |
| 7 | A crash between the append and the projection shows [Apply] and refuses the send until it is clicked | `test_a_crash_after_the_append_shows_apply_and_refuses_the_send_until_clicked` (`save_brief` patched to raise once) | api |
| 8 | A food decision's projected field cites the decision's evidence, not the draft's quote | `test_a_food_decision_cites_its_evidence_not_the_drafts_quote` (on Start's draft, with `code:start-reading`'s proposal quote) | pm |
| 9 | Over a scenario drafted with the suggestion, the other option leaves one scenario per arm, no food item in `start_issues`, and a send that returns 200 | `test_the_other_option_over_the_suggestions_draft_leaves_one_scenario_per_arm_and_sends`, parametrised over the room's draft and Start's draft with the card not yet drafted (no `studies`; the proposal names fasted, as the room suggests); in each, one scenario per arm, no food item in `start_issues`, and 200 (the drafted route and dose confirmed first: they are document-stated, `pm/steps.py:92-95`) | api |
| 10 | An applications decision over a drafted `qoi.applications` leaves the field with no citations | `test_an_applications_decision_over_a_draft_leaves_no_citations` (a card whose quotes resolve to files: the synthetic card has none, `pm/dataroom/synthetic.py:214`) | pm |

Tests this note adds:

| # | Test | File |
|---|---|---|
| 11 | `test_a_food_decision_never_writes_another_studys_stated_food` (round 9: A fasted by a file, B undecided, the same arm values; fed for B; also over one scenario drafted before P6 with no studies: A's arm takes it and B gets its own; and over two: a proposal draft a person changed to A's dose, which A takes, and A's own draft from before P6 with A's quote, which B's arm also fits but may not take: A's "fasted" stays, and B gets its own; and A's draft from before P6 whose dose a person changed on Start to B's dose, so only B's arm fits it: A's "fasted" and quote stay, and B gets its own; and A and C stated fasted with the same arm values, drafted into one scenario holding both, then C's statement removed and C decided fed, in either study order: A's draft keeps its food and holds only A after the next draft, and its quote when A came first (§9, point 6), C gets its own scenario, and the decision reaches the brief or shows [Apply]; and both statements removed, A and C decided differently: each gets its own scenario, no P6 item stays open after [Apply], and the shared draft waits for a person on Start) | pm |
| 12 | `test_the_post_send_draft_adds_no_scenario_after_a_food_decision_changed` (snapshot then decide, then `brief:from-dataroom`) | api |
| 13 | `test_edit_field_citations_none_keeps_empty_clears_and_confirm_takes_them` | `packages/project-model/tests/test_brief.py` |
| 14 | `test_a_brief_saved_before_p6_keeps_its_bytes` (sha256 unchanged on save) | `test_brief.py` |
| 15 | `test_apply_twice_writes_one_version` | api |
| 16 | `test_two_decides_at_once_leave_the_latest_in_the_brief` (two threads: the later row is in the brief; and a decide landing between a [Keep Start's] and its re-read: settle writes nothing after its decide, and the decide's own route places the later row in its maker's name as §4 says, so the clicked field keeps Start's value, with a two-value item when the later choice differs, and, for food, the study's other scenarios take it; and `fed-arm:EX-01` = B decided as a fasted food decide runs: landing between its append and its brief lock (`Workspace.editing` patched to decide it first), B's scenario is not written; landing after its read inside the lock (`room_view` patched to decide it after reading), B's scenario is written fasted and shows the `fed_arm` item, [Use the room's] only) | api |
| 17 | `test_keep_starts_applications_records_as_on_start_and_the_checklist_follows` (Start's APP-03 against a card that reads the victim side only records `as-on-start:APP-03`, and the checklist asks both DDI sides; APP-10 gives geriatrics and ethnicity; APP-12 gives `food_effect`; APP-05 gives `no_checklist`) | `packages/project-model/tests/test_dataroom_requirements.py` |
| 18 | `test_structure_reads_the_codes_recorded_as_on_start` (no `room-applications` warning) | `packages/project-model/tests/test_plan.py` |
| 19 | `test_a_decide_on_a_file_store_finishes_within_a_timeout` (a thread joined with `timeout=30`, as `packages/project-model/tests/test_dataroom.py:377` joins one with 120) | api |
| 20 | `test_decide_and_request_edit_read_the_room_fresh` (`_stamp` patched to a constant: a decision or request added after the cached view is still found) | api |
| 21 | `test_a_start_edit_drops_the_decision_id_and_a_confirm_keeps_it` | pm |
| 22 | `test_a_food_decision_on_an_intravenous_scenario_settles_its_draft_and_adds_nothing` (the other option over its draft: EDITED, no scenario added, no food item in `start_issues`; a person's other value there raises no item) | pm |
| 23 | `test_the_two_value_item_names_both_people` (printed names through `_named`, also when only Start's person is in the people list) | api |
| 24 | `test_a_person_cannot_set_a_scenarios_studies` (422 through `PUT /brief`) | `services/api/tests/test_brief_api.py` |
| 25 | `test_settle_is_typed_and_guarded` (in `test_every_dataroom_route_is_typed`) | `services/api/tests/test_dataroom_api.py` |
| 26 | `test_a1_cannot_record_a_scenarios_studies_and_its_prompt_is_unchanged` (`propose_field` on `scenarios[0].studies` rejected; `SYSTEM_PROMPT` names no `studies`) | `services/agents/tests/test_proposal_intake.py` |
| 27 | `test_a_choice_made_before_p6_shows_apply_and_one_click_sends` (a brief drafted before P6, its scenarios with no studies, the other option chosen: one [Apply] writes the room's scenario and adds none; again over revision 8.5's duplicate, two scenarios for the one arm, fasted and fed: one [Apply] writes both and leaves no food item in `start_issues`; with the route and dose confirmed the send returns 200) | api |
| 28 | `test_a_start_edit_of_the_dose_keeps_the_scenario_a_target` (the room's draft first, then the dose edited on Start, then a decision and another: one scenario per arm follows both, and the send returns 200; then the post-send draft and a `brief:from-dataroom` add no scenario, and the latter lists the person's dose in `kept`) | api |
| 29 | `test_a_projection_whose_decision_went_away_is_kept_and_reported` (a food decision, then a file stating the other food: the drafter keeps the field and names it in `kept`; no item) | pm |
| 30 | `test_a_persons_own_scenario_is_never_taken_as_a_duplicate` (the room's draft first, so B's scenario holds `[B]`; B decided fasted; a person adds an oral scenario at B's dose, fed, for a food-effect prediction: no item, that scenario unchanged and without `studies`, and the send returns 200; the same for food A1 recorded) | api |
| 31 | `test_a_decided_study_takes_the_scenario_of_its_food` (S0 fasted and S1 fed at one route, dose and product, typed on Start or recorded by A1, with no `studies`; B decided fed, by a choice and by taking a fed suggestion; in a brief from before P6, with the card confirmed and drafted before the choice, and after it: no item, S1 is B's, S0 unchanged and without `studies`, and the send returns 200; B then changed to fasted takes S0, again with no item, for both pairs; for A1's, S1 keeps fed and its quote) | api |
| 32 | `test_a_click_on_an_item_changed_since_it_was_shown_is_refused` (between the display and the click: an earlier scenario removed through `brief/items:remove`, a Start edit of the field, and a newer applications choice by another person; each gives 409 and writes no brief version and no decisions row; a click with the new `seen` then settles it; and, with `seen` unchanged, a decide landing between the route's read and the lock (`room_view` patched to decide after reading: the clicked decision by another person, and `fed-arm:EX-01` = B under a food [Apply]): 409, nothing written, and the next click reads it) | api |
| 33 | `test_a_fed_arm_keeps_its_own_food` (a study with no food stated and a meal at or before the dose; `food:` chosen fasted and `fed-arm:` = B. With A and B on one product, route and dose: A's scenario is projected fasted, B's keeps the room's fed draft and is no target and no item, and `plan_publication` sends B fed. With A and B at two doses and B's scenario holding the room's fed draft: the choice toggled fed, fasted, fed, each by `room.decide` and `project_decision` given the view read before the append, as the route gives it; after each, no P6 item is open (no [Apply]), A's scenario holds the choice, and B's never holds "fasted" in the decider's name. A person's fed on A's scenario against the fasted choice: [Keep Start's] is offered and leaves no item; a person's fasted there against the fed choice: not offered (409). B's scenario projected fasted before B was named, alone and with a second scenario at B's values so projected: a two-value item on each, [Use the room's] only, which writes fed with no decision id, its note and the version's reason naming `fed-arm:EX-01` ("Treatment B was dosed fed", its maker and time), not `food:EX-01`; the send is refused until then, and a double click on it is done and writes nothing more (departure 14). In a brief drafted before P6, B's scenario ("fasted", citing the meal chip, no `studies`) is B's arm's, not another study's: [Apply] writes A's only, and the next draft writes "fed" there and adds no scenario. Over the four drafts the room made before P6 while the choice went fed, then fasted with B named (A fed, B fed, A fasted, B fasted, each citing the meal chip, no `studies`), with A and B on two products and again on one product at two doses: [Apply] writes A's two only and never B's "fasted"; the next draft gives B its fed draft, not A's other scenario; no P6 item stays open, and B's "fasted" draft waits in `start_issues`. In a study whose only arm is named, with its "fasted" draft from before P6: no P6 item, the drafter and `place` both read that draft as another study's, the next draft adds the arm's fed scenario, and the "fasted" draft stays in `start_issues`) | pm |
| 34 | `test_each_brief_version_has_one_writer` (departure 13: each brief version after the write is by the one writer of every record it changed. B's scenario added by a food decide: code's version, its reason naming `scenarios[2].studies` and the arm drafts, then the decider's, and the data plan derived once, from the decider's version; two adds in one write: code's version holds both added scenarios with their studies and drafts, and the person's writes each food at the index its add got; [Apply] on a choice made before P6, over a scenario with no studies that pass 4 gives the arm: code's version writes only its `studies`, then the clicker's its food; [Use the room's] on a two-value `set_studies` placement (Start's fed, typed with no studies, against the room's fasted chosen before P6): code's version writes only its `studies`, then the clicker's the room's food; the applications decide: one version, by the decider) | pm |
| 35 | `test_a_crash_between_codes_version_and_the_persons_shows_apply` (departure 13: a food decide through the route that adds a scenario, `save_brief` patched to raise on its second call: 500; the head is code's version, whose added scenario holds its `studies` and arm drafts and no food; Needs you shows `brief:food:EX-01`, `not_in_brief`, [Apply] only, and the send's `blocked` names it; one [Apply] writes the food there, EDITED, as the clicker, with the decision id, adds no scenario, makes one version, the clicker's, and leaves no item; `test_a_crash_between_codes_version_and_the_persons_leaves_the_two_value_item`, over a `set_studies` two-value placement (Start's scenario typed with no `studies`, the room's other value chosen before P6), `save_brief` patched to raise on its second call, [Use the room's] clicked: the click raises; the head is code's version, with the scenario's `studies` set and the food still Start's; `pending` shows the two-value item on that path (`two_values`, not `not_in_brief`) with another `seen`; the old `seen` is refused; a click with the new `seen` and the room's value writes the food in one version, the clicker's, and leaves no item) | api, pm |
| 36 | `test_a_click_on_an_item_someone_else_settled_answers_by_the_value` (departure 14: two people's clicks on the same shown applications two-value item, each pair on a fresh project. [Use the room's] twice, or [Keep Start's] twice: the second is done and writes nothing, no second brief version and no decisions row; different takes: the second is refused, "changed since it was shown: look again", and writes nothing) and `test_a_click_answers_by_the_value_it_asked_for` (an open item clicked for the other side's value, and a path that is no brief field: refused; [Use the room's] after a third person set the field on Start to the room's value: done, nothing written; [Apply] by two people on a choice with no projection: the second is done, and refused when a third person's other choice was projected or another Start value set in between; a second [Apply] while a two-value item of the same decision was open before the [Apply] was shown: refused (a known gap), no version and no row from the second; a closed two-value item whose field shows the value asked for while [Apply] would confirm A1's equal EXTRACTED value: refused; [Keep Start's] on a food item closed by a third person's Start edit that set its scenario intravenous, and on the applications item after the card stopped offering the room's choice: refused, nothing written; Start's "not applicable" kept by u2, then u1's [Keep Start's]: done, and, on a fresh project, u1's [Use the room's]: refused, nothing written; a click with no brief: refused, nothing written) | pm |
| 37 | `test_settle_answers_a_closed_item_by_the_value_it_asked_for` (departure 14: two people shown the same food two-value item a third person's decide raised, through the route. The first click's version is the clicker's, and so is the row its [Keep Start's] records. The same take twice: 200 then 200, one brief version; different takes: 200 then 409 "changed since it was shown: look again", nothing written by the second) | api |
| 38 | `test_the_drafters_versions_have_code_as_their_writer` (departure 13: a fill that drafts room records and ratings makes two versions, the room's by `code:data-room` and the rule's by `code:m15-draft-rule`, each with the asker named in its reason), `test_a_fill_that_drafts_only_ratings_makes_only_the_rules_version` (the room's drafts already stand: one version, the rule's) and `test_a_crash_between_the_drafters_versions_is_mended_by_the_next_fill` (the second save raises: the room's version is the head, no rating and no new data plan; the next fill drafts the ratings alone) | pm |
| 39 | `test_confirming_the_card_saves_codes_versions_then_the_persons` (departure 13: the question card confirmed in the room: code's versions first, then the person's version confirming the question on Start) | api |

Gates: `make test`, `make lint`, `npm --prefix apps/web run typecheck` and `build`, and the OpenAPI snapshot.

---

## 9. The owner's decisions (decided 2026-12-03)

Each point went to the owner with the note's recommendation, and the owner chose each as recommended, point 5 with
pass 3's rule. The sections above follow these choices.

1. **Which decisions P6 projects.** Recommended: `applications` and `food:<study>`, the P6 row's example and its exit
   tests (the row says "each scenario field a decision sets"). `arm-product:` and `treatment-product:`
   (`pm/dataroom/assemble.py:587, 710`) set the product, which `start_issues` never asks about; `dose-arms:` (`:1191`)
   changes arms, not a value. `fed-arm:<sid>` (`:768-781`) is not projected: P6 reads the named arm's own fed row first
   (`arms_of`, §3.4), as the send does (`pm/dataroom/publish.py:734-735`; the probe `arms_probe.py` showed today's
   brief reading fasted where the send sends fed), gives `food:<sid>` only the arms that take the study's row, and
   leaves the named arm's fed a draft for a person on Start, save P6's own earlier projection there (§3.5). The
   alternative, `arms_of` unchanged and nothing projected for such a study, kept J-02 there. Projecting `fed-arm` itself
   is a follow-up.
   Decided (the owner, 2026-12-03): as recommended.
2. **Before the card is confirmed.** Recommended: project at every decision, though today the applications reach the
   brief only once the card is confirmed (`pm/brief_from_room.py:191-192`; `_draft_brief` swallows the refusal,
   `api/dataroom_api.py:320`): the choice is a person's word, and the send waits for the card anyway
   (`pm/dataroom/publish.py:610-611`). The alternative waited for the confirm and showed [Apply] after it.
   Decided (the owner, 2026-12-03): as recommended.
3. **A decision with no audit row** (`pm/dataroom/store.py:342-343`, pre-existing). A crash, or the mirror refusing,
   after the append leaves a choice in force with no audit row; writing the audit row first leaves at worst an audited
   attempt with no choice. It is not J-02. Recommended: its own PR, or in P6 if the owner prefers.
   Decided (the owner, 2026-12-03): as recommended, its own PR.
4. **A food projection whose decision went away** once a file states the study's food
   (`pm/dataroom/assemble.py:1267-1270`), while the send takes the file's (`pm/dataroom/publish.py:733-735`).
   Recommended: kept with its decision id and named in Start's kept notice, as a person's value against a document is
   today (§3.3, §4), not a new kind of two-value item against the file; a check of the brief's scenarios against the
   sent arms, for every person's value, is a step of its own.
   Decided (the owner, 2026-12-03): as recommended.
5. **Which scenario with no studies a decided study takes**, where the plan matches on route, dose and product (line
   155) without saying which of several. Recommended: the candidates ordered by food, in rounds over the decided
   studies' arms (the chosen food, then an empty food or a draft, then a person's or a document's other value), with
   `studies` on one whose food a person or a document set only when P6 writes it with the decision id (§3.3, exit test
   31); among the study's own scenarios (pass 3), each round preferring a product that agrees. Keying on food, as
   today, adds a scenario beside a person's one of the other food, which line 155 rules out.
   Decided (the owner, 2026-12-03): as recommended, and the pass-3 rule that a decided study's arm does not take a
   scenario another item of the study fits.
6. **A draft whose citations alone differ.** `put` returns on an unchanged room draft without replacing its citations
   (`pm/brief_from_room.py:167-168`), and a twin keeps the first arm's (§3.3), so a shared draft can keep the quote of
   a study whose statement left (exit test 11). Recommended: P6 keeps `put`'s rule; writing such drafts again, a
   version by code at every chip change for every room draft, is its own change, and test 11 checks the quote only
   where it holds.
   Decided (the owner, 2026-12-03): as recommended.

---

## 10. The owner's decisions on P6's PR (decided 2026-12-04)

PR #215 (P6's code, merged on 2026-12-04 as `9462ca60`) put five points to the owner, who decided them the same day.
The follow-up plan `docs/plans/2026-12-04-p6-owner-decisions.md` builds points 1 and 2; the sections above follow these
choices.

1. **Departure 11's version with two writers.** PR #215 saved code's records (an added scenario's arm drafts, and a
   scenario's `studies`) in the person's version, so that version held records by `code:data-room` under the person's
   name. The alternative it offered was a separate `code:data-room` version just before the person's, inside the same
   lock.
   Decided (the owner, 2026-12-04): split it. Save a separate `code:data-room` brief version first, then the person's
   version, both inside the same lock. Each brief version should have one writer. Built as departure 13, for P6's
   writes. The room's drafter, which still saved code's drafts in the asking person's version, was decided on PR #216
   (below) and is built too (departure 13).
2. **The settle race.** The note contradicted itself: §3.5 `settle` step 1 answered 200 for a click whose item is no
   longer open, while §5 refused (409) a click when a decide landed between its route's read and the lock. PR #215 was
   built as step 1: when another person's decide settled the item first, the click got 200 and wrote nothing.
   Decided (the owner, 2026-12-04): a click on an item someone else already settled gets 200 only if it was settled to
   the same value the click asked for. If it was settled to a different value, 409 "changed since it was shown: look
   again". Built as departure 14, with `RoomSettle.value` (contract). Its limit: a second [Apply] beside an open
   two-value item answers 409 (departure 14). Kept as built on PR #216 (the subsection below).
3. **"As on Start" with shared codes (science).** By §2.3's stated rule, a room application is in force when every
   brief code it maps to is recorded (`chosen_applications`, `pm/dataroom/checklist.py:221-232`). So Start's APP-03 puts
   both `ddi_victim` and `ddi_perpetrator` in force, and APP-10 both `special_populations.geriatrics` and
   `special_populations.ethnicity` (`ROOM_TO_BRIEF`, `pm/room_basis.py:49-50, 57-58`): the checklist asks for more data,
   never less. The alternative was to have a shared code ask which application.
   Decided (the owner, 2026-12-04): kept as built; no ruleset or requirement mapping changes; added to the open
   questions for the scientific owner (`docs/SME_SIGNOFF.md` §2, "Room applications from Start's codes").
4. **The drafter reading the sent snapshot after a send.** After a send the room's drafter reads the sent snapshot
   (`pm/room_basis.py:212-213`), and it skips a decision-id field only while the decision is in that basis (departure
   7). So a food choice made after a send shows in Start's kept notice if Fill from Data room runs before the next send.
   Decided (the owner, 2026-12-04): kept as built.
5. **A choice the room no longer offers.** The drafter still skips the field while the decision exists (§3.3). The
   decision waits in Needs you, and its next choice overwrites its own projection (§4). This is the note's literal rule.
   Decided (the owner, 2026-12-04): kept as built.

---

### The owner's decisions on PR #216 (2026-12-04)

PR #216 (the follow-up to PR #215, merged 2026-12-04) put three open points to the owner, who decided them the same day.

1. **The drafter's versions.** "Fill from Data room" and the room's redraft save code's records in a version by
   `code:data-room`, with a reason naming who asked; a person's own edits stay in their name. Built (departure 13, plan
   `docs/plans/2026-12-04-drafter-versions-by-code.md`). A1's extraction stays a known gap.
2. **A second [Apply] beside an open two-value item.** Kept as built: it answers 409 (departure 14). No contract change.
3. **"As on Start" with shared codes.** Kept as built until the scientific owner answers; the owner will ask them
   (`docs/SME_SIGNOFF.md` §2).
