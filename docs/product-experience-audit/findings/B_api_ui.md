# B — API-to-UI audit (read-only)

Repo: `/Users/ayush/Projects/Modeler_One_AI`, branch `admin-console-refinement` (5abaaefd). Contract: `docs/api/openapi.json`
(178 paths, **197 operations**: 71 GET, 107 POST, 18 PUT, 1 PATCH). Web: `apps/web` (`lib/api.ts` typed client: every
call names its route literal, e.g. `serverGet("/api/v1/projects/{project_id}/members", …)`, so a route-literal grep is a
reliable consumer test; composed routes (`` `${SUBJECT}:choose` ``) and `apiFile` template URLs were checked by hand).

Method. (1) Inventory extracted from openapi (Appendix A, end of file). (2) Each operation matched against
`apps/web/{app,components,lib}` (excluding the generated `lib/api-types.ts`) by exact route literal, then by distinctive
segment for template/composed routes, then per method for shared paths. (3) For 25+ response schemas every property
(nested one level) was word-grepped across the same tree; "never read" below means **zero occurrences of the field name
anywhere in web code outside api-types.ts**; single-hit fields were opened and checked. (4) Red flags cite file:line.
Nothing was run; no endpoint was called. Where a claim depends on runtime behaviour it is stated as "per code".

---

## 1. Inventory summary (full table: Appendix A)

| Tag (router module) | Ops | Without web consumer |
|---|---|---|
| admin (`admin_api.py`; incl. `GET /me`) | 29 | 0 |
| client-data (`client_api.py`, `delivery_routes.py`) | 41 | 0 (composed routes in `components/delivery/*`) |
| dataroom (`dataroom_api.py`, `dataroom_runs.py`) | 19 | 1 (`import-existing`) |
| plan (`plan_api.py`) | 19 | 0 |
| brief (`brief_api.py`) | 18 | 0 |
| evidence (`evidence_api.py`) | 16 | 0 |
| read (`read_api.py`) | 11 | 1 (`GET /proposals`) |
| project-pipeline (`project_api.py`) | 10 | 2 (`GET artifacts/{kind}/{id}`, `POST /impact`) |
| inputs (`inputs_api.py`) | 6 | 0 |
| write (`write_api.py`) | 5 | 3 (`POST /projects`, `PUT …/cpf`, `POST …/studies`) |
| escalations (`escalations.py`) | 4 | 3 (`deviations`, `escalation:decide`, `decision-options`) |
| untagged (`main.py`, compliance) | 4 | 4 (`/m15/validate`, `/model-versions/preview`, `POST /runs`, `/health`) |
| members, requirements, slots | 3 each | requirements 2 (`PUT {req_id}`, `:derive`) |
| signatures, projects (archive) | 2 each | 0 |
| campaigns, results | 1 each | results 1 (`GET /runs/{id}/results`) |
| **Total** | **197** | **17** |

## 2. Forward mapping

**GET: 66 of 71 have a web consumer.** Not used: `GET /escalations/decision-options`, `GET /projects/{id}/artifacts/{kind}/{artifact_id}`,
`GET /proposals`, `GET /runs/{run_id}/results`, `GET /health`. Every other GET is read through `serverGet` (server pages,
`lib/reads.ts`, `lib/pipeline.ts`) or `useResource` (client components). One GET (`documents/{sha256}/raw`) is reached only
through hand-built hrefs (`components/kit/SourcePeek.tsx:119`, `components/brief/DocumentViewer.tsx:62`,
`components/evidence/Digitizer.tsx:81`; only `components/delivery/ValueSource.tsx:45` uses the typed `path()` helper).

**Writes: 114 of 126 have a web consumer.** Main callers: admin console (`components/admin/*`), Start/brief
(`components/start/StartScreen.tsx`, `components/brief/BriefList.tsx`), Data room (`components/dataroom/acts.ts`, `Intake.tsx`,
`SlotMap.tsx`), delivery (`components/delivery/writes.ts`, `DeliveryReview.tsx`, `MappingReview.tsx`, `SpotCheck.tsx`,
`ConfirmDialog.tsx`, `Restore.tsx`, `LinkElsewhere.tsx`), evidence/inputs (`components/inputs/*`), plan (`lib/plan.ts`,
`components/plan/PlanCanvas.tsx`), campaign start (`lib/writes.ts` via `components/RunCampaignButton.tsx` and `PlanCanvas.tsx:377`),
escalations (`components/EscalationDecision.tsx` → `escalation:resolve`), members, archive, signatures.

**Operations with no frontend consumer (17) and judgement**

| Operation | Judgement |
|---|---|
| POST `/campaigns/{id}/deviations` | (b) partly — MAP deviations are signed on Plan (`plan:sign`); a deviation recorded against a *running* campaign has no UI |
| POST `/campaigns/{id}/stages/{stage}/escalation:decide` | (a) alternate signal path; UI uses `escalation:resolve` (`lib/writes.ts:33`) |
| GET `/escalations/decision-options` | (a) options already embedded in each `GET /escalations` item |
| POST `/m15/validate` | **(b)** curator/reviewer check of an ICH M15 table and the risk it allows (`M15Validation.allowed_model_risk`) — no screen |
| POST `/model-versions/preview` | **(b)** curator "build and validate a snapshot without persisting" (R-S04) — no screen |
| GET `/projects/{id}/artifacts/{kind}/{artifact_id}` | **(b)** one version with content + `derived_from`; History only reads `/history` (`lib/pipeline.ts:50`) |
| POST `/projects/{id}/dataroom/import-existing` | **(b)** brings an older project's Inputs files into the Data room; the description names an "Open in the Data room" action that does not exist in web |
| POST `/projects/{id}/impact` | **(b)** "what saving this version would make stale" (saves nothing); only delivery's own `/impact` is used (`components/delivery/ConfirmImpact.tsx:19`) |
| PUT `/projects/{id}/requirements/{req_id}` | **(b)** person's decision on a requirement (provider, cross-check), kept across re-derivations; Data plan is read-only (`components/dataroom/DataNeeds.tsx:25`, `components/dataplan/DataPlan.tsx:46` "Edits are made where each item is settled, never here") |
| POST `/projects/{id}/requirements:derive` | (a) re-derived server-side on brief save |
| GET `/proposals` | (a) documented as retired inbox (R-B13) |
| POST `/runs`, GET `/runs/{id}/results` | (a) raw engine run API; campaign page states the Runs tab waits for R-N08 (`app/campaigns/[campaignId]/page.tsx:22-23`) |
| GET `/health` | (a) probe |
| POST `/projects` | (a) superseded by `POST /projects:initiate` |
| PUT `/projects/{id}/compounds/{compound}/cpf` | (a) CPF is changed through evidence/inputs flows; compound page is read-only |
| POST `/projects/{id}/studies` | (a) superseded by client-data/delivery path |

## 3. Response fields the frontend never reads

Checked: ProjectRecord, Projects/ProjectListItem, MeView, Campaigns/CampaignRecord/StageRecord/RoundRecord/RealDataSummary,
CampaignPackage, Escalations/EscalationItem, SignatureRegister/SignatureRow, AgentRunList/AgentRunRow, AgentRunDetail,
AuditTrail/AuditEventView, History/HistoryRow, Artifacts/VersionView, Steps, StaleArtifacts, DataRoomView (+DoseCard,
LimitingStep, SolubilityRow, RoomStudy, FileView, Requirements), SlotsPage/SlotRow, PlanPage (+MapVersion, Deviation,
ModelPlan), ReviewPage (+AcceptanceView, ReviewRow, ReviewRisk), EvidencePage/EvidenceItem/ObservedDataset, InputsPage, CpfView,
ProjectSystem, LibraryPage/LibraryRowView, Documents/DocumentView, MembersPage/MemberView, DeliveryPage/DeliveryValue,
RequirementsPage/RequirementCounts, BriefPage (+BriefSummary, StartBlock), Studies/StudyRow, RoomRun, RoomRunEstimate,
RoomPublication, LiteratureRun, ValueReusePage, ClientDataPage.

Fully read (every field has a web reader): MeView, MembersPage/MemberView, Escalations/EscalationItem, AgentRunList/Row,
Steps, StaleArtifacts, CpfView/CpfParameterRow, InputsPage (except CpfVersion.derived_from), ReviewPage/ReviewRow,
ValueReusePage, RoomPublication, CampaignPackage, SignatureRow.

