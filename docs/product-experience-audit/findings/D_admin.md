# D. Admin console and company-level administration: second-pass audit (2026-12-10)

Read-only. Branch `admin-console-refinement` at `5abaaefd`. Read first and **not repeated here**:
`docs/admin-transformation/{DESIGN,BASELINE_AUDIT,VALIDATION_REPORT,NEW_FEATURE_PROPOSALS}.md`. Paths are relative to
the repo root. Nothing was run; nothing in the repo was changed.

## 0. Housekeeping found on the way

| # | Finding | Evidence |
|---|---|---|
| 0.1 | **Confirmed: `VALIDATION_REPORT.md` is untracked and its `make test` row holds the literal placeholder `MAKE_TEST_RESULT`.** No `make test` result is recorded anywhere for this branch: the CHANGELOG entry and tracker row T62 cite only the admin e2e spec. The "every result below was run in this session" claim (line 3) therefore doesn't hold for that row. | `docs/admin-transformation/VALIDATION_REPORT.md:13`; `git status` (`??`); `docs/plans/TRACKER.md:93` |
| 0.2 | The **committed** README links that untracked file as the verification record. | `docs/admin-transformation/README.md:11,33` |
| 0.3 | The branch is **5 commits behind `origin/main`** (`origin/main` is not an ancestor of HEAD). The rebase or merge that CLAUDE.md asks for hasn't been done. | `git rev-list --count HEAD..origin/main` = 5 |
| 0.4 | Not run here (read-only brief): `make test`. Its status remains **unknown**. | — |

## 1. Capability map

Legend: **C** = confirmation dialog, **S** = server step-up (`ensure_step_up`, `auth.py:163-169`), **R** = reason
required by the API, **A** = audit event. Chain: *own* = the admin's own tenant chain (`_changed`,
`admin_api.py:343-348`); *co* = the company's chain (`_on_chain`, `admin_api.py:931-936`).

### 1a. Platform owner (`modeler-admin`, every endpoint gated by `require_role`, `admin_api.py:68-69`)

| Page | Capability | Endpoint | C | S | R | A |
|---|---|---|---|---|---|---|
| Overview `/admin` | counters, KPIs, limit banner, attention | GET overview, GET keys, GET system (streamed) | — | — | — | `admin.view overview` (own) only for overview; keys and system reads are not logged |
| Companies | list | GET overview | — | — | — | **logged as `overview`**, not as a Companies look (`app/admin/companies/page.tsx:13`) |
| Companies | add a company | POST companies | no | yes | yes | `admin.company.add` (co) |
| Company ▸ Overview | use, projects | GET companies/{t} | — | — | — | `admin.view company` (co) |
| Company ▸ People | accounts | GET people?tenant_id | — | — | — | `admin.view people` (own) |
| Company ▸ People | add a person | POST people | no | yes | yes | `admin.person.add` (co) |
| Company ▸ People / People | change roles or company | POST people/{id}:change | **no** | yes | yes | `admin.person.change` (co) |
| 〃 | disable / enable | POST :change `enabled` | disable yes, enable no | yes | yes | 〃 |
| 〃 | reset authenticator, new password | POST :reset | yes | yes | yes | `admin.person.reset` (co) |
| Company ▸ People | give projects (+owner) | POST companies/{t}:give-projects | **no** (and `owner` defaults to **true**, `GiveProjects.tsx:20`) | yes | yes | membership and owner events (co) |
| Company ▸ Settings | where files may go | PUT companies/{t}/data-permissions | **no** (a grant sends client files to a cloud service) | yes | yes | `company.data_permissions.set` (co) |
| Company ▸ Settings | disable / enable company | POST :disable / :enable | yes | yes | yes | `admin.company.disable/enable` (co) |
| People | list, filter | GET people | — | — | — | `admin.view people` (own) |
| Agents and models | read | GET agents | — | — | — | **not logged** |
| 〃 | preset (all 10 agents) | POST agents:preset | **no** | yes | **canned** "one-click switch" (`AgentModels.tsx:25,247`) | `admin.agent.set` ×10 (own) |
| 〃 | switch every agent | PUT agents | **no** | yes | yes | `admin.agent.set` ×10 (own) |
| 〃 | failover chain | PUT agent-chain | no | yes | yes | `admin.agent.chain` (own) |
| 〃 | one-click model per agent | PUT agents/{a} | no | yes | **canned** (`AgentModels.tsx:133`) | `admin.agent.set` (own) |
| 〃 | More… (provider, model, effort, fallback) | PUT agents/{a} | no | yes | yes | 〃 |
| 〃 | Test an agent's model | POST agents/{a}:test | — | no | no | none (stored as the row's check, `admin_api.py:622-637`) |
| Keys | read | GET keys | — | — | — | not logged |
| Keys | add / test | POST keys / :test | — | add: yes; test: no | add: yes | `admin.key.add`; test: none |
| Keys | make active | POST :activate | **no**, yet it **retires the current active key** (`platform_settings.py:294-307`) and is allowed on an untested or failed key (`ProviderKeys.tsx:94-97`) | yes | yes | `admin.key.activate` with `retired` (own) |
| Keys | retire | POST :retire | yes | yes | yes | `admin.key.retire` (own) |
| Limits | read; set or remove a limit; paid cap | GET limits; PUT limits; PUT limits/paid | no | yes | yes | view (own); `admin.limit.set/remove`, `admin.paid_cap.set` (own) |
| Usage and cost | read | GET usage | — | — | — | view (own) |
| Intake pipeline | read | GET pipeline | — | — | — | view (own) |
| System status | read | GET overview + keys + agents + system | — | — | — | **each System visit writes a false `admin.view overview`** (`app/admin/system/page.tsx:23` → `admin_api.py:138`) |

