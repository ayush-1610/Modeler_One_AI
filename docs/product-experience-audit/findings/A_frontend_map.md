# A — Frontend map of the Modeler One web app (non-admin), for design review

Read-only audit of `/Users/ayush/Projects/Modeler_One_AI/apps/web`, made 2026-12-10 on branch `admin-console-refinement`.
All paths below are relative to `apps/web/` unless they start with `docs/`. "LOC" in the route table is the page file
plus every component it pulls in, directly or through other components (lib/ not counted), measured with an import-graph
script. Every component in `components/` is reachable from some route except `components/start/FilePicker.tsx`
(88 LOC; only a CSS comment still mentions it).

---

## 0. Route inventory

### 0.1 Redirects and gates
| Source | Behaviour | File |
|---|---|---|
| `/projects/:id/data-plan` | 308 to `/projects/:id/dataroom?section=needs` ("T18a: the Data plan lives in the room") | `next.config.mjs:16-18` |
| `/review` | `redirect("/work")` ("The review inbox is gone (the owner's decision of 2026-11-11)") | `app/review/page.tsx:5-7` |
| every page with Keycloak on | no session: `/signin?return=…`, or `/auth/login` if a session just ended; an API call gets 401 | `proxy.ts:39-46` |
| a signed-in person with no `modeler-*` role | `/no-access` | `proxy.ts:48-50` |
| `/signin`, `/signed-out`, `/no-access` | drawn without the sidebar (`SHELL_HEADER: none`) | `proxy.ts:23-25`, `app/layout.tsx:70-76` |
| `/no-access` with DEV sign-in | `redirect("/")` | `app/no-access/page.tsx:14` |
| `/signin` already signed in | `redirect(return)` | `app/signin/page.tsx:29` |
| `/auth/login`, `/auth/logout`, `/auth/callback` | route handlers, not pages | `app/auth/*/route.ts` |
| `/api/*` | rewritten to `MODELER_API_BASE` | `next.config.mjs:19-22` |

### 0.2 User-facing routes

Role gate notes: there are **no client-side role gates on most project pages**. The API refuses writes; the UI shows read-only state only in these places: `ProjectNotices` (Overview, Members, Settings), `PlanCanvas` (`writer === false`, `components/plan/PlanCanvas.tsx:286,349`), `MembersPanel` (`you_change_it`), escalation decisions (`can_decide`). On Start, the Data room, Inputs and Run, a viewer sees every write control and finds out it is refused only after clicking.

