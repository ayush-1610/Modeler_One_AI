# Shell, navigation, routing, roles: inventory for the three-screen rebuild (T92)

Scope: app shell, navigation, routing, roles, and every project/global page not covered by the other inventories.
Read-only. Source: `apps/web` at the repo's main (worktree base `3adab4e0`; my first greps ran on the shared checkout at
`04af6075`, and I re-read the shell, the redirect config and the e2e files in the worktree: they matched).

## Limits of this inventory (read first)

1. **The shell refused to run after my first ~25 commands.** The session was isolated in the worktree
   `.claude/worktrees/t92-three-screens` while I worked, and every later Bash call (mine and a subagent's) was refused
   ("must run inside its worktree"). Consequences:
   - Section (d) app-side census was done by grep before the refusal and is complete for: `/projects/start`, `/inputs`,
     `/review`, `/plan`, `/campaigns`, `/dataroom`, `/data-plan`, `/history`, `/agent-activity`, `/work`.
   - The census of links to the **project root `/projects/[id]`** (the retired Overview) is **not grep-complete**; I list what
     I saw while reading, and the command to finish it is in section (d).
   - **The e2e census is NOT grep-complete.** I read the specs listed in (d.2) in full or in part. Everything else is
     classified by file name only and marked "inferred". The exact commands to get the real numbers are in (d.2); they take
     seconds from the main session.
2. I did not verify route-by-route which API routes need `Writer` vs `Reader` vs `MiddLead` (no grep of `services/api`).
   Section (e) gives the definitions (`deps.py`, `ownership.py`, `memberships.py`, `auth.py`) and what the web code shows.
3. Proposed target URLs below (`dataroom`, `map`, `run`) are proposals for the coordinator; none is decided. Today's page for
   "Review & sign" is `/projects/[id]/plan` and for "Run" is `/projects/[id]/campaigns`; renaming is optional (see (a) notes).

## Headline facts the plan should know

- **The Review & sign step is `/projects/[id]/plan`. `/review` is a different, global route** that already does
  `redirect("/work")` (the old review inbox, retired 2026-11-11). Nothing in `apps/web` links to `/review` (only
  `acceptance.spec.ts` and `shell.spec.ts` visit it).
- **There is no project layout** (`app/projects/[projectId]/layout.tsx` does not exist). The whole project navigation is
  derived from the URL path in one client component, `components/shell/SideNav.tsx` (regex at line 223), plus the
  breadcrumbs (`Breadcrumbs.tsx`) and `components/library/AddData.tsx:73` `stepOf`. The three-screen nav is a change in
  these three files plus `lib/pipeline.ts` `STEP_ROUTES`.
- **`STEP_ROUTES` (`lib/pipeline.ts:25-31`) is the single table of step URLs** and is used in about 14 places (list in (d)).
  `inputsHref` (`lib/words.ts:244`) is the single builder of `/inputs?tab=` links, used in 10 places. Retargeting through
  those two functions covers most in-app links.
- **The API's `GET /projects/{id}/steps` returns four rows (`start`, `inputs`, `review`, `run`).** The UI shows four steps in:
  SideNav `STEP_LABEL` (:91), `lib/portfolio.ts` `NEXT`/`STEP_NAME` (:21-24), Home/Projects `StepsMini` and cards
  (`ProjectCards.tsx:62` "`{done}/4`"), Overview steps table, `Hero eyebrow="Step 2 of 4 · Data"` (`dataroom/page.tsx:17`),
  `StepBlocked` (waits for "the first earlier step not done"). OJ6(a) three steps = map in the web (`start`+`inputs` -> DATA ROOM,
  `review` -> MAP, `run` -> RUN); changing the API's four rows would need `docs/api/openapi.json` + CHANGELOG.
- **The archived banner exists only on Overview, Members and Settings** (`ProjectNotices`, which holds both the archived and
  the read-only banner). Data room, Inputs and Run use `ProjectReadOnlyNotice` (read-only only). Retiring the Overview
  (OJ1(a)) therefore removes the only place an archived project is announced on a work page: the three screens need it.
- **No page hides itself by role** except `/admin/*` (API 403 -> app 404) and `/no-access`. Everything else shows to any
  signed-in person with an access role and relies on (1) the API refusing writes and (2) `useMayChange` disabling controls.
  "Each role sees only what it may do" is therefore new work for the three screens, not a refactor of an existing mechanism.
- `acceptance.spec.ts` reads `app/**/page.tsx` and **fails if a page route is missing from its `addresses()` table**
  (lines 118-119). Every route added or removed needs that table changed in the same commit.
- A project whose id is the string `start` would collide with `/projects/start` (SideNav.tsx:227, Breadcrumbs.tsx:72,
  EscalationPopup.tsx:39 special-case it).

---

## (a) Every page / route in `apps/web/app`

36 `page.tsx` pages + 3 route handlers (`app/auth/*`) = 39 routes. Also: `layout.tsx` (root only), `not-found.tsx`, `error.tsx`,
13 `loading.tsx` files, `proxy.ts` (Next 16 middleware). Roles column: "Proxy" = `proxy.ts` (only when Keycloak is configured;
the DEV sign-in has no proxy check and every role); "API" = what the API enforces on the reads/writes the page makes.
"Any member" = any signed-in person with a role in `ACCESS_ROLES` who is a member of the project (QA: every project of the
company; DEV principal: all projects).

| Route | File | What it shows (one line) | Roles who can see it (and how enforced) | Proposed home | Notes |
|---|---|---|---|---|---|
| `/` | `app/page.tsx` -> `components/portfolio/Home.tsx` | Home: counters (projects, running now, waiting on you, open questions), Your work (5), projects table (8), risk across programs, recent campaigns | Any signed-in access role. Proxy (OIDC) + API reads | OUTSIDE:Home | Counters link `/projects`, `/campaigns`, `/work`. "Create project" -> `/projects/start`. Project names link to project root (Home.tsx via `ProjectsTable.tsx:61`) and next-action links via `nextHref` |
| `/work` | `app/work/page.tsx` -> `portfolio/Work.tsx` | Your work: links to everything waiting on this person (to sign / to decide / to confirm), filters | Any access role; items filtered by `workItems()` per role/ownership (`lib/portfolio.ts:48`) | OUTSIDE:Home | `/review` redirects here. Item hrefs come from `STEP_ROUTES` and `/campaigns/{id}` |
| `/projects` | `app/projects/page.tsx` -> `ProjectsView` -> `ProjectsTable` / `ProjectCards` | Projects list (table or cards), archive/restore with a reason | Any access role; archive button only for owner (`mine()` in `ProjectsTable.tsx:42`; API `ensure_owner`) | OUTSIDE:Home | Table "Record" column links `/history` (:79); name -> project root (:61); "Next action" -> `nextHref` (step page). Both views show 4 steps |
| `/projects/start` | `app/projects/start/page.tsx` (client) | "Start a project": drug, name, context, one drop zone; posts `projects:initiate`, then `router.push` to the room | UI: any access role. API: `projects:initiate` (role not verified; creating a project makes the person owner via `record_creator`) | OUTSIDE:Home (creation) -> lands in ROOM-PRE | Hero says "Step 1 · Start". Pushes to `/dataroom` or `/dataroom?section=question` (:45). Owned by the "start" inventory |
| `/projects/[id]` | `app/projects/[projectId]/page.tsx` | Overview: steps table, questions of interest, recent activity (5 audit sentences), waiting on you, latest campaign, records links; risk badge, Exploratory chip, next-step primary button; `ProjectNotices` | Any member. API reads | **REDIRECT -> the screen that waits** (OJ1(a)) | Server redirect needs a steps read (like `nextHref`); fallback ROOM. Content to re-home: see "Overview content" below. Linked from Search, ProjectsTable name, Work/Campaigns project links, breadcrumbs |
| `/projects/[id]/dataroom` | `.../dataroom/page.tsx` -> `components/dataroom/DataRoom` | Data room (sections via `?section=`: question, needs, overview, settings ...) | Any member; writes owner only; read-only notice + disabled drop/Run for shared-with readers (`ProjectReadOnlyNotice`) | ROOM-PRE / ROOM-SENT | Hero "Step 2 of 4 · Data". `section=question` was the old Start; `section=needs` the old Data plan (308s in next.config) |
| `/projects/[id]/dataroom/report` | `.../dataroom/report/page.tsx` | Printable evidence report (`?print=1`) | Any member (API reads) | ROOM-SENT (record) | Breadcrumb "Data / Data room / Evidence report". Uses `Logo` from `components/Nav.tsx` |
| `/projects/[id]/inputs` | `.../inputs/page.tsx` -> `InputsWorkspace` | Inputs workspace (tabs: To do, compound, studies, files, ...). **Conditionally redirects** to `/dataroom[?section=...]` (:37) | Any member; writes owner only | ROOM-SENT (record page after send) / REDIRECT->ROOM-PRE when nothing sent | Redirect only when: `tab` absent/todo/settings/individuals AND Start not done AND inputs+client-data reads succeed AND no records, no studies, no files. `?tab=studies|compound|files|formulations|individuals` links are everywhere (see (d)) |
| `/projects/[id]/plan` | `.../plan/page.tsx` -> `components/plan/PlanCanvas` | **Review & sign**: studies/roles canvas, review table, credibility, validator, MAP signature; blinding set here | Any member views; **signing: `modeler-reviewer` (MiddLead) who is owner or shared-with reviewer**, QA never; step-up loa2 <= 300 s | MAP | `?tab=` and `#review-studies` anchors used (`BlindedReason.tsx:18` `rolesHref`). Starts a campaign: `PlanCanvas.tsx:380` `location.assign(/campaigns/{id})` |
| `/projects/[id]/campaigns` | `.../campaigns/page.tsx` | "Run": can a campaign run, prepare plan button, observed studies, campaigns table | Any member; Run button owner only (`ProjectReadOnlyNotice`) | RUN | Links to Inputs `?tab=studies` x4 and `/campaigns/{id}`. `StepBlocked` readiness strip |
| `/campaigns` | `app/campaigns/page.tsx` -> `portfolio/Campaigns.tsx` | Every campaign of the person's projects (API filters by membership) | Any access role; API filters by membership | OUTSIDE:Home (portfolio list) | Sidebar "Campaigns" and Home counters link here. Keep or fold into Your work/Home: coordinator's call |
| `/campaigns/[campaignId]` | `app/campaigns/[campaignId]/page.tsx` | One campaign: tabs stages/fit/rounds/feedback/prediction/package, fixture banners, S7 package downloads, decision button | Any member of the campaign's project; decision: `can_decide` (see (e)) | RUN (campaign view) | A campaign with `project: ""` has no project page (seeded in `e2e/campaign-tabs.spec.ts`, `Campaigns.tsx:34`); needs a fallback. SideNav/breadcrumbs read the campaign to find its project (`useCampaignProject`) |
| `/projects/[id]/history` | `.../history/page.tsx` | History: tabs audit trail, signatures, versions, out of date (`?tab=`); hash-chain verdict | Any member; D-15 `hidden_paths` withheld by API | OUTSIDE:Project shell (project menu) | Linked from Overview (x3), SideNav, ProjectsTable. "Out of date" tab = source for MAP's "what changed since signing" |
| `/projects/[id]/agent-activity` | `.../agent-activity/page.tsx` | Agent runs of this project (50 at a time) | Any member (API reads) | OUTSIDE:Project shell (record); decision belongs to the agent-activity inventory | No cost shown (stays in admin) |
| `/projects/[id]/agent-activity/[runId]` | `.../[runId]/page.tsx` | One agent run with its steps | Any member | OUTSIDE:Project shell (record) | Breadcrumb `Run <id>` there means agent run, not campaign: label clash with "Run" screen |
| `/projects/[id]/compounds` | `.../compounds/page.tsx` | Compounds with role and CPF completeness; "Fill in on Inputs" link | Any member | OUTSIDE:Project shell (record) | Link to `inputs?tab=compound` (:37) |
| `/projects/[id]/compounds/[compound]` | `.../compounds/[compound]/page.tsx` | One compound's CPF: parameters, provenance, fittable stages | Any member; D-15 not applied here (values are the compound's, not external-study values) | OUTSIDE:Project shell (record); deep-linked from ROOM/MAP | |
| `/projects/[id]/library` | `.../library/page.tsx` | Documents: every document, who added it, what it relates to; add documents | Any member; add: owner | OUTSIDE:Project shell (record) with an entry point in ROOM | Library "relates to step" uses `start/inputs/review/run` (`AddData.tsx:75`, `LibraryTable.tsx`) |
| `/projects/[id]/members` | `.../members/page.tsx` | Members panel: owner, add/remove with reason | Any member reads; change: owner only | OUTSIDE:Project shell (project menu) | |
| `/projects/[id]/settings` | `.../settings/page.tsx` | Owner and archive/restore, blinding state (read-only, "Set on Review & sign" -> `/plan`), shared-with summary | Any member reads; archive/restore: owner only (`ArchiveControl`) | OUTSIDE:Project shell (project menu) | Blinding line shows `blinding.blinded` study ids (names, no values). Link to `/plan` (:38) must follow MAP |
| `/review` | `app/review/page.tsx` | `redirect("/work")` (retired review inbox) | Everyone (proxy only) | REDIRECT -> `/work` (already) | Keep. Not the Review & sign page |
| `/help` | `app/help/page.tsx` | The user guide `docs/USING_THE_TOOL.md`, filtered by role (`helpSections`), TOC | Any access role; admin sections only for `modeler-admin` (server-side filter by `/me` roles) | OUTSIDE:Help | Guide text mentions Data room, Inputs, Review & sign (`lede`, :49-50) and the guide itself must be rewritten for three screens |
| `/account` | `app/account/page.tsx` | Who you are, roles in words (`roleWords`), session, change password link (Keycloak), sign out | Any signed-in person | OUTSIDE:Account | Uses `ROLES` words from `lib/help-sections.ts` (text will need the three-screen vocabulary) |
| `/no-access` | `app/no-access/page.tsx` | Signed in with no Modeler One role: what to ask for | Public to signed-in-without-role (bare layout). `redirect("/")` without OIDC | OUTSIDE:Account (auth page) | Proxy sends here when no `ACCESS_ROLES` |
| `/signin` | `app/signin/page.tsx` | Sign-in landing; DEV sign-in notice; redirect to `return` if already signed in | Public (`PUBLIC_PAGES`) | OUTSIDE:Account (auth page) | `?return=` via `safeReturn` (path on this site only) |
| `/signed-out` | `app/signed-out/page.tsx` | After sign-out | Public | OUTSIDE:Account (auth page) | |
| `/auth/login` | `app/auth/login/route.ts` | Route handler: PKCE start -> Keycloak authorize | Excluded from proxy matcher | OUTSIDE:Account (auth handler) | `?return=` |
| `/auth/callback` | `app/auth/callback/route.ts` | Code exchange; step-up popup closes itself | Excluded from proxy matcher | OUTSIDE:Account (auth handler) | |
| `/auth/logout` | `app/auth/logout/route.ts` | Clears cookies, Keycloak end-session -> `/signed-out` | Excluded from proxy matcher | OUTSIDE:Account (auth handler) | `<a>` not `<Link>` (full navigation) |
| `/admin` | `app/admin/page.tsx` | Admin overview | **`modeler-admin` only: API 403 -> `notFound()`** (`lib/admin.ts:47`) | OUTSIDE:Admin | Link in sidebar only if `/me.admin` |
| `/admin/companies` | `app/admin/companies/page.tsx` | Companies | same | OUTSIDE:Admin | |
| `/admin/companies/[tenantId]` | `app/admin/companies/[tenantId]/page.tsx` | One company | same (`notFound()` at :36) | OUTSIDE:Admin | |
| `/admin/people` | `app/admin/people/page.tsx` | People and roles | same | OUTSIDE:Admin | |
| `/admin/models` | `app/admin/models/page.tsx` | Agents and models | same | OUTSIDE:Admin | |
| `/admin/keys` | `app/admin/keys/page.tsx` | Provider keys | same | OUTSIDE:Admin | |
| `/admin/limits` | `app/admin/limits/page.tsx` | Limits | same | OUTSIDE:Admin | |
| `/admin/usage` | `app/admin/usage/page.tsx` | Usage and cost | same | OUTSIDE:Admin | |
| `/admin/pipeline` | `app/admin/pipeline/page.tsx` | Intake pipeline health | same | OUTSIDE:Admin | |
| `/admin/system` | `app/admin/system/page.tsx` | System status | same | OUTSIDE:Admin | |
| (404) | `app/not-found.tsx` | "There is no page here"; links `/projects`, `/projects/start` | Everyone | OUTSIDE:Project shell (global) | Says "page may have been retired in the redesign" |
| (error) | `app/error.tsx` | "This page could not be shown", Try again, link `/projects` | Everyone | OUTSIDE:Project shell (global) | |
| (loading) | `app/loading.tsx` + 12 more | `PageSkeleton` | n/a | n/a | Per-route skeletons exist for admin, campaigns/[id], no-access, signed-out, signin, and project: root, agent-activity, dataroom, history, inputs, library, plan. **There is none for `/campaigns` (project), compounds, members, settings**; new routes `map`/`run` need their own |

