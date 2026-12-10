# E. Independent critique of DESIGN_CONCEPTS.md (2026-12-10)

Read-only review of `docs/product-experience-audit/DESIGN_CONCEPTS.md` (33 concepts, H1–H3) against its own evidence
(`findings/A_frontend_map.md`, `C_product_design.md`, `D_admin.md`, `screenshots/`), `docs/admin-transformation/DESIGN.md`,
`docs/plans/TRACKER.md`, and the code in `apps/web` and `services/api`. Paths are relative to the repo root. Nothing in the
repo was changed.

**Overall verdict.** The catalogue is a competent UX inventory, but it treats three live regulated-correctness defects
as design preferences to score. It recommends at least one concept (C06) that contradicts an owner-approved decision,
and it relies on "data already exists" claims that are wrong for C26 and C08. Its weighting also lets admin concepts
take the top four places. Fix the defects first, outside the scoring. Then recut the shortlist.

---

## 1. Claims checked against the code

| # | Concept, and its claim | Verdict | Evidence |
|---|---|---|---|
| 1 | **C01/C33**: "the assumed 'medium' risk"; Home's risk "counts an assumed default" | **Verified, and worse than described.** Every project created through "Start from proposal" is stored with `risk="medium"`. Nothing ever updates it. The human-confirmed tier lives elsewhere (`deps.model_risk`: plan, else brief `acceptance.tier`). The list and the project record return the stored "medium". It shows on Home, Projects (table and cards) and the project Overview header. The same project's Review & sign page says "Model risk: not set yet (it is never assumed)" | `services/api/src/modeler_api/brief_api.py:333-334`; `read_api.py:57-85` (returns the stored record); `deps.py:95-106`; `apps/web/app/projects/[projectId]/page.tsx:55`; `components/portfolio/Home.tsx:32,78`; `components/projects/ProjectsTable.tsx:73`; screenshots `before-project.jpg` (chip "medium") vs `before-plan.jpg` ("never assumed") |
| 2 | **C01**: "Backend dependency: none" for "Risk shows 'not rated'" | **Refuted.** `ProjectListItem.risk` is a plain string with no confirmed-tier field. To show "not rated" on Home or Projects without N extra `/brief` reads, the list must return `model_risk(ws)`. That is an API contract change (`openapi.json` and a CHANGELOG entry) | `apps/web/lib/api-types.ts:12654-12685`; CLAUDE.md "API contract change" rule |
| 3 | **C33**: "rated tier in the project list may need a field (verify)" | **Verified: it is needed.** See rows 1 and 2 | as above |
| 4 | **C26**: "Reads the overview already loads (keys.due, paid.paused_runs, grants)" | **Partly refuted (2 of 3 wrong).** The overview loads only `GET /admin/overview` and `GET /admin/keys`. `keys.due` is loaded (but dropped by `KeyState`). `paused_runs` exists only in `GET /admin/limits` (`LimitsPage.paid`). Grants exist only per company in `GET /admin/companies/{t}`. D_admin §3 made the same error, and C26 copied it | `apps/web/app/admin/page.tsx:20`; `lib/admin-console.ts:31`; `services/api/src/modeler_api/views/admin.py:72-82` (Overview has no paid or grants), `:380-406` (PaidCaps inside LimitsPage), `:139-150` (grants inside CompanyPage) |
| 5 | **C26**: "Backend dependency: none; frontend-only" | **Refuted, with an audit-chain hazard.** `GET /admin/limits` writes an `admin.view limits` event (`admin_api.py:870-874`). `GET /admin/companies/{t}` writes `admin.view company` **onto that company's own chain** (`admin_api.py:146-165`, `_saw` at `:101-105`). Fetching grants for every company on each overview visit would write a false "look" event into every client tenant's Part 11 chain, on every page load. D_admin already flagged this defect class (System writes a false `admin.view overview`). Needs a backend attention summary | as cited |
| 6 | **C08**: "Evidence/slot sources and authors already returned (see API report)" | **Refuted.** (a) There is no API report: `findings/` holds A, C and D only, so the citation points at nothing. (b) "Authors" in the API is `SourceRef.authors`, the paper's authors. It is not who accepted the value. (c) Who accepted, and when, exists only on slot reviews (`SlotReviewView.chosen_by/chosen_at`). Review rows carry `changed_by_person: boolean` and `supplied_by`, but no person or time. CPF rows carry a bare `source: string`. (d) "What uses it" exists in no response | `api-types.ts:15337-15360` (SourceRef), `:15102-15114` (SlotReviewView), `:13830-13866` (ReviewRow), `:5493-5507` (CpfParameterRow) |
| 7 | **C17**: "Audit events + chain verify already returned" | **Verified, with two caveats.** `chain_verifies` and `first_broken_index` are returned. (i) `actor` is a subject id, so sentences like "Ayush accepted…" need a join with `/members`. (ii) Only `reason` is masked for blinded intake (D-15). `before` and `after` go out raw, so sentences composed from them could print blinded values | `services/api/src/modeler_api/project_api.py:120-143`; `api-types.ts:4253-4283` |
| 8 | **C19**: "ruleset limits must be read from the API (verify field)" | **The field exists.** `AcceptanceView.pk_parameters[].max_fold` (plus `status`, `ruleset` and `tier`) is served on `ReviewPage.acceptance` (`/plan/review`). The hard-coded fold limit can be fixed now in the frontend. It should not wait behind a deferred concept. Caveat: the limit must be the one in the MAP the campaign ran under, not the current, possibly unsigned, plan. Check whether the campaign record carries it | `api-types.ts:3671-3699`, `:13770`; `apps/web/app/campaigns/[campaignId]/page.tsx:73,99,200-201` |
| 9 | **C18**: "'Run campaign' on Run signs the MAP in one click without saying so" | **Verified, and understated.** `RunCampaignButton` generates a new MAP, POSTs `/signatures` with `meaning: "Approved"` and **no `StepUpDialog`**, then starts the campaign. The signer never sees the record they approve. Also, `/signatures` checks only membership, ownership and step-up, not the MIDD-lead role. `plan:sign` requires `MiddLead`. So a curator who owns the project can self-approve a MAP through this path | `apps/web/components/RunCampaignButton.tsx:38-43`; `lib/writes.ts:13-21`; `services/api/src/modeler_api/signatures_api.py:33-37`; `ownership.py:19-20`; `plan_api.py:79,606` |
| 10 | **C10**: "Main risk: Accidental accept: every decision still takes a reason" | **Refuted.** Taking the suggested slot option needs no reason: `SlotChoice.reason` defaults to `""` and is required only off-suggestion. With a single-key "a" accept, regulated values would be accepted with no reason and one keystroke | `services/api/src/modeler_api/slots_api.py:178-184` |
| 11 | **C29**: "warn_at, paid.history, grant basis/by/at already returned" | **Verified** | `views/admin.py:101-111`, `:380-406` |
| 12 | **C27/C29**: Make active unconfirmed; presets use a canned reason | **Verified.** Make active has no confirm and is allowed on an untested key (`state === "new"` only). `ONE_CLICK` is sent as the reason on presets and one-click cards | `components/admin/ProviderKeys.tsx:94-97`; `components/admin/AgentModels.tsx:25,133,247` |
| 13 | **C02**: "Uses the readiness the API already returns; no client recount"; complexity S | **Partly refuted.** `/steps` returns reason **strings**. "Click an item → the field" works today by string-parsing those reasons (`lib/words.ts:227` `stepWhere`). Inputs' To do is a client-side recount (`lib/inputsWork.ts`, 1,602 LOC, `:682-688`). Replacing that with one server readiness is M, not S, unless C02 is scoped to the four StepBlocked/banner copies only | `components/kit/StepBlocked.tsx`; `lib/pipeline.ts:32-36` |
| 14 | **C02/C06**: repetition on Overview, Inputs and Review & sign | **Verified by screenshots.** "Confirm the brief" appears three times on `before-project.jpg`. Inputs shows four overlapping blocker lists (Waiting on you strip, "Start is not finished (13 left)", To do, Model checks) on `before-inputs.jpg` | screenshots |
| 15 | Admin refinement called "T62" throughout (C01, C18, C26, C28) | **Wrong ID.** T62 is "D-15, two more write-side gaps" (running). The admin refinement is **T63**. Local `main` holds the T63 merge `74fa252e`, unpushed: 9 commits ahead of `origin/main`. The T63 tracker row still says "review … not merged" | `docs/plans/TRACKER.md:93-94`; `git rev-list origin/main..main` = 9 |