| Route | Purpose (from code, headings and copy) | Main components | API reads | Writes / actions | LOC (page + components) | Tabs / sections / query params | Who sees it |
|---|---|---|---|---|---|---|---|
| `/` | **Home**: "What waits on you, what is running, and where each program stands." Counters, Your work (top 5), projects (top 8), risk mix, recent campaigns | `components/portfolio/Home.tsx` (104), `components/projects/ProjectsTable.tsx` (118), `components/kit/Table.tsx` | `GET /projects?with=steps,owner`, `GET /campaigns`, `GET /escalations`, `GET /me` (`lib/reads.ts`) | "Create project" link; archive/restore via ProjectsTable (`/projects/{id}:archive`, `:restore`) | 780 | none | any signed-in role |
| `/work` | **Your work**: "Everything that waits on you, across your projects. Nothing is decided here" | `components/portfolio/Work.tsx` (51) | same four reads as Home | none (links only); filters by kind and project | 366 | client filters: text, kind, project | any role; items depend on owner or reviewer (`lib/portfolio.ts:48-79`) |
| `/projects` | **Projects**: "The projects you own or that are shared with you." Table or cards (stored in localStorage) | `components/portfolio/ProjectsView.tsx`, `ProjectsTable.tsx`, `ProjectCards.tsx` (83) | `GET /projects?with=steps,owner`, `GET /campaigns`, `GET /me` | "Create project"; archive/restore | 711 | Table/Cards toggle (`modeler-projects-view`) | any role |
| `/projects/start` | **Start a project** (sidebar calls it "Start from proposal"): drug, name, context, one drop zone; files marked Proposal feed the brief, the rest go to the Data room | `components/start/DropFiles.tsx`, `components/kit/Panel.tsx` | none | `POST /projects:initiate` (multipart, `dataroom=true`), then goes to `/dataroom` or `/start` | 301 | none | anyone reaches it; the API decides (curator+) |
| `/campaigns` | **Campaigns**: "Every campaign of the projects you are a member of." | `components/portfolio/Campaigns.tsx` (42) | `GET /campaigns`, `GET /projects` | none; status filter | 367 | client status filter | any role |
| `/campaigns/[campaignId]` | **One campaign**: facts, engine and "TEST ONLY" banners, stage table, time budget, GOF chart, rounds, ledger, influence map, feedback, S6 prediction, S7 package | `components/campaign/{Feedback,History,Vbe,OpenDecisionButton}.tsx`, `components/FoldError.tsx`, `components/kit/Chart.tsx`, `components/PackageDownloads.tsx`, `components/AutoRefresh.tsx` | `GET /campaigns/{id}`, `GET /campaigns/{id}/package` (Package tab only) | open the escalation decision (`OpenDecisionButton`, the `EscalationDecision` dialog with step-up); package downloads | 1,594 | `?tab=stages|fit|rounds|feedback|prediction|package` (Prediction only when S6 has run) | campaign's project members; deciding needs `can_decide` |
| `/projects/[id]` | **Project Overview**: where it stands and what to do next: steps table, questions of interest, recent activity, waiting on you, latest campaign, records | `components/project/ProjectNotices.tsx`, `kit/Badge.tsx`, `kit/StatusIndicator.tsx` | `GET /projects/{id}`, `/steps`, `/campaigns?project=`, `/audit`, `/members`, `/escalations`, `/me`, archived (`lib/reads.ts`, `lib/pipeline.ts`) | none (links only); primary button is the next step (`lib/portfolio.ts NEXT`) | 370 | none | members; read-only banner via ProjectNotices |
| `/projects/[id]/start` | **Step 1 · Start**: confirm what the agents read from the proposal, risk (ICH M15), scope gates. "Nothing is approved here: the one review is at the MAP signature." | `components/start/StartScreen.tsx` (219), `ShortBrief.tsx` (231), `RiskPicker.tsx` (274), `ScopeGates.tsx` (224), `FieldRow.tsx` (222), `Blocks.tsx`, `kit/SourcePeek.tsx` | `GET /brief` (polled while extraction runs), `/documents`, `/steps`, `/inputs`, `/client-data` | `PUT /brief`, `POST /brief/questions/{qid}`, `POST /brief:extract` ("Read the proposal again"), `POST /brief:from-dataroom` ("Fill from the Data room"), "Confirm all N drafts", "Continue to Inputs" | 1,769 | none | members; no client-side read-only state |
| `/projects/[id]/dataroom` | **Data room** ("Step 2 of 4 · Inputs"): "The client's delivery, read and checked: every value with the file, page and line it came from." Intake drop zone and Run, then a rail of grouped sections | `components/dataroom/DataRoom.tsx` (209), `Intake.tsx` (197), `overview.tsx` (462), `science.tsx` (493), `work.tsx` (510), `layout.tsx` (271), `SlotMap.tsx` (272), `requirements.tsx`, `DataNeeds.tsx` + `components/dataplan/DataPlan.tsx`, `BriefQuestions.tsx`, `ModelRisk.tsx`, `SourceDrawer.tsx` | `GET /dataroom`, `/dataroom/run` (polled every 1.5 s while running, 30 s while paused), `/dataroom/uploads`, `/dataroom/publication`, `/slots`, `/requirements`, `/brief`, `/documents`, `/client-data`, `/inputs`, `/steps`, file pages and parts | `POST /dataroom/uploads`, `/dataroom/run`, `/run:resume`, `/run/estimate`, `/dataroom/question`, `/decisions/{id}`, `/requests/{id}`, `/settle`, `/entered`, `/entered/withdraw`, `/slots/{id}/choose`, `/slots:verify`, `/dataroom/publish` ("Send to the model", signed), brief PUT and questions (same calls as Start) | 4,843 | `?section=` (overview, files, requirements, substance, adme, formulation, solubility, dissolution, clinical, observed, decisions, requests, plan, inputs, plus the added groups `needs` "Data plan" and `slots` "Model inputs by building block"; `decision:<id>` deep link); "Export report" | members; no client-side read-only state |
| `/projects/[id]/dataroom/report` | Printable **evidence report** (`?print=1` opens the print dialog) | `components/dataroom/Report.tsx` (132), reuses `SectionBody` | as the Data room | none (print) | 4,949 | `?print=1` | members |
| `/projects/[id]/inputs` | **Inputs** ("Step 2 of 4"): one workspace with areas To do, Compound, Products and dissolution, Clinical studies, Populations and individuals, Simulation settings, Client files | `components/inputs/InputsWorkspace.tsx` (972) and 68 more, e.g. `StudiesTab.tsx` (488), `InputRows.tsx` (455), `ObservedDatasets.tsx` (434), `InputsTodo.tsx` (422), `todo/LinkTable.tsx` (417), `todo/NotReadTable.tsx` (396), `TodoTab.tsx` (349), `cards/ConfirmPath.tsx` (343), `IndividualsTab.tsx` (340), `DatasetView.tsx` (331), `ClientConfirm.tsx` (327); the whole `components/delivery/*` (`DeliveryReview.tsx` 1,062, `LayoutEditor.tsx` 635, `MappingReview.tsx` 466, `FactsForm.tsx` 448, …); `components/client/SheetReader.tsx` (534), `ClientFiles.tsx` (395); `components/evidence/Digitizer.tsx` (286) | `GET /inputs`, `/inputs/choices`, `/client-data`, `/client-review`, `/delivery`, `/datasets`, `/evidence`, `/documents`, `/reading-queue`, `/value-reuse`, `/system`, `/plan`, `/brief`, `/me`, `/projects/{id}`, sheets and figures | about 50 write endpoints, among them `inputs:assemble`, `client-data/{sid}:map|:read|:triage|sheets:classify`, `client-review:confirm|finish|reopen|select`, `delivery:run`, `delivery/subjects/…:confirm|enter|override|spot-check`, `delivery/mappings:propose`, `regions:exclude|restore`, `values:assign`, `datasets/{id}:decide|overlay|reveal|study`, `datasets:digitize`, `evidence/{id}:choose|correct|decide`, `evidence:research`, `evidence:published-model`, `formulations/{name}:particles|release-model`, `dissolution/{id}:propose`, `documents:read-for-data`, `documents/{sha}:tag`, `reading-queue/{id}:again`, `access-requests/{id}:fulfil`, `brief/items:remove`; downloads: `client-data/template.xlsx`, `client-data/request.xlsx` | **15,530** (69 components) | `?tab=todo|compound|formulations|studies|individuals|settings|files`, `?only=1`, `?status=missing|to_confirm|to_decide`, `?at=<anchor>` | members; no client-side read-only state |
| `/projects/[id]/plan` | **Step 3 · Review & sign**: the signature panel (Draft with A5, signature note, "Approve and Sign"), then seven review tabs, the MS-01 canvas (D1/D2/D3 diagrams), blinding | `components/plan/PlanCanvas.tsx` (554), `D3Dag.tsx`, `Diagrams.tsx`, `RiskAndBudget.tsx`, `ReadOnly.tsx`, `components/review/{EstimationPlan 391, ValidationPlan, Applications 289, Credibility, ReviewTable}.tsx` | `GET /plan`, `/plan/review`, `/plan:view`, `/blinding`, `/documents`, `/steps`, `/me` | place a study in a role (dry run, then write), unlock, rebase ("Bring it up to date"), draft (A5), sign the MAP or its deviations (step-up), change blinding, edit estimation, validation, applications and VBE, "Run the campaign (P6)" | 2,905 | `?tab=studies|inputs|estimation|validation|applications|credibility|validator`; old `#review-*` anchors are honoured | read-only for anyone not a curator or reviewer (`writer === false`) |
| `/projects/[id]/campaigns` | **Run** (step 4; the sidebar and breadcrumb say "Run", the global nav says "Campaigns"): what a campaign lacks, "Run campaign", observed studies (first 10), this project's campaigns | `components/RunCampaignButton.tsx`, `kit/StepBlocked.tsx`, `kit/StepWaiting.tsx` | `GET /projects/{id}`, `/studies`, `/campaigns?project=`, `/steps` | `RunCampaignButton`: `POST …/questions/{qid}/campaign:prepare`, then signs the MAP, then starts the campaign (`lib/writes.ts`) | 548 | none | members; no client-side gate |
| `/projects/[id]/compounds` | **Compounds**: each compound's role and how complete its CPF is | inline table | `GET /projects/{id}`, `/system`, `/compounds/{c}/cpf` per compound | none ("Fill in on Inputs" links) | 175 | none | members |
| `/projects/[id]/compounds/[compound]` | **Compound Parameter Framework**: counts, "S0 readiness" meter, sortable parameter table, technical names | `kit/SortableTable.tsx`, `kit/Badge.tsx`, `kit/Clip.tsx` | `GET /compounds/{c}/cpf` | none | 417 | client filter and sort | members |
| `/projects/[id]/library` | **Documents** ("Project record"): every document, who added it, what it relates to, what the project took from it; withdraw with a reason, never delete | `components/library/LibraryTable.tsx` (303), `AddDocuments.tsx` (opens the same `AddData.tsx` 234 card), `TagProposals.tsx`, `brief/DocumentViewer.tsx` | `GET /library`, `/documents`, figures, pages, raw | `documents/{sha}:tag|:withdraw|:restore`, `documents:read-for-data`, uploads through AddData (`/client-data` or `/documents`) | 1,862 | none | members |
| `/projects/[id]/history` | **History** ("Project record"): audit trail, signatures, versions, out of date; a hash-chain chip | `components/records/HistoryTables.tsx` | `GET /audit`, `/stale`, `/artifacts`, `/artifacts/{kind}/{id}/history`, `/signatures` | none | 603 | `?tab=audit|signatures|versions|stale`, `?kind=&id=`, `?show=<kind>`, `?artifacts=all` | members |
| `/projects/[id]/agent-activity` | **Agent activity**: each AI agent run (agent, model, who, duration, tokens, refusals) | `components/records/AgentRuns.tsx` | `GET /agent-runs?limit=50&before=` | none | 441 | `?before=` paging | members |
| `/projects/[id]/agent-activity/[runId]` | **One agent run**: facts and every step | `AgentRuns.tsx` (`RunSteps`) | `GET /agent-runs/{run}` | none | 441 | none | members |
| `/projects/[id]/members` | **Members**: "Who may open this project, and its owner, the one who changes it." | `components/members/MembersPanel.tsx`, `ProjectNotices.tsx` | `GET /projects/{id}`, `/members`, archived | `POST /members`, `POST /members:remove` (owner only) | 291 | none | members; the owner changes them |
| `/projects/[id]/settings` | **Settings**: owner and archive, blinding (read only, "Set on Review & sign"), shared with (links to Members) | `components/project/ArchiveControl.tsx`, `ProjectNotices.tsx` | `GET /projects/{id}`, `/members`, `/blinding`, archived | archive and restore with a reason (owner) | 401 | none | members; the owner archives |
| `/help` | **Using Modeler One**: renders `docs/USING_THE_TOOL.md` (492 lines) with a contents list | `kit/index.tsx` (`Hero`), `lib/markdown.tsx` | the file system (`readFile`) | none | 177 | `#<section>` | any role |
| `/account` | **Your account**: who you are, your roles in words, sign-in and security | `kit/index.tsx` | `GET /me`, the id-token cookie | external link to Keycloak's account page; Sign out | 205 | none | any role |
| `/signin` | "Login" (Keycloak) or "Development sign-in" | `components/auth/AuthPage.tsx` | none | "Lets Go →" to `/auth/login` | 115 | `?return=`, `?problem=` | public |
| `/signed-out` | "Login" with a "You have signed out" banner | `AuthPage.tsx` | none | "Lets Go →" | 95 | none | public |
| `/no-access` | "Your account has no access yet" | `AuthPage.tsx` | the access-token cookie | "Try again", "Sign out" | 105 | none | Keycloak user with no `modeler-*` role |

