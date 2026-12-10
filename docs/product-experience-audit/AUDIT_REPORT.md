# Modeler One: product and frontend audit, findings and design directions (2026-12-10)

Read-only discovery of the whole product, the web app and the admin console, for the owner to choose what the
frontend becomes next. **No product file was changed.** Nothing is built until the owner selects (section J).

Evidence: `findings/A_frontend_map.md` (every route), `B_api_ui.md` (197 operations, unused fields, matrix API-01..30),
`C_product_design.md` (product, history, design system), `D_admin.md` (admin, second pass after T62), `E_critique.md`
(independent critique of the concepts); `screenshots/` (baseline at 1440 px on a local copy with the made-up
Exampleamide delivery; stub engine, so no number shown anywhere is a PK-Sim result). Every finding below that the
orchestrator relied on was spot-checked in the code (marked ✓).

## A. Executive assessment

**What the product does well.** The hard parts are right: a regulated sequence (Start → Data → Review & sign → Run)
with server-enforced gates, step-up signatures and an audit chain; "agents propose, code checks, a person decides";
values carried with their file, page and line; a coherent Graphite design language (`tokens.css` with contrast
ratios written next to each colour) and a strong shell (sidebar with step states, breadcrumbs, ⌘K). The admin console
after T62 is clean and every endpoint has a screen (180 of 197 operations have a web consumer).

**Where the frontend is weaker than the system under it.**
1. **It says things that are not true, in a few places that matter.** Every project shows model risk "medium" on Home,
   Projects, the project header and Run, before anyone rated it (✓ the API's `ProjectCreate.risk` defaults to
   "medium", `write_api.py:59`), while Start says the risk "is never assumed". History says every version names its
   inputs, but no screen reads `derived_from` (API-06). The QA role is told it "has no project access yet" though it
   reads every project of its company (✓ `account/page.tsx:17`, `memberships.py`).
2. **The quick path to a campaign signs a plan nobody saw.** "Run campaign" on the Run page generates a fresh MAP, signs
   it and starts the campaign in one click; its label never says "sign", it shows no `not_evaluable` /
   `application_problems` first, and it drops the model system (`system_uri`, `system_sha256`) that `campaign:prepare`
   returns, so a multi-compound (DDI) project would start as one compound (✓ `RunCampaignButton.tsx:31-56`; it is the
   web's only campaign-start call). The signature still needs step-up on the server (✓ `signatures_api.py:36`), **but
   it goes through `/signatures`, which checks project membership and not the MIDD-lead (`modeler-reviewer`) role that
   `plan:sign` requires (✓ `plan_api.py:79,606`)**: a curator who owns the project can approve their own MAP this way
   (meaning "Approved", record type `map_approval`, ✓ `lib/writes.ts:18`). Found by the independent critique.
3. **It repeats itself where it should decide once.** Start's 13 blockers appear on Start (each twice: the value and a
   red warning), on Inputs (a paragraph banner), Review & sign and Run; "what waits on me" is on seven surfaces with two
   different counts; step 2 has two pages, three names ("Data", "Data room", "Inputs") and four ways to add files
   feeding three intakes (A §1-5). This is the transitional state of the T18 move into the Data room, which the owner
   already decided.
4. **Internal language leaks into the interface.** "every required slot filled (slot-first decision 3)", "Draft with
   A5", "Run the campaign (P6)", "Prediction (S6)", `artifact.create`, `…/main@v1` and hashes in Recent activity.
5. **Editable means "your role may", not "you may here".** Write controls show for curators who don't own the project
   and for viewers, then fail with 403 (API-08, A §8).
6. **Sizes:** the Data room report page is 46,696 px and 9,859 words; Start 3,390 px with 38 buttons; the Data room
   3,666 px with 63 buttons; Admin › Agents and models 5,144 px with 82 buttons.

