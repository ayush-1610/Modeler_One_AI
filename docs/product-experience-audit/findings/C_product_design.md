# C. Product intelligence, product evolution and design-system heritage: Modeler One

Read-only study, 2026-12-10, branch `admin-console-refinement` (HEAD `5abaaefd`). Nothing in the repo was changed.
CHANGELOG.md was only grepped. All paths are relative to `/Users/ayush/Projects/Modeler_One_AI` unless absolute.

---

## Part 1: Product intelligence

### 1.1 What problem it solves
- PBPK modelling on the open OSP engine (ospsuite 12.4.4, PK-Sim 12.3.173, run headless on Linux through
  `services/engine-worker/r/run_job.R`) is slow, manual and hard to defend to a regulator. Modeler One turns a client's
  messy delivery (proposal, CSRs, sheets, SDTM, dissolution, PDFs) into a **regulator-reviewable model package**:
  - every input value carries its source, quote and grade;
  - a signed analysis plan (the MAP) is fixed before any run (ICH M15 §4.1);
  - an automated stage loop (MS-01: S0 readiness, S1 IV, S2 oral fasted, S3 formulation/fed, SM metabolites, SJ joint
    refinement, S4 internal validation, S5 external validation, S6 prediction/application, S7 report and package) fits
    and judges on real PK-Sim;
  - the package is a reproducible bundle: manifest, `rerun_all.R`, `.pksim5` projects, a MAR in PDF/A. Export is blocked
    unless a fresh-engine re-run reproduces the results at 1e-6.
  Sources: `docs/CONTINUATION_PACKAGE.md` "30-second state", `docs/WORKFLOW_AND_AUTOMATION.md` §2, §5.
- There are two goals: (1) a package that survives FDA/EMA review under ICH M15 and 21 CFR Part 11; (2) simulations
  plus parameter identification finished within 1 hour on the owner's 3 servers.
- The defining product rule: **"A result counts only if it ran on real PK-Sim."** Stub and analytical engines are test
  fixtures. A run on one is labelled "Not a PBPK result" on every page (`docs/USING_THE_TOOL.md` intro).

### 1.2 Buyers and users
- **Buyer:** a PBPK/MIDD consultancy or sponsor modelling group that delivers models to pharma clients and regulators.
  The validation set's cases show the market: generic VBE and site change, food effect, DDI, genotype, renal impairment,
  for FDA, EMA, PMDA and Health Canada (`validation/`, CONTINUATION §4.0i). The owner's corpus of 30 client project
  folders points to a services business that productises its own work.
- **Users:** the modellers who build models from client deliveries, the MIDD leads and reviewers who sign, QA, the
  platform owner who runs the tenants, keys and models, and an SME who signs the science. Tenancy is per company: a
  "company" is a client tenant, and each has a data-egress setting ("where its files may go").

### 1.3 Personas, mapped to real roles
Roles: `services/api/src/modeler_api/deps.py:25-29`, `keycloak_admin.py:40`, `memberships.py:34`; the permission
matrix is in `design-review/PRODUCT_SITEMAP.md` §5.

| Persona | Role in code | What they do | Notes |
|---|---|---|---|
| Modeller | `modeler-curator` (owner of a project) | Creates the project ("Start from proposal"), drops the delivery, works the Data room (accept or pick one per slot, decisions, data requests), Inputs, Review & sign preparation, starts campaigns | Highest-frequency user. Only the owner edits; shared members read |
| Reviewer / MIDD lead | `modeler-reviewer` (`MiddLead` dependency) | Signs the MAP ("Approve and Sign"), decides escalations (signed), signs deviations and evaluations; read+sign on shared projects | The signer. Step-up (`acr=loa2`, `auth_time` ≤ 300 s) on every signature |
| QA | `modeler-qa` | Reads every project of its company. Changes and signs nothing (R-S05, slice 8) | Read-only audit persona; History, signature register, agent activity |
| Viewer | `modeler-viewer` | Reads own/shared projects | |
| Company admin | **does not exist as a role** | Company settings (people, where files may go, projects given) are done by the platform admin on Admin → Companies → company | Gap: no per-tenant admin persona |
| Platform owner | `modeler-admin` | Admin console `/admin`: Overview "Needs attention", Companies, People, Agents and models, Keys, Limits, Usage and cost, Intake pipeline, System status. 24 step-up + reason + audited writes | No impersonation, no password through the platform, nothing erased (admin plan, 2026-11-10) |
| SME (scientific) | no role. Works through docs | Signs the UNVERIFIED rulesets, slot catalog, acceptance tiers and MS-01 items (`docs/SME_SIGNOFF.md`, `docs/sme/2026-12-review-pack-p1.md`: 525 markers, 39 items, 14 P1) | The UI shows "UNVERIFIED"/"PROVISIONAL" wherever a rule is not signed (DESIGN_SYSTEM §6) |

### 1.4 End-to-end workflow: stage by stage, working or not
The current focus (`docs/plans/TRACKER.md`) is **one project end to end in the web app, as a user**: upload → Data room
→ Send → Inputs → MAP signed → PK-Sim snapshots → campaign on real PK-Sim → results shown. The tracker says it "has
never been done once from the user's side". Latest evidence: T19 (2026-12-09) on the server's PK-Sim reached a signed
MAP and S2, and S2 escalated (perm.intestinal 6.08e-7 cm/min, AUC PE +10 %, predicted t½ 3.4× observed). T30, the
re-run end to end, waits for the Fitting Strategist workstream (`docs/plans/FS_TRACKER.md`).