### 0.3 Admin console (audited separately, listed only)
`/admin` (Overview), `/admin/companies`, `/admin/companies/[tenantId]` (`?tab=`), `/admin/people`, `/admin/models` ("Agents and models"), `/admin/keys`, `/admin/limits`, `/admin/usage` (`?since=&tenant_id=&priced_as=&by=`), `/admin/pipeline` ("Intake pipeline", `?since=`), `/admin/system` ("System status"). The navigation appears only when `GET /me` says `admin` (`components/shell/SideNav.tsx:217,231`). `/admin/loading.tsx` exists.

---

## 1. Navigation model

### 1.1 Shell
- `app/layout.tsx:77-93`: `AppShell` holds `SideNav`, and `PageBar` above every page. `EscalationPopup` is a global flash bar for open escalations (`components/campaign/EscalationPopup.tsx`).
- `components/shell/PageBar.tsx`: a menu button (on phones), **Breadcrumbs**, a **Notifications** bell (the first 6 work items, then "Your work"), a **Help** icon (`/help`), and an **API** live dot that re-checks when clicked ("The API answers: live data").
- `components/Nav.tsx` holds only the `Logo`; the comment at `:3-4` says the navigation itself moved to `components/shell`.

### 1.2 Global sidebar (`components/shell/SideNav.tsx`)
| Label | Target | Line | Notes |
|---|---|---|---|
| Modeler One (logo) | `/` | 222 | |
| **Start from proposal** (primary) | `/projects/start` | 58-60 | the page's own heading is "Start a project"; Home and Projects call the same action "Create project" |
| Search ⌘K ("Go to project") | popover over `GET /projects`, links to `/projects/{id}`, "All projects" | `Search.tsx:44-58` | searches projects by name or drug only |
| Home | `/` | 63 | |
| Your work (+count) | `/work` | 65-70 | |
| Projects | `/projects` | 72 | active only when the path is exactly `/projects`, so it is not lit inside a project |
| Campaigns | `/campaigns` | 73 | also lit on `/campaigns/[id]`, where the breadcrumb says Projects / X / Run |
| Platform → Admin console | `/admin` | 83-85 | owner only |
| Help | `/help` | 234 | the same link is also an icon in the PageBar |
| (name) → `/account`; Sign out → `/auth/logout` | | `Account.tsx:19-31` | DEV shows "Development sign-in / no named user" |

