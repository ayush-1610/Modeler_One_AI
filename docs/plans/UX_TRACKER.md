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
| UX-01 | A MAP is approved only by a MIDD lead (`/signatures` asks for `modeler-reviewer` on a `map_approval`, before the step-up); the Run page prepares the plan and shows it before "Sign the plan and run"; the start passes the model system | review | `t64-signing-role`, PR #239 (title kept) | `signatures_api.py`, `RunCampaignButton.tsx`, `lib/run-plan.ts`, Run page copy, `campaign-monitor.spec.ts` | CI green; owner approves the merge (it changes who may sign, Part 11); merged before T66's reality check (coordinator's advice) |
| UX-02 | A MAP's signature counts only in the project that staged it (`record_id` "{project}/map_…", `run_guard.map_signed` per project); `/signatures` refuses, 422, the six record types with their own signing endpoint and their lookalikes | review (merged into PR #239's branch) | `t65-map-project-scope`, PR #240 (title kept) | `run_guard.py`, `signatures_api.py`, `write_api.py`, `plan_api.py`, `campaign_api.py`, `lib/run-plan.ts`, two deploy seed scripts, tests | merged with UX-01 |
| UX-03 | Removal list for the Data room, Start and Inputs: remove / merge / keep, reason, back-end path, checked against T18-parity-v2 and the Decisions | review (waits for the coordinator, then the owner) | docs on `main` | `docs/plans/UX-03-removal-list.md`; inventories in `docs/product-experience-audit/findings/removal-*.md` | the owner approves it row by row |

**Proposed, not numbered yet:** the H1 plan (`docs/product-experience-audit/H1_PLAN.md`, 21 tasks in five slices). The
coordinator proposed H1 = UX-03 … UX-23; UX-03 is now the removal list, so H1 would be UX-04 … UX-24 (owner decides).
Its tasks on the room, Start or Inputs (5, 6, 8, 9, 10, 12, 19, 21) wait for UX-03's approval and are rebuilt against
it; the rest (1–4, 7, 11, 13–18, 20) the owner sequences.

**Background:** the read-only product audit of 2026-12-10, `docs/product-experience-audit/` (`README.md` first).
