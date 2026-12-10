# UX tracker: the product audit's frontend work

Kept by the "Product audit and frontend evolution" chat (the owner's Mac). Numbering is UX-01, UX-02 …, never T-numbers.
`docs/plans/TRACKER.md` is the coordinator's; this chat never edits it (the coordinator adds one line per UX task
pointing here).

**Rules (owner, 2026-12-10):**
- The Data room coordinator chat reviews and relays anything touching the Data room, Start or Inputs; the owner approves.
- No code on the Data room, Start or Inputs until the owner approves the removal list (UX-03).
- Must keep: Inputs as the after-send record page with the Delivery path (I9c); Part 11 "Confirm and sign" and the spot
  check (I5g); "Reveal for this check" and D-15 everywhere; the release-model confirmation (I3a); "Fill from the Data
  room" (S7b); T54 units, T50 sex, T51 readiness, T18c redirects.
- Never: a locked file without the owner's approval in its own PR; rulesets, acceptance criteria, MS-01 or M15
  content; invented PK-Sim names, paths or units; stub-engine numbers as results; a force-push to main.
- Each change: short branch merged into main; `make test`, `make lint`, web typecheck and build, the **full** Playwright
  suite (the 11 Mac-only failures named); one screenshot per changed page; a CHANGELOG entry; findings labelled plan
  gap / general bug / science; `apps/web/lib/api-types.ts` regenerated whenever `docs/api/openapi.json` changes.
- Report after each task in the coordinator's format: TASK UX-xx: done / not done; Evidence; Commit; Needs the owner; Parked.

Status: `proposed` · `approved` · `running` · `review` (PR open) · `done` · `parked`.

| ID | Task | Status | Branch / PR | Files | Done when |
|---|---|---|---|---|---|
| UX-01 | A MAP is approved only by a MIDD lead (`/signatures` asks for `modeler-reviewer` on a `map_approval`, before the step-up); the Run page prepares the plan and shows it before "Sign the plan and run"; the start passes the model system | done (merged to `main` 2026-12-10, `3b0244bd`) | `t64-signing-role`, PR #239 (title kept) | `signatures_api.py`, `RunCampaignButton.tsx`, `lib/run-plan.ts`, Run page copy, `campaign-monitor.spec.ts` | CI green; owner approves the merge (it changes who may sign, Part 11); merged before T66's reality check (coordinator's advice) |
| UX-02 | A MAP's signature counts only in the project that staged it (`record_id` "{project}/map_…", `run_guard.map_signed` per project); `/signatures` refuses, 422, the six record types with their own signing endpoint and their lookalikes | done (via PR #239, `3b0244bd`) | `t65-map-project-scope`, PR #240 (title kept) | `run_guard.py`, `signatures_api.py`, `write_api.py`, `plan_api.py`, `campaign_api.py`, `lib/run-plan.ts`, two deploy seed scripts, tests | merged with UX-01 |
| UX-03 | Removal list for the Data room, Start and Inputs: remove / merge / keep, reason, back-end path, checked against T18-parity-v2 and the Decisions | review (waits for the coordinator, then the owner) | docs on `main` | `docs/plans/UX-03-removal-list.md`; inventories in `docs/product-experience-audit/findings/removal-*.md` | the owner approves it row by row |
| UX-04 | H1 task 1: The risk a person rated (R01) | proposed | `ux-truth` | see the plan | the owner approves it, then its checks pass |
| UX-05 | H1 task 2: Exploratory and test-only, named (R16, C34) | proposed | `ux-truth` | see the plan | the owner approves it, then its checks pass |
| UX-06 | H1 task 3: Where the fold limits come from (R04, label only) | proposed | `ux-truth` | see the plan | the owner approves it, then its checks pass |
| UX-07 | H1 task 4: History says only what it shows (R05, C17 part) | proposed | `ux-truth` | see the plan | the owner approves it, then its checks pass |
| UX-08 | H1 task 5: Failed reads are named (R07) | proposed; waits for UX-03 | `ux-truth` | see the plan | the owner approves it, then its checks pass |
| UX-09 | H1 task 6: Controls a person may use (R06, C36) | proposed; waits for UX-03 | `ux-truth` | see the plan | the owner approves it, then its checks pass |
| UX-10 | H1 task 7: Copy that matches the roles; Help by role (R08, approved) | proposed | `ux-truth` | see the plan | the owner approves it, then its checks pass |
| UX-11 | H1 task 8: Accepting a suggested value says what it records (R24) | proposed; waits for UX-03 | `ux-truth` | see the plan | the owner approves it, then its checks pass |
| UX-12 | H1 task 9: One readiness strip (C02, R09) | proposed; waits for UX-03 | `ux-decide-once` | see the plan | the owner approves it, then its checks pass |
| UX-13 | H1 task 10: One state per field on Start (R12) | proposed; waits for UX-03 | `ux-decide-once` | see the plan | the owner approves it, then its checks pass |
| UX-14 | H1 task 11: Plain words (R13, C17 sentences, C39 one vocabulary) | proposed | `ux-decide-once` | see the plan | the owner approves it, then its checks pass |
| UX-15 | H1 task 12: The overview's one primary action (R14) | proposed; waits for UX-03 | `ux-decide-once` | see the plan | the owner approves it, then its checks pass |
| UX-16 | H1 task 13: Disabled buttons say why (R19) | proposed | `ux-decide-once` | see the plan | the owner approves it, then its checks pass |
| UX-17 | H1 task 14: A campaign keeps its project (R18) | proposed | `ux-decide-once` | see the plan | the owner approves it, then its checks pass |
| UX-18 | H1 task 15: Danger dialogs with the reason inside (C27 base) | proposed | `ux-admin` | see the plan | the owner approves it, then its checks pass |
| UX-19 | H1 task 16: Confirm every high-consequence action (A02) and no canned reason (A03) | proposed | `ux-admin` | see the plan | the owner approves it, then its checks pass |
| UX-20 | H1 task 17: People and keys as rows with a side panel (C27) | proposed | `ux-admin` | see the plan | the owner approves it, then its checks pass |
| UX-21 | H1 task 18: Settings as current → change → history; Agents and models shorter (C29, P4 option A) | proposed | `ux-admin` | see the plan | the owner approves it, then its checks pass |
| UX-22 | H1 task 19: The value panel (C08, limited to fields that exist; R15) | proposed; waits for UX-03 | `ux-provenance` | see the plan | the owner approves it, then its checks pass |
| UX-23 | H1 task 20: Empty states that start the work (C32) | proposed | `ux-first-use` | see the plan | the owner approves it, then its checks pass |
| UX-24 | H1 task 21: Agents' proposals, one way (C21, first call site) | proposed; waits for UX-03 | `ux-first-use` | see the plan | the owner approves it, then its checks pass |

**H1 numbering (owner, 2026-12-10):** the H1 plan's tasks 1–21 (`docs/product-experience-audit/H1_PLAN.md`, five
slices) are UX-04 … UX-24: task N is UX-(N+3). Numbering them approves none of them: each is built only after the owner
approves it. Those on the room, Start or Inputs (UX-08, 09, 11, 12, 13, 15, 22, 24) also wait for UX-03's approval and
are rebuilt against it; the owner sequences the rest.

**Background:** the read-only product audit of 2026-12-10, `docs/product-experience-audit/` (`README.md` first).