### 1.3 Project sidebar (when the path is `/projects/{id}/…`)
| Group | Label | Target | Line |
|---|---|---|---|
| Project | (project name) | none | 164 |
| | **Add data** (button → `AddData` dialog) | modal | 166-168, 186 |
| | Overview | `/projects/{id}` | 170 |
| Workflow | **1 · Start** | `/start` | 89, 124 |
| | **2 · Data** | **`/dataroom`** (special case at line 124) | 124 |
| | ↳ Data room | `/dataroom` | 146 |
| | ↳ Inputs | `/inputs` | 147 |
| | **3 · Review & sign** | `/plan` | `lib/pipeline.ts:28` |
| | **4 · Run** | `/campaigns` | `lib/pipeline.ts:29` |
| Records | Compounds / Documents / History / Agent activity | `/compounds`, `/library`, `/history`, `/agent-activity` | 174-178 |
| Project | Members / Settings | `/members`, `/settings` | 182-183 |

Steps 3 and 4 are locked ("after Start") until Start is done; the hover title joins raw reason strings: `title={\`Finish Start first: ${start!.reasons.join("; ")}\`}` (`SideNav.tsx:132`). The unlocked title runs them through `stepReason()` (line 123).

### 1.4 Breadcrumbs (`components/shell/Breadcrumbs.tsx`)
Projects / {name} / {page}. "Data" is an unlinked crumb above both Data room and Inputs (lines 15-16). Campaign pages read the campaign's project and show Projects / {name} / Run / Campaign {id} (lines 71-73). No crumbs on `/`, `/account` or `/review`.

### 1.5 The intended journey and where it breaks
Sign in (`/signin` "Login" → Keycloak) → Home `/` → "Create project" or "Start from proposal" → `/projects/start` → with client files: **Data room**; without: **Start** (`app/projects/start/page.tsx:45`) → Start "Continue to Inputs" → **`/inputs`** (`StartScreen.tsx:173`) → Data room "Send to the model" (`components/dataroom/work.tsx:414-443`) and/or Inputs `inputs:assemble` → **Review & sign** `/plan` "Approve and Sign" → "Run the campaign (P6)" → `/campaigns/{id}` → Package (S7) tab → downloads.