| Stage | Page / route | State |
|---|---|---|
| Upload ("Start from proposal") | `/projects/start` (sidebar primary action) | Works. Since one-way-in (2026-11-27) client files go to the Data room only. A zip can be marked as the proposal (T18b-4) |
| Data room (slot-first) | `/projects/{id}/dataroom` (sections via `?section=`) | Working, still being finished (T4 umbrella, T7–T19 done). Run stages: read/OCR, A6 question card, A7 sort, A8 extract, A9 check, A10 write, plus the `slots` stage (5 slot agents and the verifier, T53). Slot map with states matched / differs / not given → literature / calculated / to be fitted / assumed / empty. Review queue: Accept or Pick one (T17, T43). D-15 blinding in the room (T47, T52; T61 running). The room's slot map is the **single source of readiness** (T51). Absorbed so far: Data plan (T18a, `/data-plan` answers 308), Start's "what is modelled", question fields, ICH M15 model risk (T18b-1..3). T18c (Inputs' pre-send parts to the room) is running. `/start` → `?section=question` comes next |
| Send to the model | room "Send" (`POST /projects/{id}/dataroom/publish`, signed) | Works (T5: a redraft failure after a stored send answers 200). Blocks on: dose basis salt/free base (T25), unitless values (T54), multiple-dose studies (kept as a MAP limitation, T48; MD support is T49, todo) |
| Inputs | `/projects/{id}/inputs` (Compound, Formulations, Individuals, Simulation settings, Studies; "Still missing to run") | Works. By option (b) (owner, 2026-12-09) it stays the **after-send record page**, Delivery path included. Its readiness is now a view of the room's slot gate. It may later be removed as a copy |
| MAP signed (Review & sign) | `/projects/{id}/plan` (tabs: studies and roles on the MS-01 canvas, inputs review table, estimation plan, validation plan, applications/VBE, credibility M15, live validator) | Done per §4.1 S0. "Approve and Sign" generates and signs the MAP (MIDD lead, step-up); later changes are signed deviations |
| PK-Sim snapshots / build | engine (CPF → snapshot) | Works on the server and in Mac Docker. Snapshots run on Linux only |
| Campaigns | `/projects/{id}/campaigns`, `/campaigns/{id}` (tabs, kit chart, Package tab, decision form) | §4.1: S0 Done; S1 Done (PK-Sim); S2 Done (PK-Sim); S3 Partial (fed sub-loop has no engine binding); SM Partial (software); S4 Done (PK-Sim); S5 Done (PK-Sim; fed awaits S3); S6 Partial (sensitivity/uncertainty; VBE illustrative only; DDI/paediatric/FIH templates missing); S7 Partial (no MAR signature; M15 influence capture missing). "Done" was proven on known-truth/published data. **Clinical-data proof is the open item on every stage** |
| Results | campaign page, monitor (fold-error gauge, VPC, change ledger, influence map) | Shown for completed rounds. Escalations open as a flash bar or dialog on the project and campaign pages |
| Review / delivery | Package tab (`GET /package`), MAR (MD/DOCX/PDF-A), Records (History 4 tabs, signature register, Agent activity, Documents) | Bundle and re-run gate built. MAR signature and the M15 influence/consequence capture are open (S7 Partial) |

Project-start pipeline phases (CONTINUATION §4.1 second table): spine, P0 initiate, P1 brief, P2 literature, P3 client
data, P4 inputs and P5 plan are all "Done (software)". The common caveat is that the agents need the server's key or
network, and scoring on real deliveries is open. SJ/feedback is Partial.

### 1.5 High-frequency vs high-impact actions
- **High frequency (modeller, daily):** open a project from Home, Your work or ⌘K; read the room's sections; open a
  source chip (the page with the line highlighted, or the sheet cell); Accept or Pick one on a slot; answer a decision
  card (analysis set, population, meal, solubility pH, pKa type, dose basis); edit data-request wording; check "what
  blocks the send"; on Inputs, settle "Still missing to run" items; watch a campaign's live stages; filter and sort
  tables.
- **High impact (few times per project):** Send to the model (signed, publishes inputs); Approve and Sign the MAP
  (MIDD lead, step-up, freezes the split and criteria); start a campaign (production refuses a CPF that departs from
  its MAP); decide an escalation (retry / accept best / abort, signed); sign a deviation (new MAP version); exclude a
  study or data point (with reason, M15 §3); reveal a blinded study (audited); accept the final CPF; export the package.
- **Admin high impact:** disable a company or person, reset an authenticator, issue a new password, retire a key,
  record a client's written permission for cloud AI ("where its files may go"), set the agent fallback chain and paid
  caps.

### 1.6 Actions with regulatory consequence
Step-up signatures are Part 11 records: Keycloak loa2 = password + TOTP. The TOTP is temporarily OFF for non-admins on
adt-server (owner, 2026-11-27, to undo after their e2e test). The app never shows a password field. `StepUpDialog`
says what is signed and its meaning.
- Signed or step-up routes (OpenAPI): `POST /projects/{id}/plan:sign`, `POST /campaigns/{c}/stages/{s}/escalation:decide`
  and `:resolve`, `POST /projects/{id}/dataroom/publish` (the Send), `POST …/delivery/subjects/{type}/{subject}:confirm`
  and `:enter`, `POST …/delivery/values:assign`, `POST …/evidence:published-model`, `POST /projects/{id}/signatures`,
  `POST /model-versions/preview`, and every admin write (agent chain, agent test, company disable, give projects,
  limits, paid cap, keys, people).
- Audited without a signature (reason required): exclusions, leave-out, archive (projects are never deleted), withdraw a
  document, blinded reveal, keep-one source choice, release-model choice, acknowledged validator warnings (each becomes a
  MAP limitation).
- Web call sites: `components/StepUpDialog.tsx`, `RunCampaignButton.tsx`, `EscalationDecision.tsx`,
  `campaign/EscalationPopup.tsx`, `delivery/ConfirmDialog.tsx`, `portfolio/Work.tsx`, `components/admin/*`
  (Confirm, People, CompanyAdmin, GiveProjects, AgentModels, Limits, FilesGo, ProviderKeys), `lib/step-up.ts`.
- MS-01 §1's human touchpoints, the only ones by design (D5): MAP signature, data exclusions, escalations, MAP
  deviations, final CPF acceptance, evaluation/MAR/M15 signatures. "Everything else is a log entry, not a question."

### 1.7 The role of the AI agents
Principle (`WORKFLOW_AND_AUTOMATION.md` §7): **agents propose, code checks, people decide.** Agents never set a model
value or report number directly. Every quote is verified word for word against the file. A value not in its quote is
refused. Units, bounds and PK-Sim names are deterministic (harvested, never invented).

| Agent | Produces | How a person accepts it |
|---|---|---|
| A1 proposal intake (`modeler_agents/proposal_intake.py`) | The brief: question, context of use, applications, formulation types, routes, M15 rating drafts, each with quote and why | Confirm per field, or "Confirm all drafts as shown". Now in the room's question section (T18b-2/3) |
| A2 literature (`literature.py`, `structured_sources.py`, `compound_sources.py`) | Evidence items from Europe PMC, PubChem, FDA label, ChEMBL, quoted and graded (A–D rubric) | Counted unless excluded with a reason. Misfilings held for a person |
| A3 observed data (`observed_data_agent.py`) | Row-quoted concentration tables; the digitizer with human calibration | "The overlay matches the figure" confirmation |
| A4 reading agent (`sheet_reader.py`, `document_reader.py`, `table_mapper.py`, `prose_extractor.py`) | How to read each sheet or document; code applies it | The person checks and saves. Mapping approve/reject/edit |
| A5 planning (`planning_agent.py`) | Plan-canvas proposals, checked by code | Diff on Review & sign. A live provider is pending |
| A6–A10 Data room (`dataroom/stages.py`) | A6 the question card, A7 sorts files, A8 extracts, A9 checks (on another model when one is listed), A10 writes the evidence report | Question card confirmed. Decision cards (suggestion + reason). The checker's findings sent back to A8 once |
| Slot agents (`modeler_agents/slots/`: compound, adme, administration, events, population, misread, verify, public_lookup) | Per-slot candidates (value, unit, quote, file, page, reason) with salt → free-base rule; verifier outcome matched / differs / not found / unavailable with both sources | Room review queue: **Accept** or **Pick one** → stored as the person's value (room decision `slot:<id>`, evidence `ev-sr-…`) |
| Strategist (`strategist.py`) and the Fitting Strategist workstream (FS) | Picks the next fit among MS-01's permitted actions (D7) | Escalation decisions signed. FS is its own tracker and holds T30, T56, T57 |

Model operations: Admin → "Agents and models" sets per-agent models (in-house Qwen Coder through LiteLLM is the
default, then Claude, GroqCloud gpt-oss-120b, NVIDIA Nemotron), a fallback chain, cost and usage (tokens, cache share,
spend at list price), and data-terms warnings. Each company's cloud permission gates which models may read its files.
The evidence report states which model and service wrote each answer.

---

## Part 2: Product evolution of the frontend (git: 1,466 commits; CHANGELOG grep)

### 2.1 Timeline of big UI moves
| Date | Move | Source |
|---|---|---|
| 2026-09-24 | "Redesign the interface as a dark instrument"; fold-error gauge added (still in `globals.css` `.fold-*`) | `08543425` |
| 2026-10-18/19 | P0–P5 redesign R1–R4 ("four steps, one review"): R2a foundation with light + dark themes, the four-step bar and steps API; R2b Start as one screen with no approvals; R3b Inputs as one workspace in 5 tabs with "Still missing to run"; R4a–d Review & sign (review table, estimation/validation plans, applications) | `a10d109b`, `d560101d`, `e04b472c`, `c69378cc`, `0d83eb52`; plan `docs/plans/2026-10-19-p0-p5-redesign.md` |
| 2026-10-23 | Page-by-page review: Start drops the data checklist, "How the model is used" and "What a wrong decision means" (kept in the brief) | `docs/plans/2026-10-23-page-by-page-review.md` |
| 2026-11-06/07 | "Modeler One App" design (a Claude Design canvas, **not Lovable**) merged: dashboard, grouped sidebar, hero headers, motion system. **Owner: "remove dark theme, only have light theme"** (ThemeToggle deleted) | `7c3b781b`, `d909a3fd`, `330df04e`, `a09471d3`; `docs/plans/2026-11-06-app-design-merge.md` |
| 2026-11-11 | Frontend audit: "six worst flaws" fixed; static inline styles → `utilities.css` (item 10); sortable tables (item 11) | `fa39a6ca` |
| 2026-11-14 | Inputs task-first: six rules (one list of work; one home per decision; one card per study/product; one row per file; four status words Missing · To confirm · To decide · Done; nothing possible today becomes impossible) | `docs/plans/2026-11-14-inputs-task-first.md` |
| 2026-11-21/22 | The Data room (beside Inputs): rail of sections, source drawer, printable evidence report, its own `dr-` stylesheet; logo "Dose to curve" (indigo → magenta) | plan 2026-11-21 v2 §10 |
| 2026-11-22→25 | **AWS-console redesign charter**: 4 gates (`design-review/`), Gate 1–4 approved, then slices 1–10 (#174–#185): console shell; Home/Your work/Projects/Campaigns; Overview/Run/Compounds/Members/Settings; Data plan; Inputs cards in a side panel; Review & sign in tabs; campaign page in tabs with the kit chart; Records; admin restyle; cleanup to one kit; acceptance at 1440/390 px | `design-review/DECISIONS.md` D-G1..D-G4, D-I1..D-I3 |
| 2026-11-24 | Look = option 5 "Brand Navy bar" (`#001B94` top bar), picked from 10 drawn options | D-I1; `design-review/console-options/*.dc.html` |
| 2026-11-27 | **"Graphite" restyle replaces navy** (R1 tokens/font/corners/shadows #189; R2 sidebar replaces top bar #190; R3 icons 1.5, tabs, tables, side panel, dialogs, blue source links #191; R4 contrast check in CI, sign-off gallery #193; R5 split sign-in pages, D-I5) | D-I4; `docs/plans/2026-11-27-console-graphite-restyle.md` |
| 2026-11-26/27 | Data room regrouped by purpose into 5 groups (Question and Context of Use · Model Input Data · Supporting Evidence · Source Records · Data Requests); "Needs you" on the Overview; empty/reading states | CONTINUATION §4.0f |
| 2026-11-27→28 | One way in (upload feeds the room); one-journey plan OJ1–OJ19 (recommendations approved; P7, P8, P13 parked): project address → Data room with Overview retired (OJ1a), **three steps** (Data room, Review & sign, Run; OJ6a) at P14 | `docs/plans/2026-11-27-one-way-in.md`, `2026-11-28-one-journey.md` §9 |
| 2026-12-05→09 | **Slot-first Data room** (approach B), which replaces "client-first": the room's sections become PK-Sim building blocks and Start / Inputs / Data plan redirect into it (T18 parity list v2 signed 2026-12-09; T18a done, T18b-1..4 done, T18c running) | `docs/plans/2026-12-05-slot-first-data-room.md`; `docs/brainstorm/2026-12-05-slot-first-data-room.html`; `docs/tasks/T18-parity-v2.md` |
| 2026-12-10 | **Admin console refinement (T62)**: grouped nav (Overview · Companies and people · AI agents · Operations), "Needs attention" overview, company page by URL tabs, usage by one grouping (`?by=`), confirm dialogs on 5 sensitive actions, tables that fit. In review on this branch; waits for the owner | `docs/admin-transformation/DESIGN.md`; commits `0456a4a0`…`5abaaefd` |

### 2.2 Approved directions (owner)
- **Graphite (D-I4):** direction "Clinical calm", Graphite mono colours, Plus Jakarta Sans 15 px, JetBrains Mono for
  identifiers, fine-line icons at a 1.5 stroke (own set, no icon dependency), 14 px panels / 10 px buttons and fields,
  soft shadows, left sidebar, light theme, a per-person **Compact view later** (14 px, tighter rows). Inspirations named
  by the owner: Linear, Notion, B2B SaaS, pharma and AI products; "comfortable for people from 18 to 60".
- **AWS-console/Cloudscape interaction patterns** (G1-2): app layout with navigation, help and split panels; flash bar;
  breadcrumbs; collection tables; status indicators; key-value pairs. No decorative headers, no hover sidebar, no
  decorative animation; denser tables.
- **Information architecture:** one Data section (G1-1), now superseded in direction by slot-first: the room is the one
  way in. "Your work" is links only (G1-3). Data room sections as a left-hand list (D-G3 #1). Inputs cards in a side
  panel, one at a time (D-G3 #2, D-I2). The escalation decision is asked where the person is (review inbox removed
  2026-11-11).
- **Sign-in:** a split layout with a CSS-drawn background (blue, teal, a touch of orange, two glass spheres), the words
  "Whatever happens here, *stays* here", a frosted card, no sign-up and no forgot-password (D-I5).
- **Readiness:** the slot map is the single source (owner, 2026-12-09). Inputs stays the after-send record page
  (T18c option b). The room as after-send editor is its own plan later.
- **Admin:** refine in place; same routes; no theme or token change; nothing outside `/admin` (T62 DESIGN.md).

### 2.3 Rejected approaches and why
| Rejected | Why | Record |
|---|---|---|
| Decorative "live" concentration curves, sparklines from a name hash, "Reviewer patience" chart, magnet/count-up effects | Decorative curves read as simulation evidence; only real PK-Sim results count | app-design-merge §2.2 (1, 10); DECISIONS "earlier decisions" (2026-11-06/07) |
| Offline demo mode and sample data | A page shows the API's real problem, never sample data | CLAUDE.md; app-design-merge §2.2; DESIGN_SYSTEM §5.12 |
| Password on signing / password field in the app | Part 11: the signature comes from the token's step-up at the IdP | app-design-merge §2.2 (2); D-I5 |
| Hover-to-open rail sidebar | Covers the page, flickers, not keyboard-equal | app-design-merge §2.2 (7); G1-2 |
| 300–420 px hero headers, motion system (page rises, magnetic tiles, scroll reveal) | Replaced by a compact ~88 px header. Motion moved a digitized figure or plan canvas under the pointer | G1-2; CHANGELOG ~9760; `design.css` header comment |
| Apple blue `#0071E3` chrome; Navy `#001B94` accent and navy bar (D-P1, D-I1) | The owner found navy "still short of what they wanted" and picked Graphite | D-I4 |
| Dark mode (dark instrument 09-24, light+dark 10-18) | Owner, 2026-11-07: light only. Tokens stay dark-ready; dark redefines one `:root` block later | CHANGELOG "light theme only"; DESIGN_SYSTEM §8 |
| Magenta/teal chart pairs | Failed colour-blind separation (ΔE 3–6) | D-P2 |
| Global "Parameter library" / Settings in nav; cross-project "Recent activity" | No backend; navigation to nothing | app-design-merge §2.2 (4, 5) |
| Accept/Reject agent proposals in an inbox | No decision route. Accept where the value is used | app-design-merge §2.2 (3) |
| Re-routing admin into `/admin/<section>/…`; a single-page admin with client tabs | Breaks bookmarks/tests/help for no user gain; loses server rendering, deep links and per-page audit | T62 DESIGN.md "Approaches" |
| "Start from a reference model" on Create project | Create project is where real client work starts | D-G2 Q2 |
| Client-first Data room (files decide the room's shape) | About 11,000 lines grew to cope with wordings, and gaps such as permeability were found late at S1 | slot-first brainstorm |
| Up to three study cards open inline (2026-11-05 rule) | Replaced by one-at-a-time side panel | D-I2 |

### 2.4 Decisions the redesign must respect (binding)
1. **Evidence before decoration.** No chart, curve, number or sparkline unless it comes from a record. Charts name
   their source and round. Software-fixture runs carry a red "Not a PBPK result" label.
2. **Signatures are never casual.** Always a dialog that says what is signed and its Part 11 meaning, then a hand-off to
   the IdP. No password field anywhere in the app (sign-in included: `/signin` continues to Keycloak).
3. **One place per decision.** Lists link to the decision's home. "Your work" and notifications are links only. Inputs'
   six rules, and the **status words exactly** (Missing · To confirm · To decide · Done; "To sign" in Your work).
4. **Nothing is deleted:** projects archived with a reason; people disabled, never deleted; withdrawn documents kept.
   Every exclusion, leave-out or keep-one needs a reason "kept in the audit trail".
5. **Tokens only** (`apps/web/app/styles/tokens.css`). No component names a hex value. Dark mode later redefines that
   block alone. Light only ships.
6. **Graphite look (D-I4) is the approved look:** near-black ink `#18181B` for primary and current; **one blue
   `#2563EB`** for chart series 1, source links and focus only (not headings, buttons or large fills); status green,
   amber and red unchanged; Plus Jakarta Sans / JetBrains Mono self-hosted (no third-party request before sign-in);
   14/10/6 radii; own icon set at a 1.5 stroke; sidebar layout. Changing any of these needs a new owner decision.
7. **Logo mark unchanged** (G1-3/Q4): "Dose to curve", gradient `#3B1F7A` → `#C2307A`; white variant on the ink tile.
8. **Accessibility in CI:** WCAG 2.2 AA; `e2e/acceptance.spec.ts` at 1440 and 390 px (one h1, named controls, no
   sideways scroll, 24×24 targets, measured text contrast). `--ink-faint` / `--c-chart-axis` is never text;
   `--c-ink-muted` never on a tint.
9. **Chart palette fixed and validated:** `#2563EB` predicted/reference, `#EA580C` observed/test, `#0D9488`
   reformulated. Fixed order, colour follows the entity. A 4th series folds into small multiples. A table view is
   required on every chart, with Log/Linear on concentration charts.
10. **Plain words.** No engine ids or paths on screen except identifiers in mono. `lib/words.ts` is the dictionary.
    UNVERIFIED/PROVISIONAL shown wherever SME content is unsigned.
11. **Information architecture in flight:** slot-first room as the one way in; `/data-plan` already 308s; `/start` is
    to 308 to `?section=question`; Inputs stays as the after-send record page (option b); OJ6a's three steps and OJ1a's
    room-as-project-address are approved targets. Do not reintroduce Start/Data plan as separate pages.
12. **No route, API or contract change for a look change.** API contract changes update `docs/api/openapi.json` and the
    CHANGELOG. Test ids in e2e specs (82 specs) are kept. The admin console's look must not leak into product pages
    (T62 anti-goal).
13. **Process:** every behaviour change adds a CHANGELOG entry. Owner approval gates each design step (gates, slices and
    R-steps each had their own PR and review). New task rows go in as "proposed". At most 3 chats at once.
14. **Open owner items touching UI:** close PR #172 (frontend audit 2, open since 2026-11-14); T62 merge; Compact view
    (deferred); R5 sign-in acceptance and deploy go-ahead (acceptance-by-use checklist A1–A13 in
    `docs/plans/2026-11-25-console-redesign-deploy.md`).

---

## Part 3: Design-system heritage

### 3.1 Where the system lives
- **Spec:** `design-review/DESIGN_SYSTEM.md` (Gate 4, revised for Graphite 2026-11-27; "where it and D-I4 differ, D-I4
  and tokens.css win"). Decision log: `design-review/DECISIONS.md`. Prototype: `design-review/prototype-hifi/index.html`.
  Admin sub-design: `docs/admin-transformation/DESIGN.md`. Restyle plan: `docs/plans/2026-11-27-console-graphite-restyle.md`.
  No root `DESIGN.md` or style guide exists. Grep for "design language" or "style guide" finds only these.
- **Code:** `apps/web/app/styles/tokens.css` (49 lines, the only true token block), then `app/globals.css` (265 lines:
  a **legacy alias layer** plus base element rules), 20 feature sheets, `console.css` (410 lines, loaded late and
  overriding), `utilities.css` (83 classes, 84 `!important`). That is 3,041 CSS lines in all. Cascade order is
  load-bearing (`app/layout.tsx` imports 22 sheets in a fixed order). No CSS modules, Tailwind or component library.
- Dependencies (`apps/web/package.json`): next ^16.4.6, react ^19.1, @tanstack/react-query ^5.59, **plotly.js-dist-min
  ^3.0.0**, pdfjs-dist ^4.10. No icon or UI library.

### 3.2 Colour tokens (exact; light only, `apps/web/app/styles/tokens.css`)
| Token | Value | Use |
|---|---|---|
| `--c-canvas` | `#F4F4F5` | page background (sidebar sits on it) |
| `--c-surface` | `#FFFFFF` | panels, page frame |
| `--c-surface-2` | `#F4F4F5` | table headers, toolbars, hover |
| `--c-surface-3` | `#E9E9EC` | segmented track, progress rail |
| `--c-border` / `--c-border-soft` / `--c-border-2` | `#E4E4E7` / `#EFEFF1` / `#D4D4D8` | hairlines / rows / secondary button edge |
| `--c-control-edge` | `#8A8A93` | input edges (3.42:1 on white) |
| `--c-ink` / `--c-ink-2` / `--c-ink-3` / `--c-ink-muted` | `#18181B` / `#3F3F46` / `#52525B` / `#6B6B74` | text ladder (muted: white/canvas only) |
| `--c-accent` / `--c-accent-hover` / `--c-accent-tint` / `--c-on-accent` | `#18181B` / `#2E2E33` / `#ECECEE` / `#FFFFFF` | primary, current nav/tab, selection |
| `--c-focus` | `#2563EB` | 2 px focus outline |
| `--c-link` | `#18181B` | links = ink + underline |
| `--c-source` | `#2563EB` | source links (the one blue) |
| `--c-run` / `--c-run-bg` / `--c-run-dot` | `#1D4ED8` / `#E8F0FE` / `#2563EB` | running |
| pass ink / bg / line / dot | `#166534` / `#DCFCE7` / `#9AD5AE` / `#16A34A` | done |
| warn ink / bg / line / dot | `#92400E` / `#FEF3C7` / `#E8C16A` / `#F59E0B` | waits on a person |
| fail ink / bg / line / dot | `#991B1B` / `#FEE2E2` / `#F0A9A3` / `#DC2626` | stopped / missing |
| `--c-info-bg` / `--c-info-line` | `#EFF5FF` / `#A9C3F7` | info banners |
| `--c-flash` / `--c-flash-line` | `#FEF3C7` / `#E8C16A` | "a decision is waiting" bar |
| `--c-chart-1/2/3` | `#2563EB` / `#EA580C` / `#0D9488` | predicted / observed / reformulated |
| `--c-chart-grid` / `--c-chart-axis` | `#E4E4E7` / `#A1A1AA` | chart chrome (axis never text) |

- **Dark:** none. `color-scheme: light` in `globals.css`. No `prefers-color-scheme` or `data-theme` anywhere. The theme
  toggle was deleted 2026-11-07. (`docs/CONTINUATION_PACKAGE.md` §4.2 still says "dark on request… a theme toggle".
  That is stale.)
- **Semantic status mapping** (`globals.css` chips; `console.css` §status labels): `.chip.low` = pass,
  `.chip.medium` = warn, `.chip.high` = fail, `.chip.brand` = run blue ("running, or the machine's proposal"),
  `.chip.neutral`. Risk ratings reuse pass/warn/fail. Sidebar step states: `state-done` / `state-needs_you` /
  `state-running` / `state-not_started` as tinted discs.
- **Legacy alias layer** (`globals.css` `:root`, about 60 aliases): `--sim`, `--obs`, `--brand-ink`, `--raised`,
  `--ink-dim`, `--line`, `--primary`, `--series-ref/test/reform`, `--ok-ink`, `--amber-ink`, `--bad-ink`, and more, all
  mapped onto `--c-*`. Usage counts in CSS: `var(--c-` 286; legacy `var(--line` 175, `--ink-dim` 91, `--sim` 81,
  `--raised` 57, `--brand-ink` 46. **Three raw verdict colours survive outside tokens:** `--pass: #1e7b45`,
  `--warn: #ff9f0a`, `--fail: #ff3b30` (Apple system colours from the 7 Nov look). They are used as base colours for
  tints, dots and edges through `color-mix`.

### 3.3 Typography
- Families: **Plus Jakarta Sans** variable 200–800 (`app/fonts/PlusJakartaSans-latin-var.woff2`, `--font-sans`);
  **JetBrains Mono** 400/500 (`JetBrainsMono-latin-400/500.woff2`, `--font-mono`). Self-hosted via `next/font/local`
  in `app/layout.tsx`, OFL texts beside them. History: IBM Plex Sans 14 px / Plex Mono until R1 (2026-11-27).
- Body 15 px / 1.5, `font-variant-numeric: tabular-nums` globally, antialiased.
- Token scale: `--fs-xs 12`, `--fs-sm 13`, `--fs-md 15`, `--fs-lg 16`, `--fs-xl 20`, `--fs-2xl 24`. Spec scale: 12 · 13 ·
  15 · 16 · 17 (section) · 20 · 28 (page title); weights 400/500/600, 700 headings, −0.01 to −0.02 em tracking.
- Headings in effect (`console.css` overrides `globals.css`): h1 28/36 700 (globals said 26/600); h2 17 700; h3 13
  ink-3 (globals said 12).
- **Discipline:** 421 literal `font-size: Npx` declarations across 18 distinct values (13 px ×150, 12 ×57, 14 ×38, 15
  ×37, **13.5 ×37, 12.5 ×36, 11.5 ×5**, 11 ×20, 17 ×12, 20 ×8, 28, 26, 24, 22, 21, 18, 34) vs **19** uses of a
  `--fs-*` token. In practice the type scale is not tokenized.

### 3.4 Spacing, radii, shadows, layout constants
- Spacing tokens: `--sp-1 4`, `-2 8`, `-3 12`, `-4 16`, `-5 20`, `-6 24`, `-8 32` (4 px grid). Used 90 times, against
  about 1,295 literal padding/margin/gap declarations.
- Radii: `--rad-sm 6` (code, wells), `--rad-md 10` (buttons, fields, nav items, banners), `--rad-lg 14` (panels,
  tables, dialogs), `--rad-pill 999`. 156 token uses vs 52 literals (999 ×18, 8 ×8, 3 ×7, and stray 9/12/13/18).
- Shadows: `--elev-1` `0 1px 2px rgba(24,24,27,.05), 0 6px 18px -8px rgba(24,24,27,.14)` (panels); `--elev-tab`
  `0 1px 2px rgba(24,24,27,.10)`; `--elev-2` `0 2px 6px rgba(24,24,27,.06), 0 24px 48px -16px rgba(24,24,27,.28)`
  (dialogs, popovers, side panel). 15 literal box-shadows remain.
- Layout: `--topbar-h 52px` (page bar), `--sidenav-w 256px`. The page is one white rounded panel 10 px from the window.
  Side panel 600 px (right from 1600 px, docked bottom below, sheet on a phone). Help panel 340 px. Breakpoints
  1100 / 1024 / 760 / 640.
- Motion: none decorative. Hover 120 ms. `prefers-reduced-motion` kills all. Leftovers: a `table-row-in` 220 ms opacity
  fade and `mo-fade` on menus.

### 3.5 Theme switching
None. Light only by owner decision (2026-11-07, reaffirmed G1-2 and D-I4). The architecture is dark-ready in principle
(one `:root` block). In practice it is not: the legacy aliases, the raw Apple verdict hexes, 14 hex literals in
`dataroom.css`, the 8-colour series palette in `client-data.css`, and hard-coded Plotly colours would all need work.

### 3.6 Tables
- Base element rules (`globals.css`, overridden by `console.css` §tables): white head, 13 px ink-3 600 labels, one rule
  under the head, rows padded 11 × 16, hairlines `--c-border-soft`, hover `#FAFAFA` (a literal), `td.num` right
  aligned and tabular.
- Components: `components/kit/Table.tsx` (typed `Column<T>`, title + count, filter, tools, sortable heads with
  `aria-sort`, empty state, not paged by design) and `components/kit/SortableTable.tsx` with `lib/tableSort.ts` and
  `lib/tableView.ts` ("Show more" footer, chips). **Adoption:** 23 `<Table>` + 2 `<SortableTable>` vs **75 raw
  `<table>`** elements (inputs 11, delivery 8, review 7, client 5, admin 5+6, system 4, campaign 4, app/projects 10).
- The sort mark in `kit.css` still uses text glyphs `↕ ▲ ▼`, which contradicts R3's "no text glyph stands in for an
  icon" (DESIGN_SYSTEM §3). Phones: rows stack into labelled blocks below 640 px (spec).

### 3.7 Charts
- Library: **Plotly** (`plotly.js-dist-min` ^3, loaded on demand). Three separate chart paths:
  1. `components/kit/Chart.tsx`: the console chart (campaigns). Simulated lines and observed markers, 5–95 % band,
     Log/Linear switch, table under it. Reads `--sim`/`--obs` with hex fallbacks.
  2. `components/dataroom/kit.tsx` `Plot` / `series` / `rule`: the Data room's own style (1.6 px lines, 6 px markers,
     dashed meal rules, `rgba` grid, hex `#52525B`/`#A1A1AA`).
  3. `components/inputs/DatasetView.tsx`: hand-drawn SVG with an **8-colour palette** in `client-data.css`
     (`#2a78d6 #eb6834 #1baf7a #eda100 #e87ba4 #008300 #6250d6 #e34948`), outside the validated 3-slot palette.
- Others: the fold-error gauge (`components/FoldError.tsx`, log scale centred on 1.0 with the tier band), the history
  heat cells (`campaign/History.tsx`), the MS-01 DAG canvas (`plan/D3Dag.tsx`, absolutely positioned divs, not D3).
- Spec (§5.9): one y axis, 2 px lines, 9 px markers with a 2 px surface ring, crosshair tooltip, direct labels (≤ 4
  series) plus a legend, Chart/Table switch everywhere. Implementations meet this only partly.

### 3.8 Icons
Own set in `components/kit/icons.tsx` (52 lines): 24-unit paths, **1.5 stroke**, round ends, `currentColor`,
`aria-hidden`, always beside a word or inside a named control. About 30 glyphs (home, folder, fileplus, plus, doc, box,
clock, shield, building, users, chart, cpu, key, gauge, pipeline, checkc, alert, dotc, half, lock, info, xc, search,
chevrons, bell, sliders, …). Sizes: 16 nav/text, 18 page bar, 13–14 chips. No icon library (D-I4 choice 4).

### 3.9 Inline styles (`style={{`) per component directory
Only **20** `style={{` in all TSX (21 `style=`). Every one is dynamic geometry or a data-driven colour; the static ones
were moved to `utilities.css` in the 2026-11-11 audit.
| Dir | Count | Where |
|---|---|---|
| components/dataroom | 6 | `science.tsx` ×3 (swatch colour, bar width), `overview.tsx`, `kit.tsx` (plot height), `SourceDrawer.tsx` (highlight box) |
| components/plan | 4 | `D3Dag.tsx` (node positions) |
| components (root) | 3 | `FoldError.tsx` (band, unity, mark positions) |
| components/inputs | 2 | `DatasetView.tsx` (series colour) |
| components/kit | 1 | `Skeleton.tsx` (row width) |
| components/evidence | 1 | `Digitizer.tsx` (zoom width) |
| components/delivery | 1 | `ValueSource.tsx` (box position) |
| components/campaign | 0 (+1 conditional `style=`) | `History.tsx` heat cell |
| app/projects | 1 | compound meter width |
| app/campaigns | 1 | budget bar width |
| all others (admin, shell, start, review, records, portfolio, library, members, client, brief, system, auth, dataplan, projects, project) | 0 | |
So inline styles are not the debt. The debt is **literal values in CSS** (font sizes, spacing), the **alias layer**,
`!important` utilities and **per-feature parallel systems**.

### 3.10 Strongest components and screens
- **Shell** (`components/shell/SideNav.tsx`, `PageBar.tsx`, `AppShell.tsx`, `Search.tsx`, `Breadcrumbs.tsx`,
  `Account.tsx`; `console.css` frame/sidebar sections): fully on `--c-*` tokens, documented, responsive, accessible
  (skip link, landmarks, `aria-current`), and consistent across portfolio, project and admin contexts.
- **`tokens.css`**: compact, every value annotated with its contrast ratio and its job. Backed by
  `DESIGN_SYSTEM.md` §2.
- **Kit primitives:** `kit/Table.tsx` (typed columns, sort, filter, empty), `kit/Dialog.tsx` (portal, focus trap,
  `html[data-dialogs]` scroll lock, `.narrow`/`.wide`), `kit/SidePanel.tsx` (the Cloudscape split panel), `kit/Tabs.tsx`,
  `kit/SourcePeek.tsx` (document page or sheet grid with the cited cell), `kit/Reason.tsx`, `kit/Skeleton.tsx`,
  `kit/LiveRegion.tsx`, `kit/focus.ts`, and `StepUpDialog.tsx` (the Part 11 signing dialog).
- **Admin console** (`app/admin/**`, `components/admin/**`, `lib/admin-console.ts`, `admin.css` 87 lines): 11/11 files on
  the kit, zero inline styles, URL tabs, confirm dialogs, an attention list from existing reads, tables that fit. It is
  the most recent and most coherent surface (T62).
- **Portfolio and Records** (`components/portfolio`, `components/records`, `components/projects`): small, all on
  `kit/Table`, consistent.

### 3.11 Weakest components and screens (inconsistent, one-off)
- **The Data room** (`components/dataroom/*`: 15 files, 3,266 lines; `app/styles/dataroom.css` 410 lines with **150
  `dr-` classes**): a parallel design system.
  - It has its own kit (`dataroom/kit.tsx`), its own Plotly `Plot` and its own status chips (`dr-status.verified /
    sponsor / literature / calculated / assumed / entered / conflict / missing / empty`).
  - **14 hex literals** sit outside tokens (literature `#46576B`, calculated `#5B3AA8`/`#6B47C2`, entered `#515154`, role
    tags `#0f6f78`/`#9b2462`, highlight `#ffc400`/`#d18c00`).
  - `components/dataroom/SlotMap.tsx` maps slot states onto unrelated colour classes to borrow a colour: `to_be_fitted`
    → `"sponsor"` (amber), `default` → `"entered"`, `not_found` → `"empty"`.
  This is the product's centre of gravity now, and the least systemised screen.
- **Several status vocabularies:**
  - Inputs' four words (Missing · To confirm · To decide · Done);
  - room value statuses (Verified · Sponsor data · Literature · Calculated · Entered · Conflict · Missing);
  - slot states (matched · differs · assumed · literature · calculated · to be fitted · PK-Sim default · empty);
  - verifier outcomes (matched · differs · not found · not checked · lookup unavailable);
  - section words (Done · To confirm · Missing · Nothing yet);
  - run states.
  `kit/StatusIndicator.tsx` prints the raw enum lowercased ("awaiting_signature") as a coloured chip, with no icon.
  That breaks the spec's "icon + word" rule (§5.3).
- **Large monoliths with raw tables:** `delivery/DeliveryReview.tsx` 1,062 lines, `inputs/InputsWorkspace.tsx` 972,
  `delivery/LayoutEditor.tsx` 635, `plan/PlanCanvas.tsx` 554, `client/SheetReader.tsx` 534, `inputs/StudiesTab.tsx`
  488, `inputs/InputRows.tsx` 455. Inputs (26 files, 7,065 lines; 11 raw tables) and Delivery (16 files, 4,666 lines;
  only 7/16 import the kit) carry the most legacy styling (`inputs.css` 279, `delivery.css` 203, `cards.css` 202).
- **Cascade overrides instead of one source:** `.btn`, `h1`–`h3`, `table`/`th`/`td`, `.tabs` and `a` are defined in
  `globals.css` and again in `console.css`. The result depends on import order. `utilities.css` holds 84 `!important`.
- **Legacy API surface:** `kit/index.tsx` `Hero` and `PageShell` accept and ignore `eyebrow`, `tone`, `size` and
  `noReveal` (left over from the 7 Nov hero and motion system).
- **Three chart implementations** with three styles (§3.7). DatasetView's 8-colour palette breaks the validated 3-slot
  rule.
- **Logo** (`components/Nav.tsx`) still hard-codes its indigo → magenta gradient (`#3B1F7A`, `#5B2C9C`, `#A8307F`,
  `#C2307A`, `#F5B8DA`). This is intentional (G1-3), but it is the one off-palette brand element in a Graphite UI.
- Minor literals: `#A1A1AA` API dot, `#FAFAFA` row hover, banner tints `#F0FAF3`/`#FFFBEB`/`#FEF2F2` in `console.css`.
  `var(--raised, #f4f4f6)` fallbacks in `admin.css`. 11 hex in `auth.css` (the sign-in background, by design).

### 3.12 The Lovable reference
- **No trace in the repo:** grep for "Lovable" over docs, code and design-review finds nothing, and CHANGELOG.md has
  0 hits. Nothing was taken from it into the codebase.
- The memory note describes "Pbpk Portfolio Compass": a separate TanStack Start + Tailwind + shadcn demo on synthetic
  data, with IBM Plex fonts and a dark sidebar on a light content area. It is read-only, a design cue at most. Its only
  possible echo is that IBM Plex was the app's font until Graphite R1. The repo attributes no source for that choice,
  and G1-2 said "Keep … IBM Plex" before D-I4 replaced it.
- Do not confuse it with the **7 Nov "Modeler One App" design**. That came from a **Claude Design canvas** ("Start Page
  UI Mockups", `docs/plans/2026-11-06-app-design-merge.md`) and was merged then superseded. Its decorative and demo
  parts were explicitly rejected (§2.3 above). The 2026-11-27 Graphite choices came from a **Design Studio artifact**
  (a private owner artifact) and the 10 console options in `design-review/console-options/`.

---

## Key file index
- Product: `docs/USING_THE_TOOL.md`, `docs/PBPK_MODELING_WORKFLOW.md` §1, `docs/WORKFLOW_AND_AUTOMATION.md` §2–§7,
  `docs/CONTINUATION_PACKAGE.md` §1, §4.0e–§4.0i, §4.1, §4.2, `docs/plans/TRACKER.md`.
- Direction: `docs/plans/2026-12-05-slot-first-data-room.md`, `docs/brainstorm/2026-12-05-slot-first-data-room.html`,
  `docs/plans/2026-11-28-one-journey.md` §9, `docs/tasks/T18-parity-v2.md`, `docs/admin-transformation/DESIGN.md`.
- Design: `design-review/DECISIONS.md`, `design-review/DESIGN_SYSTEM.md`, `design-review/PRODUCT_SITEMAP.md`,
  `docs/plans/2026-11-27-console-graphite-restyle.md`, `docs/plans/2026-11-06-app-design-merge.md`.
- Code: `apps/web/app/styles/tokens.css`, `apps/web/app/globals.css`, `apps/web/app/styles/console.css`,
  `apps/web/app/styles/dataroom.css`, `apps/web/app/layout.tsx`, `apps/web/components/kit/`,
  `apps/web/components/shell/`, `apps/web/components/dataroom/SlotMap.tsx`, `apps/web/components/Nav.tsx`.
