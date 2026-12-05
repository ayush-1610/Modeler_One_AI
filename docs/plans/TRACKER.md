# Tracker: what is being worked on, by whom, and what is next

The single source of truth for open work. Every chat reads this first (see `CLAUDE.md`, "Start here"). The coordinator
(skill `.claude/skills/coordinate/SKILL.md`) keeps it; each task chat updates its own row when it merges. How a task
chat works: `docs/tasks/README.md`. Long history stays where it is (`docs/CONTINUATION_PACKAGE.md` §4, `CHANGELOG.md`);
this file only points to it.

**Last updated:** 2026-12-05 (seeded from §4 of the continuation doc, `docs/deferred/` and the chats' last reports).

## Current focus
**One project end to end in the web app, as a user:** upload → Data room → Send → Inputs → MAP signed → PK-Sim
snapshots → campaign runs on real PK-Sim → results shown. It has never been done once from the user's side.
Work that does not move this forward is parked (below) until it is done.

## Tasks
Status: `todo` · `ready` (dependencies done) · `running` · `blocked` (on whom) · `review` (PR open) · `done` · `parked`.
Model: the coordinator's pick (Opus for science, locked files, hard debugging; Sonnet for mechanical, UI, docs).
Risk sets the review level (`docs/tasks/README.md`). **You** = the owner.

| ID | Task | Status | Depends on | Model / risk | Files touched (expected) | Done when | Chat / PR |
|---|---|---|---|---|---|---|---|
| T1 | S2 stops on a Data-room project: intestinal permeability and the elimination parameters never reach the fit (only solubility is left) | running → move to a task chat | — | Opus / science | CPF builder or `fit_bounds` rules (locked: needs your approval), the room's send | the Data-room e2e test reaches S2 and fits permeability; `make test` green | "Enterprise product audit and redesign", branch `claude/inspiring-einstein-191gn3` (`b331955b`: the e2e test continues past the signed MAP). Also seen on the server by the Mac web walkthrough of 2026-12-05 (permeability missing on Inputs) |
| T2 | Deploy `main` to the server; `postgres.sh verify` (P23's deploy is still open) | todo | T1 merged (or deploy now and again after T1) | You | — | the server runs `main`'s head | You: `bash deploy/dev/deploy_to_server.sh` from a checkout of `main` |
| T3 | Web end-to-end run: validation project 1 through every step on real PK-Sim, findings sorted MUST / SHOULD / PARK | todo | T1, T2 | Opus / integration | `validation/walkthroughs/` | the campaign completes and its results show in the web app, or every blocker is a task row here | You + Claude Code on the Mac (walkthrough prompt) |
| T4 | Data room consolidation (the plan in the chat "Data room consolidation and workflow") | blocked (you: pick approach A, B or C) | — | per its plan | per its plan | per its plan | Master chat; brainstorm page on `claude/jolly-cori-1fx6ne`, not merged |
| T5 | The send: once stored, a redraft failure answers success and points to "Fill from Data room" (today a 500 after the signature) | todo | — | Sonnet / normal | `services/api/.../brief_api.py` (room send) | test: a failing redraft after a stored send answers 200 with the hint | `docs/deferred/2026-12-04-brief-writers-and-room-send.md` item 1 |
| T6 | A person's "not stated" on the M15 texts is never drafted over; the rule redrafts its own untouched drafts when the question changes | todo | — | Sonnet / normal | `packages/project-model/.../risk_draft.py` | tests for both rules | same file, items 2 and 3 |

## Waiting on you
- T4: pick approach A, B or C in "Data room consolidation and workflow" (and name the skill you meant there).
- T1: approve the fix when it touches a locked file.
- T2: the deploy and `postgres.sh verify`.
- After T3: turn the authenticator back on:
  `ssh -t adt-server 'bash ~/Modeler_One_AI/deploy/server/keycloak.sh authenticator on'`.
- Close PR #172 (frontend audit 2, open since 2026-11-14), or say what to keep from it.
- The scientific owner's answer on "As on Start" (`docs/SME_SIGNOFF.md` §2).
- "PBPK/PBBM project audit and patterns" asks three questions (which build to qualify, how the kit signs in, the S1
  limitation). Parked unless T3 needs them.

## Decisions every task relies on
Each line links to where the decision is recorded; do not copy the decision here.
- The Data room is the one way in for client files (`docs/plans/2026-11-27-one-way-in.md`).
- The one-journey plan, OJ recommendations approved (`docs/plans/2026-11-28-one-journey.md` §9); P7, P8, P13 parked.
- Count facts, the fasting key, literature vs client data (`docs/plans/2026-12-04-counts-fasting-literature.md`).
- P6 and its follow-up decisions (`docs/plans/2026-12-04-p6-owner-decisions.md`).
- Only real PK-Sim results count; locked files need the owner's approval (`CLAUDE.md`).

## Parked (come back one at a time, after the focus is done)
- `docs/deferred/2026-12-04-brief-writers-and-room-send.md`: items 4 to 9 (A1's extraction split, "As on Start", P23
  leftovers, one-journey P7/P8/P13, PR #172, the partial stages S3/SM/S6/S7).
- `docs/deferred/2026-12-04-counts-fasting-literature.md`: its 10 items.
- The validation set's open items: G3, R8, G2, R1 (`validation/FINDINGS.md`).
- The PK-Sim submission package report: `4858ae4` on `claude/focused-clarke-7dq61v`, not merged.

## Done (newest first, one line each)
- 2026-12-05: this tracker, the task protocol and the coordinator skill (workflow Phase A); `CLAUDE.md` starts sessions from this tracker (PR #218).