Breaks and mismatches:
- **Step 2 has two homes and three targets.** The sidebar's "2 · Data" opens `/dataroom` (`SideNav.tsx:124`). `STEP_ROUTES.inputs` is `/inputs` (`lib/pipeline.ts:27`), so the Overview steps table, "Your work" items ("Finish the inputs"), the Overview's primary button and Start's "Continue to Inputs" all land on `/inputs`. `/projects/start` lands on `/dataroom`. The Data room's own docstring says the two "live side by side until the owner retires the old reading paths" (`app/projects/[projectId]/dataroom/page.tsx:9-10`).
- **The step's name changes from surface to surface.** Sidebar "2 · Data"; `STEP_NAME.inputs = "Data"` (`lib/portfolio.ts:24`); Data room eyebrow "Step 2 of 4 · Inputs" (`dataroom/page.tsx:16`); Inputs eyebrow "Step 2 of 4", title "Inputs" (`InputsWorkspace.tsx:385`); `NEXT.inputs = "Finish the inputs"`.
- **On a campaign page the project context disappears.** `/campaigns/[id]` sits outside `/projects/…`, so the sidebar drops the project's navigation and lights global "Campaigns", while the breadcrumb places the page under the project's Run (`Breadcrumbs.tsx:71-73` against `SideNav.tsx:214-215`).
- **Step 4 has three names.** Sidebar "4 · Run", page title "Run" (`campaigns/page.tsx:51`), route `/campaigns`, global nav "Campaigns", panel "Run a modeling campaign", Overview link "Run" (`app/projects/[projectId]/page.tsx:140`).
- **Error and 404 buttons say "Projects" but go to Home** (`href="/"`): `app/error.tsx:17` ("go back to the projects"), `app/not-found.tsx:12`.
- **The `/projects/start` eyebrow reads "Step 1 · Start"** (`app/projects/start/page.tsx:55`), the same words as the project's own Start step, though this page creates the project and the project's Start page is a different screen.

---

## 2. Duplicate or overlapping paths

| Overlap | Where | Evidence |
|---|---|---|
| **"What waits on me": seven surfaces** | `/work` (`components/portfolio/Work.tsx`); Home "Your work" table (`Home.tsx:60-67`); PageBar bell (`PageBar.tsx:25-59`); sidebar count (`SideNav.tsx:54-70`); Overview "Waiting on you" (`app/projects/[projectId]/page.tsx:129-138`); Data room Overview "Needs you" card (`components/dataroom/overview.tsx:208`); Inputs "To do" tab (`InputsWorkspace.tsx:755`); and the EscalationPopup flash bar | `/review` already redirected here (`app/review/page.tsx`). Home's counter "Waiting on a person" counts projects with any `needs_you` step, whoever it waits on (`Home.tsx:29,39`), so it can differ from the sidebar's "Your work" count, which counts only this person's items |
| **Data room vs Inputs** (both step 2) | `/dataroom` (4.8k LOC) and `/inputs` (15.5k LOC) | The Data room has sections `inputs` ("No PK-Sim input yet", `work.tsx:490`), `observed`, `formulation`, `dissolution`, `clinical`, `files`, `requests`, `decisions`. Inputs has areas Compound, Products and dissolution, Clinical studies, Client files, and its To do holds ask-the-client requests. Each page has its own send or assemble: Data room `dataroom/publish` (`work.tsx:433`); Inputs `inputs:assemble` (`InputsWorkspace.tsx:359`) |
| **Start vs Data room (the brief)** | `/start` and the Data room's Overview question card, `BriefQuestions.tsx`, `ModelRisk.tsx` | `ModelRisk.tsx:3-7`: "Moved exactly as it is on Start … Start's own picker, the same brief, the same PUT". `BriefQuestions.tsx:3-5` likewise for the brief's question fields, with "Read the proposal again" and "Confirm all N drafts" on both pages. Start adds "Fill from the Data room" (`StartScreen.tsx:122-129`), and Start shows "The Data room says otherwise" advice (`StartScreen.tsx:190-200`). The same question, risk and drafts can be edited in two places |
| **Data room "plan" section vs Review & sign** | `components/dataroom/work.tsx:315-318` ("What each simulation is compared with"; copy at `:328` "signed with the Modeling Analysis Plan") against `/plan` | Two "plan" views; the Data room also has a "Data plan" group (`DataRoom.tsx:131`), which is what used to be `/data-plan` |
| **Four ways to add files, three back-end intakes** | `/projects/start` (`POST /projects:initiate` with `dataroom=true`; client files go to the Data room); sidebar **Add data** and Documents' **Add documents** (`components/library/AddData.tsx:116,123`: `/client-data` or `/documents`, "the agent reads it on Inputs"); Data room drop zone (`components/dataroom/Intake.tsx:137`: `/dataroom/uploads`); Inputs `AddDataMenu.tsx`, `ClientFilesTab.tsx:229`, `TabFiles.tsx:55` (`/client-data`) | A client file sent from the sidebar is read on Inputs, while the same file dropped on the Data room is read by the Data room run. Start's hint says "Add more files with + Add data in the sidebar" (`components/start/Blocks.tsx:96`). The Run page's "Add data" is a link to `/inputs?tab=studies` (`campaigns/page.tsx:86`), not the dialog the sidebar's "Add data" opens |
| **Files listed in three places** | Documents `/library` (`LibraryTable.tsx`); Inputs "Client files" tab; Data room "files" section (`overview.tsx:411`, "{n} files") | Each has its own reading status and actions |
| **Two ways to start a campaign, one of which signs the MAP** | `/plan` "Run the campaign (P6)" after "Approve and Sign" (`PlanCanvas.tsx:372-380`); `/projects/[id]/campaigns` "Run campaign" (`components/RunCampaignButton.tsx:32-56`) | `RunCampaignButton` **generates the MAP, signs it and starts the campaign in one click**; its label says only "Run campaign". The panel copy explains it (`campaigns/page.tsx:75-79`), but this is a second signing path beside Review & sign. They also stage different data: uploaded studies vs the MAP's staged inputs (`campaigns/page.tsx:45-47`) |
| **Campaign lists in four places** | `/campaigns`; `/projects/[id]/campaigns` "Campaigns" panel; Home "Recent campaigns" (`Home.tsx:84-99`); Overview "Latest campaign" (`page.tsx:139-150`) | Home takes `campaigns.slice(-5).reverse()` and the Overview `campaigns.at(-1)`, both assuming the API's order |
| **History vs Overview activity vs Agent activity vs campaign decisions** | History Audit tab and Overview "Recent activity" both read `/audit`, the Overview showing raw `<code>{e.action}</code>` (`page.tsx:118`); Agent activity is separate; History's Signatures tab includes escalation decisions, which the campaign's Feedback tab also lists | Four record views with different filters |
| **The CPF in four places** | `/compounds` (completeness "42 %"); `/compounds/[c]` ("S0 readiness", "42%"); Inputs "Compound" tab; Plan "Overall Data" list headed "CPF v1" | |
| **Settings vs Members** | Settings "Shared with" repeats the member list and links to Members (`settings/page.tsx:50-55`); Settings "Blinding" is read only, "Set on Review & sign" | |
| **Overview "Records" panel vs sidebar Records** | `app/projects/[projectId]/page.tsx:151-162` repeats the sidebar's Compounds, Documents, History, Members, Settings links | |
| **Projects lists** | `/projects`; Home `ProjectsTable limit={8}`; ⌘K Search; Project Cards | Fine as summaries, but Home and Projects both carry "Create project" |
| **`/projects/start` vs `/projects/[id]/start`** | Different jobs (create a project vs step 1), both labelled "Start" | `/projects/start` eyebrow "Step 1 · Start"; crumb "Start from proposal"; the project page crumb is "Start" |
| **Help, twice** | sidebar Help (`SideNav.tsx:234`) and PageBar Help icon (`PageBar.tsx:78`) | |