**Overview content to re-home (OJ1(a))** (`app/projects/[projectId]/page.tsx`):
steps table (:77-97) -> gone, replaced by the sidebar's three screens with state; "Questions of interest" + "Edit the question"
(:100-120) -> ROOM question section; "Recent activity" (:122-148, 5 audit sentences, raw record link) -> History link / MAP "what
changed since signing"; "Waiting on you" (:152-166) -> Your work + per-screen banners; "Latest campaign" (:167-185) -> RUN;
"Records" list (:186-196) -> project menu; header: risk badge (`headerRisk`), Exploratory chip, primary next-step button ->
each screen's own header; `ProjectNotices` (archived, read-only) -> all three screens.

**Role summary of the table:** only `/admin/*` and `/no-access` gate by role in the web; every other page is visible to any
access role and any project member, with writes held by the API and disabled in the UI.

---

## (b) Shell and navigation elements

Line numbers are from the files as read (shell files verified identical in the worktree for SideNav 53-107 and
`next.config.mjs` 12-23). `Role gate` = who sees the element.

| ID | Element | File:line | Links to | Role gate | Proposed change for three screens | Notes |
|---|---|---|---|---|---|---|
| SH-01 | Skip link "Skip to the page" + `#content` target | `app/layout.tsx:81,86` | `#content` | all | Keep | Tested in shell.spec, acceptance |
| SH-02 | Bare layout (no sidebar) for sign-in pages | `app/layout.tsx:70-76`, `proxy.ts:25-26`, `lib/oidc.ts:113-115` | n/a | public | Keep | `PUBLIC_PAGES = /^\/(signin\|signed-out)\/?$/`; `/no-access` also bare |
| SH-03 | Providers, Toaster, AppShell, EscalationPopup mount | `app/layout.tsx:83-90` | n/a | all | Keep | EscalationPopup mounted once for every page |
| SH-04 | AppShell frame, phone menu toggle (closes on route change/Escape) | `components/shell/AppShell.tsx:13-31` | n/a | all | Keep | |
| SH-05 | Sidebar brand "Modeler One" | `SideNav.tsx:235` | `/` | all | Keep | |
| SH-06 | **"Start from proposal"** primary button (`nav-start`), active on `/projects/start` | `SideNav.tsx:57,60` | `/projects/start` | all (UI); API decides | Keep as the one way to start; confirm it lands in ROOM-PRE | Also in Home (Home.tsx:64,74), Projects (page.tsx:13), ProjectsTable empty (:97), not-found (:13) |
| SH-07 | Search "Go to project" popover (Cmd/Ctrl-K), lists open projects | `components/shell/Search.tsx:14-62` | `/projects/{id}` (root, :56), `/projects` (:58) | all | **Change target**: project root becomes a redirect; link straight to the project's current screen (use `nextHref`) | Archived projects hidden (:39); `data-testid="project-switcher"` |
| SH-08 | Main nav: Home | `SideNav.tsx:65` | `/` | all | Keep | `nav-home` |
| SH-09 | Main nav: Your work + count badge | `SideNav.tsx:67-72` | `/work` | all | Keep | `top-work`; count from `useWorkCount` (`portfolio/useWork.ts`) |
| SH-10 | Main nav: Projects | `SideNav.tsx:74` | `/projects` | all | Keep | `nav-projects` |
| SH-11 | Main nav: Campaigns | `SideNav.tsx:75` | `/campaigns` | all | Decide: keep (portfolio list) or fold into Home/Your work; the campaign itself moves under RUN | `nav-campaigns`; `path.startsWith("/campaigns")` also marks active on `/campaigns/{id}` |
| SH-12 | Platform group: Admin console | `SideNav.tsx:82-89` | `/admin` | `/me.admin` (`modeler-admin`) | Keep | `nav-admin`; hidden for everyone else |
| SH-13 | Project block header (project name) | `SideNav.tsx:173` | none | any member | Keep; add state chip | Name from `GET /projects/{id}` |
| SH-14 | **"Add data" button** opens `AddData` card via portal, at any step; preselects the step from the path | `SideNav.tsx:175,195`; `components/library/AddData.tsx:73-76` (`stepOf`) | uploads to API with `step` field | any member (UI); API owner only | **Open question**: in the three-screen model data goes in at the DATA ROOM; after the send the room is locked. Decide whether MAP/RUN keep an "Add data" (a new delivery after signing?) or lose it. `stepOf` maps `/dataroom`->start, `/inputs`->inputs, `/plan`->review, project root->run | `nav-add-data` |
| SH-15 | **Overview** link | `SideNav.tsx:179` | `/projects/{id}` | any member | **Remove** (OJ1(a)) | `nav-overview`; asserted in project-frame.spec |
| SH-16 | **Workflow stepper** "1 Start, 2 Data, 3 Review & sign, 4 Run" with state icons, tooltips = reasons, lock rule | `SideNav.tsx:91-165` (`STEP_LABEL` :91, `StepsNav` :112) | `STEP_ROUTES[...]` (:131) except Data -> `/dataroom` | any member; Run/Review locked while Start not done and step not begun (:129) | **Replace by three items: DATA ROOM, MAP, RUN** each with state from the 4 API rows (start+inputs merged). Keep the lock-with-reason behaviour (Run locked until MAP signed, etc.) | testids `stepper`, `step-start|inputs|review|run`, `step-*-locked`, used by console-shell, review-sign, project-frame specs |
| SH-17 | Data step's two sub-links: Data room, Inputs | `SideNav.tsx:150-158` | `/dataroom`, `/inputs` | any member | **Remove Inputs sub-link**; Inputs record is part of ROOM-SENT | `nav-dataroom`, `nav-inputs` |
| SH-18 | Active-step logic `stepAt()` (Start = `/dataroom?section=question`) | `SideNav.tsx:100-107` | n/a | n/a | Rewrite: three screens by path; `?section=` no longer selects "Start" | Reads `useSearchParams().get("section")` (:118) |
| SH-19 | Records group: Compounds, Documents, History, Agent activity | `SideNav.tsx:182-188` | `/compounds`, `/library`, `/history`, `/agent-activity` | any member | Keep as the **project menu / record group** below the three screens | testids `nav-compounds|library|history|agent-activity` |
| SH-20 | Project group: Members, Settings | `SideNav.tsx:190-193` | `/members`, `/settings` | any member | Keep in the project menu | `nav-members`, `nav-settings` |
| SH-21 | Project context on a campaign page (`useCampaignProject`) | `SideNav.tsx:226-228`; `Breadcrumbs.tsx:62-67` | `/projects/{owner}/campaigns` | any member | Simplify when campaign lives under RUN | One extra read of `/campaigns/{id}` |
| SH-22 | Admin nav groups | `SideNav.tsx:200-219` | `/admin/*` | `modeler-admin` | OUTSIDE:Admin, no change | |
| SH-23 | Help link | `SideNav.tsx:247` | `/help` | all | Keep | `nav-help-guide` |
| SH-24 | Account block: name -> account, Sign out | `components/shell/Account.tsx:14-35` | `/account`, `/auth/logout` | all | Keep | `nav-account`, `sign-out`, `signed-in`, `dev-sign-in` |
| SH-25 | Page bar: menu button (phone) | `PageBar.tsx:71` | n/a | all | Keep | `nav-menu` |
| SH-26 | **Breadcrumbs** with `PROJECT_PAGES` labels (Start, Data/Data room, Data/Inputs, "Review & sign", "Run", Compounds, ...) | `Breadcrumbs.tsx:13-57,69-99` | crumb hrefs: `/projects`, project root (:40,81), `/dataroom`, `/compounds`, `/agent-activity`, `/campaigns` | all | **Rewrite labels** to Data room / MAP / Run; project-root crumb must point at the current screen, not the retired Overview | Campaign crumbs "Run" -> `/projects/{owner}/campaigns` (:82); agent-run crumb literally "Run {id}" (:46) |
| SH-27 | Notifications bell + popover (first 6 work items, "Your work") | `PageBar.tsx:25-59` | item hrefs, `/work` | all | Keep; hrefs come from `STEP_ROUTES`/`workItems` | `nav-notifications`; polls `/escalations` every 30 s |
| SH-28 | Help icon | `PageBar.tsx:78` | `/help` | all | Keep | `nav-help` |
| SH-29 | API live pill (re-checks `/escalations`) | `PageBar.tsx:80-84` | n/a | all | Keep | `nav-conn` |
| SH-30 | Product mark `Logo` | `components/Nav.tsx:12` | n/a | all | Keep | Also in evidence report cover (`dataroom/Report.tsx`) |
| SH-31 | **EscalationPopup** flash bar + decision dialog | `components/campaign/EscalationPopup.tsx:32-90` | opens `EscalationDecision` dialog | `can_decide` only (API computes) | Keep in the shell; project pages = RUN and the others; today also shown on every project page of that project | Polls 5 s on a campaign page, 30 s elsewhere; reads `/campaigns` to map campaign->project (:41) |
| SH-32 | `StepWaiting` line "Waiting on you: ..." under page heads | `components/kit/StepWaiting.tsx` | `inputsHref(...)` links | any member | Retarget `inputsHref`; reasons are for the 4 API steps | Used by dataroom, inputs, plan, campaigns pages |
| SH-33 | `StepBlocked` readiness strip, "Go to the question / Go to {step}" | `components/kit/StepBlocked.tsx:86` | `STEP_ROUTES[waiting.step]`, `inputsHref` | any member | Retarget; "earlier step not done" logic needs the three-screen order | testids `step-blocked-*`, `run-blocked`, `inputs-start-not-done` |
| SH-34 | `ReadOnlyNotice` / `ReadOnlyControls` / `useMayChange` | `components/kit/ReadOnlyNotice.tsx:15-52`; `lib/may-change.ts` | n/a | people who may not change the project | **Reuse as the per-screen role gate** (extend to hide, not only disable) | See (e) |
| SH-35 | `ProjectNotices` (archived banner, read-only banner) | `components/project/ProjectNotices.tsx:9-29` | `/settings` (:18) | any member | **Mount on all three screens** (today only Overview, Members, Settings) | |
| SH-36 | `ArchiveControl` (archive/restore with reason) | `components/project/ArchiveControl.tsx` | n/a | owner only (`you_change_it`) | Keep in Settings | Same dialog also in `ProjectsTable` |
| SH-37 | `STEP_ROUTES` | `lib/pipeline.ts:25-31` | `/dataroom?section=question`, `/inputs`, `/plan`, `/campaigns` | n/a | **Single place to retarget**: start+inputs -> room, review -> MAP, run -> RUN | ~14 consumers in (d) |
| SH-38 | Step vocabulary: `NEXT`, `STEP_NAME`, `standing()`, `nextHref()`, `workItems()` | `lib/portfolio.ts:21-79` | `STEP_ROUTES`, `/campaigns/{id}` (:61), project root (:44 fallback) | n/a | Re-word ("Confirm the brief", "Finish the inputs", "Sign the MAP", "Run the campaign"); fallback `nextHref` must not be project root | Feeds Home, Work, Projects, notifications, sidebar count |
| SH-39 | Step mini-bars (4 steps) in lists and cards | `components/kit/Table.tsx` `StepsMini`; `ProjectCards.tsx:62-73` | n/a | all | Show three | "`{done}/4`", aria "of 4 steps done" |
| SH-40 | Home counters/links | `Home.tsx:37-40,64,74,106` | `/projects`, `/campaigns`, `/work`, `/projects/start` | all | Keep | `kpi-*`, `dash-*` testids |
| SH-41 | Proxy: refresh, 401 for API, sign-in redirect, no-access redirect, bearer injection | `proxy.ts:19-66` | `/auth/login`, `/signin`, `/no-access` | all | Keep; **not** the place for screen-level roles (it knows only `ACCESS_ROLES`) | Matcher excludes `auth/`, `_next/`, favicon, icon |
| SH-42 | API client: bearer, 401 -> `/auth/login?return=`, 403 STEP_UP -> dialog, retries GET once on proxy 500 | `lib/api.ts:121-160,164-190` | `/auth/login` | all | Keep | `BROWSER_TOKEN` "dev" is replaced by the proxy under OIDC |
| SH-43 | `not-found.tsx`, `error.tsx` | `app/not-found.tsx:11-14`; `app/error.tsx:15-18` | `/projects`, `/projects/start` | all | Reword "retired in the redesign" if kept | |