Fields with **zero** web references that a user plausibly needs (secrets/ids/infra excluded):

| Response | Field(s) never read | Kind | Why a user needs it |
|---|---|---|---|
| GET `/projects/{id}/signatures` | `SignatureRegister.chain_verifies` | integrity | Part 11: the signature log's own hash chain; History shows only the audit chain's result |
| GET `/projects/{id}/audit` | `first_broken_index`; `AuditEventView.before`/`after` not rendered (`components/records/HistoryTables.tsx:17-31`) | integrity / who-did-what | where the chain broke; the old and new value of an audited change |
| GET `/projects/{id}/artifacts`, PlanPage.artifact/map, InputsPage cpf, EvidencePage.register | `VersionView.derived_from`, `MapVersion.derived_from`, `CpfVersion.derived_from` | provenance | the inputs a version was made from — the History page lede promises it (`app/projects/[projectId]/history/page.tsx:81`) |
| GET `/campaigns/{id}` | `realData[stage].notReal`, `.notEvaluable`; `observedOrigins`; `gofByStage` | data provenance / warnings | which studies' verdicts rest on test/synthetic data or have no data; only a count label is shown |
| GET `/projects`, `/projects/{id}` | `exploratory` | status | whether test data may be signed; the campaign banner refers to it (`app/campaigns/[campaignId]/page.tsx:119`) but never says which the project is |
| GET `/projects/{id}/evidence` | `EvidenceItem.grade_reason`, `grade_rubric`, `conversion`, `decided_at`, `proposed_at` (`decided_by`/`proposed_by` read only for datasets) | acceptance reason / version / who-when / units | why a value got grade A–D and under which rubric version; how it was converted to the PK-Sim unit; who accepted it and when |
| GET `/projects/{id}/plan` | `deviations_pending`, `Deviation.against_map`, `Deviation.signed_map` | M15 / versions | count and MAP version each deviation applies to; UI recomputes both |
| GET `/projects/{id}/plan/review` | `AcceptanceView.target_applied` | acceptance | whether the internal PE target is actually applied |
| GET `/projects/{id}/delivery` | `DeliveryValue.status_reason`, `superseded_by`, `uloq`, `derived_from` | status reason / provenance / units | why a value is excluded/superseded and by what; ULOQ beside the shown LLOQ |
| GET `/projects/{id}/requirements` | `RequirementCounts.by_provider`, `to_harvest` | counts | who owes what |
| GET `/projects/{id}/slots` | `SlotRow.pksim_name` | PK-Sim name | the engine name an input lands on (reviewer traceability; harvested names are the scientific ground rule) |
| GET `/projects/{id}/dataroom/run/estimate` | `month_cap_usd`, `calls_*`, `*_tokens_*` (`month_spent_usd` is read elsewhere, not in the run dialog) | cost | the paid-run dialog shows run cost and run cap, not the month's spend/cap |
| GET `/projects/{id}/evidence`, `/client-data` | `data_plan` (`version`, `status`) | version | which data-plan version a page was computed from |
| GET `/projects/{id}/brief` | `BriefSummary.open_questions`, `by_status`; `StartBlock.client_request` | counts | brief status at a glance |
| GET `/projects/{id}/dataroom` | `DoseCard.basis_read`, `LimitingStep.dose_numbers`, `dose_as_written`, `SolubilityRow.lower_bound_mg_ml`, `fraction_in_medium`, `RoomStudy.nca_method_client`, `times_h`, `Requirements.no_checklist` | science detail | dose-number per solubility, "solubility ≥" bounds, client NCA method (the chart plots `solubility_mg_ml` only: `components/dataroom/science.tsx:131`) |
| GET `/projects/{id}/studies` | `dose_phases`, `inactive_processes`, `published_individual`, `water_ml_per_kg`, `default_simulation_values` | model inputs | what the simulation assumes per study |
| GET `/projects/{id}/documents`, `/library` | `DocumentView.uploaded_by`, `size_bytes`; `LibraryRowView.size_bytes` | who-did-it | (`LibraryRowView.added_by` is shown, so low) |

Fields judged **not** to expose: `AuditEventView.row_hash` (internal chain hash), `CampaignRecord.engineValues` (already surfaced
as "calculated by PK-Sim" via `inputs_api.py:115-140`), `PlanPage.gfr_ceiling` (shown from `ReviewPage.kidney`,
`components/review/EstimationPlan.tsx:254-282`), `EngineIdentity.command` (already shown; infra-ish — keep as is).

## 4. Reverse mapping red flags

**Computed client-side although the API (or SME ruleset) owns it**
- `app/campaigns/[campaignId]/page.tsx:73` — `foldLimit = high ? 1.25 : low ? 2 : 1.5`, shown as "Acceptance: within X-fold" (`:99`)
  and used for every round's in/out band (`:200-201`, `components/FoldError.tsx:7`). Duplicates the SME-governed, UNVERIFIED
  ruleset `pbpk_acceptance_criteria.yaml` (`version: "2026.2-draft"`), omits `min_fraction_within` (0.8 at medium/low) and the
  Guest δ limits for DDI ratios at medium. The plan review already renders the API's criteria (`components/review/Credibility.tsx:31`).
- `components/plan/PlanCanvas.tsx:311` — `pendingDeviations` filtered client-side; `PlanPage.deviations_pending` ignored.
- `components/plan/PlanCanvas.tsx:367` — toast "MAP v{n+1} supersedes v{n}" computed before signing; `PlanSigned.map.map_version`
  and `Deviation.signed_map` are returned but not used.
- `components/dataplan/DataPlan.tsx:41,45` — "N items apply · M open" from `items.length`; `RequirementCounts` partly ignored.
- `components/plan/PlanCanvas.tsx:224,237,266` — write access = global role in `["modeler-curator","modeler-reviewer"]`. The API's
  rule is per project (`ownership.may_change`, `services/api/src/modeler_api/ownership.py:54-67`: owner only; reviewer may sign;
  QA none), exposed as `MembersPage.you_change_it`. `you_change_it` is read only in Settings/Members/ProjectNotices
  (`app/projects/[projectId]/settings/page.tsx:34`, `components/members/MembersPanel.tsx:59-91`, `components/project/ProjectNotices.tsx:21`),
  so Plan, Inputs, Data room, delivery and Start offer controls the API refuses with 403 `NOT_OWNER` (no read-only gating found in
  `components/{dataroom,inputs,delivery,start}`; ProjectNotices shows a banner only).

**Labels that rename or overstate an API concept**
- `app/projects/[projectId]/history/page.tsx:76,83-85` — header chip "hash chain verifies / BROKEN" is the **audit** chain only, shown on
  every tab including Signatures, while the signature register's own `chain_verifies` (`signatures_api.py:85`) is ignored.
- `app/projects/[projectId]/history/page.tsx:81` — "Every output is a version that names the inputs it was made from": no web code reads
  `derived_from`.
- `components/RunCampaignButton.tsx:7-10,38-40` — "Signing the MAP…": signs a freshly generated MAP (`campaign:prepare` →
  `generate_map`, `write_api.py:185-197`) that the signer never sees.
- `EvidenceItem.confidence` is the A–D grade (UI: "grade B", `components/inputs/InputRows.tsx:270`) while `ReviewRow.confidence` is a
  low/medium/high display score (UI: "Confidence", `components/review/ReviewTable.tsx:110,142`). Same API word, two meanings; the UI
  labels are correct but the contract invites mistakes.

**Dropped or mis-wired request fields**
- `components/RunCampaignButton.tsx:45-55` — passes `compound, map_id, cpf_uri, cpf_sha256, map_uri, observed_uri, model_risk, stages`
  but **not `system_uri`/`system_sha256`**, which `campaign:prepare` returns for a model system (`write_api.py:268-272`) and the start
  route accepts (`campaign_api.py:36-37,60`). Per code, a multi-compound system started from this button runs as a single compound.
  It also never shows `not_evaluable`, `not_evaluated`, `application_problems` (`views/write.py:44-49`) before signing.
- `components/plan/PlanCanvas.tsx:377` — `view.map!.campaign as Parameters<typeof startCampaign>[1]`: `MapVersion.campaign` is nullable
  in the contract; a null is posted as the body unchecked.