---

## 3. Suspicious UI

**There are no `TODO`, `FIXME`, "coming soon", lorem or mock data in `app/` or `components/`.** `lib/types.ts:1` and `lib/api.ts:76-77` state that the sample data was removed and that pages show the problem rather than sample data. That holds: missing reads render `ApiProblem`.

Hardcoded business values:
- `app/campaigns/[campaignId]/page.tsx:72-73`: `const foldLimit = c.modelRisk === "high" ? 1.25 : c.modelRisk === "low" ? 2 : 1.5;`, labelled "ICH M15 acceptance tiers". This duplicates the SME-governed `pbpk_acceptance_criteria.yaml` (today it matches: 1.25 / 1.5 / 2.0) in the browser. It drives the "Acceptance: within X-fold" fact and every `FoldError` band. If the ruleset changes, the page silently disagrees with the backend's verdicts. The ruleset is UNVERIFIED, but the page shows the numbers as settled.
- `components/FoldError.tsx:11`: default `limit = 1.5`.
- `components/inputs/InputRows.tsx:173` and `lib/words.ts:441`: "more than 2-fold apart" / "the sources disagree more than 2-fold": a conflict threshold written into copy.
- `app/account/page.tsx:59`: "Ends after 30 minutes without use", a Keycloak session setting written into copy.
- `app/projects/[projectId]/campaigns/page.tsx:74`: "MS-01 · S0 → S7".
- `components/plan/PlanCanvas.tsx:418,430`: "**CPF v1** and the study catalog", "CPF v1 ({n})", always "v1", while the compound page shows the real version (`compounds/[compound]/page.tsx:29`).
- `docs/USING_THE_TOOL.md:44` (the Help page): "(1.5-fold at medium risk)".

Internal codes in user-facing labels:
- `PlanCanvas.tsx:360` "Draft with A5"; `:359` "A5 is drafting the rationale"; `:380` "Run the campaign (P6)".
- `components/client/ClientFiles.tsx:207` "Agent A4 is sorting the unsorted sheets."
- `app/campaigns/[campaignId]/page.tsx:30` tab labels "Prediction (S6)", "Package (S7)"; Rounds column `<code>{r.action}</code>` (line 199).
- `app/projects/[projectId]/page.tsx:118` audit `<code>{e.action}</code>`; `lib/portfolio.ts:60` escalation detail is `reasonCode.replace(/_/g," ").toLowerCase()`.
- `app/projects/[projectId]/agent-activity/[runId]/page.tsx:27` the status chip is the raw value lowercased.

Disabled controls with no stated reason:
- `PlanCanvas.tsx:358` "Draft with A5": `disabled={!view.agents.enabled || view.running || signed}`, with no `title` (the "Approve and Sign" button next to it does have one, `:363-364`).
- A recurring pattern: a button stays disabled until a reason is typed, with no hint that a reason is needed: `PlanCanvas.tsx:211` (blinding), `components/plan/Diagrams.tsx:51` ("Fix again"), `components/review/EstimationPlan.tsx:106`, `components/review/Applications.tsx:209`, `components/brief/BriefList.tsx:83` ("Remove it"), `components/start/RiskPicker.tsx:136`, `components/dataroom/work.tsx:166` ("Enter"), `work.tsx:442` ("Send to the model" needs a "Why now" chip), `components/inputs/ObservedDatasets.tsx:167`.
- `StartScreen.tsx:172` "Continue to Inputs" is disabled; the explanation is in the text beside it, which is acceptable.