Two further spot-checks support the gap analysis in §4:
- Campaign lists (Home "Recent campaigns", `/campaigns`, Overview "Latest campaign") show status with no fixture label. The list record already carries `engine` (`api-types.ts:4772`). The fixture label appears only on the campaign page itself (`components/portfolio/Campaigns.tsx:4-5`, columns; `app/campaigns/[campaignId]/page.tsx:108-117`).
- In development deployments, the start-a-campaign route skips both the signed-MAP check and the CPF-matches-MAP check (`services/api/src/modeler_api/run_guard.py:68-74,85-89`). No concept makes that visible.

---

## 2. Conflicts with the owner's binding decisions and rejected approaches

| Concept | Conflicts with | Why it matters |
|---|---|---|
| **C06 Project cockpit** (shortlist; in H1) | **OJ1 (a), approved 2026-11-29**: the project address opens the Data room, with Overview **retired** at P14 (`docs/plans/2026-11-28-one-journey.md:585`; approval `CHANGELOG.md:2553`; C_product_design §2.4 #11) | It invests in a page the owner has already decided to retire. H1, the "safe" hybrid, carries the conflict. Rewrite C06 as "the room's header carries everything Overview shows" (the OJ1 precondition), or drop it |
| **C03 Stage spine** ("Start · Data · Review & sign · Run") and **C24** | **OJ6 (a)**: three steps (Data room, Review & sign, Run). Binding #11: "Do not reintroduce Start/Data plan as separate pages" | A four-step spine with Start fixes in place the structure T18b removes |
| **C01** "Unchanged sidebar (Workflow / Records)" | OJ6 (a) as above | A baseline with four steps is not "today's direction": the approved target is three |
| **C09 Inbox first**: "detail opens in place" | Binding #3: "Your work and notifications are links only". Rejected: "Accept/Reject agent proposals in an inbox" (app-design-merge §2.2 (3)); review inbox removed 2026-11-11 | Status should be "eliminated", not keep-as-element |
| **C23 Command palette**, example action "Sign MAP" | Binding #2 (signatures never casual) and #3 (one place per decision); C18's own rule, "signing only from here" | The catalogue contradicts itself: C18 removes a second signing path while C23 adds one. Palette results must exclude signing and every step-up action |
| **C02** "Admin overview's Needs attention list is the same component" | T63 anti-goal: "an admin style leaking into product pages" | A shared component couples readiness semantics across two audiences. Share kit primitives, not the component |
| **C05 The room is step 2** (shortlist) | Not a conflict, but **not a choice**: the owner chose option (b) on 2026-12-09 and T18c is **running** | Scoring it as a shortlisted "direction" invites a second session to redo or redirect in-flight work (the memory note: "R2b was built twice"). Mark it "in flight (T18c)", out of the ranking |
| **C11 Three-pane workbench**: "Sidebar collapses to icons inside a project" | G1-2: no hover sidebar; D-I2: inputs cards in a side panel, **one at a time**; binding #6: the sidebar layout | An icon rail needs an owner decision. It is not merely "Theme 8" |
| **C21**: one "Accept / Pick / Reject" component, "same decisions endpoints" | Binding #3: exact status words; there is no single decisions endpoint | Brief fields (Confirm), slots (`file`, `public-n` or `study`: no Reject), evidence (choose, correct, decide), mappings (approve, reject, edit) and room decisions are five or more contracts. One component over them risks inventing a "Reject" the API does not have |
| **C06/C20/C33/C15**: any summary of verdicts | Binding #1: evidence before decoration; fixture runs carry "Not a PBPK result" | Today the lists drop the fixture label (§1, spot-checks). Every summary concept would spread fixture verdicts unlabelled unless the label goes on the summary |

No concept proposes dark mode, decorative charts, re-routing admin or sample data. The catalogue respects those rejections.

---

## 3. Scoring corrections

**Structural bias.**
- Every product concept gets an "Admin (15 %)" score for its one-line "admin treatment", which is mostly filler. Admin concepts get 9 there, plus Theme 10 and Preserve 10.
- With the admin dimension removed and the other weights renormalised to 85, the top four (C29, C27, C26, C28) fall to places 2, 5, 6 and 8. C18 becomes #1, and **C05 rises from #9 to #4** (it was docked 5.3 points for having no admin angle).
- Theme (8 %) and Preserve (12 %) range only 7–10, so 20 % of the weight barely discriminates.
- There is no dimension for **regulated correctness**: Part 11, step-up, never-assumed, fixture honesty, D-15. Domain is doing that job and is too coarse.
- Recommendation: score admin and product on separate scales, and drop the Admin column for product concepts. Add a "Regulated correctness" dimension (≥15 %), and fund it from Theme and Visual.

| Concept | Dimension | From → to | Why |
|---|---|---|---|
| C26 | API/data | 9 → 5 | 2 of the 3 "already loaded" sources are not loaded (§1 rows 4 and 5) |
| C26 | Preserve | 10 → 7 | A naive build writes false audit "looks" into client tenants' chains |
| C26 | Complexity / backend | S, none → M, needs `GET /admin/attention` (or overview fields) | as above |
| C08 | API/data | 8 → 5 | Accepted-by and accepted-at are missing from review and CPF rows; "used by" exists nowhere; the cited API report does not exist |
| C08 | Complexity | M → L | |
| C01 | API/data | 9 → 7; backend none → list returns the confirmed tier | §1 row 2 |
| C02 | API/data | 9 → 7; complexity S → M | Reason strings are mapped client-side; the Inputs To do is a client recount |
| C06 | IA | 7 → 3 | Contradicts OJ1 (a) |
| C06 | Status | shortlist → rewrite or eliminate | |
| C03 | IA | 8 → 5 | Contradicts OJ6 (a) |
| C03 | Preserve | 9 → 7 | Reintroduces Start |
| C09 | IA | 7 → 4 | Contradicts binding #3 |
| C09 | Status | keep-as-element → eliminated | |
| C10 | Domain | 8 → 6 | Single-key accept with no reason (§1 row 10). Keep it only with an explicit confirm and a recorded rationale for suggested values |
| C21 | API/data | 9 → 7; complexity M → L | Five or more write contracts, not one |
| C23 | Domain | 6 → 4 (with "Sign MAP") | A second signing path |
| C15 | API/data | 7 → 5 | Section readiness needs joins. S7 is Partial (no MAR signature, M15 influence capture missing), so most sections are empty |
| C15 | Domain | 9 → 8 | Duplicates the Review & sign "credibility" tab, the Package tab and `/dataroom/report` |
| C17 | API/data | 9 → 8 | The actor-name join; masking of `before`/`after` under blinding |
| C18 | Status | "concept" → **defect, P0** | Part 11 and segregation of duties. Complexity S → M: the Run path stages different inputs from the MAP, so removing it changes which data runs, and that needs an owner decision. The `/signatures` role check is backend |
| C19 | Split | fold-limit fix → **core, S** | The data exists (§1 row 8). The comparative workspace stays deferred |
| C05 | Ranking | remove | Already decided and running (T18c) |

---

## 4. Missing concepts a strong team would have drawn for this product

1. **Fixture and deployment honesty everywhere (frontend-only).** A run on a software fixture, or a campaign started in development where the signed-MAP check is skipped, should carry its label in every list and summary, not only on its own page: Home, `/campaigns`, the Run page and any C06/C20/C33 summary. The data is already there (`CampaignRecord.engine`).
2. **Blinding-aware rendering as a cross-cutting rule (D-15).** No concept mentions blinding, although T47, T52, T61 and T62 are an active security stream. C08 (panel), C16 (lineage), C17 (sentences from `after`), C23 (search across values) and C15 (dossier) are each new ways a blinded value could leak. A "withheld" state that every value component must honour belongs in the core set.
3. **Role-honest controls.** A_frontend §0.2: on Start, the Data room, Inputs and Run, a viewer or QA sees every write control and learns of the refusal only after clicking. The QA persona, central to regulated buyers, gets nothing in the catalogue except role-filtered Help. The project role is already known (`/me`, members).
4. **Escalation decision as a first-class reading.** The most consequential human touchpoint in MS-01 is the signed retry / accept_best / abort decision. `accept_best` means accepting a model that missed its criteria, and T19 escalated at S2. No concept addresses what the signer must see: the criteria from the signed MAP, the round history, real-PK-Sim vs fixture, and what "accept best" commits to. C18's "sign as a reading" should cover it explicitly.
5. **"What changed since it was signed".** A diff from the last signed MAP to the current draft, for deviations. `/stale` and artifact history exist. That suits ICH M15 deviations far better than a dossier tab.
6. **One status vocabulary.** There are five or six vocabularies, and `StatusIndicator` prints raw enums (C_product_design §3.11). This is relegated to C22's verdict. It is core, frontend-only (`lib/words.ts`), and a precondition for C02, C21 and C22.
7. **UNVERIFIED and PROVISIONAL as a design element.** Binding #10 requires it wherever SME content is unsigned. The campaign page shows fold limits "as settled". No concept specifies how unsigned rules are marked on results.
8. **Admin read of project audit, and chain status per company.** D_admin §4 noted that the admin cannot call `GET /projects/{id}/audit` (no Reader role). C31 lumps this into "Governance, XL". A per-company "chain verifies" indicator is a small, high-value backend item worth separating out.

---

## 5. Hybrids and the shortlist

- **H1 "Refined and honest"** is the right spine, but it is **incoherent as written**: it includes C06, which the owner's OJ1 (a) retires, and it calls C26 frontend-only when it is not.
- **H2** stacks in-flight work (C05/T18c) on top of an L-sized workbench (C11) and a keyboard accept with no reason (C10). It risks colliding with the running T18c session and adds an icon-rail sidebar that needs a new owner decision.
- **H3** includes C31, which is backend-blocked, so it cannot ship as a hybrid. C15 plus C16 add the "third structure" the catalogue itself names as a drawback, while S7 is still Partial.

**Recommendation: H1′, "correct, then refine".**
1. **P0 defects, outside scoring:**
   - stored risk "medium": the list and record return the confirmed tier, or "not rated";
   - Run signs the MAP with no dialog; also put the `/signatures` role question for `map_approval` to the owner;
   - hard-coded fold limits: read them from the signed MAP's acceptance;
   - fixture labels in every list;
   - canned admin reasons, and Make active without a confirm.
2. **Then C02** (scoped), **C17** (with D-15 masking), **C18**, **C21** (vocabulary first), **C32**, and **role-honest controls**.
3. **Then C08** limited to slot and review rows where the fields exist, with a listed API gap for the rest.
4. **Admin: C27 and C29 now.** C26 only once a backend attention summary exists. C28 after T63 is pushed to `origin/main`.
5. **Replace C06** with "room header carries Overview", which is the OJ1 precondition.

**Shortlist (8).** The current eight are C29, C27, C26, C08, C05, C06, C11 and C15.
- Three are admin, one is decided and in flight (C05), and one contradicts an owner decision (C06).
- Proposed eight: C08 (scoped), C11, C10 (with a confirm), C15 (as a read-only view of the Package/credibility data, not nav), C29, C27, **escalation-as-reading** (new), **blinding-aware value rendering** (new).
- C05 leaves the ranking because T18c already carries it. C26 waits for its backend. C06 is dropped.

---

## 6. Top five risks to regulated correctness

1. **A MAP approved without a reading, a dialog or a MIDD lead.**
   - `RunCampaignButton` signs `Approved` on a freshly generated MAP with no `StepUpDialog`.
   - `/signatures` lets the owner-curator sign `map_approval`, while `plan:sign` requires `modeler-reviewer`.
   - The non-admin TOTP is currently off on adt-server, so step-up is weaker still.
   - Evidence: `RunCampaignButton.tsx:38-43`, `signatures_api.py:33-37`, `plan_api.py:606`.
   - Any concept that keeps a "quick path" (C23 "Sign MAP", C18's "one more click" framing) extends this risk.
2. **"Never assumed" model risk shown as "medium" on every project** (Home, Projects, Overview header), on the same screen set that says "never assumed". This is the input to blinding defaults and portfolio views. C33 and C06 would amplify it until the API returns the confirmed tier.
3. **Acceptance limits hard-coded in the browser** (`campaigns/[campaignId]/page.tsx:73`). They are shown as settled numbers, silently defaulting to 1.5-fold for any non-low/high value. They duplicate an SME-governed, UNVERIFIED ruleset and will disagree with backend verdicts after any ruleset change. C19's deferral would leave this in place.
4. **Audit-chain pollution from "frontend-only" admin work.** C26 built as described writes false `admin.view` events into every client company's chain on each overview visit. A Part 11 inspector would read these as accesses. The same class of bug already exists on System status.
5. **New value surfaces that bypass D-15 masking, and one-key acceptance of agent proposals.**
   - The provenance panel (C08), lineage (C16), audit sentences from raw `before`/`after` (C17) and palette search (C23) are new paths for a blinded value to leak.
   - C10's keyboard accept records a suggested value with no reason (`slots_api.py:184`). That is weak against automation-bias scrutiny in an "agents propose, people decide" product.

Lesser, but real: no concept labels fixture or development-mode campaigns in lists (development also skips the signed-MAP gate, `run_guard.py:68-74`), so summary views (C06, C20, C33) would present fixture verdicts as results.