**The greatest opportunities** are frontend-only: say only what is true (A1, A2), decide once and show it once (A3),
make the source and the signer of every value visible where the value is (the product's core promise), and finish
the admin console's second pass. Backend work is needed only for an audit viewer, sessions, a company administrator
role and acceptance criteria on the campaign record (section I).

## B. Backend intelligence the frontend underuses (all frontend-only unless marked)
| Data already returned | Where it is | Today | Proposal |
|---|---|---|---|
| Signature register `chain_verifies` | `GET /signatures` | not read; the audit-chain chip shows on the Signatures tab | its own chip (API-01) |
| Audit `before`/`after`, `first_broken_index` | `GET /audit` | not rendered | expandable row; "broken at event n" (API-11/12) |
| Artifact `derived_from` | `GET /artifacts` | not read | "Made from" on History › Versions (API-06) |
| Evidence `grade_reason`, `grade_rubric`, `conversion`, `decided_by/at` | `GET /evidence` | "grade X" only | why, rubric version, conversion, who accepted when (API-07/13/14) |
| `campaign:prepare` `not_evaluable`, `application_problems`, system fields | prepare | ignored | shown before signing; system passed on (API-02/03) |
| Campaign `notReal`, `notEvaluable`; project `exploratory` | campaign, project | counts only / never | which studies; an "Exploratory" chip (API-05/09) |
| `unreadable` escalations and campaigns | lists | dropped | "n cannot be read" rows (API-10/19) |
| Members `you_change_it` | members | Settings and Members only | gate every write control (API-08) |
| Admin: `keys.due`, `paid.paused_runs`, grants' `in_force/expires/basis/by/at`, `warn_at`, `paid.history`, `run_id`, preset `missing_keys`, `ModelChoice.tools` | admin reads | ignored or hard-coded | attention items, setting histories, citable runs (D §4) |
| Unused capabilities: requirement override, `/m15/validate`, `/model-versions/preview`, `dataroom/import-existing` | writes/checks | no screen | Plan › Credibility check; preview build; "Open in the Data room" (API-22/23/25) |

## C. UI/UX inefficiencies (evidence: screenshots, `A_frontend_map.md`)
- **Repetition:** the blocker list (5 pages; twice per field on Start); "Confirm the brief" three times on Overview;
  the Data room Overview repeats its own section rail as a "Sections" list; Admin System status repeats Keys and Models
  and its items link to a page with no actions (D §3).
- **Hierarchy:** Overview gives ~40 % of its height to raw audit rows; Inputs stacks two banners (one a 4-line
  paragraph of blockers) above its work; Run and Review & sign mix 760 px and full-width cards.
- **Misleading or unsupported:** assumed risk; one-click signing; provenance claim; QA copy; hard-coded fold limits
  (1.25/1.5/2) that copy an UNVERIFIED ruleset and omit `min_fraction_within` and the DDI limits (✓
  `campaigns/[campaignId]/page.tsx:73`); a paid Data room run starts without the cost question if the estimate fails
  (API-17); "tools ✓" hard-coded in Admin (✓ `AgentModels.tsx:114`).
- **Discoverability:** step 2's two pages; the campaign page drops the project's sidebar; Help opens with `ssh
  adt-server` deployment steps for every role (✓ it renders `docs/USING_THE_TOOL.md`); no first-run guidance; buttons
  disabled until a reason is typed, with no hint (~10 places).
- **Consistency (design system debt, C §3):** 421 literal font sizes vs 19 token uses; ~1,295 literal spacings vs 90
  token uses; five status vocabularies; the Data room is a parallel system (150 `dr-` classes, its own chips and plot);
  75 raw `<table>` vs 25 kit tables; three chart implementations, one with an 8-colour palette outside the validated
  three; a legacy alias layer still holding the old Apple verdict colours.
- **Accessibility (measured):** visible 2 px focus outline on every tab stop checked; no sideways scroll at 390 px on
  the five pages checked; light theme only (dark mode was dropped by the owner); no screen-reader pass done.

## D. Improvement register
Class per the brief §10.1. "Gate" = needs the owner's approval beyond the design choice (science-visible behaviour,
a signature flow, or an SME-governed value). Priority H/M/L. All frontend-only unless "Backend" says otherwise.