Other:
- "Lets Go →" (missing apostrophe) at `app/signin/page.tsx:25,38` and `app/signed-out/page.tsx:21-22`. The page title is "Login" (`signin/page.tsx:31`, `signed-out/page.tsx:15`), while the button elsewhere says "Sign in" and `/account` says "Sign out".
- "study(ies)" at `campaigns/page.tsx:77`.
- `components/start/FilePicker.tsx` is dead code (no importer).
- `components/shell/Account.tsx:17` shows the avatar "M1" for the DEV user.
- The Inputs banner prints raw reasons: `start.reasons.join(" · ")` (`app/projects/[projectId]/inputs/page.tsx:33`); elsewhere they go through `stepReason()`.
- The 404 copy mentions internal history: "the page may have been retired in the redesign" (`app/not-found.tsx:11`).

---

## 4. Dense components and control-heavy pages

### 4.1 The 15 largest components (LOC)
| # | File | LOC |
|---|---|---|
| 1 | `components/delivery/DeliveryReview.tsx` | 1,062 |
| 2 | `components/inputs/InputsWorkspace.tsx` | 972 |
| 3 | `components/delivery/LayoutEditor.tsx` | 635 |
| 4 | `components/plan/PlanCanvas.tsx` | 554 |
| 5 | `components/client/SheetReader.tsx` | 534 |
| 6 | `components/admin/AgentModels.tsx` | 511 |
| 7 | `components/dataroom/work.tsx` | 510 |
| 8 | `components/dataroom/science.tsx` | 493 |
| 9 | `components/inputs/StudiesTab.tsx` | 488 |
| 10 | `components/delivery/MappingReview.tsx` | 466 |
| 11 | `components/dataroom/overview.tsx` | 462 |
| 12 | `components/inputs/InputRows.tsx` | 455 |
| 13 | `components/delivery/FactsForm.tsx` | 448 |
| 14 | `components/inputs/ObservedDatasets.tsx` | 434 |
| 15 | `components/inputs/InputsTodo.tsx` | 422 |

Also `lib/inputsWork.ts` is 1,602 LOC and `lib/words.ts` 1,260 LOC (the copy layer). In total, `components/` has 158 files and 27,022 LOC.

### 4.2 Controls per route (buttons / forms / inputs+textareas / selects, over the whole component closure)
| Route | button | form | input | select |
|---|---|---|---|---|
| `/projects/[id]/inputs` | **236** | 6 | **133** | **52** |
| `/projects/[id]/dataroom` | 84 | 4 | 22 | 10 |
| `/projects/[id]/plan` | 59 | 0 | 39 | 7 |
| `/projects/[id]/start` | 36 | 0 | 11 | 5 |
| `/projects/[id]/library` | 22 | 0 | 7 | 8 |
| `/campaigns/[id]` | 11 | 0 | 8 | 1 |
| `/projects` | 10 | 0 | 3 | 0 |

The files with the most controls are `components/client/SheetReader.tsx` (46: 24 inputs, 13 selects), `DeliveryReview.tsx` (30), `components/review/EstimationPlan.tsx` (28), `StudiesTab.tsx` (27), `components/evidence/Digitizer.tsx` (26) and `components/dataroom/work.tsx` (25).

---

## 5. Loading, empty and error states

**Loading** (`loading.tsx`): root `app/loading.tsx` (`PageSkeleton`), `admin`, `signin`, `signed-out`, `no-access`, `campaigns/[campaignId]`, `projects/[projectId]` (covers Overview and every child that has no file of its own), and titled skeletons for `inputs`, `plan`, `start`, `library`, `agent-activity`, `history`, `dataroom`. `/`, `/work`, `/projects`, `/campaigns`, `/help` and `/account` fall back to the root skeleton.

**Error**: only `app/error.tsx` (one boundary for the whole app; no per-segment `error.tsx`, no `global-error.tsx`). A missing project is not a 404: each page renders `ApiProblem` "Project X does not exist." itself (`page.tsx:30`, `campaigns/page.tsx:33`). `app/not-found.tsx` handles unknown addresses, and non-owners who open `/admin`.

**Suspense**: `app/projects/[projectId]/dataroom/page.tsx:20` ("Opening the Data room…"), `dataroom/report/page.tsx:13` ("Laying out the report…"), `components/kit/StepWaiting.tsx:14` (fallback `null`), `components/admin/Attention.tsx`. Client pages show text such as "Loading the project…" (`StartScreen.tsx:60`), "Computing the MS-01 default plan…" (`PlanCanvas.tsx:279`) and "Reading your projects…" (`Search.tsx:53`).

**FoldError is not an error component.** `components/FoldError.tsx` draws prediction fold-error on a log scale. It is used only in the campaign Rounds table (`app/campaigns/[campaignId]/page.tsx:200-201`).

**Partial-failure handling is good**: Home names each read that failed instead of showing 0 (`app/page.tsx:17-21`), and the counters show "—" with "could not be read".

**Empty-state copy.** Most messages say what is missing and how it gets filled:
- "No campaign has run yet. A campaign runs once the project's plan is signed." (`Campaigns.tsx:40`)
- "No agent has run on this project yet. Agents run when they are switched on…" (`AgentRuns.tsx:43`)
- "No question of interest yet: it is set on Start." (`page.tsx:86`)
- "No fit yet: the predicted and observed concentrations appear once a stage has run." (`campaigns/[id]/page.tsx:176`)

Weaker ones:
- "No PK-Sim input yet." (`work.tsx:491`), with no next step.
- "Nothing recorded yet. Start with the technical proposal." (`history/page.tsx:153`), shown on a project that already exists.
- "No such section." (`DataRoom.tsx:56`)
- "No programs yet." (`Home.tsx:76`), where every other page says "projects".
- Home and Work show "Campaign not recorded yet" in the **Project** column (`Home.tsx:64`, `Work.tsx:42`).

