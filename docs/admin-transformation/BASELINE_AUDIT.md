# Admin console: baseline audit, feature inventory and preservation matrix (2026-12-10)

## How the baseline was taken
- Code: `apps/web/app/admin/**`, `apps/web/components/admin/**`, `lib/admin.ts`, `AdminNav` in `SideNav.tsx`, the admin
  crumbs in `Breadcrumbs.tsx`; API: `services/api/src/modeler_api/admin_api.py` (all 28 admin operations).
- Running app: the real API (`modeler_api.main:app`) on a throwaway data directory with synthetic data (2 companies,
  3 projects, 9 agent runs), signed in by a test verifier that holds `modeler-admin` — the technique of
  `services/api/tests/test_admin_api.py`. The development sign-in holds no admin role, so the console cannot be seen
  with it. The harness is a scratch file, not in the repo; no live deployment was touched. Engine: the stub fixture
  (its numbers are never PBPK results; none are shown here).
- Browser: Playwright, 1440×900 and 390×844, full-page screenshots (`screenshots/before-*.jpg`).

## Architecture as found
- Server-rendered Next.js pages; each reads `/api/v1/admin/*` through `serverGet`. A 403 from the API renders the
  app's 404 (`hideUnlessAdmin`), so the console is not disclosed to anyone else; the nav and crumbs show it only when
  `/api/v1/me` says `admin`.
- Writes are client components calling `send(...)`; the API demands a reason and a fresh step-up (`ensure_step_up`)
  on 24 of 26 writes (the two key/agent Tests only record a check) and writes an audit event to the owner's or the
  company's chain. Reads of overview, company, usage, limits, people and pipeline write an `admin.view` event.
- No pagination beyond the usage runs' cap (500) and 50-entry histories. 57 API tests (`test_admin_*.py`); one e2e
  spec (`admin-console.spec.ts`: the non-admin 404 plus pure helpers).

## Baseline measurements (harness, warm dev server)
| Page | Load (ms) | Height (px) | Console errors | Notes |
|---|---:|---:|---:|---|
| Overview | 1224 | 941 | 0 | problems (no master key, agents off, fixture engine) visible only on other pages |
| Companies | 819 | 900 | 0 | |
| Company (acme) | 1096 | 2329 | 0 | 7 panels in one column; projects table clipped at 1440 px; disable unconfirmed |
| People | 762 | 900 | 0 | "not connected to Keycloak" (dev) |
| Usage | 804 | 2560 | 0 | 4 half-width tables hide From cache → Est. cost at 1440 px |
| Models | 839 | 5144 | 0 | 82 buttons; the agents table scrolls sideways |
| Keys | 811 | 900 | 0 | |
| Limits | 734 | 1076 | 0 | |
| Pipeline | 708 | 900 | 0 | no pipeline runs in the harness |
| System | 728 | 1557 | 0 | |
Phone (375 px): no page-level sideways scroll except the overview by 1 px.

## The brief's hypotheses, checked
| Hypothesis | Found |
|---|---|
| Poor IA / flat navigation | Partly: one flat list of 9 links; labels disagree with titles ("Models") |
| Features in the wrong context | Partly: the company page mixes use, accounts, settings and a destructive action in one scroll |
| Cluttered layouts, weak hierarchy | Partly: clipped tables, a timestamp drawn as a KPI figure |
| Incomplete frontend–backend integration | Not found: every endpoint has a UI and every UI control a working endpoint |
| Weak admin/user separation | Not found: server-side role gate, 404 for non-admins, its own nav |
| No design system | Not found: the kit (`components/kit`) and tokens are used throughout |
| Missing safeguards on sensitive actions | Found: 5 actions with a reason and step-up but no confirmation |

## Feature inventory and preservation matrix
Status after: **kept** (unchanged), **improved** (same behaviour, better placement or presentation), **moved**.
Every row was checked in the browser after the change unless noted.

| Feature | Before | After | Backend | Status |
|---|---|---|---|---|
| Overview counters (companies, people, projects, agents) | /admin | /admin | GET overview | kept |
| Limit warnings banner | /admin, /admin/limits | same | GET overview / limits | kept |
| Platform usage KPIs, pricing switch | /admin | /admin; last run as a caption | GET overview | improved |
| Platform facts | /admin | /admin | GET overview | kept |
| What needs attention | not present (spread over Keys, Models, System) | /admin "Needs attention" | GET overview, keys, system | improved (existing reads surfaced) |
| Companies table (sort, filter), Add a company | /admin/companies | same | GET overview, POST companies | kept |
| Company usage KPIs | company page | company ▸ Overview | GET companies/{t} | moved |
| Company projects table | company page | company ▸ Overview (fits at 1440) | GET companies/{t} | moved, improved |
| Company runs link | bottom of company page | Projects panel header | — | moved |
| Company people accounts (Keycloak) | company page | company ▸ People | GET/POST people | moved |
| Use per person | company page | company ▸ People | GET companies/{t} | moved |
| Give a person projects | company page | company ▸ People | POST :give-projects | moved |
| Where its files may go | company page | company ▸ Settings | PUT data-permissions | moved |
| Disable / enable a company | company page | company ▸ Settings, danger zone, confirmed | POST :disable / :enable | moved, improved |
| Disabled banner | company page | above the tabs, linked to Settings | — | improved |
| People: add, list, filter, change roles/company | /admin/people | same | GET/POST people | kept |
| Person disable | one click | confirmed (enable is not) | POST :change | improved |
| Reset authenticator, New password | one click | confirmed | POST :reset | improved (browser-verified: dialog only; Keycloak absent on the harness) |
| Temporary password shown once, not-connected guide, authenticator-off banner | /admin/people | same | — | kept |
| Usage filters, KPIs, runs table, prices note | /admin/usage | same; filter is a list; company links | GET usage | improved |
| Usage by agent / person / project / company / day | 5 tables at once | one table, Group by (?by=) | GET usage | improved |
| Models: presets, switch every agent, failover chain, per-agent model/test/status, history | /admin/models | same (title "Agents and models") | agents endpoints | kept |
| Keys: add, test, make active | /admin/keys | same | keys endpoints | kept |
| Key retire | one click | confirmed | POST :retire | improved |
| Limits: paid cap, set/remove limit, month table, history | /admin/limits | same; switch in header | limits endpoints | kept |
| Pipeline health, all and per company | /admin/pipeline | same; company panels link to the company | GET pipeline | improved (link not seen: no runs on the harness) |
| System status | /admin/system | same | overview, keys, agents, system | kept |
| Nav, breadcrumbs, 404 for non-admins | shell | four nav groups; crumbs unchanged | GET me | improved |
Routes: none added, removed or renamed; `?tab=` and `?by=` are new optional parameters with safe defaults.