| ID | Class | Current → proposed | Users | Pri | Size | Gate | Backend |
|---|---|---|---|---|---|---|---|
| R01 | Correct | Assumed "medium" risk → the rated tier (brief/plan) or "not rated" on Home, Projects, header, Run | all | H | S | — | default should go (I-1) |
| R02 | Correct | One-click Run signs an unseen MAP, without the reviewer role → "Sign and run" opens Review & sign with prepare's problems listed; only `plan:sign` signs | signer | **H, first** | M | yes (signature flow) | role check on `/signatures` (I-0) |
| R03 | Correct | Campaign start drops `system_uri`/`system_sha256` → pass them on | modeller | H | S | yes (what a campaign runs on) | — |
| R04 | Correct | Fold limits hard-coded → label "ruleset 2026.2-draft, UNVERIFIED" now; read from the record later | reviewer | H | S | SME values | I-2 |
| R05 | Correct | History's provenance claim → show `derived_from`; signature-chain chip | QA | H | M | — | — |
| R06 | Correct | Write controls by role → by `you_change_it`; read-only cue on Start, Data room, Inputs, Run | curator, viewer | H | M | — | — |
| R07 | Correct | Silent drops (escalations, campaigns, archived, cost estimate) → named problems; ask before a paid run of unknown cost | all | H | S | — | — |
| R08 | Correct | QA and "Admin → People" copy; Help for every role → role-true copy; Help filtered by role, deploy steps out of the user guide | new users | M | S | docs split | — |
| R09 | Consolidate | Blocker lists on 5 pages → one readiness strip (C02) fed by the API's readiness | modeller | H | M | — | — |
| R10 | Consolidate | Step 2's names and entry points → "Data room" everywhere; links land in the room (completes T18c, option b) | modeller | H | M | T18c parity | — |
| R11 | Consolidate | Four "Add data" intakes → one dialog naming where files go | modeller | M | M | — | — |
| R12 | Simplify | Start's double warnings → one state per field | modeller | M | S | — | — |
| R13 | Refine | Internal codes in labels → plain names (agents, stages, audit actions as sentences) | all | M | S | keep exact status words | — |
| R14 | Refine | Overview: one primary action, activity as 5 sentences, raw record behind a link | modeller | M | S | — | — |
| R15 | Expose | Evidence grade reason, rubric, conversion, who accepted when | reviewer | M | S | blinding respected | — |
| R16 | Expose | Test-data studies by name; "Exploratory" chip | reviewer | M | S | — | — |
| R17 | Expose | Requirement override, M15 validate, model preview, import-existing | curator | L | M | — | — |
| R18 | Reorganize | Campaign page keeps its project's sidebar | modeller | M | S | — | — |
| R19 | Refine | Disabled buttons say what they wait for (reason, role, step) | all | M | S | — | — |
| R20 | Refine | Data room report (46,696 px) → per-section pages or collapsed sections with an outline | reviewer | M | M | — | — |
| R22 | Correct | Fixture, stub-engine, exploratory and test-only labels beside every number they qualify (C34) | reviewer | H | S | — | — |
| R23 | Gate | Every new surface renders through the D-15 blinding masks; a test per surface (C35) | reviewer | H | S | — | — |
| R24 | Refine | Accepting a suggested slot value records no reason (`slots_api.py:184`): say so on the button; no one-key accept for anything else | modeller | M | S | — | — |
| R21 | Refine (foundation) | Tokens for type and space; one status vocabulary; Data room onto the kit; kit tables; one chart component | — | M | L | — | — |
| A01 | Consolidate | Admin overview: keys due and limit warnings into Needs attention now; health chips; System → Diagnostics. Paused runs and expiring grants come from reads that each write an admin look event into the company's chain: wait for an attention summary (C26) | owner | H | S | audit semantics | I-8 |
| A02 | Correct | Make active (retires a key), presets and Switch every agent, Give projects (owner pre-ticked), file permissions → confirmed, naming scope and egress | owner | H | S | — | — |
| A03 | Correct | Canned reason "one-click switch" → a suggestion the person confirms | owner | H | S | — | — |
| A04 | Refine | People: routine vs destructive separated; reason typed in the dialog; danger buttons in danger dialogs (C27) | owner | H | M | — | — |
| A05 | Refine | Agents and models page (5,144 px, 82 buttons) → table + side panel, one form (C29 / D option A) | owner | H | M | — | — |
| A06 | Reorganize | Links: People → company; company → limits, pipeline; usage → project names and run ids; company crumb by name | owner | M | S | — | — |
| A07 | Expose | Setting histories (paid cap, grants with basis/by/at, expired grants), `warn_at` instead of 80 %, `missing_keys` names | owner | M | S | — | — |
| A08 | Correct | System page logs an "overview" view; Companies logged as overview; Keys/Agents/System looks unrecorded | owner | L | S | audit semantics | I-6 |
| A09 | Expose | CSV export of people and usage (data already returned) | owner | L | S | — | — |
| A10 | Propose | Audit viewer, sessions / force sign-out, access review, company administrator role, single-project transfer | owner | — | — | product decision | I-3..5 |