---

## 6. Microcopy and terminology

| Concept | Variants (file:line) |
|---|---|
| New project | "Start from proposal" (`SideNav.tsx:59`, `Breadcrumbs.tsx:37`); "Start from a proposal" (`not-found.tsx:13`); "Create project" (`projects/page.tsx:13`, `Home.tsx:46`); "Start a project" (page title) and "Start the project" (button) (`projects/start/page.tsx:55,95`) |
| Step 2 | "2 · Data" (sidebar), "Data" (crumb, `STEP_NAME`), "Inputs" (eyebrow, page title, `NEXT`), "Data room", "Data plan" (Data room group `DataRoom.tsx:131`, old route) |
| Step 3 / its artefact | "3 · Review & sign" (sidebar), route `/plan`, "Model plan v{n} · the signature" (`PlanCanvas.tsx:338`), "MAP", "Model Analysis Plan" (`RunCampaignButton.tsx:32`), "Modeling Analysis Plan" (`dataroom/work.tsx:328`), "Sign the MAP" (`lib/portfolio.ts:22`), "Approve and Sign" (`PlanCanvas.tsx:369`) |
| Step 4 | "4 · Run", "Run" (title), "Campaigns" (global nav), "Run campaign", "Run the campaign", "Run the campaign (P6)", "Run a modeling campaign" |
| The word "Run" | step 4; an agent run ("Run {id}" crumb, `Breadcrumbs.tsx:46`); the Data room's read button "Run" / "Run again" (`Intake.tsx:178`); "Running now"; campaign rounds |
| project / program | "programs" on Home (`Home.tsx:40,45,74,76`); "projects" everywhere else |
| modelling / modeling | 3 "modelling" (`campaigns/page.tsx:51`, `dataroom/overview.tsx:33`, `DataRoom.tsx:176`) vs 11 "modeling" (`campaigns/page.tsx:74`, `layout.tsx:63`, `dataroom/science.tsx:299,305,371,392,434`, …). The same page uses both (`campaigns/page.tsx:51` vs `:74`) |
| Files | "Documents" (nav), `/library` (route), "Project record" (eyebrow), "Client files" (Inputs tab), "files" (Data room section), "Add data" / "Add documents" |
| Waiting work | "Your work", "Waiting on you", "Needs you", "Waiting on a person", "Notifications", "To do", "things still need you" |
| Sign-in | "Login" (title), "Sign in with your company account", "Lets Go →", "Development sign-in" |
| Completeness | "Complete … 42 %" (`compounds/page.tsx:36`) vs "S0 readiness … 42%" (`compounds/[compound]/page.tsx:39`); percentage spacing also varies ("42 %" vs "42%") |
| Home table header | the column labelled "Status" shows the work kind ("To sign" / "To decide") (`Home.tsx:65`, `Work.tsx:44`) |
| Overview | "Overview" names the project home, the Data room's first section (`DataRoom.tsx:27`) and the admin home |

---

## 7. Help and first-run experience

**Home for a new user** (`components/portfolio/Home.tsx`): the hero "Home", "What waits on you, what is running, and where each program stands."; four counters at 0 ("Projects 0 across 0 compounds", "Running now 0", "Waiting on a person 0", "Open questions 0"); the Your work table "Nothing waits on you."; the projects table "No projects yet. Create one from a client's proposal." (`ProjectsTable.tsx:95`); "Risk across programs: No programs yet."; "No campaign has run yet." There is no welcome, no picture of the four steps and no link to Help or a sample project. The single call to action is "Create project". The "Open questions" counter links to `/projects`, where questions are not shown (`Home.tsx:40`).

**`/work` for a new user**: the heading "Your work", the lede "Everything that waits on you … Open goes to the page where it is decided.", and an empty table "Nothing waits on you." with filters for kind and project.

**`/help`** renders `docs/USING_THE_TOOL.md` from disk (`app/help/page.tsx:13-25`):
- **It opens with operator material, not modeller material.** §1 "Start the tool on the server (from the Mac)" with `bash deploy/dev/deploy_to_server.sh`; §2 `ssh adt-server 'bash …/seed_examples.sh'`. This shows every user the internal hostname `adt-server` and its deploy scripts.
- Admin-only sections are shown to all roles: §6b "AI model keys, end to end", §6c "People and companies (the admin console)", §6d agent costs.
- **It is out of date against the UI.** §4 (lines 54-59) says the top bar holds "Your work … **All projects**", but the PageBar has a bell, Help and the API dot. It says the project sidebar lists "**Data plan**", which moved into the Data room (`next.config.mjs:16`).
- The section order does not follow the four steps: 6 "client's spreadsheets (on Inputs → Studies)", 6a Data room, 7 "Inputs (step 2)", 8 "Review & sign (step 3)". Step 1 and step 4 have no section of their own.
- If the file is missing on the server, the page says "The guide (docs/USING_THE_TOOL.md) is not on this server. It is in the repository." (`help/page.tsx:33`), which is a developer message.

**Sign-in**: `/signin` shows "Login", "Please continue …", "Sign in with your company account.", "Lets Go →" and Part 11 notes; DEV shows a warning banner "For testing with made-up data only". `/no-access` lists the roles and points to "Admin → People". `/account` describes each role in words (`app/account/page.tsx:13-19`), including "QA: no project access yet".