**Non-null assumptions on optional data**
- `components/plan/PlanCanvas.tsx:377` (above); `app/campaigns/[campaignId]/page.tsx:218` `c.ledger!.entries` (guarded by `?.` on
  `:216`, safe); `app/projects/[projectId]/campaigns/page.tsx:81` `question!.id` (guarded by `runnable`, `:47`, safe);
  `components/system/SystemPanel.tsx:64` `data!.links` (guarded by the early return at `:54`, safe). Only `PlanCanvas.tsx:377` is a real risk.

**Swallowed errors / silent empties**
- `lib/reads.ts:99-101` `getEscalations` drops `Escalations.unreadable`; `lib/reads.ts:74-76` `getCampaigns` drops
  `Campaigns.unreadable` (only Home shows campaign unreadables, `app/page.tsx:11-19`). An escalation the API cannot parse vanishes
  from every "needs you" list.
- `app/projects/[projectId]/page.tsx:21,42` — `liveEscalations.data ?? []` with no `liveEscalations.problem` shown (Home and Work do show it:
  `app/page.tsx:20`, `app/work/page.tsx:11`).
- `lib/reads.ts:34-37` `getArchived` — when the project list read fails it returns `null`, i.e. "not archived"; `GET /projects/{id}`
  carries no `archived`.
- `components/dataroom/Intake.tsx:149-156` — estimate read error → `catch { estimate = null }` → `start()` without the paid-model
  cost question (comment: "the estimate is a courtesy … the paid models' hard cap still holds").
- `components/RunCampaignButton.tsx:58-59` — any exception (including a JS error after the MAP was already signed) is reported as
  "Could not reach the API."
- Benign (not findings): `lib/api.ts:110,135,179` JSON-parse fallbacks; `components/kit/Reason.tsx:43-62`,
  `components/portfolio/ProjectsView.tsx:17-21` storage; `app/help/page.tsx:20` file probe.

**Type drift risk**
- `components/inputs/InputsTodo.tsx:17-18` hand-writes an evidence-item type instead of `Schema<"EvidenceItem">`, against the
  rule in `lib/api.ts` header ("Use it instead of hand-writing an answer's shape"). `lib/types.ts:62-70` `PackageRecord` likewise
  (narrowing an open object — acceptable but unchecked).
- `lib/types.ts:8` `ProjectDetail = ProjectListItem` while `GET /projects/{id}` returns `ProjectRecord` (no `archived`/`owner`/`steps`);
  compiles because those fields are optional, but a page reading `project.archived` would always get `undefined`.

---

## 5. Traceability matrix — top 30

| ID | Endpoint | Field / capability | Current UI usage | Problem | User relevance | Permission note | Proposed presentation | FE-only | Evidence | Pri |
|---|---|---|---|---|---|---|---|---|---|---|
| API-01 | GET /projects/{id}/signatures | `chain_verifies` | not read | History chip reflects audit chain only, shown on Signatures tab too | Part 11 e-signature integrity | any project reader (already returned) | second chip "signature chain verifies/BROKEN" on Signatures tab; header names which chain | Y | history/page.tsx:76,83-85; signatures_api.py:85 | H |
| API-02 | POST /projects/{id}/campaigns (via RunCampaignButton) | `system_uri`, `system_sha256` from campaign:prepare | dropped | model system silently not passed to the run (per code) | wrong model for DDI/system projects | writer/owner | forward both fields; show "model system <sha> included" | Y | RunCampaignButton.tsx:45-55; write_api.py:268-272; campaign_api.py:36-37 | H |
| API-03 | POST …/questions/{qid}/campaign:prepare | `not_evaluable`, `not_evaluated`, `application_problems` | not shown; MAP signed immediately | signer approves a MAP without seeing which studies won't be evaluated or what the applications lack | M15/Part 11: signing an unseen record | owner/signer | confirm step listing MAP id/sha, tier, studies, not-evaluable list, problems, then sign | Y | RunCampaignButton.tsx:31-43; views/write.py:44-49 | H |
| API-04 | GET /campaigns/{id} | acceptance limits | hard-coded 1.25/1.5/2 | duplicates UNVERIFIED SME ruleset; omits min_fraction_within and DDI Guest limits; may disagree with server verdict | acceptance results shown to reviewers | reader | campaign/MAP should carry `acceptance` (tier, criteria, ruleset version, UNVERIFIED) and UI render it like Credibility | N (field on campaign record) | campaigns/[campaignId]/page.tsx:73,99,200-201; FoldError.tsx:7; pbpk_acceptance_criteria.yaml:16,29-56 | H |
| API-05 | GET /campaigns/{id} | `realData[stage].notReal`, `notEvaluable` | count label only | user cannot tell which studies are test data / unevaluable | evidence validity | reader | list study ids under the TEST-ONLY banner and in the Rounds table tooltip | Y | campaigns/[campaignId]/page.tsx:76,114-118; data_origin.py:64-72 | H |
| API-06 | GET /projects/{id}/artifacts (+ /artifacts/{kind}/{id}) | `derived_from` | not read; single-version route unused | History claims provenance it does not show | M15 traceability of outputs to inputs | reader | "Made from" column/links in Versions tab and version detail | Y | history/page.tsx:81; lib/pipeline.ts:50 | H |
| API-07 | GET /projects/{id}/evidence | `grade_reason`, `grade_rubric` | "grade X" shown without why | grade unexplained, rubric version unknown | acceptance/credibility of each value | reader (respect D-15 blinding) | tooltip/expand: rule that gave the grade + rubric version | Y | InputRows.tsx:270,442; InputsTodo.tsx:62; evidence.py:92-93,306-308 | H |
| API-08 | plan writes (and Inputs/Data room writes) | project write right (`you_change_it` / `may_change`) | role-only gate | non-owner curators get editable UI, then 403 NOT_OWNER | avoids failed signatures/edits | owner; reviewer may sign | gate on members `you_change_it` (or a per-project `may_change` on project read) | Y (N if added to ProjectRecord) | PlanCanvas.tsx:224,237,266; ownership.py:54-67 | H |
| API-09 | GET /projects | `exploratory` | never shown | banner says test data can be signed only in exploratory projects but project type is invisible | regulatory vs exploratory intent | reader | "Exploratory" chip on project header, list and campaign facts | Y | campaigns/[campaignId]/page.tsx:119; openapi ProjectRecord.exploratory | H |
| API-10 | GET /escalations | `unreadable` | dropped | unparseable escalations vanish from "needs you" | blocked campaigns unnoticed | reader | warning row "N escalations cannot be read" on Home/Work/Project | Y | reads.ts:99-101 | H |
| API-11 | GET /projects/{id}/audit | `before`/`after` | not rendered | audit table shows action+reason, not values changed | Part 11 review of changes | reader | expandable row with before→after diff | Y | HistoryTables.tsx:17-31; views/project.py:98-99 | M |
| API-12 | GET /projects/{id}/audit | `first_broken_index` | not read | "BROKEN" with no location | integrity investigation | reader | "broken at event #n" link | Y | project_api.py:139 | M |
| API-13 | GET /projects/{id}/evidence | `decided_by`, `decided_at`, `proposed_by`, `proposed_at` (values) | only datasets show `decided_by` | who accepted a value and when not shown | who-did-it | reader | "accepted by X on date" under the kept value | Y | InputRows.tsx:267-271; ObservedDatasets.tsx:253 | M |
| API-14 | GET /projects/{id}/evidence | `conversion` | not read | PK-Sim value shown without how it was converted | units provenance | reader | "converted: …" line under PK-Sim value | Y | InputsTodo.tsx:75-76; evidence_register.py:163 | M |
| API-15 | GET /projects/{id}/plan, POST plan:sign | `deviations_pending`, `Deviation.signed_map/against_map`, `PlanSigned.map.map_version` | recomputed client-side | MAP version in toast may be wrong (assumes +1) | M15 MAP versioning | signer | use API values; show "against MAP vN" per deviation | Y | PlanCanvas.tsx:311,367 | M |
| API-16 | POST /projects/{id}/campaigns (Plan path) | `MapVersion.campaign` (nullable) | cast with `!`/`as` | null body posted | failed start, unclear error | owner | disable "Run the campaign" with reason when `campaign` is null | Y | PlanCanvas.tsx:374-377 | M |
| API-17 | GET /projects/{id}/dataroom/run/estimate | cost confirmation | error swallowed → run starts | paid run begins without the cost question | spend consent | writer | if estimate fails, ask "cost unknown, start anyway?" | Y | Intake.tsx:149-156 | M |
| API-18 | GET /escalations (project overview) | read problem | ignored | project "needs you" silently empty on failure | missed decisions | reader | ApiProblem as Home does | Y | projects/[projectId]/page.tsx:21,42; app/page.tsx:20 | M |
| API-19 | GET /campaigns | `unreadable` | dropped by getCampaigns | only Home shows unreadable campaigns | missing campaigns on project/campaign lists | reader | same notice on /campaigns and project Campaigns | Y | reads.ts:74-76; app/page.tsx:11-19 | M |
| API-20 | GET /projects (archived) | `archived` | read from list; failure → "not archived" | archived project may look active on list failure | avoid edits to archived work | reader | show problem; or add `archived` to `GET /projects/{id}` | Y (better N) | reads.ts:34-37; lib/types.ts:8 | M |
| API-21 | GET /projects/{id}/delivery | `status_reason`, `superseded_by` | status chip only | why excluded/superseded, and by which value, unseen | data provenance | reader; mask per blinding | reason text + link to superseding value | Y | DeliveryReview.tsx:90,286; views/delivery.py:50-56 | M |
| API-22 | PUT /projects/{id}/requirements/{req_id} | per-item decision | no UI | API capability (provider, cross-check) unreachable | data-plan ownership | owner | inline "decide" on Data plan rows | Y | DataNeeds.tsx:1-5,25; DataPlan.tsx:46 | M |
| API-23 | POST /m15/validate, POST /model-versions/preview | curator checks | no UI | M15 table completeness / allowed risk and snapshot preview unreachable | M15, model QA | curator/reviewer | action in Plan › Credibility and a "preview build" on compound page | Y | openapi descriptions; M15Validation.allowed_model_risk unused | M |
| API-24 | GET /projects/{id}/slots | `pksim_name` | not read | engine name of each input hidden | reviewer traceability to PK-Sim | reader | secondary mono text under slot label | Y | SlotMap.tsx (no reference) | L |
| API-25 | POST /projects/{id}/dataroom/import-existing | legacy import | no UI | older projects cannot bring files into Data room from web | migration | owner | "Open in the Data room" button when room empty and client-data exists | Y | openapi description | L |
| API-26 | GET /projects/{id}/dataroom/run/estimate | `month_spent_usd`, `month_cap_usd` | not in dialog | user doesn't see month budget context | cost | writer (company spend: confirm with owner it may be shown to non-admins) | one line "this month: $x of $cap" | Y | Intake.tsx:183-185 | L |
| API-27 | GET /projects/{id}/delivery | `uloq` | not read (lloq is) | upper limit unseen | data quality | reader | beside LLOQ | Y | delivery/shared.tsx:111 | L |
| API-28 | GET /projects/{id}/evidence, /client-data | `data_plan.version/status` | not read | page's data-plan basis unknown | versions | reader | small "data plan vN (status)" caption | Y | openapi EvidencePage/ClientDataPage | L |
| API-29 | RunCampaignButton | error handling | any exception → "Could not reach the API." | misreports failures after MAP signature | debugging, trust | — | show the thrown message and which step failed | Y | RunCampaignButton.tsx:58-59 | L |
| API-30 | GET /projects/{id}/evidence | hand-written type | `InputsTodo` local type | contract drift undetected by typecheck | correctness | — | `Schema<"EvidenceItem">` | Y | InputsTodo.tsx:17-18; lib/api.ts header | L |