Test ids at stake (rename = retarget specs): `sidebar`, `nav-start`, `nav-home`, `top-work`, `nav-projects`, `nav-campaigns`,
`nav-admin`, `project-switcher`, `nav-project`, `nav-add-data`, `nav-overview`, `stepper`, `step-start|inputs|review|run`,
`step-*-locked`, `nav-dataroom`, `nav-inputs`, `nav-compounds`, `nav-library`, `nav-history`, `nav-agent-activity`,
`nav-members`, `nav-settings`, `nav-help-guide`, `nav-help`, `nav-menu`, `nav-notifications`, `nav-conn`, `nav-account`,
`sign-out`, `signed-in`, `dev-sign-in`, `escalation-flash`, `escalation-waiting`, `escalation-popup`, `read-only-notice`,
`project-archived-notice`.

---

## (c) Redirects today

| # | Where (file:line) | From -> to | Status | Condition |
|---|---|---|---|---|
| 1 | `next.config.mjs:18` | `/projects/:projectId/data-plan` -> `/projects/:projectId/dataroom?section=needs` | 308 (`permanent: true`) | always; runs before the proxy, so no session needed |
| 2 | `next.config.mjs:20` | `/projects/:projectId/start` -> `/projects/:projectId/dataroom?section=question` | 308 | always |
| 3 | `app/review/page.tsx:6` | `/review` -> `/work` | page-level `redirect()` (307 temporary) | always |
| 4 | `app/projects/[projectId]/inputs/page.tsx:37` | `/projects/{id}/inputs[?tab=...]` -> `/projects/{id}/dataroom[?section=settings\|question][&only=][&status=]` | page-level `redirect()` (307) | `tab` absent or `todo`/`settings`/`individuals` **and** Start not done **and** both reads succeeded **and** no inputs records, no studies, no client files. `settings`->`section=settings`, `individuals`->`section=question` |
| 5 | `app/signin/page.tsx:29` | `/signin` -> `return` target (`safeReturn`) | `redirect()` | OIDC on, no `?problem`, access token still valid |
| 6 | `app/no-access/page.tsx:18` | `/no-access` -> `/` | `redirect()` | OIDC off (DEV sign-in has every role) |
| 7 | `proxy.ts:43` | any page -> `/auth/login?return=<path+search>` if a session existed, else `/signin?return=...` | `NextResponse.redirect` (307) | OIDC on, no valid access token after refresh attempt; cookies cleared |
| 8 | `proxy.ts:41` | any `/api/*` -> JSON 401 `{detail: "Your session has ended..."}` | 401 | same, for API calls |
| 9 | `proxy.ts:48` | any page -> `/no-access` | 307 | OIDC on, token has none of `ACCESS_ROLES` (not for `/no-access` itself or `/api`) |
| 10 | `app/auth/login/route.ts:10,24` | -> `/` (OIDC off) / -> Keycloak authorize | 307 | |
| 11 | `app/auth/callback/route.ts:12,19,45` | -> `/signin?problem=...` / `/` (OIDC off) / `${webUrl}${safeReturn(ret)}` | 307 | step-up callback returns an HTML page that posts `modeler:stepped-up` and closes the popup (:43) |
| 12 | `app/auth/logout/route.ts:8,14` | -> `/` (OIDC off) / -> Keycloak end-session (returns to `/signed-out`) | 307 | |
| 13 | `lib/api.ts:129-130` | any browser call answering 401 -> `window.location.assign("/auth/login?return=<here>")` | client navigation | OIDC on (never with DEV sign-in) |
| 14 | `app/projects/start/page.tsx:45` | after `projects:initiate` -> `/projects/{id}/dataroom` (client files sent) or `.../dataroom?section=question` | `router.push` | |
| 15 | `components/RunCampaignButton.tsx:70`, `components/plan/PlanCanvas.tsx:380` | after a campaign starts -> `/campaigns/{campaign_id}` | `window.location.assign` | |
| 16 | `components/admin/CompanyAdmin.tsx:28` | -> `/admin/companies/{tenant}` | `router.push` | admin only |
| 17 | `lib/admin.ts:47-49`, `app/admin/companies/[tenantId]/page.tsx:36` | `/admin/*` for non-admin -> app 404 (`notFound()`) | 404 (may arrive as HTTP 200 when the root loading boundary streams, per `admin-console.spec.ts:24`) | API answered 403 |
| 18 | `next.config.mjs:24-26` | `/api/:path*` -> `${MODELER_API_BASE}/api/:path*` | rewrite (not a redirect) | proxy timeout 600 s, body 500 MB |