## E. Admin console (highest-weighted area)
State: T62 (grouped nav, Needs attention, company tabs, usage by one grouping, five confirmations) was merged into
`main` during this audit by its own session (`74fa252e`, tracker row T63; `make test` recorded in its validation
report). This second pass builds on it.
- **Strengths kept:** server-side role gate with a 404 for others; 24 of 26 writes need step-up + reason + audit; URL
  tabs; no inline styles; 57 API tests.
- **Second-pass problems (D):** overlapping status surfaces (A01); four unconfirmed high-consequence actions and a
  canned reason (A02/A03); one Why field shared by Save, Disable, Reset and New password (A04); the Agents page (A05);
  "People" counts two different things (signed-in members vs Keycloak accounts) and Company › People shows the same
  people in two tables; missing links (A06); hidden fields (A07); audit look-events mislabelled (A08).
- **Platform vs company administration:** there is no company administrator; inside a company the project owner
  administers members and archiving; everything company-wide is the platform owner's. The UI does not say this
  anywhere a person would look (copy fix R08; the role itself is A10).
- **Directions:** C26 operations cockpit (its paused-runs and grants items wait on I-8), C27 objects with a side panel, C29 current → change → history, C28 company as
  the hub (element), C30 agents × models matrix (alternative; batch save is a behaviour change), C31 governance centre
  (backend-blocked). The gallery's fourth screen shows C26 + C27 together.

## F. Design concept gallery
`gallery/index.html` (open in a browser; standalone, no network, synthetic data): 40 directions in 14 families with
wireframes, a side panel per direction with its full specification and scores, four higher-fidelity screens and the
comparison matrix. The catalogue with every field is `DESIGN_CONCEPTS.md`, generated from `gallery/concepts.py`.
33 were generated first and 7 added from the independent critique (C34–C40). Why not 50: past these, further variations changed styling rather than structure (the brief's own test for a
distinct direction).

## G. Shortlist and recommendation
The independent critique (`findings/E_critique.md`) changed this section; its claims were checked in the code before
being taken (two of its points were wrong and are not used: `main` is pushed, and who accepted a value is in the
evidence response).
- **Correctness items, outside any choice or score:** R01–R08, R22–R24, A02, A03 (C34 labels, C35 blinding, C36
  role-honest controls, C40 unsigned rules on results).
- **Core (in any direction):** C01, C02, C05 (already decided: T18c), C17, C18, C21, C32, C39.
- **Shortlist (the choices):** product C08 provenance panel, C11 three-pane workbench, C15 dossier view, C37 escalation
  as a reading, C38 what changed since signing; admin C26, C27, C29.
- **Removed after the critique:** C06 project cockpit (conflicts with the approved OJ1(a): the Overview is retired and
  the project opens on the Data room); every four-step layout follows OJ6(a)'s three steps instead.
- **Hybrids:** H1 Truthful and decided once; H2 Verification workbench (H1 + C11, C10); H3 Reviewer-led (H1 + C15,
  C16, C37, C38).
