# Continuation Package

**Purpose:** the entry point for anyone — engineer or AI model — resuming work on Modeler One. Read in this order:
`CLAUDE.md` (working rules) → this file (where things stand) → `CHANGELOG.md` (what changed, why, when) → the active
plan in `docs/plans/`. **Last brought up to date: 2026-11-27 (§4.0f: the Data room regrouped by purpose and scored value by value, phases 0–3 and 5 of `docs/plans/2026-11-26-data-room-groups-and-corpus-benchmark.md`; §4.0e and earlier were current on 2026-11-25).** If HEAD is far ahead of
that commit and §4 was not updated with it, §4 is stale — fix it before trusting it.
**§4 does not yet cover** (as of 2026-12-16): the reproducible-reading rebuild **T73–T95**, the three-screen
rebuild **T92** (merged and deployed), the fitting strategist **FS-00 … FS-28** (design approved 2026-12-11), and
**T66**'s reality check. The status tables in §4.1–§4.3 were not refreshed with them either.

## 30-second system state

> **TEMPORARY setting on adt-server, to undo (the owner, 2026-11-27): the authenticator is OFF for everyone except
> `modeler-admin`.** Others sign in and sign (Part 11 step-up) with their password alone; administrators still give the
> code. The owner asked for it "for now only, after I test the full product end to end myself and then I'll come back
> to this and enable. Remember this." When the owner says the end-to-end test is done, remind them and turn it back on:
> `ssh -t adt-server 'bash ~/Modeler_One_AI/deploy/server/keycloak.sh authenticator on'` (the People page shows the
> same command while it is off). Details: CHANGELOG 2026-11-27, `deploy/keycloak/README.md`.

Modeler One automates PBPK model development on the open-source OSP engine (ospsuite R 12.4.x, PK-Sim 12.3, .NET 8,
run as an isolated subprocess through `services/engine-worker/r/run_job.R`) and is meant to produce
regulator-reproducible packages under ICH M15 and 21 CFR Part 11. The scientific procedure is MS-01
(`docs/PBPK_MODELING_WORKFLOW.md`): stages **S0 readiness → S1 IV → S2 oral fasted → S3 formulation/fed → SJ joint
refinement → S4 internal validation → S5 external validation (with feedback cycles) → S6 prediction → S7 report &
package** (MS-01 v1.4.1; SJ, the feedback cycles, the metabolite stage SM, the GFR-fraction ceiling and the
|PE| < 10 % rule on every comparison are UNVERIFIED pending SME sign-off). Every
UNVERIFIED item the SME must sign is listed in `docs/SME_SIGNOFF.md` (T-30).

**What it is today:** a git repository (`main`), uv workspace, **3,510 test functions in 348 files; `make test`
prints 5,217 passed, 12 failed, 69 skipped in 5 min 46 s (the count differs because parametrised tests expand).
The 12 are a local-environment baseline, not regressions: they fail identically on a clean HEAD and every one is a
`FileNotFoundError` on a file the test's temporary repo does not copy (`golden/catalog.json`, `iq.json`) or the
validation zip — `api_log`, `keycloak_connect`, `keycloak_theme_sync`, `qualify_deploy`, `validation_projects`.
`make lint` (ruff) clean** (counted on 2026-12-16 at `6df04ff5`, macOS; CI is the authority for a green run). It runs as a *single-node* tool: the web app (Next.js, :3000) proxies `/api/*` to the FastAPI service (:8000);
campaigns execute in-process (`LocalExecutor`, `MODELER_EXECUTION_BACKEND=local`) with file-backed stores; simulations
run on **real PK-Sim on the Linux server**. The distributed path (Temporal, Postgres with RLS, Keycloak, MinIO) is
built and tested in code but not deployed.

**A user can:** create a project (wizard) → enter the compound's parameters (CPF) → load studies (CSV intake) →
generate and sign the analysis plan (MAP) → run a campaign → watch it live → decide escalations in the review inbox
(signed).

**The honest limit:** every stage S0 → S7 now runs on real PK-Sim, but only on known-truth (synthetic) data so
far — see the coverage table in §4.1. Real clinical data is the open item: the Phase 4 reference importer turns the
published OSP Dapagliflozin model into a CPF and 40 real clinical studies (`pbpk_domain.reference`), and every stage
builds from it; running that campaign on the server's PK-Sim is next. Active plan:
`docs/plans/2026-09-24-s0-s7-real-pbpk.md`.

**Active plans (2026-10-05):** `docs/plans/2026-09-25-project-startup-pipeline.md` is **approved** (owner, v0.2,
decision record in its §21). Built and verified in software (stub engine, scripted executor, API tests, 12 Playwright
flows): Lane A P0–P5 (T-40 → T-50: proposal intake and brief, requirements and data plan, literature evidence with the
real-data rule, client data intake and reconciliation, dissolution, PK-Sim input pages / CPF v1, the P5 plan canvas
with its signed MAP) and Lane B T-51 → T-55 (model sets, memoized runs, no-regression gate, SJ, change ledger and
influence map, external-validation feedback cycles). **Next: T-56** — the kit is built (`deploy/proof/README.md`);
run it on the server's PK-Sim — every engine-dependent acceptance (Weibull equation, P4 dry run, ValueOrigin.Method, T-52 → T-55
PK-Sim acceptances, run_pi.R per-study weights) is listed in the coverage table. The S0–S7 plan's Phase 4 continues
alongside it (`2026-09-24-remaining-to-goal.md`).

**Engine:** runs only on Linux — on macOS snapshot execution is unsupported and `loadProjectFromSnapshot` segfaults.
Server `ssh adt-server` (LAN 192.168.1.10, user `adt-ayush`, no sudo, repo rsynced to `~/Modeler_One_AI`, engine in
`~/modeler-engine`, data in `~/modeler-data`). It drops off the LAN, has no Tailscale yet, and its root disk is 95%
full. Docker Desktop is installed on the Mac (daemon off by default) and is the planned fallback engine host.

## 1. Decisions finalized in this session

| ID | Decision |
|---|---|
| D1 | Engine: ospsuite 12.4.4 / PK-Sim 12.3.173 / .NET 8 on Linux x86-64 is the go-live engine, conditional on the Linux golden tests (T-01). ospsuite 13 only after formal release + qualification. Windows CLI path is fallback only |
| D2 | Engine image: `rocker/r-ver:4.6.1` + OSP r-universe Linux binaries (`bin/linux/noble-x86_64/4.6`) + .NET 8; pinned by digest; golden tests inside the image gate every push |
| D3 | The Compound Parameter Framework (CPF, MS-01 §2) is the system of record for all models; the builder regenerates every simulation from it; overrides only via parameter transfer with PI provenance |
| D4 | The modeling loop is MS-01: S0 readiness → S1 IV → S2 oral fasted → S3 formulation/fed → S4 internal validation → S5 external validation (fasted and fed separately) → S6 prediction/application → S7 report. Data split by the deterministic algorithm in MS-01 §3, frozen in the MAP |
| D5 | Human touchpoints are exactly: MAP signature, data exclusions, escalations, MAP deviations, final CPF acceptance, evaluation/MAR/M15 signatures. Everything else runs unattended |
| D6 | Acceptance criteria are tiered by M15 model risk (high 1.25-fold all; medium 1.5-fold/Guest ≥ 80 %; low 2-fold ≥ 80 %), internal and external judged separately; stored as versioned ruleset awaiting SME sign-off; UNVERIFIED rulesets usable only in `exploratory` projects |
| D7 | Diagnostics are a deterministic ruleset (MS-01 §5); the strategist agent may only choose among permitted actions |
| D8 | Time budget: campaign budget → stage budgets → `plan_multistart` with measured seconds/simulation; deadline guaranteed; starts cancelled at the deadline; escalation with best-so-far |
| D9 | Runtime: k3s on the 3 servers (Compose-first allowed for P0/P1 if the team lacks Kubernetes experience); all state on a `/data` disk per node; CloudNativePG, MinIO (single node → distributed in P2), Temporal self-hosted, Keycloak, kube-prometheus-stack, Loki, Tempo, Argo CD, KEDA |
| D10 | Auth: Keycloak OIDC; realm roles + project membership; signatures require step-up (`acr=loa2`, `auth_time` ≤ 300 s); tenant from token claim |
| D11 | Engine plane has no credentials: presigned MinIO URLs per job; no egress; cancellation honoured via heartbeat polling |
| D12 | Agents: Claude Opus via Anthropic API now (Bedrock/Vertex/self-hosted endpoint supported by config); MCP servers self-hosted, allowlisted, every result stored as a citable record; REST fallbacks per source |
| D13 | FDA-reviewable package: bundle with manifest, all inputs/outputs/specs, `rerun_all.R`; export blocked unless the reproducibility gate passes |
| D14 | Data model as in ENGINEERING_PLAN §5; append-only compliance tables; Alembic with hand-written SQL |
| D15 | API contracts as in ENGINEERING_PLAN §7 (envelope, idempotency keys, SSE, error codes) |
| D16 | Testing gates as in ENGINEERING_PLAN §13; validation evidence from CI artifacts |

## 2. Remaining tasks (ordered; dependencies in §3)

Model routing: **SONNET** for well-specified mechanical work; **OPUS** for design-heavy or engine-discovery work.
Each task lists what to build, inputs/outputs, constraints, acceptance criteria, and where it fits.

### T-01 — Verify the engine on Linux · SONNET · P0
- **Build:** run `services/engine-worker/scripts/ubuntu_engine_check.sh /data/modeler-engine` on one server (needs the results back), and run the golden scripts inside the Docker image `modeler-engine:ospsuite-12.4.4-dev` (`Rscript /engine/golden/golden_roundtrip.R /engine/golden/example_snapshot.json /tmp/g`, `pi_smoke.R`, `benchmark.R`).
- **Outputs:** `benchmark.json`, `golden_report.json`, `pi_result.json`; record seconds/simulation and PI seconds/evaluation in `docs/WORKFLOW_AND_AUTOMATION.md §6` and in an `engine_images` row (once T-05 exists; until then in `deploy/engine-images.yaml`).
- **Acceptance:** `run_from_snapshot`, `snapshot_to_project`, `project_to_snapshot`, `roundtrip_content` and PK steps all OK on Linux; PI smoke converged. If `run_from_snapshot` fails on Linux: file the OSP issue with the log and switch D1 to Track B for that step.

### T-02 — Engine catalog harvest · OPUS · P0
- **Build:** `services/engine-worker/r/harvest_catalog.R` that, inside the image, exports to JSON: available compound process types and their parameter names/units (metabolizing enzyme first-order and Michaelis-Menten, transporters, specific binding, total hepatic clearance, GFR, tubular secretion, biliary), formulation types with parameters, calculation-method names (partition, permeability), species and populations, meal/event templates, PK parameter names from `allPKParameterNames()`, dimensions/units, and the exact simulation-level naming of process selections (from a set of reference snapshots converted via `loadProjectFromSnapshot` and re-exported). Use OSP library snapshots (Dapagliflozin, Midazolam, Itraconazole, Rifampicin) as fixtures to discover naming.
- **Outputs:** `catalog.json` per image (stored with the image, `engine_images.catalog`), plus golden fixtures under `services/engine-worker/golden/fixtures/`.
- **Constraints:** never hand-invent names; every entry must come from an engine export. Unknown → omitted and listed under `unresolved`.
- **Acceptance:** builder catalogs (T-03/T-10) load from this JSON; a snapshot built for each process type loads in the engine (dry run) without error.

### T-03 — CPF schema, engine binding, builder regeneration · OPUS · P1
- **Build:** `pbpk_domain/cpf/` with pydantic models for MS-01 §2.1/2.2 (parameter records, status, fit policy, plausibility, provenance), JSON Schema export, completeness check (S0 gate), `bind(cpf, catalog) -> BuildPlan`, and `SnapshotBuilder.from_cpf(cpf, system, scenarios)` that generates compound alternatives/processes, individuals/populations, protocols, formulations, events and simulations from the CPF and a scenario list. Parameter transfer updates the CPF (new version) and regenerates, instead of writing simulation overrides, except for the PK-Sim-native override written by `apply_identified_values` for traceability.
- **Inputs:** CPF document, catalog (T-02), scenario list (from studies). **Outputs:** snapshot + `BuildReport` (bindings used, unresolved parameters).
- **Constraints:** deterministic; units must be storage units; `NO_ENGINE_BINDING` error when a parameter has no binding for the image.
- **Acceptance:** the example compound and a CPF reconstructed from the Dapagliflozin snapshot both regenerate snapshots that load in the engine; property test: build → parse → build is stable.

### T-04 — Study classification and split · SONNET · P1
- **Build:** `pbpk_domain/campaign/split.py`: classify studies (MS-01 §3.2), information score, split algorithm (§3.3) returning assignments plus the generated rationale sentences; fed-data decision from the question of interest.
- **Acceptance:** unit tests for every rule in §3.3 incl. single-study classes, forced external categories, fed decision; output is stable for equal inputs.

### T-05 — Persistence layer · SONNET · P1
- **Build:** SQLAlchemy 2.0 async models and repositories for every table in ENGINEERING_PLAN §5; Alembic migrations (hand-written SQL, starting from `0001_core.sql`); `bind_tenant` on every session; audit event in the same transaction for every write; unique constraints and partitions as specified.
- **Acceptance:** RLS isolation test with two tenants; append-only triggers tested; migrations up/down clean on Postgres 16.

### T-06 — Authentication and authorization · SONNET · P1
- **Build:** Keycloak realm export (`deploy/keycloak/realm-modeler.json`) with roles, `signing` step-up flow (password + TOTP → `acr=loa2`); FastAPI dependency validating JWT (JWKS cache), tenant claim, realm roles, project membership; `POST /signatures` enforcing `acr` and `auth_time`; web app login (Authorization Code + PKCE).
- **Acceptance:** contract tests: no token 401; wrong project 403; signature without loa2 → 403 `STEP_UP_REQUIRED`; signature with stale `auth_time` → 403.

### T-07 — Object store and presigned I/O · SONNET · P1
- **Build:** `S3ObjectStore` (MinIO, boto3) implementing the `ObjectStore` protocol; orchestrator activity `prepare_engine_job` issues presigned GET/PUT URLs (2 h) per input/output prefix; engine runner downloads/uploads via HTTP with hash checks; bucket policies with Object Lock compliance mode and per-tenant prefixes.
- **Acceptance:** engine worker test against a MinIO container: tampered object → `InputIntegrityError`; expired URL → retry path; no credentials in the engine pod env.

### T-08 — Results ingestion · SONNET · P1
- **Build:** activity `ingest_results`: read engine CSV outputs, write Parquet (columns: time, path, value, unit, individual_id) under `runs/{run_id}/results/`, write `run_results` and `pk_parameter_values` rows (from `pk_analyses.csv`), attach manifest and warnings to the `runs` row, audit event; DuckDB query helper for `GET /runs/{id}/results`.
- **Acceptance:** ingestion of the golden run reproduces the PK table; idempotent on re-run.

### T-09 — Engine tasks: population, sensitivity, pk_analysis; cancellation · OPUS · P1
- **Build:** in `run_job.R`: `population` (createPopulation from demographic spec or load CSV, run, export results + PK), `sensitivity` (`runSensitivityAnalysis` on listed paths with variation range), `pk_analysis` (existing, plus user-defined PK parameters), `batch` (SimulationBatch over parameter sets for the evaluation of many scenarios); in `runner.py`: `activity.is_cancelled()` polling, process-group kill, `CANCELLED` manifest, partial outputs under `cancelled/`.
- **Acceptance:** golden tests per task; cancellation test kills a sleeping fake engine within 25 s and uploads a `CANCELLED` manifest.

### T-10 — Builder coverage from the catalog · OPUS · P1
- **Build:** extend `pbpk_domain/snapshot/builder.py` with Michaelis-Menten metabolism, transporters, total hepatic/biliary/tubular-secretion clearances, inhibition/inactivation/induction processes, solubility tables, particle dissolution and table formulations, advanced protocols (multiple dose schemas), meal events, populations, expression profiles for transporters; all names from T-02 fixtures.
- **Acceptance:** each new structure round-trips through the engine (dry run + run) in the golden suite; the Dapagliflozin snapshot can be rebuilt from its CPF with identical simulation outputs within 1e-6.

### T-11 — Observed data coverage · SONNET · P1
- **Build:** extend `modeler_intake/pksim.py` for urine/feces fractions (`Fraction` dimension), molar units (needs MW), geometric statistics, individual series, and the LLOQ encoding verified by an engine golden test (`DataSet$LLOQ` round trip through a snapshot).
- **Acceptance:** golden test loads the converted observed data in PK-Sim and PI uses it with LLOQ handling.

### T-12 — Engine image CI and registration · SONNET · P0/P1
- **Build:** GitHub Actions job: build amd64 image, run golden scripts and benchmark inside, Syft SBOM, cosign sign, push to GHCR by digest, register `engine_images` (status `BUILT`) with catalog and benchmark; `deploy/vendor/` monthly refresh of R binaries.
- **Acceptance:** a PR that breaks a golden test cannot publish an image; digest and benchmark appear in the registry row.