Retargeting notes: 308s in `next.config.mjs` are the right tool for fixed mappings (`/plan`->MAP, `/campaigns`->RUN, `/data-plan`,
`/start` keep). The project root and `/inputs` need a server read (steps/inputs), so they stay page-level `redirect()`. Query strings
in use that must survive a redirect: `/inputs?tab=` (`todo, compound, studies, files, formulations, individuals, settings` +
`&digitize=&page=&study=#observed-datasets`, `&at=`, `only`, `status`), `/plan?tab=` + `#review-studies`, `/campaigns/{id}?tab=`,
`/history?tab=`, `/dataroom?section=`, `/dataroom/report?print=1`.

---

## (d) Link census

### d.1 App source (`apps/web`, excluding `e2e`, `lib/api-types.ts`; file:line)

**`/projects/start`**
- `app/projects/page.tsx:13` (Create project)
- `app/not-found.tsx:13`
- `components/shell/SideNav.tsx:57` (active flag), `:60` (link, `nav-start`)
- `components/projects/ProjectsTable.tsx:97` (empty state)
- `components/portfolio/Home.tsx:64` (empty state), `:74` (hero)
- Special-cases of the string `start` as a non-project id: `Breadcrumbs.tsx:37,72`, `SideNav.tsx:227`, `EscalationPopup.tsx:39`
- Project-level `/projects/{id}/start` (the 308 source): `next.config.mjs:20`; no link to it in app code (all use `STEP_ROUTES.start`)