- **Recommendation (the owner decides):** H1 now, with C38 and C37 from H3 as the next slice; admin C27 + C29 now and
  C26 once an attention summary exists. C11 after T30 shows a real delivery's volume. Without the admin weight the
  ranking's top five are C18, C29, C02, C05, C27 (`DESIGN_CONCEPTS.md`, bias check): the recommendation holds either way.

## H. Implementation roadmap (after selection)
| Slice | Content | Preserve | Tests |
|---|---|---|---|
| 0 | Branch from `origin/main` (T63 already merged); re-take the baseline if the web app moved | everything | full suite |
| 1 Truth | R02 + I-0 first (gated), R01, R03 (gated), R05–R08, R16, R22–R24, A02, A03 | all routes and endpoints | new e2e per item; existing specs green |
| 2 Sign | R02 (gated), C18 | step-up, signature meaning, audit | `dataroom-to-map.spec.ts`, plan specs, a new "sign and run" spec |
| 3 Decide once | R09, R10 (T18c), R12, R13, R14, R19 | every blocker still reachable | `data-plan`, `dataroom-*`, `start-*`, `inputs-*` specs |
| 4 Admin | A01, A04, A05, A06, A07, A09 | 28 endpoints, step-up, reasons | `admin-console.spec.ts` + new admin fixture |
| 5 Provenance | C08 panel, R15, R05 versions | source links, blinding (D-15) | `inputs-cite-client-file`, `blinding`, `dataroom-blinded` |
| 6 Foundation | R21 (tokens, one status vocabulary, kit tables, one chart) | Graphite values unchanged | visual before/after, `inputs-a11y.spec.ts` |
| later | C11 workbench, C15 dossier, R20, R11, R17 | | |
Each slice: allowlist check (`PROTECTED_SYSTEM_MANIFEST.md`), typecheck, build, lint, `make test`, the e2e specs
named, before/after screenshots, protected-file comparison, a CHANGELOG entry and its tracker row.

## I. Backend findings: recommendations only (nothing changed)
0. **`POST /projects/{id}/signatures` signs any record type for any project member with step-up; a MAP approval
   there skips the MIDD-lead role that `plan:sign` enforces.** Check the role per `record_type` (the auth area is
   locked: its own PR with the owner's approval). Highest priority.
1. `ProjectCreate.risk` defaults to "medium" (`write_api.py:59`) and the project list returns it as `risk`; it
   contradicts "model risk is never assumed". Return the rated tier (or null) in the project list.
2. Acceptance criteria are not on the campaign record, so the web copies the SME ruleset; put tier, criteria, ruleset
   version and its UNVERIFIED state on the campaign (API-04).
3. Audit viewer over the owner's and companies' chains (P1), with chain verification per company.
4. Sessions and force sign-out (disabling a company or person waits for token expiry), last sign-in, security events,
   access review with sign-off.
5. A company administrator role; single-project ownership transfer; a list of people disabled with their company and of
   paused runs.
6. Admin look-events: System and Companies log as "overview"; Keys, Agents, System looks unrecorded (A08).
7. One-call lineage (value → CPF → snapshot → campaign → verdict) for C16.
8. An admin attention summary (paused runs, expiring grants, disabled companies) that does not write a look event into
   each company's chain; today the overview would have to read limits and every company to show them.

## J. Decisions for the owner
1. **Direction:** H1, H2, H3, a custom combination, or single items from the register.
2. **Admin direction:** C26 + C27 + C29 (recommended), or with C28 / C30.
3. **Gated items** to approve individually: I-0 + R02 (the signing path and its role check: recommended first), R03 (model system passed to campaigns: arguably a bug
   fix that should not wait for the redesign), R04 interim label, R08 Help split (a docs change), A08 (audit semantics).
4. **Order:** whether this work waits behind the tracker's current focus (T18c, T30).
5. **Backend recommendations** (section I) to turn into tasks, or not.
6. **Enforcement:** whether to add the allowlist hook proposed in `PROTECTED_SYSTEM_MANIFEST.md`.