### T-13 — Campaign workflows · OPUS · P1/P2
- **Build:** `ModelingCampaignWorkflow`, `StageLoopWorkflow`, activities (`plan_campaign` from MAP, `build_round_snapshot`, `run_round`, `evaluate_round`, `diagnose_round`, `choose_action`, `record_round`, `resume_campaign`), signals (`map_signed`, `escalation_decided`, `deviation_recorded`, `accept_final_cpf`), continue-as-new per stage, stage budgets and deadlines, MS-01 stage rules S0–S5 (S6/S7 in T-31/T-24).
- **Acceptance:** Temporal test-server tests for the state machine, deadline cancellation, escalation pause/resume, resume from rows after worker restart; integration run of S0→S2 on the example compound within its budget.

### T-14 — Diagnostics ruleset and evaluator · OPUS · P2
- **Build:** `rulesets/diag_rules.yaml` (MS-01 §5 with thresholds, status UNVERIFIED) and `pbpk_domain/diagnostics.py` computing evidence (t½ ratio, early-phase error, tmax/Cmax pattern, dose-normalized AUC trend, secondary peaks, accumulation ratio, bound proximity, correlations, start agreement) and returning permitted actions per stage.
- **Acceptance:** 20 golden cases (synthetic profiles with known causes) map to the expected first action.

### T-15 — Strategist agent · SONNET · P2
- **Build:** `modeler_agents/strategist.py`: structured-output call with `output_format` = `{action_id ∈ permitted, rationale, parameters_to_fit[], bounds_override?}`; validation against the permitted set; fallback to the first permitted action; persisted in `agent_runs/steps`.
- **Acceptance:** disallowed choices are rejected; eval set of 20 diagnostics cases agrees with the ruleset's first action ≥ 80 %.

### T-16 — MAP generator · SONNET · P1
- **Build:** `pbpk_domain/campaign/map.py` producing the MAP document (MS-01 §9) from CPF, studies, split, question, tier, engine image and budget; `POST /questions/{id}/map:generate`; docx/PDF rendering via the report renderer (T-24) later, JSON first.
- **Acceptance:** generated MAP contains every field in MS-01 §9; changes after signing create a new version and invalidate campaigns.

### T-17 — Escalations, deviations, decisions API · SONNET · P2
- **Build:** endpoints from ENGINEERING_PLAN §7 for escalations/deviations; decision options served from MS-01; signals to workflows; review-inbox feed.
- **Acceptance:** an escalated campaign resumes only through a decision with the required signature role.

### T-18 — Evaluation activity and plots · OPUS · P1/P2
- **Build:** `evaluate_round`/`evaluate_stage`: PK parameters from runs vs observed NCA (deterministic NCA on observed data: linear-up/log-down AUC, Cmax, tmax, t½ by terminal regression with ≥ 3 points), `acceptance.evaluate`, GMFE, GOF datasets, VPC bands from population runs, Plotly JSON + static SVG/PNG.
- **Acceptance:** NCA validated against known datasets (e.g. OSP Aciclovir profiles) within 1 %; plots render in the web app.

### T-19 — Figure digitizer · OPUS · P3
- **Build:** tool that takes a PDF page image, user-set axis calibration (two points per axis, linear/log), and extracts marker coordinates → observations draft with overlay image for verification.
- **Acceptance:** synthetic figure round trip within 2 % of axis range.

### T-20 — Agent persistence, budgets, provider fallback · SONNET · P2
- **Build:** `agent_runs/agent_steps/proposals` writes through the API; token/cost budgets per agent; provider selection per tenant; `LLM_UNAVAILABLE` handling; retry queue.
- **Acceptance:** every agent step visible in the audit viewer; budget stop produces `INCOMPLETE`.

### T-21 — Agent evaluation sets · OPUS · P2/P3
- **Build:** golden sets (30 messy sheets, 50 parameter extractions, 20 diagnostics cases) and a runner comparing outputs; weekly live run.
- **Acceptance:** citation precision ≥ 0.95; report published per prompt/model version.

### T-22 — MCP servers deployment and REST fallbacks · SONNET · P2
- **Build:** Helm subcharts for BioMCP (`serve-http`), ChEMBL and PubChem servers (pinned images), NetworkPolicies allowing only their upstreams; `modeler_agents/sources/` REST fallback clients (Europe PMC, ChEMBL, PubChem PUG) producing `retrieved_records`; circuit breaker per source.
- **Acceptance:** with BioMCP down, a research run completes using fallbacks and the coverage report marks the source unavailable.

### T-23 — Reproducibility gate and bundle · OPUS · P2
- **Build:** `BundleWorkflow`: assemble the package (ENGINEERING_PLAN §4.6), generate `rerun_all.R`, run it in a fresh engine pod, compare hashes and PK tables (1e-6), write `bundles` row and manifest; export as ZIP with PDF/A reports.
- **Acceptance:** a bundle of the example campaign re-runs identically; a tampered file fails the gate with a diff.

### T-24 — MAR generation and report rendering · SONNET · P3
- **Build:** MAR skeleton (M15 Appendix 2) filled from campaign artifacts; numbers as references resolved at render time; Pandoc → DOCX and PDF/A-2b with signature manifestation blocks; M15 table rendering.
- **Acceptance:** rendered MAR contains every table/figure referenced; no number in the text that is not in evidence.

### T-25 — CI pipeline and validation evidence · SONNET · P1
- **Build:** GitHub Actions per ENGINEERING_PLAN §9.5; pytest `req` marker plugin producing the trace matrix; Trivy, secret scan; release artifacts.
- **Acceptance:** green pipeline on the main branch; trace matrix lists every feature ID with test IDs.

### T-26 / T-27 / T-28 — Web app · SONNET · P1–P3
- **Build:** T-26 auth, projects, compound/CPF screen with provenance chips and completeness; T-27 intake (grid + mapping side by side, questions, confirm) and review inbox (proposals, escalations, signatures with step-up); T-28 campaign monitor (stage timeline, round table, GOF/VPC plots via Plotly, budget bar), evaluation and M15/MAP/MAR editors, audit viewer.
- **Acceptance:** Playwright flows for the seven user flows in ENGINEERING_PLAN §3.

### T-29 — Helm umbrella, k3s runbook, observability · SONNET · P3
- **Build:** `deploy/` Helm umbrella (api, orchestrator, agents, engine pools with KEDA, web, MCP servers) + values per environment; runbook for the 3-node k3s install with `/data`; kube-prometheus-stack, Loki, Tempo, alert rules from ENGINEERING_PLAN §11; Argo CD app-of-apps; SOPS.
- **Acceptance:** staging namespace deploys from a tag; all alerts fire in a fault-injection test (disk fill, engine failure, Keycloak down).

### T-30 — SME sign-off packets · HUMAN (PBPK lead, clinical pharmacology, QA)
- Review `pbpk_acceptance_criteria.yaml`, `ddi_static_screening.yaml`, MS-01 [SME] defaults, `diag_rules.yaml`; sign; set `status: SME_APPROVED` with version bump and signature record.

### T-31 — Application templates · OPUS · P3
- **Build:** DDI (victim/perpetrator with OSP library models pinned by tag), pediatrics (age bins, ontogeny), special populations, VBE (uses `bioequivalence.py`), FIH translation; each as YAML template + workflow steps + gate + M15 row generator.
- **Acceptance:** OSP DDI qualification subset reproduced within reported GMFE; pediatric template reproduces a published OSP pediatric evaluation.

### T-32 — Validation pack generator · SONNET · P4
- **Build:** URS/FS from feature specs, trace matrix, OQ evidence from CI, IQ from Helm/k3s state, PQ from staging campaign runs; DOCX/PDF output.

## 3. Dependency order

```
T-01 ─┬─► T-02 ─► T-03 ─┬─► T-10 ─► T-13 ─► T-14 ─► T-15 ─► T-17
      │                 ├─► T-04 ─► T-16 ─┘        │
      │                 └─► T-11                   └─► T-23 ─► T-24 ─► T-31
      └─► T-12
T-05 ─┬─► T-06 ─► T-26 ─► T-27 ─► T-28
      ├─► T-07 ─► T-08 ─► T-18 ─► (T-13)
      ├─► T-09 ─► (T-13)
      └─► T-20 ─► T-21, T-22
T-25 (parallel from week 2) · T-29 (P3) · T-30 (human, parallel) · T-19 (P3) · T-32 (P4)
```
Critical path to the first unattended S0→S2 campaign (P1 milestone): T-01 → T-02 → T-03 → T-04/T-10 → T-13, with
T-05 → T-07 → T-08 → T-18 and T-09 in parallel.

## 4. Where things stand (2026-12-04)

### 4.0i 2026-11-28: the validation set (five client deliveries with expected results) and what it found
The owner asked for five realistic client projects to validate the tool end to end, each with expected results. They
are in `validation/` (start at `validation/GUIDE.md`):
1. metformin HCl, a site-change VBE (FDA);
2. dapagliflozin, food effect (EMA);
3. midazolam IV and syrup with itraconazole, a CDISC SDTM delivery (FDA);
4. voriconazole, CYP2C19 genotypes and a multiple-dose study (PMDA);
5. digoxin, renal impairment (Health Canada).

Each project has its client folder, the zip to upload, `expected/EXPECTED_RESULTS.md`, `expected.json` for
`validation/check_project.py` and a value key for `value_score`. The build is seeded and deterministic.

Since 2026-11-29 the room sends IV arms (with their infusion time) and oral solutions, each arm with its own dose
and co-medication (G1 fixed). Projects 1, 2 and 3 reach the model from the Data room. Project 4 is held for its
genotype groups and project 5 for its renal study: the room keeps no such groups (R8), and one held study holds the
whole send (G3).

Project 1 ran through every Data room agent on the free models:
- scorer: 1,029 of 1,032 values found, 0 wrong values;
- checker: 23 PASS, 6 DIFF, 8 MISSING.

`validation/FINDINGS.md` lists what building and running the set found. F1 to F3 (wrong fu, meal times, weights) and G1,
R4 are fixed (2026-11-29).

Open:
- G3: send what can go and hold the rest, with the person's acknowledgement;
- R8: groups by genotype and renal function (needs an SME decision on which group, if any, trains);
- G2: multiple dose;
- R1: actual times on their own sheet.

Next: run each project on the server per the guide and record it in `validation/RUNS.md`.

### 4.0h 2026-11-27: one way in (the upload feeds the Data room; step 1 in review)
The owner asked why the agents do not start when the client's files are uploaded. Found: "Start from proposal" fed the
earlier reader (no OCR, no `.dat`, a tag per file), and the Data room, where OCR and agents A6–A10 work, never received
those files. Approved (D1–D4, and the owner's rules: the agent proposes test or reference, fasted or fed first; every
choice a click, reasons from a list): `docs/plans/2026-11-27-one-way-in.md`, five steps, each a PR the owner reviews.
**Step 1** (one way in: the start page's client files go to the Data room untagged, its run starts, the page lands
there) is in its PR. Before it: #200 (Keycloak's stylesheet named by its content, merged) and #201 (ZIP names and `.dat`
text exports on the earlier reader, merged).