**`/inputs`** (`/projects/{id}/inputs[...]`)
- Direct: `app/projects/[projectId]/compounds/page.tsx:37`; `app/projects/[projectId]/campaigns/page.tsx:79,97,109,119` (all `?tab=studies`);
  `components/shell/SideNav.tsx:104` (stepAt), `:156` (Inputs sub-link); `components/review/ReviewTable.tsx:101`;
  `components/dataroom/work.tsx:484`; `components/dataroom/layout.tsx:170` (`?tab=formulations|individuals`);
  `components/inputs/ReadingTray.tsx:174` (`?tab=studies&digitize=...#observed-datasets`), `:204` (`?tab=files`);
  `components/library/AddData.tsx:75` (`stepOf` map key)
- Via `STEP_ROUTES.inputs` (`lib/pipeline.ts:28`): `components/library/LibraryTable.tsx:82`; `components/dataroom/PreSend.tsx:91`;
  `components/kit/StepBlocked.tsx:86`; `lib/portfolio.ts:44,75` (Home/Work/Projects/notifications "Finish the inputs"); `app/projects/[projectId]/page.tsx:95`
- Via `inputsHref` (`lib/words.ts:244-245`): `components/kit/StepBlocked.tsx:54,55`; `components/kit/StepWaiting.tsx:44,46`;
  `components/dataplan/DataPlan.tsx:75`; `components/delivery/BlindedReason.tsx:54`; `components/inputs/cards/ProductCard.tsx:237`;
  `components/inputs/InputsTodo.tsx:335,337`; `components/inputs/InputsWorkspace.tsx:630`
