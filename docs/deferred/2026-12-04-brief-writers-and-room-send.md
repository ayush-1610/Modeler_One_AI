# Deferred: brief writers, M15 drafts, the room's send (2026-12-04)

From the chat that built PRs #215, #216 and #217 (each brief version has one writer). The owner's decisions after #217
(2026-12-04) are recorded here. None of the items below blocks the end-to-end flow (upload → Data room → Send → Inputs →
MAP → snapshots → campaign → results). Items 1 to 3 are SHOULD work in that chat's list and are kept here so they are
not lost if the work stops.

| # | What | Where | Next step | Size |
|---|------|-------|-----------|------|
| 1 | **Decided: the send route.** Once the send is stored, a redraft failure answers success, logs the failure and tells the person to use "Fill from Data room" to retry. Today any failure but `RoomError` answers 500 after the publication is signed, which invites a duplicate send. | `services/api/src/modeler_api/dataroom_api.py` `_draft_brief` (~336) and the send route (~522) | Catch on the send route only, log, return the stored send with a notice; the API test first. A contract change if the notice is a new field (openapi + api-types). | S |
| 2 | **Decided: a person's "not stated" on the M15 texts is theirs.** `draft_risk` drafts over a person's MISSING record (`HUMAN_STATUSES` excludes MISSING). | `packages/project-model/src/modeler_project/risk_draft.py` | Treat a person's MISSING as theirs; test first. Science change: CHANGELOG entry. | XS |
| 3 | **Decided: stale M15 drafts.** When the question or context of use changes, the rule redrafts its own untouched drafts (by `code:m15-draft-rule`), never a person's value. Today it stops once any suggestion has a value, its own drafts included, so `m15.influence` can quote an old context of use. | `risk_draft.py` `draft_risk`; called from `brief_from_room.py` | Redraft only records whose writer is `RULE` and whose basis changed; test first. Science change: CHANGELOG entry. | S |
| 4 | **Decided: A1's extraction split like the drafter.** A1's version, then code's, then the M15 rule's, each with a reason naming who asked. Today one version by A1's run or "system" holds all three writers' records. Audit records only; the user sees no difference. | `services/api/src/modeler_api/brief_api.py` ~257-265 | Same shape as `draft_brief_from_room` (PR #217): split per writer inside the brief lock; tests with `_writers`. | S-M |
| 5 | "As on Start" with codes shared by several room applications puts every matching checklist in force. | `docs/SME_SIGNOFF.md` §2 | The scientific owner answers (the owner asks them). | — |
| 6 | P23 leftovers: a bare 500 (no exception handler); signatures without a head read; writers that store before their audit append. | `services/api` app, `storage/part11.py` | One design note, then a PR each. | M |
| 7 | One-journey plan steps still open: P7's design note, then P8 and P13 (each opens with a design note). | `docs/plans/2026-11-28-one-journey.md` §8 | After the end-to-end run. | L |
| 8 | PR #172 (frontend audit 2) has been open since 2026-11-14, far behind `main`. | GitHub | The owner closes it, or asks for the parts still wanted on a fresh branch. | — |
| 9 | Stages still Partial in §4.1: S3 fed sub-loop (`food.fed_solubility_factor` has no engine binding), SM, S6 VBE application, S7 parts. A fasted project does not need them. | `docs/CONTINUATION_PACKAGE.md` §4.1 | Only if the first end-to-end project has fed or metabolite data. | L |

Only the owner: item 5's answer, item 8. When end-to-end testing is done, turn the authenticator back on:
`ssh -t adt-server 'bash ~/Modeler_One_AI/deploy/server/keycloak.sh authenticator on'`.
