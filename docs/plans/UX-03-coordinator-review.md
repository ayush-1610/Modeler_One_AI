# UX-03 removal list: Data room coordinator's review (2026-12-10)

Advice to the owner, who approves UX-03 row by row. Reviewed on main 2e437790 against docs/tasks/T18-parity-v2.md,
the Decisions and Parked sections of docs/plans/TRACKER.md, and the code. No locked file is touched by any row (no web
or room code is in locked-files.json); the DR-62 merge must leave `pbpk_domain/requirements/*.yaml` (locked) unchanged.

## §0 G1–G3: confirmed. Allocation: one task, first, before any Start code is deleted
- **G1, S7b "Fill from the Data room":** the only caller is `StartScreen.tsx:85,123-129`; the note is at `dataroom_api.py:304-305`, appended at :541. Re-confirming the room's question card runs `draft_brief_from_room` but swallows `RoomError`, so the room still cannot retry a failed redraft: S7b stays (owner).
- **G2, S3b pathways editor (a T30 blocker):** no pathways editor in `components/dataroom/`; `BriefQuestions.tsx:31` filters `scope.*` questions out; "Confirm all" needs more than one draft (:75); and the room's send is blocked by `start_problems` (`dataroom/publish.py:723-726`). A project whose last open draft is a pathways field cannot be sent. It also breaks T18b-1's folded-in T55 rule (every blocking scope question answerable in the room).
- **G3, S6 intake-agent status:** only `StartScreen.tsx:192-219`. The A1 run shows on Agent activity (`SideNav.tsx:177`), but "agent off on this server" and its reason show nowhere.
- **Plus IN-64 (I3c brief products: dosage form, strength, release):** v2 assigned it to T18b-1, but T18b-1's brief covered S5a–S5e only; the room has no such field (`group="products"` only at `InputsWorkspace.tsx:811`). An unbuilt signed row, not an owner question: keep it on Inputs and build it in the room in the same task.
- **Recommendation:** one task, **UX-25 "Restore Start's hidden signed features in the room"** (G1 S7b button + reworded send note, G2 pathways editor in "What is modelled" with scope questions answerable, G3 intake status in "The drug and the brief", I3c products), run by the audit chat (the Data room is frozen to T-tasks while it works), **first, before any ST row is deleted**. Labels: general bugs from T18c; G2 blocks T30.

## Rows I disagree with
| Row | List says | Recommend | Why |
|---|---|---|---|
| IN-05 | remove the "Start is not finished" banner (I13 dropped) | **keep** | v1 I13 "Gone with S10 \| Drop" meant the room does not take the banner over, not that Inputs loses it. It is the owner's one-way-in D4 (`docs/plans/2026-11-27-one-way-in.md:96`; `inputs/page.tsx:15-17`), asserted by `e2e/start-project.spec.ts:43-49`. IN-04 shows Inputs' readiness, not Start's reasons (`start_issues`). ST-40 keeps it too. |
| ST-23 | merge citation lines into SourceDrawer | **merge into `kit/SourcePeek`** | SourceDrawer reads room uploads only (`dataroom_api.py:557-565`); brief citations point to the documents store (`lib/brief.ts:9`). `SourcePeek` already does this in the room (`BriefList.tsx:103`) and handles blinding; a new viewer would need its own D-15. |
| ST-07 | remove, and later `steps.room_advice` | **remove the UI only; keep `room_advice`** | it feeds the S7b endpoint's answer (`pm/brief_from_room.py:443,463`), a must-keep. |
| IN-04 | merge into "Model checks" | **keep** (or merge without loss) | StepWaiting also says "inputs changed since last checked" and "not put together yet" (`steps.py:189-191`), with per-reason links; "Model checks" hides whenever a status filter is set (`TodoTab.tsx:276`). |
| DR-04 | merge into DR-17 | **keep both** | different data: the strip shows the first waiting step, usually Start (`PreSend.tsx:85,94`); StepWaiting shows Inputs' reasons. |
| DR-16 | remove the status strip's step chips (owner question) | **present as reversing a signed row** | the strip is v2 I12a, delivered by T18c. Removing chips undoes a signed deliverable; the owner may still choose it, knowingly. |
| IN-116 | two confirm paths on a delivery (owner question) | **any merge keeps "Confirm and sign"** | Part 11 (I5g); the unsigned "Confirm with the sheet form" (`ConfirmPath.tsx:248-262`) must not become the only path. |

## Owner questions already answered by a Decision or the signed list
- **Q1 (S7b, S3b, S6):** answered: S7b stays (Decision "T18 parity list v2 signed"); S3b and S6: v2's order says the 308 comes only once every Start row passes in the room. Restoring them is owed (UX-25).
- **Q4 (DR-30, IN-43):** answered by the Decision "the room's slot map is the single source of readiness; Inputs' readiness is a view of the same slot gate".
- **Q5 (DR-93, 94, 96, 100):** answered by slot-first decision 2 (only slot values reach the room; Q1/Q2, CMC, stability … pool only). DR-75 and DR-62–65 remain science.
- **Q6 (sim.* value):** v2 I8 is T18c (moved to the room); the Parked test gap names it: a test to write, not a choice.
- **Q7 (DR-35, S9):** v2 S9's "Room today" names the Overview's Apply / Use the room's / Keep Start's (`dataroom/settle`, `acts.ts:52`) as the replacement: keep the buttons, reword without "Start".
- **Q9:** I3c is settled by the code (IN-64 stays; UX-25). To do vs Needs you: answered by T18c reading (1) (owner, 2026-12-10): To do stays.
- **Q2:** only partly answered: the one-way-in Decision sets the direction; retiring the earlier reader needs the feature check and the owner's word (one-way-in plan step 5). A real owner question.

## Must-keep items at risk if the list goes as written
S7b (ST-07 cleanup reaching `room_advice`); S3b and the send (G2); D-15 (a new viewer for ST-23); I5g (IN-116 merged toward the unsigned path); D4 banner (IN-05); I3c (IN-64).

## Other
- UX-01/UX-02 (#239/#240, 3b0244bd): API behaviour changed (/signatures 403 before step-up, 422 for six record types) but `docs/api/openapi.json` was not updated (CLAUDE.md: same commit). Add the responses, regenerate `api-types.ts`, CHANGELOG, in the next UX change.