- Redirect out of it: `app/projects/[projectId]/inputs/page.tsx:37`
- (`components/inputs/after.ts:21` `INPUTS` is the API path `/api/v1/projects/{id}/inputs`, not a UI link)

**`/review`**: no link anywhere. Only the route itself `app/review/page.tsx:6`. (The Review & sign page is `/plan`.)

**`/plan`** (Review & sign)
- `app/projects/[projectId]/settings/page.tsx:38`; `app/campaigns/[campaignId]/page.tsx:80`; `components/shell/SideNav.tsx:105` (stepAt);
  `components/library/AddData.tsx:75`; `components/delivery/BlindedReason.tsx:18` (`rolesHref` = `/plan#review-studies`; importers of `rolesHref` not grepped);
  `components/shell/Breadcrumbs.tsx:17` (label key)
- Via `STEP_ROUTES.review` (`lib/pipeline.ts:29`): `SideNav.tsx:131`; `StepBlocked.tsx:86`; `components/inputs/InputsWorkspace.tsx:555` ("Next: Review & sign");
  `lib/portfolio.ts:44,75`; `app/projects/[projectId]/page.tsx:48,95`; `components/library/LibraryTable.tsx:100`; `components/dataroom/PreSend.tsx:91`

**`/campaigns`**
- Global list `/campaigns`: `SideNav.tsx:75`; `components/portfolio/Home.tsx:38,106`; `Breadcrumbs.tsx:34,50`
- One campaign `/campaigns/{id}`: `app/projects/[projectId]/campaigns/page.tsx:139`; `app/projects/[projectId]/page.tsx:176`;
  `components/portfolio/Campaigns.tsx:31`; `components/portfolio/Home.tsx:113`; `components/RunCampaignButton.tsx:70`;
  `components/plan/PlanCanvas.tsx:380`; `lib/portfolio.ts:61` (escalation work items); `Breadcrumbs.tsx:50,82`; `EscalationPopup.tsx:34` (reads id from path);
  `SideNav.tsx:226` (`useCampaignProject`); own base `app/campaigns/[campaignId]/page.tsx:98`
- Project `/projects/{id}/campaigns` (Run): `app/projects/[projectId]/page.tsx:169`; `SideNav.tsx:102,228`; `Breadcrumbs.tsx:18,82`;
  `lib/pipeline.ts:30` (`STEP_ROUTES.run`) -> `SideNav.tsx:131`, `StepBlocked.tsx:86`, `lib/portfolio.ts:44,75`, `app/projects/[projectId]/page.tsx:48,95`,
  `components/library/LibraryTable.tsx:100`, `components/dataroom/PreSend.tsx:91`

**`/projects/[id]` root (Overview)**: NOT grep-complete. Seen: `components/shell/Search.tsx:56`; `components/projects/ProjectsTable.tsx:61`;
`components/portfolio/Work.tsx:41`; `components/portfolio/Campaigns.tsx:34`; `components/shell/SideNav.tsx:179` (Overview) and `:227`;
`components/shell/Breadcrumbs.tsx:40,42,81` (project crumb); `lib/portfolio.ts:44` (`nextHref` fallback). To finish:
```
cd <worktree>/apps/web && grep -rnE "/projects/\$\{[^}]*\}[\`\"']|href=\{base\}|, base\]|href: base" app components lib --include=*.ts --include=*.tsx | grep -v api-types
```

**`/dataroom`**
- `app/projects/[projectId]/dataroom/page.tsx:14` (report URL); `app/projects/[projectId]/inputs/page.tsx:37`; `app/projects/start/page.tsx:45`;
  `components/shell/SideNav.tsx:103,104,131,154`; `Breadcrumbs.tsx:15,43`; `components/library/AddData.tsx:75`; `components/dataplan/DataPlan.tsx:74`;
  `next.config.mjs:18,20`
- Via `STEP_ROUTES.start` (`lib/pipeline.ts:27` = `/dataroom?section=question`): `app/projects/[projectId]/page.tsx:105`;
  `components/dataroom/PreSend.tsx:91`; `components/dataroom/DataNeeds.tsx:36`; `components/library/LibraryTable.tsx:82`; `StepBlocked.tsx:86`; `lib/portfolio.ts:44,75`

**`/data-plan`**: only `next.config.mjs:18` (redirect source). The other hits for the word (`components/dataplan/DataPlan.tsx:44,48`,
`components/dataroom/DataNeeds.tsx:33`) are test ids, not links.

**`/history`**: `app/projects/[projectId]/page.tsx:127,142,189`; `components/shell/SideNav.tsx:185`; `components/projects/ProjectsTable.tsx:79`;
`Breadcrumbs.tsx:23` (label); own base `history/page.tsx:82`

**`/agent-activity`**: `components/shell/SideNav.tsx:186-187`; `Breadcrumbs.tsx:24,45-46`; own base `agent-activity/page.tsx:17`
(run links are built from that `base` inside `components/records/AgentRuns.tsx`, not grepped)

**`/work`**: `app/review/page.tsx:6`; `components/shell/SideNav.tsx:67`; `components/shell/PageBar.tsx:54`; `components/portfolio/Home.tsx:39,45`;
`Breadcrumbs.tsx:34` (label)

### d.2 Playwright specs (`apps/web/e2e/*.spec.ts`): 86 spec files + `fixtures/`

**Not grep-complete (see Limits).** Verified = I read the lines. Run this from the worktree for the real census:
```
cd <worktree>/apps/web/e2e
for p in '/projects/start' '/start' '/inputs' '/review' '/plan' '/campaigns' '/dataroom' '/data-plan' '/history' '/agent-activity' '/work' '/library' '/members' '/settings' '/compounds' '/help' '/account' '/no-access' '/signin' '/signed-out' '/admin'; do
  echo "== $p"; grep -lE "(goto|toHaveURL|waitForURL|href|request\.(get|post))[^\n]*${p}" *.spec.ts fixtures/*.ts | sort; done
grep -nE "goto\(\`?/projects/\\$\{[a-zA-Z]+\}\`?\)" *.spec.ts          # project-root (Overview) visits
```

Verified:

