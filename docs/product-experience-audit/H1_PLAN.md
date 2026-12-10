# H1 "Truthful and decided once": implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task by task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the web app and admin console say only what is true, show each decision once, and keep every capability,
check and route, within the owner's Graphite look.

**Architecture:** frontend-only changes inside the allowlist of `PROTECTED_SYSTEM_MANIFEST.md`, in five slices, one
branch and PR each, from `origin/main`. Presentation logic goes in small pure modules under `apps/web/lib/` with pure
Playwright tests (the `admin-console.spec.ts` pattern); pages and components consume them.

**Tech stack:** Next.js 16 server and client components, the kit (`components/kit`), `tokens.css`, Playwright (pure tests
and browser flows on the stub engine), pytest for the architecture tests.

**Spec:** `AUDIT_REPORT.md` (register rows R01–R24, A02–A07, section G, H1) and `DESIGN_CONCEPTS.md` (C01, C02, C08,
C17, C21, C27, C29, C32, C34–C36, C39, C40). Owner decisions 2026-12-10: H1 approved; gated items R03 (done in T64),
R04 (label only), R08 (Help split) approved; **A08 (admin look events) not approved: out of scope**. Already done in
T64 (PR #239): R02, R03, C18's signing path.

## Global constraints
- Change only allowlisted files: `apps/web/app/**` pages and styles, `apps/web/components/**` (not `StepUpDialog`'s calls),
  presentation helpers in `apps/web/lib/`, `apps/web/e2e/**`, `CHANGELOG.md`, `docs/plans/TRACKER.md`; R08 also
  `docs/USING_THE_TOOL.md` and a new `docs/runbooks/RUNNING_THE_SERVER.md`.
- No API, route, redirect, OpenAPI, locked-file, ruleset, dependency or token-value change. Colours only from `tokens.css`.
- Same endpoints, request bodies, reasons, step-up and confirmations; a new confirmation may be added, never removed.
- The owner's exact status words stay (`lib/words.ts` `STATUS_WORD`); "UNVERIFIED" is never hidden or shortened.
- Three steps per OJ6(a) and the Overview retired per OJ1(a) are approved but not built: do not build against them, and
  add nothing to the Overview that has no home in the Data room's Overview section.
- Blinded studies (D-15): every new surface renders values through the existing masks (`components/delivery/ValueSource.tsx`,
  `kit/SourcePeek.tsx`); a blinded value never appears in a sentence, tooltip or diff.
- Every commit: a CHANGELOG entry under `[Unreleased]`; each slice: its row in `docs/plans/UX_TRACKER.md` (UX numbers given when the owner approves; never T-numbers, never `TRACKER.md`); typecheck, build, `make lint`,
  `make test` (the 11 known Mac failures named, nothing else), the named e2e specs, before/after screenshots.
- Pure tests run with a config that starts no server (a temporary `pure.config.tmp.ts`, `testDir: "./e2e"`, never
  committed); browser flows with `PLAYWRIGHT_CHROMIUM_EXECUTABLE` set to the installed Chrome.

## Review focus (inputs no task's happy path exercises)
1. A project whose questions carry different `modelRisk` values, or whose rating was made on Start but not copied to
   `questions[].modelRisk`: the badge shows the highest rated tier, and never "not rated" for a rated project (Task 1
   step 1 checks the Start → question path on the harness before anything else).
2. A blinded study in an audit sentence, a before → after diff or the value panel: masked, with the reason (Tasks 4, 11, 19).
3. A curator who does not own the project, a viewer, a QA person: a read-only cue and no write button that ends in 403 (Task 6).
4. A failed read (escalations, campaigns, members, me): named as a problem, never shown as zero, empty or "not archived" (Tasks 5, 6).
5. 390 px and keyboard only on every new panel and dialog: no sideways scroll, focus returns to the opener (Tasks 9, 17, 18, 19).

---

## Slice 1: Truth (branch `ux-truth`)

### Task 1 (UX-04): The risk a person rated (R01)
**Files:** create `apps/web/lib/rated-risk.ts`; modify `components/projects/ProjectsTable.tsx:73`,
`components/portfolio/ProjectCards.tsx:18,77`, `components/portfolio/Home.tsx:32,78-79`,
`app/projects/[projectId]/page.tsx:55`, `app/projects/[projectId]/campaigns/page.tsx:53`; test `e2e/rated-risk.spec.ts`.
**Interfaces:** produces `ratedRisk(p: { questions?: { modelRisk?: string | null }[] }): "low" | "medium" | "high" | null`
(the highest of the questions' `modelRisk`, null when none). Never reads `ProjectRecord.risk` (the API's assumed default).
- [ ] Step 1: on a local harness (API with `MODELER_DEV_AUTH=1`, a scratch read root), rate a project on Start and read
  `GET /api/v1/projects`: record whether `questions[].modelRisk` carries the rating. If it does not, stop and tell the
  owner: the lists then need backend I-1, and only the project header (from `GET /brief`) can be fixed in this task.
- [ ] Step 2: write `e2e/rated-risk.spec.ts`: `ratedRisk({ questions: [] })` → null; `[{ modelRisk: "low" }, { modelRisk: "high" }]`
  → "high"; `[{ modelRisk: null }]` → null; `{ questions: undefined }` → null.
- [ ] Step 3: run it; expect "Cannot find module '../lib/rated-risk'".
- [ ] Step 4: implement; replace every `p.risk` / `project.risk` above with `ratedRisk(...)` (`RiskBadge` already says
  "not rated" for null); the Home panel counts rated and not-rated projects; the "High risk" filter uses `ratedRisk`.
- [ ] Step 5: run the spec and `e2e/dashboard.spec.ts`; expect pass. Commit "Rated risk only: no assumed medium (R01)".

### Task 2 (UX-05): Exploratory and test-only, named (R16, C34)
**Files:** `app/projects/[projectId]/page.tsx` (header), `components/projects/ProjectsTable.tsx` (name cell),
`app/campaigns/[campaignId]/page.tsx:76,114-119`; test: extend `e2e/campaign-monitor.spec.ts` (the illustrative test).
- [ ] Step 1: in the illustrative test add `expect(page.getByTestId("real-data-warning")).toContainText(<the template's
  study id>)` and, on the project page, `expect(page.getByTestId("exploratory-chip")).toBeVisible()`.
- [ ] Step 2: run; expect both to fail.
- [ ] Step 3: a chip `<span className="chip" data-testid="exploratory-chip">Exploratory</span>` when `project.exploratory`;
  under the TEST ONLY banner, `realData[stage].notReal` and `notEvaluable` study ids by stage.
- [ ] Step 4: run; pass. Commit "Exploratory projects and test-only studies named (R16)".
- [ ] Step 5 (R22): find where a campaign records the engine it ran on (`grep -rn "engine" apps/web/lib/api-types.ts` for
  the campaign schemas). If a field names the stub or analytical fixture, show "software fixture, not a PK-Sim result"
  beside the campaign's verdicts and in the campaign lists, with a test on the stub-engine run; if no field exists, add
  the gap to `AUDIT_REPORT.md` §I and do nothing else.

### Task 3 (UX-06): Where the fold limits come from (R04, label only)
**Files:** `app/campaigns/[campaignId]/page.tsx:72-73` and where `foldLimit` renders; test: the illustrative test expects
"UNVERIFIED" beside the limit.
- [ ] Steps: test fails → add after the limit "from the acceptance ruleset, UNVERIFIED until the SME signs it", linking to
  `/projects/{id}/plan`, and the same words beside each verdict judged by those limits (C40) → pass → commit
  "Fold limits and verdicts say their source (R04, C40)". The values do not change.

### Task 4 (UX-07): History says only what it shows (R05, C17 part)
**Files:** `app/projects/[projectId]/history/page.tsx:76-85`, `components/records/HistoryTables.tsx:17-31`; test: extend
`e2e/records.spec.ts`.
**Interfaces:** consumes `GET /signatures` `chain_verifies`, `GET /audit` `first_broken_index` and events' `before`/`after`,
`GET /artifacts` `derived_from`.
- [ ] Step 1: tests: the Signatures tab shows `data-testid="signature-chain"` with "verifies"; the Versions tab shows a
  "Made from" cell; an audit row expands to its before → after.
- [ ] Step 2: run; fail. Step 3: implement (a chip per chain, each named; "broken at event n" when `first_broken_index`
  is set; before/after through the blinding mask; the page's claim drops when a version's `derived_from` is empty).
- [ ] Step 4: pass; commit "History: both chains, what each version was made from (R05)".

### Task 5 (UX-08): Failed reads are named (R07)
**Files:** `lib/reads.ts:34-37,74-76,99-101`, `app/projects/[projectId]/page.tsx:21,42`, `components/dataroom/Intake.tsx:149-156`;
create `lib/estimate.ts`; tests `e2e/estimate.spec.ts` (pure) and an extended `e2e/dashboard-partial.spec.ts`.
**Interfaces:** `getEscalations`/`getCampaigns` return `{ data, problem, unreadable: number }`; `getArchived` returns
`{ archived: boolean | null, problem }`; `estimateGate(e: { usd?: number } | null, failed: boolean): "ask-known" | "ask-unknown"`.
- [ ] Steps: pure test `estimateGate(null, true)` → "ask-unknown" fails → implement; the paid run asks "The cost could not
  be estimated: start anyway?" instead of starting → the partial-failure spec asserts "n escalations cannot be read" →
  pass → commit "Failed reads and an unknown cost are said, not hidden (R07)".

### Task 6 (UX-09): Controls a person may use (R06, C36)
**Files:** create `lib/may-change.ts`, `components/kit/ReadOnlyNotice.tsx`; use on `app/projects/[projectId]/start/page.tsx`,
`dataroom/page.tsx`, `inputs/page.tsx`, `campaigns/page.tsx`; test `e2e/may-change.spec.ts` (pure).
**Interfaces:** `mayChange(members: { you_change_it?: boolean } | null, roles: string[] | null, problem: boolean):
"yes" | "no" | "unknown"` (unknown on a failed read: controls stay and the API decides, as `PlanCanvas.tsx:237` does);
`<ReadOnlyNotice ownerName={string | null} />`.
- [ ] Steps: pure tests (owner → yes; member without `you_change_it` → no; viewer roles only → no; failed read → unknown)
  fail → implement → the four pages show the notice and disable their primary write buttons on "no" (a reviewer still
  signs on Review & sign) → pass → commit "A read-only cue where a person may not change the project (R06)".

### Task 7 (UX-10): Copy that matches the roles; Help by role (R08, approved)
**Files:** `app/account/page.tsx:17`, `app/no-access/page.tsx`, `app/help/page.tsx`; create `lib/help-sections.ts`;
`docs/USING_THE_TOOL.md` (sections 1, 2 and the server steps of 6b/6c move to a new `docs/runbooks/RUNNING_THE_SERVER.md`,
linked from Help for admins); test: extend `e2e/auth-pages.spec.ts`.
**Interfaces:** `helpSections(markdown: string, roles: string[]): string` (drops sections marked `<!-- admin -->` for non-admins).
- [ ] Steps: tests (the QA account text says it reads every project of its company; non-admin Help has no "ssh") fail →
  implement → pass → commit "Role-true copy; Help for the person reading it (R08)".

### Task 8 (UX-11): Accepting a suggested value says what it records (R24)
**Files:** `components/dataroom/SlotMap.tsx` (the Accept button); test: extend `e2e/dataroom.spec.ts`.
- [ ] Steps: test expects the button's accessible description "accepts the suggested value; no reason is recorded" →
  fail → add it (and no keyboard accept for any other option) → pass → commit.

## Slice 2: Decide once (branch `ux-decide-once`)

### Task 9 (UX-12): One readiness strip (C02, R09)
**Files:** `components/kit/StepBlocked.tsx`, `components/kit/StepWaiting.tsx`; the Inputs banner listing Start's blockers
(`grep -rn "Start is not finished" apps/web/components`); test: new `e2e/readiness-strip.spec.ts` on the Exampleamide fixture.
**Interfaces:** `<StepBlocked>` renders the count, the first three items and a `<details>` "Show all n"; items keep their links.
- [ ] Steps: test asserts Inputs, Review & sign and Run each show one strip with the same count and no paragraph banner →
  fail → implement → pass at 1440 and 390 px → commit "Blockers shown once, the same everywhere (C02)".

### Task 10 (UX-13): One state per field on Start (R12)
**Files:** `components/start/FieldRow.tsx`; test: extend `e2e/dataroom-to-start.spec.ts`.
- [ ] Steps: test asserts an unset field shows one "not set" and one warning, not both → fail → implement → pass → commit.

### Task 11 (UX-14): Plain words (R13, C17 sentences, C39 one vocabulary)
**Files:** `lib/words.ts`, `components/kit/StatusIndicator.tsx`, `components/records/HistoryTables.tsx`, the overview's
activity; test `e2e/plain-words.spec.ts` (pure).
**Interfaces:** `auditSentence(e: { action: string; actor: string; resource_type: string; resource_id: string }): string`;
`agentName(code: string): string` ("A5" → "the plan agent"); `checkLabel` also strips "(slot-first decision n)".
- [ ] Steps: pure tests (`auditSentence({ action: "dataroom.upload", … })` → "Dev User uploaded …"; an unknown action →
  the action itself, never blank; `agentName("A4")`; `checkLabel("every required slot filled (slot-first decision 3)")` →
  "every required slot filled") fail → implement; replace "Draft with A5", "Run the campaign (P6)", "Prediction (S6)" →
  pass → commit "Plain words for codes (R13)".

### Task 12 (UX-15): The overview's one primary action (R14)
**Files:** `app/projects/[projectId]/page.tsx`; test: extend `e2e/dashboard.spec.ts`.
- [ ] Steps: test asserts one primary action and five activity sentences with a "Raw record" link → fail → implement
  (nothing the room's Overview could not hold, OJ1(a)) → pass → commit.

### Task 13 (UX-16): Disabled buttons say why (R19)
**Files:** the kit button (a `why` prop rendered as `aria-describedby` text); the ~10 places in
`findings/A_frontend_map.md` §5; test: one browser assertion per page touched.
- [ ] Steps: test expects the Send button's description "Pick why now first" → fail → implement → pass → commit.

### Task 14 (UX-17): A campaign keeps its project (R18)
**Files:** `components/shell/SideNav.tsx:97`, `components/shell/Breadcrumbs.tsx:50`; test: extend `e2e/campaign-tabs.spec.ts`.
- [ ] Steps: test expects the project's nav on `/campaigns/{id}` → fail → implement (the project from the campaign read the
  crumbs already make) → pass → commit.

## Slice 3: Admin (branch `ux-admin`)
Browser checks run on the admin harness of `docs/admin-transformation/README.md` (a test verifier holding `modeler-admin`,
a scratch read root); the repo's admin e2e stays the 404 test plus pure tests.

### Task 15 (UX-18): Danger dialogs with the reason inside (C27 base)
**Files:** `components/admin/Confirm.tsx:12,25`; test: pure tests in `e2e/admin-console.spec.ts`.
**Interfaces:** `ConfirmAction` gains `tone?: "danger"` (a `btn danger` button, `--c-fail` tokens only) and
`reason?: { value: string; onChange(v: string): void }` (the kit `Reason` inside the dialog; Confirm disabled while empty).
- [ ] Steps: test fails → implement → pass → commit.

### Task 16 (UX-19): Confirm every high-consequence action (A02) and no canned reason (A03)
**Files:** `components/admin/ProviderKeys.tsx:90-103` (Make active), `components/admin/AgentModels.tsx:25` (presets, Switch
every agent), `components/admin/GiveProjects.tsx:20,62-64` (owner unticked by default), `components/admin/FilesGo.tsx`;
create `lib/admin-consequence.ts`; test: pure tests in `e2e/admin-console.spec.ts`.
**Interfaces:** `makeActiveConsequence(current: string | null)`, `switchAllConsequence(n: number, services: string[])`,
`filesGoConsequence(services: string[])` → sentences naming the scope and where client files go.
- [ ] Steps: pure tests on the sentences fail → implement; "one-click switch" becomes a chip that fills the reason and
  still needs Confirm → pass → harness check of each dialog (Escape sends nothing) → commit.

### Task 17 (UX-20): People and keys as rows with a side panel (C27)
**Files:** `components/admin/People.tsx:126-155,247`, `components/admin/ProviderKeys.tsx`; kit `SidePanel`.
- [ ] Steps: a harness pass first lists today's actions per person and key (the preservation list) → implement: a row
  opens the panel with facts, history, routine actions, then a danger section (Disable, Reset authenticator, New
  password, Retire), each through Task 15's dialog; company names link to their page (A06) → every action on the list
  found again, Escape and focus checked, 390 px → commit.

### Task 18 (UX-21): Settings as current → change → history; Agents and models shorter (C29, P4 option A)
**Files:** `components/admin/AgentModels.tsx` (one form instead of `:199-235` and `:326-357`), `components/admin/Limits.tsx`,
`app/admin/limits/page.tsx:8` and `components/admin/AdminParts.tsx:142` (`warn_at`, not 80 %), `FilesGo.tsx` (expired
grants with basis, by, at); test: pure tests for any new helper.
- [ ] Steps: a preservation list of the Agents page's actions → implement a table + side panel; `tools ✓` from
  `ModelChoice.tools` → the page under 1,500 px at 1440 with no action lost → commit.

## Slice 4: Provenance (branch `ux-provenance`)

### Task 19 (UX-22): The value panel (C08, limited to fields that exist; R15)
**Files:** create `components/kit/ValuePanel.tsx` (on kit `SidePanel`, reusing `delivery/ValueSource.tsx`'s source and
masking); use on Inputs' value rows (`components/inputs/InputRows.tsx:267-271,442`, `InputsTodo.tsx:62,75`); tests: extend
`e2e/inputs-cite-client-file.spec.ts` and `e2e/inputs-blinded.spec.ts`.
**Interfaces:** `<ValuePanel value={Schema<"EvidenceItem">} onClose={() => void} />` shows the source (file, page, line or
DOI), `decided_by`/`decided_at`, `grade_reason` and `grade_rubric`, `conversion`; no "used by" (the API has none).
- [ ] Steps: tests (the panel names who accepted the value and when; a blinded value shows masked with its reason) fail →
  implement → pass, keyboard and 390 px → commit.

## Slice 5: First use and agents (branch `ux-first-use`)

### Task 20 (UX-23): Empty states that start the work (C32)
**Files:** `components/portfolio/Home.tsx` (no projects: one sentence and "Start from proposal"), `app/error.tsx`,
`app/not-found.tsx` (the "Projects" button goes to `/projects`); test: extend `e2e/shell.spec.ts`.
- [ ] Steps: test on an empty read root fails → implement → pass → commit.

### Task 21 (UX-24): Agents' proposals, one way (C21, first call site)
**Files:** create `components/kit/Proposal.tsx`; use in the Data room's "Needs you" (`components/dataroom/work.tsx`);
names from Task 11's `agentName`; test: extend `e2e/dataroom.spec.ts`.
**Interfaces:** `<Proposal by={string} value={ReactNode} why={string} sources={ReactNode} actions={ReactNode} />`; status
words unchanged.
- [ ] Steps: test expects each suggestion with its source link and the agent's plain name → fail → implement → pass →
  commit. Start and Inputs call sites follow in a later plan, after T18c settles the room.

---

## Out of scope here
C05 (the room as step 2: T18c owns it; Task 9 only reuses the room's links once T18c lands); A08 (not approved); C11 workbench, C15 dossier, C37, C38 (later directions); backend I-1..I-8 and the `map_signed`
project scoping found in T64's review (the owner's decisions); building OJ1(a)/OJ6(a) (their own plan, P14).
