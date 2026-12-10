# Admin console refinement Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.
> Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the approved refinements of `/admin` (grouped nav, overview attention list, company tabs, usage group-by,
confirmed sensitive actions, layout fixes) with no lost capability and nothing outside `/admin` changed.

**Architecture:** server-rendered Next.js pages as today; view state in the URL (`?tab=`, `?by=`) through link-based
switches; pure decision logic in a new `lib/admin-console.ts` (no Next imports, so Playwright can test it as the spec
already does for `lib/agent-models`); one client `ConfirmAction` on the kit `Dialog`.

**Tech Stack:** Next.js 16 / React 19, TypeScript, the kit (`components/kit`), Playwright for tests.

**Spec:** `docs/admin-transformation/DESIGN.md`

## Global Constraints
- No API, route, role, step-up, reason or audit change; `docs/api/openapi.json` untouched.
- Only these files change: `apps/web/app/admin/**`, `apps/web/components/admin/**`, `apps/web/app/styles/admin.css`,
  `AdminNav` and the admin labels in `components/shell/SideNav.tsx` / `Breadcrumbs.tsx`, new `apps/web/lib/admin-console.ts`,
  `apps/web/lib/admin.ts`, `apps/web/e2e/admin-console.spec.ts`, docs.
- Colours only from `tokens.css` variables and existing `.banner` / `.chip` classes; no new font, no new dependency.
- Every existing `data-testid` keeps its element and meaning; new ones are added, none removed.
- Non-admins still get the app's 404 at every `/admin` address (the existing e2e test stays green).

## Review Focus
1. The engine read hangs (up to 20 s): the overview's other content renders first; the attention list shows a
   "checking the engine" line, then its result. Pinned in Task 3 (Suspense boundary; checked in the browser).
2. `?tab=` / `?by=` with an unknown value: falls back to the default, never a 404 or blank page. Test in Task 1.
3. A confirmation dialog cancelled: no request is sent and the reason typed stays. Checked in Task 4 in the browser.
4. A company deep link without `?tab=` (from Companies, Usage, Pipeline) opens its Overview tab. Test in Task 1.
5. The costs switch keeps `tab`, `by`, `since` and `tenant_id` when the model changes. Test in Task 1 (`switchHref`).

---

### Task 1: Pure helpers and their tests
**Files:** Create `apps/web/lib/admin-console.ts`; Modify `apps/web/e2e/admin-console.spec.ts`.