| Spec | Routes it visits or asserts (lines) |
|---|---|
| `shell.spec.ts` | `/` (10), `/projects/start` (25, href assertion 56), `/review` -> expects `/work` (31-32), `/no-such-page` 404 (35), nav "Start from proposal" aria-current |
| `console-shell.spec.ts` | `/projects/{id}/inputs` (12), `/projects/{id}/start` -> 308 to `/dataroom?section=question` (40-41), stepper testids, `nav-inputs`, `nav-library`, `/library` (29), `nav-dataroom` |
| `project-frame.spec.ts` | **project root** (13, 53), `/projects/{id}/campaigns` (27; asserts step link href 25 and campaign crumb href 75), `nav-compounds`/`nav-members`/`nav-settings`, `/settings` (55), `/campaigns/{cid}` (73), `overview-*` testids, `nav-overview` |
| `portfolio.spec.ts` | `/work` (17; asserts open href `dataroom?section=question` 22, 35), `/campaigns` (51), `/help` (59), `top-work`, `nav-notifications` |
| `dashboard.spec.ts` | `/` (14), `/projects` (via kpi click 33), card href `/projects/{id}/` (46), `/projects/{id}/dataroom?section=question` (54; `nav-history` href 55), **project root** Overview test (69); asserts `Confirm the brief` href (19) and `nav-pin` absent |
| `acceptance.spec.ts` | **Every route**: `/`, `/account`, `/campaigns`, `/help`, `/projects`, `/projects/start`, `/review`, `/work`, `/signin`, `/signed-out`, `/no-access`, `/campaigns/{id}?tab=stages|fit|rounds|feedback`, project root, agent-activity (2), campaigns, compounds (2), dataroom, dataroom/report, history x4 tabs, inputs x3, library, members, plan, settings (`addresses()` 58-80); fails when a `page.tsx` is missing from the table (118-119); `LANDS` table for `/review` and `/no-access` (88); keyboard test on `/settings` (130) |
| `start-project.spec.ts` | `/projects/start` (18), `/projects/{id}/dataroom` (32), `/projects/{id}/start` -> 308 (38-39), `/projects/{id}/inputs?tab=compound` (45) (+ history opened from Projects later in the file, unread) |
| `data-plan.spec.ts` | `/projects/{id}/dataroom?section=needs` (10, 35), asserts `inputs?tab=` hrefs (23), `/projects/any-project/data-plan` 308 (41-43), `nav-data-plan` absent |
| `auth-pages.spec.ts` | `/signin?return=/projects/start` (15, 21), `/signed-out`, `/`, `/account`, `/no-access`, `/projects/no-such-project/no-such-page`, `/help` |
| `admin-console.spec.ts` | `/`, `/admin`, `/admin/usage`, `/admin/companies/dev-tenant`, `/admin/limits`, `/admin/people`, `/admin/models`, `/admin/keys`, `/admin/pipeline`, `/admin/system` (all expect 404) |
| `review-sign.spec.ts` | `/projects/{id}/plan?tab=inputs` (22); asserts `step-start`, `step-inputs-locked`, `step-run-locked` testids |
| `may-change.spec.ts` | `/projects/{id}/dataroom` (59); per header also Inputs, Run and Review & sign (rest unread); routes the members read via `page.route` |
| `campaign-tabs.spec.ts` | seeded campaign with `project: ""`; header says `/campaigns/{id}?tab=` (visit lines unread) |
| `dataroom-to-map.spec.ts` | `/projects/{id}/dataroom?section=question` (50); header: Inputs, Review & sign, campaign page (later lines unread) |
| `fixtures/inputs.ts` | `SIDEBAR_PREFETCH` regex (48) hard-codes which sidebar links Next prefetches: `/`, `projects/start`, `<p>/library`, `<p>/history`; `finishStart`, `projectWithInputs` are API-only in the lines read |

Lower bounds from the verified rows (a spec is counted once per target):

| Target | Verified specs | Names |
|---|---|---|
| `/projects/start` or project `/start` | 5 | shell, console-shell, start-project, auth-pages, acceptance (+ likely dashboard, start-intake-words, dataroom-start-restored by name) |
| `/inputs` | 4 verified + more | console-shell, start-project, data-plan (href), acceptance; **inferred 14+**: all `inputs-*.spec.ts` (inputs-a11y, -blinded-follow, -blinded, -calculated-permeability, -cite-client-file, -data-cards, -files-by-area, -fill, -frame, -owner-job, -sheets-on-arrival, -task-first, -todo, -work, -workspace), model-inputs, may-change |
| `/review` (global) | 2 | shell, acceptance |
| `/plan` (Review & sign page) | 2 verified URL + more | acceptance, review-sign; by header: dataroom-to-map, may-change; **inferred**: model-plan, plan-viewer, review-tabs, slot-map, slot-review, rated-risk, release-model, published-model, blinding, vbe, run-plan |
| `/campaigns` (global, project Run, or `/campaigns/{id}`) | 3 verified + more | portfolio, project-frame, acceptance, (campaign-tabs by header); **inferred**: campaign-monitor, escalation-popup, feedback, vbe, run-plan, records |
| project root (Overview) | 3 | project-frame, dashboard, acceptance |
| `/work` | 3 | shell (via `/review`), portfolio, acceptance |

Inferred by name only (not read), likely Data room: `dataroom*.spec.ts` (16 files incl. dataroom-to-map), `client-*.spec.ts` (4), `delivery`, `compound-sources`,
`studies-client-sheets`, `upload-limits`, `digitize`, `digitize-pdf-figure`, `source-peek`, `applications`, `open-card`, `value-reuse`, `value-panel-url`,
`start-intake-words`, `estimate`. Shell/portfolio/project-level: `library`, `members`, `projects-archive`, `records`, `table-sort`, `target-size`, `plain-words`,
`readiness-strip`, `dashboard-partial`. Only with Keycloak: `oidc-signing` (excluded from the normal run by `playwright.config.ts:36`).

---

## (e) Roles

### Role names in the code

| Role | Where defined | Meaning in the code |
|---|---|---|
| `modeler-viewer` | `lib/oidc.ts:104` `ACCESS_ROLES`; `lib/help-sections.ts:15`; API `READ_ROLES` (`services/api/src/modeler_api/deps.py:25`) | Reads the projects shared with the person. Changes nothing |
| `modeler-curator` | same; API `WRITE_ROLES` (`deps.py:26`) | Creates projects and changes **own** projects (owner) |
| `modeler-reviewer` | same; API `WRITE_ROLES`; `MiddLead = require_role("modeler-reviewer")` (`deps.py:29`); `ownership.REVIEWER` | Curator rights + **signs** (MAP, records, escalation decisions) the projects shared with them. The "MIDD lead" in comments (`campaigns/page.tsx:23`) is this role |
| `modeler-qa` | same; API `READ_ROLES`; `memberships.QA`, `reads_only()` (`memberships.py:38`) | Reads **every project of the company**, changes and signs none. With curator or reviewer it adds nothing (`roleWords` says so) |
| `modeler-admin` | `ACCESS_ROLES`; `lib/help-sections.ts:6`; `admin_api.py` (`/admin/*`, `/me.admin`) | Platform console only. **Not in `READ_ROLES`**: an admin-only account passes the proxy but project reads would be refused by the API (not tested here) |
| owner (not a realm role) | `ownership.ensure_owner` / `may_change`; `memberships.owner()`; API `members.you_change_it`, web `useMayChange` | The project's creator: the only one who changes it. A project with no owner on record: its members change it |
| member / shared-with | `memberships.projects_of`, token `projects` claim | May open and read; with reviewer role may still sign |
| `can_decide` (per escalation) | `GET /escalations` field; `lib/portfolio.ts:55`, `EscalationPopup.tsx:46` | Computed by the API (R-S02): who may sign this escalation's decision |
| DEV principal | `auth.py:98-103` `DevVerifier` | Roles viewer+curator+reviewer, tenant `dev`, projects `*`, fresh loa2 step-up. **Not QA, not admin.** Never Part 11 |
| step-up | `auth.py:23-24,163-169`; web `lib/step-up.ts`, `StepUpDialog.tsx` | A signature needs `acr=loa2` and `auth_time` <= 300 s (403 `STEP_UP_REQUIRED` / `STEP_UP_STALE`) |

