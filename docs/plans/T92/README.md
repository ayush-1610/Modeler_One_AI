# T92: Modeler One in three screens — Data room → MAP → Run

**Status:** M1 (inventory and layout), 2026-12-11. Owner's task; tracker row T92. Owner decisions today: OJ6(a) three
steps, OJ1(a) Overview retired, Start retired, **Inputs option (b) replaced by option (a): the room is the after-send
editor too**; the T71 advice wording moves into T92 (owner's yes, via the coordinator, tracker `b2e7bea7`).

- `mapping.md`: every function, input and API mapped to one place (686 elements, 198 endpoints).
- `inventory/`: the eight read-only inventories (room, Start, Inputs, MAP, Run, shell, API, slots), with file:line,
  API, role and D-15 per element. Their "links in" lists were partly done by reading, not grep (the agents lost their
  shell); the e2e route census below was grepped.

## Principles
1. **Move, don't rewrite.** Each screen composes today's working components; the API is reused as it is. The old page
   keeps working until the new place passes its tests; then its address redirects.
2. **One place per function.** Duplicates found by the inventories are listed below with the one kept.
3. **Role-true.** A person sees the controls they may use; others see the record and one read-only line. Today only the
   room's upload strip and Admin are gated in the page; everything else is drawn and refused by the API (403).
4. **D-15 everywhere** stays server-side as today (`withhold_room`, T67, T72 masks); no screen draws a value the API
   did not mask. Possible holes found are listed for checking.
5. **No science change.** Rules, rulesets, acceptance criteria, the CPF, the builder and the send's blocks are untouched;
   the only backend text change is the T71 advice wording (approved).

## Navigation (all three screens)
- **Project header** (new, shared): project name, drug, owner, Exploratory chip, rated risk, archived and read-only
  notices, and the **three-step bar** `Data room · MAP · Run`, each with its state. The API's four steps map in the web:
  Data room = `start` + `inputs` (the worse of the two), MAP = `review`, Run = `run`. No API change; stored "relates to"
  keys stay as they are.
- Sidebar: Home, Projects, Campaigns, Your work; inside a project the three steps, then Documents, Compounds, History,
  Agent activity, Members, Settings; Admin; Help.
- The escalation flash bar stays on every page of the project.

## Screen 1 — Data room `/projects/{id}/dataroom` ("Step 1 of 3")
Top, always: the **delivery strip** (drop the client's files, Run / Run again, paid estimate, progress; owner only).
Then one **status line**: what still keeps the data from PK-Sim (the send's blockers), what needs you, sent or not.
Rail, in this order (sections keep their `?section=` ids; old ids still open their section):

| Group | Sections (today's components) |
|---|---|
| **Overview** | headline tiles, Needs you (each item opens its card), "Send to PK-Sim" shortcut |
| **Question and model risk** | `question`: question and context of use, applications, the brief (drug, products, populations, pathways "What is modelled", intake-agent status, Fill from the Data room), model risk (ICH M15), requirement drafts · `needs`: what the applications require (Data plan) |
| **What PK-Sim needs**, by building block | `slots`: every PK-Sim input by block, its state and source (the spine) · `substance` Compound · `products` and `release` Formulation · `design` Administration, individuals and events (study design, subject flow, exclude by hand T68, statistical set T84) · `observed` Observed data · `settings` Simulation settings |
| **Evidence and sources** | `other_dissolution`, `other_analytes` (supporting evidence) · `files` (source files, withheld studies, reading checks; T82's per-file reading panel goes here) · `requests` (data requests) |
| **Send to PK-Sim** | `scenarios`: scenarios, values to enter or settle, what still blocks the send (T68, T69, T71, T84; T83 later), **the send** (step-up, one press = one signed send, T70) |
| **Sent to PK-Sim** (the record) | `sent`: what was sent (by, at, signed, counts, manifestation; "Not sent yet" before), then Inputs' areas **as they are**: To do (corrections after the send), Compound, Products and release models, Studies, Individuals, Observed data, Client files and the **Delivery path** (Confirm and sign, spot check, "Reveal for this check") |

- **When the record shows:** when Inputs is reachable today: Start done, or any value, study or client file held, or a
  send made (decision D1).
- **"Locked":** the record's summary is read-only; every change there is one of Inputs' own correction flows (reason,
  signature where it has one); after a send, every pre-send section says "Sent at …: a change here reaches PK-Sim when
  you send again" (D2).
- **Before the send, the slot map is the spine.** Showing the room's value on each slot row and putting Enter / Pick
  one / Withdraw there needs one API field (`slot_id` on room inputs): after the demo (D9).
- **T71:** the slot row gets "Reject the slot review's choice" (the API Inputs uses today); the four advice messages
  point there.
- Inputs' pre-send duplicates are dropped in the record: its Settings tab (= the room's Simulation settings), its
  product list (= What is modelled), Model checks (= the slot map), Ask the client (= Data requests).
- States: empty (no file yet: drop zone first), reading (sections fill in), read; read-only; room read error.

## Screen 2 — MAP `/projects/{id}/map` ("Step 2 of 3"; today's Review & sign, `/plan`)
1. **Readiness line**: what blocks signing (inputs not ready → the room; plan out of date; validator errors).
2. **Sign panel**: MAP v{n} draft / signed by … at … / changed since signing. **What you are signing** (new): objective,
   studies and roles, parameters to estimate, acceptance criteria, budgets, limitations, deviations. "Approve and sign"
   only for the MIDD lead (`modeler-reviewer` member); others read "Waiting for the MIDD lead's signature". Step-up
   (Part 11). After signing: "Go to Run".
3. Tabs (`?tab=` kept): **Plan** (studies and roles canvas D3/D1/D2, overall data, studies table, blinding switch for
   the MIDD lead who owns it) · **Inputs used** · **Estimation plan** · **Validation plan** · **Applications** (VBE) ·
   **Credibility and model risk** (M15: model risk, internal target, acceptance criteria, budgets, limitations; the
   room's rating shown beside, with "differs" when it does) · **Changes since signing** (new: why it is out of date,
   deviations pending and signed with who, when, against which MAP version, plan versions since the signature with
   their changes, the live validator, changes from the MS-01 default). The fitting plan (FS-18) gets a tab later.
- States: no plan yet, inputs not ready (blocked), loading, read-only (viewer, QA), stale.

## Screen 3 — Run `/projects/{id}/run` ("Step 3 of 3"; today's `/campaigns` pages)
1. **Readiness line**: MAP signed? (else a link to the MAP).
2. **Start**: "Start the campaign" (moved from the MAP's "Run the campaign": same endpoint, the staged inputs of the
   signed MAP), owner only, naming the MAP version and signer it runs.
3. **This project's campaigns** (latest first: status, current stage, started).
4. **The campaign** (default the latest; `?campaign=`): status with fixture / TEST ONLY labels and the engine; the
   escalation banner and the signed decision (owner or a reviewer it is shared with; step-up); tabs **Stages**, **Fit**,
   **Rounds**, **Feedback**, **Prediction**, **Report and delivery** (reproduction, hashes, issues, `package.zip`, MAR
   PDF/Word/Markdown); the questions of interest and failing criteria (from the Overview). Stop classes (FS-22) later.
- States: no campaign yet, queued/running (auto-refresh), escalated, completed, failed/aborted, not recorded.

## Outside the three
Home (portfolio), Projects, **New project** (`/projects/start`, the creation form, stays: the project does not exist
yet), all Campaigns, Your work, project utilities (Documents, Compounds, History, Agent activity, Members, Settings),
Admin, Help, Account.

## Redirects (switched only after the new place passes its tests)
| Old | New | |
|---|---|---|
| `/projects/{id}` (Overview) | the screen where the project stands (Data room, MAP or Run) | 307 |
| `/projects/{id}/start` | `dataroom?section=question` | 308 (exists) |
| `/projects/{id}/data-plan` | `dataroom?section=needs` | 308 (exists) |
| `/projects/{id}/inputs?tab=x` | `dataroom?section=sent&tab=x` (pre-send tabs to their room sections) | 308 |
| `/projects/{id}/plan?tab=x` | `/projects/{id}/map?tab=x` | 308 |
| `/projects/{id}/campaigns` | `/projects/{id}/run` | 308 |
| `/campaigns/{cid}` | `/projects/{p}/run?campaign={cid}` (no project: the page stays) | 307 |
| `/review` | `/work` | exists |

## Duplicates: the one kept
Two campaign starts → Run's start. Two MAP signatures (`plan:sign` vs the Run page's prepare + `map_approval`) →
`plan:sign` on the MAP (D3). Two model-risk writers (room brief tier, MAP plan structure) → both kept tonight, shown
side by side (D5). Exclude a value and leave a study out (Inputs and MAP) → the record; the MAP links to it. The fit
form and Acknowledge (twice on the MAP) → one each. "Only what needs me" (three) → one. Four upload doors → the room's
strip, Documents, and the Delivery path's own (the sidebar's "Add data" opens the room's).

## Build (M2): parallel, one writer per file set
| Stream | Owns | Builds |
|---|---|---|
| Shared (this chat) | `components/shell/*`, `Nav.tsx`, `lib/api.ts`, `lib/pipeline.ts`, `lib/words.ts` (`inputsHref`), `lib/portfolio.ts`, new `lib/screens.ts`, `lib/abilities.ts`, `components/project/*`, `next.config.mjs`, `app/projects/[projectId]/page.tsx`, `e2e/acceptance.spec.ts` | three-step bar, project header, abilities hook, redirects, I-1 if approved |
| Room before the send | `app/projects/[projectId]/dataroom/**`, `components/dataroom/*` (not `sent/`), `components/start/*`, `components/brief/*`, `components/dataplan/*`, `publish.py`/`assemble.py` advice text | regrouped rail, status line, role-true cards, T71 slot-row reject and wording, UX-chat fixes N-03, N-05, N-08, R-17, R-20 |
| Sent to PK-Sim record | new `components/dataroom/sent/*`, `components/inputs/*`, `components/delivery/*`, `components/evidence/*`, `lib/inputsWork.ts`, `app/projects/[projectId]/inputs/**` | the record section, its summary, the Inputs areas moved in, the send card's link |
| MAP | new `app/projects/[projectId]/map/**`, `app/projects/[projectId]/plan/**`, `components/plan/*`, `components/review/*`, `lib/plan.ts`, `lib/review.ts` | the MAP screen, sign panel, what you are signing, changes since signing |
| Run | new `app/projects/[projectId]/run/**`, `app/projects/[projectId]/campaigns/**`, `app/campaigns/**`, `components/campaign/*`, `RunCampaignButton.tsx`, `EscalationDecision.tsx`, `PackageDownloads.tsx`, `FoldError.tsx`, `lib/run-plan.ts`, `lib/runs.ts`, `lib/writes.ts` | the Run screen, the start moved in, the campaign monitor as a component, stub labels |

Each stream: branch off `origin/main`, TDD where behaviour changes, its specs retargeted, `make test`, `make lint`, web
typecheck and build, the full Playwright suite; a CHANGELOG entry; merged into `main` by this chat.

## e2e specs touching old addresses (grepped)
`/start` 12, `/inputs` 50+, `/plan` 25, `/campaigns` 17, `/dataroom` 31, `/review` 4, project root 3. Redirects keep most
of them passing; URL assertions are retargeted. `acceptance.spec.ts` lists every page and changes with every route.