**Produces:**
- `type CompanyTab = "overview" | "people" | "settings"`; `companyTab(v?: string): CompanyTab` (default `overview`).
- `type UsageBy = "agent" | "person" | "project" | "company" | "day"`; `usageBy(v?: string): UsageBy` (default `agent`).
- `withQuery(base: string, query: Record<string, string | undefined>): string` (drops empty values).
- `type Attention = { id: string; tone: "err" | "warn"; text: string; href: string; action: string }`.
- `attentionItems(i: { agents?: { enabled: boolean; problem?: string | null } | null; store?: boolean | null;
  keys?: { master_key: boolean; master_problem?: string | null; keys: { provider: string; state: string; test_ok?: boolean | null }[] } | null;
  oidc: boolean }): Attention[]` — rules, in this order: store not readable (err, /admin/system); master key missing or
  not opening (err, /admin/keys); no active AI-service key (warn, /admin/keys; keycloak keys do not count); an active
  key whose last test failed (err, /admin/keys); agents off (warn, /admin/models, text includes the API's problem);
  `oidc` true and no active `keycloak` key (warn, /admin/people).
- `engineAttention(e?: { reachable: boolean; kind: string } | null): Attention | null` — not reachable (err),
  `software-fixture` (warn, "never PBPK results"), other non-`pksim` (warn), else null; href /admin/system.

- [ ] Step 1: tests in the spec: `companyTab("people") === "people"`, `companyTab("x") === "overview"`,
  `companyTab() === "overview"`; `usageBy("day")`, `usageBy("nope") === "agent"`; `withQuery("/admin/usage",
  { by: "day", since: undefined, priced_as: "claude-opus-5-5" }) === "/admin/usage?by=day&priced_as=claude-opus-5-5"`;
  `attentionItems` with everything healthy → `[]`; with master key missing, no keys, agents off, oidc and no keycloak
  key → ids `["master-key", "no-ai-key", "agents-off", "keycloak"]`; a failed active key → `key-test-failed`;
  `engineAttention({reachable:false,kind:"pksim"}).tone === "err"`, fixture → warn, pksim reachable → null.
- [ ] Step 2: run `npx playwright test e2e/admin-console.spec.ts -g "console's"`; expect FAIL (module missing).
- [ ] Step 3: implement `lib/admin-console.ts`.
- [ ] Step 4: re-run; expect PASS. Commit.

### Task 2: Shell and shared parts
**Files:** `components/shell/SideNav.tsx` (`AdminNav` only), `components/admin/AdminParts.tsx`, every
`app/admin/**/page.tsx` header, `app/styles/admin.css`.
- `AdminNav`: groups "Platform administration" (Overview) · "Companies and people" (Companies, People) · "AI agents"
  (Agents and models, Keys, Limits, Usage and cost) · "Operations" (Intake pipeline, System status). Same hrefs/icons.
- Hero eyebrow = the page's nav group; `PricingSwitch` always in Hero `actions` (company, limits, usage pages too);
  `metadata.title` "<Page> · Modeler One" on every page; Models title "Agents and models".
- `PricingSwitch` builds hrefs with `withQuery` (keeps `tab`, `by`, `since`, `tenant_id`).
- `UsageKpis`: "last run" leaves the figure grid, shown as a muted caption below it (`usage-last-run`).
- `USAGE_HEADS`/`UsageCells`: Input and Output become one "Tokens in / out" column.
- New `LinkTabs({ label, items: { id, label, href, testId }[], current })` → `<nav className="tabs page-tabs">` with
  `aria-current="page"` on the current link.
- Inline `style={{…}}` in admin components → utility classes.
- [ ] typecheck green; browser: nav shows four groups, every page header aligned. Commit.

### Task 3: Overview "Needs attention"
**Files:** `app/admin/page.tsx`, `components/admin/Attention.tsx` (new, server components).
- Overview reads `getOverview` and `getKeys` together; `attentionItems({ agents, store, keys, oidc: Boolean(oidcConfig()) })`.
- `<Attention items>` panel "Needs attention" (`admin-attention`): each item a row with a tone chip, text and a link
  (`attention-<id>`). Inside it `<Suspense fallback="Checking the engine…">` an async `EngineAttention` that awaits
  `getSystem()` and renders its item, or "Nothing else needs attention" / "Nothing needs attention" (`attention-clear`).
- Limit warnings banner stays as is.
- [ ] browser on the harness: five items, each link lands on the fixing page; overview content visible before the
  engine line resolves. Commit.

### Task 4: Confirmations
**Files:** `components/admin/Confirm.tsx` (new client), `CompanyAdmin.tsx`, `People.tsx`, `ProviderKeys.tsx`.
- `ConfirmAction({ label, title, consequence, confirmLabel, disabled, danger, busy, onConfirm, testId, className })`:
  the trigger keeps the old test id; the dialog (`${testId}-dialog`) has Cancel and `${testId}-confirm`; Escape cancels.
- Wrap: company disable/enable, person Disable (not Enable), Reset authenticator, New password, key Retire. The reason
  input stays outside the dialog and is unchanged by a cancel.
- [ ] browser: cancel sends nothing (network list), confirm sends the same request as before. Commit.

### Task 5: Company page by responsibility
**Files:** `app/admin/companies/[tenantId]/page.tsx`, `CompanyAdmin.tsx` (danger zone class), `admin.css`.
- `tab = companyTab(searchParams.tab)`; `getPeople(tenantId)` only on the People tab.
- Overview tab: KPIs, Projects table (id under the name, no mid-word wrap), link to its runs. People tab: `People`,
  "What each person used", `GiveProjects`. Settings tab: `FilesGo`, then `CompanyState` in `.danger-zone`
  (`--c-fail-line` border). Disabled banner above the tabs.
- [ ] browser: each tab shows its panels; no clipped column at 1440 px; phone width has no page scroll. Commit.

### Task 6: Usage and pipeline
**Files:** `app/admin/usage/page.tsx`, `app/admin/pipeline/page.tsx`.
- Usage: `by = usageBy(query.by)`; a "Group by" `LinkTabs` and one `UsageTable` for the chosen grouping (keeps its
  test id). Company filter: `<select name="tenant_id">` of "every company" + `by_company` keys + the current one.
  Company cells in the By company table and the runs table link to `/admin/companies/<id>`.
- Pipeline: each company panel's `action` links to its company page.
- [ ] browser: each grouping fits at 1440 px; the filter round-trips. Commit.

### Task 7: Verify, review, record
- [ ] `npm --prefix apps/web run typecheck`, `build`; `npx playwright test e2e/admin-console.spec.ts`; `make test`
  (only to show nothing outside changed: expected unchanged), `make lint`.
- [ ] After-screenshots on the harness, same viewports as the baseline; compare metrics.
- [ ] Independent review (fresh reviewer on the branch diff); fix Critical/Important.
- [ ] Docs: `BASELINE_AUDIT.md`, `NEW_FEATURE_PROPOSALS.md`, `VALIDATION_REPORT.md`, `README.md`; `CHANGELOG.md`
  `[Unreleased]` entry; tracker row. Commit; merge to `main` only with the owner's go-ahead.