### 4.0g 2026-11-27: the "Graphite" restyle (R1–R4 merged; R5, the sign-in pages, in review)
The owner chose a new look for the console from design catalogues (a Design Studio artifact) and approved its prototype
and six choices (`design-review/DECISIONS.md` D-I4): Graphite colours (near-black ink for actions, one blue for charts,
source links and focus), Plus Jakarta Sans at 15 px with JetBrains Mono for identifiers, 14 px rounded panels with soft
shadows, a left sidebar in place of the top bar, the app's own icons at a 1.5 stroke. Plan:
`docs/plans/2026-11-27-console-graphite-restyle.md`, four PRs, each reviewed: **R1** colours, font, corners, shadows
(#189, merged as `ca7903a`); **R2** the sidebar layout (#190, merged as `3b9cbc9`); **R3** icons at 1.5, tabs, tables,
side panel, dialogs, source links in blue (#191, merged as `599989d`); **R4** a contrast check on every page in CI, the
last faint text fixed, the admin pages audited, a sign-off gallery (private artifact), the deploy plan (#193, merged as
`032a139`); **R5** the sign-in pages in the owner's split design, from the gallery's marks (DECISIONS D-I5; verified on a
local Keycloak 26.7.5 with the realm imported; a PR, **waits for the owner's review**). Then: the owner's acceptance by
use (deploy plan §6, A1–A13) and the deploy on their go-ahead. Later: a per-person Compact view. The deploy still
waits for the owner's acceptance and go-ahead.

### 4.0f 2026-11-25 → 26: the corpus audit, the Data room regrouped by purpose, the room scored value by value
**The owner's input:** a client-confidential audit of 30 of the owner's PBPK/PBBM project folders (kept outside the
repository). A read-only assessment against this codebase (session files, not committed) found the platform's
architecture sound, the generic-product work (VBE, biowaivers, safe space) its thinnest area, and the Data room showing
a delivery by file type although most of what clients send never reaches a model. **The plan:**
`docs/plans/2026-11-26-data-room-groups-and-corpus-benchmark.md` (the owner's decisions D1–D7 in its §1; phases 0–7).

**Built on the session branch `claude/exciting-galileo-x1ziov` (phases 0 and 1; no page change, no locked file):**
- One prompt version per Data room agent (`stages.PROMPT_VERSIONS`): a change to one agent's instructions no longer
  discards every agent's cached answers.
- The group map `dataroom/dataroom_layers.yaml` 0.1 (`layers.py`): Question and Context of Use · Model Input Data ·
  Supporting Evidence · Source Records · Data Requests, every vocabulary entry placed by code, question-driven
  promotion, the D1 choices (population, sex, meal, release model) on Inputs. The page reads it in phase 5.
- The Data room in the value scorer: `value_score --source dataroom` (`dataroom/scoring.py`), the same key format and
  verdicts as the intake pipeline. The room's table reading is shared (`assemble.read_extractions`, `room_inputs`).
- **First real measure (code only):** P03's concentration table, described as a modeler would: 1,678 of 1,678 measured
  values right, none unexpected; 146 BLQ-coded zeros are a key convention for the modeler.
- **Every format (code only, OCR on):** the 102 client files packaged with the audit (17 projects): 94 read, 1 partly
  read, 7 not opened (4 SAS datasets, 3 PowerPoint files), no crash.

- **Phase 2a (formats):** SAS datasets (`.sas7bdat`, `.xpt`), PowerPoint (`.pptx`, charts' data as tables) and Apple
  Numbers are read; a known unread format says what to ask for. Corpus: 6 of the 7 unopened files now open.

- **Phase 2b (analytes; CDISC by code; the owner's option A):** a study that measured the drug and its metabolites is
  viewed once per analyte; the modeler chooses the modeled one (decision `analyte:<study>`, the drug suggested); the
  others are Supporting Evidence (`DataRoomView.other_analytes`, layers 0.2). SDTM PC and DM / ADSL are described by code
  (`dataroom/cdisc.py`, `cdisc-1`), and A8 / A9 skip them. P30, code only: PC and ADSL of 4 pooled studies described,
  each study's 3–4 analytes apart. PP, EX and the period-to-treatment tie are left to the agents (phase 2c; the plan's
  §8 says why); a study whose data names no treatment says so (NO_TREATMENT). A8 is at `dataroom-7`.
- **CI (2026-11-26):** `ubuntu-latest` became Ubuntu 26.04 and turned Tests, Playwright and gitleaks red on `main`; the
  fix (runners pinned to `ubuntu-24.04`, seven reviewed fixture hashes in `.gitleaksignore`) is its own PR,
  ayush-1610/Modeler_One_AI#188, owner-approved.

- **Phase 2c (treatments and PK parameters):** a `dosing` table kind; SDTM EX and PP described by code; a profile
  whose data name no treatment takes it from the dosing data, with decision `dose-arms:<study>` when a product was
  given at several doses; long PK tables (a line per parameter). P30, code only: every study now has arms, mean
  profiles and exposures; the client's NCA beside ours in the two single-dose studies (Cmax, Tmax equal; AUC within
  1.3 %, flagged). The CI fix (ayush-1610/Modeler_One_AI#188) is merged into `main` and `main` into this branch.

- **Phase 3a (BE by code):** each study's GMR, 90 % CI, CVw and BE zone for Cmax, AUC0–t, AUC0–inf on the chosen
  analysis set, from our NCA and the client's, the CSR's numbers reproduced within 0.5 pp or said (`dataroom/bestats.py`,
  `pbpk_domain.bioequivalence.crossover_be`, rules 0.4 `be`, UNVERIFIED). `RoomStudy.be` in the API; not on the page yet.

- **Phase 3b (dose card, detectors):** the dose in both bases with PK-Sim's dose as the free base (R14,
  `dataroom/dosecard.py`, `DataRoomView.dose_card`); delivery-wide checks for simulated-looking concentrations (R03),
  lot conflicts (R07), a document that never names the drug, and personal data (`dataroom/detectors.py`).

- **Phase 5a (the page in its groups):** `DataRoomView.layout` (`dataroom/layout.py`) places every part of the room in
  the layers map's sections; the page's rail lists the five groups with their sections, each drawing today's cards
  filtered to what is placed in it, plus the BE results, the dose card and the other analytes. Old `?section=` addresses
  open the section that now holds them. The BE values of rules 0.4 are confirmed by the owner (still UNVERIFIED).

- **Phase 5b (the D1 choices on Inputs, 2026-11-27):** the population, sex and meal template are no longer decided in
  the room (`RoomDecision.on_inputs`); the send writes the suggestions on the study record as before and keeps them on
  the dataset as `ObservedDataset.proposed`; Inputs' Individuals tab confirms them or picks the other meal template
  (`:study` with `confirm`, `meal_template`), and readiness waits until it is done ("the Data room's proposals confirmed
  (D1)"). **Deviation:** the release model stays a room decision (it decides which release evidence the send accepts;
  the plan's §8 says why).

- **Phase 5c (the empty and reading states, 2026-11-27):** each section of the layers map (0.3) says what it will hold;
  an empty room shows "What you will see here" and asks for nothing (it raised 7 "not in the delivery" requests); a
  running read says "Reading N files", how long, and each empty section "Reading", and the room is read again every
  10 s. ayush-1610/Modeler_One_AI#187 (phases 0–3, 5a, 5b) is merged into `main`.

- **Phase 5d (each check on its item, "Needs you", 2026-11-27):** code places each of the room's checks in the section
  of what it concerns (the dose card's on the card, a file's on its row) and lists what needs a person on the Overview,
  each opening where it is done. Fixed: the personal-data check now runs when a file is read (the room loads only
  extracted documents, so it never saw a listing nobody extracted). Phase 5 is complete.

- **The release model on Inputs (5b's deviation, 2026-11-27):** the room's `release-model:` decision is Inputs'; the
  Weibull fit is sent with the suggestion as a proposal (`EvidenceItem.proposed`); Formulations confirms it, holds the
  formulation for particle dissolution (with a reason) or takes it back (`release_choice`). With parameter registry 1.3
  (ayush-1610/Modeler_One_AI#196, owner-approved), a held formulation takes its particle radius and layer thickness on
  Formulations and is built as particle dissolution (`enter_particles`). ayush-1610/Modeler_One_AI#195 is merged.

**Next (each needs the owner or the server; nothing code-only is left in this plan):**
- phase 4: the extractor's dissolution stage column, the checker on Model Input Data first, the writer's new sections
  (prompt changes, scored before and after on the server's in-house model, D6); "NR" as a missing token is a rules
  change (`dataroom_rules.yaml`, SME-governed, the owner's approval and a version bump);
- phase 6: the harvested catalogue (`golden/catalog.json`, PK-Sim 12.4.4) holds 8 human populations, no disease states,
  and two meal templates. Disease populations and more meal sets need a new harvest on the engine (server), and custom
  meals touch the builder and `split.StudyRecord`: all locked files, so the owner's approval first;
- phase 7: every corpus delivery through the finished room on the server's in-house model (D6).
The corpus data and answer keys stay outside git.

### 4.0e 2026-11-22 → 25: redesign charter, implementation (slice 10, acceptance, in review)
**Now (2026-11-23):** the owner authorised slices 0 and 1, one PR per slice into `main`, a review after each. Slice 0:
`main` fast-forwarded to `000a59d`; branch `archive/stylish-frontend-20261123-1601` pushed; the tag push was refused
(403), the owner pushes it. Slice 1 (the console shell on every page, R-S02) is a PR from `claude/inspiring-einstein-191gn3`;
**slice 2 waits for the owner's review of it.** 2026-11-24: the owner chose the visual style from ten options
(`design-review/console-options/`, option 5 "Brand Navy bar", DECISIONS D-I1); slice 1 was restyled to it in the same PR.
Slice 1 merged (#174, 2026-11-24). **Slice 2** (Home, Your work, Projects, Campaigns, Help; R-N03; decisions from a
flash bar) merged (#175). **Slice 3** (a project's Overview, Run at /campaigns, Compounds, Members, Settings) is a PR
from the session branch; slice 3 merged (#176). **Slice 4a** (Data plan, Data room words, model system on Inputs) is a
PR; slice 4a merged (#177). **Slice 4b** (Inputs' study and product cards in a side panel, one at a time) merged (#178). **Slice 4c** (what
confirming a changed card again would change, read before signing: `GET …/delivery/subjects/{type}/{subject}/impact`, a
dry run of the intake landing, shown in the "Confirm again and sign" dialog) merged (#179). **Slice 5** (Review & sign in
tabs, read-only polish, "Back to the MS-01 default" with its dry run) merged (#180). **Slice 6** (the campaign page in
tabs, the kit chart, the Package tab from `GET /package`, the decision form) merged (#181). **Slice 7** (Records: History
in four tabs, the signature register R-N09, Agent activity R-N05, Documents with the side panel) merged (#182). **Slice
8** (the admin console restyled, a Companies page, System status with the engine check R-N08, QA reads its company's
projects R-S05 without `auth.py`) merged (#183). **Slice 9** (cleanup) merged (#184, 2026-11-25): the verified API retirements
(`feedback:decide`, `map:generate`, `client-review:edit`; the owner's choice, DECISIONS D-I3), `/templates`' two
consumers moved to `reference_models.starting_point` (**its routes stay** until a separate PR the owner approves, as
`tests/architecture/boundaries.toml` is locked), one component kit (`ui.tsx` and `kit/Motion` gone), about 270 lines of dead
CSS and 14 unused exports removed, README and the user guide brought up to date. **Slice 10** (acceptance) merged (#185, 2026-11-25):
every page checked at 1440 and 390 px (`e2e/acceptance.spec.ts`; the admin pages through an owner-signed-in audit), three
findings fixed, the deploy plan with the owner's acceptance-by-use checklist (`docs/plans/2026-11-25-console-redesign-deploy.md`).
The `/templates` routes are removed in their own locked-file PR (the owner's approval, 2026-11-25).
**Next:** the owner's acceptance by use, then the deploy on the owner's go-ahead. R-N09's open question is answered: escalation decisions were missing from a project's History. Deviations: the plan's §11. QA (R-S05) is built in slice 8, without `auth.py`.

The owner's charter: an AWS-console-inspired redesign, design first, through four approval gates; no production change
before Gate 4 and a separate go-ahead. Everything is in `design-review/` (start at its `README.md`). Gate 1 (discovery),
Gate 2 (sitemap, page inventory, flows, remediation plan) and Gate 3 (the low-fidelity prototype) are approved;
Gate 4 (`DESIGN_SYSTEM.md`, `prototype-hifi/index.html`, `API_PAGE_MAPPING.md`, `BACKEND_CHANGE_REQUIREMENTS.md`)
are approved too (2026-11-23). **Phase 9 is ready for review:** the frontend is archived and verified
(`design-review/ARCHIVE.md`) and the plan is `docs/plans/2026-11-23-console-redesign-implementation.md`. Implementation
waits for the owner's explicit go-ahead and the five decisions in that plan's §10.
- **Confirmed by a test (R-N09), and closed in slice 7:** escalation-decision signatures were missing from a project's
  History, because `GET /projects/{id}/audit` keeps only resource ids prefixed by the project; History's Signatures tab
  reads `GET /projects/{id}/signatures`, which includes them.
- **Defects found** (`design-review/REMEDIATION_PLAN.md` §1). **Fixed 2026-11-23** at the owner's go-ahead: the
  campaign and escalation lists ignored project membership (R-S01); viewers got 403 on Review & sign (R-S03); two
  modelling routes took no sign-in (R-S04). **Open:** a member who may not sign still sees the escalation pop-up
  (R-S02, into the redesign); `modeler-qa` granted nothing (R-S05: **closed in slice 8**, QA reads every project of its
  company and changes or signs none); Temporal-path signing routes take a password in the body (R-S06, before any Temporal deployment).
- Gate 2 answers (2026-11-23): a read-only Data plan page under Data; no reference-model start on Create project, the
  `/templates` routes retire only after the campaign-monitor e2e and the showcase script stop using them (the
  importer stays: Inputs' published-model source and the T-56 kit use it); the logo stays.
- Decisions that bind the redesign: `design-review/DECISIONS.md` (one Data section with the Data room and Inputs;
  accent `#001B94`; light only, dark-ready; "Your work" links only).

### 4.0d 2026-11-21 → 22: the Data room (read this first)
Plan `docs/plans/2026-11-21-intelligent-client-data-intake.md` (v2; the owner's answers in §1). The owner's ask: one
generic, intelligent path from any client delivery to an evidence report and traced PK-Sim inputs. Not a per-case
reader, and the numbers must be right.

**Principle.** The AI describes: where a table is and what each cell position means, and facts with verbatim quotes.
Code reads every value, checks it and computes from it. The modeler decides. No model types a number into the room.

**Where the work is:** on `main` (merged 2026-11-22 from `claude/stoic-bohr-9ymlx9`).
- **Reader (L2, `modeler_intake.room`, `.ocr`):**
  - opens zips, drops leftovers, reads delimited exports as tables, images as scans;
  - turns pages whose text is drawn rotated before reading them;
  - our own OCR (RapidOCR, CPU) reads scans and outlined text;
  - marks duplicates by bytes and by content.
- **Engine (L3, `modeler_project.dataroom`):**
  - `extract` reads a table description cell by cell and checks each fact's quote;
  - `clinical` gives the analysis sets, mean profiles, NCA beside the client's values, and exposure;
  - `invitro` gives dissolution (mean row check, f2, Weibull fits, plateau flag), composition and solubility;
  - `assemble` gives statuses, decisions, data requests A–D, the simulation plan and the PK-Sim input sheet;
  - `publish` sends the confirmed inputs to evidence and datasets;
  - `store` keeps it all, audited;
  - the science checks of plan 2026-11-24 §8 features 3–9 (2026-11-24): `reproduce` finds the client's NCA settings
    and tiers each value, `flags` flags exclusions (never deletes), `observed` reads the client's mean tables with
    their statistic; dose number, sink index, dissolution checks and excipient classes in `invitro`;
  - the rules are in `dataroom_rules.yaml` 0.3, UNVERIFIED (0.2: media by convention; 0.3: the checks' thresholds,
    the literature's proposals and three placeholders, for the SME).
- **Agents (L4, `modeler_agents.dataroom`):** A6 question, A7 triage, A8 extract, A9 check, A10 write. Each answers
  through a submit tool that runs code's checks and sends refusals back to the model. Each agent's model is switched
  in the admin console with one click: Qwen Coder, Claude or gpt-oss-120b on GroqCloud.
- **API and page (L6/L7, branch `dataroom-api-web`):**
  - `/projects/{id}/dataroom`: uploads, import-existing, the background run (one per project), the whole room
    (kept until a store file changes), the question card, decisions, entered values, request edits, the publication
    plan, and "Send to the model" (signed with the step-up);
  - the source viewer: a page drawn from its reading copy with the chip's box, or a sheet's lines.
  - `/projects/[id]/dataroom`: the drop zone and Run, the stage-by-stage progress, a rail of thirteen sections with
    status dots, source chips that open a drawer, decisions, data requests (print or copy), the PK-Sim inputs and
    the send panel. `/dataroom/report` is the printable evidence report.
  - The test delivery is `modeler_project.dataroom.synthetic` (made-up Exampleamide).

**Proved on the owner's second sample delivery** (cinacalcet; hand-written descriptions, kept outside the
repository):
- Subjects: 34 completed, a modeling set of 33 and an AUC set of 31.
- Exposure: Cmax geometric means and Tmax equal the client's PK file. AUC0–t is within 0.3 %: the client used the
  linear rule at actual times, and this is detected.
- Discrepancies found: dosed in period 2 is 38 by the client and 37 by the data; one RSD in the dissolution report
  does not match its units.
- Release: the reference product has no dissolution profile, so its arm is held back with a data request.
- Reading the whole delivery takes 17 min on 4 CPUs (147 pages through OCR).

**2026-11-22, later: the Start proposal reader (A1) fixed, NVIDIA added, Next.js 16.4.6 merged.**
- A1 stopped on the in-house model's small context window (its conversation outgrows Ollama's default of about 4,000
  tokens by turn 2). Now the client asks Ollama for a 32k window itself once it sees a cut prompt (LiteLLM passes
  `num_ctx` on; checked against a real LiteLLM proxy). If that is refused, `run_tool_loop` shortens the earlier turns
  and drops the oldest to fit. A1 also runs its short passes after a read that ran out of turns, and Start says why a
  read stopped. CHANGELOG has the evidence.
- NVIDIA's API catalog is a fourth one-click model (Nemotron Ultra). Its key is on this cloud environment for
  evaluation only; on the server the owner adds their own under Admin → Keys.
- Next.js 16.4.2 → 16.4.6 (two moderate cache-leak advisories) is merged; `npm audit` reports nothing.

**2026-11-22, last: model failover.** When an agent's model cannot answer, the task starts again on the next model
in the admin's list (Admin → Agents; empty by default). A failing model rests for later tasks; the in-house model
streams; every Data room turn and switch is recorded; each answer names the model that wrote it.

**2026-11-23: the governance review's open items.**
- Each project is in-house only until the client's written permission for a cloud service is recorded on its Data
  room page. The gate (`agent_jobs.project_model`) leaves out every model on a service the project does not allow, for
  A1, A4, the intake pipeline and A6–A10. **Superseded 2026-11-24:** it is a company setting now (below).
- The evidence report has "How this report was made".
- A9 checks each extraction on another model when the chain has one.
- Each run is audited at its start and kept in the room's run history.
- Still open: consent per client rather than per project (done 2026-11-24, below), and an admin registry of clients'
  agreements.

**2026-11-29: the one-journey plan, approved (all OJ recommendations).**
- `docs/plans/2026-11-28-one-journey.md`: the Data room is the project page (Start, the Data plan and later Inputs as
  its sections), one server-built waiting list, the brief owns the question and the send binds it, and the read-speed
  design (§6) with a target and a Big-O per operation. Steps P0 to P26 in §8; P0's merge is PR #207.
- **Next:** P6's follow-up (the owner's decisions on PR #215), in review (the owner's), then P7's design note; P8 and
  P13 also open with a design note (§8).
  P21 and P22 are merged and deployed; P23 is merged (PR #212, 2026-12-03), its deploy
  and `postgres.sh verify` are the owner's.
- **P21 built, merged and deployed (2026-11-29):** a model id is checked with its provider on save and Test (409 if not served), per-provider
  pick lists, failures kept by kind (`key`, `model`, `request`, `quota`, `refusal` new or read first), a pause names its
  blocker and resumes only on a change that unblocks it, status views pass the project, and the one-time settings
  rewrite (`python -m modeler_api.settings_rewrite`, the operator runs it once after the deploy).
- **P22 built (its PR follows #209):** an A1 run's brief version and audit reason say what the run did (failed, cut
  short, or extracted), and are by `agent:<run>` only when the version holds a field or question of the run's; A9 is an
  author only of a review it stored; stage notes count files with no answer, kept whole across a pause or a restart.
  Three review rounds (5, 6 and 2 distinct defects, all fixed). Owner choices in its CHANGELOG entry.
- **P21 deployed (2026-11-29):** the owner deployed `main` and ran `settings_rewrite` on the server once (A1–A10's
  Bedrock-form model ids rewritten to the form their provider serves, audited on dev; a second run finds nothing).
  `postgres.sh verify`: 2 tenants OK. Every agent is served on Test.
- **P23 built, merged 2026-12-03 (PR #212):** the audit mirror's timeout (ST-04, OJ17 (a)). The append's transaction is bounded on
  the server (`SET LOCAL`), the call is cancelled when its wait ends, the COMMIT runs in a shielded task so an answered
  COMMIT is final, refusals stay refusals, and one head read under the company's lock decides a COMMIT that may have
  landed; a database that does not answer fails with `Part11Unanswered`, every error but a refused connection names
  `docs/runbooks/part11-audit-mirror.md` (that one's log line does), every failed append is logged with its action,
  the server keeps a timed API log per start (`api.log` points to the newest) and the server commands' lines
  in `commands.log`, with a time on each line, and `verify` reports a database event the file chain lacks, also of a
  company whose file chain is missing, once it has taken the company's lock, so a write in flight has ended. Seven
  review rounds, two verifiers per finding (the PR lists them). Left for later: the bare 500
  (no exception handler), signatures without a head read, writers that store before their audit append.
- **P6 built and merged (2026-12-04, PR #215, merge commit `9462ca60`):** a person's applications or food
  choice in the Data room reaches the brief as theirs; Needs you offers [Apply], [Use the room's] and [Keep Start's];
  the send is refused while either item is open; the drafter matches scenarios on study, then route, dose and product.
  Built from the design note `docs/plans/2026-11-30-p6-room-decision-confirmed.md` (merged, PR #213; the owner decided
  its §9 as recommended, plus a pass-3 rule), with two departures added to its §7 (11 and 12). The 33 exit tests, the
  twelve departures and one point for the owner are in its CHANGELOG entry. §4.1 is unchanged.
  - **Its follow-up, the owner's decisions on PR #215 (2026-12-04; plan `docs/plans/2026-12-04-p6-owner-decisions.md`,
    PR #216, merged 2026-12-04):** each brief version P6 writes has one writer (code's records, a scenario's `studies`
    and an added scenario's arm drafts, are saved first as a `code:data-room` version, then the person's, inside the
    same brief lock; the room's drafter followed, below); a click on an item someone else settled answers 200 only when
    it was settled to the value the click asked for, else 409 "changed since it was shown: look again" (contract:
    `RoomSettle.value`, required; known gap, decided on PR #216: a second [Apply] beside an open two-value item of the
    same decision answers 409, it was 200, kept as built). Kept as built: "As on Start" with codes shared by several
    room applications (now an open question in `docs/SME_SIGNOFF.md` §2), the drafter reading the sent snapshot after a
    send, and a choice the room no longer offers. The note gains departures 13 and 14, exit tests 34 to 37 and its §10;
    the CHANGELOG entry is "P6 follow-up: the owner's decisions on PR #215". §4.1 is unchanged.

**2026-12-04: the owner's decisions on PR #216.**
- Point 1, built here (plan `docs/plans/2026-12-04-drafter-versions-by-code.md`, PR #217, merged 2026-12-04): "Fill from Data room" and
  the room's redraft save code's records in a version by `code:data-room` and the ICH M15 rule's ratings in a version of
  their own by `code:m15-draft-rule`, each with a reason naming who asked; the data plan is derived once, in the asker's
  name. A person's own edits stay in their name. The design note's departure 13 and §10 record it, with exit tests 38
  and 39.
- Points 2 and 3 are kept as built: a second [Apply] beside an open two-value item still answers 409 (no contract
  change), and "As on Start" with shared codes waits for the scientific owner, whom the owner will ask.
- Still a known gap: A1's extraction (`api/brief_api.py:257-265`) saves A1's, code's and the rule's records in one
  version by A1's run or "system".
- §4.1 is unchanged: no S0–S7 stage changed status.

**2026-12-04: the owner's three decisions on the open items (plan `docs/plans/2026-12-04-counts-fasting-literature.md`).**
- **Count facts.** `study.n_planned`, `n_dosed` and `n_completed` become a number only when the phrase holds exactly one
  whole number (no range, bound or approximation); the rest of the phrase is the note and the quote stays the source.
  Otherwise the text is kept and a person is asked (Needs you: "A count that is not one number"). `excluded_subjects`
  stays a subject list: count wording ("4 subjects withdrawn") is flagged ("ask the client to name them") and never read
  as subject IDs, unless the IDs follow it and their number matches the count ("2 subjects (03, 06)").
- **Fasting key.** The scorer accepts "overnight fast" for `study.fasting` only (`ALSO_RIGHT`); word matching is not
  loosened elsewhere. `--show` now re-scores an `again-*` folder too. Re-scoring the earlier runs with `--show` (after a
  deploy of `main`) reflects all three decisions, not only the key. The re-scored baselines are not recorded yet.
- **Literature vs client data (data room only).** A paper (a file whose triage topics are only literature or label)
  never replaces the client's value and never makes a blocking conflict: if it disagrees it is a note on the value and on
  its PK-Sim input row ("a published source reports X (file, part)"); if it agrees it verifies the value. pKa follows
  the same rule per type. The compound card and the CPF 2-fold flag are unchanged. A conflict among papers alone still
  asks a person.
- Reviewed per task, by a whole-branch review, by `/code-review` and by two scoped re-reviews; every Critical and
  Important finding is fixed (the CHANGELOG entries list them). Left for the owner: the scorer keeps a sentence-final
  period ("Overnight fast." scores WRONG; the owner ruled out loosening word matching), and a few rare readings:
  "2 (P2)" or "(Day1)" in brackets read as subject IDs (flagged as not in the data), "two or three subjects withdrew" no
  longer flagged (nothing read), "03, 05 (vomiting)" flagging subject 5 only, and one silent case, "2 (case 3, case 7)"
  read as subject 2 (an ID prefix written with a space).
- Open for the owner: should the paper note reach the CPF evidence note; a paper's study facts still reach the study
  view (pre-existing); a papers-only conflict still raises Needs you.
- §4.1 is unchanged: no S0–S7 stage changed status.

**2026-12-04: phase 3's live check (the owner, free preset) and a triage guard fixed.**
- Reuse on real models: the first calibration run made 77 model calls (18.5 min, $0); `--again` on its folder made 0
  (0.0 min, $0) with the same score. The public cache held 17 entries the real services wrote on 2026-11-30 (PubChem,
  openFDA, ChEMBL, Europe PMC); a hit from a second project is not shown (a hit writes nothing).
- The score was 44 of 60 (the free baseline 59): A7 sorted `EX-01 synopsis.pdf` as context, so it was never extracted,
  and all 15 missing values are the synopsis's (11 study facts, the pKa, and the batch-to-product line the three f2 pairs
  need). The triage guard (`_holds_inputs`, 2026-11-24) should have forced it to "used" but never knew "Subjects
  withdrawn: 4" as a statement about subjects; earlier free runs scored because A7 happened to sort it right. Fixed: the
  guard takes "subjects withdrawn/excluded/…" with or without "were" (CHANGELOG, 2026-12-04). Not yet re-run live:
  `--again` on the 2026-12-04 folder should ask the models only for the synopsis (its triage, extraction and check)
  and what depends on it.
- Later the same day: the 08:02 re-run of `--again` made 0 model calls because the server was on `9462ca6`, before
  the fix reached `main`. After a deploy of `main` with the fix (08:56), `--again` made 9 model calls, only for the
  synopsis and what depends on it, and the score rose from 44 to **56 of 60**. The 4 left are the question card's
  products and roles (as in the 2026-11-24 free baseline), probably f2 LOT-X with it, `excluded_subjects` kept as a
  phrase rather than a number, and `fasting` read as "overnight fast" where the scorer wants "after an overnight fast"
  (open; CHANGELOG). The guard now also takes the owner's list of subject wordings
  (discontinued, completed, dropped out, "who were/was" …). The owner decided a literature file the guard catches is
  extracted; their rule that client data comes first and literature only when asked differs from the room's "conflict"
  for a disagreeing paper (open; CHANGELOG).
- §4.1 is unchanged: no S0–S7 stage changed status.

**2026-12-03: phase 3 (never redo) closed (the owner).** The owner came back after 3 to 4 days and approved closing it with what is built.
- Built: slice 1 (38c3079), A6 and A10 and the room rebuild redo nothing unchanged (a second run of an unchanged delivery
  makes 0 model calls, was 6); slice 2 (25e0aa7), one platform-wide cache of the public sources' answers (tested with a
  stand-in service only); slice 3 half (55eab8f), A1's reading replayed from the answer cache; and
  `calibrate_dataroom.sh --again <run folder>` (53267b4, ea1da1d), which runs a finished calibration's delivery again as
  a new project and reports each run's model calls (proven with a scripted model, not yet on real models).
- Moved: A2's per-input reuse to phase 2, because its effects cannot be undone and a replay refused halfway could leave
  duplicate evidence (the safe replay needs a dry-run mode, which the project memory makes simpler); the card-change keys
  for A1, A2 and A5 to phase 4, to be built with the one-journey plan's P8 question stamp.
- The live check on the server is pending the owner (`--preset free`, then `--again`; expected "REUSE the second run
  made 0 model calls"; then two projects for the same drug and a look at the public cache folder).
- §4.1 is unchanged: no S0–S7 stage changed status. Plan §9, "Phase 3, closed".

**2026-11-29: phase 3 (never redo) started; slices 1 and 2 done, slice 3 half (A1).** A6 and A10 cached; the room rebuild's arithmetic kept by
input (`dataroom.memo`): a second run of an unchanged delivery makes 0 model calls, a rebuild 26 ms. Slice 2 done the
same day: the public sources through one platform-wide cache (`modeler_agents.public_cache`). Slice 3: A1's reading
replayed from the answer cache (done); A2 needs a dry-run mode first (design in the plan, the owner to decide).
**Next:** A2 if the owner agrees, then dependency keys. Plan §9, "Phase 3, in progress".

**2026-11-29: the owner's decisions on the double AI reading of Inputs' `both` mode.**
- Client files go in through the Data room only: the start page for a new project, the project's Data room for files
  that arrive later; not "+ Add data" or the Inputs Files tab (`docs/USING_THE_TOOL.md` §6a). That stops the double AI
  cost with no code change.
- Retiring the earlier readers is the one-journey session's: it brings Inputs' parity list, the owner reviews and signs
  it, then the earlier readers go.
- `MODELER_INTAKE_PIPELINE=legacy` stays off: Inputs features may rely on the new pipeline; a check of what Inputs
  depends on comes first if it is ever wanted.
- Next for this session: phase 3, never redo (the owner).

**2026-11-29: phase 1 (read once + search): slices 1 and 2 done, 4 folded into phase 2, 3 partly another session's.**
- Slice 2: a quality grade per part (R2). OCR pages are read twice and graded by the readings' agreement; an unreadable
  page is never sent to an agent, its values are refused, and it is a "Needs you" item (CHANGELOG). Thresholds
  UNVERIFIED; OCR time about doubles on scanned pages.
- The estimates were recalibrated first on the Claude run (Claude demo $3.90 → $0.67; the Data room's range for the
  calibration delivery $3.70–5.01 → $0.71–1.44; CHANGELOG).
- Slice 1: a read document is worked out once (`room._PerDocument`, `dataroom.store.DocCache`); rebuild 89 → 68 ms.
  Slice 4 (an FTS5 index) built and measured: no faster than slice 1's scan on 100,000 lines; folded into phase 2's
  project memory (the owner), code kept in commit `f8fc721`. Slice 3: J-09 and P11 are the one-journey session's (the
  owner). R2's second half done 2026-11-29 (a PDF's text layer checked against OCR; readings compared by characters
  too; reader 1.0.2). Inputs' `both` mode (two AI readings of a file from "+ Add data") ends with one-way-in step 5's
  reader retirement, which waits on Inputs' parity list (one-journey plan); `MODELER_INTAKE_PIPELINE=legacy` stops it
  meanwhile. Plan §9, "Phase 1, in progress".

**2026-11-29: phase 0 done, its baseline recorded** (plan §9, "Phase 0 baseline").
- Claude demo (server): **58 of 60**, 3.9 min, 59 calls, 74% cache read, $0.67 (estimate $3.90, 6 times too high).
  In-house re-scored **48 of 60**, free 59 of 60. Both server runs scored 8 on the day: the delivery writes the study
  and the media only in its file names; fixed in the room (`_named_by_file_name`, CHANGELOG) and re-scored with
  `--show` (no model call). **Phase 0 is done; next: phase 1 (read once + search), on the owner's go.**
- In-house (qwen-coder, server): 8 of 60, 11.8 min, 92 calls, $0. Free (Nemotron Ultra, from a cloud session): 59 of
  60, 16.3 min, 87 calls, $0, so the pipeline on `main` is sound and the in-house score is the model's. Extraction
  (A8) is 75–81% of the tokens and model time on both; neither reports cache reads.
- Fixed the same day: the baseline table split a stage-by-stage calibration run into "earlier" plus its last stage; the
  report now says what the room holds, and `calibrate_dataroom.sh --show <folder>` prints it for a finished run.
- **Next:** the owner deploys, runs `--show` on the in-house folder (`_platform/calibration/20261129T063941Z-in-house`),
  then the Claude demo run once (capped at $5.50); its row completes the baseline. Then phase 1.

**2026-11-28: the agent architecture plan, approved; phase 0 built.**
- `docs/plans/2026-11-28-agent-architecture.md` (approved): a project memory, read once, never redo, events with a code
  conductor, a context assembler, a durable runtime with a model gateway and push updates; the owner's review in §12;
  D7: the client summary is the report agent's first job.
- Phase 0: one usage log for every agent (the Data room's included), each call's time, actual spend, cache share; the
  baseline report `usage_report --deliveries`. **Next:** the owner records the baseline on the server (corpus benchmark
  on the in-house model, the Claude calibration, then the report), then phase 1 (read once + search).

**2026-11-27: the authenticator off except for admins (TEMPORARY, see the note at the top).**
- `keycloak.sh authenticator off|on` edits the realm's signing flow on the server with kcadm: off keeps the code step
  in a sub-flow for `modeler-admin` only (Condition - user role) and clears everyone else's pending "set up your
  authenticator"; on restores the code step for everyone. The console reads which holds from the flow
  (`KeycloakDirectory.authenticator_for`) and asks new people to set one up only when it is on.
- Run only against a stand-in kcadm here; its first real run is on adt-server.

**2026-11-27: people from the admin console only.**
- `bash deploy/server/keycloak.sh connect` (once on the server; Keycloak asks for its admin's password) sets up the
  console's service account, a new secret stored as the active key, the web's redirect and the login theme. It has
  only run against stand-ins here: its first real run is on adt-server.
- A company's page adds and changes its people. Without a mail server, a new person's (or a reset) first password is a
  temporary one shown once to the administrator, kept nowhere (the owner's choice that day). `modeler-admin` is still
  given only in Keycloak's console.

**2026-11-24: the way in, and the missing pages.**
- ~~Only the project's owner or an administrator records where its files may go.~~ Replaced the same day: **where a
  company's client files may go is one setting per company, kept by the administrator** on Admin → Companies → the
  company → "Where its files may go" (`PUT /admin/companies/{tenant_id}/data-permissions`; record
  `<tenant>/data_permissions.json`; audit `company.data_permissions.set`). The panel is gone from the Data room and
  Settings, and the project routes are removed: the company's people do not see it. The gate reads the project's
  company record. Permissions recorded on a project before are no longer read: every company is in-house only until
  the administrator records its permission (fails closed).
- `/signin`, `/signed-out`, `/no-access`, `/account`, and the Keycloak login theme `modeler-one` (`keycloak.sh theme`,
  then select it once in Keycloak's admin console on the server).
- The realm file now imports into a fresh Keycloak (a description over 255 characters had stopped it).
- `/help` draws the user guide; §6b is the AI keys path end to end.
- New pages: `/projects/{id}/settings` and `/admin/system`.
- The Keycloak suite passes on a local Keycloak 26.7.5. The rest of the sitemap's new pages wait for the redesign
  slices.

**2026-11-24: the data upload story, tested on new data.**
- Three new made-up deliveries were built to differ from Exampleamide the way real files differ:
  - **Novaprazole:** a food-effect crossover with a merged-header XLSX, a Phoenix NCA CSV and a DOCX synopsis.
  - **Zelitrex:** a parallel study with a long CSV, site-subject ids and µg/L.
  - **Quorafen:** a multiple-dose study from a PDF listing, with ND, decimal commas and a DOCX brochure.
  - Scripts, keys and runs are in the session scratchpad (not in the repo).
- Code with correct descriptions went from 70 % to 97 % right after the first layer (`test_dataroom_layouts.py`).
- End to end on Nemotron Ultra: 41 % → 61 % → 74 % right, with silently wrong values down from 48 to 9.
  - Most of what remains is said, not hidden (missing, with a reason).
  - Zelitrex is 94 %, with only the planted errors flagged.
- Novaprazole's last run lost its concentration table to a description code now refuses (`TIME_ROLE_WITH_A_TIME`,
  `NO_VALUE_COLUMN`; the room now says so). It was not re-measured: NVIDIA's free tier refused further requests that day
  (HTTP 429).
- NVIDIA's free tier answers HTTP 429 when three deliveries run at once: run them one by one, or list GroqCloud behind
  it.
- **Verdict:** not yet for an unattended client delivery. Yes as an assistant whose table descriptions a modeler
  confirms one by one: every value has its source, and what code cannot read it says.
- **Done later the same day:**
  - a single-arm study tied to its product, with the page saying how;
  - merged XLSX title cells read once;
  - A6 writes from a code-built digest: Quorafen took 3 turns, not 14, and 84 % fewer input tokens;
  - the campaigns list no longer fails on a campaign stored in an earlier shape (the server's HTTP 500).
- **2026-11-24, the owner approved all eight decisions of `docs/plans/2026-11-24-data-story-next-phase.md` (§11) and
  every phase; built the same day, each on `main` after the full suites:**
  - **Phase 1:**
    - a direct Claude API provider with the Console key, the key test free;
    - one-click presets with an estimated cost per delivery;
    - Anthropic gated by the client's recorded permission (D6);
    - runs that pause, with the reason, instead of failing, and resume by themselves (10, 20, 40 min, or on an admin
      change), skipping every finished file;
    - a hard cap for paid models: $10 a run, $90 a month, pausing, every agent's paid call metered;
    - a cost estimate before a paid run;
    - the exact answer cache per tenant (a re-run makes 0 calls for A7–A9);
    - a cache-friendly prompt order.
  - **D4:** standard media by convention (`dataroom_rules.yaml` 0.2, UNVERIFIED), used only once confirmed for the
    project.
  - **D7:** `docs/research/2026-11-24-note-for-the-sme-acceptance-ruleset.md`.
  - **Phase 2:**
    - 147 requirement items drafted per context of use from the literature (UNVERIFIED, inert for the data plan, for the
      owner's review: `docs/research/2026-11-24-cou-requirement-drafts-for-review.md`);
    - the Data room's "Requirements for this question" with a coverage ledger and data requests with alternatives;
    - the agents' prompts at `dataroom-6`.
  - **Phase 3 (`dataroom_rules` 0.3, UNVERIFIED; four placeholder thresholds wait for the SME):**
    - the client's NCA reproduced with its method found;
    - exclusion flags;
    - statistic-aware client means;
    - the permeability guard;
    - dissolution checks;
    - dose number and sink index;
    - excipient classes.
  - **Phase 4:**
    - "Send to the model" corrected: meals by arm and time; a re-send replaces; no double load; multiple-dose and
      modified-release blocked; true source labels; demographics kept; a snapshot of what each send rested on, in its
      signature;
    - Start, the plan (food-effect rule R2), the MAP's limitations and the VBE panel read the room;
    - Start's brief drafted from the room on confirm, applications and send.
    - B10 done: `e2e/dataroom-to-map.spec.ts` walks a made-up delivery to a signed MAP, and a second send changes
      nothing. The walk found and fixed two defects: the VBE TEST suggestion (the reformulated product first) and the Run
      step's wording once the MAP is signed. It also found one locked-file wording for the SME (the split's fed-study
      limitation on a fasted-only question; CHANGELOG).
    - After a send, the brief, the plan, the MAP and the VBE panel read the send's signed snapshot of the room
      (`room_basis` source "snapshot", basis format 2), not the live room.
    - The calibration run is one server command (`deploy/server/calibrate_dataroom.sh`). Its free run here found A6
      guessing a regulator no file names: code now clears it and the card asks the person.
- **Next:**
  - the calibration run on Claude (D2: about $5, a made-up delivery; its cost and accuracy go to the owner before
    any other Claude spend). Ready: the owner runs `bash deploy/server/calibrate_dataroom.sh` on the server once the
    key is active in Admin → Keys (`docs/runbooks/RUNNING_THE_SERVER.md` §5). A Claude key cannot be given to a cloud session (no
    network secret for Anthropic's hosts). Free baseline on the same 60 values: Nemotron Ultra, 58 OK (run here 2026-11-24, $0, 25 min);
  - the owner's review of the requirement drafts and of the SME note;
  - the SME's values for the placeholder thresholds;
  - an owner decision on the Tmax tolerance at actual times (SME ruleset);
  - the same test on a real delivery on the server's in-house model;
  - after the owner has seen the calibration's cost and accuracy (D2): 3–4 demo deliveries, each run once on Claude
    and stored, replayed at $0;
  - later: each meal its own template (the room has no meal kind yet); multiple-dose studies mapped rather than
    refused; A8 to put a withdrawn-subject count in `study.excluded_subjects`, not only in `study.disposition`.

**Open, in order:**
1. Score A6–A10 on the sample delivery per model. Nemotron Ultra, 2026-11-22: 31 of 34 values on the key files
   (every set and exposure; the dissolution file failed on NVIDIA's 502s). Still to score: Qwen Coder on the server,
   and the dissolution report on Nemotron: NVIDIA answered HTTP 502 to it in three runs, at the full and half page
   budget, while every other file went through. StepFun Step-5 failed every file with the same 502 and was stopped.
   - The owner's GroqCloud key is on the free tier (8,000 tokens a minute and per request, 200,000 a day). The owner
     could not upgrade it (2026-11-22).
   - So the default is the in-house Qwen Coder, on the server, after Ollama's context window is raised to 32k. The
     client refuses a cut prompt.
   - Free options plug in as "Another OpenAI-compatible service", once the owner has checked their data terms
     (Cerebras, NVIDIA's API catalog).
2. Fixed: 15 findings of an independent review of the science (CHANGELOG, both parts).
3. Merge `dataroom-api-web`, run the whole suite, merge to `main`, deploy.
4. Done 2026-11-22: real model answers on the synthetic delivery, replayed in CI (`test_dataroom_recorded.py`). Replaying
   them found four faults, all fixed: BLQ read as missing, treatment codes swapped, unquoted method conditions, and
   fu decided by the agent's note.
5. SME sign-off of `dataroom_rules.yaml`.
6. Population templates beyond PK-Sim's (Indian adults; plan §12).

### 4.0c 2026-11-14 → 19: the Inputs page, task-first
Plan `docs/plans/2026-11-14-inputs-task-first.md` (§2 six rules, §2.1 grafts, §2.2 decisions; **§5 records every
deviation, gap and owner question, round by round**); audit `docs/plans/2026-11-14-inputs-ux-audit.md` (97 findings);
design `docs/plans/2026-11-14-inputs-task-first-design.md`. Owner's ask: the page was cluttered, repetitive, unclear;
"before I approve your work I need to actually use it, so I must be able to fill what all is not there and make
available all data for downstream tasks".
- **Where the work is:** built on branch `claude/stoic-bohr-9ymlx9`, fast-forwarded onto `main` on 2026-11-19 at the
  owner's request ("push … to main only if everything is looking good. I actually want to test this now"), after the
  checks below. Not yet deployed to the server (deploy from `main` with `bash deploy/dev/deploy_to_server.sh`).
- **Built (slices 1–4):** one list of work (`lib/inputsWork.ts`) feeding every count; one card per study or product with
  one confirm path; one row per file (Client files); four status words; To do with inline file-level work; the area
  bar (To do · Compound · Products and dissolution · Clinical studies · Populations and individuals · Simulation
  settings · Client files); forms to fill what was missing (arms, batches, analytes, a first layout, numbers not read,
  compound rows, the individual); page words through `lib/words.ts` (no engine words, ids or locators).
- **Final review:** four lenses (owner, accessibility, integrity, code) plus an owner-job e2e, then seven fix rounds
  (2026-11-15 → 19). Each round: one fixer per group in its own worktree, then an independent skeptic per group that
  reproduces each finding in a browser or at the API; what it found open became the next round. CHANGELOG entries
  "Fixed — final review, …" and "Fixed — final review round 2…7, …"; §5 sub-headings of the same names. Main themes:
  linking and the sheet-form join; blinding (one source for what is withheld, the reason said wherever a study is
  withheld, a newly blinded study followed everywhere in the same visit, no signature offered that the API refuses);
  the gate and layouts; cards, counts and the spot check's honesty; the formulation lever that follows what the
  project holds and the product a study's own file names; speed (a decision reads only what it changes; the RLD
  flake's root cause: the API read a file's runs after what they write); accessibility (focus, unique names, phone and
  tablet widths).
- **Tests at round 7's merge (670aff4), the head merged to `main`:** `make test` 3188 passed, only the 15 baseline
  failures (orchestrator and data-intake environment); `make lint`, the web typecheck (OpenAPI check included) and the
  build pass; full e2e 161 of 161 (one run on an idle machine). No locked file differs from `main`'s.
- **Known open, for the next fix round (round 7's skeptics; the script is ready):** a blinded dataset's write answers
  (`:study`, `:overlay`, `POST datasets`, `:digitize`) still carry its quote and values to the person who saved it (not
  shown; reached from Populations when a blinded study's individual is saved); a blinded dataset's check flags keep an
  NCA mismatch's two numbers in the API; Review & sign says nothing when a study's file names another product than the
  model's only formulation (the gate itself is owner question 11), and that study's open item lists the other
  product's release values with Accept/Reject; a few words: the signature's wait said twice, "MAP" in two lines, field
  ids over-worded inside a file name or a client's own headers, a stale stored AUC-unit flag worded with a reason no
  longer true, the pathway picker named by its id, the Start page's "on this server" twice.
- **Next.js:** the build reports that Next.js 16.4.2 has a known security vulnerability; the owner asked for the
  upgrade on its own branch after this merge.
- **Every engine number in these tests is from the stub engine** (`deploy/dev/stub_engine.py`): software evidence of
  the page, never PBPK evidence. No locked file, ruleset, requirement level or MS-01 rule was changed.
- **Open owner questions** (each with its context in §5):
  1. "Not data" per cell (API 3), or per region as built.
  2. The gate per delivery or per study (21 CFR 11.10); does the sheet-form path need a signature (INT-7)?
  3. (Answered 2026-11-19: merged to `main` for the owner's trial.)
  4. SME: the spot check's draw size (117 = 17 always checked + 100 random).
  5. Is a link carried over a re-read audited as actor "code"?
  6. Library paper blinding: the whole paper, or only the blinded dataset's figures?
  7. Leave a person's own choices of the individual out of the spot check's digest and seed?
  8. The layout `_choose` rule.
  9. 7bb1's 231-24: in the model for building, entered for external validation on its card; flag it, or leave it to
     the plan's split?
  10. Should a delivery signature count as confirming a product's dissolution data for its release?
  11. Science: should the assembly tie a study to the formulation of the product its file names? (Today, while the model
      holds one formulation, a tablet study uses it whatever its file names.)
  12. Who may unblind a study by changing its purpose (the page offers it to the reviewer role; the API's `:enter`
      still takes a Writer's change)?
  13. Should the client request download carry the "Ask the client" lines?
  14. The sidebar's link prefetch app-wide, or the step bar drawn from `/steps` in the browser?
  15. A blinded (S5) study's individual: set before the plan is signed (as the readiness check and round 7 have it),
      or after? `POST datasets/{id}:study` has no blinding guard either way.
  16. Re-check a stored dataset's flags when it is read (7bb1's 230-23 keeps a flag from before the AUC unit could be
      compared), or only at its next revision?
- **Working mode:** the usage limit stopped workflows several times; each was resumed from its run id or relaunched,
  with no work lost (fixers commit in their worktrees; merged work is pushed at once).

### 4.0b 2026-11-13: the client-data intake rebuild (read this first)
Plan `docs/plans/2026-11-12-client-data-intake-redesign.md` (revision 3, the owner's Decision Memo: "do all at once");
build contracts `docs/plans/2026-11-12-intake-contracts.md` (§13 records where the merged code governs over the text).
Rule: **the LLM proposes the mapping, code reads the values**; every value keeps an immutable anchor to its cell, page
box or span; hash-chained JSONL records under the project's `intake/`; rules in `intake_rules.yaml` 0.1 (UNVERIFIED).
Integration line: `claude/hopeful-carson-kvrvxc` (to be merged into `main` once W and D6 land and the whole change is
reviewed).
- **Merged on the integration line:** the shared contract code (§7); SD (biologics, dermal and ocular draft
  checklists, inert); D4 (the ledger: anchored values, entities, conflicts, derived, relation and cross-file facts
  under the owner's five conditions); D5 (coverage and silent loss, per-study routing and requirements, validity
  checks, scorecards: G2, G4, G5); D0 (the value key, the value scorer and the two-key comparison: G1); D1a (the
  landing carries BLQ, SE and CV%, analyte, matrix and n per time to the campaign; API `Series.n_at`); the integrator's
  `Assignment` product target and the "non-fasted" reading fix; D3 (the table mapper, prose extractor, mapping cache
  with sign-off, strict prose check); D2 (the source model: parse once, locate, resolve, format inventory). Each was
  built, reviewed from two lenses (the brief and correctness; science, data fidelity and guardrails) and fixed before
  its squash merge. Full suite after D2: 2888 passed, only the 15 baseline failures.
- **Seam review (2026-11-13 → 14):** the merged builds were run together on the synthetic deliveries. With approved
  mappings every value reaches the ledger with its exact place and D0 scores 100 %; a second run writes nothing. Ten
  findings (one blocker: a value naming a batch and no product belonged to no subject and to no list) were each
  reproduced and fixed at their source: the ledger and its read side, the mapping rules and cache, the anchor re-check
  for prose, the template's own README text. Full suite after them: 2974 passed, only the 15 baseline failures.
  **Not yet done:** the independent review of the ledger and mapper fixes, and the interface-lens seam review; both
  are part of the final review.
- **Merged since (2026-11-14):** W (the switch `intake_pipeline` legacy / both, the arrival record, the run queue with
  stage times, the `intake` job; its 44 tests and seven browser specs pass with the default `both`; it has NOT had its
  independent review) and D6-PM (review decisions, spot check, signed confirmation, landing, pipeline health; an
  independent reviewer found 5 blockers, 9 majors and 11 minors, all fixed with a failing test first; the main landing
  path matches the truth 132 of 132). API contract after D6-PM: `Series.error` and `SeriesPoints.error` items may be
  null. Full suite: 3080 passed, only the 15 baseline failures.
- **D6 complete on the integration line (2026-11-14):**
  - D6-API: 18 `/delivery` routes and `GET /admin/pipeline`; the signed confirmation checks every refusal, then the
    step-up, then signs, records and lands; blinding enforced in one shared scope; the re-run path
    `intake_pipeline.enqueue(..., again=True)`; a person names a new study or product when assigning.
  - D6-web: the Delivery section on Inputs (coverage, a subject's card with exceptions first, a value's source, mapping
    review, unassigned values, spot check, signed confirmation), the admin pipeline page, the BLQ rule on a dataset.
  - Browser tests in the cloud container: `delivery.spec.ts` (upload, review, approve a mapping, settle each blocker,
    spot check in one request, sign, loaded once) and 11 Inputs, client-data and admin tests pass with the default
    `both`. Full suite before the web merge: 3121 passed, only the 15 baseline failures.
- **Next: the final adversarial review of the whole change, then the merge into `main`.** Not reviewed independently
  yet: W, the ledger and mapper seam fixes, D6-API and its follow-up, D6-web; the interface-lens seam review has not
  run. Open items for that review:
  - a later file never joins a study a person named (a second study of the same label, no link offered);
  - a person cannot state the analyte or matrix of a table whose header names none (it confirms but lands nothing);
  - a batch assigned to a product keeps no parent for later files;
  - a rejected mapping's values stay active until a person excludes the region or supplies a mapping;
  - a region decision keyed by region id stops applying when a PDF re-parse renames the region;
  - the `checks` stage lacks the compound's molecular weight; OCR and a second PDF table engine are not wired;
  - the whole e2e suite with `both` has not run (12 tests have).
- **Working mode:** the session's usage limit stopped wide agent fan-outs three times mid-work. Since 2026-11-14 one
  or two agents run at a time, each committing often; branches under `/home/user/wt/` hold unmerged work only while
  the cloud container lives, so merged work is pushed at once.
- **Locked-file PR (decision 7):** D1b, `run_pi.R` passes the SD type to PI (draft
  [ayush-1610/Modeler_One_AI#173](https://github.com/ayush-1610/Modeler_One_AI/pull/173)); needs a named reviewer,
  server evidence and the owner's approval before merge. Until then PI ignores the new `error_type` key.
- **Browser tests run in the cloud container** (Chromium at `/opt/pw-browsers/chromium`,
  `PLAYWRIGHT_CHROMIUM_EXECUTABLE`), contrary to the contract's first text.
- **Open for the SME / owner:** urine/feces "not judged" into `intake_rules.yaml`; contract open questions 11.35
  (closed parameter registry) and 11.36 (the template's free-text conditions column); every rule in
  `intake_rules.yaml` stays UNVERIFIED until signed.

### 4.0a 2026-11-10: the reading agent reads every file a client delivers (read this first)
Plan `docs/plans/2026-11-10-add-data-agent-reads-everything.md` (approved by the owner 2026-11-10, decisions in §5).
R1 → R3 are merged (#157); R4 and R5 are on `claude/quirky-mccarthy-ln0y7g` (**open** until merged).
- **R1 reading queue** (`modeler_project.reading_queue`, `intake_jobs.drain/kick/sweep`): no file is dropped while a
  reading runs; every route queues; a failure stops only its file; opening Inputs restarts a stopped reader.
- **R2 documents read for data** ("Read for data", default on) and uploads in batches of 8 files / 40 MB; per-file
  limit 250 MB; the web proxy allows 500 MB / 600 s.
- **R3 reading tray** on Inputs (`GET /reading-queue`, "Read again").
- **R4 delivery pass** (`modeler_agents.delivery_pass`, agent run `A4-delivery-map`): waiting files mapped together
  (study, product, role, strength, batch, food, medium, pH per file or sheet; links across files), each value quoted
  and checked by code; kept as the reserved client-submission record `delivery`; context for each reading, never data
  (the sheet reader refuses an identity or condition constant its sheet or file name does not state).
- **R5 figure suggestions** (`modeler_project.figure_suggestions`): only a study's concentration-time or a product's
  dissolution figure, caption quoted, shown only while no table holds its values; nothing is filed for a person.
- **Next (R6):** run the owner's Desvenlafaxine delivery on the server with the configured model and score what the
  pass and the readings found against what a person reads in the files. All tests so far use scripted models.
- **Known gap:** the digitizer opens PDFs and images, not Word files; a Word file's figure must be saved as an image
  or PDF first.

### 4.0 Latest, 2026-10-23 → 2026-11-02 (read this first)
Everything below is merged into `main` unless marked **open** (#115, #116 and #117 merged on 2026-11-02).
The owner's decisions are recorded in the plans named.

**Parameter identification** (`docs/plans/2026-10-23-parameter-identification-review.md`):
- **PI-1 (#100):** the engine image builds again, with `ospsuite.parameteridentification` 2.2.0 pinned to its release.
- **PI-2 (#101):** every fit records its Hessian CI and its parameters' correlations (locked `run_pi.R`).
- **PI-2b (#103):** a non-identifiable pair is fixed at the more reliable source (its evidence grade) and the other is
  refitted (MS-01 `fix_and_refit`; locked `map.py` records the grade).
- **PI-3 (#102):** fits stay linear for now, and a parameter transform is proposed to OSP.
- **The log-scale review** (#115, `docs/plans/2026-11-02-log-scale-review.md`):
  - A parameter signed with scale "log" has only its multi-start values drawn on a log scale.
  - The optimiser and the Hessian CI work on the linear value, and `run_pi.R` never receives the scale.
  - The signed MAP did not say so; #117 adds the limitation.
  - Since B1b, a log-scaled parameter is optimised on log(value) with its CI on that scale, and the limitation is gone.
- **PI-4** (#110: options). The owner chose **A + B + D** on 2026-11-02:
  - **A:** post the two OSP requests, a log transform and a relative group, as parity with the desktop's Scaling and
    Use as Factor. They are drafted in `docs/upstream/2026-10-25-osp-pi-log-scale-request.md`. The owner confirms the
    desktop sentence, then posts them.
  - **B:** our own one-factor driver on the package's objective, so a group keeps its split
    (`docs/plans/2026-11-02-pi-4b-relative-group.md`, #119). The owner's answers of 2026-11-02: log scale in B1 too;
    B2 (a person chooses and signs the group) before B3 (the SME rule); Aciclovir as the golden model.
    - **B1 (#120, locked engine):** `run_pi.R` fits groups through one factor and log-scaled parameters on
      log(value), with the CI on that scale. Golden `pi_relative_group.R` on PK-Sim. A spec with neither runs as
      before.
    - **B1b (#121):** `fit_spec` passes the signed scale, so every log-scaled fit is optimised on log(value).
      A start whose engine ignored the scale is not used (`ENGINE_SCALE_IGNORED`). The MAP's log-scale limitation
      is retired. **Rebuild the server's engine image** with B1 before running fits.
    - **B2a (#122):** a fit group is a CPF record (locked `cpf/models.py`), signed in the MAP (locked `map.py`),
      passed to the engine by `fit_spec` and drawn as one factor by the multi-start. The grouped dapagliflozin
      refit is the reference task `dapagliflozin-refit-grouped`.
    - **B2b (#123):** the person's choice on Review & sign. The estimation plan's "Fitted as one" form asks for
      the split's source and the reason; the plan's validator checks it; the group reaches the campaign CPF and the
      MAP.
    - **The dapagliflozin refit on PK-Sim** (reference run 41495102951), with the three hepatic clearances fitted
      at S1 from the same shifted start:
      - **Grouped:** factor 0.4565 (95 % CI 0.31–0.672; truth 0.5), all 32 starts agreeing.
      - **Each on its own:** the clearances came back 67-fold apart, two at their bounds, with CIs over four to five
        decades.
      - Both campaigns escalate at S1 on the IV study's Cmax (distribution), which the grouping does not touch
        (`docs/plans/2026-11-02-pi-4b-relative-group.md`, Status).
    - **B3** (the rule that proposes a group) waits for the SME.
  - **D:** such fits still escalate unless a person groups them (B2), until B3.

**Page review 1, the Start page** (`docs/plans/2026-10-23-page-by-page-review.md` §4):
- **Built:**
  - #104 Start rebuilt from the owner's marks;
  - #105 a step that has begun is never locked;
  - #106 the agent drafts the M15 texts and a person confirms them;
  - #107 the evidence grade as a versioned rubric (`evidence_grading.yaml` 0.1, UNVERIFIED);
  - #108 projects archived, never deleted;
  - #109 the client data request on Start, products and populations on Inputs;
  - #112 Inputs blocked until Start is done.
- **The owner's answers of 2026-11-02:**
  - **Item 3 (#116):** the agent's suggested M15 rating shows only after the person rates. A difference is
    flagged and settles on one: taken, or kept with a reason.
  - **Item 4:** no "arrived" mark; Start stays as it is.
  - **Item 5 (#117, locked `map.py`):** the MAP carries the M15 assessment under its hash, and
    the report's M15 table shows it. The MAP also said what a log-scaled fit did, until B1b made it a true log fit.

**The project document library** (`docs/plans/2026-10-28-project-document-library.md`, complete):
- #111 the library page;
- #113 "+ Add data" in the sidebar (what a file relates to, JSON), withdraw and restore with a reason;
- #114 the literature agents read the library first, store open-access full text only, and record where each paper
  came from.

**Next:**
- The PI-4 B design (open: #119), then its engine PR.
- Build PI-4 B as a locked engine PR.
- The next page review, in the order of §1 of the page-review plan: Run and the campaign monitor (the owner to
  confirm).

### 4.1 Pipeline coverage — update this table in the same commit as any stage change

**What the status words mean here.** They describe **the machinery of a stage, proved on the data it has been run
with** — not that the stage has produced a client deliverable. **Done — PK-Sim** means a campaign passed that stage on
real PK-Sim, which to date is a **known-truth synthetic** campaign (the 2026-09-24 Aciclovir recovery) plus the
published OSP models; it does **not** mean the stage has passed on a real client delivery. What each stage still needs
for that is the "What is missing" column — "clinical-data proof" is exactly this gap, and it stands for S1, S2 and S5.
The furthest a real client-style project has reached is **S2, escalated** (2026-12-09, validation project 1); the
end-to-end journey has not been completed once from a user's side (T-30, `todo`). Read a status word as "the code for
this stage works on the data named in its row", and read the missing column for what it has not yet been shown on.

| Stage | MS-01 job | Status | What exists and works | What is missing | Plan item |
|---|---|---|---|---|---|
| S0 readiness | CPF completeness, data split, MAP signed | **Done** | completeness gate, split algorithm (§3), MAP generator, step-up signature; outside development a campaign starts only on a signed MAP (R0, 2026-10-18); every stage then runs within the signed MAP's time and round limits and says which it used (S3: 2 rounds) | the 1-hour goal: MS-01's S3 share of 1 h is under a fit's 15-min reserve (SME / owner) | — |
| S1 IV | fit clearance and distribution to IV data | **Done — PK-Sim** | round loop build → simulate → evaluate → diagnose → fit, fit judged in its own round; renal clearance rule; enzyme/transporter expression harvested from OSP models; PI in base units with SD/CV/CI kept in the CPF, equal weight per study (D-04); VPC gate (≥ 80 % in 5–95 %, n = 100); fit starts in parallel | clinical-data proof: the published Dapagliflozin, Itraconazole and Verapamil models as-is escalate at S1 on a short IV infusion's Cmax with AUC in band (their IV simulations round-trip identically) — an SME question on the S1 Cmax criterion (`docs/SME_SIGNOFF.md` §1) | 4 / T-30 |
| S2 oral fasted | absorption from solution (or the tablet, §6.3) | **Done — PK-Sim** | solution / rapid IR / §6.3 tablet reference; multiple dose (DI_24, DI_12_12); VPC gate; known-truth recovery of intestinal permeability exact | clinical-data proof | 4 |
| S3 formulation / fed | Weibull tablet release, fed effect | **Partial — PK-Sim** | CPF Weibull formulations; slow-release IR solids train S3; Weibull t50/shape fitted per simulation at harvested paths; known-truth recovery of t50 exact | fed sub-loop (`food.fed_solubility_factor` has no engine binding yet); dissolution-data intake (in-vitro Weibull fit) | 4 / next |
| SM metabolites | a model system's metabolites fitted to their own data (MS-01 v1.3, UNVERIFIED, D-25) | **Partial** (software) | planned only with internal metabolite data; each analyte split on its own (§3.3 rule 7); co-parents and racemic sums gated at S1–S3, metabolites reported there and gated at SM / SJ / S4 / S5; per-analyte diagnosis (diag-rules 0.6: metabolite clearance, formation rate) with fit ids `<compound>::<id>`; each analyte its own acceptance group (criteria 2026.2-draft); the system as of each CPF version beside it | proof on PK-Sim: the Itraconazole and Verapamil system campaigns as-is stop at S1 before SM (the IV Cmax question above); the Verapamil system refit (every compound freed) escalates at S1 with the parent's formation kcats at their bounds, because the co-parent's shifted parameters are not S1 candidates for the racemic sum (`docs/SME_SIGNOFF.md` §6); SME sign-off. The web system panel and the MAR's system tables are done (B5 PR 4) | B7 / T-30 |
| S4 internal validation | final CPF vs internal studies, no fitting | **Done — PK-Sim** | every trained study re-simulated once, judged, never fitted; VPC per study reported; failure escalates with §6.6 choices | — | — |
| S5 external validation | fasted and fed judged separately | **Done — PK-Sim** | external core-class studies (IV, oral, tablet, MD) judged from the final CPF, fasted / fed as separate groups; unbuildable ones named; "not achievable" with no external study | clinical-data proof; fed studies await the fed sub-loop | 4 |
| S6 prediction | sensitivity + uncertainty on the question | **Partial — PK-Sim** | runs after the signed S4/S5 gate; local sensitivity over FITTED/PREDICTED parameters; uncertainty of fitted parameters (n = 200) → AUC/Cmax intervals; verified on the server (known-truth). **VBE application (T-31, D-26, UNVERIFIED):** the signed MAP pins `vbe-crossover` with the person's inputs (never defaulted); TEST and RLD arms built from the CPF formulations, the same individuals on two seeded occasions (engine occasion qualified on PK-Sim), K trials × n with the GMR's CI, PoS per metric and joint, the F-304 gate against the observed BE study (none → NOT_VALIDATED), MAR section + M15 table + monitor card; **illustrative proof on PK-Sim** (Dapagliflozin, invented TEST tablet: AUC GMR 0.979, Cmax 0.880, run 37965688096) | the other application templates (DDI, paediatric, special populations, FIH); a real VBE with an observed BE study; correlated sampling; Temporal wiring | T-31 |
| S7 report & package | MAR, M15 table, bundle, re-run | **Partial — PK-Sim** | evidence persisted per stage; data bundle; fresh-engine re-run compared at 1e-6; MAR (MD, DOCX, PDF/A-2b) with evidence index; zip released only if reproduction passed; the PK-Sim project of each bundled simulation (`pksim/*.pksim5`, engine `convert_to_project`; not yet run in a campaign on the server); 7/7 tables reproduced on the server | MAR signature; M15 influence/consequence capture; Temporal wiring (download API and monitor card done) | Phase 3 |


**Project start-up pipeline (plan `2026-09-25-project-startup-pipeline.md`), phase coverage** — update with each phase change:

| Phase | Job | Status | What exists and works | What is missing | Plan item |
|---|---|---|---|---|---|
| spine | versions, staleness, impact, audit | **Done** | `modeler_project`: immutable artifact versions with upstream refs, computed staleness, impact preview, approvals bound to hashes, hash-chained audit (same hash as Postgres); phase rail, History page | Postgres tables (`artifact_versions`, `artifact_edges`) | T-40 |
| P0 initiate | proposal + drug name | **Done** | `POST /projects:initiate`: one upload for the proposal (PDF, DOCX, Markdown, text, CSV, XLSX → quotable pages) and the client's files, read into Inputs at once (R2b follow-up); `/projects/start` page, which lands on the Start screen (R2b). Since 2026-10-30: a project is archived with a reason, never deleted (#108); each project has its document library (`/projects/{id}/library`: who added each file, what it relates to, what the project took from it, withdraw and restore with a reason; #111, #113), and "+ Add data" in the sidebar adds files at any step, JSON included (#113) | OCR for scanned PDFs | T-41 |
| P1 brief | fixed brief, data plan, feasibility, review L1 | **Done** (software; agents need a key on the host) | brief schema §6, A1 agent on Gemini (live: 36 fields from a synthetic proposal, citations verified by code), manual editing (no reason asked since R2b) and impact preview, questions; the Start screen (R2b) shows the short brief, the ICH M15 risk, the D-28 scope gates, the pathway kinds and the checklist (provider and cross-check changed in place), with no approval anywhere since the follow-up (the brief and data-plan approvals removed; the full brief page stays to edit products, populations and data-plan statements until R3–R4); PubChem identity + RDKit cross-check; data plan from UNVERIFIED requirement templates with providers from the proposal's own statements, re-derived on every saved brief (R2b); feasibility check. Page review 1 (2026-10-28 → 11-02): Start rebuilt from the owner's marks (#104); the agent drafts the M15 texts and a person confirms them (#106); the client data request (#109); Inputs blocked until Start is done (#112); the agent's suggested rating shown only after the person rates, a difference settled on one (#116); the M15 assessment under the MAP hash (#117). Build D (2026-11-06, plan 2026-11-05 §3.4, the owner's q1): A1 drafts what the proposal implies (question, context of use, applications, formulation types, routes) with its quote and why, each confirmed on Start; the suggested M15 ratings pre-selected with the reasons (reverses #116's "shown only after rating"); of two admitted tiers the stricter pre-selected with the agent's reason, the internal target's default, 10 %, applied where no one set one (the owner, 2026-11-06; UNVERIFIED; the MAP records it and the verdicts apply it). Build J (2026-11-06): every Start field the proposal speaks to drafted with its quote, by A1 in focused passes and then by code for what A1 left (code alone with agents off), with full PBPK and systemic action as said defaults, each confirmed in place; the client request moved from Start to a download beside Inputs' "Still missing to run". Build K (2026-11-07): the drug's disposition drafted from the proposal or the FDA label; the model risk by A1 on code's question, else by the ICH M15 rule `m15_draft.yaml` 0.1 (UNVERIFIED, owner-approved fallback); "Confirm all drafts as shown"; Start says when the agent is off | A1 scored on the server's model (the set and harness built in H: `modeler_agents.evals.proposal_intake`, the answer 34 of 34), then on the owner's real proposals; SME review of the 10 % default target and of the ICH M15 draft rule (`m15_draft.yaml`); PubChem from the server; SME sign-off of the templates | T-41 → T-43 |
| P2 literature | evidence + observed data, L2a | **Done** (software; agents need the server's network) | evidence register (unit conversion and A–D grade by code, conflicts, coverage, P2 gate; since R3a every item counts unless excluded with a reason, and a correction that moves a value to another parameter holds it for a person), agent A2 on Europe PMC with misfiling rules in code (a % bound as fu, fe as the GFR fraction, a sentence as a value: refused or converted, R3a) (mocked here; unreachable from the build container), manual path, access requests, observed datasets with origin, agent A3 (row-quoted tables), human-calibrated digitizer with overlay approval (since R3d it lists a PDF's figures, crops the page to one or to a region drawn by hand, and zooms; the dataset keeps the crop), L2a page; real-data rule through the campaign (origin per study, TEST ONLY verdicts, S4/S5 signature refused on non-real data outside exploratory projects). Since 2026-10-30: the evidence grade is a versioned rubric (`evidence_grading.yaml` 0.1, UNVERIFIED; a prediction never outgrades a measurement, human in vitro below in vivo; #107); A2 and A3 read the project's library first, store open-access full text only and record each paper's provenance (#114); a withdrawn document is no longer a source (#113). Since 2026-11-05 (build B): PubChem, the FDA label (openFDA) and ChEMBL are read by code at the project's start, their plain values proposed quoted and graded, then A2 on the rest (60 turns when it starts on its own); the Inputs page shows A2's progress | live A2/A3 runs from the server; the structured sources' live answers checked on the server (`python -m modeler_agents.structured_sources`); rule on the Temporal path; SME sign-off of the grading rubric | T-44 → T-46 |
| P3 client data | Excel, dissolution, L2b | **Done** (software; Weibull equation to confirm on PK-Sim) | **The Data room (2026-11-22, beside the old path; §4.0d):** any delivery read by code (OCR for scans, turned pages, delimited exports), five agents describing tables and quoting facts behind code's checks, analysis sets / means / NCA / dissolution / solubility by `dataroom_rules.yaml` 0.1 UNVERIFIED, decisions, data requests A–D, the PK-Sim input sheet and Send to the model; its API and page (rail of sections, source drawer, printable evidence report, branch `dataroom-api-web`); proved on the owner's second sample delivery with hand-written descriptions (the kickoff's sets and exposures reproduced); the agents' score on it is open. client-data template read with no AI (cell-referenced CLIENT datasets and evidence), header triage + agent A4 (quote-checked), a guided sheet reader for any other workbook (form filled from the sheet with cell-quoted units / dose / LLOQ, times down or across, no-sample cells; the recipe JSON stays as the record), documents for PDF/Word/CSV/MD, reconciliation with the data plan (mapped dissolution and TEST-vs-RLD pairs counted), P3 gate with not-from-the-client, get-from-literature, or an accepted literature cross-check; dissolution profiles, checks, f2 (UNVERIFIED ruleset), Weibull fit in PK-Sim parameterization proposed as release-model evidence; L2b page. Since R3c the reading agent (A4, `modeler_agents.sheet_reader`) proposes each data sheet's reading from code's first filling, every proposal checked by code (quotes in their cells, units / LLOQ / dose / n quoted, never guessed, the reading applied without a problem); the person checks and saves, on the Inputs Studies tab or this page. Evaluation set (`modeler_intake.reading_eval`, 11 synthetic layouts with known answers): code's first filling reads **11/11 exactly since 2026-11-05** (5/11 before: subject columns headed "Subj 1", an n in a note, decimal commas, an SD column with its unit, times across as numbers, "NS", a Mean row's verified n). **The reading agent on the server's model** (`qwen-coder` behind LiteLLM, 2026-10-22, before that change): 6/11 exactly on its own, and with code's filling kept where the agent proposes nothing (as the tool does) 8/11; the set needs new layouts to keep measuring. The unwired mapping agent (`data_mapping.py`) is retired. **Page review 2, Inputs (2026-11-03):** each client file is tagged at upload (I1a); the source opens in a centre peek on every page (I1b); **the client's data loads only once a person confirms its group inline** (a study, a product, a file's compound values), with conflicts and questions settled on the card by selecting an option, no reason asked (I2; `client_reconciliation.yaml` 0.1 UNVERIFIED); **across files (I3, 2026-11-05):** one study whatever the files call it (ids written differently made one, a "Same study?" link asked when an upload tag names the study otherwise), a profile given by two files loaded once with both named, differing profiles and dissolution a conflict (the selected dissolution file drives the product register), the delivery evaluation set (`modeler_project.delivery_eval`, 5 synthetic deliveries, all found perfectly); **client PDF and Word (I4, 2026-11-05):** code's page inventory at upload, and the reading agent (A4, `modeler_agents.document_reader`) proposing study facts, concentration and NCA tables, dissolution tables and study-name links, every value quoted and checked by code against its page; a protocol's facts compared with the PK sheets' on the study card; 3 document deliveries added to the evaluation set (their answers pass code's checks; the server model's score not taken yet); **I4b (2026-11-05):** the subjects' demographics from a document become the study's individual (D-29) once a person chooses its PK-Sim population and sex; a product's composition shown as reported; one product or batch however the files write it, and "Same product?" / "Same batch?" asked from a document's words; **I4c:** the template's demographics columns are the study's facts too, and a batch is linked within its product; 12 deliveries in the evaluation set; **plan `2026-11-05-client-data-review-and-agents.md` (revision 2, the owner's answers), build A:** each client file shown on the area its tag names (or its content's reading, for an "other" file), "This file is…" on each card and in the files view, "Add files" in each area, and the literature agent's progress in place of "already running"; **build B:** the compound's values from PubChem, the FDA label (openFDA) and ChEMBL, read by code at the project's start and proposed quoted and graded (`modeler_agents.compound_sources`), then the literature agent on the rest; **build C1:** each study's datasets and each product's dissolution profiles shown as data on their cards (chart, code's NCA statistics, the points), one card at a time past three; **build C2:** each data sheet read by code on arrival, a complete reading saved at once and one needing the study's facts asking only those on its study's card (a document's value offered); client PDF and Word files read by A4 on arrival when agents are on; build D (Start proposals pre-selected, merged); **build F:** with agents on, the sheets code could not sort sorted by A4 on arrival and each sheet whose code reading has a problem read again by A4 (kept only when its check is clean, saved at once when complete), and every reading saying what it left out and changed, cell by cell (`modeler_intake.cleaning`); **evaluation G:** messy deliveries scored end to end (`modeler_project.arrival_eval`, 36 of 36 after five reading fixes it found); **build I:** A2 searches each open input side by side (4 at once, 12 turns each), and another project's literature values for the same drug are reused with the person's consent, never a client's; **build L:** what a data sheet does not say (the dose, the number of subjects, the dosage form, what the study is for) pre-filled from the sheet, the documents naming the study, Start and the data plan, each with its source; **the intake rebuild (2026-11-13 → 14, plan `2026-11-12-client-data-intake-redesign.md`, on the integration line, not yet on `main`):** beside today's readers (`MODELER_INTAKE_PIPELINE=both`, rollback `legacy`), every arriving file is stored and recorded, parsed once into a source model (workbooks, delimited files, Word, PDF tables and prose, ZIP), mapped by an approved layout, the rules or the table mapper (code reads every value; the model sees no body digit), written to a hash-chained ledger with an anchor per value, counted for silent loss, checked per study, reviewed by exception on the Delivery section with every value's source beside it, spot-checked, signed with step-up and landed once; the value-level scoring harness (D0) for the analysts' answer key; rules in `intake_rules.yaml` 0.1 (UNVERIFIED); software-tested on synthetic deliveries only (Exampleamide) | the reading agent scored on the server's model; new sheet layouts in the reading evaluation (toward T-21's 30); OCR for scans; the owner's real files scored on the server; **for the rebuild:** its final review and merge into `main`; the analysts' answer key and the baseline score on a real delivery (G1, decision 8); the 30-day format inventory (decision 5); SME sign-off of `intake_rules.yaml`; a GPU for the table mapper (decision 4); the whole e2e suite with `both`; D1b (#173) | T-47 → T-48 |
| P4 inputs | CPF from evidence, readiness | **Done** (software; engine dry run on the server) | since R3a the inputs assemble themselves after every change, from every value not excluded, and the source-selection rule D-32 (v0.1, UNVERIFIED) picks each parameter's value: within 10 % one value with all its sources, within 2-fold the best source, beyond it a person keeps one, never averaged; demographics never silent (D-29: entered, or the healthy adult default chosen by a person and listed as a MAP limitation), a multiple-dose study needs its regimen, roles proposed by the MS-01 split before the plan and blinding by them (D-33); CPF v1 assembled from evidence with ValueOrigin Source/Method (harvested) and evidence ids, process bindings from the harvested table with person's choices, study catalog with origins, readiness (S0 rules, formulations, real data, split, software build of every planned simulation), a to-do list on the page that settles each open item in place (keep one of several values, correct a placeholder / template / unknown target, pKa acid or base, MW from the brief's PubChem record, accept datasets; ids the builder does not place are kept out of the CPF), named acceptance, hand-over to the campaign path, `/inputs` page | PK-Sim dry run (load every snapshot) on the server; Individuals/Populations from study demographics | T-49 |
| P5 plan | canvas, MAP from plan, L3 | **Done** (software; A5 on a live provider pending) | ModelPlan from the MS-01 default (equals `generate_map` when unchanged), userLocked choices, live validator (§3.3 rules), A5 proposals checked by code, diff, MAP from plan with fit policies and reasons, Part 11 signature (MIDD lead), campaign inputs staged; the model risk set by the person (never assumed) and the campaign's time budget set in the plan (default 8 h, R0); signed deviations after the signature (D-14: new MAP version superseding the signed one); external values blinded until the MAP is signed (D-15, audited reveal); `/plan` with Overall Data, D3 drag-and-drop DAG, D1/D2 — see `docs/P5_PLAN_CANVAS.md`; **since R4a it is Step 3 · Review & sign**: the review table (every input with its source, quote, grade, flags, who supplied it, a display-only confidence, filters, exclude with a reason), the studies' roles with leave-out, and credibility (the model risk, the budget split as the MAP signs it, the limitations, which now include the brief's stated assumptions); **since R4b** the estimation plan (every numeric parameter fixed or estimated, bounds proposed from MS-01 §2.2's defaults, `fit_bounds.yaml` 0.1 UNVERIFIED, D-34; validator: inverted or implausible bounds refused, wider than MS-01's default acknowledged, a measured fu flagged), the validation plan (S4/S5 under the MAP and what follows a failure) and the tier's acceptance criteria with a stricter internal target only; **since R4d** the signed MAP records each fit's bounds, the plausibility ranges and the internal target, the verdicts apply the target to internal AUC/Cmax and judge by the signed criteria (D-35), and a pilot or production start refuses a CPF departing from its MAP (D-36); **since R4c** the applications: the VBE panel (the `vbe-crossover` inputs set with a reason, never defaulted, what is missing shown) and each of the brief's applications with what the campaign does with it, the ones S6 cannot run a warning acknowledged into the MAP's limitations; **since D-37 (2026-10-22)** every MS-01 fit candidate a person neither estimates nor holds fixed is fitted, when the diagnosis names it, within MS-01 §2.2's default bounds (a fit policy in the campaign CPF, signed in the MAP and listed in its limitations; `:hold` / `:release` with a reason; UNVERIFIED; not yet run on PK-Sim) | A5 on a live provider; T-56 run again with D-37 on PK-Sim; a parameter signed with scale "log" is optimised on its linear value: only the multi-start's start values are drawn on a log scale, the optimiser's steps and the Hessian CI are linear, and `run_pi.R` never receives the scale (review: `docs/plans/2026-11-02-log-scale-review.md`; the MAP to say so, a locked `map.py` change); blinding of source documents (D-15 covers platform views); S6 simulating the brief's prediction regimens, and the DDI / special-population templates (a locked `map.py` change and T-31) | T-50 |
| SJ / feedback | non-linear backend | **Partial** (software) | model sets on every verdict; memoized engine runs (S7 re-runs exempt); no-regression gate after every fit stage that changes the CPF; SJ joint refinement (MS-01 v1.1, UNVERIFIED) and the joint fit as the regression remedy; change ledger (every parameter change and the verdicts it moved) and influence map (structural from the MAP, S6 sensitivities) on the monitor and in the MAR; external-validation feedback cycles (MS-01 v1.2, UNVERIFIED: diagnosis with S5 sensitivities, signed limitation / learn / new evidence / stop, MAP deviation, guardrails) | run_pi.R weights per study; feedback cycles and SJ on Temporal; A6 feedback proposals; all to verify on PK-Sim (T-56) | T-51 → T-55 |

Roadblocks R1–R13 are defined in the active plan. **Evidence rule:** a stage is "Done" only when a campaign has passed
it on real PK-Sim, not on a stub or the analytical stand-in.

**Session 2026-09-24 (late), in brief.** GitHub Actions runs again (repo public): the reference matrix runs on
every push. Run 24 found, and these commits fix: processes a published simulation switches off (Omeprazole poor
metabolisers, Metformin Morrissey), model values it leaves at default (Alfentanil Kharasch 2012), a tablet's "Use as
suspension" (Clarithromycin, Voriconazole, Dabigatran), DDI arms named "with Perpetrator (X)" and paediatric studies
being fitted, per-project CPF storage (two projects on one drug overwrote each other), readable study ids. Run 26 then showed, and later commits fix: pre-PK-Sim-10 individuals' expression (Voriconazole), calculation methods taken from the simulations, per-simulation solver settings, the water given with each oral dose (Verapamil, Itraconazole, Dabigatran, Ketoconazole), every meal of a simulated regimen, administrations at one moment as one dose, the Ketoconazole system. Residuals of 1e-6 to 3e-5 of the peak with AUC ratios 1.00000x (Metformin, Omeprazole, Itraconazole system) are not yet explained. Run 35 (da2b2c8, last on Actions): every pair identical, within 1e-3, or labelled; Ketoconazole fixed by its compound settings; its Verapamil and Ketoconazole system round trips finished but were not read. From here the reference checks run on the server (`deploy/reference/run_all.sh`); the Actions reference workflow is manual and the repository private. Added:
`.pksim5` projects in the S7 package, the example seeder (`deploy/server/seed_examples.sh`), "Your own compound" in
the wizard, `docs/USING_THE_TOOL.md`. OSP Rifampicin's Stone 2004 dataset (labelled mg/l, values ~1000× too low) is excluded from the import by the owner's D5 decision of 2026-10-09 (`pbpk_domain/reference/exclusions.yaml`); the published data are not altered. This cloud session cannot reach the server (LAN only, no Tailscale).

### 4.2 Platform

| Component | State |
|---|---|
| Execution | Single-node `LocalExecutor` (in-process, same activities) — **used**. Temporal workflows — built, tested, not deployed |
| Persistence | File-backed `ReadStore` / `WriteStore` under `MODELER_READ_ROOT`: **used**. PostgreSQL 16 on the server (`deploy/server/postgres.sh`, no sudo, 2026-10-15) runs the schema (T-05: RLS, append-only Part 11 tables, the API's login unable to change or remove their rows), with nightly backups restore-checked. Keycloak runs on it (`MODELER_KEYCLOAK_DB=postgres`). **Part 11 records (P2, 2026-10-15):** in production
(`MODELER_PART11_STORE=postgres`, required) every audit event is copied there before its file line is written (file
chain's hashes, gaps backfilled) and every signature is a row; `postgres.sh verify` checks the copy nightly. The other
records (projects, campaigns) stay in the file stores |
| Auth | **Keycloak OIDC + step-up (T-06): built and tested on Keycloak 26.7.5; switched on per server** (2026-10-13). `deploy/server/keycloak.sh` runs Keycloak without sudo (HTTPS 8443, back channel 8080). The realm (`deploy/keycloak/realm-modeler.json`) has loa2 = the password + TOTP at every signature. The web signs in with PKCE (`apps/web/lib/oidc.ts`, `proxy.ts`, `StepUpDialog`) and serves HTTPS (`apps/web/server.mjs`). With `MODELER_OIDC_ISSUER` in `~/.modeler-secrets.env`, `_env.sh` runs **production** (DEV verifier refused). Without it, **pilot** (`DevVerifier`, **DEV ONLY**, not Part 11). `/health` reports the deployment and the verifier. Keycloak's database: PostgreSQL once `postgres.sh` is installed (2026-10-15). **Project access (P3, 2026-10-15):** the token's `projects` claim plus the platform's own memberships (`modeler_project.members`): a project's creator and the people they add on the project page, each change audited |
| Object store | `file://` — used. MinIO presigned I/O — not built |
| Engine | Real PK-Sim on the server, and on the Mac through Docker (`deploy/dev/docker_engine.sh`, image from `services/engine-worker/Dockerfile`; set `MODELER_ENGINE_COMMAND="bash <repo>/deploy/dev/docker_engine.sh"`). `deploy/dev/stub_engine.py` (synthetic) and `analytical_engine.py` (one-compartment) are **software fixtures only — never PBPK evidence** |
| Deployment | `deploy/server/` scripts: run / stop / status / autostart (cron `@reboot` + watchdog, installed 2026-09-24) / Tailscale (installed userspace, awaiting the owner's login). Redeploy from the Mac: `bash deploy/dev/deploy_to_server.sh` |
| Architecture | Layers L0 `pbpk_domain` … L6 `modeler_api`, L7 web, enforced by `tests/architecture/` (imports, API contract snapshot, parameter vocabulary, locked-file hashes) — see `docs/ARCHITECTURE_BOUNDARIES.md`. Phases 1–9 done (2026-10-09); no recorded boundary exception left (the engine runs behind `modeler_contracts.ports.engine_factory`), every API answer typed (`modeler_api.views`, the owners' content models), one owner module per artifact kind, job state shared by every process on the root (`modeler_storage.jobs`, `file_lock`); locked files change only with the owner's approval |
| Web | Light design system by default with dark on request (R2a: tokens in `globals.css`, a theme toggle, the kit in `components/kit`), a step bar (Start, Inputs, Review & sign, Run from `GET /projects/{id}/steps`) on every project page, the Start screen (R2b, `/projects/{id}/start`), the Inputs workspace (R3b, `/projects/{id}/inputs`: Compound, Formulations, Individuals, Simulation settings and Studies tabs with "Still missing to run", no acceptance), project wizard (starting points from `GET /templates`: the published Dapagliflozin model with real data, or the labelled illustrative quick check), data intake, campaign monitor with fold-error gauge and engine label (red banner for a software-fixture run), review inbox (feedback decisions with their diagnosis), start-up pipeline pages (brief, requirements, evidence, client data, inputs, plan canvas), monitor with development history, influence map and feedback timeline. No sample-data fallback: pages state the real problem. Playwright flows in `apps/web/e2e` (**91 spec files**, pass on the stub engine; the PK-Sim run of the same flows is pending). A waiting escalation opens as a dialog on the project and campaign pages (R0); the P6 rail follows the project's campaigns. Since 2026-10-30: the sidebar's "This project" section ("+ Add data" and the Project Document Library), Projects with Archive / Show archived |

### 4.3 Task status (specs in §2)

| Task | Status |
|---|---|
| T-01 → T-09, T-11, T-18, T-25 | Done |
| T-12 | Done. Qualification inside the image on every PR and `main` push; publishing from `main` (push by digest, SBOM, cosign, registration record) first ran on `542e78d` (2026-10-08) after the lower-case image name fix: `ghcr.io/ayush-1610/modeler_one_ai/modeler-engine@sha256:9f5e14e62c2058730ad41e434905949088165699465c2ccd4c06b139d8998a12` |
| T-03 | Done — server acceptance (a CPF reconstructed from Dapagliflozin regenerates it) folds into the Phase 4 importer |
| T-10 | Partial — Weibull/Dissolved formulations, individual overrides (`indiv.*`), per-study published individual, study weight/height, expression overrides (`expr.*`), pH-solubility tables, IV bolus protocols (`IntravenousBolus`), simulation values scoped to a route (`sim[oral|iv].*`), a process selected on another molecule of the individual (`molecule.*`, Dabigatran ABCB1 on P-gp), an unset plasma protein binding partner kept unset, regimens of phases (loading dose then maintenance, unevenly spaced doses, a phase's own infusion time: `StudyRecord.dose_phases`), published expression profiles verbatim (`expr.profile.*`), solubility / intestinal-permeability alternatives per product and food state (`<id>@<alternative>`, `alt.select`), every meal with its time, template and values (`StudyRecord.meals`), processes a published simulation switches off (`StudyRecord.inactive_processes`: poor metabolisers, classed PGX); processes: specific FO/MM, liver-microsome MM, recombinant-CYP MM/FO, intrinsic FO, total hepatic and renal clearance, GFR, transporter MM / Hill / vesicular assay, competitive / noncompetitive / mixed / irreversible inhibition, induction, specific binding (names harvested from the OSP library). Model systems (plan `2026-09-24-multi-compound.md`, approved): `ModelSystem`, system import, multi-compound build (formation, per-compound protocols, observers), round trip per analyte, engine outputs per path, campaigns (API `PUT /system`, per-analyte evaluation, only the fitted parent gated — phase 2 needs the MS-01 amendment). Particle dissolution (monodisperse) and binned products placed (Ketoconazole). Missing: Table / Lint80 formulations, polydisperse particles, Populations block, biliary clearance |
| Phase 4 reference runs | OSP library (25 public JSON snapshots): **22 import S0-ready as single compounds (Voriconazole added with loading-dose regimens), Dabigatran as a system** (2026-09-24; 3 before), gaps named per drug by `deploy/reference/portfolio.py` — Warfarin (racemic data vs enantiomer compounds, no compartment in its data) remains; Ketoconazole (particle formulation) and Voriconazole (loading doses) are placed. Round trips on PK-Sim (`.github/workflows/reference-models.yml`): Dapagliflozin 28/34 within 6.3e-5 of the peak; Rifampicin 20/21; Midazolam oral gap traced to per-simulation gut-wall permeabilities (fixed, re-run pending). Round trips on PK-Sim, run 14 (2026-09-24): every parameter identical for Dapagliflozin (25/34 curves within 1e-6, the rest by design or 2e-6–2e-5 solver noise at high doses), Rifampicin (20/21), Midazolam (all but Bornemann "1 h before a meal", 0.015, and Mikus 2017, now labelled mixed-route); Dabigatran system: IV exact, oral 2-fold off, fixed afterwards (ABCB1 selected on P-gp); Alprazolam and Alfentanil gaps (route-scoped values, IV bolus, binding partner) fixed afterwards, to be confirmed by the next run |
| T-13 | Done (Temporal) + single-node `LocalExecutor` |
| T-14 | Done — ruleset **UNVERIFIED** pending SME sign-off (T-30) |
| T-15, T-17, T-20 | Done — agent `RunStore` still file-backed |
| T-16 | Done — but the MAP never schedules S4/S5 work (R1) |
| T-23, T-24, T-32 | Done as libraries — not wired into campaigns (R9). **T-32 V1 (2026-10-22):** the validation pack renders IQ from `deploy/server/qualify.sh iq` (10 checks: deployed from a clean `main`, locked files, dependency locks, the PK-Sim packages against the engine catalog, the engine identity, PostgreSQL migrations, Keycloak's version, the API, production sign-in, the web) and PQ from the T-56 trace's `pq.json` (real PK-Sim, a production run, the package, every number traced, no MAR issue, the reproduction, the 1-hour goal); a campaign records the deployment it ran under. **IQ on adt-server: PASS (2026-11-28, `main` @ 15b137ec)**, record `~/modeler-data/qualification/iq-20261128T200919Z.json` on the server: IQ-01, 02 and 04–10 pass, IQ-03 recorded. The first run that day (b608a394) failed IQ-10 only, because `qualify.sh` asked the HTTPS web over HTTP (fixed in ayush-1610/Modeler_One_AI#203); its FAIL record stays beside it. PQ not yet run: it needs a real PK-Sim production run on the server (the T-56 trace's `pq.json`). **URS v2 (2026-10-23, DRAFT for QA review):** `docs/validation/requirements.yaml` (locked) has 44 requirements, every traced id covered with no gap; F-401 corrected to the M15 table, the audit trail is F-404 |
| T-26 / T-27 / T-28 | Built — Playwright create-project flow + failure-mode flows written and passing (stub engine); intake / review-inbox decision flows not yet; wizard offers 12 published OSP models with real data |
| Remaining to the goal | `docs/plans/2026-09-24-remaining-to-goal.md`: plan exit ≈ 7–11 sessions, regulator-reviewable product ≈ 22–34 sessions + SME time. Verification blocked on GitHub Actions minutes; `deploy/reference/run_all.sh` runs the same checks on the server |
| T-19, T-21, T-22, T-29 | Not started |
| Parameter identification review (PI-1 → PI-4) | PI-1, PI-2, PI-2b, PI-3 merged (#100–#103); the log-scale review (#115); PI-4: A + B + D decided 2026-11-02, B to build (locked engine PR, golden case, PK-Sim qualification, SME). See §4.0 |
| T-30 | Human (SME / QA sign-off) — pending. The list of everything to sign, with files, versions and open questions: `docs/SME_SIGNOFF.md` |
| T-31 | VBE done (B6, 2026-10-09: typed template registry, MAP applications, engine occasion, S6 trials, F-304 gate, report, illustrative PK-Sim proof; UNVERIFIED, D-26). DDI, paediatric, special-population and FIH templates not started (`ddi-cyp3a4-victim.yaml` exists as a DRAFT template without a runner) |
| Start-up pipeline T-40 → T-50 | Done in software (plan `2026-09-25-project-startup-pipeline.md`); A1–A5 agents run with scripted models in tests; since 2026-10-06 they use the owner's in-house model (LiteLLM proxy → Ollama qwen3-coder 30B, alias `qwen-coder`) with Ollama web search as a tool — check it on the server with `python -m modeler_agents.llm_check --search` (the cloud container reaches neither); D-14 deviations and D-15 blinding built |
| Non-linear backend T-51 → T-55 | Done in software; Temporal parity (SJ, feedback cycles) and A6 feedback proposals not built; PK-Sim acceptances pending |
| Architecture refactor (phases 1–8) | Phase 1 done (guardrails, web and API-image CI jobs, API Dockerfile, secret-scan fix); phase 2 done (one configuration reader per process, injected; `api_settings` fixture; known gap: one variable, several defaults — `docs/ARCHITECTURE_BOUNDARIES.md` §3a). Phase 3 done: `modeler_storage` holds the Postgres audit trail, the read model and the repositories; the API and the orchestrator no longer import each other (`CampaignRunner` port); 35 boundary exceptions remained at that point. Phase 4 done (2026-10-08): one parameter registry in `pbpk_domain` (`parameters/registry.yaml` 1.1, UNVERIFIED, locked) that every table of CPF ids reads; `total_cl` is an alias of `elim.hepatic.total.plasma_clearance`, `ehc_fraction` refused until its Individual path is harvested. Each `MODELER_*` variable has one default and a production deployment must set them (`MODELER_DEPLOYMENT=production`). Phase 5 done (2026-10-08): `modeler_api.deps`, the agents seam `modeler_api.agent_jobs`, deterministic helpers in `modeler_intake`, services out of the routers; 4 exceptions remained at that point. Phase 6 done (2026-10-08): `Envelope[T]` and a response model for every P0–P4 and escalation route (shapes kept; the OpenAPI snapshot carries them); one writer per artifact kind (`brief_ops`, `inputs`, the new `map_artifact` for the signed MAP) and only owner modules read stored content (`DocumentRecord`, owner accessors); both guarded by ratchets in `boundaries.toml` with no exceptions left. Phase 7 (frontend seams, `openapi-typescript` 7.13.0 approved 2026-10-08): 7a done (web types generated from the snapshot, drift check in `npm run typecheck`); 7b done (the pages read every typed answer as `Schema<…>` / `Narrow<…>`); 7c done (one API client in `apps/web/lib/api.ts`, typed by route; `test_web_client.py`); 7d done (`useResource` / `useMutation` in `apps/web/lib/hooks.ts`, a change refreshes the phase rail; one stylesheet per feature in `apps/web/app/styles/`). Phase 7 done (2026-10-08). Phase 9 (every remaining route typed, API and web; plan `docs/plans/2026-10-09-phase-9-typed-api.md`): 9a done (the response ratchet covers every router; 37 untyped routes and 5 open answers recorded in `boundaries.toml`); 9b done (the P5 plan typed, the canvas on the hooks; 24 untyped left); 9c done (projects, CPF, studies, templates and the guided flow typed; `modeler_storage.records`; 12 untyped left); 9d done (campaign and escalation records shared by the runner and the API; every route has a model); 9e done (the evidence and dataset answers are the owner's `EvidenceItem` / `ObservedDataset`; no open answer left; the web's untyped helpers removed). Phase 9 done (2026-10-09). Phase 8 done (2026-10-09): 8a the locked artifact store writes versions and blobs whole and locks approvals across processes; 8b job leases (`modeler_storage.jobs`) replace the per-process running sets, read-model and agent-run writes lock across processes, a decision is claimed once; 8c the engine port, no boundary exception left. **Today: 0 `[[allow]]` entries in `tests/architecture/boundaries.toml`.** |
| Production readiness (K1–K3, P1–P3) | Built and tested, in PRs #60–#65 (2026-10-13 → 15), merged in that order by the owner: Keycloak sign-in with a step-up at each signature (K1–K3), PostgreSQL on the server with nightly backups (P1), Part 11 audit events and signatures copied to PostgreSQL in production (P2), project members kept by the platform (P3). **Live once the owner runs the go-live steps in §4.4** |
| P0–P5 redesign (owner, 2026-10-15) | The owner marked all 104 rows of the P0–P5 field map (2026-10-17) and answered the open questions (2026-10-18); the decisions and the order are in `docs/plans/2026-10-18-run-integrity.md`. **R0 run integrity: built** (branch `run-integrity`, PR to `main`). **R1 the redesign on paper: approved by the owner on 2026-10-18** (`docs/plans/2026-10-19-p0-p5-redesign.md`, D-27 to D-31; the owner's screen notes folded in). **R2a, the foundation (themes, kit, step bar, steps API): built.** **R2b, the Start screen (`/projects/{id}/start`: short brief, ICH M15 risk from its two ratings, D-28 scope gates, a checklist that follows the brief, no approvals): built** (#73), **with its follow-up** (one upload with the client's files, the R2 approvals removed, pathway kinds, the viewer on the proposal; replaces the duplicate #74). **R3a, values flow in (backend): built** (branch `inputs-flow`: D-32 source selection v0.1 UNVERIFIED, D-29 demographics, MD regimens, D-33 roles and blinding, A2 misfiling rules, inputs that assemble themselves). **R3b, the Inputs workspace: built** (branch `inputs-workspace`: one page in five tabs, the typed `GET /inputs` rows, the side list "Still missing to run", no accept buttons). **R3c, the reading agent for client sheets: built** (branch `sheet-reading-agent`: A4 proposes each data sheet's reading, checked by code; the sheets read on the Studies tab; an evaluation set with code's baseline; the agent's score is taken on the server). **R3d, figures inside a PDF: built** (branch `digitizer-figures`: the figure list, crop and zoom; built before R3c, which needs the server's model to score). **R4a, Review & sign around one review table: built** (branch `review-sign`: the review table, studies and roles, credibility with the MAP's budget split and limitations). **R4b, the estimation and validation plans and the tier's criteria: built** (branch `estimation-validation`; MS-01 §2.2's default bounds proposed, D-34). **R4d, the signed MAP binds the fit bounds and the internal target: built** (branch `map-binds-fits`, locked `map.py` and `acceptance.py`; D-35 verdicts by the signed criteria, D-36 the run's CPF checked against the MAP). **R4c, the applications on Review & sign: built** (branch `applications-panel`: the VBE panel, the brief's applications with their support status). **R4 is complete.** **R5, the old pages removed: built** (branch `remove-old-pages`: the Quick start wizard, the brief, Literature, Client data and Add data pages, the evidence, client-data and inputs approvals, `inputs:publish` and the phase rail's `/phases` are gone; what only they offered moved to Start and Inputs; a published OSP model of the drug is a source on Inputs; the T-56 kit settles only what Inputs leaves to a person and reaches the same CPF). **The redesign R0–R5 is complete.** **Page review 1, Start (2026-10-25 → 11-02):** see §4.0; the next page in the order of `docs/plans/2026-10-23-page-by-page-review.md` §1 is Run and the campaign monitor. |
| T-56 | Kit built and checked in software (`deploy/proof/run_t56.py`, README there): P0 → P5 from a mock proposal with the published model's cited values and datasets, the owner's acceptances, the MAP signed in the UI, then start / watch / trace. **Run on the server's PK-Sim (2026-10-22, after R5):** campaign `camp_bc05bdd4096748298bf2048921baae46`, engine `pksim` (`Rscript run_job.R`); `trace.md` resolves every one of the CPF's 42 parameters to its evidence and the model, every one of the 40 judged studies to its dataset and publication, and every number in the MAR (17 evidence-index entries); the MAR has no report issue and its re-run reproduced; no broken link. The campaign took 9 min of its 60-min budget. It is the PQ evidence for the validation pack |

### 4.4 How to run

```bash
make sync && make test && make lint          # Python: uv workspace, pytest, ruff
npm --prefix apps/web run typecheck           # web
npm --prefix apps/web run build
npm --prefix apps/web run e2e                 # Playwright: starts its own API + web; stub engine unless
                                              # E2E_ENGINE_COMMAND="Rscript $PWD/services/engine-worker/r/run_job.R"
```

On the server (one URL, `http://<server>:3000`): `deploy/server/run_modeler.sh`, `stop_modeler.sh`,
`status_modeler.sh`; `install_autostart.sh` once. Configuration lives in `deploy/server/_env.sh`.
Engine checks on the server: `Rscript services/engine-worker/golden/golden_roundtrip.R …` and
`services/engine-worker/scripts/verify_run_round.sh`.

**Going live (pilot → production), in this order.** The details are in `deploy/keycloak/README.md`.
1. Merge #60 → #61 → #62 → #63 → #64 → #65, then deploy `main` from the Mac (`bash deploy/dev/deploy_to_server.sh`).
2. On the server: `bash deploy/server/postgres.sh install`, then `bash deploy/server/postgres.sh env >> ~/.modeler-secrets.env`.
3. `bash deploy/server/keycloak.sh install`, `admin` (the owner types the administrator's password into Keycloak
   only), `start`. Keycloak runs on PostgreSQL ("Keycloak's database" in the README).
4. Create the users in the admin console: their tenant and realm roles. The `projects` attribute is optional since P3.
5. `bash deploy/server/keycloak.sh env >> ~/.modeler-secrets.env`, then `bash deploy/server/stop_modeler.sh &&
   bash deploy/server/run_modeler.sh`.
6. Check:
   - `curl -s localhost:8000/health` answers `"deployment":"production","verifier":"oidc"`;
   - signing a test record asks for the password and the authenticator code;
   - `bash deploy/server/postgres.sh verify` reports OK.

### 4.5 Earlier session notes (2026-09-15 → 16) — kept for the engine facts

**T-01 done (2026-09-15).** Engine verified on the project server (Intel Xeon Silver 4510, 48 logical cores, Ubuntu
24.04). The server has no sudo and no `/data`; the engine was installed under `~/modeler-engine` via Miniforge R 4.6.1
(`ubuntu_engine_check.sh` was made sudo-optional and conda-R aware). Golden round trip + fitting smoke test pass;
benchmark: single run 0.506 s, 1-core batch 0.4214 s/run, **47-core batch 0.00555 s/run (75.9× speedup)**, PI 0.36
s/eval. The 1-hour campaign budget is met comfortably (full IV→oral→fed with 32 multistart each ≈ 20 min). D1 confirmed.
Engine image also passes the same golden tests; `initPKSim()` needs a writable cwd (image sets `WORKDIR /home/engine`).

**T-02 done (2026-09-15).** `services/engine-worker/r/harvest_catalog.R` + `scripts/fetch_reference_snapshots.sh` +
`scripts/harvest_catalog.sh`; Python loader `pbpk_domain.catalog` (17 tests). Validated end-to-end (R→JSON→Python)
against the OSP Dapagliflozin/Midazolam/Itraconazole/Rifampicin models. Key harvested facts (see the
`osp-engine-facts` memory): compound processes have no Name (identified by InternalName+Molecule+DataSource); the
simulation selection Name is `{Molecule}-{DataSource}` / `Glomerular Filtration-{DataSource}` (SystemicProcessType=GFR)
— confirmed across all 4 models, validating `validation.process_selection_for`. The authoritative
`golden/catalog.json` was harvested on the Linux server (2026-09-15): all four OSP models + the example snapshot load
in the engine (`roundtrip_ok=true`), and its content matches the macOS harvest exactly (cross-platform check). Committed
with `golden/fixtures/*.json`; `tests/test_engine_catalog.py` pins its invariants in CI. Re-run
`scripts/harvest_catalog.sh ~/modeler-engine` whenever the engine image changes.

**T-03 done (2026-09-15).** `pbpk_domain.cpf`: versioned parameter document + record (§2.1), S0 completeness gate
(§2.2), catalog binding (`bind` → `BuildPlan`, `BindingError`/NO_ENGINE_BINDING), `build_from_cpf` /
`SnapshotBuilder.from_cpf` snapshot regeneration (deterministic; unsupported processes reported in `unresolved` for
T-10), JSON Schema at `packages/pbpk-domain/schemas/cpf.schema.json` (20 tests). **Remaining acceptance (server):** a
CPF reconstructed from the Dapagliflozin snapshot regenerates a snapshot that loads in the engine.

**T-04 done (2026-09-15).** `pbpk_domain.campaign.split`: classification (§3.2), information score, split algorithm
(§3.3) with rationale sentences and documented limitations (23 tests).

**T-10 mostly done (2026-09-16).** `pbpk_domain.snapshot.builder` extended with Michaelis-Menten metabolism
(`MetabolizationSpecific_MM`), active transport (`ActiveTransportSpecific_MM`), competitive inhibition, induction,
specific binding — exact catalog names/units; transporter/other-protein expression profiles; multiple-dose protocols
(DosingInterval + End time) and meal events. CPF→snapshot mapper groups records by (process, molecule). Engine
round-trip of MM+transporter+MD+meal **passed on the server** (`golden/process_coverage_snapshot.json`). **Remaining
T-10** (not in the 4 OSP fixtures, need a reference model or engine-API harvest): particle-dissolution/Table/Lint80
formulations, Populations block, total-hepatic/biliary/tubular-secretion clearances.

**T-13 done (2026-09-16).** `modeler_orchestrator.campaign`: `ModelingCampaignWorkflow` (S0 readiness → MAP signature
gate → per-stage `StageLoopWorkflow` children → final CPF acceptance; resume + escalation) and `StageLoopWorkflow`
(round loop build→fit-child/run→evaluate→diagnose→choose→record, stage budget/deadline, escalation retry/accept/abort).
Campaign contracts in run-contracts; `campaign_activities` (plan_campaign completeness + choose_action fallback
implemented; build/run/evaluate/diagnose/record/resume are boundaries pending T-05/07/08/09/14/15). Temporal
time-skipping tests cover the state machine, deadline, escalation, signature gates and resume.

**Repository is under git** (first commit 2026-09-16). 164 Python tests pass, lint clean. Critical path next: the
services lane **T-05** (persistence) → **T-07** (object store) → **T-08** (results) → **T-09** (engine population/
sensitivity/cancellation), which turn the T-13 activity boundaries into real behaviour, then **T-14/T-15** (diagnostics
ruleset + strategist) and **T-16** (MAP generator). Finish the T-10 tail (populations) alongside T-09.
