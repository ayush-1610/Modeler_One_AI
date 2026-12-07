# Tracker: what is being worked on, by whom, and what is next

The single source of truth for open work. Every chat reads this first (see `CLAUDE.md`, "Start here"). The coordinator
(skill `.claude/skills/coordinate/SKILL.md`) keeps it; each task chat updates its own row when it merges. How a task
chat works: `docs/tasks/README.md`. Long history stays where it is (`docs/CONTINUATION_PACKAGE.md` §4, `CHANGELOG.md`);
this file only points to it.

**Last updated:** 2026-12-07 (T3 done: project 1 on the Mac's Docker PK-Sim, 6 MUST found); 2026-12-06 (T7 done: PR #220 merged; T8 done: PR #222 merged; T9 done: PR #223; T20 done: PR #224; T21 done: `d763e4b6`).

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
| T1 | S2 stops on a Data-room project: intestinal permeability and the elimination parameters never reach the fit (only solubility is left) | done (2026-12-07) | — | Opus / science | CPF builder or `fit_bounds` rules (locked: needs your approval), the room's send | the Data-room e2e test reaches S2 and fits permeability; `make test` green | chat "T1: S2 fits permeability"; `docs/tasks/T1.md`. Root cause: the CPF held no `perm.intestinal` or elimination record (the room sent none, the builder added none), so S2's fit table skipped them. Merged to main: T1a PK-Sim's calculated permeability (DERIVED) fittable at S2 (`741c94d`); T1b the room derives elimination from the files' clearances, a person confirms (`666987e`); T1c clearance at S2 off after IV disposition, a switch, on by default without IV (`9e99746`); Total Hepatic Clearance at S1/S2, diag rules 0.7 (`425cb16`); the Data-room e2e runs the campaign and S2 chooses `fit perm.intestinal` (`2715119`; the fit itself needs PK-Sim: the stub exports no model file) |
| T2 | Deploy `main` to the server; `postgres.sh verify` (P23's deploy is still open) | done (deployed 2026-12-07; `postgres.sh verify` still open) | T1 merged (or deploy now and again after T1) | You | — | the server runs `main`'s head | You: `bash deploy/dev/deploy_to_server.sh` from a checkout of `main` |
| T3 | Web end-to-end run: validation project 1 through every step on real PK-Sim, findings sorted MUST / SHOULD / PARK | done (2026-12-07: the campaign did not complete; every blocker is a MUST with evidence) | T1, T2 | Opus / integration | `validation/walkthroughs/` | the campaign completes and its results show in the web app, or every blocker is a task row here | Claude Code on the Mac (Docker engine, owner's choice 2026-12-07); `docs/tasks/T3.md`; `validation/walkthroughs/2026-12-07-project-1-docker.md`. On the Mac's Docker PK-Sim (not the qualified image): project 1 reached a signed MAP and a campaign whose results show on its page; S0 passed, S1 skipped, S2 fitted perm.intestinal (4.53e-7 cm/min, calculated 1.87e-7; AUC +11 %, Cmax −5 %) and escalated, aborted by you because the model doses 500 mg free base for 389.9 mg. 6 MUST for the coordinator to make rows: T3-M1 an entered solubility blocks the send for good; T3-M2 a solubility stated in water with no pH cannot reach the send; T3-M3 a pKa "conflict" the page cannot settle; T3-M4 arms tied to no product; T3-M5 batch R-2207 suggested as the test tablet; T3-M6 the salt dose sent as free base. The Data-room e2e fails on this engine at its 8-min campaign wait (T3-S16) |
| T4 | Data room, slot-first (umbrella): approach B approved 2026-12-05; plan `docs/plans/2026-12-05-slot-first-data-room.md`; tasks T7–T19 | running (tasks T7–T19) | — | per task | per task | T19 passes | Coordinator chat "Data room consolidation and workflow" |
| T5 | The send: once stored, a redraft failure answers success and points to "Fill from Data room" (today a 500 after the signature) | todo | — | Sonnet / normal | `services/api/.../brief_api.py` (room send) | test: a failing redraft after a stored send answers 200 with the hint | `docs/deferred/2026-12-04-brief-writers-and-room-send.md` item 1 |
| T6 | A person's "not stated" on the M15 texts is never drafted over; the rule redrafts its own untouched drafts when the question changes | todo | — | Sonnet / normal | `packages/project-model/.../risk_draft.py` | tests for both rules | same file, items 2 and 3 |
| T7 | T4 · Slot catalog: one slot per PK-Sim input with its fill rule | done | — | Opus / science | `pbpk_domain/slots/` (new) | `test_slot_catalog`: perm.intestinal slot exists with calculated/to-be-fitted; names equal registry's | PR #220, merged 2026-12-06 (`702fbbc`): 27 slots, 20 tests green, catalog UNVERIFIED 0.1, science content approved by you |
| T8 | T4 · Observed and dissolution split dimensions (owner's list) | done | T7 | Opus / science | `pbpk_domain/slots/metadata.*` | every dimension present with a harvested name or `custom` | PR #222, merged 2026-12-06: 34 observed + 12 dissolution dimensions, UNVERIFIED 0.2 with your changes (role mapping, dosing design/frequency), 23 tests green |
| T9 | T4 · Slot states (pure function) | done | T7 | Opus / normal | `pbpk_domain/slots/state.py` | CPF without permeability gives `empty` | PR #223, merged 2026-12-06: `slot_states(cpf, catalog)`, 13 tests green; adds an `ids` field to `SlotState`; FITTED values read `to_be_fitted` (reason says fitted) |
| T10 | T4 · Gap view in the Data room (read-only) | done | T9 | Sonnet / normal | `api/slots_api.py` (new), openapi, `SlotMap.tsx` (new) | permeability shows red; screenshot | merged to main 2026-12-06 (`162b6935`): `GET /projects/{id}/slots`, 3 API tests + Playwright `slot-map.spec.ts` green; chat "T10: Gap view"; `docs/tasks/T10.md` |
| T11 | T4 · Readiness and MAP check refuse an empty required slot | done | T9, T1 | Opus / science (locked) | `completeness.py` or slot gate, `inputs_view.py`, `plan.py` | not ready / MAP fails until permeability has a how-filled state | merged to main 2026-12-07 (branch `claude/t11-slot-gate`): new pure gate `pbpk_domain/slots/gate.py` (no locked file changed); Inputs check "every required slot filled" and MAP `slot` errors; assumed values and builder defaults (pH 7.0, Albumin, no GFR, no halogens) listed, and named in the MAP's limitations; the gate's exceptions confirmed by you and moved into `catalog.yaml` 0.2 (locked, own PR); chat "T11: Readiness refuses empty slots"; `docs/tasks/T11.md` |
| T12 | T4 · Observed data: mean curves by dimension, individuals in the pool | done | T8, T1 | Opus / science | `pm/dataroom/observed.py`, `modeler_intake/pksim.py` | 4 series test/ref × fasted/fed with dimensions | chat "T12: Observed mean curves"; `docs/tasks/T12.md`; branch `t12-observed-series`, merged 2026-12-07; series rule 0.1 approved by you 2026-12-07 (UNVERIFIED): one curve per arm of the set in one statistic, keyed by T8's dimensions, individuals referenced; pksim.py writes the dimensions after the old properties (golden output identical); review at high effort, its 6 important findings fixed |
| T13 | T4 · Dissolution: one profile per condition, mapped to a Formulation | done | T8 | Opus / science | `pm/dissolution_register.py` | 2 products × 3 media → 6 profiles | chat "T13: Dissolution profiles"; `docs/tasks/T13.md`; PR #226, merged 2026-12-06 (`f0a5a05`): `condition_profiles` splits by surfactant, batch kind, stability time point; a pH shift stays one profile with stages; each profile has `dimensions` and `formulation` |
| T14 | T4 · Compound slot agent with the salt rule | todo | T9, T3 | Opus / science | `ag/slots/` (new) | MW HCl 165.62 → base 129.16 with reason | `docs/tasks/T14.md` |
| T15 | T4 · Verifier: web check with per-slot tolerance | todo | T14 | Opus / science | `ag/slots/verify.py` | 10^8 permeability flagged; MW mismatch → two values | `docs/tasks/T15.md` |
| T16 | T4 · Other block agents (ADME/elimination, admin, events, population) | todo | T15 | Opus / science | `ag/slots/*.py` | one scripted test per block | `docs/tasks/T16.md` |
| T17 | T4 · Room as review queue: accept / pick one → CPF as the person's | todo | T10, T14 | Opus / normal | `dataroom_api.py`, `room_decisions.py`, `SlotMap.tsx` | accept stores value with the person as author | `docs/tasks/T17.md` |
| T18 | T4 · Start, Inputs, Data plan redirect into the room (parity list signed) | todo | T17, T16, T12, T13, T22 | Sonnet / ui | web pages, nav | the three addresses land on room sections | `docs/tasks/T18.md` |
| T19 | T4 · Integration: validation project 1 through the slot room to S2 on real PK-Sim | todo | T18, T11, T2 | You + Opus / integration | `validation/walkthroughs/` | S2 passes or every blocker is a row | `docs/tasks/T19.md` |
| T20 | T4 · Lock `slots/metadata.yaml` (owner's decision 2026-12-06) | done | T8 | Sonnet / docs (locked) | `locked-files.json`, CHANGELOG | lock test catches an edit | PR #224, merged 2026-12-06: pattern + hash in locked-files.json, row in ARCHITECTURE_BOUNDARIES §4; a one-line edit fails the lock test |
| T21 | T4 · Slot state `assumed` for values taken from an assumption (owner's decision 2026-12-06) | done (review run, nits 859de814) | T10 | Sonnet / normal | `slots/state.py`, `SlotMap.tsx`, openapi | an assumed value shows `assumed`, not `matched` | merged to main 2026-12-06 (`d763e4b6`): `assumed` state (precedence after to_be_fitted), amber chip, openapi + api-types; web typecheck/build green; `make test` green except the root-only vault test (passes as non-root); T11 decides whether `assumed` blocks readiness; chat "T21: Assumed state"; `docs/tasks/T21.md` |
| T22 | T4 · Dissolution runs split by surfactant, pH shift, batch, stability get past landing (T13 parked) | done | T13 | Opus / science | `intake_landing.py`, `intake_checks.py`, template | surfactant-only runs land as two profiles | chat "T22: Dissolution landing"; `docs/tasks/T22.md`; merged 2026-12-06 (`15af321`), CI green: surfactant, pH shift + stage, batch kind and stability split runs land as their own profiles; only temperature-only differences are held back; template +5 Dissolution columns (old templates still read); 5 tests |
| T23 | Two browser tests red on main after T1 (inputs-fill:271, applications:10) | done | — | Opus / normal | the two specs, the code they reach | both pass; CI Browser flows green | chat "T23: Red browser tests"; `docs/tasks/T23.md`; both tests stale, no code regressed: inputs-fill expected an empty, folded permeability row, but T1a's calculated (DERIVED) record now shows it "calculated by PK-Sim" in the model; applications used APP-03, whose DDI question T11 now gates on the perpetrator slot (Inputs not ready, plan 409), so the spec uses APP-02; merged to main (`2790190`), CI green incl. Browser flows; owner question: should an unsupported APP-03 still require perpetrator inputs |
| T24 | `llm_check` crashes for the Claude providers (found in T3, 2026-12-07) | done | — | Sonnet / normal | `llm_check.py`, test | llm_check prints OK for anthropic and bedrock | `docs/tasks/T24.md`; chat "T24: llm_check" |
| T25 | Salt dose sent as free base; MW of the salt shown as base (T3-M6) | done (2026-12-07; not yet on real PK-Sim, T30) | — | Opus / science | `dosecard.py`, MW source, web | 500 mg HCl → 389.9 mg base | branch `t25-salt-dose`: "equivalent to" read by amount → 389.93 mg; `dose-basis` decision (person's, blocks the send until chosen); free-base MW never the salt's (RDKit parent, PubChem salt record); `docs/tasks/T25.md` |
| T26 | Reference solubility and its pH always reach the send; entries can be withdrawn (T3-M1, M2) | done | — | Opus / science | `assemble.py`, `publish.py`, entered store, web | entered ref_ph read; water value gets a pH choice | merged to main 2026-12-07 (branch `t26-solubility-ph`): pH row kept and read, Withdraw, a lower bound sent only by a labelled choice (rule for the owner's review: suggested when the dose number at the bound ≤ 1); `docs/tasks/T26.md` |
| T27 | Two stated pKa are two values; conflicts settle on the page (T3-M3) | done, to verify; owner to confirm the unlabelled-pKa rule | T26 | Opus / science | `assemble.py`, web | 12.4 and 2.8 give two values, no conflict; Pick one settles a conflict (e2e) | chat "T27: pKa values"; `docs/tasks/T27.md`; branch `t27-pka-values` |
| T28 | Arms tie to products; batch suggestions respect site/role (T3-M4, M5) | running | T27 | Opus / normal | `assemble.py`, batch drafter, web | site-A arm ties to the site-A product | chat "T28: Arms and batches"; `docs/tasks/T28.md` |
| T29 | e2e campaign wait configurable; RUNNING campaign resumes after API restart (T3-S16) | running | — | Sonnet / normal | e2e spec, config, campaign pickup | never stuck RUNNING | chat "T29: Slow engine and resume"; `docs/tasks/T29.md` |
| T30 | Re-run project 1 on real PK-Sim after the T3 fixes | todo | T25, T26, T27, T28 | You + Opus / integration | `validation/walkthroughs/` | campaign completes or every blocker is a MUST | `docs/tasks/T30.md` |
| T31 | Campaigns in Postgres swept on API start (T29 follow-up) | todo | T29 | Sonnet / normal | campaign store (Postgres), sweep | Postgres campaign never stuck RUNNING | `docs/tasks/T31.md` |

## Waiting on you
- T1 follow-ups (T3, Mac Docker PK-Sim): the Data-room e2e stops at its 8-min campaign wait on this engine; metformin's calculated permeability is 1.87e-7 cm/min (inside [1e-7, 1e-2]) and S2 fits perm.intestinal on PK-Sim (project 1). Still open: the SME on MS-01's GFR-fraction bounds [0, 3] (metformin's start 4.25 lies outside, so S2 keeps it fixed unless a person frees it), a renal action in diag_rules' exposure_fallback, and the UNVERIFIED rules of T1b's derivation and diag rules 0.7.
- T2: `ssh adt-server 'bash ~/Modeler_One_AI/deploy/server/postgres.sh verify'` (the deploy is done).
- T3 done: the coordinator turns T3-M1 to T3-M6 into task rows (`validation/walkthroughs/2026-12-07-project-1-docker.md`); Next.js on the Mac was behind its lock (16.4.0 vs 16.4.6, a security advisory): `npm ci` fixed it here.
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
- T4 slot-first Data room, approach B and the observed/dissolution split dimensions (`docs/plans/2026-12-05-slot-first-data-room.md`).
- A value taken from an assumption has its own slot state, `assumed` (owner, 2026-12-06; T21).
- Total hepatic plasma clearance: fit candidate at S1; at S2 only when S1 was skipped (no IV), with the identifiability check (owner, 2026-12-07; built in T1c / 425cb16).
- `test_vault_is_content_addressed_write_once_and_verifiable` fails only when tests run as root (cloud containers); CI runs as non-root and passes it. It does not block a task's merge (coordinator, 2026-12-07).
- The room asks "Dose basis: salt or free base" for every salt project; it blocks the send until a person chooses (owner, 2026-12-07; T25).
- A "> X mg/mL" solubility is used, labelled as a lower bound, only when the dose number at the bound is ≤ 1; otherwise the send blocks until a person decides (owner approved, 2026-12-07; T26).
- A pKa whose own words state no type takes the type its file's sentence states, flagged "check it"; a quote with no type stays Missing and is asked (owner approved, 2026-12-07; T27).
- P6 and its follow-up decisions (`docs/plans/2026-12-04-p6-owner-decisions.md`).
- Only real PK-Sim results count; locked files need the owner's approval (`CLAUDE.md`).

## Parked (come back one at a time, after the focus is done)
- `docs/deferred/2026-12-04-brief-writers-and-room-send.md`: items 4 to 9 (A1's extraction split, "As on Start", P23
  leftovers, one-journey P7/P8/P13, PR #172, the partial stages S3/SM/S6/S7).
- `docs/deferred/2026-12-04-counts-fasting-literature.md`: its 10 items.
- The validation set's open items: G3, R8, G2, R1 (`validation/FINDINGS.md`).
- The PK-Sim submission package report: `4858ae4` on `claude/focused-clarke-7dq61v`, not merged.

## Done (newest first, one line each)
- 2026-12-07: T3, validation project 1 through the web app on the Mac's Docker PK-Sim: signed MAP, campaign to S2 (perm.intestinal fitted on PK-Sim), aborted for the salt dose; 6 MUST, 17 SHOULD, 4 PARK in `validation/walkthroughs/2026-12-07-project-1-docker.md`.
- 2026-12-07: T22, dissolution runs split by surfactant (0 % vs 0.5 % SLS), pH shift with its stages, batch kind or stability time point now land as their own profiles; the template has the five columns; verified on `main` (`15af321`, CI green).
- 2026-12-06: T13, dissolution split into one profile per distinct condition (surfactant, batch kind, stability time point; a pH shift stays one profile with its stages), each with its dimensions and its Formulation; profile rule approved by you and merged (PR #226).
- 2026-12-06: T20, `pbpk_domain/slots/metadata.yaml` added to the locked files (SME), the owner's decision on PR #222 (PR #224).
- 2026-12-06: T8, the split dimensions (`pbpk_domain.slots.metadata`, UNVERIFIED 0.2), approved with changes and merged (PR #222): intake roles map to test/reference/comparator with the original kept; regimen split into dosing_design and dosing_frequency; locking follows in its own PR.
- 2026-12-06: `pbpk_domain/slots/catalog.yaml` added to the locked files (SME), the owner's decision on T7's question.
- 2026-12-06: T7, the slot catalog (`pbpk_domain.slots`, 27 slots, UNVERIFIED 0.1), approved and merged (PR #220).
- 2026-12-05: this tracker, the task protocol and the coordinator skill (workflow Phase A); `CLAUDE.md` starts sessions from this tracker (PR #218).
