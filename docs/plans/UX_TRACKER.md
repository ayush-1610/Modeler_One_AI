# UX tracker: the product audit's frontend work

Kept by the "Product audit and frontend evolution" chat (the owner's Mac). Numbering is UX-01, UX-02 …, never T-numbers.
`docs/plans/TRACKER.md` is the coordinator's; this chat never edits it (the coordinator adds one line per UX task
pointing here).

**Rules (owner, 2026-12-10):**
- The Data room coordinator chat reviews and relays anything touching the Data room, Start or Inputs; the owner approves.
- No code on the Data room, Start or Inputs until the owner approves the removal list (UX-03): approved 2026-12-10.
- **Owner, 2026-12-10:** UX-03 … UX-24 are approved; run them in batches of tasks that share no files, and merge each
  into main once `make test`, `make lint`, typecheck, build, the full Playwright suite and CI are green. The
  coordinator allocates new IDs. Stop and ask the owner only for a locked file, back end / database / science /
  signing / D-15 beyond the task, checks that cannot be fixed in the task, a disagreement with the coordinator, or
  a conflict with another chat's work.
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
| UX-03 | Removal list for the Data room, Start and Inputs: remove / merge / keep, reason, back-end path, checked against T18-parity-v2 and the Decisions | done: room + Start (#253), Inputs (#252), last Start rows (#260); DR-16, DR-62–65, DR-75, Q2, IN-33/95, IN-86 parked | docs on `main` | `docs/plans/UX-03-removal-list.md`; inventories in `docs/product-experience-audit/findings/removal-*.md` | the owner approves it row by row |
| UX-25 | Restore Start's hidden signed features in the room (UX-03 G1–G3 and I3c; ID by the coordinator): the S7b button and the reworded send note; the pathways editor in "What is modelled" with scope questions answerable (G2 blocks T30); the intake-agent status; the brief's products | done (#245, merged in 2b841a0b) | see below | room question section, `dataroom_api.py` send note | every G row and I3c passes in the room; no ST row deleted before it merges |
| UX-04 | H1 task 1: The risk a person rated (R01) | partly done (#247: Overview and Run headers; lists, cards and Home wait on back-end I-1, owner) | `ux-truth` | see the plan | the owner approves it, then its checks pass |
| UX-05 | H1 task 2: Exploratory and test-only, named (R16, C34) | done (#250) | `ux-truth` | see the plan | the owner approves it, then its checks pass |
| UX-06 | H1 task 3: Where the fold limits come from (R04, label only) | done (#243) | `ux-truth` | see the plan | the owner approves it, then its checks pass |
| UX-07 | H1 task 4: History says only what it shows (R05, C17 part) | done (#246) | `ux-truth` | see the plan | the owner approves it, then its checks pass |
| UX-08 | H1 task 5: Failed reads are named (R07) | done (#266) | `ux-truth` | see the plan | the owner approves it, then its checks pass |
| UX-09 | H1 task 6: Controls a person may use (R06, C36) | done (#259) | `ux-truth` | see the plan | the owner approves it, then its checks pass |
| UX-10 | H1 task 7: Copy that matches the roles; Help by role (R08, approved) | done (#244) | `ux-truth` | see the plan | the owner approves it, then its checks pass |
| UX-11 | H1 task 8: Accepting a suggested value says what it records (R24) | done (#258) | `ux-truth` | see the plan | the owner approves it, then its checks pass |
| UX-12 | H1 task 9: One readiness strip (C02, R09) | done (#263) | `ux-decide-once` | see the plan | the owner approves it, then its checks pass |
| UX-13 | H1 task 10: One state per field on Start (R12) | done (#262) | `ux-decide-once` | see the plan | the owner approves it, then its checks pass |
| UX-14 | H1 task 11: Plain words (R13, C17 sentences, C39 one vocabulary) | done (#256) | `ux-decide-once` | see the plan | the owner approves it, then its checks pass |
| UX-15 | H1 task 12: The overview's one primary action (R14) | done (#265) | `ux-decide-once` | see the plan | the owner approves it, then its checks pass |
| UX-16 | H1 task 13: Disabled buttons say why (R19) | done (#267) | `ux-decide-once` | see the plan | the owner approves it, then its checks pass |
| UX-17 | H1 task 14: A campaign keeps its project (R18) | done (#248) | `ux-decide-once` | see the plan | the owner approves it, then its checks pass |
| UX-18 | H1 task 15: Danger dialogs with the reason inside (C27 base) | done (#242) | `ux-admin` | see the plan | the owner approves it, then its checks pass |
| UX-19 | H1 task 16: Confirm every high-consequence action (A02) and no canned reason (A03) | done (#251) | `ux-admin` | see the plan | the owner approves it, then its checks pass |
| UX-20 | H1 task 17: People and keys as rows with a side panel (C27) | done (#254) | `ux-admin` | see the plan | the owner approves it, then its checks pass |
| UX-21 | H1 task 18: Settings as current → change → history; Agents and models shorter (C29, P4 option A) | done (#255) | `ux-admin` | see the plan | the owner approves it, then its checks pass |
| UX-22 | H1 task 19: The value panel (C08, limited to fields that exist; R15) | done (#257; link fix #261) | `ux-provenance` | see the plan | the owner approves it, then its checks pass |
| UX-23 | H1 task 20: Empty states that start the work (C32) | done (#249) | `ux-first-use` | see the plan | the owner approves it, then its checks pass |
| UX-24 | H1 task 21: Agents' proposals, one way (C21, first call site) | done (#264) | `ux-first-use` | see the plan | the owner approves it, then its checks pass |

**Parked (labelled):**
- DR-16 (the strip's step chips): removing them reverses the signed I12a; kept until the owner decides that explicitly (plan gap).
- UX-03 Q2, the one-way-in step 5 doors: needs the feature check and the owner's word (plan gap).
- DR-75 and DR-62–65: need the SME (science).
- The Run page's fold limits are a copy of the acceptance ruleset's AUC/Cmax limits, not read from it; a ruleset change would not reach the page (science).

- UX-01 follow-up done (#241, 4f152efd): `/signatures` 403/409/422 in `openapi.json` and `api-types.ts`.
- **Owner (back end):** `GET /audit` returns blinded before/after values unmasked; History (UX-07) masks them in the page only (D-15, security).
- **Owner (back end):** a Data room model-risk rating never reaches `questions[].modelRisk` (I-1); UX-04's lists wait on it.
- Room cards "The drug and the brief" and "Model risk" show a source quote as plain text, not through SourcePeek's D-15 masks (general bug; UX-25).
- Brief lists (products, populations): saving redraws the list and closes another open editor; it does not refresh step status (general bugs; UX-25).
- The send route's description in `openapi.json` still says "Fill from Data room" on Start (plan gap; UX-25).
- One audit chain only: History's "Signatures" and "Audit trail" chips read the same chain; `GET /signatures` gives no break index (plan gap; UX-07).
- History's D-15 match by study id errs towards hiding ("po-10" hides "po-100") (plan gap; UX-07).
- A plan's own risk tier can differ from the brief's after Review → Credibility (plan gap; UX-04).
- `e2e/delivery.spec.ts:50` fails under parallel load and once in CI (socket hang up on spot-check draw); passes on rerun (general bug).

- **T67 (coordinator, owner's yes):** `GET /audit` will mask blinded values on the server (the UX-07 finding).
- Home: when only the projects read fails, the page shows the API problem and also "No project yet"; `app/page.tsx` would pass that read's problem to Home (plan gap; UX-23).
- `ConfirmAction` does not pass `aria-pressed` or `title` to its button: unused one-click models and presets lose them (general bug; UX-19; for UX-20).
- No data-checklist item owns a `sim.*` id, so no `sim.*` value can be filed in the room or on Inputs; Inputs' Settings tab (IN-74–77) stays until one can (plan gap; UX-03 Q6; `e2e/dataroom-sim-value.spec.ts` is a fixme until then).
- Importing a published model (Alfentanil, also Midazolam, Ketoconazole, Itraconazole) answers 500: `published_model.REQUIREMENT_OF` has no `sim[` prefix (general bug, back end).
- IN-43: Inputs' Model checks show only the slot map; other readiness checks (e.g. a solid study's formulation) show only in "Waiting on you" (science: SME to look).
- UX-03 owner questions without a recommendation: IN-33/95 (not-read table actions shown twice), IN-86 (typed table offers "example data (test only)") (owner).
- A browser spec wrote its screenshot into `docs/` on every run (UX-25's); fixed to the run's output folder.

- **Owner (back end):** before the send the room no longer lists each read compound value (DR-72, DR-88, DR-99 done); showing values per slot before the send needs the API to say which room input fills which slot. It would also let Enter / Pick one / Withdraw sit on each slot row (UX-03).
- T54 shows "Read with no unit" for a pKa or pH read as a bare number, now visible in the room's new entries card; the SME may want unitless quantities exempted (science; UX-03).
- The server still places facts in the room's pool-only sections (`dataroom_layers.yaml`, `layout.py` PARTS); clean-up there is optional (plan gap, back end; UX-03).
- "(D-15)" and "(Rnn)" stay in server text (`withheld.py`, `slots_api.py`, `publish.py`, `detectors.py`); the room strips them on screen, other pages do not (general bug; UX-03).
- The printed room report keeps the old flat sections and the full PK-Sim inputs table (DR-125, owner).
- To do's line for a read-only template card still says "not available yet" (`lib/inputsWork.ts:619-620`) (plan gap; UX-03 Inputs).
- No API read of a person's or a key's change history; the admin panels say the changes are on the company's audit trail (plan gap, back end; UX-20).
- The kit's `SidePanel` neither returns focus on close nor handles Escape when focus is outside it; the admin callers work around it (general bug; UX-20, UX-21).
- The failover list's history is only its last set (`chain_history`); the admin overview's read has no `warn_at` (plan gaps, back end; UX-21).

- **Owner (back end, D-15):** a value cited from a file later blinded is still sent by `GET /evidence` and drawn on Inputs' value row; only UX-22's value panel masks it (relayed to the coordinator).
- **Owner (back end):** the API does not check a source url's scheme when evidence is written; the value panel now links only http(s) (#261, XSS fix).
- **Owner (back end):** no `proposed_by` on a room decision: proposals read "Suggested by the Data room's rules", since code, not an agent, proposes them (plan gap; UX-24).
- Status chip words are lowercase ("awaiting signature", "out of date") where design system §5.3 lists capitalised words and "Stopped"; owner to confirm (plan gap; UX-14).
- Agent names A1 and A6–A10 were derived from the registry's descriptions ("the proposal agent", "the Data room's question / sorting / extraction / checking / findings agent"): worth the owner's glance (UX-14).
- Some intake audit actions stay in their raw form (`intake.assign`, `choice`, `disposition`, …); the campaign Rounds column shows the raw round code; the agent-activity status chip is raw (plan gaps; UX-14).
- Read-only cue: the room's "run steps" toggle is disabled with the drop zone; the drop zone has no `aria-disabled`; the sidebar's "+ Add data" stays enabled (general bug / plan gaps; UX-09).
- An agent's open question shows twice on the room page (field row and the "waiting on you" strip) (plan gap; UX-13).
- Brief fields in the Documents table show a rough name until the brief loads; a model input id with no `paramLabel` shows raw (general bug; UX-03 Start leftovers).
- The room's hero reads "Step 2 of 4 · Data" on the question section; Add data preselects "Relates to: Start" on every room section (plan gaps; UX-03, Q2).
- Proposal reuses the room's `.dr-suggest` styles; move to `kit.css` with the Inputs call site (plan gap; UX-24).

- Home, `/work`, `/projects` and `/campaigns` do not yet show the unreadable-escalations count `getEscalations` now returns (general bug; UX-08).
- `getArchived` still reads the project list: `GET /projects/{id}` has no `archived` field (plan gap, back end; UX-08).
- Review & sign buttons with several conditions still give no reason when disabled: EstimationPlan's fit and group Save, PlanCanvas's move/unlock confirms, the canvas lists' proposal and violation reasons, RiskPicker's target and model-risk Save (plan gap; UX-16).

**H1 numbering (owner, 2026-12-10):** the H1 plan's tasks 1–21 (`docs/product-experience-audit/H1_PLAN.md`, five
slices) are UX-04 … UX-24: task N is UX-(N+3). All approved by the owner on 2026-12-10; those on the room, Start or
Inputs (UX-08, 09, 11, 12, 13, 15, 16, 22, 24) run after UX-25 and UX-03's rows, rebuilt against them.

**Background:** the read-only product audit of 2026-12-10, `docs/product-experience-audit/` (`README.md` first).