The audit pattern is inconsistent. Two of the five write paths on Agents and models satisfy the API's required reason
with a constant string. That contradicts the kit's own Part 11 rule: "the person states why; the page never states it
for them" (`components/kit/Reason.tsx:6`). The console never uses kit `Reason`: it has 13 ad-hoc "Why" inputs across 7
components.

### 1b. Company and project level (no console)

**There is no company-administrator role.** The realm roles are `modeler-viewer|curator|reviewer|qa`, plus
`modeler-admin` for the platform owner (`keycloak_admin.py:40-41`, `deps.py:25-28`). All company-level administration
(people, roles, company settings, file egress, disabling) belongs to the platform owner. Inside a company, the only
administrator is the **project owner**, a membership attribute rather than a role (`ownership.py:1-65`).

| Who | Can do | Where in the UI | Backend |
|---|---|---|---|
| Viewer | read the projects shared with them | the project pages | `Reader` (`deps.py:27`), `require_project` |
| Curator | create projects (becomes owner); change only the projects they own | Start from proposal; the project pages | `Author` (`write_api.py:38`), `record_creator` (`memberships.py:60-66`), `owner_guard` (`main.py:104-123`) |
| Reviewer | as curator, plus sign the projects shared with them, set blinding | Review & sign | `SIGNING_ROUTES` (`ownership.py:19-20`), `MiddLead` (`project_api.py:170`, `plan_api.py:606`) |
| QA | read every project of the company; change or sign none | the project pages | `reads_only` (`memberships.py:38-57`) |
| Project owner | add or remove members (only from people who have **already signed in**), archive or restore | `/projects/[id]/members` (`MembersPanel.tsx`), `/projects/[id]/settings` (`settings/page.tsx`, `ArchiveControl`) | `members_api.py:63-84` behind `owner_guard`; Writer role needed as well |
| Anyone | own name, company, roles, Keycloak account link, sign out | `/account` | `GET /me` |
| Platform owner | everything company-wide; the only way to **transfer ownership** (in bulk only: one person's projects or all of them) | `/admin/companies/[t]?tab=people` → Give a person projects | `admin_api.py:197-235` |

Is the separation clear in the UI? Only partly.

- Pages tell users to "Ask your administrator … in Admin → People" (`app/no-access/page.tsx:23`;
  `app/account/page.tsx:50`), but only the platform owner can do this. Nothing in the UI says a company has no
  administrator of its own.
- **Two pages misstate the QA role.** `account/page.tsx:17` says "QA: no project access yet" and
  `no-access/page.tsx:21` says "the QA role opens none yet". Since R-S05, QA reads every project of its company
  (`memberships.py:38-57`).
- The admin's People role checkboxes give no description (`People.tsx:19-22`). The descriptions exist only on
  `/account` (`account/page.tsx:13-19`), and the admin label is "platform owner" in one place and "Administrator" in
  the other.
- An owner has no UI to hand a single project to someone else. The admin can only do it in bulk, and `owner` defaults
  to true.
- Project member removal has no confirmation, and its reason field is shared with Add (`MembersPanel.tsx:74-91`).
  Archive already uses the better pattern: the reason is typed inside the dialog (`ArchiveControl.tsx:37-49`). The two
  levels confirm actions differently.
- The project sidebar has no Admin console link: `ProjectNav` replaces `PortfolioNav` (`SideNav.tsx:228-232`).

## 2. Agents and models (`app/admin/models/page.tsx`, `components/admin/AgentModels.tsx`, 511 lines)

**Structure (top to bottom):**
1. Presets (`:238-277`): 4 cards
2. Switch every agent (`:279-362`): a form with provider, model, effort, fallback and reason
3. When a model cannot answer, the failover chain (`:364-441`): ordered list, move up/down, take out, add, reason
4. Each agent's model, a table (`:451-496`) of 10 agents (`platform_settings.py:51-62`). Each row has:
   - 4 one-click cards
   - a More… disclosure holding a 5-field editor
   - Set to
   - Runs on now, with a Test button
   - Last change
5. Changes (`:497-508`)

**What the admin is trying to do (most to least frequent):**
- (a) See whether every agent works, and on what.
- (b) Fix one that doesn't: there's no key, or the model isn't served.
- (c) Move the whole fleet at once: an outage, a cost change, a demo.
- (d) Tune one agent.
- (e) Set the failover order.
- (f) See who changed what.

The page leads with (c) and (e) and buries (a) in column 3 of a table that scrolls sideways.

**Repeated content:**
- **Four ways to change models:** Presets, Switch every agent, one-click cards and More…. Presets and Switch every agent
  both act on all agents.
- **The provider/model/effort/fallback/why form exists twice**: `AgentEditor` `:199-235` and `SwitchEveryAgent`
  `:326-357`.
- **40 one-click cards** (10 agents × 4 choices). Each repeats the capability marks (`Capabilities` `:111-120`) and,
  when a key is missing, "Add a key under Keys" (`:147,154`).
- `Capabilities` **hard-codes `tools ✓`** (`:114`) and ignores `ModelChoice.tools` (`views/admin.py:241`).
- **"Set to" and "Runs on now" duplicate each other** except for environment, off or failover. "Runs on now" is
  repeated again on System status (`system/page.tsx:91-108`).
- "Last change" (`:489`) is repeated in the Changes list.
- A 12-line instructions paragraph (`:452-463`).
- The chain's `terms` appear twice: in the item text and in the add buttons' tooltips.
- Preset cards say "Add a key under Keys first" without naming the missing provider, which the API sends
  (`missing_keys`, `views/admin.py:277`).

**Missing relationships:**
- The page doesn't say which companies' `data_permissions` refuse the chosen cloud service. Switching a preset to cloud
  models silently pauses those companies' Data room runs (`admin_api.py:1283-1288` shows the reverse path).
- Retiring or activating a key doesn't list the agents that depend on it.

**Redesign options (each keeps every action and endpoint):**

- **Option A: fleet table + side panel** (recommended).
  - Above the table: one "What the agents run on" health strip: 10 rows × 1 status chip, built from `runs_on` and
    `check`.
  - **One** banner when choices lack a key: "Claude and gpt-oss-120b have no active key → Keys".
  - The table has 5 compact columns: Agent · Model (provider·model·effort, fallback) · Status (check or runs_on merged;
    Test as an icon button) · Last change · **Change…**.
  - Change… opens kit `SidePanel` (Prev/Next across agents). Inside it:
    - the 4 choices as radio cards, with capabilities shown once;
    - "Other model" (today's More…);
    - Test;
    - kit `Reason`, with "one-click switch" offered as a chip but not auto-sent;
    - Save.
  - "Whole fleet" becomes one panel: preset cards plus a "Custom…" card that opens today's Switch-every-agent form in a
    `Dialog`.
  - The failover chain shrinks to a one-line summary ("If a model fails: Claude → gpt-oss → stop. Edit") that opens the
    editor.
  - Changes moves into a collapsed `details`.
  - Expected: about 15 visible buttons instead of 82, no sideways scroll, and one shared form component.
- **Option B: link tabs by job** (`?view=agents|fleet|failover|changes`, reusing `LinkTabs` and `lib/admin-console.ts`
  as the company tabs and usage grouping do). Agents is the compact table, with each row's choices in an expandable row.
  Fleet merges Presets and Switch every agent. Failover is the chain. Changes is the history (and later the P1 audit
  filter `resource_type=platform`). This is the lowest-risk version: server-linkable and consistent with the
  refinement's pattern.
- **Option C: choice matrix.**
  - A grid of agents × {Qwen, Claude, gpt-oss, Nemotron, Other}. The capability marks and "no key: add one" appear once
    in each **column header**.
  - Each row's chosen cell is a radio. A column header's "Use for every agent" replaces the common Switch-every-agent
    case (the full form stays behind Custom…). Presets sit as a row of chips above.
  - Changed cells are pending until one **Review and save**. The review dialog lists the N agents, the services that
    receive client files, the companies whose runs would pause, and asks for one typed reason. Saving sends today's
    per-agent PUTs, so each agent still gets its own audit event.
  - Best overview of the fleet. The batch Save is a behaviour change and needs the owner's approval.

In every option, the actions that move all agents (preset, switch every agent, chain) should go through a confirmation
that names the scope and egress. The canned reason should become a suggestion that pre-fills the field but still needs
the person to confirm it.

## 3. Remaining IA issues after the refinement

**Duplicated status surfaces:**
- The overview has the LimitWarnings banner (`page.tsx:34`) **and** a separate Needs attention list (`:35`). Limits
  should be one more attention item.
- The overview's "The platform" panel (`page.tsx:65-72`) repeats the Agents counter (`:51-55`) and points to System.
- System status repeats Keys (its keys table, `system/page.tsx:69-90`) and Models ("Runs on now", `:91-108`), and every
  attention item about them links to System, which offers no action.
- **The Agents counter links to `/admin/system`** (`page.tsx:51`) while the attention item and the fixes are on
  `/admin/models`.

**Needs attention misses data the overview already loads:**
- Keys due for rotation (`KeyView.due`, already in `keys.data`, ignored by `attentionItems` whose `KeyState` drops
  `due`; `lib/admin-console.ts:31`).
- Runs paused by the paid cap (`PaidCaps.paused_runs`).
- Data grants expired or expiring (`DataGrant.in_force/expires`).
- Companies disabled.

**Two meanings of "People":**
- The overview's People counter and the Companies table's People column count *membership* people, who have signed in
  at least once (`admin_api.py:131`).
- The People page lists *Keycloak accounts*. The numbers differ and nothing says so.
- On Company ▸ People, the same people appear in **two tables**: accounts (`People`) and "What each person used"
  (`[tenantId]/page.tsx:89-106`). They are not joined, although Keycloak id = OIDC `sub` = `subject`.

**Links that are missing between related things:**
- People list → the person's company page (the company column is plain text, `People.tsx:247`).
- Person → their projects and usage (exists only on the company tab).
- Company → its limits (the company page has no Limits section; Limits → company has no link; the limit pickers show
  tenant ids, not names, `Limits.tsx:149`).
- Company → its pipeline panel.
- Keys ↔ the agents that use them.
- Usage runs → project name: the table shows the raw `project_id` (`usage/page.tsx:79-80`) although `by_project` has
  the names. `run_id` is never shown.
- Company projects table: project names aren't links. The platform owner holds no read role (`deps.py:25`), so a link
  would 403. A deliberate "view a project as admin" is missing, not merely unlinked.
- The overview's Projects counter goes to Companies (`page.tsx:46`): there is no list of projects across companies.

**Breadcrumbs:**
- The company crumb shows the tenant id, not the company name, and leaves out the tab (`Breadcrumbs.tsx:53`).
- Crumbs leave out the nav group.
- Page eyebrows disagree: "Platform" on the overview, "Admin console" on most pages, none on Usage and Company
  (already listed as deferred in VALIDATION).

**Destructive actions sitting next to routine ones:**
- `PersonEditor`: Save roles, Disable, Reset authenticator and New password share one row and **one Why field**
  (`People.tsx:126-155`).
- `KeyActions`: Test, Make active and Retire share a row and a reason (`ProviderKeys.tsx:90-103`). Make active retires
  the current key with no confirmation.
- Limits: Remove it sits beside Change the limit, unconfirmed (`Limits.tsx:166-173`). Its Change button fills a form
  two panels below without scrolling or focus (`:101-107,127`).
- Give projects: "make them the owner" is pre-ticked (`GiveProjects.tsx:20,62-64`).
- Presets apply on a single click.
- The confirm button is always `btn primary`, even for Disable or Retire (`Confirm.tsx:25`). No danger variant is used.
  `.danger-zone > .card` (`admin.css:82-83`) is the only danger styling.

**Other gaps:**
- The project sidebar has no Admin console entry (`SideNav.tsx:228-232`).
- Admin pages have no "back to the product" affordance besides Home.

## 4. Backend data with no UI, or with UI that hides fields

| Field or capability | Where in the API | UI |
|---|---|---|
| Paid-cap change history `paid.history` | `views/admin.py:393` | only the last change is shown (`Limits.tsx:63-65`) |
| `LimitsPage.warn_at` | `views/admin.py:403` | "80 %" is hard-coded (`limits/page.tsx:8`, `AdminParts.tsx:142`) |
| `DataGrant.basis`, `by`, `at`; expired grants (`in_force=false`) | `views/admin.py:106-111` | FilesGo shows only in-force grants' reference and expiry (`FilesGo.tsx:25-28`). An expired grant is invisible until "Change". |
| `AgentPreset.providers`, `missing_keys` names | `views/admin.py:276-277` | generic "Add a key under Keys first" (`AgentModels.tsx:270`) |
| `ModelChoice.tools` | `views/admin.py:241` | hard-coded (`AgentModels.tsx:114`) |
| `AgentCheck.model`, `at` | `views/admin.py:200-201` | tooltip only (`AgentModels.tsx:55`) |
| `UsageRun.run_id` | `views/admin.py:154` | never shown, so a run can't be cited |
| `KeyView.due`, `activated_at` on Keys | `views/admin.py:328,334` | due is shown on Keys but not on the overview; activated_at is on System only |
| `CompanyRow.disabled` count | `views/admin.py:38` | counter caption only; not an attention item |
| People disabled together with their company | `CompanyRegistry.disable(people)` (`platform_settings.py:726`), audit `after.people_disabled` (`admin_api.py:1221`) | not in `CompanyPage`: "enabling lets the same people in" doesn't say who (API change needed) |
| Paused Data room runs list | `dataroom_runs.paused_runs` (used at `admin_api.py:1285`) | count only (`paused_runs`); no list endpoint |
| Project audit trail with chain verification | `GET /projects/{id}/audit` (`project_api.py:120-143`, `chain_verifies`) | the admin can't call it (no Reader role) |
| `MeView.roles` | `views/admin.py:14` | not shown in the console (the admin can't see their own roles there) |

## 5. Enterprise / regulated-admin expectations

These are checked against P1–P4 and not duplicated. Where a proposal already covers an item, it's referenced.

| Expectation | Status | Note |
|---|---|---|
| Audit-trail viewer (platform and company chains) | missing (backend needed) | **P1**. Building blocks exist: `GET /projects/{id}/audit` with chain verification (project members only). Add a per-company "chain verifies" indicator to P1. |
| Chain integrity status per company | exists in API only, per project | as above |
| Per-setting change history | exists (Agents, Limits, files-go); API only for the paid cap | |
| Reasons typed by a person on every change | partly: canned reasons on presets and one-click | UI fix, no backend needed |
| Active sessions per person; force sign-out | missing (backend needed) | Disabling a company or person doesn't end sessions: tokens expire (`admin_api.py:1202-1203`). The dialog's "within minutes" depends on token lifetime. Keycloak offers `/users/{id}/sessions` and `/logout`. |
| Last sign-in, never-signed-in accounts | missing (backend needed) | Keycloak events or sessions |
| Failed sign-ins, lockouts, security events | missing (backend needed) | Keycloak admin events |
| Export the user list (CSV) | exists in API only (data) | GET people has every field; a client-side export needs no backend |
| Export usage and limits (CSV) | exists in API only (data) | separate from P2 paging |
| Periodic access review (who holds which role, on which projects, attest) | missing (backend needed for attestation) | The data for a review view exists (PersonView roles/enabled/authenticator + PersonRow projects). The join, the sign-off and its record don't. |
| Role descriptions where roles are given | exists elsewhere (`/account`) | missing in admin People |
| A company administrator (delegated admin) | missing (backend needed) | no role, no scoped endpoints; product decision |
| Ownership transfer for one project | missing (backend needed) | only bulk via the admin |
| Server-side people search, usage paging | missing | **P3**, **P2** |
| Alerts outside the console (email at 80 %/100 %, key due) | missing (backend needed) | |
| Admin MFA visibility | exists | authenticator column; "authenticator off" banner |

## 6. Admin design directions (product tokens and kit components only)

1. **An object table with a side panel for detail.** Companies, people, keys, limits and agents become kit `Table`
   rows. Opening a row shows kit `SidePanel` (Prev/Next) with that object's facts, its history, then actions. Routine
   actions sit at the top. Destructive ones sit behind a kit `Menu` "More actions" or a red-bordered danger section at
   the panel's foot. The reason is typed **inside** the confirmation dialog (the `ArchiveControl` pattern, kit
   `Reason`), so a shared Why field next to four buttons disappears.
2. **The company as the hub.** Company tabs grow to Overview · People (accounts ⨝ use, one row per person) · Projects ·
   Limits · Usage (pre-filtered `?tenant_id`) · Settings (files, danger) · Activity (P1). Every company name across the
   console links to its page. The breadcrumb shows the company name and the tab.
3. **An operations cockpit.** The overview becomes:
   - one Needs attention list, with limit warnings, keys due, paused runs, expiring grants and disabled companies folded
     in;
   - one row of health chips (API · store · master key · Keycloak · engine);
   - the KPIs.

   System status becomes Diagnostics (command, digest, issuer, backend) and drops its copies of the Keys and Models
   tables. Each chip links to the page that fixes it, never to a read-only copy.
4. **One "current value → change → history" pattern** for every setting (agent models, chain, limits, paid cap, files
   go, keys):
   - the current value in one sentence;
   - "Change" opens a dialog that states the scope and consequence (number of agents or people, client-file egress,
     runs that will pause) and takes a typed reason;
   - "Changes (n)" in a `details`.

   Later, all of these feed a single P1 audit page under Operations.
5. **Nav with state.** Reuse the `sn-count` badge of "Your work" (`SideNav.tsx:69`) on admin items, driven by
   `attentionItems` (for example Keys · 1, Agents and models · 2). Add a persistent admin-mode line above the groups
   ("Platform administration · you act for every company") and an "Admin console" link inside project navigation for
   the owner.