Other observations not in the matrix: `BriefSummary.open_questions/by_status` and `StartBlock.client_request` unused (L);
Data-room science fields (`LimitingStep.dose_numbers`, `SolubilityRow.lower_bound_mg_ml`, `RoomStudy.nca_method_client`) unused (L–M,
SME to judge); `StudyRow.dose_phases/inactive_processes/water_ml_per_kg` unused (L–M); `documents/{sha}/raw` links built without
`encodeURIComponent` (`SourcePeek.tsx:119`, `DocumentViewer.tsx:62`, `Digitizer.tsx:81`) unlike the typed `path()` (L).

Limitations: field-usage is lexical (a field name used for another schema counts as "used", so the unused list is a lower bound;
the single-use fields listed above were opened and checked). Backend route decorators were not diffed against openapi.json.


---

# Appendix A — Operation inventory (197 operations, docs/api/openapi.json)

Consumer = web file(s) naming the route (exact typed route literal, or a constant/template composing it); `c/` = `apps/web/components/`. For a path shared by several methods the column lists the files naming the path (including cache-invalidation lists); method-level use was checked separately (section 2). "—" = no frontend consumer, with the judgement (a) machine/agent/internal or (b) user-relevant capability without UI.


### admin (29)

| Method | Path (after /api/v1) | Purpose | Web consumer |
|---|---|---|---|
| PUT | `/admin/agent-chain` | Set Agent Chain: What every agent goes on with when its own model fails, in order (the owner, 2026-11-22: " | c/admin/AgentModels.tsx |
| GET | `/admin/agents` | Agents | c/admin/AgentModels.tsx, lib/admin.ts |
| PUT | `/admin/agents` | Set Every Agent: Put every agent on one provider and model in one step (the owner, 2026-11-11: "I must be a | c/admin/AgentModels.tsx, lib/admin.ts |
| PUT | `/admin/agents/{agent}` | Set Agent: One agent's model | c/admin/AgentModels.tsx |
| POST | `/admin/agents/{agent}:test` | Test Agent: Ask the agent's provider again whether it serves the agent's model (and its Claude fallbac | c/admin/AgentModels.tsx |
| POST | `/admin/agents:preset` | Set Preset: Put every agent on one preset in one step (plan 2026-11-24 §3): Free, In-house only, Claud | c/admin/AgentModels.tsx |
| POST | `/admin/companies` | Add Company: A new company (a tenant): its folder in the store, its name, and its own audit chain from  | c/admin/CompanyAdmin.tsx |
| GET | `/admin/companies/{tenant_id}` | Company | lib/admin.ts |
| PUT | `/admin/companies/{tenant_id}/data-permissions` | Put Data Permissions: Record where the company's client files may go, for all its people and projects at once: i | c/admin/FilesGo.tsx |
| POST | `/admin/companies/{tenant_id}:disable` | Disable Company: Every person of the company can no longer sign in (their sessions end as their tokens expi | c/admin/CompanyAdmin.tsx |
| POST | `/admin/companies/{tenant_id}:enable` | Enable Company | c/admin/CompanyAdmin.tsx |
| POST | `/admin/companies/{tenant_id}:give-projects` | Give Projects: Make a person a member of another person's projects, or of all the company's, and with `ow | c/admin/GiveProjects.tsx |
| GET | `/admin/keys` | Keys | c/admin/ProviderKeys.tsx, lib/admin.ts |
| POST | `/admin/keys` | Add Key | c/admin/ProviderKeys.tsx, lib/admin.ts |
| POST | `/admin/keys/{key_id}:activate` | Activate Key | c/admin/ProviderKeys.tsx |
| POST | `/admin/keys/{key_id}:retire` | Retire Key | c/admin/ProviderKeys.tsx |
| POST | `/admin/keys/{key_id}:test` | Test Key | c/admin/ProviderKeys.tsx |
| GET | `/admin/limits` | Limits | c/admin/Limits.tsx, lib/admin.ts |
| PUT | `/admin/limits` | Set Limit: Set, change or remove a monthly limit (a fresh step-up and a reason; an audit event on the | c/admin/Limits.tsx, lib/admin.ts |
| PUT | `/admin/limits/paid` | Set Paid Cap: Change the hard cap on paid models (a fresh step-up and a reason; an audit event on the ow | c/admin/Limits.tsx |
| GET | `/admin/overview` | Overview | lib/admin.ts |
| GET | `/admin/people` | People | c/admin/People.tsx, lib/admin.ts |
| POST | `/admin/people` | Add Person: A new person of a company, in Keycloak: they set their own password and authenticator at t | c/admin/People.tsx, lib/admin.ts |
| POST | `/admin/people/{user_id}:change` | Change Person | c/admin/People.tsx |
| POST | `/admin/people/{user_id}:reset` | Reset Person | c/admin/People.tsx |
| GET | `/admin/pipeline` | Pipeline Health: Where the intake pipeline is blind, per company and in all (contracts 2026-11-12 §8.10): t | lib/admin.ts |
| GET | `/admin/system` | System Status: System status (P-32, R-N08): the deployment, the execution backend, and whether the engine | lib/admin.ts |
| GET | `/admin/usage` | Usage | lib/admin.ts |
| GET | `/me` | Me | app/account/page.tsx, c/shell/SideNav.tsx (+5) |

### read (11)

| Method | Path (after /api/v1) | Purpose | Web consumer |
|---|---|---|---|
| GET | `/campaigns` | List Campaigns: List the tenant's campaigns (summary + stage/round detail); ``?project=`` narrows to one p | c/campaign/EscalationPopup.tsx, c/portfolio/useWork.ts (+2) |
| GET | `/campaigns/{campaign_id}` | Get Campaign: One campaign's monitor view | c/shell/Breadcrumbs.tsx, c/EscalationDecision.tsx (+1) |
| GET | `/campaigns/{campaign_id}/package` | Get Campaign Package: The S7 package: reproduction verdict, whether it may be exported (D13), hashes, and the do | lib/reads.ts |
| GET | `/campaigns/{campaign_id}/package/{artifact}` | Download Campaign Artifact: Download the package zip or the rendered MAR | c/PackageDownloads.tsx |
| GET | `/escalations` | List Escalations: Open campaign escalations awaiting a signed decision, of the projects this person is a mem | c/shell/PageBar.tsx, c/campaign/EscalationPopup.tsx (+3) |
| GET | `/projects` | List Projects | c/shell/Search.tsx, c/projects/ProjectsTable.tsx (+3) |
| GET | `/projects/{project_id}` | Get Project | c/shell/SideNav.tsx, c/shell/Breadcrumbs.tsx (+2) |
| GET | `/projects/{project_id}/compounds/{compound}/cpf` | Get Compound Cpf: The compound's CPF: the one Inputs assembles for the project (the system of record every s | lib/reads.ts |
| GET | `/projects/{project_id}/studies` | List Studies: The observed clinical studies of this project (what a campaign fits and validates against) | lib/reads.ts |
| GET | `/projects/{project_id}/system` | Get System: The project's model system (compounds and roles, formation, products with their dose fract | app/projects/[projectId]/compounds/page.tsx, c/system/SystemPanel.tsx (+1) |
| GET | `/proposals` | List Proposals: Pending agent parameter proposals awaiting curator acceptance | — (a) retired inbox (R-B13), kept until owner retires it |

### escalations (4)

| Method | Path (after /api/v1) | Purpose | Web consumer |
|---|---|---|---|
| POST | `/campaigns/{campaign_id}/deviations` | Record Deviation: Record a signed deviation from the MAP and inform the running stage workflow. | — (b) partly: MAP deviations are signed on Plan (plan:sign); a deviation on a *running* campaign has no UI |
| POST | `/campaigns/{campaign_id}/stages/{stage}/escalation:decide` | Decide Escalation: Resume an escalated stage with a signed decision | — (a) alternate signal path; UI uses escalation:resolve |
| POST | `/campaigns/{campaign_id}/stages/{stage}/escalation:resolve` | Resolve Escalation Decision: Resume, accept or abort an escalated stage of a single-node campaign, with a Part 11 signa | lib/writes.ts |
| GET | `/escalations/decision-options` | Escalation Decision Options | — (a) options already embedded in GET /escalations items |

### client-data (41)

| Method | Path (after /api/v1) | Purpose | Web consumer |
|---|---|---|---|
| GET | `/client-data/template.xlsx` | Download Template: The client-data workbook (D-11): README plus one sheet per kind of data, read with no AI. | c/inputs/TabFiles.tsx |
| GET | `/projects/{project_id}/client-data` | Get Client Data | c/start/StartScreen.tsx, c/library/AddData.tsx (+9) |
| POST | `/projects/{project_id}/client-data` | Upload Client Files: Store each file; read a filled template at once; triage any other workbook | c/start/StartScreen.tsx, c/library/AddData.tsx (+9) |
| GET | `/projects/{project_id}/client-data/request.xlsx` | Download Request: The project's data request (page review 1, decision 2b): the client-data workbook with a f | c/inputs/ClientRequest.tsx |
| GET | `/projects/{project_id}/client-data/{sid}/sheets/{sheet}` | Read Sheet: One sheet as text, with the reading form to check: the reading agent's checked proposal wh | c/delivery/writes.ts, c/client/SheetReader.tsx |
| POST | `/projects/{project_id}/client-data/{sid}/sheets/{sheet}:classify` | Classify: A person says what a sheet holds (overrides code and A4). | c/client/ClientFiles.tsx |
| POST | `/projects/{project_id}/client-data/{sid}:map` | Map Sheets: Apply a mapping recipe deterministically | c/client/SheetReader.tsx |
| POST | `/projects/{project_id}/client-data/{sid}:read` | Start Reading: A4 proposes how to read the file's data sheets, in the background; each proposal is checke | c/client/ClientFiles.tsx |
| POST | `/projects/{project_id}/client-data/{sid}:triage` | Start Triage | c/client/ClientFiles.tsx |
| GET | `/projects/{project_id}/client-review` | Get Client Review: What the client's files gave, grouped where it belongs (a study, a product, the compound v | c/delivery/writes.ts, c/delivery/DeliverySection.tsx (+2) |
| POST | `/projects/{project_id}/client-review:confirm` | Confirm Review Group: Confirm a group: its selections are applied and its datasets and values load into the proj | c/inputs/ClientConfirm.tsx |
| POST | `/projects/{project_id}/client-review:finish` | Finish Sheet: Give what a sheet read by code needs (plan 2026-11-05 §3.1, build C2): once nothing is lef | c/inputs/DraftItem.tsx |
| POST | `/projects/{project_id}/client-review:reopen` | Reopen Issue: Change a settled conflict or question before its group is confirmed. | c/inputs/ClientConfirm.tsx |
| POST | `/projects/{project_id}/client-review:select` | Select Option: Confirm the selection on a conflict or a question (an option, or the value a question asks | c/inputs/ClientConfirm.tsx |
| GET | `/projects/{project_id}/delivery` | Get Delivery: The Delivery section's page: every delivery with its files and their coverage, the subject | c/delivery/shared.tsx, c/delivery/writes.ts (+8) |
| GET | `/projects/{project_id}/delivery/mappings/{mapping_id}` | Get Mapping: A mapping as a person reviews it: each column's header with its role, field and unit, the  | c/delivery/writes.ts, c/delivery/FactsForm.tsx (+2) |
| POST | `/projects/{project_id}/delivery/mappings/{mapping_id}:approve` | Approve Mapping: A person's approval of one version: the values read under it become `approved_mapping`, th | c/delivery/MappingReview.tsx |
| POST | `/projects/{project_id}/delivery/mappings/{mapping_id}:edit` | Edit Mapping: Store a person's version of the mapping (checked by code on its table: a spec with an erro | c/delivery/MappingReview.tsx |
| POST | `/projects/{project_id}/delivery/mappings/{mapping_id}:reject` | Reject Mapping: A person's rejection of one version, with why: it is never read with again, and the files  | c/delivery/MappingReview.tsx |
| POST | `/projects/{project_id}/delivery/mappings:propose` | Propose Mapping: A person's layout for one table, which needs no mapping to exist yet: the first layout of  | c/delivery/ReadTable.tsx |
| POST | `/projects/{project_id}/delivery/regions:exclude` | Exclude Regions: A person's decision that regions of a file are not data (scope `regions`: any region, and  | c/delivery/DeliverySection.tsx, c/inputs/todo/NotReadTable.tsx |
| POST | `/projects/{project_id}/delivery/regions:restore` | Restore Regions: Undo a person's "not data" decision, with the reason: an appended line that names the deci | c/delivery/Restore.tsx |
| GET | `/projects/{project_id}/delivery/source` | Get Source: What the review shows beside a value: its table with the value's cell and its time, unit a | c/delivery/ValueSource.tsx, c/delivery/writes.ts |
| GET | `/projects/{project_id}/delivery/subjects/{type}/{subject}` | Get Subject: A subject's card, exceptions first: its blockers, schema gaps, checks, conflicts, cross-fi | c/delivery/writes.ts, c/delivery/DeliveryReview.tsx (+3) |
| GET | `/projects/{project_id}/delivery/subjects/{type}/{subject}/impact` | Get Impact: What confirming the subject now would change, before anything is signed (the console redes | c/delivery/ConfirmImpact.tsx |
| GET | `/projects/{project_id}/delivery/subjects/{type}/{subject}/spot-check` | Get Spot Check: The subject's latest spot check as it stands: its draw, its record and each value drawn, r | c/delivery/SpotCheck.tsx, c/delivery/writes.ts |
| POST | `/projects/{project_id}/delivery/subjects/{type}/{subject}/spot-check` | Record Spot Check: Every tick of a draw, once, in one request: a tick says the value, its unit, its time, its | c/delivery/SpotCheck.tsx, c/delivery/writes.ts |
| POST | `/projects/{project_id}/delivery/subjects/{type}/{subject}/spot-check:draw` | Draw Spot Check: Draw the subject's spot check from the ledger's state (the same state gives the same draw) | c/delivery/SpotCheck.tsx |
| POST | `/projects/{project_id}/delivery/subjects/{type}/{subject}:choose` | Choose Value: Settle an open conflict of the subject: the value kept stays, the others that read differe | c/delivery/DeliveryReview.tsx |
| POST | `/projects/{project_id}/delivery/subjects/{type}/{subject}:confirm` | Confirm Subject: Confirm the subject: sign the record that binds its values, its decisions, its spot check  | c/delivery/ConfirmDialog.tsx |
| POST | `/projects/{project_id}/delivery/subjects/{type}/{subject}:dispose` | Dispose Requirement: A requirement item of the subject that is missing: ask the client, take it from literature | c/delivery/DeliveryReview.tsx |
| POST | `/projects/{project_id}/delivery/subjects/{type}/{subject}:enter` | Enter Value: A person's entry or correction of a value of the subject, with the reason (method "person" | c/delivery/FactsForm.tsx |
| POST | `/projects/{project_id}/delivery/subjects/{type}/{subject}:link` | Decide Link: Confirm or refuse a cross-file link of the study, per file; for an ambiguous link, `study` | c/delivery/DeliveryReview.tsx |
| POST | `/projects/{project_id}/delivery/subjects/{type}/{subject}:override` | Override Check: Clear a failed check of the subject with a reason | c/delivery/FactsForm.tsx |
| POST | `/projects/{project_id}/delivery/values:assign` | Assign Values: Give "study not stated" values their subject: a study (and its arm), a product (and its ba | c/delivery/DeliveryReview.tsx, c/delivery/LinkElsewhere.tsx (+1) |
| GET | `/projects/{project_id}/delivery/vocabulary` | Get Vocabulary: The words a table's layout (`mapping/2`) is written with, as every mapping answer gives th | c/delivery/ReadTable.tsx |
| POST | `/projects/{project_id}/delivery:run` | Run Delivery: Read files again (all of them, or the ones named by sha256): each is queued as a new run,  | c/delivery/DeliverySection.tsx, c/inputs/todo/NotReadTable.tsx |
| POST | `/projects/{project_id}/dissolution/{profile_id}:propose` | Propose Release: Propose a profile's fit as a formulation's release model: evidence to accept or reject on  | c/client/ClientFiles.tsx, c/inputs/cards/ProductCard.tsx |
| POST | `/projects/{project_id}/documents:read-for-data` | Read Library For Data: Read for data every document a person added to the library that was never read (an annex a | c/inputs/ReadingTray.tsx |
| GET | `/projects/{project_id}/reading-queue` | Get Reading Queue: The reading tray (plan 2026-11-10, R3): every client file queued for the reading agent, be | c/delivery/writes.ts, c/delivery/DeliverySection.tsx (+2) |
| POST | `/projects/{project_id}/reading-queue/{item_id}:again` | Read Again: Read a file of the tray again (one that failed, or one read before): queued behind the oth | c/inputs/ReadingTray.tsx |

### untagged (4)

| Method | Path (after /api/v1) | Purpose | Web consumer |
|---|---|---|---|
| POST | `/m15/validate` | Validate M15 Table: Check an ICH M15 assessment table for completeness and the model risk its ratings allow (a | — (b) curator/reviewer M15 table check (allowed_model_risk) has no screen |
| POST | `/model-versions/preview` | Preview Model Version: Build and validate a snapshot without persisting it (a curator or reviewer: redesign revie | — (b) curator snapshot build/validate preview (R-S04) has no screen |
| POST | `/runs` | Submit Run | — (a) raw engine run API (R-N08 deferred) |
| GET | `/health` | Health | — (a) liveness probe |

### write (5)

| Method | Path (after /api/v1) | Purpose | Web consumer |
|---|---|---|---|
| POST | `/projects` | Create Project | — (a) superseded by POST /projects:initiate |
| PUT | `/projects/{project_id}/compounds/{compound}/cpf` | Put Cpf | — (a) CPF written via Inputs/evidence flows; compound page read-only |
| POST | `/projects/{project_id}/questions/{question_id}/campaign:prepare` | Prepare Campaign: Stage the CPF, generate + persist the MAP, and derive observed PK, returning the runner's  | lib/writes.ts |
| POST | `/projects/{project_id}/studies` | Upload Studies: Add observed studies to the project, replacing any with the same ``study_id`` and keeping  | — (a) superseded by delivery/client-data path |
| PUT | `/projects/{project_id}/system` | Put System: Relate the project's compounds as one model system (parent, enantiomers, metabolites): rol | app/projects/[projectId]/compounds/page.tsx, c/system/SystemPanel.tsx (+1) |

### evidence (16)

| Method | Path (after /api/v1) | Purpose | Web consumer |
|---|---|---|---|
| POST | `/projects/{project_id}/access-requests/{request_id}:fulfil` | Fulfil Request: A person supplies the paper the agent asked for; it is stored as a citable document. | c/inputs/ObservedDatasets.tsx |
| POST | `/projects/{project_id}/datasets` | Add Dataset: The manual path for observed data (typed from a table or a report) | c/inputs/StudiesTab.tsx |
| POST | `/projects/{project_id}/datasets/{dataset_id}:decide` | Decide On Dataset | c/inputs/ObservedDatasets.tsx |
| POST | `/projects/{project_id}/datasets/{dataset_id}:overlay` | Approve Dataset Overlay | c/inputs/ObservedDatasets.tsx |
| POST | `/projects/{project_id}/datasets/{dataset_id}:study` | Set Dataset Study: A study's facts: the multiple-dose regimen, the demographics or the explicit healthy adult | c/inputs/InputsTodo.tsx, c/inputs/StudiesTab.tsx (+1) |
| POST | `/projects/{project_id}/datasets:digitize` | Digitize Dataset: A figure digitized by a person: the server maps the picked pixels with the calibration (no | c/evidence/Digitizer.tsx |
| GET | `/projects/{project_id}/evidence` | Get Evidence | c/library/LibraryTable.tsx, c/delivery/writes.ts (+4) |
| POST | `/projects/{project_id}/evidence` | Add Evidence: The manual path: a person enters a value with its source | c/library/LibraryTable.tsx, c/delivery/writes.ts (+4) |
| POST | `/projects/{project_id}/evidence/{evidence_id}:choose` | Choose Evidence: Keep this value for its parameter: the other accepted values of the same target are reject | c/inputs/InputsTodo.tsx |
| POST | `/projects/{project_id}/evidence/{evidence_id}:correct` | Correct Evidence: Correct the parameter a value is for, or its conditions: a corrected copy replaces it (the | c/inputs/InputsTodo.tsx |
| POST | `/projects/{project_id}/evidence/{evidence_id}:decide` | Decide Evidence | c/inputs/InputRows.tsx, c/inputs/InputsTodo.tsx (+1) |
| POST | `/projects/{project_id}/evidence:published-model` | Take Published Model: A published OSP model of the project's drug as a source (redesign §5, in place of the Quic | c/inputs/InputsWorkspace.tsx |
| POST | `/projects/{project_id}/evidence:research` | Start Research: Run the structured sources then A2 (values) or, with ``?agent=A3``, the observed-data agen | c/inputs/InputsWorkspace.tsx, c/inputs/ObservedDatasets.tsx |
| GET | `/projects/{project_id}/literature-run` | Get Literature Run: Where the literature agent stands, for the Inputs page to show its progress while it searc | c/inputs/InputsWorkspace.tsx |
| GET | `/projects/{project_id}/value-reuse` | Get Value Reuse: The person's other projects of the same drug and what each found that this project does no | c/inputs/ValueReuse.tsx |
| POST | `/projects/{project_id}/value-reuse` | Post Value Reuse: Reuse here, with the person's consent (this call), the values another project of the same  | c/inputs/ValueReuse.tsx |

### brief (18)

| Method | Path (after /api/v1) | Purpose | Web consumer |
|---|---|---|---|
| GET | `/projects/{project_id}/agent-runs` | List Agent Runs: The project's agent runs, newest first, `limit` at a time; `before` (a run's id, the last  | lib/reads.ts |
| GET | `/projects/{project_id}/agent-runs/{run_id}` | Get Agent Run | lib/reads.ts |
| GET | `/projects/{project_id}/brief` | Get Brief | c/start/StartScreen.tsx, c/library/AddData.tsx (+10) |
| PUT | `/projects/{project_id}/brief` | Edit Brief: Change fields (no reason asked, D-27) | c/start/StartScreen.tsx, c/library/AddData.tsx (+10) |
| POST | `/projects/{project_id}/brief/items:remove` | Remove Brief Item | c/brief/BriefList.tsx |
| POST | `/projects/{project_id}/brief/questions/{question_id}` | Answer Question | c/start/StartScreen.tsx, c/brief/BriefList.tsx (+3) |
| POST | `/projects/{project_id}/brief:extract` | Extract Brief | c/start/StartScreen.tsx, c/dataroom/BriefQuestions.tsx |
| POST | `/projects/{project_id}/brief:from-dataroom` | Fill Brief From Dataroom: Start from the Data room (plan 2026-11-24 §7, phase 4, B4): the question, context of use,  | c/start/StartScreen.tsx |
| GET | `/projects/{project_id}/documents` | List Documents | c/kit/SourcePeek.tsx, c/start/StartScreen.tsx (+6) |
| POST | `/projects/{project_id}/documents` | Upload Documents: Store documents in the project's library | c/kit/SourcePeek.tsx, c/start/StartScreen.tsx (+6) |
| GET | `/projects/{project_id}/documents/{sha256}/figures` | Document Figures: The images placed in a PDF, page by page, where each sits (the digitizer crops the page to | c/evidence/Digitizer.tsx, c/delivery/writes.ts |
| GET | `/projects/{project_id}/documents/{sha256}/pages/{page}` | Document Page | c/kit/SourcePeek.tsx, c/delivery/writes.ts (+1) |
| GET | `/projects/{project_id}/documents/{sha256}/raw` | Document Raw: The stored file itself | c/delivery/ValueSource.tsx |
| POST | `/projects/{project_id}/documents/{sha256}:restore` | Restore Document: Put a withdrawn document back in use, with a reason. | c/library/LibraryTable.tsx |
| POST | `/projects/{project_id}/documents/{sha256}:tag` | Tag Document: Set or change a client file's tag (plan 2026-11-03 §3.1, option D: editable at any time) | c/library/LibraryTable.tsx, c/library/TagProposals.tsx (+1) |
| POST | `/projects/{project_id}/documents/{sha256}:withdraw` | Withdraw Document: Withdraw a document with a reason (the owner's answer 12): never erased, marked in the lib | c/library/LibraryTable.tsx |
| GET | `/projects/{project_id}/library` | Get Library: The project's document library (plan 2026-10-28, PR 1): every document with who added it a | c/library/AddData.tsx, c/library/LibraryTable.tsx |
| POST | `/projects:initiate` | Initiate Project: P0: create the project from the drug name, the technical proposal and the client's files ( | app/projects/start/page.tsx |

### project-pipeline (10)

| Method | Path (after /api/v1) | Purpose | Web consumer |
|---|---|---|---|
| GET | `/projects/{project_id}/artifacts` | List Artifacts | lib/pipeline.ts |
| GET | `/projects/{project_id}/artifacts/{kind}/{artifact_id}` | Get Artifact | — (b) single version with content + derived_from; History uses only /history |
| GET | `/projects/{project_id}/artifacts/{kind}/{artifact_id}/history` | Get History | lib/pipeline.ts |
| GET | `/projects/{project_id}/audit` | Get Audit: This project's audit events (newest first) and whether the tenant's chain verifies: its ar | lib/pipeline.ts |
| GET | `/projects/{project_id}/blinding` | Get Blinding | c/plan/PlanCanvas.tsx, lib/reads.ts (+1) |
| PUT | `/projects/{project_id}/blinding` | Set Blinding: The MIDD lead's choice for this project (D-15), with its reason, on the audit chain. | c/plan/PlanCanvas.tsx, lib/reads.ts (+1) |
| POST | `/projects/{project_id}/datasets/{dataset_id}:reveal` | Reveal Dataset: A blinded dataset's values for one check (digitization, acceptance), with the reason on th | c/inputs/ObservedDatasets.tsx |
| POST | `/projects/{project_id}/impact` | Preview Impact: What saving `content` as the next version of `kind/id` would change and make stale | — (b) "what becomes stale if saved" preview for artifacts; only delivery has its own impact |
| GET | `/projects/{project_id}/stale` | Get Stale: What was made from inputs that have since changed, with why | lib/pipeline.ts |
| GET | `/projects/{project_id}/steps` | Get Steps: Start, Inputs, Review & sign and Run, each done, waiting on the person, running or not sta | c/shell/SideNav.tsx, c/kit/StepBlocked.tsx (+7) |

### campaigns (1)

| Method | Path (after /api/v1) | Purpose | Web consumer |
|---|---|---|---|
| POST | `/projects/{project_id}/campaigns` | Start Campaign: Start a modeling campaign through the configured execution backend (local single-node, or  | lib/writes.ts |

### dataroom (19)

| Method | Path (after /api/v1) | Purpose | Web consumer |
|---|---|---|---|
| GET | `/projects/{project_id}/dataroom` | Get Dataroom: The whole Data room: files, the question, every section's values with their sources and st | c/dataroom/ModelRisk.tsx, c/dataroom/BriefQuestions.tsx (+2) |
| POST | `/projects/{project_id}/dataroom/decisions/{decision_id}` | Decide In Dataroom: Choose one of a decision's options, with the reason (a choice other than the suggestion ne | c/dataroom/acts.ts |
| POST | `/projects/{project_id}/dataroom/entered` | Enter Dataroom Value: A value entered by a person, recorded as Entered with the reason. | c/dataroom/acts.ts |
| POST | `/projects/{project_id}/dataroom/entered/withdraw` | Withdraw Dataroom Value: A value a person entered, taken back (audited as the person's, with the reason): the input | c/dataroom/acts.ts |
| GET | `/projects/{project_id}/dataroom/files/{sha256}` | Get Dataroom File: A delivered file as the source viewer opens it: its pages with their size in points, or it | c/dataroom/SourceDrawer.tsx |
| GET | `/projects/{project_id}/dataroom/files/{sha256}/pages/{page}.png` | Get Dataroom Page: One page of a delivered file drawn as it was read: the reading copy (a PDF turned upright, | c/dataroom/SourceDrawer.tsx |
| GET | `/projects/{project_id}/dataroom/files/{sha256}/parts/{part}` | Get Dataroom Part: One part of a delivered file (a sheet, a Word or text body, a page's lines), numbered as t | c/dataroom/SourceDrawer.tsx |
| POST | `/projects/{project_id}/dataroom/import-existing` | Import Existing Files: An existing project's client files, as the earlier Inputs page recorded them, added as the | — (b) migration of legacy Inputs files into the Data room; no button |
| GET | `/projects/{project_id}/dataroom/publication` | Get Dataroom Publication: What "Send to the model" would send now (evidence items and observed datasets), what block | c/dataroom/acts.ts |
| POST | `/projects/{project_id}/dataroom/publish` | Publish Dataroom: Send the room's confirmed inputs to the model: compound and release values as accepted evi | c/dataroom/work.tsx |
| PUT | `/projects/{project_id}/dataroom/question` | Put Dataroom Question: The question card as the modeler confirms or edits it (a confirmation is audited with its  | c/dataroom/acts.ts |
| PATCH | `/projects/{project_id}/dataroom/requests/{request_id}` | Edit Dataroom Request: A data request's wording to the client, or its status (open, not needed for this question, | c/dataroom/acts.ts |
| GET | `/projects/{project_id}/dataroom/run` | Get Dataroom Run | c/dataroom/acts.ts |
| POST | `/projects/{project_id}/dataroom/run` | Start Dataroom Run: Run the Data room in the background: the files read (OCR included), then the agents that h | c/dataroom/acts.ts |
| GET | `/projects/{project_id}/dataroom/run/estimate` | Estimate Dataroom Run: What the next run is expected to cost on the paid models its agents start on, from the fil | c/dataroom/acts.ts |
| POST | `/projects/{project_id}/dataroom/run:resume` | Resume Dataroom Run: Resume a paused run now, where it stopped (plan 2026-11-24 §4): the stages and files it fi | c/dataroom/acts.ts |
| POST | `/projects/{project_id}/dataroom/settle` | Settle In Dataroom: A click on a Needs you item as it was shown (P6, J-02): [Apply] writes the room's decision | c/dataroom/acts.ts |
| GET | `/projects/{project_id}/dataroom/uploads` | Get Dataroom Uploads | c/dataroom/acts.ts |
| POST | `/projects/{project_id}/dataroom/uploads` | Upload Dataroom Files: Store the client's delivery as it came: many files, a zip, or both (an archive is unpacked | c/dataroom/acts.ts |

### inputs (6)

| Method | Path (after /api/v1) | Purpose | Web consumer |
|---|---|---|---|
| POST | `/projects/{project_id}/formulations/{name}:particles` | Post Particle Inputs: A formulation held for particle dissolution gets its particle radius and unstirred-layer t | c/inputs/ReleaseModels.tsx |
| POST | `/projects/{project_id}/formulations/{name}:release-model` | Answer Release Model: A formulation's release model, chosen here (the owner's D1; plan 2026-11-26 §8): "weibull" | c/inputs/ReleaseModels.tsx |
| GET | `/projects/{project_id}/inputs` | Get Inputs | c/start/StartScreen.tsx, c/library/LibraryTable.tsx (+11) |
| PUT | `/projects/{project_id}/inputs/choices` | Put Choice: A structure choice with its reason; the inputs are re-assembled with it. | c/inputs/InputRows.tsx, c/inputs/StudiesTab.tsx (+2) |
| POST | `/projects/{project_id}/inputs:assemble` | Assemble Inputs | c/inputs/InputsWorkspace.tsx |
| POST | `/projects/{project_id}/inputs:propose-identity` | Propose Identity: Propose the molecular weight from the brief's PubChem record (accepted like any other evid | c/inputs/InputsTodo.tsx |

### members (3)

| Method | Path (after /api/v1) | Purpose | Web consumer |
|---|---|---|---|
| GET | `/projects/{project_id}/members` | List Members | c/members/MembersPanel.tsx, lib/reads.ts |
| POST | `/projects/{project_id}/members` | Add Member | c/members/MembersPanel.tsx, lib/reads.ts |
| POST | `/projects/{project_id}/members:remove` | Remove Member | c/members/MembersPanel.tsx |

### plan (19)

| Method | Path (after /api/v1) | Purpose | Web consumer |
|---|---|---|---|
| GET | `/projects/{project_id}/plan` | Get Plan | c/plan/PlanCanvas.tsx, c/system/SystemPanel.tsx (+1) |
| PUT | `/projects/{project_id}/plan/fits/{parameter}` | Put Fit | lib/plan.ts |
| POST | `/projects/{project_id}/plan/fits/{parameter}:hold` | Hold Fit: An MS-01 candidate kept fixed: the diagnosis does not fit it within MS-01's default (D-37) | lib/plan.ts |
| POST | `/projects/{project_id}/plan/fits/{parameter}:release` | Release Fit: A held candidate back to MS-01's default: the diagnosis may fit it again (D-37). | lib/plan.ts |
| POST | `/projects/{project_id}/plan/fits/{parameter}:remove` | Remove Fit: The person's fit taken back: the parameter is fixed again, or an MS-01 candidate within MS | lib/plan.ts |
| PUT | `/projects/{project_id}/plan/groups/{name}` | Put Group: Estimated parameters fitted as one, through one factor (PI-4 B2): each at f x its start va | lib/plan.ts |
| POST | `/projects/{project_id}/plan/groups/{name}:remove` | Remove Group: A group taken back: its members are fitted each on its own again. | lib/plan.ts |
| PUT | `/projects/{project_id}/plan/layout` | Put Layout | lib/plan.ts |
| PUT | `/projects/{project_id}/plan/placements/{study_id}` | Put Placement: A study dropped on a D3 node: placed by a person (userLocked), with the reason | lib/plan.ts |
| POST | `/projects/{project_id}/plan/placements/{study_id}:unlock` | Unlock Placement: A study a person placed, given back to the MS-01 default ("Back to the MS-01 default" on R | lib/plan.ts |
| POST | `/projects/{project_id}/plan/proposals/{proposal_id}:decide` | Decide | lib/plan.ts |
| GET | `/projects/{project_id}/plan/review` | Get Review: Step 3 · Review & sign (redesign §3.3): every model input with its source, quote, grade, f | c/plan/PlanCanvas.tsx, lib/plan.ts |
| PUT | `/projects/{project_id}/plan/structure` | Put Structure: A structure choice; the default split depends on some of them, so non-locked placements fo | lib/plan.ts |
| POST | `/projects/{project_id}/plan/violations/{violation_id}:acknowledge` | Acknowledge Violation | lib/plan.ts |
| POST | `/projects/{project_id}/plan:draft` | Start Draft | lib/plan.ts |
| POST | `/projects/{project_id}/plan:read-kidneys` | Start Kidney Read: Read the simulated individuals' GFR and renal plasma flow from PK-Sim, for the GFR fractio | lib/plan.ts |
| POST | `/projects/{project_id}/plan:rebase` | Rebase Plan: New inputs (P4 changed) or a brief edit: the default is recomputed and the structure read  | lib/plan.ts |
| POST | `/projects/{project_id}/plan:sign` | Sign Plan: Approve and sign: the MAP generated from the plan, signed (Part 11, step-up), and the camp | lib/plan.ts |
| GET | `/projects/{project_id}/plan:view` | Read Plan: Read-only view for viewers (the plan must exist). | c/plan/PlanCanvas.tsx |

### requirements (3)

| Method | Path (after /api/v1) | Purpose | Web consumer |
|---|---|---|---|
| GET | `/projects/{project_id}/requirements` | Get Requirements | c/dataroom/DataNeeds.tsx |
| PUT | `/projects/{project_id}/requirements/{req_id}` | Override Requirement: A person's decision on one item (who provides it, for what, cross-check it) — kept across  | — (b) per-item decision (provider, cross-check) - Data plan is read-only |
| POST | `/projects/{project_id}/requirements:derive` | Derive Requirements | — (a) re-derived on brief save server-side |

### signatures (2)

| Method | Path (after /api/v1) | Purpose | Web consumer |
|---|---|---|---|
| GET | `/projects/{project_id}/signatures` | Get Signatures: The signatures given on this project's records (R-N09), newest first: every `signature.cre | lib/reads.ts, lib/writes.ts |
| POST | `/projects/{project_id}/signatures` | Create Signature | lib/reads.ts, lib/writes.ts |

### slots (3)

| Method | Path (after /api/v1) | Purpose | Web consumer |
|---|---|---|---|
| GET | `/projects/{project_id}/slots` | Get Slots: Every PK-Sim input slot by building block, how the project's CPF fills it, and its review  | c/dataroom/SlotMap.tsx |
| POST | `/projects/{project_id}/slots/{slot_id}/choose` | Choose Slot Value: A person's [Accept] or pick for a slot: recorded as their room decision and written to the | c/dataroom/SlotMap.tsx |
| POST | `/projects/{project_id}/slots:verify` | Verify Slots: Check the slot agents' candidates against public sources (T15, T38) in the background; the | c/dataroom/SlotMap.tsx |

### projects (2)

| Method | Path (after /api/v1) | Purpose | Web consumer |
|---|---|---|---|
| POST | `/projects/{project_id}:archive` | Archive Project | c/projects/ProjectsTable.tsx, c/project/ArchiveControl.tsx |
| POST | `/projects/{project_id}:restore` | Restore Project | c/projects/ProjectsTable.tsx, c/project/ArchiveControl.tsx |

### results (1)

| Method | Path (after /api/v1) | Purpose | Web consumer |
|---|---|---|---|
| GET | `/runs/{run_id}/results` | Get Run Results | — (a)/(b) raw run outputs; campaign page says Runs tab waits for R-N08 |

Total 197 operations; 17 without a frontend consumer.