Mechanisms: the **proxy** admits any of the five roles (`proxy.ts:47`), else `/no-access`. **API** `Reader`/`Writer`/`MiddLead`
dependencies (`deps.py:27-29`) plus `owner_guard` on every router with `{project_id}`: a write passes for the owner, and for a
reviewer on exactly two routes (`POST .../signatures`, `POST .../plan:sign`, `ownership.SIGNING_ROUTES`); QA is refused first
(`may_change`). **Web** only decides what to offer: `mayChange()` (`lib/may-change.ts:14`; `WRITE_ROLES` curator/reviewer + members'
`you_change_it`), `ReadOnlyNotice`/`ReadOnlyControls`, `workItems` (`reviewer` may see the "To sign" item), `helpSections`
(admin sections), the sidebar's admin link (`/me.admin`).

### What each role may do per screen, as far as the code shows

| Screen | viewer | curator (owner) | curator (shared-with) | reviewer (owner) | reviewer (shared-with) | QA | admin only |
|---|---|---|---|---|---|---|---|
| DATA ROOM (dataroom, inputs, start, report) | read | read + write (drop files, confirm, send) | read; notice "Shared with you to read", drop and Run shown disabled | read + write | read (disabled controls) | read all company projects, write none | not a project role |
| MAP (plan) | read | read + edit the plan; **cannot sign** (no reviewer role) | read | read + edit + sign | read + **sign** (SIGNING_ROUTES) | read, never sign | n/a |
| RUN (campaigns, campaign page) | read | start campaign (owner write); decision only if `can_decide` (API: owner/reviewer rules) | read | start; decide | read; decide when `can_decide` | read | n/a |
| Project record (History, Documents, Compounds, Agent activity) | read | read; add documents (owner) | read | same | read | read | n/a |
| Members | read | add/remove with reason (owner only) | read | owner only | read | read | n/a |
| Settings | read | archive/restore (owner only) | read, told who owns it | owner only | read | read | n/a |
| Home / Your work / Projects / Campaigns | lists what they can open | + own items (steps waiting) | | + "To sign" items | + "To sign" items | all company projects; no items (cannot act) | n/a |
| Account / Help | all | all | | | | | + admin help sections |
| Admin console | 404 | 404 | | | | | all `/admin/*` |

Gaps relevant to "each role sees only what it may do": today a viewer sees the same pages with disabled buttons, and a curator
sees MAP's signature controls as far as the API's refusal (UNVERIFIED: whether `PlanCanvas` hides the sign button for non-reviewers; it
reads `/me` roles per the `may-change` header note "Review & sign still signs", not read here). Hiding a whole screen by role
needs a decision (which roles may open MAP/RUN at all) because the code has no such rule today.

### D-15 blinding on the shell/utility pages

Enforced by the **API** (`deps.py: redact`, `hidden_paths`, `blinded_sources`, `blinding_view`) before the web sees values, so every
page below inherits it: History (hidden paths withheld in versions), Documents (`blinded_sources` hides blinded originals and pages),
Compounds (CPF is the compound's, not external-study values), campaign/Run pages (`s.blinded` renders "blinded", `campaigns/page.tsx:108`),
agent runs (steps are model turns; not checked for study values). `Settings` shows the **state** of blinding and the withheld study ids
(`settings/page.tsx:40-46`: names, no values); the toggle is "Set on Review & sign" (link to `/plan`). Shell-level elements
(sidebar, breadcrumbs, notifications, Search, Home, Your work) show names, steps and counts only, no study values.

---

## (f) Project shell utilities: where each should live

| Page | Recommendation | Why (one sentence) |
|---|---|---|
| History (`/history`) | Project menu, "Record" group, outside the three; MAP links to its "Out of date" tab (and shows what changed since signing) | It is the cross-screen audit/signature/version record that all three screens write to, so it cannot belong to one of them |
| Members (`/members`) | Project menu; consider merging into Settings as a section (Settings already summarises it and links to it) | Who may open the project is project-level administration, owner-only, not part of the modelling flow |
| Settings (`/settings`) | Project menu | Owner, archive/restore and the blinding summary are project-level; its blinding link must point at MAP |
| Compounds (`/compounds`, `/compounds/[compound]`) | Project menu "Record"; deep-link the CPF from the Data room's values and from MAP | The CPF is the system of record and is read-only here, so it is a reference page, not a fourth workspace |
| Documents (`/library`) | Project menu "Record", plus an "Add documents" entry inside the Data room | The library is a cross-step ledger (who added what, withdrawn with a reason), but adding data is the room's job |
| Agent activity (`/agent-activity`, `/[runId]`) | Project menu "Record" (the agent-activity inventory decides whether RUN also shows the campaign's runs) | It is the "how it was made" record across Data room and Run, not a step |
| Project Overview (`/projects/[id]`) | Retire (OJ1(a)); redirect to the screen that waits | Its useful parts are re-homed per "Overview content to re-home" in (a) |

Implementation hint for the nav: delete the `Overview` item (SideNav.tsx:179) and `StepsNav` (:112-165); add a three-item
block; keep the `Records` and `Project` groups (SideNav.tsx:182-193) as the project menu. `useResource` reads of
`/projects/{id}/steps` stay (four rows folded to three).

---

## Summary

- Routes: **36 pages + 3 route handlers = 39** (10 are `/admin/*` = OUTSIDE:Admin; 5 help/account/sign-in-type pages; 21 portfolio/project/campaign pages, 14 of them under `/projects/[id]`), plus not-found, error, 13 loading files, one proxy, one config with 2 redirects.
- Redirects today: next.config 308 x2 (`/projects/:id/data-plan`, `/projects/:id/start`); page redirects `/review`->`/work`, conditional `/projects/:id/inputs`->`/dataroom`, `/signin`->return, `/no-access`->`/`; proxy: `/auth/login` or `/signin` (no/ended session), JSON 401 for `/api`, `/no-access` (no role); auth route handlers; client `location.assign` to `/auth/login` (401) and to `/campaigns/{id}` (campaign start). Full list with file:line in (c).
- Roles: `modeler-viewer`, `modeler-curator`, `modeler-reviewer` (= MIDD lead, signs), `modeler-qa` (reads all company projects, writes none), `modeler-admin` (console only), plus the non-realm notions owner, member/shared-with, `can_decide`, and the DEV principal (viewer+curator+reviewer, not QA/admin). Only `/admin/*` and `/no-access` gate by role in the web.
- e2e specs touching the targets (verified lower bounds, not a grep): `/start` 5, `/inputs` 4 (+14 inferred `inputs-*`), `/review` 2, `/plan` 2 (+ about 10 inferred), `/campaigns` 3 (+ about 6 inferred); project root 3; `acceptance.spec.ts` visits every route and fails on an unlisted page. 86 spec files in total. The real numbers need the grep in (d.2).
- Biggest traps: (1) `/review` is not Review & sign (that is `/plan`); (2) archived banner lives only on the Overview/Members/Settings; (3) API steps stay four, UI must fold to three; (4) campaigns with no project have no RUN page; (5) `acceptance.spec.ts` route table; (6) `STEP_ROUTES` and `inputsHref` are the two retargeting choke points.
